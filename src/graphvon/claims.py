"""Exclusive local reservations for cooperating senders.

Use one independently pinned source on a private, stable local filesystem
with reliable SQLite locking and sync. All senders must use the same worker
and target identifiers across projects. Never restore a live database in
place or replace it during use. Reconcile missing history with the actual
senders and recipients before selecting a fresh source.

Only a newly committed claim reserves a send. An inspection cannot grant
one. The caller must separately establish current authority, quiescence
(including any prior submitter), recipient evidence and acceptance.
"""

from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, field
import os
from pathlib import Path
import sqlite3
import stat
from typing import Callable, Iterator
import unicodedata
from uuid import uuid4

from .contracts import Refusal, canonical_json, parse_json
from .evidence_contracts import fields, identity, string


def _text(value: str) -> None:
    if (string(value) != value.strip() or not unicodedata.is_normalized("NFC", value)
            or any(unicodedata.category(ch) in {"Cc", "Cs"} for ch in value)):
        raise Refusal("Use normalized, trimmed claim fields without control characters.")


@dataclass(frozen=True)
class Claim:
    """Bind a unique attempt to a stable project action and its original scope.

    Intent identifies the requested effect including its recipient. Basis
    identifies the governing inputs. Retries and replacements name their
    respective predecessors, even across sessions.
    """

    attempt: str
    project: str
    action: str
    worker: str
    targets: tuple[str, ...]
    recipient: str
    intent: str
    retry_of: str | None = None
    supersedes: str | None = None
    basis: str = field(kw_only=True)

    def __post_init__(self) -> None:
        if not isinstance(self.targets, tuple):
            raise Refusal("Supply a tuple of original targets.")
        for item in (self.attempt, self.project, self.action, self.worker, self.recipient,
                     self.intent, self.basis, *self.targets):
            _text(item)
        if len(set(self.targets)) != len(self.targets):
            raise Refusal("Supply distinct original targets.")
        if self.retry_of is not None and self.supersedes is not None:
            raise Refusal("Identify at most one predecessor.")
        for predecessor in (self.retry_of, self.supersedes):
            if predecessor is not None:
                _text(predecessor)

    @classmethod
    def from_record(cls, value: dict) -> Claim:
        required = {"attempt", "project", "action", "worker", "targets", "recipient", "intent", "basis"}
        if not isinstance(value, dict) or not isinstance(value.get("targets"), list):
            raise Refusal("Supply a claim with an array of original targets.")
        fields(value, required | (value.keys() & {"retry_of", "supersedes"}))
        return cls(**dict(value, targets=tuple(value["targets"])))

    def record(self) -> dict:
        return dict(asdict(self), targets=list(self.targets))


def _release(value: dict) -> dict:
    fields(value, {"outcome", "writer_stopped", "no_delayed_delivery", "evidence"})
    _text(value["evidence"])
    if (value["outcome"] not in ("present", "absent") or value["writer_stopped"] is not True
            or value["no_delayed_delivery"] is not True):
        raise Refusal("Check the recipient effect, stop all writers and rule out delayed delivery.")
    return value


class _History:
    """Apply the same transition checks to committed facts and new requests."""

    def __init__(self) -> None:
        self.attempts: dict[str, Claim] = {}
        self.releases: dict[str, dict] = {}
        self.latest: dict[tuple[str, str], str] = {}
        self.delivered: set[tuple[str, str, str]] = set()
        self.workers: set[str] = set()
        self.targets: set[str] = set()

    def apply(self, claim: Claim, release: dict | None) -> None:
        key = claim.project, claim.action
        effect = (*key, claim.intent)
        if release is not None:
            if (self.attempts.get(claim.attempt) != claim or claim.attempt in self.releases):
                raise Refusal("Match the release to the exact outstanding attempt.")
            self.releases[claim.attempt] = _release(release)
            if release["outcome"] == "present":
                self.delivered.add(effect)
            self.workers.remove(claim.worker)
            self.targets.difference_update(claim.targets)
            return

        if claim.attempt in self.attempts or effect in self.delivered:
            raise Refusal("Reconcile the existing attempt or delivered intent before proceeding.")
        previous = self.latest.get(key)
        if previous is not None and previous not in self.releases:
            raise Refusal("The previous attempt still holds this action.")
        retry = previous is not None and self.releases[previous]["outcome"] == "absent"
        expected = (previous, None) if retry else (None, previous)
        if (claim.retry_of, claim.supersedes) != expected:
            raise Refusal("Match the retry or replacement to the last observed outcome.")
        if claim.worker in self.workers or not self.targets.isdisjoint(claim.targets):
            raise Refusal("The worker or an original target remains reserved.")
        self.latest[key] = claim.attempt
        self.attempts[claim.attempt] = claim
        self.workers.add(claim.worker)
        self.targets.update(claim.targets)


_SCHEMA = (
    "CREATE TABLE events (seq INTEGER PRIMARY KEY, claim TEXT NOT NULL, release TEXT)",
    "CREATE TABLE source (nonce TEXT NOT NULL, total INTEGER NOT NULL)",
)
_SIDECARS = ("-journal", "-wal", "-shm")
_UNAVAILABLE = "Reconcile the pinned local claim source and its history before sending."


def _file(path: Path) -> tuple[int, int]:
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_uid != os.geteuid() or info.st_nlink != 1):
        raise Refusal("Use a private 0600 claim database with a single link.")
    return info.st_dev, info.st_ino


def _source(path: Path, file_id: tuple[int, int], nonce: str) -> str:
    return identity("graphvon.claims.v1", [str(path), file_id, string(nonce)])


@contextmanager
def _transaction(
    location: str | Path, *, create: bool = False
) -> Iterator[tuple[sqlite3.Connection, tuple[int, int]]]:
    try:
        if os.name != "posix" or not isinstance(location, (str, Path)):
            raise Refusal("Select a local POSIX claim database.")
        path = Path(location)
        if (not path.is_absolute() or path.parent.resolve(strict=True) != path.parent
                or path.name.endswith(_SIDECARS)):
            raise Refusal("Select an absolute physical claim database path.")
        parent = path.parent.stat()
        if stat.S_IMODE(parent.st_mode) != 0o700 or parent.st_uid != os.geteuid():
            raise Refusal("Use a dedicated private 0700 directory for the claim database.")
        if create:
            if any(os.path.lexists(str(path) + suffix) for suffix in _SIDECARS):
                raise Refusal(_UNAVAILABLE)
            # A failed or interrupted initialization stays occupied for reconciliation.
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600))
        file_id = _file(path)
        uri = path.as_uri() + "?mode=rw"
        with closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as db:
            db.execute("PRAGMA synchronous=EXTRA")
            if (db.execute("PRAGMA synchronous").fetchone() != (3,)
                    or db.execute("PRAGMA journal_mode").fetchone() != ("delete",)):
                raise Refusal(_UNAVAILABLE)
            # Serialize the entire check and update, even when two readers
            # previously saw the same free resources. Close rolls back on failure.
            db.execute("BEGIN IMMEDIATE")
            if create:
                for statement in _SCHEMA:
                    db.execute(statement)
            schema = tuple(row[0] for row in db.execute("SELECT sql FROM sqlite_master ORDER BY name"))
            if schema != _SCHEMA or _file(path) != file_id:
                raise Refusal(_UNAVAILABLE)
            yield db, file_id
            db.execute("COMMIT")
            if _file(path) != file_id:
                raise Refusal(_UNAVAILABLE)
    except (OSError, sqlite3.Error, ValueError, RuntimeError) as error:
        raise Refusal(_UNAVAILABLE) from error


@dataclass(frozen=True)
class ClaimStore:
    """The source returned by initialize must be retained outside the database."""

    path: str | Path
    source: str

    @classmethod
    def initialize(cls, path: str | Path) -> ClaimStore:
        with _transaction(path, create=True) as (db, file_id):
            nonce = uuid4().hex
            db.execute("INSERT INTO source VALUES (?, 0)", (nonce,))
            source = _source(Path(path), file_id, nonce)
        return cls(path, source)

    def _history(self, db: sqlite3.Connection, file_id: tuple[int, int]) -> _History:
        rows = db.execute("SELECT nonce, total FROM source").fetchall()
        if len(rows) != 1 or _source(Path(self.path), file_id, rows[0][0]) != string(self.source):
            raise Refusal(_UNAVAILABLE)
        history = _History()
        count = 0
        for seq, claim, release in db.execute("SELECT seq, claim, release FROM events ORDER BY seq"):
            count += 1
            if seq != count:
                raise Refusal(_UNAVAILABLE)
            history.apply(Claim.from_record(parse_json(claim)),
                          None if release is None else _release(parse_json(release)))
        if rows[0][1] != count:
            raise Refusal(_UNAVAILABLE)
        return history

    def inspect(self) -> list[dict]:
        """Return original attempts and release observations in grant order."""
        with _transaction(self.path) as (db, file_id):
            history = self._history(db, file_id)
            return [dict(claim.record(), release=history.releases.get(attempt))
                    for attempt, claim in history.attempts.items()]

    def _append(self, claim: Claim, release: dict | None,
                recheck: Callable[[], None] | None = None) -> None:
        if type(claim) is not Claim:
            raise Refusal("Supply an exact claim.")
        with _transaction(self.path) as (db, file_id):
            history = self._history(db, file_id)
            history.apply(claim, release)
            if recheck is not None:
                recheck()
            db.execute("INSERT INTO events (claim, release) VALUES (?, ?)",
                       (canonical_json(claim.record()), None if release is None else canonical_json(release)))
            db.execute("UPDATE source SET total = total + 1")

    def claim(self, claim: Claim, *, recheck: Callable[[], None] | None = None) -> None:
        """Recheck any scoped decision under the writer immediately before recording the claim."""
        self._append(claim, None, recheck)

    def release(self, claim: Claim, *, outcome: str, writer_stopped: bool,
                no_delayed_delivery: bool, evidence: str) -> None:
        """Record a supplied recipient observation and confirmed quiescence."""
        self._append(claim, dict(outcome=outcome, writer_stopped=writer_stopped,
                                 no_delayed_delivery=no_delayed_delivery, evidence=evidence))


def claim_request(value: dict, path: str | Path) -> dict:
    """Handle one strict version 1 JSON record against the selected local path."""
    if not isinstance(value, dict) or type(value.get("version")) is not int or value["version"] != 1:
        raise Refusal("Supply a version 1 claim request.")
    operation = string(value.get("operation"))
    required = {"version", "operation"}
    if operation == "initialize":
        fields(value, required)
        return {"status": "initialized", "source": ClaimStore.initialize(path).source}
    required.add("source")
    store = ClaimStore(path, string(value.get("source")))
    if operation == "inspect":
        fields(value, required)
        return {"status": "observed", "source": store.source, "attempts": store.inspect()}
    if operation not in ("claim", "release"):
        raise Refusal("Use initialize, inspect, claim or release.")
    fields(value, required | ({"claim"} if operation == "claim" else {"claim", "release"}))
    claim = Claim.from_record(value["claim"])
    if operation == "claim":
        store.claim(claim)
        status = "claimed"
    else:
        store.release(claim, **_release(value["release"]))
        status = "released"
    return {"status": status, "source": store.source, "attempt": claim.attempt}
