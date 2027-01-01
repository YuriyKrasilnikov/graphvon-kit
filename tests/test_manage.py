"""Explicit selection, fresh visibility and dispatch in isolated local projects."""

from contextlib import chdir, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SOURCE))
try:
    from graphvon import feedback_store, manage, manage_status
    from graphvon.contracts import Refusal
    from graphvon.manage_store import Store
finally:
    del sys.path[0]


PLAN = "a" * 64
PRIVATE = "must remain private"


class ManageTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.base / "home"
        self.home.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, {
            "HOME": str(self.home), "PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1",
            "UV_OFFLINE": "1",
        }, clear=True))
        self.a = self.base / "first"
        self.b = self.base / "second"
        for root in (self.a, self.b):
            subprocess.run(["git", "init", "-q", "--template=", root], check=True)
        self.transfer = ModuleType("graphvon.manage_transfer")
        self.transfer.plan = Mock(return_value={"status": "ready", "plan_id": PLAN, "projects": []})
        self.transfer.operate = Mock(return_value={"status": "complete", "plan_id": PLAN, "projects": []})
        self.enterContext(patch.dict(sys.modules, {"graphvon.manage_transfer": self.transfer}))

    def invoke(self, *argv, cwd=None, code=0):
        out, err = io.StringIO(), io.StringIO()
        with chdir(cwd or self.base), redirect_stdout(out), redirect_stderr(err):
            actual = manage.main(argv)
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(actual, code, out.getvalue())
        result = json.loads(out.getvalue())
        for private in (str(self.base), PRIVATE, "git_dir", "generation", "codex_settings", "settings"):
            self.assertNotIn(private, json.dumps(result))
        return result

    def register_two(self):
        self.invoke("register", "A", "--group", "both", "--allow", "feedback", "--allow", "status", cwd=self.a)
        self.invoke("register", "B", "--group", "both", "--allow", "feedback", cwd=self.b)

    def test_module_help_and_read_only_empty_list(self):
        runner = ("import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); "
                  "runpy.run_module('graphvon.manage',run_name='__main__',alter_sys=True)")
        for args in (["--help"], ["plan", "--help"], ["list"], ["--bad", PRIVATE]):
            result = subprocess.run([sys.executable, "-I", "-B", "-c", runner, SOURCE, *args],
                                    text=True, capture_output=True, cwd=self.base, timeout=30)
            self.assertEqual(result.stderr, "")
            self.assertNotIn(PRIVATE, result.stdout)
            self.assertEqual(result.returncode, 2 if args[0] == "--bad" else 0)
            if "--help" in args:
                self.assertIn("graphvon-obtain manage", result.stdout)
            elif args == ["list"]:
                self.assertEqual(json.loads(result.stdout), {"projects": [], "status": "complete"})
            else:
                self.assertEqual(json.loads(result.stdout)["status"], "refused")
        self.assertEqual(list(self.home.iterdir()), [])

    def test_enrol_replace_list_and_withdraw_from_exact_checkout(self):
        self.invoke("register", "Έργο", "--group", "A", "--group", "B", "--allow", "update",
                    "--channel", "preview", "--codex-settings", PRIVATE, cwd=self.a)
        entry, = Store().entries()
        self.assertEqual(entry["settings"], {"codex_settings": str(self.a / PRIVATE)})
        row, = self.invoke("list")["projects"]
        self.assertEqual((row["groups"], row["grants"], row["channel"]), (["A", "B"], ["update"], "preview"))
        self.invoke("register", "Έργο", cwd=self.a)
        renewed, = Store().entries()
        self.assertNotEqual(entry["generation"], renewed["generation"])
        self.assertEqual((renewed["settings"], renewed["grants"]), ({}, []))
        self.invoke("detach", cwd=self.b, code=2)
        self.assertEqual(self.invoke("detach", cwd=self.a)["name"], "Έργο")
        self.assertEqual(self.invoke("list")["projects"], [])
        self.assertFalse(feedback_store._location().exists())

    def test_missing_withheld_and_inaccessible_are_distinct(self):
        self.register_two()
        result = self.invoke("status", code=1)
        self.assertEqual(result["status"], "partial")
        self.assertEqual([row["status"] for row in result["projects"]], ["missing", "withheld"])
        self.a.rename(self.base / "gone")
        self.assertEqual(self.invoke("list")["projects"][0]["status"], "unavailable")
        self.assertEqual(self.invoke("status", "--name", "A", code=1)["projects"],
                         [{"name": "A", "status": "unavailable"}])
        self.assertFalse(feedback_store._location().exists())

    def test_feedback_preserves_one_snapshot_of_capacity_coverage_and_explicit_judgments(self):
        self.register_two()
        for root in (self.a, self.b):
            feedback_store.configure(root, "enable")
            feedback_store.configure(root, "grant")
        key = "a" * 32
        feedback_store.observe(self.a, "apply", "ok", 7, id=key)
        feedback_store.note(self.a, "helpful", event=key, text=PRIVATE)
        feedback_store.note(self.a, "missed", event=key, text=PRIVATE)
        with patch.object(feedback_store, "_publish", side_effect=OSError):
            self.assertIsNone(feedback_store.observe(self.a, "apply", "ok", 4))
        feedback_store.observe(self.b, "apply", "ok", 8)
        current = feedback_store.locked
        with patch.object(feedback_store, "locked", wraps=current) as read:
            first, other = self.invoke("feedback")["projects"]
        self.assertEqual(read.call_count, 2)
        self.assertEqual(first["recording_coverage"], "incomplete")
        self.assertEqual(first["capacity"], {"limit": feedback_store.MAX_ROWS, "used": 3,
                                             "remaining": feedback_store.MAX_ROWS - 3, "full": False})
        self.assertEqual((first["summary"]["events"], first["summary"]["notes"]), (1, 2))
        self.assertEqual(first["judgments"]["events_with_notes"], 1)
        self.assertEqual(first["judgments"]["mixed_events"], 1)
        self.assertEqual(first["judgments"]["status"], "reported")
        self.assertNotIn(key, json.dumps(first))
        self.assertEqual(other["recording_coverage"], "unknown")
        self.assertEqual(other["capacity"]["used"], 1)
        self.assertEqual(other["judgments"]["status"], "not_reported")
        self.assertEqual(other["judgments"]["events_without_notes"], 1)

    def test_feedback_rechecks_after_encoding_and_holds_grants_through_output(self):
        self.register_two()
        for root in (self.a, self.b):
            feedback_store.configure(root, "enable")
            feedback_store.note(root, "missed", text=PRIVATE)
            feedback_store.observe(root, "apply", "ok", 7)
            feedback_store.configure(root, "grant")
        encode = json.dumps
        drafts, outputs = [], []

        def change_profile(value, **kwargs):
            line = encode(value, **kwargs)
            if isinstance(value, dict) and "projects" in value:
                drafts.append(value["status"])
                if len(drafts) == 1:
                    folder = self.a / ".git/graphvon/adoption"
                    folder.mkdir(parents=True)
                    (folder / "profile.json").write_bytes(b"{}")
            return line

        def emit(line, **kwargs):
            with self.assertRaises(BlockingIOError):
                feedback_store.configure(self.b, "revoke")
            with self.assertRaises(Refusal):
                Store().detach(self.b)
            outputs.append(line)
            print(line, **kwargs)

        with patch.object(manage, "json", Mock(dumps=change_profile)), patch.object(manage, "print", emit, create=True):
            result = self.invoke("feedback", code=1)
        self.assertEqual(drafts, ["complete", "partial"])
        self.assertEqual(len(outputs), 1)
        a, b = result["projects"]
        self.assertEqual(a, {"name": "A", "status": "unavailable"})
        self.assertEqual((b["name"], b["status"], b["summary"]["events"]), ("B", "available", 1))
        feedback_store.configure(self.b, "revoke")
        self.assertEqual(self.invoke("feedback", "--here", cwd=self.b, code=1)["projects"],
                         [{"name": "B", "status": "unavailable"}])
        self.invoke("register", "B", "--allow", "status", cwd=self.b)
        self.assertEqual(self.invoke("feedback", "--here", cwd=self.b, code=1)["projects"],
                         [{"name": "B", "status": "withheld"}])

    def test_each_new_serialization_needs_current_surviving_reviews(self):
        first = {"name": "A", "status": "available", "summary": {"notes": 1}}
        other = {"name": "B", "status": "available", "summary": {"notes": 2}}
        result = {"status": "complete", "projects": [first, other]}
        lost = Mock(side_effect=Refusal(PRIVATE))
        later = Mock(side_effect=[None, Refusal(PRIVATE)])
        line = manage._encode(result, [(first, lost), (other, later)])
        self.assertEqual(lost.call_count, 1)
        self.assertEqual(later.call_count, 2)
        self.assertEqual(json.loads(line), {"status": "partial", "projects": [
            {"name": "A", "status": "unavailable"}, {"name": "B", "status": "unavailable"},
        ]})

    def test_cancellation_before_output_releases_each_local_permission(self):
        self.register_two()
        for root in (self.a, self.b):
            feedback_store.configure(root, "enable")
            feedback_store.note(root, "suggestion", text=PRIVATE)
            feedback_store.configure(root, "grant")
        seen = []

        def interrupt(value, **kwargs):
            if "projects" in value:
                seen.extend(row["name"] for row in value["projects"] if "summary" in row)
                raise KeyboardInterrupt
            return json.dumps(value, **kwargs)

        with patch.object(manage, "json", Mock(dumps=interrupt)):
            refused = self.invoke("feedback", code=2)
        self.assertEqual(seen, ["A", "B"])
        self.assertNotIn("projects", refused)
        for root in (self.a, self.b):
            feedback_store.configure(root, "revoke")
            Store().detach(root)

    def test_status_cannot_disclose_a_project_withdrawn_during_read(self):
        self.register_two()

        def inspect(entry):
            Store().detach(self.a)
            return {"status": "verified", "components": {PRIVATE: {}}}

        with patch.object(manage_status, "inspect_project", inspect):
            result = self.invoke("status", "--all", code=1)
        self.assertEqual(result["projects"], [{"name": "B", "status": "withheld"}])

    def test_plan_defaults_here_and_preserves_explicit_membership_and_supply(self):
        self.register_two()
        self.invoke("plan", "--stable", "0.6.1", cwd=self.b)
        entries, = self.transfer.plan.call_args.args
        self.assertEqual([entry["name"] for entry in entries], ["B"])
        self.assertEqual(self.transfer.plan.call_args.kwargs,
                         dict(version="0.6.1", preview=False, record=None, offline=None, strict=False))
        for selection, names in ((["--all"], ["A", "B"]), (["--group", "both"], ["A", "B"]),
                                 (["--name", "B", "--name", "A"], ["B", "A"])):
            self.invoke("plan", *selection, "--preview", "0.6.2a4", "--strict",
                        "--record", "record", "--offline", "supply")
            call = self.transfer.plan.call_args
            self.assertEqual([entry["name"] for entry in call.args[0]], names)
            self.assertEqual(call.kwargs, dict(version="0.6.2a4", preview=True, strict=True,
                                               record=self.base / "record", offline=self.base / "supply"))

    def test_ambiguous_input_never_dispatches_or_silently_narrows_a_request(self):
        self.register_two()
        for args in (["apply", PLAN], ["resume", PLAN], ["show", PLAN.upper()], ["pause", "../x"],
                     ["apply", PLAN, "--coord"], ["show", PLAN, "--coordinated"],
                     ["plan", "--all", "--here", "--stable", "0.6.1"],
                     ["plan", "--stable", "0.6.1"], ["plan", "--all", "--stable", "0.6.1", "--offline", "dir"],
                     ["plan", "--group", "empty", "--stable", "0.6.1"],
                     ["plan", "--name", "A", "--name", "absent", "--stable", "0.6.1"],
                     ["plan", "--name", "A", "--stable", "0.6.1", "--stable", "0.6.0"],
                     ["register", "X", "--profile", PRIVATE], ["register", "X", "--allow", PRIVATE]):
            with self.subTest(args=args):
                self.invoke(*args, code=2)
        self.transfer.plan.assert_not_called()
        self.transfer.operate.assert_not_called()

    def test_transfer_exit_codes_and_no_blind_retry(self):
        for op, status, code in (("apply", "partial", 1), ("resume", "unknown", 1), ("resume", "complete", 0),
                                 ("pause", "paused", 0), ("show", "held", 0), ("apply", "held", 1)):
            self.transfer.operate.return_value = {"status": status, "plan_id": PLAN}
            self.invoke(op, PLAN, *(["--coordinated"] if op in ("apply", "resume") else []), code=code)
            self.transfer.operate.assert_called_once_with(op, PLAN)
            self.transfer.operate.reset_mock()
        self.transfer.operate.side_effect = Refusal(PRIVATE)
        self.invoke("resume", PLAN, "--coordinated", code=2)
        self.transfer.operate.side_effect = OSError(PRIVATE)
        self.assertEqual(self.invoke("apply", PLAN, "--coordinated", code=1)["status"], "unknown")
        self.assertEqual(self.transfer.operate.call_count, 2)


if __name__ == "__main__":
    unittest.main()
