"""Exercise withdrawal through the same isolated release fixture as adoption."""

import errno
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from graphvon import adopt, adoption_state as state, obtain

if __package__:
    from . import test_adoption as fixture
else:
    import test_adoption as fixture


class RetirementTests(unittest.TestCase):
    def setUp(self):
        self.case = case = fixture.AdoptionTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.select_materials()
        self.git_dir = case.root / ".git"
        self.private = case.state.parent
        self.record = case.state / "state.json"

    def require_creation_evidence(self):
        if not hasattr(os, "setxattr") or not state._directory_birth(self.git_dir):
            self.skipTest("Requires directory creation times and user attributes")
        probe = self.case.base / "probe"
        probe.mkdir()
        try:
            os.setxattr(probe, "user.probe", b"test")
        except OSError as exc:
            if exc.errno in (errno.EOPNOTSUPP, errno.EPERM, errno.EACCES):
                self.skipTest("User attributes unavailable")
            raise

    def test_obtain_supply_cleanup_waits_for_a_live_consumer(self):
        case = self.case
        supply = case.base / "retained-supply"
        supply.mkdir()
        checkout = adopt.Checkout.discover(case.root)
        script = "print('ready', flush=True); input()"
        with subprocess.Popen([sys.executable, "-I", "-B", "-c", script, str(supply)],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as consumer:
            self.assertEqual(consumer.stdout.readline(), "ready\n")
            with self.assertRaisesRegex(obtain.Refusal, "running consumer"):
                obtain._unused(checkout, supply)
            self.assertTrue(supply.is_dir())
            consumer.communicate("\n", timeout=30)
        obtain._unused(checkout, supply)

    def preview(self):
        case = self.case
        runtime = adopt.Runtime("0.2.0", case.package, case.python)
        return adopt.Plan(case.root, case.bundle, runtime, case.selection)

    def footprint(self):
        paths = [path for path in self.case.root.rglob("*")
                 if not path.is_relative_to(self.git_dir) or path.is_relative_to(self.private)]
        return len(paths), sum(path.stat().st_size for path in paths if path.is_file())

    def assert_notice(self, result, owner, recovery):
        preview = self.case.cli("plan")
        item = preview["items"]["license"]
        self.assertEqual((item["owner"], item["recovery"]), (owner, recovery))
        for report in (result, preview):
            notice = report["retained"]["Project " + adopt.NOTICE]
            self.assertEqual((notice["owner"], notice["recovery"]), (owner, recovery))
            self.assertEqual(notice["bytes"], item["local_bytes"])

    def test_new_notice_becomes_project_owned_only_after_relinquishment(self):
        case = self.case
        installed = case.change("apply", "license")
        self.assert_notice(installed, "graphvon", "installed")
        original = state.read(case.notice)
        withdrawn = case.change("remove", "license")
        self.assertEqual(withdrawn["results"]["license"], "retain Graphvon notice")
        self.assert_notice(withdrawn, "project", None)
        self.assertTrue(state.same_file(original, state.read(case.notice)))

    def test_preexisting_notice_remains_project_owned(self):
        case = self.case
        fixture.write(case.notice, (case.bundle / "LICENSE").read_bytes(), 0o640)
        original = state.read(case.notice)
        installed = case.change("apply", "license")
        self.assertEqual(installed["results"]["license"], "reused")
        self.assert_notice(installed, "project", "installed")
        self.assert_notice(case.change("remove", "license"), "project", None)
        self.assertTrue(state.same_file(original, state.read(case.notice)))

    def test_identical_notice_replacement_blocks_withdrawal_and_reports_uncertainty(self):
        case = self.case
        case.change("apply", "license")
        pending = self.preview()
        original = state.read(case.notice)
        replacement = case.base / "replacement"
        shutil.copy2(case.notice, replacement)
        replacement.replace(case.notice)
        current = state.read(case.notice)
        self.assertEqual(original, current)
        self.assertNotEqual(original.node, current.node)
        before = fixture.tree(case.root)
        # The original plan must also report the new instance after refusal.
        late = pending.change("remove", pending.removal_id, ["license"], coordinated=True)
        self.assertIn("license", late["blocked"])
        self.assert_notice(late, "unresolved", "unconfirmed ownership")
        rejected = case.change("remove", "license", status=1)
        self.assertIn("license", rejected["blocked"])
        self.assert_notice(rejected, "unresolved", "unconfirmed ownership")
        self.assertEqual(fixture.tree(case.root), before)
        self.assertTrue(state.same_file(current, state.read(case.notice)))

    def test_extra_notice_link_has_a_size_but_no_confirmed_owner(self):
        case = self.case
        case.change("apply", "license")
        extra = case.base / "second-name"
        os.link(case.notice, extra)
        preview = case.cli("plan")
        self.assertEqual(preview["items"]["license"]["owner"], "unresolved")
        result = case.change("remove", "license", status=1)
        self.assertIn("extra links", result["blocked"]["license"])
        for report in (preview, result):
            notice = report["retained"]["Project " + adopt.NOTICE]
            self.assertEqual(notice["owner"], "unresolved")
            self.assertEqual(notice["recovery"], "unknown")
            self.assertEqual(notice["bytes"], extra.stat().st_size)
        self.assertTrue(case.notice.samefile(extra))
        self.assertTrue(self.record.is_file())

    def test_remapped_and_unmapped_bindings_protect_their_recorded_destination(self):
        case = self.case
        shared, other = "docs/shared.md", "docs/else.md"
        task, guide = "template:task", "template:guide"
        case.select_materials(templates={"task": shared})
        case.change("apply", "license", task)
        original = state.read(case.root / shared)
        case.select_materials(templates={"task": other, "guide": shared})
        self.assertEqual(case.change("apply", guide)["results"], {guide: "reused"})
        for templates in ({"task": shared, "guide": other}, {"task": shared}):
            case.select_materials(templates=templates)
            before = fixture.tree(case.root)
            plan = case.cli("plan")
            self.assertEqual(guide in plan["unmapped"], "guide" not in templates)
            record = plan["retained"]["Git graphvon/adoption/state.json"]
            self.assertEqual(record["recorded_targets"][guide], shared)
            item = plan["items"][task]
            self.assertEqual(item["withdrawal"]["consumers"], [guide])
            self.assertFalse(item["withdrawal"]["standalone"])
            self.assertIn(guide, item["removal"])
            result = case.change("remove", task, status=1)
            self.assertIn(guide, result["blocked"][task])
            self.assertEqual(fixture.tree(case.root), before)
            self.assertTrue(state.same_file(original, state.read(case.root / shared)))
        case.select_materials(templates={"task": other, "guide": shared})
        self.assertEqual(case.change("remove", guide)["results"][guide], "retain project content")
        self.assertTrue(state.same_file(original, state.read(case.root / shared)))
        case.select_materials(templates={"task": shared})
        self.assertEqual(case.change("remove", task)["results"][task], "delete")
        self.assertFalse((case.root / shared).exists())
        case.change("remove")

    def test_cycles_stabilize_and_partial_removal_preserves_second_consumer(self):
        self.require_creation_evidence()
        case = self.case
        guide = case.task.with_name("guide.md")
        initial_bundle = fixture.tree(case.bundle)
        self.assertEqual(self.footprint(), (0, 0))
        installed = []
        for _ in range(3):
            case.change()
            installed.append(self.footprint())
            other = state.read(guide)
            result = case.change("remove", "template:task")
            self.assertFalse(case.task.exists())
            record = result["retained"]["Git graphvon/adoption/state.json"]
            self.assertEqual(record["bytes"], self.record.stat().st_size)
            self.assertIn("template:guide", record["bindings"])
            self.assertTrue(state.same_file(other, state.read(guide)))
            self.assertEqual(case.cli("plan")["items"]["template:guide"]["action"], "unchanged")
            case.change("remove")
            self.assertFalse(self.private.exists())
            self.assertEqual(case.notice.read_bytes(), (case.bundle / "LICENSE").read_bytes())
            self.assertEqual(self.footprint(), (2, case.notice.stat().st_size))
            before = fixture.tree(case.root)
            case.change("remove")
            self.assertEqual(fixture.tree(case.root), before)
            self.assertEqual(fixture.tree(case.bundle), initial_bundle)
            self.assertTrue(Path(case.python).is_file())
        # The first withdrawal leaves the notice for reuse in both later cycles.
        self.assertEqual(installed[1], installed[2])

    def test_preexisting_parent_and_unrelated_record_are_retained(self):
        self.require_creation_evidence()
        case = self.case
        self.private.mkdir(mode=0o700)
        original = self.private.stat()
        case.change()
        neighbor = fixture.write(case.state / "neighbor", "still used")
        result = case.change("remove")
        self.assertEqual(result["retained"]["Git graphvon"]["owner"], "unresolved")
        self.assertIn("Git graphvon/adoption", result["retained"])
        self.assertEqual(neighbor.read_bytes(), b"still used")
        self.assertFalse(self.record.exists())
        neighbor.unlink()
        case.change("remove")
        self.assertTrue(os.path.samestat(original, self.private.stat()))
        self.assertFalse(case.state.exists())
        self.assertEqual(list(self.private.iterdir()), [])

    def test_project_directory_permission_change_preserves_the_empty_directory(self):
        case = self.case
        case.change()
        folder = case.task.parent
        folder.chmod(folder.stat().st_mode ^ 0o010)
        changed = folder.stat()
        result = case.change("remove")
        self.assertEqual(list(folder.iterdir()), [])
        self.assertTrue(os.path.samestat(changed, folder.stat()))
        self.assertEqual(folder.stat().st_mode, changed.st_mode)
        self.assertEqual(result["retained"]["Project .graphvon/templates"]["owner"], "unresolved")

    def start_without_hooks(self):
        self.require_creation_evidence()
        case = self.case
        if case.hooks.exists():
            case.hooks.rename(case.base / "original-hooks")
        case.small_profile()

    def test_only_new_unchanged_private_hooks_directory_is_released(self):
        self.start_without_hooks()
        case = self.case
        case.change()
        self.assertTrue(case.hooks.is_dir())
        case.change("remove")
        self.assertFalse(case.hooks.exists())

        case.change()
        case.hooks.chmod(0o750)
        result = case.change("remove")
        self.assertEqual(result["retained"]["Git hooks"]["owner"], "unresolved")
        self.assertEqual(list(case.hooks.iterdir()), [])
        self.assertEqual(case.hooks.stat().st_mode & 0o777, 0o750)

    def test_preexisting_empty_hooks_directory_survives(self):
        self.start_without_hooks()
        case = self.case
        case.hooks.mkdir(mode=0o700)
        original = case.hooks.stat()
        case.change()
        result = case.change("remove")
        self.assertTrue(os.path.samestat(original, case.hooks.stat()))
        self.assertEqual(list(case.hooks.iterdir()), [])
        self.assertEqual(result["retained"]["Git hooks"]["owner"], "unresolved")

    def test_private_hook_checks_apply_to_an_already_open_journal(self):
        case = self.case
        if not case.hooks.exists():
            case.hooks.mkdir()
        supplied = state.Journal(case.root, self.git_dir)
        with patch.object(adopt, "Journal", return_value=supplied):
            plan = self.preview()
        self.assertIs(plan.journal, supplied)
        self.assertEqual(plan.preview()["retained"]["Git hooks"]["owner"], "unresolved")
        case.hooks.rename(case.base / "previous-hooks")
        case.hooks.mkdir()
        with self.assertRaisesRegex(state.StorageError, "Private directory changed"):
            plan.change("apply", plan.plan_id, ["license"])
        self.assertFalse(case.notice.exists())

    def test_configured_hooks_path_prevents_retiring_a_former_private_directory(self):
        self.start_without_hooks()
        case = self.case
        case.change()
        independent = fixture.write(case.hooks / "pre-push", "existing handler", 0o755)
        case.change("remove")
        self.assertEqual(independent.read_bytes(), b"existing handler")
        independent.unlink()
        case.environment.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.hooksPath",
                                GIT_CONFIG_VALUE_0=str(case.hooks))
        case.select_materials()
        self.assertTrue(case.cli("plan")["configured_hooks"])
        result = case.change("remove")
        self.assertIn("Git hook locations", result["retained"])
        self.assertTrue(case.hooks.is_dir())

    def test_sibling_can_verify_and_a_live_interpreter_keeps_its_inputs(self):
        case = self.case
        sibling = case.base / "sibling"
        case.git("worktree", "add", "-q", "--orphan", str(sibling))
        plan = case.cli("plan", cwd=sibling)
        self.assertTrue(plan["shared_hooks"])
        case.cli("apply", "--plan", plan["plan_id"], cwd=sibling)
        case.change()
        before = fixture.tree(sibling)
        case.change("remove")
        self.assertEqual(fixture.tree(sibling), before)
        self.assertEqual(case.cli("verify", cwd=sibling)["status"], "prepared")

        # Load the provider only after the original checkout path has gone
        # and the other installation has withdrawn from this environment.
        case.change()
        script = """
import sys
from pathlib import Path
print("ready", flush=True)
input()
assert not Path(sys.argv[1]).exists()
from graphvon.adopt import Bundle
print(Bundle(Path(sys.argv[2])).source("templates/task.md").data.decode().strip())
"""
        with subprocess.Popen([case.python, "-I", "-B", "-c", script, str(sibling), str(case.bundle)],
                              cwd=sibling, env=case.environment, text=True, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as client:
            self.assertEqual(client.stdout.readline(), "ready\n")
            moved = sibling.rename(case.base / "moved")
            result = case.change("remove")
            output, errors = client.communicate("\n", timeout=30)
            self.assertEqual(client.returncode, 0, errors)
            self.assertEqual(output.strip(), "task.md")
        self.assertEqual(fixture.tree(moved), before)
        retained = result["retained"]
        environment = retained["Selected environment"]
        self.assertIsNone(environment["bytes"])
        self.assertIn("running sessions", environment["next"])
        self.assertIn("inherited hooks", environment["next"])
        self.assertEqual(retained["Selection"]["bytes"], case.selection.stat().st_size)
        self.assertEqual(retained["Release inputs"]["wheel_bytes"], (case.bundle / case.wheel).stat().st_size)
        self.assertEqual(retained["Project " + adopt.NOTICE]["bytes"], case.notice.stat().st_size)

    def test_client_inventory_is_retained_after_private_withdrawal(self):
        case = self.case
        case.small_profile(codex=True)
        inventory = state.read(case.settings)
        case.change()
        result = case.change("remove")
        self.assertTrue(state.same_file(inventory, state.read(case.settings)))
        report = result["retained"]["Client inventory"]
        self.assertEqual(report["bytes"], len(inventory.data))
        self.assertIn("shared registrations", report["reason"])

    def test_refused_deletion_keeps_evidence_and_retry_excludes_another_writer(self):
        self.require_creation_evidence()
        case = self.case
        case.change()
        plan = self.preview()
        original = Path.rmdir

        def reject(path):
            if path == case.state:
                with self.assertRaisesRegex(adopt.Refusal, "in progress"), state.writer(self.git_dir):
                    self.fail("Competing writer entered during retirement")
                raise PermissionError(errno.EACCES, "denied")
            original(path)

        with patch.object(Path, "rmdir", reject):
            result = plan.change("remove", plan.removal_id, coordinated=True)
        self.assertEqual(result["status"], "incomplete")
        self.assertIn("Git graphvon/adoption directory cleanup", result["blocked"]["directories"])
        self.assertFalse(self.record.exists())
        self.assertIn("retry", result["retained"]["Git graphvon/adoption"]["next"])
        fresh = case.cli("plan")
        self.assertEqual(fresh["retained"]["Git graphvon/adoption"]["owner"], "graphvon")
        case.cli("remove", "--plan", fresh["removal_id"], status=1)
        self.assertTrue(case.state.is_dir())
        case.change("remove")
        self.assertFalse(self.private.exists())

    def test_stop_between_directory_removals_and_resume(self):
        self.require_creation_evidence()
        case = self.case
        case.change()
        plan = self.preview()
        original = Path.rmdir

        def stop(path):
            original(path)
            if path == case.state:
                raise KeyboardInterrupt

        with patch.object(Path, "rmdir", stop), self.assertRaises(KeyboardInterrupt):
            plan.change("remove", plan.removal_id, coordinated=True)
        self.assertFalse(case.state.exists())
        self.assertEqual(list(self.private.iterdir()), [])
        case.change("remove")
        self.assertFalse(self.private.exists())

    def test_replacement_with_copied_attributes_invalidates_preview(self):
        self.require_creation_evidence()
        case = self.case
        case.change()
        old = case.cli("plan")
        moved = case.state.rename(case.base / "previous")
        case.state.mkdir(mode=0o700)
        shutil.copystat(moved, case.state)
        (moved / self.record.name).rename(self.record)
        replacement = case.state.stat()
        case.cli("remove", "--plan", old["removal_id"], "--coordinated", status=2)
        self.assertTrue(case.task.exists())
        result = case.change("remove")
        self.assertEqual(result["retained"]["Git graphvon/adoption"]["owner"], "unresolved")
        self.assertTrue(os.path.samestat(replacement, case.state.stat()))
        self.assertEqual(list(case.state.iterdir()), [])

    def test_failed_first_publication_is_visible_before_retry(self):
        self.require_creation_evidence()
        plan = self.preview()
        with patch.object(os, "link", side_effect=OSError(errno.EOPNOTSUPP, "unsupported")):
            result = plan.change("apply", plan.plan_id, ["license"])
        self.assertIn("unsupported", result["blocked"]["license"])
        self.assertFalse(self.record.exists())
        self.assertEqual(list(self.case.state.iterdir()), [])
        self.assertIn("Git graphvon/adoption", result["retained"])
        self.case.change("remove")
        self.assertFalse(self.private.exists())


if __name__ == "__main__":
    unittest.main()
