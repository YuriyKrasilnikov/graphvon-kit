"""Check delivery against an independent order and observed results."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import unittest
from unittest.mock import patch

from graphvon.contracts import Refusal
from graphvon.delivery import basis, coordinate
from graphvon.evidence_check import main


def point(name="a", **kwargs):
    return dict({"id": name, "after": [], "skill": "work", "writes": [],
                 "seconds": [1, 2], "handoff": 0, "review": [], "permission": "granted",
                 "source": "policy", "next": "check"}, **kwargs)


def fixture():
    order = {"version": 1, "revision": "r1", "guards": [], "goals": [
        {"id": "g", "project": "p", "subject": "s", "recipient": "r",
         "owner": "o", "accept": "verify", "required": ["a"], "deadline": None}]}
    state = {"version": 1, "revision": "r1", "at": 10, "events": [], "lessons": [],
             "workers": [{"id": name, "skills": ["work"], "free": 0} for name in ("one", "two")],
             "actions": [point(), point("verify", after=["a"], review=["a"])]}
    return order, state


def event(order, state, action, at, kind, actor="one", **kwargs):
    goal = next((g for g in order["goals"] if action in [*g["required"], g["accept"]]),
                order["goals"][0])
    row = dict({"id": f"e{len(state['events'])}", "action": action, "at": at,
                "kind": kind, "actor": actor, "source": "observation",
                "revision": order["revision"], "subject": goal["subject"],
                "recipient": goal["recipient"], "project": goal["project"],
                "reason": "recorded", "basis": basis(order, state)}, **kwargs)
    state["events"].append(row)
    return row


class DeliveryTests(unittest.TestCase):
    def test_reconcile_in_time_order_without_rewriting_inputs(self):
        order, state = fixture()
        event(order, state, "verify", 3, "done", "two")
        event(order, state, "a", 1, "done")
        event(order, state, "a", 2, "done")
        original = deepcopy((order, state))
        report = coordinate(order, state)
        self.assertEqual((order, state), original)
        self.assertEqual(report["goals"], {"g": "complete"})
        self.assertEqual(report["schedule"]["assignments"], [])
        event(order, state, "a", 11, "reset")
        self.assertEqual(report, coordinate(order, state))

    def test_delivery_requires_exact_observation_scope(self):
        for field in ("project", "subject", "recipient", "revision", "basis"):
            with self.subTest(field=field):
                order, state = fixture()
                event(order, state, "a", 1, "done")
                event(order, state, "verify", 3, "done", "two", **{field: "other"})
                report = coordinate(order, state)
                self.assertEqual(report["status"], "incomplete")
                self.assertEqual(report["signals"][0]["code"], "different_basis")

    def test_missing_work_survives_omission(self):
        order, state = fixture()
        state["actions"].clear()
        result = coordinate(order, state)
        self.assertEqual(result["goals"], {"g": "incomplete"})
        self.assertEqual(set(result["schedule"]["holds"]), {"a", "verify"})
        self.assertIsNone(result["schedule"]["eta"]["g"])

    def test_review_needs_declared_dependencies_and_review_scope(self):
        for field in ("after", "review"):
            order, state = fixture()
            state["actions"][1][field] = []
            event(order, state, "a", 1, "done")
            event(order, state, "verify", 3, "done", "two")
            result = coordinate(order, state)
            self.assertEqual(result["status"], "incomplete")
            self.assertEqual(result["signals"][0]["code"], "missing_review")

    def test_reset_preserves_previous_authors(self):
        order, state = fixture()
        event(order, state, "a", 1, "start")
        event(order, state, "a", 2, "reset")
        event(order, state, "a", 3, "done", "two")
        event(order, state, "verify", 4, "done")
        result = coordinate(order, state)
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual([s["code"] for s in result["signals"]], ["interrupted", "invalid_review"])

    def test_inconsistent_receipts_require_reconciliation(self):
        for kind in ("failed", "refused", "uncertain", "start", "done"):
            order, state = fixture()
            event(order, state, "a", 1, kind)
            event(order, state, "a", 2, "done", "two")
            self.assertIn("a", coordinate(order, state)["schedule"]["holds"])
            event(order, state, "a", 3, "reset")
            event(order, state, "a", 4, "done", "two")
            self.assertNotIn("a", coordinate(order, state)["schedule"]["holds"])

    def test_exact_versioned_structure(self):
        order, state = fixture()
        for bad in (dict(state, revision="other"), dict(state, extra=True),
                    dict(state, at=False), dict(state, workers=state["workers"] * 2),
                    dict(state, actions=[point(seconds=[2, 1])]),
                    dict(state, actions=[point(after=["a"])]),
                    dict(state, actions=[point("unrelated")]),
                    dict(state, actions=[point(" a ")])):
            with self.assertRaises(Refusal):
                coordinate(order, bad)
        order["goals"].append(dict(order["goals"][0], id="other", owner="elsewhere"))
        with self.assertRaises(Refusal):
            coordinate(order, state)

    def test_guards_bind_actual_work_and_decision(self):
        order, state = fixture()
        state["actions"].append(point("gate"))
        state["actions"][1].update(after=["a", "gate"], review=["a", "gate"])
        order["goals"][0]["required"].append("gate")
        event(order, state, "a", 1, "done")
        before = basis(order, state)
        state["actions"].reverse()
        state["workers"][0]["free"] = 6
        state["actions"][0]["permission"] = "held"
        rule = dict(id="l", code="failed", action="a", guard="gate",
                    decision="proposed", owner="o", revision="r1", source="decision")
        state["lessons"].append(rule)
        self.assertEqual(basis(order, state), before)
        rule["decision"] = "accepted"
        with self.assertRaises(Refusal):
            coordinate(order, state)
        order["guards"] = [rule.copy()]
        self.assertNotEqual(basis(order, state), before)
        event(order, state, "a", 2, "done")
        report = coordinate(order, state)
        self.assertEqual([s["code"] for s in report["signals"]], ["different_basis", "premature_result"])
        state["lessons"].append(dict(rule, id="different", decision="retired"))
        with self.assertRaises(Refusal):
            coordinate(order, state)
        state["lessons"].clear()
        with self.assertRaises(Refusal):
            coordinate(order, state)

    def test_command_and_exit_codes(self):
        order, state = fixture()

        def command(*options):
            output = StringIO()
            with patch("graphvon.evidence_sources.read_text",
                       side_effect=[json.dumps(order), json.dumps(state)]), redirect_stdout(output):
                code = main(["coordinate", "--order", "/order", "--state", "/state", *options])
            return code, json.loads(output.getvalue())

        self.assertEqual(command("--basis"), (0, {"basis": basis(order, state)}))
        self.assertEqual(command()[0], 1)
        event(order, state, "a", 1, "done")
        event(order, state, "verify", 2, "done", "two")
        self.assertEqual(command()[0], 0)
        for options in (["--order", "/other"], ["--input", "/other"], ["--basis", "--basis"]):
            self.assertEqual(command(*options)[0], 2)
        state["version"] = True
        self.assertEqual(command()[0], 2)

    def test_guard_changes_only_the_target_when_inputs_share_a_list(self):
        order, state = fixture()
        shared = state["actions"][0]["after"]
        state["actions"].append(point("gate", after=shared))
        state["actions"][1].update(after=["a", "gate"], review=["a", "gate"])
        order["goals"][0]["required"].append("gate")
        state["lessons"].append(dict(id="l", code="failed", action="a", guard="gate",
                                     decision="accepted", owner="o", revision="r1", source="d"))
        order["guards"] = deepcopy(state["lessons"])
        original = deepcopy((order, state))
        report = coordinate(order, state)
        self.assertEqual(report, coordinate(*json.loads(json.dumps(original))))
        self.assertEqual([step["action"] for step in report["schedule"]["assignments"]],
                         ["gate", "a", "verify"])
        self.assertEqual((order, state), original)
        self.assertIs(state["actions"][2]["after"], shared)
        self.assertIs(state["actions"][0]["after"], shared)

    def test_reversed_or_changed_guard_cannot_reuse_approval(self):
        order, state = fixture()
        state["actions"].append(point("gate"))
        state["actions"][1].update(after=["a", "gate"], review=["a", "gate"])
        order["goals"][0]["required"].append("gate")
        rule = dict(id="l", code="failed", action="a", guard="gate",
                    decision="accepted", owner="o", revision="r1", source="d")
        order["guards"] = [rule.copy()]
        for changed in (dict(rule, action="gate", guard="a"), dict(rule, source="other"),
                        dict(rule, owner="other"), dict(rule, code="refused"),
                        dict(rule, revision="r2"), dict(rule, decision="retired")):
            state["lessons"] = [changed]
            with self.assertRaises(Refusal):
                basis(order, state)
        state["lessons"] = [rule]
        event(order, state, "gate", 1, "done")
        event(order, state, "a", 2, "done")
        event(order, state, "verify", 3, "done", "two")
        self.assertEqual(coordinate(order, state)["status"], "complete")

    def test_replan_preserves_history_but_requires_evidence_for_a_changed_definition(self):
        order, state = fixture()
        event(order, state, "a", 1, "done")
        state["actions"][0]["permission"] = "held"
        state["workers"][1]["free"] = 12
        report = coordinate(order, state)
        self.assertEqual(report["schedule"]["assignments"],
                         [dict(action="verify", worker="two", start=12, end=13)])
        state["actions"][0]["source"] = "other"
        revised = coordinate(order, state)
        self.assertEqual(revised["signals"][0]["code"], "different_basis")
        self.assertEqual(revised["schedule"]["assignments"], [])

    def test_only_visible_events_share_an_identifier_space(self):
        order, state = fixture()
        row = event(order, state, "a", 1, "done")
        original = coordinate(order, state)
        state["events"].extend([dict(row, at=11), {"at": 20}])
        self.assertEqual(coordinate(order, state), original)
        state["at"] = 11
        with self.assertRaises(Refusal):
            coordinate(order, state)
        for invalid in ("12", 1.5, None, -1, True):
            state["events"] = [{"at": invalid}]
            with self.assertRaises(Refusal):
                coordinate(order, state)

    def test_nonnegative_clock(self):
        for field in ("at", "free", "deadline"):
            order, state = fixture()
            target = {"at": state, "free": state["workers"][0], "deadline": order["goals"][0]}[field]
            target[field] = -1
            with self.assertRaises(Refusal):
                coordinate(order, state)

    def test_unresolved_attempt_retains_its_worker_and_writes_until_reset(self):
        for kind in ("failed", "uncertain", "refused"):
            with self.subTest(kind=kind):
                order, state = fixture()
                state["actions"][0].update(writes=["file"], seconds=[2, 10])
                state["actions"].extend([point("b", writes=["file"]), point("c")])
                order["goals"][0]["required"].extend(["b", "c"])
                state["actions"][1].update(after=["a", "b", "c"], review=["a", "b", "c"])
                event(order, state, "a", 7, "start")
                event(order, state, "a", 8, kind, "two")
                plan = coordinate(order, state)["schedule"]
                self.assertEqual(plan["reservations"],
                                 [dict(action="a", worker="one", start=7, end=None)])
                self.assertEqual(plan["assignments"],
                                 [dict(action="c", worker="two", start=10, end=11)])
                event(order, state, "a", 9, "reset")
                plan = coordinate(order, state)["schedule"]
                self.assertEqual(plan["reservations"], [])
                self.assertIn("b", {item["action"] for item in plan["assignments"]})

    def test_deadline_history_survives_later_observations(self):
        order, state = fixture()
        order["goals"][0]["deadline"] = 5
        state["at"] = 5
        self.assertEqual(coordinate(order, state)["signals"], [])
        state["at"] = 10
        miss = dict(code="deadline_missed", action="verify", at=6, source="r1")
        self.assertEqual(coordinate(order, state)["signals"], [miss])
        event(order, state, "a", 1, "done")
        review = event(order, state, "verify", 7, "done", "two")
        report = coordinate(order, state)
        self.assertEqual(report["signals"], [miss])
        self.assertEqual(report["status"], "complete")
        review["at"] = 5
        event(order, state, "a", 8, "reset")
        self.assertEqual([s["code"] for s in coordinate(order, state)["signals"]],
                         ["lost_requirement"])

    def test_reset_invalidates_branches_in_stable_order(self):
        order, state = fixture()
        order["goals"].append(dict(order["goals"][0], id="other", accept="audit"))
        state["actions"].append(point("audit", after=["a"], review=["a"]))
        event(order, state, "a", 1, "done")
        event(order, state, "verify", 2, "done", "two")
        event(order, state, "audit", 3, "done", "two")
        event(order, state, "a", 4, "reset")
        result = coordinate(order, state)
        self.assertEqual([s["action"] for s in result["signals"]], ["audit", "verify"])
        self.assertEqual(result["goals"], {"g": "incomplete", "other": "incomplete"})

    def test_conflicting_starts_reserve_each_worker_and_write_until_its_own_reset(self):
        for second in ("a", "b"):
            with self.subTest(second=second):
                order, state = fixture()
                state["workers"].append(dict(id="three", skills=["work"], free=0))
                state["actions"][0].update(writes=["x"], seconds=[2, 10])
                state["actions"].extend([point("b", writes=["x", "y"], seconds=[2, 10]),
                                         point("also-x", writes=["x"]), point("independent")])
                if second == "b":
                    state["actions"].append(point("also-y", writes=["y"]))
                required = [a["id"] for a in state["actions"] if a["id"] != "verify"]
                order["goals"][0]["required"] = required
                state["actions"][1].update(after=required, review=required)
                event(order, state, "a", 5, "start")
                event(order, state, second, 6, "start", "two")
                event(order, state, second, 7, "start", "two")
                event(order, state, second, 8, "done", "two")
                plan = coordinate(order, state)["schedule"]
                self.assertEqual(plan["reservations"], [
                    dict(action="a", worker="one", start=5, end=None),
                    dict(action=second, worker="two", start=6, end=None)])
                self.assertEqual(plan["assignments"],
                                 [dict(action="independent", worker="three", start=10, end=11)])
                event(order, state, "a", 9, "reset")
                if second == "b":
                    plan = coordinate(order, state)["schedule"]
                    self.assertEqual(plan["reservations"],
                                     [dict(action="b", worker="two", start=6, end=None)])
                    self.assertEqual([a["action"] for a in plan["assignments"]], ["independent"])
                    event(order, state, "b", 10, "reset")
                plan = coordinate(order, state)["schedule"]
                self.assertEqual(plan["reservations"], [])
                self.assertTrue(set(required) <= {a["action"] for a in plan["assignments"]})
