"""A verified release and its installed instance have separate identities."""

from contextlib import ExitStack
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import test_push_upgrade as push
    from graphvon.contracts import Refusal
finally:
    del sys.path[0]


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


if __name__ == "__main__":
    unittest.main()
