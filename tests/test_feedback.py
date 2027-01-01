"""Offline opt-in, observation and explicit handoff in two disposable Git roots."""

from contextlib import chdir, closing, redirect_stderr, redirect_stdout
import errno
import io
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SOURCE))
try:
    from graphvon import ai_docs, feedback, feedback_store as store, hook
    from graphvon import feedback_report as reports
    from graphvon import manage
    from graphvon.contracts import Grant
    from graphvon.manage_store import Store
finally:
    del sys.path[0]


# Run the same implementation in a fresh isolated interpreter for each CLI call.
START = ("import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); "
         "runpy.run_module(sys.argv.pop(1), run_name='__main__', alter_sys=True)")
PRIVATE = "a private example"
EVENT = "a" * 32
NOTE = "b" * 32


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.base / "home"
        self.home.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, {
            "HOME": str(self.home), "PATH": os.environ["PATH"], "UV_OFFLINE": "1",
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_OPTIONAL_LOCKS": "0",
        }, clear=True))
        self.a, self.b = self.base / "first", self.base / "second"
        for root in (self.a, self.b):
            subprocess.run(["git", "init", "-q", "--template=", root], check=True)

    def invoke(self, cwd, module, *args, data=""):
        return subprocess.run(
            [sys.executable, "-I", "-B", "-c", START, SOURCE, "graphvon." + module, *args],
            input=data, cwd=cwd, capture_output=True, text=True, timeout=15,
        )

    def cli(self, cwd, *args, data="", refused=False):
        result = self.invoke(cwd, "feedback", *args, data=data)
        self.assertEqual((result.returncode, result.stderr), (2 if refused else 0, ""), result.stdout)
        row = json.loads(result.stdout)
        if refused:
            self.assertEqual(row["status"], "unavailable")
            self.assertTrue(row.keys().isdisjoint({"events", "notes", "summary", "projects"}))
            self.assert_redacted(row)
        return row

    def assert_redacted(self, row):
        for value in (str(self.base), EVENT, NOTE, PRIVATE):
            self.assertNotIn(value, json.dumps(row))

    def test_collection_is_local_disabled_by_default_and_erasable(self):
        self.assertFalse(self.cli(self.a, "status")["enabled"])
        store.observe(self.a, "check_update", "ok", 8)
        self.assertEqual(list(self.home.iterdir()), [])
        self.cli(self.a, "enable")
        store.observe(self.a, "check_update", "ok", 8)
        store.observe(self.b, "check_update", "ok", 8)
        self.assertEqual(len(store.read(self.a)["events"]), 1)
        self.assertFalse(store.read(self.b)["enabled"])
        self.assertEqual(store.read(self.b)["events"], [])
        self.cli(self.b, "note", "helpful", refused=True)
        self.cli(self.a, "grant")
        with patch.object(store, "_version", return_value="9.9.9a1"):
            changed = store.read(self.a)
            self.assertFalse(changed["enabled"] or changed["review"])
            store.observe(self.a, "apply", "ok", 9)
            self.assertEqual(store.read(self.a), changed)
        self.cli(self.a, "disable")
        self.cli(self.base, "review", self.a, refused=True)
        before = store.read(self.a)
        self.assertFalse(before["enabled"] or before["review"])
        store.observe(self.a, "check_update", "held", 4)
        self.assertEqual(store.read(self.a), before)
        self.cli(self.a, "clear")
        self.assertEqual(store.read(self.a), store.read(self.b))
        self.assertEqual([p.name for p in self.a.iterdir()], [".git"])

    def test_caller_outcomes_and_feedback_are_counted_separately(self):
        store.configure(self.a, "enable")
        empty = self.cli(self.a, "report")["summary"]
        self.assertTrue(empty["incomplete"])
        self.assertIsNone(empty["timing"]["total_ms"])
        for _ in range(2):
            store.observe(self.a, "check_update", "ok", 0, id=EVENT)
        store.observe(self.a, "switch", "unknown", None)
        args = ("note", "missed", "--topic", "hooks", "--event", EVENT, "--id", NOTE, "--stdin")
        row = self.cli(self.a, *args, data=PRIVATE + "\n")
        self.assertEqual(row["id"], NOTE)
        self.assertEqual(self.cli(self.a, *args, data=PRIVATE), row)
        self.cli(self.a, *args, data=PRIVATE + " changed", refused=True)
        self.cli(self.a, "note", "helpful", "--event", "c" * 32, refused=True)
        self.cli(self.a, "note", "missed", "--stdin", data="x" * 1001, refused=True)
        store.note(self.a, "helpful", event=EVENT)
        store.note(self.a, "missed")
        report = self.cli(self.a, "report")
        self.assertEqual([r["text"] for r in report["notes"] if r["id"] == NOTE], [PRIVATE])
        summary = report["summary"]
        self.assert_redacted(summary)
        self.assertEqual((summary["events"], summary["notes"], summary["unlinked"]), (2, 3, 1))
        self.assertEqual(summary["by_outcome"], {"ok": 1, "unknown": 1})
        self.assertEqual(summary["linked"], {"ok": {"missed": 1, "helpful": 1}})
        self.assertEqual(summary["timing"], {"measured": 1, "missing": 1, "total_ms": 0})
        self.assertTrue(summary["incomplete"])

    def test_a_reader_needs_each_current_grant_after_restart(self):
        for root in (self.a, self.b):
            store.configure(root, "enable")
        store.note(self.a, "suggestion", text=PRIVATE, id=NOTE)
        store.observe(self.b, "ai_docs", "denied", 6, id=EVENT)
        self.cli(self.base, "review", self.a, refused=True)
        self.cli(self.a, "grant")
        one = self.cli(self.base, "review", self.a, self.a)
        self.assertEqual([item["notes"] for item in one["projects"]], [1])
        self.cli(self.base, "review", self.a, self.b, refused=True)
        self.cli(self.b, "grant")
        both = self.cli(self.base, "review", self.a, self.b)
        self.assert_redacted(both)
        self.assertCountEqual([(r["events"], r["notes"]) for r in both["projects"]], [(0, 1), (1, 0)])
        self.cli(self.b, "revoke")
        self.cli(self.base, "review", self.a, self.b, refused=True)
        self.assertEqual(self.cli(self.base, "review", self.a), one)
        with self.assertRaises(PermissionError):
            store.read(self.b, shared=True)

    def test_only_an_unchanged_selection_and_recipient_can_receive_a_copy(self):
        folder = self.base / "recipient"
        folder.mkdir(mode=0o700)
        first, second = folder / "first", folder / "second"
        store.configure(self.a, "enable")
        store.observe(self.a, "apply", "ok", 5, id=EVENT)
        self.cli(self.a, "share", "--to", self.b / "report", refused=True)
        preview = self.cli(self.a, "share", "--to", first)
        self.assertEqual(preview["status"], "preview")
        self.assertRegex(preview["plan_id"], "^[a-f0-9]{64}$")
        self.assertEqual(list(folder.iterdir()), [])
        self.cli(self.a, "share", "--to", second, "--approve", preview["plan_id"], refused=True)
        store.note(self.a, "obstructed", text=PRIVATE, id=NOTE)
        self.cli(self.a, "share", "--to", first, "--approve", preview["plan_id"], refused=True)
        self.assertEqual(list(folder.iterdir()), [])
        store.configure(self.b, "enable")
        store.observe(self.b, "ai_docs", "denied", 4)
        for root, path in ((self.a, first), (self.b, second)):
            plan = self.cli(root, "share", "--to", path)
            self.assert_redacted(plan["summary"])
            sent = self.cli(root, "share", "--to", path, "--approve", plan["plan_id"])
            self.assertEqual(sent["status"], "shared")
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(json.loads(path.read_bytes()), plan["summary"])
        retained = first.read_bytes()
        self.cli(self.a, "share", "--to", first, refused=True)
        self.cli(self.a, "clear")
        self.assertEqual(first.read_bytes(), retained)
        result = self.cli(self.base, "combine", first, second, first)
        self.assert_redacted(result)
        self.assertEqual((result["reports"], result["duplicates"]), (2, 1))
        self.assertEqual(result["summary"]["by_outcome"], {"ok": 1, "denied": 1})
        self.assertEqual(result["summary"]["timing"]["total_ms"], 9)
        second.write_text(json.dumps({**plan["summary"], "text": PRIVATE}), encoding="utf-8")
        self.cli(self.base, "combine", first, second, refused=True)

    def snapshot(self, root, name):
        path = self.base / name
        plan = reports.share(root, path)
        self.assertFalse(path.exists())
        sent = reports.share(root, path, plan["plan_id"])
        self.assertEqual(sent["status"], "shared")
        self.assertEqual(json.loads(path.read_bytes()), plan["summary"])
        self.assert_redacted(plan["summary"])
        return path

    def record_pair(self, root):
        # Even the local IDs and clock agree across these independent histories.
        with patch.object(store.time, "time", return_value=1780000008):
            store.configure(root, "enable")
            store.observe(root, "check_update", "ok", 7, id=EVENT)
            store.note(root, "missed", topic="upgrade", event=EVENT, text=PRIVATE, id=NOTE)

    def test_independent_equal_summaries_count_twice_but_a_copy_counts_once(self):
        for root in (self.a, self.b):
            self.record_pair(root)
        self.assertEqual(reports.summary(store.read(self.a)), reports.summary(store.read(self.b)))
        a, b = self.snapshot(self.a, "one"), self.snapshot(self.b, "two")
        result = reports.combine([a, b, a])
        self.assertEqual((result["reports"], result["duplicates"]), (2, 1))
        totals = result["summary"]
        self.assertEqual((totals["events"], totals["notes"], totals["timing"]["total_ms"]), (2, 2, 14))
        self.assertEqual(totals["linked"], {"ok": {"missed": 2}})
        handles = set()
        for root, path in ((self.a, a), (self.b, b)):
            text = path.read_text(encoding="utf-8")
            with store.locked(root) as state:
                self.assertNotIn(state.generation, text)
            self.assertNotIn("1780000008", text)
            document = json.loads(text)
            self.assertEqual(document["descriptions"], [])
            event, = (r for r in document["observations"] if "operation" in r)
            note, = (r for r in document["observations"] if "kind" in r)
            self.assertEqual(set(event), {"handle", "day", "version", "operation", "outcome", "elapsed_ms"})
            self.assertEqual(set(note), {"handle", "day", "version", "kind", "topic", "event"})
            self.assertEqual(note["event"], event["handle"])
            for item in (event, note):
                self.assertRegex(item["handle"], "^[a-f0-9]{64}$")
                handles.add(item["handle"])
        self.assertEqual(len(handles), 4)

    def test_overlapping_snapshots_after_a_grant_change_count_only_new_rows(self):
        self.record_pair(self.a)
        earlier = self.snapshot(self.a, "early")
        store.configure(self.a, "grant")
        store.configure(self.a, "revoke")
        store.observe(self.a, "preflight", "denied", None)
        store.note(self.a, "helpful", event=EVENT)
        later = self.snapshot(self.a, "later")
        result = reports.combine([later, earlier])
        totals = result["summary"]
        self.assertEqual((totals["events"], totals["notes"]), (2, 2))
        self.assertEqual(totals["by_outcome"], {"ok": 1, "denied": 1})
        self.assertEqual(totals["timing"], {"measured": 1, "missing": 1, "total_ms": 7})
        self.assertEqual(totals["linked"], {"ok": {"missed": 1, "helpful": 1}})
        self.assertEqual(result["repeated_observations"], 2)

    def test_clear_starts_new_observations_even_when_both_ids_are_reused(self):
        self.record_pair(self.a)
        earlier = self.snapshot(self.a, "early")
        store.configure(self.a, "clear")
        self.record_pair(self.a)
        later = self.snapshot(self.a, "later")
        totals = reports.combine([earlier, later])["summary"]
        self.assertEqual((totals["events"], totals["notes"]), (2, 2))

    def test_a_contradiction_under_one_handle_withholds_the_entire_result(self):
        for root, delay in ((self.a, 3), (self.b, 11)):
            store.configure(root, "enable")
            store.observe(root, "ai_docs", "denied", delay, id=EVENT)
        a, b = self.snapshot(self.a, "one"), self.snapshot(self.b, "two")
        first, second = (json.loads(p.read_bytes()) for p in (a, b))
        self.assertIn("observations", first)
        second["observations"][0]["handle"] = first["observations"][0]["handle"]
        b.write_text(json.dumps(second), encoding="utf-8")
        self.assertEqual(reports.combine([b])["summary"]["timing"]["total_ms"], 11)
        self.cli(self.base, "combine", a, b, refused=True)

    def test_old_totals_without_observation_identity_cannot_be_combined(self):
        self.record_pair(self.a)
        path = self.snapshot(self.a, "summary")
        old = reports.summary(store.read(self.a))
        old.pop("operations", None)
        old.pop("feedback", None)
        path.write_text(json.dumps(old), encoding="utf-8")
        result = self.cli(self.base, "combine", path, refused=True)
        self.assertEqual(result["code"], "legacy_summary")

    def test_same_total_delay_and_same_outcomes_can_hide_a_different_slow_handler(self):
        for root, slow, fast in ((self.a, "preflight", "ai_docs"), (self.b, "ai_docs", "preflight")):
            with patch.object(store, "_version", return_value="1.2.3"):
                store.configure(root, "enable")
                store.observe(root, slow, "denied", 90, id=EVENT)
                store.observe(root, fast, "neutral", 10)
            with patch.object(store, "_version", return_value="1.2.4"):
                store.configure(root, "enable")
                store.note(root, "obstructed", event=EVENT, topic="performance", text=PRIVATE)
            store.configure(root, "enable")
            store.configure(root, "grant")
        review = self.cli(self.base, "review", self.a, self.b)
        self.assert_redacted(review)
        first, second = review["projects"]
        self.assertEqual(first["timing"], second["timing"])
        self.assertEqual(first["by_outcome"], second["by_outcome"])
        for row, slow in ((first, "preflight"), (second, "ai_docs")):
            self.assertTrue(row.keys().isdisjoint({"descriptions", "observations"}))
            self.assertIn("operations", row)
            operation = row["operations"][slow]
            self.assertEqual(operation["timing"], {"measured": 1, "missing": 0, "total_ms": 90})
            self.assertEqual(operation["by_outcome"], {"denied": 1})
            self.assertEqual(operation["versions"], {"1.2.3": 1})
            self.assertEqual(row["feedback"], [dict(kind="obstructed", topic="performance",
                version="1.2.4", operation=slow, event_version="1.2.3", outcome="denied", count=1)])
        totals = reports.combine([self.snapshot(self.a, "one"), self.snapshot(self.b, "two")])["summary"]
        self.assertCountEqual(totals["feedback"], first["feedback"] + second["feedback"])
        for operation in ("preflight", "ai_docs"):
            self.assertEqual(totals["operations"][operation]["timing"]["total_ms"], 100)

    def test_descriptions_require_exact_approval_and_never_copy_private_notes(self):
        self.record_pair(self.a)
        other = "c" * 32
        store.note(self.a, "missed", topic="upgrade", text=PRIVATE, id=other, event=EVENT)
        store.configure(self.a, "grant")
        first, second = self.base / "first-copy", self.base / "second-copy"
        explanation = "The installation check missed a stale selection."
        args = ("share", "--to", first, "--describe", NOTE, "--stdin")
        plan = self.cli(self.a, *args, data=explanation + "\r\n")
        self.assert_redacted(plan["summary"])
        selected, = plan["summary"]["descriptions"]
        self.assertEqual(selected["description"], explanation)
        self.assertEqual((selected["kind"], selected["topic"], selected["operation"], selected["outcome"]),
                         ("missed", "upgrade", "check_update", "ok"))
        self.assertNotIn(other, json.dumps(plan))
        approve = ("--approve", plan["plan_id"])
        self.cli(self.a, *args, *approve, data=explanation + " Changed.", refused=True)
        self.cli(self.a, "share", "--to", first, "--describe", other, "--stdin", *approve,
                 data=explanation, refused=True)
        self.cli(self.a, "share", "--to", first, *approve, refused=True)
        self.assertFalse(first.exists())
        self.cli(self.a, *args, *approve, data=explanation)
        self.assertEqual(json.loads(first.read_bytes()), plan["summary"])
        self.assertIn(PRIVATE, [r["text"] for r in store.read(self.a)["notes"]])
        live = self.cli(self.base, "review", self.a)
        self.assert_redacted(live)
        self.assertNotIn(explanation, json.dumps(live))
        other_args = ("share", "--to", second, "--describe", other, "--stdin")
        next_plan = self.cli(self.a, *other_args, data=explanation)
        self.cli(self.a, *other_args, "--approve", next_plan["plan_id"], data=explanation)
        combined = self.cli(self.base, "combine", first, second, second)["summary"]
        self.assert_redacted(combined)
        self.assertEqual((combined["events"], combined["notes"]), (1, 2))
        descriptions = combined["descriptions"]
        self.assertEqual([item["description"] for item in descriptions], [explanation, explanation])
        self.assertEqual(len({item["handle"] for item in descriptions}), 2)
        self.assertIn(selected, descriptions)

    def test_description_requires_one_note_and_a_single_bounded_line(self):
        self.record_pair(self.a)
        path = self.base / "copy"
        args = ("share", "--to", str(path))
        for options, data in (
                (("--describe", NOTE), ""), (("--stdin",), "explanation"),
                (("--describe", EVENT, "--stdin"), "explanation"),
                (("--describe", "c" * 32, "--stdin"), "explanation"),
                (("--describe", NOTE, "--stdin"), "\n"),
                (("--describe", NOTE, "--stdin"), "first\nsecond"),
                (("--describe", NOTE, "--stdin"), "x" * 501)):
            with self.subTest(options=options, length=len(data)), patch("sys.stdin", io.StringIO(data)):
                self.assert_withheld(self.a, *args, *options)
        self.assertFalse(path.exists())
        line = "x" * 500
        plan = self.cli(self.a, *args, "--describe", NOTE, "--stdin", data=line + "\n")
        self.assertEqual(plan["summary"]["descriptions"][0]["description"], line)
        self.assertFalse(path.exists())

    def test_busy_store_does_not_change_a_real_offline_check_or_repeat_it(self):
        def check():
            result = self.invoke(self.a, "obtain", "--check-update", "--preview", "9.8.7a1",
                                 "--offline", self.base, "--record", self.base / "unused.json")
            self.assertEqual((result.returncode, result.stdout), (2, ""), result.stderr)
            self.assertIn("No checkout pin", json.loads(result.stderr)["reason"])
            return result.stderr

        baseline = check()
        self.assertEqual(store.read(self.a)["events"], [])
        store.configure(self.a, "enable")
        self.assertEqual(check(), baseline)
        event, = store.read(self.a)["events"]
        self.assertEqual(set(event), {"id", "at", "version", "operation", "outcome", "elapsed_ms"})
        self.assertEqual((event["operation"], event["outcome"]), ("check_update", "held"))
        self.assertEqual(event["version"], store._version())
        self.assertNotEqual(event["version"], "9.8.7a1")
        self.assertGreaterEqual(event["elapsed_ms"], 0)
        # An exact file handoff excludes new observations, unlike a live
        # report. Neither case may change the primary operation's verdict.
        with store.locked(self.a):
            self.assertEqual(check(), baseline)
        self.assertEqual(store.read(self.a)["events"], [event])
        with store.locked(self.a, snapshot=True) as snapshot:
            self.assertEqual(check(), baseline)
            snapshot.recheck()
            self.assertEqual(snapshot["events"], [event])
            self.assertEqual(snapshot.remaining, store.MAX_ROWS - 1)
        refreshed = store.read(self.a)
        self.assertEqual([e["outcome"] for e in refreshed["events"]], ["held", "held"])
        self.assertEqual(refreshed.remaining, store.MAX_ROWS - 2)
        store.configure(self.a, "clear")
        self.assertEqual(check(), baseline)
        self.assertEqual(store.read(self.a)["events"], [])

    def test_one_patch_has_independent_hook_decisions_even_on_write_failure(self):
        event = json.dumps({
            "hook_event_name": "PreToolUse", "tool_name": "apply_patch", "cwd": str(self.a),
            "tool_input": {"command": f"*** Begin Patch\n*** Add File: example\n+{PRIVATE}\n*** End Patch\n"},
        })
        context = SimpleNamespace(root=self.a, grants=(Grant("add", "example"),))
        insert = store._publish

        def interrupt(db, row):
            insert(db, row)
            raise OSError(PRIVATE)

        def call(main, *args):
            out, err = io.StringIO(), io.StringIO()
            with (patch("sys.stdin", io.StringIO(event)), redirect_stdout(out), redirect_stderr(err)):
                self.assertEqual(main(*args), 0)
            self.assertEqual(err.getvalue(), "")
            return json.loads(out.getvalue())

        # Only the assignment and remote checks are synthetic. Both hooks inspect the same patch.
        with (chdir(self.a), patch.object(hook, "resolve_installation", return_value=SimpleNamespace(context=context)),
              patch.object(hook, "check_checkout"), patch.object(hook, "check_source_basis") as basis):
            original = call(hook.main, []), call(ai_docs.main)
            self.assertEqual(original[0], {})
            self.assertEqual(original[1]["hookSpecificOutput"]["permissionDecision"], "deny")
            store.configure(self.a, "enable")
            self.assertEqual((call(hook.main, []), call(ai_docs.main)), original)
            saved = store.read(self.a)["events"]
            self.assertEqual([(e["operation"], e["outcome"]) for e in saved],
                             [("preflight", "neutral"), ("ai_docs", "denied")])
            self.assertEqual(len({e["id"] for e in saved}), 2)
            self.assert_redacted(saved)
            with patch.object(store, "_publish", side_effect=interrupt) as publish:
                self.assertEqual((call(hook.main, []), call(ai_docs.main)), original)
                self.assertEqual(publish.call_count, 2)
            self.assertEqual(basis.call_count, 3)
        recovered = store.read(self.a)
        self.assertEqual(recovered["events"], saved)
        self.assertTrue(recovered["incomplete"])
        self.assertFalse((self.a / "example").exists())

    def prepare_profile_change(self):
        profile = self.a / ".git/graphvon/adoption/profile.json"
        profile.parent.mkdir(parents=True)
        profile.write_bytes(b'{"revision":1}')
        pending = profile.with_name("next")
        pending.write_bytes(b'{"revision":2}')
        store.configure(self.a, "enable")
        store.note(self.a, "missed", id=NOTE, text=PRIVATE)
        return profile, pending, store.read(self.a)["notes"]

    def assert_withheld(self, cwd, *args):
        out, err = io.StringIO(), io.StringIO()
        with chdir(cwd), redirect_stdout(out), redirect_stderr(err):
            code = feedback.main(list(args))
        self.assertEqual((code, err.getvalue()), (2, ""))
        row = json.loads(out.getvalue())
        self.assertEqual(row["status"], "unavailable")
        self.assertTrue(row.keys().isdisjoint({"summary", "projects", "events", "notes"}))
        self.assert_redacted(row)

    def test_shared_review_rechecks_the_first_profile_after_the_last_summary(self):
        profile, pending, notes = self.prepare_profile_change()
        store.configure(self.b, "enable")
        store.configure(self.a, "grant")
        store.configure(self.b, "grant")
        summarize = reports.summary

        def change_on_second(state):
            result = summarize(state)
            if not state["notes"]:
                pending.replace(profile)
            return result

        with patch.object(reports, "summary", change_on_second):
            self.assert_withheld(self.base, "review", str(self.a), str(self.b))
        self.assertFalse(pending.exists())
        self.assertEqual(store.read(self.a)["notes"], notes)
        self.assertFalse(store.read(self.a)["review"])
        self.assertTrue(store.read(self.b, shared=True)["review"])

    def test_handoff_rechecks_after_the_private_copy_is_flushed(self):
        profile, pending, notes = self.prepare_profile_change()
        folder = self.base / "recipient"
        folder.mkdir(mode=0o700)
        destination = folder / "summary"
        plan = reports.share(self.a, destination)
        sync = os.fsync

        def change_on_flush(fd):
            sync(fd)
            if pending.exists() and any(os.path.samestat(os.fstat(fd), p.stat()) for p in folder.iterdir()):
                pending.replace(profile)

        with patch.object(os, "fsync", change_on_flush):
            self.assert_withheld(self.a, "share", "--to", str(destination), "--approve", plan["plan_id"])
        self.assertFalse(pending.exists())
        self.assertEqual(list(folder.iterdir()), [])
        self.assertEqual(store.read(self.a)["notes"], notes)
        self.assertFalse(store.read(self.a)["enabled"])

    def test_unreadable_consent_cannot_confirm_a_change_or_an_empty_report(self):
        store.configure(self.a, "enable")
        store.configure(self.a, "grant")
        store.observe(self.a, "apply", "ok", 1, id=EVENT)
        original = store.read(self.a, shared=True)
        self.assertEqual([row["id"] for row in original["events"]], [EVENT])
        location = store._location()
        folder, = location.iterdir()
        lstat = os.lstat

        def unavailable(path, *args, **kwargs):
            if path == target:
                raise OSError(number, PRIVATE, str(path))
            return lstat(path, *args, **kwargs)

        for target in (location, folder / "local.db", folder / "local.db-journal"):
            for number in (errno.EIO, errno.EACCES):
                with (self.subTest(target=target.name, errno=number), chdir(self.a),
                      patch.object(os, "lstat", unavailable), patch.object(Path, "lstat", unavailable)):
                    for command in ("status", "report", "disable", "revoke", "clear"):
                        out, err = io.StringIO(), io.StringIO()
                        with redirect_stdout(out), redirect_stderr(err):
                            code = feedback.main([command])
                        self.assertEqual((code, err.getvalue()), (2, ""), command)
                        row = json.loads(out.getvalue())
                        self.assertEqual(row["status"], "unavailable")
                        self.assertTrue(row.keys().isdisjoint({"enabled", "review", "events", "notes", "summary"}))
                        self.assert_redacted(row)
                    self.assertIsNone(store.observe(self.a, "apply", "held", 2))
                self.assertEqual(store.read(self.a, shared=True), original)
        self.assertEqual(self.cli(self.base, "review", self.a)["projects"][0]["events"], 1)
        self.assertEqual(self.cli(self.a, "revoke")["status"], "revoked")
        self.cli(self.base, "review", self.a, refused=True)
        self.assertEqual(store.read(self.a), dict(original, review=False))

    def test_writer_during_final_recheck_withholds_only_its_own_summary(self):
        for root in (self.a, self.b):
            Store().register(root, root.name, grants=["feedback"], groups=[])
            store.configure(root, "enable")
            store.note(root, "missed", text=PRIVATE, id=NOTE)
            store.configure(root, "grant")
        source = store._location() / store._checkout(self.a)[0] / "local.db"
        output, errors = io.StringIO(), io.StringIO()

        def encode(value, **kwargs):
            line = json.dumps(value, **kwargs)
            if "projects" in value and not writer.in_transaction:
                writer.execute("BEGIN EXCLUSIVE")
            return line

        def emit(line, **kwargs):
            with self.assertRaises(BlockingIOError):
                store.configure(self.b, "revoke")
            print(line, **kwargs)

        with (closing(sqlite3.connect(source, isolation_level=None, timeout=0)) as writer,
              patch.object(store, "_BUSY_SECONDS", 0), patch.object(manage, "json", SimpleNamespace(dumps=encode)),
              patch.object(manage, "print", emit, create=True), redirect_stdout(output), redirect_stderr(errors)):
            self.assertEqual(manage.main(["feedback"]), 1)
            self.assertTrue(writer.in_transaction)
        self.assertEqual(errors.getvalue(), "")
        report = json.loads(output.getvalue())
        self.assert_redacted(report)
        self.assertEqual(report["status"], "partial")
        held, live = report["projects"]
        self.assertEqual(held, {"name": self.a.name, "status": "unavailable"})
        self.assertEqual((live["name"], live["status"], live["summary"]["notes"]), (self.b.name, "available", 1))
        store.configure(self.b, "revoke")
        with self.assertRaises(PermissionError):
            store.read(self.b, shared=True)
        self.assertEqual(len(store.read(self.a, shared=True)["notes"]), 1)

    def test_capacity_does_not_evict_or_overwrite_the_first_observation(self):
        store.configure(self.a, "enable")
        with patch.object(store, "MAX_ROWS", 1):
            self.assertEqual(store.observe(self.a, "apply", "ok", 1, id=EVENT), "accepted")
            self.assertEqual(store.observe(self.a, "apply", "denied", 5), "full")
            self.assertEqual(store.observe(self.a, "apply", "ok", 1, id=EVENT), "accepted")
            self.assertEqual(store.observe(self.a, "apply", "denied", 1, id=EVENT), "conflict")
        result = store.read(self.a)
        self.assertTrue(result["incomplete"])
        self.assertEqual([(e["id"], e["outcome"]) for e in result["events"]], [(EVENT, "ok")])


if __name__ == "__main__":
    unittest.main()
