"""Offline multiprocess checks. Count attempted calls independently of retained records."""

from contextlib import chdir, nullcontext, redirect_stderr, redirect_stdout
import errno
import io
import json
import multiprocessing
import os
from pathlib import Path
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
    from graphvon.contracts import Grant
finally:
    del sys.path[0]


def _call(root, row):
    key, operation, outcome, elapsed = row
    return store.observe(root, operation, outcome, elapsed, id=key)


def _write_together(gate, results, root, row):
    gate.wait(timeout=30)
    outcome = _call(root, row)
    results.send((os.getpid(), row[0], outcome))


def _during_publication(root, row, entered, finish):
    publish = store._publish

    def hold(db, item):
        publish(db, item)
        entered.set()
        if finish is None:
            # Exit after INSERT but before committing it. The preceding
            # reservation is durable, the event is not.
            os._exit(17)
        if not finish.wait(timeout=30):
            raise TimeoutError

    with patch.object(store, "_publish", hold):
        _call(root, row)


def _event(number):
    kind, verdict = ("preflight", "neutral") if number % 2 else ("ai_docs", "denied")
    return f"{number:032x}", kind, verdict, number


class FeedbackConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        home = self.base / "home"
        home.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, {
            "HOME": str(home), "PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1",
            "UV_OFFLINE": "1",
        }, clear=True))
        self.a, self.b = self.base / "first", self.base / "second"
        for root in (self.a, self.b):
            subprocess.run(["git", "init", "-q", "--template=", root], check=True)
        # Fork before opening any store so no writer inherits a reader's lock.
        self.processes = multiprocessing.get_context("fork")

    @staticmethod
    def _close(child):
        if child.is_alive():
            child.kill()
            child.join(timeout=10)
        child.close()

    def start(self, target, *args):
        child = self.processes.Process(target=target, args=args)
        child.start()
        self.addCleanup(self._close, child)
        return child

    def batch(self, jobs, *, reader=None, shared=False):
        gate = self.processes.Barrier(len(jobs) + 1)
        workers = []
        for root, row in jobs:
            receive, send = self.processes.Pipe(duplex=False)
            self.addCleanup(receive.close)
            with send:
                child = self.start(_write_together, gate, send, root, row)
            workers.append((child, receive, row[0]))

        outcomes = []
        with (store.locked(reader, shared=shared) if reader is not None else nullcontext()) as view:
            before = list(view["events"]) if view is not None else None
            gate.wait(timeout=30)
            for child, receive, expected in workers:
                child.join(timeout=30)
                self.assertEqual(child.exitcode, 0)
                pid, key, outcome = receive.recv()
                self.assertEqual((pid, key), (child.pid, expected))
                outcomes.append(outcome)
            if view is not None:
                self.assertEqual(view["events"], before)
                view.recheck()
        return outcomes

    def assert_events(self, root, rows):
        events = store.read(root)["events"]
        self.assertCountEqual([(e["id"], e["operation"], e["outcome"], e["elapsed_ms"]) for e in events], rows)

    def cli(self, *args, code=0):
        out, err = io.StringIO(), io.StringIO()
        with chdir(self.a), redirect_stdout(out), redirect_stderr(err):
            result = feedback.main(list(args))
        self.assertEqual((result, err.getvalue()), (code, ""))
        return json.loads(out.getvalue())

    def test_one_two_and_ten_simultaneous_calls_match_external_ids(self):
        store.configure(self.a, "enable")
        for readers in (False, True):
            for count in (1, 2, 10):
                with self.subTest(reader=readers, count=count):
                    store.configure(self.a, "clear")
                    store.configure(self.a, "enable")
                    store.configure(self.a, "grant")
                    rows = [_event(i) for i in range(1, count + 1)]
                    outcomes = self.batch([(self.a, row) for row in rows],
                                          reader=self.a if readers else None, shared=readers)
                    self.assert_events(self.a, rows)
                    self.assertEqual(outcomes, ["accepted"] * count)
                    self.assertFalse(store.read(self.a)["incomplete"])

    def test_an_exclusive_reader_affects_only_its_own_root_and_an_exact_retry(self):
        for root in (self.a, self.b):
            store.configure(root, "enable")
        first = _event(1)
        other = (first[0], "ai_docs", "denied", 2)
        outcomes = self.batch([(self.a, first), (self.b, other)], reader=self.a)
        self.assertEqual(outcomes, ["busy", "accepted"])
        self.assert_events(self.a, [])
        self.assert_events(self.b, [other])
        self.assertEqual(self.cli("report")["recording_coverage"], "unknown")
        self.assertEqual(_call(self.a, first), "accepted")
        _call(self.a, first)
        self.assert_events(self.a, [first])
        args = ("note", "missed", "--id", "a" * 32, "--event", first[0], "--topic", "hooks")
        with store.locked(self.a):
            self.assertEqual(self.cli(*args, code=2)["status"], "unavailable")
        self.assertEqual(self.cli(*args), self.cli(*args))
        self.cli(*args, "--text", "another intent", code=2)
        saved, = store.read(self.a)["notes"]
        self.assertEqual((saved["event"], saved["id"]), (first[0], "a" * 32))
        self.assert_events(self.b, [other])
        self.assertEqual(store.read(self.b)["notes"], [])

    def test_consent_change_cannot_be_followed_by_a_late_publication(self):
        store.configure(self.a, "enable")
        store.configure(self.a, "grant")
        row = _event(1)
        entered, finish = self.processes.Event(), self.processes.Event()
        writer = self.start(_during_publication, self.a, row, entered, finish)
        try:
            self.assertTrue(entered.wait(timeout=30))
            for action in ("revoke", "disable", "clear"):
                with self.assertRaises(BlockingIOError):
                    store.configure(self.a, action)
        finally:
            finish.set()
            writer.join(timeout=30)
        self.assertEqual(writer.exitcode, 0)
        store.configure(self.a, "revoke")
        with self.assertRaises(PermissionError):
            store.read(self.a, shared=True)
        self.assertTrue(store.read(self.a)["enabled"])
        store.configure(self.a, "disable")
        self.assertEqual(self.batch([(self.a, _event(2)), (self.a, _event(3))]), ["off", "off"])
        self.assert_events(self.a, [row])
        store.configure(self.a, "clear")
        store.configure(self.a, "enable")
        self.assert_events(self.a, [])
        self.assertFalse(store.read(self.a)["review"])

    def test_two_writers_cannot_publish_different_content_under_one_id(self):
        store.configure(self.a, "enable")
        row = _event(1)
        other = (row[0], "ai_docs", "denied", 2)
        for second in (row, other):
            with self.subTest(exact=second == row):
                store.configure(self.a, "clear")
                store.configure(self.a, "enable")
                calls = [row, second]
                outcomes = self.batch([(self.a, item) for item in calls])
                self.assertCountEqual(outcomes, ["accepted", "accepted" if row == second else "conflict"])
                self.assert_events(self.a, [calls[outcomes.index("accepted")]])

    def test_binding_changed_after_insert_cannot_publish_under_fresh_consent(self):
        store.configure(self.a, "enable")
        store.configure(self.a, "grant")
        entered, finish = self.processes.Event(), self.processes.Event()
        writer = self.start(_during_publication, self.a, _event(1), entered, finish)
        try:
            self.assertTrue(entered.wait(timeout=30))
            profile = self.a / ".git/graphvon/adoption/profile.json"
            profile.parent.mkdir(parents=True)
            profile.write_bytes(b"{}")
        finally:
            finish.set()
            writer.join(timeout=30)
        self.assertEqual(writer.exitcode, 0)
        state = store.read(self.a)
        self.assertFalse(state["enabled"] or state["review"])
        self.assertTrue(state["incomplete"])
        self.assert_events(self.a, [])
        store.configure(self.a, "enable")
        self.assertEqual(_call(self.a, _event(2)), "accepted")
        self.assert_events(self.a, [_event(2)])
        self.assertFalse(store.read(self.a)["review"])

    def test_exit_after_durable_reservation_survives_restart_as_a_gap(self):
        store.configure(self.a, "enable")
        first = _event(1)
        _call(self.a, first)
        entered = self.processes.Event()
        writer = self.start(_during_publication, self.a, _event(2), entered, None)
        writer.join(timeout=30)
        self.assertEqual(writer.exitcode, 17)
        self.assertTrue(entered.is_set())
        self.assert_events(self.a, [first])
        self.assertEqual(self.cli("status")["recording_coverage"], "incomplete")
        self.batch([(self.a, _event(3))])
        self.assert_events(self.a, [first, _event(3)])
        self.assertTrue(self.cli("report")["incomplete"])

    def test_unavailable_first_write_preserves_both_verdicts_and_cannot_prove_coverage(self):
        event = json.dumps({
            "hook_event_name": "PreToolUse", "tool_name": "apply_patch", "cwd": str(self.a),
            "tool_input": {"command": "*** Begin Patch\n*** Add File: example\n+test\n*** End Patch\n"},
        })

        def call(main, *args):
            out, err = io.StringIO(), io.StringIO()
            with patch("sys.stdin", io.StringIO(event)), redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(main(*args), 0)
            self.assertEqual(err.getvalue(), "")
            return json.loads(out.getvalue())

        context = SimpleNamespace(root=self.a, grants=(Grant("add", "example"),))
        # No real assignment or remote request. Both checks still inspect the actual test input.
        with (chdir(self.a), patch.object(hook, "resolve_installation", return_value=SimpleNamespace(context=context)),
              patch.object(hook, "check_checkout"), patch.object(hook, "check_source_basis") as basis):
            before = call(hook.main, []), call(ai_docs.main)
            self.assertEqual(before[0], {})
            self.assertEqual(before[1]["hookSpecificOutput"]["permissionDecision"], "deny")
            store.configure(self.a, "enable")
            first = _event(1)
            _call(self.a, first)
            with patch.object(store, "_lstat", side_effect=OSError(errno.EIO, "storage unavailable")) as lost:
                self.assertEqual((call(hook.main, []), call(ai_docs.main)), before)
                self.assertEqual(lost.call_count, 2)
            self.assertEqual(basis.call_count, 2)
        self.assert_events(self.a, [first])
        for command in ("status", "report"):
            self.assertEqual(self.cli(command)["recording_coverage"], "unknown")
        self.assertFalse((self.a / "example").exists())


if __name__ == "__main__":
    unittest.main()
