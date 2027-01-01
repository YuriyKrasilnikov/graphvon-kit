"""Local feedback counts and exact, individually approved offline disclosures."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timezone
import hmac
import os
from pathlib import Path
import re
import secrets
import stat

from . import feedback_store as store
from .contracts import canonical_json, content_digest, parse_json

MAX_DESCRIPTION = 500
_LIMIT = 4 * 1024 * 1024
_COVERAGE = ("Retained observations only. Actual call count, gaps and recipient effects are unknown. "
             "Timings cover measured calls only. Linked counts refer to notes. Versions and UTC days "
             "include calls and notes. Reports do not establish that feedback was independently verified.")
_DISCLOSURE = ("Handles link the same observation across copies. Review the codes, UTC days, elapsed "
               "times and any separately supplied description before sharing.")
_LIMITS = ("Count each observation handle once. Source identity, accuracy and project count are unknown. "
           "Distinct descriptions of a note are retained separately.")
_COMMON = {"handle", "version", "day"}
_EVENT = _COMMON | {"operation", "outcome", "elapsed_ms"}
_NOTE = _COMMON | {"kind", "topic", "event"}
_DETAIL = ("kind", "topic", "version", "operation", "event_version", "outcome")


class LegacySummary(ValueError):
    """Older counts alone cannot establish overlap between snapshots."""


def _require(condition):
    if not condition:
        raise ValueError("Review the selected private summary and its destination.")


def validate_description(value: str) -> str:
    """Validate the new disclosure independently of the private note."""
    _require(isinstance(value, str) and 1 <= len(value) <= MAX_DESCRIPTION
             and value == value.strip() and value.isprintable())
    return value


def _rows(state, handle):
    def common(item):
        day = datetime.fromtimestamp(item["at"], timezone.utc).date().isoformat()
        return dict(handle=handle(item["id"]), day=day, version=item["version"])

    for event in state["events"]:
        yield dict(common(event), operation=event["operation"], outcome=event["outcome"],
                   elapsed_ms=event["elapsed_ms"])
    for note in state["notes"]:
        yield dict(common(note), kind=note["kind"], topic=note["topic"],
                   event=handle(note["event"]) if note["event"] is not None else None)


def _timing(events):
    times = [e["elapsed_ms"] for e in events if e["elapsed_ms"] is not None]
    return dict(measured=len(times), missing=len(events) - len(times), total_ms=sum(times) if times else None)


def _detail(note, events):
    call = events[note["event"]] if note["event"] is not None else {}
    return (note["kind"], note["topic"], note["version"], call.get("operation"),
            call.get("version"), call.get("outcome"))


def _summary(rows, incomplete):
    events = {r["handle"]: r for r in rows if "operation" in r}
    notes = [r for r in rows if "kind" in r]
    _require(len(events) + len(notes) == len(rows))
    operations = defaultdict(list)
    for event in events.values():
        operations[event["operation"]].append(event)
    linked = defaultdict(Counter)
    details = Counter()
    unlinked = 0
    for note in notes:
        detail = _detail(note, events)
        details[detail] += 1
        if note["event"] is None:
            unlinked += 1
        else:
            linked[detail[-1]][note["kind"]] += 1
    days = [r["day"] for r in rows]
    timing = _timing(events.values())
    outcomes = Counter(e["outcome"] for e in events.values())
    return dict(
        events=len(events), notes=len(notes), by_operation={k: len(v) for k, v in operations.items()},
        by_outcome=dict(outcomes), by_kind=dict(Counter(n["kind"] for n in notes)),
        by_topic=dict(Counter(n["topic"] for n in notes)), versions=dict(Counter(r["version"] for r in rows)),
        window=dict(first_day=min(days, default=None), last_day=max(days, default=None)), timing=timing,
        linked={k: dict(v) for k, v in linked.items()}, unlinked=unlinked, coverage=_COVERAGE,
        incomplete=bool(incomplete or not events or timing["missing"] or "unknown" in outcomes),
        operations={name: dict(events=len(group), timing=_timing(group),
                               by_outcome=dict(Counter(e["outcome"] for e in group)),
                               versions=dict(Counter(e["version"] for e in group)))
                    for name, group in operations.items()},
        feedback=[dict(zip(_DETAIL, key), count=details[key]) for key in sorted(details, key=canonical_json)],
    )


def summary(state: dict) -> dict:
    """Live review exposes counts only. Row identifiers stay inside this call."""
    return _summary(list(_rows(state, lambda key: key)), state["incomplete"])


def judgments(event_count: int, notes: list[dict]) -> dict:
    """Separate explicit feedback from call outcomes without changing the exported format."""
    linked = defaultdict(set)
    unlinked = 0
    for note in notes:
        if note["event"] is None:
            unlinked += 1
        else:
            linked[note["event"]].add(note["kind"])
    mixed = sum("helpful" in kinds and bool(kinds & {"obstructed", "missed"})
                for kinds in linked.values())
    return {
        "status": "reported" if notes else "not_reported",
        "notes": len(notes), "unlinked_notes": unlinked,
        "events_with_notes": len(linked), "events_without_notes": event_count - len(linked),
        "mixed_events": mixed,
        "limits": "Mixed events have both helpful and obstructed or missed notes. "
                  "Silence and call outcomes alone leave usefulness unknown.",
    }


def _snapshot(rows, incomplete, note_handle=None, description=None):
    """Generate all displayed fields from the same bounded set of observations."""
    _require(type(incomplete) is bool and isinstance(rows, list) and len(rows) <= store.MAX_ROWS)
    index = {}
    for row in rows:
        _require(isinstance(row, dict) and row.keys() in (_EVENT, _NOTE))
        key, version, day = row["handle"], row["version"], row["day"]
        _require(isinstance(key, str) and re.fullmatch("[0-9a-f]{64}", key) and key not in index)
        _require(version == "unknown" or (isinstance(version, str) and len(version) <= 48
                                          and re.fullmatch(store.VERSION_PATTERN, version)))
        _require(isinstance(day, str) and "1970-01-01" <= day and date.fromisoformat(day).isoformat() == day)
        if "operation" in row:
            elapsed = row["elapsed_ms"]
            _require(row["operation"] in store.OPERATIONS and row["outcome"] in store.OUTCOMES
                     and (elapsed is None or type(elapsed) is int and 0 <= elapsed <= store.MAX_VALUE))
        else:
            _require(row["kind"] in store.KINDS and row["topic"] in store.TOPICS)
        index[key] = row
    for row in rows:
        if row.get("event") is not None:
            _require("operation" in index.get(row["event"], {}))
    descriptions = []
    if note_handle is not None or description is not None:
        _require(note_handle in index and "kind" in index[note_handle])
        details = dict(zip(_DETAIL, _detail(index[note_handle], index)))
        descriptions.append(dict(details, handle=note_handle, description=validate_description(description)))
    return dict(_summary(rows, incomplete), format=2, observations=rows, descriptions=descriptions,
                disclosure=_DISCLOSURE)


def _recipient(path):
    parent = path.parent
    _require(path.is_absolute() and path.name not in ("", ".git", "..") and ".." not in path.parts
             and str(path).isprintable() and parent.resolve(strict=True) == parent
             and not path.is_relative_to(Path.home() / ".local/state/graphvon/feedback"))
    _require(all(store.outside_git(ancestor) for ancestor in path.parents))
    folder = parent.lstat()
    _require(stat.S_ISDIR(folder.st_mode) and stat.S_IMODE(folder.st_mode) == 0o700
             and folder.st_uid == os.geteuid() and not os.path.lexists(path))
    return folder


def _publish(path, folder, data, check):
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _require(os.path.samestat(folder, os.fstat(fd)))
        temp = ".feedback-" + secrets.token_hex(16)
        output = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        created = os.fstat(output)
        try:
            with os.fdopen(output, "wb") as stream:
                os.fchmod(output, 0o600)
                stream.write(data)
                stream.flush()
                os.fsync(output)
                _require(os.path.samestat(os.fstat(output), os.stat(temp, dir_fd=fd, follow_symlinks=False)))
                _require(os.path.samestat(folder, _recipient(path)))
                check()
                os.link(temp, path.name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        finally:
            if os.path.samestat(created, os.stat(temp, dir_fd=fd, follow_symlinks=False)):
                os.unlink(temp, dir_fd=fd)
        os.fsync(fd)
    finally:
        os.close(fd)


def share(root: Path, destination: Path, approve: str | None = None, *,
          describe: str | None = None, description: str | None = None) -> dict:
    """Keep an approval valid only for this consent, snapshot, explanation and recipient."""
    with store.locked(root) as state:
        _require(state["enabled"] is True and state.revision and state.generation
                 and not destination.is_relative_to(root))
        folder = _recipient(destination)
        scope, _ = store._checkout(root)
        secret = bytes.fromhex(state.generation)

        def handle(key):
            data = canonical_json(["graphvon.feedback.row.v1", scope, key]).encode()
            return hmac.digest(secret, data, "sha256").hex()

        _require((describe is None) == (description is None))
        if describe is not None:
            _require(isinstance(describe, str) and re.fullmatch("[0-9a-f]{32}", describe))
        rows = sorted(_rows(state, handle), key=lambda r: ("kind" in r, r["handle"]))
        report = _snapshot(rows, state["incomplete"], handle(describe) if describe else None, description)
        plan = content_digest(["feedback.share.v2", str(root), state.revision, str(destination),
                               folder.st_dev, folder.st_ino, folder.st_ctime_ns, report])
        data = (canonical_json(report) + "\n").encode()
        _require(len(data) <= _LIMIT)
        if approve is None:
            state.recheck()
            return dict(status="preview", destination=str(destination), plan_id=plan, summary=report)
        _require(approve == plan)
        _publish(destination, folder, data, state.recheck)
        return dict(status="shared", plan_id=plan, summary=report)


def _receive(path):
    path = path.absolute()
    _require(".." not in path.parts and path.parent.resolve(strict=True) == path.parent)
    prior = path.lstat()
    _require(stat.S_ISREG(prior.st_mode) and prior.st_uid == os.geteuid() and prior.st_nlink == 1
             and stat.S_IMODE(prior.st_mode) == 0o600 and prior.st_size <= _LIMIT)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        data = stream.read(_LIMIT + 1)
        for current in (os.fstat(stream.fileno()), path.lstat()):
            _require(os.path.samestat(prior, current) and current.st_ctime_ns == prior.st_ctime_ns)
    _require(len(data) == prior.st_size)
    row = parse_json(data.decode("utf-8"))
    _require(isinstance(row, dict))
    if "observations" not in row:
        raise LegacySummary("Request a new export. Counts alone cannot identify repeated observations.")
    descriptions = row.get("descriptions")
    _require(isinstance(descriptions, list) and len(descriptions) <= 1)
    selected = descriptions[0] if descriptions else {}
    _require(isinstance(selected, dict))
    expected = _snapshot(row["observations"], row.get("incomplete"),
                         selected.get("handle"), selected.get("description"))
    _require(canonical_json(row) == canonical_json(expected))
    return expected


def combine(files: list[Path]) -> dict:
    """Combine explicit copies, counting each observation once even across different snapshots."""
    _require(1 <= len(files) <= 64)
    reports, observations, descriptions = set(), {}, {}
    repeated = 0
    incomplete = False
    for path in files:
        report = _receive(path)
        digest = content_digest(report)
        if digest in reports:
            continue
        reports.add(digest)
        incomplete |= report["incomplete"]
        for row in report["observations"]:
            key = row["handle"]
            if key in observations:
                _require(observations[key] == row)
                repeated += 1
            else:
                observations[key] = row
        for entry in report["descriptions"]:
            descriptions[entry["handle"], entry["description"]] = entry
    result = _summary(list(observations.values()), incomplete)
    result["descriptions"] = [descriptions[k] for k in sorted(descriptions)]
    notes = [row for row in observations.values() if "kind" in row]
    return dict(status="combined", reports=len(reports), duplicates=len(files) - len(reports),
                repeated_observations=repeated, summary=result, limits=_LIMITS,
                judgments=judgments(result["events"], notes), recording_coverage="unknown")
