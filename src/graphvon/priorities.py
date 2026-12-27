"""Plan proposed work from a validated, reconciled delivery snapshot."""

from collections import defaultdict
from graphlib import TopologicalSorter


def _precedence(goals, actions, state):
    """Propagate owner order and remaining path length back to prerequisites."""
    graph = TopologicalSorter({key: row["after"] for key, row in actions.items()})
    sequence = list(graph.static_order())
    rank = {}
    for index, goal in enumerate(goals):
        for key in [goal["accept"], *goal["required"]]:
            rank.setdefault(key, index)
    length = defaultdict(int)
    for key in reversed(sequence):
        if key not in actions:
            continue
        row = actions[key]
        rank.setdefault(key, len(goals))
        length[key] += row["seconds"][0] + row["handoff"]
        for parent in row["after"]:
            if parent not in rank or rank[parent] > rank[key]:
                rank[parent] = rank[key]
                length[parent] = length[key]
            elif rank[parent] == rank[key]:
                length[parent] = max(length[parent], length[key])

    # Relax all resource, permission and independence constraints. A missing
    # declaration prevents even this calculation for affected paths.
    bound = {}
    for key in sequence:
        if key in state["completed"]:
            bound[key] = state["completed"][key]["at"]
        elif key in actions:
            row = actions[key]
            minimum = row["seconds"][0] + row["handoff"]
            if key in state["active"]:
                bound[key] = max(state["at"], state["active"][key]["at"] + minimum)
            elif all(parent in bound for parent in row["after"]):
                ready = max([state["at"], *(bound[p] for p in row["after"])])
                bound[key] = ready + minimum

    # Positive durations put every prerequisite before its consumers.
    return sorted(actions, key=lambda k: (rank[k], -length[k], k)), bound


def _resources(row, worker):
    return [("worker", worker), *(("write", name) for name in row["writes"])]


def _gap(calendar, resources, start, duration):
    """Insert work between earlier reservations without delaying them."""
    for left, right in sorted(slot for resource in resources for slot in calendar[resource]):
        if start + duration <= left:
            break
        start = max(start, right)
    return start


def _replay(assignments, actions, free, finished, occupied, *, serial):
    """Use the same workers and resource order for comparable scenarios."""
    ends = finished.copy()
    busy = occupied.copy()
    last = max(busy.values(), default=0) if serial else 0
    for item in assignments:
        key, worker = item["action"], item["worker"]
        row = actions[key]
        resources = _resources(row, worker)
        start = max([last, free[worker], *(ends[p] for p in row["after"]),
                     *(busy.get(r, 0) for r in resources)])
        ends[key] = start + row["handoff"] + row["seconds"][0 if serial else 1]
        for resource in resources:
            busy[resource] = ends[key]
        if serial:
            last = ends[key]
    return ends


def schedule(order: dict, state: dict) -> dict:
    """Reserve earlier goals first and fill compatible gaps in their plans."""
    goals, now = order["goals"], state["at"]
    actions = {row["id"]: row for row in state["actions"]}
    sequence, bound = _precedence(goals, actions, state)
    free = {w["id"]: max(now, w["free"]) for w in state["workers"]}
    skilled = defaultdict(set)
    for worker in state["workers"]:
        for skill in worker["skills"]:
            skilled[skill].add(worker["id"])

    holds = state["held"].copy()
    done = {k: event["at"] for k, event in state["completed"].items()}
    low, high = done.copy(), done.copy()
    calendar = defaultdict(list)
    occupied_low, occupied_high = {}, {}
    unavailable = set()
    reservations = []
    for key, event in sorted(state["active"].items()):
        row, actor = actions[key], event["actor"]
        resources = _resources(row, actor)
        earliest, latest = [event["at"] + row["handoff"] + s for s in row["seconds"]]
        if latest <= now or key in holds:
            unavailable.update(resources)
            holds.setdefault(key, "Check the active effect before releasing its resources.")
            end = None
        else:
            low[key], high[key] = max(now + 1, earliest), latest
            end = [low[key], high[key]]
            for resource in resources:
                calendar[resource].append((now, low[key]))
                occupied_low[resource] = low[key]
                occupied_high[resource] = high[key]
        reservations.append({"action": key, "worker": actor, "start": event["at"], "end": end})
        for worker, start in sorted(state["conflicting_starts"].get(key, {}).items()):
            unavailable.update(_resources(row, worker))
            reservations.append({"action": key, "worker": worker, "start": start["at"], "end": None})

    # Preserve the last qualified independent reviewer when choosing an author.
    reviewers = {}
    reviewed_by = defaultdict(list)
    for key, row in actions.items():
        if not row["review"] or key in done or key in state["active"]:
            continue
        eligible = skilled[row["skill"]].copy()
        for parent in row["review"]:
            eligible.difference_update(state["authors"].get(parent, ()))
            if parent in state["active"]:
                eligible.discard(state["active"][parent]["actor"])
            reviewed_by[parent].append(key)
        reviewers[key] = eligible

    reserved = low.copy()
    assignments = []
    for key in sequence:
        if key in low or key in holds:
            continue
        row = actions[key]
        missing = sorted(p for p in row["after"] if p not in low)
        if missing:
            holds[key] = f"Resolve prerequisite {missing[0]} before scheduling this action."
            continue
        ready = max([now, *(low[p] for p in row["after"])])
        duration = row["seconds"][0] + row["handoff"]
        choices = []
        for actor in reviewers.get(key, skilled[row["skill"]]):
            resources = _resources(row, actor)
            if unavailable.intersection(resources):
                continue
            start = _gap(calendar, resources, max(ready, free[actor]), duration)
            conflict = any(reviewers[r] == {actor} for r in reviewed_by[key])
            choices.append((conflict, start, actor))
        if not choices:
            holds[key] = "Check skill, reviewer independence and outstanding resource reservations."
            continue
        _, start, actor = min(choices)
        low[key] = start + duration
        for resource in _resources(row, actor):
            calendar[resource].append((start, low[key]))
        for review in reviewed_by[key]:
            reviewers[review].discard(actor)
        assignments.append({"action": key, "worker": actor, "start": start, "end": low[key]})

    serial = _replay(assignments, actions, free, reserved, occupied_low, serial=True)
    assignments.sort(key=lambda item: (item["start"], item["action"]))
    high = _replay(assignments, actions, free, high, occupied_high, serial=False)
    eta, baseline, lower = {}, {}, {}
    missed, infeasible = [], []
    for goal in goals:
        name, accept, due = goal["id"], goal["accept"], goal["deadline"]
        keys = [*goal["required"], accept]
        eta[name] = baseline[name] = lower[name] = None
        if all(k in bound for k in keys):
            lower[name] = max(bound[k] for k in keys)
            if due is not None and lower[name] > due:
                infeasible.append(name)
        if all(k in low and k not in holds for k in keys):
            eta[name] = [max(low[k] for k in keys), max(high[k] for k in keys)]
            baseline[name] = max(serial[k] for k in keys)
            if due is not None and eta[name][1] > due:
                missed.append(name)

    planned = [actions[item["action"]] for item in assignments]
    return {
        "assignments": assignments, "reservations": reservations, "holds": holds,
        "eta": eta, "serial_eta": baseline, "lower_bound": lower,
        "missed": missed, "infeasible": infeasible,
        "cost": {
            "handoff_seconds": sum(row["handoff"] for row in planned),
            "work_seconds": [sum(row["seconds"][i] for row in planned) for i in (0, 1)],
        },
        "limits": [
            "Greedy reservations can miss better assignments. Replan after each observed change.",
            "ETA uses declared short and long durations in the same resource order.",
            "Missed includes long-case delays. Infeasible assumes declared minimum durations.",
            "Serial ETA runs proposed work one at a time after timed reservations at minimum cost.",
            "Cost covers proposed worker time only, with one fixed handoff per action.",
        ],
    }
