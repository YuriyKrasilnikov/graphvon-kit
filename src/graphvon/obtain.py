"""Obtain, compare or explicitly switch a pinned direct release in this checkout."""

from __future__ import annotations

import argparse
import ast
import base64
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import asdict, dataclass, replace
from email.parser import BytesParser
import errno
import fcntl
from importlib import metadata
from io import BytesIO
import json
import os
from pathlib import Path
import re
import select
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import tomllib
from time import monotonic, perf_counter_ns
from urllib.parse import parse_qs, urlsplit
from zipfile import BadZipFile, ZipFile

# A separately verified source distribution can start with stdlib Python.
# Only the selected release's isolated interpreter runs adoption and hooks.
if __name__ == "__main__" and not __package__:
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        raise SystemExit("Use python -I -B with the trusted release entry.")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from graphvon.adopt import CODEX, GIT_MODULES, NOTICE, Bundle, Checkout, Runtime, Selection, _git, _git_hook, _settings_paths
from graphvon.adoption_state import (
    EVENTS, File, Journal, SharedPair, _birth, _cancel_preparation, _change, _check_name,
    _directory_birth, _discard, _file, _publish, _stage, _temporary, _write,
    digest, identity, inspect_destination, is_digest, missing_parents, read, relative, same_file, stamp, writer,
)
from graphvon.contracts import Refusal, canonical_json, content_digest, parse_json
from graphvon.sources import _pages
from graphvon.transition import (
    DIRECT_050, DIRECT_051, Installation as TransitionInstallation, Transition, _DIRECT,
    _PREVIEWS_FOR_060, _MATERIAL_MANIFEST, _SharedTransfer, _check_monitor, _confirmed,
    _migrate, _migration_path, _ordered_clients, _reader_access, _reverse_transition,
    VERSION as VERSION, _ordered_channel, _ordered_reverse, _version, _version_key,
)


REPOSITORY = "YuriyKrasilnikov/graphvon-kit"
GIT_ONLY = {"version": 1, "templates": {}, "skills": {}, "codex": False}
SUPPLY = {"venv", "bundle", "selection.json"}
RETIREMENT = "user.graphvon.retirement"
PREPARATION = "user.graphvon.preparation"
_TRANSITION_NOTICE_SECONDS = 240


def _entry_identity() -> dict:
    module = Path(__file__).resolve()
    try:
        distribution = metadata.distribution("graphvon")
        version = (distribution.version if distribution.locate_file("graphvon/obtain.py").resolve() == module
                   else None)
    except metadata.PackageNotFoundError:
        version = None
    return {"version": version, "python": sys.executable, "module": str(module),
            "isolated": bool(sys.flags.isolated), "bytecode": not sys.flags.dont_write_bytecode}


def _required_file(path: Path) -> File:
    file = read(path)
    if file is None:
        raise Refusal(f"Missing {path.name}. Check the selected inputs before retrying.")
    return file


def _bytes(path: Path) -> bytes:
    return _required_file(path).data


def _github(resource: str, *options: str) -> bytes:
    try:
        return subprocess.check_output(
            ["gh", "api", "--hostname", "github.com", "--method", "GET", *options,
             f"repos/{REPOSITORY}/releases{resource}"],
            timeout=90, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
            env={**os.environ, "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1"},
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise Refusal("Release service unavailable. Check gh access or use verified offline inputs.") from error


def _identity(record: dict) -> tuple[str, bool]:
    if (not isinstance(record, dict) or record.get("draft") is not False
            or type(record.get("prerelease")) is not bool or not isinstance(record.get("html_url"), str)):
        raise Refusal("Expected a published release with an explicit channel.")
    preview = record["prerelease"]
    version = _version(record.get("tag_name"), preview)
    url = urlsplit(record["html_url"])
    if (url.scheme != "https" or url.netloc != "github.com" or url.query or url.fragment
            or url.path.lower() != f"/{REPOSITORY.lower()}/releases/tag/v{version}"):
        raise Refusal("Unknown release repository or tag.")
    _check_channel(version, preview)
    return version, preview


def _check_channel(version: str, preview: bool) -> None:
    """Match the reviewed channel even for older releases with numeric preview tags."""
    published = _DIRECT.get(version)
    if published is not None and preview is not published.preview:
        raise Refusal("Release channel differs from the reviewed publication.")
    if version in _ordered_clients() and not _ordered_channel(version, preview):
        raise Refusal("Release channel differs from the reviewed ordered client.")


class EmptyChannel(Refusal):
    """A complete release listing contained no stable release."""


def _stable(retained_version: str = "") -> tuple[dict, dict | None]:
    """Keep the highest stable record and any observation of the pinned tag."""
    listed = None
    records = _pages(_github("", "--paginate").decode(), paginated=True)
    stable = {}
    published = set()
    for row in records:
        if row.get("draft") is True:
            continue
        version, preview = _identity(row)
        # A preview and a stable record can claim the same tag under distinct release IDs.
        if version in published:
            raise Refusal("Ambiguous stable release listing. A published tag occurs more than once.")
        published.add(version)
        if version == retained_version:
            listed = row
        if not preview:
            stable[_version_key(version)] = row
    if not stable:
        raise EmptyChannel("No stable release published. A preview requires an explicit version choice.")
    return stable[max(stable)], listed


def _verified_inputs(body: str) -> tuple[str, str, str]:
    """Accept the release's labelled Markdown fields, including list and table forms."""
    markup = str.maketrans("", "", "*_`")
    lines = [line.translate(markup).strip() for line in body.splitlines()]
    headings = [i for i, line in enumerate(lines)
                if re.fullmatch(r"#{0,6}\s*Verified inputs:?", line, re.I)]
    if len(headings) != 1:
        raise Refusal("Expected one Verified inputs section in the trusted release record.")
    section = []
    for line in lines[headings[0] + 1:]:
        if line.startswith("#"):
            break
        section.append(line.lstrip("-+| "))

    def field(label: str, pattern: str) -> str:
        rows = [line for line in section if re.match(label + r"\b", line, re.I)]
        values = re.findall(r"\b[0-9a-fA-F]{40,64}\b", rows[0]) if len(rows) == 1 else []
        if len(values) != 1 or not re.fullmatch(pattern, values[0]):
            raise Refusal(f"Missing or ambiguous {label} in Verified inputs.")
        return values[0]

    return (field("Source revision", r"[0-9a-f]{40}(?:[0-9a-f]{24})?"),
            field("Archive SHA-256", r"[0-9a-f]{64}"), field("Wheel SHA-256", r"[0-9a-f]{64}"))


@dataclass(frozen=True)
class Release:
    version: str
    preview: bool
    revision: str
    archive_sha256: str
    wheel_sha256: str

    @classmethod
    def select(cls, record: dict, version: str, preview: bool) -> Release:
        actual, channel = _identity(record)
        if channel != preview or (version and actual != version):
            raise Refusal("Release differs from the selected version or channel.")
        if not isinstance(record.get("body"), str):
            raise Refusal("Missing verified release inputs.")
        return cls(actual, channel, *_verified_inputs(record["body"]))

    @property
    def archive(self) -> str:
        return f"graphvon-{self.version}.tar"

    @property
    def wheel(self) -> str:
        return f"graphvon-{self.version}-py3-none-any.whl"

    def check_channel(self) -> None:
        # Numeric historical previews remain readable. Do not infer their
        # channel from the absence of a suffix in a stored choice key.
        _version("v" + self.version, self.preview)
        _check_channel(self.version, self.preview)

    def obtain(self, assets: list, offline: Path | None) -> bytes:
        self.check_channel()
        def asset(name: str) -> bytes:
            if offline:
                return _bytes(offline / name)
            ids = [item.get("id") for item in assets if item.get("name") == name]
            if len(ids) != 1 or type(ids[0]) is not int or ids[0] <= 0:
                raise Refusal(f"Missing or ambiguous release asset {name}.")
            return _github(f"/assets/{ids[0]}", "--header", "Accept: application/octet-stream")

        if asset(self.archive + ".sha256") != f"{self.archive_sha256}  {self.archive}\n".encode():
            raise Refusal("Companion checksum differs from the trusted release.")
        return asset(self.archive)

    def unpack(self, data: bytes, folder: Path, reuse: bool = False, *,
               before_write: Callable[[], None] | None = None,
               prepared: Callable[[], None] | None = None) -> Bundle:
        self.check_channel()
        if digest(data) != self.archive_sha256:
            raise Refusal("Archive SHA-256 mismatch.")
        expected = {}
        with tarfile.open(fileobj=BytesIO(data), mode="r:") as archive:
            for member in archive:
                name = relative(member.name)
                mode = 0o755 if name in {f"integrations/git/{event}" for event in EVENTS} else 0o644
                if (name in expected or member.type != tarfile.REGTYPE or member.mode != mode
                        or member.size <= 0 or member.size > len(data)):
                    raise Refusal("Unexpected archive member, type or mode.")
                expected[name] = File(archive.extractfile(member).read(), mode)
        missing_parents(folder / "manifest.json")
        if not reuse or not folder.exists():
            if before_write is not None:
                before_write()
            for name, file in expected.items():
                path = folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as target:
                    target.write(file.data)
                path.chmod(file.mode)
        # The trusted archive, not a newly computed seal of surviving files,
        # establishes every reusable byte and mode. Unknown directories count
        # too, even if empty. Never repair a partial or changed tree in place.
        directories = {str(parent) for name in expected for parent in Path(name).parents
                       if parent != Path(".")}
        actual, actual_directories = {}, set()
        for path in folder.rglob("*"):
            name = str(path.relative_to(folder))
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                actual_directories.add(name)
            elif stat.S_ISREG(mode):
                actual[name] = _required_file(path)
            else:
                raise Refusal("Unconfirmed preparation bundle. Keep its contents and resolve links or special files.")
        if actual != expected or actual_directories != directories:
            raise Refusal("Incomplete or changed preparation bundle. Keep its contents; after checking consumers, "
                          "move bundle outside the preparation and retry the same trusted release.")
        # The caller can retain cleanup evidence for these exact archive
        # contents before checking compatibility. A rejected wheel or manifest
        # must not strand an otherwise unchanged, unused preparation.
        if prepared is not None:
            prepared()
        bundle = Bundle(folder)
        manifest = parse_json(_bytes(folder / "manifest.json").decode())
        if ((bundle.version, bundle.revision, bundle.wheel) != (self.version, self.revision, self.wheel)
                or expected.keys() != {*bundle.files, "manifest.json"}
                or manifest.get("requires_python") != ">=3.11"
                or manifest.get("dependencies") != ["PyYAML>=6.0.3,<7"]):
            raise Refusal("Incompatible release identity, inventory or runtime requirements.")
        for name in bundle.files:
            bundle.source(name)
        bundle.check_notices()
        if set(bundle.components) != {"guides", "method", "adopt", "documentation", "templates",
                                      "git", "codex", "python"}:
            raise Refusal("Check the release component and notice inventory.")
        wheel = bundle.source(self.wheel).data
        if digest(wheel) != self.wheel_sha256:
            raise Refusal("Wheel SHA-256 mismatch.")
        prefix = f"graphvon-{self.version}.dist-info/"
        with ZipFile(BytesIO(wheel)) as archive:
            members = archive.namelist()
            for name in members:
                if not relative(name).startswith(("graphvon/", prefix)):
                    raise Refusal("Unexpected wheel installation path.")
            metadata = BytesParser().parsebytes(archive.read(prefix + "METADATA"))
            required = {"graphvon/__init__.py", "graphvon/adopt.py", "graphvon/git_docs.py"}
            if (not required <= set(members) or len(set(members)) != len(members)
                    or archive.testzip() is not None
                    or metadata.get_all("Name") != ["graphvon"]
                    or metadata.get_all("Version") != [self.version]
                    or metadata.get_all("Requires-Python") != [">=3.11"]
                    or metadata.get_all("Requires-Dist") not in (["PyYAML<7,>=6.0.3"], ["PyYAML>=6.0.3,<7"])
                    or archive.read("graphvon/LICENSE") != bundle.source("src/graphvon/LICENSE").data
                    or archive.read(prefix + "licenses/LICENSE") != bundle.source("LICENSE").data):
                raise Refusal("Incompatible wheel metadata, contents or notices.")
        return bundle


def _cache(checkout: Checkout, storage: Path) -> Path:
    """Resolve the cache before uv can create it. Scratch is confined to the new directory."""
    default = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "uv"
    cache = Path(os.environ.get("UV_CACHE_DIR") or default)
    if (not cache.is_absolute() or ".." in cache.parts
            or cache.is_relative_to(checkout.root) or cache.is_relative_to(checkout.git_dir)
            or cache.is_relative_to(storage) or storage.is_relative_to(cache)):
        raise Refusal("Use an absolute uv cache outside the checkout, Git and release storage.")
    missing_parents(cache / "CACHEDIR.TAG")
    return cache


def _uv_environment(home: Path, cache: Path, offline: Path | None) -> tuple[dict, list]:
    if os.environ.get("UV_CONFIG_FILE"):
        raise Refusal("Supply dependency sources through uv environment variables for isolated setup.")
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("UV_", "PYTHON")) and k not in ("VIRTUAL_ENV", "CONDA_PREFIX")}
    env.update(UV_CACHE_DIR=str(cache), TMPDIR=str(home), TEMP=str(home), TMP=str(home))
    for key in ("UV_OFFLINE", "UV_NO_CACHE", "UV_DEFAULT_INDEX", "UV_INDEX", "UV_INDEX_URL",
                "UV_EXTRA_INDEX_URL", "UV_INDEX_STRATEGY", "UV_FIND_LINKS"):
        if key in os.environ:
            env[key] = os.environ[key]

    # Some uv versions expose --no-index only on the command line. An
    # explicitly selected source must not acquire an implicit public fallback.
    flag = os.environ.get("UV_NO_INDEX", "0").strip().lower()
    if flag not in {"1", "true", "yes", "on", "0", "false", "no", "off"}:
        raise Refusal("Invalid UV_NO_INDEX setting.")
    no_index = flag in {"1", "true", "yes", "on"}
    if not no_index and not (env.get("UV_DEFAULT_INDEX") or env.get("UV_INDEX_URL")):
        indexes = (env.get("UV_INDEX") or env.get("UV_EXTRA_INDEX_URL") or "").split()
        if indexes:
            env["UV_DEFAULT_INDEX"] = indexes[-1]
        elif env.get("UV_FIND_LINKS"):
            no_index = True
    sources = ["--no-index"] if no_index else []
    # The release archive directory is a wheel source only in the absence
    # of a more specific choice. Explicit no-index disables any index.
    if (offline and not env.get("UV_FIND_LINKS")
            and (no_index or not (env.get("UV_DEFAULT_INDEX") or env.get("UV_INDEX_URL")))):
        sources.extend(["--find-links", offline])
    return env, sources


def _install(home: Path, bundle: Bundle, offline: Path | None, cache: Path,
             pending: Preparation, complete: Callable[[], None]) -> None:
    env, sources = _uv_environment(home, cache, offline)

    def uv(*args):
        common = ["--no-config", "--no-python-downloads"]
        if offline:
            common.append("--offline")
        if pending.live:
            pending.live.check()
        subprocess.run(["uv", *args, *common], cwd=home, env=env, check=True, timeout=180)
        if pending.live:
            pending.live.check()

    venv = home / "venv"
    if venv.exists() or venv.is_symlink():
        raise Refusal("Unconfirmed existing environment. Preserve it before preparing a new installation.")
    base = Path(sys.executable).resolve(strict=True)
    python = venv / "bin/python"
    uv("venv", "--no-project", "--python", base, venv)
    if python.resolve(strict=True) != base:
        raise Refusal("Unexpected base interpreter in the selected environment.")
    # uv opens this empty lock even when dependency resolution fails. Create
    # it exclusively in our fresh venv before observing cleanup identity.
    # An occupied name is not ours to replace or silently adopt.
    try:
        with (venv / ".lock").open("xb"):
            pass
    except FileExistsError as error:
        raise Refusal("Unexpected installer lock. Preserve the environment and reconcile its contents.") from error
    # This process created the previously absent environment. A dependency
    # resolution error can leave it exactly unchanged. This evidence permits
    # cleanup only; it never qualifies an installation for use or recovery.
    pending.cleanup_seal = _seal(home, partial=True)
    uv("pip", "install", "--python", python, "--only-binary", ":all:", "--link-mode", "copy",
       *sources, bundle.folder / bundle.wheel)
    uv("pip", "check", "--python", python)

    # Check the installed sources before asking this interpreter to load Graphvon.
    site, = (venv / "lib").glob("python*/site-packages")
    with ZipFile(bundle.folder / bundle.wheel) as wheel:
        for name in wheel.namelist():
            if name.startswith("graphvon/") or name.endswith(".dist-info/METADATA"):
                if _bytes(site / name) != wheel.read(name):
                    raise Refusal("Installed package differs from the verified wheel.")
    # Persist verified completion through the caller's existing preparation
    # authority before returning, including before any post-install interruption.
    complete()


def _directory(path: Path) -> tuple[int, int, str | None]:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise Refusal("Expected an ordinary directory without links.")
    return info.st_dev, info.st_ino, _directory_birth(path)


def _scope(checkout: Checkout) -> str:
    # A pathname can later refer to another repository. Directory change
    # times, on the other hand, change during ordinary Git operations.
    return content_digest([[str(p), _directory(p)] for p in (checkout.root, checkout.git_dir)])


def _current(checkout: Checkout, scope: str) -> None:
    if Checkout.discover(Path.cwd()) != checkout or _scope(checkout) != scope:
        raise Refusal("Checkout or Git directory changed. Inspect the original checkout before retrying.")


def _private(home: Path) -> None:
    info = home.lstat()
    if (missing_parents(home / "pin.json") or info.st_uid != os.geteuid()
            or info.st_mode & 0o077):
        raise Refusal("Check private installation ownership and permissions before use.")


def _hold(home: Path, handles: ExitStack, *, exclusive: bool) -> int:
    """Keep the directory locked across review, installed code and Git dispatch."""
    _private(home)
    fd = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    handles.callback(os.close, fd)
    try:
        fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
    except OSError as error:
        raise Refusal("Cannot lock the installation. Stop competing entry uses and check locking support.") from error
    if not os.path.samestat(os.fstat(fd), home.lstat()):
        raise Refusal("Installation directory changed. Preserve it and reconcile with its owner.")
    return fd


def _instance(home: Path, fd: int, *, links: int = 1) -> str:
    info = os.fstat(fd)
    folder = home.lstat()
    if (info.st_uid != os.geteuid() or info.st_nlink != links or not stat.S_ISREG(info.st_mode)
            or info.st_mode & 0o022):
        raise Refusal("Unconfirmed private record ownership. Check its owner, links and permissions.")
    return content_digest([str(home), _directory(home), folder.st_uid, folder.st_mode,
                           info.st_uid, info.st_mode, info.st_dev, info.st_ino,
                           _birth(fd, info)])


def _save_record(home: Path, directory: int, name: str, data: dict) -> dict:
    path, location = home / name, f"Private {name}"

    def check() -> None:
        _private(home)
        if not os.path.samestat(os.fstat(directory), home.lstat()):
            raise Refusal("Installation moved. Preserve the original directory for recovery.")
        if read(path) is not None:
            raise Refusal(f"Unconfirmed existing {name}. Preserve it and reconcile the original record.")

    check()
    inspect_destination(path, location)
    # Bind the instance to the actual staging inode. Publication adds its
    # final name only after the complete record has been written and checked.
    # Keep the existing anonymous/named publication routes and their refusals.
    with _stage(location, "preparation"):
        fd, staging = _temporary(path, directory, True)
    with os.fdopen(fd, "w+b", buffering=0) as stream:
        after, prepared = File(b"", 0o600), None
        try:
            with _stage(location, "preparation"):
                bound = {**data, "instance": _instance(home, fd, links=0 if staging is None else 1)}
                after = File(canonical_json({**bound, "sha256": content_digest(bound)}).encode(), 0o600)
                _write(stream, after)
                prepared = _file(stream)
                if prepared != after:
                    raise Refusal(f"Unconfirmed {name} preparation. Preserve its contents before retrying.")
            check()
            with _stage(location, "publication check"):
                if staging is not None:
                    _check_name(staging, fd, 1, location)
                if not same_file(prepared, _file(stream)):
                    raise Refusal(f"Changed {name} preparation. Preserve it for its owner.")
        except BaseException:
            if staging is not None:
                if prepared is None:
                    _cancel_preparation(staging, stream, after, location)
                elif prepared == after:
                    _discard(staging, stream, prepared, location)
            raise
        _publish(path, directory, stream, staging, None, prepared, location)
    if _record(home, name) != bound:
        raise Refusal(f"Unconfirmed {name}. Preserve the private directory and inspect its contents.")
    return bound


def _record(home: Path, name: str) -> dict:
    path = home / name
    data = parse_json(_bytes(path).decode())
    if not isinstance(data, dict) or data.pop("sha256", None) != content_digest(data):
        raise Refusal(f"Damaged {name}. Reconcile the previous installation.")
    if "instance" in data:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            if data["instance"] != _instance(home, stream.fileno()):
                raise Refusal(f"Changed {name} instance. Preserve the original and reconcile ownership.")
    return data


def _seal(home: Path, *, partial: bool = False) -> str:
    """Notice drift, including added import paths, startup files and interpreter changes."""
    inventory = {}

    def visit(path: Path):
        info = path.lstat()
        mode = info.st_mode
        if stat.S_ISLNK(mode):
            value = os.readlink(path)
        elif stat.S_ISDIR(mode):
            value = None
            for child in path.iterdir():
                visit(child)
        elif stat.S_ISREG(mode):
            value = digest(path.read_bytes())
        else:
            raise Refusal("Unexpected file type in the selected installation.")
        inventory[str(path.relative_to(home))] = [
            mode, info.st_dev, info.st_ino, info.st_ctime_ns, value,
        ]

    for name in ("venv", "bundle", "selection.json"):
        if partial and not (home / name).exists() and not (home / name).is_symlink():
            continue
        visit(home / name)
    if partial:
        return content_digest([str(home), _directory(home), inventory])
    base = (home / "venv/bin/python").resolve(strict=True)
    if not base.is_file():
        raise Refusal("Expected an ordinary base interpreter.")
    return content_digest([str(home), _directory(home), str(base), digest(base.read_bytes()), inventory])


def _prune(path: Path, original: os.stat_result) -> None:
    if (not missing_parents(path / "pin.json") and os.path.samestat(original, path.lstat())
            and not any(path.iterdir())):
        path.rmdir()


def _selection_proof(value: object) -> bool:
    return (isinstance(value, list) and len(value) == 2 and is_digest(value[0])
            and (value[1] is None or is_digest(value[1])))


_PREPARATION_EDITIONS = ("0.6.2a1", "0.6.2a2", "0.6.2a3", "0.6.2a4", "0.6.2a5", "0.6.2a6",
                         "0.6.2b1", "0.6.2rc1", "0.6.2")


def _live_preparation_release(origin: Release | None, release: Release, trusted: File | None) -> bool:
    """A newly prepared directory without birth time needs a separately trusted target."""
    if trusted is None:
        return False
    if release.version == "0.6.1":
        return release.preview is False
    # Only a forward migration verified against the actual published source
    # can extend the first stable route. A shared data format is insufficient.
    return (origin is not None and origin.version in _DIRECT
            and origin.version in ("0.6.1", *_PREPARATION_EDITIONS) and release.version in _PREPARATION_EDITIONS
            and _version_key(origin.version) < _version_key(release.version)
            and _ordered_channel(origin.version, origin.preview)
            and _ordered_channel(release.version, release.preview)
            and Release.select(parse_json(trusted.data.decode()), release.version, release.preview) == release)


def _preparation_storage(destination: Path, *, live_release: bool) -> None:
    """Inspect the nearest actual storage before creating a reference or staging anything."""
    missing = missing_parents(destination / "pin.json")
    folder = missing[0].parent if missing else destination
    if _directory_birth(folder) is not None:
        return
    if (not live_release
            or not shutil.rmtree.avoids_symlink_attacks
            or not {os.open, os.mkdir, os.rmdir, os.unlink} <= os.supports_dir_fd):
        raise Refusal("Preparation recovery requires directory creation identity on this filesystem. "
                      "Use descriptor-capable storage and a trusted --record for stable 0.6.1 "
                      "or a reviewed forward upgrade from 0.6.1 or a published 0.6.2 preview.")
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if not os.path.samestat(os.fstat(fd), folder.lstat()):
            raise Refusal("Preparation storage changed. Restore the original installation.")
        os.listdir(fd)
        os.listxattr(fd)
        try:
            os.getxattr(fd, PREPARATION)
        except OSError as error:
            if error.errno != errno.ENODATA:
                raise Refusal("Preparation storage needs descriptor-bound user attributes.") from error
        if not os.path.samestat(os.fstat(fd), folder.lstat()):
            raise Refusal("Preparation storage changed during inspection.")
    finally:
        os.close(fd)


@dataclass(frozen=True)
class _LivePreparation:
    """Directories held by this operation only. No claim survives a closed descriptor."""

    path: Path
    parent: int
    child: int
    outer: os.stat_result
    initial: os.stat_result
    marker: bytes
    borrowed: bool

    def check(self, *, empty: bool = False) -> None:
        for fd, path, original in ((self.parent, self.path.parent, self.outer),
                                   (self.child, self.path, self.initial)):
            current = os.fstat(fd)
            if (not os.path.samestat(current, original) or not os.path.samestat(current, path.lstat())
                    or current.st_uid != os.geteuid() or current.st_gid != original.st_gid
                    or current.st_mode != original.st_mode or not stat.S_ISDIR(current.st_mode)
                    or stat.S_IMODE(current.st_mode) != 0o700
                    or empty and current.st_ctime_ns != original.st_ctime_ns):
                raise Refusal("Unconfirmed preparation directory. Preserve both original directories.")
        if (os.getxattr(self.parent, PREPARATION) != self.marker or os.listxattr(self.child)
                or empty and os.listdir(self.child)):
            raise Refusal("Unconfirmed preparation directory. Preserve the marker and any existing contents.")

    def clear(self, pending: Preparation) -> None:
        """Use the verified in-process inventory only. Never remove a borrowed directory."""
        self.check()
        pending.check()
        names = set(os.listdir(self.child))
        if names:
            entries = _inventory(self.child)
            expected = pending.seal or pending.cleanup_seal
            if (not expected or names - SUPPLY or not shutil.rmtree.avoids_symlink_attacks
                    or _seal(self.path, partial=pending.seal is None) != expected):
                raise Refusal("Unconfirmed preparation contents retained. Review the original installation.")
            # Unlink only previously verified entries, relative to the held
            # directory. Never recursively remove the preparation root.
            for name in sorted(names):
                self.check()
                if _inventory(self.child) != entries:
                    raise Refusal("The preparation changed during cleanup. Keep its remaining contents.")
                if name == "selection.json":
                    if pending.selection is None or not same_file(pending.selection, read(self.path / name)):
                        raise Refusal("Prepared selection changed. Preserve the remaining files.")
                    os.unlink(name, dir_fd=self.child)
                else:
                    shutil.rmtree(name, dir_fd=self.child)
                entries = {key: row for key, row in entries.items() if key != name and not key.startswith(name + "/")}
        self.check()
        if os.listdir(self.child):
            raise Refusal("The preparation has additional files. Keep them for their owner.")
        os.fsync(self.child)
        if not self.borrowed:
            os.rmdir(self.path.name, dir_fd=self.parent)
            os.fsync(self.parent)


@dataclass
class Preparation:
    """Hold the new directory open across the operator's decision."""

    home: Path
    descriptor: int
    seal: str | None = None
    cleanup_seal: str | None = None
    selection: File | None = None
    live: _LivePreparation | None = None

    def check(self) -> None:
        if self.live:
            self.live.check()
        try:
            _private(self.home)
            if (not os.path.samestat(os.fstat(self.descriptor), self.home.lstat())
                    or {p.name for p in self.home.iterdir()} - SUPPLY
                    or (self.selection is not None
                        and not same_file(self.selection, read(self.home / "selection.json")))
                    or (self.seal is not None and _seal(self.home) != self.seal)):
                raise Refusal("Unexpected private files or directory identity.")
        except (OSError, Refusal, RuntimeError) as error:
            raise Refusal("Private preparation changed. Preserve all names and reconcile ownership.") from error

    def discard(self) -> None:
        if self.live:
            raise Refusal("Keep a descriptor-bound preparation with its original switch.")
        self.check()
        if self.seal is None:
            if any(self.home.iterdir()):
                if self.cleanup_seal is None or _seal(self.home, partial=True) != self.cleanup_seal:
                    raise Refusal("Unconfirmed preparation contents retained. Keep all nested files. Retry with the "
                                  "same trusted release; an unsealed environment needs owner inspection before reuse.")
                shutil.rmtree(self.home)
            else:
                self.home.rmdir()
        else:
            shutil.rmtree(self.home)


_ADOPTION = """
import json, sys, sysconfig
from importlib.metadata import version
from pathlib import Path
from graphvon import adopt, git_docs
from graphvon.contracts import Refusal
import yaml

bundle, profile, operation = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
options = json.loads(sys.argv[4])

def current():
    kwargs = {}
    for key in ('codex_settings', 'shared_python'):
        if options.get(key):
            kwargs[key] = Path(options[key])
    return adopt.Plan(Path.cwd(), bundle, adopt.Runtime.selected(), profile, **kwargs)

def report(value):
    print(json.dumps(value), flush=True)

try:
    origins = [sys.executable, sys.prefix, sysconfig.get_path('purelib'),
               version('graphvon'), adopt.__file__, git_docs.__file__,
               version('PyYAML'), yaml.__version__, yaml.__file__]
    plan = current()
    report([origins, plan.verify() if operation in ('verify', 'remove') else plan.preview()])
    if operation == 'remove':
        from graphvon import obtain
        if (not options.get('coordinated') or Path(obtain.__file__).resolve() != plan.runtime.package / 'obtain.py'):
            raise Refusal('Use the verified local removal reader and original approval.')
        result = obtain._remove_local_and_record(plan, profile.parent, options['withdrawal_fd'], input())
        report(result)
    if operation == 'apply':
        approved = input()
        if approved != plan.plan_id:
            raise Refusal('Approval does not match the preview.')
        revalidate = getattr(plan, 'revalidate', None)
        try:
            if revalidate is None:
                plan = current()
                current_id = plan.plan_id
            else:
                current_id = revalidate()
        except Refusal as error:
            raise Refusal('The plan changed. Review a fresh preview. ' + str(error)) from error
        report(current_id)
        if approved != current_id or input() != 'apply':
            raise Refusal('Review a fresh plan before applying.')
        kwargs = {key: True for key in ('coordinated', 'shared_owner') if options.get(key)}
        result = plan.change('apply', approved, **kwargs)
        report([result, current().verify() if result.get('status') == 'done' else None])
except Refusal as error:
    report({'refusal': str(error)})
    raise SystemExit(str(error))
"""


def _response(process: subprocess.Popen):
    # Each report ends before the child waits for input or exits. Bound the
    # whole transfer, including previews larger than the pipe buffer.
    deadline = monotonic() + 120
    line = bytearray()
    while not line.endswith(b"\n"):
        remaining = deadline - monotonic()
        if remaining <= 0 or not select.select([process.stdout], [], [], remaining)[0]:
            raise Refusal("Timed out waiting for the selected installation.")
        chunk = os.read(process.stdout.fileno(), 65536)
        if not chunk:
            raise Refusal("Adoption unavailable. Inspect the checkout and recovery record before retrying.")
        line.extend(chunk)
    response = parse_json(line.decode())
    if isinstance(response, dict) and set(response) == {"refusal"} and isinstance(response["refusal"], str):
        raise Refusal(response["refusal"])
    return response


def _bundle_archive_digest(bundle: Bundle) -> str:
    """Reconstruct the release archive from checked members without running the installation."""
    output = BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as stream:
        for name in sorted([*bundle.files, "manifest.json"]):
            member = tarfile.TarInfo(name)
            if name == "manifest.json":
                data = _bytes(bundle.folder / name)
                if digest(data) != bundle.sha:
                    raise Refusal("The manifest changed while checking the selected release.")
                member.mode = 0o644
            else:
                file = bundle.source(name)
                data, member.mode = file.data, file.mode
            member.size = len(data)
            stream.addfile(member, BytesIO(data))
    return digest(output.getvalue())


def _published_supply(release: Release, bundle: Bundle) -> bool:
    """Bind the original channel and archive to the reviewed manifest."""
    if release.version not in _DIRECT or release.version != bundle.version:
        return False
    published = _DIRECT[release.version]
    if bundle.sha != published.manifest or release.preview is not published.preview:
        return False
    archive = published.archive if published.archive is not None else _bundle_archive_digest(bundle)
    return archive == release.archive_sha256


@dataclass(frozen=True)
class Installation:
    home: Path
    release: Release
    seal: str
    descriptor: int
    manual: dict | None = None

    @property
    def python(self) -> Path:
        return Path(self.manual["python"]) if self.manual else self.home / "venv/bin/python"

    @property
    def bundle(self) -> Path:
        return Path(self.manual["bundle"]) if self.manual else self.home / "bundle"

    @property
    def names(self) -> set[str]:
        return {"pin.json", "selection.json"} if self.manual else SUPPLY | {"pin.json"}

    def direct(self) -> TransitionInstallation:
        package, = (self.python.parent.parent / "lib").glob("python*/site-packages/graphvon")
        return TransitionInstallation(self.bundle, Runtime(self.release.version, package, str(self.python)))

    def observation(self, profile: Path | None = None) -> str:
        if self.manual is None:
            return _seal(self.home)
        if (set(self.manual) != {"python", "bundle"}
                or any(not isinstance(value, str) or not Path(value).is_absolute()
                       or ".." in Path(value).parts for value in self.manual.values())):
            raise Refusal("Invalid manual installation reference. Preserve the original inputs.")
        manifest = (None if self.release.version == "0.3.0" else
                    _required_file(self.bundle / "manifest.json"))
        bundle = Bundle(self.bundle)
        if (not _published_supply(self.release, bundle)
                or bundle.revision != self.release.revision
                or digest(bundle.source(bundle.wheel).data) != self.release.wheel_sha256):
            raise Refusal("Manual takeover requires the matching published bundle and record for "
                          + ", ".join(_DIRECT) + ".")
        observed = self.direct().observe(True, materials=True)
        if manifest is not None and not same_file(manifest, read(self.bundle / "manifest.json")):
            raise Refusal("The original manifest changed. Review the direct installation again.")
        inputs = [self.manual, observed, stamp(_required_file(profile or self.home / "selection.json"))]
        # Keep the published 0.3.0 seal format for existing references.
        if manifest is not None:
            inputs.append(stamp(manifest))
        return content_digest(inputs)

    def check(self) -> None:
        if not is_digest(self.seal) or self.observation() != self.seal:
            if not self.manual and self.release.version == "0.6.2a4":
                raise Refusal("The retained installation changed. Preserve the environment, bundle, selection, "
                              "pins, switch receipts, adoption journal and hook policy. An earlier pre-push "
                              "may have added bytecode. Inspect the project with a separate verified client. "
                              "Deleting caches or replacing the pin cannot verify the original installation.")
            raise Refusal("The retained installation changed. Preserve it and reconcile before use.")

    def inspect(self, execution: ExitStack, operation: str, *, codex_settings: Path | None = None,
                shared_python: Path | None = None, coordinated: bool = False,
                shared_owner: bool = False, checkout: Checkout | None = None,
                original_selection: Path | None = None) -> tuple[subprocess.Popen, dict]:
        # Use the target's adoption API even when its wheel predates this entry.
        if shared_python is None:
            profile = read((checkout or Checkout.discover(Path.cwd())).profile)
            if profile:
                shared = parse_json(profile.data.decode()).get("shared_executor")
                if shared:
                    shared_python = Path(shared["python"])
        options = {"codex_settings": str(codex_settings) if codex_settings else None,
                   "shared_python": str(shared_python) if shared_python else None,
                   "coordinated": coordinated, "shared_owner": shared_owner}
        if operation == "remove":
            if (not coordinated or shared_owner or shared_python or codex_settings or self.manual
                    or self.descriptor < 0 or self.release.version != "0.6.1" or self.release.preview):
                raise Refusal("Use the approved first local removal with its original provider.")
            options["withdrawal_fd"] = self.descriptor
        # A manual reference has no storage descriptor or private selection
        # until its original Plan has been verified with the actual reader.
        if original_selection is not None and (operation != "verify" or not self.manual
                                                or self.descriptor >= 0 or coordinated or shared_owner):
            raise Refusal("Require a verified original installation for this read-only manual preview.")
        command = [self.python, "-I", "-B", "-c", _ADOPTION,
                   self.bundle, original_selection or self.home / "selection.json", operation, canonical_json(options)]
        process = execution.enter_context(subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            pass_fds=() if original_selection is not None else (self.descriptor,),
        ))
        execution.callback(process.kill)
        origins, plan = _response(process)
        if operation not in ("apply", "remove") and process.wait(timeout=120):
            raise Refusal("The selected installation could not complete the inspection.")
        python, prefix, site, version, adopt, git, dependency, loaded, yaml = origins
        environment = self.python.parent.parent
        expected, = (environment / "lib").glob("python*/site-packages")
        if (Path(python) != self.python or Path(prefix) != environment or Path(site) != expected
                or version != self.release.version or Path(adopt) != expected / "graphvon/adopt.py"
                or Path(git) != expected / "graphvon/git_docs.py" or dependency != loaded
                or Path(yaml) != expected / "yaml/__init__.py"):
            raise Refusal("Unexpected interpreter, version or import origin.")
        print(canonical_json({"entry": _entry_identity(), "project": str(Path.cwd()),
                              "python": python, "module": git, "PyYAML": loaded,
                              "release": asdict(self.release)}), flush=True)
        return process, plan

    def adopt(self, process: subprocess.Popen, plan_id: str, cleanup: ExitStack | None) -> tuple[dict, dict | None]:
        process.stdin.write((plan_id + "\n").encode())
        process.stdin.flush()
        if _response(process) != plan_id:
            raise Refusal("The plan changed. Review a fresh preview.")

        # An interrupted apply can already have live consumers. Keep their exact paths.
        if cleanup is not None:
            cleanup.pop_all()
            _save_record(self.home, self.descriptor, "pin.json",
                         {"release": asdict(self.release), "seal": self.seal})
        output, _ = process.communicate(b"apply\n", timeout=240)
        if process.returncode:
            raise Refusal("Unknown adoption outcome. Preserve the installation and inspect the checkout.")
        result, verification = parse_json(output.decode())
        return result, verification


def _pre_commit(descriptor: int | None = None) -> int:
    check = subprocess.run(["git", "--no-optional-locks", "hook", "run", "pre-commit"],
                           stderr=subprocess.PIPE, timeout=60,
                           pass_fds=() if descriptor is None else (descriptor,))
    diagnostic = check.stderr.decode(errors="replace")
    sys.stderr.write(diagnostic)
    decisions = [line for line in diagnostic.splitlines() if line.startswith("graphvon pre-commit: ")]
    if check.returncode:
        if "graphvon pre-commit: blocked" in decisions:
            print("Check the index. If only staged inputs need attention, stage approved paths "
                  "and retry with git hook run pre-commit.", file=sys.stderr)
        else:
            print("Check failed. Inspect the Git pair and staged files before retrying.", file=sys.stderr)
        return check.returncode
    if decisions not in (["graphvon pre-commit: passed"], ["graphvon pre-commit: warning"]):
        raise Refusal("No confirmed pre-commit decision. Inspect the selected Git pair before retrying.")
    return 0


def _lookup(args, retained_version: str = "") -> tuple[dict, dict | None]:
    if args.offline:
        raise Refusal("Offline release lookup needs a separately trusted --record.")
    if args.version:
        return parse_json(_github("/tags/v" + args.version).decode()), None
    return _stable(retained_version)


def _prepare(args, pending: Preparation, record: dict | None, selection: bytes,
             cache: Path, *, resume: bool = False,
             checkpoint: Callable[[str], None] | None = None, proof: list | None = None,
             record_selection: Callable[[File, bool], None] | None = None) -> Installation:
    if record is None:
        record, _ = _lookup(args)
    release = Release.select(record, args.version, args.preview)
    if getattr(args, "profile", None):
        requested = _git_selection(args.profile)
        if _bytes(args.profile) != selection:
            raise Refusal("The selected profile changed before preparation.")
        _check_selection_reader(requested, release.version)
        if getattr(args, "shared_python", None) and requested.handlers != dict.fromkeys(EVENTS):
            raise Refusal("An existing common executor must retain its supplied Git pair.")
    data = release.obtain(record.get("assets", []), args.offline)
    pending.check()
    home = pending.home
    if resume and "venv" in os.listdir(pending.descriptor):
        raise Refusal("Unsealed environment retained. Do not run or delete it. After checking its consumers, "
                      "have its owner move venv outside the preparation, then repeat the same --switch "
                      "with the trusted archive to create a fresh environment.")
    path = home / "selection.json"
    profile = read(path)
    if profile is not None:
        if (not resume or record_selection is None or not _selection_proof(proof) or not _confirmed(proof, profile)
                or profile != File(selection, 0o600) or path.lstat().st_uid != os.geteuid()):
            raise Refusal("Prepared selection instance changed or unconfirmed. Keep the preparation. "
                          "Have its owner reconcile selection.json before retrying the same --switch.")
        pending.selection = profile
        if proof[1] is None:
            record_selection(profile, True)
    elif proof and proof[1] is not None:
        raise Refusal("Prepared selection missing. Preserve the evidence and restore the original selection.json.")

    def prepared() -> None:
        pending.check()
        if ((home / "venv").exists() or (home / "venv").is_symlink()
                or not same_file(profile, read(home / "selection.json"))):
            raise Refusal("Preparation changed before validation. Preserve its contents before retrying.")
        pending.cleanup_seal = _seal(home, partial=True)

    def before_write() -> None:
        if pending.live:
            # Leave the directory untouched until the archive passes validation.
            # Any new occupant during retrieval or validation invalidates the attempt.
            pending.live.check(empty=True)
            os.mkdir("bundle", mode=0o700, dir_fd=pending.descriptor)
            pending.live.check()

    bundle = release.unpack(data, home / "bundle", resume, before_write=before_write, prepared=prepared)
    if profile is None:
        pending.selection = _change(path, None, File(selection, 0o600), location="Prepared selection",
                                    record=record_selection)
    release.unpack(data, home / "bundle", True)
    pending.check()
    pending.cleanup_seal = _seal(home, partial=True)

    def complete() -> None:
        release.unpack(data, home / "bundle", True)
        pending.check()
        seal = _seal(home)
        if checkpoint is not None:
            checkpoint(seal)
        pending.seal = seal

    _install(home, bundle, args.offline, cache, pending, complete)
    if pending.seal is None:
        raise Refusal("Installation completion is unconfirmed. Preserve the preparation before retrying.")
    pending.check()
    return Installation(home, release, pending.seal, pending.descriptor)


def _pinned(home: Path, descriptor: int) -> Installation:
    pin = _record(home, "pin.json")
    if set(pin) - {"release", "seal", "instance", "manual"}:
        raise Refusal("Unknown pin fields. Preserve the installation and review the original entry.")
    return Installation(home, Release(**pin["release"]), pin["seal"], descriptor, pin.get("manual"))


def _retained(args, home: Path, record: dict | None, selection: bytes, descriptor: int) -> Installation:
    installed = _pinned(home, descriptor)
    release = installed.release
    if (release.preview is not args.preview or (args.version and release.version != args.version)
            or (record is not None and Release.select(record, args.version, args.preview) != release)
            or _bytes(home / "selection.json") != selection):
        raise Refusal("Different release, channel or profile. Keep the recorded choice and review migration.")
    return installed


def _git_selection(profile: Path) -> Selection:
    """Read the original selection. An omitted handler map and an empty map differ."""
    before = _required_file(profile)
    choice = Selection.load(profile, None)
    if not same_file(before, read(profile)):
        raise Refusal("The selection changed while reading it. Repeat with the original inputs.")
    return choice


def _check_selection_reader(selected: Selection, version: str) -> None:
    # The early technical profile cannot express a subset, a client without
    # Git events, or additional roles. Never let a legacy default add a hook.
    if _version_key(version) < _version_key("0.5.0") and (
            selected.project_roles or selected.needs_profile and selected.handlers.keys() != set(EVENTS)):
        raise Refusal("Keep these project roles and selected events on a compatible reader.")


def _method_only(selected: Selection) -> bool:
    return (not selected.needs_profile and not selected.skills and not selected.templates
            and not selected.project_roles and not selected.pre_action)


def _method_settings(checkout: Checkout, settings: Path | None) -> str | None:
    if settings is None:
        return None
    inventory = _required_file(settings)
    inputs, paths = _settings_paths(inventory, checkout.root)
    if (inputs["reviewed"] or any(read(path) is not None for path in paths.values())
            or not same_file(inventory, read(settings))):
        raise Refusal("Resolve the active or changed client inventory before transferring the project method.")
    return content_digest([str(settings), stamp(inventory)])


def _method_controls(checkout: Checkout, settings: Path | None) -> None:
    """Check controls even on a same-release readback with no transfer."""
    from graphvon.transition import _material_consumers

    _check_monitor(checkout.root)
    _material_consumers(checkout, checkout.common)
    _method_settings(checkout, settings)


def _recorded_method(checkout: Checkout, selected: Selection, journal: Journal) -> bool:
    """Recognize the single project-owned method, with all declared inputs intact."""
    from graphvon.adopt import BASE

    if (not _method_only(selected) or journal.entries.keys() != {"method"} or journal.directories
            or read(checkout.profile) is not None or any(doc["path"] == NOTICE for doc in selected.documents)):
        return False
    method = journal.entries["method"]
    expected = {name: content_digest(path) for name, path in selected.method_inputs().items()}
    return (method.owner == "project" and method.phase == "installed" and method.source == BASE
            and method.target == selected.method and method.dependencies == expected
            and method.prior == method.installed == method.observed
            and not method.prior_stamp and not method.prepared and not method.published
            and method.outcome(read(checkout.root / selected.method)) == "installed")


def _targets(selected: Selection, *, common: bool = False, without_notice: bool = False) -> dict[str, str]:
    """Resolve the selected destinations. Exclusion needs a separately proved local projection."""
    if without_notice and (common or not (_method_only(selected) or (
            selected.handlers and all(selected.handlers.values())))):
        raise Refusal("Require the original project selection before excluding a notice.")
    targets = {
        **({} if without_notice else {"license": NOTICE}), "method": selected.method,
        **{"template:" + k: v for k, v in selected.templates.items()},
        **{"skill:" + k: v for k, v in selected.skills.items()},
    }
    if selected.needs_profile:
        targets["profile"] = "graphvon/adoption/profile.json"
    if selected.codex:
        targets["codex"] = CODEX
    if common:
        if selected.handlers != dict.fromkeys(EVENTS):
            raise Refusal("Require a confirmed common pair. Keep every participant's selection.")
    else:
        targets.update({event: "hooks/" + event for event in selected.handlers})
    return targets


def _local_notice(checkout: Checkout, selected: Selection, journal: Journal,
                  requirements: Path | None) -> str | None:
    """A missing local key is inconclusive. Bind a proved exclusion to the untouched slot."""
    if "license" in journal.entries:
        return None
    from graphvon.transition import project_profile_without_notice

    eligible = (project_profile_without_notice(selected, journal.entries) if selected.needs_profile
                else _recorded_method(checkout, selected, journal))

    if (journal.legacy or checkout.configured or checkout.shared or checkout.roots != (checkout.root,)
            or read(checkout.common / SharedPair.state) is not None
            or NOTICE in selected.method_inputs().values()
            or not eligible):
        raise Refusal("Missing or uncertain notice record. Preserve the files and restore the original "
                      "selection, owners and required notice before upgrading.")
    journal.check_current()
    return _notice_inputs(checkout, selected, requirements)


def _notice_inputs(checkout: Checkout, selected: Selection, requirements: Path | None) -> str:
    """Share the read-only inventory guard without reopening an in-flight journal."""
    from graphvon.inspection import upgrade_requirements

    if not requirements:
        raise Refusal("Verify this local notice exclusion with the original installation and a reviewed "
                      "--full-upgrade --requirements inventory. Keep the project and both supplies.")
    reviewed = _required_file(requirements)
    inventory = upgrade_requirements(requirements)
    specified = set(inventory["roles"])
    declared = specified | inventory["alternatives"].keys() | inventory.get("owners", {}).keys()
    declared.update(case["item"] for case in inventory["cases"])
    if (not inventory["specified"] or not {"method", *selected.handlers} <= specified
            or "license" in declared or not same_file(reviewed, read(requirements))
            or _method_only(selected) and any(name not in ("method", "cli") and not name.startswith("cli:")
                                              for name in declared)):
        raise Refusal("Reconcile the independent method, Git roles and notice requirements with their owners.")

    path = checkout.root / NOTICE
    inspect_destination(path, "Unselected project notice location")
    observed = read(path)
    owner = None
    if observed is not None:
        info = path.lstat()
        if (info.st_dev, info.st_ino) != observed.node:
            raise Refusal("The unselected notice location changed. Preserve the file for its owner.")
        owner = [info.st_uid, info.st_gid]
    if not same_file(observed, read(path)):
        raise Refusal("The unselected notice location changed. Reconcile the project inventory.")
    return content_digest([str(requirements), stamp(reviewed), inventory,
                           str(path), identity(observed), stamp(observed), owner])


def _notice_plan(checkout: Checkout, installed: Installation, selection: Path, selected: Selection,
                 journal: Journal, settings: Path | None) -> None:
    """Confirm the exclusion with this installation's Plan, including before creating a manual pin."""
    source = _required_file(selection)
    journal.observe_private_hooks()
    if installed.descriptor >= 0 and selection != installed.home / "selection.json":
        raise Refusal("Restore the selected installation's exact profile before checking its notice.")
    with ExitStack() as handles:
        _, report = installed.inspect(handles, "verify", checkout=checkout, codex_settings=settings,
                                      original_selection=selection if installed.descriptor < 0 else None)
    journal.check_current()
    targets = _targets(selected, without_notice=True)
    items = report.get("items")
    if (report.get("status") != "prepared" or report.get("same_release") is not True
            or report.get("matching_installation") is not True or report.get("legacy_record") is not False
            or report["unmapped"] or report["setup"] or report["gaps"] or report.get("shared_pair")
            or report["configured_hooks"] or report["shared_hooks"]
            or report["version"] != installed.release.version or report["revision"] != installed.release.revision
            or report["release_sha256"] != Bundle(installed.bundle).sha
            or report["installed_version"] != installed.release.version or not is_digest(report["plan_id"])
            or report["checkout_id"] != content_digest([str(checkout.root), str(checkout.git_dir)])
            or report["recovery_sha256"] != journal.binding or not same_file(source, read(selection))
            or not isinstance(items, dict) or items.keys() != targets.keys() or items.keys() != journal.entries.keys()):
        raise Refusal("The original Plan did not establish the local notice exclusion. Keep the installation.")
    for key, item in items.items():
        entry = journal.entries[key]
        if (item["target"] != targets[key] or item["source"] != entry.source or item["owner"] != entry.owner
                or item["action"] != "unchanged" or item["reason"] or "license" in item["requires"]
                or not set(item["requires"]) <= entry.dependencies.keys()
                or item["choice_sha256"] != entry.choice or item["supplied"] != entry.supplied
                or item["local"] != entry.installed or item["proposed"] != entry.installed
                or item["instance_sha256"] != stamp(read(checkout.destination(key, targets[key])))):
            raise Refusal(f"Restore the original local binding for {key} before excluding the notice.")


def _preserved_slots(checkout: Checkout, selected: Selection) -> dict[str, str]:
    """Record existing independent slots without acquiring ownership or invoking them."""
    kept = {}
    if checkout.shared:
        return kept
    for name, path in checkout.slots.items():
        if name in selected.handlers and selected.handlers[name] is None:
            continue
        file = read(path)
        if file is not None:
            kept[name] = content_digest([str(path), identity(file), stamp(file)])
    return kept


def _check_preserved(checkout: Checkout, kept: dict[str, str]) -> None:
    for event, proof in kept.items():
        path = checkout.slots[event]
        file = _required_file(path)
        if content_digest([str(path), identity(file), stamp(file)]) != proof:
            raise Refusal("An independent Git slot changed. Preserve the surrounding selection.")


def _selection(profile: Path | None, starter: bool = False) -> bytes:
    if profile is None:
        # Omitted maps deliberately retain the adoption parser's full defaults.
        return canonical_json({"version": 1, "codex": False} if starter else GIT_ONLY).encode()
    before = _required_file(profile)
    _git_selection(profile)
    if not same_file(before, read(profile)):
        raise Refusal("Project selection changed. Review the original file before continuing.")
    return before.data


def _selected(args) -> bool:
    return bool(args.profile or getattr(args, "git", False) or getattr(args, "starter", False))


def _requested_selection(args) -> bytes:
    return _selection(args.profile, getattr(args, "starter", False))


def _marker(fd: int) -> bytes | None:
    try:
        return os.getxattr(fd, RETIREMENT)
    except OSError as error:
        if error.errno == errno.ENODATA:
            return None
        raise Refusal("Cannot read directory attributes. Keep the installation and check storage "
                      "support with its owner before withdrawal.") from error


def _mark(fd: int, value: bytes) -> None:
    # Create only on a verified, locked installation. The attribute disappears
    # with the directory, including when rmdir is the last operation to retry.
    os.setxattr(fd, RETIREMENT, value, os.XATTR_CREATE)
    os.fsync(fd)
    if _marker(fd) != value:
        raise Refusal("Unconfirmed directory marker. Preserve the remaining inventory.")


def _inventory(fd: int, *, receipt: dict | None = None, release: dict | None = None,
               withdrawing: bool = False, withdrawal: tuple[Path, File] | None = None) -> dict:
    """Inspect actual children only. Never traverse a link or delete from a stored pathname."""
    if release is not None and receipt is None:
        raise Refusal("Missing retirement evidence. Preserve the private supply.")
    if withdrawing and _marker(fd) is not None:
        raise Refusal("Unexpected retirement attribute. Preserve the installation for its owner.")
    entries = {}
    device = os.fstat(fd).st_dev

    def visit(parent: int, prefix: str) -> None:
        for name in sorted(os.listdir(parent), key=lambda n: n == "pin.json"):
            if not prefix and name == "retirement.json":
                continue
            if not prefix and name == _WITHDRAWAL and withdrawal is not None:
                home, answer = withdrawal
                if (not withdrawing or receipt is not None or release is not None
                        or not os.path.samestat(os.fstat(fd), home.lstat())
                        or not same_file(answer, read(home / name))):
                    raise Refusal("Unconfirmed removal response. Preserve all private entries.")
                continue
            key = prefix + name
            info = os.stat(name, dir_fd=parent, follow_symlinks=False)
            directory = stat.S_ISDIR(info.st_mode)
            if (info.st_uid != os.geteuid() or info.st_dev != device
                    or (not prefix and name not in SUPPLY | {"pin.json"})
                    or (not directory and (info.st_nlink != 1 or not (
                        stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode))))):
                raise Refusal(f"Unattributed private object {key}. Preserve it and check ownership and links.")
            node = [info.st_mode, info.st_dev, info.st_ino]
            if directory:
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                try:
                    if not os.path.samestat(info, os.fstat(child)):
                        raise Refusal("Private directory changed. Preserve all names.")
                    birth = _birth(child, info)
                    observed = birth or info.st_ctime_ns
                    pending_marker = None
                    if not birth and withdrawing and _marker(child) is not None:
                        raise Refusal(f"Unexpected retirement attribute on {key}. Preserve it for its owner.")
                    if not birth and receipt is not None:
                        # Before the first unlink, bind this exact open directory
                        # to its receipt. Removing children changes its ctime.
                        original = receipt.get("entries", {}).get(key)
                        token = content_digest([receipt["instance"], key, original]).encode()
                        marker = _marker(child)
                        if marker is None:
                            pending_marker = token
                        elif original and marker == token:
                            observed = original[3]
                        else:
                            raise Refusal(f"Unconfirmed retirement marker on {key}. Preserve it.")
                    entries[key] = [*node, observed, 0]
                    if release is not None and entries[key] != release.get(key):
                        raise Refusal(f"Unconfirmed directory {key}. Reconcile before continuing.")
                    if release is not None and pending_marker is not None:
                        _mark(child, pending_marker)
                    visit(child, key + "/")
                finally:
                    os.close(child)
            else:
                entries[key] = [*node, info.st_ctime_ns, info.st_size]
            if release is not None:
                now = os.stat(name, dir_fd=parent, follow_symlinks=False)
                if (entries[key] != release.get(key) or not os.path.samestat(info, now)
                        or (not directory and now.st_ctime_ns != info.st_ctime_ns)):
                    raise Refusal(f"Changed private object {key}. Stop and reconcile its owner.")
                if directory:
                    os.rmdir(name, dir_fd=parent)
                else:
                    os.unlink(name, dir_fd=parent)

    visit(fd, "")
    return entries


def _resources(home: Path, entries: dict) -> dict:
    reasons = {"venv": "selected interpreter and Git checks", "bundle": "verification and recovery",
               "selection.json": "approved project choices", "pin.json": "release and ownership evidence"}
    return {"directory": str(home), "owner_uid": os.geteuid(),
            "resources": {name: {"reason": reason, "bytes": sum(
                row[-1] for path, row in entries.items() if path == name or path.startswith(name + "/")
            )} for name, reason in reasons.items()},
            "condition": "Keep until full withdrawal is confirmed and all other consumers have stopped."}


def _installation_scope(home: Path) -> str:
    # Additional installations are siblings of choice.json in <scope>.versions.
    return home.name if is_digest(home.name) else home.parent.name.removesuffix(".versions")


def _consumer_reference(data: bytes, home: Path, preparing_from: Path | None, *, literal: bool = False) -> bool:
    """Only a proven active sibling can disambiguate a new target from its longer name."""
    name = os.fsencode(home)
    if name not in data:
        return False
    if (preparing_from is None or preparing_from == home or preparing_from.parent != home.parent
            or b"/.." in data or b"/./" in data):
        return True
    # Inspect every occurrence. Never discard a whole line, argument list
    # or registration just because one of its paths is the current supply.
    sibling = re.escape(os.fsencode(preparing_from))
    if literal:
        # A single argv item, cwd or exe. Unknown spellings stay in use.
        return data.count(name) != 1 or not re.fullmatch(sibling + rb"(?:/[A-Za-z0-9_@+.,-]+)*", data)
    # Recognize complete, unambiguous absolute paths in JSON and launchers.
    token = re.compile(rb"""(?<![^\t\r\n "'=])""" + sibling
                       + rb"""(?:/[A-Za-z0-9_@+.,-]+)*(?=[\t\r\n "']|\Z)""")
    return any(not token.match(data, hit.start()) for hit in re.finditer(re.escape(name), data))


def _unused(checkout: Checkout | None, home: Path, codex_settings: Path | None = None, *,
            preparing_from: Path | None = None) -> None:
    """Disprove retirement on observed consumers; approval still covers quiescence."""
    paths = {Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "hooks.json"}
    if checkout is None:
        from graphvon.installation import _configuration

        configuration = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "graphvon/config.toml"
        roots = tuple(map(Path, _configuration())) if read(configuration) else ()
        storage = Path.home() / ".local/share/graphvon/releases"
        for pattern in ("*/pin.json", "*.versions/*/pin.json"):
            for pin in storage.glob(pattern):
                retained = _pinned(pin.parent, -1)
                if retained.python.is_relative_to(home) or retained.bundle.is_relative_to(home):
                    raise Refusal("A retained project or offline return point uses the global environment. "
                                  "Transfer that consumer before replacing the global tool.")
    else:
        # Keep earlier members and include registrations made during approval.
        # Cleanup can observe a replacement checkout without adopting into it.
        roots = tuple(dict.fromkeys((*checkout.roots, *Checkout.registrations(checkout.root))))
    if codex_settings is not None:
        _, reviewed = _settings_paths(_required_file(codex_settings), checkout.root)
        paths.update(reviewed.values())
    for root in roots:
        tree = Checkout.discover(root, registrations=roots if checkout else None)
        paths.update((tree.profile, tree.profile.with_name("state.json"), root / CODEX,
                      tree.common / SharedPair.state, *tree.slots.values()))
        hooks = tree.common / "hooks"
        if hooks.is_dir():
            paths.update(path for path in hooks.iterdir() if os.access(path, os.X_OK))
    for path in paths:
        file = read(path)
        if file and _consumer_reference(file.data, home, preparing_from):
            raise Refusal(f"Another registration at {path} refers to the installation. Transfer it first.")
    proc = Path("/proc")
    if not proc.is_dir():
        raise Refusal("Cannot observe running consumers. Keep the supply until process use can be checked.")
    for process in proc.iterdir():
        if not process.name.isdecimal() or process.name == str(os.getpid()):
            continue
        try:
            if process.stat().st_uid != os.geteuid():
                continue
            command = (process / "cmdline").read_bytes()
            locations = [os.fsencode(os.readlink(process / key)) for key in ("cwd", "exe")]
            if any(_consumer_reference(value, home, preparing_from, literal=True)
                   for value in (*command.split(b"\0"), *locations)):
                raise Refusal("A running consumer still uses this installation. Keep it and retry after it exits.")
        except (FileNotFoundError, ProcessLookupError):
            continue
        except PermissionError as error:
            raise Refusal("Running consumer visibility is incomplete. Preserve the supply before retrying.") from error


def _controls(checkout: Checkout, home: Path, *, detached: bool,
              kept: dict[str, str] | None = None, codex_settings: Path | None = None) -> None:
    scope = _installation_scope(home)
    _current(checkout, scope)
    if checkout.configured:
        raise Refusal("Shared or configured hooks. Preserve the installation and consult the hook owner.")
    # Direct Git and client invocations do not participate in the entry lock.
    # Known local references can disprove, but cannot establish, quiescence.
    hooks = checkout.git_dir / "hooks"
    # Match the transition's effective client settings source, including an
    # explicit CODEX_HOME. Recheck it on cleanup as well as before switching.
    settings = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "hooks.json"
    paths = [checkout.root / CODEX, settings]
    if not missing_parents(hooks / "pre-commit"):
        paths.extend(p for p in hooks.iterdir() if p.name not in EVENTS and os.access(p, os.X_OK))
    for path in paths:
        file = read(path)
        if file and scope.encode() in file.data:
            if not detached and path == checkout.root / CODEX:
                entry = Journal(checkout.root, checkout.git_dir).entries.get("codex")
                if entry and entry.owner == "graphvon" and entry.outcome(file) == "installed":
                    continue
            raise Refusal(f"Another registration at {path} refers to the installation. Transfer it first.")
    if detached:
        kept = kept or {}
        if (not isinstance(kept, dict) or kept.keys() - set(EVENTS)
                or not all(is_digest(value) for value in kept.values()) or kept and checkout.shared):
            raise Refusal("Unconfirmed independent Git slots. Keep the installation for review.")
        _check_preserved(checkout, kept)
        journal = checkout.profile.with_name("state.json")
        removable = () if checkout.shared else tuple(
            path for event, path in checkout.slots.items() if event not in kept)
        for path in (journal, checkout.profile, *removable):
            inspect_destination(path, str(path), journal=path == journal)
            if read(path):
                raise Refusal(f"Remaining binding at {path}. Finish recovery with the recorded release.")
        _unused(checkout, home, codex_settings)


def _pair(checkout: Checkout, installed: Installation, bundle: Bundle,
          selected: Selection | None = None) -> None:
    """Verify exactly the selected Git routes, including an explicitly empty set."""
    if selected is None:
        selected = _git_selection(installed.home / "selection.json")
    _check_selection_reader(selected, installed.release.version)
    _current(checkout, _installation_scope(installed.home))
    if checkout.configured:
        raise Refusal("Check the effective hook slots with their owner.")
    if not selected.needs_profile:
        if read(checkout.profile) is not None:
            raise Refusal("The material selection has an unexpected profile. Review its owner.")
        return
    profile = parse_json(_bytes(checkout.profile).decode())
    if (profile.get("root") != str(checkout.root)
            or not isinstance(profile.get("handlers"), dict)
            or profile["handlers"].keys() != selected.handlers.keys()
            or type(profile.get("version")) is not int or profile["version"] not in (1, 2)):
        raise Refusal("The active profile differs from the selected events. Preserve the original.")
    if profile["version"] == 1:
        if (set(selected.handlers) != set(EVENTS) or "selected_events" in profile
                or "project_templates" in profile):
            raise Refusal("An earlier profile must keep its complete Git pair.")
    elif (profile.get("selected_events") != sorted(selected.handlers)
          or profile.get("project_templates") != selected.project_templates):
        raise Refusal("The recorded event or template selection changed.")
    if shared := profile.get("shared_executor"):
        if selected.handlers != dict.fromkeys(EVENTS):
            raise Refusal("A common executor requires its original supplied pair.")
        pair = SharedPair(checkout.common)
        pair.check_current()
        pair.check_slots()
        journal = Journal(checkout.root, checkout.git_dir)
        package = Path(shared["package"])
        distribution, = metadata.distributions(name="graphvon", path=[str(package.parent)])
        executor = Runtime(distribution.version, package, shared["python"])
        if not pair.selected(journal) or executor.git_identity() != profile.get("shared_git"):
            raise Refusal("Unconfirmed shared executor or checkout membership. Reconcile the common pair.")
        for event, slot in checkout.slots.items():
            file = _required_file(slot)
            if (slot != checkout.common / "hooks" / event
                    or profile["handlers"][event] != {"path": str(slot), "sha256": digest(file.data)}):
                raise Refusal("Shared handler differs from the selected profile.")
        return
    if "shared_git" in profile or "shared_executor" in profile or (checkout.shared and selected.handlers):
        raise Refusal("Reconcile the active common executor before changing Git consumers.")
    for event, spec in selected.handlers.items():
        slot = checkout.slots[event]
        actual = _required_file(slot)
        if (slot != checkout.git_dir / "hooks" / event or not os.access(slot, os.X_OK)
                or profile["handlers"][event] != {"path": str(slot), "sha256": digest(actual.data)}):
            raise Refusal("Unconfirmed selected handler. Preserve the effective Git slot.")
        if spec is not None:
            if digest(actual.data) != spec["sha256"]:
                raise Refusal("The project handler differs from its reviewed selection.")
        elif actual != _git_hook(event, bundle.source("integrations/git/" + event), str(installed.python)):
            raise Refusal("Unexpected handler or interpreter. Check the selected Git event.")


def _adoption_binding(checkout: Checkout, bundle: Bundle, choice: Selection,
                      client: Bundle | None = None, *, codex_settings: Path | None = None,
                      python: Path | None = None, notice_exclusion: str | None = None) -> str:
    """Check the recorded effects without loading the selected environment or running Git events."""
    journal = Journal(checkout.root, checkout.git_dir)
    profile_entry = journal.entries.get("profile")
    common = profile_entry is not None and "shared_git" in profile_entry.dependencies
    targets = _targets(choice, common=common, without_notice=notice_exclusion is not None)
    if not journal.legacy and profile_entry:
        journal.check_profile()
    if common and not SharedPair(checkout.common).selected(journal):
        raise Refusal("Restore the common Git membership before changing this selection.")
    if notice_exclusion is not None and not is_digest(notice_exclusion):
        raise Refusal("Unconfirmed exclusion of the project notice. Retain the original selection.")
    if ("license" in targets) != ("license" in journal.entries):
        raise Refusal("Incomplete notice record. Restore the required notice or verify its recorded exclusion.")
    if journal.entries.keys() != targets.keys():
        raise Refusal("Incomplete adoption. Inspect the journal and selection with the recorded release.")
    profile = parse_json(_bytes(checkout.profile).decode()) if choice.needs_profile else None
    selected = {name: getattr(choice, name) for name in
                ("method", "templates", "skills", "documents", "message", "sources")}
    selected.update(root=str(checkout.root),
                    method_sha256=journal.entries["method"].installed["sha256"])
    if choice.needs_profile and (not isinstance(profile, dict)
            or any(profile.get(name) != value for name, value in selected.items())
            or profile.get("pre_action") != choice.pre_action
            or profile.get("project_templates", {}) != choice.project_templates):
        raise Refusal("Changed project selection. Restore the bound inputs or have their owner "
                      "reconcile the original adoption before preparing an installation.")
    stamps = {} if notice_exclusion is None else {"unselected_notice": notice_exclusion}
    for key, target in targets.items():
        entry = journal.entries[key]
        if key in choice.project_roles and (entry.owner != "project" or entry.source != target
                                            or entry.installed["sha256"] != choice.project_roles[key]):
            raise Refusal("Changed project role. Restore the reviewed material and selection before retrying.")
        supplier = client if key == "codex" and client is not None else bundle
        path = checkout.destination(key, target)
        if key in EVENTS:
            spec = choice.handlers[key]
            expected_owner = "project" if spec is not None else "graphvon"
            if entry.owner != expected_owner or (spec is not None and (
                    entry.installed["sha256"] != spec["sha256"]
                    or entry.dependencies.get("profile") != content_digest(
                        [profile_entry.choice, profile_entry.installed]))):
                raise Refusal("Recorded Git ownership differs from the selected role.")
        if key == "codex" and entry.owner == "project":
            # A reviewed equivalent can live in a separate settings scope.
            # Never substitute a similarly named project file for that source.
            from graphvon.adopt import _select_client
            if codex_settings is None or python is None:
                raise Refusal("Keep the client registration. Verify its selected source and interpreter.")
            registration, path, proposed = _select_client(
                codex_settings, checkout.root, read(checkout.root / CODEX),
                _required_file(checkout.profile), _required_file(checkout.root / choice.method),
                supplier.source("integrations/codex/hooks.json"), str(python))
            if registration["action"] != "reuse" or not same_file(proposed, read(path)):
                raise Refusal("The selected client alternative changed. Keep the original registration.")
            stamps["client_source"] = content_digest([str(path), registration])
        inspect_destination(path, journal.location(path))
        local = read(path)
        if key == "license" and not journal.legacy:
            from graphvon.adopt import _static_copy
            supplied = supplier.check_notices()
            if (entry.source != "LICENSE" or entry.supplied != identity(supplied) or local is None
                    or not _static_copy(local, supplied) or entry.outcome(local) != "installed"):
                raise Refusal("The recorded notice is missing or changed. Restore its original binding with its owner.")
        # Version 1 journals can confirm content for comparison only. They lack publication stamps.
        if (entry.phase != "installed" or entry.target != target
                or (entry.version, entry.revision, entry.release)
                != (supplier.version, supplier.revision, supplier.sha)
                or (identity(local) != entry.installed if journal.legacy else entry.outcome(local) != "installed")):
            raise Refusal(f"Incomplete or changed adoption at {key}. Inspect the original binding and journal.")
        stamps[key] = stamp(local)

    for key, source in choice.sources.items():
        file = _required_file(checkout.root / source["path"])
        if digest(file.data) != source["sha256"]:
            raise Refusal("Changed method source. Review the retained selection with the method owner.")
        stamps["sources." + key] = file.stamp
    records = {}
    for role, path in choice.records.items():
        file = _required_file(checkout.root / path)
        records[role] = {"path": path, **file.identity()}
        stamps[role] = file.stamp
    if choice.needs_profile and profile.get("records", {}) != records:
        raise Refusal("Changed method record. Review the retained selection with the method owner.")
    method = journal.entries["method"]
    if method.choice != content_digest([
        "method", str(checkout.root / choice.method), method.owner == "project",
        method.dependencies, records, choice.scope, choice.sources,
    ]):
        raise Refusal("Changed method selection. Restore its recorded scope and inputs before installation.")
    return content_digest([journal.binding, stamps])


def _supply(home: Path, fd: int, *, switching: bool = False) -> tuple[Installation, Bundle, File]:
    _private(home)
    if not os.path.samestat(home.lstat(), os.fstat(fd)):
        raise Refusal("Installation directory changed. Preserve it and reconcile with its owner.")
    names = set(os.listdir(fd))
    if "retirement.json" in names or _marker(fd) is not None:
        raise Refusal("Retirement interrupted. Inspect the remaining supply with --withdraw.")
    if "pin.json" not in names:
        raise Refusal("Missing checkout pin. Preserve the installation and inspect its recovery records.")
    pin = _required_file(home / "pin.json")
    installed = _pinned(home, fd)
    if names != installed.names:
        raise Refusal("Incomplete or unexpected private inventory. Inspect the retained installation.")
    release = installed.release
    if (type(release.preview) is not bool or not isinstance(release.version, str)
            or not is_digest(release.archive_sha256) or not is_digest(release.wheel_sha256)):
        raise Refusal("Invalid release identity. Inspect the original pin and trusted release record.")
    release.check_channel()
    if switching and installed.manual is None:
        package, = (installed.python.parent.parent / "lib").glob("python*/site-packages/graphvon")
        _reader_access(package, release.version)
    installed.check()
    bundle = Bundle(installed.bundle)
    if ((bundle.version, bundle.revision, bundle.wheel) != (release.version, release.revision, release.wheel)
            or digest(bundle.source(bundle.wheel).data) != release.wheel_sha256):
        raise Refusal("The retained bundle differs from the pin. Reconcile the original installation.")
    return installed, bundle, pin


def _comparison_basis(args, checkout: Checkout, home: Path, fd: int) -> tuple[Release, str]:
    installed, bundle, pin = _supply(home, fd)
    selection = home / "selection.json"
    choice = _git_selection(selection)
    profile = _required_file(args.profile) if args.profile else None
    if _selected(args) and _bytes(selection) != _requested_selection(args):
        raise Refusal("Different project selection. Check the original profile or omit it to use the retained one.")
    if Journal(checkout.root, checkout.git_dir).legacy:
        if choice.handlers != dict.fromkeys(EVENTS):
            raise Refusal("The historical journal supports comparison of the supplied Git pair only.")
        _pair(checkout, installed, bundle, choice)
        binding = _adoption_binding(checkout, bundle, choice,
                                    codex_settings=getattr(args, "codex_settings", None), python=installed.python)
    else:
        binding = _settled(checkout, installed, codex_settings=getattr(args, "codex_settings", None))
    return installed.release, content_digest([pin.stamp, installed.seal, stamp(profile), binding])


def _comparison(retained: Release, target: Release, listed: Release | None = None) -> dict:
    channel_change = retained.preview != target.preview
    if target.version == retained.version:
        direction = "same"
    elif _version_key(target.version) > _version_key(retained.version):
        direction = "newer"
    else:
        direction = "older"
    if retained == target:
        status = "current"
        step = "Keep the retained selection. Verify the active checks separately."
    elif direction == "same" or (listed is not None and listed != retained):
        status = "identity conflict"
        step = "Keep the pin. Reconcile the conflicting identities with the release owner before any change."
    else:
        status = "channel change" if channel_change else direction
        step = "Keep working checks in place. Verify the target files and review any migration separately."
    return {"status": status, "direction": direction, "channel_change": channel_change,
            "identical": retained == target, "retained": asdict(retained), "target": asdict(target),
            "limits": "Release metadata only. Target files, compatibility, execution and approval are unverified.",
            "next": step}


def _check_update(args, checkout: Checkout, home: Path, fd: int | None = None, choice=None) -> int:
    with ExitStack() as handles:
        if fd is None:
            fd = _hold(home, handles, exclusive=False)
        retained, binding = _comparison_basis(args, checkout, home, fd)
        trusted = _required_file(args.record) if args.record else None
        if trusted:
            record, row = parse_json(trusted.data.decode()), None
        else:
            record, row = _lookup(args, retained.version)
        target = Release.select(record, args.version, args.preview)
        listed = None
        if row is not None and target.version != retained.version:
            listed = Release.select(row, retained.version, row["prerelease"])
        if (_comparison_basis(args, checkout, home, fd) != (retained, binding)
                or (trusted and not same_file(trusted, read(args.record)))):
            raise Refusal("Comparison inputs changed. Inspect the selection and release record before retrying.")
        if choice:
            choice.check()
        result = _comparison(retained, target, listed)
        result.update(entry=_entry_identity(), project=str(checkout.root),
                      python=str(_pinned(home, fd).python))
        if listed is not None and listed != retained:
            result["listed"] = asdict(listed)
        result["source"] = "record" if trusted else "exact tag" if args.version else "highest stable"
        conflict = result["status"] == "identity conflict"
        print(canonical_json(result), file=sys.stderr if conflict else sys.stdout)
        return 2 if conflict else 0


def _pin_identity(home: Path) -> str:
    # _record verifies the original directory and file instance. A rename
    # back into place changes ctime, so use stamps only within one approval.
    pin = _record(home, "pin.json")
    if "instance" not in pin:
        raise Refusal("Switching requires a confirmed installation instance. Keep the original pin.")
    return content_digest(pin)


@dataclass(frozen=True)
class _Choice:
    """Keep pins immutable. Only this checkout's choice changes on activation."""

    initial: Path
    active: str
    pending: str | None
    pins: dict[str, str]
    saved: File | None
    receipt: File | None = None
    preparing: str | None = None
    supply: str | None = None
    retiring: dict | None = None
    staging: dict | None = None

    @property
    def folder(self) -> Path:
        return self.initial.with_suffix(".versions")

    def home(self, key: str) -> Path:
        return self.initial if key == "initial" else self.folder / key

    @property
    def scope(self) -> str:
        return content_digest([self.initial.name, _directory(self.folder)])

    @property
    def receipt_path(self) -> Path:
        # Outside both immutable supplies and the directory it identifies.
        # Losing the whole directory after a return must not look like first use.
        return self.initial.with_suffix(".switch")

    def _receipt(self) -> File | None:
        path = self.receipt_path
        inspect_destination(path, "Switch receipt")
        file = read(path)
        if file and (file.mode != 0o600 or path.lstat().st_uid != os.geteuid()):
            raise Refusal("Unconfirmed switch receipt. Preserve it and reconcile ownership.")
        return file

    def _preparation(self) -> dict | None:
        try:
            value = os.getxattr(self.folder, PREPARATION, follow_symlinks=False)
        except OSError as error:
            if error.errno in (errno.ENODATA, errno.ENOENT):
                return None
            raise
        data = parse_json(value.decode())
        fields = {"scope", "source", "release", "directory", "seal"}
        if (not isinstance(data, dict) or set(data) - {"selection", "discard"} != fields
                or ("selection" in data and not _selection_proof(data["selection"]))
                or ("discard" in data and (not is_digest(data["discard"]) or data["directory"] is None
                                            or data["seal"] not in (None, data["discard"])))
                or data["scope"] != self.scope or not is_digest(data["source"])
                or (data["seal"] is not None and not is_digest(data["seal"]))
                or (data["directory"] is not None and (
                    not isinstance(data["directory"], list) or len(data["directory"]) != 3
                    or not all(type(v) is int for v in data["directory"][:2])
                    or not is_digest(data["directory"][2])))):
            raise Refusal("Unconfirmed preparation identity. Preserve its directory and resolve ownership.")
        release = Release(**data["release"])
        release.check_channel()
        return data

    def stage(self, data: dict | None) -> _Choice:
        """Atomically retain preparation ownership before any installer runs."""
        self.check()
        fd = os.open(self.folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            if not os.path.samestat(os.fstat(fd), self.folder.lstat()):
                raise Refusal("Preparation directory changed. Preserve it before retrying.")
            if data is None:
                if self.staging is not None:
                    os.removexattr(fd, PREPARATION)
            else:
                data = {**data, "scope": self.scope}
                os.setxattr(fd, PREPARATION, canonical_json(data).encode(),
                            os.XATTR_CREATE if self.staging is None else os.XATTR_REPLACE)
            os.fsync(fd)
        finally:
            os.close(fd)
        result = replace(self, staging=data)
        result.check()
        return result

    def discarded(self) -> _Choice:
        """Retire the cleanup proof only after the recorded target has gone."""
        self.check()
        if not self.staging or "discard" not in self.staging:
            raise Refusal("Missing preparation cleanup evidence. Preserve the selection.")
        destination = self.home(self.staging["release"]["version"])
        if destination.exists() or destination.is_symlink():
            raise Refusal("Preparation directory survived cleanup. Preserve it for its owner.")
        if self.saved or self.receipt:
            return self.stage(None)
        # On a first preview the marker and its otherwise empty directory
        # must disappear together. An unmarked empty directory is ambiguous.
        original = self.folder.lstat()
        self.check()
        _prune(self.folder, original)
        if self.folder.exists() or self.folder.is_symlink():
            raise Refusal("Unconfirmed contents after preparation cleanup. Preserve the release directory.")
        return replace(self, staging=None)

    @classmethod
    def load(cls, initial: Path) -> _Choice:
        original = cls(initial, "initial", None, {}, None)
        receipt = original._receipt()
        folder = original.folder
        path = folder / "choice.json"
        if missing_parents(path):
            if receipt:
                raise Refusal("Missing release directory. Restore the original directory and choice.json.")
            return original
        _private(folder)
        staging = original._preparation()
        inspect_destination(path, "Release choice")
        saved = read(path)
        if not receipt:
            if staging and not saved:
                return replace(original, staging=staging)
            raise Refusal("Unconfirmed switch preparation or missing switch receipt. Preserve the directory "
                          "and reconcile its files and consumers with the owner before retrying.")
        proof = _record(initial.parent, original.receipt_path.name)
        preparing, supply, retiring = proof.get("target"), proof.get("supply"), proof.get("retiring")
        if (set(proof) != {"scope", "choice", "target", "supply", "retiring"}
                or proof["scope"] != original.scope
                or (proof["choice"] is None and preparing is None)
                or (proof["choice"] is not None and not is_digest(proof["choice"]))
                or (preparing is None and supply is not None)
                or (preparing is not None and (not isinstance(preparing, str) or not is_digest(supply)))
                or (retiring is not None and (not isinstance(retiring, dict) or preparing is not None))):
            raise Refusal("Conflicting switch receipt. Restore the matching receipt and choice.json.")
        if preparing is not None:
            _version("v" + preparing, True)
            if not saved and proof["choice"] is None:
                return replace(original, receipt=receipt, preparing=preparing, supply=supply, staging=staging)
        if not saved or saved.mode != 0o600 or path.lstat().st_uid != os.geteuid():
            raise Refusal("Missing or unconfirmed release choice. Preserve both pins and restore choice.json.")
        data = _record(folder, path.name)
        active, pending, pins = data.get("active"), data.get("pending"), data.get("pins")
        if (set(data) != {"scope", "active", "pending", "pins", "parent"}
                or data["scope"] != original.scope or not is_digest(data["parent"])
                or not isinstance(pins, dict) or not all(is_digest(value) for value in pins.values())
                or not isinstance(active, str) or (pending is not None and not isinstance(pending, str))
                or (active != "initial" and active not in pins)
                or (pending is not None and (active not in pins or pending not in pins or pending == active))):
            raise Refusal("Conflicting release choice. Reconcile choice.json and the checkout pins.")
        for key in pins.keys() - {"initial"}:
            _version("v" + key, True)
        if digest(saved.data) != proof["choice"]:
            # Publication of choice.json commits the decision. If interrupted
            # before updating the receipt, only its direct successor is valid.
            if data["parent"] != digest(receipt.data):
                raise Refusal("Stale release choice. Restore the matching choice.json and switch receipt.")
            preparing = supply = retiring = None
        elif ((preparing and (pending or preparing in pins)) or (retiring is not None and pending)):
            raise Refusal("Conflicting switch operation. Preserve both records and reconcile the selection.")
        return cls(initial, active, pending, pins, saved, receipt, preparing, supply, retiring, staging)

    def check(self) -> None:
        if self.saved is None:
            inspect_destination(self.folder / "choice.json", "Release choice")
            current = read(self.folder / "choice.json")
        else:
            current = self.load(self.initial).saved
        if (not same_file(self.saved, current) or not same_file(self.receipt, self._receipt())
                or self._preparation() != self.staging):
            raise Refusal("Release choice changed. Preserve both installations and preview again.")

    def record(self, *, preparing: str | None = None, supply: str | None = None,
               retiring: dict | None = None) -> _Choice:
        self.check()
        scope = self.scope
        data = {"scope": scope, "choice": digest(self.saved.data) if self.saved else None,
                "target": preparing, "supply": supply, "retiring": retiring}
        value = File(canonical_json({**data, "sha256": content_digest(data)}).encode(), 0o600)
        if self.receipt == value:
            return self

        def recheck() -> None:
            _private(self.folder)
            if self.scope != scope or not same_file(self.saved, read(self.folder / "choice.json")):
                raise Refusal("Release choice changed. Preserve the preparation and preview again.")

        receipt = _change(self.receipt_path, self.receipt, value, location="Switch receipt", recheck=recheck)
        result = replace(self, receipt=receipt, preparing=preparing, supply=supply, retiring=retiring)
        result.check()
        return result

    def save(self, active: str, pending: str | None, pins: dict[str, str]) -> _Choice:
        _private(self.folder)
        self.check()
        # Close an interrupted receipt update before extending the chain.
        # Even a return to identical pins then has a distinct predecessor.
        if not self.preparing and self.retiring is None:
            self = self.record()
        folder = _directory(self.folder)
        data = {"scope": content_digest([self.initial.name, folder]),
                "active": active, "pending": pending, "pins": pins, "parent": digest(self.receipt.data)}
        value = canonical_json({**data, "sha256": content_digest(data)}).encode()

        def recheck() -> None:
            # _change checks the exact destination and its open staging file
            # just before publication. Scan for leftovers outside that window.
            _private(self.folder)
            if _directory(self.folder) != folder or not same_file(self.receipt, self._receipt()):
                raise Refusal("Release directory changed. Preserve both installations and preview again.")

        saved = _change(self.folder / "choice.json", self.saved, File(value, 0o600),
                        location="Release choice", recheck=recheck)
        result = replace(self, active=active, pending=pending, pins=pins, saved=saved,
                         preparing=None, supply=None, retiring=None)
        return result.record()

    def check_pin(self, key: str) -> None:
        if key in self.pins and _pin_identity(self.home(key)) != self.pins[key]:
            raise Refusal("Release pin changed. Restore the confirmed installation and its original pin.")


def _providers(installed: Installation, selection: bytes) -> None:
    home = installed.home
    if _bytes(home / "selection.json") != selection:
        raise Refusal("Different project selection. Preserve the recorded selection in both installations.")
    package, = (installed.python.parent.parent / "lib").glob("python*/site-packages/graphvon")
    runtime = Runtime(installed.release.version, package, str(installed.python))
    bundle = Bundle(installed.bundle)
    if ((installed.release.version in {"0.5.0", "0.5.1", "0.5.2"}
         or any(bundle.sha == kit.manifest for kit in _DIRECT.values()))
            and not _published_supply(installed.release, bundle)):
        raise Refusal("Restore the published " + installed.release.version + " release and its verified pin.")
    _reader_access(package, installed.release.version)
    providers = bundle.providers(runtime)
    required = GIT_MODULES | (set() if bundle.sha == _MATERIAL_MANIFEST else {"transition.py"})
    if parse_json(selection.decode()).get("codex", True) and bundle.sha != _MATERIAL_MANIFEST:
        from graphvon.adopt import _required
        required = required | _required("codex", bundle.source("integrations/codex/hooks.json"))
    if not required <= providers.keys():
        raise Refusal("Require verified Git providers and a compatible transition client. Keep the original checks.")


def _settled(checkout: Checkout, installed: Installation, profile: Path | None = None, *,
             codex_settings: Path | None = None, requirements: Path | None = None) -> str:
    selection = profile or installed.home / "selection.json"
    selected = _git_selection(selection)
    journal = Journal(checkout.root, checkout.git_dir)
    if read(journal.path) is None or (read(checkout.profile) is not None) != selected.needs_profile:
        raise Refusal("Incomplete adoption. Restore the original journal and selected profile before retrying. "
                      "Only after confirmed full manual withdrawal review --rebind with --record.")
    journal.check_current()
    profile_entry = journal.entries.get("profile")
    if journal.legacy or (selected.needs_profile and (
            profile_entry is None or profile_entry.owner != "graphvon")):
        raise Refusal("Require a settled version 2 adoption with the selected controls.")
    exclusion = _local_notice(checkout, selected, journal, requirements)
    bundle = Bundle(installed.bundle)
    _pair(checkout, installed, bundle, selected)
    if exclusion is not None:
        bundle.check_notices()
        if _method_only(selected):
            _method_controls(checkout, codex_settings)
        _notice_plan(checkout, installed, selection, selected, journal, codex_settings)
    client_python = installed.python
    client = None
    if selected.codex and (entry := journal.entries.get("codex")) and entry.release != bundle.sha:
        if bundle.sha != _MATERIAL_MANIFEST:
            raise Refusal("Unexpected mixed client release. Preserve the journal and selected supplies.")
        storage = installed.home.parent if is_digest(installed.home.name) else installed.home.parent.parent
        choice = _Choice.load(storage / _installation_scope(installed.home))
        for key in choice.pins:
            candidate = _pinned(choice.home(key), -1)
            offered = Bundle(candidate.bundle)
            if offered.sha == entry.release:
                choice.check_pin(key)
                candidate.check()
                _providers(candidate, _bytes(selection))
                client = offered
                client_python = candidate.python
                break
        if client is None:
            raise Refusal("Keep the newer pinned client required by the returned selection.")
        choice.check()
    binding = _adoption_binding(checkout, bundle, selected, client,
                                codex_settings=codex_settings, python=client_python, notice_exclusion=exclusion)
    journal.check_current()
    if exclusion is not None and exclusion != _local_notice(checkout, selected, journal, requirements):
        raise Refusal("Project inputs changed during notice verification. Repeat the review before any change.")
    return binding


def _read_transition(process: subprocess.Popen, phase: str, target: str) -> bytes:
    try:
        output, _ = process.communicate(timeout=_TRANSITION_NOTICE_SECONDS)
    except subprocess.TimeoutExpired:
        # Elapsed time says nothing about the writer's publication state.
        notice = {"status": "switch waiting", "phase": phase, "target": target, "pid": process.pid,
                  "reason": f"No final response after {_TRANSITION_NOTICE_SECONDS} seconds. Progress is unknown.",
                  "next": "Wait or press Ctrl-C to interrupt. Do not start another switch."}
        try:
            stream = sys.stderr
            if stream is not None:
                print(canonical_json(notice), file=stream, flush=True)
        except (OSError, ValueError):
            # Losing the diagnostic stream must not stop a publication.
            pass
        # communicate returns the complete output, including any earlier bytes.
        output, _ = process.communicate()
    return output


def _transition_report(command: list, descriptors: tuple[int, int], phase: str, target: str) -> dict:
    """Wait for one transition while the caller holds both installations."""
    step = f"{phase} for {target}"
    # The CLI owns Ctrl-C only on the main thread with Python's default handler.
    # Do not change an embedding caller's signal policy or the child's signal mask.
    manage_interrupt = (threading.current_thread() is threading.main_thread()
                        and signal.getsignal(signal.SIGINT) is signal.default_int_handler)
    interrupted = waiting = False

    def interrupt(signum, frame):
        nonlocal interrupted
        if not interrupted:
            interrupted = True
            if waiting:
                raise KeyboardInterrupt

    try:
        try:
            if manage_interrupt:
                signal.signal(signal.SIGINT, interrupt)
            child = {}
            if command[3:5] == ["-m", "graphvon.transition"]:
                # A switch can start several transition processes for one request.
                child["env"] = dict(os.environ, _GRAPHVON_OBTAIN_CHILD="1")
            with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  pass_fds=descriptors, **child) as process:
                try:
                    try:
                        # A signal during launch must wait until we can reap the child.
                        waiting = True
                        if interrupted:
                            raise KeyboardInterrupt
                        output = _read_transition(process, phase, target)
                    finally:
                        waiting = False
                finally:
                    # Even a first Ctrl-C while clearing the flag must not skip cleanup.
                    if process.returncode is None:
                        process.kill()
                        process.wait()
        finally:
            if manage_interrupt:
                signal.signal(signal.SIGINT, signal.default_int_handler)
        if interrupted:
            # An interrupt during teardown still cancels confirmation.
            raise KeyboardInterrupt
    except KeyboardInterrupt as error:
        raise Refusal(f"Transition unconfirmed. Interrupted during {step}. Changes may already be recorded.") from error
    except (OSError, subprocess.SubprocessError) as error:
        raise Refusal(f"Transition unconfirmed. Could not run or read {step}. Check both installations.") from error
    if process.returncode:
        outcome = (f"stopped by signal {-process.returncode}" if process.returncode < 0
                   else f"exited with code {process.returncode}")
        raise Refusal(f"Transition unconfirmed. {step} {outcome}. Keep both installations "
                      "and preview the same --switch again.")
    try:
        report = parse_json(output.decode())
    except (UnicodeDecodeError, Refusal) as error:
        raise Refusal(f"Transition unconfirmed. Invalid response from {step}.") from error
    if not isinstance(report, dict):
        raise Refusal(f"Transition unconfirmed. Invalid response from {step}.")
    return report


@dataclass(frozen=True)
class _MaterialSwitch:
    """The live obtain operation, never a CLI option or a portable permission."""

    checkout: Checkout
    anchor: int
    active: str
    key: str
    source: Installation
    target: Installation
    requirements: Path
    settings: Path | None
    exclusion: str
    check_supplies: Callable[[], Preparation | None]

    def check(self, checkout: Checkout, source: TransitionInstallation, target: TransitionInstallation,
              profile: Path, *, writing: bool = False) -> str:
        # This also runs from journal.save's final guard. A second Journal
        # would mistake the current writer's own staged file for a conflict.
        # Transition owns that check. Obtain owns the exact supply locks,
        # preparation, pins, user inputs and the unclaimed notice location.
        held = self.check_supplies()
        initial = Path.home() / ".local/share/graphvon/releases" / _scope(checkout)
        choice = _Choice.load(initial)
        if (checkout != self.checkout or checkout.configured or checkout.shared
                or choice.retiring or choice.active != self.active or self.active == self.key
                or self.source.home != choice.home(self.active) or self.target.home != choice.home(self.key)
                or profile != self.source.home / "selection.json"
                or self.source.direct() != source or self.target.direct() != target
                or not os.path.samestat(initial.lstat(), os.fstat(self.anchor))):
            raise Refusal("Restore the exact checkout, original pin and both open material supplies.")

        supplied = []
        for name, installed in ((self.active, self.source), (self.key, self.target)):
            home = installed.home
            _private(home)
            if (not os.path.samestat(home.lstat(), os.fstat(installed.descriptor))
                    or (name == "initial" and installed.descriptor != self.anchor)
                    or (name != "initial" and name != installed.release.version)
                    or not is_digest(installed.seal)):
                raise Refusal("Material supply replaced. Keep the original directories and both installations.")
            selected_file = _required_file(home / "selection.json")
            if selected_file.data != _bytes(profile):
                raise Refusal("The two installations no longer carry the same project method selection.")
            supplied.append([name, str(home), _directory(home), asdict(installed.release),
                             installed.seal, stamp(selected_file)])
        selected = _git_selection(profile)
        if (not _method_only(selected) or _notice_inputs(checkout, selected, self.requirements) != self.exclusion
                or os.path.samestat(os.fstat(self.source.descriptor), os.fstat(self.target.descriptor))):
            raise Refusal("Reconcile the project method, requirements and unclaimed notice before continuing.")

        choice.check_pin("initial")
        choice.check_pin(self.active)
        origin = _pin_identity(self.source.home)
        if choice.saved and choice.pins.get(self.active) != origin:
            raise Refusal("Reconcile the active material pin with the saved checkout choice.")
        target_pin = read(self.target.home / "pin.json")
        # Under -m the outer entry's dataclasses belong to __main__.
        # Compare actual fields across that boundary, including both paths,
        # release records, descriptors and independently owned references.
        if (asdict(_pinned(self.source.home, self.source.descriptor)) != asdict(self.source)
                or target_pin and asdict(_pinned(self.target.home, self.target.descriptor)) != asdict(self.target)):
            raise Refusal("Restore the two original material supply identities before continuing.")
        staged = choice.staging
        if choice.pending is not None:
            if (choice.pending != self.key or staged or choice.preparing or not target_pin
                    or not choice.saved or not choice.receipt or self.key not in choice.pins
                    or self.active not in choice.pins):
                raise Refusal("Finish the same pending method transfer with its two pinned releases.")
            choice.check_pin(self.key)
            if writing:
                receipt = _record(initial.parent, choice.receipt_path.name)
                if (receipt["choice"] != digest(choice.saved.data) or receipt["target"] is not None
                        or PREPARATION in os.listxattr(self.anchor)):
                    raise Refusal("Complete the approved switch receipt before writing the method journal.")
        elif writing:
            raise Refusal("The approved pending source and target pins are required before a journal change.")
        elif held is not None:
            # Only this preview has the original open directories. The null
            # fields on disk cannot resume a preparation or admit a writer.
            live = held.live
            if (choice.preparing or self.key == "initial" or self.key in choice.pins or target_pin
                    or staged != {"scope": choice.scope, "source": origin, "release": asdict(self.target.release),
                                  "directory": None, "seal": None}
                    or live is None or live.path != held.home or held.home != self.target.home
                    or live.child != held.descriptor or held.descriptor != self.target.descriptor
                    or held.seal != self.target.seal or held.selection is None
                    or not same_file(held.selection, read(self.target.home / "selection.json"))):
                raise Refusal("The live preparation does not match the reviewed method transfer.")
            # check_supplies already checked the sealed inventory and both
            # providers. Recheck the held directories and their original marker.
            live.check()
        elif staged:
            if (choice.preparing or self.key == "initial" or self.key in choice.pins or target_pin
                    or "discard" in staged or staged["source"] != origin
                    or staged["release"] != asdict(self.target.release) or staged["seal"] != self.target.seal
                    or staged["directory"] != list(_directory(self.target.home))
                    or not _selection_proof(staged.get("selection"))
                    or not _confirmed(staged["selection"], _required_file(self.target.home / "selection.json"))):
                raise Refusal("The private preparation does not match the reviewed method transfer.")
        elif choice.preparing:
            if (choice.preparing != self.key or self.key in choice.pins or self.key == "initial"
                    or choice.supply != content_digest([origin, asdict(self.target.release), self.target.seal])):
                raise Refusal("Restore the matching preparation and the two reviewed material releases.")
            if target_pin:
                _pin_identity(self.target.home)
        else:
            if not target_pin or self.key not in choice.pins:
                raise Refusal("Verify the retained target pin before previewing the method transfer.")
            choice.check_pin(self.key)

        names = (choice.pins.keys() | {self.key}) - {"initial"}
        if choice.saved:
            names.add("choice.json")
        if {path.name for path in choice.folder.iterdir()} != names:
            raise Refusal("Unconfirmed material supply directory. Preserve it and review the original inventory.")
        # The destination pin and switch receipt are published between
        # approval and application. Prove the phase above, keeping only
        # invariant inputs in the plan and in the existing recovery basis.
        # Transition checks the monitor, Git slots and material consumers
        # on every observation. Bind any separately declared client sources.
        controls = _method_settings(checkout, self.settings)
        local = _required_file(checkout.root / selected.method)
        others = {k: v for k, v in choice.pins.items() if k not in (self.active, self.key, "initial")}
        choice.check()
        return content_digest([str(initial), _directory(initial), _directory(choice.folder),
                               _pin_identity(initial), origin, others, supplied, self.exclusion,
                               controls, selected.method, identity(local), stamp(local)])


def _transition(source: Installation, target: Installation, plan: dict | None = None, *,
                codex_settings: Path | None = None, shared_python: Path | None = None,
                shared_bundle: Path | None = None, phase: str | None = None,
                requirements: Path | None = None, material_switch: _MaterialSwitch | None = None) -> dict:
    operation = plan["operation"] if plan else "preview"

    selection = _git_selection(source.home / "selection.json")
    path = _migration_path(source.release.version, target.release.version)
    _check_selection_reader(selection, source.release.version)
    _check_selection_reader(selection, target.release.version)
    exclusion = None
    if material_switch is not None:
        if (not requirements or not _method_only(selection) or not path or shared_python or shared_bundle
                or _MATERIAL_MANIFEST in (Bundle(source.bundle).sha, Bundle(target.bundle).sha)):
            raise Refusal("Require the reviewed method and the verified ordered migration client.")
        root = Checkout.discover(Path.cwd())
        prior = Journal(root.root, root.git_dir, recover_release=True)
        exclusion = _local_notice(root, selection, prior, requirements)
        if exclusion is None or exclusion != material_switch.exclusion:
            raise Refusal("Keep the recorded notice and review the exact project selection.")
        Bundle(source.bundle).check_notices()
        Bundle(target.bundle).check_notices()
    elif any(selection.handlers.values()):
        if not requirements or not path or shared_python or shared_bundle:
            raise Refusal("Keep the local selection and use a compatible full upgrade with its requirements.")
        root = Checkout.discover(Path.cwd())
        prior = Journal(root.root, root.git_dir, recover_release=True)
        exclusion = _local_notice(root, selection, prior, requirements)
        _verify_project_handlers(root, selection, requirements, target)
        Bundle(source.bundle).check_notices()
        Bundle(target.bundle).check_notices()
        if plan and any(item["item"] == "license" for item in plan["effects"]) != (exclusion is None):
            raise Refusal("Notice scope changed. Keep both supplies and review the original plan.")
    elif requirements:
        raise Refusal("Transfer requirements apply only to confirmed local alternatives.")
    common = False
    if shared_python:
        root = Checkout.discover(Path.cwd())
        previous_selection = Journal(root.root, root.git_dir, recover_release=True)
        common = not bool(previous_selection.entries.keys() & set(EVENTS))
        if selection.handlers != dict.fromkeys(EVENTS):
            raise Refusal("Keep the recorded common Git pair and review its consumers.")
    original, destination = Bundle(source.bundle).sha, Bundle(target.bundle).sha
    reverse = _reverse_transition(original, destination)
    previous, client = (target, source) if reverse else (source, target)
    prior = destination if reverse else original
    if path:
        if (reverse != _ordered_reverse(source.release.version, target.release.version)
                or not _ordered_channel(client.release.version, client.release.preview)
                or not _published_supply(previous.release, Bundle(previous.bundle))
                or (client.release.version in _DIRECT
                    and not _published_supply(client.release, Bundle(client.bundle)))):
            raise Refusal("Use the verified original release and the selected ordered migration client.")
    elif prior in _PREVIEWS_FOR_060 and client.release.version != "0.6.0":
        raise Refusal(f"Use the verified 0.6.0 client for the published {_PREVIEWS_FOR_060[prior]} installation.")
    if material_switch is not None:
        change = Transition(Path.cwd(), source.direct(), target.direct(), source.home / "selection.json",
                            material_switch=material_switch)
        if plan and change.preview() != plan:
            raise Refusal("The project method or either supply changed after approval. Repeat the preview.")
        report = change.change(operation, plan["plan_id"], coordinated=True) if plan else change.preview()
    elif {original, destination} == {DIRECT_050, DIRECT_051}:
        # The original 0.5.1 client requires identical modes across kits.
        # Run this verified entry's transition with the two original
        # installations. Each still executes its own provider checks.
        if _entry_identity()["version"] not in {None, "0.6.0", *_ordered_clients()}:
            raise Refusal("Use the verified 0.6.0 entry or a compatible ordered launcher for this release pair.")
        change = Transition(Path.cwd(), source.direct(), target.direct(), source.home / "selection.json",
                            entry=Path(__file__), codex_settings=codex_settings,
                            shared_python=shared_python, shared_bundle=shared_bundle)
        report = change.change(operation, plan["plan_id"], coordinated=True) if plan else change.preview()
    else:
        command = [client.python, "-I", "-B", "-m", "graphvon.transition", operation,
                   "--from-python", previous.python, "--from-bundle", previous.bundle,
                   "--bundle", client.bundle, "--profile", source.home / "selection.json"]
        if reverse:
            command.append("--reverse")
        if codex_settings is not None:
            command.extend(["--codex-settings", codex_settings])
        if shared_python is not None:
            command.extend(["--shared-python", shared_python])
        if shared_bundle is not None:
            command.extend(["--shared-bundle", shared_bundle])
        if requirements is not None:
            command.extend(["--requirements", requirements])
        if plan:
            command.extend(["--plan", plan["plan_id"], "--coordinated"])
        report = _transition_report(command, (source.descriptor, target.descriptor),
                                    phase or operation, target.release.version)
    if path and report.get("migration_path") != [contract.version for contract in path]:
        raise Refusal("The transition client did not confirm the complete installation migration.")
    if shared_bundle is not None and report.get("shared_pair", {}).get("manifest") != Bundle(shared_bundle).sha:
        raise Refusal("Shared executor release changed. Preserve its original kit and preview again.")
    for role, installation in (("from", source), ("to", target)):
        release = installation.release
        bundle = Bundle(installation.bundle)
        side = report[role]
        if ((side["version"], side["revision"], side["manifest"], side["wheel"])
                != (release.version, release.revision, bundle.sha, release.wheel_sha256)):
            raise Refusal("Transition release identity differs from the verified installation.")
    shared = report.get("shared_pair")
    if ((shared_python is None and shared is not None)
            or (shared_python is not None and (
                not isinstance(shared, dict) or shared.get("selected_here") is not True
                or shared.get("handoff") != ("retain" if common else "inherit")))):
        raise Refusal("The reported shared handoff does not match the selected Git group.")
    if requirements:
        current = Journal(root.root, root.git_dir, recover_release=plan is None)
        if _local_notice(root, selection, current, requirements) != exclusion:
            raise Refusal("The local notice claim changed. Preserve all files and review this exact transition.")
    targets = _targets(selection, common=common, without_notice=exclusion is not None)
    effects = report.get("effects")
    paired = set(selection.handlers) == set(EVENTS)
    if (not is_digest(report["plan_id"]) or report["operation"] not in {"apply", "resume"}
            or report.get("git_pair") is not paired or not isinstance(effects, list)
            or any(not isinstance(effect, dict) for effect in effects)
            or len(effects) != len(targets) or {e.get("item") for e in effects} != set(targets)
            or (plan and (report["plan_id"] != plan["plan_id"] or report["status"] != "done"
                          or report["operation"] != operation or effects != plan["effects"]))):
        raise Refusal("Unexpected switch effects or result. Preserve the project and review both releases.")
    for effect in effects:
        key = effect["item"]
        if effect.get("target") != targets[key]:
            raise Refusal("A transition effect changed a selected destination.")
        if exclusion is not None:
            expected = "graphvon" if key == "profile" else "project"
            if ("license" in effect["requires"] or effect["owner"] != expected or effect["next_owner"] != expected
                    or expected == "project" and (effect["action"] != "retain project"
                                                  or effect["proposed"] != effect["local"])):
                raise Refusal("The local notice exclusion requires the original owners and project files.")
        if key in selection.handlers:
            spec = selection.handlers[key]
            if spec is not None:
                local = effect.get("local")
                if (effect.get("action") != "retain project" or effect.get("owner") != "project"
                        or effect.get("next_owner") != "project" or not isinstance(local, dict)
                        or local.get("sha256") != spec["sha256"] or effect.get("proposed") != local):
                    raise Refusal("The handoff must preserve the reviewed project handler in place.")
            elif effect.get("owner") != "graphvon" or effect.get("next_owner") != "graphvon":
                raise Refusal("Review the owner of the supplied Git handler before switching.")
    return report


def _returned_consumers(checkout: Checkout, bundle: Bundle) -> bool:
    if bundle.sha != _MATERIAL_MANIFEST:
        return False
    selected = read(checkout.profile)
    if selected is None:
        return False
    profile = parse_json(selected.data.decode())
    entries = Journal(checkout.root, checkout.git_dir).entries
    client = entries.get("codex")
    retained = any(entry.owner == "project" and (key == "method" or key.startswith(("template:", "skill:")))
                   for key, entry in entries.items())
    if retained:
        initial = Path.home() / ".local/share/graphvon/releases" / _scope(checkout)
        retained = _Choice.load(initial).saved is not None
    return bool(profile.get("shared_executor") or (client and client.release != bundle.sha) or retained)


def _verify_switch(checkout: Checkout, target: Installation, *, codex_settings: Path | None = None,
                   shared_python: Path | None = None, transition: dict | None = None,
                   requirements: Path | None = None) -> None:
    local = Journal(checkout.root, checkout.git_dir) if requirements else None
    before = _settled(checkout, target, codex_settings=codex_settings, requirements=requirements)
    if transition is not None and transition.get("status") != "unchanged":
        raise Refusal("Verify this selection with a fresh unchanged transition preview.")
    if local is not None and "license" not in local.entries:
        # _settled required this exact journal and checked the destination's
        # own Plan.verify(), including all selected instances, before returning.
        local.check_current()
        if shared_python or _returned_consumers(checkout, Bundle(target.bundle)):
            raise Refusal("Reconcile the retained provider before confirming a local notice exclusion.")
        return
    earlier = transition is not None and any(
        transition.get(side, {}).get("manifest") == _MATERIAL_MANIFEST for side in ("from", "to"))
    retained = earlier and any(
        entry.owner == "project" and (key == "method" or key.startswith(("template:", "skill:")))
        for key, entry in Journal(checkout.root, checkout.git_dir).entries.items())
    # The fresh transition preview checks both releases and retained mappings.
    # Ordinary newer-release repeats still use the selected Plan's verification.
    if retained or _returned_consumers(checkout, Bundle(target.bundle)):
        if transition is None or transition["status"] != "unchanged":
            raise Refusal("Verify this selection with the newer transition client.")
        _pair(checkout, target, Bundle(target.bundle))
        if _settled(checkout, target, codex_settings=codex_settings, requirements=requirements) != before:
            raise Refusal("Destination changed during transition verification. Review the same switch again.")
        return
    with ExitStack() as execution:
        _, report = target.inspect(execution, "verify", codex_settings=codex_settings,
                                   shared_python=shared_python, checkout=checkout)
    if (report.get("status") != "prepared" or report.get("same_release") is not True
            or report.get("matching_installation") is not True or report["unmapped"]
            or report["version"] != target.release.version or report["revision"] != target.release.revision
            or report["release_sha256"] != Bundle(target.bundle).sha
            or report["installed_version"] != target.release.version
            or _settled(checkout, target, codex_settings=codex_settings, requirements=requirements) != before):
        raise Refusal("Unconfirmed destination. Keep both installations and verify the recorded Git pair.")


def _verify_return(checkout: Checkout, choice: _Choice, target: Installation, initial_fd: int,
                   *, codex_settings: Path | None, shared_python: Path | None,
                   shared_bundle: Path | None = None) -> None:
    """Use the newer client for returned mappings and retained shared/client consumers."""
    client_entry = Journal(checkout.root, checkout.git_dir).entries.get("codex")
    with ExitStack() as handles:
        for key in choice.pins:
            if choice.home(key) == target.home:
                continue
            candidate = _pinned(choice.home(key), -1)
            bundle = Bundle(candidate.bundle)
            if (bundle.sha == _MATERIAL_MANIFEST
                    or (client_entry and client_entry.release != bundle.sha)):
                continue
            descriptor = initial_fd if key == "initial" else _hold(candidate.home, handles, exclusive=False)
            choice.check_pin(key)
            client, _, _ = _supply(candidate.home, descriptor)
            _providers(client, _bytes(target.home / "selection.json"))
            report = _transition(client, target, codex_settings=codex_settings, shared_python=shared_python,
                                 shared_bundle=shared_bundle, phase="return verification")
            _verify_switch(checkout, target, codex_settings=codex_settings, shared_python=shared_python,
                           transition=report)
            choice.check()
            return
    raise Refusal("Retain the newer pinned transition client to verify this returned selection.")


def _switch_controls(checkout: Checkout, original: Path, initial_fd: int, *, handoff: bool = False) -> None:
    if handoff:
        _current(checkout, _installation_scope(original))
    else:
        _controls(checkout, original, detached=False)
        if (checkout.roots != (checkout.root,) or read(checkout.common / SharedPair.state)
                or _git(checkout.root, "config", "--get-regexp", r"^hook\.", optional=True)):
            raise Refusal("Switching this pair requires the reviewed shared and client handoff inputs.")
    _private(original)
    if not os.path.samestat(original.lstat(), os.fstat(initial_fd)):
        raise Refusal("Original installation moved. Restore it before switching.")
    if _marker(initial_fd) is not None or "retirement.json" in os.listdir(initial_fd):
        raise Refusal("Retirement interrupted. Inspect the remaining supply with --withdraw.")


_GIT_DECISIONS = """
import json, sys
from pathlib import Path
from graphvon.adopt import _git_provider

provider = _git_provider()
root = Path.cwd()
message = Path(sys.argv[1]) if sys.argv[1] else None
requested = json.loads(sys.argv[2])
if provider.check_setup(root, staged=True):
    raise ValueError("Incomplete Git setup")
profile = provider.read_profile(root)
if (not requested or sorted(requested) != sorted(profile["handlers"])
        or set(requested) - set(provider.EVENTS)):
    raise ValueError("Git event selection changed")
index = provider._index(root, profile)
# The original reader reports read failures as ordinary rule diagnostics.
# Qualify every selected input before accepting any blocked or warning result.
if "pre-commit" in requested:
    for rule in profile["documents"]:
        provider.scan_markdown(provider._project_file(root, rule["path"], index).decode("utf-8"))
if "commit-msg" in requested:
    data = provider._ordinary(message)
    data.decode("utf-8")
    if provider._SCISSORS in data:
        marker = provider._git(root, "stripspace", "--comment-lines", data=provider._SCISSORS)
        data = b"" if data.startswith(marker) else data.partition(b"\\n" + marker)[0]
    provider._git(root, "stripspace", "--strip-comments", data=data).decode("utf-8")

events = {}
for event in requested:
    warnings, problems = [], []
    rules = profile["documents"] if event == "pre-commit" else [profile["message"]]
    for rule in rules:
        issues = (provider._document(root, rule, index) if event == "pre-commit"
                  else provider._message(root, message, rule))
        (warnings if rule.get("action") == "warn" else problems).extend(issues)
    lines = []
    if warnings:
        lines.extend([f"graphvon {event}: warning", *warnings])
    if problems:
        lines.extend([f"graphvon {event}: blocked", *problems])
    if not lines:
        lines.append(f"graphvon {event}: passed")
    events[event] = {"decision": "blocked" if problems else "warning" if warnings else "passed",
                     "exit": int(bool(problems)), "diagnostic": "\\n".join(lines) + "\\n"}
print(json.dumps(events))
"""


def _check_git(args, checkout: Checkout, choice: _Choice, installed: Installation) -> int:
    """Observe only the selected supplied handlers and their actual decisions."""
    home = installed.home
    selection = _bytes(home / "selection.json")
    if (_selected(args) and _requested_selection(args) != selection
            or installed.release.preview != args.preview
            or (args.version and args.version != installed.release.version)
            or (args.record and Release.select(parse_json(_bytes(args.record).decode()),
                                              args.version, args.preview) != installed.release)):
        raise Refusal("Event check differs from the active release or selection. Inspect the project pin.")
    _check_monitor(checkout.root)
    _providers(installed, selection)
    selected = _git_selection(home / "selection.json")
    events = [name for name in EVENTS if name in selected.handlers]
    if not events or any(selected.handlers.values()):
        raise Refusal("No supplied-only Git selection. Observe each selected role with its owner.")
    if any(getattr(args, "expect_" + e.replace("-", "_"), None) for e in EVENTS if e not in events):
        raise Refusal("An expected decision refers to an unselected Git event.")
    if ("commit-msg" in events) != bool(args.message):
        raise Refusal("Supply --message exactly when commit-msg is selected.")
    message = _required_file(args.message) if args.message else None
    trusted = _required_file(args.record) if args.record else None
    profile = _required_file(args.profile) if args.profile else None
    settings = getattr(args, "codex_settings", None)
    binding = _settled(checkout, installed, codex_settings=settings)
    effective = parse_json(_bytes(checkout.profile).decode()).get("shared_executor")
    git_python = Path(effective["python"]) if effective else installed.python
    index = _git(checkout.root, "ls-files", "--stage", "-z")

    def check() -> dict:
        choice.check()
        choice.check_pin(choice.active)
        installed.check()
        if (_settled(checkout, installed, codex_settings=settings) != binding
                or _git(checkout.root, "ls-files", "--stage", "-z") != index
                or (message is not None and not same_file(message, read(args.message)))
                or (trusted and not same_file(trusted, read(args.record)))
                or (profile and not same_file(profile, read(args.profile)))):
            raise Refusal("Event inputs changed. Review the index, message and active selection before repeating both checks.")
        # Use this release's readers, including the original wheel's API.
        # Setup and unreadable inputs cannot qualify as project-rule outcomes.
        result = subprocess.run(
            [git_python, "-I", "-B", "-c", _GIT_DECISIONS, str(args.message or ""), canonical_json(events)],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=60, pass_fds=(installed.descriptor,),
        )
        if result.returncode or result.stderr:
            raise Refusal("Git setup or selected inputs could not be read. Check the method, templates, "
                          "staged documents and UTF-8 message before checking decisions.")
        expected = parse_json(result.stdout.decode())
        if not isinstance(expected, dict) or expected.keys() != set(events):
            raise Refusal("The selected provider did not report exactly the expected Git events.")
        return expected

    observations = {}
    outcomes = check()
    for event in events:
        command = ["git", "--no-optional-locks", "hook", "run", event]
        if event == "commit-msg":
            command.extend(["--", str(args.message)])
        result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
                                pass_fds=(installed.descriptor,))
        diagnostic = result.stderr.decode(errors="replace")
        sys.stderr.write(diagnostic)
        if check() != outcomes:
            raise Refusal("Event rule inputs changed. Review the selected inputs and repeat both checks.")
        outcome = outcomes[event]
        if (result.stdout or result.returncode != outcome["exit"]
                or result.stderr != outcome["diagnostic"].encode("utf-8")):
            raise Refusal(f"No confirmed {event} decision. Inspect the handler and repeat both event checks.")
        decision = outcome["decision"]
        expected = getattr(args, "expect_" + event.replace("-", "_"), None) or "passed"
        observations[event] = {"decision": decision, "expected": expected,
                               "matches": decision == expected, "exit": result.returncode}
    matches = all(row["matches"] for row in observations.values())
    print(canonical_json({"status": "observed" if matches else "unexpected decision",
                          "entry": _entry_identity(), "project": str(checkout.root),
                          "release": asdict(installed.release), "python": str(installed.python),
                          "git_python": str(git_python),
                          "events": observations, "binding": binding,
                          "index": digest(index), "message": identity(message),
                          "limits": "Fresh execution on these inputs only; no change to the release choice."}))
    return 0 if matches else 1


class _FullUpgrade:
    """Extend a normal switch with independently owned providers and a bound readback."""

    def __init__(self, args, checkout: Checkout, choice: _Choice, target: Installation, *,
                 local_plan: dict | None = None):
        from graphvon.inspection import upgrade_requirements

        self.args, self.checkout, self.target = args, checkout, target
        self.path = choice.initial.with_suffix(".upgrade")
        inspect_destination(self.path, "Project upgrade receipt")
        self.saved = read(self.path)
        self.requirements = upgrade_requirements(args.requirements)
        self.trees = {str(root): Checkout.discover(root, registrations=checkout.roots)
                      for root in checkout.roots}
        if (str(checkout.root) not in self.trees or len(self.trees) != len(checkout.roots)
                or any(tree.common != checkout.common or tree.configured or
                       _git(tree.root, "config", "--get-regexp", r"^hook\.", optional=True)
                       for tree in self.trees.values())):
            raise Refusal("Reconcile the effective Git slots and worktree registrations before upgrading.")
        self.direct = {}
        for path in args.direct_participant:
            data = parse_json(_bytes(path).decode())
            fields = {"root", "python", "bundle", "profile", "record"}
            if (not isinstance(data, dict) or set(data) != {"version", *fields}
                    or type(data["version"]) is not int or data["version"] != 1
                    or any(not isinstance(data[key], str) or not Path(data[key]).is_absolute()
                           or ".." in Path(data[key]).parts for key in fields)
                    or data["root"] not in self.trees or data["root"] == str(checkout.root)
                    or data["root"] in self.direct):
                raise Refusal("Identify each direct participant once with its registered root and absolute inputs.")
            self.direct[data["root"]] = data
        self.selection = _git_selection(target.home / "selection.json")
        self.exclusion = None
        self.pending_notice = False
        if (any(self.selection.handlers.values())
                or _method_only(self.selection) and "license" not in Journal(
                    checkout.root, checkout.git_dir, recover_release=True).entries):
            resume = bool(local_plan and local_plan["operation"] == "resume")
            local = Journal(checkout.root, checkout.git_dir, recover_release=resume)
            self.exclusion = _local_notice(checkout, self.selection, local, args.requirements)
            if self.exclusion and self.requirements != upgrade_requirements(args.requirements):
                raise Refusal("The upgrade requirements changed. Review a fresh projection.")
            self.pending_notice = bool(self.exclusion and resume and local.release_change)
        if self.exclusion and self.saved and local_plan is None:
            # Reconcile the actual retained Plan before any independent transfer.
            _settled(checkout, target, codex_settings=args.codex_settings, requirements=args.requirements)
        self.inputs = self._inputs()
        self.scope = {"version": 1, "root": _scope(checkout), "release": asdict(target.release),
                      "supply": target.seal, "python": str(target.python),
                      "worktrees": {name: _scope(tree) for name, tree in self.trees.items()},
                      "requirements": content_digest(self.requirements), "direct": content_digest(self.direct)}
        self.holds = {}
        # Only _switch supplies its actual, checked Transition.preview(). A
        # pending pin or a group receipt alone is never a local recovery plan.
        self.local_resume = ((choice, local_plan) if local_plan and local_plan["operation"] == "resume"
                             and local_plan.get("shared_pair", {}).get("handoff") == "retain" else None)
        if self.saved:
            if self.saved.mode != 0o600 or self.path.lstat().st_uid != os.geteuid():
                raise Refusal("Unconfirmed project upgrade receipt. Check its owner and permissions.")
            self.plan = _record(self.path.parent, self.path.name)
            if (set(self.plan) != {"scope", "push", "shared"} or self.plan["scope"] != self.scope
                    or self.plan["push"] and not args.push_owner and args.coordinated
                    or self.plan["shared"] and (str(args.target_shared_python) != self.plan["shared"]["target"]
                                                or args.coordinated and not args.shared_owner)):
                raise Refusal("Repeat the original full upgrade with the recorded target, roles and owners.")
            if self.plan["push"]:
                # A previous updater may have recorded an incompatible command.
                # Reject it before changing either the local or the shared roles.
                from graphvon.push_installation import require_target_launcher

                push = self.plan["push"]
                if (not isinstance(push, dict) or push.get("target") != str(self.target.python)
                        or push.get("git_directory") not in {str(tree.git_dir) for tree in self.trees.values()}):
                    raise Refusal("The retained pre-push plan no longer matches this installation.")
                if not self._supports_push_provider():
                    raise Refusal("The recorded pre-push target cannot accept the approved launcher. "
                                  "Keep both installations and the original receipt for recovery.")
                require_target_launcher(push)
        else:
            self.plan = {"scope": self.scope, "shared": self._shared(), "push": self._push()}
        self.before = self._inspect(pending_notice=True) if self.pending_notice else self._inspect()
        if self.exclusion and local_plan is None and self.before["notice"].get("target_checked") is not True:
            raise Refusal("Reconcile the retained target notice projection before changing any provider.")
        # Only a retained group receipt on the already active local target
        # may describe an intermediate withdrawal. It still needs the full
        # participant checks in transfer_shared_profiles before any write.
        self.resuming_group = bool(self.saved and self.plan["shared"] and choice.pending is None
                                   and choice.home(choice.active) == target.home)
        self._group_holds(self.before, resuming=self.resuming_group, starting=True)
        print(canonical_json({"action": "resume project upgrade" if self.saved else "project upgrade",
                              "target": asdict(target.release), "plan": self.plan, "held": self.holds,
                              "uv_tool": "review through uv" if args.tool_owner else "inspect only",
                              "before": self.before}), flush=True)
        if args.coordinated:
            self.require_group()
        if args.tool_owner and not args.coordinated:
            _global_tool(args, selected=target.release, recheck=self.check)

    def _group_holds(self, report: dict, *, resuming: bool = False, transferred: bool = False,
                     starting: bool = False) -> None:
        """Separate a known blocked Git group from post-activation event evidence."""
        scope = report.get("git_scope")
        if not isinstance(scope, dict) or "conflicts" not in scope:
            self.holds["shared"] = "Require a current Git scope and the selected release's inspection reader."
            return
        if not isinstance(scope["conflicts"], dict) or scope["conflicts"]:
            self.holds["git_slots"] = "Reconcile active conflicting Git commands before the project changes."
        if starting and self.local_resume:
            self._retained_group(report)
            return
        if resuming:
            # Only the recorded group writer distinguishes its in-flight
            # membership from a different selection. Do not start other changes first.
            return
        if ("worktrees" in report["pending"] or scope.get("shared_complete") is not True
                or scope.get("shared_state") not in ("absent", "present")):
            self.holds.setdefault("shared", "Restore the complete shared worktree inventory and repeat the preview.")
        elif scope["shared_state"] == "present":
            if scope.get("shared_member") is None or scope.get("shared_phase") != "installed":
                self.holds.setdefault("shared", "Reconcile the registered common Git consumers before switching.")
            elif scope["shared_member"] and (transferred or not self.plan["shared"]):
                if any(report["roles"].get(event, {}).get("matches_target") is not True for event in EVENTS):
                    self.holds.setdefault("shared", "Supply the target executor and review every selected Git consumer.")
        elif transferred:
            self.holds["shared"] = "The approved common pair is missing after transfer. Preserve the receipt."
        elif self.direct or self.args.target_shared_python:
            self.holds["shared"] = "Reconcile the requested common transfer with the missing shared selection."
        if transferred and scope.get("shared_member") is not True:
            self.holds.setdefault("shared", "Reconcile the active checkout with the approved Git group.")

    def _retained_group(self, report: dict) -> None:
        """Bind only a verified local resume to an installed, unchanged common executor."""
        from graphvon.adoption_state import checkout_identity
        from graphvon.transition import _shared_target

        choice, preview = self.local_resume
        tree, target = self.checkout, self.target
        common = preview["shared_pair"]
        scope = report["git_scope"]
        if (not choice.saved or not choice.receipt or choice.pending not in choice.pins
                or choice.active not in choice.pins
                or choice.pending == choice.active or choice.home(choice.pending) != target.home
                or choice.preparing or choice.staging or choice.retiring
                or scope.get("selected") != sorted(EVENTS) or scope.get("shared_state") != "present"
                or scope.get("shared_phase") != "installed" or scope.get("shared_member", False) is not None
                or scope.get("shared_complete") is not False or "worktrees" not in report["pending"]):
            raise Refusal("Reconcile the pending local pins, both selected events and the installed Git pair.")
        choice.check()
        choice.check_pin(choice.active)
        choice.check_pin(choice.pending)
        local = Journal(tree.root, tree.git_dir, recover_release=True)
        if (not tree.shared and not tree.configured
                and all(tree.slots[event] == tree.git_dir / "hooks" / event for event in EVENTS)):
            local.observe_private_hooks()
        pair = SharedPair(tree.common)
        pair.check_slots()
        entry = local.entries.get("profile")
        pending = local.release_change
        if (not pending or not entry or entry.owner != "graphvon" or entry.phase != "installed"
                or local.binding != preview["recovery"] or pending["plan"] != preview["previous_plan"]
                or not is_digest(pending["plan"]) or preview["status"] != "ready"
                or common["selected_here"] is not True or preview["git_pair"] is not True
                or common["worktrees"] != len(self.trees) or pair.phase != "installed"
                or any(preview.get(key) != value for key, value in pending["basis"].items())
                or not is_digest(common["worktrees_sha256"]) or not is_digest(preview["plan_id"])
                or content_digest(["release change", {k: v for k, v in preview.items()
                                                       if k not in {"status", "plan_id"}}]) != preview["plan_id"]
                or common["worktrees_sha256"] != pending["basis"]["material_consumers"]):
            raise Refusal("Restore the original local transition, its selected profile and all shared readers.")

        # The journal still holds the source profile, even if the new file
        # is already published. Reconstruct only its original two keys.
        # Transition._guard validates the live keys against those or the
        # attributable destination before returning this preview and on write.
        keys = pair.keys_for(local)
        previous = dict.fromkeys(keys, content_digest([checkout_identity(tree.root, tree.git_dir), asdict(entry)]))
        original = common["executor_sha256"]
        profile = parse_json(_bytes(tree.profile).decode())
        provider = profile.get("shared_executor", {}).get("python")
        if (not provider or profile.get("shared_git") != original
                or any(report["roles"].get(event, {}).get("provider") != provider
                       or report["roles"][event]["owner"] != "graphvon" for event in EVENTS)
                or pending["shared"] != {"members": previous, "inherited": False}
                or not keys <= pair.members.keys() or len({pair.members[k] for k in keys}) != 1
                or entry.dependencies.get("shared_git") != original
                or any(row.choice != original or row.release != common["manifest"] for row in pair.entries.values())):
            raise Refusal("Restore the original common reservation and both executable slots.")

        # Recovering a local writer never starts a new common transfer.
        # A different executor needs the existing owner-reviewed group plan.
        approved = self.plan["shared"]
        executor = self.args.target_shared_python
        if executor and self.args.coordinated and not self.args.shared_owner:
            raise Refusal("Confirm the recorded common executor with its worktree owners.")
        requested = _shared_target(tree, target.direct(), executor).git_identity() if executor else None
        if approved is not None:
            if (not self.saved or requested != approved["executor"] or approved["previous"] != original
                    or approved["original"] != provider
                    or self.direct.keys() - approved["members"].keys()):
                raise Refusal("Restore the reviewed transfer and its original and target shared executors.")
        elif common["manifest"] != preview["to"]["manifest"] or executor and requested != original:
            raise Refusal("The retained executor must match the target or have its original shared transfer receipt.")

        covered, selected = set(keys), {str(tree.root)}
        for name, neighbor in self.trees.items():
            if neighbor != tree:
                other = Journal(neighbor.root, neighbor.git_dir)
                if not pair.selected(other):
                    if read(neighbor.profile) or "profile" in other.entries:
                        raise Refusal("Reconcile the unconfirmed neighboring profile before local recovery.")
                    continue
                if covered & pair.keys_for(other):
                    raise Refusal("Duplicate shared Git participant. Reconcile the worktree inventory.")
                covered.update(pair.keys_for(other))
                selected.add(name)
                other.check_current()
            if approved is not None:
                installed, path = self._participant(neighbor)
                selection = Selection.load(path, None)
                if (selection.handlers != dict.fromkeys(EVENTS)
                        or approved["members"].get(name) != {
                            "seal": installed.seal, "selection": stamp(read(path)), "codex": selection.codex,
                            "pre_action": content_digest(selection.pre_action),
                            "profile": stamp(read(neighbor.profile)) if neighbor != tree else None}):
                    raise Refusal("The reviewed participant or its installation changed. Keep both local pins.")
        if (covered != pair.members.keys() or len(selected) != common["selections"]
                or approved is not None and selected != approved["members"].keys()
                or Checkout.registrations(tree.root) != tree.roots):
            raise Refusal("Restore the exact shared membership before resuming the local transfer.")
        local.check_current()
        pair.check_current()
        choice.check()

    def confirm_local(self, result: dict) -> None:
        """Require the ordinary linked reader again before activating the recovered pin."""
        if self.exclusion:
            self.check()
            confirmed = self._inspect()
            self._group_holds(confirmed)
            self.require_group()
            if confirmed["notice"].get("target_checked") is not True:
                raise Refusal("Verify the target selection and its notice scope before activating either pin.")
        if not self.local_resume:
            return
        _, preview = self.local_resume
        if result.get("shared_pair") != preview["shared_pair"]:
            raise Refusal("Shared consumers changed during recovery. Preserve the pending choice.")
        self.check()
        report = self._inspect()
        self._group_holds(report)
        self.require_group()
        if report["git_scope"].get("shared_member") is not True:
            raise Refusal("Confirm the recovered checkout selection before activating the target release.")

    def require_group(self) -> None:
        for key in ("shared", "git_slots"):
            if key in self.holds:
                raise Refusal(self.holds[key])

    def _inputs(self):
        return {str(path): stamp(_required_file(path)) for path in (
            *self.args.direct_participant,
            *(Path(data[key]) for data in self.direct.values() for key in ("record", "profile")),
            self.args.requirements, self.args.observations, self.args.codex_settings,
            self.args.record, self.args.profile, self.args.tool_wheel, self.target.home / "selection.json") if path}

    def _inspect(self, *, pending_notice: bool = False):
        from graphvon.inspection import upgrade_report

        report = upgrade_report(self.checkout.root, self.target.direct().runtime, self.target.bundle,
                                self.target.home / "selection.json", self.args.codex_settings,
                                self.requirements, self.args.observations, _entry_identity())
        if report["binding"] is None:
            raise Refusal("Project inputs changed during inspection. Repeat with settled inputs.")
        # The generic inspector cannot know whether this requested transfer
        # is compatible. Keep its evidence, but give one actionable next step.
        role = report["roles"].get("pre-push")
        if role and "pre-push" in self.holds and "pre-push" in report["pending"] and not role["matches_target"]:
            role["next"] = report["pending"]["pre-push"] = self.holds["pre-push"]
        if self.exclusion:
            state = report.get("notice", {}).get("state")
            if not (pending_notice and state == "unknown"):
                if (state != "not selected" or "license" in report["roles"] or "license" in report["pending"]):
                    raise Refusal("The notice evidence disagrees with the selected Plan. Review the original inventory.")
        return report

    def _supports_push_provider(self) -> bool:
        """Check the target's launcher protocol without running the selected provider."""
        from graphvon.push_installation import PUSH_LAUNCHER_VERSION

        runtime = self.target.direct().runtime
        providers = Bundle(self.target.bundle).providers(runtime)
        required = {"push_check.py", "push_installation.py"} | GIT_MODULES
        if not required <= providers.keys():
            return False
        module = runtime.package / "push_installation.py"
        data = module.read_bytes()
        if content_digest([digest(data), module.stat().st_mode]) != providers[module.name]:
            raise Refusal("The selected pre-push provider changed. Review the release again.")
        try:
            declarations = [node.value for node in ast.parse(data).body
                            if isinstance(node, ast.Assign) and len(node.targets) == 1
                            and isinstance(node.targets[0], ast.Name)
                            and node.targets[0].id == "PUSH_LAUNCHER_VERSION"]
        except (SyntaxError, ValueError) as error:
            raise Refusal("Cannot read the selected pre-push launcher protocol.") from error
        return (len(declarations) == 1 and isinstance(declarations[0], ast.Constant)
                and type(declarations[0].value) is int and declarations[0].value == PUSH_LAUNCHER_VERSION)

    def _push(self):
        from graphvon.push_installation import plan_transfer

        owners = [tree for tree in self.trees.values() if read(tree.git_dir / "graphvon/push-binding.json")]
        if not owners and not read(self.checkout.common / "hooks/pre-push"):
            return None
        if len(owners) != 1:
            self.holds["pre-push"] = "Have the hook owner resolve the common launcher and its single policy binding."
            return None
        owner, = owners
        try:
            plan = plan_transfer(owner.root, owner.git_dir, owner.common, self.target.python)
        except Refusal:
            self.holds["pre-push"] = "Restore the active owned pre-push launcher, binding and reviewed policy."
            return None
        if plan["python"] == plan["target"] and plan["launcher"] == plan["target_launcher"]:
            return None
        if not self._supports_push_provider():
            if self.args.push_owner:
                raise Refusal("This release cannot accept the pre-push launcher. To retain a separate sender, "
                              "verify its installation and repeat --full-upgrade with the same requirements "
                              "but omit --push-owner. Keep the sender available after the switch.")
            self.holds["pre-push"] = ("The target cannot accept this launcher. Keep the independent sender "
                                      "installed and verify its policy and both outcomes after switching.")
            return None
        if not self.args.push_owner:
            self.holds["pre-push"] = "Coordinate every worktree and repeat with --push-owner and --coordinated."
            return None
        return plan

    def _shared(self):
        from graphvon.transition import shared_upgrade_plan

        if self.local_resume:
            # _retained_group requires the verified executor already at
            # the target when no earlier transfer receipt exists.
            return None
        pair = SharedPair(self.checkout.common)
        if not pair.entries:
            return None
        python = self.args.target_shared_python
        if not python:
            return None
        if self.args.coordinated and not self.args.shared_owner:
            self.holds["shared"] = "Confirm all selected worktrees with --shared-owner and --coordinated."
            return None
        try:
            plan = shared_upgrade_plan(self.checkout, self.trees, self.target.direct(), python,
                                       self._participant, self.args.codex_settings)
            if plan and self.direct.keys() - plan["members"].keys():
                raise Refusal("The supplied direct participant is outside the confirmed shared membership.")
            return plan
        except Refusal as error:
            self.holds["shared"] = str(error)
            return None

    def _participant(self, tree: Checkout) -> tuple[Installation, Path]:
        if tree == self.checkout:
            return self.target, self.target.home / "selection.json"
        initial = self.path.parent / _scope(tree)
        choice = _Choice.load(initial)
        if choice.pending or choice.preparing or choice.staging or choice.retiring or read(initial.with_suffix(".upgrade")):
            raise Refusal("Resolve the selected neighbor's pending installation before changing common hooks.")
        home = choice.home(choice.active)
        if data := self.direct.get(str(tree.root)):
            if choice.saved or read(home / "pin.json"):
                raise Refusal("A direct participant has a checkout pin. Review its recorded selection instead.")
            record = _required_file(Path(data["record"]))
            publication = parse_json(record.data.decode())
            release = Release.select(publication, *_identity(publication))
            selection = Path(data["profile"])
            installed = Installation(initial, release, "", -1, {"bundle": data["bundle"], "python": data["python"]})
            observed = installed.observation(selection)
            if not self.saved:
                _adoption_binding(tree, Bundle(installed.bundle), _git_selection(selection),
                                  codex_settings=self.args.codex_settings, python=installed.python)
            choice.check()
            return replace(installed, seal=content_digest([observed, stamp(record)])), selection
        if not read(home / "pin.json"):
            raise Refusal("Recover the neighbor's pin or supply --direct-participant with its original verified inputs.")
        choice.check_pin(choice.active)
        installed = _pinned(home, -1)
        installed.check()
        _providers(installed, _bytes(home / "selection.json"))
        choice.check()
        return installed, home / "selection.json"

    def check(self):
        _current(self.checkout, self.scope["root"])
        if (self.inputs != self._inputs() or not same_file(self.saved, read(self.path))
                or any(_scope(tree) != self.scope["worktrees"][name] for name, tree in self.trees.items())):
            raise Refusal("Project upgrade inputs changed. Keep all providers and review a fresh plan.")
        if self.exclusion:
            local = Journal(self.checkout.root, self.checkout.git_dir, recover_release=self.pending_notice)
            if _local_notice(self.checkout, self.selection, local, self.args.requirements) != self.exclusion:
                raise Refusal("The project notice slot or requirements changed. Keep both supplies.")
        if self.exclusion and _method_only(self.selection):
            _method_controls(self.checkout, self.args.codex_settings)
        self.target.check()

    def recheck(self):
        self.check()
        report = self._inspect(pending_notice=True) if self.pending_notice else self._inspect()
        if (report != self.before or (not self.saved and (
                self.plan["push"] != self._push() or self.plan["shared"] != self._shared()))):
            raise Refusal("Project roles, providers or participants changed. Review a fresh upgrade plan.")
        # _shared() can return None both when no transfer is needed and when
        # verification just failed. Equality of the plans cannot distinguish this.
        self._group_holds(report, resuming=self.resuming_group, starting=True)
        self.require_group()

    def reserve(self):
        self.check()
        self.require_group()
        if not self.saved and (self.plan["push"] or self.plan["shared"]):
            data = {**self.plan, "sha256": content_digest(self.plan)}
            self.saved = _change(self.path, None, File(canonical_json(data).encode(), 0o600),
                                 location="Project upgrade receipt", recheck=self.check)

    def management_plan(self, *, fresh: bool) -> dict:
        """Keep the native receipt intact. A disposable preview can recreate the initiating supply."""
        providers = parse_json(canonical_json(self.plan))
        del providers["scope"]["supply"]
        if fresh and providers["shared"]:
            member = providers["shared"]["members"][str(self.checkout.root)]
            del member["seal"]
            del member["selection"]
        return {"providers": providers, "held": self.holds}

    def reconcile(self, choice: _Choice) -> int:
        if self.saved or self.plan["push"] or self.plan["shared"]:
            payload = None
            if getattr(self.args, "_management", None) is not None:
                release = asdict(self.target.release)
                python = str(self.target.python)
                shared = self.args.shared_python
                payload = {"action": "reconcile", "source": release, "target": release,
                           "entry": _entry_identity(), "keep": [str(self.target.home)], "plan": None,
                           "executors": {"source": python, "target": python, "transition": None,
                                         "shared": str(shared) if shared else None},
                           **self.management_plan(fresh=False)}
                if self.saved and self.resuming_group:
                    payload["resume_receipt"] = stamp(self.saved)
            if not _confirm_switch(self.args, "upgrade", payload):
                return int(self.args.coordinated)
            with writer(self.checkout.git_dir):
                choice.check()
                self.recheck()
                _before_write(self.args, "upgrade")
                self.reserve()
        return self.finish(choice)

    def finish(self, choice: _Choice) -> int:
        from graphvon.push_installation import transfer
        from graphvon.transition import transfer_shared_profiles

        def current():
            self.check()
            choice.check()
            choice.check_pin(choice.active)
            if choice.pending or choice.home(choice.active) != self.target.home:
                raise Refusal("Reconcile the pending local release before changing independent providers.")

        current()
        if self.args.coordinated:
            self.require_group()
        if self.plan["shared"]:
            if getattr(self.args, "_management", None) is not None:
                # The native group writer acquires its own locks for each participant.
                with writer(self.checkout.common):
                    current()
                    _before_write(self.args, "shared")
            transfer_shared_profiles(self.checkout, self.trees, self.target.direct(), self.plan["shared"],
                                     self._participant, self.args.codex_settings, current)
            current()
            self._group_holds(self._inspect(), transferred=True)
            self.require_group()
        if self.plan["push"]:
            with writer(self.checkout.common):
                _before_write(self.args, "push")
                transfer(self.checkout.common, self.plan["push"], recheck=current)
        if self.args.tool_owner and self.args.coordinated:
            current()
            if _global_tool(self.args, selected=self.target.release, recheck=current):
                self.holds["uv_tool"] = "Review the unchanged global command with its owner."
        with writer(self.checkout.git_dir):
            current()
            _settled(self.checkout, self.target, codex_settings=self.args.codex_settings,
                     requirements=self.args.requirements if self.exclusion or any(self.selection.handlers.values())
                     else None)
            result = self._inspect()
            if self.exclusion and result["notice"].get("target_checked") is not True:
                raise Refusal("Verify the completed local notice projection before releasing the upgrade receipt.")
            if self.args.coordinated:
                self._group_holds(result, transferred=bool(self.plan["shared"]))
                self.require_group()
            current()
            if self.saved:
                management = getattr(self.args, "_management", None)
                if management is not None and self.plan["shared"]:
                    # Keep the native recovery record until the group has durably acknowledged the handoff.
                    management.publish_pair()
                    current()
                self.saved = _change(self.path, self.saved, None, location="Project upgrade receipt", recheck=current)
        if self.holds:
            result.update(complete=False, status="upgrade pending")
        if getattr(self.args, "_management", None) is not None:
            result["version"] = self.target.release.version
        print(canonical_json({**result, "release": asdict(self.target.release), "python": str(self.target.python),
                              "held": self.holds, "entry": _entry_identity()}))
        return 0 if result["complete"] else 1


def _switch_target(args, choice: _Choice, active: Release) -> tuple[Release, dict | None, File | None]:
    """Resolve one offer, including before an unpinned installation has a reference."""
    cached = None
    if args.version:
        for name in {"initial", *choice.pins}:
            previous = active if name == choice.active else _pinned(choice.home(name), -1).release
            if previous.version == args.version and previous.preview == args.preview:
                cached = previous
    if args.record:
        trusted = _required_file(args.record)
        record = parse_json(trusted.data.decode())
        return Release.select(record, args.version, args.preview), record, trusted
    if cached:
        return cached, None, None
    record, row = _lookup(args, active.version)
    if row is not None and Release.select(row, active.version, row["prerelease"]) != active:
        raise Refusal("The published identity of the active release changed. Reconcile it before switching.")
    return Release.select(record, args.version, args.preview), record, None


def _check_migration(checkout: Checkout, source: Installation, target: Release, selection: Selection,
                     *, pending: bool = False) -> Release | None:
    """Check the entire path and identify the published origin of a forward migration."""
    path = _migration_path(source.release.version, target.version)
    if not path:
        return None
    published = _DIRECT.get(target.version)
    if (target.version in _PREPARATION_EDITIONS and published is not None
            and published.archive is not None and published.archive != target.archive_sha256):
        raise Refusal("Target archive differs from the reviewed publication. Restore the trusted target record.")
    reverse = _ordered_reverse(source.release.version, target.version)
    prior, client = (target, source.release) if reverse else (source.release, target)
    if (not _ordered_channel(client.version, client.preview)
            or prior.preview is not _DIRECT[prior.version].preview
            or (source.release.version in _DIRECT and not _published_supply(source.release, Bundle(source.bundle)))):
        raise Refusal("Restore the published original kit and select the ordered migration client.")
    journal = Journal(checkout.root, checkout.git_dir, recover_release=True)
    if journal.legacy:
        raise Refusal("Recover the original version 2 installation before migration.")
    method = journal.entries.get("method")
    if (pending and journal.release_change is None and method
            and (method.version, method.revision) == (target.version, target.revision)):
        # The journal can settle before the choice does. Never transform
        # a published destination twice. The client verifies the real files.
        path[-1].validate(journal.entries, selection)
    else:
        _migrate(path, journal.entries, selection)
    journal.check_current()
    return None if reverse else source.release


class _ProjectHookConflict(Refusal):
    """A full upgrade cannot retain a project hook on the selected Git route."""


def _handler_requirements(args, checkout: Checkout, selected: Selection) -> Path | None:
    """A narrow switch cannot promote a local handler to a verified project alternative."""
    if _method_only(selected):
        local = Journal(checkout.root, checkout.git_dir, recover_release=True)
        if "method" not in local.entries:
            raise Refusal("Missing original method in the adoption journal. Preserve all files and "
                          "restore this checkout's accepted installation record before switching.")
        local.check_current()
        if "license" not in local.entries:
            if (not getattr(args, "full_upgrade", False) or not args.requirements
                    or getattr(args, "shared_python", None) or getattr(args, "target_shared_python", None)):
                raise Refusal("Keep the project method. Verify the original installation and its notice "
                              "with --full-upgrade --requirements before any pinned transfer.")
            # _switch binds the notice and inventory on the current journal
            # even during recovery. _takeover does so in _settled on the
            # original installation before creating any directory.
            return args.requirements
    if not any(selected.handlers.values()):
        return None
    if not getattr(args, "full_upgrade", False) or not args.requirements:
        raise Refusal("Retain project handlers. Use a reviewed local --full-upgrade with --requirements.")
    if checkout.configured:
        raise _ProjectHookConflict("Cannot retain project handlers with core.hooksPath configured.")
    if checkout.shared:
        raise _ProjectHookConflict("Cannot retain project handlers in Git slots shared across worktrees.")
    if getattr(args, "shared_python", None):
        raise _ProjectHookConflict("Project handlers cannot use the shared executor selected by --shared-python.")
    return args.requirements


def _verify_project_handlers(checkout: Checkout, selected: Selection, requirements: Path,
                             target: Installation) -> None:
    from graphvon.inspection import project_hook_binding, upgrade_requirements

    required = upgrade_requirements(requirements)
    manifest = Bundle(target.bundle).sha
    for event, spec in selected.handlers.items():
        if spec is None:
            continue
        expected = project_hook_binding(checkout, selected, event, manifest)
        accepted = required["alternatives"].get(event)
        if event not in required["roles"] or not accepted or accepted["binding"] != expected:
            raise Refusal(f"Keep the project {event} unchanged. Review its target binding {expected} "
                          "and supply the current decision with --requirements.")


def _switch(args, checkout: Checkout, choice: _Choice, initial_fd: int, *,
            reference: bytes | None = None,
            direct_basis: str | None = None,
            offer: tuple[Release, dict | None, File | None] | None = None) -> int:
    """Lock the original directory first in either direction, then additional supplies by version."""
    active = choice.active
    original = choice.initial
    current = choice.home(active)
    settings_path = getattr(args, "codex_settings", None)
    settings = _required_file(settings_path) if settings_path else None
    shared_python = getattr(args, "shared_python", None)
    shared_bundle = getattr(args, "shared_bundle", None)
    if shared_python is None and (profile_data := read(checkout.profile)):
        shared = parse_json(profile_data.data.decode()).get("shared_executor")
        if shared:
            shared_python = Path(shared["python"])
    full = getattr(args, "full_upgrade", False)
    managed = getattr(args, "_management", None) is not None
    handoff = bool(settings_path or shared_python or checkout.shared or full)

    def controls():
        _switch_controls(checkout, original, initial_fd, handoff=handoff)
        if reference is not None and os.getxattr(initial_fd, PREPARATION) != reference:
            raise Refusal("Original manual preparation changed. Preserve both supplies and review the reference.")

    material_switch = None

    def transition(source, target, plan=None, *, phase=None):
        if requirements and not same_file(requirement_file, read(requirements)):
            raise Refusal("Project handler requirements changed. Reconcile the approved selection.")
        if settings is not None and not same_file(settings, read(settings_path)):
            raise Refusal("Reviewed client inventory changed. Preview the handoff again.")
        return _transition(source, target, plan, codex_settings=settings_path,
                           shared_python=shared_python, shared_bundle=shared_bundle, phase=phase,
                           requirements=requirements,
                           **({"material_switch": material_switch} if material_switch else {}))

    controls()
    choice.check_pin("initial")
    first = _pinned(original, initial_fd)
    profile = _required_file(args.profile) if args.profile else None
    with ExitStack() as inspection:
        fd = initial_fd if current == original else _hold(current, inspection, exclusive=True)
        choice.check_pin(active)
        retained, _, _ = _supply(current, fd, switching=True)
        pin = _pin_identity(current)
        source_pin = _required_file(current / "pin.json")
        selection = _bytes(current / "selection.json")
        if _selected(args) and selection != _requested_selection(args):
            raise Refusal("Different project selection. Omit --git and --profile to keep the recorded choice.")
        selected = _git_selection(current / "selection.json")
        requirements = _handler_requirements(args, checkout, selected)
        requirement_file = _required_file(requirements) if requirements else None
        expected_notice = (_local_notice(checkout, selected, Journal(checkout.root, checkout.git_dir,
                                                                    recover_release=True), requirements)
                           if requirements else None)
        if ((shared_python or getattr(args, "target_shared_python", None))
                and selected.handlers != dict.fromkeys(EVENTS)):
            raise Refusal("A shared handoff must retain exactly the supplied common pair.")
        kept = _preserved_slots(checkout, selected)
        _providers(retained, selection)
        recovering = full and read(original.with_suffix(".upgrade")) is not None
        if (choice.pending is None or choice.preparing) and not recovering:
            _settled(checkout, retained, codex_settings=settings_path, requirements=requirements)
        release, record, trusted = offer or _switch_target(args, choice, retained.release)
        _check_selection_reader(selected, retained.release.version)
        _check_selection_reader(selected, release.version)
        if trusted and not same_file(trusted, read(args.record)):
            raise Refusal("Release record changed. Check the verified target and repeat the preview.")
        key = "initial" if release.version == first.release.version else release.version
        requested = choice.pending or choice.preparing or (choice.staging and choice.staging["release"]["version"])
        if requested and key != requested:
            raise Refusal("Finish the pending --switch with its original target and record before returning.")
        if recovering and not choice.pending and key != active:
            raise Refusal("Finish the recorded project upgrade with the same target before switching again.")
        origin = _check_migration(checkout, retained, release, selected, pending=choice.pending is not None)
        live_release = key != "initial" and _live_preparation_release(origin, release, trusted)
        preparing_from = None
        if (live_release and origin is not None and origin.preview and not release.preview
                and active == origin.version and active in choice.pins
                and active in _PREPARATION_EDITIONS and key in _PREPARATION_EDITIONS
                and current.parent == choice.folder and retained.manual is None
                and key not in choice.pins and not choice.preparing and choice.staging is None):
            # The actual source is locked, published and checked against the
            # active pin. Detect real users before creating even a null marker.
            preparing_from = current
            _unused(checkout, choice.home(key), settings_path, preparing_from=preparing_from)
        if key == active:
            if requirements and selected.handlers and release == retained.release:
                _verify_project_handlers(checkout, selected, requirements, retained)
            if release != retained.release:
                raise Refusal("Conflicting identity for the current release. Keep the verified pin.")
            if recovering:
                # A group transfer may temporarily have no local profile.
                # Reconcile the recorded participants before ordinary verification.
                upgrade = _FullUpgrade(args, checkout, choice, retained)
                return upgrade.reconcile(choice)
            with writer(checkout.git_dir):
                controls()
                choice.check()
                if (_supply(current, fd)[0] != retained or not same_file(source_pin, read(current / "pin.json"))
                        or (trusted and not same_file(trusted, read(args.record)))
                        or (profile and not same_file(profile, read(args.profile)))):
                    raise Refusal("Inputs changed. Check the retained selection again.")
                if full and args.target_shared_python:
                    # A successful transfer may have removed its receipt before
                    # the caller received the reply. Only the exact target can
                    # supersede the original executor arguments on a retry.
                    active_profile = parse_json(_bytes(checkout.profile).decode())
                    shared = active_profile.get("shared_executor")
                    if shared and shared.get("python") == str(args.target_shared_python):
                        from graphvon.transition import _shared_target

                        executor = _shared_target(checkout, retained.direct(), args.target_shared_python)
                        if shared != executor.locations() or active_profile.get("shared_git") != executor.git_identity():
                            raise Refusal("Reconcile the active shared provider with the reviewed target.")
                        shared_python, shared_bundle = args.target_shared_python, retained.bundle
                if _returned_consumers(checkout, Bundle(retained.bundle)):
                    _verify_return(checkout, choice, retained, initial_fd, codex_settings=settings_path,
                                   shared_python=shared_python, shared_bundle=shared_bundle)
                else:
                    if shared_python:
                        installations = (retained.direct(),)
                        peer = None
                        pair = SharedPair(checkout.common)
                        if pair.entries and not shared_bundle:
                            # The other side of the switch can still supply
                            # the executor. Its version only locates a pin.
                            version = pair.entries[EVENTS[0]].version
                            owner = "initial" if version == first.release.version else version
                            if owner != active and owner in choice.pins:
                                home = choice.home(owner)
                                held = initial_fd if owner == "initial" else _hold(home, inspection, exclusive=False)
                                choice.check_pin(owner)
                                peer, _, _ = _supply(home, held, switching=True)
                                _providers(peer, selection)
                                installations += (peer.direct(),)
                        current_pair = _SharedTransfer(checkout, Journal(checkout.root, checkout.git_dir),
                                                       installations, shared_python, shared_bundle)
                    _verify_switch(checkout, retained, codex_settings=settings_path, shared_python=shared_python,
                                   requirements=requirements)
                    if shared_python:
                        current_pair.check()
                        if peer:
                            choice.check_pin(owner)
                            peer.check()
                        choice.check()
            if full:
                upgrade = _FullUpgrade(args, checkout, choice, retained)
                return upgrade.reconcile(choice)
            print(canonical_json({"status": "current", "entry": _entry_identity(),
                                  "project": str(checkout.root), "release": asdict(release),
                                  **({"version": release.version} if managed else {}),
                                  "python": str(retained.python), "events": "not observed"}))
            return 0

    destination = choice.home(key)
    prior_stage = choice.staging
    live = None

    def discard(pending: Preparation) -> None:
        nonlocal choice
        # A published receipt owns the preparation even if interrupted
        # before detaching this callback.
        current_choice = _Choice.load(original)
        if current_choice.preparing or current_choice.pending:
            return
        choice.check()
        controls()
        if pending.live:
            pending.live.check()
        elif list(_directory(destination)) != choice.staging["directory"]:
            raise Refusal("Preparation directory was replaced. Preserve it and consult its owner.")
        if preparing_from is not None:
            # Only discard this attempt's fresh preparation while the same
            # active sibling is still locked. Retirement never gets this exception.
            choice.check_pin(active)
            if (_supply(current, source.descriptor)[0] != source
                    or not same_file(source_pin, read(current / "pin.json"))):
                raise Refusal("Active installation changed. Preserve the preparation and check both releases.")
        _unused(checkout, destination, settings_path, preparing_from=preparing_from)
        if (_marker(pending.descriptor) is not None
                or any((file := read(path)) and _consumer_reference(file.data, destination, preparing_from)
                       for path in checkout.slots.values())):
            raise Refusal("The preparation may be in use. Keep it and reconcile its consumers.")
        pending.check()
        if pending.seal is None and pending.cleanup_seal is None and any(destination.iterdir()):
            print("Unconfirmed preparation retained with all nested contents. Retry the same target "
                  "with its trusted archive; preserve any unsealed venv for owner inspection.", file=sys.stderr)
            return
        # Only a verified inventory or an observed empty directory can
        # authorize removal. Never reconstruct a seal from unknown survivors.
        evidence = pending.seal or _seal(destination, partial=True)
        if pending.seal is None and (pending.cleanup_seal != evidence
                                     and (pending.cleanup_seal is not None or any(destination.iterdir()))):
            raise Refusal("Unconfirmed preparation contents retained. Preserve the changed inventory.")
        if pending.live:
            pending.live.clear(pending)
            if pending.live.borrowed or prior_stage is not None:
                # Preserve the original null/null marker and manual reference.
                choice.check()
                return
            if choice.saved or choice.receipt:
                choice = choice.stage(None)
            else:
                choice.check()
                _prune(choice.folder, pending.live.outer)
                if choice.folder.exists() or choice.folder.is_symlink():
                    raise Refusal("Unconfirmed contents after live preparation. Preserve the original directory.")
                choice = replace(choice, staging=None)
            return
        if "discard" not in choice.staging:
            choice = choice.stage({**choice.staging, "discard": evidence})
        elif choice.staging["discard"] != evidence:
            raise Refusal("Preparation changed during cleanup. Preserve its remaining contents.")
        pending.discard()
        choice = choice.discarded()

    if choice.staging and "discard" in choice.staging:
        if managed:
            raise Refusal("Finish the earlier preparation cleanup with its owner before a managed switch.")
        staged = choice.staging
        if (choice.preparing or choice.pending or key == "initial" or key in choice.pins
                or staged["source"] != pin or staged["release"] != asdict(release)):
            raise Refusal("Unfinished preparation cleanup. Repeat the original release request.")
        if destination.exists() or destination.is_symlink():
            if list(_directory(destination)) != staged["directory"]:
                raise Refusal("Preparation directory was replaced. Preserve it and consult its owner.")
            with ExitStack() as recovery:
                held = _hold(destination, recovery, exclusive=True)
                discard(Preparation(destination, held, staged["seal"], staged["discard"]))
        else:
            # The prior discard succeeded. Never repeat the removal.
            choice = choice.discarded()

    if key != "initial" and key not in choice.pins:
        if not choice.preparing:
            _preparation_storage(destination, live_release=live_release)
        print(canonical_json({"preparation": {
            "owner_uid": os.geteuid(), "directory": str(destination),
            "lifetime": "Temporary until approved. Keep interrupted work for the same --switch. "
                        "An approved pin stays available for return.",
        }}), flush=True)
    with ExitStack() as handles, ExitStack() as cleanup:
        if choice.receipt is None and choice.staging is None:
            choice.folder.mkdir(mode=0o700)
            cleanup.callback(_prune, choice.folder, choice.folder.lstat())
        folder = _directory(choice.folder)
        fresh = key != "initial" and key not in choice.pins and not choice.preparing
        observed = None
        borrowed = False
        # A null creation proof never authorizes re-entry by itself.
        untouched = {"scope": choice.scope, "source": pin, "release": asdict(release),
                     "directory": None, "seal": None}
        if fresh:
            if choice.staging is None:
                choice = choice.stage({"source": pin, "release": asdict(release),
                                       "directory": None, "seal": None})
                # After this point only the recorded cleanup can release the folder.
                cleanup.pop_all()
            elif (choice.staging["source"] != pin or choice.staging["release"] != asdict(release)):
                raise Refusal("Conflicting unfinished preparation. Repeat the original release request.")
            if choice.staging["directory"] is None:
                borrowed = destination.exists() or destination.is_symlink()
                if borrowed:
                    if (not live_release or prior_stage != untouched or destination.is_symlink()
                            or choice.pending or choice.preparing or choice.saved or choice.receipt
                            or choice.active != "initial" or choice.pins or read(original.with_suffix(".upgrade"))
                            or not destination.is_dir() or _directory(destination)[2] is not None):
                        raise Refusal("Unconfirmed preparation directory. Preserve the unknown contents with their owner.")
                else:
                    destination.mkdir(mode=0o700)
                observed = destination.lstat()
                directory = _directory(destination)
                if directory[2] is None:
                    if not live_release or choice.staging != untouched:
                        raise Refusal("Preparation recovery requires directory creation identity on this filesystem.")
                else:
                    if borrowed:
                        raise Refusal("Unconfirmed preparation directory. Preserve the existing directory.")
                    choice = choice.stage({**choice.staging, "directory": list(directory)})
                    observed = None
            elif not destination.exists() and not destination.is_symlink():
                raise Refusal("Preparation directory missing without cleanup evidence. Restore the original directory.")
            elif list(_directory(destination)) != choice.staging["directory"]:
                raise Refusal("Preparation directory was replaced. Preserve it and restore the original directory.")
        descriptors = {"initial": initial_fd}
        for name in sorted({active, key} - {"initial"}):
            descriptors[name] = _hold(choice.home(name), handles, exclusive=True)
        source = replace(retained, descriptor=descriptors[active])
        if observed is not None:
            parent = _hold(choice.folder, handles, exclusive=True)
            child = descriptors[key]
            if (_directory(choice.folder) != folder or _directory(destination)[2] is not None
                    or _directory(choice.folder)[2] is not None or observed.st_dev != os.fstat(parent).st_dev
                    or choice.staging != untouched):
                raise Refusal("Unconfirmed preparation directory. Restore the exact original storage.")
            live = _LivePreparation(destination, parent, child, os.fstat(parent), observed,
                                    os.getxattr(parent, PREPARATION), borrowed)

            direct_record = _required_file(args.from_record) if reference is not None else None

            def verify_empty() -> None:
                controls()
                choice.check()
                live.check(empty=True)
                if (_pin_identity(current) != pin or _supply(current, source.descriptor)[0] != source
                        or not same_file(source_pin, read(current / "pin.json"))
                        or borrowed and source.manual and reference is None
                        or direct_record and (not same_file(direct_record, read(args.from_record))
                                              or Release.select(parse_json(direct_record.data.decode()),
                                                                source.release.version,
                                                                source.release.preview) != source.release)
                        or not same_file(trusted, read(args.record))
                        or _bytes(current / "selection.json") != selection
                        or (profile and not same_file(profile, read(args.profile)))
                        or (settings and not same_file(settings, read(settings_path)))
                        or (requirement_file and not same_file(requirement_file, read(requirements)))
                        or _preserved_slots(checkout, selected) != kept
                        or (borrowed and (os.listdir(parent) != [key]
                                          or os.listxattr(parent) != [PREPARATION]))):
                    raise Refusal("Unconfirmed preparation directory. Reconcile the original selection and release.")
                _unused(checkout, destination, settings_path, preparing_from=preparing_from)
                choice.check()
                live.check(empty=True)

            verify_empty()
            if borrowed:
                if managed:
                    raise Refusal("Review the existing empty preparation with its owner in the original checkout.")
                print(canonical_json({"action": "review existing empty preparation", "project": str(checkout.root),
                                      "scope": choice.scope, "path": str(destination), "source": pin,
                                      "selection": digest(selection), "release": asdict(release),
                                      "marker": digest(live.marker), "owner_uid": observed.st_uid,
                                      "owner_gid": observed.st_gid, "mode": stat.S_IMODE(observed.st_mode),
                                      "device": observed.st_dev, "inode": observed.st_ino,
                                      "ctime_ns": observed.st_ctime_ns,
                                      "condition": "Keep other writers and consumers paused. Permit use of this "
                                                   "open empty directory only for this attempt. A declined plan "
                                                   "keeps the directory. Approving the subsequent installation "
                                                   "accepts its normal lifecycle including separate retirement."}),
                      flush=True)
                try:
                    accepted = input("Confirm the owner's decision. Type use empty preparation to continue: ")
                except EOFError:
                    accepted = ""
                print(flush=True)
                if accepted != "use empty preparation":
                    raise Refusal("Unconfirmed preparation directory. Leave it untouched for its owner.")
                verify_empty()
        if fresh:
            pending = Preparation(destination, descriptors[key], choice.staging["seal"], live=live)
            cleanup.callback(discard, pending)
            pending.check()
            if live:
                # No resumable claim can be derived from an inode or a
                # mutable timestamp. Never load an earlier unsealed tree.
                target = _prepare(args, pending, record, selection, _cache(checkout, original.parent))
            elif pending.seal is None:
                controls()

                def checkpoint(seal: str) -> None:
                    nonlocal choice
                    choice.check()
                    controls()
                    choice = choice.stage({**choice.staging, "seal": seal})

                def record_selection(file: File, published: bool) -> None:
                    nonlocal choice
                    controls()
                    proof = [file.birth or file.stamp, file.stamp if published else None]
                    choice = choice.stage({**choice.staging, "selection": proof})

                target = _prepare(args, pending, record, selection, _cache(checkout, original.parent),
                                  resume=True, checkpoint=checkpoint, proof=choice.staging.get("selection"),
                                  record_selection=record_selection)
            else:
                target = Installation(destination, release, pending.seal, pending.descriptor)
            target_pin = None
        elif choice.preparing and not choice.pending and read(destination / "pin.json") is None:
            if _directory(destination)[2] is None:
                raise Refusal("Unconfirmed preparation directory. No target pin survived. "
                              "Preserve all contents for an independent owner review.")
            # The approved preparation survived, but pin creation never started.
            # Never discard a directory inherited from an earlier process.
            pending = Preparation(destination, descriptors[key], _seal(destination))
            target = Installation(destination, release, pending.seal, pending.descriptor)
            target_pin = None
        else:
            target, _, target_pin = _supply(destination, descriptors[key], switching=True)
            if target.release != release:
                raise Refusal("Conflicting target identity. Reconcile the retained release with the trusted record.")

        supply = content_digest([pin, asdict(release), target.seal])
        if choice.preparing and choice.supply != supply:
            raise Refusal("Preparation changed. Restore the approved release, selection and installation.")
        if choice.preparing and choice.staging:
            if (live_release and choice.staging == untouched and target_pin is not None
                    and _directory(destination)[2] is None):
                # The response can be lost after publishing the complete
                # pin but before releasing the null preparation marker.
                _pin_identity(destination)
                _providers(target, selection)
                if not same_file(trusted, read(args.record)):
                    raise Refusal("Release record changed. Keep the approved pin and restore its trusted record.")
            elif (choice.staging["source"] != pin or choice.staging["release"] != asdict(release)
                    or choice.staging["seal"] != target.seal
                    or choice.staging["directory"] != list(_directory(destination))):
                raise Refusal("Approved preparation differs from its creation record. Preserve both records.")
            if not managed:
                choice = choice.stage(None)

        def check_supplies() -> Preparation | None:
            if _preserved_slots(checkout, selected) != kept:
                raise Refusal("Independent Git slots changed. Review this exact switch again.")
            if requirements and not same_file(requirement_file, read(requirements)):
                raise Refusal("The independent requirements changed. Reconcile the original inventory.")
            if settings is not None and not same_file(settings, read(settings_path)):
                raise Refusal("The reviewed client inventory changed. Repeat the handoff preview.")
            choice.check()
            controls()
            choice.check_pin("initial")
            if (_directory(choice.folder) != folder or not same_file(source_pin, read(current / "pin.json"))
                    or not same_file(target_pin, read(destination / "pin.json"))
                    or (trusted and not same_file(trusted, read(args.record)))
                    or (profile and not same_file(profile, read(args.profile)))):
                raise Refusal("Switch inputs changed. Preserve the selection and review a new preview.")
            for name, installation in ((active, source), (key, target)):
                if name == key and target_pin is None:
                    pending.check()
                    if _marker(target.descriptor) is not None:
                        raise Refusal("Unexpected retirement marker. Preserve the preparation.")
                else:
                    choice.check_pin(name)
                    if _supply(installation.home, installation.descriptor)[0] != installation:
                        raise Refusal("Installation changed. Restore the approved release and review again.")
                _providers(installation, selection)
            if live is not None and target_pin is None:
                if pending.live is not live:
                    raise Refusal("The original open preparation is no longer held.")
                return pending
            return None

        def check() -> None:
            check_supplies()
            if requirements:
                local = Journal(checkout.root, checkout.git_dir, recover_release=True)
                if _local_notice(checkout, selected, local, requirements) != expected_notice:
                    raise Refusal("The approved notice or local decisions changed during the handoff.")

        check()
        if expected_notice and _method_only(selected):
            # The installed console can re-enter as __main__. Use exactly
            # the same canonical class that the in-process reader imports.
            from graphvon.obtain import _MaterialSwitch as MaterialSwitch

            if Path(sys.modules[MaterialSwitch.__module__].__file__).resolve() != Path(__file__).resolve():
                raise Refusal("Use the same verified Graphvon installation for the entry and its material reader.")
            material_switch = MaterialSwitch(checkout, initial_fd, active, key, source, target, requirements,
                                             settings_path, expected_notice, check_supplies)
        plan = transition(source, target)
        if plan["status"] == "unchanged" and choice.pending == key:
            _settled(checkout, target, codex_settings=settings_path, requirements=requirements)
            action = "confirm the already published release"
        elif plan["status"] == "ready" and (plan["operation"] == "apply" or choice.pending == key):
            if plan["operation"] == "apply":
                _settled(checkout, source, codex_settings=settings_path, requirements=requirements)
            action = plan["operation"]
        else:
            raise Refusal("The release journal differs from the pins. Restore the original switch inputs.")
        if choice.preparing:
            action = "finish interrupted preparation"
        original_kit, destination_kit = plan["from"]["manifest"], plan["to"]["manifest"]
        client = source if _reverse_transition(original_kit, destination_kit) else target
        entry_client = {original_kit, destination_kit} == {DIRECT_050, DIRECT_051}
        executors = {"source": str(source.python), "target": str(target.python),
                     "transition": sys.executable if entry_client or material_switch else str(client.python),
                     "shared": str(shared_python) if shared_python else None}
        upgrade = _FullUpgrade(args, checkout, choice, target, local_plan=plan) if full else None
        payload = {"action": action, "source": asdict(source.release), "target": asdict(release),
                   "entry": _entry_identity(), "executors": executors,
                   "keep": [str(current), str(destination)], "plan": plan}
        if managed and reference is not None and direct_basis is not None:
            payload["direct_basis"] = direct_basis
        if managed and upgrade:
            payload.update(upgrade.management_plan(fresh=fresh))
        print(canonical_json(payload), flush=True)
        if not _confirm_switch(args, "upgrade" if full else "switch", payload):
            return int(args.coordinated)

        if upgrade:
            upgrade.require_group()
        # No Git lock is held while the transition writer acquires its own.
        # Keep both supply locks throughout, including in the writer process.
        with writer(checkout.git_dir):
            check()
            if transition(source, target, phase="approved plan check") != plan:
                raise Refusal("Switch plan changed. Review a fresh --switch preview.")
            check()
            if upgrade:
                upgrade.recheck()
            _before_write(args, "switch")
            if managed and choice.preparing and choice.staging:
                choice = choice.stage(None)
            if choice.pending is None:
                if fresh:
                    # Record the exact approval before creating a second pin.
                    # Neither pin alone proves that a choice was ever published.
                    choice = choice.record(preparing=key, supply=supply)
                    cleanup.pop_all()
                    if not live:
                        choice = choice.stage(None)
                if target_pin is None:
                    if live:
                        check()
                    _save_record(destination, target.descriptor, "pin.json",
                                 {"release": asdict(release), "seal": target.seal})
                    target_pin = _required_file(destination / "pin.json")
                if live:
                    live.check()
                    check()
                    _pin_identity(destination)
                    choice = choice.stage(None)
                pins = {**choice.pins, active: pin, key: _pin_identity(destination)}
                choice = choice.save(active, key, pins)
            else:
                # Finish any interrupted receipt publication before Git can change.
                choice = choice.record()
            check()
            if reference is not None:
                # The durable pending choice now owns this exact pin, even
                # if the process stops before the first project change.
                if (not source.manual or active != "initial" or choice.pending != key
                        or choice.pins.get("initial") != pin):
                    raise Refusal("Unconfirmed manual handoff. Keep both pins and retry the same --switch.")
                os.removexattr(initial_fd, PREPARATION)
                os.fsync(initial_fd)
                reference = None
            if upgrade:
                upgrade.reserve()
        if plan["status"] == "ready":
            transition(source, target, plan)
        with writer(checkout.git_dir):
            check()
            verified_transition = transition(source, target, phase="final verification")
            if verified_transition["status"] != "unchanged":
                raise Refusal("Switch incomplete. Preview the same target again before resuming Git events.")
            _verify_switch(checkout, target, codex_settings=settings_path, shared_python=shared_python,
                           transition=verified_transition, requirements=requirements)
            if upgrade:
                upgrade.confirm_local(verified_transition)
            check()
            choice = choice.save(key, None, choice.pins)
            check()
            if material_switch and (choice.active != key or choice.pending or choice.preparing
                                    or choice.staging or choice.retiring):
                raise Refusal("Keep the pins and reconcile the published project method selection.")
            _settled(checkout, target, codex_settings=settings_path, requirements=requirements)
            if _preserved_slots(checkout, selected) != kept:
                raise Refusal("The upgrade changed an independent Git slot. Reconcile the result.")
        if upgrade:
            return upgrade.finish(choice)
        print(canonical_json({"status": "switched", "entry": _entry_identity(),
                              "project": str(checkout.root), "release": asdict(release),
                              **({"version": release.version} if managed else {}),
                              "python": str(target.python), "events": "not observed",
                              "retained": str(source.home), "reason": "return and other consumers",
                              "next": "Verify selected Git and client roles before resuming work."}))
        return 0


def _unchanged(args, checkout, installed, pin, selection, record, entries, *, detached: bool,
               kept: dict[str, str] | None = None) -> None:
    home = installed.home
    _controls(checkout, home, detached=detached, kept=kept,
              codex_settings=getattr(args, "codex_settings", None))
    _private(home)
    if (not os.path.samestat(home.lstat(), os.fstat(installed.descriptor))
            or not same_file(pin, read(home / "pin.json"))
            or (_selected(args) and _requested_selection(args) != selection)
            or (args.record and parse_json(_bytes(args.record).decode()) != record)
            or set(os.listdir(installed.descriptor)) != installed.names
            or _inventory(installed.descriptor, withdrawing=getattr(args, "withdraw", False)) != entries):
        raise Refusal("Withdrawal inputs changed. Preserve the installation and review a new plan.")
    installed.check()


def _client_retirement(checkout: Checkout, choice: _Choice, settings: Path | None,
                       plan: dict | None = None) -> str | None:
    """Check the surviving registrations against every pin, before removing even the first one."""
    homes = {choice.home(choice.active), *(choice.home(key) for key in choice.pins)}
    inventory = _required_file(settings) if settings is not None else None
    if inventory is None:
        paths = {"user": Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "hooks.json"}
    else:
        _, paths = _settings_paths(inventory, checkout.root)
    # An external inventory must itself outlive the installations it describes.
    if settings is not None and any(settings.resolve(strict=True).is_relative_to(home) for home in homes):
        raise Refusal("Keep the reviewed Codex inventory outside every installation being retired.")
    roots = tuple(dict.fromkeys((*checkout.roots, *Checkout.registrations(checkout.root))))
    local = checkout.root / CODEX
    consumers = {path for path in paths.values()} | {root / CODEX for root in roots}
    required = {path for scope, path in paths.items() if scope not in {"user", "project"}}
    registration = plan["items"].get("codex") if plan is not None else None
    states = []
    for path in sorted(consumers):
        if any(path.resolve().is_relative_to(home) for home in homes):
            raise Refusal("Keep client settings outside the supplies being retired.")
        file = read(path)
        if file is None and path in required:
            raise Refusal("A reviewed external client source is unavailable. Keep all installations.")
        if path == local and registration and registration["removal"] in {"delete", "restore"}:
            # Only our own bound registration is going away. Inspect its exact
            # predecessor too. Reuse of a user or independent source is never removal.
            journal = Journal(checkout.root, checkout.git_dir)
            entry = journal.entries.get("codex")
            if (not entry or entry.owner != "graphvon" or entry.target != CODEX
                    or entry.outcome(file) != "installed" or registration["local"] != identity(file)
                    or registration["instance_sha256"] != stamp(file)):
                raise Refusal("Confirm the managed Codex registration before retirement.")
            file = entry.previous()
            if (identity(file) != registration["prior"]
                    or (file is None) != (registration["removal"] == "delete")):
                raise Refusal("Cannot establish which project registration will survive withdrawal.")
            journal.check_current()
        if file is not None:
            # Account for JSON-escaped command paths as well as literal references.
            document = parse_json(file.data.decode())
            if not isinstance(document, dict):
                raise Refusal("Review the surviving Codex sources before retiring any release.")
            strings = []
            stack = [document]
            while stack:
                value = stack.pop()
                if isinstance(value, dict):
                    stack.extend(value.values())
                elif isinstance(value, list):
                    stack.extend(value)
                elif isinstance(value, str):
                    strings.append(value)
            if any(os.fsencode(home) in file.data or any(str(home) in text for text in strings)
                   for home in homes):
                raise Refusal(f"A surviving client registration at {path} uses a retained installation. "
                              "Transfer that consumer first and review the original selection.")
        # A restored local definition has a new instance. Require its exact
        # original content and mode. Unmodified external sources also keep their stamps.
        states.append([str(path), identity(file), None if path == local else stamp(file)])
    if settings is None:
        return None
    if not same_file(inventory, read(settings)):
        raise Refusal("Client inventory changed while inspecting the retained supplies.")
    return content_digest([str(settings), identity(inventory), stamp(inventory), states])


def _check_retirement_clients(checkout: Checkout, choice: _Choice, settings: Path | None,
                              receipt: dict) -> None:
    recorded = receipt.get("client_inventory")
    if "client_inventory" in receipt and (not is_digest(recorded) or settings is None):
        raise Refusal("Restore the same reviewed --codex-settings before continuing withdrawal.")
    observed = _client_retirement(checkout, choice, settings)
    if recorded is not None and observed != recorded:
        raise Refusal("The surviving client inventory changed. Preserve all remaining installations.")


def _final_marker(home: Path, receipt: dict) -> bytes:
    # Only the empty directory can remain at this point. Bind the small
    # remainder of the receipt to this checkout, owner and directory instance.
    fields = {k: v for k, v in receipt.items() if k != "entries"}
    info = home.lstat()
    binding = content_digest([str(home), _directory(home), info.st_uid, info.st_mode, fields])
    return canonical_json({**fields, "directory": binding}).encode()


def _retire_choice(checkout: Checkout, choice: _Choice, anchor: int | None = None,
                   *, codex_settings: Path | None = None) -> int:
    """Finish only the recorded last step, under the checkout writer lock."""
    home = choice.home(choice.active)
    choice.check()
    kept = (choice.retiring or {}).get("kept_slots", {})
    _check_retirement_clients(checkout, choice, codex_settings, choice.retiring or {})
    client_inventory = (choice.retiring or {}).get("client_inventory")
    _controls(checkout, home, detached=True, kept=kept, codex_settings=codex_settings)
    if (choice.retiring is None or choice.active not in choice.pins
            or choice.retiring["pin"] != choice.pins[choice.active]
            or stamp(read(checkout.root / NOTICE)) != choice.retiring["notice"]
            or missing_parents(home / "pin.json") != [home]):
        raise Refusal("Unconfirmed final retirement. Preserve the selection and inspect the original directory.")
    if home != choice.initial:
        choice.check_pin("initial")
    pins = {k: v for k, v in choice.pins.items() if k != choice.active}
    if pins:
        # Full withdrawal ends this checkout's rollback promise. Keep the
        # original lock and retire the anchor last. Every additional supply
        # gets the same owned, resumable retirement record as the active one.
        key = next(iter(sorted(pins, key=lambda name: name == "initial")))
        remaining = choice.home(key)
        with ExitStack() as handles:
            descriptor = anchor if key == "initial" and anchor is not None else _hold(
                remaining, handles, exclusive=True)
            choice.check_pin(key)
            _controls(checkout, remaining, detached=True, kept=kept, codex_settings=codex_settings)
            installed = _pinned(remaining, descriptor)
            path = remaining / "retirement.json"
            if read(path):
                receipt = _record(remaining, path.name)
                reviewed = _inventory(descriptor, receipt=receipt)
                installed.check()
                fields = {"instance", "release", "selection", "notice", "removal_id", "entries"}
                if kept:
                    fields.add("kept_slots")
                if client_inventory:
                    fields.add("client_inventory")
                if (receipt.get("client_inventory") != client_inventory
                        or set(receipt) != fields or receipt.get("kept_slots", {}) != kept
                        or receipt.get("release") != asdict(installed.release)
                        or receipt.get("selection") != digest(_bytes(remaining / "selection.json"))
                        or receipt.get("notice") != choice.retiring["notice"]
                        or receipt.get("removal_id") != choice.retiring["removal_id"]
                        or receipt.get("entries") != reviewed):
                    raise Refusal("Unconfirmed remaining retirement. Preserve both records before retrying.")
            else:
                _supply(remaining, descriptor)
                reviewed = _inventory(descriptor, withdrawing=True)
                receipt = _save_record(remaining, descriptor, "retirement.json", {
                    "release": asdict(installed.release),
                    "selection": digest(_bytes(remaining / "selection.json")),
                    "notice": choice.retiring["notice"], "removal_id": choice.retiring["removal_id"],
                    **({"kept_slots": kept} if kept else {}),
                    **({"client_inventory": client_inventory} if client_inventory else {}),
                    "entries": reviewed,
                })
            _check_retirement_clients(checkout, choice, codex_settings, receipt)
            following = choice.save(key, None, pins)
            return _finish(checkout, remaining, descriptor, receipt, reviewed, following, anchor,
                           locked=True, codex_settings=codex_settings)
    choice.save("initial", None, {})
    print(canonical_json({"status": "retired", "directory": str(home)}))
    return 0


def _finish(checkout: Checkout, home: Path, fd: int, receipt: dict, reviewed: dict, choice: _Choice,
            anchor: int | None = None, *, locked: bool = False, codex_settings: Path | None = None) -> int:
    # The installed process has exited. Hold the native adoption writer lock
    # through the last inspection and release, including an interrupted retry.
    with ExitStack() as lock:
        if not locked:
            lock.enter_context(writer(checkout.git_dir))
        choice.check()
        _check_retirement_clients(checkout, choice, codex_settings, receipt)
        _controls(checkout, home, detached=True, kept=receipt.get("kept_slots"), codex_settings=codex_settings)
        _private(home)
        notice = read(checkout.root / NOTICE)
        if (not os.path.samestat(home.lstat(), os.fstat(fd)) or not notice
                or notice.stamp != receipt["notice"]):
            raise Refusal("Changed retirement evidence or notice. Preserve it for the checkout owner.")
        final = _final_marker(home, receipt)
        if "entries" in receipt:
            if (receipt != _record(home, "retirement.json") or _inventory(fd, receipt=receipt) != reviewed
                    or _marker(fd) not in (None, final)):
                raise Refusal("Remaining inventory changed. Review ownership against the retirement record.")
            # The pin is released last. Once it is gone, only the existing
            # directory marker can confirm removal of the receipt below.
            if reviewed:
                choice.check_pin(choice.active)
                if _marker(fd) is None:
                    _mark(fd, final)
                _check_retirement_clients(checkout, choice, codex_settings, receipt)
                _inventory(fd, receipt=receipt, release=reviewed)
            if (os.listdir(fd) != ["retirement.json"] or receipt != _record(home, "retirement.json")
                    or not os.path.samestat(home.lstat(), os.fstat(fd))):
                raise Refusal("Private directory changed during retirement. Preserve the remaining names.")
            if _marker(fd) != final:
                raise Refusal("Directory evidence changed. Preserve the retirement record.")
            os.unlink("retirement.json", dir_fd=fd)
        if (os.listdir(fd) or _marker(fd) != final or not os.path.samestat(home.lstat(), os.fstat(fd))):
            raise Refusal("Unconfirmed final directory. Preserve all names for the owner.")
        if choice.active in choice.pins:
            # The directory marker will disappear with rmdir. Carry exactly
            # that evidence across the gap before publishing the next choice.
            proof = {**parse_json(final.decode()), "pin": choice.pins[choice.active]}
            if choice.retiring is None:
                choice = choice.record(retiring=proof)
            if (choice.retiring != proof or home != choice.home(choice.active) or os.listdir(fd)
                    or _marker(fd) != final or not os.path.samestat(home.lstat(), os.fstat(fd))):
                raise Refusal("Changed final retirement evidence. Keep the remaining directory.")
        home.rmdir()
        if choice.retiring is not None:
            return _retire_choice(checkout, choice, anchor, codex_settings=codex_settings)
    print(canonical_json({"status": "retired", "directory": str(home)}))
    return 0


def _before_write(args, phase: str) -> None:
    management = getattr(args, "_management", None)
    if management is not None:
        management.before_write(phase)


def _confirm_switch(args, decision: str, payload: dict | None) -> bool:
    management = getattr(args, "_management", None)
    if management is None:
        return _confirm(args, decision)
    if (not args.coordinated or not args.switch or payload is None
            or decision != ("upgrade" if args.full_upgrade else "switch")):
        raise Refusal("A managed switch requires its coordinated native plan.")
    # The callback sees the exact offer but cannot mutate the native plan or its receipt.
    return management.confirm(parse_json(canonical_json(payload))) is True


def _confirm(args, decision: str) -> bool:
    if getattr(args, "_management", None) is not None:
        raise Refusal("This operation needs a separate decision outside the managed switch.")
    if not args.coordinated:
        print("Preview only. Coordinate all writers and consumers before using --coordinated.")
        return False
    if decision == "rebind":
        print("Confirm the earlier full removal independently before approving this new plan.", flush=True)
    approved = input("Confirm owner approval and no other writers or consumers through completion. "
                     f"Type {decision} to proceed: ") == decision
    print(flush=True)
    return approved


def _resume(args, checkout, home, fd, record, selection, choice) -> int:
    """Only an attributed receipt from a completed withdrawal permits a partial inventory."""
    if fd is not None and _WITHDRAWAL in os.listdir(fd):
        if choice.retiring is not None:
            raise Refusal("Conflicting local and switched retirement evidence. Keep both records.")
        return _complete_local_withdrawal(args, checkout, _pinned(home, fd), selection, record, choice)
    # Old withdrawals have no such field and still require all local slots free.
    fields = {"instance", "release", "selection", "notice", "removal_id"}

    def retirement_fields(data: dict) -> set[str]:
        return fields | ({"kept_slots", "client_inventory"} & data.keys())

    if choice.retiring is not None:
        proof = choice.retiring
        if (set(proof) != retirement_fields(proof) | {"directory", "pin"} or not is_digest(proof["directory"])
                or choice.active not in choice.pins or proof["pin"] != choice.pins[choice.active]
                or (choice.active != "initial" and choice.active != proof["release"]["version"])):
            raise Refusal("Unconfirmed final retirement record. Preserve the original choice and receipt.")
        receipt = {key: proof[key] for key in retirement_fields(proof)}
        if fd is None:
            if missing_parents(home / "pin.json") != [home]:
                raise Refusal("Retired directory changed. Preserve all names and inspect the original location.")
        else:
            marker = canonical_json({**receipt, "directory": proof["directory"]}).encode()
            if os.listdir(fd) or _marker(fd) != marker or marker != _final_marker(home, receipt):
                raise Refusal("Unexpected directory after withdrawal. Preserve it and reconcile its owner.")
        size = len(choice.receipt.data)
    elif not os.listdir(fd):
        marker = _marker(fd)
        if marker is None:
            raise Refusal("Empty directory without retirement evidence. Preserve it for the owner.")
        receipt = parse_json(marker.decode())
        if not isinstance(receipt, dict) or set(receipt) != retirement_fields(receipt) | {"directory"}:
            raise Refusal("Unknown directory attribute. Preserve it for the owner.")
        del receipt["directory"]
        if marker != _final_marker(home, receipt):
            raise Refusal("Changed retirement directory. Preserve the replacement and locate the original.")
        size = len(marker)
    else:
        receipt = _record(home, "retirement.json")
        if (set(receipt) != retirement_fields(receipt) | {"entries"}
                or not {"selection.json", "pin.json"} <= receipt["entries"].keys()):
            raise Refusal("Unrecognized retirement inventory. Preserve the remaining objects.")
        size = (home / "retirement.json").stat().st_size
    if (not all(is_digest(receipt[k]) for k in ("instance", "removal_id", "notice"))
            or receipt["selection"] != digest(selection)):
        raise Refusal("Unrecognized retirement evidence. Retain it and check the original selection.")
    kept = receipt.get("kept_slots", {})
    if kept:
        # Require the exact original selection even if its private copy is gone.
        path = args.profile if args.profile else home / "selection.json"
        if _bytes(path) != selection or _preserved_slots(checkout, _git_selection(path)) != kept:
            raise Refusal("Restore the original --profile and independently retained Git slots.")
    settings = getattr(args, "codex_settings", None)
    if settings is None and parse_json(selection.decode()).get("codex", True):
        raise Refusal("Repeat withdrawal with the reviewed client inventory for this selection.")
    _check_retirement_clients(checkout, choice, settings, receipt)
    _controls(checkout, home, detached=True, kept=kept, codex_settings=settings)
    release = Release(**receipt["release"])
    if (release.preview is not args.preview or (args.version and release.version != args.version)
            or (record is not None and Release.select(record, args.version, args.preview) != release)):
        channel = "--preview" if release.preview else "--stable"
        raise Refusal(f"Use the recorded remaining release: --withdraw {channel} {release.version}. "
                      "Keep its recorded selection and review the interrupted retirement.")
    entries = {} if fd is None else _inventory(fd, receipt=receipt)
    if (any(receipt.get("entries", {}).get(k) != v for k, v in entries.items())
            or (entries and "pin.json" not in entries)):
        raise Refusal("Unconfirmed remaining inventory. Preserve it and reconcile any changes with the owner.")
    if entries:
        pin = _record(home, "pin.json")
        if "instance" not in pin or pin["release"] != receipt["release"]:
            raise Refusal("Private pin changed. Preserve it with the retirement record.")
    if stamp(read(checkout.root / NOTICE)) != receipt["notice"]:
        raise Refusal("The required notice changed. Have its owner reconcile it before retirement.")
    print(canonical_json({**_resources(home, entries), "status": "interrupted retirement",
                          "retirement_record_bytes": size,
                          "release": receipt["release"], "removal_id": receipt["removal_id"],
                          "action": ("finish recording retirement of the removed installation" if fd is None else
                                     "finish releasing verified remaining files and the retirement record")}), flush=True)
    if not _confirm(args, "finish"):
        return int(args.coordinated)
    if ((_selected(args) and _requested_selection(args) != selection)
            or (fd is not None and _inventory(fd, receipt=receipt) != entries)
            or (args.record and parse_json(_bytes(args.record).decode()) != record)):
        raise Refusal("Inputs changed. Preserve the remaining files and inspect them again.")
    _check_retirement_clients(checkout, choice, settings, receipt)
    if fd is None:
        with writer(checkout.git_dir):
            return _retire_choice(checkout, choice, getattr(args, "_anchor", None), codex_settings=settings)
    return _finish(checkout, home, fd, receipt, entries, choice, getattr(args, "_anchor", None),
                   codex_settings=settings)


def _removal_location(checkout: Checkout, plan: dict, key: str, settings: Path | None) -> Path:
    item = plan["items"][key]
    if key == "codex" and item.get("owner") == "project":
        # The recovery record names a role. Resolve the exact reviewed client source.
        client = plan.get("client")
        if not settings or not client or client["action"] != "reuse":
            raise Refusal("Reconcile the selected client and its original inventory before withdrawal.")
        _, paths = _settings_paths(_required_file(settings), checkout.root)
        return paths[client["source"]]
    return checkout.destination(key, relative(item["target"]))


def _require_removal_report(checkout: Checkout, home: Path, plan: dict,
                            settings: Path | None = None) -> None:
    """Check removal evidence against the selected destinations before offering approval."""
    order = plan.get("removal_order")
    items = plan.get("items")
    recovery = ("Keep the pin and private installation. "
                "Review graphvon.adopt plan with its venv/bin/python, bundle and selection.json.")
    selected = _git_selection(home / "selection.json")
    if isinstance(items, dict) and "license" not in items:
        raise Refusal("The current retirement record cannot attest a notice exclusion. "
                      "Preserve the installation and original files. Reconcile removal with the checkout owner.")
    targets = _targets(selected)
    if (not isinstance(items, dict) or targets.keys() != items.keys()
            or not is_digest(plan.get("removal_id"))
            or not isinstance(order, list) or not all(isinstance(key, str) and key in items for key in order)
            or len(order) != len(set(order))
            or any(not isinstance(item, dict) or not isinstance(item.get("removal"), str)
                   or "instance_sha256" not in item or "local" not in item
                   or (item["local"] is not None and not is_digest(item["instance_sha256"]))
                   for item in items.values())):
        raise Refusal("The recorded client lacks a complete removal report for --withdraw or --rebind. "
                      f"Check removal_order and file identities. {recovery}")
    # After manual removal, two different absent paths have the same null identity.
    # The report includes effective shared slots even though the local journal
    # does not. Only the adoption owner can remove a supplied slot.
    for key, target in targets.items():
        item = items[key]
        try:
            if relative(item.get("target")) != target:
                raise Refusal("The target differs from the recorded selection.")
            path = _removal_location(checkout, plan, key, settings)
            current = read(path)
        except Refusal as error:
            raise Refusal(f"Invalid target for {key} in the removal report. {error} {recovery}") from error
        if ((current is None and (key == "license" or item["removal"] != "unmanaged"))
                or item["local"] != identity(current) or item["instance_sha256"] != stamp(current)):
            raise Refusal(f"Unconfirmed file identity for {key} in the removal report. {recovery}")


_WITHDRAWAL = "withdrawal.json"


def _first_local(checkout, installed, choice, selection):
    """The first entry-owned stable Git-only installation, with no other pins."""
    return (installed.release.version == "0.6.1" and installed.release.preview is False
            and installed.manual is None and choice == _Choice(installed.home, "initial", None, {}, None)
            and installed.home.name == _scope(checkout) and not checkout.configured
            and not checkout.shared and checkout.git_dir == checkout.common
            and checkout.roots == (checkout.root,) and selection == canonical_json(GIT_ONLY).encode())


def _local_removal_basis(checkout, installed, results, removal_id, entries, *, before=None):
    """Compare expected and actual effects on the same five independently resolved paths."""
    home = installed.home
    selection = _bytes(home / "selection.json")
    choice = _Choice.load(home)
    if (not _first_local(checkout, installed, choice, selection) or not is_digest(removal_id)
            or not isinstance(results, dict) or set(results) != {"license", "method", "profile", *EVENTS}
            or any(results[k] != "delete" for k in ("profile", *EVENTS))
            or results["license"] != "retain Graphvon notice"
            or results["method"] not in ("delete", "retain project content", "hand off to project")):
        raise Refusal("Unrecognized local withdrawal. Keep the installation and inspect the original plan.")
    targets = _targets(_git_selection(home / "selection.json"))
    if targets.keys() != results.keys():
        raise Refusal("Local withdrawal selection changed. Keep the original inputs.")
    observed = {}
    for key, target in targets.items():
        path = checkout.destination(key, relative(target))
        file = read(path)
        if before is not None:
            item = before[key]
            if (not file or item["target"] != target or item["local"] != identity(file)
                    or item["instance_sha256"] != stamp(file) or results[key] != item["removal"]):
                raise Refusal("The reviewed project input changed before withdrawal.")
            if results[key] == "delete":
                file = None
        if (results[key] == "delete") != (file is None):
            raise Refusal("Unexpected local removal effect. Preserve project files and both records.")
        observed[key] = [str(path), identity(file), stamp(file)]
    return {"scope": _scope(checkout), "pin": _pin_identity(home), "results": results,
            "readback": content_digest(observed), "notice": observed["license"][2],
            "selection": digest(selection), "release": asdict(installed.release),
            "removal_id": removal_id, "entries": entries}


def _read_local_result(home, name):
    path = home / name
    inspect_destination(path, "Local withdrawal evidence")
    current = _required_file(path)
    value = _record(home, name)
    if (current.mode != 0o600 or not is_digest(value.get("instance"))
            or not same_file(current, read(path))):
        raise Refusal("Unconfirmed withdrawal evidence. Keep the private supply for its owner.")
    return current, value


def _check_local_result(checkout, installed, basis, *, answer=None, terminal=None):
    """Check the full supply and retained project effects before releasing any name."""
    home, fd = installed.home, installed.descriptor
    _private(home)
    expected = installed.names
    for name, material in ((_WITHDRAWAL, answer), ("retirement.json", terminal)):
        if material is not None:
            expected.add(name)
            if not same_file(material, read(home / name)):
                raise Refusal("Withdrawal evidence changed during verification. Preserve both records.")
    if (not os.path.samestat(os.fstat(fd), home.lstat()) or set(os.listdir(fd)) != expected
            or _pinned(home, fd) != installed or PREPARATION in os.listxattr(fd)):
        raise Refusal("Reconcile the original installation, its pin and withdrawal evidence.")
    _controls(checkout, home, detached=True)
    _client_retirement(checkout, _Choice.load(home), None)
    installed.check()
    entries = _inventory(fd, withdrawing=True, withdrawal=(home, answer) if answer is not None else None)
    observed = _local_removal_basis(checkout, installed, basis["results"], basis["removal_id"], entries)
    if observed != basis or set(os.listdir(fd)) != expected:
        raise Refusal("Withdrawal effects differ from the confirmed selection. Preserve the supply.")


def _remove_local_and_record(plan, home, fd, approved):
    """Selected interpreter only. Do not publish intent or treat pipe output as a receipt."""
    checkout = Checkout.discover(Path.cwd())
    installed = _pinned(home, fd)
    if (not os.path.samestat(home.lstat(), os.fstat(fd)) or installed.python != Path(sys.executable)
            or installed.bundle != plan.bundle.folder or plan.profile != home / "selection.json"
            or plan.checkout != checkout or not is_digest(approved)):
        raise Refusal("The local withdrawal executor or its installation changed.")
    _private(home)
    installed.check()
    preview = plan.verify()
    if (preview["status"] != "prepared" or preview["unmapped"]
            or set(preview["removal_order"]) != preview["items"].keys()):
        raise Refusal("Require the original complete withdrawal plan.")
    _require_removal_report(checkout, home, preview)
    expected = {k: item["removal"] for k, item in preview["items"].items()}
    basis = _local_removal_basis(checkout, installed, expected, preview["removal_id"],
                                 _inventory(fd, withdrawing=True), before=preview["items"])
    if content_digest(basis) != approved or set(os.listdir(fd)) != installed.names:
        raise Refusal("The approved withdrawal no longer matches the selected installation.")
    _controls(checkout, home, detached=False)
    _client_retirement(checkout, _Choice.load(home), None, preview)
    result = plan.change("remove", basis["removal_id"], coordinated=True)
    if (result.get("status") != "done" or result["blocked"] or result["unmapped"]
            or result["results"] != expected):
        raise Refusal("Withdrawal incomplete. Preserve the original supply and reconcile the journal.")
    with writer(checkout.git_dir):
        _check_local_result(checkout, installed, basis)
        proof = _save_record(home, fd, _WITHDRAWAL, {**basis, "status": "done"})
        answer, observed = _read_local_result(home, _WITHDRAWAL)
        if observed != proof:
            raise Refusal("Unconfirmed local withdrawal record. Preserve all remaining files.")
        _check_local_result(checkout, installed, basis, answer=answer)
    return {"result": result, "proof": content_digest(proof)}


def _complete_local_withdrawal(args, checkout, installed, selection, record, choice, *, live=None):
    """Consume only the selected writer's positive result, then enter ordinary retirement."""
    home, fd = installed.home, installed.descriptor
    if (not _first_local(checkout, installed, choice, selection)
            or getattr(args, "codex_settings", None) or getattr(args, "shared_python", None)
            or installed.release.preview is not args.preview
            or (args.version and args.version != installed.release.version)
            or (record is not None and Release.select(record, args.version, args.preview) != installed.release)):
        raise Refusal("Repeat the original local withdrawal with its exact release and selection.")
    answer, proof = _read_local_result(home, _WITHDRAWAL)
    if proof.get("status") != "done" or (live is not None and content_digest(proof) != live):
        raise Refusal("No confirmed local result. Preserve the installation for its owner.")
    basis = {k: v for k, v in proof.items() if k not in ("instance", "status")}
    data = {k: basis[k] for k in ("release", "selection", "notice", "removal_id", "entries")}
    path = home / "retirement.json"
    terminal = read(path)
    if live is not None and terminal is not None:
        raise Refusal("An unexpected final receipt already exists. Preserve both records.")

    def check():
        choice.check()
        if ((_selected(args) and _requested_selection(args) != selection)
                or (args.record and parse_json(_bytes(args.record).decode()) != record)
                or not same_file(answer, read(home / _WITHDRAWAL))
                or not same_file(terminal, read(path))):
            raise Refusal("Withdrawal inputs changed. Preserve the original selection and records.")
        _check_local_result(checkout, installed, basis, answer=answer, terminal=terminal)
        if terminal is not None:
            file, receipt = _read_local_result(home, path.name)
            if not same_file(file, terminal) or receipt != {**data, "instance": receipt["instance"]}:
                raise Refusal("Conflicting retirement evidence. Keep both records for reconciliation.")
        if not same_file(answer, read(home / _WITHDRAWAL)) or not same_file(terminal, read(path)):
            raise Refusal("Withdrawal evidence changed during readback.")

    if live is None:
        with writer(checkout.git_dir):
            check()
        print(canonical_json({**_resources(home, data["entries"]), "status": "confirmed local withdrawal",
                              "release": data["release"], "removal_id": data["removal_id"],
                              "action": "finish only the verified private retirement"}), flush=True)
        if not _confirm(args, "finish"):
            return int(args.coordinated)
    with writer(checkout.git_dir):
        check()
        if terminal is None:
            _save_record(home, fd, path.name, data)
            terminal = _required_file(path)
            check()
        receipt = _record(home, path.name)
        _change(home / _WITHDRAWAL, answer, None, location="Confirmed local withdrawal", recheck=check)
        return _finish(checkout, home, fd, receipt, data["entries"], choice,
                       getattr(args, "_anchor", None), locked=True)


def _run_local_removal(args, checkout, installed, plan, pin, selection, record, entries, choice):
    home = installed.home
    package = installed.direct().runtime.package
    module = package / "obtain.py"
    if ("obtain.py" not in Bundle(installed.bundle).providers(installed.direct().runtime)
            or _bytes(module) != Path(__file__).read_bytes()):
        raise Refusal("Use the matching verified 0.6.1 entry for this local withdrawal.")
    expected = {key: item["removal"] for key, item in plan["items"].items()}
    basis = _local_removal_basis(checkout, installed, expected, plan["removal_id"], entries,
                                 before=plan["items"])
    with ExitStack() as children:
        process, fresh = installed.inspect(children, "remove", checkout=checkout, coordinated=True)
        if fresh["status"] != "prepared" or fresh["removal_id"] != plan["removal_id"]:
            raise Refusal("Review the changed withdrawal plan with its owner.")
        choice.check()
        _unchanged(args, checkout, installed, pin, selection, record, entries, detached=False)
        answer, _ = process.communicate((content_digest(basis) + "\n").encode(), timeout=240)
        if process.returncode:
            raise Refusal("Withdrawal outcome unknown. Preserve the supply and review --withdraw before retrying.")
        response = parse_json(answer.decode())
    result = response["result"]
    if (result.get("status") != "done" or result["blocked"] or result["unmapped"]
            or result["results"] != expected or not is_digest(response.get("proof"))):
        raise Refusal("Unconfirmed withdrawal result. Preserve the supply and reconcile all effects.")
    print(canonical_json(result), flush=True)
    return _complete_local_withdrawal(args, checkout, installed, selection, record, choice,
                                      live=response["proof"])


def _withdraw(args, checkout, installed, bundle, plan, pin, selection, record, entries, choice) -> int:
    home = installed.home
    selected = _git_selection(home / "selection.json")
    if "license" not in plan["items"] or "license" not in Journal(checkout.root, checkout.git_dir).entries:
        raise Refusal("Withdrawal cannot retain an unproved notice. Preserve the pin and review the original record.")
    _pair(checkout, installed, bundle, selected)
    kept = _preserved_slots(checkout, selected)
    settings = getattr(args, "codex_settings", None)
    locations = {k: _removal_location(checkout, plan, k, settings) for k in plan["items"]}
    settings_file = _required_file(settings) if settings else None
    client_inventory = _client_retirement(checkout, choice, settings, plan)
    if kept:
        # A retained event is never invoked or removed by the entry. Protect
        # every supply it might still refer to before detaching anything.
        supplies = {home, *(choice.home(key) for key in choice.pins)}
        for name in kept:
            data = _required_file(checkout.slots[name]).data
            if any(os.fsencode(path) in data for path in supplies):
                raise Refusal("An independent handler still uses a retained installation. Keep both.")
    items = plan["items"]
    notice = read(checkout.root / NOTICE)
    if ("instance" not in _record(home, "pin.json") or not notice
            or plan.get("status") != "prepared" or not is_digest(plan.get("removal_id"))
            or set(plan["removal_order"]) != items.keys()
            or (selected.needs_profile and items["profile"]["removal"] != "delete")
            or any((items[k]["removal"] != "retain project content"
                    or items[k]["owner"] != "project" or k not in kept)
                   if spec is not None else
                   items[k]["removal"] not in {"delete", "withdraw selection and retain shared pair"}
                   for k, spec in selected.handlers.items())
            or items["license"]["removal"] != "retain Graphvon notice"
            or any(item["removal"] not in {"delete", "restore", "retain project content", "hand off to project",
                                           "retain Graphvon notice", "withdraw selection and retain shared pair"}
                   for item in items.values())):
        raise Refusal("Unconfirmed ownership or withdrawal effects. Retain this pin and review the "
                      "recorded release's removal plan with its owner.")
    print(canonical_json({"retirement": [str(choice.home(key)) for key in choice.pins],
                          "condition": "Full withdrawal releases rollback supplies after checking their last use. "
                                       "Unknown or busy supplies remain held; manual inputs remain independently owned."}),
          flush=True)
    if not _confirm(args, "withdraw"):
        return int(args.coordinated)
    choice.check()
    _unchanged(args, checkout, installed, pin, selection, record, entries, detached=False)
    _pair(checkout, installed, bundle, selected)
    if (kept != _preserved_slots(checkout, selected)
            or settings and not same_file(settings_file, read(settings))
            or _client_retirement(checkout, choice, settings, plan) != client_inventory):
        raise Refusal("The selected settings or independent slots changed before removal.")
    if (_first_local(checkout, installed, choice, selection) and not settings
            and not getattr(args, "shared_python", None) and not getattr(args, "shared_owner", False)):
        return _run_local_removal(args, checkout, installed, plan, pin, selection, record, entries, choice)
    command = [installed.python, "-I", "-B", "-m", "graphvon.adopt", "remove",
               "--bundle", installed.bundle, "--profile", home / "selection.json",
               "--plan", plan["removal_id"], "--coordinated"]
    for flag, value in (("--codex-settings", getattr(args, "codex_settings", None)),
                        ("--shared-python", getattr(args, "shared_python", None))):
        if value is not None:
            command.extend([flag, value])
    if getattr(args, "shared_owner", False):
        command.append("--shared-owner")
    result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            timeout=240, pass_fds=(installed.descriptor,))
    if result.stdout:
        print(result.stdout.decode(), end="", flush=True)
    if result.returncode:
        raise Refusal("Withdrawal incomplete. Keep the pin and finish recovery with the recorded release.")
    report = parse_json(result.stdout.decode())
    if (report.get("status") != "done" or report["blocked"] or report["unmapped"]
            or report["results"] != {k: item["removal"] for k, item in items.items()}
            or not same_file(notice, read(checkout.root / NOTICE))):
        raise Refusal("Unconfirmed removal or notice. Preserve the private supply and inspect the result.")
    for key, item in items.items():
        if key not in (*EVENTS, "profile"):
            if item["removal"] == "restore":
                if identity(read(locations[key])) != item["prior"]:
                    raise Refusal("Project restoration differs from the original contents. Preserve the supply.")
                continue
            expected = None if item["removal"] == "delete" else item["instance_sha256"]
            if stamp(read(locations[key])) != expected:
                raise Refusal("Project handoff changed. Preserve the private supply and review the files.")
    _unchanged(args, checkout, installed, pin, selection, record, entries, detached=True, kept=kept)
    if _client_retirement(checkout, choice, settings) != client_inventory:
        raise Refusal("Surviving Codex settings changed after removal. Keep all release supplies.")
    receipt = _save_record(home, installed.descriptor, "retirement.json", {
        "release": asdict(installed.release), "selection": digest(selection), "notice": notice.stamp,
        **({"kept_slots": kept} if kept else {}),
        **({"client_inventory": client_inventory} if client_inventory else {}),
        "removal_id": plan["removal_id"], "entries": entries,
    })
    return _finish(checkout, home, installed.descriptor, receipt, entries, choice, getattr(args, "_anchor", None),
                   codex_settings=settings)


def _recorded_git_pair(checkout: Checkout, bundle: Bundle) -> tuple[str, str, str, str]:
    """Read a private pair as data. Never run its command or import its environment."""
    journal = Journal(checkout.root, checkout.git_dir)
    journal.check_current()
    journal.check_profile()
    profile = parse_json(_bytes(checkout.profile).decode())
    if (checkout.configured or checkout.shared or checkout.roots != (checkout.root,)
            or "shared_executor" in profile or "shared_git" in profile or profile["root"] != str(checkout.root)
            or "method" not in journal.entries or set(profile["handlers"]) != set(EVENTS)
            or _git(checkout.root, "config", "--get-regexp", r"^hook\.", optional=True)
            or read(checkout.common / SharedPair.state) is not None):
        raise Refusal("Unconfirmed private Git pair.")
    release, = {(e.version, e.revision, e.release) for e in journal.entries.values()}
    _version("v" + release[0], True)
    if any(e.phase != "installed" for e in journal.entries.values()):
        raise Refusal("Unsettled adoption.")
    commands = {}
    for event in EVENTS:
        slot = checkout.slots[event]
        entry = journal.entries[event]
        if (slot != checkout.git_dir / "hooks" / event or entry.target != "hooks/" + event
                or entry.owner != "graphvon" or not os.access(slot, os.X_OK)):
            raise Refusal("Unconfirmed Git slot.")
        file = _required_file(slot)
        if (entry.outcome(file) != "installed" or profile["handlers"][event] != {
                "path": str(slot), "sha256": digest(file.data)}):
            raise Refusal("Git slot differs from the journal or profile.")
        commands[event] = file
    # Only recognize the identical supplied templates used by these two releases.
    command = commands["pre-commit"].data.decode().splitlines()
    words = shlex.split(command[1]) if len(command) == 2 else []
    if len(words) != 7 or not Path(words[1]).is_absolute():
        raise Refusal("Unconfirmed Git interpreter.")
    python = words[1]
    for event, file in commands.items():
        template = bundle.source("integrations/git/" + event)
        if (journal.entries[event].supplied != template.identity()
                or file != _git_hook(event, template, python)):
            raise Refusal("Unconfirmed Git interpreter.")
    journal.check_current()
    return (*release, python)


def _interrupted_comparison(args, checkout: Checkout, choice: _Choice, fd: int | None, target: str) -> str:
    """Keep comparison unavailable. A preparation alone cannot identify today's installation."""
    prefix = f"Interrupted release preparation for {target}."
    retain = (" Preserve the working installation, pins, preparation and journal. Reconcile the "
              "recorded selection and actual Git handlers with their owner before any change.")
    unknown = " Current project release and Git interpreter unconfirmed." + retain
    if fd is None:
        return prefix + " Retained pin unconfirmed." + unknown
    home = choice.home(choice.active)
    with ExitStack() as handles:
        try:
            if home != choice.initial:
                fd = _hold(home, handles, exclusive=False)
            choice.check_pin(choice.active)
            pin = _pin_identity(home)
            installed = _pinned(home, fd)
            installed.release.check_channel()
            prefix += f" Retained pin {installed.release.version}."
            if (choice.pending or read(choice.initial.with_suffix(".upgrade")) is not None
                    or choice.staging and (choice.staging["source"] != pin
                                           or choice.staging["release"]["version"] != target)):
                return prefix + unknown
            source, bundle, _ = _supply(home, fd)
            if source != installed:
                return prefix + unknown
            journal = Journal(checkout.root, checkout.git_dir)
            method = journal.entries["method"]
            if (method.version, method.revision, method.release) != (bundle.version, bundle.revision, bundle.sha):
                pair = _recorded_git_pair(checkout, bundle)
                _current(checkout, choice.initial.name)
                if pair != _recorded_git_pair(checkout, bundle):
                    return prefix + unknown
                journal.check_current()
                choice.check()
                if pin != _pin_identity(home) or read(choice.initial.with_suffix(".upgrade")) is not None:
                    return prefix + unknown
                return (prefix + f" The project journal records {pair[0]} at {pair[1]}, different from the pin. "
                        f"Installed pre-commit and commit-msg select {pair[3]!r}. Runtime not verified." + retain)
            settings = getattr(args, "codex_settings", None)
            binding = _settled(checkout, installed, codex_settings=settings)
            if choice.staging and not choice.preparing:
                if "discard" in choice.staging:
                    return prefix + unknown
                release = Release(**choice.staging["release"])
                selection = _git_selection(home / "selection.json")
                origin = _check_migration(checkout, installed, release, selection)
                record = _required_file(args.record) if args.record else None
                if record and Release.select(parse_json(record.data.decode()), target, release.preview) != release:
                    return prefix + unknown
                destination = choice.home(target)
                _preparation_storage(destination, live_release=_live_preparation_release(origin, release, record))
                if not missing_parents(destination / "pin.json"):
                    held = _hold(destination, handles, exclusive=False)
                    if choice.staging["directory"] is None:
                        if os.listdir(held) or os.listxattr(held):
                            return prefix + unknown
                    elif list(_directory(destination)) != choice.staging["directory"]:
                        return prefix + unknown
            if (binding != _settled(checkout, installed, codex_settings=settings)
                    or pin != _pin_identity(home) or read(choice.initial.with_suffix(".upgrade")) is not None):
                return prefix + unknown
            choice.check()
        except (Refusal, OSError, ValueError, TypeError, AttributeError, KeyError,
                RuntimeError, BadZipFile, subprocess.SubprocessError):
            return prefix + unknown
    return (prefix + " Preserve both installations. If the owner confirms the original target, inputs "
            "and consumers are unchanged, review the original --switch preview before proceeding.")


def _run(args) -> int:
    if getattr(args, "global_tool", False):
        return _global_tool(args)
    checkout = Checkout.discover(Path.cwd())
    scope = _scope(checkout)
    args._observed_root = checkout.root
    initial = Path.home() / ".local/share/graphvon/releases" / scope
    if any(home.is_relative_to(path) or path.is_relative_to(home)
           for home in (initial, initial.with_suffix(".versions"), initial.with_suffix(".switch"))
           for path in (checkout.root, checkout.git_dir)):
        raise Refusal("Keep the private release directory outside the checkout and Git storage.")
    missing = missing_parents(initial / "pin.json")
    switch = getattr(args, "switch", False)
    exclusive = switch or getattr(args, "withdraw", False) or getattr(args, "rebind", False)
    with ExitStack() as handles:
        fd = None if initial in missing else _hold(initial, handles, exclusive=exclusive)
        args._anchor = fd
        choice = _Choice.load(initial)
        if (not getattr(args, "full_upgrade", False) and (switch or exclusive or getattr(args, "apply", False))
                and read(initial.with_suffix(".upgrade")) is not None):
            raise Refusal("A project upgrade is pending. Reconcile --full-upgrade with its original inputs first.")
        finalizing = choice.retiring is not None
        if finalizing and not getattr(args, "withdraw", False):
            raise Refusal("Retirement interrupted. Use --withdraw with the original release and selection.")
        if fd is None and (choice.active != "initial" or ("initial" in choice.pins and not finalizing)) and not (
                getattr(args, "withdraw", False) and "initial" not in choice.pins):
            raise Refusal("Missing original installation. Restore both pinned supplies before retrying.")
        if fd is not None and PREPARATION in os.listxattr(fd):
            if not switch or not getattr(args, "from_bundle", None):
                raise Refusal("Manual reference pending. Repeat --switch with the original direct inputs.")
            return _takeover(args, checkout, choice, missing, descriptor=fd)
        if switch:
            if fd is None:
                if getattr(args, "from_bundle", None):
                    return _takeover(args, checkout, choice, missing)
                raise Refusal("No checkout pin. Switch only a confirmed installation at its original root.")
            if getattr(args, "from_bundle", None):
                original = _pinned(initial, fd)
                record = parse_json(_bytes(args.from_record).decode())
                if (not original.manual or original.bundle != args.from_bundle
                        or (args.from_python is not None and original.python != args.from_python)
                        or Release.select(record, original.release.version, original.release.preview)
                        != original.release):
                    raise Refusal("Manual source differs from the retained original installation.")
            return _switch(args, checkout, choice, fd)
        if choice.preparing or choice.staging:
            requested = choice.preparing or choice.staging["release"]["version"]
            if getattr(args, "check_update", False):
                raise Refusal(_interrupted_comparison(args, checkout, choice, fd, requested))
            raise Refusal(f"Interrupted release preparation. Keep both installations and repeat --switch "
                          f"with the original {requested} record.")
        if choice.pending is not None:
            raise Refusal("Release switch pending. Keep both installations and repeat --switch with the same target.")
        home = choice.home(choice.active)
        if home != initial:
            if not finalizing and fd is not None and ("retirement.json" in os.listdir(fd) or _marker(fd) is not None):
                raise Refusal("Original installation retirement unresolved. Preserve both installations.")
            if missing_parents(home / "pin.json"):
                if not finalizing:
                    raise Refusal("Missing active installation. Restore the selected supply and its pin.")
                fd = None
            else:
                fd = _hold(home, handles, exclusive=exclusive)
        if finalizing:
            # The retired directory may no longer be available as a lock.
            _hold(choice.folder, handles, exclusive=True)
            choice.check()
        elif fd is not None and not (getattr(args, "withdraw", False) and (
                "retirement.json" in os.listdir(fd) or not os.listdir(fd))):
            choice.check_pin(choice.active)
        return _entry(args, checkout, home, fd, missing, choice)


_TOOL_CHECK = """
import contextlib, io, json, runpy, sys, sysconfig
from importlib.metadata import version
from pathlib import Path
import graphvon, yaml

commands = json.loads(sys.argv[1])
for command in commands:
    sys.argv = [command, '--help']
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        try:
            runpy.run_path(command, run_name='__main__')
        except SystemExit as error:
            if error.code not in (None, 0):
                raise RuntimeError('Installed command failed its help invocation')
    if not output.getvalue().strip():
        raise RuntimeError('Installed command produced no help')
print(json.dumps([sys.executable, sys.prefix, sysconfig.get_path('purelib'),
                  version('graphvon'), graphvon.__file__, version('PyYAML'),
                  yaml.__version__, yaml.__file__]))
"""


def _tool_python(environment: Path, data: bytes) -> Path:
    lines = data.decode("utf-8").splitlines()
    if lines and lines[0] == "#!/bin/sh":
        match = re.fullmatch(r"'''exec' (.+) \"\$0\" \"\$@\"", lines[1]) if len(lines) > 2 else None
        words = shlex.split(match[1]) if match and lines[2] == "' '''" else []
        name = words[0] if len(words) == 1 else ""
    else:
        name = lines[0][2:] if lines and lines[0].startswith("#!") else ""
    python = Path(name)
    # Resolving to the same base Python does not establish venv ownership.
    # The executable named by the launcher must belong to this exact bin dir.
    if (not python.is_absolute() or str(python) != name or python.parent != environment / "bin"
            or not re.fullmatch(r"python(?:3(?:\.[0-9]+)?)?", python.name)
            or not python.is_file() or not os.access(python, os.X_OK)
            or python.resolve(strict=True) != (environment / "bin/python").resolve(strict=True)):
        raise Refusal("A global command selects another interpreter. Preserve its owner.")
    return python


def _global_current(args, environment: Path, release: Release, env: dict,
                    retained: File | None = None) -> bool:
    """Verify uv's installed files and exported commands without changing its receipt."""
    if not environment.exists() and not environment.is_symlink():
        return False
    site, = (environment / "lib").glob("python*/site-packages")
    distribution, = metadata.distributions(name="graphvon", path=[str(site)])
    if distribution.version != release.version:
        return False
    python = environment / "bin/python"
    if not python.is_file():
        raise Refusal("The global interpreter is missing. Preserve the tool and reconcile it with uv.")
    origin = parse_json(distribution.read_text("direct_url.json") or "{}")
    hashes = parse_qs(urlsplit(origin.get("url", "")).fragment).get("sha256", [])
    wheel = retained.data if retained else None
    if hashes:
        if hashes != [release.wheel_sha256]:
            raise Refusal("The installed global wheel differs from the trusted release. Preserve both identities.")
    else:
        # Earlier uv selections recorded no wheel hash. Prove their bytes from
        # the trusted offline archive, without unpacking or rewriting metadata.
        if not args.offline:
            raise Refusal("Supply the verified --offline archive to confirm this earlier uv selection.")
        archive = release.obtain([], args.offline)
        if digest(archive) != release.archive_sha256:
            raise Refusal("Archive SHA-256 mismatch.")
        with tarfile.open(fileobj=BytesIO(archive), mode="r:") as supplied:
            members = [item for item in supplied if item.name == release.wheel and item.isfile()]
            if len(members) != 1:
                raise Refusal("Unconfirmed wheel in the supplied archive.")
            wheel = supplied.extractfile(members[0]).read()
        if digest(wheel) != release.wheel_sha256:
            raise Refusal("Wheel SHA-256 mismatch.")
    expected = None
    if wheel is not None:
        with ZipFile(BytesIO(wheel)) as supplied:
            expected = {name: supplied.read(name) for name in supplied.namelist()
                        if not name.endswith("/") and not name.endswith(".dist-info/RECORD")}

    receipt = tomllib.loads(_bytes(environment / "uv-receipt.toml").decode())["tool"]
    declared = {entry.name for entry in distribution.entry_points if entry.group == "console_scripts"}
    commands = receipt["entrypoints"]
    if (not declared or "graphvon-obtain" not in declared
            or len(commands) != len(declared) or {row["name"] for row in commands} != declared
            or any(row.get("from") != "graphvon" for row in commands)):
        raise Refusal("The global commands differ from the installed wheel. Reconcile the uv receipt.")
    exports = [Path(row["install-path"]) for row in commands]
    launchers = [environment / "bin" / row["name"] for row in commands]
    executors = [_tool_python(environment, _bytes(launcher)) for launcher in launchers]

    def observe() -> str:
        files = {}
        for name in ("graphvon", "PyYAML"):
            installed, = metadata.distributions(name=name, path=[str(site)])
            if not installed.files:
                raise Refusal("Missing installed file inventory. Reconcile the global tool with uv.")
            for member in installed.files:
                path = Path(installed.locate_file(member)).resolve(strict=True)
                if not path.is_relative_to(environment):
                    raise Refusal("An installed file leaves the tool environment. Preserve its owner.")
                data = _bytes(path)
                if member.hash:
                    actual = base64.urlsafe_b64encode(bytes.fromhex(digest(data))).decode().rstrip("=")
                    if (member.hash.mode != "sha256" or actual != member.hash.value
                            or (member.size is not None and member.size != len(data))):
                        raise Refusal("An installed global file changed. Preserve it and reconcile with uv.")
                elif not str(member).endswith((".dist-info/RECORD", ".pyc")):
                    raise Refusal("An installed global file has no recorded identity.")
                files[str(path)] = stamp(_required_file(path))
        for package in (site / "graphvon", site / "yaml", site / "_yaml"):
            if any(path.is_file() and "__pycache__" not in path.parts and str(path) not in files
                   for path in package.rglob("*")):
                raise Refusal("Unrecorded global package contents. Preserve them and reconcile their owner.")
        if expected and any(_bytes(site / name) != value for name, value in expected.items()):
            raise Refusal("Installed files differ from the verified wheel. Preserve the global selection.")
        for exported, launcher, executor in zip(exports, launchers, executors):
            if (not exported.is_absolute() or exported.resolve(strict=True) != launcher
                    or not os.access(exported, os.X_OK)):
                raise Refusal("A global command is missing or selects another executor. Reconcile its owner.")
            data = _bytes(launcher)
            if _tool_python(environment, data) != executor:
                raise Refusal("The global command's interpreter changed. Preserve its owner.")
            info = exported.lstat()
            files[str(exported)] = [info.st_mode, info.st_ino, info.st_ctime_ns,
                                    os.readlink(exported) if exported.is_symlink() else digest(data)]
        return content_digest([files, stamp(_required_file(environment / "uv-receipt.toml")),
                               str(python.resolve(strict=True)), digest(python.resolve(strict=True).read_bytes())])

    before = observe()
    result = subprocess.run([executors[0], "-I", "-B", "-c", _TOOL_CHECK, canonical_json(list(map(str, exports)))],
                            env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    if result.returncode or result.stderr:
        raise Refusal("The installed global commands could not be verified. Keep the existing tool.")
    executable, prefix, purelib, version, module, dependency, loaded, yaml = parse_json(result.stdout.decode())
    if ([executable, prefix, purelib, version, module]
            != list(map(str, (executors[0], environment, site, release.version, site / "graphvon/__init__.py")))
            or dependency != loaded or Path(yaml) != site / "yaml/__init__.py"
            or not (_version_key("6.0.3") <= _version_key(dependency) < _version_key("7.0.0"))
            or observe() != before):
        raise Refusal("Global interpreter, dependency or command identity changed. Preserve the installation.")
    return True


def _tool_wheel(path: Path, release: Release, tools: Path, cache: Path) -> File:
    """Keep the verified input separate from uv's replaceable state."""
    if path.name != release.wheel:
        raise Refusal(f"Use the retained {release.wheel} for this release.")
    wheel = _required_file(path)
    if digest(wheel.data) != release.wheel_sha256:
        raise Refusal("The retained tool wheel differs from the trusted release. Restore it and preview again.")
    if any(path.resolve().is_relative_to(root.resolve()) for root in (tools, cache)):
        raise Refusal("Keep the retained wheel outside uv tool and cache storage.")
    # read() excludes links. Protect the name through uv's later open too.
    # A sticky temporary directory protects the owner's private child.
    info = path.lstat()
    if info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise Refusal("Use an owner-controlled tool wheel without group or other write access.")
    for parent in path.parents:
        info = parent.lstat()
        if (info.st_uid not in (0, os.geteuid())
                or (info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX)):
            raise Refusal("Keep the tool wheel in a directory protected against replacement.")
    return wheel


def _global_tool(args, *, selected: Release | None = None, recheck=None) -> int:
    """Let uv own the global command; project supplies remain separately selected."""
    trusted = _required_file(args.record) if args.record else None
    record = parse_json(trusted.data.decode()) if trusted else _lookup(args)[0]
    release = Release.select(record, args.version, args.preview)
    if selected is not None and release != selected:
        raise Refusal("Global tool inputs differ from the one selected project release.")
    entry = _entry_identity()
    cache = Path(os.environ.get("UV_CACHE_DIR") or
                 Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "uv")
    if not cache.is_absolute():
        raise Refusal("Use an absolute uv cache for global tool selection.")
    env, sources = _uv_environment(Path(tempfile.gettempdir()), cache, args.offline)
    for key in ("UV_TOOL_DIR", "UV_TOOL_BIN_DIR"):
        if key in os.environ:
            env[key] = os.environ[key]
    directory = subprocess.check_output(["uv", "tool", "dir", "--no-config"], env=env,
                                        timeout=30, text=True).strip()
    environment = Path(directory) / "graphvon"
    path = args.tool_wheel
    retained = _tool_wheel(path, release, environment.parent, cache) if path else None

    def check_source() -> None:
        if retained and not same_file(retained, _tool_wheel(path, release, environment.parent, cache)):
            raise Refusal("The retained tool wheel changed. Check the supply and preview again.")

    if _global_current(args, environment, release, env, retained):
        check_source()
        if trusted and not same_file(trusted, read(args.record)):
            raise Refusal("The trusted release record changed. Review global selection again.")
        print(canonical_json({"status": "global tool current", "entry": entry, "release": asdict(release),
                              "python": str(environment / "bin/python"), "action": "unchanged"}))
        return 0
    if selected and (Path(sys.prefix).is_relative_to(environment) or Path(__file__).resolve().is_relative_to(environment)):
        raise Refusal("Use an independent verified entry before replacing this running global tool.")
    _unused(None, environment)
    archive = release.obtain(record.get("assets", []), args.offline)
    with tempfile.TemporaryDirectory(prefix="graphvon-tool-") as directory:
        scratch = Path(directory)
        bundle = release.unpack(archive, scratch / "bundle")
        if retained and retained.data != bundle.source(bundle.wheel).data:
            raise Refusal("The retained tool wheel differs from the verified archive.")
        with ZipFile(bundle.folder / bundle.wheel) as wheel:
            if "graphvon/obtain.py" not in wheel.namelist():
                raise Refusal("This release has no obtain entry. Keep a newer entry for project return to 0.3.0.")
        env.update(TMPDIR=str(scratch), TEMP=str(scratch), TMP=str(scratch))
        command = ["uv", "tool", "install", "--reinstall", "--no-config", "--no-python-downloads",
                   "--python", Path(sys.executable).resolve(strict=True), "--no-build", "--link-mode", "copy",
                   *sources, "graphvon @ " + (path or bundle.folder / bundle.wheel).as_uri()
                   + "#sha256=" + release.wheel_sha256]
        if args.offline:
            command.append("--offline")
        print(canonical_json({"action": "select the global command with uv tool install",
                              "release": asdict(release), "project_pins": "independent",
                              "tool_wheel": str(path) if path else "temporary archive extraction",
                              "confirmation": "Coordinate users of the global tool before replacement."}), flush=True)
        if not _confirm(args, "tool"):
            return int(args.coordinated)
        if trusted and not same_file(trusted, read(args.record)):
            raise Refusal("The trusted release record changed. Review global selection again.")
        release.unpack(archive, bundle.folder, True)
        _unused(None, environment)
        check_source()
        if recheck:
            recheck()
        try:
            subprocess.run(command, cwd=scratch, env=env, check=True, timeout=240)
        except (OSError, subprocess.SubprocessError, KeyboardInterrupt) as error:
            raise Refusal("Global tool installation unconfirmed. Inspect uv tool list and the resolved "
                          "commands before retrying or restoring the previous release.") from error
        finally:
            # A failed install may already have replaced the environment.
            try:
                check_source()
            except (OSError, Refusal) as error:
                raise Refusal("Tool wheel unavailable or changed during installation. "
                              "Inspect uv tool list and restore the supply before retrying.") from error
        package, = (environment / "lib").glob("python*/site-packages/graphvon")
        providers = bundle.providers(Runtime(release.version, package, str(environment / "bin/python")))
        if "obtain.py" not in providers:
            raise Refusal("Global package selection is unconfirmed. Inspect uv tool list before retrying.")
        if not _global_current(args, environment, release, env, retained):
            raise Refusal("The selected global entry could not start. Inspect the uv tool installation.")
    # Provider checks and command startup may take time after installation.
    # Reconcile the selected inputs again before reporting a usable tool.
    try:
        check_source()
        if trusted and not same_file(trusted, read(args.record)):
            raise Refusal("The trusted release record changed.")
    except (OSError, Refusal) as error:
        raise Refusal("Global selection is unconfirmed. Inspect uv tool list and verify the "
                      "release record and tool wheel before retrying.") from error
    print(canonical_json({"status": "global tool selected", "entry": entry,
                          "release": asdict(release), "python": str(environment / "bin/python"),
                          "next": "Open a fresh shell and check the resolved graphvon-obtain command."}))
    return 0


def _manual_selection(home: Path, fd: int, profile: File, source: str, *, resume: bool) -> tuple[File, bytes]:
    """Before a pin exists, only this directory and our own publication may be reused."""
    path = home / "selection.json"
    _private(home)
    if (not os.path.samestat(home.lstat(), os.fstat(fd))
            or set(os.listdir(fd)) - {"selection.json", "pin.json"}):
        raise Refusal("Unconfirmed manual preparation. Preserve every name and reconcile its owner.")
    inspect_destination(path, "Manual selection")
    saved = read(path)
    scope = content_digest([str(home), _directory(home), source])
    offered = File(profile.data, 0o600)
    if resume:
        marker = os.getxattr(fd, PREPARATION)
        data = parse_json(marker.decode())
        proof = data.get("file") if isinstance(data, dict) else None
        if (not _selection_proof(proof) or type(data.get("discard")) is not bool
                or data != {"source": scope, "file": proof, "discard": data["discard"]}):
            raise Refusal("Manual preparation changed. Keep the reference and restore its original inputs.")
        if saved is not None:
            if (saved != offered or path.lstat().st_uid != os.geteuid() or not _confirmed(proof, saved)):
                raise Refusal("Manual selection instance changed. Preserve the reference for its owner.")
            if data["discard"] or proof[1] is None:
                # A fresh request can reuse this exact surviving selection.
                # Bind its full stamp after a lost publication readback.
                resumed = {**data, "file": [proof[0], saved.stamp], "discard": False}
                marker = canonical_json(resumed).encode()
                os.setxattr(fd, PREPARATION, marker, os.XATTR_REPLACE)
                os.fsync(fd)
            return saved, marker
        if (proof[1] is not None and not data["discard"]) or "pin.json" in os.listdir(fd):
            raise Refusal("Missing published manual selection. Restore the original reference.")
    else:
        marker = None

    def record(file: File, published: bool) -> None:
        nonlocal marker
        if marker is not None and os.getxattr(fd, PREPARATION) != marker:
            raise Refusal("Manual preparation changed. Keep the original reference.")
        proof = [file.birth or file.stamp, file.stamp if published else None]
        value = canonical_json({"source": scope, "file": proof, "discard": False}).encode()
        os.setxattr(fd, PREPARATION, value, os.XATTR_CREATE if marker is None else os.XATTR_REPLACE)
        os.fsync(fd)
        marker = value

    saved = _change(path, None, offered, location="Manual selection", record=record)
    return saved, marker


def _takeover(args, checkout: Checkout, choice: _Choice, missing: list[Path], *,
              descriptor: int | None = None) -> int:
    """Borrow a proved manual supply; only the new reference belongs to obtain."""
    if choice != _Choice(choice.initial, "initial", None, {}, None):
        # A crash can leave a verified manual reference alongside the
        # target preparation, receipt, or first pending choice.
        if (descriptor is None or choice.active != "initial" or choice.retiring
                or not (choice.staging or choice.preparing or choice.pending)
                or set(os.listdir(descriptor)) != {"selection.json", "pin.json"}):
            raise Refusal("Unsettled obtain records. Restore the original selection before takeover.")
    record = _required_file(args.from_record)
    data = parse_json(record.data.decode())
    version, _ = _identity(data)
    if version not in _DIRECT:
        raise Refusal("Select the exact published direct installation for " + ", ".join(_DIRECT) + ".")
    release = Release.select(data, version, _DIRECT[version].preview)
    profile = _required_file(args.profile)
    selected = _git_selection(args.profile)
    _check_selection_reader(selected, release.version)
    requirements = _handler_requirements(args, checkout, selected)
    if ((getattr(args, "shared_python", None) or getattr(args, "target_shared_python", None))
            and selected.handlers != dict.fromkeys(EVENTS)):
        raise Refusal("Keep the selected local controls. A common handoff requires the supplied pair.")
    python = args.from_python
    if python is None:
        if ("pre-commit" not in selected.handlers or selected.handlers["pre-commit"] is not None
                or checkout.configured or checkout.shared):
            raise Refusal("Supply the original --from-python. Do not infer it from an independent hook.")
        # Discover only the exact supplied private launcher grammar. Shared
        # executors do not establish the manual project's local interpreter.
        lines = _bytes(checkout.slots["pre-commit"]).decode().splitlines()
        tokens = shlex.split(lines[1]) if len(lines) == 2 and lines[0] == "#!/bin/sh" else []
        if (len(tokens) != 7 or tokens[0] != "exec"
                or tokens[2:] != ["-I", "-B", "-m", "graphvon.git_docs", "pre-commit"]):
            raise Refusal("Cannot discover the manual interpreter. Supply its original --from-python.")
        python = Path(tokens[1])
    source = Installation(choice.initial, release, "", -1,
                          {"bundle": str(args.from_bundle), "python": str(python)})
    # Verify original providers and the actual v2 journal before creating any
    # directory or starting an installer. An empty adoption is never a source.
    observed = source.observation(args.profile)
    binding = _settled(checkout, source, args.profile, codex_settings=args.codex_settings, requirements=requirements)
    offer = _switch_target(args, choice, release)
    _check_selection_reader(selected, offer[0].version)
    origin = _check_migration(checkout, source, offer[0], selected)
    if release.version != offer[0].version and not (choice.pending or choice.preparing):
        _preparation_storage(choice.home(offer[0].version),
                             live_release=_live_preparation_release(origin, offer[0], offer[2]))
    print(canonical_json({"preparation": {
        "owner_uid": os.geteuid(), "directory": str(choice.initial),
        "lifetime": "Temporary reference until approval, retained for return after switching. "
                    "Repeat an interrupted --switch with the same inputs. Original supplies stay independent.",
    }}), flush=True)
    with ExitStack() as handles, ExitStack() as cleanup:
        for parent in missing:
            parent.mkdir(mode=0o700)
            cleanup.callback(_prune, parent, parent.lstat())
        fd = descriptor if descriptor is not None else _hold(choice.initial, handles, exclusive=True)
        basis = content_digest([asdict(release), observed, binding, stamp(record)])
        saved, marker = _manual_selection(choice.initial, fd, profile, basis, resume=descriptor is not None)
        if descriptor is not None:
            cleanup.callback(_prune, choice.initial, choice.initial.lstat())

        def discard() -> None:
            # Pending preparation or publication keeps the exact reference for
            # recovery. Unknown children or replaced files are never removed.
            current = _Choice.load(choice.initial)
            if current.saved or current.receipt or current.staging:
                return
            if (set(os.listdir(fd)) - {"selection.json", "pin.json"}
                    or not os.path.samestat(os.fstat(fd), choice.initial.lstat())
                    or os.getxattr(fd, PREPARATION) != marker
                    or not same_file(saved, read(choice.initial / "selection.json"))
                    or not same_file(pin, read(choice.initial / "pin.json"))):
                raise Refusal("Manual reference changed. Preserve the unknown contents for their owner.")
            # Leave this proof on the directory until _prune removes the
            # empty directory. Either unlink may be the last observed effect.
            retiring = canonical_json({**parse_json(marker.decode()), "discard": True}).encode()
            os.setxattr(fd, PREPARATION, retiring, os.XATTR_REPLACE)
            os.fsync(fd)
            _change(choice.initial / "pin.json", pin, None, location="Manual reference")
            _change(choice.initial / "selection.json", saved, None, location="Manual selection")

        if (source.observation(args.profile) != observed
                or _settled(checkout, source, args.profile, codex_settings=args.codex_settings,
                            requirements=requirements) != binding
                or not same_file(record, read(args.from_record))
                or not same_file(profile, read(args.profile))
                or not same_file(saved, read(choice.initial / "selection.json"))
                or os.getxattr(fd, PREPARATION) != marker):
            raise Refusal("Manual inputs changed. Review the original adoption before retrying.")
        source = replace(source, descriptor=fd, seal=source.observation())
        direct_basis = None
        if "pin.json" not in os.listdir(fd):
            _save_record(choice.initial, fd, "pin.json",
                         {"release": asdict(release), "seal": source.seal, "manual": source.manual})
            if descriptor is None:
                # Bind the original inputs captured before copying the selection.
                direct_basis = basis
        pin = _required_file(choice.initial / "pin.json")
        if ("instance" not in _record(choice.initial, "pin.json") or _pinned(choice.initial, fd) != source
                or not same_file(saved, read(choice.initial / "selection.json"))
                or os.getxattr(fd, PREPARATION) != marker):
            raise Refusal("Unconfirmed manual pin. Preserve the preparation and inspect the original inputs.")
        cleanup.callback(discard)
        print(canonical_json({"action": "take over the confirmed manual selection",
                              "python": str(source.python), "bundle": str(source.bundle),
                              "ownership": "Original supplies remain independently owned."}), flush=True)
        return _switch(args, checkout, choice, fd, reference=marker, direct_basis=direct_basis, offer=offer)


def _entry(args, checkout, home, descriptor, missing, choice) -> int:
    fresh = descriptor is None
    journal = checkout.profile.with_name("state.json")
    if getattr(args, "check_git", False):
        if fresh:
            raise Refusal("No checkout pin. Confirm the active installation before checking Git events.")
        installed, _, _ = _supply(home, descriptor)
        return _check_git(args, checkout, choice, installed)
    if getattr(args, "check_update", False):
        if fresh:
            if read(journal) or read(checkout.profile):
                raise Refusal("Existing adoption without a checkout pin. Inspect it with its original environment.")
            raise Refusal("No checkout pin. Confirm the Git root and review installation separately.")
        return _check_update(args, checkout, home, descriptor, choice)
    record = parse_json(_bytes(args.record).decode()) if args.record else None
    if args.record and not isinstance(record, dict):
        raise Refusal("Invalid release record.")
    selection = (_bytes(home / "selection.json") if not fresh and not _selected(args)
                 and read(home / "selection.json") else _requested_selection(args))
    if fresh and args.apply and not _selected(args):
        raise Refusal("First use needs --starter, --git or the project's reviewed --profile.")
    withdraw = getattr(args, "withdraw", False)
    rebind = getattr(args, "rebind", False)
    lifecycle = withdraw or rebind
    if lifecycle:
        if fresh and choice.retiring is None:
            if withdraw and not (read(journal) or read(checkout.profile)):
                kept = _preserved_slots(checkout, _git_selection(args.profile)) if args.profile else {}
                _controls(checkout, home, detached=True, kept=kept,
                          codex_settings=getattr(args, "codex_settings", None))
                print(canonical_json({"status": "no checkout pin", "action": "nothing removed"}))
                return 0
            raise Refusal("No matching private installation. Check the original checkout and Git directory.")
        if (Path(sys.prefix).is_relative_to(home) or Path(sys.executable).is_relative_to(home)
                or Path(__file__).resolve().is_relative_to(home)):
            raise Refusal("Use an independent trusted entry and Python outside the selected installation.")
        if choice.retiring is not None:
            return _resume(args, checkout, home, descriptor, record, selection, choice)
    with ExitStack() as handles, ExitStack() as cleanup, ExitStack() as execution:
        if fresh:
            if read(journal) or read(checkout.profile):
                raise Refusal("Existing adoption. Use its recorded environment for comparison or recovery.")
            cache = _cache(checkout, home.parent)
            print(f"Preparing a private bundle, selection and uv environment in {home}", flush=True)
            for parent in missing:
                parent.mkdir(mode=0o700)
                if parent != home:
                    cleanup.callback(_prune, parent, parent.lstat())
            descriptor = _hold(home, handles, exclusive=True)
            pending = Preparation(home, descriptor)

            def discard() -> None:
                _unused(checkout, home, getattr(args, "codex_settings", None))
                pending.discard()

            cleanup.callback(discard)
            installed = _prepare(args, pending, record, selection, cache)
        else:
            names = set(os.listdir(descriptor))
            if _WITHDRAWAL in names or "retirement.json" in names or (withdraw and not names):
                if not withdraw:
                    raise Refusal("Retirement interrupted. Inspect the remaining supply with --withdraw.")
                return _resume(args, checkout, home, descriptor, record, selection, choice)
            if _marker(descriptor) is not None:
                raise Refusal("Retirement interrupted. Preserve the installation and review --withdraw.")
            if names != _pinned(home, descriptor).names:
                raise Refusal("Unexpected private inventory. Preserve all names and reconcile their owners.")
            retained_selection = _git_selection(home / "selection.json")
            if not rebind and (not read(journal) or (read(checkout.profile) is not None) != retained_selection.needs_profile):
                raise Refusal("Incomplete adoption. Preserve the pin and check the surviving files with the "
                              "owner. Missing bindings alone cannot establish removal or authorize cleanup. "
                              "Only after confirmed full manual withdrawal review --rebind with --record.")
            installed = _retained(args, home, record, selection, descriptor)
            installed.check()
            if _returned_consumers(checkout, Bundle(installed.bundle)):
                if lifecycle:
                    raise Refusal("Reapply the retained newer release before withdrawing or rebinding "
                                  "this returned selection.")
                effective = parse_json(_bytes(checkout.profile).decode()).get("shared_executor")
                shared_python = getattr(args, "shared_python", None)
                if shared_python is None and effective:
                    shared_python = Path(effective["python"])
                with writer(checkout.git_dir):
                    _verify_return(checkout, choice, installed, args._anchor,
                                   codex_settings=getattr(args, "codex_settings", None),
                                   shared_python=shared_python)
                print(canonical_json({"status": "prepared", "release": asdict(installed.release),
                                      "entry": _entry_identity(), "project": str(checkout.root),
                                      "python": str(installed.python),
                                      "verification": "retained newer transition client"}), flush=True)
                return (_pre_commit(descriptor) if args.apply and
                        retained_selection.handlers.get("pre-commit", False) is None else 0)
            if withdraw and "license" not in Journal(checkout.root, checkout.git_dir).entries:
                raise Refusal("No established notice binding for retirement. Keep the installation until "
                              "the checkout owner can verify the original notice and removal evidence.")
            if not rebind:
                if choice.active in choice.pins:
                    _settled(checkout, installed, codex_settings=getattr(args, "codex_settings", None))
                else:
                    journal_state = Journal(checkout.root, checkout.git_dir)
                    if not journal_state.legacy and (not journal_state.entries or any(
                            entry.phase != "installed" or entry.version != installed.release.version
                            for entry in journal_state.entries.values())):
                        raise Refusal("Incomplete adoption or missing release choice. Restore the original records.")
            choice.check()
            if lifecycle:
                retained_slots = _preserved_slots(checkout, retained_selection)
                _controls(checkout, home, detached=rebind, kept=retained_slots,
                          codex_settings=getattr(args, "codex_settings", None))
                pin = read(home / "pin.json")
                entries = _inventory(descriptor, withdrawing=withdraw)
                print(canonical_json({**_resources(home, entries),
                      "action": ("reuse the verified private installation after confirmed manual removal"
                                 if rebind else "withdraw the full selection and retire these private files"),
                      "selected_hooks": sorted(retained_selection.handlers),
                      "review": "Check other consumers and stop all other users through completion. "
                                "Keep required checks in force and retain the project notice."}), flush=True)
        selected = _git_selection(home / "selection.json")
        if _bytes(home / "selection.json") != selection:
            raise Refusal("Selection changed before inspection. Preserve the installation.")
        _check_selection_reader(selected, installed.release.version)
        if (getattr(args, "shared_python", None) and selected.handlers != dict.fromkeys(EVENTS)):
            raise Refusal("Shared Git requires a supplied pair. Keep the selected local profile.")
        kept = _preserved_slots(checkout, selected)
        before_commit = selected.handlers.get("pre-commit", False) is None
        # An unchanged verify already includes the entire preview and the setup checks.
        if fresh and args.apply:
            operation = "apply"
        else:
            operation = "verify" if withdraw or (args.apply and not rebind) else "plan"
        process, plan = installed.inspect(
            execution, operation, codex_settings=getattr(args, "codex_settings", None),
            shared_python=getattr(args, "shared_python", None), coordinated=getattr(args, "coordinated", False),
            shared_owner=getattr(args, "shared_owner", False), checkout=checkout)
        bundle = Bundle(installed.bundle)
        if (plan.get("version") != installed.release.version
                or plan.get("revision") != installed.release.revision
                or plan.get("installed_version") != installed.release.version
                or plan.get("matching_installation") is not True or not is_digest(plan.get("plan_id"))
                or (lifecycle and digest(bundle.source(bundle.wheel).data) != installed.release.wheel_sha256)
                or plan.get("release_sha256") != bundle.sha):
            raise Refusal("The adoption preview does not match the selected release.")
        if lifecycle:
            _require_removal_report(checkout, home, plan, getattr(args, "codex_settings", None))
        items = plan["items"]
        changes = any(item["action"] != "unchanged" for item in items.values())
        if fresh or changes or not args.apply or plan["unmapped"]:
            print(json.dumps(plan, indent=2), flush=True)
        if "license" not in items:
            raise Refusal("No local notice record in this plan. Keep project files untouched and review the "
                          "original adoption with its owner. A retained project profile needs --full-upgrade "
                          "and the independent --requirements to verify an exclusion.")
        targets = _targets(selected)
        if (plan.get("same_release") is not True or plan["unmapped"] or items.keys() != targets.keys()
                or any(item["reason"] or item.get("target") != targets[key]
                       for key, item in items.items())):
            raise Refusal("Comparison only. Reconcile every selected role and notice with its owner.")
        for event, spec in selected.handlers.items():
            if spec is not None and (items[event]["owner"] != "project" or event not in kept
                                     or (items[event].get("local") or {}).get("sha256") != spec["sha256"]):
                raise Refusal("The reviewed project hook is not present at its selected slot.")
        _check_preserved(checkout, kept)
        if withdraw:
            return _withdraw(args, checkout, installed, bundle, plan, pin, selection, record, entries, choice)
        if rebind:
            notice = read(checkout.root / NOTICE)
            if (record is None or plan["removal_order"] or not notice or notice.data != bundle.check_notices().data
                    or any(item["removal"] != "unmanaged" for item in items.values())):
                raise Refusal("Unconfirmed prior withdrawal. Check the original record, notice and remaining bindings.")
            if not _confirm(args, "rebind"):
                return int(args.coordinated)
            choice.check()
            _unchanged(args, checkout, installed, pin, selection, record, entries, detached=True, kept=kept)
            # The completed preview must not count as a live consumer of its
            # own rebind. Start the apply child only after consumer checks and
            # require its fresh plan to match the operator's approval.
            process, refreshed = installed.inspect(
                execution, "apply", codex_settings=getattr(args, "codex_settings", None),
                shared_python=getattr(args, "shared_python", None), coordinated=args.coordinated,
                shared_owner=getattr(args, "shared_owner", False), checkout=checkout)
            if refreshed["plan_id"] != plan["plan_id"]:
                raise Refusal("The plan changed. Review a fresh rebind preview.")
        elif not args.apply:
            return 0
        elif changes and not fresh:
            raise Refusal("The existing adoption needs recovery. Inspect its plan before another change.")
        if fresh:
            if before_commit:
                print("Approval keeps the installation and runs pre-commit on the actual index.", flush=True)
            else:
                print("Approval keeps the installation without invoking any unselected or project handler.",
                      flush=True)
            if input("Type apply to approve the full plan, or press Enter to stop: ") != "apply":
                print("Stopped before applying the plan.")
                return 1
            _current(checkout, home.name)
            if (read(journal) or read(checkout.profile) or checkout.configured
                    or (not getattr(args, "shared_python", None)
                        and ((checkout.shared and selected.handlers)
                             or any(read(checkout.slots[name]) for name, spec in selected.handlers.items()
                                    if spec is None)))
                    or _requested_selection(args) != selection
                    or (args.record and parse_json(_bytes(args.record).decode()) != record)):
                raise Refusal("Inputs changed. Review a fresh preview.")
            pending.check()
        if fresh or rebind:
            if _preserved_slots(checkout, selected) != kept:
                raise Refusal("Independent Git slots changed after preview. Confirm the selection again.")
            result, verification = installed.adopt(process, plan["plan_id"], cleanup if fresh else None)
            print(canonical_json(result), flush=True)
            if result.get("status") != "done":
                return 1
        else:
            verification = plan

        if verification.get("status") != "prepared":
            print(canonical_json(verification))
            return 1
        _pair(checkout, installed, bundle, selected)
        if _preserved_slots(checkout, selected) != kept:
            raise Refusal("An independent slot changed during adoption. Check the retained installation.")
        choice.check()
        outcome = {"status": "prepared", "binding": verification["binding"]}
        if selected.handlers != dict.fromkeys(EVENTS):
            outcome.update(selected_hooks=sorted(selected.handlers),
                           next="Observe each selected role. Preparation alone does not verify execution.")
        print(canonical_json(outcome), flush=True)
        return _pre_commit(descriptor) if before_commit else 0


def _observe_request(root: Path, operation: str, outcome: str, started: int) -> None:
    try:
        elapsed = (perf_counter_ns() - started) // 1_000_000
        from graphvon.feedback_store import observe

        observe(root, operation, outcome, elapsed)
    except Exception:
        # A standalone entry may have no optional store or writable state.
        pass


def _recover(argv: list[str]) -> int:
    from graphvon.recovery import recover, recover_shared

    parser = argparse.ArgumentParser(prog="graphvon-obtain --recover", allow_abbrev=False,
                                     description="Review the original direct 0.4.0 or 0.4.1 installation in place.")
    parser.add_argument("--from-bundle", type=Path, required=True)
    parser.add_argument("--from-python", type=Path, required=True)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--profile", type=Path)
    selection.add_argument("--shared-profile", nargs=2, type=Path, action="append",
                           metavar=("ROOT", "SELECTION"),
                           help="repeat for every selected worktree, using --from-python for the shared executor")
    parser.add_argument("--old-device", type=int, help="previous decimal device number of the common Git volume")
    parser.add_argument("--shared-owner", action="store_true", help="confirm the common Git owner's approval")
    parser.add_argument("--codex-settings", type=Path)
    parser.add_argument("--accept-current", metavar="PLAN", help="accept the reviewed current instances as NEW")
    parser.add_argument("--coordinated", action="store_true")
    args = parser.parse_args(argv)
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        parser.error("Use an isolated, bytecode-free release entry.")
    if args.coordinated != (args.accept_current is not None):
        parser.error("Use --coordinated together with --accept-current PLAN.")
    if args.shared_profile:
        if args.old_device is None or args.codex_settings or args.shared_owner != args.coordinated:
            parser.error("Shared Git recovery needs --old-device, no client settings and "
                         "--shared-owner on acceptance only.")
    elif args.old_device is not None or args.shared_owner:
        parser.error("Use --old-device and --shared-owner only with --shared-profile.")
    started = perf_counter_ns()
    try:
        inputs = (Path.cwd(), args.from_bundle.absolute(), args.from_python.absolute())
        if args.shared_profile:
            profiles = [(root.absolute(), profile.absolute()) for root, profile in args.shared_profile]
            result = recover_shared(*inputs, profiles, args.old_device, decision=args.accept_current,
                                    coordinated=args.coordinated, shared_owner=args.shared_owner)
        else:
            result = recover(*inputs, args.profile.absolute(),
                             args.codex_settings.absolute() if args.codex_settings else None,
                             args.accept_current, args.coordinated)
    except Refusal as error:
        reason = str(error)
    except (KeyboardInterrupt, EOFError):
        reason = "Interrupted. Inspect the journal and retained evidence before retrying."
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError,
            BadZipFile, subprocess.SubprocessError):
        reason = "Could not confirm the selected installation."
    else:
        print(canonical_json({"entry": _entry_identity(), **result}))
        # On early refusal the recovery reader may never have verified the root.
        _observe_request(inputs[0], "recover", "ok", started)
        return 0
    print(canonical_json({"status": "recovery unconfirmed", "reason": reason,
                          "next": "Keep files, the journal and earlier evidence. Ask the checkout owner "
                                  "to inspect the original selection and preview again."}), file=sys.stderr)
    return 2


def _recover_pin(argv: list[str]) -> int:
    from graphvon.recovery import recover_pin

    parser = argparse.ArgumentParser(
        prog="graphvon-obtain --recover-pin", allow_abbrev=False,
        description="Review a clean replacement of an Alpha 4 installation affected by pre-push.")
    parser.add_argument("--record", required=True, type=Path, help="Original published Alpha 4 release JSON")
    parser.add_argument("--offline", required=True, type=Path, help="Verified local supply for that release")
    parser.add_argument("--profile", required=True, type=Path, help="Independently retained project selection")
    parser.add_argument("--accept-current", metavar="PLAN", help="Explicitly accept the reviewed replacement")
    parser.add_argument("--coordinated", action="store_true", help="Confirm conflicting uses have stopped")
    args = parser.parse_args(argv)
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        parser.error("Use a separate verified client with -I -B.")
    if args.coordinated != (args.accept_current is not None):
        parser.error("Supply --accept-current PLAN and --coordinated together after reviewing the plan.")
    if args.accept_current is not None and not is_digest(args.accept_current):
        parser.error("Provide the complete reviewed plan ID.")
    try:
        result = recover_pin(Path.cwd(), args.record.absolute(), args.offline.absolute(),
                             args.profile.absolute(), decision=args.accept_current, coordinated=args.coordinated)
    except Refusal as error:
        reason = str(error)
    except (KeyboardInterrupt, EOFError):
        reason = "The recovery was interrupted. Inspect the retained operation before continuing."
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError,
            BadZipFile, subprocess.SubprocessError):
        reason = "The selected release and its recovery inputs could not be confirmed."
    else:
        print(canonical_json({"entry": _entry_identity(), **result}))
        return 0
    print(canonical_json({"status": "recovery unconfirmed", "reason": reason,
                          "next": "Keep the original inventory, policy and recovery records. "
                                  "Review the same recovery from an independent client."}), file=sys.stderr)
    return 2


def main(argv: list[str] | None = None, *, management=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if management is None and argv[:1] == ["manage"]:
        from graphvon import manage
        return manage.main(argv[1:])
    if management is None and argv[:1] == ["--recover"]:
        return _recover(argv[1:])
    if management is None and argv[:1] == ["--recover-pin"]:
        return _recover_pin(argv[1:])
    parser = argparse.ArgumentParser(prog="graphvon-obtain", description=__doc__, allow_abbrev=False)
    parser.epilog = ("For in-place direct 0.4.0 or 0.4.1 recovery, use graphvon-obtain --recover --help. "
                     "For an affected Alpha 4 pin, use graphvon-obtain --recover-pin --help.")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--preview", metavar="VERSION", help="exact published preview")
    target.add_argument("--stable", metavar="VERSION", nargs="?", const="",
                        help="exact stable version or highest stable on first use, --check-update or --switch")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--starter", action="store_true",
                           help="full default method, templates, skills and supplied Git pair; Codex stays disabled")
    selection.add_argument("--git", action="store_true", help="starter method and supplied Git pair")
    selection.add_argument("--profile", type=Path, help="reviewed project selection and its exact Git and client roles")
    parser.add_argument("--record", type=Path, help="independently trusted GitHub release JSON")
    parser.add_argument("--offline", type=Path, metavar="DIR",
                        help="local supply, only --record is read for --check-update")
    parser.add_argument("--tool-wheel", type=Path, metavar="PATH",
                        help="reuse the verified absolute wheel path with --global-tool and --offline")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check-update", action="store_true",
                        help="compare release metadata using the retained selection without installing or running hooks")
    action.add_argument("--global-tool", action="store_true",
                        help="preview a verified global uv tool install; --coordinated offers confirmation")
    action.add_argument("--check-git", action="store_true",
                        help="run just the selected supplied Git events. Never stage or commit")
    parser.add_argument("--message", type=Path, help="approved message file when checking commit-msg")
    for event in EVENTS:
        parser.add_argument("--expect-" + event, choices=("passed", "warning", "blocked"),
                            help="expected fresh decision for --check-git (default: passed)")
    action.add_argument("--switch", action="store_true",
                        help="preview a compatible v2 switch using the recorded selection. "
                             "Add --coordinated for approval. Retry the same target after interruption. "
                             "Keep both installations and select the earlier release to return")
    action.add_argument("--full-upgrade", action="store_true",
                        help="upgrade the recorded project to one release and verify every required provider. "
                             "Preview first, then use --coordinated to approve the displayed changes")
    parser.add_argument("--requirements", type=Path, help="project roles, behavior cases and scoped decisions")
    parser.add_argument("--observations", type=Path, help="automatic observations for this full upgrade binding")
    parser.add_argument("--target-shared-python", type=Path,
                        help="independent verified target executor for all selected common Git profiles")
    parser.add_argument("--direct-participant", action="append", type=Path, default=[],
                        help="reviewed JSON for one unpinned shared worktree, repeat for additional participants")
    parser.add_argument("--push-owner", action="store_true",
                        help="confirm authority to transfer the existing owned pre-push launcher")
    parser.add_argument("--tool-owner", action="store_true",
                        help="include uv's exported commands in this upgrade using the same trusted --record")
    parser.add_argument("--from-bundle", type=Path, help="verified original bundle for takeover")
    parser.add_argument("--from-python", type=Path, help="original manual environment's absolute bin/python")
    parser.add_argument("--from-record", type=Path,
                        help="trusted release JSON for takeover of " + ", ".join(_DIRECT))
    parser.add_argument("--codex-settings", type=Path, help="reviewed client inventory for the coordinated switch")
    parser.add_argument("--shared-python", type=Path, help="verified common Git executor; retained on a group switch")
    parser.add_argument("--shared-bundle", type=Path, help="verified release of a retained common Git executor")
    parser.add_argument("--shared-owner", action="store_true", help="confirm ownership for initial shared pair setup")
    action.add_argument("--apply", action="store_true", help="confirm changes and run pre-commit only if supplied and selected")
    action.add_argument("--withdraw", action="store_true", help="preview full withdrawal and private retirement")
    action.add_argument("--rebind", action="store_true", help="review reuse after confirmed full manual removal")
    parser.add_argument("--coordinated", action="store_true",
                        help="offer confirmation after pausing all other consumers and writers")
    args = parser.parse_args(argv)
    if management is not None:
        if (not args.coordinated or not (args.switch or args.full_upgrade)
                or not (args.stable or args.preview) or args.tool_owner or args.global_tool or args.tool_wheel):
            parser.error("Management requires a coordinated switch or full upgrade to one exact release.")
        args._management = management
    if not args.full_upgrade and (args.requirements or args.observations or args.target_shared_python
                                  or args.direct_participant
                                  or args.push_owner or args.tool_owner):
        parser.error("project requirements, observations and provider transfers require --full-upgrade")
    if args.full_upgrade:
        # Keep the normal installation, migration, pin and recovery boundary.
        args.switch = True
        if args.tool_owner and not args.record:
            parser.error("--tool-owner requires the same trusted --record as the project")
        if args.direct_participant and not args.target_shared_python:
            parser.error("--direct-participant requires --target-shared-python")
        args.direct_participant = [path.absolute() for path in args.direct_participant]
        if args.shared_owner and not args.target_shared_python:
            parser.error("--full-upgrade --shared-owner requires --target-shared-python")
        if (args.shared_owner or args.push_owner) and not args.coordinated:
            parser.error("provider changes require --coordinated")
    manual = (args.from_bundle, args.from_python, args.from_record)
    if any(manual) and (not args.from_bundle or not args.from_record or not args.switch or not args.profile):
        parser.error("manual takeover requires --switch, --from-bundle, --from-record and --profile")
    if args.shared_bundle and not (args.switch and args.shared_python):
        parser.error("--shared-bundle requires --switch and --shared-python")
    if args.shared_owner and not args.full_upgrade and (
            not args.shared_python or not (args.apply or args.withdraw) or not args.coordinated):
        parser.error("--shared-owner requires --shared-python, --apply or --withdraw, and --coordinated")
    if args.starter and args.codex_settings:
        parser.error("--starter disables Codex; opt in with a reviewed --profile and --codex-settings")
    if args.tool_wheel and not ((args.global_tool or args.tool_owner) and args.offline and args.tool_wheel.is_absolute()):
        parser.error("--tool-wheel requires --global-tool or --tool-owner, --offline and an absolute wheel path")
    if args.global_tool and (_selected(args) or args.shared_python or args.codex_settings):
        parser.error("global tool selection takes no project selection or consumer inputs")
    if not (args.global_tool or args.check_update or args.check_git or args.switch or args.apply or _selected(args)):
        parser.error("one of the arguments --starter --git --profile is required")
    if not args.check_git and (args.message or args.expect_pre_commit or args.expect_commit_msg):
        parser.error("--message and expected decisions require --check-git")
    if args.coordinated and not (args.withdraw or args.rebind or args.switch or args.apply or args.global_tool):
        parser.error("--coordinated requires --withdraw, --rebind, --switch or --apply")
    if args.rebind and not args.record:
        parser.error("--rebind requires the independently trusted --record")
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        parser.error("Use python -I -B with the trusted release entry.")
    started = perf_counter_ns()
    code = _execute(args)
    root = getattr(args, "_observed_root", None)
    if root is not None and not args.rebind:
        operations = ("check_update", "check_git", "full_upgrade", "switch", "withdraw", "apply")
        operation = next((name for name in operations if getattr(args, name)), "preview")
        outcome = getattr(args, "_observed_failure", "held" if code else "ok")
        _observe_request(root, operation, outcome, started)
    return code


def _execute(args: argparse.Namespace) -> int:
    try:
        args.version = args.preview if args.preview is not None else args.stable
        args.preview = args.preview is not None
        if args.version or args.preview:
            _version("v" + args.version, args.preview)
        for key in ("record", "offline", "profile", "message", "from_bundle", "from_python", "from_record",
                    "codex_settings", "shared_python", "shared_bundle", "target_shared_python",
                    "requirements", "observations"):
            if path := getattr(args, key):
                setattr(args, key, path.absolute())
        return _run(args)
    except EmptyChannel as error:
        print(canonical_json({"status": "no stable release", "reason": str(error)}), file=sys.stderr)
        return 1
    except _ProjectHookConflict as error:
        print(canonical_json({"status": "full upgrade unconfirmed", "reason": str(error),
                              "next": "Keep the installation, hooks and journals intact. Review the effective "
                                      "Git paths and consumers with the hook owner before a local upgrade."}),
              file=sys.stderr)
        return 2
    except Refusal as error:
        reason = str(error)
    except (KeyboardInterrupt, EOFError):
        reason = "Interrupted. Inspect any retained installation and recovery journal before retrying."
        args._observed_failure = "unknown"
    except OSError as error:
        reason = f"Checkout or storage operation failed ({error.strerror}). Check paths and permissions."
        args._observed_failure = "error"
        if args.withdraw:
            reason += " Review --withdraw if a retirement record survives."
    except (ValueError, TypeError, KeyError, AttributeError, RuntimeError, BadZipFile,
            tarfile.TarError, subprocess.SubprocessError):
        reason = "Unavailable. Check release inputs, private storage, uv dependencies and adoption state."
        args._observed_failure = "error"
    if args.full_upgrade:
        print(canonical_json({"status": "full upgrade unconfirmed", "reason": reason,
                              "next": "Keep supplies, policies and journals. Confirm the previous writer stopped, "
                                      "then repeat --full-upgrade with the same release and participant inputs."}),
              file=sys.stderr)
    elif args.switch:
        print(canonical_json({"status": "switch unconfirmed", "reason": reason,
                              "next": "Keep both installations and the journal. Resolve conflicting inputs "
                                      "and preview --switch again with the same release record."}), file=sys.stderr)
    elif args.withdraw or args.rebind:
        print(canonical_json({"status": "retirement or reuse unconfirmed", "reason": reason,
                              "next": "Preserve surviving files. Inspect bindings and the recovery record "
                                      "with the owner before retrying."}), file=sys.stderr)
    elif args.check_git:
        print(canonical_json({"status": "events unconfirmed", "reason": reason,
                              "next": "Keep the selected release. Resolve setup or input changes and repeat --check-git."}),
              file=sys.stderr)
    elif args.check_update:
        print(canonical_json({"status": "unavailable", "reason": reason,
                              "next": "Keep existing checks in place. Resolve the reported input before comparing again."}),
              file=sys.stderr)
    else:
        print(canonical_json({"status": "unavailable", "reason": reason}), file=sys.stderr)
    return 2


def console() -> int:
    """The installed launcher re-enters its own environment before operational work."""
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        os.execv(sys.executable, [sys.executable, "-I", "-B", "-m", "graphvon.obtain", *sys.argv[1:]])
    return main()


if __name__ == "__main__":
    raise SystemExit(main())
