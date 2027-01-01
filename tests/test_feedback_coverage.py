"""Offline checks for optional judgments, scarce capacity and incomplete evidence."""
from contextlib import chdir, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
try:
    from graphvon import feedback, feedback_store as store
finally:
    del sys.path[0]


CALL = "a" * 32
NOTE = "b" * 32
PRIVATE = "The old sample lost its unit."


class FeedbackCoverageTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.base / "sample"
        git = self.root / ".git"
        (git / "objects").mkdir(parents=True)
        (git / "HEAD").write_text("ref: refs/heads/main\n")
        (git / "config").touch()
        home = self.base / "home"
        home.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, {"HOME": str(home)}, clear=True))
        self.version = self.enterContext(patch.object(store, "_version", return_value="0.6.2a5"))

    def cli(self, *args, data="", refused=False):
        output, error = io.StringIO(), io.StringIO()
        with (chdir(self.root), redirect_stdout(output), redirect_stderr(error),
              patch("sys.stdin", io.StringIO(data))):
            code = feedback.main(list(args))
        self.assertEqual((code, error.getvalue()), (2 if refused else 0, ""), output.getvalue())
        result = json.loads(output.getvalue())
        if refused:
            self.assertEqual(result["status"], "unavailable")
            self.assertTrue(result.keys().isdisjoint({"summary", "projects", "capacity", "judgments"}))
            self.assert_private(result)
        return result

    def assert_private(self, data):
        for item in (str(self.base), PRIVATE, CALL, NOTE):
            self.assertNotIn(item, json.dumps(data))

    def export(self, name):
        path = self.base / name
        preview = self.cli("share", "--to", str(path))
        self.cli("share", "--to", str(path), "--approve", preview["plan_id"])
        shared = json.loads(path.read_text())
        self.assertEqual(shared, preview["summary"])
        self.assertEqual(shared["format"], 2)
        self.assertTrue(shared.keys().isdisjoint({"capacity", "judgments", "recording_coverage"}))
        self.assert_private(shared)
        return path

    def test_no_note_and_no_known_gap_do_not_establish_value_or_coverage(self):
        empty = self.cli("status")
        self.assertFalse(empty["enabled"])
        self.assertEqual(empty["capacity"]["remaining"], store.MAX_ROWS)
        self.assertEqual(empty["recording_coverage"], "unknown")
        self.cli("enable")
        store.observe(self.root, "check_git", "ok", 15, id=CALL)
        report = self.cli("report")
        self.assertFalse(report["incomplete"])
        self.assertFalse(report["summary"]["incomplete"])
        self.assertEqual(report["recording_coverage"], "unknown")
        self.assertEqual(report["judgments"]["status"], "not_reported")
        self.assertEqual(report["judgments"]["events_without_notes"], 1)
        self.assertEqual(report["summary"]["by_kind"], {})
        self.assertEqual(report["summary"]["by_outcome"], {"ok": 1})

    def test_judgments_can_disagree_and_only_some_refer_to_a_call(self):
        self.cli("enable")
        store.observe(self.root, "check_git", "ok", 1, id=CALL)
        refused = "c" * 32
        store.observe(self.root, "preflight", "denied", 2, id=refused)
        self.cli("note", "missed", "--event", CALL, "--id", NOTE, "--stdin", data=PRIVATE)
        self.cli("note", "helpful", "--event", refused)
        first = self.export("first")
        self.cli("note", "helpful", "--event", CALL)
        self.cli("note", "suggestion", "--topic", "practice", "--stdin", data=PRIVATE)
        second = self.export("second")
        report = self.cli("report")
        judgments = report["judgments"]
        self.assertEqual(judgments["status"], "reported")
        self.assertEqual((judgments["notes"], judgments["unlinked_notes"]), (4, 1))
        self.assertEqual((judgments["events_with_notes"], judgments["mixed_events"]), (2, 1))
        self.assertEqual(report["summary"]["by_outcome"], {"ok": 1, "denied": 1})
        self.assertEqual(report["summary"]["linked"]["denied"], {"helpful": 1})
        self.assertEqual(report["summary"]["linked"]["ok"]["missed"], 1)
        combined = self.cli("combine", str(first), str(second), str(first))
        self.assertEqual(combined["judgments"], judgments)
        self.assertEqual(combined["recording_coverage"], "unknown")
        self.assert_private(combined)
        self.cli("grant")
        review = self.cli("review", str(self.root), str(self.root))
        self.assertEqual(review["projects"], [report["summary"]])
        self.assertEqual(review["judgments"], [judgments])
        self.assertEqual(review["recording_coverage"], ["unknown"])
        self.assert_private(review)
        self.cli("revoke")
        self.cli("review", str(self.root), refused=True)

    def test_near_full_store_preserves_the_last_link_and_exact_retry(self):
        self.assertEqual(store.MAX_ROWS, 4096)
        self.version.return_value = "0.6.2a4"
        self.cli("enable")
        self.cli("grant")
        # Prepare the interior in one transaction. Exercise both sides of
        # the actual boundary through the ordinary event and note writers.
        with store._store(self.root) as current:
            db, _, _, version, check = current
            db.execute("BEGIN IMMEDIATE")
            for i in range(4094):
                store._publish(db, dict(id=f"{i:032x}", at=1, version=version, operation="apply",
                                        outcome="ok", elapsed_ms=1))
            check()
            db.commit()
        store.observe(self.root, "check_update", "ok", 2, id=CALL)
        before = self.cli("status")
        self.assertEqual(before["capacity"], dict(limit=4096, used=4095, remaining=1, full=False))
        request = ("note", "missed", "--topic", "upgrade", "--id", NOTE, "--event", CALL, "--stdin")
        saved = self.cli(*request, data=PRIVATE)
        self.assertEqual(saved["event"], CALL)
        self.assertEqual(self.cli("status")["capacity"], dict(limit=4096, used=4096, remaining=0, full=True))
        self.assertEqual(self.cli(*request, data=PRIVATE), saved)
        refusal = self.cli("note", "suggestion", "--stdin", data=PRIVATE, refused=True)
        self.assertEqual(refusal["code"], "capacity")
        self.assertEqual(store.observe(self.root, "apply", "ok", 3), "full")

        self.version.return_value = "0.6.2a5"
        self.assertFalse(self.cli("status")["enabled"])
        self.cli("review", str(self.root), refused=True)
        self.cli("enable")
        self.assertFalse(self.cli("status")["review"])
        self.assertEqual(self.cli(*request, data=PRIVATE), saved)
        self.cli(*request, data="Conflicting explanation", refused=True)
        report = self.cli("report")
        self.assertEqual(report["capacity"]["remaining"], 0)
        self.assertEqual(report["recording_coverage"], "incomplete")
        self.assertEqual(self.cli("status")["recording_coverage"], "incomplete")
        self.assertEqual(len(report["events"]), 4095)
        self.assertEqual(report["events"][-1]["id"], CALL)
        self.assertEqual(report["notes"], [saved])
        self.assertEqual(report["summary"]["linked"]["ok"], {"missed": 1})
        self.assertEqual(report["summary"]["versions"], {"0.6.2a4": 4096})
        self.cli("grant")
        self.assertEqual(self.cli("review", str(self.root))["recording_coverage"], ["incomplete"])

    def test_clear_separates_histories_even_if_local_identifiers_are_reused(self):
        self.cli("enable")
        self.cli("grant")
        store.observe(self.root, "check_update", "ok", 2, id=CALL)
        note = ("note", "missed", "--id", NOTE, "--event", CALL)
        self.cli(*note)
        first = self.export("before")
        self.cli("clear")
        empty = self.cli("status")
        self.assertFalse(empty["enabled"] or empty["review"])
        self.assertEqual(empty["capacity"]["used"], 0)
        self.cli("enable")
        self.cli("review", str(self.root), refused=True)
        self.cli(*note, refused=True)
        store.observe(self.root, "check_update", "ok", 2, id=CALL)
        self.cli(*note)
        second = self.export("after")
        combined = self.cli("combine", str(first), str(second))
        self.assertEqual(combined["summary"]["events"], 2)
        self.assertEqual(combined["judgments"]["notes"], 2)
        self.assertEqual(combined["judgments"]["events_with_notes"], 2)
        self.assert_private(combined)

    def test_unavailable_storage_cannot_look_empty_or_disclose_a_note(self):
        self.cli("enable")
        self.cli("note", "missed", "--id", NOTE, "--stdin", data=PRIVATE)
        with patch.object(store, "locked", side_effect=BlockingIOError(PRIVATE)):
            for op in ("status", "report"):
                with self.subTest(operation=op):
                    self.assertEqual(self.cli(op, refused=True)["code"], "busy")
        self.assertEqual(self.cli("report")["notes"][0]["id"], NOTE)


if __name__ == "__main__":
    unittest.main()
