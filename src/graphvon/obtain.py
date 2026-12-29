"""Obtain, compare or explicitly switch a pinned direct release in this checkout."""

from __future__ import annotations

import argparse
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
from time import monotonic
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
    DIRECT_040, DIRECT_041, DIRECT_050, DIRECT_051, DIRECT_052, Installation as TransitionInstallation,
    Transition, _PREVIEWS_FOR_060,
    _MATERIAL_MANIFEST, _SharedTransfer, _check_monitor, _confirmed, _reader_access, _reverse_transition,
)


REPOSITORY = "YuriyKrasilnikov/graphvon-kit"
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
GIT_ONLY = {"version": 1, "templates": {}, "skills": {}, "codex": False}
SUPPLY = {"venv", "bundle", "selection.json"}
RETIREMENT = "user.graphvon.retirement"
PREPARATION = "user.graphvon.preparation"
_TRANSITION_NOTICE_SECONDS = 240

# A version label alone cannot authenticate a manual installation.
# Bind each published manifest to its exact distribution archive.
_DIRECT = {
    "0.3.0": (_MATERIAL_MANIFEST, "7ef9caccc9c3114a0ead64c335ccd43cf8c1ef5d5baa5169008c2aa6d2752876"),
    "0.4.0": (DIRECT_040, "fe63c529b7d90540cfe1713ec066c09be4e6cc8299ca3d090e4288a4b7bf4c6f"),
    "0.4.1": (DIRECT_041, "91700cc24ee57ef85dcf50f3435adb31038d03ca6ae5a5e6d90834619628617b"),
    "0.5.0": (DIRECT_050, "ebed3b5f44ee390a65adaef9970789134cd62aa83e24a9291fe2ee6c6953cf83"),
    "0.5.1": (DIRECT_051, "3915e44923d3eee6a6d5fc67cfd0ea64e6e42399a1b58116ca192c2c657eacee"),
    "0.5.2": (DIRECT_052, "6b153347a0ccba34abba8dc2f8e3897c20d29ca68ab43fbaa23c9fc5332dd440"),
}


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


def _version(tag: object, preview: bool) -> str:
    suffix = r"(?:(?:a|b|rc)(?:0|[1-9][0-9]*))?" if preview else ""
    if not isinstance(tag, str) or not re.fullmatch("v" + VERSION + suffix, tag):
        raise Refusal("Unknown release tag or incompatible channel.")
    return tag[1:]


def _version_key(version: str) -> tuple[int, ...]:
    """Order validated tags numerically, with a, b and rc before the plain version."""
    base, *suffix = re.split("(a|b|rc)", version)
    stage, number = suffix or ("", "0")
    return (*map(int, base.split(".")), ("a", "b", "rc", "").index(stage), int(number))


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
    return version, preview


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

    def obtain(self, assets: list, offline: Path | None) -> bytes:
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
               prepared: Callable[[], None] | None = None) -> Bundle:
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
        subprocess.run(["uv", *args, *common], cwd=home, env=env, check=True, timeout=180)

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


@dataclass
class Preparation:
    """Hold the new directory open across the operator's decision."""

    home: Path
    descriptor: int
    seal: str | None = None
    cleanup_seal: str | None = None
    selection: File | None = None

    def check(self) -> None:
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
    report([origins, plan.verify() if operation == 'verify' else plan.preview()])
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
        if (not self.release.preview
                or (bundle.sha, self.release.archive_sha256) != _DIRECT.get(self.release.version)
                or bundle.version != self.release.version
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
            raise Refusal("The retained installation changed. Preserve it and reconcile before use.")

    def inspect(self, execution: ExitStack, operation: str, *, codex_settings: Path | None = None,
                shared_python: Path | None = None, coordinated: bool = False,
                shared_owner: bool = False, checkout: Checkout | None = None) -> tuple[subprocess.Popen, dict]:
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
        command = [self.python, "-I", "-B", "-c", _ADOPTION,
                   self.bundle, self.home / "selection.json", operation, canonical_json(options)]
        process = execution.enter_context(subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, pass_fds=(self.descriptor,),
        ))
        execution.callback(process.kill)
        origins, plan = _response(process)
        if operation != "apply" and process.wait(timeout=120):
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

    bundle = release.unpack(data, home / "bundle", resume, prepared=prepared)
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
    choice = Selection.load(profile, None)
    if choice.handlers != dict.fromkeys(EVENTS):
        raise Refusal("Select the supplied Git pair, or use the manual adoption route. "
                      "Use graphvon.adopt for individual events, verified local handlers or a client alone.")
    return choice


def _selection(profile: Path | None, starter: bool = False) -> bytes:
    if profile is None:
        # Omitted maps deliberately retain the adoption parser's full defaults.
        return canonical_json({"version": 1, "codex": False} if starter else GIT_ONLY).encode()
    _git_selection(profile)
    return _bytes(profile)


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
               withdrawing: bool = False) -> dict:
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


def _unused(checkout: Checkout | None, home: Path, codex_settings: Path | None = None) -> None:
    """Disprove retirement on observed consumers; approval still covers quiescence."""
    names = [os.fsencode(home)]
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
        if file and any(name in file.data for name in names):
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
            if any(name in command or any(name in location for location in locations) for name in names):
                raise Refusal("A running consumer still uses this installation. Keep it and retry after it exits.")
        except (FileNotFoundError, ProcessLookupError):
            continue
        except PermissionError as error:
            raise Refusal("Running consumer visibility is incomplete. Preserve the supply before retrying.") from error


def _controls(checkout: Checkout, home: Path, *, detached: bool) -> None:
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
        journal = checkout.profile.with_name("state.json")
        for path in (journal, checkout.profile, *(() if checkout.shared else checkout.slots.values())):
            inspect_destination(path, str(path), journal=path == journal)
            if read(path):
                raise Refusal(f"Remaining binding at {path}. Finish recovery with the recorded release.")
        _unused(checkout, home)


def _pair(checkout: Checkout, installed: Installation, bundle: Bundle) -> None:
    _current(checkout, _installation_scope(installed.home))
    if checkout.configured:
        raise Refusal("Check the effective hook slots with their owner.")
    profile = parse_json(_bytes(checkout.profile).decode())
    if shared := profile.get("shared_executor"):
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
    for event, slot in checkout.slots.items():
        expected = _git_hook(event, bundle.source("integrations/git/" + event), str(installed.python))
        if slot != checkout.common / "hooks" / event or read(slot) != expected:
            raise Refusal("Unexpected handler or interpreter. Check the effective Git pair.")


def _adoption_binding(checkout: Checkout, bundle: Bundle, choice: Selection,
                      client: Bundle | None = None) -> str:
    """Check the recorded effects without loading the selected environment or running Git events."""
    journal = Journal(checkout.root, checkout.git_dir)
    targets = {
        "license": NOTICE, "method": choice.method,
        **{"template:" + key: path for key, path in choice.templates.items()},
        **{"skill:" + key: path for key, path in choice.skills.items()},
        "profile": str(checkout.profile.relative_to(checkout.git_dir)),
        **{event: "hooks/" + event for event in EVENTS},
    }
    if choice.codex:
        targets["codex"] = CODEX
    profile_entry = journal.entries.get("profile")
    if profile_entry and "shared_git" in profile_entry.dependencies:
        for event in EVENTS:
            targets.pop(event)
    if journal.entries.keys() != targets.keys():
        raise Refusal("Incomplete adoption. Inspect the journal and selection with the recorded release.")
    profile = parse_json(_bytes(checkout.profile).decode())
    selected = {name: getattr(choice, name) for name in
                ("method", "templates", "skills", "documents", "message", "sources")}
    selected.update(root=str(checkout.root),
                    method_sha256=journal.entries["method"].installed["sha256"])
    if (any(profile.get(name) != value for name, value in selected.items())
            or profile.get("pre_action") != choice.pre_action
            or profile.get("project_templates", {}) != choice.project_templates):
        raise Refusal("Changed project selection. Restore the bound inputs or have their owner "
                      "reconcile the original adoption before preparing an installation.")
    stamps = {}
    for key, target in targets.items():
        entry = journal.entries[key]
        if key in choice.project_roles and (entry.owner != "project" or entry.source != target
                                            or entry.installed["sha256"] != choice.project_roles[key]):
            raise Refusal("Changed project role. Restore the reviewed material and selection before retrying.")
        supplier = client if key == "codex" and client is not None else bundle
        path = checkout.destination(key, target)
        inspect_destination(path, journal.location(path))
        local = read(path)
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
    if profile.get("records", {}) != records:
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
    _version("v" + release.version, release.preview)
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
        _pair(checkout, installed, bundle)
        binding = _adoption_binding(checkout, bundle, choice)
    else:
        binding = _settled(checkout, installed)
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
        _version("v" + release.version, release.preview)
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
    if (installed.release.version in {"0.5.0", "0.5.1", "0.5.2"}
            and (not installed.release.preview
                 or (bundle.sha, installed.release.archive_sha256) != _DIRECT[installed.release.version])):
        raise Refusal("Restore the published " + installed.release.version + " release and its verified pin.")
    _reader_access(package, installed.release.version)
    providers = bundle.providers(runtime)
    required = GIT_MODULES | (set() if bundle.sha == _MATERIAL_MANIFEST else {"transition.py"})
    if not required <= providers.keys():
        raise Refusal("Require verified Git providers and a compatible transition client. Keep the original checks.")


def _settled(checkout: Checkout, installed: Installation, profile: Path | None = None) -> str:
    journal = Journal(checkout.root, checkout.git_dir)
    if read(journal.path) is None or read(checkout.profile) is None:
        raise Refusal("Incomplete adoption. Restore the original journal and profile before retrying. "
                      "Only after confirmed full manual withdrawal review --rebind with --record.")
    journal.check_current()
    profile_entry = journal.entries.get("profile")
    keys = ("profile",) if profile_entry and "shared_git" in profile_entry.dependencies else (*EVENTS, "profile")
    if journal.legacy or any(key not in journal.entries or journal.entries[key].owner != "graphvon"
                             for key in keys):
        raise Refusal("Require a settled version 2 adoption with Graphvon's recorded Git pair.")
    bundle = Bundle(installed.bundle)
    _pair(checkout, installed, bundle)
    selection = profile or installed.home / "selection.json"
    selected = _git_selection(selection)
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
                break
        if client is None:
            raise Refusal("Keep the newer pinned client required by the returned selection.")
        choice.check()
    binding = _adoption_binding(checkout, bundle, selected, client)
    journal.check_current()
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
            with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  pass_fds=descriptors) as process:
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


def _transition(source: Installation, target: Installation, plan: dict | None = None, *,
                codex_settings: Path | None = None, shared_python: Path | None = None,
                shared_bundle: Path | None = None, phase: str | None = None) -> dict:
    operation = plan["operation"] if plan else "preview"

    original, destination = Bundle(source.bundle).sha, Bundle(target.bundle).sha
    reverse = _reverse_transition(original, destination)
    previous, client = (target, source) if reverse else (source, target)
    prior = destination if reverse else original
    if prior in _PREVIEWS_FOR_060 and client.release.version != "0.6.0":
        raise Refusal(f"Use the verified 0.6.0 client for the published {_PREVIEWS_FOR_060[prior]} installation.")
    if {original, destination} == {DIRECT_050, DIRECT_051}:
        # The original 0.5.1 client requires identical modes across kits.
        # Run this verified entry's transition with the two original
        # installations. Each still executes its own provider checks.
        if _entry_identity()["version"] not in {None, "0.6.0"}:
            raise Refusal("Use the verified 0.6.0 graphvon-obtain for this release pair.")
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
        if plan:
            command.extend(["--plan", plan["plan_id"], "--coordinated"])
        report = _transition_report(command, (source.descriptor, target.descriptor),
                                    phase or operation, target.release.version)
    if shared_bundle is not None and report.get("shared_pair", {}).get("manifest") != Bundle(shared_bundle).sha:
        raise Refusal("Shared executor release changed. Preserve its original kit and preview again.")
    for role, installation in (("from", source), ("to", target)):
        release = installation.release
        bundle = Bundle(installation.bundle)
        side = report[role]
        if ((side["version"], side["revision"], side["manifest"], side["wheel"])
                != (release.version, release.revision, bundle.sha, release.wheel_sha256)):
            raise Refusal("Transition release identity differs from the verified installation.")
    selection = Selection.load(source.home / "selection.json", None)
    selected = {"license", "method", "profile", *EVENTS,
                *("template:" + key for key in selection.templates),
                *("skill:" + key for key in selection.skills)}
    if selection.codex:
        selected.add("codex")
    if (not is_digest(report["plan_id"]) or report["operation"] not in {"apply", "resume"}
            or report["git_pair"] is not True
            or any(effect["item"] not in selected for effect in report["effects"])
            or (plan and (report["plan_id"] != plan["plan_id"] or report["status"] != "done"
                          or report["operation"] != operation))):
        raise Refusal("Unexpected switch effects or result. Preserve the project and review both releases.")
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
                   shared_python: Path | None = None, transition: dict | None = None) -> None:
    before = _settled(checkout, target)
    if transition is not None and transition.get("status") != "unchanged":
        raise Refusal("Verify this selection with a fresh unchanged transition preview.")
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
        if _settled(checkout, target) != before:
            raise Refusal("Destination changed during transition verification. Review the same switch again.")
        return
    with ExitStack() as execution:
        _, report = target.inspect(execution, "verify", codex_settings=codex_settings,
                                   shared_python=shared_python, checkout=checkout)
    if (report.get("status") != "prepared" or report.get("same_release") is not True
            or report.get("matching_installation") is not True or report["unmapped"]
            or report["version"] != target.release.version or report["revision"] != target.release.revision
            or report["release_sha256"] != Bundle(target.bundle).sha
            or report["installed_version"] != target.release.version or _settled(checkout, target) != before):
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
root, message = Path.cwd(), Path(sys.argv[1])
if provider.check_setup(root, staged=True):
    raise ValueError("Incomplete Git setup")
profile = provider.read_profile(root)
index = provider._index(root, profile)
# The original reader reports read failures as ordinary rule diagnostics.
# Qualify every selected input before accepting any blocked or warning result.
for rule in profile["documents"]:
    provider.scan_markdown(provider._project_file(root, rule["path"], index).decode("utf-8"))
data = provider._ordinary(message)
data.decode("utf-8")
if provider._SCISSORS in data:
    marker = provider._git(root, "stripspace", "--comment-lines", data=provider._SCISSORS)
    data = b"" if data.startswith(marker) else data.partition(b"\\n" + marker)[0]
provider._git(root, "stripspace", "--strip-comments", data=data).decode("utf-8")

events = {}
for event in provider.EVENTS:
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
    """Observe exactly the supplied pair on the approved index and message, without changing either."""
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
    message = _required_file(args.message)
    trusted = _required_file(args.record) if args.record else None
    profile = _required_file(args.profile) if args.profile else None
    binding = _settled(checkout, installed)
    effective = parse_json(_bytes(checkout.profile).decode()).get("shared_executor")
    git_python = Path(effective["python"]) if effective else installed.python
    index = _git(checkout.root, "ls-files", "--stage", "-z")

    def check() -> dict:
        choice.check()
        choice.check_pin(choice.active)
        installed.check()
        if (_settled(checkout, installed) != binding
                or _git(checkout.root, "ls-files", "--stage", "-z") != index
                or not same_file(message, read(args.message))
                or (trusted and not same_file(trusted, read(args.record)))
                or (profile and not same_file(profile, read(args.profile)))):
            raise Refusal("Event inputs changed. Review the index, message and active selection before repeating both checks.")
        # Use this release's readers, including the original wheel's API.
        # Setup and unreadable inputs cannot qualify as project-rule outcomes.
        result = subprocess.run(
            [git_python, "-I", "-B", "-c", _GIT_DECISIONS, str(args.message)],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=60, pass_fds=(installed.descriptor,),
        )
        if result.returncode or result.stderr:
            raise Refusal("Git setup or selected inputs could not be read. Check the method, templates, "
                          "staged documents and UTF-8 message before checking decisions.")
        return parse_json(result.stdout.decode())

    observations = {}
    outcomes = check()
    for event in EVENTS:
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
        expected = getattr(args, "expect_" + event.replace("-", "_"))
        observations[event] = {"decision": decision, "expected": expected,
                               "matches": decision == expected, "exit": result.returncode}
    matches = all(row["matches"] for row in observations.values())
    print(canonical_json({"status": "observed" if matches else "unexpected decision",
                          "entry": _entry_identity(), "project": str(checkout.root),
                          "release": asdict(installed.release), "python": str(installed.python),
                          "git_python": str(git_python),
                          "events": observations, "binding": binding,
                          "index": digest(index), "message": message.identity(),
                          "limits": "Fresh execution on these inputs only; no change to the release choice."}))
    return 0 if matches else 1


def _switch(args, checkout: Checkout, choice: _Choice, initial_fd: int, *,
            reference: bytes | None = None) -> int:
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
    handoff = bool(settings_path or shared_python or checkout.shared)

    def controls():
        _switch_controls(checkout, original, initial_fd, handoff=handoff)
        if reference is not None and os.getxattr(initial_fd, PREPARATION) != reference:
            raise Refusal("Original manual preparation changed. Preserve both supplies and review the reference.")

    def transition(source, target, plan=None, *, phase=None):
        if settings is not None and not same_file(settings, read(settings_path)):
            raise Refusal("Reviewed client inventory changed. Preview the handoff again.")
        return _transition(source, target, plan, codex_settings=settings_path,
                           shared_python=shared_python, shared_bundle=shared_bundle, phase=phase)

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
        _git_selection(current / "selection.json")
        _providers(retained, selection)
        if choice.pending is None or choice.preparing:
            _settled(checkout, retained)
        trusted = _required_file(args.record) if args.record else None
        cached = None
        if args.version:
            for name in {"initial", *choice.pins}:
                previous = _pinned(choice.home(name), -1).release
                if previous.version == args.version and previous.preview == args.preview:
                    cached = previous
        if trusted:
            record, row = parse_json(trusted.data.decode()), None
            release = Release.select(record, args.version, args.preview)
        elif cached:
            record, row, release = None, None, cached
        else:
            record, row = _lookup(args, retained.release.version)
            release = Release.select(record, args.version, args.preview)
        if row is not None and Release.select(row, retained.release.version, row["prerelease"]) != retained.release:
            raise Refusal("The published identity of the active release changed. Reconcile it before switching.")
        key = "initial" if release.version == first.release.version else release.version
        requested = choice.pending or choice.preparing or (choice.staging and choice.staging["release"]["version"])
        if requested and key != requested:
            raise Refusal("Finish the pending --switch with its original target and record before returning.")
        if key == active:
            if release != retained.release:
                raise Refusal("Conflicting identity for the current release. Keep the verified pin.")
            with writer(checkout.git_dir):
                controls()
                choice.check()
                if (_supply(current, fd)[0] != retained or not same_file(source_pin, read(current / "pin.json"))
                        or (trusted and not same_file(trusted, read(args.record)))
                        or (profile and not same_file(profile, read(args.profile)))):
                    raise Refusal("Inputs changed. Check the retained selection again.")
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
                    _verify_switch(checkout, retained, codex_settings=settings_path, shared_python=shared_python)
                    if shared_python:
                        current_pair.check()
                        if peer:
                            choice.check_pin(owner)
                            peer.check()
                        choice.check()
            print(canonical_json({"status": "current", "entry": _entry_identity(),
                                  "project": str(checkout.root), "release": asdict(release),
                                  "python": str(retained.python), "events": "not observed"}))
            return 0

    destination = choice.home(key)

    def discard(pending: Preparation) -> None:
        nonlocal choice
        # A published receipt owns the preparation even if interrupted
        # before detaching this callback.
        current_choice = _Choice.load(original)
        if current_choice.preparing or current_choice.pending:
            return
        choice.check()
        controls()
        if list(_directory(destination)) != choice.staging["directory"]:
            raise Refusal("Preparation directory was replaced. Preserve it and consult its owner.")
        _unused(checkout, destination, settings_path)
        if (_marker(pending.descriptor) is not None
                or any((file := read(path)) and os.fsencode(destination) in file.data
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
        if "discard" not in choice.staging:
            choice = choice.stage({**choice.staging, "discard": evidence})
        elif choice.staging["discard"] != evidence:
            raise Refusal("Preparation changed during cleanup. Preserve its remaining contents.")
        pending.discard()
        choice = choice.discarded()

    if choice.staging and "discard" in choice.staging:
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
        if fresh:
            if choice.staging is None:
                choice = choice.stage({"source": pin, "release": asdict(release),
                                       "directory": None, "seal": None})
                # After this point only the recorded cleanup can release the folder.
                cleanup.pop_all()
            elif (choice.staging["source"] != pin or choice.staging["release"] != asdict(release)):
                raise Refusal("Conflicting unfinished preparation. Repeat the original release request.")
            if choice.staging["directory"] is None:
                if destination.exists() or destination.is_symlink():
                    raise Refusal("Unconfirmed preparation directory. Preserve the unknown contents with their owner.")
                destination.mkdir(mode=0o700)
                directory = _directory(destination)
                if directory[2] is None:
                    raise Refusal("Preparation recovery requires directory creation identity on this filesystem.")
                choice = choice.stage({**choice.staging, "directory": list(directory)})
            elif not destination.exists() and not destination.is_symlink():
                raise Refusal("Preparation directory missing without cleanup evidence. Restore the original directory.")
            elif list(_directory(destination)) != choice.staging["directory"]:
                raise Refusal("Preparation directory was replaced. Preserve it and restore the original directory.")
        descriptors = {"initial": initial_fd}
        for name in sorted({active, key} - {"initial"}):
            descriptors[name] = _hold(choice.home(name), handles, exclusive=True)
        source = replace(retained, descriptor=descriptors[active])
        if fresh:
            pending = Preparation(destination, descriptors[key], choice.staging["seal"])
            cleanup.callback(discard, pending)
            pending.check()
            if pending.seal is None:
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
            if (choice.staging["source"] != pin or choice.staging["release"] != asdict(release)
                    or choice.staging["seal"] != target.seal
                    or choice.staging["directory"] != list(_directory(destination))):
                raise Refusal("Approved preparation differs from its creation record. Preserve both records.")
            choice = choice.stage(None)

        def check() -> None:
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

        check()
        plan = transition(source, target)
        if plan["status"] == "unchanged" and choice.pending == key:
            _settled(checkout, target)
            action = "confirm the already published release"
        elif plan["status"] == "ready" and (plan["operation"] == "apply" or choice.pending == key):
            if plan["operation"] == "apply":
                _settled(checkout, source)
            action = plan["operation"]
        else:
            raise Refusal("The release journal differs from the pins. Restore the original switch inputs.")
        if choice.preparing:
            action = "finish interrupted preparation"
        original_kit, destination_kit = plan["from"]["manifest"], plan["to"]["manifest"]
        client = source if _reverse_transition(original_kit, destination_kit) else target
        entry_client = {original_kit, destination_kit} == {DIRECT_050, DIRECT_051}
        executors = {"source": str(source.python), "target": str(target.python),
                     "transition": sys.executable if entry_client else str(client.python),
                     "shared": str(shared_python) if shared_python else None}
        print(canonical_json({"action": action, "source": asdict(source.release), "target": asdict(release),
                              "entry": _entry_identity(), "executors": executors,
                              "keep": [str(current), str(destination)], "plan": plan}), flush=True)
        if not _confirm(args, "switch"):
            return int(args.coordinated)

        # No Git lock is held while the transition writer acquires its own.
        # Keep both supply locks throughout, including in the writer process.
        with writer(checkout.git_dir):
            check()
            if transition(source, target, phase="approved plan check") != plan:
                raise Refusal("Switch plan changed. Review a fresh --switch preview.")
            check()
            if choice.pending is None:
                if fresh:
                    # Record the exact approval before creating a second pin.
                    # Neither pin alone proves that a choice was ever published.
                    choice = choice.record(preparing=key, supply=supply)
                    cleanup.pop_all()
                    choice = choice.stage(None)
                if target_pin is None:
                    _save_record(destination, target.descriptor, "pin.json",
                                 {"release": asdict(release), "seal": target.seal})
                    target_pin = _required_file(destination / "pin.json")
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
        if plan["status"] == "ready":
            transition(source, target, plan)
        with writer(checkout.git_dir):
            check()
            verified_transition = transition(source, target, phase="final verification")
            if verified_transition["status"] != "unchanged":
                raise Refusal("Switch incomplete. Preview the same target again before resuming Git events.")
            _verify_switch(checkout, target, codex_settings=settings_path, shared_python=shared_python,
                           transition=verified_transition)
            check()
            choice = choice.save(key, None, choice.pins)
            check()
            _settled(checkout, target)
        print(canonical_json({"status": "switched", "entry": _entry_identity(),
                              "project": str(checkout.root), "release": asdict(release),
                              "python": str(target.python), "events": "not observed",
                              "retained": str(source.home), "reason": "return and other consumers",
                              "next": "Verify both Git events before resuming work."}))
        return 0


def _unchanged(args, checkout, installed, pin, selection, record, entries, *, detached: bool) -> None:
    home = installed.home
    _controls(checkout, home, detached=detached)
    _private(home)
    if (not os.path.samestat(home.lstat(), os.fstat(installed.descriptor))
            or not same_file(pin, read(home / "pin.json"))
            or (_selected(args) and _requested_selection(args) != selection)
            or (args.record and parse_json(_bytes(args.record).decode()) != record)
            or set(os.listdir(installed.descriptor)) != installed.names
            or _inventory(installed.descriptor, withdrawing=getattr(args, "withdraw", False)) != entries):
        raise Refusal("Withdrawal inputs changed. Preserve the installation and review a new plan.")
    installed.check()


def _final_marker(home: Path, receipt: dict) -> bytes:
    # Only the empty directory can remain at this point. Bind the small
    # remainder of the receipt to this checkout, owner and directory instance.
    fields = {k: v for k, v in receipt.items() if k != "entries"}
    info = home.lstat()
    binding = content_digest([str(home), _directory(home), info.st_uid, info.st_mode, fields])
    return canonical_json({**fields, "directory": binding}).encode()


def _retire_choice(checkout: Checkout, choice: _Choice, anchor: int | None = None) -> int:
    """Finish only the recorded last step, under the checkout writer lock."""
    home = choice.home(choice.active)
    choice.check()
    _controls(checkout, home, detached=True)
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
            _controls(checkout, remaining, detached=True)
            installed = _pinned(remaining, descriptor)
            path = remaining / "retirement.json"
            if read(path):
                receipt = _record(remaining, path.name)
                reviewed = _inventory(descriptor, receipt=receipt)
                installed.check()
                if (set(receipt) != {"instance", "release", "selection", "notice", "removal_id", "entries"}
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
                    "entries": reviewed,
                })
            following = choice.save(key, None, pins)
            return _finish(checkout, remaining, descriptor, receipt, reviewed, following, anchor,
                           locked=True)
    choice.save("initial", None, {})
    print(canonical_json({"status": "retired", "directory": str(home)}))
    return 0


def _finish(checkout: Checkout, home: Path, fd: int, receipt: dict, reviewed: dict, choice: _Choice,
            anchor: int | None = None, *, locked: bool = False) -> int:
    # The installed process has exited. Hold the native adoption writer lock
    # through the last inspection and release, including an interrupted retry.
    with ExitStack() as lock:
        if not locked:
            lock.enter_context(writer(checkout.git_dir))
        choice.check()
        _controls(checkout, home, detached=True)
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
            return _retire_choice(checkout, choice, anchor)
    print(canonical_json({"status": "retired", "directory": str(home)}))
    return 0


def _confirm(args, decision: str) -> bool:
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
    _controls(checkout, home, detached=True)
    fields = {"instance", "release", "selection", "notice", "removal_id"}
    if choice.retiring is not None:
        proof = choice.retiring
        if (set(proof) != fields | {"directory", "pin"} or not is_digest(proof["directory"])
                or choice.active not in choice.pins or proof["pin"] != choice.pins[choice.active]
                or (choice.active != "initial" and choice.active != proof["release"]["version"])):
            raise Refusal("Unconfirmed final retirement record. Preserve the original choice and receipt.")
        receipt = {key: proof[key] for key in fields}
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
        if not isinstance(receipt, dict) or set(receipt) != fields | {"directory"}:
            raise Refusal("Unknown directory attribute. Preserve it for the owner.")
        del receipt["directory"]
        if marker != _final_marker(home, receipt):
            raise Refusal("Changed retirement directory. Preserve the replacement and locate the original.")
        size = len(marker)
    else:
        receipt = _record(home, "retirement.json")
        if (set(receipt) != fields | {"entries"}
                or not {"selection.json", "pin.json"} <= receipt["entries"].keys()):
            raise Refusal("Unrecognized retirement inventory. Preserve the remaining objects.")
        size = (home / "retirement.json").stat().st_size
    if (not all(is_digest(receipt[k]) for k in ("instance", "removal_id", "notice"))
            or receipt["selection"] != digest(selection)):
        raise Refusal("Unrecognized retirement evidence. Retain it and check the original selection.")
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
    if fd is None:
        with writer(checkout.git_dir):
            return _retire_choice(checkout, choice, getattr(args, "_anchor", None))
    return _finish(checkout, home, fd, receipt, entries, choice, getattr(args, "_anchor", None))


def _require_removal_report(checkout: Checkout, home: Path, plan: dict) -> None:
    """Check removal evidence against the selected destinations before offering approval."""
    order = plan.get("removal_order")
    items = plan.get("items")
    recovery = ("Keep the pin and private installation. "
                "Review graphvon.adopt plan with its venv/bin/python, bundle and selection.json.")
    if (not isinstance(items, dict) or not {"license", "profile", *EVENTS} <= items.keys()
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
    selected = Selection.load(home / "selection.json", None)
    targets = {
        "license": NOTICE, "method": selected.method,
        **{f"template:{name}": path for name, path in selected.templates.items()},
        **{f"skill:{name}": path for name, path in selected.skills.items()},
    }
    if selected.codex:
        targets["codex"] = CODEX
    if items.keys() - {*EVENTS, "profile"} != targets.keys():
        raise Refusal(f"The removal report differs from the selected materials. {recovery}")
    for key, target in targets.items():
        item = items[key]
        try:
            if relative(item.get("target")) != target:
                raise Refusal("The target differs from the recorded selection.")
            current = read(checkout.root / target)
        except Refusal as error:
            raise Refusal(f"Invalid target for {key} in the removal report. {error} {recovery}") from error
        if ((current is None and (key == "license" or item["removal"] != "unmanaged"))
                or item["local"] != identity(current) or item["instance_sha256"] != stamp(current)):
            raise Refusal(f"Unconfirmed file identity for {key} in the removal report. {recovery}")


def _withdraw(args, checkout, installed, bundle, plan, pin, selection, record, entries, choice) -> int:
    home = installed.home
    _pair(checkout, installed, bundle)
    items = plan["items"]
    notice = read(checkout.root / NOTICE)
    if ("instance" not in _record(home, "pin.json") or not notice
            or plan.get("status") != "prepared" or not is_digest(plan.get("removal_id"))
            or set(plan["removal_order"]) != items.keys()
            or items["profile"]["removal"] != "delete"
            or any(items[k]["removal"] not in {"delete", "withdraw selection and retain shared pair"}
                   for k in EVENTS)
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
    _pair(checkout, installed, bundle)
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
                if identity(read(checkout.root / relative(item["target"]))) != item["prior"]:
                    raise Refusal("Project restoration differs from the original contents. Preserve the supply.")
                continue
            expected = None if item["removal"] == "delete" else item["instance_sha256"]
            if stamp(read(checkout.root / relative(item["target"]))) != expected:
                raise Refusal("Project handoff changed. Preserve the private supply and review the files.")
    _unchanged(args, checkout, installed, pin, selection, record, entries, detached=True)
    receipt = _save_record(home, installed.descriptor, "retirement.json", {
        "release": asdict(installed.release), "selection": digest(selection), "notice": notice.stamp,
        "removal_id": plan["removal_id"], "entries": entries,
    })
    return _finish(checkout, home, installed.descriptor, receipt, entries, choice, getattr(args, "_anchor", None))


def _run(args) -> int:
    if getattr(args, "global_tool", False):
        return _global_tool(args)
    checkout = Checkout.discover(Path.cwd())
    scope = _scope(checkout)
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


def _global_tool(args) -> int:
    """Let uv own the global command; project supplies remain separately selected."""
    trusted = _required_file(args.record) if args.record else None
    record = parse_json(trusted.data.decode()) if trusted else _lookup(args)[0]
    release = Release.select(record, args.version, args.preview)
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
    release = Release.select(data, "", True)
    if release.version not in _DIRECT:
        raise Refusal("Select the exact published direct installation for " + ", ".join(_DIRECT) + ".")
    profile = _required_file(args.profile)
    python = args.from_python
    if python is None:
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
    binding = _settled(checkout, source, args.profile)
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
                or _settled(checkout, source, args.profile) != binding
                or not same_file(record, read(args.from_record))
                or not same_file(profile, read(args.profile))
                or not same_file(saved, read(choice.initial / "selection.json"))
                or os.getxattr(fd, PREPARATION) != marker):
            raise Refusal("Manual inputs changed. Review the original adoption before retrying.")
        source = replace(source, descriptor=fd, seal=source.observation())
        if "pin.json" not in os.listdir(fd):
            _save_record(choice.initial, fd, "pin.json",
                         {"release": asdict(release), "seal": source.seal, "manual": source.manual})
        pin = _required_file(choice.initial / "pin.json")
        if ("instance" not in _record(choice.initial, "pin.json") or _pinned(choice.initial, fd) != source
                or not same_file(saved, read(choice.initial / "selection.json"))
                or os.getxattr(fd, PREPARATION) != marker):
            raise Refusal("Unconfirmed manual pin. Preserve the preparation and inspect the original inputs.")
        cleanup.callback(discard)
        print(canonical_json({"action": "take over the confirmed manual selection",
                              "python": str(source.python), "bundle": str(source.bundle),
                              "ownership": "Original supplies remain independently owned."}), flush=True)
        return _switch(args, checkout, choice, fd, reference=marker)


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
                _controls(checkout, home, detached=True)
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
            if "retirement.json" in names or (withdraw and not names):
                if not withdraw:
                    raise Refusal("Retirement interrupted. Inspect the remaining supply with --withdraw.")
                return _resume(args, checkout, home, descriptor, record, selection, choice)
            if _marker(descriptor) is not None:
                raise Refusal("Retirement interrupted. Preserve the installation and review --withdraw.")
            if names != _pinned(home, descriptor).names:
                raise Refusal("Unexpected private inventory. Preserve all names and reconcile their owners.")
            if not rebind and (not read(journal) or not read(checkout.profile)):
                raise Refusal("Incomplete adoption. Inspect the retained installation and journal. "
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
                return _pre_commit(descriptor) if args.apply else 0
            if not rebind:
                if choice.active in choice.pins:
                    _settled(checkout, installed)
                else:
                    journal_state = Journal(checkout.root, checkout.git_dir)
                    if not journal_state.legacy and (not journal_state.entries or any(
                            entry.phase != "installed" or entry.version != installed.release.version
                            for entry in journal_state.entries.values())):
                        raise Refusal("Incomplete adoption or missing release choice. Restore the original records.")
            choice.check()
            if lifecycle:
                _controls(checkout, home, detached=rebind)
                pin = read(home / "pin.json")
                entries = _inventory(descriptor, withdrawing=withdraw)
                print(canonical_json({**_resources(home, entries),
                      "action": ("reuse the verified private installation after confirmed manual removal"
                                 if rebind else "withdraw the full selection and retire these private files"),
                      "selected_hooks": list(EVENTS),
                      "review": "Check other consumers and stop all other users through completion. "
                                "Keep required checks in force and retain the project notice."}), flush=True)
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
            _require_removal_report(checkout, home, plan)
        items = plan["items"]
        changes = any(item["action"] != "unchanged" for item in items.values())
        if fresh or changes or not args.apply or plan["unmapped"]:
            print(json.dumps(plan, indent=2), flush=True)
        if (plan.get("same_release") is not True or plan["unmapped"]
                or not set(EVENTS) <= items.keys() or any(item["reason"] for item in items.values())):
            raise Refusal("Comparison only. Resolve the reported conflicts with the project owners.")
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
            _unchanged(args, checkout, installed, pin, selection, record, entries, detached=True)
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
            print("Approval keeps the installation and runs pre-commit on the actual index.", flush=True)
            if input("Type apply to approve the full plan, or press Enter to stop: ") != "apply":
                print("Stopped before applying the plan.")
                return 1
            _current(checkout, home.name)
            if (read(journal) or read(checkout.profile) or checkout.configured
                    or (not getattr(args, "shared_python", None)
                        and (checkout.shared or any(read(slot) for slot in checkout.slots.values())))
                    or _requested_selection(args) != selection
                    or (args.record and parse_json(_bytes(args.record).decode()) != record)):
                raise Refusal("Inputs changed. Review a fresh preview.")
            pending.check()
        if fresh or rebind:
            result, verification = installed.adopt(process, plan["plan_id"], cleanup if fresh else None)
            print(canonical_json(result), flush=True)
            if result.get("status") != "done":
                return 1
        else:
            verification = plan

        if verification.get("status") != "prepared":
            print(canonical_json(verification))
            return 1
        _pair(checkout, installed, bundle)
        choice.check()
        print(canonical_json({"status": "prepared", "binding": verification["binding"]}), flush=True)
        return _pre_commit(descriptor)


def _recover(argv: list[str]) -> int:
    from graphvon.recovery import recover

    parser = argparse.ArgumentParser(prog="graphvon-obtain --recover", allow_abbrev=False,
                                     description="Review the original direct 0.4.0 or 0.4.1 installation in place.")
    parser.add_argument("--from-bundle", type=Path, required=True)
    parser.add_argument("--from-python", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--codex-settings", type=Path)
    parser.add_argument("--accept-current", metavar="PLAN", help="accept the reviewed current instances as NEW")
    parser.add_argument("--coordinated", action="store_true")
    args = parser.parse_args(argv)
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        parser.error("Use an isolated, bytecode-free release entry.")
    if args.coordinated != (args.accept_current is not None):
        parser.error("Use --coordinated together with --accept-current PLAN.")
    try:
        result = recover(Path.cwd(), args.from_bundle.absolute(), args.from_python.absolute(),
                         args.profile.absolute(), args.codex_settings.absolute() if args.codex_settings else None,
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
        return 0
    print(canonical_json({"status": "recovery unconfirmed", "reason": reason,
                          "next": "Keep files, the journal and earlier evidence. Ask the checkout owner "
                                  "to inspect the original selection and preview again."}), file=sys.stderr)
    return 2


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--recover"]:
        return _recover(argv[1:])
    parser = argparse.ArgumentParser(prog="graphvon-obtain", description=__doc__, allow_abbrev=False)
    parser.epilog = "For in-place direct 0.4.0 or 0.4.1 recovery, use graphvon-obtain --recover --help."
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--preview", metavar="VERSION", help="exact published preview")
    target.add_argument("--stable", metavar="VERSION", nargs="?", const="",
                        help="exact stable version or highest stable on first use, --check-update or --switch")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--starter", action="store_true",
                           help="full default method, templates, skills and supplied Git pair; Codex stays disabled")
    selection.add_argument("--git", action="store_true", help="starter method and supplied Git pair")
    selection.add_argument("--profile", type=Path, help="project selection with the supplied Git pair")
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
                        help="run only the supplied Git pair on the approved index and message; never stage or commit")
    parser.add_argument("--message", type=Path, help="approved message file for --check-git")
    for event in EVENTS:
        parser.add_argument("--expect-" + event, choices=("passed", "warning", "blocked"),
                            help="expected fresh decision for --check-git (default: passed)")
    action.add_argument("--switch", action="store_true",
                        help="preview a compatible v2 Git switch using the recorded selection. "
                             "Add --coordinated for approval. Retry the same target after interruption. "
                             "Keep both installations and select the earlier release to return")
    parser.add_argument("--from-bundle", type=Path, help="verified original bundle for takeover")
    parser.add_argument("--from-python", type=Path, help="original manual environment's absolute bin/python")
    parser.add_argument("--from-record", type=Path,
                        help="trusted release JSON for takeover of " + ", ".join(_DIRECT))
    parser.add_argument("--codex-settings", type=Path, help="reviewed client inventory for the coordinated switch")
    parser.add_argument("--shared-python", type=Path, help="verified common Git executor; retained on a group switch")
    parser.add_argument("--shared-bundle", type=Path, help="verified release of a retained common Git executor")
    parser.add_argument("--shared-owner", action="store_true", help="confirm ownership for initial shared pair setup")
    action.add_argument("--apply", action="store_true", help="confirm changes interactively and run pre-commit")
    action.add_argument("--withdraw", action="store_true", help="preview full withdrawal and private retirement")
    action.add_argument("--rebind", action="store_true", help="review reuse after confirmed full manual removal")
    parser.add_argument("--coordinated", action="store_true",
                        help="offer confirmation after pausing all other consumers and writers")
    args = parser.parse_args(argv)
    manual = (args.from_bundle, args.from_python, args.from_record)
    if any(manual) and (not args.from_bundle or not args.from_record or not args.switch or not args.profile):
        parser.error("manual takeover requires --switch, --from-bundle, --from-record and --profile")
    if args.shared_bundle and not (args.switch and args.shared_python):
        parser.error("--shared-bundle requires --switch and --shared-python")
    if args.shared_owner and (not args.shared_python or not (args.apply or args.withdraw) or not args.coordinated):
        parser.error("--shared-owner requires --shared-python, --apply or --withdraw, and --coordinated")
    if args.starter and args.codex_settings:
        parser.error("--starter disables Codex; opt in with a reviewed --profile and --codex-settings")
    if args.tool_wheel and not (args.global_tool and args.offline and args.tool_wheel.is_absolute()):
        parser.error("--tool-wheel requires --global-tool, --offline and an absolute wheel path")
    if args.global_tool and (_selected(args) or args.shared_python or args.codex_settings):
        parser.error("global tool selection takes no project selection or consumer inputs")
    if not (args.global_tool or args.check_update or args.check_git or args.switch or args.apply or _selected(args)):
        parser.error("one of the arguments --starter --git --profile is required")
    if args.check_git and not args.message:
        parser.error("--check-git requires an approved --message file")
    if not args.check_git and (args.message or args.expect_pre_commit or args.expect_commit_msg):
        parser.error("--message and expected decisions require --check-git")
    args.expect_pre_commit = args.expect_pre_commit or "passed"
    args.expect_commit_msg = args.expect_commit_msg or "passed"
    if args.coordinated and not (args.withdraw or args.rebind or args.switch or args.apply or args.global_tool):
        parser.error("--coordinated requires --withdraw, --rebind, --switch or --apply")
    if args.rebind and not args.record:
        parser.error("--rebind requires the independently trusted --record")
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        parser.error("Use python -I -B with the trusted release entry.")
    try:
        args.version = args.preview if args.preview is not None else args.stable
        args.preview = args.preview is not None
        if args.version or args.preview:
            _version("v" + args.version, args.preview)
        for key in ("record", "offline", "profile", "message", "from_bundle", "from_python", "from_record",
                    "codex_settings", "shared_python", "shared_bundle"):
            if path := getattr(args, key):
                setattr(args, key, path.absolute())
        return _run(args)
    except EmptyChannel as error:
        print(canonical_json({"status": "no stable release", "reason": str(error)}), file=sys.stderr)
        return 1
    except Refusal as error:
        reason = str(error)
    except (KeyboardInterrupt, EOFError):
        reason = "Interrupted. Inspect any retained installation and recovery journal before retrying."
    except OSError as error:
        reason = f"Checkout or storage operation failed ({error.strerror}). Check paths and permissions."
        if args.withdraw:
            reason += " Review --withdraw if a retirement record survives."
    except (ValueError, TypeError, KeyError, AttributeError, RuntimeError, BadZipFile,
            tarfile.TarError, subprocess.SubprocessError):
        reason = "Unavailable. Check release inputs, private storage, uv dependencies and adoption state."
    if args.switch:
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
