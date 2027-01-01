"""One bounded pass in an already authorized, cooperating application.

The application owns the original order, complete event stream, appointment,
stop controls and recipient evidence. All Client methods must be read-only.
The application must serialize revocation and fencing through its direct
submit operation. A concurrent recovery must never attest sender_stopped
while a previous submitter can resume. Every participant uses the same
ClaimStore. This module starts no processes, queues or background listeners.
"""

from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from graphlib import TopologicalSorter
import re
from typing import Literal, Protocol
import unicodedata

from .claims import Claim, ClaimStore
from .contracts import Refusal, canonical_json, parse_json
from .delivery import _coordinate, coordinate
from .evidence_contracts import fields, identity
from .method import Assessment, Facts, Method, _coverage, resolve


@dataclass(frozen=True)
class Appointment:
    """Observed worker, scope and operator decision for this exact attempt.

    The application reads authority and controls independently. These refer
    to the current decision and effective checks, including route version
    and any required prior review. The claim binds the actual worker.
    """

    claim: Claim
    session: str
    mode: Literal["running", "recovered", "unloaded", "closed"]
    route: Literal["direct", "queue"]
    authority: str
    controls: str
    permitted: bool
    stopped: bool
    # Only dispatch fills this field on the copy handed to submit.
    practice_decision: str | None = None


@dataclass(frozen=True)
class Receipt:
    """The actual destination's evidence for one attempt and originating session.

    A present effect identifies the native submission through the source
    of its start event. A reviewer's explicit acceptance concerns the exact
    input attempts in the intent. For absence, inspect the destination at
    the current state time and exclude all prior writers and delayed sends.
    A fresh submitter must still own the send. Releasing a claim additionally
    requires evidence that this submitter can no longer act and permission
    to record the release.
    """

    claim: Claim
    session: str
    evidence: str
    outcome: Literal["absent", "present", "unknown"]
    observed_at: int
    effect_at: int | None
    submission: str | None
    sender_stopped: bool
    writer_stopped: bool
    no_delayed_delivery: bool
    release_permitted: bool
    accepted: bool | None = None


@dataclass(frozen=True)
class Recovery:
    """The previous owner supplies the exact removed claim and its authorized reader."""

    claim: Claim
    recipient: Callable[[Claim], Receipt | None]


@dataclass(frozen=True)
class PracticeRequirement:
    """The owner's current service mapping, independent of the operator's review."""

    project: str
    action: str
    service: str
    scope: str
    operation: str
    requirement: str
    applicability: str
    expected: Method


@dataclass(frozen=True)
class PracticeReview:
    """A reusable assessment for the owner's declared applicability."""

    subject: str
    method: Method
    facts: Facts
    assessments: Mapping[str, Assessment]


@dataclass(frozen=True)
class PracticeUse:
    """Read the retained send and recipient records for one actual operation.

    The host joins the original observations. Neither decision may be
    reconstructed from the current practice on restart.
    """

    claim: Claim
    session: str
    source: str
    sent_decision: str
    submission: str
    effect_at: int
    effect_decision: str
    evidence: str
    release_evidence: str


def practice_subject(rule: PracticeRequirement) -> str:
    """Keep a review reusable while the owner confirms the same applicability."""
    return identity("graphvon.dispatch.practice.v1", [
        rule.project, rule.service, rule.scope, rule.operation, rule.requirement, rule.applicability,
    ])


_SCOPE = ("project", "action", "owner", "recipient", "requirement", "revision")
_RULE = {*_SCOPE, "reviewer", "decision", "receipt"}


def _practice_name(value):
    return _text(value) and value == value.strip() and unicodedata.is_normalized("NFC", value)


def practice_basis(rule: dict) -> str:
    """Identify the owner's service operation independently of the proposed practice."""
    if not isinstance(rule, dict) or rule.keys() not in (set(_SCOPE), _RULE):
        raise Refusal("Supply the exact project practice scope.")
    for name in _SCOPE:
        if not _practice_name(rule[name]):
            raise Refusal("Use normalized, trimmed project practice scope fields.")
    return identity("graphvon.practice.scope.v1", [rule[name] for name in _SCOPE])


def practice_rule(inventory: dict, source: str, claim: Claim) -> dict:
    """Select an explicit owner rule for a reservation, including a declared exception."""
    fields(inventory, {"version", "source", "actions"})
    if (type(inventory["version"]) is not int or inventory["version"] != 1
            or inventory["source"] != source or not isinstance(inventory["actions"], list)):
        raise Refusal("Restore the approved inventory for this reservation source.")
    matches = [r for r in inventory["actions"] if isinstance(r, dict)
               and (r.get("project"), r.get("action")) == (claim.project, claim.action)]
    if len(matches) != 1:
        raise Refusal("Have the project owner identify this action exactly once in the independent inventory.")
    rule = matches[0]
    if rule.get("recipient") != claim.recipient or not _practice_name(rule.get("owner")):
        raise Refusal("Check the responsible owner and intended recipient for this action.")
    if rule.get("requirement") is None:
        fields(rule, {"project", "action", "owner", "recipient", "requirement"})
    else:
        fields(rule, _RULE)
        practice_basis(rule)
        if (not _practice_name(rule["reviewer"]) or rule["reviewer"] in (claim.worker, rule["owner"])
                or claim.worker == rule["owner"]):
            raise Refusal("Require a decision owner and an independent reviewer separate from the worker.")
    return rule


def practice_claim(claim: Claim, rule: dict, decision: dict) -> Claim:
    """Bind a local decision to this attempt without changing its delivery intent."""
    from .learning import practice_decision

    checked = practice_decision(decision)
    if (decision["basis"] != practice_basis(rule) or checked["receipt"] != rule["receipt"]
            or any(decision[k] != rule[k] for k in ("owner", "recipient", "requirement"))):
        raise Refusal("The practice or its scope has changed. Obtain a current independent decision.")
    if decision["support"] != "observed":
        raise Refusal("Verify the reported or unknown observation before reserving this operation.")
    binding = identity("graphvon.practice.claim.v1", [claim.record(), rule["reviewer"], checked["receipt"]])
    return replace(claim, basis=canonical_json({"prior": claim.basis, "practice": binding}))


class Client(Protocol):
    """Use independent current inputs, including every original obligation."""

    def order(self) -> dict: ...
    def state(self) -> dict: ...
    def appointment(self, project: str, action: str) -> Appointment | None: ...
    def recipient(self, claim: Claim) -> Receipt | None: ...
    def practice_requirement(self, project: str, action: str) -> PracticeRequirement | None: ...
    def practice(self, project: str, action: str, subject: str) -> PracticeReview | None: ...
    def practice_use(self, claim: Claim) -> PracticeUse | None: ...


def _parents(order, state):
    parents = {a["id"]: set(a["after"] + a["review"]) for a in state["actions"]}
    for guard in order["guards"]:
        if guard["action"] in parents:
            parents[guard["action"]].add(guard["guard"])
    return parents


def _origin(basis, subject, revision):
    return identity("graphvon.dispatch.origin.v1", [basis, subject, revision])


def _basis(intent, session, origin):
    # Retain a comparable digest of the original native scope in the claim.
    # The current order may already describe a different assignment.
    return canonical_json({
        "origin": origin,
        "session": identity("graphvon.dispatch.session.v2", [intent, session, origin]),
    })


def _binding(analysis, parents, action, session, revision):
    completed = analysis["completed"]
    if action not in parents or not parents[action] <= completed.keys():
        raise Refusal("Identify the completed inputs to this operation.")
    inputs = {key: completed[key].get("attempt") for key in parents[action]}
    if None in inputs.values() or not _text(session):
        raise Refusal("Identify the actual session and every input attempt.")
    intent = identity("graphvon.dispatch.intent.v1", [analysis["basis"][action], inputs])
    origin = _origin(analysis["basis"][action], analysis["scopes"][action]["subject"], revision)
    return {"intent": intent, "basis": _basis(intent, session, origin)}


def binding(order: dict, state: dict, action: str, session: str) -> dict:
    """Identify the requested effect and session for an external appointment."""
    analysis = coordinate(order, state)
    if order["version"] != 2:
        raise Refusal("Identify direct assignments with version 2 records.")
    return _binding(analysis, _parents(order, state), action, session, order["revision"])


def _text(value):
    return type(value) is str and value.isprintable() and bool(value.strip())


def _receipt(recipient, claim, now, events):
    try:
        material = fields(parse_json(claim.basis), {"origin", "session"})
    except Refusal:
        return None
    origin = material["origin"]
    if not _text(origin) or not re.fullmatch(r"[0-9a-f]{64}", origin):
        return None
    try:
        fact = recipient(claim)
    except Exception:
        return None
    if (type(fact) is not Receipt or fact.claim != claim or not _text(fact.evidence)
            or not _text(fact.session) or _basis(claim.intent, fact.session, origin) != claim.basis
            or type(fact.observed_at) is not int or not 0 <= fact.observed_at <= now
            or fact.writer_stopped is not True or fact.no_delayed_delivery is not True):
        return None
    present = fact.outcome == "present"
    if present:
        if (not _text(fact.submission) or type(fact.effect_at) is not int
                or not 0 <= fact.effect_at <= fact.observed_at):
            return None
    elif (fact.outcome != "absent" or fact.effect_at is not None
          or fact.accepted is not None or fact.observed_at != now):
        return None

    # A lost notification can leave no native event. A known event must
    # agree with the receipt before either releasing or crediting this work.
    for row in events.get(claim.attempt, ()):
        if _origin(row["basis"], row["subject"], row["revision"]) != origin:
            return None
        if ((row["project"], row["action"], row["actor"], row["recipient"])
                != (claim.project, claim.action, claim.worker, claim.recipient)):
            return None
        if row["kind"] == "start":
            if (set(row["writes"]) != set(claim.targets)
                    or (fact.submission is not None and fact.submission != row["source"])
                    or (present and fact.effect_at < row["at"])):
                return None
        if row["kind"] == "done" and (not present or fact.effect_at > row["at"]):
            return None
        if row["kind"] == "release" and (row["outcome"] == "done") != present:
            return None
    return fact


def _conflict(claim, occupied):
    writes = occupied["writes"]
    same_project = occupied.get("project", claim.project) == claim.project
    return ((occupied["action"] == claim.action and same_project)
            or occupied["actor"] in (None, claim.worker)
            or (writes is None and bool(claim.targets))
            or bool(set(claim.targets).intersection(writes or ())))


class _Snapshot:
    def __init__(self, client, store, *, owned=None):
        self.client = client
        try:
            self.order = deepcopy(client.order())
            self.state = deepcopy(client.state())
        except Exception:
            raise Refusal("Have the coordinator restore the order and observed work before retry.") from None
        self.history = {}
        self.latest = {}
        for row in store.inspect():
            fields = dict(row)
            release = fields.pop("release")
            claim = Claim.from_record(fields)
            self.history[claim.attempt] = claim, release
            self.latest[claim.project, claim.action] = claim.attempt
        self.occupied = tuple(claim for claim, release in self.history.values()
                              if release is None and claim != owned)
        self.analysis = _coordinate(self.order, self.state, occupied=self.occupied)
        if self.order["version"] != 2:
            raise Refusal("Use current version 2 history for direct handoff.")
        self.scopes = self.analysis["scopes"]
        self.completed = self.analysis["completed"]
        self.parents = _parents(self.order, self.state)
        self.actions = {a["id"]: a for a in self.state["actions"]}
        self.now = self.state["at"]
        self.events = {}
        for event in self.state["events"]:
            if event["at"] <= self.now:
                self.events.setdefault(event["attempt"], []).append(event)
        self.receipts = {}
        self.holds = {}
        for claim, _ in self.history.values():
            if (claim.action in self.scopes
                    and self.scopes[claim.action]["project"] == claim.project):
                self.receipts[claim.attempt] = _receipt(
                    client.recipient, claim, self.now, self.events)
        self.verified = set()
        self.decisions: dict[str, str] = {}
        for key in TopologicalSorter(self.parents).static_order():
            if key in self.completed:
                self._verify(key, self.completed[key])

    def hold(self, key, reason, retry):
        self.holds[key] = {"owner": self.scopes[key]["owner"], "reason": reason,
                           "next": self.actions.get(key, {}).get("next", retry), "retry": retry}

    def recover(self, store, recovery):
        changed = False
        facts = self.receipts.copy()
        for request in recovery:
            claim = request.claim
            if (claim.attempt not in facts and self.history.get(claim.attempt) == (claim, None)):
                # No foreign claim or evidence goes to the current project.
                facts[claim.attempt] = _receipt(request.recipient, claim, self.now, self.events)
        for attempt, fact in facts.items():
            claim, release = self.history[attempt]
            if (release is None and fact is not None and fact.sender_stopped is True
                    and fact.release_permitted is True):
                try:
                    store.release(claim, outcome=fact.outcome, evidence=fact.evidence,
                                  writer_stopped=fact.writer_stopped,
                                  no_delayed_delivery=fact.no_delayed_delivery)
                except Refusal:
                    continue
                changed = True
        return changed

    def _matches(self, key, claim, session, actor):
        scope = self.scopes[key]
        return (claim.action == key and claim.project == scope["project"]
                and claim.recipient == scope["recipient"] and claim.worker == actor
                and set(claim.targets) == set(self.actions[key]["writes"])
                and self.parents[key] <= self.verified
                and _binding(self.analysis, self.parents, key, session, self.order["revision"])
                == {"intent": claim.intent, "basis": claim.basis})

    def _settled(self, attempt):
        fact = self.receipts.get(attempt)
        if fact is not None and fact.sender_stopped is True:
            _, release = self.history[attempt]
            # The release keeps its original evidence. New inspections may
            # carry distinct references for the same confirmed outcome.
            if release and release["outcome"] == fact.outcome:
                return fact
        return None

    def _practice(self, claim: Claim) -> bool:
        """Resolve the obligation before consulting evidence for that operation."""
        key = claim.action
        retry = "Confirm the service mapping with its owner and obtain the applicable independent review."
        try:
            rule = self.client.practice_requirement(claim.project, key)
            if (type(rule) is not PracticeRequirement or (rule.project, rule.action) != (claim.project, key)
                    or not all(_text(v) for v in (rule.service, rule.scope, rule.operation,
                                                  rule.requirement, rule.applicability))):
                self.hold(key, "Missing or misdirected service requirement.", retry)
                return False
            required = rule.expected.requirements.get(rule.requirement)
            if (required is None or required.applies != "required"
                    or rule.operation not in _coverage(rule.expected, rule.scope)[rule.requirement]):
                self.hold(key, "The owner's scope does not require this review for the action.", retry)
                return False
            subject = practice_subject(rule)
            review = self.client.practice(claim.project, key, subject)
            if type(review) is not PracticeReview or review.subject != subject:
                self.hold(key, "Missing or stale service practice review.", retry)
                return False
            result = resolve(review.method, rule.scope, review.facts, expected=rule.expected,
                             assessments=review.assessments)
            assessed = result.results[rule.requirement]
            if (rule.operation not in result.available or assessed.status != "satisfied"
                    or assessed.assessment is None or assessed.assessment.subject != subject
                    or assessed.assessment.assessor == claim.worker):
                self.hold(key, "Required service review is absent, stale, negative or not independent.", retry)
                return False
            # The capability must survive the last check before submit.
            # Its record can only be read after a confirmed effect.
            if not callable(getattr(self.client, "practice_use", None)):
                self.hold(key, "The service cannot read its original practice evidence.",
                          "Connect the client's practice_use reader and reconcile any existing attempt.")
                return False
            # The decision applies to one attempt, even when its supporting
            # assessment also applies to other work. Include only dependencies.
            inputs = {name: (row.basis, asdict(row.assessment) if row.assessment else None)
                      for name, row in result.results.items() if rule.operation in row.operations}
            self.decisions[key] = identity("graphvon.dispatch.practice-use.v1", [
                claim.record(), subject, inputs,
                {parent: self.decisions[parent] for parent in self.parents[key]},
            ])
        except Exception:
            self.hold(key, "Cannot verify this service's practice before proceeding.", retry)
            return False
        return True

    def _witnessed(self, fact: Receipt) -> bool:
        claim = fact.claim
        try:
            use = self.client.practice_use(claim)
        except Exception:
            use = None
        # _receipt matched the native start source to the actual submission.
        # A fresh observation can have another reference. Retain both.
        decision = self.decisions[claim.action]
        release = self.history[claim.attempt][1]
        if (type(use) is not PracticeUse or use.claim != claim or use.session != fact.session
                or use.source != fact.submission or use.submission != fact.submission
                or type(use.effect_at) is not int or use.effect_at != fact.effect_at
                or use.evidence != fact.evidence or use.release_evidence != release["evidence"]
                or use.sent_decision != decision or use.effect_decision != decision):
            self.hold(claim.action, "The original send and effect do not confirm the current service review.",
                      "Reconcile the original sender and recipient records without repeating the effect.")
            return False
        return True

    def _verify(self, key, event):
        attempt = event.get("attempt")
        fact = self._settled(attempt)
        if (fact is None or fact.outcome != "present"
                or not any(e["kind"] == "start" for e in self.events.get(attempt, ()))
                or self.latest.get((fact.claim.project, key)) != attempt
                or any(e["attempt"] == attempt for e in self.analysis["outstanding"])
                or not self._matches(key, fact.claim, fact.session, event["actor"])):
            self.hold(key, "Unconfirmed recipient effect or prerequisite.",
                      "Reconcile the original claim, events, inputs and recipient.")
        elif self.actions[key]["review"] and fact.accepted is not True:
            self.hold(key, "Independent acceptance is missing or negative.",
                      "Obtain the independent decision on the exact reviewed attempts.")
        elif self._practice(fact.claim) and self._witnessed(fact):
            self.verified.add(key)

    def check(self, key, worker, *, owned=None):
        if owned is not None and (key != owned.action or not self._available(owned, owned)):
            return None
        project = self.scopes[key]["project"]
        try:
            app = self.client.appointment(project, key)
        except Exception:
            app = None
        if (type(app) is not Appointment or type(app.claim) is not Claim
                or not _text(app.session) or not self._matches(key, app.claim, app.session, worker)):
            self.hold(key, "Missing or changed appointment, scope or input.",
                      "Verify the actual worker, original order and completed inputs.")
        elif app.practice_decision is not None:
            self.hold(key, "The appointment cannot supply its own practice decision.",
                      "Read the current service requirement and review independently.")
        elif app.route != "direct":
            self.hold(key, "Queued or unknown routes cannot submit directly.",
                      "Select a qualified direct path before the first operation.")
        elif app.mode not in ("running", "recovered"):
            mode = app.mode if app.mode in ("unloaded", "closed") else "unconfirmed"
            self.hold(key, f"The client session is {mode}.",
                      "Confirm a qualified running or recovered direct session.")
        elif (app.permitted is not True or app.stopped is not False
              or not _text(app.authority) or not _text(app.controls)
              or self.actions[key]["permission"] != "granted"):
            self.hold(key, "Permission, controls or stop state prevent submission.",
                      "Confirm current scope, authority, controls and withdrawal of any stop.")
        elif owned is not None:
            # The final review follows the store read in advance.
            return app
        elif self._available(app.claim, None) and self._practice(app.claim):
            return app
        return None

    def _available(self, claim, owned):
        key = claim.action
        if claim.attempt in self.events:
            self.hold(key, "An event already names this attempt.",
                      "Reconcile the original operation and use a new attempt for an authorized retry.")
            return False
        if owned is not None and self.history.get(claim.attempt) != (claim, None):
            self.hold(key, "The submitting claim changed.", "Reconcile the committed owner.")
            return False
        if any(_conflict(claim, row) for row in self.analysis["outstanding"] + self.analysis["gaps"]):
            self.hold(key, "Possible earlier owner.", "Reconcile active work and gaps in history.")
            return False
        for previous, release in self.history.values():
            same = (previous.project, previous.action) == (claim.project, key)
            if previous == owned:
                continue
            if release is None and (same or previous.worker == claim.worker
                                    or set(previous.targets).intersection(claim.targets)):
                self.hold(key, "A reservation remains active.",
                          "Check the recipient, prior sender, writer and delayed delivery.")
                return False
            if (previous.attempt == claim.attempt or
                    (same and previous.intent == claim.intent and release["outcome"] == "present")):
                self.hold(key, "Previously claimed attempt or delivered effect.",
                          "Reconcile the original events and receipt before any new attempt.")
                return False
        if (owned is None and self.latest.get((claim.project, key))
                != (claim.retry_of or claim.supersedes)):
            self.hold(key, "The previous appointment is missing or stale.",
                      "Name the latest settled attempt for retry or replacement.")
            return False
        for prior, outcome in ((claim.retry_of, "absent"), (claim.supersedes, "present")):
            if prior is not None:
                fact = self._settled(prior)
                if (not fact or fact.outcome != outcome
                        or (fact.claim.project, fact.claim.action) != (claim.project, key)):
                    self.hold(key, "Previous effect is uncertain.",
                              "Recheck the original destination and exclude every late writer.")
                    return False
        fact = _receipt(self.client.recipient, claim, self.now, self.events)
        if (fact is None or fact.outcome != "absent" or fact.submission is not None
                or fact.sender_stopped is not False):
            self.hold(key, "Fresh absence or exclusive submission is unconfirmed.",
                      "Check the recipient, sender, earlier writer and delayed delivery.")
            return False
        return True

    def select(self, excluded, *, owned=None):
        # Replan after holding an operation so its idle worker can serve a
        # different project. Never promote a future estimate to an assignment.
        blocked = set(excluded) - self.completed.keys()
        while True:
            state = dict(self.state, actions=[
                dict(a, permission="held") if a["id"] in blocked else a
                for a in self.actions.values()])
            analysis = (_coordinate(self.order, state, occupied=self.occupied)
                        if blocked else self.analysis)
            plan = analysis["schedule"]
            for step in plan["eligible"]:
                key = step["action"]
                if step["start"] <= self.now and key not in blocked:
                    app = self.check(key, step["worker"], owned=owned)
                    if app is not None or owned is not None:
                        return app
                    blocked.add(key)
                    break
            else:
                return None

    def _intersects(self, key):
        row = self.actions.get(key)
        if not row:
            return False
        workers = {w["id"] for w in self.state["workers"] if row["skill"] in w["skills"]}
        return any(c.worker in workers or set(c.targets).intersection(row["writes"])
                   or (c.project == self.scopes[key]["project"] and c.action == key)
                   for c in self.occupied)

    def report(self, attempts, failures, candidate=None):
        for key in self.scopes:
            if (key in self.verified or key in self.holds
                    or (candidate and candidate.claim.action == key)):
                continue
            reason = self.analysis["schedule"]["holds"].get(key, "Waiting for an eligible assignment.")
            if key in failures:
                reason = failures[key]
            retry = "Reconcile the current operation and recheck eligibility."
            if self._intersects(key):
                retry = ("Have the original reservation owner check the recipient and all senders. "
                         "For removed work use its exact claim and authorized reader.")
            self.hold(key, reason, retry)
        goals = {g["id"]: "accepted" if g["accept"] in self.verified else "pending"
                 for g in self.order["goals"]}
        active = [claim.record() for claim, release in self.history.values()
                  if release is None and claim.attempt in self.receipts]
        return {"goals": goals, "holds": self.holds, "attempts": attempts, "active": active,
                "ready": asdict(candidate) if candidate else None,
                "receipts": {k: asdict(v) if v else None for k, v in self.receipts.items()},
                "releases": {k: self.history[k][1] for k in self.receipts if self.history[k][1]},
                "analysis": self.analysis}


def observe(client: Client, store: ClaimStore) -> dict:
    """Reread direct-session evidence without claiming, releasing or sending."""
    current = _Snapshot(client, store)
    return current.report([], {}, current.select(set()))


def advance(client: Client, store: ClaimStore, submit: Callable[[Appointment], None], *,
            recovery: tuple[Recovery, ...] = ()) -> dict:
    """Try each originally scoped operation at most once. Reread after every effect.

    The host maps an appointment to one fixed, authorized direct operation.
    Serialize review changes and revocation with the actual send.
    A reply cannot establish receipt. Loss of the reply leaves the
    original claim recoverable from the same store on the next pass.
    To reconcile a removed operation, pass its prior claim and authorized
    recipient reader. Its owner verifies the release in the original store.
    """
    if not isinstance(recovery, tuple) or any(
            type(r) is not Recovery or type(r.claim) is not Claim or not callable(r.recipient)
            for r in recovery):
        raise Refusal("Identify exact prior claims and their authorized readers.")
    current = _Snapshot(client, store)
    original = current.analysis["basis"]
    attempts, failures = [], {}
    while True:
        if current.recover(store, recovery):
            current = _Snapshot(client, store)
        recovery = ()
        changed = {key for key, value in current.analysis["basis"].items()
                   if original.get(key) != value}
        for key in changed:
            current.hold(key, "Scope changed during this pass.", "Restart with the revised order.")
        app = current.select(changed | failures.keys())
        if app is None:
            return current.report(attempts, failures)
        claim = app.claim
        key = claim.action
        failures[key] = f"Reconcile the recipient and possible delivery of attempt {claim.attempt}."
        try:
            store.claim(claim)
        except Refusal:
            failures[key] = "The store refused the claim. Reconcile previous attempts and occupancy."
        else:
            fresh = _Snapshot(client, store, owned=claim)
            other = (changed | failures.keys() | current.holds.keys()) - {key}
            if (fresh.select(other, owned=claim) != app
                    or not any(row == dict(claim.record(), release=None) for row in store.inspect())
                    or not fresh._practice(claim)
                    or fresh.decisions[key] != current.decisions[key]):
                failures[key] = fresh.holds.get(key, {}).get(
                    "reason", "Assignment or service review changed before submission. Reconcile the claim.")
            else:
                app = replace(app, practice_decision=fresh.decisions[key])
                attempts.append({"appointment": asdict(app), "reply": "unknown"})
                try:
                    submit(app)
                except Exception:
                    pass
                else:
                    attempts[-1]["reply"] = "returned"
        current = _Snapshot(client, store)
