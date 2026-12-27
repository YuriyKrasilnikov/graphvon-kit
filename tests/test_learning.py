"""Private delivery feedback, independent controls and project decisions."""

from copy import deepcopy
import unittest

from graphvon.delivery import coordinate
from graphvon.learning import analyze
from test_delivery import event, fixture, point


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
