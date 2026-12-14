"""Private, checkout-local recovery for the direct adoption profile.

An intent reserves a transition. Only evidence from the open publication
descriptor can bind a managed file to it. Callers coordinate other writers
and revalidate the destination, selection and providers on every retry.
"""

from __future__ import annotations

import base64
from contextlib import contextmanager
import ctypes
from dataclasses import asdict, dataclass, field
import errno
import hashlib
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import tempfile
from typing import Callable

from .contracts import Refusal, canonical_json, content_digest, parse_json


EVENTS = ("pre-commit", "commit-msg")
PAIR_PHASES = ("preparing", "retiring")
_STATX = getattr(ctypes.CDLL(None), "statx", None)


def relative(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or any(
        c in value for c in "\0\r\n\\"
    ):
        raise Refusal("Expected a project-relative POSIX path.")
    path = Path(value)
    if (not path.parts or path.is_absolute() or str(path) != value
            or ".." in path.parts or ".git" in path.parts):
        raise Refusal("Path is outside the supported project layout.")
    return value


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_digest(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


@dataclass(frozen=True)
class File:
    data: bytes
    mode: int
    # Keep supplier comparisons about bytes and mode. A stamp describes
    # one observation, birth survives publication on supporting mounts.
    stamp: str | None = field(default=None, compare=False)
    birth: str | None = field(default=None, compare=False)
    node: tuple[int, int] | None = field(default=None, compare=False)

    def identity(self) -> dict:
        return {"sha256": digest(self.data), "mode": self.mode}


def identity(file: File | None) -> dict | None:
    return file.identity() if file is not None else None


def stamp(file: File | None) -> str | None:
    return file.stamp if file else None


def same_file(left: File | None, right: File | None) -> bool:
    return left == right and stamp(left) == stamp(right)


def _birth(fd: int, info: os.stat_result) -> str | None:
    """Linux creation time can survive link/rename without following a path."""
    # Python on Linux lacks st_birthtime. Request just STATX_BTIME from
    # libc on this descriptor (AT_EMPTY_PATH). The Linux statx ABI is 256
    # bytes with stx_mask at 0 and stx_btime (seconds, nanoseconds) at 80.
    data = ctypes.create_string_buffer(256)
    if (_STATX is None or _STATX(fd, b"", 0x1000, 0x800, data) != 0
            or not struct.unpack_from("=I", data)[0] & 0x800):
        return None
    seconds, nanos = struct.unpack_from("=qI", data, 80)
    if (seconds, nanos) == (0, 0):
        return None
    return content_digest(["birth", info.st_dev, info.st_ino, seconds, nanos])


def _file(stream) -> File:
    fd = stream.fileno()
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o7000:
        raise Refusal("Expected an ordinary file without special modes.")
    stream.seek(0)
    data = stream.read()
    birth = _birth(fd, info)
    observed = content_digest(["stat", info.st_dev, info.st_ino, birth, info.st_mtime_ns, info.st_ctime_ns])
    return File(data, stat.S_IMODE(info.st_mode), observed, birth, (info.st_dev, info.st_ino))


def prior(file: File | None, owner: str) -> dict | None:
    if file is None or owner == "project":
        return identity(file)
    return {**file.identity(), "data": base64.b64encode(file.data).decode()}


def missing_parents(path: Path) -> list[Path]:
    """Check every component, including dangling links, without following it."""
    if not path.is_absolute() or ".." in path.parts:
        raise Refusal("Unresolved destination.")
    missing = []
    for parent in reversed(path.parents):
        try:
            mode = parent.lstat().st_mode
        except FileNotFoundError:
            missing.append(parent)
        else:
            if not stat.S_ISDIR(mode):
                raise Refusal("A parent is a link or non-directory.")
    return missing


def read(path: Path) -> File | None:
    if missing_parents(path):
        return None
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o7000:
        raise Refusal("Expected an ordinary file without links or special modes.")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if (not os.path.samestat(info, opened) or opened.st_nlink != 1
                or info.st_ctime_ns != opened.st_ctime_ns):
            raise Refusal("Destination changed while opening it. Plan again.")
        result = _file(stream)
        if (not os.path.samestat(info, path.lstat())
                or info.st_ctime_ns != os.fstat(stream.fileno()).st_ctime_ns):
            raise Refusal("Destination changed during inspection. Plan again.")
        return result


def _prefix(path: Path) -> str:
    return ".adopt-" + digest(os.fsencode(path.name))[:16] + "-"


class StorageError(Refusal):
    """Stop this attempt without trying another publication or cleanup."""


def inspect_destination(path: Path, location: str, *, journal: bool = False) -> None:
    """Report even a lone staging file, before the single-link reader runs."""
    if missing_parents(path):
        return
    prefix = ".adopt-" if journal else _prefix(path)
    try:
        with os.scandir(path.parent) as names:
            staged = any(name.name.startswith(prefix) for name in names)
        try:
            linked = path.lstat().st_nlink > 1
        except FileNotFoundError:
            linked = False
    except OSError as exc:
        raise StorageError(f"{location} inspection failed. Check directory access before retry.") from exc
    if staged or linked:
        state = "extra links" if linked else "a staging name"
        raise StorageError(
            f"{location} has {state}. Preserve all names. Have the owner reconcile the destination "
            f"and {prefix}* in its directory before another plan."
        )


@contextmanager
def writer(git_dir: Path):
    """Serialize cooperating operators without creating a persistent lock."""
    import fcntl

    fd = os.open(git_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Refusal("Another adoption is in progress.") from exc
        except OSError as exc:
            raise Refusal("Git directory lock unavailable. Check locking support and access before retry.") from exc
        yield
    finally:
        os.close(fd)


def _sync(directory: Path) -> None:
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write(stream, after: File) -> None:
    stream.write(after.data)
    stream.flush()
    os.fchmod(stream.fileno(), after.mode)
    os.fsync(stream.fileno())


_UNSUPPORTED = {errno.EOPNOTSUPP, errno.ENOSYS, errno.EINVAL, errno.EXDEV}


@contextmanager
def _stage(location: str, action: str, *, effected: bool = False):
    try:
        yield
    except FileExistsError as exc:
        raise StorageError(f"{location} {action} conflict. Preserve the existing name and plan again.") from exc
    except OSError as exc:
        if not effected and (exc.errno in _UNSUPPORTED or (
                action == "unnamed link" and exc.errno == errno.ENOENT)):
            raise StorageError(
                f"{location} {action} unsupported. Check mount and link capabilities before retry."
            ) from exc
        raise StorageError(
            f"{location} {action} outcome unknown. Preserve all names and reconcile before retry."
        ) from exc


def _temporary(path: Path, directory: int, create: bool) -> tuple[int, Path | None]:
    if create and hasattr(os, "O_TMPFILE"):
        try:
            return os.open(".", os.O_TMPFILE | os.O_RDWR, 0o600, dir_fd=directory), None
        except OSError as exc:
            # Only failure to open an anonymous file can select the named
            # route. Never try another writer after a publication attempt.
            if exc.errno not in (errno.EOPNOTSUPP, errno.EISDIR, errno.EINVAL, errno.ENOSYS):
                raise
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=_prefix(path))
    return fd, Path(name)


def _check_name(name: Path, fd: int, links: int, location: str) -> None:
    info = name.lstat()
    if info.st_nlink != links or not os.path.samestat(info, os.fstat(fd)):
        raise StorageError(f"{location} name conflict. Preserve all names for owner reconciliation.")


def _discard(name: Path, stream, prepared: File, location: str) -> None:
    """Release only our still-open, unchanged, never-published staging file."""
    with _stage(location, "staging cleanup"):
        _check_name(name, stream.fileno(), 1, location)
        if not same_file(_file(stream), prepared):
            raise StorageError(f"{location} staging conflict. Preserve the changed file.")
        name.unlink()
        _sync(name.parent)


def _publish(path: Path, directory: int, stream, name: Path | None, before: File | None,
             after: File, location: str) -> File:
    fd = stream.fileno()
    if before is not None:
        with _stage(location, "replacement"):
            # A successful rename consumes the name. Never unlink it in a
            # finally clause, even if the subsequent readback fails.
            os.replace(name, path)
    elif name is None:
        with _stage(location, "unnamed link"):
            os.link(f"/proc/self/fd/{fd}", path.name, dst_dir_fd=directory, follow_symlinks=True)
    else:
        with _stage(location, "named link"):
            try:
                os.link(name.name, path.name, src_dir_fd=directory, dst_dir_fd=directory,
                        follow_symlinks=False)
            except OSError as exc:
                if exc.errno in _UNSUPPORTED or exc.errno == errno.EEXIST:
                    _discard(name, stream, after, location)
                raise
        with _stage(location, "staging cleanup", effected=True):
            _check_name(path, fd, 2, location)
            _check_name(name, fd, 2, location)
            if _file(stream) != after:
                raise StorageError(f"{location} changed during publication. Preserve both names.")
            name.unlink()
    with _stage(location, "publication readback", effected=True):
        # The prepared descriptor supplied the node and, when available,
        # birth time. On 9p the final close can change ctime after unlink
        # or make the replacement visible for the first time.
        stream.close()
        os.fsync(directory)
        try:
            observed = read(path)
        except Refusal as exc:
            raise StorageError(f"{location} readback uncertain. Preserve all names and reconcile.") from exc
        if (observed != after or observed.node != after.node or observed.birth != after.birth):
            raise StorageError(f"{location} outcome unknown. Inspect the destination before retry.")
        return observed


def _change(path: Path, before: File | None, after: File | None, *,
            location: str = "Destination", recheck: Callable[[], None] | None = None,
            record: Callable[[File, bool], None] | None = None) -> File | None:
    """Run inside the cooperating writer window. Comparison alone cannot lock a name."""
    def check():
        if not same_file(read(path), before):
            raise StorageError(f"{location} conflict. Preserve the changed destination and plan again.")

    with _stage(location, "inspection"):
        check()
    if after is None:
        if before is None:
            raise Refusal("Missing removal target.")
        if recheck:
            recheck()
        with _stage(location, "withdrawal"):
            check()
            path.unlink()
        with _stage(location, "withdrawal readback", effected=True):
            _sync(path.parent)
            if read(path) is not None:
                raise StorageError(f"{location} withdrawal outcome unknown. Inspect before retry.")
        return None

    with _stage(location, "directory open"):
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        with _stage(location, "preparation"):
            fd, name = _temporary(path, directory, before is None)
        with os.fdopen(fd, "w+b") as stream:
            with _stage(location, "preparation"):
                _write(stream, after)
                prepared = _file(stream)
                if prepared != after:
                    raise StorageError(f"{location} preparation failed. Inspect data and mode.")
            try:
                if record:
                    record(prepared, False)
                if recheck:
                    recheck()
                with _stage(location, "publication check"):
                    if name is not None:
                        _check_name(name, fd, 1, location)
                    if not same_file(prepared, _file(stream)):
                        raise StorageError(f"{location} staging conflict. Preserve the changed file.")
                    check()
            except Refusal:
                if name is not None:
                    _discard(name, stream, prepared, location)
                raise
            observed = _publish(path, directory, stream, name, before, prepared, location)
            if record:
                record(observed, True)
            return observed
    finally:
        os.close(directory)


def _directory_birth(path: Path) -> str | None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        return _birth(fd, os.fstat(fd))
    finally:
        os.close(fd)


def _valid_identity(value: object) -> bool:
    return (isinstance(value, dict) and set(value) == {"sha256", "mode"}
            and is_digest(value["sha256"]) and type(value["mode"]) is int
            and 0 <= value["mode"] <= 0o777)


@dataclass
class Entry:
    target: str
    owner: str
    source: str
    version: str
    revision: str
    release: str
    choice: str
    dependencies: dict[str, str]
    prior: dict | None
    supplied: dict
    installed: dict
    observed: dict | None = None
    phase: str = "installing"
    prior_stamp: str | None = None
    prepared: str | None = None
    published: str | None = None

    def __post_init__(self):
        relative(self.target)
        relative(self.source)
        if (self.owner not in ("project", "graphvon")
                or not isinstance(self.version, str) or not self.version
                or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", self.revision)
                or not is_digest(self.release) or not is_digest(self.choice)
                or not isinstance(self.dependencies, dict)
                or not all(key and is_digest(value) for key, value in self.dependencies.items())
                or any(value is not None and not is_digest(value)
                       for value in (self.prior_stamp, self.prepared, self.published))
                or not _valid_identity(self.installed) or not _valid_identity(self.supplied)
                or self.phase not in ("installing", "installed", "removing", *PAIR_PHASES)
                or self.observed not in (None, self.installed)
                or (self.phase in ("installing", "preparing") and self.observed is not None)
                or (self.phase in ("installed", "removing") and self.observed is None)):
            raise Refusal("Unrecognized adoption entry.")
        if self.owner == "project":
            if self.prior != self.installed or self.phase != "installed":
                raise Refusal("Invalid project ownership record.")
        elif self.prior is not None:
            if self.target != ".codex/hooks.json" or set(self.prior) != {"data", "mode", "sha256"}:
                raise Refusal("Unsupported prior setting.")
            if not _valid_identity(self.before) or self.previous().identity() != self.before:
                raise Refusal("Previous setting is damaged.")

    @property
    def before(self) -> dict | None:
        if self.prior is None:
            return None
        return {key: self.prior[key] for key in ("mode", "sha256")}

    def previous(self) -> File | None:
        if self.owner != "graphvon":
            raise Refusal("Project-owned content must be retained.")
        if self.prior is None:
            return None
        return File(base64.b64decode(self.prior["data"], validate=True), self.prior["mode"])

    def outcome(self, local: File | None) -> str:
        content = identity(local)
        if self.phase in ("removing", "retiring") and content == self.before:
            return "removed"
        if content == self.installed:
            if self.owner == "graphvon":
                if self.published is not None:
                    matches = local.stamp == self.published
                else:
                    # After link + exit the ctime may have changed. A
                    # recycled inode or copied mtime alone cannot prove a
                    # pending write. Without birth evidence hold the file.
                    matches = (self.observed is None and self.prepared is not None
                               and self.prepared == local.birth)
                if not matches:
                    return "unconfirmed ownership"
            return "pending removal" if self.phase in ("removing", "retiring") else "installed"
        if self.phase in ("installing", "preparing") and content == self.before:
            if local is not None and (self.prior_stamp is None or local.stamp != self.prior_stamp):
                return "unconfirmed ownership"
            return "pending installation"
        return "local change"


def comparison(base: dict, local: dict | None, proposed: dict | None) -> str:
    if local == base:
        if proposed == base:
            return "unchanged"
        return "proposed deletion" if proposed is None else "proposed replacement"
    if proposed == base:
        return "local deletion" if local is None else "local edit"
    if proposed == local:
        return "converged without transfer of ownership"
    return "conflicting changes"


class Journal:
    """Only private recovery state is read from this file. Never execute it."""

    def __init__(self, root: Path, git_dir: Path):
        self.root = root
        self.git_dir = git_dir
        self.path = git_dir / "graphvon/adoption/state.json"
        self.entries: dict[str, Entry] = {}
        self.directories: dict[str, str | list[int]] = {}
        self.legacy = False
        inspect_destination(self.path, "Git recovery record state.json", journal=True)
        self._saved = read(self.path)
        if self._saved is None:
            return
        try:
            data = parse_json(self._saved.data.decode("utf-8"))
            checksum = data.pop("sha256")
            if (self._saved.mode != 0o600 or checksum != content_digest(data)
                    or set(data) != {"version", "root", "git_dir", "items", "directories"}
                    or type(data["version"]) is not int or data["version"] not in (1, 2)
                    or data["root"] != str(root) or data["git_dir"] != str(git_dir)):
                raise ValueError
            self.legacy = data["version"] == 1
            fields = {"prior_stamp", "prepared", "published"}
            for key, raw in data["items"].items():
                if (fields.intersection(raw) if self.legacy else fields.difference(raw)):
                    raise ValueError
                entry = Entry(**raw)
                if not self.legacy and entry.owner == "graphvon":
                    if ((entry.before is None) != (entry.prior_stamp is None)
                            or (entry.observed and not entry.published)
                            or (entry.published and not entry.prepared)):
                        raise ValueError
                self.entries[key] = entry
            if any(entry.phase in PAIR_PHASES for entry in self.entries.values()):
                self._validate_transition()
            for name, pair in data["directories"].items():
                if self.legacy:
                    if (not isinstance(pair, list) or len(pair) != 2
                            or any(type(x) is not int for x in pair)):
                        raise ValueError
                elif not is_digest(pair):
                    raise ValueError
                self.directories[relative(name)] = pair
        except (TypeError, ValueError, KeyError, AttributeError, Refusal, RecursionError) as exc:
            raise Refusal("Unknown or damaged recovery record. Resolve with its owner.") from exc

    @property
    def binding(self) -> str:
        return content_digest([identity(self._saved), stamp(self._saved)])

    def _require_current_format(self) -> None:
        if self.legacy:
            raise Refusal("Legacy recovery record. Preserve files and reconcile ownership before migration.")

    def location(self, path: Path) -> str:
        if path.is_relative_to(self.git_dir):
            return "Git " + str(path.relative_to(self.git_dir))
        if path.is_relative_to(self.root):
            return "Project " + str(path.relative_to(self.root))
        return "Reused project binding"

    def _validate_transition(self) -> None:
        profile = self.entries["profile"]
        phase = self.entries[EVENTS[0]].phase
        if (phase not in PAIR_PHASES or profile.phase != "installed"
                or profile.owner != "graphvon" or profile.target != "graphvon/adoption/profile.json"
                or {key for key, item in self.entries.items() if item.phase in PAIR_PHASES} != set(EVENTS)):
            raise Refusal("Incomplete Git transition record.")
        for event in EVENTS:
            entry = self.entries[event]
            if (entry.owner != "graphvon" or entry.prior is not None or entry.phase != phase
                    or entry.target != "hooks/" + event or entry.source != "integrations/git/" + event
                    or entry.installed["mode"] != 0o755
                    or (entry.version, entry.revision, entry.release) != (
                        profile.version, profile.revision, profile.release)
                    or entry.dependencies != {"profile": content_digest([profile.choice, profile.installed])}):
                raise Refusal("Mismatched Git transition binding.")

    def check_profile(self) -> None:
        """Require the installed profile instance throughout a supplied Git transition."""
        profile = self.entries.get("profile")
        if (not profile or profile.phase != "installed" or profile.owner != "graphvon"
                or profile.target != "graphvon/adoption/profile.json"
                or profile.outcome(read(self.git_dir / profile.target)) != "installed"):
            raise StorageError("Git profile missing or changed. Preserve both slots and reconcile ownership.")

    def begin_pair(self, entries: dict[str, Entry], *, removing: bool) -> None:
        """Persist approval for both slots together, before the first effect."""
        self.check_current()
        self.check_profile()
        for event in EVENTS:
            entry = entries[event]
            entry.phase = "retiring" if removing else "preparing"
            self.entries[event] = entry
        self._validate_transition()
        self.save()

    def finish_pair(self, *, removing: bool) -> None:
        self.check_current()
        self._validate_transition()
        self.check_profile()
        for event in EVENTS:
            entry = self.entries[event]
            current = read(self.git_dir / entry.target)
            if entry.outcome(current) != ("removed" if removing else "installed"):
                raise Refusal("Git pair changed before confirmation. Inspect both slots.")
            if not removing:
                entry.published = current.stamp
        for event in EVENTS:
            if removing:
                del self.entries[event]
            else:
                entry = self.entries[event]
                entry.phase = "installed"
                entry.observed = entry.installed
        self.save()

    def save(self) -> None:
        self._require_current_format()
        location = "Git recovery record state.json"
        if not self.entries and not self.directories:
            if self._saved is not None:
                _change(self.path, self._saved, None, location=location)
                self._saved = None
            return
        data = {
            "version": 2, "root": str(self.root), "git_dir": str(self.git_dir),
            "items": {key: asdict(item) for key, item in self.entries.items()},
            "directories": self.directories,
        }
        data["sha256"] = content_digest(data)
        value = File((canonical_json(data) + "\n").encode(), 0o600)
        if value == self._saved:
            return
        with _stage(location, "directory preparation"):
            for folder in missing_parents(self.path):
                folder.mkdir(mode=0o700)
                _sync(folder.parent)
            if self.path.parent.stat().st_mode & 0o077:
                raise Refusal("Private adoption directory requires owner-only access.")
        self._saved = _change(self.path, self._saved, value, location=location)

    def check_current(self) -> None:
        self._require_current_format()
        if not same_file(read(self.path), self._saved):
            raise StorageError("Git recovery record changed. Reconcile before continuing.")

    def install(self, key: str, path: Path, entry: Entry, after: File,
                recheck: Callable[[], None]) -> File:
        def check():
            recheck()
            self.check_current()

        def record(file: File, published: bool):
            if published:
                entry.published = file.stamp
                # Without creation time there is no automatic recovery
                # between publication and this descriptor-bound checkpoint.
                if file.birth is None:
                    self.save()
            else:
                entry.prepared = file.birth or file.stamp
                entry.published = None
                self.save()

        check()
        if entry.installed != after.identity():
            raise Refusal("Selected content changed.")
        current = read(path)
        if key not in self.entries:
            if identity(current) != entry.before:
                raise Refusal("Prior state changed.")
            if entry.owner == "graphvon":
                if entry.prior_stamp and entry.prior_stamp != stamp(current):
                    raise Refusal("Prior file instance changed. Preserve it and plan again.")
                entry.prior_stamp = stamp(current)
            self.entries[key] = entry
            self.save()
        elif self.entries[key] != entry:
            raise Refusal("Conflicting installation intent.")
        check()
        current = read(path)
        if entry.outcome(current) == "pending installation":
            for folder in missing_parents(path):
                check()
                private = folder.is_relative_to(self.git_dir)
                with _stage(self.location(path), "directory preparation"):
                    folder.mkdir(mode=0o700 if private else 0o755)
                    _sync(folder.parent)
                    if not private:
                        birth = _directory_birth(folder)
                        if birth:
                            self.directories[str(folder.relative_to(self.root))] = birth
                            self.save()
            check()
            _change(path, current, after, location=self.location(path), recheck=check, record=record)
        current = read(path)
        if current != after or entry.outcome(current) != "installed":
            raise Refusal("Unresolved installation. Retain the local result and reconcile with its owner.")
        if entry.phase == "installing":
            entry.phase = "installed"
            entry.observed = after.identity()
            entry.published = current.stamp
            self.save()
        return current

    def relinquish(self, key: str, path: Path, recheck: Callable[[], None]) -> None:
        """Release only the confirmed claim in one journal write. Never mutate the file."""
        entry = self.entries[key]
        recheck()
        self.check_current()
        if (entry.phase != "installed" or entry.observed != entry.installed
                or entry.installed != entry.supplied or path != self.root / entry.target
                or entry.outcome(read(path)) != "installed"
                or any(key in other.dependencies for other in self.entries.values())):
            raise Refusal("Unresolved ownership or consumer. Retain the recovery record.")
        if key == "license":
            if entry.source != "LICENSE" or entry.target != ".graphvon/GRAPHVON-LICENSE":
                raise Refusal("Cannot establish the Graphvon notice binding.")
        elif (entry.owner != "graphvon" or entry.before is not None
              or not (key == "method" or key.startswith(("skill:", "template:")))):
            raise Refusal("Only newly supplied project materials can change ownership.")
        del self.entries[key]
        self.save()

    def remove(self, key: str, path: Path, recheck: Callable[[], None]) -> None:
        entry = self.entries[key]
        recheck()
        self.check_current()
        current = read(path)
        if any(key in other.dependencies for other in self.entries.values()):
            raise Refusal("A dependent binding remains. Resolve that consumer first.")
        outcome = entry.outcome(current)
        if entry.owner == "graphvon" and outcome not in ("pending installation", "removed"):
            if outcome not in ("installed", "pending removal"):
                raise Refusal("Changed or unconfirmed file retained. Reconcile ownership before removal.")
            if entry.phase != "retiring":
                entry.phase = "removing"
                entry.observed = entry.installed
                entry.published = current.stamp
                self.save()

            def check():
                recheck()
                self.check_current()

            _change(path, current, entry.previous(), location=self.location(path), recheck=check)
        if entry.phase == "retiring":
            return
        del self.entries[key]
        self.save()

    def prune(self) -> None:
        """Remove only empty project folders created and identified by us."""
        for name in sorted(self.directories, key=lambda item: -len(Path(item).parts)):
            path = self.root / name
            self.check_current()
            missing_parents(path)
            try:
                info = path.lstat()
                if (stat.S_ISDIR(info.st_mode)
                        and _directory_birth(path) == self.directories[name]
                        and not any(path.iterdir())):
                    path.rmdir()
                    _sync(path.parent)
            except FileNotFoundError:
                pass
            del self.directories[name]
            self.save()


def pending_git_transition(root: Path, event: str) -> bool:
    """Only an owned pre-commit can be idle during a recorded transition.

    Installation writes pre-commit first and removal deletes it last. A lone
    commit-msg therefore cannot be explained by either operation.
    """
    if event != "pre-commit" or not root.is_absolute():
        return False
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(root), "rev-parse", "--path-format=absolute",
             "--show-toplevel", "--git-dir", "--git-common-dir",
             "--git-path", "hooks/pre-commit", "--git-path", "hooks/commit-msg",
             "--git-path", "graphvon/adoption/state.json"],
            capture_output=True, check=True, timeout=5,
        )
        top, git_dir, common, pre, msg, state = map(Path, os.fsdecode(result.stdout).splitlines())
        if (top != root or git_dir != common or state != git_dir / "graphvon/adoption/state.json"
                or (pre, msg) != tuple(git_dir / "hooks" / name for name in EVENTS)):
            return False
        journal = Journal(root, git_dir)
        entry = journal.entries.get(event)
        if not entry or entry.phase not in PAIR_PHASES:
            return False
        profile = journal.entries["profile"]
        return (not journal.legacy and profile.outcome(read(git_dir / profile.target)) == "installed"
                and entry.outcome(read(pre)) in ("installed", "pending removal")
                and identity(read(msg)) != journal.entries["commit-msg"].installed)
    except (OSError, ValueError, Refusal, subprocess.SubprocessError):
        return False
