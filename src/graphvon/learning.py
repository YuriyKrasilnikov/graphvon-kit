"""Private proposals from reconciled delivery observations.

The caller owns the snapshot and the decisions. Only delivery can apply a
lesson. This analysis neither changes the plan nor authenticates a source.
"""

from collections import defaultdict
from typing import NamedTuple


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


def analyze(order: dict, state: dict, plan: dict) -> dict:
    """Explain the visible signals without treating forecasts as observations."""
    actions = {action["id"]: action for action in state["actions"]}
    affected = _affected(order, actions)
    groups = defaultdict(list)
    classes = defaultdict(set)
    for signal in state["signals"]:
        code, key = signal["code"], signal["action"]
        groups[code, key].append(signal)
        classes[code].add(key)

    applied = set(state["applied"])
    guards = defaultdict(list)
    for lesson in state["lessons"]:
        if lesson["id"] in applied:
            guards[lesson["code"], lesson["action"]].append(lesson["id"])

    proposals = []
    for (code, key), signals in sorted(groups.items()):
        case = _INVESTIGATIONS[code]
        goals = affected[key]
        if code == "deadline_missed":
            # Shared acceptance can satisfy goals with different deadlines.
            deadlines = {signal["at"] - 1 for signal in signals}
            goals = [goal for goal in goals
                     if goal["accept"] == key and goal["deadline"] in deadlines]
        first = min(signals, key=lambda signal: signal["at"])
        current = actions.get(key)
        proposals.append({
            "code": code, "action": key, "first_at": first["at"],
            "source": first["source"], "revision": order["revision"],
            "owner": goals[0]["owner"],
            "goals": [goal["id"] for goal in goals],
            "project": goals[0]["project"],
            "subject": goals[0]["subject"], "recipient": goals[0]["recipient"],
            "observation": case.observation,
            "evidence": [{"at": item["at"], "source": item["source"]}
                         for item in sorted(signals, key=lambda signal: signal["at"])],
            "same_class_actions": sorted(classes[code] - {key}),
            "completed_now": key in state["completed"],
            "unconfirmed_goals": [goal["id"] for goal in goals
                                  if goal["accept"] not in state["completed"]],
            "guards_to_recheck": sorted(guards[code, key]),
            "forecast_misses": [goal["id"] for goal in goals if goal["id"] in plan["missed"]],
            "hypothesis": case.hypothesis, "alternative": case.alternative,
            "check": case.check, "control": case.control,
            "options": [
                current["next"] if current else "Reconcile the plan with the owner.",
                "If the check distinguishes these cases, propose a prerequisite "
                "for this action in a new owner revision.",
            ],
            "action_seconds": current["seconds"][:] if current else None,
            "cost": "Compare added check and handoff time with observed rework.",
            "risk": "A broad prerequisite may delay independent or urgent work.",
            "rollback": "If the control is blocked or the failure recurs, ask the "
                        "owner to retire the guard and renew affected evidence.",
        })
    return {
        "proposals": proposals,
        "applied": list(state["applied"]),
        "limits": [
            "First times refer to supplied observations only. Missing data cannot prove failure.",
            "Matching codes suggest comparison. They do not establish a shared cause.",
            "Check proposals against a new case and a valid control before adoption.",
        ],
    }
