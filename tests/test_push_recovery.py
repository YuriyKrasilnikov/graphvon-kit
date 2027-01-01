"""A verified release and its installed instance have separate identities."""

from contextlib import ExitStack, chdir
import errno
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import test_push_upgrade as push
    from graphvon import recovery
    from graphvon.contracts import Refusal
finally:
    del sys.path[0]

entry = push.entry


class MoveTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(recovery.writer(folder))
        self.source, self.target = folder / "prepared", folder / "next"
        self.source.mkdir(mode=0o700)
        (self.source / "marker").write_bytes(b"source")
        self.original = self.source.stat()

    def test_only_an_unsupported_flag_can_use_a_new_reservation(self):
        for error in (errno.EEXIST, errno.EACCES, errno.EIO, errno.EXDEV):
            with self.subTest(error=error), patch.object(recovery, "_noreplace", return_value=error), \
                    patch.object(os, "mkdir", side_effect=AssertionError("unexpected reservation")):
                with self.assertRaises(Refusal):
                    recovery._move_instance(self.source, self.target)
                self.assertFalse(self.target.exists())
                self.assertTrue(os.path.samestat(self.original, self.source.stat()))
        for error in (errno.ENOSYS, errno.EOPNOTSUPP, errno.EINVAL):
            with self.subTest(error=error), patch.object(recovery, "_noreplace", return_value=error):
                with ExitStack() as moving:
                    entry.obtain._hold(self.source, moving, exclusive=True)
                    recovery._move_instance(self.source, self.target, moving=moving)
                with ExitStack() as reopened:
                    fd = entry.obtain._hold(self.target, reopened, exclusive=True)
                    self.assertTrue(os.path.samestat(self.original, os.fstat(fd)))
                self.assertFalse(self.source.exists())
                self.assertEqual((self.target / "marker").read_bytes(), b"source")
                self.source, self.target = self.target, self.source

    @patch.object(recovery, "_noreplace", return_value=errno.EINVAL)
    def test_never_claim_an_existing_or_interrupted_reservation(self, _):
        for kind in ("empty", "file", "interrupted"):
            with self.subTest(kind=kind):
                if kind == "file":
                    self.target.write_bytes(b"foreign")
                elif kind == "empty":
                    self.target.mkdir(mode=0o700)
                else:
                    with patch.object(os, "rename", side_effect=OSError(errno.EIO, "lost reply")), \
                            self.assertRaises(Refusal):
                        recovery._move_instance(self.source, self.target)
                observed = entry.snapshot(self.source.parent)
                with patch.object(os, "rename", side_effect=AssertionError("occupied")), self.assertRaises(Refusal):
                    recovery._move_instance(self.source, self.target)
                self.assertEqual(entry.snapshot(self.source.parent), observed)
                if kind == "file":
                    self.target.unlink()
                else:
                    self.target.rmdir()

    @patch.object(recovery, "_noreplace", return_value=errno.EINVAL)
    def test_uncertain_reply_after_the_move_never_replays_it(self, _):
        rename = os.rename

        def stopped(*args, **kwargs):
            rename(*args, **kwargs)
            raise OSError(errno.EIO, "reply lost")

        with patch.object(os, "rename", side_effect=stopped) as attempt, self.assertRaises(Refusal):
            recovery._move_instance(self.source, self.target)
        self.assertEqual(attempt.call_count, 1)
        self.assertFalse(self.source.exists())
        self.assertTrue(os.path.samestat(self.original, self.target.stat()))
        self.assertEqual((self.target / "marker").read_bytes(), b"source")


class MetadataTests(unittest.TestCase):
    def test_only_verified_installer_times_can_differ(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        site = folder / "venv/lib/python3.14/site-packages"
        yaml = Path("pyyaml-6.0.4-cp314.whl")
        graphvon = site / "graphvon-0.6.2a4.dist-info"
        dependency = site / "pyyaml-6.0.4.dist-info"

        def generate(path, seconds, nanos, *, other=None):
            path.mkdir(parents=True, exist_ok=True)
            data = dict(timestamp=dict(secs_since_epoch=seconds, nanos_since_epoch=nanos),
                        commit=None, tags=None, env=other or {}, directories={})
            raw = json.dumps(data, separators=(",", ":")).encode()
            (path / "uv_cache.json").write_bytes(raw)
            row = (path.name + "/uv_cache.json,").encode() + recovery._record_value(raw) + b"\n"
            (path / "RECORD").write_bytes(b"unrelated,,\n" + row)

        def compare():
            entries, identity = recovery._pin_tree(folder)
            return recovery._comparison_tree(folder, entries, yaml), identity

        generate(graphvon, 1700000000, 10)
        generate(dependency, 1700000000, 20)
        expected, original = compare()
        generate(graphvon, 1701000000, 11)
        generate(dependency, 1701000000, 25)
        before = entry.snapshot(folder)
        actual, updated = compare()
        self.assertEqual(actual, expected)
        self.assertNotEqual(original, updated)
        self.assertEqual(entry.snapshot(folder), before)
        for package in (graphvon, dependency):
            for seconds, nanos in ((True, 0), (0, 10**9), (-1, 0), (1, "0")):
                generate(package, seconds, nanos)
                with self.assertRaisesRegex(Refusal, "timestamp"):
                    compare()
            generate(package, 1701000000, 10, other={"different": "input"})
            self.assertNotEqual(compare()[0], expected)
            generate(package, 1701000000, 10)
            record = package / "RECORD"
            valid = record.read_bytes()
            record.write_bytes(valid.replace(b"sha256=", b"sha256=x"))
            with self.assertRaisesRegex(Refusal, "RECORD"):
                compare()
            record.write_bytes(valid + valid)
            with self.assertRaisesRegex(Refusal, "RECORD"):
                compare()
            record.write_bytes(valid.replace(b"unrelated", b"changed"))
            self.assertNotEqual(compare()[0], expected)
            record.write_bytes(valid)


@push.published
class PushRecoveryTests(unittest.TestCase):
    def setUp(self):
        # Reuse the released-client fixture without building a candidate
        # wheel or running the unrelated transfer and return scenarios.
        self.case = push.PushUpgradeTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def test_a_second_verified_bundle_cannot_restore_a_damaged_pin(self):
        case = self.case
        case.damage()
        entry = push.entry
        obtain = entry.obtain
        before = entry.snapshot(case.storage), entry.snapshot(case.gitdir)
        with ExitStack() as locks:
            fd = obtain._hold(case.initial, locks, exclusive=True)
            original = obtain._pinned(case.initial, fd)
            self.assertEqual(original.release.version, push.PRIOR)
            reader = case.client(push.PRIOR)
            clean = reader.parent.parent.parent / "bundle"
            self.assertNotEqual(original.bundle, clean)
            for bundle in (clean, original.bundle):
                self.assertTrue(bundle.is_dir())
                verified = original.release.unpack(case.preview[2], bundle, reuse=True)
                self.assertEqual(verified.sha, entry.ALPHA4_MANIFEST)
            with patch("subprocess.Popen", side_effect=AssertionError("unexpected execution")):
                with self.assertRaisesRegex(Refusal, "retained installation changed"):
                    obtain._supply(case.initial, fd, switching=True)
        # The original released launcher is outside the affected installation.
        # Supplying it again cannot convert an existing pin to a manual reference.
        denied = case.obtain(push.PRIOR, "--switch", *case.target(push.PRIOR),
                             "--from-python", reader, "--from-bundle", clean,
                             "--from-record", case.records[push.PRIOR],
                             "--profile", case.initial / "selection.json", code=2)
        self.assertIn("Manual source differs", denied.stderr)
        case.assert_binding(original.python)
        self.assertEqual((entry.snapshot(case.storage), entry.snapshot(case.gitdir)), before)

    def recovery_inputs(self):
        case = self.case
        self.enterContext(chdir(case.root))
        self.enterContext(patch.dict(os.environ, case.env, clear=True))
        profile = case.base / "original.json"
        profile.write_bytes((case.initial / "selection.json").read_bytes())
        return (case.root, case.records[push.PRIOR], case.supply, profile)

    def check_pending(self, args, preview):
        storage = self.case.storage
        pending = entry.snapshot(storage)
        self.assertEqual(recovery.recover_pin(*args)["status"], "recovery pending")
        self.assertEqual(entry.snapshot(storage), pending)
        done = Path(preview["retained"]).parent / "done.json"
        for raw in (b"", b"{}"):
            with done.open("xb") as output:
                output.write(raw)
            try:
                changed = entry.snapshot(storage)
                for options in ({}, dict(decision=preview["plan_id"], coordinated=True)):
                    with self.assertRaises(Refusal):
                        recovery.recover_pin(*args, **options)
                    self.assertEqual(entry.snapshot(storage), changed)
            finally:
                done.unlink()

    def test_recovery_preserves_the_original_sender_and_resumes_every_publication(self):
        case = self.case
        case.damage()
        args = self.recovery_inputs()
        original = entry.snapshot(case.initial)
        records = entry.snapshot(case.gitdir)
        sender = case.initial / "venv/bin/python"
        pin = (case.initial / "pin.json").stat()
        before = entry.snapshot(case.storage)
        preview = recovery.recover_pin(*args)
        self.assertEqual(preview["status"], "review")
        self.assertEqual(entry.snapshot(case.storage), before)
        self.assertEqual(entry.snapshot(case.gitdir), records)
        self.assertTrue(any(name.endswith(".pyc") for name in preview["bytecode"]))
        decision = dict(decision=preview["plan_id"], coordinated=True)

        class Stop(Exception):
            pass

        def interrupt_after(operation):
            def run(*args, **kwargs):
                operation(*args, **kwargs)
                raise Stop
            return run

        with self.assertRaises(Refusal):
            recovery.recover_pin(*args, decision=preview["plan_id"])
        self.assertEqual(entry.snapshot(case.storage), before)
        # Lose each individual response after publication, starting with
        # the complete reviewed staging tree. Never reconstruct a missing pin
        # by weakening the old installation's identity.
        move = recovery._move_instance
        save = entry.obtain._save_record
        for phase, owner, name, operation in (
            ("approval", recovery, "_move_instance", move),
            ("preserve", recovery, "_move_instance", move),
            ("activate", recovery, "_move_instance", move),
            ("new pin", entry.obtain, "_save_record", save),
            ("completion", entry.obtain, "_save_record", save),
        ):
            with self.subTest(phase=phase), patch.object(owner, name, interrupt_after(operation)):
                with self.assertRaises(Stop):
                    recovery.recover_pin(*args, **decision)
                self.assertEqual(entry.snapshot(case.gitdir), records)
            if phase != "completion":
                self.check_pending(args, preview)
            if phase == "approval":
                folder = Path(preview["retained"]).parent
                stage, = [path for path in folder.iterdir() if path.is_dir()]
                foreign = stage / "pin.json"
                for link in (True, False):
                    if link:
                        foreign.symlink_to("missing")
                    else:
                        foreign.write_bytes(b"")
                    changed = entry.snapshot(case.storage)
                    for options in ({}, decision):
                        with self.assertRaises(Refusal):
                            recovery.recover_pin(*args, **options)
                        self.assertEqual(entry.snapshot(case.storage), changed)
                    foreign.unlink()
        result = recovery.recover_pin(*args, **decision)
        self.assertEqual(result["status"], "recovered")
        retained = Path(result["retained"])
        self.assertEqual(entry.snapshot(retained), original)
        self.assertTrue(os.path.samestat((retained / "pin.json").stat(), pin))
        self.assertNotEqual(result["original_pin"], result["replacement_pin"])
        self.assertFalse(any(case.initial.rglob("*.pyc")))
        case.assert_binding(sender)
        stable = entry.snapshot(case.storage)
        with patch.object(recovery, "_move_instance", side_effect=AssertionError("duplicate move")), \
                patch.object(entry.obtain, "_save_record", side_effect=AssertionError("duplicate record")):
            self.assertEqual(recovery.recover_pin(*args, **decision), result)
        self.assertEqual(entry.snapshot(case.storage), stable)
        case.check(push.PRIOR)
        self.assertEqual(entry.snapshot(case.gitdir), records)

    def test_recovery_rejects_changed_policy_and_foreign_bytecode_before_acceptance(self):
        case = self.case
        case.damage()
        args = self.recovery_inputs()
        preview = recovery.recover_pin(*args)
        settings = dict(decision=preview["plan_id"], coordinated=True)
        cache = next(case.initial.rglob("*.pyc"))
        cache.write_bytes(cache.read_bytes() + b"x")
        before = entry.snapshot(case.storage)
        with self.assertRaisesRegex(Refusal, "bytecode"):
            recovery.recover_pin(*args, **settings)
        self.assertEqual(entry.snapshot(case.storage), before)
        case.policy.write_bytes(case.policy.read_bytes() + b"\n")
        with self.assertRaisesRegex(Refusal, "Policy"):
            recovery.recover_pin(*args, **settings)
        self.assertEqual(entry.snapshot(case.storage), before)

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A3_ARCHIVE"), "Supply the third Alpha")
    def test_recovery_extends_the_choice_and_preserves_the_original_pin(self):
        case = self.case
        self.enterContext(patch.object(recovery, "_noreplace", return_value=errno.EINVAL))
        earlier = "0.6.2a3"
        case.records[earlier], case.preview = push.published_alpha(earlier)
        case.supply_release(case.preview)
        _, case.clients[earlier] = case.install_preview(case.base / earlier, earlier)
        case.obtain(earlier, *case.target(earlier), "--git", "--apply", data="apply\n", code=1)
        case.git(case.root, "add", "--", ".graphvon")
        initial, = case.storage.iterdir()
        before = entry.snapshot(initial)
        case.obtain(push.PRIOR, *case.target(push.PRIOR), "--switch", "--coordinated", data="switch\n")
        choice = entry.obtain._Choice.load(initial)
        self.assertEqual(choice.active, push.PRIOR)
        case.initial = choice.home(choice.active)
        sender = case.initial / "venv/bin/python"
        request = dict(version=1, checkout=str(case.root), policy=str(case.policy), intent="create")
        case.command(sender, "-IB", "-m", "graphvon.push_check", "install", data=json.dumps(request))
        case.original = json.loads(case.binding.read_bytes())
        case.policy_file = entry.obtain.read(case.policy)
        case.exercise()
        args = self.recovery_inputs()
        plan = recovery.recover_pin(*args)
        options = dict(decision=plan["plan_id"], coordinated=True)
        publish = entry.obtain._change

        class Stop(Exception):
            pass

        def interrupted(path, *args, **kwargs):
            result = publish(path, *args, **kwargs)
            if path == destination:
                raise Stop
            return result

        for destination in (choice.folder / "choice.json", choice.receipt_path):
            with patch.object(entry.obtain, "_change", interrupted), self.assertRaises(Stop):
                recovery.recover_pin(*args, **options)
            self.check_pending(args, plan)
            self.assertEqual(entry.snapshot(initial), before)
        result = recovery.recover_pin(*args, **options)
        self.assertEqual(result["status"], "recovered")
        latest = entry.obtain._Choice.load(initial)
        self.assertEqual(latest.pins, {**choice.pins, choice.active: result["replacement_pin"]})
        self.assertEqual(latest.active, choice.active)
        self.assertEqual(entry.snapshot(initial), before)
        case.assert_binding(sender)
        case.check(push.PRIOR)


if __name__ == "__main__":
    unittest.main()
