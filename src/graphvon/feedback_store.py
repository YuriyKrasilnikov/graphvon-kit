"""Optional per-checkout feedback. No caller may infer consent from a hook or a pin."""

from __future__ import annotations

from contextlib import closing, contextmanager
import fcntl
from importlib import metadata
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import time

from .adoption_state import checkout_identity
from .contracts import Refusal, canonical_json, content_digest, parse_json


OPERATIONS = frozenset(("preflight", "ai_docs", "check_update", "check_git", "apply", "switch",
                        "full_upgrade", "preview", "withdraw", "recover", "transition_preview",
                        "transition_apply", "transition_resume"))
OUTCOMES = frozenset(("ok", "neutral", "denied", "held", "error", "unknown"))
KINDS = frozenset(("helpful", "obstructed", "missed", "suggestion"))
TOPICS = frozenset(("general", "performance", "upgrade", "hooks", "scope", "practice", "recovery", "other"))
MAX_TEXT = 1000
MAX_ROWS = 4096
MAX_VALUE = (1 << 63) - 1
# Bound contention inside SQLite only. Consent changes never wait behind a reader.
_BUSY_SECONDS = 2.0
VERSION_PATTERN = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:(?:a|b|rc)(?:0|[1-9][0-9]*))?"
_ID = re.compile(r"[0-9a-f]{32}")
_SCHEMA = (
    "CREATE TABLE consent (scope TEXT PRIMARY KEY, revision TEXT, binding TEXT, enabled INTEGER, review INTEGER, dirty INTEGER)",
    "CREATE TABLE observations (number INTEGER PRIMARY KEY, id TEXT UNIQUE, body TEXT)",
)


class CapacityError(ValueError):
    """The retained observations leave no slot for a new ID."""


class _Conflict(ValueError):
    pass


class _Disabled(PermissionError):
    pass


def _storage_error(error: sqlite3.Error) -> OSError | ValueError:
    if (getattr(error, "sqlite_errorcode", 0) & 255) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
        return BlockingIOError("Feedback busy.")
    return ValueError("Feedback unavailable.")


class _View(dict):
    """Keep consent and local generation keys out of reports and serialized data."""

    revision: str | None = None
    generation: str | None = None
    remaining: int = MAX_ROWS
    _verify = None

    def recheck(self) -> None:
        """Revalidate the source and authority before output, while still locked."""
        _require(self._verify is not None)
        # A grouped response can recheck this view after the storage
        # context has yielded. Keep a late failure local to this source.
        try:
            self._verify()
        except sqlite3.Error as error:
            raise _storage_error(error) from error


def _require(condition):
    if not condition:
        raise ValueError("Unconfirmed feedback input or store.")


def _new_revision(generation: str | None = None) -> str:
    """Rotate approval independently of the retained observations."""
    if generation is None:
        generation = secrets.token_hex(16)
    return f"{secrets.token_hex(16)}:{generation}"


def _consent_keys(scope: str, value: str) -> tuple[str, str]:
    _require(isinstance(value, str))
    revision, separator, generation = value.partition(":")
    _require(_ID.fullmatch(revision))
    if not separator:
        # Existing stores have one random revision. Derive a separate key
        # without writing on read, then preserve it on the next consent change.
        generation = content_digest(["graphvon.feedback.generation.v1", scope, revision])[:32]
    _require(_ID.fullmatch(generation))
    return revision, generation


def _version() -> str:
    try:
        distribution = metadata.distribution("graphvon")
        if distribution.locate_file("graphvon/feedback_store.py").resolve(strict=True) == Path(__file__).resolve():
            version = distribution.version
            if len(version) <= 48 and re.fullmatch(VERSION_PATTERN, version):
                return version
    except (FileNotFoundError, metadata.PackageNotFoundError):
        pass
    return "unknown"


def _physical(path: Path) -> None:
    _require(path.is_absolute() and ".." not in path.parts and path.resolve(strict=True) == path)


def _pointer(path: Path) -> str:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        _require(stat.S_ISREG(info.st_mode) and info.st_size <= 8192)
        value = os.fsdecode(stream.read(8193)).removesuffix("\n")
        _require(value and "\n" not in value and "\x00" not in value)
        return value


def _checkout(root: Path) -> tuple[str, Path]:
    # Do not walk up to a parent checkout or run Git from an event handler.
    _physical(root)
    dot = root / ".git"
    if stat.S_ISDIR(dot.lstat().st_mode):
        git = common = dot
    else:
        pointer = _pointer(dot)
        _require(pointer.startswith("gitdir: "))
        git = root / pointer[8:]
        _physical(git)
        common = git.parent.parent
        _require(git.parent.name == "worktrees" and _pointer(git / "commondir") == "../.."
                 and Path(_pointer(git / "gitdir")) == dot)
    _require(stat.S_ISREG((git / "HEAD").lstat().st_mode)
             and stat.S_ISDIR((common / "objects").lstat().st_mode))
    return checkout_identity(root, git), git


def _binding(git: Path, version: str) -> str:
    # Never follow a project-provided locator for consent. A changed adoption
    # requires a fresh decision, even when it activates an earlier release.
    inputs = [version]
    for name in ("state.json", "profile.json"):
        path = git / "graphvon/adoption" / name
        try:
            info = path.lstat()
        except FileNotFoundError:
            inputs.append(None)
            continue
        _physical(path)
        _require(stat.S_ISREG(info.st_mode))
        inputs.append([info.st_dev, info.st_ino, info.st_ctime_ns, info.st_mtime_ns])
    return content_digest(inputs)


def _location() -> Path:
    return Path.home() / ".local/state/graphvon/feedback"


def _lstat(path: Path) -> os.stat_result | None:
    """Only a missing name establishes absence. Permission and storage errors must propagate."""
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def _private(info: os.stat_result, directory: bool) -> os.stat_result:
    _require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == (0o700 if directory else 0o600))
    _require(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    return info


def outside_git(folder: Path) -> bool:
    """Check one ancestor. A reserved empty .git directory is not a checkout."""
    if folder.name == ".git" or (_lstat(folder / "HEAD") and _lstat(folder / "objects")):
        return False
    marker = folder / ".git"
    info = _lstat(marker)
    if info is None:
        return True
    if not stat.S_ISDIR(info.st_mode):
        return False
    with os.scandir(marker) as entries:
        return next(entries, None) is None


def _folder(scope: str, create: bool) -> Path | None:
    folder = _location() / scope
    _require(folder.is_absolute() and ".." not in folder.parts and ".git" not in folder.parts)
    for parent in (*reversed(folder.parents), folder):
        info = _lstat(parent)
        if info is None:
            if not create:
                return None
            parent.mkdir(mode=0o700)
            info = parent.lstat()
        _require(stat.S_ISDIR(info.st_mode) and outside_git(parent))
        if parent == folder.parent or parent == folder:
            _private(info, True)
    return folder


def _database(path: Path) -> os.stat_result | None:
    info = _lstat(path)
    # A private rollback journal may belong to an interrupted writer. Let
    # SQLite recover it before reading consent, including for flags alone.
    for suffix in ("-journal", "-wal", "-shm"):
        sidecar = _lstat(path.with_name(path.name + suffix))
        if sidecar is not None:
            _require(info is not None and suffix == "-journal")
            _private(sidecar, False)
    return info


@contextmanager
def _store(root: Path, *, create=False, recording=False, automatic=False, snapshot=False):
    """Keep authority stable while SQLite serializes the shorter data operations."""
    try:
        scope, git = _checkout(root)
        folder = _folder(scope, create)
        if folder is None:
            yield None
            return
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            # Control changes, explicit notes and approved file publication
            # still exclude every other operation, including earlier clients.
            shared = automatic or snapshot
            fcntl.flock(fd, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
            _require(os.path.samestat(os.fstat(fd), _private(folder.lstat(), True)))
            path = folder / "local.db"
            info = _database(path)
            fresh = info is None
            if info is None:
                if not create:
                    yield None
                    return
                os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))
                info = path.lstat()
            original = _private(info, False)
            _require(original.st_size <= 64 * 1024 * 1024)
            version = _version()
            active = _binding(git, version)
            with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True,
                                         timeout=_BUSY_SECONDS if shared else 0,
                                         isolation_level=None)) as db:
                db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 16384)
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("PRAGMA synchronous=FULL")
                db.execute("PRAGMA secure_delete=ON")
                if automatic:
                    # Acquire the writer first. Setting exclusive locking mode
                    # earlier can leave competing readers trying to upgrade.
                    # Keep this writer across the gap and publication commits.
                    db.execute("BEGIN EXCLUSIVE")
                    _require(db.execute("PRAGMA locking_mode=EXCLUSIVE").fetchone() == ("exclusive",))
                    db.execute("PRAGMA busy_timeout=0")
                elif snapshot:
                    db.execute("BEGIN")
                _require(db.execute("PRAGMA journal_mode").fetchone() == ("delete",))
                if fresh:
                    db.execute("BEGIN IMMEDIATE")
                    for statement in _SCHEMA:
                        db.execute(statement)
                    db.execute("INSERT INTO consent VALUES (?, ?, '', 0, 0, 0)", (scope, _new_revision()))
                    db.commit()
                schema = tuple(row[0] for row in db.execute(
                    "SELECT sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name"))
                _require(schema == _SCHEMA)
                rows = db.execute("SELECT * FROM consent LIMIT 2").fetchall()
                _require(len(rows) == 1)
                key, value, binding, enabled, review, dirty = rows[0]
                revision, generation = _consent_keys(scope, value)
                _require(key == scope
                         and (binding == "" and not enabled or re.fullmatch(r"[0-9a-f]{64}", binding))
                         and all(type(n) is int for n in (enabled, review, dirty))
                         and 0 <= review <= enabled <= 1 and dirty in (0, 1, 2))
                if recording and not enabled:
                    yield None
                    return
                allowed = bool(enabled and binding == active)
                view = _View(enabled=allowed, review=bool(allowed and review),
                             events=[], notes=[], incomplete=bool(dirty))
                view.revision = revision
                view.generation = generation

                def check():
                    _require(os.path.samestat(os.fstat(fd), _private(folder.lstat(), True))
                             and os.path.samestat(original, _private(path.lstat(), False))
                             and _checkout(root) == (scope, git) and _binding(git, version) == active)

                def recheck():
                    _require(_folder(scope, False) == folder and _version() == version)
                    _require(_database(path) is not None)
                    _require(db.execute("SELECT * FROM consent LIMIT 2").fetchall() == rows)
                    check()

                if not recording:
                    check()
                view._verify = recheck
                try:
                    yield db, view, active, version, check
                finally:
                    view._verify = None
                    view.generation = None
        finally:
            os.close(fd)
    except sqlite3.Error as error:
        raise _storage_error(error) from error
    except (Refusal, TypeError, RecursionError) as error:
        raise ValueError("Feedback unavailable.") from error


def _number(value):
    return type(value) is int and 0 <= value <= MAX_VALUE


def _validate(row: dict) -> None:
    _require(isinstance(row, dict) and _ID.fullmatch(row.get("id", "")) and _number(row.get("at")))
    version = row.get("version")
    _require(version == "unknown" or (isinstance(version, str) and len(version) <= 48
                                      and re.fullmatch(VERSION_PATTERN, version)))
    common = {"id", "at", "version"}
    if "operation" in row:
        _require(row.keys() == common | {"operation", "outcome", "elapsed_ms"}
                 and row["operation"] in OPERATIONS and row["outcome"] in OUTCOMES
                 and (row["elapsed_ms"] is None or _number(row["elapsed_ms"])))
    else:
        _require(row.keys() == common | {"kind", "topic", "event", "text"}
                 and row["kind"] in KINDS and row["topic"] in TOPICS
                 and (row["event"] is None or _ID.fullmatch(row["event"]))
                 and isinstance(row["text"], str) and len(row["text"]) <= MAX_TEXT and "\x00" not in row["text"])
        row["text"].encode("utf-8")


def _decode(key, value):
    _require(isinstance(value, str) and len(value) <= 8192)
    row = parse_json(value)
    _validate(row)
    _require(row["id"] == key)
    return row


def _read_rows(db, state) -> None:
    seen = set()
    for key, value in db.execute("SELECT id, body FROM observations ORDER BY number LIMIT ?", (MAX_ROWS + 1,)):
        row = _decode(key, value)
        _require(len(seen) < MAX_ROWS and (row.get("event") is None or row["event"] in seen))
        if "operation" in row:
            seen.add(key)
            state["events"].append(row)
        else:
            state["notes"].append(row)
    _require(len(state["events"]) + len(state["notes"]) <= MAX_ROWS)


@contextmanager
def locked(root: Path, *, shared=False, rows=True, snapshot=False):
    """Keep consent through use. Snapshots allow new events after the read."""
    with _store(root, snapshot=shared or snapshot) as current:
        if shared and (not current or not current[1]["review"]):
            raise PermissionError("Review unavailable.")
        if not current:
            def still_absent():
                folder = _folder(_checkout(root)[0], False)
                _require(folder is None or _database(folder / "local.db") is None)

            state = _View(enabled=False, review=False, events=[], notes=[], incomplete=False)
            state.remaining = MAX_ROWS
            state._verify = still_absent
            try:
                yield state
            finally:
                state._verify = None
            return
        db, state, _, _, _ = current
        used = db.execute("SELECT coalesce(max(number), 0) FROM observations").fetchone()[0]
        _require(0 <= used <= MAX_ROWS)
        state.remaining = MAX_ROWS - used
        if rows:
            _read_rows(db, state)
        # The response represents one snapshot. Release its SQLite read
        # transaction before serialization, retaining the consent lock.
        db.commit()
        if rows:
            state.recheck()
        yield state


def read(root: Path, *, shared=False, rows=True) -> dict:
    with locked(root, shared=shared, rows=rows, snapshot=True) as state:
        return state


def configure(root: Path, action: str) -> None:
    _require(action in ("enable", "disable", "grant", "revoke", "clear"))
    with _store(root, create=action == "enable") as current:
        if not current:
            if action == "grant":
                raise PermissionError("Enable local feedback first.")
            return
        db, state, active, _, check = current
        if action == "grant" and not state["enabled"]:
            raise PermissionError("Enable local feedback first.")
        enabled = action == "enable" or state["enabled"] and action in ("grant", "revoke")
        review = action == "grant" or action == "enable" and state["review"]
        db.execute("BEGIN IMMEDIATE")
        if action == "clear":
            db.execute("DELETE FROM observations")
        revision = _new_revision(None if action == "clear" else state.generation)
        db.execute("UPDATE consent SET revision=?, binding=?, enabled=?, review=?, dirty=CASE WHEN ? THEN 0 ELSE dirty END",
                   (revision, active, int(enabled), int(review), action == "clear"))
        check()
        db.commit()


def _publish(db, row) -> None:
    db.execute("INSERT INTO observations(id, body) VALUES (?, ?)", (row["id"], canonical_json(row)))


def _append(root, fields, identifier):
    with _store(root, recording=True, automatic="operation" in fields) as current:
        if not current or not current[1]["enabled"]:
            raise _Disabled("Feedback disabled.")
        db, _, _, version, check = current
        key = secrets.token_hex(16) if identifier is None else identifier
        row = {**fields, "id": key, "version": version, "at": int(time.time())}
        _validate(row)
        # New automatic IDs rely on the unique constraint at publication.
        prior = (db.execute("SELECT body FROM observations WHERE id=?", (key,)).fetchone()
                 if identifier is not None else None)
        if prior:
            saved = _decode(key, prior[0])
            # An exact note retry after an upgrade acknowledges the original
            # observation, including its original version and timestamp.
            if "kind" in fields:
                row["version"] = saved["version"]
            if saved != {**row, "at": saved["at"]}:
                raise _Conflict("Observation ID already has different content.")
            check()
            return saved
        if fields.get("event") is not None:
            event = db.execute("SELECT body FROM observations WHERE id=?", (fields["event"],)).fetchone()
            _require(event and "operation" in _decode(fields["event"], event[0]))
        # Reserve a durable gap before publishing. A crash leaves the prior
        # rows readable. Only this transaction can resolve this reservation.
        check()
        db.execute("UPDATE consent SET dirty=CASE WHEN dirty=0 THEN 1 ELSE 2 END")
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT coalesce(max(number), 0) FROM observations").fetchone()[0] >= MAX_ROWS:
            raise CapacityError("The feedback store is full.")
        _publish(db, row)
        db.execute("UPDATE consent SET dirty=CASE WHEN dirty=1 THEN 0 ELSE 2 END")
        check()
        db.commit()
        return row


def note(root: Path, kind: str, *, topic="general", event=None, text="", id=None) -> dict:
    return _append(root, {"kind": kind, "topic": topic, "event": event, "text": text}, id)


def observe(root: Path, operation: str, outcome: str, elapsed_ms: int | None, *, id=None) -> str | None:
    """Return this recording outcome only. None means storage could not confirm it."""
    try:
        if _lstat(_location()) is None:
            return "off"
        _append(root, {"operation": operation, "outcome": outcome, "elapsed_ms": elapsed_ms}, id)
        return "accepted"
    except _Disabled:
        return "off"
    except BlockingIOError:
        return "busy"
    except CapacityError:
        return "full"
    except _Conflict:
        return "conflict"
    except Exception:
        return None
