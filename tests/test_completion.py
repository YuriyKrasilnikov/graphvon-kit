"""Exercise the portable completion example and plausible false successes."""

from contextlib import chdir, redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from graphvon.contracts import parse_json
from graphvon.evidence_check import completion, completion_decision, main, stop
from graphvon.evidence_contracts import completion_subject


GUIDE = Path(__file__).resolve().parents[1] / "docs" / "method" / "README.md"
INVENTORY = "GRAPHVON_COMPLETION_INVENTORY"
INVENTORY_SHA256 = "GRAPHVON_COMPLETION_INVENTORY_SHA256"
INPUT = "GRAPHVON_COMPLETION_INPUT"
TARGET = "GRAPHVON_COMPLETION_TARGET"


def command(text, operation="completion"):
    output = StringIO()
    with patch("graphvon.evidence_sources.read_text", return_value=text) as read, redirect_stdout(output):
        code = main([operation, "--input", str(GUIDE)])
    read.assert_called_once_with(GUIDE)
    return code, json.loads(output.getvalue())


class CompletionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        guide = GUIDE.read_text(encoding="utf-8")
        cls.example = guide.split("```json\n", 1)[1].split("\n```", 1)[0]

    def setUp(self):
        self.settings = self.enterContext(patch("graphvon.evidence_check.environ", {}))
        self.value = parse_json(self.example)
        self.expected = self.value["expected"]
        self.observed = self.value["observed"]
        self.preview = self.observed["issues"]["preview"]
        self.export = self.observed["issues"]["export"]
        self.branch = self.observed["branches"]["reports"]

    def unfinished(self):
        before = deepcopy(self.value)
        code, report = command(json.dumps(self.value))
        self.assertEqual(code, 1, report)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(completion(self.value), report)
        self.assertEqual(self.value, before)
        return report

    def test_documented_command_and_negative_control(self):
        code, report = command(self.example)
        self.assertEqual((code, report["status"]), (0, "complete"))
        self.assertEqual(report["issues"]["preview"]["personal"], "accepted")
        self.assertEqual(report["issues"]["export"]["personal"], "not_requested")
        self.assertEqual(report["branches"]["reports"]["result"], "released")
        del self.export["checks"]["older"]
        issues = self.unfinished()["issues"]
        self.assertEqual(issues["preview"]["status"], "complete")
        self.assertEqual(issues["export"]["checks"], {"header": "pass", "older": "missing"})
        self.assertEqual(issues["export"]["technical"], "unsupported")
        self.assertEqual(issues["export"]["tracker"], "premature_closure")

    def test_handoff_cannot_assign_the_requester_or_mask_missing_evidence(self):
        del self.export["checks"]["older"]["observation"]
        self.export["personal"] = dict(self.preview["personal"], result="pending")
        self.export["hold"] = {"reason": "Older sample unavailable", "owner": "Test lead",
                               "next": "Open the original sample", "retry": "Archive restored"}
        item = self.unfinished()["issues"]["export"]
        self.assertEqual(item["checks"]["older"], "missing")
        self.assertEqual(item["personal"], "unrequested")
        self.assertEqual(item["tracker"], "premature_closure")
        self.assertEqual(item["hold"], self.export["hold"])

    def test_personal_decision_never_substitutes_for_technical_review(self):
        del self.preview["technical"]
        self.export["technical"] = "partial"
        issues = self.unfinished()["issues"]
        self.assertEqual(issues["preview"]["technical"], "missing")
        self.assertEqual(issues["export"]["technical"], "partial")
        for issue in issues.values():
            self.assertEqual(issue["tracker"], "premature_closure")

    def test_personal_wait_is_local_and_does_not_stop_checks_or_branch_work(self):
        for decision in ("pending", "declined"):
            with self.subTest(decision=decision):
                self.preview["personal"]["result"] = decision
                report = self.unfinished()
                self.assertEqual(report["issues"]["preview"]["personal"], decision)
                self.assertEqual(report["issues"]["preview"]["technical"], "pass")
                self.assertEqual(report["issues"]["export"]["status"], "complete")
                self.assertEqual(report["branches"]["reports"]["status"], "complete")
        del self.preview["personal"]
        self.assertEqual(self.unfinished()["issues"]["preview"]["personal"], "missing")

    def test_reassess_changed_choice_and_criterion_at_the_same_revision(self):
        self.expected["issues"]["preview"]["personal"] = "Revised request"
        self.expected["issues"]["export"]["criteria"]["older"] = "Two previous versions"
        issues = self.unfinished()["issues"]
        self.assertEqual(issues["preview"]["personal"], "stale")
        self.assertEqual(issues["preview"]["technical"], "pass")
        self.assertEqual(issues["export"]["checks"], {"header": "pass", "older": "stale"})
        self.expected["issues"]["preview"]["personal"] = None
        self.assertEqual(self.unfinished()["issues"]["preview"]["personal"], "unrequested")

    def test_reviewed_candidate_does_not_establish_the_integrated_result(self):
        self.expected["revision"] = "New integration"
        report = self.unfinished()
        for issue in report["issues"].values():
            self.assertEqual(issue["revision"], "stale")
            self.assertEqual(set(issue["checks"].values()), {"stale"})
            self.assertEqual(issue["technical"], "stale")
            self.assertEqual(issue["tracker"], "stale")
        self.assertEqual(report["issues"]["preview"]["personal"], "stale")
        self.assertEqual(report["branches"]["reports"]["status"], "complete")

    def test_unknown_or_unsupported_result_never_counts_as_a_pass(self):
        for change, expected in [({"result": "fail"}, "fail"), ({"result": "unknown"}, "unknown"),
                                 ({"result": "unsupported"}, "unsupported"),
                                 ({"result": True}, "invalid"), ({"observation": " "}, "invalid")]:
            with self.subTest(change=change):
                self.export["checks"]["older"].update(result="pass", observation="EUR displayed")
                self.export["checks"]["older"].update(change)
                item = self.unfinished()["issues"]["export"]
                self.assertEqual(item["checks"]["older"], expected)
                self.assertEqual(item["technical"], "unsupported")

    def test_observation_requires_visible_text_without_flattening_lines(self):
        older = self.export["checks"]["older"]
        for text in ("\u200b", "\ufeff", "\x01", " \n\u0301\ufe0f", "\u3164\u2800"):
            with self.subTest(text=ascii(text)):
                older["observation"] = text
                item = self.unfinished()["issues"]["export"]
                self.assertEqual(item["checks"]["older"], "invalid")
                self.assertEqual(item["technical"], "unsupported")
                self.assertEqual(item["tracker"], "premature_closure")
        older["observation"] = "\ufeffСумма\n  20 €"
        self.assertEqual(command(json.dumps(self.value))[0], 0)

    def test_reconcile_partial_delivery_and_unverified_tracker_actions(self):
        self.expected["issues"]["export"]["target"] = "open"
        self.assertEqual(self.unfinished()["issues"]["export"]["tracker"], "premature_closure")
        self.export["technical"] = "partial"
        self.export["tracker"].update(result="open", observation="Still open for the older client")
        del self.export["checks"]["older"]
        self.export["hold"] = {"reason": "Client offline", "owner": "Compatibility lead",
                               "next": "Check older client", "retry": "Client returns"}
        item = self.unfinished()["issues"]["export"]
        self.assertEqual((item["tracker"], item["status"]), ("open", "held"))
        self.assertEqual(item["hold"]["owner"], "Compatibility lead")
        self.expected["issues"]["export"]["tracker"] = "Later event"
        self.assertEqual(self.unfinished()["issues"]["export"]["tracker"], "stale")
        del self.export["tracker"]
        self.assertEqual(self.unfinished()["issues"]["export"]["tracker"], "missing")

    def test_after_interruption_the_expected_inventory_survives(self):
        for rows in ({}, {"issues": {"export": None}, "branches": {"reports": None}}):
            with self.subTest(rows=rows):
                self.value["observed"] = rows
                report = self.unfinished()
                self.assertEqual(set(report["issues"]), {"preview", "export"})
                self.assertEqual(report["issues"]["export"]["checks"]["older"], "missing")
                self.assertEqual(report["issues"]["preview"]["tracker"], "missing")
                self.assertEqual(report["branches"]["reports"]["result"], "missing")

    def test_retained_branch_requires_its_own_reason_and_retry_then_readback(self):
        released = deepcopy(self.branch)
        self.branch.update(result="retained", observation="Checked out for another task")
        self.assertEqual(self.unfinished()["branches"]["reports"]["hold"], "missing")
        self.branch["hold"] = {"owner": "Maintainer", "next": "Check occupancy",
                               "reason": "Worktree in use", "retry": "Other task ends"}
        item = self.unfinished()["branches"]["reports"]
        self.assertEqual((item["result"], item["status"]), ("retained", "held"))
        for key in ("reason", "owner", "next", "retry"):
            with self.subTest(key=key):
                value = self.branch["hold"].pop(key)
                self.assertEqual(self.unfinished()["branches"]["reports"]["hold"], "invalid")
                self.branch["hold"][key] = "\n\u200b\ufeff"
                self.assertEqual(self.unfinished()["branches"]["reports"]["hold"], "invalid")
                self.branch["hold"][key] = value
        self.branch.update(released)
        self.assertEqual(self.unfinished()["branches"]["reports"]["status"], "held")
        del self.branch["hold"]
        self.assertEqual(completion(self.value)["status"], "complete")
        self.expected["branches"]["reports"] = "Recreated branch"
        self.assertEqual(self.unfinished()["branches"]["reports"]["result"], "stale")

    def test_unexpected_records_require_reconciliation(self):
        self.export["checks"]["extra"] = self.export["checks"]["header"]
        self.observed["issues"]["other"] = self.preview
        self.observed["branches"]["other"] = self.branch
        report = self.unfinished()
        self.assertEqual(report["issues"]["export"]["checks"]["extra"], "unexpected")
        self.assertEqual(report["issues"]["other"]["status"], "unexpected")
        self.assertEqual(report["branches"]["other"]["status"], "unexpected")

    def test_invalid_scope_and_duplicate_fields_are_refused(self):
        for section, key, value in [
            (self.value, "version", True), (self.expected, "issues", {}),
            (self.expected, "branches", []), (self.expected["issues"]["export"], "criteria", {}),
            (self.expected["issues"]["preview"], "personal", " "),
            (self.expected["issues"]["preview"], "personal", True),
            (self.export, "accepted", True),
        ]:
            with self.subTest(key=key, value=value), patch.dict(section, {key: value}):
                self.assertEqual(command(json.dumps(self.value)), (2, {"error": "invalid_input"}))
        duplicate = self.example.replace('"export":', '"export": {}, "export":', 1)
        self.assertEqual(command(duplicate), (2, {"error": "invalid_input"}))

    def test_check_keeps_its_original_report_and_exit_contract(self):
        self.assertEqual(command(self.example, "check"), (2, {"error": "invalid_input"}))
        original = {"version": 1, "scope": "Local sample", "upstream": {}, "change": {},
                    "selections": [], "observations": [], "correspondence": {}, "claim": {},
                    "joint_assessment": None, "decision": None}
        code, report = command(json.dumps(original), "check")
        self.assertEqual(code, 0)
        self.assertEqual(report["supplied"]["status"], "unvalidated")
        self.assertEqual(report["findings"], [{"code": "historical_unavailable"},
                                              {"code": "git_unavailable"}])
        self.settings[INVENTORY] = "private-value"
        self.assertEqual(command(json.dumps(original), "check"), (code, report))


class ReconciliationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        guide = GUIDE.read_text(encoding="utf-8")
        _, submission, inventory = guide.split("```json\n", 2)
        cls.example = submission.split("```", 1)[0]
        cls.inventory = inventory.split("```", 1)[0]
        cls.digest = inventory.split("--inventory-sha256 ", 1)[1].split()[0]

    def setUp(self):
        self.settings = self.enterContext(patch("graphvon.evidence_check.environ", {}))
        self.project = {INVENTORY: str(GUIDE), INVENTORY_SHA256: self.digest}
        self.value = parse_json(self.example)
        self.expected = self.value["expected"]
        self.observed = self.value["observed"]
        # Use two real, distinct paths for identity checks, with the guide's
        # selected texts supplied at the same reader boundary as completion.
        self.record = Path(__file__).resolve()
        self.ordinary = ["completion", "--input", str(self.record)]
        self.args = ["reconcile", "--input", str(self.record), "--inventory", str(GUIDE),
                     "--inventory-sha256", self.digest]

    def invoke(self, args, code):
        output, errors = StringIO(), StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            actual = main(args)
        self.assertEqual(errors.getvalue(), "")
        result = json.loads(output.getvalue())
        self.assertEqual(actual, code, result)
        if code == 2:
            self.assertEqual(result["error"], "invalid_input")
            self.assertNotIn("status", result)
            self.assertNotIn("submission_sha256", result)
            self.assertNotIn("inventory_sha256", result)
            for private in (str(GUIDE), str(self.record), self.digest, "0" * 64,
                            "private-value", "Previous client opened"):
                self.assertNotIn(private, output.getvalue())
        else:
            self.assertEqual(result["status"], "complete" if code == 0 else "incomplete")
        return result

    def compare(self, code=1, *, submission=None, inventory=None, args=None):
        files = {self.record: json.dumps(self.value) if submission is None else submission,
                 GUIDE: self.inventory if inventory is None else inventory}
        with patch("graphvon.evidence_sources.read_text", side_effect=files.__getitem__):
            return self.invoke(self.args if args is None else args, code)

    def test_approved_sample_and_common_omission(self):
        self.assertEqual(sha256(self.inventory.encode()).hexdigest(), self.digest)
        result = self.compare(0, submission=self.example)
        self.assertEqual(result["submission_sha256"], sha256(self.example.encode()).hexdigest())
        self.assertEqual(result["inventory_sha256"], self.digest)
        self.assertEqual(result["scope_differences"], [])
        del self.expected["issues"]["export"]["criteria"]["older"]
        del self.observed["issues"]["export"]["checks"]["older"]
        self.assertEqual(self.compare(0, args=self.ordinary), completion(self.value))
        result = self.compare()
        self.settings.update(self.project)
        self.assertEqual(self.compare(args=self.ordinary), result)
        self.assertEqual(result["submission_sha256"], sha256(json.dumps(self.value).encode()).hexdigest())
        self.assertEqual(result["inventory_sha256"], self.digest)
        self.assertEqual(result["scope_differences"], [
            {"path": ["issues", "export", "criteria", "older"], "status": "missing"}])
        self.assertEqual(result["issues"]["export"]["checks"]["older"], "missing")
        self.assertEqual(result["issues"]["export"]["technical"], "unsupported")
        self.assertEqual(result["issues"]["preview"]["status"], "complete")
        self.assertEqual(result["branches"]["reports"]["status"], "complete")

    def test_whole_missing_page_new_criterion_and_missing_resource(self):
        project = parse_json(self.inventory)
        for index in range(3, 11):
            key = f"report-{index}"
            project["issues"][key] = deepcopy(project["issues"]["export"])
            if index <= 7:
                self.expected["issues"][key] = self.expected["issues"]["export"]
                self.observed["issues"][key] = self.observed["issues"]["export"]
        project["issues"]["report-3"]["criteria"]["units"] = "units-v1"
        self.expected["branches"].clear()
        self.observed["branches"].clear()
        self.assertEqual(completion(self.value)["status"], "complete")
        inventory = json.dumps(project)
        digest = sha256(inventory.encode()).hexdigest()
        result = self.compare(inventory=inventory, args=self.args[:-1] + [digest])
        self.settings.update({INVENTORY: str(GUIDE), INVENTORY_SHA256: digest})
        self.assertEqual(self.compare(inventory=inventory, args=self.ordinary), result)
        self.assertCountEqual(result["scope_differences"], [
            {"path": ["issues", key], "status": "missing"} for key in ("report-8", "report-9", "report-10")
        ] + [{"path": ["issues", "report-3", "criteria", "units"], "status": "missing"},
             {"path": ["branches", "reports"], "status": "missing"}])
        self.assertEqual(result["issues"]["report-10"]["technical"], "missing")
        self.assertEqual(result["issues"]["report-3"]["checks"]["units"], "missing")
        self.assertEqual(result["branches"]["reports"]["result"], "missing")

    def test_same_pass_binds_the_exact_observation_and_line_endings_on_every_run(self):
        original = self.compare(0, submission=self.example)
        self.settings.update({INVENTORY: str(GUIDE), INVENTORY_SHA256: self.digest.upper()})
        self.assertEqual(self.compare(0, submission=self.example, args=self.ordinary), original)
        changed = self.example.replace("EUR intact", "€ intact")
        self.assertNotEqual(changed, self.example)
        for text in (changed, changed.replace("\n", "\r\n")):
            expected = {**original, "submission_sha256": sha256(text.encode()).hexdigest()}
            self.assertEqual(self.compare(0, submission=text, args=self.ordinary), expected)
            self.assertEqual(self.compare(0, submission=text), expected)

        inventory = self.inventory.replace("\n", "\r\n")
        self.compare(2, inventory=inventory, args=self.ordinary)
        digest = sha256(inventory.encode()).hexdigest()
        self.settings[INVENTORY_SHA256] = digest
        self.assertEqual(self.compare(0, submission=self.example, inventory=inventory, args=self.ordinary),
                         {**original, "inventory_sha256": digest})

    def test_configured_completion_after_interruption_keeps_each_obligation_visible(self):
        self.settings.update(self.project)
        original = self.compare(0, submission=self.example, args=self.ordinary)
        preview = self.observed["issues"]["preview"]
        del preview["technical"]
        preview["personal"]["result"] = "pending"
        hold = {"reason": "Worktree occupied", "owner": "Maintainer",
                "next": "Recheck the tip and users", "retry": "Other task ends"}
        self.observed["branches"]["reports"].update(result="retained", observation="In use", hold=hold)
        result = self.compare(args=self.ordinary)
        self.assertEqual(result["issues"]["preview"]["technical"], "missing")
        self.assertEqual(result["issues"]["preview"]["personal"], "pending")
        self.assertEqual(result["issues"]["export"]["personal"], "not_requested")
        self.assertEqual(result["issues"]["export"]["status"], "complete")
        self.assertEqual(result["branches"]["reports"], {"result": "retained", "status": "held", "hold": hold})
        self.assertEqual(self.compare(0, submission=self.example, args=self.ordinary), original)

    def test_changed_expectation_cannot_disappear_when_observations_match_project(self):
        original = completion(self.value)
        for path, change in (
            (["revision"], "A"),
            (["issues", "export", "target"], "open"),
            (["issues", "export", "personal"], "unrequested-review"),
            (["issues", "preview", "personal"], None),
            (["issues", "export", "criteria", "older"], "compat-v1"),
            (["branches", "reports"], "tip-3"),
        ):
            row = self.expected
            for key in path[:-1]:
                row = row[key]
            with self.subTest(path=path), patch.dict(row, {path[-1]: change}):
                result = self.compare()
                self.assertEqual(result["scope_differences"], [{"path": path, "status": "changed"}])
                self.assertEqual(result["issues"], original["issues"])
                self.assertEqual(result["branches"], original["branches"])

    def test_matching_submitted_lists_with_different_bases_at_the_same_revision(self):
        expected, observed = self.expected["issues"], self.observed["issues"]
        expected["preview"]["personal"] = observed["preview"]["personal"]["basis"] = "request-2"
        expected["export"]["criteria"]["older"] = observed["export"]["checks"]["older"]["basis"] = "compat-v1"
        expected["export"]["tracker"] = observed["export"]["tracker"]["basis"] = "e6"
        self.expected["branches"]["reports"] = self.observed["branches"]["reports"]["basis"] = "tip-3"
        self.assertEqual(completion(self.value)["status"], "complete")
        result = self.compare()
        self.assertCountEqual(result["scope_differences"], [
            {"path": path, "status": "changed"} for path in (
                ["issues", "preview", "personal"], ["issues", "export", "criteria", "older"],
                ["issues", "export", "tracker"], ["branches", "reports"])])
        self.assertEqual(result["issues"]["preview"]["personal"], "stale")
        self.assertEqual(result["issues"]["preview"]["technical"], "pass")
        self.assertEqual(result["issues"]["export"]["checks"], {"header": "pass", "older": "stale"})
        self.assertEqual(result["issues"]["export"]["tracker"], "stale")
        self.assertEqual(result["branches"]["reports"]["result"], "stale")

    def test_moved_criterion_extra_issue_and_renamed_branch(self):
        for group, key in ((self.expected, "criteria"), (self.observed, "checks")):
            issues = group["issues"]
            issues["preview"][key]["older"] = issues["export"][key].pop("older")
            issues["other"] = issues["export"]
            group["branches"]["reports/local"] = group["branches"].pop("reports")
        self.assertEqual(completion(self.value)["status"], "complete")
        result = self.compare()
        self.assertCountEqual(result["scope_differences"], [
            {"path": ["issues", "preview", "criteria", "older"], "status": "extra"},
            {"path": ["issues", "export", "criteria", "older"], "status": "missing"},
            {"path": ["issues", "other"], "status": "extra"},
            {"path": ["branches", "reports/local"], "status": "extra"},
            {"path": ["branches", "reports"], "status": "missing"}])
        self.assertEqual(result["issues"]["other"]["status"], "unexpected")
        self.assertEqual(result["branches"]["reports/local"]["status"], "unexpected")

    def test_technical_review_is_required_during_a_personal_wait(self):
        preview = self.observed["issues"]["preview"]
        del preview["technical"]
        preview["personal"]["result"] = "pending"
        result = self.compare()
        self.assertEqual(result["scope_differences"], [])
        self.assertEqual(result["issues"]["preview"]["technical"], "missing")
        self.assertEqual(result["issues"]["preview"]["tracker"], "premature_closure")
        self.assertEqual(result["issues"]["export"]["status"], "complete")

    def test_no_missing_conflicting_or_implicit_selection(self):
        for offset in (1, 3, 5):
            option = self.args[offset]
            for args in (self.args[:offset] + self.args[offset+2:], self.args + [option, "private-value"]):
                with self.subTest(option=option, count=args.count(option)):
                    self.assertIn(option, self.compare(2, args=args)["reason"])
        for digest in ("private-value", "0" * 64):
            self.assertIn("SHA-256", self.compare(2, args=self.args[:-1] + [digest])["reason"])
        for operation in ("completion", "check"):
            self.compare(2, args=[operation] + self.args[1:])
        self.assertIn("SHA-256", self.compare(2, inventory=self.inventory.replace("\n", "\r\n"))["reason"])
        self.compare(0)

    def test_project_settings_must_stand_on_their_own_even_with_valid_explicit_options(self):
        for settings in (
            {INVENTORY: str(GUIDE)}, {INVENTORY_SHA256: self.digest},
            {INVENTORY: "", INVENTORY_SHA256: ""},
            *({**self.project, INVENTORY: path} for path in ("", "  ", "private-value", str(self.record))),
            *({**self.project, INVENTORY_SHA256: digest} for digest in ("", "  ", "private-value", "0" * 64)),
        ):
            with self.subTest(settings=settings), patch.dict(self.settings, settings):
                self.assertTrue(self.compare(2, args=self.ordinary)["reason"])
                self.assertTrue(self.compare(2)["reason"])
        self.settings.update(self.project)
        self.assertEqual(self.compare(0, args=self.ordinary), self.compare(0))

    def test_explicit_selection_must_be_complete_and_agree_with_the_project(self):
        self.settings.update(self.project)
        for args in (self.args[:4] + ["private-value"] + self.args[5:], self.args[:-1] + ["0" * 64]):
            self.assertIn("match", self.compare(2, args=args)["reason"])
        for args in (self.args[:3], self.args[:-2], self.args[:3] + self.args[5:],
                     self.ordinary + ["--input", str(self.record)], self.ordinary + self.args[3:]):
            self.compare(2, args=args)
        self.assertEqual(self.compare(0), self.compare(0, args=self.ordinary))

    def test_refuse_invalid_records_before_replacing_any_scope(self):
        for role, text in (("inventory", self.inventory), ("submission", self.example)):
            for broken in (text.replace('"export":', '"export": {}, "export":', 1),
                           text.replace('"older": "compat-v2"', '"older": false'),
                           text.replace('"personal": null', '"personal": []'),
                           '{"private-value":', self.example if role == "inventory" else self.inventory):
                with self.subTest(role=role):
                    args = self.args if role == "submission" else self.args[:-1] + [sha256(broken.encode()).hexdigest()]
                    self.assertIn(role, self.compare(2, args=args, **{role: broken})["reason"])

    def test_reject_aliased_unavailable_and_unstable_inputs_and_allow_retry(self):
        for path in (str(self.record), "private-value", str(GUIDE.parent), str(GUIDE / "private-value")):
            self.assertIn("inventory", self.compare(2, args=self.args[:4] + [path] + self.args[5:])["reason"])
        for index, role in enumerate(("submission", "inventory")):
            for failure in (PermissionError("private-value"), (self.example, self.inventory)[index] + " "):
                reads = [self.example, self.inventory] * 2
                reads[index + 2] = failure
                for args in (self.args, self.ordinary):
                    with patch.dict(self.settings, self.project), patch("graphvon.evidence_sources.read_text",
                                                                       side_effect=reads):
                        self.assertIn(role, self.invoke(args, 2)["reason"])
        self.compare(0)

    def test_real_files_reject_links_and_replacement_even_with_identical_bytes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            record, inventory = root / "record", root / "inventory"
            record.write_bytes(self.example.encode())
            inventory.write_bytes(self.inventory.encode())
            args = ["reconcile", "--input", str(record), "--inventory", str(inventory),
                    "--inventory-sha256", self.digest]
            self.invoke(args, 0)
            link = root / "link"
            link.symlink_to(inventory)
            self.invoke(args[:4] + [str(link)] + args[5:], 2)
            link.unlink()
            link.hardlink_to(inventory)
            self.invoke(args, 2)
            link.unlink()
            self.settings.update({INVENTORY: str(inventory), INVENTORY_SHA256: self.digest})
            ordinary = ["completion", "--input", str(record)]
            for role, target in (("inventory", inventory), ("submission", record)):
                def replace_during_check(value):
                    link.replace(target)
                    return completion(value)

                for command_args in (args, ordinary):
                    link.write_bytes(target.read_bytes())
                    with patch("graphvon.evidence_check.completion", side_effect=replace_during_check):
                        self.assertIn(role, self.invoke(command_args, 2)["reason"])
                    self.invoke(command_args, 0)
            self.assertEqual(record.read_bytes(), self.example.encode())
            self.assertEqual(inventory.read_bytes(), self.inventory.encode())


@unittest.skipUnless(os.name == "posix", "Local POSIX SQLite reservations")
class ReservationCommandTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(chdir(directory))
        self.enterContext(patch("graphvon.evidence_check.environ", {}))
        self.store = directory / "claims"
        self.request = directory / "request.json"
        self.request.write_text('{"version":1,"operation":"initialize"}', encoding="utf-8")
        self.args = ["reservations", "--store", str(self.store), "--input", str(self.request)]

    def invoke(self, args, code):
        output, errors = StringIO(), StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            actual = main(args)
        self.assertEqual(errors.getvalue(), "")
        result = json.loads(output.getvalue())
        self.assertEqual(actual, code, result)
        if code == 2:
            self.assertEqual(result["error"], "invalid_input")
            self.assertNotIn(str(self.store.parent), output.getvalue())
        return result

    def test_only_an_explicit_matching_write_can_change_reservations(self):
        initialized = self.invoke([*self.args, "--write", "initialize"], 0)
        self.assertEqual(initialized["status"], "initialized")
        source = initialized["source"]
        claim = {"attempt": "first", "project": "reports", "action": "export", "worker": "writer",
                 "targets": ["report"], "recipient": "reader", "intent": "publish", "basis": "order"}
        release = {"outcome": "absent", "writer_stopped": True,
                   "no_delayed_delivery": True, "evidence": "checked recipient"}

        def run(operation, *options, code=0, **extra):
            request = dict(version=1, operation=operation, source=source, **extra)
            self.request.write_text(json.dumps(request), encoding="utf-8")
            return self.invoke([*self.args, *options], code)

        run("claim", code=2, claim=claim)
        run("claim", "--write", "release", code=2, claim=claim)
        run("inspect", "--write", "claim", code=2)
        self.assertEqual(run("inspect"), {"status": "observed", "source": source, "attempts": []})
        self.assertEqual(run("claim", "--write", "claim", claim=claim),
                         {"status": "claimed", "source": source, "attempt": "first"})
        run("claim", "--write", "claim", code=2, claim=claim)
        run("release", code=2, claim=claim, release=release)
        run("release", "--write", "claim", code=2, claim=claim, release=release)
        self.assertIsNone(run("inspect")["attempts"][0]["release"])
        self.assertEqual(run("release", "--write", "release", claim=claim, release=release)["status"], "released")
        self.assertEqual(run("inspect")["attempts"][0]["release"], release)
        retry = dict(claim, attempt="retry", retry_of="first")
        self.assertEqual(run("claim", "--write", "claim", claim=retry)["attempt"], "retry")

    def test_invalid_requests_and_ambiguous_flags_cannot_initialize_storage(self):
        write = ["--write", "initialize"]
        for extra in ([], ["--write", "claim"], ["--write", "inspect"], write * 2,
                      write + self.args[1:3], write + self.args[3:], write + ["--basis"],
                      *(write + [option, "x"] for option in ("--order", "--state", "--inventory", "--inventory-sha256"))):
            with self.subTest(options=extra):
                self.invoke(self.args + extra, 2)
        for args in (self.args[:3], ["reservations", *self.args[3:]],
                     [*self.args[:2], self.store.name, *self.args[3:]], [*self.args[:-1], self.request.name]):
            self.invoke(args + write, 2)
        for text in ("{", "null", '{"version":true,"operation":"initialize"}',
                     '{"version":1,"operation":"inspect","operation":"initialize"}'):
            self.request.write_text(text, encoding="utf-8")
            self.invoke(self.args + write, 2)
        self.assertFalse(self.store.exists())

    def test_reservation_options_are_exclusive_to_reservations(self):
        for option in (self.args[1:3], ["--write", "claim"]):
            for operation in ("check", "completion", "reconcile", "require-completion", "coordinate"):
                result = self.invoke([operation, *option], 2)
                self.assertIn("reservations", result["reason"])
                if operation == "require-completion":
                    self.assertEqual(result["decision"], "hold")
            event = dict(hook_event_name="Stop", cwd=str(self.store.parent), session_id="s", stop_hook_active=False)
            with patch("sys.stdin", StringIO(json.dumps(event))):
                self.assertIs(self.invoke(["stop", *option], 0)["continue"], False)


class RequiredCompletionTests(unittest.TestCase):
    """Real local inputs for pre-action refusal and the native Stop adapter.

    These fixture judgments stand for separately selected project records;
    computing their subject or writing them is not an authority mechanism.
    """

    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.settings = self.enterContext(patch("graphvon.evidence_check.environ", {}))
        self.record = self.directory / "completion.json"
        self.inventory = self.directory / "inventory.json"
        self.policy_file = self.directory / "policy.json"
        self.acceptance_file = self.directory / "acceptance.json"
        request = self.directory / "request.txt"
        request.write_text("Report readers need compatible previews and exports, with public receipt.\n", encoding="utf-8")
        self.value = parse_json(GUIDE.read_text(encoding="utf-8").split("```json\n", 1)[1].split("\n```", 1)[0])
        self.value["version"] = 2
        self.project = deepcopy(self.value["expected"])
        self.project["delivery"] = {
            "outcome": "Compatible previews and exports received", "recipient": "Report readers",
            "scope_revision": "request-4", "project_root": str(self.directory),
            "sources": {"request": {"path": str(request), "sha256": sha256(request.read_bytes()).hexdigest()}},
            "policy": {"path": str(self.policy_file), "sha256": "0" * 64},
            "acceptance": {"path": str(self.acceptance_file), "sha256": "0" * 64},
            "residuals": {"receipt": "public-receipt-v1"},
        }
        self.value["observed"]["delivery"] = {
            "revision": "B", "scope_revision": "request-4",
            "outcome": {"basis": self.project["delivery"]["outcome"], "result": "pass",
                        "observation": "Both previews and compatible exports were received"},
            "recipient": {"basis": "Report readers", "result": "pass", "observation": "Readers confirmed receipt"},
            "residuals": {"receipt": {"basis": "public-receipt-v1", "result": "resolved",
                                      "observation": "Published bytes were independently obtained"}},
        }
        self.policy = {
            "version": 1, "status": "active", "scope_revision": "request-4",
            "coordinator": "Maintainer", "authors": ["Implementer"],
            "continuation": {"status": "authorized", "reason": "Finish the accepted request",
                             "owner": "Implementer", "next": "Resolve outstanding criteria",
                             "retry": "Fresh observations and coordinator acceptance are available"},
        }
        self.event = {"hook_event_name": "Stop", "session_id": "fixture-session",
                      "cwd": str(self.directory), "stop_hook_active": False,
                      "transcript_path": str(self.directory / "transcript.jsonl"),
                      "last_assistant_message": "FIRST message is already delivered"}
        self.persist()

    def write_json(self, path, value):
        data = (json.dumps(value, indent=2) + "\n").encode()
        path.write_bytes(data)
        return sha256(data).hexdigest()

    def persist(self, *, sync_scope=True, acceptance=None):
        self.project["delivery"]["policy"]["sha256"] = self.write_json(self.policy_file, self.policy)
        if acceptance is None:
            acceptance = {
                "version": 1, "subject": completion_subject(self.project, self.value["observed"]),
                "coordinator": self.policy["coordinator"],
                "issues": {key: {cid: {"basis": basis, "result": "accepted",
                                      "observation": "Coordinator independently verified the delivered criterion"}
                                 for cid, basis in issue["criteria"].items()}
                           for key, issue in self.project["issues"].items()},
            }
        self.project["delivery"]["acceptance"]["sha256"] = self.write_json(self.acceptance_file, acceptance)
        if sync_scope:
            self.value["expected"] = deepcopy(self.project)
        self.write_json(self.record, self.value)
        digest = self.write_json(self.inventory, self.project)
        self.settings.update({INPUT: str(self.record), INVENTORY: str(self.inventory), INVENTORY_SHA256: digest})

    def decision(self):
        return completion_decision(str(self.record), str(self.inventory), self.settings[INVENTORY_SHA256],
                                   cwd=str(self.directory))

    def invoke(self, operation, *, event=None, extra=()):
        output = StringIO()
        with redirect_stdout(output), patch("sys.stdin", StringIO(json.dumps(self.event if event is None else event))), \
                patch("graphvon.evidence_check.Path.cwd", return_value=self.directory):
            code = main([operation, *extra])
        return code, json.loads(output.getvalue())

    def test_required_operation_passes_current_independent_acceptance_and_preserves_raw_boundary(self):
        decision = self.decision()
        self.assertEqual((decision["decision"], decision["status"]), ("allow", "complete"))
        report = decision["report"]
        self.assertEqual(report["issues"]["preview"]["coordinator"], {"currency": "accepted"})
        self.assertEqual(report["delivery"]["sources"], {"request": "current"})
        self.assertEqual(report["scope_differences"], [])
        self.assertEqual(completion(self.value)["status"], "incomplete")
        self.assertEqual(self.invoke("require-completion"), (0, decision))
        self.assertEqual(self.invoke("require-completion", extra=("--input", str(self.record))), (0, decision))
        self.assertEqual(self.invoke("completion", extra=("--input", str(self.record))), (0, report))
        self.assertEqual(self.invoke("stop"), (0, {}))

    def test_omissions_from_both_submitted_lists_leave_whole_obligations_open(self):
        del self.value["expected"]["issues"]["export"]["criteria"]["older"]
        del self.value["observed"]["issues"]["export"]["checks"]["older"]
        self.value["expected"]["branches"].clear()
        self.value["observed"]["branches"].clear()
        self.value["expected"]["delivery"]["residuals"].clear()
        self.value["observed"]["delivery"]["residuals"].clear()
        self.persist(sync_scope=False)
        self.value["expected"]["delivery"]["acceptance"] = deepcopy(self.project["delivery"]["acceptance"])
        self.write_json(self.record, self.value)
        decision = self.decision()
        self.assertEqual(decision["decision"], "hold")
        report = decision["report"]
        self.assertEqual(report["issues"]["export"]["checks"]["older"], "missing")
        self.assertEqual(report["branches"]["reports"]["result"], "missing")
        self.assertEqual(report["delivery"]["residuals"]["receipt"]["result"], "missing")
        self.assertCountEqual(report["scope_differences"], [
            {"path": path, "status": "missing"} for path in (
                ["issues", "export", "criteria", "older"], ["branches", "reports"],
                ["delivery", "residuals", "receipt"])])
        self.assertEqual(self.invoke("require-completion")[0], 1)

    def test_omitted_service_cannot_be_hidden_by_an_agreeing_report(self):
        self.assertEqual(self.decision()["decision"], "allow")
        del self.value["expected"]["issues"]["export"]
        del self.value["observed"]["issues"]["export"]
        # Keep the separate inventory intact. Even a fresh positive assessment
        # cannot fill in the observations that the submitter removed.
        self.persist(sync_scope=False)
        self.value["expected"]["delivery"]["acceptance"] = deepcopy(self.project["delivery"]["acceptance"])
        self.write_json(self.record, self.value)

        decision = self.decision()
        self.assertEqual((decision["decision"], decision["status"]), ("hold", "incomplete"))
        report = decision["report"]
        self.assertEqual(report["delivery"]["acceptance"], "current")
        self.assertEqual(report["scope_differences"], [
            {"path": ["issues", "export"], "status": "missing"}])
        self.assertEqual(report["issues"]["export"]["checks"]["older"], "missing")
        self.assertEqual(report["issues"]["preview"]["status"], "complete")

    def test_service_stays_required_when_its_practice_review_disappears(self):
        basis = "reports/export/R1/attempt-a"
        self.project["issues"]["export"]["criteria"]["practice"] = basis
        observed = self.value["observed"]["issues"]["export"]
        current = {"basis": basis, "result": "pass",
                   "observation": "The reader confirmed the export practice on this attempt."}
        observed["checks"]["practice"] = current
        self.persist()
        self.assertEqual(self.decision()["decision"], "allow")

        for expected, row in (("stale", dict(current, basis="reports/export/R0/attempt-a")),
                              ("invalid", dict(current, observation="  "))):
            with self.subTest(expected=expected):
                observed["checks"]["practice"] = row
                self.persist()
                decision = self.decision()
                self.assertEqual(decision["decision"], "hold")
                self.assertEqual(decision["report"]["issues"]["export"]["checks"]["practice"], expected)
                self.assertEqual(decision["report"]["scope_differences"], [])

        del self.value["expected"]["issues"]["export"]["criteria"]["practice"]
        del observed["checks"]["practice"]
        self.persist(sync_scope=False)
        self.value["expected"]["delivery"]["acceptance"] = deepcopy(self.project["delivery"]["acceptance"])
        self.write_json(self.record, self.value)
        decision = self.decision()
        self.assertEqual((decision["decision"], decision["status"]), ("hold", "incomplete"))
        report = decision["report"]
        self.assertEqual(report["delivery"]["acceptance"], "current")
        self.assertEqual(report["scope_differences"], [
            {"path": ["issues", "export", "criteria", "practice"], "status": "missing"}])
        export = report["issues"]["export"]
        self.assertEqual(export["checks"]["practice"], "missing")
        self.assertEqual(export["checks"]["older"], "pass")
        self.assertEqual(export["technical"], "unsupported")
        self.assertEqual(export["tracker"], "premature_closure")
        self.assertEqual(report["issues"]["preview"]["status"], "complete")

        observed["checks"]["practice"] = current
        self.persist()
        self.assertEqual(self.decision()["decision"], "allow")

    def test_original_outcome_recipient_and_scope_cannot_be_replaced_by_matching_lists(self):
        for key, replacement in (("outcome", "Only a preview"), ("recipient", "Implementer"),
                                 ("scope_revision", "smaller-request")):
            with self.subTest(key=key):
                before = deepcopy(self.value)
                self.value["expected"]["delivery"][key] = replacement
                actual = self.value["observed"]["delivery"]
                if key == "scope_revision":
                    actual[key] = replacement
                else:
                    actual[key]["basis"] = replacement
                self.persist(sync_scope=False)
                report = self.decision()["report"]
                self.assertEqual(report["status"], "incomplete")
                self.assertEqual(report["delivery"][key], "stale")
                self.assertTrue(report["scope_differences"])
                self.value = before

    def test_each_criterion_requires_independent_coordinator_even_with_personal_acceptance(self):
        receipt = parse_json(self.acceptance_file.read_text())
        for change, state in (("missing", "missing"), ("pending", "pending"), ("declined", "declined")):
            edited = deepcopy(receipt)
            if change == "missing":
                del edited["issues"]["preview"]["currency"]
            else:
                edited["issues"]["preview"]["currency"]["result"] = change
            self.persist(acceptance=edited)
            report = self.decision()["report"]
            self.assertEqual(report["issues"]["preview"]["personal"], "accepted")
            self.assertEqual(report["issues"]["preview"]["coordinator"], {"currency": state})
            self.assertEqual(report["issues"]["preview"]["tracker"], "premature_closure")
            self.assertEqual(report["issues"]["export"]["status"], "complete")
            self.assertEqual(report["status"], "incomplete")
        self.policy["authors"].append("Maintainer")
        self.persist()
        self.assertEqual(self.decision()["report"]["delivery"]["policy"], "not_independent")
        self.assertFalse(stop(self.event, self.settings)["continue"])

    def test_wrong_coordinator_stale_receipt_and_extra_acceptance_are_not_accepted(self):
        original = parse_json(self.acceptance_file.read_text())
        for field, value, expected in (("coordinator", "Someone else", "wrong_coordinator"),
                                       ("subject", "0" * 64, "stale")):
            self.persist(acceptance={**original, field: value})
            result = self.decision()
            self.assertEqual(result["decision"], "hold")
            self.assertEqual(result["report"]["delivery"]["acceptance"], expected)
        receipt = deepcopy(original)
        receipt["issues"]["unlisted"] = {}
        self.persist(acceptance=receipt)
        self.assertEqual(self.decision()["report"]["delivery"]["unexpected_acceptance"], ["unlisted"])
        self.assertEqual(self.decision()["decision"], "hold")

    def test_personal_wait_and_retained_resource_never_replace_coordinator_work(self):
        preview = self.value["observed"]["issues"]["preview"]
        preview["personal"]["result"] = "pending"
        self.value["observed"]["branches"]["reports"].update(
            result="retained", hold={"reason": "Active consumer", "owner": "Maintainer",
                                     "next": "Recheck consumers", "retry": "Consumer releases the branch"})
        self.persist()
        report = self.decision()["report"]
        self.assertEqual(report["issues"]["preview"]["coordinator"], {"currency": "accepted"})
        self.assertEqual(report["issues"]["preview"]["personal"], "pending")
        self.assertEqual(report["branches"]["reports"]["status"], "held")
        self.assertEqual(report["issues"]["export"]["status"], "complete")
        self.assertEqual(report["status"], "incomplete")

    def test_fresh_operation_observes_requirement_loss_revocation_and_changed_evidence(self):
        self.assertEqual(self.decision()["decision"], "allow")
        request = Path(self.project["delivery"]["sources"]["request"]["path"])
        for file, status in ((request, "sources"), (self.policy_file, "policy"),
                             (self.acceptance_file, "acceptance")):
            original = file.read_bytes()
            file.write_bytes(original + b" ")
            decision = self.decision()
            self.assertEqual(decision["decision"], "hold")
            expected = {"request": "stale"} if status == "sources" else "stale"
            self.assertEqual(decision["report"]["delivery"][status], expected)
            file.write_bytes(original)
            self.assertEqual(self.decision()["decision"], "allow")
        self.policy["status"] = "withdrawn"
        self.persist()
        self.assertEqual(self.decision()["report"]["delivery"]["policy"], "withdrawn")
        self.assertFalse(stop(self.event, self.settings)["continue"])
        self.policy["status"] = "active"
        self.persist()
        self.value["observed"]["issues"]["export"]["checks"]["older"]["observation"] = "Different sample"
        self.write_json(self.record, self.value)
        self.assertEqual(self.decision()["report"]["delivery"]["acceptance"], "stale")
        self.assertEqual(self.decision()["decision"], "hold")
        self.persist()
        self.assertEqual(self.decision()["decision"], "allow")

    def test_sources_are_rechecked_across_reconciliation_and_after_interruption(self):
        from graphvon.evidence_check import _reconcile_delivery
        request = Path(self.project["delivery"]["sources"]["request"]["path"])
        original = request.read_bytes()
        def change_during_assessment(*args):
            _reconcile_delivery(*args)
            request.write_bytes(original + b"changed")
        with patch("graphvon.evidence_check._reconcile_delivery", side_effect=change_during_assessment):
            self.assertEqual(self.decision()["error"], "invalid_input")
        request.unlink()
        self.assertEqual(self.decision()["decision"], "hold")
        self.assertFalse(stop(self.event, self.settings)["continue"])
        request.write_bytes(original)
        self.assertEqual(self.decision()["decision"], "allow")

    def select_turn(self):
        path = self.directory / "target.json"
        target = {"version": 1, "session_id": self.event["session_id"], "turn_id": "delivery"}
        self.write_json(path, target)
        self.settings[TARGET] = str(path)
        self.event["turn_id"] = target["turn_id"]
        return path, target

    def test_progress_skips_reconciliation_but_cannot_replace_the_required_decision(self):
        path, target = self.select_turn()
        outcome = self.value["observed"]["delivery"]["outcome"]
        outcome["result"] = "fail"
        self.persist()
        # Use the same message on selected and unrelated turns.
        progress = dict(self.event, turn_id="progress")
        with patch("graphvon.evidence_check.completion_decision") as decide:
            for event in (progress, dict(self.event, session_id="another"), dict(progress, stop_hook_active=True)):
                self.assertEqual(self.invoke("stop", event=event), (0, {}))
            decide.assert_not_called()
        self.assertEqual(self.invoke("require-completion")[1]["decision"], "hold")
        self.assertEqual(self.invoke("stop")[1]["decision"], "block")
        self.assertIs(self.invoke("stop", event=dict(self.event, stop_hook_active=True))[1]["continue"], False)
        self.write_json(path, dict(target, turn_id="progress"))
        self.assertEqual(self.invoke("stop"), (0, {}))
        self.assertEqual(self.invoke("stop", event=progress)[1]["decision"], "block")
        self.policy["continuation"].update(status="held", reason="private project record")
        self.persist()
        code, held = self.invoke("stop", event=progress)
        self.assertEqual(code, 0)
        self.assertIs(held["continue"], False)
        self.assertIn("require-completion", held["stopReason"])
        self.assertIn("report.delivery", held["stopReason"])
        self.assertIn("report.continuation", held["stopReason"])
        self.assertNotIn("private project record", str(held))
        outcome["result"] = "pass"
        self.persist()
        self.assertEqual(self.invoke("require-completion")[1]["decision"], "allow")
        self.assertEqual(self.invoke("stop", event=progress), (0, {}))

    def test_invalid_or_partial_target_cannot_silently_skip_a_stop(self):
        path, target = self.select_turn()
        other = dict(self.event, session_id="another")
        self.assertIs(stop(other, {TARGET: str(path)})["continue"], False)
        for key in (INPUT, INVENTORY, INVENTORY_SHA256):
            settings = self.settings.copy()
            settings.pop(key)
            self.assertIs(stop(other, settings)["continue"], False)
        for value in ("", path.name, str(path.with_name("missing"))):
            self.assertIs(stop(other, {**self.settings, TARGET: value})["continue"], False)
        for invalid in ("{", "[]", '{"version":1,"version":1,"session_id":"s","turn_id":"t"}'):
            path.write_text(invalid, encoding="utf-8")
            self.assertIs(self.invoke("stop", event=other)[1]["continue"], False)
        for value in (dict(target, version=True), dict(target, version=1.0), dict(target, version=2),
                      dict(target, extra=False), dict(target, session_id=0), dict(target, turn_id=" "),
                      dict(target, session_id=" trailing "), dict(target, turn_id=[]), dict(target, turn_id="\u3164"),
                      {"version": 1, "session_id": "another"}):
            with self.subTest(target=value):
                self.write_json(path, value)
                self.assertIs(self.invoke("stop", event=other)[1]["continue"], False)
        self.assertEqual(self.invoke("require-completion")[1]["decision"], "allow")
        self.write_json(path, target)
        for event in (dict(other, turn_id=None), dict(other, turn_id=""), dict(other, turn_id=False),
                      {key: value for key, value in other.items() if key != "turn_id"}):
            self.assertIs(self.invoke("stop", event=event)[1]["continue"], False)
        self.assertEqual(self.invoke("stop", event=other), (0, {}))

    def test_target_must_stay_private_and_stable_across_the_check(self):
        path, target = self.select_turn()
        link = path.with_suffix(".link")
        link.symlink_to(path)
        self.assertIs(stop(self.event, {**self.settings, TARGET: str(link)})["continue"], False)
        if os.name == "posix":
            shared = self.directory / "shared"
            shared.mkdir()
            shared.chmod(0o755)
            exposed = shared / "target"
            self.write_json(exposed, target)
            exposed.chmod(0o644)
            self.assertIs(stop(self.event, {**self.settings, TARGET: str(exposed)})["continue"], False)
            exposed.chmod(0o600)
            self.assertEqual(stop(self.event, {**self.settings, TARGET: str(exposed)}), {})

        def reselect(*args, **kwargs):
            self.write_json(path, dict(target, turn_id="later"))
            return {"decision": "allow"}

        with patch("graphvon.evidence_check.completion_decision", side_effect=reselect):
            self.assertIs(stop(self.event, self.settings)["continue"], False)
        self.assertEqual(stop(self.event, self.settings), {})

    def test_stop_continues_once_without_retracting_the_emitted_message_then_holds(self):
        self.value["observed"]["delivery"]["residuals"]["receipt"]["result"] = "pending"
        self.persist()
        original = deepcopy(self.event)
        code, first = self.invoke("stop")
        self.assertEqual(code, 0)
        self.assertEqual(first["decision"], "block")
        self.assertIn("already delivered", first["reason"])
        self.assertEqual(self.event, original)
        second = stop({**self.event, "stop_hook_active": True}, self.settings)
        self.assertFalse(second["continue"])
        self.assertNotIn("decision", second)
        self.assertIn("unaccepted", second["systemMessage"])
        self.value["observed"]["delivery"]["residuals"]["receipt"]["result"] = "resolved"
        self.persist()
        self.assertEqual(stop({**self.event, "stop_hook_active": True}, self.settings), {})

    def test_missing_setup_authority_or_native_event_holds_without_continuation(self):
        self.assertEqual(stop(self.event, {}), {})
        for key in (INPUT, INVENTORY, INVENTORY_SHA256):
            selected = {k: v for k, v in self.settings.items() if k != key}
            self.assertFalse(stop(self.event, selected)["continue"])
        for event in ([], {}, {**self.event, "hook_event_name": "PreToolUse"},
                      {**self.event, "stop_hook_active": "false"}, {**self.event, "cwd": "relative"}):
            self.assertFalse(stop(event, self.settings)["continue"])
        self.policy["continuation"]["status"] = "held"
        self.value["observed"]["delivery"]["residuals"]["receipt"]["result"] = "pending"
        self.persist()
        self.assertFalse(stop(self.event, self.settings)["continue"])
        self.assertFalse(stop({**self.event, "cwd": str(self.directory.parent)}, self.settings)["continue"])
        with patch("sys.stdin", StringIO('{"hook_event_name":"Stop","hook_event_name":"Stop"}')), \
                redirect_stdout(StringIO()) as output:
            self.assertEqual(main(["stop"]), 0)
        self.assertFalse(json.loads(output.getvalue())["continue"])

    def test_required_operation_cannot_use_a_legacy_pass_or_missing_inventory(self):
        legacy = deepcopy(self.value)
        legacy["version"] = 1
        del legacy["expected"]["delivery"]
        del legacy["observed"]["delivery"]
        self.write_json(self.record, legacy)
        self.settings[INVENTORY_SHA256] = self.write_json(self.inventory, legacy["expected"])
        self.assertEqual(completion(legacy)["status"], "complete")
        self.assertEqual(self.invoke("require-completion")[0], 2)
        self.assertEqual(self.decision()["decision"], "hold")
        self.settings.clear()
        code, refusal = self.invoke("require-completion", extra=("--input", str(self.record)))
        self.assertEqual((code, refusal["decision"]), (2, "hold"))
        self.assertEqual(self.invoke("completion", extra=("--input", str(self.record)))[0], 0)

    def test_cli_reads_real_stdin_and_refuses_before_a_dependent_action(self):
        # Supply this checkout to an isolated interpreter without installing or
        # changing its runtime configuration. Exercise the actual module entry.
        launcher = [sys.executable, "-I", "-B", "-c",
                    "import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); "
                    "runpy.run_module('graphvon.evidence_check',run_name='__main__')",
                    str(GUIDE.parents[2] / "src")]
        env = {**os.environ, **self.settings, "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": str(self.directory)}
        env.pop(TARGET, None)
        self.value["observed"]["delivery"]["outcome"]["result"] = "fail"
        self.persist()
        env.update(self.settings)
        result = subprocess.run([*launcher, "stop"], input=json.dumps(self.event), text=True,
                                capture_output=True, cwd=self.directory, env=env, timeout=20)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(json.loads(result.stdout)["decision"], "block")
        result = subprocess.run([*launcher, "require-completion"], text=True, capture_output=True,
                                cwd=self.directory, env=env, timeout=20)
        self.assertEqual((result.returncode, result.stderr), (1, ""))
        self.assertEqual(json.loads(result.stdout)["decision"], "hold")
        with patch("builtins.print") as external_action:
            if self.decision()["decision"] == "allow":
                external_action("Delivery")
            external_action.assert_not_called()
