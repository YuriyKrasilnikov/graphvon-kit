"""Version 1 of the local project method. Only load_method performs I/O."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields
from enum import Enum
from graphlib import CycleError, TopologicalSorter
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tomllib
from types import MappingProxyType
from typing import Literal, TypeVar


DEFAULT_PATH = Path(".graphvon/method.toml")


class MethodError(ValueError):
    """An unusable input. Never substitute a starter on a read or parse error."""

    def __init__(self, message: str, *, kind: str = "invalid"):
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class Source:
    revision: str
    owner: str


@dataclass(frozen=True)
class Requirement:
    """One independently checkable condition. The source owns its meaning."""

    source: str
    condition: str
    scopes: tuple[str, ...]
    operations: tuple[str, ...]
    applies: Literal["required", "excluded", "unknown", "conflict"]
    reason: str
    acceptor: str
    revisit: str
    requires: tuple[str, ...] = ()
    shared: tuple[str, ...] = ()
    state_owner: str | None = None


@dataclass(frozen=True)
class Practice:
    """A project mapping to one condition, including a possible alternative."""

    requirement: str
    source: str
    decision: Literal["proposed", "selected", "alternative"]
    view: str
    consumer: str
    owner: str
    mechanism: str
    version: str
    mode: str
    check: str
    preserves: tuple[str, ...] = ()
    state_owner: str | None = None


@dataclass(frozen=True)
class Method:
    version: int
    sources: Mapping[str, Source]
    requirements: Mapping[str, Requirement]
    practices: Mapping[str, Practice]


def _text(value: object, field: str) -> str:
    if (not isinstance(value, str) or not value or value != value.strip()
            or not value.isprintable()):
        raise MethodError(f"Expected nonempty, single-line text for {field}.")
    return value


def _names(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise MethodError(f"Expected an array for {field}.")
    items = tuple(_text(item, field) for item in value)
    if len(set(items)) != len(items):
        raise MethodError(f"Repeated entry in {field}.")
    return items


_Record = TypeVar("_Record", Source, Requirement, Practice)


def _records(data: dict, section: str, record: type[_Record],
             arrays: tuple[str, ...] = ()) -> dict[str, _Record]:
    """The dataclasses define the fields. Only named arrays may contain lists."""
    rows = data.get(section, {})
    if not isinstance(rows, dict):
        raise MethodError(f"Expected a table for {section}.")
    result = {}
    allowed = {field.name for field in fields(record)}
    for key, row in rows.items():
        _text(key, section)
        if not isinstance(row, dict) or row.keys() - allowed:
            raise MethodError(f"Invalid fields in {section}.{key}.")
        values = {}
        for name, value in row.items():
            field = f"{section}.{key}.{name}"
            values[name] = _names(value, field) if name in arrays else _text(value, field)
        try:
            result[key] = record(**values)
        except TypeError:
            raise MethodError(f"Missing fields in {section}.{key}.") from None
    return result


def parse_method(text: str) -> Method:
    """Validate one complete projection, including all unselected mappings."""
    if not isinstance(text, str):
        raise MethodError("Expected TOML text.")
    try:
        data = tomllib.loads(text)
    except (ValueError, RecursionError):
        raise MethodError("Invalid method TOML.") from None
    if type(data.get("version")) is not int:
        raise MethodError("Expected an integer method version.")
    if data["version"] != 1:
        raise MethodError("Unsupported method version.", kind="unsupported")
    if data.keys() - {"version", "sources", "requirements", "practices"}:
        raise MethodError("Unknown method fields.")
    sources = _records(data, "sources", Source)
    rules = _records(data, "requirements", Requirement,
                     ("scopes", "operations", "requires", "shared"))
    practices = _records(data, "practices", Practice, ("preserves",))
    if not rules:
        raise MethodError("Declare at least one requirement.")
    graph = TopologicalSorter()
    for key, rule in rules.items():
        if rule.source not in sources:
            raise MethodError(f"Unknown source for requirement {key}.")
        if rule.applies not in ("required", "excluded", "unknown", "conflict"):
            raise MethodError(f"Unknown applicability for {key}.")
        if not rule.operations or not rule.scopes or ("*" in rule.scopes and len(rule.scopes) > 1):
            raise MethodError(f"Invalid operations or scopes for {key}.")
        parents = rule.requires + rule.shared
        if set(parents) - rules.keys() or set(rule.requires).intersection(rule.shared):
            raise MethodError(f"Unknown or ambiguous dependencies for {key}.")
        graph.add(key, *parents)
    try:
        ordered = {key: rules[key] for key in graph.static_order()}
    except CycleError:
        raise MethodError("Cyclic requirement dependencies.") from None
    for key, practice in practices.items():
        if practice.source not in sources or practice.requirement not in rules:
            raise MethodError(f"Unknown source or requirement for practice {key}.")
        if practice.decision not in ("proposed", "selected", "alternative"):
            raise MethodError(f"Unknown decision for practice {key}.")
        if set(practice.preserves) - set(rules[practice.requirement].shared):
            raise MethodError(f"Undeclared shared constraint in practice {key}.")
    return Method(1, MappingProxyType(sources), MappingProxyType(ordered),
                  MappingProxyType(practices))


def load_method(path: str | Path) -> Method:
    """Read only the requested UTF-8 file. The caller selects the location."""
    if not isinstance(path, (str, Path)) or not str(path) or "\0" in str(path):
        raise MethodError("Expected a declared method path.")
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise MethodError("Expected a regular method file.", kind="inaccessible")
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                text = stream.read().decode("utf-8")
        finally:
            os.close(descriptor)
    except FileNotFoundError:
        raise MethodError("Declared method file missing.", kind="missing") from None
    except (OSError, TypeError):
        raise MethodError("Cannot read declared method file.", kind="inaccessible") from None
    except UnicodeDecodeError:
        raise MethodError("Expected UTF-8 method text.") from None
    return parse_method(text)


class Unavailable(Enum):
    """Report why a source or mechanism version could not be established."""

    UNKNOWN = "unknown"
    MISSING = "missing"
    INACCESSIBLE = "inaccessible"
    CONFLICT = "conflict"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class Evidence:
    """An assessment for a specific work item and check, retained by the caller."""

    basis: str
    outcome: Literal["pass", "fail", "insufficient"]
    assessor: str
    observation: str
    limits: str

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[0-9a-f]{64}", _text(self.basis, "basis")):
            raise MethodError("Invalid evidence basis.")
        if self.outcome not in ("pass", "fail", "insufficient"):
            raise MethodError("Unknown assessment outcome.")
        for name in ("assessor", "observation", "limits"):
            _text(getattr(self, name), name)


@dataclass(frozen=True)
class Hold:
    code: str
    owner: str
    next_step: str
    reference: str


@dataclass(frozen=True)
class Result:
    requirement: Requirement
    source: Source
    choices: tuple[str, ...]
    selected: str | None
    operations: tuple[str, ...]
    basis: str | None
    evidence: Evidence | None
    holds: tuple[Hold, ...]

    @property
    def status(self) -> Literal["held", "excluded", "satisfied"]:
        if self.holds:
            return "held"
        return "excluded" if self.requirement.applies == "excluded" else "satisfied"


@dataclass(frozen=True)
class Resolution:
    results: Mapping[str, Result]
    available: tuple[str, ...]
    held: tuple[str, ...]



@dataclass(frozen=True)
class Facts:
    """Current observations only. Keep the history in the project's own records."""

    sources: Mapping[str, str | Unavailable]
    mechanisms: Mapping[str, str | Unavailable]
    subjects: Mapping[str, str]
    evidence: Mapping[str, Evidence]


def _version_hold(kind: str, key: str, owner: str, expected: str,
                  observations: Mapping[str, str | Unavailable]) -> Hold | None:
    actual = observations.get(key, Unavailable.UNKNOWN)
    if isinstance(actual, Unavailable):
        return Hold(f"{kind}-{actual.value}", owner,
                    f"Resolve the {kind} and verify version {expected}.", key)
    if _text(actual, kind) != expected:
        return Hold(f"{kind}-changed", owner,
                    f"Reconcile the observed version with {expected} and reassess.", key)
    return None


def _coverage(method: Method, scope: str) -> dict[str, set[str]]:
    """Propagate consuming operations back to every prerequisite once."""
    affected = {
        key: set(rule.operations) if scope in rule.scopes or "*" in rule.scopes else set()
        for key, rule in method.requirements.items()
    }
    # parse_method supplies prerequisites first. A reference across a scope
    # boundary still has to be resolved, even without a direct operation here.
    for key in reversed(method.requirements):
        rule = method.requirements[key]
        if rule.applies != "excluded":
            for parent in rule.requires + rule.shared:
                affected[parent].update(affected[key])
    return affected


def _check_practice(method: Method, facts: Facts, key: str, rule: Requirement,
                    choice: str, practice: Practice) -> list[Hold]:
    holds = []
    if practice.source != rule.source:
        source = method.sources[practice.source]
        issue = _version_hold("source", practice.source, source.owner, source.revision, facts.sources)
        if issue:
            holds.append(issue)
    if rule.state_owner is not None and practice.state_owner != rule.state_owner:
        holds.append(Hold("state-owner", rule.state_owner,
                          "Route the change through the declared state owner or revisit the design.", choice))
    for parent in rule.shared:
        if parent not in practice.preserves:
            holds.append(Hold("omitted-shared", practice.owner,
                              "Show how the practice preserves the shared condition.", parent))
    issue = _version_hold("mechanism", practice.mechanism, practice.owner,
                          practice.version, facts.mechanisms)
    if issue:
        holds.append(issue)
    if key not in facts.subjects:
        holds.append(Hold("subject", practice.owner,
                          "Identify the work revision and relevant test conditions.", key))
    return holds


def _basis(method: Method, scope: str, key: str, choice: str, subject: str,
           parents: Mapping[str, Result]) -> str:
    """Bind this check to its inputs. Unselected proposals are not inputs."""
    rule = method.requirements[key]
    practice = method.practices[choice]
    record = {
        "version": method.version, "scope": scope, "subject": subject,
        "requirement": [key, asdict(rule), asdict(method.sources[rule.source])],
        "practice": [choice, asdict(practice), asdict(method.sources[practice.source])],
        "dependencies": {name: result.basis for name, result in parents.items()},
    }
    encoded = json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _resolve_one(method: Method, scope: str, facts: Facts, key: str,
                 choices: tuple[str, ...], operations: set[str],
                 prior: Mapping[str, Result], changed_inputs: set[str]) -> Result:
    rule = method.requirements[key]
    source = method.sources[rule.source]
    evidence = facts.evidence.get(key)
    holds = []
    issue = _version_hold("source", rule.source, source.owner, source.revision, facts.sources)
    if issue:
        holds.append(issue)
    if scope not in rule.scopes and "*" not in rule.scopes:
        holds.append(Hold("scope", source.owner,
                          "Resolve the dependency outside its declared scope.", key))
    if rule.applies in ("unknown", "conflict"):
        holds.append(Hold(rule.applies, source.owner,
                          "Resolve applicability and record the reason.", key))

    selected = [name for name in choices if method.practices[name].decision == "selected"]
    choice = selected[0] if len(selected) == 1 else None
    basis = None
    if rule.applies == "required":
        if not selected:
            proposed = any(method.practices[name].decision == "proposed" for name in choices)
            holds.append(Hold("proposed" if proposed else "uncovered", rule.acceptor,
                              "Select a sufficient practice for this condition.", key))
        elif len(selected) > 1:
            holds.append(Hold("conflict", rule.acceptor,
                              "Resolve competing selections for this condition.", key))
        elif choice is not None:
            holds.extend(_check_practice(method, facts, key, rule, choice, method.practices[choice]))

        parents = {name: prior[name] for name in rule.requires + rule.shared}
        # A check can have a known basis before upstream observations arrive.
        # Its consumers still need every prerequisite to be satisfied.
        if choice is not None and not holds and all(p.basis is not None for p in parents.values()):
            basis = _basis(method, scope, key, choice, facts.subjects[key], parents)
            if evidence is None:
                holds.append(Hold("evidence", rule.acceptor, method.practices[choice].check, key))
            elif evidence.basis != basis:
                changed_inputs.add(key)
                holds.append(Hold("stale", rule.acceptor, method.practices[choice].check, key))
            elif evidence.outcome != "pass":
                holds.append(Hold(evidence.outcome, rule.acceptor, method.practices[choice].check, key))
        elif (not changed_inputs.isdisjoint(parents)
              or any(h.code in ("source-changed", "mechanism-changed") for h in holds)):
            # Consumers may retain evidence even when this check has none.
            changed_inputs.add(key)
            if evidence is not None:
                holds.append(Hold("stale", rule.acceptor,
                                  "Reconcile changed inputs before repeating the check.", key))
        for name, parent in parents.items():
            if parent.status != "satisfied":
                holds.append(Hold("shared" if name in rule.shared else "requires",
                                  rule.acceptor, "Resolve the referenced condition before proceeding.", name))
    return Result(rule, source, choices, choice, tuple(sorted(operations)), basis, evidence, tuple(holds))


def resolve(method: Method, scope: str, facts: Facts) -> Resolution:
    """Evaluate a parsed method for one project scope without reading or writing."""
    if not isinstance(method, Method) or not isinstance(facts, Facts):
        raise MethodError("Expected a parsed method and current facts.")
    for values in (facts.sources, facts.mechanisms, facts.subjects, facts.evidence):
        if not isinstance(values, Mapping):
            raise MethodError("Expected a mapping for each collection of facts.")
    if _text(scope, "scope") == "*":
        raise MethodError("Choose a concrete project scope.")
    for key, value in facts.subjects.items():
        _text(value, "subject")
        if key not in method.requirements:
            raise MethodError("Unknown subject requirement.")
    for key, evidence in facts.evidence.items():
        if key not in method.requirements or not isinstance(evidence, Evidence):
            raise MethodError("Invalid evidence or unknown evidence requirement.")

    choices = {key: [] for key in method.requirements}
    for name, practice in method.practices.items():
        choices[practice.requirement].append(name)
    results = {}
    changed_inputs: set[str] = set()
    covered = set()
    held = set()
    for key, operations in _coverage(method, scope).items():
        if operations:
            result = _resolve_one(method, scope, facts, key, tuple(choices[key]), operations,
                                  results, changed_inputs)
            results[key] = result
            covered.update(operations)
            if result.holds:
                held.update(operations)
    return Resolution(MappingProxyType(results), tuple(sorted(covered - held)), tuple(sorted(held)))
