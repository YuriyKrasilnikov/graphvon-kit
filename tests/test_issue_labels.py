"""Offline Issue Form, private record and native publication tests."""

from copy import deepcopy
import json
from pathlib import Path
from subprocess import CompletedProcess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlunsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
try:
    from graphvon import issue_check, issue_publish, issue_records
    from graphvon.contracts import Refusal
    from graphvon.issue_contracts import (
        load_form, parse_project, parse_proposal, project_subject, proposal_subject, render, text_digest,
    )
finally:
    del sys.path[0]


FORM = """name: Incident
description: Record the symptoms
body:
  - type: textarea
    id: details
    attributes:
      label: Symptoms
    validations:
      required: true
"""
TAGS = ["bug", "needs review"]
CONTENT = {"title": "Retry lost", "body": "### Symptoms\n\nNo retry\n"}
REPO = "example/project"
PARENT = {"number": 8, "id": 81, "node_id": "P"}
ISSUE = {"number": 9, "id": 91, "node_id": "I"}


class IssueLabelTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.basis = root / "basis.json"
        self.path = root / "proposal.json"
        self.sources = {"guide": "## Reports\n", "form": FORM}
        self.reader = Mock(spec=issue_check.SourceReader)
        self.reader.read.side_effect = lambda source: self.sources[source.key]
        self.enterContext(patch.object(issue_check, "SourceReader", return_value=self.reader))
        self.enterContext(patch("subprocess.run", side_effect=self.native))
        self.posts = []
        self.actual = dict(CONTENT, labels=[{"name": name} for name in TAGS])
        self.parent = PARENT
        self.lost = False

    def native(self, command, **options):
        self.assertEqual(command[:3], ["gh", "api", "--method"])
        endpoint = "repos/" + REPO + "/issues"
        url = urlunsplit(("https", "api.github.com", "/repos/" + REPO, "", ""))
        if command[3] == "POST":
            self.assertEqual(command[-1], endpoint)
            self.posts.append(json.loads(options["input"]))
            if self.lost:
                raise OSError("Response lost")
            response = dict(ISSUE, repository_url=url, labels=[{"name": name} for name in TAGS])
            return CompletedProcess(command, 0, "HTTP/2 201 Created\r\n\r\n" + json.dumps(response))
        self.assertEqual(command[3], "GET")
        value = {endpoint + "/8": PARENT, endpoint + "/9": ISSUE | self.actual,
                 endpoint + "/9/parent": self.parent}[command[-1]]
        return CompletedProcess(command, 0, json.dumps(dict(value, repository_url=url)))

    def prepare(self, header="labels: [bug, needs review]\n", *, parent=False):
        self.sources["form"] = header + FORM
        data = dict(version=1, root=str(self.path.parent), repository=dict(name=REPO, id="R"),
                    canonical_entry=dict(source="guide", fragment="reports"), allowed_templates=["form"],
                    scope="incidents", sources=[
                        dict(key=k, kind="repository_file", location=k, sha256=text_digest(v), owner="test",
                             applicability="required", basis="Project source", status="current")
                        for k, v in self.sources.items()])
        data["assessment"] = dict(subject_sha256=project_subject(data), scope=data["scope"],
                                  provenance="Fixture", conclusion="supported", limits=[])
        self.project = parse_project(data)
        self.basis.write_text(json.dumps(data), encoding="utf-8")
        candidate = dict(template="form", title=CONTENT["title"], fields={"details": "No retry"}, relationships=[])
        if parent:
            candidate["native_parent"] = PARENT
        obligation = dict(id="symptoms", sources=["guide", "form"], fields=["details"],
                          coverage="covered", rationale="Describe the missing retry")
        trace = dict(source_keys=list(self.sources), scope=data["scope"], next_action="create_issue",
                     obligations=[obligation], remaining=[], unknowns=[], conditions=[])
        self.record = parse_proposal(dict(schema_version=1, artifact_id="incident", record_revision="first",
                                          candidate=candidate, trace=trace, assessment=None))
        preview = issue_check.check(self.project, self.record, "working")
        self.assertEqual(preview["structure"]["status"], "valid", preview["structure"])
        subject = preview["subject_sha256"]
        verdict = dict(result="supported", reasons=["Fixture"])
        self.record["assessment"] = dict(subject_sha256=subject, provenance="Fixture", scope=data["scope"],
                                           preservation=verdict, definition=verdict, publication=verdict,
                                           readiness=dict(verdict, action="create_issue"), limits=[])
        self.path.write_text(json.dumps(self.record), encoding="utf-8")
        self.request = dict(version=1, project_basis=str(self.basis), proposal=str(self.path),
                            expected_record_revision="first",
                            authorization=dict(source="Fixture", effect="create_issue", subject_sha256=subject))
        return preview

    def reconcile(self, previous, **extra):
        return issue_publish.reconcile(dict(version=1, proposal=str(self.path),
                                            expected_record_revision=previous["record_revision"], **extra))

    def test_render_preserves_form_and_field_labels_separately(self):
        for key, expected in (
                ("", []), ("labels: []\n", []),
                ('labels: " bug, needs review, bug "\n', TAGS),
                ('labels: [" bug ", needs review, bug]\n', TAGS),
                ('labels: ["one, two", Urgent, urgent]\n', ["one, two", "Urgent", "urgent"])):
            with self.subTest(header=key):
                form = load_form(key + FORM)
                payload, findings = render(form, CONTENT["title"], {"details": "No retry"})
                self.assertEqual(findings, [])
                self.assertEqual(payload, CONTENT | ({"labels": expected} if expected else {}))
                self.assertEqual(render(form, CONTENT["title"], {})[1], ["missing_required_field"])

    def test_ambiguous_or_unsupported_forms_never_lose_fields_silently(self):
        for value in ("true", "null", "7", '""', '"one, ,two"', "[bug, false]", "[[]]",
                      '[""]', '{name: bug}', '["one\\ntwo"]'):
            with self.subTest(value=value), self.assertRaisesRegex(Refusal, "labels"):
                load_form("labels: " + value + "\n" + FORM)
        for header in ("labels: [bug]\nlabels: [other]\n", "assignees: [unknown]\n"):
            with self.assertRaises(Refusal):
                load_form(header + FORM)
        with self.assertRaisesRegex(Refusal, "input"):
            load_form(FORM.replace("type: textarea", "type: input"))

    def test_check_distinguishes_bad_labels_from_an_unsupported_input(self):
        self.prepare("")
        for form, expected in (("labels: [false]\n" + FORM, "invalid_labels"),
                               (FORM.replace("type: textarea", "type: input"), "unsupported_field_type:input")):
            with self.subTest(finding=expected):
                self.sources["form"] = form
                report = issue_check.check(self.project, self.record, "working")
                self.assertIn(expected, report["structure"]["findings"])
                self.assertIsNone(report["public_payload"])

    def test_review_trace_and_permission_bind_the_requested_labels(self):
        preview = self.prepare()
        self.assertEqual(preview["declared_trace"], self.record["trace"])
        self.assertEqual(preview["public_payload"], dict(CONTENT, labels=TAGS))
        observed = {k: text_digest(v) for k, v in self.sources.items()}
        stripped = proposal_subject(self.project, self.record, CONTENT, observed)
        self.assertNotEqual(stripped, preview["subject_sha256"])
        broken = deepcopy(self.record)
        broken["trace"]["obligations"][0]["fields"] = ["labels"]
        checked = issue_check.check(self.project, broken, "installed")
        self.assertIn("trace_reference_mismatch", checked["source_coverage"]["findings"])
        prior = self.request["authorization"]
        self.sources["form"] = "labels: [bug]\n" + FORM
        changed = issue_check.check(self.project, self.record, "installed")
        self.assertEqual(changed["semantic_assessment"]["applicability"], "stale_or_unresolved")
        self.prepare("labels: [bug]\n")
        with self.assertRaises(Refusal):
            issue_publish.create(dict(self.request, authorization=prior))
        self.assertEqual(self.posts, [])

    def test_a_changed_form_after_preparation_cannot_send(self):
        self.prepare()

        def read(source):
            record = json.loads(self.path.read_bytes())
            if source.key == "form" and record.get("operation", {}).get("state") == "prepared":
                return "labels: [bug]\n" + FORM
            return self.sources[source.key]

        self.reader.read.side_effect = read
        with self.assertRaises(Refusal):
            issue_publish.create(self.request)
        saved = json.loads(self.path.read_bytes())
        self.assertEqual(saved["operation"]["state"], "prepared")
        self.assertEqual(saved["operation"]["payload"], dict(CONTENT, labels=TAGS))
        self.assertEqual(self.posts, [])

    def test_unrequested_labels_do_not_change_creation_or_require_a_label_response(self):
        self.actual.pop("labels")
        for header in ("", "labels: []\n"):
            with self.subTest(header=header):
                self.prepare(header)
                result = issue_publish.create(self.request)
                self.assertEqual(result["status"], "confirmed")
                self.assertEqual(self.posts.pop(), CONTENT)
                self.assertEqual(self.posts, [])

    def test_readback_requires_each_requested_label_and_the_same_parent(self):
        self.prepare("labels: bug, needs review, bug\n", parent=True)
        self.actual["labels"] = [{"name": "bug"}]
        first = issue_publish.create(self.request)
        self.assertEqual(first["status"], "observed")
        self.assertEqual(first["observation"]["candidate"], ISSUE)
        self.assertIn("object_labels", first["observation"]["discrepancies"])
        saved = issue_records.load_record(self.path, first["record_revision"])
        self.assertEqual(saved["operation"]["payload"], dict(CONTENT, labels=TAGS, parent_issue_id=PARENT["id"]))
        self.assertEqual(self.posts, [saved["operation"]["payload"]])
        with self.assertRaises(Refusal):
            issue_publish.create(dict(self.request, expected_record_revision=first["record_revision"],
                                      owner_settled=True))
        self.actual["labels"] = [{"name": name, "id": i} for i, name in enumerate(["extra", *reversed(TAGS)], 1)]
        self.parent = dict(PARENT, id=301)
        mismatch = self.reconcile(first)
        self.assertIn("parent_identity", mismatch["observation"]["discrepancies"])
        self.parent = PARENT
        done = self.reconcile(mismatch)
        self.assertEqual(done["status"], "confirmed")
        self.assertEqual(done["operation_id"], first["operation_id"])
        operation = issue_records.load_record(self.path, done["record_revision"])["operation"]
        observed = operation["observations"][-1]["object"]
        self.assertCountEqual(observed["labels"], ["extra", *TAGS])
        observed["labels"].remove(TAGS[1])
        with self.assertRaises(Refusal):
            issue_records.validate_operation(operation)
        self.assertEqual(len(self.posts), 1)

    def test_reconciliation_cannot_replace_the_issue_returned_by_creation(self):
        self.prepare()
        self.actual["labels"] = ["bug"]
        first = issue_publish.create(self.request)
        self.assertEqual(first["status"], "observed")
        self.assertEqual(first["observation"]["candidate"], ISSUE)
        saved = self.path.read_bytes()
        self.actual["labels"] = TAGS
        for key, value in (("number", 10), ("id", 92), ("node_id", "other")):
            other = dict(ISSUE, **{key: value})
            with self.subTest(field=key), patch.object(issue_publish.Native, "get") as read:
                with self.assertRaises(Refusal):
                    self.reconcile(first, candidate=other, resolution_evidence="Same title and body")
                read.assert_not_called()
                self.assertEqual(self.path.read_bytes(), saved)
        confirmed = self.reconcile(first, candidate=ISSUE, resolution_evidence="Same original Issue")
        self.assertEqual(confirmed["status"], "confirmed")
        self.assertEqual(confirmed["operation_id"], first["operation_id"])
        self.assertEqual(self.posts, [dict(CONTENT, labels=TAGS)])

    def test_contradictory_attribution_in_an_earlier_observation_blocks_readback(self):
        self.prepare()
        confirmed = issue_publish.create(self.request)
        record = issue_records.load_record(self.path, confirmed["record_revision"])
        first, last = record["operation"]["observations"]
        self.assertTrue(last["complete"])
        self.assertEqual(first["discrepancies"], ["readback_pending"])
        first["candidate"]["node_id"] = "other"
        self.assertEqual(last["candidate"], ISSUE)
        self.path.write_text(json.dumps(record), encoding="utf-8")
        before = self.path.read_bytes()
        with patch.object(issue_publish.Native, "get") as read:
            with self.assertRaises(Refusal):
                self.reconcile(confirmed)
            read.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(len(self.posts), 1)

    def test_missing_response_needs_an_attributed_issue_and_fresh_label_evidence(self):
        self.prepare()
        self.lost = True
        pending = issue_publish.create(self.request)
        self.assertEqual(pending["status"], "sending")
        with self.assertRaises(Refusal):
            issue_publish.create(dict(self.request, expected_record_revision=pending["record_revision"],
                                      owner_settled=True))
        unknown = self.reconcile(pending)
        self.assertEqual(unknown["persistence"], "unchanged")
        self.assertEqual(unknown["status"], "sending")
        self.actual.pop("labels")
        previous = self.reconcile(unknown, candidate=ISSUE, resolution_evidence="Independent native identity")
        self.assertIn("object_labels_unavailable", previous["observation"]["discrepancies"])
        for labels in (None, "bug", [{"name": "bug"}, {}], []):
            self.actual["labels"] = labels
            previous = self.reconcile(previous)
            self.assertEqual(previous["status"], "observed")
            self.assertFalse(previous["observation"]["complete"])
        self.actual["labels"] = list(reversed(TAGS))
        confirmed = self.reconcile(previous)
        self.assertEqual(confirmed["status"], "confirmed")
        self.actual["labels"] = ["bug"]
        self.assertEqual(self.reconcile(confirmed)["status"], "observed")
        self.assertEqual(self.posts, [dict(CONTENT, labels=TAGS)])

    def test_earlier_unlabeled_confirmation_remains_readable_without_reposting(self):
        self.prepare("")
        self.actual.pop("labels")
        complete = dict(candidate=ISSUE, resolution_evidence="Existing issue",
                        object=dict(CONTENT, identity=ISSUE), parent={"required": False},
                        discrepancies=[], complete=True)
        auth = self.request["authorization"]
        operation = dict(id="earlier", state="confirmed", repository=REPO, authorization=auth,
                         subject_sha256=auth["subject_sha256"], payload=CONTENT, parent=None,
                         prior_rejections=[], observations=[complete])
        self.record["operation"] = operation
        self.path.write_text(json.dumps(self.record), encoding="utf-8")
        result = self.reconcile(self.record)
        self.assertEqual(result["status"], "confirmed")
        saved = issue_records.load_record(self.path, result["record_revision"])["operation"]
        self.assertEqual(saved["payload"], CONTENT)
        self.assertEqual(saved["observations"][0], complete)
        self.assertEqual(self.posts, [])

    def test_record_refuses_noncanonical_label_requests(self):
        self.prepare()
        done = issue_publish.create(self.request)
        operation = issue_records.load_record(self.path, done["record_revision"])["operation"]
        for invalid in ([], ["bug", "bug"], "bug", [None]):
            with self.subTest(labels=invalid), self.assertRaises(Refusal):
                payload = dict(operation["payload"], labels=invalid)
                issue_records.validate_operation(dict(operation, state="prepared", payload=payload, observations=[]))


if __name__ == "__main__":
    unittest.main()
