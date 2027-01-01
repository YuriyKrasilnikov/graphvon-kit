"""Private proposals from reconciled delivery observations.

The caller owns the snapshot and the decisions. Only delivery can apply a
lesson. This analysis neither changes the plan nor authenticates a source.
"""

from collections import defaultdict
import re
from typing import NamedTuple
import unicodedata

from .contracts import Refusal
from .evidence_contracts import fields, identity, string
from .priorities import _count_complete


def practice_decision(value: dict) -> dict:
    """Validate one project record and identify its exact contents without disclosing them.

    The caller retains the local decision, checks its owner, recipient and
    requirement against the independent scope, and verifies subsequent use.
    Support describes the starting observation. Acceptance is a separate check.
    """
    def check_text(text):
        string(text)
        if text.strip() != text or not text.isprintable() or not unicodedata.is_normalized("NFC", text):
            raise Refusal("Use normalized, trimmed, single-line project decision fields.")

    keys = {"practice", "version", "owner", "recipient", "requirement", "basis", "choice",
            "observation", "support", "reason", "next_check", "revisit"}
    fields(value, keys | {"alternatives"})
    for key in keys:
        check_text(value[key])
    if not re.fullmatch(r"[0-9a-f]{64}", value["basis"]):
        raise Refusal("Bind the decision to the current project requirement.")
    if value["choice"] not in {"keep", "reuse", "adapt", "create", "replace", "retire"}:
        raise Refusal("Choose a project practice disposition explicitly.")
    if value["support"] not in {"observed", "reported", "unknown"}:
        raise Refusal("Identify the support for the starting observation.")

    alternatives = value["alternatives"]
    if not isinstance(alternatives, list) or not alternatives:
        raise Refusal("Record which other option the project checked and what it found.")
    seen = {value["practice"]}
    for option in alternatives:
        fields(option, {"practice", "observation"})
        check_text(option["practice"])
        check_text(option["observation"])
        if option["practice"] in seen:
            raise Refusal("Compare distinct alternatives and name the chosen practice separately.")
        seen.add(option["practice"])
    return {"choice": value["choice"], "receipt": identity("graphvon.practice.decision.v1", value)}


class _Investigation(NamedTuple):
    observation: str
    hypothesis: str
    alternative: str
    check: str
    control: str


_INVESTIGATIONS = {
    "missing_action": _Investigation(
        "A referenced action has no definition in this snapshot.",
        "The plan dropped an obligation during decomposition.",
        "The snapshot omitted part of the plan.",
        "Trace the reference through the current order and the full action list.",
        "Repeat with the action restored and with an explicitly revised order."),
    "lost_requirement": _Investigation(
        "A completed result lost a prerequisite.",
        "A reset invalidated downstream evidence.",
        "A conflicting observation called a prior result into question.",
        "Trace the triggering receipt to the affected result through its prerequisites.",
        "Reset an unrelated action and check that this result survives."),
    "missing_review": _Investigation(
        "The required review coverage is missing.",
        "A prerequisite was mistaken for a review.",
        "The project recorded a review outside this plan.",
        "Compare the required set with the declared review targets and actual receipts.",
        "Require independent review of the full set, including indirect inputs."),
    "different_basis": _Investigation(
        "A receipt does not match this delivery.",
        "An earlier receipt was reused after an input changed.",
        "A valid receipt concerns another delivery.",
        "Compare original binding, project, revision, subject and recipient separately.",
        "Keep the other receipt valid for its own unchanged delivery."),
    "premature_result": _Investigation(
        "A result could not be credited at its recorded time.",
        "Work crossed a prerequisite before it was complete.",
        "A prerequisite receipt arrived late or was reset.",
        "Compare actual effect times with dependency receipts and resets.",
        "Repeat with a fresh result after all its inputs are confirmed."),
    "conflicting_inputs": _Investigation(
        "The observation conflicts with assignment conditions or recorded work.",
        "Assignment ignored a reservation or an existing result.",
        "The assigned worker lacks a declared skill.",
        "Compare prior results, resets, active intervals, skills and write sets.",
        "Allow separate workers with disjoint writes to proceed together."),
    "invalid_review": _Investigation(
        "The review does not establish independent acceptance.",
        "An author was assigned to judge the same work.",
        "An attribution record is inaccurate.",
        "Compare reviewer identity with every contributor, including before a reset.",
        "Repeat with an eligible reviewer who did not contribute."),
    "interrupted": _Investigation(
        "Active work was interrupted.",
        "A handoff lost the current execution state.",
        "The project intentionally withdrew the attempt.",
        "Compare the start, reset decision and any outstanding effects.",
        "Keep an intentional reset separate from an unexplained interruption."),
    "refused": _Investigation(
        "The operation was refused.",
        "A dispatch used an outdated eligibility decision.",
        "The refusal correctly enforced a current restriction.",
        "Compare the decision at dispatch with the refusal for this operation.",
        "Preserve the refusal while allowing unrelated eligible work."),
    "failed": _Investigation(
        "The attempt reported failure.",
        "The operation failed on the supplied input.",
        "The observation failed after the operation succeeded.",
        "Check the effect independently before retrying. Compare input version, "
        "read errors, timing limits and the applicable permission decision.",
        "Replay a known good input and separately withhold the observation."),
    "uncertain": _Investigation(
        "The effect is unconfirmed.",
        "The observation channel lost a receipt.",
        "The operation has not finished.",
        "Check the recipient's state and the original attempt before any retry.",
        "Delay the receipt for a successful operation without repeating its effect."),
    "deadline_missed": _Investigation(
        "The order has no confirmed acceptance at the deadline.",
        "Required work or independent review finished late.",
        "Acceptance occurred on time but its receipt was delayed or unusable.",
        "Compare the deadline with prerequisite and review times and the "
        "recipient's record for this revision.",
        "Count acceptance exactly at the deadline as on time."),
    "overdue": _Investigation(
        "The expected window ended without a confirmed result.",
        "The duration estimate omitted waiting for an input.",
        "The work finished but its receipt is delayed.",
        "Compare actual start, wait and completion times with the forecast.",
        "Compare an on-time result with a delayed report of the same result."),
}


def _affected(order: dict, actions: dict) -> dict:
    """Follow effective dependencies, including references to missing work."""
    affected = defaultdict(list)
    for goal in order["goals"]:
        pending = [goal["accept"], *goal["required"]]
        seen = set()
        while pending:
            key = pending.pop()
            if key in seen:
                continue
            seen.add(key)
            affected[key].append(goal)
            if key in actions:
                pending.extend(actions[key]["after"])
    return affected


_SCOPE = ("project", "subject", "recipient", "owner")


def _incidents(state, affected):
    """Use original event order even when a reset shares a timestamp."""
    resets, boundaries = {}, {}
    for event in state["events"]:
        key = event["action"]
        boundaries[event["id"]] = resets.get(key)
        if event["kind"] == "reset":
            resets[key] = event["id"]

    groups = defaultdict(dict)
    classes = defaultdict(set)
    symptoms = {}
    signals = state["signals"]
    origins = state.get("signal_events", [None] * len(signals))
    for signal, event in zip(signals, origins, strict=True):
        code, key, at = signal["code"], signal["action"], signal["at"]
        if at > state["at"]:
            continue
        scopes = defaultdict(list)
        for goal in affected[key]:
            if code == "deadline_missed" and (goal["accept"] != key or goal["deadline"] != at - 1):
                continue
            scope = tuple(goal[field] for field in _SCOPE)
            scopes[scope].append(goal["id"])

        # An unbound receipt cannot supply private provenance to the new owner.
        evidence = {"at": at, "source": signal["source"]}
        episode = ("deadline", at - 1) if code == "deadline_missed" else ("initial", None)
        if code == "different_basis":
            evidence["source"] = None
            episode = ("unbound", event["id"] if event else None)
        elif event:
            scopes = {scope: ids for scope, ids in scopes.items()
                      if all(event.get(f, value) == value for f, value in zip(_SCOPE, scope))}
            evidence.update(event=event["id"], actor=event["actor"], trigger=event["action"],
                            kind=event["kind"], trigger_at=event["at"])
            if code == "refused":
                evidence["receipt"] = identity("graphvon.learning.refusal", event)
            if event["action"] != key:
                episode = ("trigger", event["id"])
            elif event.get("attempt"):
                episode = ("attempt", event["attempt"])
            elif prior := boundaries.get(event["id"]):
                episode = ("after_reset", prior)
            # Invalidating active work can emit a second symptom for one receipt.
            if code == "interrupted":
                code = symptoms.get((key, event["id"]), code)
            else:
                symptoms[key, event["id"]] = code

        if len(scopes) > 1:
            evidence = {"at": at, "source": None}
            episode = ("unbound", None)
        for scope, goals in scopes.items():
            incident = code, key, scope, tuple(goals), episode
            # Keep the primary receipt when interruption repeats the same event.
            observation = at, evidence["source"], evidence.get("event")
            groups[incident].setdefault(observation, evidence)
            classes[code, scope].add(key)
    return groups, classes


def _advice(code):
    if code in {"missing_action", "missing_review"}:
        decision = "Check who decomposed the goal and how they verified coverage."
    elif code in {"deadline_missed", "overdue", "idle", "displaced"}:
        decision = "Check which work the coordinator chose while the outcome was pending."
    else:
        decision = "Check the dispatch, review and retry decisions against the original receipt."
    return {
        "process_decision": decision,
        "investigation": "If the cause is unclear, have the owner request an independent "
                         "check of the original decision and its alternative.",
        "benefit": "Prevent recurrence while keeping valid neighboring work available.",
        "cost": "Compare added check and handoff time with observed rework.",
        "risk": "A broad prerequisite may falsely refuse independent or urgent work.",
        "expiry": "Reassess on a changed revision, decision, owner or recipient.",
        "rollback": "If the control is blocked or the failure recurs, ask the "
                    "owner to retire the guard and renew affected evidence.",
    }


def analyze(order: dict, state: dict, plan: dict) -> dict:
    """Explain the visible signals without treating forecasts as observations."""
    actions = {action["id"]: action for action in state["actions"]}
    affected = _affected(order, actions)
    groups, classes = _incidents(state, affected)

    applied = set(state["applied"])
    guards = defaultdict(list)
    for lesson in state["lessons"]:
        if lesson["id"] in applied:
            guards[lesson["owner"], lesson["code"], lesson["action"]].append(lesson["id"])

    # Count a shared prerequisite once within each goal's effective scope.
    outcomes = {}
    for rank, goal in enumerate(order["goals"]):
        acceptance = state["completed"].get(goal["accept"])
        outcomes[goal["id"]] = {
            **{field: goal[field] for field in _SCOPE},
            "priority": rank, "revision": order["revision"], "actions": [],
            "accepted_at": acceptance["at"] if acceptance else None,
            "deadline": goal["deadline"],
        }
    for key in sorted(affected):
        for goal in affected[key]:
            outcomes[goal["id"]]["actions"].append(key)

    proposals = []
    for (code, key, scope, goals, episode), observations in groups.items():
        case = _INVESTIGATIONS[code]
        evidence = sorted(observations.values(), key=lambda item: item["at"])
        first = evidence[0]
        current = actions.get(key) if first["source"] else None
        audience = dict(zip(_SCOPE, scope))
        proposals.append({
            "code": code, "action": key, "first_at": first["at"],
            "source": first["source"], "revision": order["revision"],
            **audience, "goals": list(goals),
            "episode": {episode[0]: None if code == "different_basis" else episode[1]},
            "observation": case.observation, "evidence": evidence,
            "same_class_actions": sorted(classes[code, scope] - {key}),
            "completed_now": key in state["completed"],
            "unconfirmed_goals": [g for g in goals if outcomes[g]["accepted_at"] is None],
            "guards_to_recheck": sorted(guards[audience["owner"], code, key]),
            "forecast_misses": [g for g in goals if g in plan["missed"]],
            "hypothesis": case.hypothesis, "alternative": case.alternative,
            "check": case.check, "control": case.control,
            "options": [
                current["next"] if current else "Reconcile the plan with the owner.",
                "If the check distinguishes these cases, propose a prerequisite "
                "for this action in a new owner revision.",
            ],
            "action_seconds": current["seconds"][:] if current else None,
            **_advice(code),
        })
    proposals.sort(key=lambda item: (item["code"], item["action"], item["first_at"]))
    return {
        "proposals": proposals, "outcomes": outcomes,
        "applied": list(state["applied"]),
        "limits": [
            "The first evidence marks the earliest supplied divergence. Causes remain hypotheses.",
            "Current status and forecasts cannot establish earlier permissions or decisions.",
            "Matching codes suggest comparison. They do not establish a shared cause.",
            "Check proposals against a new case and a valid control before adoption.",
        ],
    }


def _dispatch_gap(report, worker, proposed, started):
    gaps = report["gaps"]
    if any(gap["actor"] in (None, worker) or gap["action"] in (None, proposed, started)
           for gap in gaps):
        return True
    if "gap_write_actions" not in report:
        # Older reports cannot rule out overlap with the proposed action.
        return any(gap["writes"] != [] for gap in gaps)
    return proposed in report["gap_write_actions"] or started in report["gap_write_actions"]


def opportunities(earlier: dict, later: dict, *, availability=()) -> dict:
    """Check one observed interval between two coordinate reports.

    Each availability record identifies basis, action, worker, start, end and
    source. Its observer confirms the worker and inputs would remain available
    throughout, subject only to the dispatches in this history. Two snapshots
    by themselves cannot establish this.
    """
    before, after = earlier["schedule"], later["schedule"]
    start, end = before["at"], after["at"]
    past, history = before["observed"]["events"], after["observed"]["events"]
    new = history[len(past):]
    if (earlier["basis"] != later["basis"] or end <= start or history[:len(past)] != past
            or any(e["at"] < start for e in new)):
        raise Refusal("Compare consecutive observations on the same basis and history.")

    outcomes = earlier["learning"]["outcomes"]
    goals = defaultdict(list)
    for name in sorted(outcomes, key=lambda g: outcomes[g]["priority"]):
        for key in outcomes[name]["actions"]:
            goals[key].append(name)

    def audience(key):
        first = outcomes[goals[key][0]]
        return {**{field: first[field] for field in (*_SCOPE, "revision")},
                "goals": goals[key], "action": key}

    waits = [{**audience(k), "permission": p, "at": start}
             for k, p in before["permissions"].items()
             if p != "granted" and k in before["holds"] and k in goals]
    proposed = {(a["action"], a["worker"]) for a in before["eligible"]}
    choices = {(a["action"], a["worker"]) for a in before["available"]}
    still_free = {(a["action"], a["worker"]) for a in after["available"]}
    sources = defaultdict(list)
    for record in availability:
        fields(record, {"basis", "action", "worker", "start", "end", "source"})
        key, worker = string(record["action"]), string(record["worker"])
        source = string(record["source"])
        pair = key, worker
        if (record["basis"] != earlier["basis"] or pair not in proposed
                or type(record["start"]) is not int or type(record["end"]) is not int
                or (record["start"], record["end"]) != (start, end)):
            raise Refusal("Identify a proposed worker and exact observation interval.")
        if source not in sources[pair]:
            sources[pair].append(source)

    limits = ["Measure the effect on final acceptance separately."]
    proposals = []
    for pair, observers in sources.items():
        key, worker = pair
        if before["permissions"][key] != "granted" or after["permissions"].get(key) != "granted":
            continue
        activity = [e for e in new if e["at"] < end
                    and (e["action"] == key or e["actor"] == worker)]
        if not activity and pair in still_free:
            code = "idle"
            evidence = {"observation": "The proposed worker stayed idle despite eligible work.",
                        "hypothesis": "The coordinator did not dispatch an available prerequisite."}
        elif len(activity) == 1:
            event = activity[0]
            other = event["action"]
            if (event["kind"] != "start" or event["at"] != start or other == key
                    or (other, worker) not in choices
                    or not any(r["worker"] == worker and r["action"] == other
                               and r["start"] == start for r in after["reservations"])):
                continue
            urgent, optional = outcomes[goals[key][0]], outcomes[goals[other][0]]
            if (urgent["priority"] >= optional["priority"]
                    or any(urgent[f] != optional[f] for f in _SCOPE)):
                continue
            # A reservation survives a lost release. Preserve the observed
            # choice without inferring occupancy across a relevant gap.
            if any(_dispatch_gap(report, worker, key, other) for report in (earlier, later)):
                limits.append(f"Displacement time for {key} is unknown. "
                              f"Reconcile gaps around start {event['id']}.")
                continue
            code = "displaced"
            evidence = {"observation": "Lower-priority work occupied the proposed worker.",
                        "hypothesis": "The coordinator filled a slot needed by an earlier goal.",
                        "other_action": other, "event": event["id"]}
        else:
            continue
        proposals.append({
            **audience(key), **evidence, **_advice(code),
            "code": code, "worker": worker, "sources": observers,
            "decision_at": start, "first_at": end, "unused_seconds": end - start,
            "alternative": "A permission change or an unobserved reservation prevented dispatch.",
            "options": ["Check the observed restrictions with the owner.",
                        "Reserve the eligible worker for this goal at the next dispatch."],
            "check": "Verify the original grant and occupied inputs. Replay the proposed worker "
                     "on the same inputs and compare both recipients' acceptance times.",
            "control": "Preserve a real permission wait and any work that fits without delay.",
        })
    return {"proposals": proposals, "permission_waits": waits,
            "limits": limits}


def measure(report: dict, goal: str, *, started_at: int, reviews=()) -> dict:
    """Measure one trial from the start of the goal's observed history.

    A review names the refusal receipt from proposal evidence, its delivery
    basis, the independent decision source and a boolean false_hold outcome.
    The caller verifies review independence and compares the prior, changed
    and withdrawn practice on separate, matched cases. Exact repeated work
    also requires complete action history, including in saved older reports.
    """
    learning, schedule = report["learning"], report["schedule"]
    if string(goal) not in learning["outcomes"]:
        raise Refusal("Select a goal in this delivery.")
    outcome = learning["outcomes"][goal]
    observed = schedule["observed"]
    actions = set(outcome["actions"])
    accepted = outcome["accepted_at"]
    if (type(started_at) is not int or not 0 <= started_at <= schedule["at"]
            or (accepted is not None and accepted < started_at)
            or any(e["at"] < started_at for e in observed["events"] if e["action"] in actions)):
        raise Refusal("Start the trial before its observations on the same clock.")

    cards = [p for p in learning["proposals"] if goal in p["goals"]]
    refusals = [p for p in cards if p["code"] == "refused"]
    receipts = {e["receipt"]: (i, e["event"]) for i, p in enumerate(refusals)
                for e in p["evidence"] if "receipt" in e}
    decisions = {}
    for review in reviews:
        fields(review, {"basis", "receipt", "source", "false_hold"})
        name, source = string(review["receipt"]), string(review["source"])
        verdict = review["false_hold"]
        index, event = receipts.get(name, (None, None))
        if (review["basis"] != report["basis"] or index is None
                or type(verdict) is not bool or index in decisions):
            raise Refusal("Bind one independent decision to each reviewed refusal episode.")
        decisions[index] = {"event": event, "source": source, "false_hold": verdict}

    confirmed = defaultdict(list)
    for index, refusal in enumerate(refusals):
        if index in decisions and decisions[index]["false_hold"]:
            confirmed[refusal["action"]].append(decisions[index])
    rows = [observed["by_action"].get(k, {}) for k in actions]
    cost = [row.get("worker_seconds") for row in rows]
    attempts = [observed["by_action"].get(key, {}).get("attempts")
                if _count_complete(key, report.get("gaps", ())) else None
                for key in actions]
    pending = len(refusals) - len(decisions)
    return {
        **{field: outcome[field] for field in (*_SCOPE, "revision")}, "goal": goal,
        "deadline_misses": sum(p["code"] == "deadline_missed" for p in cards),
        "false_holds": None if pending else sum(map(len, confirmed.values())),
        "unreviewed_holds": pending, "reviewed_holds": list(decisions.values()),
        "repeated_avoidable_holds": {k: v for k, v in confirmed.items() if len(v) > 1},
        "repeat_work": None if None in attempts else sum(max(0, n - 1) for n in attempts),
        "worker_seconds": None if None in cost else sum(cost),
        "time_to_acceptance": None if accepted is None else accepted - started_at,
    }
