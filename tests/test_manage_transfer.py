"""Offline group transfer through the installed entry, preserving two independent selections."""

from dataclasses import asdict
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import test_obtain as entry


PREVIOUS = "0.6.2a5"
TARGET = "0.6.2a6"
THIRD_INPUT = os.environ.get("GRAPHVON_TEST_062A3_ARCHIVE")
FOURTH_INPUT = os.environ.get("GRAPHVON_TEST_062A4_ARCHIVE")
PREVIOUS_INPUT = os.environ.get("GRAPHVON_TEST_062A5_ARCHIVE")



class ManagedTransferTests(unittest.TestCase):
    git = entry.ObtainTests.git
    supply_release = entry.ObtainTests.supply_release
    install_preview = entry.EarlierObtainTests.install_preview

    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="graphvon-managed-transfer-")
        self.addCleanup(scratch.cleanup)
        self.base = Path(scratch.name).resolve()
        self.home = self.base / "user"
        self.storage = self.home / ".local/share/graphvon/releases"
        self.supply = self.base / "supply"
        self.caller = self.base / "operator"
        tools = self.base / "tools"
        for folder in (self.home, self.supply, self.caller, tools):
            folder.mkdir(mode=0o700)
        (self.caller / "keep.txt").write_text("The operator has no installation here.\n")
        self.caller_before = entry.snapshot(self.caller)
        for command in ("git", "uv"):
            (tools / command).symlink_to(shutil.which(command))
        if wheel := os.environ.get("GRAPHVON_TEST_PYYAML_WHEEL"):
            shutil.copyfile(wheel, self.supply / Path(wheel).name)
            cache = str(self.base / "cache")
        else:
            cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()
        self.env = {
            "HOME": str(self.home), "CODEX_HOME": str(self.home / ".codex"), "PATH": str(tools),
            "UV_CACHE_DIR": cache, "UV_OFFLINE": "1", "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1",
            "LC_ALL": "C", "TMPDIR": str(self.base), "PYTHONDONTWRITEBYTECODE": "1",
        }
        self.policies = {"accounts": "Purpose", "reports": "Impact"}
        self.roots = {name: self.base / name for name in self.policies}
        self.initial = {}
        self.original = {}
        self.labels = {}
        self.expected = {}
        self.manifests = {}

    def command(self, root, *argv, status=0, reply=None):
        result = subprocess.run(argv, cwd=root, env=self.env, input=reply, text=True,
                                stdin=subprocess.DEVNULL if reply is None else None,
                                capture_output=True, timeout=300)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result

    def install_entry(self, version, fixture):
        self.preview = fixture
        record = self.supply_release(fixture)
        release = entry.obtain.Release.select(fixture[0], version, True)
        self.expected[version] = asdict(release)
        bundle, python = self.install_preview(self.base / version, version)
        self.manifests[version] = bundle.sha
        return python.with_name("graphvon-obtain"), record

    def original_entry(self, version=PREVIOUS):
        metadata, files, archive = entry.original_fixture(version)
        published = json.loads(entry.original_record(version).read_bytes())
        self.assertEqual(entry.obtain.Release.select(published, version, True),
                         entry.obtain.Release.select(metadata, version, True))
        tool, record = self.install_entry(version, (published, files, archive))
        manifests = {"0.6.2a3": entry.ALPHA3_MANIFEST, "0.6.2a4": entry.ALPHA4_MANIFEST,
                     "0.6.2a5": entry.ALPHA5_MANIFEST}
        self.assertEqual(self.manifests[version], manifests[version])
        return tool, record

    def prepare_projects(self, origin=PREVIOUS, destination=TARGET):
        self.origin = origin
        self.destination = destination
        tool, record = self.original_entry(origin)
        for name, root in self.roots.items():
            self.git(self.base, "init", "-q", "--template=", str(root))
            marker = root / "keep.txt"
            marker.write_text(f"Independent work in {name}\n")
            selection = self.base / f"{name}.json"
            selection.write_text(json.dumps({
                **entry.obtain.GIT_ONLY,
                "message": {"subject_required": True, "required_sections": [self.policies[name]]},
            }))
            prior = set(self.storage.iterdir()) if self.storage.exists() else set()
            first = self.command(root, tool, "--preview", origin, "--profile", selection,
                                 "--record", record, "--offline", self.supply, "--apply", reply="apply\n", status=1)
            self.assertIn("Missing from the staged tree", first.stderr)
            initial, = set(self.storage.iterdir()) - prior
            self.initial[name] = initial
            self.git(root, "add", "--", ".graphvon")
            self.labels[name] = {path: entry.obtain.read(path) for path in (
                marker, selection, root / ".git/index", root / ".git/HEAD", initial / "selection.json",
            )}
            self.assertEqual((initial / "selection.json").read_bytes(), selection.read_bytes())
            self.original[name] = entry.snapshot(initial)
        self.assertEqual(len(set(self.initial.values())), len(self.roots))
        self.verify_projects(origin)

    def verify_projects(self, version):
        for name, root in self.roots.items():
            with self.subTest(project=name, version=version):
                initial = self.initial[name]
                choice = entry.obtain._Choice.load(initial)
                self.assertEqual(choice.active, "initial" if version == self.origin else self.destination)
                self.assertIsNone(choice.pending)
                self.assertIsNone(choice.preparing)
                self.assertIsNone(choice.staging)
                choice.check()
                home = choice.home(choice.active)
                self.assertEqual(entry.obtain._record(home, "pin.json")["release"], self.expected[version])
                self.assertEqual(entry.build.sha256((home / "bundle/manifest.json").read_bytes()),
                                 self.manifests[version])
                self.assertEqual((home / "selection.json").read_bytes(), (initial / "selection.json").read_bytes())
                journal = json.loads((root / ".git/graphvon/adoption/state.json").read_bytes())
                self.assertNotIn("release_change", journal)
                self.assertEqual(journal["items"].keys(), {"license", "method", "profile", *entry.obtain.EVENTS})
                for row in journal["items"].values():
                    self.assertEqual((row["version"], row["release"], row["phase"]),
                                     (version, self.manifests[version], "installed"))
                for event in entry.obtain.EVENTS:
                    self.assertIn(str(home / "venv/bin/python"), (root / ".git/hooks" / event).read_text())
                self.assertIn("pre-commit: passed", self.git(root, "hook", "run", "pre-commit").stderr)
                message = self.base / "message"
                for owner, section in self.policies.items():
                    message.write_text(f"Review this change\n\n{section}: Keep the requested result\n")
                    check = self.git(root, "hook", "run", "commit-msg", "--", str(message), status=int(owner != name))
                    if owner == name:
                        self.assertIn("commit-msg: passed", check.stderr)
                    else:
                        self.assertIn(f"Missing commit section '{self.policies[name]}'", check.stderr)
                for path, prior in self.labels[name].items():
                    self.assertTrue(entry.obtain.same_file(entry.obtain.read(path), prior), path)
                self.assertEqual(entry.snapshot(initial), self.original[name])
        self.assertEqual(entry.snapshot(self.caller), self.caller_before)

    def manage(self, *options, root=None, status=0):
        result = self.command(root or self.caller, self.operator, "manage", *options, status=status)
        return json.loads(result.stdout)

    def verify_status(self, version, *, root=None):
        # A successful selection switch cannot establish automatic client coverage.
        selection = ("--here",) if root else ("--group", "demo")
        report = self.manage("status", *selection, root=root, status=1)
        self.assertCountEqual([row["name"] for row in report["projects"]], self.roots)
        for row in report["projects"]:
            self.assertEqual(row["status"], "partial", row)
            self.assertEqual((row["installation"], row["version"], row["recorded_version"], row["preview"]),
                             ("pinned", version, version, True))
            self.assertIn("requirements", row["pending"])
            for event in entry.obtain.EVENTS:
                role = row["components"][event]
                self.assertEqual(role["version"], version)
                self.assertTrue(role["matches_target"])
                self.assertFalse(role["observed"])

    def transfer(self, version, *supply):
        before = {root: entry.snapshot(root) for root in self.roots.values()}
        plan = self.manage("plan", "--group", "demo", "--preview", version, "--strict", *supply)
        self.assertEqual(plan["status"], "ready", plan)
        self.assertCountEqual([(p["name"], p["status"]) for p in plan["projects"]],
                              [(name, "ready") for name in self.roots])
        self.assertEqual({root: entry.snapshot(root) for root in self.roots.values()}, before)
        result = self.manage("apply", plan["plan_id"], "--coordinated")
        self.assertEqual(result["plan_id"], plan["plan_id"])
        self.assertEqual(result["status"], "complete", result)
        self.assertCountEqual([(p["name"], p["status"], p["scope"]) for p in result["projects"]],
                              [(name, "updated", "selection") for name in self.roots])
        self.verify_status(version)
        self.verify_projects(version)
        for initial in self.initial.values():
            choice = entry.obtain._Choice.load(initial)
            self.assertEqual(choice.pins.keys(), {"initial", self.destination})
            for key in choice.pins:
                choice.check_pin(key)
        return plan["plan_id"]

    @unittest.skipUnless(PREVIOUS_INPUT, "Supply the published fifth Alpha")
    def test_group_round_trip_uses_each_checkout_pin_and_policy(self):
        self.prepare_projects()
        self.operator, target = self.install_entry(TARGET, entry.fixture(TARGET, True))
        self.group_round_trip(target)

    @unittest.skipUnless(THIRD_INPUT and FOURTH_INPUT, "Supply the published third and fourth Alphas")
    def test_published_alpha4_manager_returns_each_checkout_to_its_original_alpha3(self):
        self.prepare_projects("0.6.2a3", "0.6.2a4")
        self.operator, target = self.original_entry(self.destination)
        self.group_round_trip(target)

    @unittest.skipUnless(FOURTH_INPUT and PREVIOUS_INPUT, "Supply the published fourth and fifth Alphas")
    def test_published_alpha5_manager_returns_each_checkout_to_its_original_alpha4(self):
        self.prepare_projects("0.6.2a4", "0.6.2a5")
        self.operator, target = self.original_entry(self.destination)
        self.group_round_trip(target)

    def group_round_trip(self, target):
        for name, root in self.roots.items():
            self.manage("register", name, "--group", "demo", "--allow", "status",
                        "--allow", "update", "--channel", "preview", root=root)
        forward = self.transfer(self.destination, "--record", target, "--offline", self.supply)
        retained = [initial.with_suffix(".versions") / self.destination for initial in self.initial.values()]
        saved = [entry.snapshot(home) for home in retained]
        self.supply.rename(self.base / "unavailable")
        self.env["UV_CACHE_DIR"] = str(self.base / "unused-cache")
        back = self.transfer(self.origin)
        self.assertNotEqual(back, forward)
        self.assertEqual([entry.snapshot(home) for home in retained], saved)
        self.assertFalse((self.base / "unused-cache").exists())

    def direct_plan(self):
        source, record = self.original_entry()
        self.operator, target = self.install_entry(TARGET, entry.fixture(TARGET, True))
        root = self.roots["accounts"]
        self.git(self.base, "init", "-q", "--template=", str(root))
        profile = self.base / "direct.json"
        profile.write_text(json.dumps({
            **entry.obtain.GIT_ONLY,
            "message": {"subject_required": True, "required_sections": ["Purpose"]},
        }))
        python = source.with_name("python")
        bundle = self.base / PREVIOUS / "bundle"
        client = (python, "-I", "-B", "-m", "graphvon.adopt")
        arguments = ("--bundle", bundle, "--profile", profile)
        review = json.loads(self.command(root, *client, "plan", *arguments).stdout)
        result = self.command(root, *client, "apply", *arguments, "--plan", review["plan_id"], "--coordinated")
        self.assertEqual(json.loads(result.stdout)["status"], "done")
        self.git(root, "add", "--", ".graphvon")
        self.assertEqual(json.loads(self.command(root, *client, "verify", *arguments).stdout)["status"], "prepared")
        self.assertFalse(self.storage.exists())
        self.manage("register", "accounts", "--allow", "update", "--allow", "status", "--channel", "preview",
                    "--from-bundle", bundle, "--from-record", record, "--from-python", python,
                    "--profile", profile, root=root)
        before = entry.snapshot(root)
        # Each process creates a new disposable manual pin and selection copy.
        # Their lifetime must not change which original inputs were reviewed.
        plan = self.manage("plan", "--name", "accounts", "--preview", TARGET,
                           "--record", target, "--offline", self.supply)
        self.assertEqual(plan["status"], "ready", plan)
        row, = plan["projects"]
        self.assertEqual((row["name"], row["source"], row["release"]),
                         ("accounts", PREVIOUS, self.expected[TARGET]))
        self.assertEqual(entry.snapshot(root), before)
        self.assertFalse(self.storage.exists())
        return root, profile, plan["plan_id"]

    @unittest.skipUnless(PREVIOUS_INPUT, "Supply the published fifth Alpha")
    def test_direct_origin_survives_separate_preview_and_apply(self):
        root, profile, plan = self.direct_plan()
        manual = self.base / PREVIOUS
        before = entry.snapshot(manual)
        selected = entry.obtain.read(profile)
        applied = self.manage("apply", plan, "--coordinated")
        self.assertEqual(applied["status"], "complete", applied)
        row, = applied["projects"]
        self.assertEqual((row["name"], row["status"], row["scope"], row["release"]),
                         ("accounts", "updated", "selection", self.expected[TARGET]))
        initial, = [path.parent for path in self.storage.glob("*/pin.json")]
        choice = entry.obtain._Choice.load(initial)
        self.assertEqual((choice.active, choice.pending), (TARGET, None))
        self.assertEqual(choice.pins.keys(), {"initial", TARGET})
        choice.check_pin("initial")
        choice.check_pin(TARGET)
        original = entry.obtain._pinned(initial, -1)
        self.assertEqual((original.python, original.bundle), (manual / "venv/bin/python", manual / "bundle"))
        self.assertEqual(asdict(original.release), self.expected[PREVIOUS])
        current = choice.home(TARGET)
        self.assertEqual(entry.obtain._record(current, "pin.json")["release"], self.expected[TARGET])
        self.assertEqual((current / "selection.json").read_bytes(), selected.data)
        self.assertTrue(entry.obtain.same_file(selected, entry.obtain.read(profile)))
        self.assertEqual(entry.snapshot(manual), before)
        journal = json.loads((root / ".git/graphvon/adoption/state.json").read_bytes())
        self.assertNotIn("release_change", journal)
        self.assertEqual(journal["items"].keys(), {"license", "method", "profile", *entry.obtain.EVENTS})
        for item in journal["items"].values():
            self.assertEqual((item["release"], item["phase"]), (self.manifests[TARGET], "installed"))
        self.assertIn("pre-commit: passed", self.git(root, "hook", "run", "pre-commit").stderr)

    @unittest.skipUnless(PREVIOUS_INPUT, "Supply the published fifth Alpha")
    def test_changed_direct_profile_cannot_inherit_the_previous_plan(self):
        root, profile, plan = self.direct_plan()
        old = entry.obtain.read(profile)
        replacement = self.base / "same-content.json"
        replacement.write_bytes(old.data)
        replacement.chmod(old.mode)
        replacement.replace(profile)
        self.assertFalse(entry.obtain.same_file(old, entry.obtain.read(profile)))
        before = entry.snapshot(root), entry.snapshot(self.base / PREVIOUS)
        held = self.manage("apply", plan, "--coordinated", status=1)
        self.assertEqual(held["status"], "held", held)
        row, = held["projects"]
        self.assertEqual((row["name"], row["status"]), ("accounts", "held"))
        self.assertEqual((entry.snapshot(root), entry.snapshot(self.base / PREVIOUS)), before)
        self.assertFalse(self.storage.exists())

    @unittest.skipUnless(PREVIOUS_INPUT, "Supply the published fifth Alpha")
    def test_local_resume_confirms_activation_after_lost_reply_without_supply(self):
        self.roots = {"accounts": self.roots["accounts"]}
        root = self.roots["accounts"]
        self.prepare_projects()
        self.operator, target = self.install_entry(TARGET, entry.fixture(TARGET, True))
        self.manage("register", "accounts", "--allow", "status", "--allow", "update",
                    "--channel", "preview", root=root)
        # No selector. Resolve the current root, including on a new process.
        plan = self.manage("plan", "--preview", TARGET, "--record", target,
                           "--offline", self.supply, root=root)
        self.assertEqual(plan["status"], "ready", plan)
        planned, = plan["projects"]
        self.assertEqual((planned["name"], planned["source"], planned["release"]),
                         ("accounts", PREVIOUS, self.expected[TARGET]))
        # Let the real worker exit successfully. Only its reply to the
        # catalogue owner is lost. Keep the true result on the test channel.
        lost = """
import json, sys
from unittest.mock import patch
from graphvon import manage, manage_transfer
invoke = manage_transfer._invoke
answers = []
def lose_reply(*args, **kwargs):
    result = invoke(*args, **kwargs)
    if result["status"] == "updated":
        answers.append(result)
        return {"status": "unknown", "reason": "Lost response after activation."}
    return result
with patch.object(manage_transfer, "_invoke", lose_reply):
    code = manage.main()
print(json.dumps(answers), file=sys.stderr)
raise SystemExit(code)
"""
        reply = self.command(root, self.operator.with_name("python"), "-I", "-B", "-c", lost,
                             "apply", plan["plan_id"], "--coordinated", status=1)
        actual, = json.loads(reply.stderr)
        self.assertEqual((actual["status"], actual["release"]), ("updated", self.expected[TARGET]))
        report = json.loads(reply.stdout)
        self.assertEqual(report["status"], "partial", report)
        self.assertEqual(report["projects"][0]["status"], "unknown")
        self.assertEqual(self.manage("show", plan["plan_id"], root=root), report)
        self.verify_projects(TARGET)
        self.verify_status(TARGET, root=root)
        self.supply.rename(self.base / "unavailable")
        target.rename(self.base / "unavailable-record")
        self.env["UV_CACHE_DIR"] = str(self.base / "unused-cache")
        before = entry.snapshot(root), entry.snapshot(self.storage)
        resumed = self.manage("resume", plan["plan_id"], "--coordinated", root=root)
        self.assertEqual((resumed["plan_id"], resumed["status"]), (plan["plan_id"], "complete"))
        current, = resumed["projects"]
        self.assertEqual((current["name"], current["status"], current["scope"], current["release"]),
                         ("accounts", "current", "selection", self.expected[TARGET]))
        self.assertEqual((entry.snapshot(root), entry.snapshot(self.storage)), before)
        self.assertFalse((self.base / "unused-cache").exists())
        self.assertEqual(self.manage("show", plan["plan_id"], root=root), resumed)
        self.verify_projects(TARGET)
