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


def specialist():
    order, state = pair()
    state["workers"] = [
        dict(id="one", skills=["work", "special"], free=0),
        dict(id="two", skills=["work"], free=0),
        dict(id="three", skills=["review"], free=0),
    ]
    state["actions"][0]["seconds"] = [4, 6]
    state["actions"][2].update(skill="special", seconds=[3, 5])
    for i in [1, 3]:
        state["actions"][i]["skill"] = "review"
    return order, state


def uncertain_gap():
    order, state = specialist()
    state["actions"].append(point("input", skill="input", seconds=[2, 2]))
    state["workers"][1]["skills"] = ["input"]
    state["actions"][0].update(skill="special", after=["input"], seconds=[2, 2])
    state["actions"][2]["seconds"] = [1, 8]
    return order, state


def enumerate_acceptance(order, state):
    """Independent oracle for small permission-granted snapshots without history."""
    from itertools import permutations, product

    rows = {row["id"]: row for row in state["actions"]}
    free = {worker["id"]: worker["free"] for worker in state["workers"]}
    skilled = [[w["id"] for w in state["workers"] if row["skill"] in w["skills"]]
               for row in rows.values()]
    best = None
    for workers in product(*skilled):
        actor = dict(zip(rows, workers))
        if any(actor[key] == actor[p] for key, row in rows.items() for p in row["review"]):
            continue
        for order_of_work in permutations(rows):
            if any(order_of_work.index(p) > order_of_work.index(key)
                   for key, row in rows.items() for p in row["after"] + row["review"]):
                continue
            times = []
            for case in (1, 0):
                finishes, ready, writes = {}, free.copy(), {}
                for key in order_of_work:
                    row, worker = rows[key], actor[key]
                    begin = max([state["at"], ready[worker],
                                 *(finishes[p] for p in row["after"] + row["review"]),
                                 *(writes.get(w, 0) for w in row["writes"])])
                    end = begin + row["handoff"] + row["seconds"][case]
                    finishes[key] = ready[worker] = end
                    for target in row["writes"]:
                        writes[target] = end
                times.append([finishes[g["accept"]] for g in order["goals"]])
            score = list(zip(*times))
            if best is None or score < best:
                best = score
    return {g["id"]: [short, long] for g, (long, short) in zip(order["goals"], best)}


class AcceptanceComparisons(unittest.TestCase):
    def test_scarce_specialist_can_serve_both_outcomes_earlier(self):
        order, state = specialist()
        plan = coordinate(order, state)["schedule"]
        policies = plan["comparisons"]
        self.assertEqual(policies["serial"]["eta"], {"g": [15, 18], "h": [19, 25]})
        self.assertEqual(policies["current"]["eta"], {"g": [15, 18], "h": [18, 23]})
        self.assertEqual(plan["eta"], {"g": [15, 18], "h": [16, 20]})
        self.assertEqual(proposed(plan)["a"]["worker"], "two")
        self.assertEqual(proposed(plan)["b"]["start"], 10)
        self.assertEqual(plan["eta"], enumerate_acceptance(order, state))
        self.assertTrue(plan["search"]["complete"])

    def test_short_gap_would_delay_the_first_recipient_in_the_long_case(self):
        order, state = uncertain_gap()
        order["goals"][0]["deadline"] = 16
        plan = coordinate(order, state)["schedule"]
        self.assertEqual(plan["eta"], enumerate_acceptance(order, state))
        self.assertEqual(plan["comparisons"]["current"]["eta"], {"g": [15, 22], "h": [12, 20]})
        self.assertEqual(plan["eta"], {"g": [15, 16], "h": [16, 24]})
        self.assertEqual(plan["missed"], [])
        self.assertEqual(plan["comparisons"]["proposed"]["idle_eligible_seconds"], [2, 2])
        self.assertEqual([a["action"] for a in plan["available"]], ["input", "b"])
        self.assertEqual([a["action"] for a in plan["eligible"]], ["input"])
        self.assertIn("long duration", plan["deferred"][0]["reason"])
        self.assertIn("long duration", plan["idle"]["one"][0])
        # A revised observation can make the earlier gap useful.
        state["actions"][2]["seconds"] = [1, 1]
        state["actions"][3]["seconds"] = [1, 1]
        revised = coordinate(order, state)["schedule"]
        self.assertEqual(revised["eta"], {"g": [15, 16], "h": [12, 12]})
        self.assertEqual(proposed(revised)["b"]["start"], 10)

    def test_preserve_a_reviewer_across_multiple_authors(self):
        order, state = fixture()
        state["workers"][0]["skills"].append("check")
        state["workers"][1]["skills"].extend(["check", "special"])
        state["workers"].append(dict(id="three", skills=["work"], free=0))
        state["actions"][0].update(seconds=[3, 6], handoff=1)
        state["actions"].append(point("b", skill="special"))
        state["actions"][1].update(after=["a", "b"], review=["a", "b"], skill="check")
        order["goals"][0]["required"].append("b")
        plan = coordinate(order, state)["schedule"]
        self.assertIsNone(plan["comparisons"]["current"]["eta"]["g"])
        self.assertEqual(plan["eta"], enumerate_acceptance(order, state))
        self.assertEqual(plan["eta"]["g"], [15, 19])
        self.assertEqual(proposed(plan)["verify"]["worker"], "one")
        self.assertTrue(any("independent" in d["reason"] for d in plan["deferred"]))

    def test_permission_wait_still_preserves_the_last_independent_reviewer(self):
        order, state = fixture()
        state["workers"][0]["skills"].append("check")
        state["workers"][1]["free"] = 11
        state["actions"][1].update(skill="check", permission="held")
        plan = coordinate(order, state)["schedule"]
        self.assertEqual(proposed(plan)["a"]["worker"], "two")
        self.assertEqual(plan["comparisons"]["current"]["assignments"][0]["worker"], "two")
        self.assertIn("independent", plan["idle"]["one"][0])
        state["actions"][1]["permission"] = "granted"
        self.assertEqual(coordinate(order, state)["schedule"]["eta"]["g"], [13, 15])

    def test_wait_for_an_occupied_author_instead_of_consuming_the_only_reviewer(self):
        from unittest.mock import patch
        from test_delivery import current, record

        order, state = current(*pair())
        state["workers"][0]["skills"].append("check")
        state["actions"][1]["skill"] = "check"
        state["workers"].append(dict(id="three", skills=["neighbor"], free=0))
        state["actions"].append(point("unrelated", skill="neighbor"))
        state["actions"][3].update(after=["b", "unrelated"], review=["b", "unrelated"])
        order["goals"][1]["required"].append("unrelated")
        record(order, state, "b", 4, "start", "occupied", "two")

        plan = coordinate(order, state)["schedule"]
        current_policy = plan["comparisons"]["current"]
        self.assertEqual(proposed(current_policy)["a"]["worker"], "one")
        self.assertEqual(current_policy["lost_reviews"], ["verify"])
        self.assertEqual(plan["comparisons"]["proposed"]["lost_reviews"], [])
        self.assertEqual(plan["blockers"]["a"]["owner"], "o")
        self.assertIn("verify", plan["holds"]["a"])
        self.assertIn("independent", plan["idle"]["one"][0])
        self.assertTrue(plan["search"]["enumerated"])
        self.assertFalse(plan["search"]["complete"])
        self.assertIsNone(plan["eta"]["g"])
        with patch("graphvon.priorities._SEARCH_LIMIT", 0):
            bounded = coordinate(order, state)["schedule"]
        for result in (plan, bounded):
            self.assertNotIn("a", proposed(result))
            self.assertEqual([slot["action"] for slot in result["available"]], ["unrelated"])
            self.assertEqual(result["eligible"], result["available"])

        # Acceptance of b alone cannot free its author.
        state["at"] = 11
        record(order, state, "b", 11, "done", "occupied", "two")
        self.assertNotIn("a", proposed(coordinate(order, state)["schedule"]))
        state["at"] = 12
        record(order, state, "b", 12, "release", "occupied", "two", outcome="done")
        retry = coordinate(order, state)["schedule"]
        self.assertEqual(proposed(retry)["a"]["worker"], "two")
        self.assertEqual(proposed(retry)["a"]["start"], 12)
        self.assertEqual(proposed(retry)["verify"]["worker"], "one")
        for key, actor, start in [("a", "two", 12), ("verify", "one", 14)]:
            record(order, state, key, start, "start", key, actor)
            record(order, state, key, start + 1, "done", key, actor)
            record(order, state, key, start + 2, "release", key, actor, outcome="done")
        state["at"] = 16
        self.assertEqual(coordinate(order, state)["goals"]["g"], "complete")

    def test_shared_cost_once_and_deterministic_with_competing_writes(self):
        order, state = pair()
        order["goals"][1]["project"] = "p"
        state["actions"].append(point("shared", handoff=2, seconds=[2, 3]))
        for i in [0, 2]:
            state["actions"][i].update(after=["shared"], writes=["ledger"])
        for _ in range(2):
            plan = coordinate(order, state)["schedule"]
            self.assertEqual(plan["eta"], enumerate_acceptance(order, state))
            self.assertEqual(plan["cost"], {"work_seconds": [6, 11], "handoff_seconds": 2})
            self.assertEqual(plan["comparisons"]["proposed"]["worker_seconds"], [8, 13])
            state["workers"].reverse()
            state["actions"].reverse()
            self.assertEqual(plan, coordinate(order, state)["schedule"])
            order["goals"].reverse()

    def test_blocked_goal_keeps_owner_and_independent_work_can_return(self):
        order, state = pair()
        for i in [0, 2]:
            state["actions"][i]["writes"] = ["ledger"]
        state["actions"][1]["permission"] = "held"
        plan = coordinate(order, state)["schedule"]
        self.assertEqual(plan["blockers"]["verify"]["owner"], "o")
        self.assertEqual(plan["permissions"]["verify"], "held")
        self.assertEqual([item["action"] for item in plan["eligible"]], ["b"])
        self.assertIsNone(plan["eta"]["g"])
        state["actions"][1]["permission"] = "granted"
        returned = coordinate(order, state)["schedule"]
        self.assertEqual([item["action"] for item in returned["eligible"]], ["a"])
        state["actions"][2]["writes"] = ["other"]
        event(order, state, "a", 9, "failed")
        failed = coordinate(order, state)["schedule"]
        self.assertIn("a", failed["blockers"])
        self.assertNotIn("a", proposed(failed))
        self.assertEqual([item["action"] for item in failed["eligible"]], ["b"])

    def test_projected_slots_require_real_release_and_no_duplicate_review(self):
        order, state = pair()
        state["actions"][0].update(writes=["ledger"], seconds=[3, 8])
        state["actions"][2]["writes"] = ["ledger"]
        event(order, state, "a", 9, "start")
        plan = coordinate(order, state)["schedule"]
        self.assertEqual(plan["available"], [])
        self.assertEqual(plan["eligible"], [])
        self.assertEqual(plan["conditional"], {"b": ["a"], "verify": ["a"], "confirm": ["a"]})
        order, state = fixture()
        event(order, state, "a", 9, "done")
        event(order, state, "verify", 10, "start", "two")
        self.assertEqual(coordinate(order, state)["schedule"]["assignments"], [])

    def test_unmatched_reservation_protects_original_writes_and_unrelated_workers(self):
        from graphvon.priorities import schedule

        order, state = pair()
        state["actions"][0]["writes"] = ["original"]
        state.update(completed={}, held={}, active={}, conflicting_starts={}, authors={})
        for targets in [["original"], None]:
            state["reservations"] = [
                dict(action="removed", actor="one", at=3, writes=targets, attempt="prior")]
            plan = schedule(order, state)
            self.assertNotIn("a", proposed(plan))
            self.assertEqual(plan["eligible"], [dict(action="b", worker="two", start=10, end=11)])
            self.assertIsNone(plan["reservations"][0]["end"])
            self.assertIsNone(plan["eta"]["g"])

    def test_large_search_reports_both_bounds_and_its_limit(self):
        order, state = uncertain_gap()
        for i in range(6):
            key = f"other-{i}"
            state["actions"].append(point(key, after=["b"], skill="input"))
            state["actions"][3]["after"].append(key)
        plan = coordinate(order, state)["schedule"]
        self.assertFalse(plan["search"]["complete"])
        self.assertIn("Incomplete", plan["search"]["limit"])
        self.assertEqual(plan["search"]["lower_bound"]["g"], [15, 16])
        self.assertEqual(plan["eta"]["g"], [15, 16])
        self.assertEqual(plan["comparisons"]["current"]["eta"]["g"], [15, 22])
        self.assertEqual(len(plan["assignments"]), len(state["actions"]))

    def test_exhausted_state_budget_retains_a_feasible_incumbent(self):
        from unittest.mock import patch

        order, state = specialist()
        with patch("graphvon.priorities._SEARCH_LIMIT", 1):
            plan = coordinate(order, state)["schedule"]
        self.assertFalse(plan["search"]["complete"])
        self.assertEqual(plan["search"]["states"], 1)
        self.assertEqual(plan["eta"]["h"], [16, 20])
        self.assertLess(plan["eta"]["h"][1], plan["comparisons"]["current"]["eta"]["h"][1])


class ObservedCosts(unittest.TestCase):
    def test_reconcile_elapsed_and_report_only_supplied_handoff_and_idle(self):
        from graphvon.contracts import Refusal
        from graphvon.priorities import compare

        order, state = fixture()
        state["actions"][0]["handoff"] = 1
        before = coordinate(order, state)
        event(order, state, "a", 10, "start")
        event(order, state, "a", 14, "done")
        event(order, state, "verify", 15, "start", "two")
        event(order, state, "verify", 16, "done", "two")
        state["at"] = 16
        after = coordinate(order, state)
        result = compare(before, after)
        self.assertTrue(result["comparable"])
        self.assertEqual(result["predicted"]["eta"]["g"], [13, 15])
        self.assertEqual(result["observed"]["acceptance"]["g"], 16)
        self.assertEqual(result["recalculated_eta"]["g"], [16, 16])
        self.assertEqual(result["predicted"]["worker_seconds"], [3, 5])
        self.assertEqual(result["observed"]["worker_seconds"], 5)
        self.assertIsNone(result["observed"]["idle_eligible_seconds"])
        self.assertIsNone(result["observed"]["handoff_seconds"])
        measured = dict(source="run", start=10, end=16, idle_eligible_seconds=1, handoff_seconds=2)
        partial = compare(before, after, measurements={
            "source": "run", "start": 10, "end": 16, "handoff_seconds": 2})
        self.assertIsNone(partial["observed"]["idle_eligible_seconds"])
        confirmed = compare(before, after, measurements=measured)
        self.assertEqual(confirmed["observed"]["handoff_seconds"], 2)
        self.assertEqual(confirmed["observed"]["idle_eligible_seconds"], 1)
        self.assertEqual(confirmed["predicted"]["handoff_seconds"], 1)
        for invalid in (dict(measured, end=17), dict(measured, source=""),
                        dict(measured, idle_eligible_seconds=True)):
            with self.assertRaises(Refusal):
                compare(before, after, measurements=invalid)

    def test_missing_start_and_changed_history_do_not_claim_improvement(self):
        from graphvon.priorities import compare

        order, state = fixture()
        before = coordinate(order, state)
        event(order, state, "a", 11, "done")
        state["at"] = 11
        partial = coordinate(order, state)
        self.assertIsNone(compare(before, partial)["observed"]["worker_seconds"])
        self.assertIsNone(partial["schedule"]["observed"]["by_action"]["a"]["attempts"])
        state["events"].clear()
        self.assertFalse(compare(partial, coordinate(order, state))["comparable"])
        state["actions"][0]["handoff"] = 2
        self.assertFalse(compare(before, coordinate(order, state))["comparable"])

    def test_legacy_results_cannot_measure_an_ambiguous_second_attempt(self):
        order, state = fixture()
        for start in (1, 4):
            event(order, state, "a", start, "start")
            event(order, state, "a", start + 1, "done")
            if start == 1:
                event(order, state, "a", 3, "reset")
        costs = coordinate(order, state)["schedule"]["observed"]["by_action"]
        self.assertIsNone(costs["a"]["worker_seconds"])

    def test_missing_review_history_is_not_an_observed_zero(self):
        from graphvon.priorities import compare
        from test_delivery import current, record

        order, state = current()
        before = coordinate(order, state)
        for action, actor, at in (("a", "one", 10), ("verify", "two", 12)):
            record(order, state, action, at, "start", action, actor)
            record(order, state, action, at + 1, "done", action, actor)
            record(order, state, action, at + 1, "release", action, actor, outcome="done")
        state["at"] = 16

        def check(expected):
            result = compare(before, coordinate(order, state))
            self.assertTrue(result["comparable"])
            self.assertEqual(result["observed"]["repeat_checks"], expected)
            self.assertEqual(result["observed"]["worker_seconds"], 2)

        check(0)
        for action, expected in (("a", 0), ("verify", None)):
            with self.subTest(action=action):
                state["history"]["gaps"] = [
                    dict(action=action, actor="two", writes=[], source="partial log")]
                check(expected)
        state["history"]["gaps"].clear()
        # Drop a real retry from the observations, retaining the source watermark.
        record(order, state, "verify", 14, "reset", "verify", "two")
        record(order, state, "verify", 15, "start", "retry", "two")
        record(order, state, "verify", 16, "done", "retry", "two")
        self.assertEqual(compare(before, coordinate(order, state))["observed"]["repeat_checks"], 1)
        del state["events"][-3:]
        check(None)

    def test_saved_counts_without_review_flags_respect_history_gaps(self):
        from graphvon.learning import measure
        from graphvon.priorities import compare
        from test_delivery import current

        order, state = current()

        def saved():
            report = coordinate(order, state)
            # Older reports counted visible starts even when the log had a gap.
            for row in report["schedule"]["observed"]["by_action"].values():
                row.pop("review", None)
                row.update(attempts=0, repeat_checks=0)
            return report

        before = saved()
        state["at"] = 11
        for action, expected in (("verify", None), ("a", None), ("neighbor", 0)):
            with self.subTest(action=action):
                state["history"]["gaps"] = [
                    dict(action=action, actor="two", writes=[], source="partial log")]
                after = saved()
                self.assertEqual(compare(before, after)["observed"]["repeat_checks"], expected)
                self.assertEqual(measure(after, "g", started_at=10)["repeat_work"], expected)

    def test_repeated_checks_across_reset_use_distinct_observed_attempts(self):
        from graphvon.priorities import compare

        from test_delivery import current, record

        order, state = current()
        record(order, state, "a", 4, "start", "prepare")
        record(order, state, "a", 5, "done", "prepare")
        record(order, state, "a", 6, "release", "prepare", outcome="done")
        record(order, state, "verify", 7, "start", "first", "two")
        record(order, state, "verify", 8, "done", "first", "two")
        record(order, state, "verify", 8, "release", "first", "two", outcome="done")
        record(order, state, "verify", 9, "reset", "first", "two")
        before = coordinate(order, state)
        record(order, state, "verify", 10, "start", "again", "two")
        record(order, state, "verify", 11, "done", "again", "two")
        state["at"] = 11
        result = compare(before, coordinate(order, state))
        self.assertEqual(result["predicted"]["repeat_checks"], 1)
        self.assertEqual(result["observed"]["repeat_checks"], 1)
        self.assertEqual(result["observed"]["worker_seconds"], 1)
