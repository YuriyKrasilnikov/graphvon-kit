"""Exercise direct handoff with isolated recipients and a shared claim store."""

from contextlib import redirect_stdout
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from graphvon.claims import Claim, ClaimStore
from graphvon.contracts import Refusal
from graphvon.delivery import basis
from graphvon.dispatch import (Appointment, PracticeRequirement, PracticeReview, PracticeUse,
                               Receipt, Recovery, advance, binding, observe, practice_basis, practice_subject)
from graphvon.evidence_check import completion, main
from graphvon.learning import practice_decision
from graphvon.method import Assessment, Evidence, Facts, parse_method, resolve
from test_delivery import current, point, record


SERVICE_RULES = """
version = 1
[sources.policy]
revision = "r1"
owner = "Project lead"

[requirements.improve]
source = "policy"
condition = "Review the current service practice and its observed cost."
scopes = ["*"]
operations = ["reconsider"]
applies = "required"
reason = "Avoid unneeded work."
acceptor = "Service lead"
revisit = "Inputs change."

[requirements.action]
source = "policy"
condition = "Check the service operation."
scopes = ["*"]
operations = ["deliver"]
applies = "required"
reason = "Preserve independent verification."
acceptor = "Service lead"
revisit = "Action changes."
"""


def rule_for(project, action, *, linked=True):
    rules = SERVICE_RULES + ('requires = ["improve"]\n' if linked else '')
    return PracticeRequirement(project, action, project, project, "deliver", "improve",
                               "reviewed workloads R1", parse_method(rules))


def reviewed(rule, *, linked=True, assessor="assessor", decision="pass", mechanism="observed-cost"):
    """Prepare a synthetic owner-approved example outside the read-only callbacks."""
    rules = SERVICE_RULES + ('requires = ["improve"]\n' if linked else '')
    subject = practice_subject(rule)
    methods = {"improve": mechanism, "action": "recipient-check"}
    for name, check in methods.items():
        rules += f"""
[practices.check-{name}]
requirement = "{name}"
source = "policy"
decision = "selected"
view = "Project register"
consumer = "Operator"
owner = "Service lead"
mechanism = "{check}"
version = "1"
mode = "manual"
check = "Compare the observation against the current decision."
"""
    method = parse_method(rules)
    facts = Facts({"policy": "r1"}, {k: "1" for k in methods.values()},
                  {name: subject for name in methods}, {})
    assessments = {}
    for name in methods:
        row = resolve(method, rule.scope, facts, expected=rule.expected,
                      assessments=assessments).results[name]
        if row.basis is None:
            continue
        item = Evidence(row.basis, "pass", "operator", "Observed the selected route.", "One case")
        facts = replace(facts, evidence={**facts.evidence, name: item})
        outcome = decision if name == "improve" else "pass"
        assessments[name] = Assessment(subject, item, outcome, assessor, "Reviewed the observed result.")
    return PracticeReview(subject, method, facts, assessments)


class Client:
    """The fixture owns approvals, effects, event history and stop decisions."""

    def __init__(self):
        self.request, self.plan = current()
        self.request["goals"].clear()
        self.plan["actions"].clear()
        self.plan["workers"] = [dict(id="worker", skills=["edit"], free=0),
                                dict(id="reader", skills=["check"], free=0)]
        self.rules = {}
        self.reviews = {}
        self.sender_records = {}
        self.effect_records = {}
        self.add("export", "reports")
        self.mode = "running"
        self.blocked = {}
        self.previous = {}
        self.actors = {}
        self.facts = {}
        self.delivered = {}
        self.sent = []

    def add(self, key, project, after=()):
        for name in (key, "check-" + key):
            rule = rule_for(project, name)
            self.rules[project, name] = rule
            mechanism = "cost" if project == "reports" else "conversion"
            self.reviews[project, name] = reviewed(rule, mechanism=mechanism)
        self.request["goals"].append(dict(
            id=key, project=project, subject="selection", recipient=project + "-reader",
            owner=project + "-owner", required=[key], accept="check-" + key, deadline=None))
        self.plan["actions"].extend([
            point(key, skill="edit", writes=[project + "/" + key], after=list(after)),
            point("check-" + key, skill="check", after=[key], review=[key])])

    def order(self):
        return self.request

    def state(self):
        return self.plan

    def appointment(self, project, action):
        goal = next(g for g in self.request["goals"] if action in (g["id"], g["accept"]))
        row = next(a for a in self.plan["actions"] if a["id"] == action)
        worker = self.actors.get(action, "worker" if row["skill"] == "edit" else "reader")
        session = "session-" + worker
        retry = self.previous.get(action)
        claim = Claim(action + ("-2" if retry else "-1"), project, action, worker,
                      tuple(row["writes"]), goal["recipient"], retry_of=retry,
                      **binding(self.request, self.plan, action, session))
        app = Appointment(claim, session, self.mode, "direct", "approval", "observed checks",
                          True, False)
        return replace(app, **self.blocked.get(action, {}))

    def practice_requirement(self, project, action):
        return self.rules.get((project, action))

    def practice(self, project, action, subject):
        return self.reviews.get((project, action))

    def practice_use(self, claim):
        send = self.sender_records.get(claim.attempt)
        effect = self.effect_records.get(claim.attempt)
        if send is None or effect is None:
            return None
        return PracticeUse(*send, *effect)

    def recipient(self, claim):
        if claim.attempt in self.facts:
            return self.facts[claim.attempt]
        return Receipt(claim, "session-" + claim.worker, "inspected", "absent", self.plan["at"],
                       None, None, False, True, True, False)

    def event(self, claim, kind, **extra):
        self.plan["at"] += 1
        record(self.request, self.plan, claim.action, self.plan["at"], kind,
               claim.attempt, claim.worker, **extra)

    def send(self, app):
        claim = app.claim
        self.sent.append(claim.action)
        source = "submission-" + claim.attempt
        if app.practice_decision is not None:
            self.sender_records[claim.attempt] = (claim, app.session, source, app.practice_decision)
        self.event(claim, "start", source=source)
        accepted = None
        if claim.worker != "reader":
            self.delivered[claim.recipient, claim.action] = "EUR"
        else:
            goal = next(g for g in self.request["goals"] if g["accept"] == claim.action)
            accepted = all(self.delivered.get((claim.recipient, key)) == "EUR"
                           for key in goal["required"])
        when = self.plan["at"]
        self.event(claim, "done")
        self.event(claim, "release", outcome="done")
        self.facts[claim.attempt] = Receipt(
            claim, app.session, "inspection-" + claim.attempt, "present", self.plan["at"],
            when, "submission-" + claim.attempt, True, True, True, True, accepted)
        if app.practice_decision is not None:
            fact = self.facts[claim.attempt]
            self.effect_records[claim.attempt] = (fact.submission, fact.effect_at, app.practice_decision,
                                                  fact.evidence, fact.evidence)


class DispatchTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "claims.sqlite"
        self.store = ClaimStore.initialize(self.path)
        self.client = Client()

    def restart(self):
        self.client.mode = "recovered"
        return ClaimStore(self.path, self.store.source)

    def test_partial_practice_settings_name_the_action_without_opening_the_store(self):
        claim = self.client.appointment("reports", "export").claim
        request = self.path.parent / "request.json"
        request.write_text(json.dumps(dict(version=1, operation="claim", source=self.store.source,
                                           claim=claim.record())))
        args = ["reservations", "--store", str(self.path), "--input", str(request), "--write", "claim"]
        for settings in ({"GRAPHVON_PRACTICE_INVENTORY": str(self.path.parent / "private.json")},
                         {"GRAPHVON_PRACTICE_INVENTORY_SHA256": "a" * 64}):
            with (self.subTest(setting=next(iter(settings))), patch.dict(os.environ, settings, clear=True),
                  patch("graphvon.claims._transaction", side_effect=AssertionError("Unexpected store access")),
                  redirect_stdout(StringIO()) as out):
                self.assertEqual(main(args), 1)
                result = json.loads(out.getvalue())
                self.assertEqual((result["status"], result["action"]), ("held", "export"))
                self.assertTrue(result["owner"] and result["next"])
                self.assertIn("SHA-256", result["reason"])
                self.assertNotIn("receipt", result)
                self.assertNotIn(next(iter(settings.values())), out.getvalue())
        self.assertEqual(self.store.inspect(), [])

    def test_cli_rechecks_the_selected_rule_inside_the_claim_transaction(self):
        root = self.path.parent
        inventory, decision, request = (root / f"{key}.json" for key in ("rules", "decision", "claim"))
        claim = self.client.appointment("reports", "export").claim
        scope = dict(project=claim.project, action=claim.action, recipient=claim.recipient,
                     requirement="retained inputs", owner="lead", revision="first")
        review = dict(practice="two files", version="1", choice="reuse", basis=practice_basis(scope),
                      support="observed", observation="Both examples cover the selected formats.",
                      alternatives=[dict(practice="new checker", observation="Same coverage.")],
                      reason="Avoid running both checks.", next_check="Reopen both files.",
                      revisit="New format", owner=scope["owner"], requirement=scope["requirement"],
                      recipient=claim.recipient)
        rule = dict(scope, decision=str(decision), reviewer="reader", receipt=practice_decision(review)["receipt"])
        selected = dict(version=1, source=self.store.source, actions=[rule])
        request.write_text(json.dumps(dict(version=1, operation="claim", source=self.store.source,
                                           claim=claim.record())))
        command = ["reservations", "--input", str(request), "--store", str(self.path), "--write", "claim"]
        history = ClaimStore._history
        statements = []

        def change_after_history(store, db, file_id):
            current = history(store, db, file_id)
            db.set_trace_callback(statements.append)
            if case == "revoked":
                inventory.write_text(json.dumps(dict(selected, actions=[dict(rule, receipt=None)])))
            elif case == "changed":
                decision.write_text(json.dumps(dict(review, reason="A different choice.")))
            return current

        for case in ("revoked", "changed", "current"):
            inventory.write_text(json.dumps(selected))
            decision.write_text(json.dumps(review))
            settings = dict(GRAPHVON_PRACTICE_INVENTORY=str(inventory),
                            GRAPHVON_PRACTICE_INVENTORY_SHA256=sha256(inventory.read_bytes()).hexdigest())
            statements.clear()
            with (self.subTest(case=case), patch.dict(os.environ, settings),
                  patch.object(ClaimStore, "_history", change_after_history), redirect_stdout(StringIO()) as out):
                self.assertEqual(main(command), 0 if case == "current" else 1)
                result = json.loads(out.getvalue())
                self.assertEqual(result["status"], "claimed" if case == "current" else "held")
                self.assertEqual(sum(sql.startswith("INSERT INTO events") for sql in statements),
                                 int(case == "current"))
            self.assertEqual(len(self.restart().inspect()), int(case == "current"))

    def test_legacy_host_cannot_dispatch_on_controls_text_alone(self):
        c = self.client
        c.practice = None
        self.assertIsNone(observe(c, self.store)["ready"])
        result = advance(c, self.store, c.send)
        self.assertEqual(c.sent, [])
        self.assertEqual(self.store.inspect(), [])
        self.assertEqual(result["holds"]["export"]["owner"], "reports-owner")
        self.assertTrue(result["holds"]["export"]["retry"])

    def test_missing_use_reader_holds_new_work_but_preserves_a_present_effect(self):
        c = self.client
        original = c.practice_use
        c.practice_use = None
        self.assertIsNone(observe(c, self.store)["ready"])
        blocked = advance(c, self.store, c.send)
        self.assertEqual(blocked["goals"]["export"], "pending")
        self.assertTrue(blocked["holds"]["export"]["retry"])
        self.assertEqual(blocked["attempts"], [])
        self.assertEqual(self.store.inspect(), [])
        self.assertEqual(c.sent, [])
        self.assertEqual(c.delivered, {})
        reads = []

        def read(claim):
            reads.append((claim.attempt, claim.attempt in c.facts))
            return original(claim)

        def lose_reply(app):
            c.send(app)
            raise KeyboardInterrupt

        c.practice_use = read
        self.assertIsNotNone(observe(c, self.store)["ready"])
        with self.assertRaises(KeyboardInterrupt):
            advance(c, self.store, lose_reply)
        self.assertEqual(reads, [])
        self.assertEqual(c.sent, ["export"])
        c.practice_use = None
        recovered = advance(c, self.restart(), c.send)
        self.assertEqual(recovered["releases"]["export-1"]["outcome"], "present")
        self.assertEqual(recovered["goals"]["export"], "pending")
        self.assertEqual(recovered["attempts"], [])
        self.assertEqual(c.sent, ["export"])
        c.practice_use = read
        result = advance(c, self.restart(), c.send)
        self.assertEqual(result["goals"]["export"], "accepted")
        self.assertEqual(c.sent, ["export", "check-export"])
        self.assertTrue(reads)
        self.assertTrue(all(present for _, present in reads))

    def test_use_reader_lost_after_reservation_stops_before_submit(self):
        c = self.client
        original = c.recipient
        claim = c.appointment("reports", "export").claim

        def read(current):
            if current == claim and self.store.inspect():
                c.practice_use = None
            return original(current)

        c.recipient = read
        result = advance(c, self.store, c.send)
        self.assertIsNone(c.practice_use)
        self.assertEqual(result["active"], [claim.record()])
        self.assertEqual(result["attempts"], [])
        self.assertEqual(c.sent, [])
        self.assertEqual(c.delivered, {})

    def test_missing_service_remains_in_the_independent_order(self):
        c = self.client
        c.plan["actions"].clear()
        c.add("convert", "billing")
        result = advance(c, self.store, c.send)
        self.assertEqual(result["goals"], {"export": "pending", "convert": "accepted"})
        self.assertEqual(c.sent, ["convert", "check-convert"])
        self.assertIn("export", result["holds"])
        self.assertIn("missing_action", {s["code"] for s in result["analysis"]["signals"]})

    def test_review_cannot_select_an_easier_obligation_or_scope(self):
        c = self.client
        slot = ("reports", "export")
        rule = c.rules[slot]
        approved = c.reviews[slot]
        # A reviewed but unrelated action must not choose its own condition.
        unrelated = reviewed(replace(rule, requirement="action"))
        unlinked = rule_for(*slot, linked=False)
        shortcut = reviewed(unlinked, linked=False)
        self.assertIn("deliver", resolve(shortcut.method, rule.scope, shortcut.facts,
                                        expected=unlinked.expected, assessments=shortcut.assessments).available)
        waiver = dict(rule.expected.requirements)
        waiver["improve"] = replace(waiver["improve"], applies="excluded")
        cases = {
            "missing owner source": (None, approved),
            "other action": (replace(rule, action="check-export"), approved),
            "different service": (replace(rule, service="billing"), approved),
            "other condition": (rule, unrelated),
            "relabeled observation": (rule, replace(unrelated, subject=approved.subject)),
            "one omission": (rule, shortcut),
            "both omissions": (unlinked, shortcut),
            "excluded review": (replace(rule, expected=replace(rule.expected, requirements=waiver)), approved),
            "changed applicability": (replace(rule, applicability="new workload"), approved),
            "missing": (rule, None),
            "empty evidence": (rule, replace(approved, facts=replace(approved.facts, evidence={}))),
            "no judgment": (rule, replace(approved, assessments={})),
            "own exception": (rule, reviewed(rule, assessor="worker")),
            "withdrawn": (rule, reviewed(rule, decision="fail")),
            "insufficient": (rule, reviewed(rule, decision="insufficient")),
        }
        for name, (mapping, review) in cases.items():
            with self.subTest(name=name):
                c.rules[slot], c.reviews[slot] = mapping, review
                self.assertEqual(advance(c, self.store, c.send)["attempts"], [])
                self.assertEqual(c.sent, [])
                self.assertEqual(self.store.inspect(), [])
        c.rules[slot], c.reviews[slot] = rule, approved
        c.blocked["export"] = {"practice_decision": "operator supplied"}
        self.assertEqual(advance(c, self.store, c.send)["attempts"], [])
        self.assertEqual(self.store.inspect(), [])
        c.blocked.clear()
        self.assertEqual(advance(c, self.store, c.send)["goals"]["export"], "accepted")

    def test_review_revoked_after_reservation_keeps_the_neighbor_and_allows_a_fenced_retry(self):
        c = self.client
        c.add("convert", "billing")
        c.plan["workers"].append(dict(id="other", skills=["convert-only"], free=0))
        next(row for row in c.plan["actions"] if row["id"] == "convert")["skill"] = "convert-only"
        c.actors["convert"] = "other"
        slot = ("reports", "export")
        approved = c.reviews[slot]
        original = c.practice
        first = c.appointment(*slot).claim
        interruptions = []

        def current(project, action, subject):
            if (project, action) == slot and any(row["attempt"] == first.attempt and row["release"] is None
                                                 for row in self.store.inspect()):
                interruptions.append((subject, tuple(c.sent)))
                return None
            return original(project, action, subject)

        c.practice = current
        result = advance(c, self.store, c.send)
        self.assertIn((approved.subject, ()), interruptions)
        self.assertEqual(result["active"], [first.record()])
        self.assertEqual(c.delivered, {("billing-reader", "convert"): "EUR"})
        self.assertEqual(c.sent, ["convert", "check-convert"])
        self.assertEqual(result["goals"], {"export": "pending", "convert": "accepted"})
        self.assertEqual(result["holds"]["export"]["owner"], "reports-owner")
        self.assertTrue(result["holds"]["export"]["retry"])

        # A restored assessment alone does not release the first attempt.
        c.practice = original
        c.previous["export"] = first.attempt
        absent = replace(c.recipient(first), sender_stopped=True, release_permitted=True)
        c.facts[first.attempt] = replace(absent, outcome="unknown")
        pending = advance(c, self.restart(), c.send)
        self.assertEqual(pending["active"], [first.record()])
        self.assertNotIn(first.attempt, pending["releases"])
        self.assertEqual(pending["attempts"], [])
        c.facts[first.attempt] = absent
        resumed = advance(c, self.restart(), c.send)
        self.assertEqual(resumed["releases"][first.attempt]["outcome"], "absent")
        new = resumed["attempts"][0]["appointment"]
        self.assertEqual(new["claim"]["retry_of"], first.attempt)
        self.assertNotEqual(new["claim"]["attempt"], first.attempt)
        self.assertIs(c.reviews[slot], approved)
        self.assertEqual(resumed["goals"], {"export": "accepted", "convert": "accepted"})
        self.assertEqual(advance(c, self.restart(), c.send)["attempts"], [])
        self.assertEqual(c.sent, ["convert", "check-convert", "export", "check-export"])

    def test_changed_positive_decision_cannot_be_substituted_after_reservation(self):
        c = self.client
        original = c.practice
        changed = reviewed(c.rules["reports", "export"], mechanism="replacement")

        def current(project, action, subject):
            if action == "export" and self.store.inspect():
                return changed
            return original(project, action, subject)

        c.practice = current
        result = advance(c, self.store, c.send)
        self.assertEqual(result["attempts"], [])
        self.assertEqual(c.sent, [])
        self.assertEqual(result["goals"]["export"], "pending")
        self.assertEqual(len(result["active"]), 1)

    def test_new_review_cannot_rewrite_an_effect_after_lost_reply(self):
        c = self.client
        slot = ("reports", "export")
        prior = c.reviews[slot]

        def crash(app):
            c.send(app)
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            advance(c, self.store, crash)
        self.assertIsNone(self.store.inspect()[0]["release"])
        # A fresh host reads its persisted work, recipient and separate usage records.
        # It cannot rely on the earlier dispatcher's in-memory decision.
        old = c
        self.client = c = Client()
        c.plan = deepcopy(old.plan)
        c.request = deepcopy(old.request)
        c.facts = old.facts.copy()
        c.delivered = old.delivered.copy()
        c.sender_records = old.sender_records.copy()
        c.effect_records = old.effect_records.copy()
        c.reviews[slot] = reviewed(c.rules[slot], mechanism="later-positive")
        pending = advance(c, self.restart(), c.send)
        self.assertEqual(pending["releases"]["export-1"]["outcome"], "present")
        self.assertEqual(pending["goals"]["export"], "pending")
        self.assertEqual(c.sent, [])
        self.assertEqual(old.sent, ["export"])
        c.reviews[slot] = prior
        self.assertEqual(advance(c, self.restart(), c.send)["goals"]["export"], "accepted")
        self.assertEqual(c.sent, ["check-export"])

    def test_acceptance_rechecks_both_historical_records_without_replaying(self):
        c = self.client
        first = advance(c, self.store, c.send)
        self.assertEqual(first["goals"]["export"], "accepted")
        claim = c.facts["export-1"].claim
        use = c.practice_use(claim)
        self.assertEqual(use.sent_decision, first["attempts"][0]["appointment"]["practice_decision"])
        self.assertEqual(use.source, c.plan["events"][0]["source"])
        self.assertEqual(use.submission, c.facts["export-1"].submission)
        self.assertEqual(use.release_evidence, first["releases"]["export-1"]["evidence"])
        original = c.practice_use
        for bad in (None, replace(use, sent_decision="another"),
                    replace(use, effect_decision="later"), replace(use, source="wrong"),
                    replace(use, submission="other"), replace(use, session="different"),
                    replace(use, claim=replace(claim, attempt="different")),
                    replace(use, effect_at=use.effect_at + 1), replace(use, evidence="different"),
                    replace(use, release_evidence="different")):
            with self.subTest(bad=bad):
                c.practice_use = lambda item, value=bad: value if item == claim else original(item)
                report = advance(c, self.restart(), c.send)
                self.assertEqual(report["goals"]["export"], "pending")
                self.assertEqual(report["attempts"], [])
        c.practice_use = original
        # A new read must identify its own evidence as well as the original release.
        c.facts[claim.attempt] = replace(c.facts[claim.attempt], evidence="fresh inspection")
        self.assertEqual(observe(c, self.restart())["goals"]["export"], "pending")
        recorded = c.effect_records[claim.attempt]
        c.effect_records[claim.attempt] = (*recorded[:3], "fresh inspection", recorded[4])
        verified = observe(c, self.restart())
        self.assertEqual(verified["goals"]["export"], "accepted")
        self.assertEqual(verified["receipts"][claim.attempt]["evidence"], "fresh inspection")
        self.assertEqual(verified["releases"][claim.attempt]["evidence"], use.release_evidence)
        self.assertEqual(c.sent, ["export", "check-export"])

    def test_legacy_effect_is_preserved_without_retroactive_acceptance(self):
        c = self.client
        app = c.appointment("reports", "export")
        self.store.claim(app.claim)
        c.send(app)
        self.assertIsNone(c.practice_use(app.claim))
        current = c.practice
        c.practice = None
        result = advance(c, self.restart(), c.send)
        self.assertEqual(result["releases"][app.claim.attempt]["outcome"], "present")
        self.assertEqual(result["goals"]["export"], "pending")
        c.practice = current
        renewed = advance(c, self.restart(), c.send)
        self.assertEqual(renewed["goals"]["export"], "pending")
        self.assertEqual(renewed["attempts"], [])
        self.assertEqual(c.sent, ["export"])

    def test_loss_after_acceptance_reopens_only_the_affected_service(self):
        c = self.client
        c.add("convert", "billing")
        slot = ("reports", "export")
        confirmed = advance(c, self.store, c.send)
        self.assertEqual(confirmed["goals"], {"export": "accepted", "convert": "accepted"})
        prior = c.reviews[slot]
        neighbor = c.reviews["billing", "convert"]
        effects = c.sent[:]
        for review in (None, reviewed(c.rules[slot], mechanism="changed")):
            c.reviews[slot] = review
            resumed = advance(c, self.restart(), c.send)
            self.assertEqual(resumed["goals"], {"export": "pending", "convert": "accepted"})
            self.assertEqual(resumed["attempts"], [])
            self.assertIs(c.reviews["billing", "convert"], neighbor)
        c.reviews[slot] = prior
        self.assertEqual(observe(c, self.restart())["goals"], confirmed["goals"])
        self.assertEqual(c.sent, effects)

    def test_read_only_then_direct_continuation_and_duplicate_turn(self):
        c = self.client
        c.add("publish", "reports", ["check-export"])
        initial = observe(c, self.store)
        self.assertEqual(initial["ready"]["claim"]["action"], "export")
        self.assertEqual(self.store.inspect(), [])
        ownership, competing = [], []

        def send(app):
            ownership.append(any(row["attempt"] == app.claim.attempt and row["release"] is None
                                 for row in self.store.inspect()))
            other = ClaimStore(self.path, self.store.source)
            competing.extend(advance(c, other, c.send)["attempts"])
            c.send(app)

        report = advance(c, self.store, send)
        self.assertEqual(c.sent, ["export", "check-export", "publish", "check-publish"])
        self.assertEqual(competing, [])
        self.assertEqual(ownership, [True] * 4)
        self.assertEqual(report["goals"], {"export": "accepted", "publish": "accepted"})
        first = report["receipts"]["export-1"]
        self.assertLess(first["effect_at"], first["observed_at"])
        self.assertEqual(first["session"], "session-worker")
        self.assertEqual(advance(c, self.restart(), c.send)["attempts"], [])
        self.assertEqual(len(c.sent), 4)

    def test_advisory_legacy_state_cannot_start_work(self):
        c = self.client
        c.request["version"] = c.plan["version"] = 1
        del c.plan["history"]
        with self.assertRaises(Refusal):
            advance(c, self.store, c.send)
        self.assertEqual(self.store.inspect(), [])

    def test_stopped_work_leaves_shared_worker_available(self):
        c = self.client
        c.add("convert", "billing")
        c.blocked["export"] = {"stopped": True}
        report = advance(c, self.store, c.send)
        self.assertEqual(c.sent, ["convert", "check-convert"])
        self.assertEqual(report["holds"]["export"]["owner"], "reports-owner")
        self.assertIn("stop", report["holds"]["export"]["retry"])
        del c.blocked["export"]
        self.assertEqual(advance(c, self.store, c.send)["goals"]["export"], "accepted")

    def test_unqualified_session_route_or_controls_never_claim(self):
        c = self.client
        for changes in [dict(mode="closed"), dict(mode="unloaded"), dict(route="queue"),
                        dict(controls=""), dict(permitted=1), dict(stopped=None),
                        dict(authority=""), dict(session="different")]:
            with self.subTest(changes=changes):
                c.blocked["export"] = changes
                self.assertIn("export", advance(c, self.store, c.send)["holds"])
                self.assertEqual(self.store.inspect(), [])
        self.assertEqual(c.sent, [])

    def test_after_commit_reread_before_first_operation(self):
        c = self.client
        original = c.appointment

        def withdraw(project, key):
            app = original(project, key)
            return replace(app, permitted=False) if self.store.inspect() else app

        c.appointment = withdraw
        report = advance(c, self.store, c.send)
        self.assertEqual(c.sent, [])
        self.assertEqual(report["attempts"], [])
        self.assertIsNone(self.store.inspect()[0]["release"])

    def test_export_revocation_after_reservation_keeps_the_other_service_runnable(self):
        c = self.client
        c.add("convert", "billing")
        c.plan["workers"].append(dict(id="other", skills=["convert-only"], free=0))
        convert = next(row for row in c.plan["actions"] if row["id"] == "convert")
        convert["skill"] = "convert-only"
        c.actors["convert"] = "other"
        original = c.appointment
        first = original("reports", "export").claim
        revoked = []

        def withdraw_export(project, key):
            app = original(project, key)
            if ((project, key) == ("reports", "export") and app.claim == first
                    and any(row["attempt"] == first.attempt and row["release"] is None
                            for row in self.store.inspect())):
                revoked.append((first.attempt, tuple(c.sent)))
                c.blocked["export"] = {"permitted": False}
                return replace(app, permitted=False)
            return app

        c.appointment = withdraw_export
        ready = observe(c, self.store)
        self.assertEqual(ready["ready"]["claim"]["attempt"], first.attempt)
        self.assertEqual(self.store.inspect(), [])
        result = advance(c, self.store, c.send)
        self.assertIn((first.attempt, ()), revoked)
        self.assertEqual(result["goals"], {"export": "pending", "convert": "accepted"})
        self.assertEqual(result["holds"]["export"]["owner"], "reports-owner")
        self.assertTrue(result["holds"]["export"]["retry"])
        self.assertEqual([row["attempt"] for row in result["active"]], [first.attempt])
        self.assertEqual(c.sent, ["convert", "check-convert"])
        self.assertEqual(c.delivered, {("billing-reader", "convert"): "EUR"})

        # A new permission cannot settle a previous attempt with unknown effect.
        c.previous["export"] = first.attempt
        absent = replace(c.recipient(first), sender_stopped=True, release_permitted=True)
        c.facts[first.attempt] = replace(absent, outcome="unknown")
        del c.blocked["export"]
        unknown = advance(c, self.restart(), c.send)
        self.assertEqual(unknown["attempts"], [])
        self.assertNotIn(first.attempt, unknown["releases"])
        self.assertEqual(unknown["active"], [first.record()])

        # Conversely, a receipt proving absence cannot restore permission.
        c.blocked["export"] = {"permitted": False}
        c.facts[first.attempt] = absent
        settled = advance(c, self.restart(), c.send)
        self.assertEqual(settled["releases"][first.attempt]["outcome"], "absent")
        self.assertEqual(settled["attempts"], [])
        self.assertEqual(c.sent, ["convert", "check-convert"])

        del c.blocked["export"]
        final = advance(c, self.restart(), c.send)
        retry = final["attempts"][0]["appointment"]["claim"]
        self.assertNotEqual(retry["attempt"], first.attempt)
        self.assertEqual(retry["retry_of"], first.attempt)
        self.assertEqual(final["goals"], {"export": "accepted", "convert": "accepted"})
        self.assertEqual(advance(c, self.restart(), c.send)["attempts"], [])
        self.assertEqual(c.sent, ["convert", "check-convert", "export", "check-export"])
        self.assertEqual(c.delivered, {("billing-reader", "convert"): "EUR",
                                       ("reports-reader", "export"): "EUR"})

    def test_interrupted_sender_absence_requires_fencing_then_new_appointment(self):
        c = self.client
        app = c.appointment("reports", "export")
        self.store.claim(app.claim)
        absent = replace(c.recipient(app.claim), sender_stopped=True, release_permitted=True)
        c.previous["export"] = app.claim.attempt
        for change in [dict(sender_stopped=False), dict(writer_stopped=False),
                       dict(no_delayed_delivery=False), dict(release_permitted=False),
                       dict(session="stale"), dict(outcome="unknown")]:
            with self.subTest(change=change):
                c.facts[app.claim.attempt] = replace(absent, **change)
                self.assertEqual(advance(c, self.restart(), c.send)["attempts"], [])
                self.assertIsNone(self.store.inspect()[0]["release"])
        c.facts[app.claim.attempt] = absent
        c.blocked["export"] = {"permitted": False}
        self.assertEqual(advance(c, self.restart(), c.send)["attempts"], [])
        self.assertEqual(self.store.inspect()[0]["release"]["outcome"], "absent")
        c.blocked.clear()
        c.facts[app.claim.attempt] = replace(absent, outcome="unknown")
        self.assertEqual(advance(c, self.restart(), c.send)["attempts"], [])
        c.facts[app.claim.attempt] = absent
        result = advance(c, self.restart(), c.send)
        self.assertEqual(result["goals"]["export"], "accepted")
        self.assertEqual(c.sent, ["export", "check-export"])

    def test_crash_after_effect_before_reply_reconciles_before_continuing(self):
        c = self.client

        def crash(app):
            c.send(app)
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            advance(c, self.store, crash)
        self.assertIsNone(self.store.inspect()[0]["release"])
        fact = c.facts.pop("export-1")
        self.assertEqual(advance(c, self.restart(), c.send)["attempts"], [])
        self.assertEqual(c.sent, ["export"])
        c.facts["export-1"] = fact
        self.assertEqual(observe(c, self.store)["goals"]["export"], "pending")
        self.assertIsNone(self.store.inspect()[0]["release"])
        report = advance(c, self.restart(), c.send)
        self.assertEqual(c.sent, ["export", "check-export"])
        self.assertEqual(report["goals"]["export"], "accepted")

    def test_missing_notification_never_replays_confirmed_effect(self):
        c = self.client

        def lose_events(app):
            c.send(app)
            c.plan["events"].clear()
            c.plan["history"]["through"] = 0
            raise TimeoutError

        result = advance(c, self.store, lose_events)
        self.assertEqual(result["attempts"][0]["reply"], "unknown")
        self.assertEqual(self.store.inspect()[0]["release"]["outcome"], "present")
        self.assertEqual(result["goals"]["export"], "pending")
        self.assertEqual(advance(c, self.restart(), c.send)["attempts"], [])
        self.assertEqual(c.sent, ["export"])

    def test_negative_review_blocks_dependents_even_with_all_done_events(self):
        c = self.client
        c.add("publish", "reports", ["check-export"])

        def incorrect(app):
            c.send(app)
            if app.claim.action == "export":
                c.delivered[app.claim.recipient, "export"] = "wrong currency"

        report = advance(c, self.store, incorrect)
        self.assertEqual(c.sent, ["export", "check-export"])
        self.assertIn("Independent", report["holds"]["check-export"]["reason"])
        self.assertEqual(report["goals"], {"export": "pending", "publish": "pending"})

    def test_wrong_destination_and_late_receipts_hold_original_operation(self):
        c = self.client
        advance(c, self.store, c.send)
        fact = c.facts["export-1"]
        for change in [dict(claim=replace(fact.claim, recipient="other")),
                       dict(claim=replace(fact.claim, worker="reader")),
                       dict(submission=None), dict(submission="other"),
                       dict(effect_at=100), dict(session="earlier")]:
            with self.subTest(change=change):
                c.facts["export-1"] = replace(fact, **change)
                self.assertEqual(observe(c, self.store)["goals"]["export"], "pending")

    def test_partial_integration_and_premature_publication(self):
        c = self.client
        c.add("publish", "reports", ["check-export"])
        omitted = c.plan["actions"].pop(0)
        self.assertIn("export", observe(c, self.store)["holds"])
        report = advance(c, self.store, c.send)
        self.assertEqual(c.sent, [])
        self.assertEqual(report["holds"]["export"]["owner"], "reports-owner")

        # Moving the preferred selection alone leaves a direct reader and a
        # dependent build on the incomplete artifact.
        readers = dict(preferred="old", direct="partial", build="partial")
        expected = dict(revision="integrated", issues={"reports": dict(
            criteria={"export": "EUR", "publish": "readers"}, personal="explicit",
            tracker="issue", target="closed")}, branches={"local": "tip", "remote": "tip"})
        issue = dict(revision="integrated", checks={}, technical="pass",
                     tracker=dict(basis="issue", result="closed", observation="merged"))
        branches = {key: dict(basis="tip", result="retained", observation="unique work")
                    for key in expected["branches"]}
        comparison = dict(version=1, expected=expected, observed=dict(
            issues={"reports": issue}, branches=branches))

        def compare_readers(version):
            issue["checks"]["publish"] = dict(
                basis="readers", result="pass" if set(readers.values()) == {version} else "fail",
                observation="Preferred version, direct reader and dependent build reread.")

        compare_readers("old")
        partial = completion(comparison)["issues"]["reports"]
        self.assertEqual(partial["tracker"], "premature_closure")
        self.assertEqual(partial["checks"], {"export": "missing", "publish": "fail"})
        issue["tracker"].update(result="open", observation="reopened")
        readers.update(direct="old", build="old")
        compare_readers("old")
        reopened = completion(comparison)["issues"]["reports"]
        self.assertEqual(reopened["tracker"], "open")
        self.assertEqual(reopened["checks"]["publish"], "pass")
        self.assertEqual(reopened["technical"], "unsupported")

        c.plan["actions"].insert(0, omitted)
        self.assertEqual(advance(c, self.store, c.send)["goals"]["publish"], "accepted")
        readers.update(preferred="repaired", direct="repaired", build="repaired")
        compare_readers("repaired")
        issue["checks"]["export"] = dict(
            basis="EUR", result="pass", observation=c.delivered["reports-reader", "export"])
        issue["tracker"].update(result="closed", observation="closed after repair")
        self.assertEqual(completion(comparison)["issues"]["reports"]["tracker"], "premature_closure")
        issue["personal"] = dict(basis="explicit", result="accepted", observation="requester agreed")
        self.assertEqual(completion(comparison)["status"], "incomplete")
        for row in branches.values():
            row.update(result="released", observation="verified integrated, unused and absent")
        self.assertEqual(completion(comparison)["status"], "complete")

    def test_after_claim_recipient_and_stop_read_again_before_send(self):
        c = self.client
        read = c.recipient

        def update(claim):
            if self.store.inspect():
                c.blocked["export"] = {"stopped": True}
            return read(claim)

        c.recipient = update
        self.assertEqual(advance(c, self.store, c.send)["attempts"], [])
        self.assertEqual(c.sent, [])
        self.assertIsNone(self.store.inspect()[0]["release"])

    def test_stale_absence_or_changed_target_cannot_start_work(self):
        c = self.client
        app = c.appointment("reports", "export")
        fact = c.recipient(app.claim)
        for change in [dict(observed_at=1), dict(submission="pending"),
                       dict(outcome="unknown"), dict(writer_stopped=False),
                       dict(no_delayed_delivery=False)]:
            with self.subTest(change=change):
                c.facts[app.claim.attempt] = replace(fact, **change)
                self.assertIsNone(observe(c, self.store)["ready"])
        c.facts.clear()
        for change in [dict(targets=("other",)), dict(worker="reader"),
                       dict(recipient="other"), dict(intent="other")]:
            with self.subTest(change=change):
                c.blocked["export"] = {"claim": replace(app.claim, **change)}
                self.assertEqual(advance(c, self.store, c.send)["attempts"], [])
        self.assertEqual(self.store.inspect(), [])

    def test_new_work_waits_for_its_own_pass_and_changes_stay_local(self):
        c = self.client

        def add_work(app):
            c.send(app)
            if app.claim.action == "export":
                c.add("convert", "billing")

        first = advance(c, self.store, add_work)
        self.assertEqual(first["goals"], {"export": "accepted", "convert": "pending"})
        self.assertEqual(c.sent, ["export", "check-export"])
        second = advance(c, self.store, c.send)
        self.assertEqual(second["goals"]["convert"], "accepted")
        c.request["goals"].reverse()
        self.assertEqual(observe(c, self.store)["goals"], second["goals"])
        c.request["goals"][0]["recipient"] = "other"
        changed = observe(c, self.store)
        self.assertEqual(changed["goals"], {"export": "accepted", "convert": "pending"})
        self.assertIsNone(changed["ready"])

    def test_missing_release_event_and_history_gap_prevent_false_acceptance(self):
        c = self.client
        advance(c, self.store, c.send)
        c.plan["events"].pop()
        c.plan["history"]["through"] -= 1
        self.assertEqual(observe(c, self.store)["goals"]["export"], "pending")
        c.plan["history"]["through"] += 1
        report = advance(c, self.store, c.send)
        self.assertEqual(report["goals"]["export"], "pending")
        self.assertEqual(report["attempts"], [])

    def test_missing_order_holds_even_with_a_valid_plan(self):
        c = self.client

        def unavailable():
            raise OSError

        c.order = unavailable
        with self.assertRaisesRegex(Refusal, "restore the order"):
            advance(c, self.store, c.send)
        self.assertEqual(self.store.inspect(), [])

    def test_new_observation_proves_absence_without_replacing_release_evidence(self):
        c = self.client
        claim = c.appointment("reports", "export").claim
        self.store.claim(claim)
        proof = replace(c.recipient(claim), sender_stopped=True, release_permitted=True)
        c.previous["export"] = claim.attempt
        c.facts[claim.attempt] = proof
        c.blocked["export"] = {"permitted": False}
        self.assertEqual(advance(c, self.store, c.send)["attempts"], [])
        c.blocked.clear()
        c.plan["at"] += 1
        current = replace(proof, observed_at=c.plan["at"], evidence="fresh inspection")
        for change in [dict(observed_at=10), dict(sender_stopped=False), dict(writer_stopped=False),
                       dict(no_delayed_delivery=False), dict(claim=replace(claim, recipient="other")),
                       dict(outcome="present", effect_at=10, submission="late")]:
            with self.subTest(change=change):
                c.facts[claim.attempt] = replace(current, **change)
                self.assertEqual(advance(c, self.restart(), c.send)["attempts"], [])
        c.facts[claim.attempt] = current
        report = observe(c, self.store)
        self.assertEqual(report["receipts"][claim.attempt]["evidence"], "fresh inspection")
        self.assertEqual(report["releases"][claim.attempt]["evidence"], proof.evidence)
        result = advance(c, self.store, c.send)
        self.assertEqual(result["goals"]["export"], "accepted")
        self.assertEqual(c.sent, ["export", "check-export"])
        self.assertEqual(self.store.inspect()[0]["release"]["evidence"], proof.evidence)

    def other_project(self):
        c = Client()
        c.request["goals"].clear()
        c.plan["actions"].clear()
        c.add("convert", "billing")
        return c

    def test_removed_assignment_reconciled_by_original_reader_only(self):
        old = self.client
        claim = old.appointment("reports", "export").claim
        self.store.claim(claim)
        absent = replace(old.recipient(claim), sender_stopped=True, release_permitted=True,
                         evidence="private receipt")
        c = self.other_project()
        calls, project_reads = [], []
        read = c.recipient

        def original_reader(request):
            calls.append(request)
            return old.recipient(request)

        def new_reader(request):
            project_reads.append(request.project)
            return read(request)

        c.recipient = new_reader
        wrong = Recovery(replace(claim, worker="other"), original_reader)
        self.assertEqual(advance(c, self.store, c.send, recovery=(wrong,))["attempts"], [])
        self.assertEqual(calls, [])
        recovery = (Recovery(claim, original_reader),)
        for change in [dict(no_delayed_delivery=False), dict(release_permitted=False),
                       dict(writer_stopped=False), dict(sender_stopped=False),
                       dict(session="other"), dict(observed_at=9)]:
            with self.subTest(change=change):
                old.facts[claim.attempt] = replace(absent, **change)
                result = advance(c, self.store, c.send, recovery=recovery)
                self.assertIsNone(self.store.inspect()[0]["release"])
                self.assertEqual(result["attempts"], [])
                self.assertNotIn(claim.attempt, repr(result))
        old.facts[claim.attempt] = absent
        self.assertEqual(advance(c, self.store, c.send)["attempts"], [])
        result = advance(c, self.store, c.send, recovery=recovery)
        self.assertEqual(c.sent, ["convert", "check-convert"])
        self.assertEqual(set(project_reads), {"billing"})
        self.assertEqual(set(calls), {claim})
        self.assertEqual(self.store.inspect()[0]["release"]["evidence"], absent.evidence)
        for private in (claim.project, claim.attempt, absent.evidence):
            self.assertNotIn(private, repr(result))

    def test_contradictory_effect_never_frees_the_worker(self):
        c = self.client

        def crash(app):
            c.send(app)
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            advance(c, self.store, crash)
        c.add("convert", "billing")
        fact = c.facts["export-1"]
        for change in [dict(submission="other-submission"), dict(effect_at=1),
                       dict(effect_at=13), dict(outcome="absent", effect_at=None)]:
            with self.subTest(change=change):
                c.facts["export-1"] = replace(fact, **change)
                self.assertEqual(advance(c, self.restart(), c.send)["attempts"], [])
                self.assertIsNone(self.store.inspect()[0]["release"])
                self.assertEqual(c.sent, ["export"])
        c.facts["export-1"] = fact
        report = advance(c, self.restart(), c.send)
        self.assertEqual(report["goals"], {"export": "accepted", "convert": "accepted"})

    def test_occupied_worker_is_excluded_before_choosing_free_alternative(self):
        old = self.client.appointment("reports", "export").claim
        self.store.claim(old)
        c = self.other_project()
        c.plan["workers"].append(dict(id="z", skills=["edit"], free=0))
        self.assertEqual(advance(c, self.store, c.send)["attempts"], [])
        c.actors["convert"] = "z"
        row = c.plan["actions"][0]
        original = row["writes"]
        row["writes"] = list(old.targets)
        self.assertEqual(advance(c, self.store, c.send)["attempts"], [])
        row["writes"] = original
        report = observe(c, self.store)
        self.assertEqual(report["ready"]["claim"]["worker"], "z")
        self.assertNotIn(old.project, repr(report))
        self.assertNotIn(old.attempt, repr(report))
        self.assertEqual(advance(c, self.store, c.send)["goals"]["convert"], "accepted")
        self.assertEqual(c.sent, ["convert", "check-convert"])
        self.assertIsNone(self.store.inspect()[0]["release"])

    def test_previous_native_attempt_cannot_be_submitted_again(self):
        c = self.client
        claim = c.appointment("reports", "export").claim
        c.event(claim, "start", source="original submission")
        c.event(claim, "release", outcome="stopped")
        self.assertEqual(advance(c, self.store, c.send)["attempts"], [])
        self.assertEqual(self.store.inspect(), [])

    def interrupted_export(self):
        c = self.client

        def crash(app):
            c.send(app)
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            advance(c, self.store, crash)
        c.add("convert", "billing")
        first, second = c.request["goals"]
        return dict(c.request, goals=[dict(first, subject="different report"), second])

    def test_release_rejects_a_different_native_subject_revision_or_basis(self):
        c = self.client
        other = self.interrupted_export()
        alternate = basis(other, c.plan)["export"]
        original = c.plan["events"]
        self.assertEqual(len(original), 3)
        self.assertNotEqual(alternate, original[0]["basis"])
        for changes in [dict(basis=alternate), dict(subject="different report"),
                        dict(revision="unrelated"),
                        dict(subject="different report", basis=alternate)]:
            with self.subTest(changes=changes):
                c.plan["events"] = [dict(row, **changes) for row in original]
                result = advance(c, self.restart(), c.send)
                self.assertEqual(result["attempts"], [])
                self.assertIsNone(self.store.inspect()[0]["release"])
                self.assertEqual(c.sent, ["export"])
        c.plan["events"] = original
        result = advance(c, self.restart(), c.send)
        self.assertEqual(result["goals"], {"export": "accepted", "convert": "accepted"})

    def test_authentic_prior_delivery_releases_without_accepting_the_new_order(self):
        c = self.client
        c.request = self.interrupted_export()
        result = advance(c, self.restart(), c.send)
        self.assertEqual(self.store.inspect()[0]["release"]["outcome"], "present")
        self.assertEqual(result["goals"], {"export": "pending", "convert": "accepted"})
        self.assertEqual(c.sent, ["export", "convert", "check-convert"])

    def test_missing_original_scope_cannot_release_the_worker(self):
        c = self.client
        claim = replace(c.appointment("reports", "export").claim, basis="unknown")
        self.store.claim(claim)
        c.facts[claim.attempt] = replace(c.recipient(claim), sender_stopped=True,
                                         release_permitted=True)
        c.add("convert", "billing")
        self.assertEqual(advance(c, self.restart(), c.send)["attempts"], [])
        self.assertIsNone(self.store.inspect()[0]["release"])
