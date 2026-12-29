"""Reconcile a supplied order and observations without taking any action.

Version 1 observations retain their original whole-plan basis. To carry them
forward, put the original order/state pairs in version 2 history.legacy. Never
change an old event's basis or manufacture a new attempt for a late result.
Version 2 uses per-action bases and an independently observed history frontier.
The caller still verifies the source, clock, coverage, authority and stop
evidence. A forecast cannot acquire a worker or release an actual claim.
"""

from collections import defaultdict
from graphlib import CycleError, TopologicalSorter
from typing import TYPE_CHECKING
import unicodedata

from .contracts import Refusal
from .evidence_contracts import identity, string
from .learning import analyze
from .priorities import schedule

if TYPE_CHECKING:
    from .claims import Claim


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
        raise Refusal(f"Supply exactly the expected fields for {label}.")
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
    history = " history" if order["version"] == 2 else ""
    _record(state, "state", "revision", times="version at",
            other="workers actions events lessons" + history)
    if (order["version"] not in (1, 2) or order["version"] != state["version"]
            or order["revision"] != state["revision"]):
        raise Refusal("Use matching versions (1 or 2) and the same order revision.")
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


def _criteria(order, actions, scopes, rules):
    """Bind each result to its actual inputs, including transitive guards."""
    required = defaultdict(set)
    for goal in order["goals"]:
        required[goal["accept"]].update(goal["required"])
    guards = defaultdict(list)
    for rule in rules:
        guards[rule["action"]].append(rule)
    graph = TopologicalSorter({k: a["after"] for k, a in actions.items()})
    checks = {}
    for key in graph.static_order():
        if key in actions:
            action = actions[key]
            checks[key] = identity("graphvon.delivery.v2", [
                order["revision"], scopes[key], key, action["source"], action["skill"],
                sorted(action["writes"]), sorted(action["review"]), sorted(required[key]),
                guards[key], {parent: checks.get(parent) for parent in action["after"]},
            ])
    return checks


def _prepare(order, state):
    actions = _validate(order, state)
    rules = _guards(order, state)
    normalized = dict(state, actions=[dict(a, after=list(a["after"])) for a in actions.values()],
                      held={}, signals=[], signal_events=[], applied=[rule["id"] for rule in rules])
    actions = {a["id"]: a for a in normalized["actions"]}

    def signal(code, key, event=None, *, at=None):
        if at is None:
            at = state["at"] if event is None else event["at"]
        source = order["revision"] if event is None else event["source"]
        normalized["signals"].append({"code": code, "action": key, "at": at, "source": source})
        normalized["signal_events"].append(event)

    scopes = _graph(order, actions, rules, normalized["held"], signal)
    if order["version"] == 1:
        rows = sorted(state["actions"], key=lambda a: a["id"])
        declared = [{k: v for k, v in row.items() if k != "permission"} for row in rows]
        binding = identity("graphvon.delivery.v1", [order, declared, rules])
    else:
        binding = _criteria(order, actions, scopes, rules)
    return binding, normalized, actions, scopes, signal


def basis(order: dict, state: dict) -> str | dict[str, str]:
    """Return the v1 order basis or v2 action-to-acceptance-basis mapping."""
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


_EVENT = "id action actor kind source revision project subject recipient reason basis"
_KINDS = {"start", "done", "refused", "failed", "uncertain", "reset"}
_ORIGIN = ("action", "actor", "basis", "revision", "project", "subject", "recipient")


def _visible_events(state, at):
    if not isinstance(state["events"], list):
        raise Refusal("Supply an array of event records.")
    for event in state["events"]:
        if not isinstance(event, dict) or "at" not in event:
            raise Refusal("Supply an observation time for each event.")
        _integer(event["at"])
        if event["at"] > min(state["at"], at):
            continue
        if state["version"] == 1:
            _record(event, "event", _EVENT, times="at")
        else:
            text = _EVENT + " attempt"
            if event.get("kind") == "release":
                text += " outcome writer_stopped delivery_drained"
            lists = "writes" if event.get("kind") == "start" else ""
            _record(event, "event", text, lists=lists, times="at sequence")
            if not event["sequence"]:
                raise Refusal("Number the observed events from one.")
            if event["kind"] == "release":
                if event["outcome"] not in {"done", "stopped"}:
                    raise Refusal("Reconcile the effect or confirm a stop before release.")
                yield event
                continue
        if event["kind"] not in _KINDS:
            raise Refusal("Use a recognized delivery event kind.")
        yield event


def _history(order, state, binding, actions, scopes):
    """Match old provenance before using any action definition for occupancy."""
    records, archived, gaps = {}, {}, []

    def include(snapshot):
        seen = set()
        for event in _visible_events(snapshot, state["at"]):
            name = event["id"]
            if (name in seen and snapshot["version"] == 1) or records.setdefault(name, event) != event:
                raise Refusal("Use unique event identifiers.")
            seen.add(name)

    include(state)
    if state["version"] == 1:
        archived[binding] = (actions, scopes, order["revision"], None)
    else:
        history = state["history"]
        _record(history, "history", "source", times="through", other="legacy gaps")
        if not isinstance(history["legacy"], list) or not isinstance(history["gaps"], list):
            raise Refusal("List original snapshots and unresolved gaps separately.")
        for pair in history["legacy"]:
            _record(pair, "snapshot pair", "", other="order state")
            original = pair["order"]
            if not isinstance(original, dict) or original.get("version") != 1:
                raise Refusal("Supply the original version 1 order and snapshot.")
            digest, old, definitions, owners, _ = _prepare(original, pair["state"])
            checks = _criteria(original, definitions, owners, _guards(original, old))
            archived[digest] = (definitions, owners, original["revision"], checks)
            include(old)
        for gap in history["gaps"]:
            _record(gap, "gap", "action source", other="actor writes")
            if gap["actor"] is not None:
                _text(gap["actor"])
            if gap["writes"] is not None:
                _ids(gap["writes"])
            gaps.append(gap)

    # No observation order can be inferred from the array order in a v1 file.
    rows = sorted(records.values(), key=lambda e: (e["at"], e.get("sequence", 0), e["id"]))
    if state["version"] == 2:
        numbers = [e["sequence"] for e in rows if "sequence" in e]
        if len(numbers) != history["through"] or any(n != i for i, n in enumerate(numbers, 1)):
            gaps.append(dict(action=None, actor=None, writes=None, source=history["source"]))

    observations = []
    for event in rows:
        key, original = event["action"], event["basis"]
        visible = (key in actions and event["revision"] == order["revision"] and
                   all(event[f] == scopes[key][f] for f in ("project", "subject", "recipient")))
        writes = event.get("writes")
        if "sequence" in event:
            current = visible and original == binding[key]
            if current and writes is not None and set(writes) != set(actions[key]["writes"]):
                raise Refusal("Reconcile the original writes with the recorded start basis.")
        else:
            current = False
            if original in archived:
                definitions, owners, revision, checks = archived[original]
                if (key in definitions and revision == event["revision"] and
                        all(event[f] == owners[key][f] for f in ("project", "subject", "recipient"))):
                    writes = definitions[key]["writes"]
                    current = visible and (checks is None or checks[key] == binding[key])
        observations.append((event, current, writes))
    return observations, gaps


def _overlap(left, right):
    """An unobserved write set may intersect any nonempty write set."""
    if left is None or right is None:
        return left != [] and right != []
    return not set(left).isdisjoint(right)


def _ambiguous(observations, actions):
    """Detect interacting receipts with no reliable order inside a second."""
    ties = defaultdict(list)
    conflicts = set()
    for row, _, writes in observations:
        group = ties[row["at"]]
        key = row["action"]
        for other, targets in group:
            if "sequence" in row and "sequence" in other:
                continue
            earlier = other["action"]
            if not {row["kind"], other["kind"]} & {"start", "done", "release", "reset"}:
                continue
            if (row["kind"] == other["kind"] == "done"
                    and all(row[k] == other[k] for k in _ORIGIN)):
                continue
            if (key == earlier or row["actor"] == other["actor"] or _overlap(writes, targets)
                    or earlier in actions.get(key, {}).get("after", ())
                    or key in actions.get(earlier, {}).get("after", ())):
                conflicts.update((row["id"], other["id"]))
        group.append((row, writes))
    return conflicts


class _Attempts:
    """Resource ownership survives a reset, changed requirements and lost credit."""

    def __init__(self):
        self.starts = {}
        self.open = {}
        self.done = set()
        self.retired_attempts = set()
        self.latest = {}
        self.legacy = defaultdict(list)
        self.contributors = defaultdict(set)
        self.retired_actors = defaultdict(set)

    def retire_credit(self, result):
        """Do not let a second receipt revive an earlier set of prerequisites."""
        scope = result["project"], result["action"]
        if "attempt" not in result:
            self.retired_actors[scope].add(result["actor"])
        attempt = result.get("attempt", self.latest.get(scope))
        if attempt in self.done:
            self.retired_attempts.add(attempt)

    def has_start(self, event):
        scope = event["project"], event["action"]
        attempt = event.get("attempt", self.latest.get(scope))
        first = self.starts.get(attempt)
        if first is None or any(first[k] != event[k] for k in _ORIGIN):
            return False
        # An unidentified outcome cannot be attributed to a previous attempt
        # merely because the action still has a reservation.
        return ("attempt" in event or
                (attempt in self.open and attempt not in self.retired_attempts and attempt not in self.done))

    def observe(self, event, writes, ambiguous):
        """Return the addressed attempt and whether this evidence can affect it."""
        key, kind = event["action"], event["kind"]
        scope = (event["project"], key)
        attempt = event.get("attempt")
        if kind == "start":
            if attempt is None:
                attempt = event["id"]
                self.legacy[scope].append(attempt)
            if attempt in self.starts:
                raise Refusal("Resolve reused attempt identifiers at the original source.")
            self.latest[scope] = attempt
            self.starts[attempt] = self.open[attempt] = dict(event, attempt=attempt, writes=writes)
            return attempt, not ambiguous

        if attempt is None:
            candidates = self.legacy.get(scope, [])
            if scope in self.latest and self.latest[scope] not in candidates:
                return None, False
            if kind == "reset":
                self.retired_attempts.update(candidates)
                self.retired_actors[scope].update(self.contributors[scope])
                return None, not ambiguous
            self.contributors[scope].add(event["actor"])
            if kind != "done":
                return None, not ambiguous
            if event["actor"] in self.retired_actors[scope]:
                return None, False
            if not candidates:
                return None, not ambiguous
            if len(candidates) != 1:
                return None, False
            attempt, = candidates

        first = self.starts.get(attempt)
        if (ambiguous or first is None or any(first[k] != event[k] for k in _ORIGIN)):
            return attempt, False
        if kind == "release":
            if (event["outcome"] == "done") != (attempt in self.done):
                return attempt, False
            self.open.pop(attempt, None)
            return attempt, True

        # A separately identified late effect can settle ownership without
        # replacing the current attempt's result.
        if kind == "done" and attempt in self.open and "attempt" in event:
            self.done.add(attempt)
        if attempt != self.latest[scope] or attempt in self.retired_attempts:
            return attempt, False
        if kind == "reset":
            self.retired_attempts.add(attempt)
        elif attempt not in self.open:
            return attempt, False
        elif kind == "done":
            self.done.add(attempt)
        return attempt, True

    def collisions(self, event, attempt, writes):
        for name, held in self.open.items():
            if name == attempt:
                continue
            if (event["actor"] == held["actor"] or _overlap(writes, held["writes"])
                    or (event["action"], event["project"]) == (held["action"], held["project"])):
                yield held


def _replay(order, state, binding, actions, scopes, signal):
    observations, gaps = _history(order, state, binding, actions, scopes)
    tied = _ambiguous(observations, actions)
    workers = {w["id"]: w for w in state["workers"]}
    dependents = defaultdict(set)
    for key, action in actions.items():
        for parent in action["after"]:
            dependents[parent].add(key)

    attempts = _Attempts()
    current_starts = set()
    completed, active, authors = {}, {}, defaultdict(list)
    failures = {}
    state.update(events=[], completed=completed, active=active, authors=authors,
                 conflicting_starts={}, reservations=[], gaps=gaps)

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
            previous = completed.pop(target, None)
            if previous and target != key:
                attempts.retire_credit(previous)
                signal("lost_requirement", target, event)
            if target in active:
                signal("interrupted", target, event)
                check_duration(target, state["at"] if event is None else event["at"])
                del active[target]
                failures[target] = "Reconcile the interrupted attempt and reset it."
            pending.extend(sorted(dependents[target], reverse=True))

    for event, current, writes in observations:
        check_deadlines(event["at"])
        key, actor, kind = event["action"], event["actor"], event["kind"]
        attempt, valid = attempts.observe(event, writes, event["id"] in tied)
        if kind == "start":
            if current:
                current_starts.add(attempt)
        elif valid and "attempt" in event:
            # A migrated start retains its original v1 basis. Only receipts
            # matching that exact origin inherit its current applicability.
            current = attempt in current_starts
        if kind == "release":
            if valid:
                if current:
                    state["events"].append(event)
                if key in active and active[key].get("attempt", active[key]["id"]) == attempt:
                    check_duration(key, event["at"])
                    del active[key]
            else:
                signal("conflicting_inputs", key, event)
            continue

        if (key in scopes and event["project"] == scopes[key]["project"]
                and kind not in {"reset", "refused"} and actor not in authors[key]):
            authors[key].append(actor)
        needs_start = kind in {"failed", "uncertain"} or (kind == "done" and "attempt" in event)
        if needs_start and not attempts.has_start(event):
            gaps.append(dict(action=key, actor=actor, writes=writes, source=event["source"]))
        if kind == "start" or (kind == "done" and valid and current):
            targets = writes if kind == "start" else actions[key]["writes"]
            for held in attempts.collisions(event, attempt, targets):
                other = held["action"]
                if other in scopes and held["project"] == scopes[other]["project"]:
                    invalidate(other, event)
                    failures[other] = "Resolve overlapping work and reset the affected attempt."
                if current:
                    failures[key] = "Resolve overlapping work before retrying."

        if not current:
            signal("different_basis", key, event)
            continue
        if not valid and "attempt" in event and kind != "start":
            # A stale receipt cannot reset, credit or interrupt a newer attempt.
            signal("conflicting_inputs", key, event)
            continue

        state["events"].append(event)
        if valid and kind == "reset":
            invalidate(key, event)
            failures.pop(key, None)
            continue

        action = actions[key]
        if not valid or actor not in workers:
            error = "conflicting_inputs"
        elif kind in {"refused", "failed", "uncertain"}:
            error = kind
        elif key in failures:
            error = "conflicting_inputs"
        elif key in completed:
            if kind == "done" and actor == completed[key]["actor"]:
                continue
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
                active[key] = event
            else:
                if key in active:
                    check_duration(key, event["at"])
                    del active[key]
                completed[key] = event
            continue

        signal(error, key, event)
        invalidate(key, event)
        failures[key] = f"Resolve {error} and record a reset before retrying."

    check_deadlines(state["at"])
    state["held"].update(failures)
    for key, action in actions.items():
        if action["permission"] != "granted" and key not in completed:
            state["held"].setdefault(key, "Confirm project permission before proceeding.")
    for key in active:
        check_duration(key, state["at"])

    # A gap may conceal a reset, another writer or a lost assignment. Restrict
    # the hold to the proven boundary. With no boundary, recheck the source.
    for gap in gaps:
        key = gap["action"]
        affected = list(actions) if key is None else [key]
        for target in affected:
            invalidate(target, None)
        if gap["actor"] is None:
            affected = actions
        else:
            state["reservations"].append(dict(gap, at=state["at"], attempt=None))
        for target in affected:
            state["held"][target] = "Recover the missing attempt history from its source."

    state["outstanding"] = list(attempts.open.values())
    for start in state["outstanding"]:
        key = start["action"]
        if key in active and active[key]["id"] == start["id"]:
            continue
        state["reservations"].append(start)
        if start["writes"] is None:
            gaps.append(dict(action=key, actor=start["actor"], writes=None, source=start["source"]))
        if key in actions and start["project"] == scopes[key]["project"] and key not in completed:
            state["held"].setdefault(key, "Confirm the original writer and delayed delivery have stopped.")


def coordinate(order: dict, state: dict) -> dict:
    """Return the delivery status, proposed schedule and learning report."""
    return _coordinate(order, state)


def _coordinate(order: dict, state: dict, *, occupied: tuple["Claim", ...] = ()) -> dict:
    """Let the caller include unreleased claims when choosing available work."""
    binding, state, actions, scopes, signal = _prepare(order, state)
    _replay(order, state, binding, actions, scopes, signal)
    goals = {g["id"]: "complete" if g["accept"] in state["completed"] else "incomplete"
             for g in order["goals"]}
    for claim in occupied:
        key = claim.action
        if (key in scopes and scopes[key]["project"] == claim.project
                and key not in state["completed"]):
            state["held"].setdefault(key, "Reconcile the existing assignment for this action.")
        # Store records have no start time. Keep them out of observed
        # history and omit details of other projects from the report.
        state["reservations"].append(dict(action=None, actor=claim.worker, at=None,
                                          writes=list(claim.targets), attempt=None))
    plan = schedule(order, state)
    if occupied:
        plan["reservations"] = [r for r in plan["reservations"] if r["start"] is not None]
    report = {"status": "incomplete" if "incomplete" in goals.values() else "complete",
              "goals": goals, "basis": binding, "schedule": plan,
              "outstanding": state["outstanding"], "gaps": state["gaps"],
              "learning": analyze(order, state, plan), "signals": state["signals"]}
    if state["gaps"]:
        # Identify affected actions without exposing the plan's write targets.
        report["gap_write_actions"] = sorted(
            key for key, action in actions.items()
            if any(_overlap(action["writes"], gap["writes"]) for gap in state["gaps"])
        )
    if order["version"] == 2:
        report.update(completed=state["completed"], scopes=scopes)
    return report
