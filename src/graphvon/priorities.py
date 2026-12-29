"""Compare proposals for a reconciled snapshot without issuing assignments."""

from collections import defaultdict
from graphlib import TopologicalSorter

from .contracts import Refusal
from .evidence_contracts import fields, string


_SEARCH_LIMIT = 30000
_ACTION_LIMIT = 8
_CASES = (0, 1)


def _priorities(goals, actions, sequence, case):
    """Propagate the earliest recipient's priority and remaining path length."""
    rank, length = {}, defaultdict(int)
    for index, goal in enumerate(goals):
        for key in [goal["accept"], *goal["required"]]:
            rank.setdefault(key, index)
    for key in reversed(sequence):
        if key not in actions:
            continue
        row = actions[key]
        length[key] += row["seconds"][case] + row["handoff"]
        for parent in row["after"]:
            if parent not in rank or rank[parent] > rank[key]:
                rank[parent] = rank[key]
                length[parent] = length[key]
            elif rank[parent] == rank[key]:
                length[parent] = max(length[parent], length[key])
    return sorted(actions, key=lambda key: (rank[key], -length[key], key)), rank


def _resources(row, worker):
    return [("worker", worker), *(("write", name) for name in row["writes"])]


def _finish(row, start):
    return tuple(start[i] + row["seconds"][i] + row["handoff"] for i in _CASES)


def _latest(times):
    return tuple(max(values) for values in zip(*times))


def _acceptance(goals, ends):
    result = {}
    for goal in goals:
        keys = [goal["accept"], *goal["required"]]
        result[goal["id"]] = (list(_latest(ends[k] for k in keys))
                              if all(k in ends for k in keys) else None)
    return result


class _Problem:
    """Shared inputs for every policy, including the original active resources."""

    def __init__(self, order, state):
        self.now = state["at"]
        self.goals = order["goals"]
        self.rows = {row["id"]: row for row in state["actions"]}
        self.sequence = list(TopologicalSorter(
            {k: row["after"] for k, row in self.rows.items()}).static_order())
        self.order, self.rank = _priorities(self.goals, self.rows, self.sequence, 0)
        self.free = {w["id"]: max(self.now, w["free"]) for w in state["workers"]}
        self.holds = state["held"].copy()
        self.ends = {k: (e["at"], e["at"]) for k, e in state["completed"].items()}
        self.accepted = _acceptance(self.goals, self.ends)
        self.busy = {}
        self.reservations = []
        frozen = set()
        unknown_writes = False
        # Reconciliation holds unreleased attempts for their original action.
        # A credited result may still occupy a worker or writes.
        for event in state.get("reservations", []):
            key, worker = event["action"], event["actor"]
            self.reservations.append(dict(action=key, worker=worker, start=event["at"], end=None))
            frozen.add(("worker", worker))
            if event["writes"] is None:
                unknown_writes = True
            else:
                frozen.update(("write", name) for name in event["writes"])

        for key, event in sorted(state["active"].items()):
            row, worker = self.rows[key], event["actor"]
            resources = _resources(row, worker)
            low, high = _finish(row, (event["at"], event["at"]))
            if high <= self.now or key in self.holds:
                frozen.update(resources)
                self.holds.setdefault(key, "Check the active effect before releasing resources.")
                end = None
            else:
                end = [max(self.now + 1, low), high]
                self.ends[key] = end
                for resource in resources:
                    self.busy[resource] = end
            self.reservations.append(dict(action=key, worker=worker, start=event["at"], end=end))
            for actor, start in sorted(state["conflicting_starts"].get(key, {}).items()):
                frozen.update(_resources(row, actor))
                self.reservations.append(dict(action=key, worker=actor,
                                              start=start["at"], end=None))

        skilled = defaultdict(set)
        for worker in state["workers"]:
            for skill in worker["skills"]:
                skilled[skill].add(worker["id"])
        self.workers = {}
        self.reviewed_by = defaultdict(list)
        self.reviewers = {}
        for key in self.order:
            row = self.rows[key]
            if key in self.ends or key in state["active"]:
                continue
            candidates = skilled[row["skill"]].copy()
            for parent in row["review"]:
                candidates.difference_update(state["authors"].get(parent, ()))
                if parent in state["active"]:
                    candidates.discard(state["active"][parent]["actor"])
                self.reviewed_by[parent].append(key)
            # A temporary permission wait does not retire a review obligation.
            if row["review"]:
                self.reviewers[key] = candidates
            if key in self.holds:
                continue
            missing = sorted(p for p in row["after"] if p in self.holds or p not in self.rows)
            if missing:
                self.holds[key] = f"Resolve prerequisite {missing[0]} before scheduling."
                continue
            workers = sorted(w for w in candidates if not frozen.intersection(_resources(row, w)))
            if unknown_writes and row["writes"]:
                self.holds[key] = "Recover the original write targets or confirm release."
            elif not workers:
                self.holds[key] = "Check skill, reviewer independence and outstanding reservations."
            else:
                self.workers[key] = workers

    def bounds(self):
        """Relax permission, resource contention and independent review."""
        ends = self.ends.copy()
        unknown = {r["action"] for r in self.reservations if r["end"] is None}
        for key in self.sequence:
            if key in ends or key in unknown or key not in self.rows:
                continue
            row = self.rows[key]
            if all(p in ends for p in row["after"]):
                ready = _latest([(self.now, self.now), *(ends[p] for p in row["after"])])
                ends[key] = _finish(row, ready)
        return _acceptance(self.goals, ends)

    def remaining_reviewers(self, key, assigned):
        authors = {assigned[p] for p in self.rows[key]["review"] if p in assigned}
        return self.reviewers[key] - authors

    def protected_review(self, key, worker, assigned):
        # A temporarily occupied author may return. Authorship permanently
        # disqualifies this worker from reviewing the same action.
        return next((r for r in self.reviewed_by[key]
                     if self.remaining_reviewers(r, assigned) == {worker}), None)

    def choices(self, key, assigned, *, preserve=True):
        workers = self.workers[key]
        if key in self.reviewers:
            reviewers = self.remaining_reviewers(key, assigned)
            workers = [w for w in workers if w in reviewers]
        if preserve:
            workers = [w for w in workers if not self.protected_review(key, w, assigned)]
        return workers


def _gap(calendar, resources, start, duration):
    for left, right in sorted(slot for resource in resources for slot in calendar[resource]):
        if start + duration <= left:
            break
        start = max(start, right)
    return start


def _greedy(problem, case, *, scarce=False, preserve=True):
    """Use short gaps, or reserve by the long case and skill demand."""
    sequence = problem.order
    if case:
        # Keep feasible recipients ahead of work on a temporarily blocked path.
        goals = sorted(problem.goals, key=lambda g: g["accept"] in problem.holds)
        sequence, _ = _priorities(goals, problem.rows, problem.sequence, case)
    calendar = defaultdict(list)
    for resource, end in problem.busy.items():
        calendar[resource].append((problem.now, end[case]))
    demand = defaultdict(int)
    if scarce:
        for workers in problem.workers.values():
            if len(workers) == 1:
                demand[workers[0]] += 1

    ends = {k: end[case] for k, end in problem.ends.items()}
    assigned, slots = {}, []
    for key in sequence:
        row = problem.rows[key]
        if key not in problem.workers or any(p not in ends for p in row["after"]):
            continue
        ready = max([problem.now, *(ends[p] for p in row["after"])])
        duration = row["seconds"][case] + row["handoff"]
        choices = []
        for worker in problem.choices(key, assigned, preserve=preserve):
            start = _gap(calendar, _resources(row, worker),
                         max(ready, problem.free[worker]), duration)
            last_reviewer = bool(problem.protected_review(key, worker, assigned))
            choices.append((last_reviewer, demand[worker], start, worker))
        if not choices:
            continue
        _, _, start, worker = min(choices)
        assigned[key] = worker
        ends[key] = start + duration
        for resource in _resources(row, worker):
            calendar[resource].append((start, ends[key]))
        slots.append((start, key, worker))
    return {key: worker for _, key, worker in sorted(slots)}


class _Plan:
    """Replay a dependency and resource order at both duration endpoints."""

    def __init__(self, problem, assigned, *, serial=False):
        self.assigned = assigned
        self.ends = problem.ends.copy()
        self.starts = {}
        busy = problem.busy.copy()
        last = _latest([(problem.now, problem.now), *busy.values()]) if serial else (0, 0)
        for key, worker in assigned.items():
            row, free = problem.rows[key], problem.free[worker]
            resources = _resources(row, worker)
            self.starts[key] = _latest([last, (free, free), *(self.ends[p] for p in row["after"]),
                                        *(busy[r] for r in resources if r in busy)])
            self.ends[key] = _finish(row, self.starts[key])
            for resource in resources:
                busy[resource] = self.ends[key]
            if serial:
                last = self.ends[key]
        self.eta = _acceptance(problem.goals, self.ends)
        # Consider utilization only after every recipient's two times have tied.
        self.score = (tuple((end[1], end[0]) if end else (float("inf"),) * 2
                            for end in self.eta.values()),
                      -len(assigned), sum(sum(self.ends[k]) for k in assigned))

    def assignments(self, case):
        slots = [dict(action=k, worker=w, start=self.starts[k][case], end=self.ends[k][case])
                 for k, w in self.assigned.items()]
        return sorted(slots, key=lambda item: (item["start"], item["action"]))


def _search(problem):
    """Enumerate feasible orders with fixed worker choices up to a disclosed limit."""
    best, selected = None, None
    for name, choices in [("short", _greedy(problem, 0)), ("long", _greedy(problem, 1)),
                          ("scarce", _greedy(problem, 1, scarce=True))]:
        priority = {k: choices[k] for k in problem.order if k in choices}
        for label, order in [(name, choices), (f"{name} without gaps", priority)]:
            trial = _Plan(problem, order)
            if best is None or trial.score < best.score:
                best, selected = trial, label

    visited, alternatives = 0, 0
    assigned = {}

    def visit():
        nonlocal visited, alternatives, best, selected
        advanced = False
        for key in problem.workers:
            if key in assigned or any(p not in problem.ends and p not in assigned
                                      for p in problem.rows[key]["after"]):
                continue
            for worker in problem.choices(key, assigned):
                if visited >= _SEARCH_LIMIT:
                    return False
                visited += 1
                advanced = True
                assigned[key] = worker
                if not visit():
                    return False
                del assigned[key]
        if not advanced:
            alternatives += 1
            trial = _Plan(problem, assigned.copy())
            if trial.score < best.score:
                best, selected = trial, "enumeration"
        return True

    enumerated = len(problem.workers) <= _ACTION_LIMIT and visit()
    limit = None
    if not enumerated:
        limit = "Incomplete search. A better feasible schedule may exist."
    elif None in best.eta.values():
        limit = "No full acceptance forecast. Resolve blocked work and search again."
    return best, {
        "selected": selected, "complete": limit is None, "enumerated": enumerated,
        "states": visited,
        "alternatives": alternatives, "state_limit": _SEARCH_LIMIT, "action_limit": _ACTION_LIMIT,
        "lower_bound": problem.bounds(),
        "scope": "Fixed workers and resource order, earliest starts, two declared durations.",
        "limit": limit,
    }


def _decisions(problem, plan, state):
    """Separate what is possible now from a forecast after observed releases."""
    available, deferred, eligible = [], [], []
    for key, workers in problem.workers.items():
        row = problem.rows[key]
        if any(p not in state["completed"] for p in row["after"]):
            continue
        for worker in workers:
            resources = _resources(row, worker)
            if problem.free[worker] > problem.now or any(r in problem.busy for r in resources):
                continue
            short, long = _finish(row, (problem.now, problem.now))
            choice = dict(action=key, worker=worker, start=problem.now, end=short)
            protected = problem.protected_review(key, worker, {})
            if protected:
                reason = f"Keep the last independent reviewer available for {protected}."
                deferred.append(dict(choice, reason=reason))
                continue
            available.append(choice)
            if plan.assigned.get(key) == worker and plan.starts[key][0] == problem.now:
                eligible.append(choice)
                continue
            review = next((r for r in problem.reviewed_by[key]
                           if plan.assigned.get(r) == worker
                           or problem.remaining_reviewers(r, plan.assigned) == {worker}), None)
            conflict = next((k for k, w in plan.assigned.items() if k != key
                             and plan.starts[k][1] < long
                             and set(resources).intersection(_resources(problem.rows[k], w))), None)
            if review:
                reason = f"Keep this worker independent for {review}."
            elif conflict:
                reason = f"The long duration would overlap the resource reserved for {conflict}."
            else:
                reason = "Use the selected assignment once and preserve ordered acceptance."
            deferred.append(dict(choice, reason=reason))

    # Propagate release dependencies across both precedence and resource order.
    pending, occupied = defaultdict(set), {}
    for key, event in state["active"].items():
        if key in problem.ends:
            pending[key].add(key)
            for resource in _resources(problem.rows[key], event["actor"]):
                occupied[resource] = key
    for key, worker in plan.assigned.items():
        row = problem.rows[key]
        for parent in row["after"]:
            pending[key].update(pending[parent])
        for resource in _resources(row, worker):
            if resource in occupied:
                pending[key].update(pending[occupied[resource]])
            occupied[resource] = key
    conditional = {k: sorted(pending[k]) for k in plan.assigned if pending[k]}
    engaged = {r["worker"] for r in problem.reservations} | {a["worker"] for a in eligible}
    idle = {}
    for worker, free in sorted(problem.free.items()):
        if worker not in engaged and free <= problem.now:
            reasons = [d["reason"] for d in deferred if d["worker"] == worker]
            idle[worker] = reasons or ["No ready action meets the skill and resource constraints."]
    return dict(available=available, eligible=eligible, deferred=deferred,
                conditional=conditional, idle=idle)


def _idle(problem, plan, case):
    """Union idle intervals per worker with ready, unstarted work and free writes."""
    busy, idle = defaultdict(list), defaultdict(list)
    for resource, ends in problem.busy.items():
        busy[resource].append((problem.now, ends[case]))
    for key, worker in plan.assigned.items():
        for resource in _resources(problem.rows[key], worker):
            busy[resource].append((plan.starts[key][case], plan.ends[key][case]))

    for key in plan.assigned:
        row = problem.rows[key]
        ready = max([problem.now, *(plan.ends[p][case] for p in row["after"])])
        until = plan.starts[key][case]
        for worker in problem.choices(key, plan.assigned):
            start = max(ready, problem.free[worker])
            if start >= until:
                continue
            resources = _resources(row, worker)
            for left, right in sorted(slot for r in resources for slot in busy[r]):
                if left >= until:
                    break
                if start < left:
                    idle[worker].append((start, left))
                start = max(start, right)
            if start < until:
                idle[worker].append((start, until))

    total = 0
    for intervals in idle.values():
        end = problem.now
        for left, right in sorted(intervals):
            total += max(0, right - max(left, end))
            end = max(end, right)
    return total


def _projection(problem, plan, observed):
    rows = [problem.rows[k] for k in plan.assigned]
    handoff = sum(row["handoff"] for row in rows)
    work = [sum(row["seconds"][i] for row in rows) for i in _CASES]
    checks = [observed["by_action"][row["id"]]["attempts"] for row in rows if row["review"]]
    lost = [k for k in problem.reviewers if problem.reviewers[k]
            and not problem.remaining_reviewers(k, plan.assigned)]
    return {
        "eta": plan.eta, "lost_reviews": lost,
        "assignments": plan.assignments(0), "long_assignments": plan.assignments(1),
        "cost": {"handoff_seconds": handoff, "work_seconds": work},
        "worker_seconds": [duration + handoff for duration in work],
        "idle_eligible_seconds": [_idle(problem, plan, i) for i in _CASES],
        "repeat_checks": None if None in checks else sum(n > 0 for n in checks),
    }


def _count_complete(action, gaps):
    """Actor and write uncertainty constrain reservations, not other action counts."""
    return all(gap["action"] not in (None, action) for gap in gaps)


def _measured(events, review, *, prior=0, complete=True):
    """Keep observed pairs; exact counts also require complete action history."""
    start = None
    attempts, elapsed = 0, 0
    timings, counts = True, complete
    for event in events:
        kind = event["kind"]
        if kind == "start":
            if start is not None:
                timings = counts = False
            if "attempt" not in event and (attempts or prior != 0):
                # A legacy completion cannot identify which start it settled.
                timings = False
            start = event
            attempts += 1
        elif kind == "done":
            if (start is None or start["actor"] != event["actor"]
                    or event.get("attempt") != start.get("attempt")):
                timings = counts = False
            else:
                elapsed += event["at"] - start["at"]
            start = None
        elif kind in {"failed", "uncertain"}:
            timings = False
            if start is None:
                counts = False
        elif kind in {"reset", "release"} and start is not None:
            timings = False
            start = None
    return {
        "worker_seconds": elapsed if timings and attempts and start is None else None,
        "attempts": attempts if counts else None,
        "review": bool(review),
        "repeat_checks": (max(0, attempts - 1) if counts else None) if review else 0,
    }


def _observed(problem, state):
    events, groups = [], defaultdict(list)
    for event in state.get("events", ()):
        row = {k: event[k] for k in ("id", "action", "actor", "kind", "at", "source", "attempt")
               if k in event}
        events.append(row)
        groups[event["action"]].append(row)
    return {
        "acceptance": {g: times[0] if times else None for g, times in problem.accepted.items()},
        "events": events,
        "by_action": {k: _measured(groups[k], row["review"],
                                   complete=_count_complete(k, state.get("gaps", ())))
                      for k, row in problem.rows.items()},
    }


def compare(earlier_report: dict, later_report: dict, *, measurements=None) -> dict:
    """Compare two coordinate reports and optional independently measured totals.

    Totals cover the proposed actions and the same observation window. The
    caller verifies their source and continuous eligibility during idle time.
    Elapsed worker time includes handoffs. A missing start, changed history or
    different basis cannot supply a measured improvement. Comparable means
    the bases and history prefixes agree; exact counts also require complete
    history for the affected action. Unrelated gaps leave its count intact.
    """
    before, after = earlier_report["schedule"], later_report["schedule"]
    history = before["observed"]["events"]
    events = after["observed"]["events"]
    if (earlier_report["basis"] != later_report["basis"] or after["at"] < before["at"]
            or history != events[:len(history)]
            or any(e["at"] < before["at"] for e in events[len(history):])):
        return {"comparable": False, "reason": "Reconcile the changed basis, clock or history."}

    proposed = before["comparisons"]["proposed"]
    prediction = {k: proposed[k] for k in ("worker_seconds", "repeat_checks",
                                           "idle_eligible_seconds", "eta")}
    prediction["handoff_seconds"] = proposed["cost"]["handoff_seconds"]
    past, grouped = defaultdict(list), defaultdict(list)
    for event in history:
        past[event["action"]].append(event)
    for event in events[len(history):]:
        grouped[event["action"]].append(event)
    seconds, repeats = [], []
    for item in before["assignments"]:
        key = item["action"]
        previous = before["observed"]["by_action"][key]
        # Count completeness must not change the existing elapsed-pair rule.
        prior = _measured(past[key], False)["attempts"]
        counts = _measured(grouped[key], False, prior=prior)
        seconds.append(counts["worker_seconds"])
        current = after["observed"]["by_action"][key]
        old, new = previous["repeat_checks"], current["repeat_checks"]
        complete = all(_count_complete(key, report.get("gaps", ()))
                       for report in (earlier_report, later_report))
        # The same basis preserves review selection. One current report can
        # identify a non-review; two older reports may leave that unknown.
        kinds = {row["review"] for row in (previous, current) if type(row.get("review")) is bool}
        repeats.append(new - old if None not in (old, new) and (complete or kinds == {False}) else None)
    observed = {
        "acceptance": after["observed"]["acceptance"],
        "worker_seconds": sum(seconds) if seconds and None not in seconds else None,
        "repeat_checks": sum(repeats) if None not in repeats else None,
        "handoff_seconds": None, "idle_eligible_seconds": None,
    }
    if measurements is not None:
        names = {"idle_eligible_seconds", "handoff_seconds"}
        supplied = names.intersection(measurements) if isinstance(measurements, dict) else set()
        fields(measurements, {"source", "start", "end"} | supplied)
        string(measurements["source"])
        if (not supplied or any(type(measurements[k]) is not int or measurements[k] < 0
                                for k in {"start", "end"} | supplied)
                or measurements["start"] != before["at"] or measurements["end"] != after["at"]):
            raise Refusal("Supply measured seconds for exactly this comparison interval.")
        observed.update(measurements)
    result = {"comparable": True, "predicted": prediction, "observed": observed,
              "recalculated_eta": after["eta"]}
    if observed["repeat_checks"] is None:
        result["limits"] = ["The repeat count needs complete, unambiguous action history. "
                            "Comparable confirms the basis and history prefix only."]
    return result


def schedule(order: dict, state: dict) -> dict:
    """Compare serial, short-gap and overlapping proposals on the same snapshot."""
    problem = _Problem(order, state)
    current = _Plan(problem, _greedy(problem, 0, preserve=False))
    plan, search = _search(problem)
    serial = _Plan(problem, {k: plan.assigned[k] for k in problem.order if k in plan.assigned},
                   serial=True)
    observed = _observed(problem, state)
    comparisons = {name: _projection(problem, candidate, observed)
                   for name, candidate in (("current", current), ("serial", serial),
                                           ("proposed", plan))}
    selected = comparisons["proposed"]
    holds = problem.holds.copy()
    for key in sorted(problem.workers.keys() - plan.assigned.keys()):
        protected = sorted({review for worker in problem.workers[key]
                            if (review := problem.protected_review(key, worker, plan.assigned))})
        if protected:
            holds[key] = (f"Wait for another qualified author or reviewer before starting {key}. "
                          f"Preserve independent review for {', '.join(protected)}.")
        else:
            holds[key] = "Resolve predecessor and independent reviewer availability."
    blockers = {k: {"owner": problem.goals[problem.rank[k]]["owner"], "resume": reason}
                for k, reason in sorted(holds.items()) if k in problem.rank}
    missed, infeasible = [], []
    for goal in problem.goals:
        name, due = goal["id"], goal["deadline"]
        if due is None:
            continue
        if plan.eta[name] and plan.eta[name][1] > due:
            missed.append(name)
        if search["lower_bound"][name] and search["lower_bound"][name][0] > due:
            infeasible.append(name)

    def short(times):
        return {name: pair[0] if pair else None for name, pair in times.items()}

    return {
        "at": problem.now, "permissions": {k: row["permission"] for k, row in problem.rows.items()},
        "assignments": selected["assignments"], "reservations": problem.reservations,
        "holds": holds, "blockers": blockers, "eta": plan.eta, "serial_eta": short(serial.eta),
        "lower_bound": short(search["lower_bound"]), "missed": missed, "infeasible": infeasible,
        "cost": selected["cost"], "comparisons": comparisons, "search": search,
        "observed": observed, **_decisions(problem, plan, state),
        "limits": [
            "Compare long then short acceptance per goal in order. A missing estimate ranks last.",
            "Available pairs are alternatives. Eligible lists the selected starts now.",
            "Current shows the previous policy for comparison. Lost reviews rule out that plan.",
            "No estimate releases resources. Confirm every conditional release and replan.",
            "Missed uses long durations. Infeasible uses the relaxed minimum duration bound.",
            "Serial runs the chosen work in priority order after timed reservations.",
            "Costs cover proposed worker time and one handoff per action.",
            "Idle counts free worker seconds with ready, unstarted work and available writes.",
            "Observed elapsed time requires matched starts and results. Verify sources separately.",
        ],
    }
