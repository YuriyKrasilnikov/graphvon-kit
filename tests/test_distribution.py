"""Qualify an explicitly selected wheel in its isolated installed environment.

Install the extracted wheel with standard tools first, then run:
  GRAPHVON_TEST_WHEEL=/absolute/bundle/candidate.whl /venv/bin/python -I -B \
      /absolute/checkout/tests/test_distribution.py

Without GRAPHVON_TEST_WHEEL this suite is skipped, not artifact evidence.
It uses disposable projects and a private copy of installed files for setup checks.
It does not build, publish or change the selected installation.
The preflight contract suite can also be run with the same installed interpreter.
"""

import configparser
from email.parser import BytesParser
import hashlib
import importlib.metadata
import importlib.resources
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import tomllib
import unittest
import venv
import zipfile


TARGETS = {
    "graphvon-preflight": "graphvon.hook:main",
    "graphvon-issue": "graphvon.issue_check:main",
    "graphvon-draft": "graphvon.draft_check:main",
    "graphvon-evidence": "graphvon.evidence_check:main",
    "graphvon-push": "graphvon.push_check:main",
    "graphvon-obtain": "graphvon.obtain:console",
}

IMPORT_PROBE = r"""
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import sys

attempts = []
def check_effect(event, args):
    mutation = event in {
        "os.mkdir", "os.remove", "os.rename", "os.rmdir", "os.link",
        "os.symlink", "os.chmod", "os.chown", "os.truncate", "os.chdir",
        "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn",
        "socket.connect", "socket.bind", "socket.getaddrinfo",
    }
    if event == "open":
        mode, flags = args[1:3]
        mutation = (
            isinstance(mode, str) and any(letter in mode for letter in "wax+")
        ) or (
            isinstance(flags, int)
            and bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
        )
    if mutation:
        attempts.append(event)
        raise AssertionError("Import attempted an external or filesystem effect: " + event)

sys.addaudithook(check_effect)
origins = {}
for name in json.loads(sys.argv[1]):
    module = importlib.import_module(name)
    origins[name] = str(Path(module.__file__).resolve())
entries = {}
for entry in importlib.metadata.distribution("graphvon").entry_points:
    if entry.group == "console_scripts":
        loaded = entry.load()
        if not callable(loaded) or loaded.__module__ != entry.module:
            raise AssertionError("Unresolved console target: " + entry.name)
        entries[entry.name] = entry.value
if attempts:
    raise AssertionError("An import suppressed an effect refusal: " + repr(attempts))
print(json.dumps({"origins": origins, "entrypoints": entries}, sort_keys=True))
"""


def check_launcher(lines, interpreter):
    if lines[:1] == ["#!" + interpreter]:
        return
    # uv wraps long paths and paths with spaces in a shell/Python trampoline.
    if len(lines) < 3 or lines[0] != "#!/bin/sh" or lines[2] != "' '''":
        raise AssertionError("Unexpected launcher header")
    match = re.fullmatch(r"'''exec' (.+) \"\$0\" \"\$@\"", lines[1])
    if not match or shlex.split(match[1]) != [interpreter]:
        raise AssertionError("Expected the selected interpreter and exact argument forwarding")


class LauncherTests(unittest.TestCase):
    def test_shell_launcher_selects_only_the_requested_interpreter(self):
        selected = "/candidate env/bin/python"
        for quote in ("'", '"'):
            with self.subTest(quote=quote):
                command = f"'''exec' {quote}{selected}{quote}" + ' "$0" "$@"'
                lines = ["#!/bin/sh", command, "' '''"]
                check_launcher(lines, selected)
                with self.assertRaises(AssertionError):
                    check_launcher(lines, "/other env/bin/python")
                with self.assertRaises(AssertionError):
                    check_launcher([lines[0], command.replace('"$@"', '"$1"'), lines[2]], selected)


class DistributionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        selected = os.environ.get("GRAPHVON_TEST_WHEEL")
        if not selected:
            raise unittest.SkipTest("Set GRAPHVON_TEST_WHEEL and run the candidate interpreter with -I -B.")
        if not sys.flags.isolated or not sys.flags.dont_write_bytecode:
            raise AssertionError("Installed-artifact checks require the candidate interpreter's -I -B flags.")
        if sys.prefix == sys.base_prefix:
            raise AssertionError("Use an isolated environment containing the selected wheel.")
        cls.wheel_path = Path(selected)
        if not cls.wheel_path.is_absolute():
            raise AssertionError("GRAPHVON_TEST_WHEEL must name an absolute wheel path.")
        cls.archive = zipfile.ZipFile(cls.wheel_path)
        cls.addClassCleanup(cls.archive.close)
        cls.distribution = importlib.metadata.distribution("graphvon")
        cls.repository = Path(os.environ.get("GRAPHVON_TEST_SOURCE_ROOT", str(Path(__file__).resolve().parents[1])))
        with (cls.repository / "pyproject.toml").open("rb") as config:
            cls.project = tomllib.load(config)["project"]
        cls.sources = cls.repository / "src" / "graphvon"
        cls.site_packages = Path(sysconfig.get_path("purelib")).resolve()
        cls.scripts = Path(sysconfig.get_path("scripts")).resolve()
        cls.metadata_prefixes = {
            name.removesuffix("METADATA") for name in cls.archive.namelist()
            if name.endswith(".dist-info/METADATA")
        }
        names = cls.archive.namelist()
        if len(names) != len(set(names)):
            raise AssertionError("The wheel contains duplicate entries.")
        version = cls.project["version"]
        if (cls.metadata_prefixes != {f"graphvon-{version}.dist-info/"}
                or cls.wheel_path.name != f"graphvon-{version}-py3-none-any.whl"):
            raise AssertionError("Select the Graphvon wheel for this source version.")
        cls.metadata_prefix = next(iter(cls.metadata_prefixes))

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="graphvon-distribution-")
        self.addCleanup(temporary.cleanup)
        self.scratch = Path(temporary.name).resolve()
        self.environment = dict(os.environ)
        for variable in ("PYTHONPATH", "PYTHONHOME", "GRAPHVON_CONTEXT"):
            self.environment.pop(variable, None)
        self.environment.update({
            "PATH": str(self.scripts),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTHONSAFEPATH": "1",
            "XDG_CONFIG_HOME": str(self.scratch / "config"),
        })

    def launcher(self, name):
        executable = self.scripts / name
        self.assertEqual(shutil.which(name, path=self.environment["PATH"]), str(executable))
        self.assertTrue(executable.resolve().is_relative_to(self.scripts))
        lines = executable.read_text(encoding="utf-8").splitlines()
        check_launcher(lines, sys.executable)
        return str(executable)

    def command(self, name, *arguments, stdin=""):
        return subprocess.run(
            [self.launcher(name), *arguments], input=stdin, text=True,
            capture_output=True, cwd=self.scratch, env=self.environment, timeout=20,
        )

    def test_wheel_payload_installed_bytes_and_import_origins_match_sources(self):
        sources = {p.name: p for p in self.sources.glob("*.py")}
        required = {"__init__.py", "method.py", "git_docs.py", "ai_docs.py",
                    "adopt.py", "adoption_state.py", "manage.py", "manage_store.py",
                    "manage_status.py", "manage_transfer.py"}
        self.assertFalse(required.difference(sources), required.difference(sources))
        expected = {"graphvon/" + name for name in sources} | {"graphvon/LICENSE"}
        root_notice = self.metadata_prefix + "licenses/LICENSE"
        expected.add(root_notice)
        dist_info = {"METADATA", "WHEEL", "entry_points.txt", "top_level.txt", "RECORD"}
        self.assertEqual(set(self.archive.namelist()),
                         expected | {self.metadata_prefix + item for item in dist_info})
        module_names = []
        expected_origins = {}
        for name in sorted(expected):
            source = self.repository / "LICENSE" if name == root_notice else self.sources / Path(name).name
            wheel_bytes = self.archive.read(name)
            self.assertEqual(wheel_bytes, source.read_bytes(), name)
            installed = Path(self.distribution.locate_file(name)).resolve()
            self.assertTrue(installed.is_relative_to(self.site_packages), installed)
            self.assertFalse(installed.is_relative_to(self.sources), installed)
            self.assertEqual(installed.read_bytes(), wheel_bytes, name)
            if name.endswith(".py"):
                module = "graphvon" if name.endswith("/__init__.py") else "graphvon." + Path(name).stem
                module_names.append(module)
                expected_origins[module] = str(installed)
        # A fresh isolated process imports every support module, including lazy CLI dependencies.
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c", IMPORT_PROBE, json.dumps(module_names)],
            text=True, capture_output=True, cwd=self.scratch, env=self.environment, timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        observed = json.loads(result.stdout)
        self.assertEqual(observed["origins"], expected_origins)
        self.assertEqual(observed["entrypoints"], TARGETS)
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_metadata_notice_and_console_script_targets_match_the_wheel(self):
        for name in ("METADATA", "WHEEL", "entry_points.txt"):
            relative = self.metadata_prefix + name
            self.assertEqual(
                Path(self.distribution.locate_file(relative)).read_bytes(),
                self.archive.read(relative), relative,
            )
        metadata = BytesParser().parsebytes(self.archive.read(self.metadata_prefix + "METADATA"))
        self.assertEqual(metadata["Name"], "graphvon")
        self.assertEqual(metadata.get_all("Version"), [self.project["version"]])
        self.assertEqual(self.distribution.version, self.project["version"])
        self.assertEqual(metadata.get_all("Summary"), [self.project["description"]])
        self.assertEqual(self.project["readme"], "README.md")
        readme = (self.repository / "README.md").read_text(encoding="utf-8")
        self.assertEqual(metadata["Description-Content-Type"], "text/markdown")
        self.assertEqual(metadata.get_payload(decode=True),
                         (readme if readme.endswith("\n") else readme + "\n").encode(),
                         "Rebuild the wheel after changing README.md.")
        self.assertEqual(self.project["license"], {"file": "src/graphvon/LICENSE"})
        self.assertEqual(metadata.get_all("License-File"), ["LICENSE"])
        self.assertEqual(len(metadata.get_all("License", [])), 1)
        self.assertEqual(metadata["License"].replace("\n        ", "\n").strip(),
                         (self.sources / "LICENSE").read_text(encoding="utf-8").strip())
        self.assertEqual(self.project["requires-python"], ">=3.11")
        self.assertEqual(metadata["Requires-Python"], ">=3.11")
        self.assertEqual(self.project["dependencies"], ["PyYAML>=6.0.3,<7"])
        requirements = metadata.get_all("Requires-Dist", [])
        self.assertEqual(len(requirements), 1)
        requirement = re.fullmatch(r"PyYAML\s*\(?([^;()]+)\)?", requirements[0], re.IGNORECASE)
        self.assertIsNotNone(requirement, requirements)
        self.assertEqual({part.strip() for part in requirement.group(1).split(",")}, {">=6.0.3", "<7"})
        entries = configparser.ConfigParser(interpolation=None)
        entries.optionxform = str
        entries.read_string(self.archive.read(self.metadata_prefix + "entry_points.txt").decode("utf-8"))
        self.assertEqual(self.project["scripts"], TARGETS)
        self.assertEqual(dict(entries["console_scripts"]), TARGETS)
        installed = {entry.name: entry for entry in self.distribution.entry_points
                     if entry.group == "console_scripts"}
        self.assertEqual({name: entry.value for name, entry in installed.items()}, TARGETS)

    def test_installed_notice_and_bundle_resources_match_the_selected_sources(self):
        self.assertEqual(importlib.resources.files("graphvon").joinpath("LICENSE").read_bytes(),
                         self.archive.read("graphvon/LICENSE"))
        bundle = self.wheel_path.parent
        if not (bundle / "manifest.json").is_file():
            self.skipTest("Companion verification requires the extracted release bundle.")
        manifest = json.loads((bundle / "manifest.json").read_bytes())
        groups = {"guides", "method", "adopt", "documentation", "templates", "git", "codex"}
        self.assertEqual(set(manifest["components"]), groups | {"python"})
        self.assertEqual(set(manifest["notices"]), groups | {"python"})
        self.assertEqual(manifest["version"], self.distribution.version)
        self.assertEqual(manifest["wheel"], self.wheel_path.name)
        self.assertEqual(manifest["components"]["python"], [self.wheel_path.name])
        selected = {self.wheel_path.name}
        for group in groups:
            self.assertIn("LICENSE", manifest["notices"][group])
            selected.update(manifest["components"][group])
            selected.update(manifest["notices"][group])
        selected.update(manifest["notices"]["python"])
        self.assertEqual(len(manifest["files"]), len(selected))
        self.assertEqual({row["path"] for row in manifest["files"]}, selected)
        for row in manifest["files"]:
            name = row["path"]
            path = bundle / name
            data = path.read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), row["sha256"], name)
            self.assertEqual(path.stat().st_mode & 0o777, row["mode"], name)
            if name != self.wheel_path.name:
                self.assertEqual(data, (self.repository / name).read_bytes(), name)
        # Source equality alone cannot detect a lost or misassigned integration.
        hooks = json.loads((bundle / "integrations/codex/hooks.json").read_bytes())["hooks"]
        self.assertEqual(set(hooks), {"PreToolUse", "Stop"})
        self.assertEqual(len(hooks["PreToolUse"]), 1)
        self.assertEqual(hooks["PreToolUse"][0]["matcher"], "^apply_patch$")
        self.assertEqual(hooks["PreToolUse"][0]["hooks"], [{
            "type": "command", "command": "@GRAPHVON_PYTHON@ -I -B -m graphvon.ai_docs", "timeout": 45,
        }])
        self.assertEqual(hooks["Stop"], [{"hooks": [{
            "type": "command", "command": "@GRAPHVON_PYTHON@ -I -B -m graphvon.evidence_check stop",
            "timeout": 10,
        }]}])

    def test_selected_environment_and_resolved_dependencies(self):
        for package in ("graphvon", "PyYAML"):
            distributions = list(importlib.metadata.distributions(name=package))
            self.assertEqual(len(distributions), 1, package)
            self.assertEqual(Path(distributions[0].locate_file("")).resolve(), self.site_packages)
        self.assertTrue(self.site_packages.is_relative_to(Path(sys.prefix).resolve()))
        result = subprocess.run(
            ["uv", "pip", "check", "--no-config", "--no-python-downloads", "--offline",
             "--no-cache", "--python", sys.executable],
            cwd=self.scratch, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        print(json.dumps({
            "python": sys.executable, "version": sys.version.split()[0],
            "graphvon": self.distribution.version,
            "wheel_sha256": hashlib.sha256(self.wheel_path.read_bytes()).hexdigest(),
            "PyYAML": importlib.metadata.version("PyYAML"),
        }, sort_keys=True))

    def shadow_project(self):
        project = self.scratch / "project"
        unrelated = self.scratch / "unrelated"
        for parent in (project, unrelated):
            shadow = parent / "graphvon"
            shadow.mkdir(parents=True)
            (shadow / "__init__.py").write_text("raise RuntimeError('local package loaded')\n",
                                                encoding="utf-8")
        environment = {
            "HOME": str(self.scratch), "PATH": str(self.scripts) + os.pathsep + os.environ["PATH"],
            "GIT_CONFIG_NOSYSTEM": "1", "PYTHONPATH": str(unrelated),
            "GIT_CONFIG_GLOBAL": os.devnull, "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(self.scratch),
        }
        subprocess.run(["git", "init", "--quiet", "--template="], env=environment,
                       cwd=project, check=True, timeout=20)
        return project, environment

    def snapshot(self):
        return {path: (path.lstat().st_mode, path.read_bytes() if path.is_file() else None)
                for path in self.scratch.rglob("*")}

    def test_direct_launchers_ignore_checkout_and_import_path(self):
        prefix = ["env", "-u", "PYTHONHOME", "-u", "PYTHONPATH", "PYTHONNOUSERSITE=1",
                  "PYTHONSAFEPATH=1", "PYTHONDONTWRITEBYTECODE=1"]
        # Check the documented loop against the arguments we execute, without running Markdown.
        guide = (self.repository / "release/README.md").read_text(encoding="utf-8")
        loops = re.findall(r"```bash\n(for name in .*?)\n```", guide, re.DOTALL)
        self.assertIn(
            ["for", "name", "in", *TARGETS, "do", *prefix, "$candidate_env/bin/$name", "--help", "done"],
            [shlex.split(loop.replace("\\\n", "")) for loop in loops],
        )
        project, environment = self.shadow_project()
        # Trace the actual launcher imports. Redirect any bytecode writes into the snapshot.
        environment.update(PYTHONHOME=str(self.scratch / "missing"),
                           PYTHONVERBOSE="1", PYTHONPYCACHEPREFIX=str(project / "cache"))
        before = self.snapshot()
        for name, target in TARGETS.items():
            with self.subTest(command=name):
                result = subprocess.run(
                    [*prefix, self.launcher(name), "--help"],
                    cwd=project, env=environment, text=True, capture_output=True, timeout=30,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(name, result.stdout)
                module = target.partition(":")[0].replace(".", "/") + ".py"
                for source in ("graphvon/__init__.py", module):
                    self.assertIn(str(self.site_packages / source), result.stderr)
                self.assertEqual(self.snapshot(), before)

    def test_installed_preview_ignores_checkout_and_import_path(self):
        bundle = self.wheel_path.parent
        if not (bundle / "manifest.json").is_file():
            self.skipTest("Preview requires the extracted release containing GRAPHVON_TEST_WHEEL.")
        manifest = json.loads((bundle / "manifest.json").read_bytes())
        self.assertEqual(manifest["wheel"], self.wheel_path.name)
        self.assertEqual(manifest["version"], self.distribution.version)
        self.assertEqual([item["sha256"] for item in manifest["files"]
                          if item["path"] == self.wheel_path.name],
                         [hashlib.sha256(self.wheel_path.read_bytes()).hexdigest()])
        project, environment = self.shadow_project()
        before = self.snapshot()
        probe = subprocess.run(
            [sys.executable, "-I", "-B", "-c", "import graphvon.adopt; print(graphvon.adopt.__file__)"],
            cwd=project, env=environment, capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(probe.returncode, 0, probe.stderr)
        self.assertEqual(Path(probe.stdout.strip()).resolve(), self.site_packages / "graphvon/adopt.py")
        preview = subprocess.run(
            [sys.executable, "-I", "-B", "-m", "graphvon.adopt", "plan", "--bundle", str(bundle)],
            cwd=project, env=environment, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertTrue(preview.stdout.strip())
        self.assertEqual(self.snapshot(), before)

    def adoption_project(self, python):
        bundle = self.wheel_path.parent
        if not (bundle / "manifest.json").is_file():
            self.skipTest("Adoption requires the extracted release containing GRAPHVON_TEST_WHEEL.")
        project, environment = self.shadow_project()
        for parent in (project, Path(environment["PYTHONPATH"])):
            (parent / "yaml.py").write_text("raise AssertionError('local yaml loaded')\n")
        selection = self.scratch / "selection.json"

        def run(operation, *args, status=0):
            result = subprocess.run(
                [python, "-I", "-B", "-m", "graphvon.adopt", operation, "--bundle", bundle,
                 "--profile", selection, *args],
                cwd=project, env=environment, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(result.returncode, status, result.stderr + result.stdout)
            self.assertNotIn(str(self.scratch), result.stdout + result.stderr)
            return json.loads(result.stdout)

        return project, selection, run

    def test_installed_reader_checks_the_requested_setup_before_the_first_write(self):
        project, selection, run = self.adoption_project(sys.executable)
        rule = {"path": "README.md", "headings": ["API_KEY"]}
        inputs = {"version": 1, "codex": False, "skills": {}, "documents": [rule],
                  "templates": {"guide": "guide.md", "task": "task.md"}}
        selection.write_text(json.dumps(inputs))
        before = self.snapshot()
        plan = run("plan")
        location = "documents[0].headings[0]"
        self.assertIn(location, plan["items"]["profile"]["reason"])
        result = run("apply", "--plan", plan["plan_id"], status=1)
        self.assertIn(location, result["blocked"]["profile"])
        self.assertEqual(result["results"], {})
        self.assertEqual(self.snapshot(), before)
        run("apply", "--plan", plan["plan_id"], "--only", "license", "--only", "template:guide")
        self.assertTrue((project / "guide.md").is_file())
        self.assertIn(location, run("verify", status=1)["gaps"]["profile"])
        rule["headings"] = ["Installation"]
        selection.write_text(json.dumps(inputs))
        run("apply", "--plan", run("plan")["plan_id"])
        self.assertEqual(run("verify")["status"], "prepared")
        self.assertEqual(set(run("apply", "--plan", run("plan")["plan_id"])["results"].values()),
                         {"unchanged"})
        run("remove", "--plan", run("plan")["removal_id"], "--coordinated")

    def test_clean_installed_candidate_runs_active_git_checks_and_valid_retry(self):
        project, selection, run = self.adoption_project(sys.executable)
        selection.write_text(json.dumps({
            "version": 1, "codex": False, "skills": {}, "templates": {},
            "documents": [{"path": "guide.md", "headings": ["Installation"]}],
            "message": {"subject_required": True, "required_sections": ["Why"]},
        }))
        before = self.snapshot()
        plan = run("plan")
        self.assertEqual(self.snapshot(), before)
        run("apply", "--plan", plan["plan_id"])
        self.assertEqual(run("verify")["status"], "prepared")
        environment = dict(self.environment, PATH=str(self.scripts) + os.pathsep + os.environ["PATH"],
                           HOME=str(self.scratch), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

        def git(*args, status=0):
            result = subprocess.run(["git", *map(str, args)], cwd=project, env=environment,
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, status, result.stdout + result.stderr)
            return result

        def event(name, *args, status=0):
            before = self.snapshot()
            result = git("hook", "run", name, "--", *args, status=status)
            self.assertIn(f"graphvon {name}: {'blocked' if status else 'passed'}", result.stderr)
            self.assertEqual(self.snapshot(), before)

        # A prepared setup is not an executed check. The empty index must refuse.
        event("pre-commit", status=1)
        document = project / "guide.md"
        document.write_text("# Guide\n\n## Installation\n\nUse the selected environment.\n")
        git("add", "--", ".graphvon", "guide.md")
        event("pre-commit")
        message = self.scratch / "message.txt"
        message.write_text("Explain the installation\n\nWhy: Keep the approved environment.\n")
        event("commit-msg", message)
        document.write_text("# Guide\n\nThe required heading is absent.\n")
        git("add", "--", "guide.md")
        # Valid working bytes cannot conceal an invalid staged document.
        document.write_text("# Guide\n\n## Installation\n\nUse the selected environment.\n")
        event("pre-commit", status=1)
        git("add", "--", "guide.md")
        event("pre-commit")
        message.write_text("Explain the installation\n")
        event("commit-msg", message, status=1)
        message.write_text("Explain the installation\n\nWhy: Keep the approved environment.\n")
        event("commit-msg", message)
        before = self.snapshot()
        self.assertEqual(set(run("apply", "--plan", run("plan")["plan_id"])["results"].values()),
                         {"unchanged"})
        self.assertEqual(self.snapshot(), before)

    def test_installed_git_dependency_with_metadata_but_no_usable_loader(self):
        # Copy installed files into a disposable environment. Leave the candidate intact.
        isolated = self.scratch / "isolated"
        venv.EnvBuilder(with_pip=False, symlinks=True).create(isolated)
        python = isolated / "bin/python"
        site = Path(subprocess.check_output(
            [python, "-I", "-B", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
            text=True, cwd=isolated, env=self.environment, timeout=20,
        ).strip()).resolve()
        self.assertTrue(site.is_relative_to(isolated))
        yaml_metadata = next(p.parent for p in importlib.metadata.files("PyYAML")
                             if p.name == "METADATA" and p.parent.name.endswith(".dist-info"))
        for name in ("graphvon", self.metadata_prefix, yaml_metadata):
            shutil.copytree(self.site_packages / name, site / name)
        project, selection, run = self.adoption_project(python)
        inputs = {"version": 1, "codex": False, "skills": {}, "templates": {"guide": "guide.md"}}
        selection.write_text(json.dumps(inputs))
        for incomplete in (None, "yaml.py", "yaml/__init__.py"):
            with self.subTest(incomplete=incomplete):
                if incomplete:
                    (site / incomplete).parent.mkdir(exist_ok=True)
                    (site / incomplete).write_bytes(b"")
                before = self.snapshot()
                plan = run("plan")
                for key in ("profile", "pre-commit", "commit-msg"):
                    self.assertIn("PyYAML", plan["items"][key]["reason"])
                    self.assertNotEqual(plan["items"][key]["action"], "unknown")
                result = run("apply", "--plan", plan["plan_id"], status=1)
                self.assertEqual(result["results"], {})
                self.assertIn("PyYAML", result["blocked"]["profile"])
                if incomplete:
                    self.assertIn("SafeLoader", result["blocked"]["profile"])
                self.assertIn("PyYAML", " ".join(run("verify", status=1)["setup"]))
                self.assertEqual(self.snapshot(), before)
                run("apply", "--plan", plan["plan_id"], "--only", "license", "--only", "template:guide")
                self.assertEqual((project / "guide.md").read_bytes(),
                                 (self.wheel_path.parent / "templates/guide.md").read_bytes())
                self.assertFalse((project / ".git/graphvon/adoption/profile.json").exists())
                self.assertIn("PyYAML", run("verify", status=1)["gaps"]["pre-commit"])
                if incomplete != "yaml/__init__.py":
                    run("remove", "--plan", run("plan")["removal_id"], "--coordinated",
                        "--only", "template:guide")
                if incomplete == "yaml.py":
                    (site / incomplete).unlink()

        selection.write_text(json.dumps({**inputs, "handlers": {}, "startup": "guide.md"}))
        run("apply", "--plan", run("plan")["plan_id"])
        self.assertEqual(run("verify")["status"], "prepared")
        before = self.snapshot()
        result = run("remove", "--plan", run("plan")["removal_id"], "--coordinated",
                     "--only", "template:guide", status=1)
        self.assertIn("startup", result["blocked"]["template:guide"])
        self.assertEqual(self.snapshot(), before)
        selection.write_text(json.dumps({**inputs, "startup": "guide.md"}))
        shutil.copytree(self.site_packages / "yaml", site / "yaml", dirs_exist_ok=True)
        run("apply", "--plan", run("plan")["plan_id"])
        self.assertEqual(run("verify")["status"], "prepared")
        for event in ("pre-commit", "commit-msg"):
            self.assertTrue(os.access(project / ".git/hooks" / event, os.X_OK))
        run("remove", "--plan", run("plan")["removal_id"], "--coordinated")
        self.assertFalse((project / "guide.md").exists())

    def test_installed_feedback_status_leaves_an_unenrolled_checkout_untouched(self):
        project, environment = self.shadow_project()
        before = self.snapshot()
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-m", "graphvon.feedback", "status"],
            cwd=project, env=environment, text=True, capture_output=True, timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        status = json.loads(result.stdout)
        self.assertIs(status["enabled"], False)
        self.assertIs(status["review"], False)
        self.assertEqual(status["recording_coverage"], "unknown")
        capacity = status["capacity"]
        self.assertEqual(capacity["used"], 0)
        self.assertEqual(capacity["remaining"], capacity["limit"])
        self.assertIs(capacity["full"], False)
        self.assertEqual(self.snapshot(), before)

    def test_installed_manager_reads_an_empty_local_catalogue_through_both_interfaces(self):
        # Use a fresh account for the caller. No registration or real project is needed.
        self.environment.update(HOME=str(self.scratch), XDG_STATE_HOME=str(self.scratch / "state"))
        for operation in ("list", "status"):
            with self.subTest(operation=operation):
                console = self.command("graphvon-obtain", "manage", operation)
                module = subprocess.run(
                    [sys.executable, "-I", "-B", "-m", "graphvon.manage", operation],
                    cwd=self.scratch, env=self.environment, text=True, capture_output=True, timeout=20,
                )
                for result in (console, module):
                    self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                    self.assertEqual(json.loads(result.stdout)["projects"], [])
                self.assertEqual(json.loads(console.stdout), json.loads(module.stdout))

    def test_all_existing_argument_interfaces_load_from_candidate_commands(self):
        cases = [
            ("graphvon-preflight", ("--help",), ("snapshot", "session-start")),
            ("graphvon-preflight", ("snapshot", "--help"), ("--repository", "--issue", "--pull")),
            ("graphvon-issue", ("--help",), ("check", "create", "reconcile")),
            ("graphvon-draft", ("--help",), ("check",)),
            ("graphvon-evidence", ("--help",), ("check", "--input", "require-completion", "stop", "coordinate")),
            ("graphvon-evidence", ("coordinate", "--help"), ("--order", "--state", "--basis")),
            ("graphvon-push", ("--help",), ("check", "install", "uninstall")),
            ("graphvon-push", ("check", "--help"), ("--policy", "--remote-name", "--remote-location")),
            ("graphvon-obtain", ("--help",), ("--starter", "--check-update", "--switch", "--check-git", "--message")),
            ("graphvon-obtain", ("manage", "--help"), ("list", "status", "plan", "apply")),
        ]
        for name, arguments, required in cases:
            with self.subTest(command=name, arguments=arguments):
                result = self.command(name, *arguments)
                self.assertEqual(result.returncode, 0, result.stderr)
                for option in required:
                    self.assertIn(option, result.stdout)

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_030_ARCHIVE"), "Supply the verified 0.3.0 tar")
    def test_installed_obtain_first_operation_and_original_archive_return(self):
        # Only fixture preparation reads source. All recipient operations below
        # use the real installed console, the original archive and private pins.
        spec = importlib.util.spec_from_file_location("obtain_fixtures", self.repository / "tests/test_obtain.py")
        fixtures = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fixtures)
        record, _, archive = fixtures.original_fixture()
        supply = self.scratch / "supply"
        supply.mkdir()
        (supply / "graphvon-0.3.0.tar").write_bytes(archive)
        (supply / "graphvon-0.3.0.tar.sha256").write_text(
            hashlib.sha256(archive).hexdigest() + "  graphvon-0.3.0.tar\n")
        if wheel := os.environ.get("GRAPHVON_TEST_PYYAML_WHEEL"):
            shutil.copyfile(wheel, supply / Path(wheel).name)
        trusted = self.scratch / "original.json"
        trusted.write_text(json.dumps(record))
        project, environment = self.shadow_project()
        environment.pop("PYTHONPATH", None)
        environment.update(PYTHONDONTWRITEBYTECODE="1", PYTHONSAFEPATH="1",
                           UV_OFFLINE="1", GIT_CONFIG_GLOBAL=os.devnull,
                           UV_CACHE_DIR=os.environ.get("UV_CACHE_DIR", str(self.scratch / "uv-cache")))
        self.launcher("graphvon-obtain")

        def run(*args, reply="", status=0):
            result = subprocess.run(["/bin/sh", "-c", 'exec graphvon-obtain "$@"', "graphvon-obtain", *args],
                                    cwd=project, env=environment, input=reply, text=True,
                                    capture_output=True, timeout=180)
            self.assertEqual(result.returncode, status, result.stdout + result.stderr)
            # TMPDIR may be inside this checkout; recipient and interpreter
            # paths there are expected. The source package must never be used.
            self.assertNotIn(str(self.sources), result.stdout + result.stderr)
            return result

        run("--preview", "0.3.0", "--git", "--record", str(trusted), "--offline", str(supply),
            "--apply", reply="apply\n", status=1)
        before = self.snapshot()
        report = json.loads(run("--check-update", "--preview", "0.3.0", "--record", str(trusted),
                                "--offline", str(supply)).stdout)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(report["entry"]["version"], self.project["version"])
        self.assertEqual(report["retained"]["version"], "0.3.0")
        self.assertEqual(report["target"]["version"], "0.3.0")
        self.assertTrue(report["target"]["preview"])
        self.assertEqual(report["project"], str(project))
        self.assertEqual(report["entry"]["python"], sys.executable)
        self.assertTrue(report["entry"]["isolated"])
        self.assertFalse(report["entry"]["bytecode"])
        self.assertNotEqual(report["python"], report["entry"]["python"])
        subprocess.run(["git", "add", "--", ".graphvon"], cwd=project, env=environment, check=True)
        message = self.scratch / "message"
        message.write_text("Confirm installed operation\n")
        before = self.snapshot()
        observed = json.loads(run("--check-git", "--preview", "0.3.0", "--message", str(message)).stdout)
        self.assertEqual(observed["status"], "observed")
        self.assertEqual(self.snapshot(), before)

        # Transfer the genuine original installation with the installed newer
        # client. Neither kit is rewritten to resemble the other release.
        original_home = Path(report["python"]).parents[2]
        selected = original_home / "selection.json"
        original_bundle = original_home / "bundle"
        retained = {path: path.read_bytes() for path in original_bundle.rglob("*") if path.is_file()}
        inputs = ["--from-python", report["python"], "--from-bundle", str(original_bundle),
                  "--bundle", str(self.wheel_path.parent), "--profile", str(selected)]

        def transition(operation, *args):
            result = subprocess.run([sys.executable, "-I", "-B", "-m", "graphvon.transition",
                                     operation, *inputs, *args], cwd=project, env=environment,
                                    capture_output=True, text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return json.loads(result.stdout)

        for reverse, executor in ((False, sys.executable), (True, report["python"])):
            flags = ["--reverse"] if reverse else []
            plan = transition("preview", *flags)
            changed = transition("apply", *flags, "--plan", plan["plan_id"], "--coordinated")
            self.assertEqual(changed["status"], "done")
            subprocess.run(["git", "add", "--", ".graphvon"], cwd=project, env=environment, check=True)
            for event in ("pre-commit", "commit-msg"):
                arguments = ["--", str(message)] if event == "commit-msg" else []
                decision = subprocess.run(["git", "hook", "run", event, *arguments], cwd=project,
                                          env=environment, capture_output=True, text=True, timeout=30)
                self.assertEqual(decision.returncode, 0, decision.stderr)
                self.assertIn(f"graphvon {event}: passed", decision.stderr)
                self.assertIn(executor, (project / ".git/hooks" / event).read_text())
            self.assertEqual({path: path.read_bytes() for path in original_bundle.rglob("*") if path.is_file()},
                             retained)

    def test_invalid_check_inputs_preserve_exit_and_json_interfaces(self):
        for name in ("graphvon-issue", "graphvon-draft"):
            with self.subTest(command=name):
                result = self.command(name, "check", stdin="{}")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIsInstance(json.loads(result.stdout)["error"], str)
        malformed = self.scratch / "malformed.json"
        malformed.write_text("{", encoding="utf-8")
        result = self.command("graphvon-evidence", "check", "--input", str(malformed))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"error": "invalid_input"})
        result = self.command("graphvon-evidence", "require-completion", "--input", str(malformed))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["decision"], "hold")
        result = self.command("graphvon-evidence", "stop", stdin="{}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)["continue"])
        result = self.command(
            "graphvon-push", "check", "--policy", "relative.json",
            "--remote-name", "origin", "--remote-location", "https://github.com/example/project",
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"status": "invalid_input", "operation": "check"})
        result = self.command("graphvon-preflight", stdin="{}")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "PreToolUse")
        self.assertEqual(output["permissionDecision"], "deny")
        self.assertTrue(output["permissionDecisionReason"])

    def test_invalid_snapshot_numbers_are_rejected_without_source_access(self):
        for issue in ("0", "-1", "not-a-number"):
            with self.subTest(issue=issue):
                result = self.command(
                    "graphvon-preflight", "snapshot", "--repository", "example/project",
                    "--issue", issue, "--pull", "4",
                )
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr)


if __name__ == "__main__":
    unittest.main()
