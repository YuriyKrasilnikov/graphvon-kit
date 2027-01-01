"""Explicit per-checkout decisions for cooperating operators in one local account.

The catalogue records consent, not installed state. Do not restore an older
catalogue over active decisions. Never authorize from a saved plan alone.
"""

from __future__ import annotations

from contextlib import contextmanager, ExitStack
import fcntl
import os
from pathlib import Path
import re
import secrets
import stat
import unicodedata

from .adoption_state import File, _change, _directory_birth, checkout_identity, is_digest, read
from .contracts import Refusal, canonical_json, content_digest, parse_json
from .feedback_store import _checkout, outside_git


GRANTS = frozenset(("status", "feedback", "update", "shared", "push"))
SETTINGS = frozenset(("requirements", "observations", "codex_settings", "feedback_python",
                      "shared_python", "shared_bundle", "target_shared_python", "from_bundle",
                      "from_python", "from_record", "profile"))
_FIELDS = {"name", "root", "git_dir", "common", "generation", "grants", "groups", "channel", "settings"}


@contextmanager
def _storage():
    try:
        yield
    except BlockingIOError:
        raise Refusal("Registration busy. Finish the current admission before changing it.") from None
    except (OSError, ValueError, RuntimeError):
        raise Refusal("Check access to the private catalogue and the original checkout.") from None


def _require(condition):
    if not condition:
        raise Refusal("Invalid project registration. Check the name, grants and local settings.")


def _label(value: str) -> None:
    _require(isinstance(value, str) and value and value == value.strip()
             and unicodedata.is_normalized("NFC", value)
             and not any(unicodedata.category(c) in {"Cc", "Cs", "Cf", "Zl", "Zp"} for c in value))


def _path(value: str) -> Path:
    _require(isinstance(value, str) and value.isprintable())
    path = Path(value)
    _require(path.anchor == "/" and ".." not in path.parts and str(path) == value)
    return path


def _validate(entry: dict) -> None:
    _require(isinstance(entry, dict) and entry.keys() == _FIELDS)
    _label(entry["name"])
    for field in ("root", "git_dir", "common"):
        _path(entry[field])
    _require(isinstance(entry["generation"], str) and re.fullmatch("[0-9a-f]{32}", entry["generation"]))
    _require(entry["channel"] in ("stable", "preview", "any"))
    for field in ("grants", "groups"):
        values = entry[field]
        _require(isinstance(values, list))
        for value in values:
            _label(value)
        _require(len(values) == len(set(values)))
    _require(GRANTS.issuperset(entry["grants"]))
    settings = entry["settings"]
    _require(isinstance(settings, dict) and settings.keys() <= SETTINGS)
    for value in settings.values():
        _path(value)


def _checkout_key(root: Path) -> tuple[str, str, str]:
    """Read only the exact root and its Git pointers. No Git or project commands."""
    _require(isinstance(root, Path))
    _path(str(root))
    if any(key in os.environ for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")):
        raise Refusal("Remove Git directory overrides before using a project registration.")
    identity, git = _checkout(root)
    common = git if git == root / ".git" else git.parent.parent
    try:
        (common / "commondir").lstat()
    except FileNotFoundError:
        pass
    else:
        raise Refusal("Check the common Git directory before enrolling this checkout.")
    # The common directory can have another lifetime than the linked checkout.
    # On mounts without birth time, also bind a persistent Git file to catch
    # reinitialization when directory numbers are recycled. Read no contents.
    basis = [identity, checkout_identity(root, common) if common != git else identity]
    if any(_directory_birth(folder) is None for folder in {root, git, common}):
        marker = common / "config" if git == common else git / "gitdir"
        info = marker.lstat()
        _require(stat.S_ISREG(info.st_mode))
        basis.append([info.st_dev, info.st_ino, info.st_ctime_ns])
    return str(git), str(common), content_digest(basis)


def _live(entry: dict, identity: str) -> None:
    if _checkout_key(Path(entry["root"])) != (entry["git_dir"], entry["common"], identity):
        raise Refusal("The checkout instance changed. Inspect the intended project before enrolling again.")


def _private(info: os.stat_result, directory: bool) -> None:
    if (info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != (0o700 if directory else 0o600)
            or not (stat.S_ISDIR(info.st_mode) if directory else
                    stat.S_ISREG(info.st_mode) and info.st_nlink == 1)):
        raise Refusal("Use a private owner-only catalogue without links.")


def _folder(create: bool) -> Path | None:
    home = Path.home()
    _path(str(home))
    folder = home / ".local/state/graphvon/manage/projects"
    for parent in (*reversed(folder.parents), folder):
        try:
            info = parent.lstat()
        except FileNotFoundError:
            if not create:
                return None
            parent.mkdir(mode=0o700, exist_ok=True)
            info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or not outside_git(parent):
            raise Refusal("Keep the private catalogue outside Git and away from symbolic links.")
        if parent.is_relative_to(home) and (info.st_uid != os.geteuid() or info.st_mode & 0o022):
            raise Refusal("Check ownership and write permissions on the private state path.")
        if parent in (folder, folder.parent):
            _private(info, True)
    return folder


def _file(folder: Path, root: str) -> Path:
    return folder / (content_digest(root) + ".json")


def _record(path: Path) -> tuple[File, dict, str]:
    info = path.lstat()
    _private(info, False)
    file = read(path)
    _require(file and file.node == (info.st_dev, info.st_ino) and file.mode == 0o600)
    record = parse_json(file.data.decode())
    _require(isinstance(record, dict) and record.keys() == {"version", "identity", "entry", "digest"}
             and type(record["version"]) is int and record["version"] == 1)
    entry, identity = record["entry"], record["identity"]
    _validate(entry)
    _require(is_digest(identity) and record["digest"] == content_digest([identity, entry])
             and path == _file(path.parent, entry["root"]))
    return file, entry, identity


@contextmanager
def _lock(path: Path, *, directory: bool, write: bool):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(path, flags | (os.O_DIRECTORY if directory else 0))
    try:
        fcntl.flock(fd, (fcntl.LOCK_EX if write else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        info = os.fstat(fd)
        _private(info, directory)
        _require(os.path.samestat(info, path.lstat()))
        yield info
    finally:
        os.close(fd)


def _catalogue(folder: Path) -> list[dict]:
    entries = [_record(path)[1] for path in folder.iterdir() if path.name.endswith(".json")]
    _require(len(entries) == len({entry["name"] for entry in entries}))
    return sorted(entries, key=lambda entry: entry["name"])


class Store:
    def directory(self) -> Path:
        """Validated private state for the operation journal, separate from registrations."""
        with _storage():
            return _folder(True).parent

    def entries(self) -> list[dict]:
        """List explicit decisions only. Absence is different from an unreadable store."""
        with _storage():
            folder = _folder(False)
            if folder is None:
                return []
            with _lock(folder, directory=True, write=False):
                return _catalogue(folder)

    def register(self, root: Path, name: str, *, grants: list[str], groups: list[str],
                 channel: str = "any", settings: dict | None = None) -> dict:
        """Replace the whole decision, including any omitted optional settings."""
        with _storage():
            git, common, identity = _checkout_key(root)
            entry = dict(name=name, root=str(root), git_dir=git, common=common,
                         generation=secrets.token_hex(16), grants=grants, groups=groups,
                         channel=channel, settings={} if settings is None else settings)
            _validate(entry)
            data = canonical_json(dict(version=1, entry=entry, identity=identity,
                                       digest=content_digest([identity, entry])))
            return self._replace(root, entry, identity, File(data.encode(), 0o600))

    def detach(self, root: Path) -> dict:
        with _storage():
            return self._replace(root, None, _checkout_key(root)[2], None)

    @staticmethod
    def _replace(root: Path, entry: dict | None, identity: str, after: File | None) -> dict:
        folder = _folder(entry is not None)
        if folder is None:
            raise Refusal("No project registration to withdraw.")
        path = _file(folder, str(root))
        with ExitStack() as locks:
            directory = locks.enter_context(_lock(folder, directory=True, write=True))
            before = None
            if entry is not None and any(item["root"] != str(root) and item["name"] == entry["name"]
                                         for item in _catalogue(folder)):
                raise Refusal("Choose a project name unique to this account.")
            try:
                path.lstat()
            except FileNotFoundError:
                if entry is None:
                    raise Refusal("No project registration to withdraw.") from None
            else:
                locks.enter_context(_lock(path, directory=False, write=True))
                before, previous, saved = _record(path)
                if entry is None:
                    entry, identity = previous, saved

            def check():
                _require(_folder(False) == folder and os.path.samestat(directory, folder.lstat()))
                _live(entry, identity)

            _change(path, before, after, location="Project registration", recheck=check)
            return entry

    @contextmanager
    def authorize(self, entry: dict, grant: str | None = None):
        """Hold only this grant through admission. Other projects remain independent."""
        with ExitStack() as locks:
            with _storage():
                _validate(entry)
                folder = _folder(False)
                if folder is None:
                    raise Refusal("The registration is unavailable. Review the local project selection.")
                path = _file(folder, entry["root"])
                held = locks.enter_context(_lock(path, directory=False, write=False))
                file, current, identity = _record(path)
                if current != entry or file.node != (held.st_dev, held.st_ino):
                    raise Refusal("Project registration changed. Review the new decision before continuing.")
                if grant is not None and grant not in current["grants"]:
                    raise Refusal("This project has not granted the requested operation.")
                _live(current, identity)
            yield

    def verify(self, entry: dict, grant: str | None = None) -> None:
        with self.authorize(entry, grant):
            pass
