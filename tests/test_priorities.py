"""Scheduling behavior through the project coordination interface."""

import unittest
from copy import deepcopy

from graphvon.delivery import coordinate
from test_delivery import event, fixture, point


def pair():
    order, state = fixture()
    order["goals"].append(dict(order["goals"][0], id="h", project="other",
                               required=["b"], accept="confirm"))
    state["actions"].extend([point("b"), point("confirm", after=["b"], review=["b"])])
    return order, state


def proposed(plan):
    return {item["action"]: item for item in plan["assignments"]}


class Priorities(unittest.TestCase):
    def test_parallel_projects_fit_between_reservations(self):
        order, state = pair()
        original = deepcopy(state)
        plan = coordinate(order, state)["schedule"]
        self.assertEqual(state, original)
        steps = proposed(plan)
        self.assertEqual(plan["eta"], {"g": [12, 14], "h": [12, 14]})
        self.assertEqual(plan["serial_eta"]["h"], 14)
        self.assertNotEqual(steps["a"]["worker"], steps["b"]["worker"])
        for action, review in [("a", "verify"), ("b", "confirm")]:
            self.assertNotEqual(steps[action]["worker"], steps[review]["worker"])
            self.assertLessEqual(steps[action]["end"], steps[review]["start"])
        for i, first in enumerate(plan["assignments"]):
            for second in plan["assignments"][i + 1:]:
                if first["worker"] == second["worker"]:
                    self.assertLessEqual(first["end"], second["start"])

    def test_owner_order_changes_who_gets_a_shared_writer_first(self):
        order, state = pair()
        for index in [0, 2]:
            state["actions"][index]["writes"] = ["ledger"]
        for first, second in [("a", "b"), ("b", "a")]:
            steps = proposed(coordinate(order, state)["schedule"])
            self.assertEqual(steps[first]["start"], 10)
            self.assertGreaterEqual(steps[second]["start"], steps[first]["end"])
            order["goals"].reverse()

    def test_refusal_does_not_reserve_workers_or_erase_a_goal(self):
        order, state = pair()
        state["actions"][0]["permission"] = "held"
        plan = coordinate(order, state)["schedule"]
        self.assertEqual(set(proposed(plan)), {"b", "confirm"})
        self.assertIsNone(plan["eta"]["g"])
        self.assertIn("a", plan["holds"])
        self.assertEqual(plan["eta"]["h"], [12, 14])

    def test_reserve_only_qualified_reviewer(self):
        order, state = fixture()
        state["workers"][0]["skills"].append("check")
        state["actions"][1]["skill"] = "check"
        steps = proposed(coordinate(order, state)["schedule"])
        self.assertEqual(steps["a"]["worker"], "two")
        self.assertEqual(steps["verify"]["worker"], "one")
        state["workers"].pop()
        plan = coordinate(order, state)["schedule"]
        self.assertIn("verify", plan["holds"])
        self.assertNotIn("verify", proposed(plan))
        self.assertIsNone(plan["eta"]["g"])

    def test_handoff_and_forecast_are_distinct_from_an_impossible_deadline(self):
        order, state = fixture()
        state["actions"][0]["handoff"] = 3
        order["goals"][0]["deadline"] = 15
        plan = coordinate(order, state)["schedule"]
        self.assertEqual(plan["cost"], {"work_seconds": [2, 4], "handoff_seconds": 3})
        self.assertEqual(plan["eta"]["g"], [15, 17])
        self.assertEqual(plan["lower_bound"]["g"], 15)
        self.assertEqual(plan["missed"], ["g"])
        self.assertEqual(plan["infeasible"], [])
        order["goals"][0]["deadline"] = 14
        self.assertEqual(coordinate(order, state)["schedule"]["infeasible"], ["g"])

    def test_active_worker_and_writes_survive_replanning(self):
        order, state = pair()
        state["actions"][0].update(seconds=[4, 6], writes=["ledger"])
        state["actions"][2]["writes"] = ["ledger"]
        event(order, state, "a", 8, "start")
        plan = coordinate(order, state)["schedule"]
        self.assertNotIn("a", proposed(plan))
        self.assertEqual(plan["reservations"][0]["end"], [12, 14])
        self.assertGreaterEqual(proposed(plan)["b"]["start"], 12)
        self.assertEqual(proposed(plan)["verify"]["worker"], "two")
        state["at"] = 15
        plan = coordinate(order, state)["schedule"]
        self.assertIsNone(plan["reservations"][0]["end"])
        self.assertNotIn("b", proposed(plan))
        self.assertIsNone(plan["eta"]["h"])

    def test_future_availability_and_common_inputs(self):
        order, state = fixture()
        state["workers"][1]["free"] = 20
        state["actions"][0]["after"] = ["prepare"]
        state["actions"].append(point("prepare", seconds=[3, 4]))
        plan = coordinate(order, state)["schedule"]
        self.assertEqual(proposed(plan)["a"]["start"], 13)
        self.assertEqual(plan["eta"]["g"], [21, 22])
        self.assertEqual(plan["lower_bound"]["g"], 15)
