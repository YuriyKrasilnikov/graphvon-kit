"""Private, checkout-local recovery for the direct adoption profile.

An intent records one expected transition. A matching readback can finish that
transition, but does not approve any subsequent write. Callers supply the
current destination and revalidate its selection and providers on each retry.
"""

from __future__ import annotations

import base64
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from typing import Callable

from .contracts import Refusal, canonical_json, content_digest, parse_json


EVENTS = ("pre-commit", "commit-msg")
PAIR_PHASES = ("preparing", "retiring")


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

    def identity(self) -> dict:
        return {"sha256": digest(self.data), "mode": self.mode}


def identity(file: File | None) -> dict | None:
    return file.identity() if file is not None else None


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
    return File(path.read_bytes(), stat.S_IMODE(info.st_mode))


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


def _publish(path: Path, after: File) -> None:
    """Publish an unnamed inode once. A crash cannot leave a second name."""
    if not hasattr(os, "O_TMPFILE"):
        raise Refusal("Exclusive installation needs unnamed temporary files and linkat.")
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(".", os.O_TMPFILE | os.O_WRONLY, 0o600, dir_fd=directory)
        with os.fdopen(fd, "wb") as stream:
            _write(stream, after)
            # Supplying a directory descriptor selects linkat. Only the
            # kernel's reference to our own open descriptor is followed.
            os.link(f"/proc/self/fd/{fd}", path.name, dst_dir_fd=directory, follow_symlinks=True)
    except FileExistsError as exc:
        raise Refusal("Destination appeared during publication. Inspect it and plan again.") from exc
    finally:
        os.close(directory)


def _change(path: Path, before: File | None, after: File | None) -> None:
    if read(path) != before:
        raise Refusal("Destination changed. Inspect it and plan again.")
    if after is None:
        path.unlink()
    elif before is None:
        _publish(path, after)
    else:
        fd, name = tempfile.mkstemp(dir=path.parent, prefix=".adopt-")
        try:
            with os.fdopen(fd, "wb") as stream:
                _write(stream, after)
            if read(path) != before:
                raise Refusal("Destination changed during preparation.")
            os.replace(name, path)
        finally:
            Path(name).unlink(missing_ok=True)
    _sync(path.parent)
    if read(path) != after:
        raise Refusal("Write outcome unknown. Inspect the destination before retry.")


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

    def __post_init__(self):
        relative(self.target)
        relative(self.source)
        if (self.owner not in ("project", "graphvon")
                or not isinstance(self.version, str) or not self.version
                or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", self.revision)
                or not is_digest(self.release) or not is_digest(self.choice)
                or not isinstance(self.dependencies, dict)
                or not all(key and is_digest(value) for key, value in self.dependencies.items())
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

    def outcome(self, local: dict | None) -> str:
        if self.phase in ("removing", "retiring") and local == self.before:
            return "removed"
        if local == self.installed:
            return "pending removal" if self.phase in ("removing", "retiring") else "installed"
        if self.phase in ("installing", "preparing") and local == self.before:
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
        self.directories: dict[str, list[int]] = {}
        self._saved = read(self.path)
        if self._saved is None:
            return
        try:
            data = parse_json(self._saved.data.decode("utf-8"))
            checksum = data.pop("sha256")
            if (self._saved.mode != 0o600 or checksum != content_digest(data)
                    or set(data) != {"version", "root", "git_dir", "items", "directories"}
                    or type(data["version"]) is not int or data["version"] != 1
                    or data["root"] != str(root) or data["git_dir"] != str(git_dir)):
                raise ValueError
            for key, raw in data["items"].items():
                self.entries[key] = Entry(**raw)
            if any(entry.phase in PAIR_PHASES for entry in self.entries.values()):
                self._validate_transition()
            for name, pair in data["directories"].items():
                if (not isinstance(pair, list) or len(pair) != 2
                        or any(type(x) is not int for x in pair)):
                    raise ValueError
                self.directories[relative(name)] = pair
        except (TypeError, ValueError, KeyError, AttributeError, Refusal, RecursionError) as exc:
            raise Refusal("Unknown or damaged recovery record. Resolve with its owner.") from exc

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

    def begin_pair(self, entries: dict[str, Entry], *, removing: bool) -> None:
        """Persist approval for both slots together, before the first effect."""
        self.check_current()
        for event in EVENTS:
            entry = entries[event]
            entry.phase = "retiring" if removing else "preparing"
            self.entries[event] = entry
        self._validate_transition()
        self.save()

    def finish_pair(self, *, removing: bool) -> None:
        self.check_current()
        self._validate_transition()
        for event in EVENTS:
            entry = self.entries[event]
            expected = None if removing else entry.installed
            if identity(read(self.git_dir / entry.target)) != expected:
                raise Refusal("Git pair changed before confirmation. Inspect both slots.")
        for event in EVENTS:
            if removing:
                del self.entries[event]
            else:
                entry = self.entries[event]
                entry.phase = "installed"
                entry.observed = entry.installed
        self.save()

    def save(self) -> None:
        if not self.entries and not self.directories:
            if self._saved is not None:
                _change(self.path, self._saved, None)
                self._saved = None
            return
        data = {
            "version": 1, "root": str(self.root), "git_dir": str(self.git_dir),
            "items": {key: asdict(item) for key, item in self.entries.items()},
            "directories": self.directories,
        }
        data["sha256"] = content_digest(data)
        value = File((canonical_json(data) + "\n").encode(), 0o600)
        if value == self._saved:
            return
        for folder in missing_parents(self.path):
            folder.mkdir(mode=0o700)
            _sync(folder.parent)
        if self.path.parent.stat().st_mode & 0o077:
            raise Refusal("Private adoption directory requires owner-only access.")
        _change(self.path, self._saved, value)
        self._saved = value

    def check_current(self) -> None:
        if read(self.path) != self._saved:
            raise Refusal("Recovery record changed. Reconcile before continuing.")

    def install(self, key: str, path: Path, entry: Entry, after: File,
                recheck: Callable[[], None]) -> None:
        recheck()
        self.check_current()
        if entry.installed != after.identity():
            raise Refusal("Selected content changed.")
        if key not in self.entries:
            current = read(path)
            if identity(current) != entry.before:
                raise Refusal("Prior state changed.")
            self.entries[key] = entry
            self.save()
        elif self.entries[key] != entry:
            raise Refusal("Conflicting installation intent.")
        if entry.phase not in ("installing", "preparing"):
            return
        if entry.outcome(identity(read(path))) == "pending installation":
            for folder in missing_parents(path):
                recheck()
                folder.mkdir(mode=0o700 if folder.is_relative_to(self.git_dir) else 0o755)
                _sync(folder.parent)
                if not folder.is_relative_to(self.git_dir):
                    info = folder.stat()
                    self.directories[str(folder.relative_to(self.root))] = [info.st_dev, info.st_ino]
                    self.save()
            recheck()
            self.check_current()
            _change(path, entry.previous(), after)
        if read(path) != after:
            raise Refusal("Unresolved installation. Retain the local result.")
        if entry.phase == "preparing":
            return
        entry.phase = "installed"
        entry.observed = after.identity()
        self.save()

    def relinquish(self, key: str, path: Path, recheck: Callable[[], None]) -> None:
        """Release only the confirmed claim in one journal write. Never mutate the file."""
        entry = self.entries[key]
        recheck()
        self.check_current()
        if (entry.phase != "installed" or entry.observed != entry.installed
                or entry.installed != entry.supplied or path != self.root / entry.target
                or identity(read(path)) != entry.installed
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
        outcome = entry.outcome(identity(current))
        if entry.owner == "graphvon" and outcome not in ("pending installation", "removed"):
            if identity(current) != entry.installed:
                raise Refusal("Locally changed item retained for its owner.")
            if entry.phase != "retiring":
                entry.phase = "removing"
                entry.observed = entry.installed
                self.save()
            recheck()
            self.check_current()
            _change(path, current, entry.previous())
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
                        and [info.st_dev, info.st_ino] == self.directories[name]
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
        return (identity(read(pre)) == entry.installed
                and identity(read(msg)) != journal.entries["commit-msg"].installed)
    except (OSError, ValueError, Refusal, subprocess.SubprocessError):
        return False
