"""Recover a published installation while an independent Git executor serves two projects."""

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import test_push_upgrade as push
finally:
    del sys.path[0]


entry = push.entry
TARGET = "0.6.2a5"


@push.published
class SharedPinRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.candidate = entry.fixture(push.CURRENT, True)

    def setUp(self):
        case = self.case = push.PushUpgradeTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.candidate = self.candidate
        self.operator = case.client(push.CURRENT)
        self.executor = case.client(push.PRIOR)
        self.profile = case.base / "selection.json"
        self.profile.write_text(json.dumps(entry.obtain.GIT_ONLY))
        self.peer, self.inactive = case.base / "peer", case.base / "inactive"
        for root in (self.peer, self.inactive):
            case.git(case.root, "worktree", "add", "--orphan", "--quiet", str(root))
        self.locations = {}
        self.homes = {}
        for root in (case.root, self.peer):
            self.locations[root] = Path(case.git(root, "rev-parse", "--absolute-git-dir").stdout.strip())
            prior = set(case.storage.glob("*/pin.json"))
            result = subprocess.run(
                [self.executor, "-IB", "-m", "graphvon.obtain", *case.target(push.PRIOR),
                 "--profile", self.profile, "--shared-python", self.executor,
                 "--shared-owner", "--coordinated", "--apply"],
                cwd=root, env=case.env, input="apply\n", text=True, capture_output=True, timeout=300,
            )
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("Missing from the staged", result.stderr)
            case.git(root, "add", "--", ".graphvon")
            pin, = set(case.storage.glob("*/pin.json")) - prior
            self.homes[root] = pin.parent
        case.initial = self.homes[case.root]
        self.neighbor = entry.snapshot(self.homes[self.peer])
        self.untouched = entry.snapshot(self.inactive)
        (case.root / "project.txt").write_text("Keep the current work\n")
        self.original = entry.snapshot(case.initial)
        python = case.initial / "venv/bin/python"
        request = dict(version=1, checkout=str(case.root), policy=str(case.policy), intent="create")
        response = case.command(python, "-IB", "-m", "graphvon.push_check", "install", data=json.dumps(request))
        case.original = json.loads(case.binding.read_bytes())
        self.assertEqual(json.loads(response.stdout)["installation_id"], case.original["installation_id"])
        case.policy_file = entry.obtain.read(case.policy)
        case.assert_binding(python)
        case.exercise()
        self.damaged = entry.snapshot(case.initial)
        self.added = self.damaged.keys() - self.original.keys()
        self.assertTrue(any(path.endswith(".pyc") for path in self.added))
        self.assertTrue(all("__pycache__" in Path(path).parts for path in self.added))
        self.assertEqual(self.original["pin.json"], self.damaged["pin.json"])
        self.assertNotEqual(entry.obtain._seal(case.initial), json.loads((case.initial / "pin.json").read_bytes())["seal"])
        self.project = entry.snapshot(case.root)

    def recover(self, decision=None, *, code=0):
        case = self.case
        approval = ("--accept-current", decision, "--coordinated") if decision else ()
        result = case.command(self.operator, "-IB", "-m", "graphvon.obtain", "--recover-pin",
                              "--record", case.records[push.PRIOR], "--offline", case.supply,
                              "--profile", self.profile, *approval, code=code)
        # A rebuild can emit ordinary installer diagnostics before the decision.
        report = json.loads((result.stderr if code else result.stdout).splitlines()[-1])
        if code:
            self.assertEqual(report["status"], "recovery unconfirmed")
            self.assertTrue(report["reason"] and report["next"])
        return report

    def review(self):
        case = self.case
        prior = entry.snapshot(case.storage)
        report = self.recover()
        self.assertEqual(report["status"], "review")
        self.assertRegex(report["plan_id"], "^[0-9a-f]{64}$")
        self.assertEqual(report["original_pin"], entry.obtain._pin_identity(case.initial))
        self.assertEqual(report["policy_sha256"], case.original["policy_sha256"])
        self.assertEqual(set(report["bytecode"]), self.added)
        self.assertCountEqual(report["shared"], [str(root) for root in (case.root, self.peer, self.inactive)])
        self.assertEqual(entry.snapshot(case.storage), prior)
        self.assertEqual(entry.snapshot(case.root), self.project)
        return report["plan_id"]

    def test_real_module_change_invalidates_the_review_and_disallows_requalification(self):
        case = self.case
        decision = self.review()
        module, = (case.initial / "venv/lib").glob("python*/site-packages/graphvon/issue_publish.py")
        module.write_bytes(module.read_bytes() + b"\n")
        changed = entry.snapshot(case.storage)
        for approval in (decision, None):
            report = self.recover(approval, code=2)
            self.assertIn("differs beyond generated bytecode", report["reason"])
        self.assertEqual(entry.snapshot(case.storage), changed)
        self.assertEqual(entry.snapshot(case.root), self.project)

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A5_ARCHIVE"), "Supply the published fifth Alpha")
    def test_preserve_the_damaged_instance_then_upgrade_the_selected_project(self):
        case = self.case
        decision = self.review()
        original = case.initial.stat()
        report = self.recover(decision)
        self.assertEqual(report["status"], "recovered", report)
        retained = Path(report["retained"])
        self.assertTrue(retained.is_absolute() and retained.is_relative_to(case.base))
        self.assertTrue(os.path.samestat(original, retained.stat()))
        self.assertFalse(os.path.samestat(original, case.initial.stat()))
        self.assertEqual(report["replacement_pin"], entry.obtain._pin_identity(case.initial))
        self.assertNotEqual(report["replacement_pin"], report["original_pin"])
        self.assertEqual(entry.snapshot(retained), self.damaged)
        self.assertEqual(entry.snapshot(case.root), self.project)
        clean = entry.snapshot(case.initial)
        self.assertFalse(clean.keys() & self.added)
        pin = json.loads((case.initial / "pin.json").read_bytes())
        self.assertEqual(pin["release"], case.expected[push.PRIOR])
        self.assertEqual(entry.obtain._seal(case.initial), pin["seal"])
        retry = self.recover(decision)
        self.assertEqual((retry["status"], retry["retained"]), ("recovered", str(retained)))
        self.assertEqual(entry.snapshot(case.initial), clean)
        self.assertEqual(entry.snapshot(case.root), self.project)
        self.assertEqual(entry.snapshot(self.homes[self.peer]), self.neighbor)
        case.assert_binding(case.initial / "venv/bin/python")

        # Activating the earlier sender again could recreate its bytecode.
        # Hand it over with the existing policy before running another Git event.
        record, case.preview = push.published_alpha(TARGET)
        case.supply_release(case.preview)
        _, target = case.install_preview(case.base / TARGET, TARGET)
        requirements = case.base / "requirements.json"
        requirements.write_text(json.dumps(dict(version=1, roles=[
            "cli", "method", *entry.obtain.EVENTS, "pre-push",
        ], cases=[])))
        inventory = case.base / "inventory.json"
        inventory.write_text(json.dumps(dict(version=1, settings={
            "user": str(Path(case.env["CODEX_HOME"]) / "hooks.json"),
        }, reviewed=[])))
        result = case.command(
            self.operator, "-IB", "-m", "graphvon.obtain", "--full-upgrade", "--preview", TARGET,
            "--record", record, "--offline", case.supply, "--requirements", requirements,
            "--codex-settings", inventory, "--shared-python", self.executor,
            "--shared-bundle", self.executor.parents[2] / "bundle", "--target-shared-python", target,
            "--shared-owner", "--push-owner", "--coordinated", data="upgrade\n", code=1,
        )
        status = json.loads(result.stdout.splitlines()[-1])
        self.assertEqual(status["status"], "upgrade pending")
        self.assertFalse(status["complete"])
        self.assertEqual(status["held"], {})
        for name in (*entry.obtain.EVENTS, "pre-push"):
            self.assertEqual(status["roles"][name]["version"], TARGET)
            self.assertTrue(status["roles"][name]["matches_target"])
        choice = entry.obtain._Choice.load(case.initial)
        self.assertEqual(choice.active, TARGET)
        for key in choice.pins:
            choice.check_pin(key)
        active = choice.home(choice.active)
        case.assert_binding(active / "venv/bin/python")
        before = entry.snapshot(active)
        for root, git in self.locations.items():
            profile = json.loads((git / "graphvon/adoption/profile.json").read_bytes())
            self.assertEqual(profile["shared_executor"]["python"], str(target))
            for event in entry.obtain.EVENTS:
                extra = ("--", str(case.message)) if event == "commit-msg" else ()
                self.assertIn("passed", case.git(root, "hook", "run", event, *extra).stderr)
        self.assertIn("inactive", case.git(self.inactive, "hook", "run", "pre-commit").stderr)
        for denied in (False, True):
            case.exercise(deny=denied)
        self.assertEqual(entry.snapshot(active), before)
        self.assertEqual(entry.snapshot(retained), self.damaged)
        self.assertEqual(entry.snapshot(self.homes[self.peer]), self.neighbor)
        self.assertEqual(entry.snapshot(self.inactive), self.untouched)
        self.assertEqual((case.root / "project.txt").read_text(), "Keep the current work\n")


if __name__ == "__main__":
    unittest.main()
