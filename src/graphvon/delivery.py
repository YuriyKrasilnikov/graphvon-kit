"""Reconcile a supplied order and observations without taking any action."""

from collections import defaultdict
from graphlib import CycleError, TopologicalSorter
import unicodedata

from .contracts import Refusal
from .evidence_contracts import identity, string
from .learning import analyze
from .priorities import schedule


def _text(value):
    string(value)
    if (value != value.strip() or not unicodedata.is_normalized("NFC", value)
            or any(unicodedata.category(c) in {"Cc", "Cs"} for c in value)):
        raise Refusal("Use normalized, trimmed text without control characters.")


def _integer(value):
    if type(value) is not int or value < 0:
        raise Refusal("Supply nonnegative integer seconds.")


def _ids(values):
    if not isinstance(values, list):
        raise Refusal("Supply an array of identifiers.")
    for value in values:
        _text(value)
    if len(set(values)) != len(values):
        raise Refusal("Remove duplicate identifiers.")


def _record(row, label, text, lists="", times="", other=""):
    if not isinstance(row, dict) or set(row) != set(" ".join((text, lists, times, other)).split()):
        raise Refusal(f"Supply exactly the version 1 fields for {label}.")
    for key in text.split():
        _text(row[key])
    for key in times.split():
        _integer(row[key])
    for key in lists.split():
        _ids(row[key])


def _rows(rows, label, text, **schema):
    if not isinstance(rows, list):
        raise Refusal(f"Supply an array of {label} records.")
    result = {}
    for row in rows:
        _record(row, label, "id " + text, **schema)
        if row["id"] in result:
            raise Refusal(f"Use unique {label} identifiers.")
        result[row["id"]] = row
    return result


def _validate(order, state):
    _record(order, "order", "revision", times="version", other="goals guards")
    _record(state, "state", "revision", times="version at", other="workers actions events lessons")
    if order["version"] != 1 or state["version"] != 1 or order["revision"] != state["revision"]:
        raise Refusal("Use version 1 and the same order revision for both records.")
    goals = _rows(order["goals"], "goal", "project subject recipient owner accept",
                  lists="required", other="deadline")
    if not goals:
        raise Refusal("Include at least one goal in the order.")
    for goal in goals.values():
        if not goal["required"] or goal["accept"] in goal["required"]:
            raise Refusal("List required actions and a separate acceptance action.")
        if goal["deadline"] is not None:
            _integer(goal["deadline"])
    _rows(state["workers"], "worker", "", lists="skills", times="free")
    actions = _rows(state["actions"], "action", "skill permission source next",
                    lists="after writes review", times="handoff", other="seconds")
    for action in actions.values():
        bounds = action["seconds"]
        if (not isinstance(bounds, list) or len(bounds) != 2
                or any(type(n) is not int for n in bounds)
                or not 0 < bounds[0] <= bounds[1] or action["handoff"] < 0):
            raise Refusal("Provide positive ordered duration bounds and a nonnegative handoff.")
        if action["permission"] not in {"granted", "held", "unknown"}:
            raise Refusal("Set each permission to granted, held or unknown.")
    return actions


def _guards(order, state):
    fields = "code action revision source owner decision guard"
    required = _rows(order["guards"], "approved guard", fields)
    lessons = _rows(state["lessons"], "lesson", fields)
    accepted = {}
    decisions = {}
    for key, rule in lessons.items():
        if rule["decision"] not in {"proposed", "accepted", "rejected", "retired"}:
            raise Refusal("Supply a recognized lesson decision.")
        if rule["revision"] != order["revision"] or rule["decision"] == "proposed":
            continue
        for goal in order["goals"]:
            obligations = {*goal["required"], goal["accept"]}
            if (goal["owner"] != rule["owner"]
                    or not {rule["action"], rule["guard"]} <= obligations):
                continue
            applies = rule["decision"] == "accepted"
            scope = (rule["owner"], rule["action"], rule["code"], rule["guard"])
            if decisions.setdefault(scope, applies) != applies:
                raise Refusal("Resolve conflicting current guard decisions.")
            if applies:
                accepted[key] = rule
        if rule["decision"] == "accepted" and key not in accepted:
            raise Refusal("Bind each current accepted guard to its owner and one goal's obligations.")
    if required != accepted:
        raise Refusal("Reconcile every approved guard field with the current order and lessons.")
    return [accepted[key] for key in sorted(accepted)]


def _prepare(order, state):
    actions = _validate(order, state)
    rules = _guards(order, state)
    declared = [{k: v for k, v in actions[key].items() if k != "permission"}
                for key in sorted(actions)]
    binding = identity("graphvon.delivery.v1", [order, declared, rules])
    normalized = dict(state, actions=[dict(a, after=list(a["after"])) for a in actions.values()],
                      held={}, signals=[], applied=[rule["id"] for rule in rules])
    actions = {a["id"]: a for a in normalized["actions"]}

    def signal(code, key, event=None, *, at=None):
        if at is None:
            at = state["at"] if event is None else event["at"]
        source = order["revision"] if event is None else event["source"]
        normalized["signals"].append({"code": code, "action": key, "at": at, "source": source})

    scopes = _graph(order, actions, rules, normalized["held"], signal)
    return binding, normalized, actions, scopes, signal


def basis(order: dict, state: dict) -> str:
    """Bind new observations to the order, action definitions and current guards."""
    return _prepare(order, state)[0]


def _closure(roots, actions):
    todo = list(roots)
    seen = set()
    while todo:
        key = todo.pop()
        if key not in seen:
            seen.add(key)
            if key in actions:
                todo.extend(actions[key]["after"])
    return seen


def _graph(order, actions, rules, held, signal):
    for rule in rules:
        if action := actions.get(rule["action"]):
            if rule["guard"] not in action["after"]:
                action["after"].append(rule["guard"])

    # A review declaration cannot repair an omitted dependency in the plan.
    for goal in order["goals"]:
        key = goal["accept"]
        if key in actions:
            required = set(goal["required"])
            if (not required <= set(actions[key]["review"])
                    or not required <= _closure(actions[key]["after"], actions)):
                held[key] = "Declare all required predecessors and review each required action."
                signal("missing_review", key)
    for action in actions.values():
        action["after"] = list(dict.fromkeys(action["after"] + action["review"]))
    sorter = TopologicalSorter({k: a["after"] for k, a in actions.items()})
    try:
        sorter.prepare()
    except CycleError:
        raise Refusal("Remove cycles in dependencies, reviews and guards.") from None

    scopes = {}
    for goal in order["goals"]:
        scope = {field: goal[field] for field in ("project", "subject", "recipient", "owner")}
        for key in sorted(_closure([*goal["required"], goal["accept"]], actions)):
            if scopes.setdefault(key, scope) != scope:
                raise Refusal("Use distinct action identifiers across different delivery scopes.")
    if actions.keys() - scopes.keys():
        raise Refusal("Connect each planned action to an ordered goal.")
    for key in scopes:
        if key not in actions:
            held[key] = "Supply the missing action."
            signal("missing_action", key)
    return scopes


def _visible_events(state):
    if not isinstance(state["events"], list):
        raise Refusal("Supply an array of event records.")
    visible = []
    for event in state["events"]:
        if not isinstance(event, dict) or "at" not in event:
            raise Refusal("Supply an observation time for each event.")
        _integer(event["at"])
        if event["at"] <= state["at"]:
            visible.append(event)
    return _rows(visible, "event",
                   "action actor kind source revision project subject recipient reason basis", times="at")


def _replay(order, state, binding, actions, scopes, signal):
    events = _visible_events(state)
    workers = {w["id"]: w for w in state["workers"]}
    dependents = defaultdict(set)
    for key, action in actions.items():
        for parent in action["after"]:
            dependents[parent].add(key)

    completed, active, authors = {}, {}, defaultdict(list)
    failures = {}
    # The first start anchors timing. Every other observed worker also owns
    # resources until the action is explicitly reset.
    conflicts = defaultdict(dict)
    state.update(events=[], completed=completed, active=active, authors=authors,
                 conflicting_starts=conflicts)

    deadlines = sorted(((goal["deadline"], goal["accept"]) for goal in order["goals"]
                        if goal["deadline"] is not None), reverse=True)

    def check_deadlines(now):
        # Check the observed state as each deadline passes, before later resets.
        while deadlines and deadlines[-1][0] < now:
            due, key = deadlines.pop()
            if key not in completed:
                signal("deadline_missed", key, at=due + 1)

    def check_duration(key, now):
        attempt = active[key]
        action = actions[key]
        latest = attempt["at"] + action["handoff"] + action["seconds"][1]
        if now > latest:
            signal("overdue", key, attempt, at=latest + 1)

    def invalidate(key, event):
        pending = [key]
        visited = set()
        while pending:
            target = pending.pop()
            if target in visited:
                continue
            visited.add(target)
            if completed.pop(target, None) and target != key:
                signal("lost_requirement", target, event)
            if target in active:
                signal("interrupted", target, event)
                if target == key and event["kind"] == "reset":
                    check_duration(target, event["at"])
                    del active[target]
                    conflicts.pop(target, None)
                else:
                    failures[target] = "Reconcile the interrupted attempt and reset it."
            pending.extend(sorted(dependents[target], reverse=True))

    # Stable sort preserves the supplied observation order within each second.
    for event in sorted(events.values(), key=lambda e: e["at"]):
        check_deadlines(event["at"])
        key, actor, kind = event["action"], event["actor"], event["kind"]
        if kind not in {"start", "done", "refused", "failed", "uncertain", "reset"}:
            raise Refusal("Use a recognized delivery event kind.")
        if key not in scopes:
            raise Refusal("Reference an ordered action in each observation.")
        if (event["basis"] != binding or event["revision"] != order["revision"]
                or any(event[f] != scopes[key][f] for f in ("project", "subject", "recipient"))):
            signal("different_basis", key, event)
            continue
        if actor not in workers:
            raise Refusal("Identify each observed actor in the worker list.")
        if key not in actions:
            continue
        state["events"].append(event)
        if kind == "reset":
            invalidate(key, event)
            failures.pop(key, None)
            continue

        action = actions[key]
        if kind in {"start", "done"}:
            for other, attempt in active.items():
                if other != key and (actor == attempt["actor"] or actor in conflicts.get(other, {})
                                     or set(action["writes"]).intersection(actions[other]["writes"])):
                    failures[other] = "Resolve overlapping work and reset the active attempt."
                    failures[key] = "Resolve overlapping work before retrying."
        if kind != "refused" and actor not in authors[key]:
            authors[key].append(actor)
        if kind in {"refused", "failed", "uncertain"}:
            error = kind
        elif key in failures:
            error = "conflicting_inputs"
        elif key in completed:
            if kind == "done" and actor == completed[key]["actor"]:
                continue
            error = "conflicting_inputs"
        elif key in active and actor != active[key]["actor"]:
            error = "conflicting_inputs"
        elif any(parent not in completed for parent in action["after"]):
            error = "premature_result"
        elif any(actor in authors[parent] for parent in action["review"]):
            error = "invalid_review"
        elif action["skill"] not in workers[actor]["skills"]:
            error = "conflicting_inputs"
        elif key in state["held"]:
            error = "invalid_review"
        else:
            if kind == "start":
                active.setdefault(key, event)
            else:
                if key in active:
                    check_duration(key, event["at"])
                    del active[key]
                completed[key] = event
            continue

        signal(error, key, event)
        invalidate(key, event)
        if kind == "start":
            first = active.setdefault(key, event)
            if actor != first["actor"]:
                conflicts[key].setdefault(actor, event)
        failures[key] = f"Resolve {error} and record a reset before retrying."

    check_deadlines(state["at"])
    state["held"].update(failures)
    for key, action in actions.items():
        if action["permission"] != "granted" and key not in completed:
            state["held"].setdefault(key, "Confirm project permission before proceeding.")
    for key in active:
        check_duration(key, state["at"])


def coordinate(order: dict, state: dict) -> dict:
    """Return the delivery status, proposed schedule and learning report."""
    binding, state, actions, scopes, signal = _prepare(order, state)
    _replay(order, state, binding, actions, scopes, signal)
    goals = {g["id"]: "complete" if g["accept"] in state["completed"] else "incomplete"
             for g in order["goals"]}
    plan = schedule(order, state)
    return {"status": "incomplete" if "incomplete" in goals.values() else "complete",
            "goals": goals, "basis": binding, "schedule": plan,
            "learning": analyze(order, state, plan), "signals": state["signals"]}
