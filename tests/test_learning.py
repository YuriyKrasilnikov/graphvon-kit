"""Private delivery feedback, independent controls and project decisions."""

from copy import deepcopy
import unittest

from graphvon.contracts import Refusal
from graphvon.delivery import coordinate
from graphvon.evidence_contracts import identity
from graphvon.learning import analyze, measure, opportunities, practice_decision
from test_delivery import current, event, fixture, point, record


class PracticeDecisionTests(unittest.TestCase):
    def setUp(self):
        self.value = {
            "practice": "Caption check on export", "version": "2",
            "owner": "Report maintainer", "recipient": "Analyst", "requirement": "Preserve legacy captions",
            "basis": identity("graphvon.practice.scope.v1", [
                "reports", "export", "Report maintainer", "Analyst", "Preserve legacy captions", "r1"]),
            "choice": "adapt", "observation": "The old export lost the subtitle.", "support": "observed",
            "alternatives": [{"practice": "Reader only", "observation": "Reopening kept the subtitle."}],
            "reason": "Reopening alone missed the export failure.",
            "next_check": "Export an older report and a current report.",
            "revisit": "When the legacy format is retired.",
        }

    def test_project_owns_the_choice_and_receipt_reveals_no_observation(self):
        for choice in ("keep", "reuse", "adapt", "create", "replace", "retire"):
            value = dict(self.value, choice=choice)
            before = deepcopy(value)
            with self.subTest(choice=choice):
                expected = {"choice": choice, "receipt": identity("graphvon.practice.decision.v1", before)}
                self.assertEqual(practice_decision(value), expected)
                self.assertEqual(value, before)
                self.assertEqual(practice_decision(dict(reversed(value.items()))), expected)

    def test_receipt_covers_the_alternatives_and_strength_of_the_original_observation(self):
        original = practice_decision(self.value)
        for key in self.value:
            updated = deepcopy(self.value)
            if key == "basis":
                updated[key] = identity("graphvon.practice.scope.v1", ["a different requirement"])
            elif key == "choice":
                updated[key] = "replace"
            elif key == "support":
                updated[key] = "reported"
            elif key == "alternatives":
                updated[key][0]["observation"] = "The reader failed on the same report."
            else:
                updated[key] += " (revised)"
            with self.subTest(key=key):
                self.assertNotEqual(practice_decision(updated)["receipt"], original["receipt"])
        unknown = practice_decision(dict(self.value, support="unknown"))
        self.assertNotEqual(unknown["receipt"], original["receipt"])
        self.assertEqual(set(unknown), {"choice", "receipt"})

    def test_no_inferred_default_extra_material_or_self_acceptance(self):
        for field in self.value:
            with self.subTest(field=field), self.assertRaises(Refusal):
                practice_decision({key: value for key, value in self.value.items() if key != field})
        option, = self.value["alternatives"]
        for change in (
            {"choice": "approved"}, {"choice": None}, {"version": 1}, {"support": "accepted"},
            {"owner": " "}, {"recipient": "Analyst "}, {"requirement": "x\ny"}, {"basis": "r1"},
            {"next_check": ""}, {"revisit": {}}, {"transcript": "private"}, {"accepted": True},
            {"alternatives": []}, {"alternatives": option}, {"alternatives": [option, option]},
            {"alternatives": [dict(option, practice=self.value["practice"])]},
            {"alternatives": [dict(option, observation="")]}, {"alternatives": [dict(option, text="private")]},
        ):
            with self.subTest(fields=list(change)), self.assertRaises(Refusal) as caught:
                practice_decision({**self.value, **change})
            self.assertNotIn("private", str(caught.exception))


class LearningTests(unittest.TestCase):
    def test_lost_action_identified_from_order(self):
        order, state = fixture()
        state["actions"] = [step for step in state["actions"] if step["id"] != "a"]
        report = coordinate(order, state)
        card, = [item for item in report["learning"]["proposals"]
                 if item["action"] == "a" and item["code"] == "missing_action"]
        self.assertEqual((card["goals"], card["owner"]), (["g"], "o"))
        self.assertEqual(card["first_at"], state["at"])
        self.assertFalse(card["completed_now"])
        self.assertIn("plan", card["alternative"])
        self.assertEqual(report["learning"]["applied"], [])

    def test_observation_gap_is_distinct_from_failure(self):
        order, state = fixture()
        event(order, state, "a", 2, "uncertain", source="receipt")
        before = coordinate(order, state)["learning"]
        event(order, state, "a", 20, "failed", source="later")
        self.assertEqual(coordinate(order, state)["learning"], before)
        card, = before["proposals"]
        self.assertEqual((card["code"], card["source"]), ("uncertain", "receipt"))
        self.assertIn("unconfirmed", card["observation"])
        self.assertNotEqual(card["hypothesis"], card["alternative"])

    def test_wrong_recipient_is_not_a_valid_control(self):
        order, state = fixture()
        receipt = event(order, state, "a", 3, "done", recipient="other")
        card, = coordinate(order, state)["learning"]["proposals"]
        self.assertEqual(card["code"], "different_basis")
        self.assertEqual(card["recipient"], "r")
        self.assertIn("recipient", card["check"])
        receipt["recipient"] = "r"
        self.assertEqual(coordinate(order, state)["learning"]["proposals"], [])

    def test_same_class_across_names_with_independent_decision(self):
        order, state = fixture()
        state["actions"].append(point("prepare"))
        state["actions"][0]["after"] = ["prepare"]
        state["lessons"].append(dict(id="l", code="failed", action="a", guard="prepare",
                                     decision="proposed", owner="o", revision="r1", source="d"))
        state.update(completed={}, applied=[], signals=[
            dict(action="a", code="failed", at=8, source="retry"),
            dict(action="a", code="failed", at=4, source="original"),
            dict(action="prepare", code="failed", at=6, source="another"),
        ])
        original = deepcopy(state)
        report = analyze(order, state, {"missed": ["g"]})
        self.assertEqual(state, original)
        self.assertEqual(report["applied"], [])
        first, second = report["proposals"]
        self.assertEqual((first["first_at"], first["source"]), (4, "original"))
        self.assertEqual(first["same_class_actions"], ["prepare"])
        self.assertEqual(second["same_class_actions"], ["a"])
        self.assertEqual(second["goals"], ["g"])
        self.assertEqual(first["forecast_misses"], ["g"])
        self.assertEqual(len(first["evidence"]), 2)
        for field in ("control", "check", "options", "risk", "rollback", "cost"):
            self.assertTrue(first[field])

    def test_forecast_alone_does_not_create_a_failure(self):
        order, state = fixture()
        order["goals"][0]["deadline"] = state["at"] + 1
        report = coordinate(order, state)
        self.assertIn("g", report["schedule"]["missed"])
        self.assertEqual(report["learning"]["proposals"], [])

    def test_failure_after_guard_returns_to_owner(self):
        order, state = fixture()
        order["goals"][0]["required"].append("prepare")
        state["actions"].append(point("prepare"))
        state["actions"][1].update(after=["a", "prepare"], review=["a", "prepare"])
        state["lessons"].append(dict(id="l", code="failed", action="a", guard="prepare",
                                     decision="accepted", owner="o", revision="r1", source="d"))
        order["guards"] = deepcopy(state["lessons"])
        event(order, state, "prepare", 1, "done")
        event(order, state, "a", 3, "failed")
        report = coordinate(order, state)["learning"]
        card, = report["proposals"]
        self.assertEqual(card["guards_to_recheck"], ["l"])
        self.assertEqual(card["unconfirmed_goals"], ["g"])
        self.assertEqual(report["applied"], ["l"])
        self.assertEqual(state["actions"][0]["after"], [])

    def test_reset_reopens_dependent_acceptance(self):
        order, state = fixture()
        event(order, state, "a", 1, "done")
        event(order, state, "verify", 3, "done", actor="two")
        self.assertEqual(coordinate(order, state)["learning"]["proposals"], [])
        event(order, state, "a", 4, "reset", source="correction")
        card, = coordinate(order, state)["learning"]["proposals"]
        self.assertEqual((card["action"], card["code"]), ("verify", "lost_requirement"))
        self.assertEqual((card["first_at"], card["source"]), (4, "correction"))
        self.assertEqual(card["unconfirmed_goals"], ["g"])

    def test_shared_acceptance_only_misses_the_earlier_deadline(self):
        order, state = fixture()
        order["goals"][0]["deadline"] = 5
        order["goals"].append(dict(order["goals"][0], id="later", deadline=7))
        event(order, state, "a", 2, "done")
        event(order, state, "verify", 7, "done", actor="two")
        state["at"] = 5
        self.assertEqual(coordinate(order, state)["learning"]["proposals"], [])
        state["at"] = 6
        pending, = coordinate(order, state)["learning"]["proposals"]
        self.assertEqual(pending["unconfirmed_goals"], ["g"])
        state["at"] = 10
        report = coordinate(order, state)
        self.assertEqual(report["status"], "complete")
        card, = report["learning"]["proposals"]
        self.assertEqual(card["code"], "deadline_missed")
        self.assertEqual(card["goals"], ["g"])
        self.assertEqual((card["first_at"], card["source"]), (6, order["revision"]))
        self.assertEqual(card["unconfirmed_goals"], [])

    def test_overrun_uses_handoff_and_survives_completion(self):
        order, state = fixture()
        state["actions"][0]["handoff"] = 2
        event(order, state, "a", 1, "start", source="dispatch")
        event(order, state, "a", 7, "done")
        state["at"] = 5
        self.assertEqual(coordinate(order, state)["learning"]["proposals"], [])
        for now in (6, 10):
            state["at"] = now
            card, = coordinate(order, state)["learning"]["proposals"]
            self.assertEqual((card["code"], card["source"]), ("overdue", "dispatch"))
            self.assertEqual(card["first_at"], 6)
            self.assertEqual(card["completed_now"], now >= 7)

    def test_incidents_follow_replay_order_across_resets(self):
        order, state = fixture()
        event(order, state, "a", 1, "refused", source="first")
        event(order, state, "a", 2, "refused", source="same")
        reset = event(order, state, "a", 3, "reset")
        event(order, state, "a", 4, "refused", source="second")
        state["events"].reverse()
        state["at"] = 2
        original, = coordinate(order, state)["learning"]["proposals"]
        state["at"] = 4
        first, second = coordinate(order, state)["learning"]["proposals"]
        self.assertEqual(first, original)
        self.assertEqual((first["first_at"], second["first_at"]), (1, 4))
        self.assertEqual([e["source"] for e in first["evidence"]], ["first", "same"])
        self.assertEqual(second["episode"], {"after_reset": reset["id"]})
        self.assertEqual(second["source"], "second")
        for field in ("benefit", "expiry", "process_decision", "investigation"):
            self.assertTrue(first[field])

    def test_explicit_attempts_and_removed_action(self):
        order, state = fixture()
        events = [dict(event(order, state, "a", 1, "failed"), attempt=name)
                  for name in ("one", "one", "two")]
        signals = [dict(action="a", at=1, source=e["source"], code="failed") for e in events]
        state.update(events=events, signals=[*signals, dict(signals[0], action="removed")],
                     signal_events=[*events, None], applied=[], completed={})
        first, second = analyze(order, state, {"missed": []})["proposals"]
        self.assertEqual(first["episode"], {"attempt": "one"})
        self.assertEqual(len(first["evidence"]), 2)
        self.assertEqual(second["episode"], {"attempt": "two"})

    def test_shared_deadline_is_one_incident_until_the_next_deadline(self):
        order, state = fixture()
        goal = order["goals"][0]
        goal["deadline"] = 3
        order["goals"].extend([dict(goal, id="same"), dict(goal, id="later", deadline=6)])
        early, late = coordinate(order, state)["learning"]["proposals"]
        self.assertEqual((early["first_at"], early["goals"]), (4, ["g", "same"]))
        self.assertEqual(len(early["evidence"]), 1)
        self.assertEqual((late["first_at"], late["goals"]), (7, ["later"]))

    def test_isolate_audience_and_ignore_foreign_provenance(self):
        order, state = fixture()
        order["goals"].append(dict(order["goals"][0], id="neighbor", required=["b"],
                                   accept="audit", project="q", recipient="client", owner="lead"))
        state["actions"].extend([point("b"), point("audit", after=["b"], review=["b"])])
        event(order, state, "a", 1, "failed")
        event(order, state, "b", 1, "failed", source="neighbor failure")
        event(order, state, "a", 2, "done", recipient="stranger", source="private receipt")
        foreign, first, other = coordinate(order, state)["learning"]["proposals"]
        self.assertNotIn("private receipt", str(foreign))
        self.assertEqual(first["same_class_actions"], [])
        self.assertEqual((other["goals"], other["owner"], other["recipient"]),
                         (["neighbor"], "lead", "client"))
        self.assertNotIn("neighbor", first["goals"])
        self.assertNotIn("neighbor failure", str(first))

    def test_refusals_need_independent_review_before_counting_recurrence(self):
        order, state = fixture()
        event(order, state, "a", 1, "refused")
        event(order, state, "a", 2, "refused")
        event(order, state, "a", 3, "reset")
        event(order, state, "a", 4, "refused")
        report = coordinate(order, state)
        pending = measure(report, "g", started_at=0)
        self.assertEqual(pending["unreviewed_holds"], 2)
        self.assertIsNone(pending["false_holds"])
        self.assertIsNone(pending["time_to_acceptance"])
        self.assertEqual(pending["repeated_avoidable_holds"], {})
        original, duplicate, repeated = [e["receipt"] for p in report["learning"]["proposals"]
                                        for e in p["evidence"]]
        first = dict(basis=report["basis"], source="independent", receipt=original,
                     false_hold=True)
        second = dict(first, receipt=repeated)
        result = measure(report, "g", started_at=0, reviews=[first, second])
        self.assertEqual(result["false_holds"], 2)
        self.assertEqual(len(result["repeated_avoidable_holds"]["a"]), 2)
        second["false_hold"] = False
        result = measure(report, "g", started_at=0, reviews=[first, second])
        self.assertEqual(result["false_holds"], 1)
        self.assertEqual(result["repeated_avoidable_holds"], {})
        for extra in (dict(first, receipt=duplicate), dict(second, basis="old"),
                      dict(second, false_hold="yes"), dict(second, receipt="unrelated")):
            with self.assertRaises(Refusal):
                measure(report, "g", started_at=0, reviews=[first, extra])
        state["events"][0]["reason"] = "different hold"
        with self.assertRaises(Refusal):
            measure(coordinate(order, state), "g", started_at=0, reviews=[first])

    def test_active_refusals_keep_reviewable_receipts_within_their_goal(self):
        order, state = current()
        state["at"] = 1
        order["goals"][0]["required"].append("prepare")
        state["actions"][1].update(after=["a", "prepare"], review=["a", "prepare"])
        order["goals"].append(dict(order["goals"][0], id="neighbor", project="elsewhere",
                                   owner="lead", recipient="client",
                                   required=["read"], accept="audit"))
        state["actions"].extend([point("prepare"), point("read"),
                                 point("audit", after=["read"], review=["read"])])
        state["lessons"].append(dict(id="local", code="refused", action="a", guard="prepare",
                                     decision="accepted", owner="o", revision="r1", source="d"))
        order["guards"] = deepcopy(state["lessons"])
        record(order, state, "prepare", 0, "start", "prep")
        record(order, state, "prepare", 1, "done", "prep")
        record(order, state, "prepare", 1, "release", "prep", outcome="done")
        for key, attempt in (("a", "first"), ("a", "second"), ("read", "other")):
            record(order, state, key, 1, "start", attempt)
            record(order, state, key, 1, "refused", attempt)
            if attempt == "first":
                record(order, state, key, 1, "reset", attempt)
            record(order, state, key, 1, "release", attempt)

        report = coordinate(order, state)
        self.assertEqual([s["code"] for s in report["signals"]], ["refused", "interrupted"] * 3)
        cards = report["learning"]["proposals"]
        self.assertEqual([p["episode"]["attempt"] for p in cards], ["first", "second", "other"])
        self.assertEqual([p["guards_to_recheck"] for p in cards], [["local"], ["local"], []])
        self.assertEqual([len(p["evidence"]) for p in cards], [1, 1, 1])
        reviews = [dict(basis=report["basis"], source="independent", false_hold=True,
                        receipt=p["evidence"][0]["receipt"]) for p in cards]
        own = measure(report, "g", started_at=0, reviews=reviews[:2])
        self.assertEqual(own["false_holds"], 2)
        self.assertEqual(len(own["repeated_avoidable_holds"]["a"]), 2)
        other = measure(report, "neighbor", started_at=0, reviews=reviews[2:])
        self.assertEqual(other["false_holds"], 1)
        self.assertEqual(other["repeated_avoidable_holds"], {})
        for goal, foreign in (("g", reviews[2:]), ("neighbor", reviews[:2])):
            with self.assertRaises(Refusal):
                measure(report, goal, started_at=0, reviews=foreign)

    def test_shared_reference_keeps_each_owners_signal_private(self):
        order, state = fixture()
        order["goals"][0]["required"].append("prepare")
        state["actions"].append(point("prepare"))
        state["actions"][1].update(after=["a", "prepare"], review=["a", "prepare"])
        state["lessons"].append(dict(id="local", code="failed", action="a", guard="prepare",
                                     decision="accepted", owner="o", revision="r1", source="d"))
        order["guards"] = deepcopy(state["lessons"])
        events = [dict(event(order, state, "a", 2, "failed"), owner=owner, source=owner)
                  for owner in ("o", "lead")]
        order["goals"].append(dict(order["goals"][0], id="additional", owner="lead"))
        with self.assertRaises(Refusal):
            coordinate(order, state)
        # Exercise the reporting boundary separately with owner-attributed observations.
        signals = [dict(action="a", at=2, code="failed", source=e["source"]) for e in events]
        state.update(events=events, signals=signals, signal_events=events,
                     applied=["local"], completed={})
        cards = analyze(order, state, {"missed": []})["proposals"]
        self.assertEqual([(p["owner"], p["goals"], p["source"]) for p in cards],
                         [("o", ["g"], "o"), ("lead", ["additional"], "lead")])
        self.assertEqual([p["guards_to_recheck"] for p in cards], [["local"], []])
        self.assertNotIn("local", str(cards[1]))

    def test_distinguish_permission_wait_idle_and_displacement_at_dispatch(self):
        order, state = fixture()
        state["workers"][1]["skills"] = ["review"]
        state["actions"][1]["skill"] = "review"
        order["goals"][0]["deadline"] = 14
        order["goals"].append(dict(order["goals"][0], id="later", required=["b"],
                                   accept="audit", deadline=None))
        state["actions"].extend([point("b", seconds=[4, 5]),
                                 point("audit", skill="review", after=["b"], review=["b"])])
        state["actions"][0]["permission"] = "held"
        wait = coordinate(order, state)
        state["actions"][0]["permission"] = "granted"
        decision = coordinate(order, state)
        state["at"] = 11
        idle = coordinate(order, state)
        result = opportunities(wait, idle)
        self.assertEqual(result["proposals"], [])
        self.assertEqual(result["permission_waits"][0]["action"], "a")
        self.assertEqual(opportunities(decision, idle)["proposals"], [])
        interval = dict(basis=decision["basis"], action="a", worker="one", start=10,
                        end=11, source="availability log")
        card, = opportunities(decision, idle, availability=[interval] * 2)["proposals"]
        self.assertEqual(card["sources"], ["availability log"])
        self.assertEqual((card["code"], card["unused_seconds"]), ("idle", 1))
        observed = event(order, state, "b", 10, "start")
        busy = coordinate(order, state)
        card, = opportunities(decision, busy, availability=[interval])["proposals"]
        self.assertEqual((card["code"], card["event"]), ("displaced", observed["id"]))
        self.assertEqual((card["decision_at"], card["first_at"]), (10, 11))
        self.assertEqual((card["action"], card["other_action"]), ("a", "b"))
        state["actions"][0]["permission"] = "held"
        revoked = coordinate(order, state)
        self.assertFalse(opportunities(decision, revoked, availability=[interval])["proposals"])
        observed["at"] = 9
        with self.assertRaises(Refusal):
            opportunities(decision, coordinate(order, state), availability=[interval])
        with self.assertRaises(Refusal):
            opportunities(decision, busy, availability=[dict(interval, end=12)])
        with self.assertRaises(Refusal):
            opportunities(decision, dict(busy, basis="other"))

    def test_displacement_requires_continuous_evidence_for_the_selected_work(self):
        order, state = current()
        state["actions"][0]["writes"] = ["urgent"]
        state["workers"][1]["skills"] = ["review"]
        state["actions"][1]["skill"] = "review"
        order["goals"].append(dict(order["goals"][0], id="later", required=["b", "wait"],
                                   accept="audit"))
        state["actions"].extend([
            point("b", writes=["output"], seconds=[4, 5]),
            point("wait", permission="held"),
            point("audit", skill="review", after=["b", "wait"], review=["b", "wait"]),
        ])
        initial = deepcopy(state)
        before = coordinate(order, state)
        interval = dict(basis=before["basis"], action="a", worker="one",
                        start=10, end=11, source="availability log")
        start = record(order, state, "b", 10, "start", "run")
        state["at"] = 11

        def check(expected, *, decision=before, legacy=False):
            after = coordinate(order, state)
            if legacy:
                after.pop("gap_write_actions", None)
            observed = after["schedule"]["observed"]["events"]
            self.assertEqual(observed[0]["id"], start["id"])
            result = opportunities(decision, after, availability=[interval])
            self.assertEqual([w["action"] for w in result["permission_waits"]], ["wait"])
            if legacy or after["gaps"] and not expected:
                self.assertIn("unknown", result["limits"][-1])
                self.assertIn(start["id"], result["limits"][-1])
            self.assertEqual([(p["code"], p["unused_seconds"]) for p in result["proposals"]],
                             expected)

        displaced = [("displaced", 1)]
        check(displaced)
        history = state["history"]
        gap = dict(action="neighbor", actor="another", writes=["separate"], source="ledger")
        history["gaps"] = [gap]
        check(displaced)
        self.assertNotIn("urgent", repr(coordinate(order, state)))
        check([], legacy=True)
        initial["history"]["gaps"] = [gap]
        neighbor = coordinate(order, initial)
        check(displaced, decision=neighbor)
        neighbor.pop("gap_write_actions", None)
        check([], decision=neighbor)
        for change in (dict(actor=None), dict(actor="one"), dict(action="a"),
                       dict(action="b"), dict(writes=["urgent"]), dict(writes=["output"]),
                       dict(writes=None)):
            with self.subTest(change=change):
                history["gaps"] = [dict(gap, **change)]
                check([])
        history["gaps"].clear()
        for target in ("urgent", "output"):
            initial["history"]["gaps"] = [dict(gap, writes=[target])]
            decision = coordinate(order, initial)
            if target == "urgent":
                with self.assertRaises(Refusal):
                    check([], decision=decision)
            else:
                check([], decision=decision)
        history["through"] = 2
        check([])
        history["through"] = 1
        record(order, state, "b", 10, "release", "run")
        check([])

    def test_new_case_and_withdrawal_are_separate_from_retrying_the_old_review(self):
        from graphvon.priorities import compare

        def trial(subject, practice, start):
            order, state = current()
            order["goals"][0]["subject"] = subject
            state["actions"][0]["source"] = practice
            state["workers"][1]["skills"] = ["review"]
            state["actions"][1]["skill"] = "review"
            before = coordinate(order, state)
            interval = dict(basis=before["basis"], action="a", worker="one",
                            start=10, end=11, source="independent availability record")
            action, review = subject + "-work", subject + "-review"
            if start == 10:
                record(order, state, "a", start, "start", action)
            state["at"] = 11
            window = coordinate(order, state)
            self.assertEqual(opportunities(before, window)["proposals"], [])
            seen = opportunities(before, window, availability=[interval])
            loss = [(row["code"], row["unused_seconds"]) for row in seen["proposals"]]
            self.assertEqual(loss, [("idle", 1)] if start == 11 else [])
            if start == 11:
                record(order, state, "a", start, "start", action)
            record(order, state, "a", start + 2, "done", action)
            record(order, state, "a", start + 2, "release", action, outcome="done")
            record(order, state, "verify", start + 3, "start", review, "two")
            record(order, state, "verify", start + 4, "done", review, "two")
            record(order, state, "verify", start + 4, "release", review, "two", outcome="done")
            state["at"] = start + 4
            after = coordinate(order, state)
            self.assertEqual(after["status"], "complete")
            within = compare(before, after)
            self.assertTrue(within["comparable"])
            self.assertEqual(within["observed"]["acceptance"]["g"], state["at"])
            self.assertIsNone(within["observed"]["idle_eligible_seconds"])
            return order, state, before, after

        order, state, initial, old = trial("case-1", "original", 11)
        record(order, state, "verify", 16, "reset", "case-1-review", "two")
        state["at"] = 16
        self.assertIsNone(measure(coordinate(order, state), "g", started_at=10)["time_to_acceptance"])
        record(order, state, "verify", 17, "start", "retry", "two")
        record(order, state, "verify", 18, "done", "retry", "two")
        record(order, state, "verify", 18, "release", "retry", "two", outcome="done")
        state["at"] = 18
        again = coordinate(order, state)
        self.assertEqual(again["basis"], old["basis"])
        self.assertTrue(compare(old, again)["comparable"])
        repeated = measure(again, "g", started_at=10)
        self.assertEqual((repeated["repeat_work"], repeated["time_to_acceptance"]), (1, 8))

        # These separate traces supply their timings. They do not establish causation.
        _, _, _, next_case = trial("case-2", "changed", 10)
        _, _, _, restored = trial("case-3", "original", 11)
        for independent in (next_case, restored):
            self.assertFalse(compare(initial, independent)["comparable"])
            with self.assertRaises(Refusal):
                opportunities(initial, independent)
        rows = [measure(report, "g", started_at=10) for report in (old, next_case, restored)]
        self.assertEqual([row["subject"] for row in rows], ["case-1", "case-2", "case-3"])
        self.assertEqual([row["time_to_acceptance"] for row in rows], [5, 4, 5])
        self.assertEqual([row["worker_seconds"] for row in rows], [3, 3, 3])
        self.assertEqual([row["repeat_work"] for row in rows], [0, 0, 0])

    def test_owner_can_narrow_or_retire_without_changing_the_neighbor(self):
        def trial(revision, decisions, *, late):
            order, state = current()
            order["revision"] = state["revision"] = revision
            required = ["a", "prepare", "format"]
            order["goals"][0].update(required=required, deadline=4)
            state["actions"][1].update(after=required, review=required)
            state["actions"].extend([point("prepare"), point("format")])
            order["goals"].append(dict(order["goals"][0], id="neighbor", project="elsewhere",
                                       owner="lead", recipient="client", deadline=9,
                                       required=["read"], accept="audit"))
            state["actions"].extend([point("read"),
                                     point("audit", after=["read"], review=["read"])])
            for key, decision in zip(("a", "format"), decisions, strict=True):
                rule = dict(id=key, code="failed", action=key, guard="prepare", owner="o",
                            revision=revision, source="owner decision", decision=decision)
                state["lessons"].append(rule)
                if decision == "accepted":
                    order["guards"].append(rule.copy())
            if order["guards"]:
                crossed = [dict(rule, owner="lead") for rule in order["guards"]]
                with self.assertRaises(Refusal):
                    coordinate(dict(order, guards=crossed), dict(state, lessons=crossed))
            before = coordinate(order, dict(state, at=0))
            available = {a["action"] for a in before["schedule"]["available"]}
            self.assertIn("read", available)
            self.assertIn("prepare", available)
            self.assertEqual("a" in available, decisions[0] != "accepted")
            self.assertEqual("format" in available, decisions[1] != "accepted")
            elapsed = 0
            steps = ["prepare", "a", "format"]
            if late:
                steps = ["a", "prepare", "format"]
            elif decisions[1] == "retired":
                steps = ["format", "prepare", "a"]
            for key in [*steps, "verify", "read", "audit"]:
                actor = "two" if key in ("verify", "audit") else "one"
                if key == "read":
                    elapsed = 6
                record(order, state, key, elapsed, "start", key, actor)
                elapsed += 2 if late and key == "a" else 1
                record(order, state, key, elapsed, "done", key, actor)
                record(order, state, key, elapsed, "release", key, actor, outcome="done")
            original = deepcopy((order, state))
            report = coordinate(order, state)
            self.assertEqual((order, state), original)
            self.assertEqual(report["status"], "complete")
            self.assertEqual(report["gaps"], [])
            self.assertEqual(report["outstanding"], [])
            return (report["learning"]["applied"], measure(report, "g", started_at=0),
                    measure(report, "neighbor", started_at=6))

        baseline = trial("r1", ["proposed", "rejected"], late=True)
        accepted = trial("r2", ["accepted", "accepted"], late=False)
        narrow = trial("r3", ["accepted", "retired"], late=False)
        returned = trial("r4", ["retired", "retired"], late=True)
        self.assertEqual([r[0] for r in (baseline, accepted, narrow, returned)],
                         [[], ["a", "format"], ["a"], []])
        metrics = ["deadline_misses", "false_holds", "repeat_work", "worker_seconds",
                   "time_to_acceptance"]
        for run, expected in ((baseline, [1, 0, 0, 5, 5]), (accepted, [0, 0, 0, 4, 4]),
                              (narrow, [0, 0, 0, 4, 4]), (returned, [1, 0, 0, 5, 5])):
            self.assertEqual([run[1][field] for field in metrics], expected)
            self.assertEqual([run[2][field] for field in metrics], [0, 0, 0, 2, 2])
