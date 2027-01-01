"""Offline inspection and isolated consent for explicitly registered projects."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SOURCE))
try:
    from graphvon import feedback_store as feedback, manage, manage_status as status
    from graphvon.contracts import Refusal
    from graphvon.manage_store import Store
finally:
    del sys.path[0]


class ManageStatusTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.base / "user"
        self.home.mkdir(mode=0o700)
        self.env = {
            "HOME": str(self.home), "CODEX_HOME": str(self.home / ".codex"), "PATH": os.environ["PATH"],
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_OPTIONAL_LOCKS": "0",
            "UV_OFFLINE": "1", "GIT_NO_LAZY_FETCH": "1", "LC_ALL": "C", "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(self.base),
        }
        self.wheel = os.environ.get("GRAPHVON_TEST_PYYAML_WHEEL")
        self.inputs = {k: v for k, v in os.environ.items() if k.startswith("GRAPHVON_TEST_062A")}
        self.archive = os.environ.get("GRAPHVON_TEST_062A3_ARCHIVE")
        self.record = os.environ.get("GRAPHVON_TEST_062A3_RECORD")
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.root = self.base / "first"
        self.other = self.base / "second"
        for root in (self.root, self.other):
            subprocess.run(["git", "init", "-q", "--template=", root], check=True)
        self.store = Store()

    def register(self, root, *, grants=("status", "feedback"), **paths):
        return self.store.register(root, root.name, grants=list(grants), groups=["accounts"],
                                   settings={k: str(v) for k, v in paths.items()})

    def test_automatic_observations_are_distinct_for_existing_and_fresh_clients(self):
        cases = [{"item": "ai_docs", "example_id": status.content_digest(effect), "outcome": outcome, "effect": effect}
                 for outcome, effect in (("allowed", "applied"), ("refused", "prevented"))]
        role = {"state": "target", "matches_target": True, "version": "0.6.2a4", "client": True,
                "expected_sha256": status.content_digest("selected"), "timeout_seconds": 10,
                "event": "PreToolUse", "decision_applies": False}
        roles = {"ai_docs": role}
        examples = [{**case, "process": process, "loaded_sha256": role["expected_sha256"], "trusted": True,
                     "enabled": True, "timeout_ms": 10000, "elapsed_ms": 10, "invocation": "automatic"}
                    for process in ("existing", "fresh") for case in cases]
        for omitted in ("existing", "fresh", None):
            rows = [dict(item, invocation="manual") if item["process"] == omitted else item for item in examples]
            gaps = status.inspection._upgrade_coverage(roles, {"roles": ["ai_docs"], "cases": cases}, rows)
            result = dict(components={}, pending={})
            status._roles({"roles": roles, "pending": {}, "git_scope": {"conflicts": {}}, "exceptions": [],
                           "complete": not gaps, "coverage_gaps": gaps}, result)
            self.assertEqual(result["status"], "unobserved" if omitted else "verified")
            component = result["components"]["ai_docs"]
            self.assertEqual(component["observed"], omitted is None)
            for process in ("existing", "fresh"):
                self.assertEqual(component["gaps"][process], 2 if process == omitted else 0)

    def test_missing_setup_is_visible_without_feedback_or_project_writes(self):
        row = self.register(self.root, grants=["status"])
        before = set(self.root.rglob("*"))
        cwd = Path.cwd()
        result = status.inspect_project(row)
        self.assertEqual(result["status"], "missing", result)
        self.assertIsNone(result["version"])
        self.assertIn("pre-commit", result["components"])
        self.assertEqual(set(self.root.rglob("*")), before)
        self.assertEqual(Path.cwd(), cwd)
        self.assertFalse(feedback._location().exists())
        with self.assertRaises(Refusal):
            status.review_project(row)

    def test_change_of_catalogue_or_local_consent_holds_only_that_summary(self):
        entries = [self.register(root) for root in (self.root, self.other)]
        marker = "PRIVATE REVIEW EXAMPLE"
        for root in (self.root, self.other):
            feedback.configure(root, "enable")
            feedback.observe(root, "check_update", "ok", 4)
            feedback.note(root, "missed", text=marker, id="a" * 32)
            feedback.configure(root, "grant")
        first, other = entries
        with patch.object(status.Checkout, "discover", side_effect=AssertionError("unexpected Git inventory")):
            original = status.review_project(first)
        self.assertEqual((original["events"], original["notes"]), (1, 1))
        self.assertEqual(status.review_project(other), original)
        for value in (marker, "a" * 32, str(self.base)):
            self.assertNotIn(value, json.dumps(original))
        feedback.configure(self.other, "revoke")
        with self.assertRaises(Refusal):
            status.review_project(other)
        self.assertEqual(status.review_project(first), original)
        self.assertEqual(status.inspect_project(other)["status"], "missing")
        replacement = self.register(self.root, grants=["status"])
        for row in (first, replacement, {**replacement, "grants": ["status", "feedback"]}):
            with self.assertRaises(Refusal):
                status.review_project(row)
        with self.assertRaises(Refusal):
            status.inspect_project(first)

    def exercise_review_lock(self, entry):
        root = Path(entry["root"])
        with self.assertRaisesRegex(RuntimeError, "output lost"):
            with status.review_session(entry) as (summary, recheck):
                self.assertEqual(summary["notes"], 1)
                recheck()
                with self.assertRaises(BlockingIOError):
                    feedback.configure(root, "revoke")
                recheck()
                raise RuntimeError("output lost")
        with self.assertRaises(Refusal):
            recheck()
        # Another project can be served while this reader checks its own
        # installation again, even after the response has been serialized.
        with status.review_session(entry) as (summary, recheck):
            self.assertNotIn("PRIVATE NOTE", json.dumps(summary))
            profile = root / ".git/graphvon/adoption/profile.json"
            profile.parent.mkdir(parents=True)
            profile.write_text("{}")
            with self.assertRaises(Refusal):
                recheck()
        profile.unlink()

    def test_local_consent_is_locked_through_output_and_checked_after_serialization(self):
        entry = self.register(self.root, grants=["feedback"])
        feedback.configure(self.root, "enable")
        feedback.note(self.root, "missed", text="PRIVATE NOTE")
        feedback.configure(self.root, "grant")
        self.exercise_review_lock(entry)
        feedback.configure(self.root, "revoke")
        with self.assertRaises(Refusal):
            status.review_project(entry)

    def test_a_changed_grant_cannot_disclose_a_summary(self):
        row = self.register(self.root)
        feedback.configure(self.root, "enable")
        feedback.configure(self.root, "grant")
        real = status.feedback_report.summary

        def withdraw(state):
            self.store.detach(self.root)
            return real(state)

        with patch.object(status.feedback_report, "summary", withdraw), self.assertRaises(Refusal):
            status.review_project(row)

    def test_unknown_pin_and_private_settings_are_not_reported_as_missing(self):
        row = self.register(self.root)
        choice = status.obtain._Choice
        before = Path.cwd()
        with patch.object(choice, "load", side_effect=Refusal("PRIVATE SETTINGS")):
            result = status.inspect_project(row)
        self.assertEqual(result["status"], "degraded")
        self.assertIsNone(result["version"])
        self.assertIn("inspection", result["pending"])
        self.assertNotIn("PRIVATE SETTINGS", json.dumps(result))
        self.assertNotIn(str(self.base), json.dumps(result))
        self.assertEqual(Path.cwd(), before)

    def test_command_inside_project_cannot_run_as_a_feedback_reader(self):
        python = self.root / "untrusted/bin/python"
        python.parent.mkdir(parents=True)
        python.write_text("#!/bin/sh\nexit 1\n")
        python.chmod(0o700)
        row = self.register(self.root, feedback_python=python)
        feedback.configure(self.root, "enable")
        feedback.configure(self.root, "grant")
        with patch.object(status, "_runtime", side_effect=AssertionError("untrusted reader reached")):
            with self.assertRaises(Refusal):
                status.review_project(row)

    def test_unobserved_and_partial_are_distinct_and_private_keys_are_redacted(self):
        role = {"state": "target", "matches_target": True, "version": "0.6.2a3",
                "requires_observation": True, "observed": False}
        report = {"roles": {"pre-commit": role, "PRIVATE ITEM": {**role, "version": "PRIVATE VERSION"}},
                  "pending": {}, "git_scope": {"conflicts": {}}, "complete": False,
                  "coverage_gaps": [{"item": "pre-commit", "process": "fresh", "reason": "PRIVATE GAP"}]}
        result = dict(components={}, pending={})
        status._roles(report, result)
        self.assertEqual(result["status"], "unobserved")
        self.assertEqual(result["components"]["pre-commit"]["gaps"]["fresh"], 1)
        report["pending"] = {"PRIVATE ITEM": "PRIVATE MESSAGE"}
        report["roles"]["PRIVATE ITEM"]["state"] = "missing"
        status._roles(report, result)
        self.assertEqual(result["status"], "partial")
        self.assertNotIn("PRIVATE", json.dumps(result))

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A3_ARCHIVE"), "Supply the published third Alpha")
    def test_pin_and_pending_provider_receipt_are_visible_without_feedback(self):
        import test_obtain as entry

        inputs = {"GRAPHVON_TEST_062A3_ARCHIVE": self.archive}
        if self.record:
            inputs["GRAPHVON_TEST_062A3_RECORD"] = self.record
        with patch.dict(os.environ, inputs):
            self.preview = entry.original_fixture("0.6.2a3")
            original = entry.original_record("0.6.2a3")
        self.supply = self.base / "supply"
        self.supply.mkdir()
        entry.ObtainTests.supply_release(self, self.preview)
        if self.wheel:
            shutil.copyfile(self.wheel, self.supply / Path(self.wheel).name)
            self.env["UV_CACHE_DIR"] = str(self.base / "cache")
        _, python = entry.EarlierObtainTests.install_preview(self, self.base / "previous", "0.6.2a3")
        setup = subprocess.run([python, "-I", "-B", "-m", "graphvon.obtain", "--preview", "0.6.2a3",
                                "--git", "--record", original, "--offline", self.supply, "--apply"],
                               cwd=self.root, input="apply\n", env=self.env, capture_output=True, text=True, timeout=180)
        self.assertEqual(setup.returncode, 1, setup.stderr)
        self.assertIn("Missing from the staged tree", setup.stderr)
        registration = self.register(self.root, grants=["status"])
        storage = self.home / ".local/share/graphvon/releases"
        initial, = storage.iterdir()
        self.assertFalse(feedback._location().exists())
        for interrupted in (False, True):
            with self.subTest(interrupted=interrupted):
                if interrupted:
                    initial.with_suffix(".upgrade").write_text('{"private":"PRIVATE INPUT"}')
                before = entry.snapshot(storage), entry.snapshot(self.root)
                result = status.inspect_project(registration)
                self.assertEqual((result["version"], result["recorded_version"]), ("0.6.2a3", "0.6.2a3"), result)
                self.assertEqual((result["installation"], result["publication"]), ("pinned", "reviewed"))
                self.assertEqual(result["status"], "partial")
                self.assertGreater(result["coverage_gaps"], 0)
                self.assertEqual("providers" in result["pending"], interrupted)
                for event in ("pre-commit", "commit-msg"):
                    component = result["components"][event]
                    self.assertEqual(component["version"], "0.6.2a3")
                    self.assertTrue(component["matches_target"])
                    self.assertFalse(component["observed"])
                self.assertNotIn(str(self.base), json.dumps(result))
                self.assertNotIn("PRIVATE INPUT", json.dumps(result))
                self.assertEqual(before, (entry.snapshot(storage), entry.snapshot(self.root)))
        self.assertFalse(feedback._location().exists())

        installed_license = initial / "bundle/LICENSE"
        installed_license.write_bytes(installed_license.read_bytes() + b"\n")
        result = status.inspect_project(registration)
        self.assertEqual(result["status"], "degraded")
        self.assertIsNone(result["version"])
        self.assertIsNone(result["publication"])
        self.assertIn("pin", result["pending"])

    def previous_reader(self, version="0.6.2a3"):
        import test_obtain as entry

        with patch.dict(os.environ, self.inputs):
            self.preview = entry.original_fixture(version)
        self.supply = self.base / "supply"
        self.supply.mkdir(exist_ok=True)
        if self.wheel:
            shutil.copyfile(self.wheel, self.supply / Path(self.wheel).name)
            self.env["UV_CACHE_DIR"] = str(self.base / "cache")
        _, python = entry.EarlierObtainTests.install_preview(self, self.base / version, version)
        return python

    def direct(self):
        import test_obtain as entry

        version = "0.6.2a4"
        python = self.previous_reader(version)
        record = self.base / "release.json"
        with patch.dict(os.environ, self.inputs):
            record.write_bytes(entry.original_record(version).read_bytes())
        bundle = self.base / version / "bundle"
        profile = self.base / "profile.json"
        profile.write_text(json.dumps({**entry.obtain.GIT_ONLY,
                                       "message": {"subject_required": True, "required_sections": ["Purpose"]}}))

        def adopt(*options):
            result = subprocess.run([python, "-I", "-B", "-m", "graphvon.adopt", *options,
                                     "--bundle", bundle, "--profile", profile],
                                    env=self.env, cwd=self.root, capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return json.loads(result.stdout)

        plan = adopt("plan")
        self.assertEqual(adopt("apply", "--plan", plan["plan_id"], "--coordinated")["status"], "done")
        return dict(from_bundle=bundle, from_record=record, profile=profile, from_python=python)

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A4_ARCHIVE"), "Supply the published fourth Alpha")
    def test_direct_status_checks_the_record_and_files_without_trusting_the_journal(self):
        import test_obtain as entry

        paths = self.direct()
        row = self.register(self.root, grants=["status"])
        result = status.inspect_project(row)
        self.assertEqual(result["recorded_version"], "0.6.2a4")
        self.assertEqual(result["status"], "degraded")
        self.assertIsNone(result["version"])
        for key in paths:
            self.assertEqual(result["pending"][key], "missing")

        row = self.register(self.root, grants=["status"], **paths)
        before = entry.snapshot(self.root)
        result = status.inspect_project(row)
        self.assertEqual(entry.snapshot(self.root), before)
        self.assertFalse(feedback._location().exists())
        self.assertEqual((result["installation"], result["version"], result["publication"], result["preview"]),
                         ("direct", "0.6.2a4", "reviewed", True), result)
        self.assertIn("requirements", result["pending"])
        self.assertEqual(result["status"], "partial")
        event = result["components"]["pre-commit"]
        self.assertTrue(event["matches_target"])
        self.assertFalse(event["observed"])
        self.assertEqual(event["gaps"], {"existing": 2, "fresh": 2, "unspecified": 0})
        self.assertNotIn(str(self.base), json.dumps(result))

        # A new local edition can be checked against its independent record.
        # Only a reviewed manifest can establish its publication here.
        with patch.dict(status.transition._DIRECT, clear=True):
            local = status.inspect_project(row)
            self.assertEqual((local["version"], local["publication"], local["status"]),
                             ("0.6.2a4", "unconfirmed", "partial"))
            self.assertIn("publication", local["pending"])

        journal = status.Journal(self.root, self.root / ".git")
        journal.entries["method"].version = "0.6.2a3"
        journal.save()
        result = status.inspect_project(row)
        self.assertEqual((result["version"], result["recorded_version"]), ("0.6.2a4", "0.6.2a3"))
        self.assertEqual(result["pending"]["journal"], "different")
        self.assertEqual(result["status"], "partial")
        self.assertFalse(result["components"]["method"]["matches_target"])

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A4_ARCHIVE"), "Supply the published fourth Alpha")
    def test_missing_conflicting_or_replaced_direct_input_never_confirms_the_release(self):
        paths = self.direct()
        row = self.register(self.root, grants=["status"], **paths)
        for label, path in paths.items():
            with self.subTest(label=label):
                saved = path.rename(path.with_suffix(".away"))
                try:
                    result = status.inspect_project(row)
                    self.assertEqual(result["status"], "degraded")
                    self.assertEqual(result["pending"][label], "missing")
                    self.assertIsNone(result["version"])
                    self.assertIsNone(result["publication"])
                finally:
                    saved.rename(path)

        record = paths["from_record"]
        release = status.obtain.Release.select(json.loads(record.read_bytes()), "0.6.2a4", True)
        module, = (paths["from_python"].parent.parent / "lib").glob("python*/site-packages/graphvon/feedback.py")
        for label, path, replace in (
            ("from_record", record, release.revision), ("from_record", record, release.wheel_sha256),
            ("from_record", record, release.archive_sha256), ("from_python", module, None),
            ("from_bundle", paths["from_bundle"] / "LICENSE", None), ("profile", paths["profile"], None),
        ):
            with self.subTest(label=label, replace=replace):
                original = path.read_bytes()
                path.write_bytes(original.replace(replace.encode(), b"0" * len(replace)) if replace else original + b"!")
                try:
                    result = status.inspect_project(row)
                    self.assertEqual(result["status"], "degraded", result)
                    self.assertIn(label, result["pending"])
                    self.assertIsNone(result["version"])
                    self.assertEqual(result["recorded_version"], "0.6.2a4")
                finally:
                    path.write_bytes(original)

        report = status.inspection.upgrade_report

        def lose_record(*args, **kwargs):
            value = report(*args, **kwargs)
            record.unlink()
            return value

        with patch.object(status.inspection, "upgrade_report", side_effect=lose_record):
            result = status.inspect_project(row)
        self.assertEqual(result["status"], "degraded")
        self.assertIn("from_record", result["pending"])
        self.assertIsNone(result["version"])

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A3_ARCHIVE") and os.environ.get("GRAPHVON_TEST_062A4_ARCHIVE"),
                         "Supply both the third and fourth Alpha")
    def test_conflicting_provider_and_unavailable_neighbor_have_separate_results(self):
        paths = self.direct()
        earlier = self.previous_reader("0.6.2a3")
        wrong = self.register(self.root, grants=["status"], **{**paths, "from_python": earlier})
        result = status.inspect_project(wrong)
        self.assertIsNone(result["version"])
        self.assertIn("from_python", result["pending"])
        self.register(self.root, grants=["status"], **paths)
        self.register(self.other, grants=["status"])
        hook = self.root / ".git/hooks/pre-commit"
        hook.write_text(hook.read_text().replace(str(paths["from_python"]), str(earlier)))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(manage.main(["status"]), 1)
        first, other = json.loads(out.getvalue())["projects"]
        self.assertEqual((first["version"], first["status"]), ("0.6.2a4", "partial"))
        self.assertIn("pre-commit", first["pending"])
        component = first["components"]["pre-commit"]
        self.assertEqual(component["version"], "0.6.2a3")
        self.assertFalse(component["matches_target"])
        self.assertTrue(first["components"]["commit-msg"]["matches_target"])
        self.assertEqual(other["status"], "missing")

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A3_ARCHIVE"), "Supply the published third Alpha")
    def test_previous_verified_reader_needs_live_consent_and_intact_wheel(self):
        self.exercise_reader("0.6.2a3")

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A4_ARCHIVE"), "Supply the published fourth Alpha")
    def test_fourth_alpha_reader_needs_live_consent_and_intact_wheel(self):
        self.exercise_reader("0.6.2a4")

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A5_ARCHIVE"), "Supply the published fifth Alpha")
    def test_fifth_alpha_reader_needs_live_consent_and_intact_wheel(self):
        self.exercise_reader("0.6.2a5")

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A5_ARCHIVE"), "Supply the published fifth Alpha")
    def test_fifth_alpha_append_before_file_stamp_holds_only_the_changed_snapshot(self):
        python = self.previous_reader("0.6.2a5")
        self.register(self.root, grants=["feedback"], feedback_python=python)
        self.register(self.other, grants=["feedback"])
        for action in ("enable", "grant"):
            subprocess.run([python, "-I", "-B", "-m", "graphvon.feedback", action], check=True,
                           cwd=self.root, env=self.env, capture_output=True, timeout=30)
            feedback.configure(self.other, action)
        original = status._source

        def append_before_stamp(root, version):
            # A normal automatic observation can succeed while the fifth
            # Alpha still holds its shared consent lock after reading.
            script = """
from pathlib import Path
from graphvon import feedback_store as store
assert store.observe(Path.cwd(), "apply", "ok", 8) == "accepted"
"""
            subprocess.run([python, "-I", "-B", "-c", script], check=True, cwd=root,
                           env=self.env, capture_output=True, timeout=30)
            return original(root, version)

        output = io.StringIO()
        with patch.object(status, "_source", append_before_stamp), redirect_stdout(output):
            self.assertEqual(manage.main(["feedback"]), 1)
        first, other = json.loads(output.getvalue())["projects"]
        self.assertEqual(first, {"name": "first", "status": "unavailable"})
        self.assertEqual(other["status"], "available")
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(manage.main(["feedback"]), 0)
        first, other = json.loads(output.getvalue())["projects"]
        self.assertEqual(first["capacity"]["used"], first["summary"]["events"])
        self.assertEqual(first["judgments"]["events_without_notes"], 1)
        self.assertEqual(first["judgments"]["status"], "not_reported")

    def exercise_reader(self, version):
        python = self.previous_reader(version)
        row = self.register(self.root, feedback_python=python)

        def run(*arguments):
            return subprocess.run([python, "-I", "-B", "-m", "graphvon.feedback", *arguments], check=True,
                                  cwd=self.root, env=self.env, capture_output=True, timeout=30)

        run("enable")
        run("note", "helpful", "--text", "PRIVATE NOTE")
        with self.assertRaises(Refusal):
            status.review_project(row)
        run("grant")
        reply = status.review_project(row)
        self.assertEqual(reply["notes"], 1)
        with status.prepare_review(row) as (batch, recheck):
            self.assertEqual(batch, reply)
            recheck()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(manage.main(["feedback"]), 0)
        project, = json.loads(out.getvalue())["projects"]
        self.assertEqual(project["summary"], reply)
        self.assertEqual(project["capacity"]["used"], reply["events"] + reply["notes"])
        self.assertEqual(project["recording_coverage"], "unknown")
        self.assertEqual(project["judgments"]["status"], "reported")
        self.assertEqual(project["judgments"]["unlinked_notes"], 1)
        self.assertNotIn("PRIVATE NOTE", out.getvalue())
        self.assertNotIn("PRIVATE NOTE", json.dumps(reply))
        children = []
        spawn = subprocess.Popen

        def track(*args, **kwargs):
            child = spawn(*args, **kwargs)
            children.append(child)
            return child

        with patch.object(status.subprocess, "Popen", track):
            self.exercise_review_lock(row)
        self.assertEqual(len(children), 2)
        for child in children:
            self.assertIsNotNone(child.returncode)
            self.assertTrue(child.stdin.closed and child.stdout.closed)
        prepared = status.prepare_review(row, details=True)
        run("revoke")
        with self.assertRaises(Refusal), prepared:
            self.fail("a prepared summary cannot survive revocation")
        with self.assertRaises(Refusal):
            status.review_project(row)
        run("grant")

        held = status.prepare_review(row, details=True)
        # Simulate a failed write after the earlier reader durably reserved a
        # gap. Only its own implementation creates or reads the private rows.
        script = """
from pathlib import Path
from unittest.mock import patch
from graphvon import feedback_store as store
root = Path.cwd()
store.observe(root, "apply", "ok", 3, id="a" * 32)
store.note(root, "helpful", text="PRIVATE NOTE", event="a" * 32)
store.note(root, "missed", text="PRIVATE NOTE", event="a" * 32)
with patch.object(store, "_publish", side_effect=OSError):
    store.observe(root, "apply", "ok", 7)
assert store.read(root)["incomplete"]
"""
        subprocess.run([python, "-I", "-B", "-c", script], env=self.env, cwd=self.root,
                       capture_output=True, check=True, timeout=30)
        with self.assertRaises(Refusal), held:
            self.fail("the earlier summary and later metadata cannot be combined")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(manage.main(["feedback"]), 0)
        changed, = json.loads(out.getvalue())["projects"]
        self.assertEqual(changed["capacity"]["used"], project["capacity"]["used"] + 3)
        self.assertEqual(changed["recording_coverage"], "incomplete")
        if version == "0.6.2a5":
            local = json.loads(run("report").stdout)
            for field in ("summary", "capacity", "recording_coverage", "judgments"):
                self.assertEqual(changed[field], local[field])
            self.assertEqual(changed["judgments"]["mixed_events"], 1)
            self.assertEqual(changed["judgments"]["events_with_notes"], 1)
            self.assertEqual(changed["judgments"]["events_without_notes"], 0)
        else:
            for field in ("mixed_events", "events_with_notes", "events_without_notes"):
                self.assertIsNone(changed["judgments"][field])
        self.assertNotIn("PRIVATE NOTE", out.getvalue())
        self.assertNotIn("a" * 32, out.getvalue())
        module, = (python.parent.parent / "lib").glob("python*/site-packages/graphvon/feedback.py")
        module.write_bytes(module.read_bytes() + b"\n")
        with self.assertRaises(Refusal):
            status.review_project(row)

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A3_ARCHIVE"), "Supply the published third Alpha")
    def test_slow_previous_reader_cannot_hold_independent_consent_or_hide_a_fresh_result(self):
        python = self.previous_reader()
        first_old = self.base / "first-legacy"
        third = self.base / "third"
        for root in (first_old, third):
            subprocess.run(["git", "init", "-q", "--template=", root], check=True)
        for root in (self.root, third):
            self.register(root, grants=["feedback"])
            feedback.configure(root, "enable")
            feedback.configure(root, "grant")
        feedback.note(self.root, "missed", text="PRIVATE FIRST")

        def previous(root, *argv):
            reply = subprocess.run([python, "-I", "-B", "-m", "graphvon.feedback", *argv], cwd=root,
                                   env=self.env, check=True, capture_output=True, timeout=30)
            return json.loads(reply.stdout)

        for root in (first_old, self.other):
            self.register(root, grants=["feedback"], feedback_python=python)
            previous(root, "enable")
            previous(root, "note", "helpful", "--text", "PRIVATE SECOND")
            previous(root, "grant")

        registrations = self.store.entries()
        original = status._REVIEW
        delayed = f"Path(sys.argv[3]) == Path({str(self.other)!r})"
        spawn = subprocess.Popen
        children = []

        def track(*args, **kwargs):
            child = spawn(*args, **kwargs)
            if Path(args[0][0]) == python and "-c" in args[0]:
                children.append(child)
                self.addCleanup(stop_if_running, child)
            return child

        def stop_if_running(child):
            # Only a failing run needs this fallback. Assert cleanup before invoking it.
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
            child.stdin.close()
            child.stdout.close()

        def closed():
            self.assertTrue(children)
            for child in children:
                self.assertIsNotNone(child.returncode)
                self.assertTrue(child.stdin.closed and child.stdout.closed)

        def verify(output, expected):
            closed()
            line = output.getvalue()
            self.assertNotIn(str(self.base), line)
            self.assertNotIn("PRIVATE", line)
            reply = json.loads(line)
            self.assertEqual(reply["status"], "complete" if expected == 0 else "partial")
            rows = reply["projects"]
            self.assertEqual([row["name"] for row in rows], ["first", "first-legacy", "second", "third"])
            return rows

        with patch.object(status.subprocess, "Popen", track):
            # The old reader and its consent must work before injecting a delay.
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(manage.main(["feedback"]), 0)
            rows = verify(out, 0)
            self.assertEqual([row["summary"]["notes"] for row in rows], [1, 1, 1, 0])
            for n, point in enumerate(("initial", "late"), 1):
                with self.subTest(point=point):
                    children.clear()
                    feedback.configure(self.root, "grant")
                    previous(first_old, "grant")
                    waiting = self.base / point
                    # Let the real reader acquire consent and prepare its
                    # response. Stall only the selected reply, with a finite
                    # fallback so even an unbounded reader fails this test.
                    stall = f"import time; Path({str(waiting)!r}).touch(); time.sleep(45)"
                    if point == "initial":
                        marker = "    print(output, flush=True)"
                        script = original.replace(marker, f"    if {delayed}:\n        {stall}\n{marker}")
                    else:
                        marker = '        print("ok", flush=True)'
                        script = original.replace(marker, '        checks = globals().get("checks", 0) + 1\n'
                                                  f"        if checks == 2 and {delayed}:\n            {stall}\n{marker}")
                    self.assertNotEqual(script, original)
                    out = io.StringIO()
                    with (patch.object(status, "_REVIEW", script), redirect_stdout(out),
                          patch.dict(os.environ, GRAPHVON_FEEDBACK_WAIT_SECONDS="12"),
                          ThreadPoolExecutor(max_workers=1) as pool):
                        request = pool.submit(manage.main, ["feedback"])
                        until = time.monotonic() + 90
                        while not waiting.exists() and not request.done() and time.monotonic() < until:
                            time.sleep(0.01)
                        self.assertTrue(waiting.exists(), [child.returncode for child in children])
                        self.assertFalse(request.done())
                        self.assertEqual(out.getvalue(), "")
                        feedback.configure(self.root, "revoke")
                        previous(first_old, "revoke")
                        self.assertFalse(feedback.read(self.root, rows=False)["review"])
                        feedback.observe(third, "check_update", "ok", 7)
                        self.assertTrue(any(Path(c.args[-1]) == self.other and c.poll() is None for c in children))
                        self.assertEqual(request.result(timeout=45), 1)
                    first, legacy, second, last = verify(out, 1)
                    self.assertEqual(first, {"name": "first", "status": "unavailable"})
                    self.assertEqual(legacy, {"name": "first-legacy", "status": "unavailable"})
                    self.assertEqual(second, {"name": "second", "status": "unavailable"})
                    self.assertEqual((last["status"], last["summary"]["events"]), ("available", n))
                    self.assertEqual(last["summary"]["notes"], 0)
                    self.assertFalse(previous(first_old, "status")["review"])
                    self.assertTrue(previous(self.other, "status")["review"])
                    self.assertTrue(feedback.read(third, rows=False)["review"])
                    self.assertEqual(self.store.entries(), registrations)

            # Both premature EOF and a failed exit after two successful
            # confirmations invalidate just that reader's response.
            feedback.configure(self.root, "grant")
            previous(first_old, "grant")
            marker = "    for query in sys.stdin.buffer:"
            eof = original.replace(marker, f"    if {delayed}:\n        raise SystemExit(0)\n{marker}")
            marker = '        print("ok", flush=True)'
            failed = original.replace(marker, marker + '\n        sent = globals().get("sent", 0) + 1')
            failed += f"\nif {delayed}:\n    raise SystemExit(17 if sent == 2 else 19)\n"
            for failure, script in (("eof", eof), ("failed exit", failed)):
                with self.subTest(failure=failure):
                    children.clear()
                    self.assertNotEqual(script, original)
                    out = io.StringIO()
                    with patch.object(status, "_REVIEW", script), redirect_stdout(out):
                        self.assertEqual(manage.main(["feedback"]), 1)
                    first, legacy, second, last = verify(out, 1)
                    if failure == "failed exit":
                        self.assertEqual([c.returncode for c in children if Path(c.args[-1]) == self.other], [17])
                    self.assertEqual(second, {"name": "second", "status": "unavailable"})
                    self.assertEqual(first["summary"]["notes"], 1)
                    self.assertEqual(legacy["summary"]["notes"], 1)
                    self.assertEqual(last["summary"]["notes"], 0)

            # Cancellation during receive and before output must close the real readers.
            for owner, method in ((status, "_receive"), (manage, "_encode")):
                children.clear()
                with (self.subTest(method=method), patch.object(owner, method, side_effect=KeyboardInterrupt),
                      redirect_stdout(io.StringIO()) as out):
                    self.assertEqual(manage.main(["feedback"]), 2)
                    self.assertNotIn("projects", json.loads(out.getvalue()))
                    closed()
