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


def current(order=None, state=None):
    """Migrate the supplied legacy evidence, retaining original identifiers."""
    legacy = []
    if order is None:
        order, state = fixture()
    else:
        legacy = [dict(order=deepcopy(order), state=deepcopy(state))]
    history = dict(source="assignment log", through=0, gaps=[], legacy=legacy)
    return dict(order, version=2), dict(state, version=2, events=[], history=history)


def record(order, state, action, at, kind, attempt, actor="one", **changes):
    sequence = state["history"]["through"] + 1
    state["history"]["through"] = sequence
    origin = next((e for e in state["events"] if e["attempt"] == attempt
                   and e["kind"] == "start"), None)
    fields = dict(id=f"receipt-{sequence}", attempt=attempt, sequence=sequence)
    if origin:
        for key in ("basis", "revision", "project", "subject", "recipient"):
            fields[key] = origin[key]
    else:
        fields["basis"] = basis(order, state).get(action, "old")
    if kind == "start":
        fields["writes"] = next(a["writes"][:] for a in state["actions"] if a["id"] == action)
    if kind == "release":
        fields.update(outcome="stopped", writer_stopped="worker receipt",
                      delivery_drained="recipient receipt")
    fields.update(changes)
    return event(order, state, action, at, kind, actor, **fields)


def pool(version=2):
    order, state = current() if version == 2 else fixture()
    state["workers"].append(dict(id="three", skills=["work"], free=0))
    state["actions"][0]["writes"] = ["x"]
    required = ["b", "independent", "other-write"]
    order["goals"].append(dict(order["goals"][0], id="other", project="q",
                               required=required, accept="audit"))
    state["actions"].extend([point("b", writes=["x"]), point("independent"),
                             point("other-write", writes=["z"]),
                             point("audit", after=required, review=required)])
    return order, state


def proposed(report):
    return {r["action"]: r["worker"] for r in report["schedule"]["assignments"]}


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
        event(order, state, "a", 1, "done")
        event(order, state, "a", 2, "reset")
        event(order, state, "a", 3, "done", "two")
        event(order, state, "verify", 4, "done")
        result = coordinate(order, state)
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual([s["code"] for s in result["signals"]], ["invalid_review"])

    def test_inconsistent_receipts_require_reconciliation(self):
        for kind in ("failed", "refused", "uncertain", "start", "done"):
            order, state = fixture()
            event(order, state, "a", 1, kind)
            event(order, state, "a", 2, "done", "two")
            self.assertIn("a", coordinate(order, state)["schedule"]["holds"])
            event(order, state, "a", 3, "reset")
            event(order, state, "a", 4, "done", "two")
            self.assertIn("a", coordinate(order, state)["schedule"]["holds"])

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

    def test_reset_alone_does_not_release_worker_or_writes(self):
        for kind in ("failed", "uncertain", "refused"):
            with self.subTest(kind=kind):
                order, state = fixture()
                state["actions"][0].update(writes=["file"], seconds=[2, 10])
                state["actions"].extend([point("b", writes=["file"]), point("c")])
                order["goals"][0]["required"].extend(["b", "c"])
                state["workers"].append(dict(id="three", skills=["check"], free=0))
                state["actions"][1].update(after=["a", "b", "c"], review=["a", "b", "c"],
                                           skill="check")
                event(order, state, "a", 7, "start")
                failure = event(order, state, "a", 8, kind)
                plan = coordinate(order, state)["schedule"]
                self.assertEqual(plan["reservations"],
                                 [dict(action="a", worker="one", start=7, end=None)])
                self.assertEqual(plan["assignments"],
                                 [dict(action="c", worker="two", start=10, end=11)])
                failure["actor"] = "two"
                plan = coordinate(order, state)["schedule"]
                if kind == "refused":
                    self.assertEqual(plan["assignments"],
                                     [dict(action="c", worker="two", start=10, end=11)])
                else:
                    self.assertEqual({r["worker"] for r in plan["reservations"]}, {"one", "two"})
                    self.assertEqual(plan["assignments"], [])
                event(order, state, "a", 9, "reset")
                reset = coordinate(order, state)["schedule"]
                self.assertEqual(reset["reservations"], plan["reservations"])
                self.assertEqual(reset["assignments"], plan["assignments"])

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

    def test_conflicting_starts_retain_each_worker_after_reset(self):
        for second in ("a", "b"):
            with self.subTest(second=second):
                order, state = pool(version=1)
                if second == "b":
                    state["actions"][2]["writes"].append("z")
                event(order, state, "a", 5, "start")
                event(order, state, second, 6, "start", "two")
                event(order, state, second, 7, "start", "two")
                event(order, state, second, 8, "done", "two")
                event(order, state, "a", 9, "reset")
                report = coordinate(order, state)
                self.assertEqual([r["attempt"] for r in report["outstanding"]], ["e0", "e1", "e2"])
                self.assertEqual({r["worker"] for r in report["schedule"]["reservations"]},
                                 {"one", "two"})
                self.assertNotIn("b", proposed(report))
                if second == "b":
                    self.assertNotIn("other-write", proposed(report))
                self.assertEqual(proposed(report)["independent"], "three")

    def test_legacy_unidentified_late_completion_cannot_credit_a_retry(self):
        order, state = fixture()
        event(order, state, "a", 3, "start")
        event(order, state, "a", 4, "uncertain")
        event(order, state, "a", 5, "reset")
        event(order, state, "a", 6, "start")
        event(order, state, "a", 8, "done")
        event(order, state, "verify", 9, "done", "two")
        report = coordinate(order, state)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual([r["attempt"] for r in report["outstanding"]], ["e0", "e3"])
        self.assertNotIn("a", proposed(report))
        self.assertIn("a", report["schedule"]["holds"])

    def test_legacy_same_second_keeps_ambiguous_results_pending_in_both_orders(self):
        order, state = fixture()
        event(order, state, "a", 7, "start")
        event(order, state, "a", 7, "done")
        event(order, state, "verify", 8, "done", "two")
        first = coordinate(order, state)
        state["events"].reverse()
        self.assertEqual(first, coordinate(order, state))
        self.assertEqual(first["status"], "incomplete")
        self.assertEqual(len(first["outstanding"]), 1)

    def test_legacy_snapshots_restore_the_original_targets_and_per_action_credit(self):
        old_order, old_state = pool(version=1)
        event(old_order, old_state, "a", 3, "start")
        order, state = current(old_order, old_state)
        state["actions"][0]["writes"] = ["new"]
        report = coordinate(order, state)
        self.assertEqual(report["outstanding"][0]["writes"], ["x"])
        self.assertNotIn("b", proposed(report))
        self.assertIn("other-write", proposed(report))
        self.assertNotIn("one", proposed(report).values())
        self.assertEqual(report["gaps"], [])
        old_state["events"].clear()
        event(old_order, old_state, "a", 3, "done")
        event(old_order, old_state, "verify", 4, "done", "two")
        order, state = current(old_order, old_state)
        order["goals"].reverse()
        state["actions"][2]["next"] = "unrelated"
        self.assertEqual(coordinate(order, state)["goals"]["g"], "complete")
        state["actions"][0]["source"] = "revised"
        self.assertEqual(coordinate(order, state)["goals"]["g"], "incomplete")

    def test_legacy_changed_or_missing_definition_keeps_unknown_writes(self):
        order, state = pool(version=1)
        event(order, state, "a", 3, "start")
        for change in ("hint", "revision", "definition", "omitted"):
            with self.subTest(change=change):
                revised, snapshot = deepcopy((order, state))
                if change == "hint":
                    snapshot["actions"][3]["next"] = "changed"
                elif change == "revision":
                    revised["revision"] = snapshot["revision"] = "r2"
                elif change == "definition":
                    snapshot["actions"].pop(0)
                else:
                    revised["goals"].pop(0)
                    del snapshot["actions"][:2]
                report = coordinate(revised, snapshot)
                self.assertIsNone(report["outstanding"][0]["writes"])
                self.assertEqual(report["gaps"][0]["actor"], "one")
                self.assertEqual(set(proposed(report)), {"independent"})
                self.assertNotIn("one", proposed(report).values())

class AttemptTests(unittest.TestCase):
    def test_order_costs_hints_and_permission_preserve_quality_requirements(self):
        order, state = pool()
        record(order, state, "a", 1, "start", "first")
        record(order, state, "a", 2, "done", "first")
        record(order, state, "a", 3, "release", "first", outcome="done")
        record(order, state, "verify", 4, "start", "review", "two")
        record(order, state, "verify", 5, "done", "review", "two")
        record(order, state, "verify", 6, "release", "review", "two", outcome="done")
        original = basis(order, state)
        order["goals"].reverse()
        order["goals"][1]["deadline"] = 7
        state["actions"][0].update(seconds=[4, 9], permission="held", handoff=1)
        state["actions"][2].update(seconds=[3, 7], next="updated hint")
        self.assertEqual(original, basis(order, state))
        report = coordinate(order, state)
        self.assertEqual(report["goals"]["g"], "complete")
        self.assertEqual(report["completed"]["verify"]["attempt"], "review")
        self.assertEqual(report["scopes"]["verify"]["recipient"], "r")
        for change in ("source", "recipient", "revision", "target"):
            with self.subTest(change=change):
                revised, snapshot = deepcopy((order, state))
                if change == "source":
                    snapshot["actions"][0]["source"] = "new-policy"
                elif change == "recipient":
                    revised["goals"][1]["recipient"] = "another"
                elif change == "revision":
                    revised["revision"] = snapshot["revision"] = "r2"
                else:
                    snapshot["actions"][0]["writes"] = ["renamed"]
                report = coordinate(revised, snapshot)
                self.assertNotEqual(report["basis"]["verify"], original["verify"])
                self.assertEqual(report["goals"]["g"], "incomplete")
                self.assertEqual(report["outstanding"], [])

    def test_changed_plan_cannot_erase_real_occupancy_or_expand_it_to_a_new_target(self):
        order, state = pool()
        start = record(order, state, "a", 3, "start", "first")
        for change in ("priority", "cost", "deadline", "permission", "revision",
                       "target", "recipient", "removed", "worker"):
            with self.subTest(change=change):
                revised, snapshot = deepcopy((order, state))
                if change == "priority":
                    revised["goals"].reverse()
                elif change == "cost":
                    snapshot["actions"][2].update(seconds=[9, 12], next="edit")
                elif change == "deadline":
                    revised["goals"][1]["deadline"] = 15
                elif change == "permission":
                    snapshot["actions"][0]["permission"] = "held"
                elif change == "revision":
                    revised["revision"] = snapshot["revision"] = "r2"
                elif change == "target":
                    snapshot["actions"][0]["writes"] = ["z"]
                elif change == "recipient":
                    revised["goals"][0]["recipient"] = "new-reader"
                elif change == "removed":
                    revised["goals"].pop(0)
                    del snapshot["actions"][:2]
                else:
                    snapshot["workers"].pop(0)
                report = coordinate(revised, snapshot)
                self.assertEqual(report["outstanding"], [start])
                self.assertNotIn("b", proposed(report))
                self.assertNotIn("one", proposed(report).values())
                self.assertIn("other-write", proposed(report))
                self.assertIn("independent", proposed(report))

    def test_equal_timestamps_late_result_and_reset_target_the_exact_attempt(self):
        order, state = current()
        record(order, state, "a", 7, "start", "first")
        record(order, state, "a", 7, "uncertain", "first")
        record(order, state, "a", 7, "reset", "first")
        self.assertEqual(len(coordinate(order, state)["outstanding"]), 1)
        record(order, state, "a", 7, "release", "first")
        record(order, state, "a", 7, "start", "second")
        record(order, state, "a", 7, "done", "first")
        record(order, state, "a", 7, "reset", "first")
        pending = coordinate(order, state)
        self.assertFalse(pending["completed"])
        self.assertEqual([r["attempt"] for r in pending["outstanding"]], ["second"])
        record(order, state, "a", 7, "done", "second")
        record(order, state, "a", 7, "release", "second", outcome="done")
        state["events"].reverse()
        result = coordinate(order, state)
        self.assertEqual(result["completed"]["a"]["attempt"], "second")
        self.assertEqual(result["outstanding"], [])
        state["events"].append(state["events"][0].copy())
        self.assertEqual(coordinate(order, state), result)

    def test_release_needs_the_same_origin_terminal_outcome_and_both_stop_sources(self):
        order, state = pool()
        record(order, state, "a", 3, "start", "mine")
        record(order, state, "a", 4, "done", "mine")
        report = coordinate(order, state)
        self.assertIn("a", report["completed"])
        self.assertNotIn("b", proposed(report))
        release = record(order, state, "a", 5, "release", "mine", outcome="done")
        self.assertIn("b", proposed(coordinate(order, state)))
        for key in ("attempt", "action", "actor", "basis", "recipient", "revision", "outcome"):
            with self.subTest(key=key):
                snapshot = deepcopy(state)
                snapshot["events"][-1][key] = "stopped" if key == "outcome" else "other"
                self.assertNotIn("b", proposed(coordinate(order, snapshot)))
        for key in ("writer_stopped", "delivery_drained"):
            saved = release.pop(key)
            with self.assertRaises(Refusal):
                coordinate(order, state)
            release[key] = saved

    def test_disjoint_progress_after_one_of_two_conflicting_claims_is_released(self):
        order, state = pool()
        record(order, state, "a", 1, "start", "first")
        record(order, state, "b", 2, "start", "second", "two")
        record(order, state, "a", 3, "reset", "first")
        record(order, state, "b", 4, "reset", "second", "two")
        result = coordinate(order, state)
        self.assertEqual(len(result["outstanding"]), 2)
        self.assertEqual(proposed(result)["independent"], "three")
        record(order, state, "a", 5, "release", "first")
        result = coordinate(*json.loads(json.dumps([order, state])))
        self.assertEqual([r["attempt"] for r in result["outstanding"]], ["second"])
        self.assertNotIn("a", proposed(result))
        record(order, state, "b", 6, "release", "second", "two")
        result = coordinate(order, state)
        self.assertFalse(result["outstanding"])
        self.assertIn("a", proposed(result))

    def test_reset_and_confirmed_stop_keep_original_author_ineligible_for_review(self):
        order, state = current()
        record(order, state, "a", 1, "start", "first")
        record(order, state, "a", 2, "reset", "first")
        record(order, state, "a", 3, "release", "first")
        record(order, state, "a", 4, "start", "next", "two")
        record(order, state, "a", 5, "done", "next", "two")
        record(order, state, "a", 6, "release", "next", "two", outcome="done")
        record(order, state, "verify", 7, "start", "check")
        record(order, state, "verify", 8, "done", "check")
        report = coordinate(order, state)
        self.assertIn("invalid_review", {s["code"] for s in report["signals"]})
        self.assertEqual(report["status"], "incomplete")

    def test_interrupted_history_restricts_only_proven_intersections(self):
        order, state = pool()
        gap = dict(action="a", actor="one", writes=None, source="lost log")
        state["history"]["gaps"] = [gap]
        result = coordinate(order, state)
        self.assertEqual(result["gaps"], [gap])
        self.assertEqual(set(proposed(result)), {"independent"})
        self.assertNotIn("one", proposed(result).values())
        gap["writes"] = ["x"]
        self.assertIn("other-write", proposed(coordinate(order, state)))
        state["history"]["gaps"].clear()
        state["history"]["through"] = 1
        result = coordinate(order, state)
        self.assertIsNone(result["gaps"][0]["actor"])
        self.assertEqual(proposed(result), {})

    def test_invalid_coverage_and_cross_attempt_identity_hold(self):
        order, state = current()
        start = record(order, state, "a", 1, "start", "id")
        for changes in (dict(writes=["different"]), dict(sequence=True),
                        dict(attempt=""), dict(extra="value")):
            snapshot = deepcopy(state)
            snapshot["events"][0].update(changes)
            with self.assertRaises(Refusal):
                coordinate(order, snapshot)
        state["events"].append(dict(start, id="other", sequence=2))
        state["history"]["through"] = 2
        with self.assertRaises(Refusal):
            coordinate(order, state)

    def test_urgent_goal_cannot_dispatch_to_an_occupied_worker_or_target(self):
        order, state = pool()
        state["at"] = 11
        state["actions"][0]["seconds"] = [10, 12]
        record(order, state, "a", 10, "start", "first")
        order["goals"].reverse()
        report = coordinate(order, state)
        eligible = report["schedule"]["eligible"]
        self.assertNotIn("b", {a["action"] for a in eligible})
        self.assertNotIn("one", {a["worker"] for a in eligible})
        self.assertTrue({"independent", "other-write"} & {a["action"] for a in eligible})
        self.assertEqual(report["outstanding"][0]["writes"], ["x"])

    def test_migrated_legacy_occupancy_can_be_confirmed_stopped(self):
        old_order, old_state = pool(version=1)
        start = event(old_order, old_state, "a", 2, "start")
        event(old_order, old_state, "a", 3, "reset")
        order, state = current(old_order, old_state)
        self.assertNotIn("b", proposed(coordinate(order, state)))
        record(order, state, "a", 5, "release", start["id"], basis=start["basis"])
        result = coordinate(order, state)
        self.assertEqual(result["outstanding"], [])
        self.assertIn("a", proposed(result))

    def test_confirmed_late_effect_settles_the_original_without_reinstating_it(self):
        order, state = pool()
        record(order, state, "a", 1, "start", "first")
        record(order, state, "a", 2, "reset", "first")
        record(order, state, "a", 3, "done", "first")
        pending = coordinate(order, state)
        self.assertEqual(len(pending["outstanding"]), 1)
        self.assertNotIn("a", pending["completed"])
        record(order, state, "a", 4, "release", "first", outcome="done")
        report = coordinate(order, state)
        self.assertNotIn("a", report["completed"])
        self.assertEqual(report["outstanding"], [])

    def test_lost_legacy_start_is_not_a_completed_attempt(self):
        old_order, old_state = pool(version=1)
        event(old_order, old_state, "a", 3, "uncertain")
        old_state["actions"][0]["writes"] = ["z"]
        order, state = current(old_order, old_state)
        order["goals"].pop(0)
        del state["actions"][:2]
        result = coordinate(order, state)
        self.assertEqual(result["gaps"], [
            dict(action="a", actor="one", writes=None, source="observation")])
        self.assertEqual(set(proposed(result)), {"independent"})

    def test_replaced_input_retires_review_credit_until_a_fresh_review(self):
        order, state = current()
        state["at"] = 14
        record(order, state, "a", 1, "start", "a1")
        record(order, state, "a", 2, "done", "a1")
        record(order, state, "a", 3, "release", "a1", outcome="done")
        record(order, state, "verify", 4, "start", "v1", "two")
        record(order, state, "verify", 5, "done", "v1", "two")
        self.assertEqual(coordinate(order, state)["status"], "complete")
        record(order, state, "a", 6, "reset", "a1")
        record(order, state, "a", 7, "start", "a2")
        record(order, state, "a", 8, "done", "a2")
        record(order, state, "a", 9, "release", "a2", outcome="done")
        record(order, state, "verify", 10, "done", "v1", "two")
        stale = coordinate(order, state)
        self.assertEqual(stale["status"], "incomplete")
        self.assertNotIn("verify", stale["completed"])
        self.assertEqual([e["attempt"] for e in stale["outstanding"]], ["v1"])
        self.assertNotIn("verify", proposed(stale))
        record(order, state, "verify", 11, "release", "v1", "two", outcome="done")
        self.assertIn("verify", proposed(coordinate(order, state)))
        record(order, state, "verify", 12, "start", "v2", "two")
        record(order, state, "verify", 13, "done", "v2", "two")
        fresh = coordinate(order, state)
        self.assertEqual(fresh["status"], "complete")
        self.assertEqual(fresh["completed"]["verify"]["attempt"], "v2")

    def test_reset_of_a_migrated_attempt_requires_its_original_basis(self):
        order, state = fixture()
        start = event(order, state, "a", 1, "start")
        event(order, state, "a", 2, "done")
        event(order, state, "verify", 3, "done", "two")
        order, state = current(order, state)
        self.assertEqual(coordinate(order, state)["status"], "complete")
        incorrect = deepcopy(state)
        record(order, incorrect, "a", 4, "reset", start["id"])
        self.assertEqual(coordinate(order, incorrect)["status"], "complete")
        record(order, state, "a", 4, "reset", start["id"], basis=start["basis"])
        record(order, state, "a", 5, "release", start["id"], basis=start["basis"], outcome="done")
        report = coordinate(order, state)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["completed"], {})
        self.assertEqual(report["outstanding"], [])
        self.assertIn("a", proposed(report))

    def test_reset_does_not_connect_another_workers_missing_start_to_a_released_attempt(self):
        order, state = pool(version=1)
        start = event(order, state, "a", 1, "start")
        event(order, state, "a", 2, "reset")
        event(order, state, "a", 3, "uncertain", "two")
        order, state = current(order, state)
        record(order, state, "a", 4, "release", start["id"], basis=start["basis"])
        report = coordinate(order, state)
        self.assertEqual(report["gaps"], [
            dict(action="a", actor="two", writes=["x"], source="observation")])
        self.assertEqual(report["outstanding"], [])
        self.assertNotIn("two", proposed(report).values())
        self.assertNotIn("b", proposed(report))
        self.assertIn("other-write", proposed(report))

    def test_legacy_retry_after_an_unidentified_result_requires_distinct_provenance(self):
        for actor in ("one", "two"):
            order, state = pool(version=1)
            event(order, state, "a", 1, "done")
            event(order, state, "a", 2, "reset")
            event(order, state, "a", 3, "start", actor)
            event(order, state, "a", 4, "done", actor)
            event(order, state, "verify", 5, "done", "two" if actor == "one" else "three")
            for candidate in ((order, state), current(order, state)):
                with self.subTest(actor=actor, version=candidate[0]["version"]):
                    report = coordinate(*candidate)
                    self.assertEqual(report["goals"]["g"],
                                     "incomplete" if actor == "one" else "complete")
                    self.assertEqual([e["attempt"] for e in report["outstanding"]], ["e2"])

    def test_external_claims_affect_selection_without_fabricating_history(self):
        from dataclasses import replace

        from graphvon.claims import Claim
        from graphvon.delivery import _coordinate

        order, state = current()
        state["workers"].append(dict(id="three", skills=["check"], free=0))
        state["actions"][0]["writes"] = ["x"]
        state["actions"][1]["skill"] = "check"
        original = deepcopy((order, state))
        first = coordinate(order, state)
        self.assertEqual(proposed(first)["a"], "one")
        other = Claim("private-attempt", "private-project", "a", "one", ("private-target",),
                      "private-recipient", "private-intent", basis="private-basis")
        occupied = _coordinate(order, state, occupied=(other,))
        self.assertEqual(proposed(occupied)["a"], "two")
        self.assertNotIn("private-", json.dumps(occupied))
        self.assertEqual(occupied["schedule"]["observed"]["events"], [])
        self.assertEqual(occupied["schedule"]["reservations"], [])
        self.assertEqual(occupied["outstanding"], [])
        self.assertEqual(occupied["gaps"], [])
        free = replace(other, worker="private-worker")
        self.assertEqual(first, _coordinate(order, state, occupied=(free,)))
        for conflict in (replace(free, project="p"), replace(free, targets=("x",))):
            blocked = _coordinate(order, state, occupied=(conflict,))
            self.assertNotIn("a", proposed(blocked))
            self.assertNotIn("private-", json.dumps(blocked))
        self.assertEqual((order, state), original)
        self.assertEqual(first, coordinate(order, state))
