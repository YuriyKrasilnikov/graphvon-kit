"""Run isolated module calls and real Git dispatch against a versioned fixture.

The temporary environment models wheel contents and provider interfaces.
It does not install a package, launch a client or establish release evidence.
"""

import base64
import errno
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import venv
from zipfile import ZipFile

import yaml

from graphvon import adopt, adoption_state


METHOD = b"""version = 1
[sources.local]
revision = "1"
owner = "Project"
[requirements.story]
source = "local"
condition = "Identify the reader."
scopes = ["*"]
operations = ["plan"]
applies = "required"
reason = "Keep the task useful."
acceptor = "Project"
revisit = "Reader changes."
"""

METHOD_PROVIDER = '''
from types import SimpleNamespace as NS
import tomllib
def parse_method(text):
    data = tomllib.loads(text)
    if data.get("version") != 1 or not data.get("requirements"):
        raise ValueError()
    return NS(version=1, sources={key:NS(**v) for key,v in data["sources"].items()})
def Facts(*values):
    return values
def resolve(method, scope, facts):
    trigger = NS(code="uncovered", owner="Project")
    item = NS(selected=None, status="held", holds=[trigger])
    return NS(held=("plan",), available=(), results={"story":item})
'''

GIT_PROVIDER = '''
import hashlib, json, sys
from pathlib import Path
from graphvon.adoption_state import pending_git_transition
ADOPTION_TRANSITION_VERSION = 1
def validate_profile(profile, root):
    if profile["root"] != str(root) or set(profile["handlers"]) != {"pre-commit", "commit-msg"}:
        raise ValueError("Invalid projected bindings.")
def read_profile(root):
    return json.loads((root / ".git/graphvon/adoption/profile.json").read_text())
def check_setup(root, *, staged=False):
    try:
        selected = read_profile(root)
        for name, item in selected["handlers"].items():
            if hashlib.sha256(Path(item["path"]).read_bytes()).hexdigest() != item["sha256"]:
                return ["Handler changed"]
        for path in selected["templates"].values():
            if not (root / path).is_file():
                return ["Template missing"]
    except OSError:
        return ["Setup missing"]
    return []
if __name__ == "__main__":
    assert sys.flags.isolated and sys.flags.dont_write_bytecode
    if pending_git_transition(Path.cwd(), sys.argv[1]):
        print("inactive transition", file=sys.stderr)
        sys.exit(0)
    with Path(".git/calls").open("a") as out:
        print(sys.argv[1], file=out)
    if check_setup(Path.cwd()):
        sys.exit(1)
    if sys.argv[1] == "commit-msg":
        sys.exit(int(not Path(sys.argv[2]).read_text().strip()))
'''

CLIENT_PROVIDER = '''
import sys
from types import SimpleNamespace as Record
ReviewedHook = Record
def select_check(profile, settings, *, method, reviewed):
    assert method.startswith(b"version = 1")
    result = Record(action="propose", source="integrations/codex/hooks.json")
    for key, settings_file in settings.items():
        for group in settings_file.get("hooks", {}).get("PreToolUse", []):
            reviews = [r for r in reviewed if (r.source, r.definition, r.profile) == (key, group, profile)]
            if (len(reviews) != 1 or group["matcher"] != "^apply_patch$"
                    or group["hooks"][0].get("timeout", 10) <= 0):
                return Record(action="conflict", source=key)
            if reviews[0].role == "equivalent":
                result = Record(action="reuse", source=key)
    return result
if __name__ == "__main__":
    assert sys.flags.isolated and sys.flags.dont_write_bytecode
    print("refused" if sys.stdin.read() == "invalid" else "allowed")
'''


def write(path, data, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())
    path.chmod(mode)
    return path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree(root):
    return {str(path.relative_to(root)): (path.stat().st_mode, path.stat().st_mtime_ns,
                                         sha(path) if path.is_file() else None)
            for path in root.rglob("*")}


class AdoptionFixture(unittest.TestCase):
    real_git_provider = False

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "recipient"
        self.root.mkdir()
        self.environment = {k: v for k, v in os.environ.items()
                            if not k.startswith(("GIT_", "GRAPHVON_", "PYTHON"))}
        # An empty fixture must not discover a repository containing TMPDIR.
        self.environment.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                                GIT_CEILING_DIRECTORIES=str(self.base),
                                HOME=str(self.base), CODEX_HOME=str(self.base / "client"),
                                PYTHONPATH=str(self.base / "other"))
        self.git("init", "-q")
        self.state = self.root / ".git/graphvon/adoption"
        self.hooks = self.root / ".git/hooks"
        self.selection = self.base / "selection.json"
        self.settings = self.base / "settings.json"
        self.user_hooks = self.base / "client/hooks.json"
        self.reviews = {"version": 1, "settings": {"user": str(self.user_hooks)}, "reviewed": []}
        write(self.settings, json.dumps(self.reviews))
        self.bundle = self.base / "bundle"
        self.bundle.mkdir()
        self.profile = self.state / "profile.json"
        self.task = self.root / ".graphvon/templates/task.md"
        self.method = self.root / ".graphvon/method.toml"
        self.notice = self.root / ".graphvon/GRAPHVON-LICENSE"
        self.python_notice = write(self.bundle / "src/graphvon/LICENSE", "Fixture Python terms.\n")
        write(self.bundle / "LICENSE", b"Fixture scope for Graphvon material.\n\n" + self.python_notice.read_bytes())
        self.client = self.root / ".codex/hooks.json"
        self.wheel = "graphvon-0.2.0-py3-none-any.whl"
        # A fresh disposable interpreter layout with no pip or network access.
        env = self.base / "selected env's python"
        venv.EnvBuilder(symlinks=True, with_pip=False).create(env)
        self.python = str(env / "bin/python")
        site = Path(self.run_process([self.python, "-I", "-B", "-c",
                                      "import sysconfig; print(sysconfig.get_path('purelib'))"]).stdout.strip())
        self.package = site / "graphvon"
        self.package.mkdir()
        for module in ("__init__", "contracts", "adopt", "adoption_state"):
            shutil.copyfile(Path(adopt.__file__).with_name(module + ".py"), self.package / (module + ".py"))
        write(self.package / "method.py", METHOD_PROVIDER)
        write(self.package / "git_docs.py", GIT_PROVIDER)
        shutil.copytree(Path(yaml.__file__).parent, site / "yaml")
        write(self.package / "ai_docs.py", CLIENT_PROVIDER)
        for name in ("draft_contracts", "issue_contracts", "sources", "installation", "hook", "patches"):
            write(self.package / (name + ".py"), "# provider dependency\n")
        if self.real_git_provider:
            for name in adopt.CLIENT_MODULES:
                shutil.copyfile(Path(adopt.__file__).with_name(name), self.package / name)
        write(site / "graphvon-0.2.0.dist-info/METADATA", "Name: graphvon\nVersion: 0.2.0\n")
        with ZipFile(self.bundle / self.wheel, "w") as archive:
            for path in site.rglob("*"):
                if path.is_file() and (path.is_relative_to(self.package) or path.name == "METADATA"):
                    archive.write(path, str(path.relative_to(site)))
        write(self.bundle / "docs/method/base.toml", METHOD)
        write(self.bundle / "docs/method/README.md", "Choose a real task.")
        for name in ("README.md", "task.md", "decision.md", "guide.md", "commit.txt",
                     "release.md", "site.md", "issue.md", "draft.md"):
            write(self.bundle / "templates" / name, name + "\n")
        for name in ("graphvon-adopt", "graphvon-documentation"):
            write(self.bundle / ".agents/skills" / name / "SKILL.md", name + "\n")
        for event in ("pre-commit", "commit-msg"):
            args = event if event == "pre-commit" else 'commit-msg "$1"'
            write(self.bundle / "integrations/git" / event,
                  "#!/bin/sh\nexec @GRAPHVON_PYTHON@ -I -B -m graphvon.git_docs " + args + "\n", 0o755)
        self.command = {"type": "command", "timeout": 10,
                        "command": "@GRAPHVON_PYTHON@ -I -B -m graphvon.ai_docs"}
        self.definition = {"hooks": {"PreToolUse": [{"matcher": "^apply_patch$", "hooks": [self.command]}]}}
        write(self.bundle / "integrations/codex/hooks.json", json.dumps(self.definition))
        self.inventory()

    def inventory(self, revision="a", version="0.2.0"):
        files = [{"path": str(p.relative_to(self.bundle)), "sha256": sha(p),
                  "mode": stat.S_IMODE(p.stat().st_mode)} for p in sorted(self.bundle.rglob("*"))
                 if p.is_file() and p.name != "manifest.json"]
        components = {
            "python": [self.wheel],
            "method": ["docs/method/base.toml", "docs/method/README.md"],
            "templates": sorted(adopt.TEMPLATES.values()),
            "adopt": [adopt.SKILLS["graphvon-adopt"]],
            "documentation": [adopt.SKILLS["graphvon-documentation"]],
            "git": ["integrations/git/pre-commit", "integrations/git/commit-msg"],
            "codex": ["integrations/codex/hooks.json"],
        }
        notices = {key: ["LICENSE"] for key in components}
        notices["python"] = ["src/graphvon/LICENSE"]
        manifest = {"format": 1, "version": version, "wheel": self.wheel,
                    "components": components, "notices": notices,
                    "revision": revision * 40, "files": files}
        write(self.bundle / "manifest.json", json.dumps(manifest))

    def run_process(self, command, *, status=0, cwd=None, data=None, timeout=90):
        result = subprocess.run(command, env=self.environment, cwd=cwd or self.root,
                                input=data, capture_output=True, text=True, timeout=timeout)
        self.assertEqual(result.returncode, status, result.stderr + result.stdout)
        return result

    def git(self, *args, status=0):
        return self.run_process(["git", *args], status=status).stdout

    def cli(self, operation, *args, status=0, cwd=None):
        command = [self.python, "-I", "-B", "-m", "graphvon.adopt", operation, "--bundle", str(self.bundle)]
        if self.selection.exists():
            command.extend(["--profile", str(self.selection)])
        if self.settings.exists():
            command.extend(["--codex-settings", str(self.settings)])
        result = self.run_process([*command, *args], status=status, cwd=cwd)
        self.assertNotIn(str(self.base), result.stdout + result.stderr)
        return json.loads(result.stderr if status == 2 else result.stdout)

    def change(self, operation="apply", *only, status=0):
        preview = self.cli("plan")
        key = "plan_id" if operation == "apply" else "removal_id"
        flags = [arg for value in only for arg in ("--only", value)]
        return self.cli(operation, "--plan", preview[key], "--coordinated", *flags, status=status)

    def small_profile(self, *, codex=False):
        write(self.selection, json.dumps({"version": 1, "templates": {}, "skills": {}, "codex": codex}))

    def supply_completion(self, *, fixture_handler=True):
        self.definition = json.loads((Path(__file__).resolve().parents[1]
                                      / "integrations/codex/hooks.json").read_text())
        write(self.bundle / "integrations/codex/hooks.json", json.dumps(self.definition))
        if fixture_handler:
            for name in adopt.COMPLETION_MODULES - adopt.CLIENT_MODULES:
                write(self.package / name, "# Optional fixture dependency.\n")
            write(self.package / "evidence_check.py", '''
import json, os, sys
from . import evidence_contracts, evidence_sources, draft_sources, issue_check
assert sys.flags.isolated and sys.flags.dont_write_bytecode
print(json.dumps({"event": sys.argv[1], "configured": bool(os.environ.get("GRAPHVON_COMPLETION_INPUT"))}))
''')
        with ZipFile(self.bundle / self.wheel, "w") as archive:
            for path in [*self.package.glob("*.py"),
                         *self.package.parent.glob("graphvon-*.dist-info/METADATA")]:
                archive.write(path, path.relative_to(self.package.parent))
        self.inventory()

    def select_materials(self, **inputs):
        write(self.selection, json.dumps({
            "version": 1, "templates": {"task": ".graphvon/templates/task.md",
                                         "guide": ".graphvon/templates/guide.md"},
            "skills": {}, "handlers": {}, "codex": False, **inputs,
        }))


class AdoptionTests(AdoptionFixture):
    def test_provider_decode_reuse_keeps_fresh_wheel_and_installed_observations(self):
        from collections import Counter

        bundle = adopt.Bundle(self.bundle)
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        reads = []
        read_member = ZipFile.read

        def observe(archive, name, *args, **kwargs):
            reads.append(name)
            return read_member(archive, name, *args, **kwargs)

        with patch.object(ZipFile, "read", observe):
            expected = bundle.providers(runtime)
        self.assertTrue(adopt.CLIENT_MODULES <= expected.keys())
        counts = Counter(reads)
        self.assertEqual(counts["graphvon-0.2.0.dist-info/METADATA"], 1)
        self.assertTrue(all(counts["graphvon/" + name] == 1 for name in expected))
        paths = []
        read_bytes = Path.read_bytes

        def installed(path):
            paths.append(path)
            return read_bytes(path)

        with patch.object(bundle, "source", wraps=bundle.source) as wheel, patch.object(Path, "read_bytes", installed):
            self.assertEqual(bundle.providers(runtime), expected)
            wheel.assert_called_once_with(bundle.wheel)
        self.assertTrue({self.package / name for name in expected} <= set(paths))
        info = self.package.parent / "graphvon-0.2.0.dist-info/METADATA"
        self.assertIn(info, paths)
        module = self.package / "git_docs.py"
        content = module.read_bytes()
        write(module, content + b"\n# Changed installed provider\n")
        self.assertNotIn(module.name, bundle.providers(runtime))
        write(module, content, 0o640)
        self.assertNotEqual(bundle.providers(runtime)[module.name], expected[module.name])
        module.chmod(0o644)
        saved = module.rename(self.base / "saved-provider")
        module.symlink_to(saved)
        self.assertNotIn(module.name, bundle.providers(runtime))
        module.unlink()
        saved.rename(module)
        metadata = info.read_bytes()
        write(info, b"Name: graphvon\nVersion: 9.0.0\n")
        self.assertEqual(bundle.providers(runtime), {})
        write(info, metadata)
        wheel_path = self.bundle / self.wheel
        original = adoption_state.read(wheel_path)
        write(wheel_path, original.data + b"changed wheel", original.mode)
        with self.assertRaisesRegex(adopt.Refusal, "supplier"):
            bundle.providers(runtime)
        write(wheel_path, original.data, original.mode)
        wheel_path.chmod(0o600 if original.mode != 0o600 else 0o644)
        with self.assertRaisesRegex(adopt.Refusal, "supplier"):
            bundle.providers(runtime)
        wheel_path.chmod(original.mode)
        self.assertEqual(bundle.providers(runtime), expected)
        self.small_profile(codex=False)
        self.change()
        before = tree(self.root)
        module.unlink()
        verified = self.cli("verify", status=1)
        self.assertIn("profile", verified["gaps"])
        self.assertEqual(tree(self.root), before)

    def test_confirmed_project_material_roles_survive_omitted_explicit_maps(self):
        templates = {key: ".graphvon/" + path for key, path in adopt.TEMPLATES.items()}
        retained = {"template:task": self.root / templates["task"],
                    "skill:graphvon-adopt": self.root / adopt.SKILLS["graphvon-adopt"]}
        for path in retained.values():
            write(path, "Project-owned practice retained across releases.\n", 0o640)
        write(self.selection, json.dumps({"version": 1, "templates": templates, "skills": adopt.SKILLS}))
        self.change()
        write(self.selection, json.dumps({"version": 1}))
        verified = self.cli("verify")
        self.assertEqual(verified["status"], "prepared")
        for key in retained:
            self.assertEqual(verified["items"][key]["owner"], "project")
            self.assertEqual(verified["items"][key]["action"], "unchanged")
        self.assertIsNotNone(verified["client"])
        original = tree(self.root)
        self.assertEqual(set(self.change()["results"].values()), {"unchanged"})
        self.assertEqual(tree(self.root), original)

        self.enterContext(patch.dict(os.environ, self.environment, clear=True))
        state = self.state / "state.json"
        saved = state.read_bytes()
        key = "template:task"
        changes = {
            "target": ".graphvon/templates/unrelated.md", "source": "templates/guide.md",
            "version": "9.0.0", "revision": "d" * 40, "release": "d" * 64,
            "supplied": {"sha256": "d" * 64, "mode": 0o644}, "choice": "d" * 64,
            "dependencies": {"license": "d" * 64},
        }
        for field, value in [*changes.items(), ("unrecorded", None), ("unrelated role", None)]:
            with self.subTest(field=field):
                data = json.loads(saved)
                if field in changes:
                    data["items"][key][field] = value
                else:
                    entry = data["items"].pop(key)
                    if field == "unrelated role":
                        data["items"]["template:unrelated"] = entry
                data.pop("sha256")
                write(state, adopt.canonical_json({**data, "sha256": adopt.content_digest(data)}), 0o600)
                before = tree(self.root)
                plan = self.registration_plan()
                self.assertTrue(plan.items[key].reason)
                self.assertEqual(plan.change("apply", plan.plan_id, [key])["status"], "incomplete")
                self.assertEqual(tree(self.root), before)
        write(state, saved, 0o600)
        task = retained[key]
        content = task.read_bytes()
        write(task, b"Unconfirmed changed content\n", 0o640)
        plan = self.registration_plan()
        self.assertTrue(plan.items[key].reason)
        before = tree(self.root)
        self.assertEqual(plan.change("apply", plan.plan_id, [key])["status"], "incomplete")
        self.assertEqual(tree(self.root), before)
        write(task, content, 0o640)
        owned = self.root / templates["guide"]
        replacement = write(self.base / "replacement", owned.read_bytes(), owned.stat().st_mode & 0o777)
        replacement.replace(owned)
        plan = self.registration_plan()
        self.assertIn("confirm the current file instance", plan.items["template:guide"].reason)
        before = tree(self.root)
        self.assertEqual(plan.change("apply", plan.plan_id, ["template:guide"])["status"], "incomplete")
        self.assertEqual(tree(self.root), before)

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_030_ARCHIVE"), "Supply the verified 0.3.0 tar")
    def test_full_default_030_transfer_keeps_confirmed_project_roles_and_client(self):
        from importlib import metadata

        checkout = Path(__file__).resolve().parents[1]
        # An optional integrated source input is read-only. Build disposable
        # installations from it with this checkout's adoption implementation.
        source = Path(os.environ.get("GRAPHVON_TEST_PARTNER_SOURCE", checkout))
        for module in (source / "src/graphvon").glob("*.py"):
            selected = checkout / "src/graphvon" / module.name if module.name in {"adopt.py", "inspection.py"} else module
            write(self.package / module.name, selected.read_bytes())
        manifest = json.loads((self.bundle / "manifest.json").read_bytes())
        for entry in manifest["files"]:
            name = entry["path"]
            if name == self.wheel:
                continue
            selected = checkout if name == "integrations/codex/hooks.json" else source
            write(self.bundle / name, (selected / name).read_bytes(), entry["mode"])
        write(self.package / "LICENSE", self.python_notice.read_bytes())
        info = self.package.parent / "graphvon-0.2.0.dist-info"
        info.rename(self.package.parent / "graphvon-0.4.0.dist-info")
        write(self.package.parent / "graphvon-0.4.0.dist-info/METADATA",
              "Metadata-Version: 2.1\nName: graphvon\nVersion: 0.4.0\n")
        (self.bundle / self.wheel).unlink()
        self.wheel = "graphvon-0.4.0-py3-none-any.whl"
        with ZipFile(self.bundle / self.wheel, "w") as wheel:
            for member in [*self.package.glob("*.py"), self.package / "LICENSE",
                           self.package.parent / "graphvon-0.4.0.dist-info/METADATA"]:
                wheel.write(member, member.relative_to(self.package.parent))
        self.inventory("b", "0.4.0")

        data = Path(os.environ["GRAPHVON_TEST_030_ARCHIVE"]).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         "7ef9caccc9c3114a0ead64c335ccd43cf8c1ef5d5baa5169008c2aa6d2752876")
        original_bundle = self.base / "original-bundle"
        with tarfile.open(fileobj=BytesIO(data), mode="r:") as archive:
            manifest = json.loads(archive.extractfile("manifest.json").read())
            for entry in [*manifest["files"], {"path": "manifest.json", "mode": 0o644}]:
                name = adopt.relative(entry["path"])
                write(original_bundle / name, archive.extractfile(name).read(), entry["mode"])
        original_env = self.base / "original-environment"
        venv.EnvBuilder(symlinks=True, with_pip=False).create(original_env)
        original_python = original_env / "bin/python"
        original_site = Path(self.run_process([original_python, "-I", "-B", "-c",
            "import sysconfig; print(sysconfig.get_path('purelib'))"]).stdout.strip())
        with ZipFile(original_bundle / manifest["wheel"]) as wheel:
            for name in wheel.namelist():
                if not name.endswith("/"):
                    write(original_site / adopt.relative(name), wheel.read(name))
        shutil.copytree(Path(yaml.__file__).parent, original_site / "yaml",
                        ignore=shutil.ignore_patterns("__pycache__"))
        yaml_info = next(p for p in metadata.files("PyYAML")
                         if p.name == "METADATA" and p.parent.name.endswith(".dist-info")).locate().parent
        for site in (original_site, self.package.parent):
            shutil.copytree(yaml_info, site / yaml_info.name)
        shared_env = self.base / "shared-executor"
        shutil.copytree(Path(self.python).parent.parent, shared_env, symlinks=True)
        shared_python = shared_env / "bin/python"
        write(self.selection, json.dumps({"version": 1, "codex": True}))

        def adopt_cli(operation, *args, original=False, returned=False, status=0):
            python = original_python if original else self.python
            bundle = original_bundle if original or returned else self.bundle
            flags = [] if original else ["--shared-python", shared_python]
            if returned:
                flags += ["--material-python", original_python, "--client-bundle", self.bundle]
            result = self.run_process([python, "-I", "-B", "-m", "graphvon.adopt", operation,
                "--bundle", bundle, "--profile", self.selection, "--codex-settings", self.settings,
                *flags, *args], status=status)
            return json.loads(result.stderr if status == 2 else result.stdout)

        def transfer(operation="preview", *args, reverse=False):
            flags = ["--reverse"] if reverse else []
            result = self.run_process([self.python, "-I", "-B", "-m", "graphvon.transition", operation,
                "--from-python", original_python, "--from-bundle", original_bundle,
                "--bundle", self.bundle, "--profile", self.selection, "--codex-settings", self.settings,
                "--shared-python", shared_python, *flags, *args], timeout=300)
            return json.loads(result.stdout)

        action = {"scope": "project", "operation": "project-action",
                  "authority": str(self.base / "authority.json"), "authority_sha256": "a" * 64}
        write(self.selection, json.dumps({"version": 1, "handlers": {}, "codex": False,
                                          "pre_action": {"send": action}}))
        before = tree(self.root)
        refused = adopt_cli("apply", "--plan", "f" * 64, status=2)
        self.assertIn("effective profile", refused["reason"])
        self.assertEqual(tree(self.root), before)
        write(self.selection, json.dumps({"version": 1, "handlers": {}, "codex": False}))
        self.assertNotIn("profile", adopt_cli("plan")["items"])
        write(self.selection, json.dumps({"version": 1, "codex": False, "pre_action": {"edit": action}}))
        editing = adopt_cli("plan")
        self.assertEqual(editing["items"]["profile"]["reason"], "")
        self.assertNotIn("codex", editing["items"])
        self.assertEqual(tree(self.root), before)
        write(self.selection, json.dumps({"version": 1, "codex": True}))
        first = adopt_cli("plan", original=True)
        adopt_cli("apply", "--plan", first["plan_id"], "--coordinated", original=True)
        self.assertEqual(adopt_cli("verify", original=True)["status"], "prepared")
        materials = {key: self.root / row["target"] for key, row in first["items"].items()
                     if key.startswith(("template:", "skill:"))}
        self.git("add", "--", ".graphvon/templates", ".agents/skills")
        neighbor = self.base / "neighbor"
        self.git("worktree", "add", "--orphan", str(neighbor))
        independent = write(neighbor / "local.md", "Independent work\n")
        preserved = {path: adoption_state.read(path) for path in [*materials.values(), independent, self.selection]}
        index = (self.root / ".git/index").read_bytes()
        for reverse in (False, True):
            preview = transfer(reverse=reverse)
            self.assertEqual(preview["status"], "ready")
            applied = transfer(preview["operation"], "--plan", preview["plan_id"], "--coordinated", reverse=reverse)
            self.assertEqual(applied["status"], "done", applied)
            current = adopt_cli("verify", returned=reverse)
            self.assertEqual(current["status"], "prepared")
            self.assertTrue(current["same_release"])
            self.assertEqual(current["gaps"], {})
            for key, path in materials.items():
                self.assertEqual((current["items"][key]["owner"], current["items"][key]["action"]),
                                 ("project", "unchanged"))
                self.assertTrue(adoption_state.same_file(adoption_state.read(path), preserved[path]))
            self.assertEqual((self.root / ".git/index").read_bytes(), index)
            self.assertEqual({path: adoption_state.read(path) for path in preserved}, preserved)
            registered = json.loads(self.client.read_bytes())["hooks"]
            self.assertEqual(set(registered), {"PreToolUse", "Stop"})
            command = shlex.split(registered["PreToolUse"][0]["hooks"][0]["command"])
            self.assertEqual(command[0], self.python)
            proposal = {"hook_event_name": "PreToolUse", "tool_name": "apply_patch", "cwd": str(self.root),
                        "tool_input": {"command": "*** Begin Patch\n*** Delete File: .graphvon/method.toml\n*** End Patch\n"}}
            before = self.method.read_bytes()
            response = json.loads(self.run_process(command, data=json.dumps(proposal)).stdout)
            self.assertEqual(response["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertEqual(self.method.read_bytes(), before)
            repeated = transfer(reverse=reverse)
            state = adoption_state.read(self.state / "state.json")
            self.assertEqual(transfer(repeated["operation"], "--plan", repeated["plan_id"],
                                     "--coordinated", reverse=reverse)["status"], "unchanged")
            self.assertTrue(adoption_state.same_file(adoption_state.read(self.state / "state.json"), state))
            again = adopt_cli("plan", returned=reverse)
            result = adopt_cli("apply", "--plan", again["plan_id"], "--coordinated", "--shared-owner", returned=reverse)
            self.assertEqual(set(result["results"].values()), {"unchanged"})
            self.assertTrue(adoption_state.same_file(adoption_state.read(self.state / "state.json"), state))
        replacement = write(self.base / "unconfirmed-client", self.client.read_bytes(), 0o600)
        replacement.replace(self.client)
        held = adopt_cli("verify", returned=True, status=1)
        self.assertIn("confirm the current file instance", held["gaps"]["codex"])
        self.assertEqual((self.root / ".git/index").read_bytes(), index)

    def retained_client(self):
        original = self.bundle, self.package, self.python, self.wheel, self.definition
        environment = self.base / "retained-client"
        shutil.copytree(Path(self.python).parent.parent, environment, symlinks=True)
        try:
            self.package = environment / self.package.relative_to(Path(self.python).parent.parent)
            self.python = str(environment / "bin/python")
            self.bundle = self.base / "client-bundle"
            shutil.copytree(original[0], self.bundle)
            for name in adopt.CLIENT_MODULES:
                shutil.copyfile(Path(adopt.__file__).with_name(name), self.package / name)
            metadata = self.package.parent / "graphvon-0.2.0.dist-info"
            metadata.rename(self.package.parent / "graphvon-0.4.0.dist-info")
            write(self.package.parent / "graphvon-0.4.0.dist-info/METADATA",
                  "Name: graphvon\nVersion: 0.4.0\n")
            (self.bundle / self.wheel).unlink()
            self.wheel = "graphvon-0.4.0-py3-none-any.whl"
            self.supply_completion()
            self.inventory("b", "0.4.0")
            return self.bundle, adopt.Runtime("0.4.0", self.package, self.python)
        finally:
            self.bundle, self.package, self.python, self.wheel, self.definition = original

    def exercise_mixed_client(self, bundle, runtime):
        self.small_profile(codex=True)
        independent = {"hooks": [{"type": "command", "command": "project-completion"}]}
        original = adoption_state.read(write(self.client, json.dumps({
            "hooks": {"Stop": [independent]}, "project_setting": True,
        }), 0o640))
        material = adopt.Runtime(adopt.Bundle(self.bundle).version, self.package, self.python)

        def cli(operation, *arguments, status=0):
            command = [runtime.python, "-I", "-B", "-m", "graphvon.adopt", operation,
                       "--bundle", str(self.bundle), "--material-python", self.python,
                       "--client-bundle", str(bundle), "--profile", str(self.selection),
                       "--codex-settings", str(self.settings), *arguments]
            result = self.run_process(command, status=status)
            return json.loads(result.stderr if status == 2 else result.stdout)

        preview = cli("plan")
        self.assertTrue(preview["same_release"])
        self.assertEqual(preview["client_release"]["version"], runtime.version)
        result = cli("apply", "--plan", preview["plan_id"], "--coordinated")
        self.assertEqual(result["status"], "done", result)
        installed = json.loads(self.client.read_bytes())
        self.assertEqual(installed["hooks"]["Stop"][0], independent)
        for event in ("PreToolUse", "Stop"):
            command = shlex.split(installed["hooks"][event][-1]["hooks"][0]["command"])
            self.assertEqual(command[0], runtime.python)
            if event == "PreToolUse":
                proposal = {"hook_event_name": "PreToolUse", "tool_name": "apply_patch", "cwd": str(self.root),
                            "tool_input": {"command": "*** Begin Patch\n*** Delete File: .graphvon/method.toml\n*** End Patch\n"}}
                before = self.method.read_bytes()
                response = json.loads(self.run_process(command, data=json.dumps(proposal)).stdout)
                self.assertEqual(response["hookSpecificOutput"]["permissionDecision"], "deny")
                self.assertEqual(self.method.read_bytes(), before)
            else:
                self.assertFalse(json.loads(self.run_process(command).stdout)["configured"])
        with patch.dict(os.environ, self.environment, clear=True):
            from graphvon.inspection import inspect_checkout

            current = adopt.Plan(self.root, self.bundle, material, self.selection, codex_settings=self.settings,
                                 client_bundle=bundle, client_runtime=runtime)
            self.assertEqual(current.journal.entries["codex"].version, runtime.version)
            self.assertEqual(current.journal.entries["profile"].version, material.version)
            self.assertTrue(current.same_release)
            self.assertEqual(current.verify()["status"], "prepared")
            observed = inspect_checkout(self.root, runtime, codex_settings=self.settings)
            self.assertEqual(observed["status"], "stable")
            self.assertTrue(all(event["provider"]["version"] == material.version
                                for event in observed["git"].values()))
            registered = observed["codex"]["registrations"]
            owned = [row for row in registered if row["ownership"] == "graphvon"]
            self.assertEqual({row["event"] for row in owned}, {"PreToolUse", "Stop"})
            self.assertTrue(all(row["provider"]["version"] == runtime.version for row in owned))
            self.assertEqual(sum(row["ownership"] == "project" for row in registered), 1)
            legacy = adopt.Plan(self.root, self.bundle, material, self.selection, codex_settings=self.settings)
            self.assertFalse(legacy.same_release)
            before = tree(self.root)
            result = legacy.change("remove", legacy.removal_id, coordinated=True)
            self.assertIn("release", result["blocked"])
            self.assertEqual(tree(self.root), before)
        self.assertEqual(cli("verify")["status"], "prepared")
        preview = cli("plan")
        before = tree(self.root)
        repeated = cli("apply", "--plan", preview["plan_id"], "--coordinated")
        self.assertEqual(set(repeated["results"].values()), {"unchanged"})
        self.assertEqual(tree(self.root), before)
        with patch.dict(os.environ, self.environment, clear=True):
            current = adopt.Plan(self.root, self.bundle, material, self.selection, codex_settings=self.settings,
                                 client_bundle=bundle, client_runtime=runtime)
            dependency = runtime.package / "issue_check.py"
            content = dependency.read_bytes()
            dependency.unlink()
            result = current.change("remove", current.removal_id, coordinated=True)
            self.assertIn("codex", result["blocked"])
            self.assertEqual(tree(self.root), before)
            write(dependency, content)
        result = cli("remove", "--plan", cli("plan")["removal_id"], "--coordinated")
        self.assertEqual(result["status"], "done", result)
        self.assertEqual(adoption_state.read(self.client), original)
        self.assertFalse(self.profile.exists())
        self.assertFalse((self.state / "state.json").exists())

    def test_mixed_client_release_verifies_repeats_and_restores_independent_settings(self):
        self.exercise_mixed_client(*self.retained_client())

    def test_revalidation_observes_all_inputs_without_rebuilding_or_changing_the_plan(self):
        self.small_profile(codex=True)
        self.enterContext(patch.dict(os.environ, self.environment, clear=True))
        plan = self.registration_plan()
        original = plan.preview()
        before = tree(self.root)
        with patch.object(adopt.Plan, "__init__", side_effect=AssertionError("Projection rebuilt")):
            self.assertEqual(plan.revalidate(), plan.plan_id)
        self.assertEqual(plan.preview(), original)
        self.assertEqual(tree(self.root), before)
        changes = {
            self.settings: json.dumps({**self.reviews, "settings": {}}).encode(),
            self.selection: json.dumps({"version": 1, "templates": {}, "skills": {}, "codex": False}).encode(),
            self.bundle / "docs/method/base.toml": METHOD + b"\n# Changed supplier\n",
            self.package / "ai_docs.py": b"# Changed installed provider\n",
        }
        for path, changed in changes.items():
            with self.subTest(path=path.name):
                content = path.read_bytes()
                write(path, changed)
                with self.assertRaises(adopt.Refusal):
                    plan.revalidate()
                self.assertEqual(tree(self.root), before)
                write(path, content)
        self.git("config", "core.hooksPath", "owner-hooks")
        with self.assertRaises(adopt.Refusal):
            plan.revalidate()
        self.git("config", "--unset", "core.hooksPath")
        self.assertEqual(plan.revalidate(), self.registration_plan().plan_id)
        result = plan.change("apply", plan.plan_id, coordinated=True)
        self.assertEqual(result["status"], "done", result)
        with self.assertRaises(adopt.Refusal):
            plan.revalidate()
        fresh = self.registration_plan()
        self.assertEqual(fresh.revalidate(), fresh.plan_id)
        self.assertEqual(fresh.verify()["status"], "prepared")

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_030_ARCHIVE"), "Supply the verified 0.3.0 tar")
    def test_original_030_material_with_retained_client_can_verify_and_withdraw(self):
        client = self.retained_client()
        data = Path(os.environ["GRAPHVON_TEST_030_ARCHIVE"]).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         "7ef9caccc9c3114a0ead64c335ccd43cf8c1ef5d5baa5169008c2aa6d2752876")
        self.bundle = self.base / "original-material"
        with tarfile.open(fileobj=BytesIO(data), mode="r:") as archive:
            manifest = json.loads(archive.extractfile("manifest.json").read())
            for entry in [*manifest["files"], {"path": "manifest.json", "mode": 0o644}]:
                name = adopt.relative(entry["path"])
                write(self.bundle / name, archive.extractfile(name).read(), entry["mode"])
        with ZipFile(self.bundle / manifest["wheel"]) as wheel:
            for name in wheel.namelist():
                if ((name.startswith("graphvon/") and name.endswith(".py"))
                        or name.endswith(".dist-info/METADATA")):
                    write(self.package.parent / adopt.relative(name), wheel.read(name))
        shutil.rmtree(self.package.parent / "graphvon-0.2.0.dist-info")
        self.exercise_mixed_client(*client)

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_030_ARCHIVE"), "Supply the verified 0.3.0 tar")
    def test_original_release_definition_and_wheel_keep_the_legacy_dependency_boundary(self):
        data = Path(os.environ["GRAPHVON_TEST_030_ARCHIVE"]).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         "7ef9caccc9c3114a0ead64c335ccd43cf8c1ef5d5baa5169008c2aa6d2752876")
        with tarfile.open(fileobj=BytesIO(data), mode="r:") as archive:
            definition = adoption_state.File(archive.extractfile("integrations/codex/hooks.json").read(), 0o644)
            manifest = json.loads(archive.extractfile("manifest.json").read())
            with ZipFile(BytesIO(archive.extractfile(manifest["wheel"]).read())) as wheel:
                modules = {name.removeprefix("graphvon/") for name in wheel.namelist()
                           if name.startswith("graphvon/")}
        rendered = adopt._json(adopt._client(definition, None, self.python))
        self.assertEqual(set(rendered["hooks"]), {"PreToolUse"})
        self.assertEqual(adopt._required("codex", definition), adopt.CLIENT_MODULES)
        self.assertTrue(adopt._required("codex", definition) <= modules)
        self.assertNotIn("evidence_check.py", adopt.GIT_MODULES)

    def test_optional_completion_preserves_independent_events_and_restores_settings(self):
        self.supply_completion()
        self.small_profile(codex=True)
        independent = {"hooks": [{"type": "command", "command": "project-completion"}]}
        original = adoption_state.read(write(self.client, json.dumps({
            "hooks": {"Stop": [independent], "SessionStart": []}, "project_setting": True,
        }), 0o640))
        self.change()
        installed = json.loads(self.client.read_bytes())
        self.assertEqual(installed["hooks"]["Stop"][0], independent)
        self.assertTrue(installed["project_setting"])
        command = shlex.split(installed["hooks"]["Stop"][1]["hooks"][0]["command"])
        self.assertEqual(command, [self.python, "-I", "-B", "-m", "graphvon.evidence_check", "stop"])
        self.assertEqual(json.loads(self.run_process(command).stdout), {"event": "stop", "configured": False})
        self.environment["GRAPHVON_COMPLETION_INPUT"] = str(self.base / "completion.json")
        self.assertTrue(json.loads(self.run_process(command).stdout)["configured"])
        before = tree(self.root)
        self.assertEqual(set(self.change()["results"].values()), {"unchanged"})
        self.assertEqual(tree(self.root), before)
        self.change("remove")
        self.assertEqual(adoption_state.read(self.client), original)

    def test_completion_reuses_user_patch_and_installs_only_the_missing_event(self):
        self.supply_completion()
        profile = self.prepare_registration()
        supplied = adoption_state.read(self.bundle / "integrations/codex/hooks.json")
        rendered = adopt._json(adopt._client(supplied, None, self.python))
        group = rendered["hooks"]["PreToolUse"][0]
        original = adoption_state.read(write(self.user_hooks, json.dumps({"hooks": {"PreToolUse": [group]}})))
        self.reviews["reviewed"] = [{"source": "user", "profile": profile,
                                     "definition": group, "role": "equivalent"}]
        write(self.settings, json.dumps(self.reviews))
        self.change("apply", "codex")
        self.assertEqual(set(json.loads(self.client.read_bytes())["hooks"]), {"Stop"})
        events = self.cli("verify")["client"]["events"]
        self.assertEqual(events["PreToolUse"]["source"], "user")
        self.assertEqual(events["Stop"]["source"], "project")
        self.assertEqual(self.change("apply", "codex")["results"]["codex"], "unchanged")
        self.change("remove")
        self.assertFalse(self.client.exists())
        self.assertEqual(adoption_state.read(self.user_hooks), original)

    def test_completion_reuses_existing_stop_and_refuses_duplicates_before_effect(self):
        self.supply_completion()
        self.prepare_registration()
        supplied = adoption_state.read(self.bundle / "integrations/codex/hooks.json")
        stop = adopt._json(adopt._client(supplied, None, self.python))["hooks"]["Stop"]
        original = adoption_state.read(write(self.user_hooks, json.dumps({"hooks": {"Stop": stop}})))
        write(self.client, original.data)
        plan = self.registration_plan()
        before = tree(self.root)
        result = plan.change("apply", plan.plan_id, ["codex"], coordinated=True)
        self.assertIn("duplicate", result["blocked"]["codex"])
        self.assertEqual(tree(self.root), before)
        self.client.unlink()
        self.change("apply", "codex")
        self.assertEqual(set(json.loads(self.client.read_bytes())["hooks"]), {"PreToolUse"})
        self.assertEqual(self.cli("verify")["client"]["events"]["Stop"]["source"], "user")
        self.change("remove")
        self.assertEqual(adoption_state.read(self.user_hooks), original)

    def test_completion_retains_a_reviewed_external_stop_binding(self):
        self.supply_completion()
        profile = self.prepare_registration()
        stop = {"hooks": [{"type": "command", "command": "project-completion"}]}
        original = adoption_state.read(write(self.user_hooks, json.dumps({"hooks": {"Stop": [stop]}})))
        self.reviews["reviewed"] = [{"source": "user", "profile": profile,
                                     "definition": stop, "role": "equivalent"}]
        write(self.settings, json.dumps(self.reviews))
        self.change("apply", "codex")
        self.assertNotIn("Stop", json.loads(self.client.read_bytes())["hooks"])
        self.assertEqual(self.cli("verify")["client"]["events"]["Stop"]["action"], "reuse")
        self.change("remove")
        self.assertEqual(adoption_state.read(self.user_hooks), original)

    def test_completion_dependency_loss_after_intent_blocks_registration_before_effect(self):
        self.supply_completion()
        self.prepare_registration()
        preview = self.cli("plan")
        script = '''
from pathlib import Path
import sys
from graphvon import adopt, adoption_state
save = adoption_state.Journal.save
def intervene(journal):
    save(journal)
    if "codex" in journal.entries:
        Path(adopt.__file__).with_name("issue_check.py").unlink(missing_ok=True)
adoption_state.Journal.save = intervene
sys.exit(adopt.main())
'''
        result = self.run_process([self.python, "-I", "-B", "-c", script, "apply",
                                   "--bundle", str(self.bundle), "--profile", str(self.selection),
                                   "--codex-settings", str(self.settings), "--plan", preview["plan_id"],
                                   "--only", "codex"], status=1)
        self.assertIn("codex", json.loads(result.stdout)["blocked"])
        self.assertFalse(self.client.exists())

    def test_completion_dependencies_are_optional_for_legacy_but_required_before_registration(self):
        self.small_profile(codex=True)
        supplied = adoption_state.read(self.bundle / "integrations/codex/hooks.json")
        self.assertEqual(adopt._required("codex", supplied), adopt.CLIENT_MODULES)
        self.assertFalse((self.package / "evidence_sources.py").exists())
        self.assertFalse(self.cli("plan")["items"]["codex"]["reason"])
        self.supply_completion()
        self.prepare_registration()
        for name in sorted(adopt.COMPLETION_MODULES - adopt.CLIENT_MODULES):
            with self.subTest(name=name):
                path = self.package / name
                content = path.read_bytes()
                path.unlink()
                plan = self.registration_plan()
                self.assertIn(name, plan.items["codex"].reason)
                result = plan.change("apply", plan.plan_id, ["codex"])
                self.assertIn("codex", result["blocked"])
                self.assertFalse(self.client.exists())
                write(path, content)
        self.change("apply", "codex")

    def test_invalid_completion_definition_holds_only_the_client_item(self):
        self.supply_completion()
        self.small_profile(codex=True)
        self.definition["hooks"]["Stop"][0]["hooks"][0]["command"] = "unsupported-handler"
        write(self.bundle / "integrations/codex/hooks.json", json.dumps(self.definition))
        self.inventory()
        preview = self.cli("plan")
        self.assertIn("Unsupported client definition", preview["items"]["codex"]["reason"])
        result = self.change(status=1)
        self.assertEqual(set(result["blocked"]), {"codex"})
        self.assertTrue(self.profile.is_file())
        self.assertFalse(self.client.exists())

    def test_pre_action_selection_uses_provider_validation_and_preserves_the_mapping(self):
        binding = {"edit": {"scope": "project", "operation": "project-edit",
                             "authority": str(self.base / "authority.json"), "authority_sha256": "a" * 64}}
        self.small_profile()
        data = json.loads(self.selection.read_bytes())
        write(self.selection, json.dumps({**data, "pre_action": binding}))
        with patch.object(adopt, "_git_provider") as provider:
            selection = adopt.Selection.load(self.selection, None)
            provider.return_value.validate_pre_action.assert_called_once_with(binding)
            self.assertEqual(selection.pre_action, binding)
            provider.return_value.validate_pre_action.side_effect = adopt.Refusal("Invalid authority")
            with self.assertRaisesRegex(adopt.Refusal, "Invalid authority"):
                adopt.Selection.load(self.selection, None)
        write(self.selection, json.dumps(data))
        with patch.object(adopt, "_git_provider", side_effect=AssertionError("optional validator loaded")):
            self.assertIsNone(adopt.Selection.load(self.selection, None).pre_action)
        self.enterContext(patch.dict(os.environ, self.environment, clear=True))
        plan = self.registration_plan()
        plan.selection = adopt.Selection(**{**plan.selection.__dict__, "pre_action": binding})
        projected = adopt._json(plan._projection([plan.items[event] for event in adoption_state.EVENTS]))
        self.assertEqual(projected["pre_action"], binding)

    def test_pre_action_requires_a_profile_but_not_managed_client_registration(self):
        self.enterContext(patch.dict(os.environ, self.environment, clear=True))
        action = {"scope": "project", "operation": "chosen-action",
                  "authority": str(self.base / "authority.json"), "authority_sha256": "a" * 64}
        materials = {"version": 1, "handlers": {}, "codex": False, "templates": {}, "skills": {}}
        before = tree(self.root)
        provider = adopt._git_provider()
        with patch.object(provider, "validate_pre_action", create=True) as validate:
            for event in ("edit", "pre-commit", "commit-msg", "send", "integrate"):
                with self.subTest(event=event):
                    write(self.selection, json.dumps({**materials, "pre_action": {event: action}}))
                    with self.assertRaisesRegex(adopt.Refusal, "effective profile"):
                        self.registration_plan()
                    validate.assert_called_with({event: action})
                    self.assertEqual(tree(self.root), before)
            write(self.selection, json.dumps({**materials, "pre_action": {}}))
            self.assertNotIn("profile", self.registration_plan().items)
            write(self.selection, json.dumps({"version": 1, "codex": False, "pre_action": {"edit": action}}))
            selected = self.registration_plan()
            self.assertFalse(selected.items["profile"].reason)
            self.assertEqual(adopt._json(selected.items["profile"].proposed)["pre_action"], {"edit": action})
            self.assertNotIn("codex", selected.items)
        write(self.selection, json.dumps(materials))
        with patch.object(adopt, "_git_provider", side_effect=AssertionError("Materials need no Git provider")):
            prepared = self.registration_plan()
        self.assertNotIn("profile", prepared.items)
        self.assertEqual(prepared.change("apply", prepared.plan_id)["status"], "done")

    def test_loaded_yaml_dependency_loss_is_not_hidden_by_import_cache(self):
        script = '''
from pathlib import Path
import yaml.loader
from graphvon.adopt import _git_provider, Refusal
Path(yaml.loader.__file__).unlink()
try:
    _git_provider()
except Refusal as error:
    print(error)
else:
    raise AssertionError("missing loaded dependency accepted")
'''
        self.assertIn("PyYAML", self.run_process([self.python, "-I", "-B", "-c", script]).stdout)

    def test_shared_launcher_cannot_depend_on_local_environment_links(self):
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        launcher = self.base / "shared/bin/python"
        launcher.parent.mkdir(parents=True)
        launcher.symlink_to(self.python)
        self.assertEqual(launcher.resolve(), Path(self.python).resolve())
        with patch.object(adopt.subprocess, "run") as probe:
            with self.assertRaisesRegex(adopt.Refusal, "separate shared environment"):
                runtime.shared_executor(launcher, (self.root,))
            probe.assert_not_called()

    def test_shared_launcher_rejects_intermediate_worktree_and_installer_aliases_before_probe(self):
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        binary = Path(self.python).resolve()
        launcher = self.base / "shared/bin/python"
        launcher.parent.mkdir(parents=True)
        alias = self.base / "managed"
        launcher.symlink_to(alias / binary.name)
        for owner in (self.root, Path(self.python).parent.parent):
            with self.subTest(owner=owner), patch.object(adopt.subprocess, "run") as probe:
                redirect = owner / "upstream"
                redirect.symlink_to(binary.parent, target_is_directory=True)
                alias.symlink_to(redirect, target_is_directory=True)
                self.assertEqual(launcher.resolve(), binary)
                with self.assertRaisesRegex(adopt.Refusal, "separate shared environment"):
                    runtime.shared_executor(launcher, (self.root,))
                probe.assert_not_called()
                alias.unlink()

    def test_shared_slots_require_opt_in_and_a_capable_provider(self):
        self.small_profile()
        linked = self.base / "linked"
        self.git("worktree", "add", "--orphan", "-q", str(linked))
        config = sha(self.root / ".git/config")
        for root in (self.root, linked):
            preview = self.cli("plan", cwd=root)
            self.assertTrue(preview["shared_hooks"])
            for event in adoption_state.EVENTS:
                self.assertEqual(preview["items"][event]["action"], "unsupported")
            # The minimal fixture provider only understands checkout-local transitions.
            args = ("--shared-python", self.python)
            preview = self.cli("plan", *args, cwd=root)
            self.assertIn("shared Git support", preview["items"]["profile"]["reason"])
            outcome = self.cli("apply", *args, "--plan", preview["plan_id"], "--coordinated",
                               "--shared-owner", cwd=root, status=1)
            self.assertFalse(outcome["results"])
            self.assertFalse((root / ".graphvon").exists())
        self.assertEqual(sha(self.root / ".git/config"), config)
        self.assertFalse(any((self.hooks / event).exists() for event in adoption_state.EVENTS))

    def test_template_withdrawal_follows_the_recorded_profile(self):
        key = "template:task"
        self.select_materials(handlers=dict.fromkeys(adoption_state.EVENTS), codex=True)
        self.change("apply", "license", key)
        free = self.cli("plan")
        self.assertIn(key, free["items"]["profile"]["requires"])
        self.assertEqual(free["items"][key]["withdrawal"], {
            "consumers": [], "together": [], "standalone": True, "effect": "delete",
        })
        self.assertEqual(self.change("remove", key)["results"], {key: "delete"})
        self.assertFalse(self.task.exists())

        self.change("apply", key)
        old = self.cli("plan")
        self.change()
        before = tree(self.root)
        self.cli("remove", "--only", key, "--coordinated", "--plan", old["removal_id"], status=2)
        plan = self.cli("plan")
        item = plan["items"][key]
        self.assertEqual(item["removal"], "delete")
        self.assertEqual(item["withdrawal"], {
            "consumers": ["profile"], "together": [], "standalone": False, "effect": "delete",
        })
        self.assertEqual(plan["items"]["pre-commit"]["withdrawal"]["together"], ["commit-msg"])
        self.assertEqual(plan["items"]["profile"]["withdrawal"]["consumers"],
                         ["codex", "commit-msg", "pre-commit"])
        uncoordinated = self.cli("remove", "--only", key, "--plan", plan["removal_id"], status=1)
        self.assertIn("profile", uncoordinated["blocked"][key])
        self.assertIn("--coordinated", uncoordinated["blocked"][key])
        for _ in range(2):
            result = self.change("remove", key, status=1)
            self.assertIn("profile", result["blocked"][key])
            self.assertEqual(result["results"], {})
            self.assertEqual(self.cli("verify")["status"], "prepared")
            self.assertEqual(tree(self.root), before)
        self.git("hook", "run", "pre-commit")
        order = plan["removal_order"]
        self.assertEqual(order[:4], ["codex", "commit-msg", "pre-commit", "profile"])
        self.assertLess(order.index("profile"), order.index(key))
        self.assertEqual(order[-1], "license")
        self.assertEqual(self.change("remove")["results"][key], "delete")
        self.assertFalse(self.task.exists() or self.profile.exists() or (self.state / "state.json").exists())
        self.assertTrue(self.notice.is_file())

    def test_unmapped_profile_holds_only_its_recorded_template(self):
        key = "template:task"
        self.select_materials(handlers=dict.fromkeys(adoption_state.EVENTS),
                              templates={"task": self.task.relative_to(self.root).as_posix()})
        original = self.selection.read_bytes()
        self.change()
        self.select_materials()
        self.change("apply", "template:guide", status=1)
        before = tree(self.root)
        plan = self.cli("plan")
        self.assertIn("profile", plan["unmapped"])
        self.assertEqual(plan["items"][key]["withdrawal"]["consumers"], ["profile"])
        self.assertFalse(plan["items"][key]["withdrawal"]["standalone"])
        self.assertTrue(plan["items"]["template:guide"]["withdrawal"]["standalone"])
        self.assertIn("profile", self.change("remove", key, status=1)["blocked"][key])
        self.assertEqual(tree(self.root), before)
        result = self.change("remove", "template:guide", status=1)
        self.assertEqual(result["results"], {"template:guide": "delete"})
        self.assertTrue(self.task.is_file())
        write(self.selection, original)
        self.assertEqual(self.cli("verify")["status"], "prepared")
        self.change("remove")

    def test_method_inputs_survive_partial_removal_until_the_method_retires(self):
        task = self.task.relative_to(self.root).as_posix()
        for role in ("startup", "decisions", "sources.local.path"):
            with self.subTest(role=role):
                self.select_materials()
                self.change("apply", "license", "template:task")
                inputs = ({"sources": {"local": {"path": task, "sha256": sha(self.task), "revision": "1"}}}
                          if role == "sources.local.path" else {role: task})
                self.select_materials(**inputs)
                self.change()
                self.assertEqual(self.cli("verify")["status"], "prepared")
                before = tree(self.root)
                for _ in range(2):
                    item = self.cli("plan")["items"]["template:task"]
                    self.assertIn(role, item["removal"])
                    self.assertEqual(item["withdrawal"]["consumers"], ["method"])
                    self.assertFalse(item["withdrawal"]["standalone"])
                    self.assertEqual(item["withdrawal"]["effect"], "delete")
                    result = self.change("remove", "template:task", status=1)
                    self.assertIn(role, result["blocked"]["template:task"])
                    self.assertEqual(tree(self.root), before)
                    self.assertEqual(self.cli("verify")["status"], "prepared")
                self.change("remove", "template:guide")
                self.assertFalse(self.task.with_name("guide.md").exists())
                self.change("remove", "method")
                self.assertTrue(self.task.is_file())
                self.change("remove")
                self.assertFalse(self.task.exists())
                self.assertFalse((self.state / "state.json").exists())

    def test_changed_and_unreadable_selection_keeps_declared_and_bound_inputs(self):
        task = self.task.relative_to(self.root).as_posix()
        guide = self.task.with_name("guide.md")
        self.select_materials()
        self.change("apply", "license", "template:task", "template:guide")
        self.select_materials(startup=task)
        self.change()
        old = self.cli("plan")
        self.select_materials(decisions=guide.relative_to(self.root).as_posix(),
                              sources={"local": {"path": task, "sha256": "0" * 64, "revision": "1"}})
        before = tree(self.root)
        self.cli("remove", "--plan", old["removal_id"], "--only", "template:guide",
                 "--coordinated", status=2)
        plan = self.cli("plan")
        self.assertEqual(plan["records"], {})
        self.assertIn("stale", plan["items"]["method"]["reason"])
        result = self.change("remove", "template:task", "template:guide", status=1)
        for key, role in (("template:task", "sources.local.path"), ("template:guide", "decisions")):
            self.assertIn(role, plan["items"][key]["removal"])
            self.assertIn(role, result["blocked"][key])
        self.select_materials(decisions="missing.md")
        blocked = self.change("remove", "template:task", status=1)["blocked"]
        self.assertIn("startup", blocked["template:task"])
        self.assertEqual(tree(self.root), before)
        self.select_materials(startup=task)
        self.change("remove")
        self.assertFalse(self.task.exists() or self.method.exists() or guide.exists())

    def test_failed_method_retirement_keeps_its_input_but_releases_a_free_copy(self):
        self.select_materials()
        self.change("apply", "license", "template:task", "template:guide")
        guide = self.task.with_name("guide.md")
        shutil.copy2(guide, self.root / "start.md")
        self.select_materials(startup="start.md", decisions=self.task.relative_to(self.root).as_posix())
        self.change()
        self.method.write_bytes(METHOD + b"# local change\n")
        before = adoption_state.read(self.task)
        journal = self.state / "state.json"
        entries = json.loads(journal.read_bytes())["items"]
        result = self.change("remove", "method", "template:task", "template:guide", status=1)
        self.assertIn("method", result["blocked"])
        self.assertIn("decisions", result["blocked"]["template:task"])
        self.assertEqual(result["results"], {"template:guide": "delete"})
        self.assertFalse(guide.exists())
        self.assertTrue(adoption_state.same_file(before, adoption_state.read(self.task)))
        remaining = json.loads(journal.read_bytes())["items"]
        for key in ("method", "template:task"):
            self.assertEqual(remaining[key], entries[key])

    def test_late_input_and_matching_replacement_cannot_authorize_deletion(self):
        self.select_materials()
        self.change()
        key = "template:task"
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        with patch.object(adopt, "_procedure", return_value={}):
            plan = adopt.Plan(self.root, self.bundle, runtime, self.selection)
        self.assertEqual(plan.preview()["items"][key]["removal"], "delete")
        self.select_materials(startup=self.task.relative_to(self.root).as_posix())
        before = tree(self.root)
        result = plan.change("remove", plan.removal_id, [key], coordinated=True)
        self.assertIn("startup", result["blocked"][key])
        self.assertEqual(tree(self.root), before)
        previous = self.cli("plan")
        copy = self.base / "matching copy"
        shutil.copy2(self.task, copy)
        copy.replace(self.task)
        self.cli("remove", "--plan", previous["removal_id"], "--only", key,
                 "--coordinated", status=2)
        self.assert_unowned(key, self.task)

    def test_method_input_allows_unchanged_handoff_and_reuse(self):
        self.select_materials()
        self.change("apply", "license", "template:task")
        self.select_materials(decisions=self.task.relative_to(self.root).as_posix())
        self.change()
        self.git("add", "--", str(self.task))
        before = adoption_state.read(self.task)
        key = "template:task"
        self.assertEqual(self.change("remove", key)["results"][key], "hand off to project")
        self.assertEqual(self.change("apply", key)["results"][key], "reused")
        self.assertEqual(self.cli("verify")["status"], "prepared")
        self.assertEqual(self.change("remove", key)["results"][key], "retain project content")
        self.assertTrue(adoption_state.same_file(before, adoption_state.read(self.task)))

    def test_new_method_input_holds_restore_of_a_prior_registration(self):
        self.small_profile(codex=True)
        original = adoption_state.read(write(self.client, '{"hooks": {}}', 0o640))
        self.change()
        old = self.cli("plan")
        self.assertEqual(old["items"]["codex"]["removal"], "restore")
        selection = json.loads(self.selection.read_text())
        selection["startup"] = ".codex/hooks.json"
        write(self.selection, json.dumps(selection))
        before = tree(self.root)
        held = self.cli("plan")["items"]["codex"]
        self.assertIn("startup", held["removal"])
        self.assertEqual(held["withdrawal"]["consumers"], ["method"])
        self.assertFalse(held["withdrawal"]["standalone"])
        self.assertIsNone(held["registration"]["after_apply"])
        self.assertIn("startup", self.change("remove", "codex", status=1)["blocked"]["codex"])
        self.assertEqual(tree(self.root), before)
        self.small_profile(codex=True)
        self.change("remove")
        self.assertEqual(adoption_state.read(self.client), original)

    def test_registration_cannot_extend_a_method_input_or_prevent_retirement(self):
        original = adoption_state.read(write(self.client, '{"hooks": {}}', 0o640))
        for role in ("startup", "decisions", "sources.local.path"):
            with self.subTest(role=role):
                inputs = ({"sources": {"local": {"path": adopt.CODEX, "revision": "1",
                                                 "sha256": sha(self.client)}}}
                          if role == "sources.local.path" else {role: adopt.CODEX})
                selection = {"version": 1, "templates": {}, "skills": {}, **inputs}
                write(self.selection, json.dumps(selection))
                reason = self.cli("plan")["items"]["codex"]["reason"]
                self.assertIn(role, reason)
                self.assertIn(adopt.CODEX, reason)
                self.assertIn("preview", reason)
                result = self.change(status=1)
                self.assertEqual(result["blocked"], {"codex": reason})
                self.assertTrue({"method", "profile", *adoption_state.EVENTS} <= result["results"].keys())
                self.assertEqual(self.cli("verify", status=1)["gaps"], {"codex": reason})
                self.assertNotIn("codex", json.loads((self.state / "state.json").read_bytes())["items"])
                self.assertTrue(adoption_state.same_file(original, adoption_state.read(self.client)))
                self.small_profile(codex=True)
                self.assertIn(role, self.cli("plan")["items"]["codex"]["reason"])
                self.change("apply", "codex", status=1)
                write(self.selection, json.dumps(selection))
                self.change("remove")
                self.assertFalse((self.state / "state.json").exists())
                self.assertTrue(adoption_state.same_file(original, adoption_state.read(self.client)))

    def test_reviewed_registration_can_also_supply_method_records(self):
        self.command["command"] = "local-check"
        original = adoption_state.read(write(self.client, json.dumps(self.definition), 0o640))
        write(self.selection, json.dumps({"version": 1, "templates": {}, "skills": {},
                                          "startup": adopt.CODEX, "decisions": adopt.CODEX}))
        self.change("apply", "license", "method", "profile", *adoption_state.EVENTS)
        self.reviews["reviewed"] = [{"source": "project", "role": "equivalent",
                                     "definition": self.definition["hooks"]["PreToolUse"][0],
                                     "profile": json.loads(self.profile.read_bytes())}]
        write(self.settings, json.dumps(self.reviews))
        proposed = self.cli("plan")["items"]["codex"]
        self.assertEqual(proposed["removal"], "unmanaged")
        self.assertEqual(proposed["registration"], {
            "prior_owner": "project", "manager": "project", "after_apply": "retain project content",
            "restore": None,
        })
        self.assertEqual(self.change()["results"]["codex"], "reused")
        verified = self.cli("verify")
        self.assertEqual(verified["status"], "prepared")
        installed = verified["items"]["codex"]
        self.assertEqual(installed["registration"], proposed["registration"])
        self.assertEqual(installed["withdrawal"]["consumers"], [])
        self.assertTrue(installed["withdrawal"]["standalone"])
        self.assertEqual(self.change()["results"]["codex"], "unchanged")
        self.assertEqual(self.change("remove")["results"]["codex"], "retain project content")
        self.assertTrue(adoption_state.same_file(original, adoption_state.read(self.client)))
        self.assertFalse((self.state / "state.json").exists())

    def interrupt_pair(self, operation, *, before_confirmation=False):
        # Stop after one real slot mutation or just before confirming both.
        script = """
import os, sys
from graphvon import adopt, adoption_state
"""
        if before_confirmation:
            script += """
def stop(journal, *, removing):
    os._exit(73)
adoption_state.Journal.finish_pair = stop
"""
        else:
            script += """
change = adoption_state._change
def stop(path, before, after, **options):
    result = change(path, before, after, **options)
    if path.parent.name == "hooks":
        os._exit(73)
    return result
adoption_state._change = stop
"""
        script += "sys.exit(adopt.main())"
        plan = self.cli("plan")
        key = "plan_id" if operation == "apply" else "removal_id"
        self.run_process([self.python, "-I", "-B", "-c", script, operation, "--bundle", str(self.bundle),
                          "--profile", str(self.selection), "--plan", plan[key], "--coordinated"], status=73)
        items = json.loads((self.state / "state.json").read_bytes())["items"]
        phase = "preparing" if operation == "apply" else "retiring"
        for event in adoption_state.EVENTS:
            self.assertEqual(items[event]["phase"], phase)
            present = operation == "apply" if before_confirmation else event == "pre-commit"
            self.assertEqual((self.hooks / event).is_file(), present)

    def assert_inactive(self):
        run = self.run_process(["git", "hook", "run", "pre-commit"])
        self.assertIn("inactive transition", run.stderr)

    def test_lone_commit_msg_enforces_after_unconfirmed_complete_pair(self):
        self.small_profile()
        self.interrupt_pair("apply", before_confirmation=True)
        first = self.hooks / "pre-commit"
        second = self.hooks / "commit-msg"
        self.assertTrue(first.is_file() and second.is_file())
        message = write(self.base / "message", "\n")
        preserved = {path: sha(path) for path in (second, message, self.profile, self.state / "state.json")}
        self.git("hook", "run", "commit-msg", "--", str(message), status=1)
        first.unlink()
        self.assertFalse(adoption_state.pending_git_transition(self.root, "commit-msg"))
        self.git("hook", "run", "commit-msg", "--", str(message), status=1)
        self.assertFalse(first.exists())
        self.assertEqual({path: sha(path) for path in preserved}, preserved)

    def test_interrupted_pair_resumes_then_enforces_with_missing_or_damaged_state(self):
        self.small_profile()
        self.git("hook", "run", "--ignore-missing", "pre-commit")
        self.interrupt_pair("apply")
        self.assert_inactive()
        first = self.hooks / "pre-commit"
        inode = first.stat().st_ino
        self.assertTrue(adoption_state.pending_git_transition(self.root, "pre-commit"))
        self.assertFalse(adoption_state.pending_git_transition(self.root, "commit-msg"))
        self.assertEqual(self.cli("verify", status=1)["items"]["pre-commit"]["transition"], "preparing")
        self.change()
        self.assertEqual(first.stat().st_ino, inode)
        self.git("hook", "run", "pre-commit")
        self.assertEqual((self.root / ".git/calls").read_text(), "pre-commit\n")
        (self.hooks / "commit-msg").unlink()
        journal = self.state / "state.json"
        self.git("hook", "run", "pre-commit", status=1)
        write(journal, "{}", 0o600)
        self.git("hook", "run", "pre-commit", status=1)
        journal.unlink()
        self.git("hook", "run", "pre-commit", status=1)

    def assert_profile_holds_withdrawal(self):
        before = tree(self.root)
        journal = self.state / "state.json"
        stamp = adoption_state.read(journal).stamp
        result = self.change("remove", status=1)
        self.assertIn("profile", result["blocked"])
        self.assertEqual(result["results"], {})
        self.assertEqual(tree(self.root), before)
        self.assertEqual(adoption_state.read(journal).stamp, stamp)

    def test_identical_profile_replacement_holds_entire_withdrawal(self):
        write(self.selection, json.dumps({"version": 1, "codex": False}))
        self.change()
        original = adoption_state.read(self.profile)
        other = self.base / "copy"
        shutil.copy2(self.profile, other)
        other.replace(self.profile)
        self.assertEqual(adoption_state.read(self.profile), original)
        self.assertFalse(adoption_state.same_file(adoption_state.read(self.profile), original))
        self.assert_profile_holds_withdrawal()
        for event in adoption_state.EVENTS:
            self.assertTrue((self.hooks / event).is_file())

    def test_missing_profile_holds_interrupted_withdrawal(self):
        self.small_profile()
        self.change()
        self.interrupt_pair("remove")
        self.profile.unlink()
        self.assert_profile_holds_withdrawal()
        self.assertTrue((self.hooks / "pre-commit").is_file())
        self.assertFalse((self.hooks / "commit-msg").exists())

    def test_pending_pair_requires_the_actual_prepared_instance(self):
        self.small_profile()
        self.interrupt_pair("apply")
        first = self.hooks / "pre-commit"
        original = first.read_bytes()
        self.assertTrue(adoption_state.pending_git_transition(self.root, "pre-commit"))
        self.assertFalse(adoption_state.pending_git_transition(self.root, "commit-msg"))
        first.chmod(0o700)
        self.assertFalse(adoption_state.pending_git_transition(self.root, "pre-commit"))
        first.chmod(0o755)
        first.write_bytes(original + b"# local change\n")
        self.assertFalse(adoption_state.pending_git_transition(self.root, "pre-commit"))
        first.write_bytes(original)
        if adoption_state.read(first).birth:
            self.assertTrue(adoption_state.pending_git_transition(self.root, "pre-commit"))
        replacement = self.base / "replacement"
        shutil.copy2(first, replacement)
        replacement.replace(first)
        self.assertFalse(adoption_state.pending_git_transition(self.root, "pre-commit"))
        self.change("apply", status=1)
        self.change("remove", status=1)
        self.assertEqual(first.read_bytes(), original)
        self.assertFalse((self.hooks / "commit-msg").exists())
        self.assertTrue(self.profile.exists())

    def assert_abandon_preserving_owner(self):
        other = write(self.hooks / "commit-msg", "#!/bin/sh\necho local >> .git/other\n", 0o755)
        previous = sha(other)
        self.assert_inactive()
        self.git("hook", "run", "commit-msg", "--", "message")
        result = self.change("remove", status=1)
        self.assertIn("commit-msg", result["blocked"])
        self.assertFalse((self.hooks / "pre-commit").exists())
        self.assertEqual(sha(other), previous)
        self.git("hook", "run", "commit-msg", "--", "message")
        self.assertEqual((self.root / ".git/other").read_text(), "local\nlocal\n")
        # The fixture owner resolves the conflict. Retry only finishes cleanup.
        other.rename(self.base / "saved")
        self.change("remove")
        self.assertFalse(self.profile.exists())
        self.assertFalse((self.state / "state.json").exists())
        self.assertEqual(sha(self.base / "saved"), previous)

    def test_interrupted_install_can_be_withdrawn_after_other_slot_changes(self):
        self.small_profile()
        self.interrupt_pair("apply")
        self.assertFalse((self.hooks / "commit-msg").exists())
        self.assert_abandon_preserving_owner()

    def test_interrupted_removal_can_continue_after_other_slot_changes(self):
        self.small_profile()
        self.change()
        self.git("hook", "run", "pre-commit")
        # The next desired mapping is not evidence that ownership changed.
        selection = json.loads(self.selection.read_text())
        selection["handlers"] = {"pre-commit": {"sha256": sha(self.hooks / "pre-commit")},
                                 "commit-msg": None}
        write(self.selection, json.dumps(selection))
        self.interrupt_pair("remove")
        self.assertFalse((self.hooks / "commit-msg").exists())
        self.assert_inactive()
        self.assert_abandon_preserving_owner()

    def test_missing_client_dependency_and_late_disappearance_do_not_break_git(self):
        self.small_profile(codex=True)
        dependency = self.package / "patches.py"
        original = dependency.read_bytes()
        dependency.unlink()
        pending = self.change(status=1)
        self.assertIn("patches.py", pending["blocked"]["codex"])
        self.assertFalse(self.client.exists())
        self.git("hook", "run", "pre-commit")
        write(dependency, original)
        plan = self.cli("plan")
        script = """
from pathlib import Path
import sys
from graphvon import adopt, adoption_state
save = adoption_state.Journal.save
def intervene(journal):
    save(journal)
    if "codex" in journal.entries:
        Path(adopt.__file__).with_name("patches.py").unlink(missing_ok=True)
adoption_state.Journal.save = intervene
sys.exit(adopt.main())
"""
        self.run_process([self.python, "-I", "-B", "-c", script, "apply", "--bundle", str(self.bundle),
                          "--profile", str(self.selection), "--codex-settings", str(self.settings),
                          "--plan", plan["plan_id"]], status=1)
        self.assertFalse(self.client.exists())
        self.assertIn("patches.py", self.cli("verify", status=1)["gaps"]["codex"])
        self.git("hook", "run", "pre-commit")
        write(dependency, original)
        self.change()
        self.assertTrue(self.client.exists())
        dependency.unlink()
        gaps = self.cli("verify", status=1)["gaps"]
        self.assertEqual(set(gaps), {"codex"})

    def test_active_settings_unknown_overlap_review_drift_and_reuse(self):
        self.small_profile(codex=True)
        self.settings.unlink()
        self.assertIn("--codex-settings", self.change(status=1)["blocked"]["codex"])
        self.assertFalse(self.client.exists())
        self.git("hook", "run", "pre-commit")
        profile = json.loads(self.profile.read_text())
        self.command["command"] = "local-check"
        write(self.user_hooks, json.dumps(self.definition))
        write(self.settings, json.dumps(self.reviews))
        self.assertIn("overlap", self.change(status=1)["blocked"]["codex"])
        self.reviews["reviewed"] = [{"source": "user", "profile": dict(profile, method_sha256="0"*64),
                                     "definition": self.definition["hooks"]["PreToolUse"][0],
                                     "role": "equivalent"}]
        write(self.settings, json.dumps(self.reviews))
        self.assertIn("overlap", self.cli("plan")["items"]["codex"]["reason"])
        self.reviews["reviewed"][0]["profile"] = profile
        self.command["timeout"] = 0
        write(self.user_hooks, json.dumps(self.definition))
        write(self.settings, json.dumps(self.reviews))
        self.assertIn("overlap", self.change(status=1)["blocked"]["codex"])
        self.command["timeout"] = 10
        write(self.user_hooks, json.dumps(self.definition))
        write(self.settings, json.dumps(self.reviews))
        original = sha(self.user_hooks)
        self.assertEqual(self.change()["results"]["codex"], "reused")
        self.assertEqual(self.cli("verify")["client"]["source"], "user")
        self.assertFalse(self.client.exists())
        self.change("remove")
        self.assertEqual(sha(self.user_hooks), original)

    def registration_plan(self):
        # Exercise the installed fixture's bindings with the real selection providers.
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        return adopt.Plan(self.root, self.bundle, runtime, self.selection, codex_settings=self.settings)

    def prepare_registration(self):
        self.enterContext(patch.dict(os.environ, self.environment, clear=True))
        self.small_profile(codex=True)
        self.change("apply", "license", "method", "profile", *adoption_state.EVENTS)
        return json.loads(self.profile.read_bytes())

    def test_independent_review_cannot_duplicate_the_rendered_or_reused_group(self):
        profile = self.prepare_registration()
        self.command["command"] = f"{shlex.quote(self.python)} -I -B -m graphvon.ai_docs"
        group = self.definition["hooks"]["PreToolUse"][0]
        project = dict(group, hooks=[self.command.copy()])
        self.command["async"] = False
        implicit_timeout = dict(group, hooks=[{"type": "command", "command": self.command["command"]}])
        labeled = dict(group, hooks=[dict(self.command, statusMessage="Checking documents")])
        for equivalent in (False, True):
            if equivalent:
                write(self.client, json.dumps({"hooks": {"PreToolUse": [project]}}), 0o640)
            for user in (project, group, implicit_timeout, labeled):
                with self.subTest(project_equivalent=equivalent, user=user):
                    settings = {"hooks": {"PreToolUse": [user]}}
                    write(self.user_hooks, json.dumps(settings))
                    review = {"source": "user", "role": "independent", "profile": profile, "definition": user}
                    self.reviews["reviewed"] = [review]
                    if equivalent:
                        self.reviews["reviewed"].append(
                            dict(review, source="project", role="equivalent", definition=project))
                    write(self.settings, json.dumps(self.reviews))
                    before = tree(self.root)
                    plan = self.registration_plan()
                    self.assertIn("overlap", plan.items["codex"].reason)
                    result = plan.change("apply", plan.plan_id, ["codex"], coordinated=True)
                    self.assertIn("codex", result["blocked"])
                    self.assertEqual(tree(self.root), before)
                    self.assertEqual(json.loads(self.user_hooks.read_bytes()), settings)

    def test_distinct_command_needs_an_exact_review_and_fresh_approval_even_for_defaults(self):
        profile = self.prepare_registration()
        managed = f"{shlex.quote(self.python)} -I -B -m graphvon.ai_docs"
        self.command["command"] = f"{shlex.quote(self.python)} -I -B -m project_check"
        groups = self.definition["hooks"]["PreToolUse"]
        groups.append(dict(groups[0], matcher="^other_tool$", hooks=[dict(self.command, command=managed)]))
        self.reviews["reviewed"] = [{"source": "user", "role": "independent", "profile": profile,
                                     "definition": groups[0]}]
        write(self.user_hooks, json.dumps(self.definition))
        write(self.settings, json.dumps(self.reviews))
        old = self.registration_plan()
        self.assertEqual(old.items["codex"].action, "create")
        before = tree(self.root)
        self.command["async"] = False
        write(self.user_hooks, json.dumps(self.definition))
        self.assertIn("overlap", self.registration_plan().items["codex"].reason)
        write(self.settings, json.dumps(self.reviews))
        fresh = self.registration_plan()
        with self.assertRaisesRegex(adopt.Refusal, "stale"):
            fresh.change("apply", old.plan_id, ["codex"])
        self.assertIn("codex", old.change("apply", old.plan_id, ["codex"])["blocked"])
        self.assertEqual(tree(self.root), before)
        self.assertEqual(fresh.change("apply", fresh.plan_id, ["codex"])["results"], {"codex": "applied"})
        installed, = json.loads(self.client.read_bytes())["hooks"]["PreToolUse"]
        self.assertEqual(installed["hooks"][0]["command"], managed)
        self.assertEqual(json.loads(self.user_hooks.read_bytes()), self.definition)

    def test_project_equivalent_keeps_its_owner_beside_reviewed_and_disjoint_checks(self):
        profile = self.prepare_registration()
        self.command["command"] = "project-check"
        group = self.definition["hooks"]["PreToolUse"][0]
        original = adoption_state.read(write(self.client, json.dumps(self.definition), 0o640))
        other = dict(group, hooks=[dict(self.command, command="independent-check")])
        team = write(self.base / "team.json", json.dumps({"hooks": {"PreToolUse": [other]}}))
        self.reviews["settings"]["team"] = str(team)
        self.reviews["reviewed"] = [
            {"source": "team", "role": "independent", "profile": profile, "definition": other},
            {"source": "project", "role": "equivalent", "profile": profile, "definition": group},
        ]
        write(self.settings, json.dumps(self.reviews))
        first = self.registration_plan()
        self.assertEqual(first.change("apply", first.plan_id, ["codex"])["results"], {"codex": "reused"})
        old = self.registration_plan()
        write(self.user_hooks, json.dumps({"hooks": {"PreToolUse": [dict(other, matcher="^other_tool$")]}}))
        before = tree(self.root)
        current = self.registration_plan()
        self.assertEqual(current.verify()["status"], "prepared")
        self.assertEqual(current.preview()["items"]["codex"]["registration"]["manager"], "project")
        self.assertNotEqual(current.plan_id, old.plan_id)
        self.assertIn("codex", old.change("remove", old.removal_id, ["codex"])["blocked"])
        self.assertEqual(current.change("apply", current.plan_id, ["codex"])["results"], {"codex": "unchanged"})
        self.assertEqual(tree(self.root), before)
        self.assertEqual(current.change("remove", current.removal_id, ["codex"])["results"],
                         {"codex": "retain project content"})
        self.assertTrue(adoption_state.same_file(original, adoption_state.read(self.client)))
        self.assertEqual(json.loads(team.read_bytes())["hooks"]["PreToolUse"], [other])

    def test_changing_which_group_is_equivalent_requires_reconciliation(self):
        profile = self.prepare_registration()
        groups = [dict(matcher="^apply_patch$", hooks=[dict(self.command, command=name)])
                  for name in ("first-check", "second-check")]
        write(self.client, json.dumps({"hooks": {"PreToolUse": groups}}))
        first, second = self.reviews["reviewed"] = [
            {"source": "project", "role": role, "profile": profile, "definition": group}
            for role, group in zip(("equivalent", "independent"), groups)
        ]
        write(self.settings, json.dumps(self.reviews))
        self.change("apply", "codex")
        before = tree(self.root)
        first["role"], second["role"] = second["role"], first["role"]
        write(self.settings, json.dumps(self.reviews))
        changed = self.registration_plan()
        self.assertIn("codex", changed.verify()["gaps"])
        for operation, approval in (("apply", changed.plan_id), ("remove", changed.removal_id)):
            self.assertIn("codex", changed.change(operation, approval, ["codex"], coordinated=True)["blocked"])
        self.assertEqual(tree(self.root), before)

    def test_earlier_inventory_choice_requires_an_exact_match(self):
        self.prepare_registration()
        original = adoption_state.read(write(self.client, '{"hooks": {}}', 0o640))
        self.change("apply", "codex")
        plan = self.registration_plan()
        entry = plan.journal.entries["codex"]
        # Reproduce the original version 2 choice independently of the new preview.
        earlier = {"action": "propose", "source": "project", "inputs_sha256": adopt.content_digest(
            [self.reviews, {"project": original.identity(), "user": None}])}
        entry.choice = adopt.content_digest([
            "codex", str(self.client), False, entry.dependencies, earlier, self.python,
            {key: plan.providers[key] for key in adopt.CLIENT_MODULES},
        ])
        plan.journal.save()
        before = tree(self.root)
        matched = self.registration_plan()
        self.assertEqual(matched.verify()["status"], "prepared")
        self.assertEqual(matched.change("apply", matched.plan_id, ["codex"])["results"], {"codex": "unchanged"})
        self.assertEqual(tree(self.root), before)
        write(self.user_hooks, '{"hooks": {}}')
        changed = self.registration_plan()
        self.assertIn("codex", changed.verify()["gaps"])
        self.assertIn("codex", changed.change("remove", changed.removal_id, ["codex"], coordinated=True)["blocked"])
        self.assertEqual(tree(self.root), before)
        self.user_hooks.unlink()
        self.assertEqual(self.change("remove", "codex")["results"], {"codex": "restore"})
        self.assertEqual(adoption_state.read(self.client), original)

    def test_fresh_disjoint_settings_allow_resume_and_repeat_without_replacing_the_extension(self):
        original = self.interrupt_tracked_extension(published=False)
        self.enterContext(patch.dict(os.environ, self.environment, clear=True))
        old = self.registration_plan()
        neighbor = {"matcher": "^other_tool$", "hooks": [{"type": "command", "command": "local-check"}]}
        write(self.user_hooks, json.dumps({"hooks": {"PreToolUse": [neighbor]}}))
        before = tree(self.root)
        resumed = self.registration_plan()
        self.assertEqual(resumed.items["codex"].action, "resume")
        for operation, approval in (("apply", old.plan_id), ("remove", old.removal_id)):
            with self.assertRaisesRegex(adopt.Refusal, "stale"):
                resumed.change(operation, approval, ["codex"], coordinated=True)
        self.assertIn("codex", old.change("apply", old.plan_id, ["codex"], coordinated=True)["blocked"])
        self.assertEqual(tree(self.root), before)
        self.assertEqual(resumed.change("apply", resumed.plan_id, ["codex"], coordinated=True)["status"], "done")
        installed = self.registration_plan()
        before = tree(self.root)
        team = write(self.base / "team.json", json.dumps({"hooks": {"PreToolUse": [
            dict(neighbor, matcher="^another_tool$")]}}))
        self.reviews["settings"]["team"] = str(team)
        write(self.settings, json.dumps(self.reviews))
        repeat = self.registration_plan()
        self.assertNotEqual(repeat.removal_id, installed.removal_id)
        self.assertIn("codex", installed.change("remove", installed.removal_id, ["codex"],
                                               coordinated=True)["blocked"])
        self.assertEqual(repeat.verify()["status"], "prepared")
        self.assertEqual(repeat.change("apply", repeat.plan_id, ["codex"])["results"], {"codex": "unchanged"})
        self.assertEqual(len(json.loads(self.client.read_bytes())["hooks"]["PreToolUse"]), 1)
        self.assertEqual(tree(self.root), before)
        self.assertEqual(repeat.change("remove", repeat.removal_id, ["codex"], coordinated=True)["results"],
                         {"codex": "restore"})
        self.assertEqual(adoption_state.read(self.client), original)
        self.assertEqual(json.loads(self.user_hooks.read_bytes())["hooks"]["PreToolUse"], [neighbor])

    def test_user_handler_change_holds_removal_before_intent_and_before_restore(self):
        profile = self.prepare_registration()
        original = adoption_state.read(write(self.client, b'{ "hooks": {}, "keep": true }\n', 0o640))
        self.command["command"] = "independent-check"
        write(self.user_hooks, json.dumps(self.definition))
        self.reviews["reviewed"] = [{"source": "user", "role": "independent", "profile": profile,
                                     "definition": self.definition["hooks"]["PreToolUse"][0]}]
        write(self.settings, json.dumps(self.reviews))
        self.assertEqual(self.change("apply", "codex")["results"], {"codex": "applied"})
        extension = adoption_state.read(self.client)
        before = tree(self.root)
        plan = self.registration_plan()
        changed = json.dumps(self.definition).replace("independent-check", "unknown-check")
        write(self.user_hooks, changed)
        refused = plan.change("remove", plan.removal_id, ["codex"], coordinated=True)
        self.assertIn("codex", refused["blocked"])
        self.assertEqual(tree(self.root), before)
        conflict = self.registration_plan()
        self.assertIn("overlap", conflict.items["codex"].reason)
        self.assertIsNone(conflict.preview()["items"]["codex"]["withdrawal"]["effect"])
        self.assertIn("codex", conflict.change("remove", conflict.removal_id, ["codex"],
                                              coordinated=True)["blocked"])
        self.assertEqual(tree(self.root), before)

        write(self.user_hooks, json.dumps(self.definition))
        pending = self.registration_plan()
        save = pending.journal.save

        def change_after_intent():
            save()
            if pending.journal.entries["codex"].phase == "removing":
                write(self.user_hooks, changed)

        with patch.object(pending.journal, "save", change_after_intent):
            result = pending.change("remove", pending.removal_id, ["codex"], coordinated=True)
        self.assertIn("codex", result["blocked"])
        self.assertTrue(adoption_state.same_file(extension, adoption_state.read(self.client)))
        self.assertEqual(self.user_hooks.read_text(), changed)
        record = self.registration_plan().journal.entries["codex"]
        self.assertEqual(record.phase, "removing")
        self.assertEqual(record.previous(), original)
        write(self.user_hooks, json.dumps(self.definition))
        retry = self.registration_plan()
        self.assertEqual(retry.change("remove", retry.removal_id, ["codex"], coordinated=True)["results"],
                         {"codex": "restore"})
        self.assertEqual(adoption_state.read(self.client), original)
        self.assertNotIn("codex", self.registration_plan().journal.entries)

    def test_preview_import_origin_and_missing_prerequisite(self):
        for directory in (self.root, self.base / "other"):
            write(directory / "graphvon/__init__.py", "raise AssertionError('shadow import')\n")
        before = tree(self.root)
        plan = self.cli("plan")
        self.assertTrue(plan["matching_installation"])
        self.assertEqual(plan["items"]["method"]["action"], "create")
        self.assertEqual(plan["method"]["held"], ["plan"])
        self.assertEqual(plan["method"]["decisions"]["story"]["holds"][0]["code"], "uncovered")
        self.assertEqual(plan["items"]["template:task"]["directories"], [".graphvon", ".graphvon/templates"])
        self.cli("apply", status=2)
        self.assertEqual(tree(self.root), before)
        self.assertFalse((self.base / "other/graphvon/__pycache__").exists())
        outside = self.base / "empty"
        outside.mkdir()
        self.assertIn("git init", self.cli("plan", cwd=outside, status=2)["reason"])
        self.assertEqual(tree(outside), {})
        self.assertIn("top level", self.cli("plan", cwd=self.root / "graphvon", status=2)["reason"])

    def test_full_setup_dispatch_observations_drift_and_retry(self):
        write(self.root / "graphvon/__init__.py", "raise AssertionError('local package')\n")
        result = self.change()
        self.assertEqual(result["results"]["codex"], "applied")
        profile = json.loads(self.profile.read_text())
        self.assertEqual(profile["method_sha256"], sha(self.method))
        self.assertEqual(len(profile["templates"]), 9)
        for event in ("pre-commit", "commit-msg"):
            hook = self.hooks / event
            self.assertEqual(profile["handlers"][event], {"path": str(hook), "sha256": sha(hook)})
            self.assertEqual(stat.S_IMODE(hook.stat().st_mode), 0o755)
        before = tree(self.root)
        for _ in range(2):
            self.assertEqual(set(self.change()["results"].values()), {"unchanged"})
        self.assertEqual(before, tree(self.root))
        self.git("hook", "run", "pre-commit")
        message = write(self.base / "message", "Explain the change\n")
        self.git("hook", "run", "commit-msg", "--", str(message))
        message.write_text("\n")
        self.git("hook", "run", "commit-msg", "--", str(message), status=1)
        self.assertEqual((self.root / ".git/calls").read_text().splitlines(),
                         ["pre-commit", "commit-msg", "commit-msg"])
        cmd = json.loads(self.client.read_text())["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertEqual(shlex.split(cmd), [self.python, "-I", "-B", "-m", "graphvon.ai_docs"])
        for data, expected in (("valid", "allowed"), ("invalid", "refused")):
            self.assertEqual(self.run_process(shlex.split(cmd), data=data).stdout.strip(), expected)
        self.assertFalse((self.root / "graphvon/__pycache__").exists())
        observation = self.cli("verify")
        self.assertEqual(observation["status"], "prepared")
        self.assertEqual(set(observation["execution"].values()), {"unobserved"})
        event = {"item": "commit-msg", "outcome": "refused", "example": "blank message"}
        report = write(self.base / "observations", json.dumps({
            "version": 1, "binding": observation["binding"], "events": [event],
        }))
        actual = self.cli("verify", "--observations", str(report))
        self.assertEqual(actual["execution"]["commit-msg"][0]["outcome"], "refused")
        self.assertEqual(actual["execution"]["codex"], "unobserved")
        (self.hooks / "pre-commit").unlink()
        self.assertTrue(self.cli("verify", status=1)["setup"])
        self.cli("verify", "--observations", str(report), status=2)
        self.change(status=1)
        self.assertFalse((self.hooks / "pre-commit").exists())

    def test_notice_requires_approval_and_survives_repeated_removal(self):
        project = write(self.root / "LICENSE", "Project terms\n", 0o640)
        before = tree(self.root)
        plan = self.cli("plan")
        self.assertEqual(plan["items"]["license"]["target"], ".graphvon/GRAPHVON-LICENSE")
        self.assertIn("license", plan["items"]["template:task"]["requires"])
        self.assertIn("license", self.change("apply", "template:task", status=1)["blocked"]["template:task"])
        self.assertEqual(tree(self.root), before)
        self.change("apply", "license", "template:task")
        self.assertEqual(adoption_state.read(self.notice), adoption_state.read(self.bundle / "LICENSE"))
        stamp = self.notice.stat().st_ino
        self.change("apply", "template:guide")
        self.change("remove", "license", status=1)
        result = self.change("remove")
        self.assertEqual(result["results"]["license"], "retain Graphvon notice")
        self.change("remove")
        self.assertFalse(self.task.exists())
        self.assertEqual(self.change("apply", "license", "template:task")["results"]["license"], "reused")
        self.change("remove")
        self.assertEqual(self.notice.stat().st_ino, stamp)
        self.assertEqual(adoption_state.read(project), adoption_state.File(b"Project terms\n", 0o640))

    def test_notice_collision_and_unrelated_reuse(self):
        write(self.notice, "Other notice")
        write(self.method, METHOD)
        result = self.change("apply", "method", "license", "template:task", status=1)
        self.assertEqual(result["results"], {"method": "reused"})
        self.assertEqual(self.notice.read_text(), "Other notice")
        self.assertFalse(self.task.exists())
        write(self.selection, json.dumps({"version": 1, "templates": {}, "skills": {},
                                          "handlers": {}, "codex": False}))
        self.assertNotIn("license", self.cli("plan")["items"])
        self.change()
        self.change("remove")
        for path in (".graphvon/GRAPHVON-LICENSE", ".graphvon/GRAPHVON-LICENSE/other"):
            write(self.selection, json.dumps({"version": 1, "templates": {"task": path}}))
            self.cli("plan", status=2)
        self.assertEqual(self.notice.read_text(), "Other notice")

    def test_missing_project_license_is_reserved_even_with_valid_notice(self):
        write(self.selection, json.dumps({"version": 1, "templates": {"task": "LICENSE"}}))
        result = self.change("apply", "license", "template:task", status=1)
        self.assertEqual(result["results"], {"license": "applied"})
        self.assertIn("reserved", result["blocked"]["template:task"])
        self.assertFalse((self.root / "LICENSE").exists())
        self.assertEqual(adoption_state.read(self.notice), adoption_state.read(self.bundle / "LICENSE"))

    def test_additional_or_missing_notices_require_review_before_supply(self):
        write(self.method, METHOD)
        write(self.bundle / "templates/NOTICE", "Supplemental conditions")
        self.inventory()
        path = self.bundle / "manifest.json"
        manifest = json.loads(path.read_bytes())
        manifest["notices"]["templates"].append("templates/NOTICE")
        write(path, json.dumps(manifest))
        result = self.change("apply", "license", "method", "template:task", status=1)
        self.assertEqual(result["results"], {"method": "reused"})
        self.assertIn("additional", result["blocked"]["license"])
        self.assertFalse(self.task.exists() or self.notice.exists())
        self.assertEqual(list(json.loads((self.state / "state.json").read_bytes())["items"]), ["method"])
        self.change("remove")
        del manifest["notices"]
        write(path, json.dumps(manifest))
        self.change("apply", "license", "template:task", status=1)
        self.assertFalse(self.task.exists() or self.notice.exists())

    def test_both_notices_require_inventory_entries_and_matching_files(self):
        for path in (self.bundle / "LICENSE", self.python_notice):
            with self.subTest(path=path):
                original = path.read_bytes()
                path.unlink()
                with self.assertRaisesRegex(adopt.Refusal, "supplier bytes"):
                    adopt.Bundle(self.bundle).check_notices()
                self.inventory()
                write(path, original)
                with self.assertRaisesRegex(adopt.Refusal, "supplier entry"):
                    adopt.Bundle(self.bundle).check_notices()
                self.inventory()

    def test_reinventoried_notices_require_scope_and_exact_python_terms(self):
        terms = self.python_notice.read_bytes()
        scope = b"Fixture scope\n\n"
        for root, python in (
            (scope + b"Different terms.\n", terms),
            (b" \n\n" + terms, terms),
            (b"Fixture scope\n" + terms, terms),
            (scope + terms + b"\n", terms),
            (scope + terms + b"\n\n" + terms, terms),
            (scope, b""),
            (scope + b" \n", b" \n"),
        ):
            with self.subTest(root=root, python=python):
                write(self.bundle / "LICENSE", root)
                write(self.python_notice, python)
                self.inventory()
                with self.assertRaisesRegex(adopt.Refusal, "Root LICENSE"):
                    adopt.Bundle(self.bundle).check_notices()

    def test_missing_python_notice_blocks_supply_but_preserves_project_reuse(self):
        write(self.method, METHOD)
        self.python_notice.unlink()
        result = self.change("apply", "license", "method", "template:task", status=1)
        self.assertEqual(result["results"], {"method": "reused"})
        self.assertEqual(set(result["blocked"]), {"license", "template:task"})
        self.assertEqual(self.method.read_bytes(), METHOD)
        self.assertFalse(self.notice.exists() or self.task.exists())

    def test_notice_disappearing_after_plan_blocks_initial_and_dependent_apply(self):
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        terms = self.python_notice.read_bytes()
        plan = adopt.Plan(self.root, self.bundle, runtime)
        self.python_notice.unlink()
        result = plan.change("apply", plan.plan_id, ["license"])
        self.assertIn("license", result["blocked"])
        self.assertFalse(self.notice.exists())

        write(self.python_notice, terms)
        self.change("apply", "license", "template:task")
        plan = adopt.Plan(self.root, self.bundle, runtime)
        before = tree(self.root)
        self.python_notice.unlink()
        keys = ["license", "template:task", "template:guide"]
        result = plan.change("apply", plan.plan_id, keys)
        self.assertEqual(set(result["blocked"]), set(keys))
        self.assertEqual(tree(self.root), before)

    def test_notice_disappearing_after_plan_preserves_handoff_claims_until_retry(self):
        self.change("apply", "license", "template:task")
        self.git("add", "--", str(self.task))
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        terms = self.python_notice.read_bytes()
        for key, effect in (("template:task", "hand off to project"), ("license", "retain Graphvon notice")):
            plan = adopt.Plan(self.root, self.bundle, runtime)
            self.assertEqual(plan.items[key].removal(), effect)
            before = tree(self.root)
            self.python_notice.unlink()
            result = plan.change("remove", plan.removal_id, [key])
            self.assertIn(key, result["blocked"])
            self.assertEqual(tree(self.root), before)
            write(self.python_notice, terms)
            self.assertEqual(self.change("remove", key)["results"][key], effect)
        self.assertTrue(self.task.is_file() and self.notice.is_file())

    def test_restricted_checkout_reuses_static_copies_and_hands_off_new_template(self):
        skill = ".agents/skills/graphvon-adopt/SKILL.md"
        copies = {
            self.method: ("docs/method/base.toml", 0o600),
            self.notice: ("LICENSE", 0o640),
            self.task: ("templates/task.md", 0o600),
            self.root / skill: (skill, 0o640),
        }
        for path, (source, mode) in copies.items():
            write(path, (self.bundle / source).read_bytes(), mode)
        self.git("add", "--", *map(str, copies))
        before = {path: adoption_state.read(path) for path in copies}
        plan = self.cli("plan")
        self.assertTrue(plan["method"]["sources"]["local"]["observed"])
        paths = {"method": self.method, "license": self.notice,
                 "template:task": self.task, "skill:graphvon-adopt": self.root / skill}
        for key in paths:
            self.assertEqual(plan["items"][key]["action"], "reuse")
        self.change()
        verified = self.cli("verify")
        for key, path in paths.items():
            item = verified["items"][key]
            self.assertEqual(item["supplied"]["mode"], 0o644)
            self.assertEqual(item["installed"]["mode"], before[path].mode)
            self.assertEqual(item["installed"], item["local"])
        self.assertEqual(set(self.change()["results"].values()), {"unchanged"})
        guide = self.task.with_name("guide.md")
        self.git("add", "--", str(guide))
        removed = self.change("remove")
        self.assertEqual(removed["results"]["template:guide"], "hand off to project")
        self.assertEqual(removed["results"]["license"], "retain Graphvon notice")
        self.change("remove")
        self.assertEqual({path: adoption_state.read(path) for path in copies}, before)
        self.assertEqual(adoption_state.read(guide), adoption_state.read(self.bundle / "templates/guide.md"))

    def test_restricted_notice_preserves_exact_mode_after_approval(self):
        write(self.notice, (self.bundle / "LICENSE").read_bytes(), 0o600)
        preview = self.cli("plan")
        self.notice.chmod(0o640)
        self.cli("apply", "--plan", preview["plan_id"], status=2)
        self.change("apply", "license")
        self.notice.chmod(0o600)
        self.change("apply", "license", "template:task", status=1)
        self.change("remove", status=1)
        self.assertFalse(self.task.exists())
        self.assertEqual(adoption_state.read(self.notice).mode, 0o600)
        self.assertIn("license", self.cli("verify", status=1)["gaps"])

    def test_executable_or_different_static_copy_is_not_implicitly_reused(self):
        write(self.notice, (self.bundle / "LICENSE").read_bytes(), 0o700)
        write(self.task, b"different", 0o600)
        plan = self.cli("plan")
        for key in ("license", "template:task"):
            self.assertEqual(plan["items"][key]["action"], "conflict")
        self.assertIn("Occupied", plan["items"]["template:task"]["reason"])

    def test_notice_interruption_drift_and_reconciliation(self):
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        plan = adopt.Plan(self.root, self.bundle, runtime)
        change = adoption_state._change

        def interrupt(path, old, new, **options):
            observed = change(path, old, new, **options)
            if path == self.notice:
                raise InterruptedError
            return observed

        with patch.object(adoption_state, "_change", interrupt):
            result = plan.change("apply", plan.plan_id, ["license", "template:task"])
        self.assertIn("license", result["blocked"])
        stamp = self.notice.stat().st_ino
        self.assertFalse(self.task.exists())
        self.assertEqual(self.cli("plan")["items"]["license"]["action"], "reconcile")
        self.change("apply", "template:task", status=1)
        self.change("apply", "license", "template:task")
        self.assertEqual(self.notice.stat().st_ino, stamp)
        self.notice.unlink()
        self.change("apply", "template:guide", status=1)
        write(self.notice, "local edit")
        self.change("apply", "license", "template:guide", status=1)
        self.change("remove", status=1)
        self.assertEqual(self.notice.read_text(), "local edit")
        self.assertFalse(self.task.with_name("guide.md").exists())
        self.assertIn("license", self.cli("verify", status=1)["gaps"])

    def test_tracked_handoff_preserves_notice_and_permits_a_fresh_revision(self):
        self.change()
        skill = self.root / ".agents/skills/graphvon-adopt/SKILL.md"
        files = (self.method, self.task, skill, self.notice)
        self.git("add", "--", *map(str, files))
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "Adopt project materials")
        head = self.git("rev-parse", "HEAD")
        for path in files:
            committed = self.git("show", "HEAD:" + path.relative_to(self.root).as_posix())
            self.assertEqual(committed.encode(), path.read_bytes())
        self.assertEqual(self.notice.read_bytes(), (self.bundle / "LICENSE").read_bytes())
        preserved = {p: adoption_state.read(p) for p in (*files, self.root / ".git/index")}
        self.assertIn("dependent", self.change("remove", "method", status=1)["blocked"]["method"])
        old = self.cli("plan")
        self.change("remove", "codex")
        self.cli("remove", "--plan", old["removal_id"], status=2)
        result = self.change("remove")
        for key in ("method", "template:task", "skill:graphvon-adopt"):
            self.assertEqual(result["results"][key], "hand off to project")
        self.change("remove")
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual({p: adoption_state.read(p) for p in preserved}, preserved)
        self.assertFalse((self.state / "state.json").exists())
        prior = self.cli("plan")
        self.method.write_bytes(METHOD.replace(b"Identify the reader.", b"Identify the user."))
        self.cli("apply", "--plan", prior["plan_id"], status=2)
        self.assertEqual(self.change()["results"]["method"], "reused")
        self.assertEqual(self.cli("verify")["items"]["method"]["owner"], "project")
        self.assertEqual(json.loads(self.profile.read_text())["method_sha256"], sha(self.method))

    def test_untracked_notice_survives_handoff_and_repeated_removal(self):
        self.small_profile()
        self.change()
        self.git("add", "--", str(self.method))
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "Record the local method")
        self.assertEqual(self.git("ls-files", "--", str(self.notice)), "")
        self.assertEqual(self.change("remove")["results"]["method"], "hand off to project")
        self.change("remove")
        self.assertEqual(self.method.read_bytes(), METHOD)
        self.assertEqual(adoption_state.read(self.notice), adoption_state.read(self.bundle / "LICENSE"))

    def test_new_registration_predicts_deletion_without_a_prior_file(self):
        self.small_profile(codex=True)
        before = tree(self.root)
        proposed = self.cli("plan")["items"]["codex"]
        self.assertEqual(tree(self.root), before)
        self.assertEqual(proposed["action"], "create")
        self.assertEqual(proposed["removal"], "unmanaged")
        self.assertEqual(proposed["registration"], {
            "prior_owner": None, "manager": "graphvon", "after_apply": "delete", "restore": None,
        })
        self.assertFalse(proposed["withdrawal"]["standalone"])
        self.change()
        installed = self.cli("plan")["items"]["codex"]
        self.assertEqual(installed["registration"], proposed["registration"])
        self.assertEqual(installed["removal"], "delete")
        self.assertTrue(installed["withdrawal"]["standalone"])
        self.assertTrue(self.client.is_file())
        self.assertEqual(self.change("remove", "codex")["results"], {"codex": "delete"})
        self.assertFalse(self.client.exists())
        self.assertTrue(self.profile.is_file())

    def test_extension_predicts_exact_restore_and_rejects_stale_approval(self):
        self.small_profile(codex=True)
        original = write(self.client, b'{  "unrelated" : "preserve this setting", "hooks": {} }\n', 0o640)
        prior = adoption_state.read(original)
        before = tree(self.root)
        plan = self.cli("plan")
        item = plan["items"]["codex"]
        self.assertEqual(tree(self.root), before)
        self.assertEqual(item["action"], "extend registration")
        self.assertEqual(item["owner"], "project")
        self.assertEqual(item["removal"], "unmanaged")
        self.assertEqual(item["registration"], {
            "prior_owner": "project", "manager": "graphvon", "after_apply": "restore",
            "restore": {"sha256": sha(original), "mode": 0o640},
        })
        original.chmod(0o600)
        changed = tree(self.root)
        self.cli("apply", "--plan", plan["plan_id"], "--coordinated", status=2)
        self.assertEqual(tree(self.root), changed)
        original.chmod(prior.mode)
        self.change()
        self.assertEqual(json.loads(original.read_bytes())["unrelated"], "preserve this setting")
        before = tree(self.root)
        installed = self.cli("plan")
        recorded = installed["items"]["codex"]
        self.assertEqual(recorded["owner"], "graphvon")
        self.assertEqual(recorded["registration"], item["registration"])
        self.assertEqual(recorded["removal"], "restore")
        self.assertTrue(recorded["withdrawal"]["standalone"])
        self.assertNotEqual(recorded["local"], recorded["registration"]["restore"])
        for preview in (plan, installed, self.cli("verify")):
            self.assertNotIn("preserve this setting", json.dumps(preview))
            self.assertNotIn(base64.b64encode(prior.data).decode(), json.dumps(preview))
        self.assertEqual(self.change()["results"]["codex"], "unchanged")
        self.assertEqual(tree(self.root), before)
        self.assertEqual(self.change("remove")["results"]["codex"], "restore")
        self.assertEqual(adoption_state.read(original), prior)

    def test_occupied_and_edited_settings_have_no_predicted_write(self):
        self.small_profile(codex=True)
        write(self.client, json.dumps(self.definition))
        before = tree(self.root)
        occupied = self.cli("plan")["items"]["codex"]
        self.assertIn("overlap", occupied["reason"])
        self.assertEqual(occupied["registration"], {
            "prior_owner": "project", "manager": None, "after_apply": None, "restore": None,
        })
        self.change("apply", "codex", status=1)
        self.assertEqual(tree(self.root), before)
        write(self.client, '{"hooks": {}}', 0o640)
        self.change()
        old = self.cli("plan")
        write(self.client, '{"local": "keep"}', 0o600)
        before = tree(self.root)
        self.cli("remove", "--plan", old["removal_id"], "--only", "codex", "--coordinated", status=2)
        edited = self.cli("plan")["items"]["codex"]
        self.assertEqual(edited["removal"], "retain local change")
        self.assertIsNone(edited["registration"]["after_apply"])
        self.assertIsNone(edited["withdrawal"]["effect"])
        self.assertFalse(edited["withdrawal"]["standalone"])
        self.change("remove", "codex", status=1)
        self.assertEqual(tree(self.root), before)

    def test_committed_extension_preserves_prior_binding_and_consumers(self):
        self.small_profile(codex=True)
        write(self.client, '{"hooks": {}}', 0o640)
        self.change()
        self.git("add", "--", str(self.client))
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "Record project registration")
        before = tree(self.root)
        tracked = self.cli("plan")["items"]["codex"]
        self.assertEqual(tracked["removal"], "reconcile tracked registration")
        self.assertIsNone(tracked["registration"]["after_apply"])
        self.assertIsNone(tracked["withdrawal"]["effect"])
        for _ in range(2):
            result = self.change("remove", status=1)
            self.assertIn("Codex hook owner", result["blocked"]["codex"])
            self.assertIn("method", result["blocked"])
            self.assertEqual(tree(self.root), before)

    def interrupt_tracked_extension(self, *, published):
        self.small_profile(codex=True)
        original = adoption_state.read(write(self.client, '{"hooks": {}}', 0o640))
        self.git("add", "--", adopt.CODEX)
        self.change("apply", "license", "method", "profile", *adoption_state.EVENTS)
        plan = self.cli("plan")
        script = """
import os, sys
from pathlib import Path
from graphvon import adopt, adoption_state
published = sys.argv.pop(1) == "after"
change = adoption_state._change
def stop(path, before, after, **options):
    if path == Path.cwd() / adopt.CODEX:
        if published:
            change(path, before, after, **options)
        os._exit(73)
    return change(path, before, after, **options)
adoption_state._change = stop
sys.exit(adopt.main())
"""
        self.run_process([self.python, "-I", "-B", "-c", script, "after" if published else "before",
                          "apply", "--bundle", str(self.bundle), "--profile", str(self.selection),
                          "--codex-settings", str(self.settings), "--plan", plan["plan_id"],
                          "--only", "codex", "--coordinated"], status=73)
        return original

    def test_pending_extension_requires_git_to_still_record_the_original(self):
        original = self.interrupt_tracked_extension(published=False)
        journal = self.state / "state.json"
        intent = adoption_state.read(journal)
        old = self.cli("plan")
        self.assertEqual(old["items"]["codex"]["action"], "resume")
        # Change the index after loading the approved plan, before the writer rechecks it.
        script = """
import json, subprocess, sys
from pathlib import Path
from graphvon import adopt
plan = adopt.Plan(Path.cwd(), Path(sys.argv[1]), adopt.Runtime.selected(), Path(sys.argv[2]),
                  codex_settings=Path(sys.argv[3]))
subprocess.run(["git", "update-index", "--chmod=+x", "--", adopt.CODEX], check=True)
print(json.dumps(plan.change("apply", sys.argv[4], ["codex"], coordinated=True)))
"""
        late = self.run_process([self.python, "-I", "-B", "-c", script, str(self.bundle),
                                 str(self.selection), str(self.settings), old["plan_id"]])
        self.assertIn("index", json.loads(late.stdout)["blocked"]["codex"])
        before = tree(self.root)
        flags = ("--only", "codex", "--coordinated")
        self.cli("apply", "--plan", old["plan_id"], *flags, status=2)
        fresh = self.cli("plan")
        item = fresh["items"]["codex"]
        self.assertEqual(item["recovery"], "pending installation")
        self.assertEqual(item["action"], "conflict")
        self.assertIn("index", item["reason"])
        self.assertIsNone(item["registration"]["after_apply"])
        result = self.cli("apply", "--plan", fresh["plan_id"], *flags, status=1)
        self.assertEqual(result["blocked"], {"codex": item["reason"]})
        self.assertEqual(result["results"], {})
        self.assertEqual(self.change("apply", "method")["results"], {"method": "unchanged"})
        self.assertEqual(tree(self.root), before)
        self.assertTrue(adoption_state.same_file(original, adoption_state.read(self.client)))
        self.assertTrue(adoption_state.same_file(intent, adoption_state.read(journal)))

        self.git("update-index", "--chmod=-x", "--", adopt.CODEX)
        retry = self.cli("plan")
        self.assertEqual(retry["items"]["codex"]["action"], "resume")
        self.assertEqual(retry["items"]["codex"]["registration"]["restore"], original.identity())
        self.cli("apply", "--plan", retry["plan_id"], *flags)
        self.assertNotEqual(adoption_state.read(self.client), original)
        self.assertEqual(self.change("remove")["results"]["codex"], "restore")
        self.assertEqual(adoption_state.read(self.client), original)

    def test_published_extension_can_be_confirmed_without_replacing_tracked_settings(self):
        original = self.interrupt_tracked_extension(published=True)
        published = adoption_state.read(self.client)
        self.assertNotEqual(published, original)
        self.git("add", "--", adopt.CODEX)
        item = self.cli("plan")["items"]["codex"]
        self.assertEqual(item["action"], "reconcile")
        self.assertEqual(item["removal"], "reconcile tracked registration")
        self.change("apply", "codex")
        self.assertEqual(self.change("apply", "codex")["results"], {"codex": "unchanged"})
        self.change("remove", "codex", status=1)
        self.assertTrue(adoption_state.same_file(published, adoption_state.read(self.client)))

    def test_git_recording_only_the_prior_registration_allows_restore(self):
        self.small_profile(codex=True)
        original = write(self.client, '{"hooks": {}}', 0o640)
        self.git("add", "--", str(original))
        before = adoption_state.read(original)
        plan = self.cli("plan")
        expected = plan["items"]["codex"]["registration"]
        self.assertEqual(expected["restore"], before.identity())
        self.git("update-index", "--chmod=+x", "--", adopt.CODEX)
        conflict = tree(self.root)
        self.cli("apply", "--plan", plan["plan_id"], "--coordinated", status=2)
        held = self.cli("plan")["items"]["codex"]
        self.assertIn("index", held["reason"])
        self.assertIsNone(held["registration"]["after_apply"])
        self.change("apply", "codex", status=1)
        self.assertEqual(tree(self.root), conflict)
        self.git("update-index", "--chmod=-x", "--", adopt.CODEX)
        self.change()
        self.assertNotEqual(adoption_state.read(original), before)
        self.assertEqual(self.cli("plan")["items"]["codex"]["registration"], expected)
        self.change("remove")
        self.assertEqual(adoption_state.read(original), before)

    def test_index_edit_mode_change_and_tracked_registration_hold_claims(self):
        self.change()
        self.git("add", "--", str(self.method), str(self.client), str(self.task))
        self.change("remove", status=1)
        self.assertIn("codex", json.loads((self.state / "state.json").read_bytes())["items"])
        self.git("rm", "--cached", "--", str(self.client))
        self.task.chmod(0o600)
        preview = self.cli("plan")
        self.method.write_bytes(METHOD + b"# staged edit\n")
        self.git("add", "--", str(self.method))
        self.method.write_bytes(METHOD)
        self.cli("remove", "--plan", preview["removal_id"], status=2)
        result = self.change("remove", status=1)
        self.assertTrue({"method", "template:task", "license"} <= result["blocked"].keys())
        self.assertEqual(self.method.read_bytes(), METHOD)
        self.assertTrue(self.notice.is_file())

    def test_independent_action_while_provider_unapproved_missing_or_stale(self):
        result = self.change("apply", "license", "template:task", "pre-commit", status=1)
        self.assertIn("pre-commit", result["blocked"])
        self.assertTrue(self.task.exists())
        self.assertFalse(self.method.exists())
        self.assertFalse(self.profile.exists())
        provider = self.package / "git_docs.py"
        provider.unlink()
        self.change(status=1)
        self.assertTrue(self.method.exists())
        self.assertFalse((self.hooks / "pre-commit").exists())
        write(provider, "raise AssertionError('stale provider')")
        self.change(status=1)
        self.assertFalse(self.profile.exists())
        self.assertFalse(self.client.exists())

    def test_projected_profile_is_checked_before_any_requested_setup_write(self):
        from graphvon import git_docs

        self.small_profile()
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        before = tree(self.root)
        with patch.object(adopt, "_procedure", return_value={}):
            plan = adopt.Plan(self.root, self.bundle, runtime, self.selection)
            profile = plan.items["profile"]
            data = json.loads(profile.proposed.data)
            git_docs.validate_profile(data, self.root)
            data["documents"] = [{"path": "README.md", "headings": ["API_KEY"]}]
            profile.proposed = adoption_state.File(json.dumps(data).encode(), 0o600)
            result = plan.change("apply", plan.plan_id)
        self.assertIn("documents[0].headings[0]", result["blocked"]["profile"])
        self.assertEqual(result["results"], {})
        self.assertEqual(tree(self.root), before)

    def test_required_import_failure_after_preview_holds_setup_but_allows_guide(self):
        write(self.selection, json.dumps({"version": 1, "codex": False, "skills": {},
                                          "templates": {"guide": "guide.md"}}))
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        before = tree(self.root)
        with patch.object(adopt, "_procedure", return_value={}):
            plan = adopt.Plan(self.root, self.bundle, runtime, self.selection)
            with patch.dict(sys.modules, {"yaml": None}):
                result = plan.change("apply", plan.plan_id)
                self.assertEqual(result["results"], {})
                self.assertIn("PyYAML", result["blocked"]["profile"])
                self.assertEqual(tree(self.root), before)
                self.assertIn("PyYAML", " ".join(plan.verify()["setup"]))
                partial = plan.change("apply", plan.plan_id, ["license", "template:guide"])
        self.assertEqual(partial["status"], "done")
        self.assertTrue(self.notice.is_file() and (self.root / "guide.md").is_file())
        self.assertFalse(self.method.exists() or self.profile.exists())

    def test_project_mapping_verified_hook_and_restore_previous_client_setting(self):
        source = write(self.root / "practice.toml", METHOD)
        local = write(self.root / "source.md", "Reviewed revision")
        form = write(self.root / "forms/story.md", "Existing form")
        startup = write(self.root / "start.md", "Existing instructions")
        decisions = write(self.root / "decisions.md", "Existing decision")
        push = write(self.hooks / "pre-push", "#!/bin/sh\nexit 0\n", 0o755)
        owner = write(self.hooks / "pre-commit", "#!/bin/sh\necho old >> .git/old\n", 0o755)
        self.command["command"] = "graphvon-preflight"
        old = json.dumps(self.definition, indent=2) + "\n"
        write(self.client, old, 0o640)
        write(self.selection, json.dumps({
            "version": 1, "method": source.name,
            "sources": {"local": {"path": local.name, "sha256": sha(local), "revision": "1"}},
            "decisions": decisions.name, "startup": startup.name,
            "templates": {"task": "forms/story.md", "guide": "forms/guide.md"},
            "documents": [{"path": "README.md", "headings": ["Install"], "action": "warn"}],
            "message": {"required_sections": ["Why"], "subject_required": True},
            "handlers": {"pre-commit": {"sha256": sha(owner)}, "commit-msg": None},
        }))
        self.git("add", "practice.toml", "forms/story.md")
        form.write_text("Local edit")
        index = self.root / ".git/index"
        preserved = {p: sha(p) for p in (index, form, push, owner, source, local, decisions, startup)}
        unknown = self.change(status=1)
        self.assertIn("codex", unknown["blocked"])
        self.assertEqual(self.client.read_text(), old)
        self.assertFalse(self.method.exists())
        self.assertTrue((self.root / "forms/guide.md").exists())
        profile = json.loads(self.profile.read_bytes())
        self.assertEqual(profile["method"], source.name)
        self.assertEqual(profile["records"]["startup"]["sha256"], sha(startup))
        self.assertEqual(profile["message"]["required_sections"], ["Why"])
        self.reviews["reviewed"] = [{"source": "project", "profile": profile, "role": "independent",
                                     "definition": self.definition["hooks"]["PreToolUse"][0]}]
        write(self.settings, json.dumps(self.reviews))
        self.change()
        self.assertEqual(len(json.loads(self.client.read_text())["hooks"]["PreToolUse"]), 2)
        self.change()
        self.git("hook", "run", "pre-commit")
        self.assertEqual((self.root / ".git/old").read_text(), "old\n")
        self.change("remove")
        self.change("remove")
        self.assertEqual(self.client.read_text(), old)
        self.assertEqual(stat.S_IMODE(self.client.stat().st_mode), 0o640)
        self.assertEqual({p: sha(p) for p in preserved}, preserved)
        self.assertFalse(self.profile.exists())
        self.assertFalse((self.root / "forms/guide.md").exists())

    def test_configured_path_and_occupied_hook_keep_their_owner(self):
        owner = write(self.root / "hooks/pre-commit", "#!/bin/sh\necho owner >> .git/owner\n", 0o755)
        self.environment.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.hooksPath",
                                GIT_CONFIG_VALUE_0="hooks")
        before = sha(self.root / ".git/config")
        self.assertTrue(self.cli("plan")["configured_hooks"])
        self.change("apply", "license", "template:task", "pre-commit", status=1)
        self.git("hook", "run", "pre-commit")
        self.assertEqual((self.root / ".git/owner").read_text(), "owner\n")
        self.assertTrue(owner.is_file())
        self.assertEqual(sha(self.root / ".git/config"), before)
        self.assertFalse((self.hooks / "pre-commit").exists())
        self.assertFalse((owner.parent / "commit-msg").exists())
        self.assertTrue(self.task.exists())

    def test_stale_preview_new_release_local_edit_and_removal(self):
        preview = self.cli("plan")
        write(self.method, METHOD)
        self.cli("apply", "--plan", preview["plan_id"], status=2)
        self.assertFalse(self.state.exists())
        self.change("apply", "license", "method", "template:task", "template:guide")
        self.task.write_bytes(b"local work")
        self.assertEqual(self.cli("plan")["items"]["template:task"]["comparison"], "local edit")
        self.change("apply", "template:task", status=1)
        before = tree(self.root)
        write(self.bundle / "templates/task.md", "new candidate")
        self.inventory("b")
        plan = self.cli("plan")
        task = plan["items"]["template:task"]
        self.assertEqual(task["comparison"], "conflicting changes")
        self.assertNotEqual(task["supplied"], task["proposed"])
        self.assertEqual(tree(self.root), before)
        self.change("apply", "template:task", status=1)
        self.change("apply", "template:site", status=1)
        self.assertFalse(self.task.with_name("site.md").exists())
        self.assertEqual(tree(self.root), before)
        write(self.bundle / "templates/task.md", "task.md\n")
        self.inventory()
        self.change("remove", status=1)
        self.change("remove", status=1)
        self.assertEqual(self.task.read_bytes(), b"local work")
        self.assertTrue(self.method.exists())
        self.assertFalse(self.task.with_name("guide.md").exists())
        self.assertEqual(list(json.loads((self.state / "state.json").read_bytes())["items"]), ["license", "template:task"])

    def test_remaining_hook_consumer_and_missing_ownership(self):
        write(self.selection, json.dumps({"version": 1, "templates": {}, "skills": {}, "codex": False}))
        self.change()
        before = tree(self.root)
        partial = self.change("remove", "pre-commit", status=1)
        self.assertIn("pair", partial["blocked"]["pre-commit"])
        self.assertEqual(tree(self.root), before)
        self.git("hook", "run", "pre-commit")
        (self.state / "state.json").unlink()
        lost = tree(self.root)
        result = self.change("remove", status=1)
        self.assertIn("ownership", result["blocked"]["profile"])
        self.assertEqual(tree(self.root), lost)

    def test_selected_method_missing_corrupt_inventory_links_and_unknown_owner(self):
        write(self.selection, '{"version":1,"method":"rules.toml"}')
        self.change("apply", "license", "method", "template:task", status=1)
        self.assertFalse(self.method.exists())
        self.assertTrue(self.task.is_file())
        self.selection.unlink()
        write(self.profile, "{}")
        self.method.symlink_to(self.base / "unrelated")
        plan = self.cli("plan")
        self.assertEqual(plan["items"]["method"]["action"], "unknown")
        self.assertEqual(plan["items"]["profile"]["action"], "conflict")
        self.assertFalse((self.base / "unrelated").exists())
        manifest = self.bundle / "manifest.json"
        contents = json.loads(manifest.read_text())
        contents["files"].append(contents["files"][0])
        write(manifest, json.dumps(contents))
        self.cli("plan", status=2)
        self.assertEqual(self.profile.read_text(), "{}")

    def test_interrupted_install_reconciles_once_and_keeps_competing_edit(self):
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        first = adopt.Plan(self.root, self.bundle, runtime)
        guide = self.task.with_name("guide.md")
        change = adoption_state._change

        def interrupted(path, old, new, **options):
            observed = change(path, old, new, **options)
            if path == guide:
                raise InterruptedError
            return observed

        keys = ["license", "template:guide", "template:task", "template:site"]
        with patch.object(adoption_state, "_change", interrupted):
            self.assertEqual(first.change("apply", first.plan_id, keys)["status"], "incomplete")
        self.assertFalse(self.task.exists())
        inode = guide.stat().st_ino
        write(self.task, "pending local edit")
        result = self.cli("verify", status=1)
        self.assertEqual(result["items"]["template:guide"]["action"], "reconcile")
        self.change("apply", *keys, status=1)
        self.assertEqual(guide.stat().st_ino, inode)
        self.assertEqual(self.task.read_text(), "pending local edit")
        self.assertTrue(guide.with_name("site.md").is_file())

    def test_named_creation_on_git_and_project_destinations(self):
        write(self.selection, json.dumps({
            "version": 1, "handlers": {}, "skills": {}, "codex": False,
            "templates": {"task": "forms/task.md", "guide": "forms/guide.md"},
        }))
        existing = write(self.root / "forms/task.md", "Local task\n", 0o640)
        guide = existing.with_name("guide.md")
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        real_open, real_link = os.open, os.link

        def open_file(path, flags, *args, **kwargs):
            if hasattr(os, "O_TMPFILE") and flags & os.O_TMPFILE == os.O_TMPFILE:
                private = os.path.samefile(self.state, kwargs["dir_fd"])
                if private in forced:
                    raise OSError(errno.EOPNOTSUPP, "unnamed file unsupported")
            return real_open(path, flags, *args, **kwargs)

        def publish(source, destination, **options):
            if not source.startswith("/proc/"):
                named.add(destination)
            real_link(source, destination, **options)

        for forced in ({True}, {False}, {False, True}):
            named = set()
            with (self.subTest(named_on=forced), patch.object(os, "open", open_file),
                  patch.object(os, "link", publish), patch.object(adopt, "_procedure", return_value={})):
                before = tree(self.root)
                plan = adopt.Plan(self.root, self.bundle, runtime, self.selection)
                self.assertEqual(tree(self.root), before)
                self.assertEqual(plan.change("apply", plan.plan_id)["status"], "done")
                if True in forced:
                    self.assertIn("state.json", named)
                if False in forced:
                    self.assertIn("guide.md", named)
                self.assertEqual(guide.read_bytes(), (self.bundle / "templates/guide.md").read_bytes())
                installed = tree(self.root)
                repeat = adopt.Plan(self.root, self.bundle, runtime, self.selection)
                self.assertEqual(set(repeat.change("apply", repeat.plan_id)["results"].values()), {"unchanged"})
                self.assertEqual(tree(self.root), installed)
                self.assertEqual(repeat.change("remove", repeat.removal_id, coordinated=True)["status"], "done")
                self.assertFalse(guide.exists())
                self.assertEqual(adoption_state.read(existing), adoption_state.File(b"Local task\n", 0o640))
                self.assertTrue(self.notice.exists())
                self.assertFalse(list(self.root.rglob(".adopt-*")))

    def test_publication_errors_identify_location_stage_and_uncertainty(self):
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        plan = adopt.Plan(self.root, self.bundle, runtime)
        with patch.object(os, "link", side_effect=OSError(errno.EOPNOTSUPP, "unsupported")) as link:
            result = plan.change("apply", plan.plan_id, ["license"])
        self.assertEqual(link.call_count, 1)
        self.assertRegex(result["blocked"]["license"], r"Git recovery record state.json .*link unsupported")
        self.assertFalse((self.state / "state.json").exists())
        self.change("apply", "license")
        plan = adopt.Plan(self.root, self.bundle, runtime)
        with patch.object(os, "link", side_effect=OSError(errno.EIO, "unknown")) as link:
            result = plan.change("apply", plan.plan_id, ["template:task"])
        self.assertEqual(link.call_count, 1)
        self.assertRegex(result["blocked"]["template:task"], r"Project .*task.md .*link outcome unknown")
        self.assertFalse(self.task.exists())

    def test_foreign_first_journal_residue_holds_read_only_preview(self):
        extra = write(self.state / ".adopt-unrelated", "other owner", 0o600)
        before = tree(self.root)
        for operation in ("plan", "verify"):
            result = self.cli(operation, status=2)
            self.assertIn("Git recovery record state.json", result["reason"])
            self.assertIn("owner", result["reason"])
        self.assertEqual(tree(self.root), before)
        self.assertEqual(extra.read_bytes(), b"other owner")

    def test_matching_insertion_after_intent_never_grants_removal(self):
        self.change("apply", "license")
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        plan = adopt.Plan(self.root, self.bundle, runtime)
        save = plan.journal.save
        key = "template:task"

        def insert():
            save()
            if key in plan.journal.entries and not self.task.exists():
                write(self.task, (self.bundle / "templates/task.md").read_bytes())

        with patch.object(plan.journal, "save", insert):
            self.assertIn(key, plan.change("apply", plan.plan_id, [key])["blocked"])
        self.assert_unowned(key, self.task)

    def assert_unowned(self, key, path):
        item = self.cli("plan")["items"][key]
        self.assertEqual(item["owner"], "unresolved")
        self.assertEqual(item["removal"], "reconcile ownership")
        self.assertEqual(item["recovery"], "unconfirmed ownership")
        before = tree(self.root)
        for action in ("remove", "apply", "remove"):
            self.assertIn(key, self.change(action, key, status=1)["blocked"])
        self.assertEqual(tree(self.root), before)
        self.assertTrue(path.is_file())

    def test_matching_replacement_after_confirmation_and_after_interruption(self):
        self.change("apply", "license", "template:task")
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        plan = adopt.Plan(self.root, self.bundle, runtime)
        guide = self.task.with_name("guide.md")
        change = adoption_state._change

        def interrupt(path, *args, **options):
            observed = change(path, *args, **options)
            if path == guide:
                raise InterruptedError
            return observed

        with patch.object(adoption_state, "_change", interrupt):
            self.assertIn("template:guide", plan.change("apply", plan.plan_id, ["template:guide"])["blocked"])
        for key, path in (("template:task", self.task), ("template:guide", guide)):
            old = self.cli("plan")
            pending = adopt.Plan(self.root, self.bundle, runtime)
            copy = self.base / "copy"
            shutil.copy2(path, copy)
            if path == guide:
                copy.replace(path)
            else:
                # Allow immediate inode reuse, with the original mode and mtime.
                path.unlink()
                shutil.copy2(copy, path)
            new = self.cli("plan")
            self.assertNotEqual(old["plan_id"], new["plan_id"])
            self.assertNotEqual(old["removal_id"], new["removal_id"])
            self.cli("remove", "--plan", old["removal_id"], "--coordinated", "--only", key, status=2)
            self.assertIn(key, pending.change("remove", pending.removal_id, [key], coordinated=True)["blocked"])
            self.assert_unowned(key, path)
        self.git("add", "--", str(self.task))
        self.assert_unowned("template:task", self.task)

    def test_coordinated_extension_and_identical_registration_replacement(self):
        self.small_profile(codex=True)
        write(self.client, '{"hooks": {}}', 0o640)
        before = adoption_state.read(self.client)
        plan = self.cli("plan")
        blocked = self.cli("apply", "--plan", plan["plan_id"], status=1)["blocked"]
        self.assertIn("--coordinated", blocked["codex"])
        self.assertEqual(adoption_state.read(self.client), before)
        self.change()
        plan = self.cli("plan")
        blocked = self.cli("remove", "--plan", plan["removal_id"], "--only", "codex", status=1)["blocked"]
        self.assertIn("--coordinated", blocked["codex"])
        copy = self.base / "same"
        shutil.copy2(self.client, copy)
        copy.replace(self.client)
        before = tree(self.root)
        replaced = self.cli("plan")["items"]["codex"]
        self.assertEqual(replaced["removal"], "reconcile ownership")
        self.assertIsNone(replaced["registration"]["after_apply"])
        self.assertIsNone(replaced["withdrawal"]["effect"])
        blocked = self.change("remove", status=1)["blocked"]
        self.assertTrue({"codex", "profile", "method"} <= blocked.keys())
        self.assertEqual(tree(self.root), before)

    def test_late_withdrawal_edit_and_competing_writer_are_held(self):
        self.change("apply", "license", "template:task")
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        plan = adopt.Plan(self.root, self.bundle, runtime)
        key = "template:task"
        self.assertIn("--coordinated", plan.change("remove", plan.removal_id, [key])["blocked"][key])
        save = plan.journal.save

        def edit():
            save()
            if plan.journal.entries[key].phase == "removing":
                with self.assertRaisesRegex(adopt.Refusal, "in progress"), adoption_state.writer(self.root / ".git"):
                    self.fail("second writer entered")
                self.task.write_bytes(b"late independent edit")

        with patch.object(plan.journal, "save", edit):
            result = plan.change("remove", plan.removal_id, [key], coordinated=True)
        self.assertIn(key, result["blocked"])
        self.assertEqual(self.task.read_bytes(), b"late independent edit")
        self.change("remove", key, status=1)
        self.assertEqual(self.task.read_bytes(), b"late independent edit")

    def test_changed_rule_or_provider_during_activation(self):
        # The two preceding writes are real. Alter an input at the boundary
        # between durable intent and the first Git hook becoming executable.
        write(self.selection, json.dumps({"version": 1, "templates": {}, "skills": {}, "codex": False}))
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        provider = SimpleNamespace(ADOPTION_TRANSITION_VERSION=1, validate_profile=lambda profile, root: None)
        with (patch.object(adopt, "_procedure", return_value={}),
              patch.dict(sys.modules, {"graphvon.git_docs": provider})):
            plan = adopt.Plan(self.root, self.bundle, runtime, self.selection)
            save = plan.journal.save

            def change_rule():
                save()
                if "profile" in plan.journal.entries and self.profile.exists():
                    self.method.write_bytes(METHOD + b"# changed\n")

            with patch.object(plan.journal, "save", change_rule):
                result = plan.change("apply", plan.plan_id)
        self.assertIn("pre-commit", result["blocked"])
        self.assertFalse((self.hooks / "pre-commit").exists())
        self.method.write_bytes(METHOD)
        write(self.package / "git_docs.py", "raise AssertionError('wrong provider')\n")
        self.change(status=1)
        self.assertFalse((self.hooks / "pre-commit").exists())
        self.assertFalse((self.hooks / "commit-msg").exists())


if __name__ == "__main__":
    unittest.main()
