"""Group admission and recovery with a real local catalogue and a controlled installer."""

from copy import deepcopy
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
try:
    from graphvon import manage_transfer as transfer
    from graphvon.contracts import Refusal
    from graphvon.manage_store import Store
finally:
    del sys.path[0]


class ManageControlsTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        home = self.base / "user"
        home.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, {
            "HOME": str(home), "CODEX_HOME": str(home / ".codex"), "PATH": os.environ["PATH"],
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_OPTIONAL_LOCKS": "0",
            "GIT_NO_LAZY_FETCH": "1", "UV_OFFLINE": "1", "TMPDIR": str(self.base),
        }, clear=True))
        self.store = Store()
        for name in ("first", "second", "third"):
            subprocess.run(["git", "init", "-q", "--template=", self.base / name], check=True)
            self.register(name)
        self.previews = []
        self.writes = []
        self.on_write = None
        self.changed_archive = None
        self.changed_subject = None
        self.installed = set()
        self.shared = {}
        self.enterContext(patch.object(transfer, "_invoke", self.invoke))

    def register(self, name, *, update=True, channel="any"):
        grants = ["status", "update"] if update else ["status"]
        return self.store.register(self.base / name, name, groups=["group"], grants=grants, channel=channel)

    def invoke(self, entry, request, approved=None, directory=None):
        release = dict(version=request["version"], preview=request["preview"], revision="a" * 40,
                       archive_sha256="a" * 64, wheel_sha256="c" * 64)
        review = dict(status="ready", release=release, subject="b" * 64, scope="selection", effects=[])
        if entry["name"] in self.shared:
            review["shared"] = self.shared[entry["name"]]
        if entry["name"] == self.changed_subject:
            review["subject"] = "d" * 64
        if approved is None:
            self.previews.append(entry["name"])
            if entry["name"] in self.installed and entry["name"] != self.changed_subject:
                return dict(status="current", release=release, scope="selection")
            return review
        self.writes.append((entry["name"], deepcopy(approved), review, directory))
        if self.on_write is not None:
            self.on_write(entry["name"], directory)
        if entry["name"] == self.changed_archive:
            release = dict(release, archive_sha256="e" * 64)
        else:
            self.installed.add(entry["name"])
        return dict(status="updated", release=release, scope="selection")

    def plan(self, *, strict=False, entries=None):
        return transfer.plan(self.store.entries() if entries is None else entries,
                             version="0.6.2a4", preview=True, record=None, offline=None, strict=strict)

    def assert_writes(self, *names):
        self.assertCountEqual([name for name, *_ in self.writes], names)
        for name, approved, review, directory in self.writes:
            self.assertIsInstance(directory, Path, name)
            self.assertEqual(approved, review, name)
            self.assertEqual((approved["release"]["version"], approved["release"]["preview"]),
                             ("0.6.2a4", True))

    def assert_results(self, result, **expected):
        self.assertCountEqual([(row["name"], row["status"]) for row in result["projects"]],
                              list(expected.items()), result)

    def test_pause_persists_until_explicit_resume_and_completed_actions_do_not_repeat(self):
        plan = self.plan()
        self.assertEqual(plan["status"], "ready", plan)
        self.assert_results(plan, first="ready", second="ready", third="ready")
        key = plan["plan_id"]
        for action in ("pause", "show", "apply"):
            self.assertEqual(transfer.operate(action, key)["status"], "paused")
            self.assert_writes()
        for action in ("resume", "show", "apply"):
            result = transfer.operate(action, key)
            self.assertEqual(result["status"], "complete", result)
            self.assert_results(result, first="updated", second="updated", third="updated")
            self.assert_writes("first", "second", "third")

    def test_replacement_and_detach_hold_only_the_changed_members(self):
        key = self.plan()["plan_id"]
        self.register("first")
        self.store.detach(self.base / "second")
        result = transfer.operate("apply", key)
        self.assertEqual(result["status"], "partial", result)
        self.assert_results(result, first="held", second="held", third="updated")
        self.assert_writes("third")
        # Rejoining under the same name and rights cannot revive a past decision.
        self.register("second")
        retried = transfer.operate("resume", key)
        self.assert_results(retried, first="held", second="held", third="updated")
        self.assert_writes("third")
        remaining = [entry for entry in self.store.entries() if entry["name"] != "third"]
        fresh = self.plan(entries=remaining)
        self.assert_results(transfer.operate("apply", fresh["plan_id"]), first="updated", second="updated")
        self.assert_writes("first", "second", "third")

    def test_partial_plan_cannot_expand_when_more_rights_become_available(self):
        self.register("second", update=False)
        self.register("third", channel="stable")
        plan = self.plan()
        self.assertEqual(plan["status"], "partial", plan)
        self.assert_results(plan, first="ready", second="held", third="held")
        self.assertNotIn("second", self.previews)
        self.assertNotIn("third", self.previews)
        self.register("second")
        self.register("third")
        result = transfer.operate("apply", plan["plan_id"])
        self.assertEqual(result["status"], "partial", result)
        self.assert_results(result, first="updated", second="held", third="held")
        self.assert_writes("first")

    def test_strict_admission_requires_every_selected_grant(self):
        self.register("second", update=False)
        plan = self.plan(strict=True)
        self.assertEqual(plan["status"], "held", plan)
        result = transfer.operate("apply", plan["plan_id"])
        self.assertEqual(result["status"], "held", result)
        self.assert_writes()
        self.assertNotIn("second", self.previews)

    def test_strict_resume_rechecks_rights_before_starting_any_project(self):
        plan = self.plan(strict=True)
        self.assertEqual(plan["status"], "ready")
        key = plan["plan_id"]
        transfer.operate("pause", key)
        self.register("third", update=False)
        result = transfer.operate("resume", key)
        self.assertEqual(result["status"], "held", result)
        self.assert_writes()

    def test_strict_change_to_one_native_subject_prevents_every_write(self):
        plan = self.plan(strict=True)
        self.assertEqual(plan["status"], "ready", plan)
        self.previews.clear()
        self.changed_subject = "third"
        result = transfer.operate("apply", plan["plan_id"])
        self.assert_writes()
        self.assertEqual(result["status"], "held", result)
        self.assertIn("third", self.previews)
        # A fresh decision over the new subject must still be usable.
        reviewed = self.plan(strict=True)
        self.assertEqual(transfer.operate("apply", reviewed["plan_id"])["status"], "complete")
        self.assert_writes("first", "second", "third")

    def test_resume_cannot_reuse_or_reapply_a_displaced_update(self):
        key = self.plan()["plan_id"]
        done = transfer.operate("apply", key)
        self.assert_results(done, first="updated", second="updated", third="updated")
        self.changed_subject = "second"
        self.previews.clear()
        for _ in range(2):
            result = transfer.operate("resume", key)
            self.assert_writes("first", "second", "third")
            self.assertNotEqual(result["status"], "complete", result)
            states = {p["name"]: p["status"] for p in result["projects"]}
            self.assertIn(states["second"], ("held", "unknown", "pending"))
            for name in ("first", "third"):
                self.assertIn(states[name], ("current", "updated"))
        self.assertEqual(set(self.previews), {"first", "second", "third"})

    def test_pause_between_shared_resource_users_and_revoke_one_remaining_grant(self):
        # One shared client inventory serializes these operations without sleeps.
        settings = {"codex_settings": str(self.base / "client.json")}
        for name in ("first", "second", "third"):
            self.store.register(self.base / name, name, groups=["group"], grants=["update"], settings=settings)
        key = self.plan()["plan_id"]

        def pause_first(name, directory):
            if name == "first":
                transfer.operate("pause", directory.name)

        self.on_write = pause_first
        self.assertEqual(transfer.operate("apply", key)["status"], "paused")
        self.assert_writes("first")
        self.register("second", update=False)
        result = transfer.operate("resume", key)
        self.assertEqual(result["status"], "partial", result)
        self.assert_results(result, first="updated", second="held", third="updated")
        self.assert_writes("first", "third")

    def test_wrong_archive_is_unconfirmed_and_apply_does_not_dispatch_again(self):
        key = self.plan()["plan_id"]
        self.changed_archive = "second"
        for action in ("apply", "show", "apply"):
            result = transfer.operate(action, key)
            self.assertEqual(result["status"], "partial", result)
            self.assert_results(result, first="updated", second="unknown", third="updated")
            self.assert_writes("first", "second", "third")

    def test_duplicate_checkout_is_rejected_before_any_installer_call(self):
        first, second, _ = self.store.entries()
        with self.assertRaises(Refusal):
            self.plan(entries=[first, second, first])
        self.assertEqual(self.previews, [])
        self.assert_writes()

    def common_pair(self):
        # An empty registration fixture. Git itself lists both owners.
        root, other = self.base / "first", self.base / "neighbor"
        git = root / ".git/worktrees/neighbor"
        other.mkdir()
        git.mkdir(parents=True)
        (other / ".git").write_text(f"gitdir: {git}\n")
        (git / "gitdir").write_text(f"{other / '.git'}\n")
        (git / "commondir").write_text("../..\n")
        (git / "HEAD").write_text("ref: refs/heads/neighbor\n")
        self.assertEqual(set(transfer.obtain.Checkout.discover(root).roots), {root, other})
        entry = self.store.register(root, "first", grants=["update", "shared"], groups=["group"])
        request = dict(members=[entry], version="0.6.2a4", preview=True, record=None)
        return entry, other, request

    def test_inheriting_without_a_provider_still_needs_every_shared_owner(self):
        entry, other, request = self.common_pair()
        inherit = {"plan": {"shared_pair": {"handoff": "inherit"}}}
        retain = {"plan": {"shared_pair": {"handoff": "retain"}}}
        self.assertEqual(transfer._participants(entry, request, retain), [(entry, "update")])
        with self.assertRaises(Refusal):
            transfer._participants(entry, request, inherit)
        request["members"].append(self.register("neighbor"))
        with self.assertRaises(Refusal):
            transfer._participants(entry, request, inherit)
        neighbor = self.store.register(other, "neighbor", grants=["update", "shared"], groups=["group"])
        request["members"][-1] = neighbor
        grants = transfer._participants(entry, request, inherit)
        self.assertCountEqual([(member["name"], grant) for member, grant in grants],
                              [("first", "update"), ("first", "shared"), ("neighbor", "shared")])
        self.assertEqual(transfer._participants(entry, request, retain), [(entry, "update")])
        retain["providers"] = {"shared": {"members": [entry["root"], str(other)]}}
        self.assertEqual(transfer._participants(entry, request, retain), grants)

    def test_detached_neighbor_blocks_inheritance_after_group_review(self):
        entry, other, request = self.common_pair()
        neighbor = self.store.register(other, "neighbor", grants=["update", "shared"], groups=["group"])
        request["members"].append(neighbor)
        grants = transfer._participants(entry, request, {"plan": {"shared_pair": {"handoff": "inherit"}}})
        self.shared["first"] = [member["name"] for member, kind in grants if kind == "shared"]
        plan = self.plan(entries=[entry, neighbor, self.register("third")])
        self.assertEqual(plan["status"], "ready")
        self.store.detach(other)
        result = transfer.operate("apply", plan["plan_id"])
        self.assert_results(result, first="held", neighbor="held", third="updated")
        self.assert_writes("third")

    def test_withdrawal_between_effects_stops_the_second_writer_check(self):
        entry, other, request = self.common_pair()
        neighbor = self.store.register(other, "neighbor", grants=["update", "shared"], groups=["group"])
        request["members"].append(neighbor)
        payload = dict(source={"version": "0.6.2a3"}, target={"version": request["version"], "preview": True},
                       keep=[str(self.base / "source"), str(self.base / "target")],
                       plan={"shared_pair": {"handoff": "inherit"}, "to": {}})
        preview = transfer._Control(entry, request, None, None)
        self.assertFalse(preview.confirm(payload))
        directory = self.store.directory() / "operation"
        directory.mkdir(mode=0o700)
        control = transfer._Control(entry, request, preview.preview, directory)
        self.addCleanup(control.locks.close)
        self.assertTrue(control.confirm(payload))
        control.before_write("upgrade")
        progress = transfer._progress(directory, entry)
        first = progress.read_bytes()
        with self.assertRaises(Refusal):
            self.store.detach(other)
        # ExitStack runs the withdrawal immediately after releasing the first grant set.
        held = control.locks.pop_all()
        control.locks.callback(self.store.detach, other)
        control.locks.enter_context(held)
        with self.assertRaises(Refusal):
            control.before_write("shared")
        self.assertNotIn(neighbor, self.store.entries())
        self.assertTrue(control.refusal)
        self.assertEqual(progress.read_bytes(), first)


if __name__ == "__main__":
    unittest.main()
