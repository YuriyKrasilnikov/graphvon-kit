"""Check the binding between an interrupted common writer and its original approval."""

from copy import deepcopy
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
try:
    from graphvon import manage_transfer as transfer
    from graphvon.contracts import Refusal, content_digest
    from graphvon.manage_store import Store
finally:
    del sys.path[0]


class ManageRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, {"HOME": str(self.base / "home")}, clear=True))
        self.store = Store()
        owner, self.peer = self.base / "first", self.base / "second"
        git = owner / ".git"
        (git / "objects").mkdir(parents=True)
        (git / "config").touch()
        (git / "HEAD").write_text("ref: refs/heads/main\n")
        self.peer.mkdir()
        linked = git / "worktrees/second"
        linked.mkdir(parents=True)
        (linked / "HEAD").write_text("ref: refs/heads/second\n")
        (linked / "gitdir").write_text(f"{self.peer / '.git'}\n")
        (linked / "commondir").write_text("../..\n")
        (self.peer / ".git").write_text(f"gitdir: {linked}\n")
        checkout = SimpleNamespace(root=owner, git_dir=git, common=git)
        self.enterContext(patch.object(transfer.obtain.Checkout, "discover", return_value=checkout))

        self.record = self.base / "release.json"
        self.record.write_text("release")
        self.requirements = self.base / "peer.json"
        self.requirements.write_text("requirements")
        self.target = self.base / "target"
        self.target.mkdir()
        for name in ("pin.json", "selection.json"):
            (self.target / name).write_text(name)
        self.writer = self.store.register(owner, "first", groups=[], grants=["shared", "update"])
        self.member = self.register_peer()
        release = dict(version="1.0.2", preview=False, revision="a" * 40)
        self.request = dict(version=release["version"], preview=False, record=str(self.record),
                            members=[self.writer, self.member])
        shared = dict(members={str(owner): {}, str(self.peer): {}}, executor="b" * 64,
                      target=str(self.base / "shared/bin/python"))
        self.payload = dict(action="reconcile", source=release, target=release, keep=[str(self.target)],
                            plan=None, providers=dict(shared=shared, push=None))
        self.approved = transfer._describe(self.writer, self.request, self.payload)
        saved = dict(schema=1, request=self.request, targets=[dict(entry=self.writer, preview=self.approved)])
        self.directory = self.store.directory() / content_digest(saved)
        self.directory.mkdir(mode=0o700)
        transfer._save(self.directory / "plan.json", saved, new=True)
        self.group = transfer._group_file(self.directory, self.writer)
        self.progress = transfer._progress(self.directory, self.writer)
        folder = Path.home() / ".local/share/graphvon/releases"
        folder.mkdir(parents=True)
        self.native = folder / (transfer.obtain._scope(checkout) + ".upgrade")

    def reserve(self):
        transfer._save(self.native, self.payload["providers"], new=True)
        initial = self.control()
        with initial.locks:
            self.assertTrue(initial.confirm(self.payload))
            initial.before_write("shared")
        self.assertEqual(transfer._read(self.group)["state"], "reserved")
        self.resume = dict(self.payload, resume_receipt=transfer._native_record(self.writer))

    def register_peer(self):
        # This project name must never collide with the release record input.
        return self.store.register(self.peer, "record", groups=[], grants=["shared", "update"],
                                   settings={"requirements": str(self.requirements)})

    def control(self, *, resume=False):
        control = transfer._Control(self.writer, self.request, self.approved, self.directory)
        if resume:
            control.recovering = self.directory
            control.original = self.approved
        return control

    def snapshot(self):
        return [transfer.stamp(transfer.read(path)) for path in (self.group, self.native, self.progress)]

    @staticmethod
    def replace_identical(path):
        fresh = path.with_suffix(".new")
        fresh.write_bytes(path.read_bytes())
        fresh.chmod(path.stat().st_mode & 0o777)
        fresh.replace(path)

    def assert_refused(self, payload):
        control = self.control(resume=True)
        before = self.snapshot()
        with control.locks, self.assertRaises(Refusal):
            control.confirm(payload)
        self.assertFalse(control.started)
        self.assertEqual(self.snapshot(), before)

    def test_only_the_original_writer_can_resume_the_reserved_plan(self):
        self.reserve()
        before = self.snapshot()
        self.assertEqual(transfer._recovering(self.directory, self.member, self.approved, self.request),
                         self.writer["name"])
        control = self.control(resume=True)
        with control.locks:
            self.assertTrue(control.confirm(self.resume))
            self.assertEqual(control.preview, self.approved)
            self.assertEqual(self.snapshot(), before)
            control.before_write("shared")
            self.assertEqual(self.snapshot()[:2], before[:2])

    def test_replaced_native_receipt_cannot_authorize_even_a_fresh_read(self):
        self.reserve()
        self.replace_identical(self.native)
        self.assert_refused(self.resume)
        new_stamp = transfer._native_record(self.writer)
        self.assertNotEqual(new_stamp, self.resume["resume_receipt"])
        self.assert_refused(dict(self.resume, resume_receipt=new_stamp))

    def test_recovery_needs_the_same_plan_writer_ticket_and_participants(self):
        self.reserve()
        reserved = transfer._read(self.group)
        for key, replacement in (("plan_id", "0" * 64), ("writer", "record"), ("ticket", "1" * 64)):
            with self.subTest(field=key):
                transfer._save(self.group, {**reserved, key: replacement})
                self.assert_refused(self.resume)
        transfer._save(self.group, reserved)
        changed = deepcopy(self.resume)
        del changed["providers"]["shared"]["members"][str(self.peer)]
        self.assert_refused(changed)
        self.assertTrue(self.control(resume=True).confirm(self.resume))

    def test_changed_peer_generation_cannot_inherit_the_approved_handoff(self):
        self.reserve()
        current = self.register_peer()
        self.assertNotEqual(current["generation"], self.member["generation"])
        self.assert_refused(self.resume)

    def test_project_named_record_keeps_its_own_input_when_release_record_is_present(self):
        self.reserve()
        original = transfer._input(self.record)
        self.replace_identical(self.requirements)
        self.assertEqual(transfer._input(self.record), original)
        self.assert_refused(self.resume)

    def test_recovery_rechecks_the_release_record_before_writing(self):
        self.reserve()
        control = self.control(resume=True)
        with control.locks:
            self.assertTrue(control.confirm(self.resume))
            self.replace_identical(self.record)
            before = self.snapshot()
            with self.assertRaises(Refusal):
                control.before_write("upgrade")
            self.assertFalse(control.started)
            self.assertEqual(self.snapshot(), before)

    def test_revoking_a_peer_after_confirmation_stops_the_writer(self):
        self.reserve()
        control = self.control(resume=True)
        with control.locks:
            self.assertTrue(control.confirm(self.resume))
            self.store.detach(self.peer)
            before = self.snapshot()
            with self.assertRaises(Refusal):
                control.before_write("shared")
            self.assertFalse(control.started)
            self.assertEqual(self.snapshot(), before)

    def test_lost_acknowledgement_reuses_only_the_exact_verified_handoff(self):
        self.reserve()
        for member in self.request["members"]:
            folder = Path(member["git_dir"]) / "graphvon/adoption"
            folder.mkdir(parents=True)
            for name in ("profile.json", "state.json"):
                (folder / name).write_text(name)
        shared = self.payload["providers"]["shared"]
        with (patch.object(transfer.obtain, "SharedPair") as pair,
              patch.object(transfer.obtain, "Journal"),
              patch.object(transfer.obtain, "Bundle") as bundle):
            pair.return_value.selected.return_value = True
            pair.return_value.entries = {event: SimpleNamespace(choice=shared["executor"])
                                         for event in transfer.obtain.EVENTS}
            release = self.payload["target"]
            bundle.return_value = SimpleNamespace(version=release["version"], revision=release["revision"],
                                                  sha="d" * 64)
            control = self.control(resume=True)
            with control.locks:
                self.assertTrue(control.confirm(self.resume))
                control.before_write("shared")
                control.publish_pair()
                saved = self.snapshot()
                self.assertEqual(transfer._read(self.group)["state"], "verified")
                control.publish_pair()
                self.assertEqual(self.snapshot(), saved)
                self.replace_identical(Path(self.member["git_dir"]) / "graphvon/adoption/profile.json")
                with self.assertRaises(Refusal):
                    control.publish_pair()
                self.assertEqual(self.snapshot(), saved)

    def test_missing_native_receipt_cannot_finish_a_reserved_transfer(self):
        self.reserve()
        self.native.unlink()
        before = self.snapshot()
        with self.assertRaises(Refusal):
            transfer._recovering(self.directory, self.writer, self.approved, self.request)
        self.assertEqual(self.snapshot(), before)

    def test_peer_input_is_bound_between_plan_and_first_native_receipt(self):
        row = {"entry": self.writer, "preview": self.approved}
        transfer._admit(row, self.request)
        control = self.control()
        self.assertTrue(control.confirm(self.payload))
        self.replace_identical(self.requirements)
        with self.assertRaises(Refusal):
            transfer._admit(row, self.request)
        with self.assertRaises(Refusal):
            self.control().confirm(self.payload)
        with control.locks, self.assertRaises(Refusal):
            control.before_write("upgrade")
        self.assertEqual(self.snapshot(), [None, None, None])

    def test_resume_replaces_stale_progress_without_replaying_a_completed_member(self):
        for strict in (False, True):
            for statuses in (("running", "unknown"), ("current", "updated")):
                with self.subTest(strict=strict, statuses=statuses):
                    self._check_changed_group(strict, statuses)

    def _check_changed_group(self, strict, statuses):
        members = [self.writer, self.member]

        def preview(entry, request):
            return transfer._describe(entry, request, self.payload)

        with patch.object(transfer, "_protected", side_effect=preview):
            plan = transfer.plan(members, version=self.request["version"], preview=False,
                                 record=self.record, strict=strict)
        self.assertEqual(plan["status"], "ready")
        key = plan["plan_id"]
        directory = self.store.directory() / key
        transfer._save(directory / "started", {"at": transfer._now()}, new=True)
        for entry, status in zip(members, statuses):
            transfer._save(transfer._progress(directory, entry), {"status": status}, new=True)
        completed = statuses == ("current", "updated")
        self.assertEqual(transfer.operate("show", key)["status"], "complete" if completed else "running")

        if completed:
            current = {"status": "current", "release": self.payload["target"]}
            with patch.object(transfer, "_protected", return_value=current) as verify:
                self.assertEqual(transfer.operate("resume", key)["status"], "complete")
                self.assertEqual(verify.call_count, len(members))
                for call in verify.call_args_list:
                    self.assertEqual(len(call.args), 2)
                    self.assertEqual(call.args[1]["readback"], self.payload["target"])

        # Only the peer's input changes. Every original grant remains current.
        self.replace_identical(self.requirements)
        for entry in members:
            for grant in ("update", "shared"):
                self.store.verify(entry, grant)
        with patch.object(transfer, "_protected") as installer:
            for action in ("resume", "show", "resume"):
                result = transfer.operate(action, key)
                self.assertEqual(result["status"], "held", result)
                self.assertEqual({row["name"] for row in result["projects"]}, {"first", "record"})
                for row in result["projects"]:
                    self.assertEqual(row["status"], "held")
                    self.assertIs(row.get("completed_previously", False), completed)
                installer.assert_not_called()

    def test_replaced_target_pin_stops_the_resumed_writer_after_confirmation(self):
        self.reserve()
        control = self.control(resume=True)
        with control.locks:
            self.assertTrue(control.confirm(self.resume))
            self.replace_identical(self.target / "pin.json")
            before = self.snapshot()
            with self.assertRaises(Refusal):
                control.before_write("shared")
            self.assertFalse(control.started)
            self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
