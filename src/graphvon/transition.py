"""Switch one recorded selection between two checked direct installations.

Run the compatible environment's absolute python -I -B -m graphvon.transition
at the Git top level. Supply --from-bundle DIR --from-python FILE --bundle DIR
--profile FILE on every call. Use compare for a read-only review of the
original, current and offered materials. Preview first for a switch. Use the
indicated operation (apply or resume) with --plan ID --coordinated only after
approval and while other writers and Git events are paused. Keep both
installations available.
Reverse an ordinary switch by exchanging the installations and previewing again.
For an ordered migration keep the target client in both directions and add
--reverse for return. For 0.5.0 and 0.5.1 with different reader permissions,
use the verified 0.6.0 graphvon-obtain --switch in both directions.
On return to 0.3.0 registered client checks retain
their newer verified release.
Supply --codex-settings for an existing client and --shared-python for a common
executor. Add --shared-bundle DIR for an existing pair on a third release.
Keep these dependencies available for every selected consumer.

For an interrupted direct 0.6.0 or 0.6.1 client-only transfer to 0.6.2a1
in linked worktrees, run the verified 0.6.2a2 interpreter with the original
inputs, --to-python FILE pointing to 0.6.2a1 and --recovery-bundle DIR
pointing to the separately verified 0.6.2a2 bundle. Review a fresh preview.
Only resume can confirm the completed publications. Verify with 0.6.2a1.
"""

from __future__ import annotations

import argparse
import base64
from collections.abc import Callable
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import asdict, dataclass, replace
from email.parser import BytesParser
from functools import partial
import hashlib
from importlib import metadata
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from time import perf_counter_ns
from zipfile import BadZipFile, ZipFile

from . import adoption_state
from .adopt import (
    BASE, CODEX, NOTICE, SKILLS, TEMPLATES, Bundle, Checkout, CORE, GIT_MODULES, Item, Plan,
    Runtime, Selection,
    _git, _git_hook, _git_provider, _json, _procedure, _select_client, _settings_paths, _static_copy,
    _validate_executor_profile,
)
from .adoption_state import (
    EVENTS, Entry, File, Journal, SharedPair, _change, checkout_identity,
    digest, identity, is_digest, missing_parents,
    read, same_file, stamp, writer,
)
from .contracts import Refusal, canonical_json, content_digest


# Ordinary transfers require identical implementations. Reviewed origins
# below have narrower cross-wheel contracts. Each wheel must still provide
# its own exact modules so the client can reconstruct the original choices.
_COMMON = CORE | {"method.py", "transition.py"}
_GIT = {*EVENTS, "profile"}

VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"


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


# The published 0.3.0 manifest binds the reviewed v2 entry format,
# material choice calculation, wheel and companions. A version label
# or an arbitrary implementation of that format cannot select this route.
_MATERIAL_MANIFEST = "1603f618d10feb2c1c87d7faaa4627d2696489dde8cc00d628bccf8c9169f73f"


# The two reviewed direct kits use the original v2 journal and v1
# selections. Their installers and transition clients predate project roles.
DIRECT_040 = "e6aa9e7e6b7fa552ecf8804c50d81cf0909f408629389ab51bc35809a21c93a2"
DIRECT_041 = "59345eaefd643454203a9001108efa1cc7a14b0da75ef625050f7dcdf9a0e512"
_DIRECT_04 = {DIRECT_040: "0.4.0", DIRECT_041: "0.4.1"}
_READERS_04 = _COMMON - {"adopt.py", "transition.py"}
# This release already supports project roles. Keep it outside the older
# selection restrictions and the independent in-place recovery contract.
DIRECT_050 = "2ebdeaff7fb44c711a27552abc2204bb484b9c7f2f62b98e867281dd0421fa6d"
DIRECT_051 = "558e8c39b9da6484814d85526e1785c9c4a7d72d855155ff06bc546fe27e543b"
DIRECT_052 = "e0536d76034e53a5ed9f79068a3bf2ba3479c2fd0195f60a2816b6ae5fbefc40"
DIRECT_060 = "0b0cc67a0e2b4e322386b9a6c69eab3ac7a88f028a5c78565d2ef419af2d58bc"
DIRECT_061 = "6f198c9f23ab9fa9c71430368e0109ecd2042adca45af36693dd3565d7f9925e"
DIRECT_062A1 = "2977a517b42146124a033483da6926b29d6e7bbf1dd7f4711a3aaa39f717c763"
DIRECT_062A2 = "23474c3e06216fe19ca0400d5130910f06ba0fa7a5a51f4deed72e5d12436122"
DIRECT_062A3 = "eadefe8b77a6666b43bb0c8160527f618ad010f75a54bff15c35816294486cae"
DIRECT_062A4 = "a9d5e359d0b790330a718587ade260c0935b5ca9d15f0e953a20a0ac52ffa6b0"
DIRECT_062A5 = "17a757258cf41e22f2388f3dc92e2fe66ef55667feb3217385390c609a045e29"
_PREVIEWS_FOR_060 = {DIRECT_051: "0.5.1", DIRECT_052: "0.5.2"}


@dataclass(frozen=True)
class _Published:
    manifest: str
    preview: bool
    archive: str | None = None  # Otherwise verify the deterministic archive from its manifest.


# Supply identities are independent of the state conversions. A candidate
# gets a descriptor here only once its published inputs have been verified.
_DIRECT = {
    "0.3.0": _Published(_MATERIAL_MANIFEST, True, "7ef9caccc9c3114a0ead64c335ccd43cf8c1ef5d5baa5169008c2aa6d2752876"),
    "0.4.0": _Published(DIRECT_040, True, "fe63c529b7d90540cfe1713ec066c09be4e6cc8299ca3d090e4288a4b7bf4c6f"),
    "0.4.1": _Published(DIRECT_041, True, "91700cc24ee57ef85dcf50f3435adb31038d03ca6ae5a5e6d90834619628617b"),
    "0.5.0": _Published(DIRECT_050, True, "ebed3b5f44ee390a65adaef9970789134cd62aa83e24a9291fe2ee6c6953cf83"),
    "0.5.1": _Published(DIRECT_051, True, "3915e44923d3eee6a6d5fc67cfd0ea64e6e42399a1b58116ca192c2c657eacee"),
    "0.5.2": _Published(DIRECT_052, True, "6b153347a0ccba34abba8dc2f8e3897c20d29ca68ab43fbaa23c9fc5332dd440"),
    "0.6.0": _Published(DIRECT_060, False),
    "0.6.1": _Published(DIRECT_061, False, "21aa16804bbe5daf8ceaba5b15a9fa9823b74df3dfd0b30e41a6808b9077657f"),
    "0.6.2a1": _Published(DIRECT_062A1, True, "5bd6c11bb43e38470e3d2a6fc75aa7c52329cebf3a014993940fc70b4c74c5af"),
    "0.6.2a2": _Published(DIRECT_062A2, True, "01c7ea74f7155f896e52234e76e81ac0ada256158ff272362dc72f88b44b0b70"),
    "0.6.2a3": _Published(DIRECT_062A3, True, "75bd481c1221a6eac12286c0d506d0b3f6582315d82069eb4daad1084e8a4ed0"),
    "0.6.2a4": _Published(DIRECT_062A4, True, "858abfacebe2c5ae69373c42c832facfa8f2eec722ba2209e39144e998dc2041"),
    "0.6.2a5": _Published(DIRECT_062A5, True, "6f13a136d441d74e260a345d02686ca365b2759e2db6a98a1ae7dc8e358c5e33"),
}


def _v2(entries: dict[str, Entry], selection: Selection) -> None:
    """Check the parsed bindings at each boundary, including no-op steps."""
    if ("method" not in entries or entries["method"].target != selection.method
            or any(entry.phase != "installed" for entry in entries.values())
            or selection.codex != ("codex" in entries)
            or selection.needs_profile != ("profile" in entries)):
        raise Refusal("The migration requires the settled version 2 method and selected controls.")
    shared = "profile" in entries and "shared_git" in entries["profile"].dependencies
    handlers = set(EVENTS).intersection(entries)
    if (shared and (handlers or selection.handlers.keys() != set(EVENTS))
            or not shared and handlers != selection.handlers.keys()):
        raise Refusal("The migration requires the recorded Git selection and executor.")


def _early_v2(entries: dict[str, Entry], selection: Selection) -> None:
    _v2(entries, selection)
    if selection.project_roles or (selection.needs_profile and selection.handlers.keys() != set(EVENTS)):
        raise Refusal("Keep this selection on a release supporting project roles and selected events.")


def _unchanged(entries: dict[str, Entry]) -> dict[str, Entry]:
    return entries


@dataclass(frozen=True)
class _Contract:
    previous: str | None
    version: str
    validate: Callable[[dict[str, Entry], Selection], None]
    forward: Callable[[dict[str, Entry]], dict[str, Entry]] | None
    backward: Callable[[dict[str, Entry]], dict[str, Entry]] | None


# Each row after the initial state declares exactly one adjacent step.
# The first ordered client remains usable when a newer one is added.
_FIRST_ORDERED_CLIENT = "0.6.1"
_CONTRACTS = (
    _Contract(None, "0.3.0", _early_v2, None, None),
    _Contract("0.3.0", "0.4.0", _early_v2, _unchanged, _unchanged),
    _Contract("0.4.0", "0.4.1", _early_v2, _unchanged, _unchanged),
    _Contract("0.4.1", "0.5.0", _v2, _unchanged, _unchanged),
    _Contract("0.5.0", "0.5.1", _v2, _unchanged, _unchanged),
    _Contract("0.5.1", "0.5.2", _v2, _unchanged, _unchanged),
    _Contract("0.5.2", "0.6.0", _v2, _unchanged, _unchanged),
    _Contract("0.6.0", "0.6.1", _v2, _unchanged, _unchanged),
    _Contract("0.6.1", "0.6.2", _v2, _unchanged, _unchanged),
)

# Only reviewed editions may share the target state. A suffix alone proves nothing.
# Published origins, including earlier previews, still need their own _DIRECT entry.
_PREVIEW_STATE = {
    "0.6.2a1": "0.6.2",
    "0.6.2a2": "0.6.2",
    "0.6.2a3": "0.6.2",
    "0.6.2a4": "0.6.2",
    "0.6.2a5": "0.6.2",
    "0.6.2a6": "0.6.2",
    "0.6.2b1": "0.6.2",
    "0.6.2rc1": "0.6.2",
}


def _ordered_clients() -> list[str]:
    versions = [contract.version for contract in _CONTRACTS]
    if _FIRST_ORDERED_CLIENT not in versions or len(set(versions)) != len(versions):
        raise Refusal("Missing migration or ambiguous installation contracts.")
    clients = versions[versions.index(_FIRST_ORDERED_CLIENT):]
    if any(key in versions for key in _PREVIEW_STATE):
        raise Refusal("Ambiguous installation state for a preview client.")
    return [*clients, *_PREVIEW_STATE]


def _ordered_channel(version: str, preview: bool) -> bool:
    """Check an ordered executable. Older numeric previews keep their original channels."""
    return version in _ordered_clients() and preview is (version in _PREVIEW_STATE)


def _ordered_reverse(source: str, target: str) -> bool:
    """Pick the newer executable even if both editions use exactly one state."""
    return _version_key(source) > _version_key(target)


def _migration_path(source: str, target: str) -> tuple[_Contract, ...]:
    """Return validated states, keeping supply identities in from/to.

    Equal exact versions need no migration. Distinct compatible editions
    still require a real handoff and one state check with no conversion.
    """
    clients = _ordered_clients()
    if source == target:
        return ()
    if source not in clients and target not in clients:
        if source in _PREVIEW_STATE.values() or target in _PREVIEW_STATE.values():
            raise Refusal("Missing migration for a reviewed delivery state.")
        if any(v is not None and not re.fullmatch(VERSION, v) for v in (source, target)):
            raise Refusal("Unknown preview state. Confirm its state contract before switching.")
        return ()  # Existing two-kit protocols retain their own checks.
    versions = [contract.version for contract in _CONTRACTS]
    left = _PREVIEW_STATE.get(source, source)
    right = _PREVIEW_STATE.get(target, target)
    if left not in versions or right not in versions:
        raise Refusal("Unknown installation state. Missing migration to the requested release.")
    reverse = _ordered_reverse(source, target)
    prior = target if reverse else source
    if prior not in _DIRECT or (prior in clients and not _ordered_channel(prior, _DIRECT[prior].preview)):
        raise Refusal(f"Confirm the original {prior} publication and channel before switching.")
    start, end = versions.index(left), versions.index(right)
    if start != end and reverse != (start > end):
        raise Refusal("Release order disagrees with installation state order.")
    path = _CONTRACTS[min(start, end):max(start, end) + 1]
    if len(path) == 1 and not callable(path[0].validate):
        raise Refusal("Missing migration state validation for this change of supply.")
    for before, after in zip(path, path[1:]):
        if (before.version != after.previous or before.version not in _DIRECT
                or not callable(before.validate) or not callable(after.validate)
                or not callable(after.forward) or not callable(after.backward)):
            raise Refusal(f"Missing migration between {before.version} and {after.version}.")
    return path[::-1] if start > end else path


def _migrate(path: tuple[_Contract, ...], entries: dict[str, Entry],
             selection: Selection) -> dict[str, Entry]:
    """Translate a private copy. The source journal remains the recovery authority."""
    state = {key: Entry(**asdict(entry)) for key, entry in entries.items()}
    path[0].validate(state, selection)
    for before, after in zip(path, path[1:]):
        transform = after.forward if after.previous == before.version else before.backward
        if transform is None:
            raise Refusal(f"Missing migration between {before.version} and {after.version}.")
        state = transform(state)
        if (not isinstance(state, dict) or state.keys() != entries.keys()
                or any(not isinstance(value, Entry) or value.target != entries[key].target
                       or value.owner != entries[key].owner for key, value in state.items())):
            raise Refusal(f"Migration to {after.version} changed the recorded selection or ownership.")
        after.validate(state, selection)
    return state


def _reverse_transition(source: str, target: str) -> bool:
    """Choose which checked installation must supply the transition client."""
    if target == _MATERIAL_MANIFEST:
        return True
    if source == _MATERIAL_MANIFEST or source in _DIRECT_04:
        return False
    if target in _DIRECT_04 or target == DIRECT_050:
        return target != source
    if target in _PREVIEWS_FOR_060:
        return source != DIRECT_050 and source not in _PREVIEWS_FOR_060
    releases = {kit.manifest: name for name, kit in _DIRECT.items()}
    if len(releases) != len(_DIRECT):
        raise Refusal("More than one release claims the same supplied manifest.")
    return target in releases and (
        source not in releases or _ordered_reverse(releases[source], releases[target]))


def _node(path: Path) -> list[int]:
    info = path.lstat()
    return [info.st_dev, info.st_ino, info.st_mode, info.st_mtime_ns, info.st_ctime_ns]


def _directory(path: Path) -> list[int]:
    if missing_parents(path / "entry"):
        raise Refusal("Required directory missing. Restore both installations and the checkout.")
    return _node(path)[:3]


def _executor(runtime: Runtime) -> tuple[str, str]:
    """Require both venv executables to be the running interpreter."""
    python = Path(runtime.python)
    prefix = python.parent.parent
    if (not python.is_absolute() or python != prefix / "bin/python"
            or missing_parents(python) or not os.access(python, os.X_OK)
            or not python.samefile("/proc/self/exe")):
        raise Refusal("Select bin/python in two environments using the running Linux interpreter.")
    config = read(prefix / "pyvenv.cfg")
    if config is None or "include-system-site-packages=false" not in (
        line.lower().replace(" ", "") for line in config.data.decode().splitlines()
    ):
        raise Refusal("Use isolated virtual environments without system site packages.")
    executable = python.resolve(strict=True)
    binding = content_digest([str(python), str(executable), executable.stat().st_mode,
                              digest(executable.read_bytes()), config.identity()])
    return binding, content_digest([_node(python), _node(executable), stamp(config),
                                    _directory(prefix), _directory(runtime.package)])


def _reader_access(package: Path, version: str) -> None:
    """Check installed Python sources independently of release and byte comparisons."""
    for path in sorted(package.glob("*.py")):
        info = path.lstat()
        mode = stat.S_IMODE(info.st_mode)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or not mode & stat.S_IRUSR or mode & ~0o644):
            raise Refusal(
                f"Reader access denied for {version} graphvon/{path.name} "
                f"(owner {info.st_uid}, mode {mode:04o}). Restore the verified installation "
                f"as user {os.geteuid()} with regular owner-readable sources, no execution "
                "or special bits and no group or other write access. Preview again."
            )


def _distribution(site: Path, version: str) -> Path:
    """Require one discoverable Graphvon installation in this environment."""
    expected = site / f"graphvon-{version}.dist-info"
    # The metadata finder caches directory listings by mtime. Check the
    # live names too, including unversioned and legacy lookup candidates.
    candidates = set()
    for path in site.iterdir():
        stem, _, suffix = path.name.lower().rpartition(".")
        if suffix in {"dist-info", "egg-info"} and stem.partition("-")[0] == "graphvon":
            candidates.add(path)
    if candidates != {expected}:
        raise Refusal("Require exactly one Graphvon distribution matching each release.")
    info = expected / "METADATA"
    if info.resolve(strict=True) != info or not info.is_file():
        raise Refusal("Unresolved distribution metadata.")
    fields = BytesParser().parsebytes(info.read_bytes(), headersonly=True)
    installed = list(metadata.distributions(name="graphvon", path=[str(site)]))
    if (len(installed) != 1 or installed[0].version != version
            or fields.get_all("Name") != ["graphvon"] or fields.get_all("Version") != [version]):
        raise Refusal("Installed distribution identity differs from the release.")
    return info


def _yaml(site: Path) -> tuple[str, str]:
    """Re-read the installed wheel's payload even when imports are cached."""
    failure = "Check the PyYAML installation and its wheel record in both environments."
    distributions = list(metadata.distributions(name="PyYAML", path=[str(site)]))
    if len(distributions) != 1:
        raise Refusal(failure)
    distribution = distributions[0]
    package = site / "yaml"
    _directory(package)
    rows = {}
    instances = {}
    # Distribution.files can filter out missing members. Start from
    # the complete recorded inventory, including files no longer present.
    record = distribution.read_text("RECORD")
    if not record:
        raise Refusal(failure)
    try:
        for name, expected, size in csv.reader(record.splitlines(), strict=True):
            member = Path(name)
            if member.parent != Path("yaml"):
                continue
            path = package / member.name
            if member.name in rows or path.is_symlink() or not path.is_file():
                raise Refusal(failure)
            data = path.read_bytes()
            checksum = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=")
            if "sha256=" + checksum.decode("ascii") != expected or str(len(data)) != size:
                raise Refusal(failure)
            rows[member.name] = [expected, path.stat().st_mode]
            instances[member.name] = _node(path)
    except (csv.Error, ValueError, OSError) as error:
        raise Refusal(failure) from error
    if ("__init__.py" not in rows
            or {p.name for p in package.iterdir() if p.name != "__pycache__"} != rows.keys()):
        raise Refusal(failure)
    return content_digest([distribution.version, rows]), content_digest(instances)


@dataclass(frozen=True)
class Installation:
    folder: Path
    runtime: Runtime

    def _material_contract(self, bundle: Bundle, providers: dict) -> str:
        """Check both complete kits as data, including unselected inputs."""
        bundle.check_notices()
        for name in bundle.files:
            if name != bundle.wheel:
                bundle.source(name)
        package = self.runtime.package
        with ZipFile(BytesIO(bundle.source(bundle.wheel).data)) as wheel:
            modules = {name.removeprefix("graphvon/") for name in wheel.namelist()
                       if name.startswith("graphvon/") and name.endswith(".py")}
            notice = package / "LICENSE"
            if (modules != providers.keys() or notice.resolve() != notice or not notice.is_file()
                    or "graphvon/LICENSE" not in wheel.namelist()
                    or notice.read_bytes() != wheel.read("graphvon/LICENSE")):
                raise Refusal("Restore the complete installed wheel before transferring materials.")
        return content_digest({name: digest((package / name).read_bytes())
                               for name in ("__init__.py", "contracts.py", "method.py")})

    def observe(self, git: bool, *, materials: bool) -> dict:
        bundle = Bundle(self.folder)
        # A manifest carries the exact package name. The release record owns its channel.
        _version("v" + bundle.version, True)
        if bundle.wheel != f"graphvon-{bundle.version}-py3-none-any.whl":
            raise Refusal("Select two direct releases with matching wheel names.")
        executor, instance = _executor(self.runtime)
        package = self.runtime.package
        info = _distribution(package.parent, bundle.version)
        _reader_access(package, bundle.version)
        providers = bundle.providers(self.runtime)
        earlier = materials and bundle.sha == _MATERIAL_MANIFEST
        required = (_COMMON - {"transition.py"} if earlier else _COMMON) | (GIT_MODULES if git else set())
        if not required <= providers.keys():
            missing = ", ".join(sorted(required - providers.keys()))
            raise Refusal(f"Missing or changed provider content in {bundle.version}: {missing}. "
                          "Restore the matching verified wheel before switching.")
        _directory(package)
        if any(p.name not in providers and p.name not in {"LICENSE", "__pycache__"}
               for p in package.iterdir()):
            raise Refusal("Unverified package contents. Check the installed wheel.")
        dependency, dependency_instance = _yaml(package.parent) if git else (None, None)
        return {
            "version": bundle.version, "revision": bundle.revision,
            "manifest": bundle.sha, "wheel": bundle.files[bundle.wheel]["sha256"],
            "location": content_digest([str(self.folder), _directory(self.folder), str(package)]),
            "executor": executor, "providers": content_digest({k: providers[k] for k in required}),
            "yaml": dependency, "material_contract": self._material_contract(bundle, providers) if materials else None,
            "instances": content_digest([instance, dependency_instance, _node(info),
                                         *[_node(package / k) for k in sorted(required)]]),
        }


def _entry_readers(entry: Path, published: Runtime) -> str:
    """Bind the trusted entry to the installed 0.5.1 readers for the original pair."""
    package = Path(__file__).resolve().parent
    if (not sys.flags.isolated or not sys.flags.dont_write_bytecode
            or entry.resolve() != package / "obtain.py"):
        raise Refusal("Run the verified 0.6.0 graphvon-obtain with isolated Python and PyYAML.")
    _reader_access(package, "transition client")
    # The entry uses the same adoption and profile readers as 0.5.1.
    # Bind all loaded dependencies separately, including source diagnostics.
    _git_provider()
    readers = (_COMMON - {"transition.py"}) | {"git_docs.py"}
    modules = {}
    for name in sorted(GIT_MODULES | {"transition.py", "obtain.py"}):
        path = package / name
        key = __package__ if name == "__init__.py" else f"{__package__}.{path.stem}"
        loaded = sys.modules.get(key)
        if loaded is not None and Path(loaded.__file__).resolve() != path:
            raise Refusal("Entry module location changed. Restore the verified 0.6.0 entry.")
        data = path.read_bytes()
        if name in readers and data != (published.package / name).read_bytes():
            raise Refusal(f"Entry reader graphvon/{name} differs from the published 0.5.1 reader. "
                          "Restore the compatible 0.6.0 entry before switching.")
        modules[name] = [digest(data), _node(path)]
    return content_digest([sys.executable, str(package), modules])


def _material_launcher(client: Installation, expected: dict, proof: object) -> str:
    """Verify an in-process obtain launcher against the complete newer wheel."""
    runtime = Runtime.selected()
    package = runtime.package
    if (runtime.version != client.runtime.version or runtime.version not in _ordered_clients()
            or Path(__file__).resolve(strict=True) != package / "transition.py"
            or getattr(sys.modules.get("graphvon.transition"), "Transition", None) is not Transition):
        raise Refusal("Use the installed ordered release entry and its own transition module.")
    # The launcher and the newer endpoint can be different installations of
    # the same verified release. Neither installation vouches for the other.
    observed = Installation(client.folder, runtime).observe(False, materials=True)
    if any(observed[key] != expected[key]
           for key in ("version", "revision", "manifest", "wheel", "material_contract")):
        raise Refusal("Restore the same complete ordered client for the project method.")
    providers = Bundle(client.folder).providers(runtime)
    if not {"obtain.py", "transition.py"} <= providers.keys():
        raise Refusal("The verified release must supply both the entry and the method reader.")
    for key, loaded in tuple(sys.modules.items()):
        if key != "graphvon" and not key.startswith("graphvon."):
            continue
        filename = "__init__.py" if key == "graphvon" else key.removeprefix("graphvon.") + ".py"
        if (filename not in providers or not getattr(loaded, "__file__", None)
                or Path(loaded.__file__).resolve(strict=True) != package / filename):
            raise Refusal("Resolve the conflicting Graphvon module before transferring the project method.")
    # With -m graphvon.obtain the executing module is __main__. The holder
    # type still comes from graphvon.obtain, exactly as in the console entry.
    main = sys.modules.get("__main__")
    if getattr(getattr(main, "__spec__", None), "name", None) == "graphvon.obtain":
        if (not getattr(main, "__file__", None)
                or Path(main.__file__).resolve(strict=True) != package / "obtain.py"):
            raise Refusal("Restore the verified module entry before continuing.")
    owner = sys.modules.get("graphvon.obtain")
    if type(proof) is not getattr(owner, "_MaterialSwitch", None):
        raise Refusal("Use the original held method transfer in the verified entry.")
    # Only the transient reader observation includes installation instances.
    return content_digest([observed, providers, {k: _node(package / k) for k in providers}])


def _direct_recovery_reader(recovery: Installation, source: Installation, target: Installation) -> str:
    """Bind the independent reader to its own verified kit, keeping both endpoints intact."""
    runtime = Runtime.selected()
    package = runtime.package
    if (runtime != recovery.runtime or runtime.version != "0.6.2a2"
            or Path(__file__).resolve(strict=True) != package / "transition.py"
            or package in (source.runtime.package, target.runtime.package)):
        raise Refusal("Use the separate verified 0.6.2a2 recovery client.")
    observed = recovery.observe(True, materials=True)
    providers = Bundle(recovery.folder).providers(runtime)
    for key, module in tuple(sys.modules.items()):
        if key == "graphvon" or key.startswith("graphvon."):
            name = "__init__.py" if key == "graphvon" else key.removeprefix("graphvon.") + ".py"
            if (name not in providers or not getattr(module, "__file__", None)
                    or Path(module.__file__).resolve(strict=True) != package / name):
                raise Refusal("Restore the verified recovery client and its original readers.")
    for name in sorted((_COMMON - {"transition.py"}) | {"git_docs.py"}):
        expected = (package / name).read_bytes()
        if any((side.runtime.package / name).read_bytes() != expected for side in (source, target)):
            raise Refusal(f"Recovery requires matching graphvon/{name} readers in all three installations.")
    return content_digest([observed, providers])


def _check_readers(source: Installation, target: Installation, before: dict, after: dict,
                   selection: Selection, *, entry: Path | None = None,
                   material_switch: object | None = None, recovery: Installation | None = None) -> str | None:
    """Check both actual releases even when both projections render the destination."""
    receipt = None
    if recovery is not None and (entry is not None or material_switch is not None
            or not selection.codex or selection.handlers
            or (before["version"], before["manifest"]) not in {("0.6.0", DIRECT_060), ("0.6.1", DIRECT_061)}
            or (after["version"], after["manifest"]) != ("0.6.2a1", DIRECT_062A1)):
        raise Refusal("Recovery requires the original direct client transfer to the published 0.6.2a1.")
    if entry is not None and {before["manifest"], after["manifest"]} != {DIRECT_050, DIRECT_051}:
        raise Refusal("An independent entry client requires the published 0.5.0 and 0.5.1 kits.")
    if (selection.project_roles or (selection.needs_profile and selection.handlers.keys() != set(EVENTS))):
        if any(side["manifest"] in _DIRECT_04 or side["manifest"] == _MATERIAL_MANIFEST
               for side in (before, after)):
            raise Refusal("Keep this selection on a release supporting project roles and selected events.")
    required = _COMMON
    original, destination = before["manifest"], after["manifest"]
    reverse = _reverse_transition(original, destination)
    path = _migration_path(before.get("version"), after.get("version"))
    if recovery is not None and not path:
        raise Refusal("Restore the complete original migration path before recovery.")
    if material_switch is not None and (
            entry is not None or not path or _MATERIAL_MANIFEST in (original, destination)
            or selection.needs_profile or selection.templates or selection.skills):
        raise Refusal("Keep the existing direct method route for unsupported releases and selections.")
    if path:
        if reverse != _ordered_reverse(before["version"], after["version"]):
            raise Refusal("Use the verified original kit and the selected migration client in both directions.")
        prior, latest = (after, before) if reverse else (before, after)
        client, previous = (source, target) if reverse else (target, source)
        manifest = _DIRECT[prior["version"]].manifest
        published = _DIRECT.get(latest["version"])
        if (manifest != prior["manifest"]
                or (published and published.manifest != latest["manifest"])
                or previous.runtime.version != prior["version"]
                or client.runtime.version != latest["version"]):
            raise Refusal("Use the verified original kit and the selected migration client in both directions.")
        if recovery is not None:
            receipt = _direct_recovery_reader(recovery, source, target)
        elif material_switch is not None:
            receipt = _material_launcher(client, before if reverse else after, material_switch)
        elif (client.runtime != Runtime.selected()
              or Path(__file__).resolve() != client.runtime.package / "transition.py"):
            raise Refusal("Use the verified original kit and the selected migration client in both directions.")
        if manifest == _MATERIAL_MANIFEST:
            return  # The separate material contract checks both complete kits.
        required = (_READERS_04 if manifest in {*_DIRECT_04, DIRECT_050}
                    else _COMMON - {"transition.py"})
    elif _MATERIAL_MANIFEST in (original, destination):
        return  # The separate 0.3.0 material contract applies.
    elif reverse or _reverse_transition(destination, original):
        client, prior = (source, destination) if reverse else (target, original)
        if prior not in {*_DIRECT_04, DIRECT_050, *_PREVIEWS_FOR_060}:
            raise Refusal("Select the verified migration client for the published installation.")
        if prior == DIRECT_050 and client.runtime.version != "0.5.1":
            raise Refusal("Switch through the published 0.5.1 preview using the verified 0.6.0 graphvon-obtain entry for the 0.5.0 step.")
        if prior in _PREVIEWS_FOR_060 and client.runtime.version != "0.6.0":
            raise Refusal(f"Use the verified 0.6.0 client for the published {_PREVIEWS_FOR_060[prior]} installation.")
        if entry is not None:
            receipt = _entry_readers(entry, client.runtime)
        elif client.runtime != Runtime.selected():
            raise Refusal("Use the verified newer transition client in both directions.")
        required = _COMMON - {"transition.py"} if prior in _PREVIEWS_FOR_060 else _READERS_04
    # The per-installation observations retain full modes, provenance and
    # instance evidence. Only the reader bytes must agree across kits.
    for name in sorted(required):
        if (source.runtime.package / name).read_bytes() != (target.runtime.package / name).read_bytes():
            raise Refusal(f"Reader content differs in graphvon/{name}. "
                          "Use compatible adoption, method and transition implementations.")
    return receipt


class _TransferPair(SharedPair):
    """Keep unpublished membership changes out of the installed pair's reader."""

    _writing_local: Journal | None = None

    def _check_directories(self, local: Journal, staged: Path | None = None) -> None:
        local.check_current()
        self.check_current()
        source, target = local.path.parent, self.path.parent
        left, right = source.lstat(), target.lstat()
        if left.st_dev != right.st_dev or os.path.samestat(left, right):
            raise Refusal("Shared transfer requires distinct private journal directories on the same filesystem.")
        for folder, info in ((source, left), (target, right)):
            if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077 or not os.access(folder, os.W_OK | os.X_OK)):
                raise Refusal("Restore private, writable journal directories owned by the current user.")
        adoption_state.inspect_destination(self.path, "Common Git recovery record", journal=True)
        if staged is None:
            adoption_state.inspect_destination(local.path, "Local Git recovery record", journal=True)
        else:
            with os.scandir(source) as names:
                pending = {entry.name for entry in names if entry.name.startswith(".adopt-")}
            if pending != {staged.name}:
                raise Refusal("Preserve unexpected local staging names and reconcile them with the checkout owner.")

    def check_staging(self, local: Journal) -> None:
        with adoption_state._stage("Shared Git membership", "directory inspection"):
            self._check_directories(local)

    def replace_selection(self, local: Journal, previous: dict[str, str], *, recheck) -> None:
        # The published adoption reader owns the validation and the two-key update.
        self._writing_local = local
        try:
            super().replace_selection(local, previous, recheck=recheck)
        finally:
            self._writing_local = None

    def save(self, *, recheck=None) -> None:
        local = self._writing_local
        if local is None:
            return super().save(recheck=recheck)
        if self._saved is None or self.phase != "installed" or recheck is None:
            raise Refusal("Require an installed shared pair before replacing its membership.")
        # Retain the checked v2 envelope. Only the dependencies of both slots change.
        data = _json(self._saved)
        if all(data["items"][event]["dependencies"] == self.members for event in EVENTS):
            return
        for event in EVENTS:
            data["items"][event]["dependencies"] = self.members
        del data["sha256"]
        data["sha256"] = content_digest(data)
        value = File((canonical_json(data) + "\n").encode(), 0o600)
        self.check_staging(local)
        location = "Shared Git membership"
        # A crash before rename leaves a visible local recovery conflict. Older
        # executors inspect the common journal and their own checkout only.
        with ExitStack() as stack, adoption_state._stage(location, "transfer"):
            def directory(path: Path) -> int:
                fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                stack.callback(os.close, fd)
                return fd

            source = directory(local.path.parent)
            target = directory(self.path.parent)
            fd, name = adoption_state._temporary(local.path, source, False)
            with os.fdopen(fd, "w+b", buffering=0) as stream:
                prepared = None
                try:
                    adoption_state._write(stream, value)
                    prepared = adoption_state._file(stream)
                    if prepared != value:
                        raise Refusal("Shared membership preparation changed. Preserve the local file.")
                    recheck()
                    self._check_directories(local, name)
                    if (not os.path.samestat(os.fstat(source), local.path.parent.lstat())
                            or not os.path.samestat(os.fstat(target), self.path.parent.lstat())):
                        raise Refusal("Journal directory changed. Preserve both journals and review again.")
                    adoption_state._check_name(name, fd, 1, location)
                    if not same_file(prepared, adoption_state._file(stream)):
                        raise Refusal("Shared membership staging changed. Preserve it for its owner.")
                    self.check_current()
                except BaseException:
                    if prepared is None:
                        adoption_state._cancel_preparation(name, stream, value, location)
                    elif prepared == value:
                        adoption_state._discard(name, stream, prepared, location)
                    raise
                # No copy fallback and no staging cleanup after an uncertain rename.
                self._saved = adoption_state._publish(
                    self.path, target, stream, name, self._saved, prepared, location)
                with adoption_state._stage(location, "source directory sync", effected=True):
                    os.fsync(source)
                # _publish has closed the stream and verified the destination.
                # Confirm both journal directories are clear before committing locally.
                self._check_directories(local)


class _SharedTransfer:
    """Keep the common executor and every other selection during a local handoff."""

    def __init__(self, checkout: Checkout, local: Journal, installations: tuple[Installation, ...],
                 python: Path, shared_bundle: Path | None = None):
        self.checkout, self.local = checkout, local
        self.pair = _TransferPair(checkout.common)
        self.pair.observe_private_hooks()
        self.inherited = bool(set(EVENTS) & local.entries.keys())
        if (self.inherited and (not set(EVENTS) <= local.entries.keys()
                               or checkout.git_dir != checkout.common)):
            raise Refusal("Restore the original checkout-local pair before its shared handoff.")
        if shared_bundle and self.inherited:
            raise Refusal("Use --shared-bundle only to retain an installed common pair. "
                          "Coordinate a new pair separately with all worktree owners.")
        target = installations[0]
        relative_package = target.runtime.package.relative_to(Path(target.runtime.python).parent.parent)
        # An explicit third supply must match the existing pair. It cannot
        # authorize replacing the executor or changing either hook.
        folders = (shared_bundle,) if shared_bundle else tuple(side.folder for side in installations)
        for folder in folders:
            try:
                bundle = Bundle(folder)
            except (Refusal, OSError, ValueError) as error:
                if not shared_bundle:
                    raise
                raise Refusal("Restore the complete verified --shared-bundle for the installed pair. "
                              "Coordinate any replacement with all worktree owners.") from error
            if bundle.sha == _MATERIAL_MANIFEST:
                continue
            if self.pair.entries and bundle.sha != self.pair.entries[EVENTS[0]].release:
                continue
            runtime = Runtime(bundle.version, python.parent.parent / relative_package, str(python))
            installation = Installation(folder, runtime)
            try:
                observation = installation.observe(True, materials=True)
            except Refusal:
                if shared_bundle or self.pair.entries:
                    raise
                continue
            if observation["manifest"] != bundle.sha:
                raise Refusal("Shared supply changed. Restore the original kit and preview again.")
            self.installation = installation
            break
        else:
            if self.inherited:
                raise Refusal("Use a verified --shared-python from a selected compatible release "
                              "for the initial handoff. Coordinate any replacement separately.")
            raise Refusal("Supply the installed pair's verified --shared-python and --shared-bundle. "
                          "Coordinate executor replacement separately with all worktree owners.")
        self.executor = self.installation.runtime
        excluded = (*checkout.roots, *(Path(side.runtime.python).parent.parent.resolve()
                                      for side in installations))
        if any(Path(name).is_relative_to(root) for name in self.executor._launcher_paths(python)
               for root in excluded):
            raise Refusal("Keep the shared executor outside both local installations and all worktrees.")
        self.binding = self.executor.git_identity()
        self.bundle = bundle
        self.active = not self.inherited
        pending = local.release_change
        if pending:
            saved = pending.get("shared")
            if (not isinstance(saved, dict) or set(saved) != {"members", "inherited"}
                    or type(saved["inherited"]) is not bool or saved["inherited"] != self.inherited
                    or not isinstance(saved["members"], dict)):
                raise Refusal("Restore the original shared transfer reservation.")
            self.previous = saved["members"]
        else:
            if self.inherited:
                if self.pair.entries:
                    raise Refusal("Both common and local hook claims exist. Resolve ownership first.")
                self.previous = {}
            else:
                if not self.pair.selected(local):
                    raise Refusal("Require a confirmed shared selection before transferring it.")
                self.previous = self.pair.dependency(local)
        if (self.inherited and self.previous) or (not self.inherited and (
                self.previous.keys() != self.pair.keys_for(local)
                or not all(is_digest(v) for v in self.previous.values())
                or len(set(self.previous.values())) != 1)):
            raise Refusal("Invalid original shared membership. Preserve its recovery record.")
        self.inventory = self.inspect(verify_readers=True)

    def _neighbor(self, root: Path, *, verify_readers: bool) -> tuple:
        checkout = self.checkout
        tree = Checkout.discover(root, registrations=checkout.roots)
        if (tree.common != checkout.common or tree.configured
                or tree.slots != {event: checkout.common / "hooks" / event for event in EVENTS}
                or (root == checkout.roots[0]) != (tree.git_dir == checkout.common)
                or _git(root, "config", "--get-regexp", r"^hook\.", optional=True)):
            raise Refusal("Worktree Git routes changed. Resolve the registered consumers before transfer.")
        instance = checkout_identity(root, tree.git_dir)
        if root == checkout.root:
            return tree.git_dir, [instance], {}
        local = Journal(root, tree.git_dir)
        selected = self.pair.selected(local)
        material = []
        if selected:
            saved = read(tree.profile)
            profile = _json(saved)
            provider = _git_provider()
            provider.validate_profile(profile, root)
            handlers = {event: {"path": str(tree.slots[event]), "sha256": entry.installed["sha256"]}
                        for event, entry in self.pair.entries.items()}
            if (profile.get("shared_git") != self.binding
                    or profile.get("shared_executor") != self.executor.locations()
                    or profile["handlers"] != handlers or provider.check_materials(root, profile, None)):
                raise Refusal("Restore the selected neighbor's profile and materials before transfer.")
            for name in sorted({profile["method"], *profile["templates"].values(),
                                *profile.get("skills", {}).values(),
                                *(row["path"] for row in profile.get("sources", {}).values()),
                                *(row["path"] for row in profile.get("records", {}).values())}):
                file = read(root / name)
                if verify_readers and name == profile["method"]:
                    if file is None:
                        raise Refusal("Restore the selected neighbor's method before transfer.")
                    _validate_executor_profile(self.executor, saved, file)
                material.append([name, identity(file), stamp(file)])
        elif local.entries.keys() & {*EVENTS, "profile"} or read(tree.profile) is not None:
            raise Refusal("A neighboring private Git binding needs its own verified handoff.")
        local.check_current()
        return tree.git_dir, [instance, local.binding, material], self.pair.dependency(local) if selected else {}

    def inspect(self, *, verify_readers: bool = False) -> str:
        checkout, pair = self.checkout, self.pair
        pair.check_current()
        self.local.check_current()
        if (Checkout.registrations(checkout.root) != checkout.roots
                or not checkout.roots or checkout.roots[0] / ".git" != checkout.common
                or checkout.root not in checkout.roots or self.executor.git_identity() != self.binding):
            raise Refusal("Shared executor or worktree membership changed. Preview again.")
        if pair.entries:
            if pair.phase != "installed":
                raise Refusal("Finish the pending common Git operation first.")
            pair.check_slots()
            for event, entry in pair.entries.items():
                supplied = self.bundle.source(entry.source)
                if ((entry.version, entry.revision, entry.release)
                        != (self.bundle.version, self.bundle.revision, self.bundle.sha)
                        or entry.choice != self.binding or entry.supplied != supplied.identity()
                        or entry.installed != _git_hook(event, supplied, self.executor.python,
                                                        shared=True).identity()):
                    raise Refusal("The common pair differs from the verified shared executor.")
        elif not self.inherited:
            raise Refusal("The common pair disappeared. Preserve the local selection.")
        inventory, members, directories = [], {}, set()
        with ThreadPoolExecutor(max_workers=min(8, len(checkout.roots))) as readers:
            # Check each actual reader once, then bind all its inputs on
            # every guard, including the recheck immediately before writing.
            inspect = partial(self._neighbor, verify_readers=verify_readers)
            for directory, observation, dependency in readers.map(inspect, checkout.roots):
                if directory in directories:
                    raise Refusal("Registered worktrees share a private Git directory.")
                directories.add(directory)
                inventory.append(observation)
                members.update(dependency)
        neighbors = {k: v for k, v in pair.members.items() if k not in pair.keys_for(self.local)}
        if members != neighbors or Checkout.registrations(checkout.root) != checkout.roots:
            raise Refusal("A shared consumer is missing or changed. Reconcile membership before transfer.")
        pair.check_current()
        observed = self.installation.observe(True, materials=True)
        if observed["manifest"] != self.bundle.sha or self.executor.git_identity() != self.binding:
            raise Refusal("Shared executor or kit changed. Restore the recorded supply and preview again.")
        return content_digest([inventory, neighbors, self.binding, observed])

    def describe(self) -> dict:
        return {
            "handoff": "inherit" if self.inherited else "retain",
            "version": self.bundle.version, "revision": self.bundle.revision, "manifest": self.bundle.sha,
            "executor_sha256": self.binding, "worktrees_sha256": self.inventory,
            "worktrees": len(self.checkout.roots), "selected_here": True,
            "selections": len(self.pair.members) // 2 + int(self.inherited and not self.pair.entries),
        }

    def check(self, bundle: Bundle | None = None) -> None:
        if self.inspect() != self.inventory:
            raise Refusal("A shared consumer changed. Preserve all selections and preview again.")


def _shared_target(checkout: Checkout, target: Installation, python: Path) -> Runtime:
    """Check the operator-selected durable interpreter against the one chosen release."""
    relative_package = target.runtime.package.relative_to(Path(target.runtime.python).parent.parent)
    runtime = Runtime(target.runtime.version, python.parent.parent / relative_package, str(python))
    Installation(target.folder, runtime).observe(True, materials=True)
    executor, _ = target.runtime.shared_executor(python, checkout.roots)
    if executor != runtime:
        raise Refusal("Select the independent target executor from the verified release.")
    return executor


def _shared_layout(checkout: Checkout, trees: dict[str, Checkout]) -> None:
    """Keep the physical pair independent of each worktree's recorded participation."""
    roots = checkout.roots
    if (not roots or len(trees) != len(roots) or set(trees) != set(map(str, roots))
            or trees.get(str(checkout.root)) != checkout
            or len({tree.git_dir for tree in trees.values()}) != len(roots)):
        raise Refusal("Reconcile all registered worktrees and private Git directories.")
    slots = {event: checkout.common / "hooks" / event for event in EVENTS}
    for root in roots:
        tree = trees[str(root)]
        if (tree.root != root or tree.roots != roots or tree.common != checkout.common
                or tree.configured or tree.slots != slots
                or (root == roots[0]) != (tree.git_dir == checkout.common)):
            raise Refusal("Preserve both common Git slots. Review the effective route with every owner.")


def shared_upgrade_plan(checkout: Checkout, trees: dict[str, Checkout], target: Installation,
                        python: Path, participant, settings: Path | None) -> dict | None:
    """Resolve every member from the common pair before any checkout leaves it."""
    _shared_layout(checkout, trees)
    pair = SharedPair(checkout.common)
    pair.check_current()
    pair.check_slots()
    if pair.phase != "installed":
        raise Refusal("Reconcile the earlier common Git operation before changing providers.")
    executor = _shared_target(checkout, target, python)
    previous = pair.entries[EVENTS[0]].choice
    unchanged = executor.git_identity() == previous
    members, covered = {}, {}
    original = None
    for name, tree in trees.items():
        local = Journal(tree.root, tree.git_dir)
        if not pair.selected(local):
            if read(tree.profile) or "profile" in local.entries:
                raise Refusal("Resolve an unconfirmed neighboring selection with its checkout owner.")
            continue
        dependency = pair.dependency(local)
        if covered.keys() & dependency.keys():
            raise Refusal("A shared participant is listed more than once.")
        covered.update(dependency)
        profile = _json(read(tree.profile))
        handlers = {event: {"path": str(tree.slots[event]), "sha256": entry.installed["sha256"]}
                    for event, entry in pair.entries.items()}
        if profile.get("handlers") != handlers:
            raise Refusal("The existing shared profile must bind both supplied Git events.")
        old = profile.get("shared_executor")
        if not old or original is not None and old != original or profile.get("shared_git") != previous:
            raise Refusal("Reconcile the original common executor in every selected profile.")
        original = old
        if unchanged:
            # An already finished group must not require a new manual reference.
            if old != executor.locations():
                raise Refusal("Confirm the recorded Git executor for every selected worktree.")
            local.check_current()
            continue
        installed, selection = participant(tree)
        choice = Selection.load(selection, None)
        if choice.handlers != dict.fromkeys(EVENTS) or choice.codex and not settings:
            raise Refusal("Supply each selected profile and the reviewed client inventory for shared transfer.")
        if profile.get("pre_action") != choice.pre_action:
            raise Refusal("Restore the participant's exact pre-action selection, including its send policy.")
        if tree != checkout:
            # The initiating checkout still has its old supply during this
            # preview. Each neighbor can already prove its original adoption.
            original_plan = Plan(tree.root, installed.bundle, installed.direct().runtime, selection,
                                 codex_settings=settings, shared_python=Path(old["python"]))
            if (not original_plan.shared or not original_plan.shared.active
                    or original_plan.verify()["status"] != "prepared"):
                raise Refusal("Verify the selected participant's original profile, interpreter and materials.")
            original_plan._check_shared_withdrawal({"profile", *EVENTS} | ({"codex"} if choice.codex else set()))
        if any(Path(location).is_relative_to(installed.python.parent.parent)
               for location in Runtime._launcher_paths(python)):
            raise Refusal("Keep the common executor outside every participant's installation.")
        bundle = Bundle(installed.bundle)
        for event in EVENTS:
            source = "integrations/git/" + event
            if bundle.source(source) != Bundle(target.folder).source(source):
                raise Refusal("Reconcile incompatible Git launcher formats in the selected worktrees.")
        members[name] = {"seal": installed.seal, "selection": stamp(read(selection)), "codex": choice.codex,
                         "pre_action": content_digest(choice.pre_action),
                         "profile": stamp(read(tree.profile)) if tree != checkout else None}
    pair.check_current()
    if covered != pair.members or Checkout.registrations(checkout.root) != checkout.roots:
        raise Refusal("Reconcile all registered worktrees and the complete common selection.")
    if unchanged:
        if not pair.selected(Journal(checkout.root, checkout.git_dir)):
            raise Refusal("The requesting checkout does not own a selection on this pair.")
        return None
    if str(checkout.root) not in members:
        raise Refusal("Identify every selected checkout and pin before changing the shared executor.")
    return {"members": members, "original": original["python"], "previous": previous,
            "target": str(python), "executor": executor.git_identity()}


def _pending_shared_member(pair: SharedPair, trees: dict[str, Checkout], approved: dict):
    """Only the issuing checkout can finish a profile without its membership."""
    pending = None
    for name, tree in trees.items():
        local = Journal(tree.root, tree.git_dir)
        profile = local.entries.get("profile")
        selected = pair.selected(local)
        if not profile:
            if selected or read(tree.profile) is not None:
                raise Refusal("Reconcile an unrecorded shared profile before continuing.")
            continue
        binding = profile.dependencies.get("shared_git")
        if (name not in approved["members"] or profile.owner != "graphvon"
                or binding not in (approved["previous"], approved["executor"])
                or pair.entries and pair.entries[EVENTS[0]].choice != binding):
            raise Refusal("Unconfirmed shared participant. Restore the reviewed membership.")
        if selected and pair.phase == "installed" and profile.phase == "installed":
            continue
        removing = binding == approved["previous"]
        phase = "retiring" if removing else "preparing"
        local_phase = "removing" if removing else "installing"
        if (pending or profile.phase not in ("installed", local_phase)
                or selected and (pair.phase != phase or profile.phase != "installed")
                or not selected and pair.entries and pair.phase != "installed"):
            raise Refusal("Ambiguous pending shared profiles. Reconcile the affected worktrees first.")
        pending = (name, "remove" if removing else "apply",
                   Path(approved["original"] if removing else approved["target"]))
    pair.check_current()
    return pending


def transfer_shared_profiles(checkout: Checkout, trees: dict[str, Checkout], target: Installation,
                             approved: dict, participant, settings: Path | None, recheck) -> None:
    """Withdraw only the dependent registrations and Git group, then rejoin through adoption."""
    _shared_layout(checkout, trees)
    members = approved["members"]
    if str(checkout.root) not in members or not members.keys() <= trees.keys():
        raise Refusal("Restore the reviewed worktrees before resuming the common transfer.")
    order = [str(checkout.root), *sorted(members.keys() - {str(checkout.root)})]
    python = Path(approved["target"])
    executor = _shared_target(checkout, target, python)

    def guard():
        recheck()
        if executor.git_identity() != approved["executor"]:
            raise Refusal("Target Git executor changed. Restore the verified installation.")
        pair = SharedPair(checkout.common)
        pair.check_slots()
        # Withdrawal is in reverse order, activation in forward order.
        # At either boundary the selected members must form a prefix.
        covered = set()
        detached = False
        for name in order:
            tree = trees[name]
            installed, selection = participant(tree)
            expected = members[name]
            if (installed.seal != expected["seal"]
                    or stamp(read(selection)) != expected["selection"]
                    or content_digest(Selection.load(selection, None).pre_action) != expected["pre_action"]):
                raise Refusal("Selected worktree inputs changed. Preserve every pin and reconcile the transfer.")
            local = Journal(tree.root, tree.git_dir)
            keys = pair.keys_for(local)
            if keys & pair.members.keys():
                if detached or keys & covered or not pair.selected(local):
                    raise Refusal("Unexpected participant order. Reconcile the interrupted common transfer.")
                covered.update(keys)
            else:
                detached = True
            profile = local.entries.get("profile")
            if profile:
                binding = profile.dependencies.get("shared_git")
                if (binding not in (approved["previous"], approved["executor"])
                        or binding == approved["previous"] and expected["profile"] and profile.phase == "installed"
                        and stamp(read(tree.profile)) != expected["profile"]):
                    raise Refusal("A participating profile changed. Reconcile it with the checkout owner.")
        if pair.members.keys() != covered or any(
                entry.choice not in (approved["previous"], approved["executor"]) for entry in pair.entries.values()):
            raise Refusal("Common Git membership changed. Preserve the pair and review all participants.")
        pair.check_current()
        return pair

    def plan(name, command):
        tree = trees[name]
        installed, selection = participant(tree)
        result = Plan(tree.root, installed.bundle, installed.direct().runtime, selection,
                      codex_settings=settings, shared_python=command)
        if result.git_problem or not result.shared or not result.same_release or result.unmapped:
            raise Refusal(result.git_problem or "Reconcile the participant's original adoption before reselecting Git.")
        return result

    def roles(name):
        return ["profile", *EVENTS] + (["codex"] if members[name]["codex"] else [])

    def change(name, operation, current):
        guard()
        identifier = current.removal_id if operation == "remove" else current.plan_id
        result = current.change(operation, identifier, roles(name), coordinated=True, shared_owner=True)
        if result["status"] != "done":
            raise Refusal("Shared Git transfer interrupted. Keep the original inputs and retry --full-upgrade. "
                          + " ".join(result.get("blocked", {}).values()))
        guard()

    pair = guard()
    pending = _pending_shared_member(pair, trees, approved)
    if pending:
        name, operation, command = pending
        # While the sole pair itself is changing it still names the first
        # member. Otherwise only the first detached member may be in flight.
        index = 0 if pair.phase in ("preparing", "retiring") else len(pair.members) // 2
        if index >= len(order) or name != order[index]:
            raise Refusal("Reconcile the interrupted participant before changing any other worktree.")
        change(name, operation, plan(name, command))
    leaving = []
    for name in order:
        tree = trees[name]
        local = Journal(tree.root, tree.git_dir)
        record = local.entries.get("profile")
        if record is None or record.dependencies.get("shared_git") == approved["executor"]:
            continue
        # Validate the projected profile and every remaining withdrawal before
        # releasing even the first participant. No worktree material is removed.
        current = plan(name, Path(approved["original"]))
        current._check_shared_withdrawal(set(roles(name)))
        profile = _json(current.items["profile"].proposed)
        profile.update(shared_git=approved["executor"], shared_executor=executor.locations())
        for event in EVENTS:
            source = current.bundle.source("integrations/git/" + event)
            profile["handlers"][event]["sha256"] = digest(_git_hook(event, source, str(python), shared=True).data)
        projected = File((canonical_json(profile) + "\n").encode(), 0o600)
        method = current.items["method"].proposed
        _validate_executor_profile(executor, projected, method)
        if current.selection.codex:
            client = current.items["codex"]
            prior = (client.record.previous() if client.record and client.record.owner == "graphvon"
                     else read(tree.root / CODEX))
            _select_client(settings, tree.root, prior, projected, method, client.supplied, current.runtime.python)
        leaving.append(name)
    for name in reversed(leaving):
        change(name, "remove", plan(name, Path(approved["original"])))
    # The initiating checkout owns the target supply. It creates the new
    # pair before any peer joins with its own unchanged local selection.
    for name in order:
        current = plan(name, python)
        if not current.shared.active or any(current.items[key].action != "unchanged" for key in roles(name)):
            change(name, "apply", current)
    guard()
    for name in order:
        current = plan(name, python)
        if (not current.shared.active or current.shared.binding != approved["executor"]
                or content_digest(_json(read(trees[name].profile)).get("pre_action")) != members[name]["pre_action"]
                or current.verify()["status"] != "prepared"):
            raise Refusal("Verify every common Git profile and dependent registration before resuming work.")
    settled = guard()
    if (settled.phase != "installed" or len(settled.members) != 2 * len(order)
            or settled.entries[EVENTS[0]].choice != approved["executor"]
            or _pending_shared_member(settled, trees, approved) is not None):
        raise Refusal("Confirm both events and the original membership before resuming Git work.")


class _Projection(Plan):
    """Render adoption choices separately from ordinary single-release eligibility."""

    def __init__(self, root: Path, installation: Installation, profile: Path,
                 *, retain: set[str] | None = None, codex_settings: Path | None = None,
                 shared: _SharedTransfer | None = None, shared_python: Path | None = None,
                 client_installation: Installation | None = None, settled: bool = False,
                 migrated: dict[str, Entry] | None = None):
        self.original = retain is None
        self.migrated = migrated
        self.retain = retain or set()
        self.transfer_shared = shared
        self.installation = installation
        self.client_installation = client_installation
        self.client_bundle = Bundle(client_installation.folder) if client_installation else None
        self.client_providers = (self.client_bundle.providers(client_installation.runtime)
                                 if client_installation else None)
        self.settled = settled
        super().__init__(root, installation.folder, installation.runtime, profile,
                         codex_settings=codex_settings,
                         shared_python=Path(shared.executor.python) if shared else shared_python)

    def component_bundle(self, key: str) -> Bundle:
        return self.client_bundle if key == "codex" and self.client_bundle else self.material_bundle

    def _shared_selection(self, shared_python: Path):
        shared = self.transfer_shared
        if shared is None:
            return super()._shared_selection(shared_python)
        shared.check()
        return None if self.original and shared.inherited else shared

    def _prepare(self, item: Item, *, finish: bool = True) -> None:
        self.same_release = all(
            (entry.version, entry.revision, entry.release) == (
                self.component_bundle(key).version, self.component_bundle(key).revision,
                self.component_bundle(key).sha,
            ) for key, entry in self.journal.entries.items()
        )
        entry = self.journal.entries.get(item.key)
        if (_material(item.key) and entry and entry.phase == "installed"
                and (entry.target, entry.source) == (item.target, item.source)
                and (item.key in self.retain or entry.owner == "project")):
            # The source projection validates the original choice and ownership
            # before admitting a handoff. Later projections reconstruct that
            # same project mapping from the journal, including default paths.
            # Keep the supplied profile unchanged and use ordinary reuse checks.
            selection = self.selection
            try:
                self.selection = replace(selection, reuse=selection.reuse | {item.target})
                super()._prepare(item, finish=finish)
            finally:
                self.selection = selection
            return
        if item.key == "codex" and self.client_installation:
            # Resolve the registration with its own verified release while
            # retaining the receiving project's projected prerequisites.
            runtime, bundle, providers, compatible = self.runtime, self.bundle, self.providers, self.compatible
            try:
                self.runtime, self.bundle = self.client_installation.runtime, self.client_bundle
                self.providers = self.client_providers
                self.compatible = CORE <= self.providers.keys()
                super()._prepare(item, finish=finish)
            finally:
                self.runtime, self.bundle, self.providers, self.compatible = runtime, bundle, providers, compatible
            return
        if (item.key in EVENTS and self.transfer_shared and self.transfer_shared.inherited
                and self.original):
            # This is a rendering of the proven original claim, not permission
            # to install a new private handler into shared slots.
            item.supplied = item.read_source(self.bundle)
            item.proposed = _git_hook(item.key, item.supplied, self.runtime.python)
            if finish:
                self._finish(item)
        else:
            super()._prepare(item, finish=finish)

    def _read_journal(self) -> Journal:
        self.material_bundle = self.bundle
        journal = Journal(self.checkout.root, self.checkout.git_dir, recover_release=True)
        journal.check_current()
        # Plan may subsequently bind additional private directory observations.
        # Compare each read at the same stage, before and after that enrichment.
        self.initial_binding = journal.binding
        if self.migrated is not None:
            # Only the destination rendering sees translated bindings. All
            # ownership checks and recovery writes use the source journal.
            journal.entries = self.migrated
        return journal

    def _item(self, key, target, source, requires=()):
        item = super()._item(key, target, source, requires)
        if key in EVENTS and self.transfer_shared and self.transfer_shared.inherited:
            item.record = self.journal.entries.get(key)
        if key in self.retain:
            # A proven former copy becomes a retained project mapping, never
            # a new managed publication or a claim on an unrecorded file.
            item.record = None
        return item

    def _finish(self, item: Item) -> None:
        if self.settled:
            super()._finish(item)
            return
        pending = self.journal.release_change or {}
        files = pending.get("files", {})
        proof = files.get("method") if isinstance(files, dict) else None
        recovering_method = (isinstance(proof, list) and len(proof) == 2 and item.local is not None
                             and _confirmed(proof, item.local))
        if item.key == "method" and not item.reason and (not self.original or recovering_method):
            # Resolve the offered method against its own source. The installed
            # starter can still be from the preceding release during preview.
            self.procedure = _procedure(item.proposed, self.selection, self.checkout.root,
                                        _static_copy(item.proposed, item.supplied))
        self._bind(item, recorded=self.original)
        item.bind_shared_hook(self.shared)


def _material(key: str) -> bool:
    return key.startswith(("template:", "skill:"))


def _material_consumers(checkout: Checkout, common: Path, *, unpinned: bool = False) -> str:
    """Allow registered worktrees, without taking over any active controls."""
    hooks = common / "hooks"
    # Standalone clients can encounter a common claim made by a newer
    # shared installer. The former checkout-local layout has no authority.
    shared = getattr(adoption_state, "SharedPair", None)
    pair_state = "graphvon-shared/pair/state.json"
    if shared is not None and shared.state != "graphvon/shared/state.json":
        pair_state = shared.state
    settings = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "hooks.json"
    if (checkout.configured or any(checkout.slots[k] != hooks / k for k in EVENTS)
            or _git(checkout.root, "config", "--get-regexp", r"^hook\.", optional=True)
            or any(read(path) is not None for path in (
                checkout.profile, common / pair_state, checkout.root / CODEX, settings
            ))):
        raise Refusal("Material transfer requires unoccupied Git and client bindings.")
    directory = None
    if not missing_parents(hooks / "entry"):
        directory = _directory(hooks)
        if any(not path.name.endswith(".sample") for path in hooks.iterdir()):
            raise Refusal("Resolve existing Git handlers with their owners before material transfer.")
    worktrees = _git(checkout.root, "worktree", "list", "--porcelain", "-z")
    roots = [Path(os.fsdecode(row.removeprefix(b"worktree "))) for row in worktrees.split(b"\0")
             if row.startswith(b"worktree ")]
    if checkout.root not in roots:
        raise Refusal("Cannot establish the registered material consumer.")
    evidence = [str(common), _directory(common), directory, str(settings),
                [[str(root), _directory(root)] for root in roots]]
    if unpinned:
        # Use the release entry's paths without loading untrusted recovery data.
        from .obtain import _Choice, _scope

        home = Path.home() / ".local/share/graphvon/releases" / _scope(checkout)
        choice = _Choice(home, "initial", None, {}, None)
        for path, claim in ((home, "pin or private installation"),
                            (choice.folder, "alternate release directory (.versions)"),
                            (choice.receipt_path, "switch receipt (.switch)")):
            try:
                if missing_parents(path):
                    continue
                path.lstat()
            except FileNotFoundError:
                continue
            except (OSError, Refusal):
                pass  # An unreadable or ambiguous path also prevents confirming absence.
            raise Refusal(f"Resolve this checkout's {claim} with its owner before transfer.")
        evidence.append(str(home))
    return content_digest(evidence)


def _inputs(checkout: Checkout, profile: Path, selection: Selection) -> tuple[dict, dict]:
    files = {"selection": profile}
    files.update({role: checkout.root / name for role, name in selection.method_inputs().items()})
    observed = {}
    instances = {}
    for role, path in files.items():
        file = read(path)
        if file is None:
            raise Refusal("Restore the selection, local decisions and declared method inputs.")
        observed[role] = content_digest([str(path), file.identity()])
        instances[role] = stamp(file)
    return observed, instances


def _confirmed(evidence: list, file: File) -> bool:
    prepared, published = evidence
    return file.stamp == published if published else file.birth == prepared


def project_profile_without_notice(selection: Selection, entries: dict[str, Entry]) -> bool:
    """Necessary v2 record shape only. This does not identify an absence from disk.

    The caller must still check the actual owner, file, selection, independent
    requirements and the issuing plans. A retained notice never enters here.
    """
    if ("license" in entries or selection.codex or not selection.handlers
            or selection.handlers.keys() - set(EVENTS) or not all(selection.handlers.values())
            or NOTICE in selection.method_inputs().values()
            or any(rule["path"] == NOTICE for rule in selection.documents)):
        return False
    roles = {
        "method": (selection.method, BASE, set()),
        "profile": ("graphvon/adoption/profile.json", "manifest.json",
                    {"method", *("template:" + k for k in selection.templates)}),
        **{"template:" + k: (v, TEMPLATES.get(k, v), set()) for k, v in selection.templates.items()},
        **{"skill:" + k: (v, SKILLS.get(k, v), {"method"}) for k, v in selection.skills.items()},
        **{event: ("hooks/" + event, "integrations/git/" + event, {"profile"})
           for event in selection.handlers},
    }
    if roles.keys() != entries.keys():
        return False
    profile = entries["profile"]
    for key, (target, source, required) in roles.items():
        entry = entries[key]
        if (target == NOTICE or (entry.target, entry.source) != (target, source)
                or entry.phase != "installed" or entry.observed != entry.installed
                or (entry.version, entry.revision, entry.release)
                != (profile.version, profile.revision, profile.release)):
            return False
        if key == "profile":
            if (entry.owner != "graphvon" or entry.prior is not None
                    or entry.prior_stamp or not entry.prepared or not entry.published
                    or entry.supplied["sha256"] != entry.release):
                return False
        elif (entry.owner != "project" or entry.prior != entry.installed
              or entry.prior_stamp or entry.prepared or entry.published):
            return False
        if key in EVENTS and selection.handlers[key] != {"sha256": entry.installed["sha256"]}:
            return False
        if key in selection.project_roles and (
                entry.supplied != entry.installed
                or entry.installed["sha256"] != selection.project_roles[key]):
            return False
        dependencies = {name: content_digest([entries[name].choice, entries[name].installed])
                        for name in required}
        if key == "method" and entry.dependencies:
            # Older choices can predate path dependencies. Their method
            # inputs and actual choice still have to match the original plan.
            dependencies = {role: content_digest(path) for role, path in selection.method_inputs().items()}
        if entry.dependencies != dependencies:
            return False
    return True


def _preserved_input(path: Path) -> str:
    """Keep absence or the exact prior instance in the durable recovery basis."""
    current = read(path)
    if current is None:
        return content_digest([str(path), None])
    info = path.lstat()
    if ((info.st_dev, info.st_ino) != current.node or info.st_nlink != 1
            or not same_file(current, read(path))):
        raise Refusal("A retained input changed. Preserve the project files and preview again.")
    return content_digest([str(path), current.identity(), current.stamp, current.node,
                           info.st_uid, info.st_gid, info.st_nlink])


def _check_controls(checkout: Checkout, selection: Selection, entries: dict[str, Entry],
                    *, shared: bool = False, retain: frozenset[str] = frozenset()) -> None:
    if selection.codex != ("codex" in entries):
        raise Refusal("Restore the recorded client selection before transferring it.")
    expected = {"profile", *selection.handlers} if selection.needs_profile else set()
    recorded = _GIT.intersection(entries)
    if shared and expected != _GIT:
        raise Refusal("Confirm the complete shared Git pair with its owner before transfer.")
    if recorded != expected and not (shared and recorded == {"profile"}):
        raise Refusal("Reconcile the partial or mismatched Git selection with the checkout owner.")
    if selection.handlers and checkout.configured:
        raise Refusal("Keep the configured Git hooks in place. Review the hook path with its owner.")
    if selection.handlers and checkout.shared and not shared:
        raise Refusal("Keep the shared Git hooks in place. Review the selection with the common hook owner.")
    if any(selection.handlers.values()) or any(entries[key].owner != "graphvon" for key in recorded):
        project = {key: {"sha256": entries[key].installed["sha256"]}
                   for key in recorded if entries[key].owner == "project"}
        selected = {key: spec for key, spec in selection.handlers.items() if spec}
        if not (retain and not shared and not checkout.shared and not checkout.configured
                and project.keys() == retain and project == selected):
            if not shared and project.keys() == set(EVENTS) and project == selected:
                raise Refusal(f"The record identifies project ownership of {', '.join(sorted(project))}. "
                              "This transfer cannot migrate them. Keep the handlers and current installation "
                              "in place. Ask the hook owners to plan the update with the project maintainer.")
            raise Refusal("Preserve the Git bindings. Reconcile the selection and recorded ownership "
                          "with the hook owners before transfer.")
    for key, pin in selection.project_roles.items():
        entry = entries.get(key)
        if (not entry or entry.owner != "project" or entry.source != entry.target
                or entry.supplied != entry.installed or entry.installed["sha256"] != pin):
            raise Refusal(f"Restore the project-owned {key} binding before transfer.")


def _earlier_git_consumers(checkout: Checkout, *, codex: bool = False) -> str:
    """The original private pair cannot serve linked worktrees or client registrations."""
    settings = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "hooks.json"
    if (checkout.roots != (checkout.root,) or checkout.shared or checkout.configured
            or _git(checkout.root, "config", "--get-regexp", r"^hook\.", optional=True)
            or read(checkout.common / adoption_state.SharedPair.state) is not None
            or (not codex and any(read(path) is not None for path in (checkout.root / CODEX, settings)))):
        raise Refusal("The earlier Git transfer requires one private checkout without client registrations.")
    return content_digest([str(checkout.common), _directory(checkout.common), str(settings),
                           [str(root) for root in checkout.roots]])


def _method_changes(plan: _Projection, offered: File) -> dict:
    """Compare declarations with their own sources. Only the checkout has a project decision."""
    from .method import MethodError, _canonical_declaration, parse_method

    item = plan.items["method"]
    if item.local is None or item.supplied is None:
        raise Refusal("Restore the original and selected method files before comparison.")
    methods = {}
    for origin, file in (("original", item.supplied), ("current", item.local), ("offered", offered)):
        try:
            methods[origin] = parse_method(file.data.decode())
        except (MethodError, UnicodeDecodeError) as error:
            kind = error.kind if isinstance(error, MethodError) else "invalid"
            raise Refusal(f"The {origin} method is {kind}. Check it with its owner.") from None
    procedure = plan.procedure
    if not procedure:
        # The adoption reader refuses the whole set on a stale binding.
        # Isolate the offending role with that same reader, never accepting
        # a partial resolution or disclosing the file or its contents.
        for key, binding in plan.selection.sources.items():
            if key not in methods["current"].sources:
                raise Refusal("A selected source is absent from the current method. Reconcile the mapping.")
            single = replace(plan.selection, sources={key: binding})
            try:
                _procedure(item.local, single, plan.checkout.root, starter=False)
            except Refusal:
                raise Refusal(f"Check sources.{key}.path, its digest and revision with the rule owner.") from None
        raise Refusal("Check the selected scope and each project source, digest and revision.")

    def changes(base, other):
        if base is None:
            return ["added"] if other is not None else []
        if other is None:
            return ["removed"]
        return sorted(field for field in base if base[field] != other[field])

    result = {
        "scope": procedure["scope"],
        "sources": {key: {"revision": source["revision"], "observed": source["observed"]}
                    for key, source in procedure["sources"].items()},
        "decisions": {key: {"selected": row["selected"], "status": row["status"],
                            "holds": [h["code"] for h in row["holds"]]}
                      for key, row in procedure["decisions"].items()},
    }
    for section in ("requirements", "practices"):
        rows = {}
        for key in sorted(set().union(*(getattr(m, section) for m in methods.values()))):
            declarations = {}
            for origin, method in methods.items():
                row = getattr(method, section).get(key)
                if row is not None:
                    source = method.sources[row.source]
                    declarations[origin] = {**_canonical_declaration(row), "revision": source.revision,
                                            "source_owner": source.owner}
            base = declarations.get("original")
            local = declarations.get("current")
            offer = declarations.get("offered")
            if base == local == offer:
                continue
            # Return identifiers and changed field names, never local conditions,
            # owners, check instructions or other free-form decision text.
            identifiers = ("source", "revision", "requirement", "decision")
            rows[key] = {
                "supplier_changes": changes(base, offer), "project_changes": changes(base, local),
                "matches_offer": local == offer,
            }
            for origin in methods:
                row = declarations.get(origin)
                rows[key][origin] = {k: row[k] for k in identifiers if k in row} if row else None
        result[section] = rows
    return result


def _material_observation(plan: _Projection, item: Item, offered: File) -> dict:
    entry = item.record
    outcome = entry.outcome(item.local) if entry else "not recorded"
    consumers, _ = plan._consumers(item, plan.selection)
    roles = plan._method_roles(item.target, plan.selection)
    if roles and "method" not in consumers:
        consumers = sorted([*consumers, "method"])
    if not entry:
        step = "Leave this role outside the transfer. Confirm the intended selection with its owner."
    elif outcome == "unconfirmed ownership":
        step = "Preserve this instance. Reconcile its origin with the checkout owner."
    elif outcome == "local change":
        step = "Preserve the local change and reconcile it with the recorded copy and the offer."
    elif item.key == "license":
        step = "Keep the notice with its copies. Review any change of terms before transfer."
    elif item.key == "method":
        step = "Keep current decisions. Ask the project to assess the changed rules and practices."
    elif entry.owner == "project" or item.tracked or roles:
        step = "Keep the project input. Review any adaptation with its owner and consumers."
    elif item.supplied != offered:
        step = "Review the changed supply. Arrange a separate migration if preview cannot switch it."
    else:
        step = "Keep this copy and check its consumers before a separate preview."
    return {
        "target": item.target, "source": item.source, "tracked": item.tracked,
        "original": identity(item.supplied), "installed": entry.installed if entry else None,
        "current": identity(item.local), "offered": offered.identity(),
        "supplier_changed": item.supplied != offered,
        "recorded_owner": entry.owner if entry else None,
        "owner": entry.owner if entry and outcome == "installed" else "unresolved",
        "observed": outcome, "consumers": consumers, "method_inputs": roles, "next": step,
    }


def _check_monitor(root: Path) -> None:
    # Even with --no-optional-locks, ls-files in the adoption projection
    # can run a monitor. Ask Git for the effective setting before any index
    # read. Keep command paths private and let Git parse disabled values.
    try:
        monitor = _git(root, "config", "--includes", "--type=bool-or-str", "--default=false",
                       "--get", "core.fsmonitor")
    except Refusal:
        raise Refusal("Cannot check core.fsmonitor. Check Git configuration and support for bool-or-str.") from None
    if monitor != b"false\n":
        raise Refusal("Require core.fsmonitor to be unset or disabled. "
                      "Ask the checkout owner for a stable Git environment without a monitor.")


def _comparison_snapshot(root: Path, source: Installation, target: Installation, profile: Path,
                         *, codex_settings: Path | None = None, shared_python: Path | None = None,
                         shared_bundle: Path | None = None) -> tuple:
    _check_monitor(root)
    checkout = Checkout.discover(root)
    journal = Journal(root, checkout.git_dir)
    entries = journal.entries
    if journal.legacy or "method" not in entries or any(e.phase != "installed" for e in entries.values()):
        raise Refusal("Recover the settled version 2 record and its method before comparing releases.")
    selection = Selection.load(profile, None)
    _check_controls(checkout, selection, entries, shared=shared_python is not None)
    if shared_bundle and not shared_python:
        raise Refusal("--shared-bundle requires the common owner's explicit --shared-python.")
    shared = (_SharedTransfer(checkout, journal, (target, source), shared_python, shared_bundle)
              if shared_python else None)
    git = selection.needs_profile
    before = source.observe(git, materials=True)
    after = target.observe(git, materials=True)
    if source.runtime.package == target.runtime.package or before["manifest"] == after["manifest"]:
        raise Refusal("Select two distinct installations and releases.")
    _check_readers(source, target, before, after, selection)
    earlier = _MATERIAL_MANIFEST in (before["manifest"], after["manifest"])
    consumers = shared.inventory if shared else None
    if earlier:
        client = target if before["manifest"] == _MATERIAL_MANIFEST else source
        if client.runtime != Runtime.selected() or before["material_contract"] != after["material_contract"]:
            raise Refusal("Use the verified transition client and matching material readers.")
        consumers = (shared.inventory if shared else _earlier_git_consumers(checkout, codex=selection.codex) if git else
                     _material_consumers(checkout, checkout.common))

    # Render the checkout only against the original kit. Rendering the same
    # local starter against a new offer would lose its original source evidence.
    client_source = None
    if earlier and selection.codex:
        client_source = next((side for side in (source, target)
                              if Bundle(side.folder).sha == entries["codex"].release), None)
        if client_source is None:
            raise Refusal("Keep the recorded client installation available for comparison.")
    plan = _Projection(root, source, profile, codex_settings=codex_settings, shared=shared,
                       client_installation=client_source)
    offer = Bundle(target.folder)
    if (plan.checkout != checkout or plan.selection != selection or plan.initial_binding != journal.binding
            or plan.bundle.sha != before["manifest"] or offer.sha != after["manifest"]):
        raise Refusal("Checkout, selection or release changed during comparison. Repeat when stable.")
    if plan.unmapped or not plan.same_release:
        raise Refusal("Use the recorded source release and map every recorded consumer.")

    notice = plan.items.get("license")
    # A proposed copy for a missing project file can add a new notice prerequisite.
    if "license" not in entries and any("license" in entry.dependencies for entry in entries.values()):
        raise Refusal("Required notice binding missing. Recover the original record with its owner.")
    if notice and notice.record and notice.local is None:
        raise Refusal("Recorded notice missing or inaccessible. Preserve the selection and restore its notice.")
    changes = _method_changes(plan, offer.source(BASE))
    inputs = _inputs(checkout, profile, selection)
    items = {}
    for key, item in plan.items.items():
        entry = item.record
        if item.reason or item.supplied is None or (entry and item.local is None):
            raise Refusal(f"Check the {key} mapping, file and prerequisites with its owner.")
        if entry and (entry.supplied != item.supplied.identity() or entry.choice != item.choice
                      or entry.dependencies != item.dependencies
                      or set(item.requires) - (entries.keys() | (set(EVENTS) if shared else set()))
                      or (entry.owner == "graphvon" and (
                          (entry.prior is not None and key != "codex") or not item.matches_choice()))):
            raise Refusal(f"Reconcile the recorded {key} source, selection and dependencies with its owner.")
        if key in _GIT:
            if entry.outcome(item.local) != "installed":
                raise Refusal("Reconcile the current Git pair and profile with their owner.")
            continue
        supplied = Bundle(client.folder) if key == "codex" and earlier else offer
        items[key] = {**_material_observation(plan, item, item.read_source(supplied)),
                      "from_release": entry.release if entry else None, "to_release": supplied.sha}

    report = {
        "status": "compared",
        "from": {k: before[k] for k in ("version", "revision", "manifest")},
        "to": {k: after[k] for k in ("version", "revision", "manifest")},
        "method": changes, "items": items,
        "notice": "recorded" if "license" in entries else "no recorded notice dependency",
        "next": "Keep existing bindings. Review differences with their owners. Only preview can propose a switch.",
    }
    if shared:
        report["shared_pair"] = shared.describe()
    # Keep the private observations and all operation IDs out of the report.
    instances = [_node(bundle.folder / name) for bundle in (plan.bundle, offer)
                 for name in ("manifest.json", *bundle.files)]
    plan.journal.check_current()
    return report, checkout, inputs, plan.snapshot, before, after, consumers, instances


def compare(root: Path, source: Installation, target: Installation, profile: Path,
            *, codex_settings: Path | None = None, shared_python: Path | None = None,
            shared_bundle: Path | None = None) -> dict:
    """Return only repeatable observations, without constructing a transition or acquiring a writer."""
    options = {"codex_settings": codex_settings, "shared_python": shared_python, "shared_bundle": shared_bundle}
    first = _comparison_snapshot(root, source, target, profile, **options)
    if first != _comparison_snapshot(root, source, target, profile, **options):
        raise Refusal("Inputs changed during comparison. Preserve the selection and repeat when stable.")
    return first[0]


# Execute only this fixed driver in each checked environment. The original
# wheel supplies its own readers but has no graphvon.transition to import.
_PROVIDER_CHECK = """
import json, sys
from pathlib import Path
from graphvon.method import parse_method
from graphvon.contracts import Refusal

data = json.load(sys.stdin)
parse_method(data["method"])
profile = data["profile"]
if profile is not None:
    from graphvon.adopt import _git_provider
    provider = _git_provider()
    root = Path.cwd()
    provider.validate_profile(profile, root)
    provider._check_method(data["method"].encode(), profile["method_sha256"])
    for name in profile["templates"]:
        provider._check_template(data["templates"][name].encode())
    if data["live"]:
        if data["inherited"]:
            # The caller has proved the original private claim and every
            # registered route. Check its effective files while converting
            # that known layout, which ordinary adoption correctly refuses.
            installed = provider.read_profile(root)
            if (installed != data["installed_profile"] or "shared_git" in installed
                    or provider._setup(root, installed, None)):
                raise Refusal("The original private Git inputs changed.")
        elif data["client_change"] is not None:
            # The ordinary setup reader must reject a pending journal. Only
            # the writer checks these live inputs before publishing its result.
            from graphvon.adopt import Checkout
            from graphvon.adoption_state import EVENTS, Journal, SharedPair, read, stamp

            change = data["client_change"]
            tree = Checkout.discover(root)
            if (str(tree.git_dir) != change["git_dir"] or len(tree.roots) < 2
                    or root not in tree.roots or list(map(str, tree.roots)) != change["roots"]):
                raise Refusal("The client checkout or its registered worktrees changed.")
            local = Journal(root, tree.git_dir, recover_release=True)
            pair = SharedPair(tree.common)
            claim = local.entries.get("profile")
            if (not local.release_change or local.release_change != change["intent"]
                    or local.binding != change["binding"] or "codex" not in local.entries
                    or not claim or claim.owner != "graphvon" or claim.phase != "installed"
                    or claim.target != str(tree.profile.relative_to(tree.git_dir))
                    or "shared_git" in claim.dependencies or local.has_local_launcher()
                    or local.entries.keys() & set(EVENTS) or pair.selected(local)):
                raise Refusal("The pending client transfer or its Git bindings changed.")
            installed = provider.read_profile(root)
            if (installed != change["profile"] or installed["handlers"]
                    or "shared_git" in installed or "shared_executor" in installed
                    or provider._setup(root, installed, None)
                    or stamp(read(tree.profile)) != change["profile_stamp"]):
                raise Refusal("The installed client profile or its required inputs changed.")
            pair.check_current()
            local.check_current()
        elif provider.check_setup(root):
            raise Refusal("Effective Git inputs are incomplete.")
print("validated")
"""


def _direct_recovery_scope(checkout: Checkout, source: Installation, target: Installation, profile: Path) -> str:
    """Never use direct recovery to complete a pin, shared membership or Git launcher."""
    from .obtain import _Choice, _scope

    if (checkout.configured or len(checkout.roots) < 2 or checkout.root not in checkout.roots
            or read(checkout.common / SharedPair.state) is not None
            or _git(checkout.root, "config", "--get-regexp", r"^hook\.", optional=True)
            or any(path != checkout.common / "hooks" / event
                   or read(path) is not None and os.access(path, os.X_OK)
                   for event, path in checkout.slots.items())):
        raise Refusal("Restore the original linked client checkout without active Git handlers.")
    home = Path.home() / ".local/share/graphvon/releases" / _scope(checkout)
    choice = _Choice(home, "initial", None, {}, None)
    for path in (home, choice.folder, choice.receipt_path, home.with_suffix(".upgrade"),
                 source.folder.parent / "pin.json", target.folder.parent / "pin.json", profile.parent / "pin.json"):
        if missing_parents(path):
            continue
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        raise Refusal("Resolve the retained release selection with its original owner before direct recovery.")
    return content_digest([str(home), str(checkout.common), [str(root) for root in checkout.roots]])


class Transition:
    """Keep the original journal entries until every approved effect is observed."""

    def __init__(self, root: Path, source: Installation, target: Installation, profile: Path,
                 *, codex_settings: Path | None = None, shared_python: Path | None = None,
                 shared_bundle: Path | None = None, entry: Path | None = None,
                 requirements: Path | None = None, material_switch: object | None = None,
                 recovery: Installation | None = None, _observed: list[Path] | None = None):
        self.recovery = recovery
        self.entry = entry
        self.requirements = requirements
        self.material_switch = material_switch
        self.checkout = checkout = Checkout.discover(root)
        if _observed is not None:
            _observed.append(checkout.root)
        self.profile = profile
        self.codex_settings = codex_settings
        self.shared_python = shared_python
        initial = Journal(root, checkout.git_dir, recover_release=True)
        if initial.legacy:
            raise Refusal("Version 1 is comparison only. Retain the original and use assisted transfer.")
        initial.check_current()
        self.selection = s = Selection.load(profile, None)
        entries = initial.entries
        self.entries = entries
        if recovery is not None and (not initial.release_change or initial.has_local_launcher()
                or entries.keys() & set(EVENTS) or not s.codex or s.handlers or not codex_settings
                or shared_python or shared_bundle or entry or requirements or material_switch):
            raise Refusal("Require the pending direct client journal with its original profile and settings.")
        if "method" not in entries or any(entry.phase != "installed" for entry in entries.values()):
            raise Refusal("Require a settled version 2 selection with its method.")
        # A reference to an external decision can never convert a supplied
        # slot into project property. _observe validates each decision before
        # any offer and on every recheck, including at publication.
        retained_hooks = frozenset(k for k, spec in s.handlers.items() if spec is not None)
        if requirements is not None and (not retained_hooks or shared_python or checkout.shared
                or checkout.configured or checkout.roots != (checkout.root,)
                or read(checkout.common / SharedPair.state) is not None):
            raise Refusal("Reviewed project handlers require their own default local Git slots.")
        _check_controls(checkout, s, entries, shared=shared_python is not None,
                        retain=retained_hooks if requirements is not None else frozenset())
        if shared_bundle and not shared_python:
            raise Refusal("--shared-bundle requires the common owner's explicit --shared-python.")
        self.shared_transfer = (_SharedTransfer(checkout, initial, (target, source), shared_python, shared_bundle)
                                if shared_python else None)
        if self.shared_transfer and not s.handlers:
            raise Refusal("A shared handoff requires the recorded Git selection.")
        self.project_only = "license" not in entries and not s.needs_profile
        self.local_without_notice = "license" not in entries and s.needs_profile
        self._material_writing = initial.release_change is not None
        if material_switch is not None and (
                not self.project_only or entries.keys() != {"method"} or s.templates or s.skills
                or entry is not None or requirements is not None or self.shared_transfer
                or NOTICE in s.method_inputs().values() or any(rule["path"] == NOTICE for rule in s.documents)):
            raise Refusal("Use the held entry only for the independent project method without a notice.")
        if self.local_without_notice and (
                initial.directories or self.shared_transfer or self.requirements is None
                or not project_profile_without_notice(s, entries)):
            raise Refusal("Missing or unconfirmed notice binding. Preserve the installation and ask "
                          "its owner to reconcile the original selection, dependencies and notice.")
        if self.project_only:
            # Reusing a project method records its prior contents, but
            # creates no project directories or publication evidence.
            roles = {"method", *s.project_roles}
            if (entries.keys() != roles or len(s.templates) + len(s.skills) != len(s.project_roles)
                    or initial.directories or any(
                        entry.owner != "project" or "license" in entry.dependencies
                        or entry.prior_stamp or entry.prepared or entry.published
                        for entry in entries.values())):
                raise Refusal("Only independent project materials can switch without a notice. "
                              "Recover any required notice and its original binding with the owner.")
        self.source, self.target = source, target
        self.client = None
        self.common = checkout.common if self.project_only or self.shared_transfer else checkout.git_dir
        original, destination = Bundle(source.folder).sha, Bundle(target.folder).sha
        if _MATERIAL_MANIFEST in (original, destination):
            if material_switch is not None:
                raise Refusal("Keep the original 0.3.0 method and its independent verification route.")
            self.client = target if original == _MATERIAL_MANIFEST else source
            if self.client.runtime != Runtime.selected():
                raise Refusal("Use the verified transition client in both directions.")
            self.common = Path(os.fsdecode(_git(root, "rev-parse", "--path-format=absolute",
                                                "--git-common-dir").removesuffix(b"\n")))
        self.basis = self._observe()
        if (source.runtime.package == target.runtime.package
                or self.basis["from"]["manifest"] == self.basis["to"]["manifest"]):
            raise Refusal("Select two distinct installations and releases.")
        self.retained_client = self.client if s.codex else None
        client_manifest = Bundle(self.retained_client.folder).sha if self.retained_client else None
        self.repeat = all(entry.release == (client_manifest if key == "codex" and client_manifest
                                           else self.basis["to"]["manifest"])
                          for key, entry in entries.items())
        original_client = None
        if self.retained_client:
            original_client = next((side for side in (source, target)
                                    if Bundle(side.folder).sha == entries["codex"].release), None)
            if original_client is None:
                raise Refusal("Keep the recorded client release available throughout transfer and return.")
        self.old = old = _Projection(root, target if self.repeat else source, profile,
                                    codex_settings=codex_settings, shared=self.shared_transfer,
                                    client_installation=original_client)
        initial.check_current()
        self.journal = journal = old.journal
        self.entries = journal.entries
        if self.shared_transfer:
            self.shared_transfer.local = journal
        journal.check_current()
        if old.initial_binding != initial.binding or old.checkout != checkout:
            raise Refusal("Checkout or recovery record changed during selection.")
        if self.shared_transfer and old.git_problem:
            raise Refusal(old.git_problem)
        if old.unmapped or not old.same_release:
            raise Refusal("Use the recorded source release and map every recorded consumer.")
        self.proofs = self._recovery()
        retain = self._validate_source()
        migrated = None
        path = _migration_path(source.runtime.version, target.runtime.version)
        if path:
            if self.repeat:
                path[-1].validate(self.entries, s)
            else:
                migrated = _migrate(path, self.entries, s)
        self.new = new = _Projection(root, target, profile, retain=retain, codex_settings=codex_settings,
                                    shared=self.shared_transfer, client_installation=self.retained_client,
                                    migrated=migrated)
        if migrated is not None:
            self._check_migrated(migrated)
        if path and s.codex and (not old.client or not new.client
                                 or old.client["events"].keys() != new.client["events"].keys()):
            raise Refusal("Keep the recorded client events. Review changed registrations with their owner.")
        if self.shared_transfer and new.git_problem:
            raise Refusal(new.git_problem)
        if (self.project_only or self.local_without_notice) and new.procedure != old.procedure:
            raise Refusal("The offered method changes project source evidence or decisions. "
                          "Reconcile the original method before switching.")
        if (new.records != old.records
                or new.unmapped or new.selection != s or old.selection != s):
            raise Refusal("Reconcile the method, decisions and selection before switching.")
        for projection in (old, new):
            projection.journal.check_current()
            if self.project_only:
                if (projection.items.keys() != entries.keys() or projection._method_roles(NOTICE, s)
                        or any(not item.project or not item.matches_choice()
                               or set(item.requires) - entries.keys() for item in projection.items.values())):
                    raise Refusal("Confirm the same project materials without notice dependencies in both releases.")
            if self.local_without_notice:
                self._check_notice_exclusion(projection)
            if (projection.checkout != checkout or projection.initial_binding != initial.binding
                    or projection.journal.binding != journal.binding
                    or projection.bundle.sha != self.basis["to" if projection is new or self.repeat
                                                           else "from"]["manifest"]):
                raise Refusal("Checkout, recovery record or release changed during preview.")
        # Publish the new profile last. Until then a mixed pair cannot
        # satisfy the original profile's two handler digests.
        self.order = sorted((k for k in new.items if k in entries), key=lambda k: k == "profile")
        self.effects = [self._effect(key) for key in self.order]
        if recovery is not None:
            # A failed final check has published all its files. No new or
            # partial publication may acquire authority through this route.
            confirmed = {row["item"] for row in self.effects if row["action"] == "confirm"}
            if ("codex" not in confirmed or confirmed != journal.release_change["files"].keys()
                    or any(row["action"] not in ("confirm", "reuse") for row in self.effects)
                    or any(self.proofs[key][1] != stamp(self.new.items[key].local) for key in confirmed)):
                raise Refusal("Restore the complete original publications and their exact file evidence.")
        if self.local_without_notice:
            if any(row["action"] != ("reuse" if row["item"] == "profile" else "retain project")
                   or row["owner"] != row["next_owner"] for row in self.effects):
                raise Refusal("Keep the original profile and project files. Review the notice and ownership again.")
            # Validate the actual writer's destination entries against each
            # other. Provider choice digests can legitimately change.
            projected = {key: self._result(key) for key in self.order}
            if not project_profile_without_notice(s, projected):
                raise Refusal("Reconcile the destination profile and its notice dependencies.")
        elif self.requirements is not None:
            notice = next((row for row in self.effects if row["item"] == "license"), None)
            if (not notice or notice["action"] not in ("reuse", "retain project")
                    or notice["owner"] != notice["next_owner"]):
                raise Refusal("Preserve the previously recorded notice and its original owner.")
        self.operation = "resume" if journal.release_change is not None else "apply"
        retained = ["both installations and bundles", "other checkouts"]
        if "license" in entries:
            retained.insert(1, "Graphvon notice")
        self.snapshot = {
            **self.basis, "operation": self.operation, "recovery": journal.binding,
            "previous_plan": journal.release_change["plan"] if journal.release_change else None,
            "effects": self.effects, "method": new.procedure, "records": new.records,
            "retained": retained,
            "coordination": "Pause other writers and Git events through verification.",
        }
        if recovery is not None:
            reader = Bundle(recovery.folder)
            self.snapshot["recovery_client"] = {
                "version": reader.version, "revision": reader.revision, "manifest": reader.sha,
                "wheel": reader.files[reader.wheel]["sha256"], "python": recovery.runtime.python,
            }
        if self.shared_transfer:
            self.snapshot["shared_pair"] = self.shared_transfer.describe()
        self.snapshot["held"] = {
            row["item"]: "Preserve the project copy instead of replacing it."
            for row in self.effects if row["action"] == "retain project"
            and row["local"] != row["supplied"]
        }
        self._check_pair_staging()
        self.plan_id = content_digest(["release change", self.snapshot])
        self._guard()
        self._verify_providers(live=journal.release_change is None)
        self._guard()

    def _check_migrated(self, migrated: dict[str, Entry]) -> None:
        """Require every converted field to survive the actual destination writer."""
        for key, converted in migrated.items():
            original = self.entries[key]
            if converted == original:
                continue
            # Both Item.intent and _result publish the projected choice and
            # dependencies. Other fields come from observed files, ownership
            # proofs or the destination supply, never from a conversion.
            item = self.new.items.get(key)
            if (item is None or (self.shared_transfer and key in EVENTS)
                    or replace(original, choice=converted.choice, dependencies=converted.dependencies) != converted
                    or (converted.choice != original.choice and converted.choice != item.choice)
                    or (converted.dependencies != original.dependencies
                        and converted.dependencies != item.dependencies)):
                raise Refusal(f"Cannot publish the migrated {key} binding with this destination reader.")

    def _check_pair_staging(self) -> None:
        shared = self.shared_transfer
        if self.repeat or not shared or shared.inherited:
            return
        # After a successful replacement the local commit may still be pending.
        # _guard independently validates that exact result before any write.
        if all(shared.pair.members.get(k) == v for k, v in shared.previous.items()):
            shared.pair.check_staging(self.journal)

    def _check_notice_exclusion(self, plan: _Projection) -> None:
        """Both ordinary projections must omit the local notice for the same protected inputs."""
        entries = self.entries
        if (plan.items.keys() != entries.keys() or plan._method_roles(NOTICE, self.selection)
                or plan.shared or plan.git_problem or plan.unmapped or not plan.compatible):
            raise Refusal("The selected roles or notice requirements differ. Reconcile both plans first.")
        for key, item in plan.items.items():
            entry = entries[key]
            if (item.reason or item.local is None or not item.supplied or not item.proposed
                    or item.project != (entry.owner == "project")
                    or (item.target, item.source) != (entry.target, entry.source)
                    or item.path != self.checkout.destination(key, entry.target)
                    or set(item.requires) != (set() if key == "method" else entry.dependencies.keys())
                    or item.dependencies.keys() != entry.dependencies.keys()
                    or entry.outcome(item.local) != "installed" or item.local != item.proposed
                    or not same_file(item.local, read(item.path))):
                raise Refusal(f"Preserve {key} and confirm the same local selection without a notice dependency.")

    def _project_hook_inputs(self, source: dict, target: dict, path: tuple[_Contract, ...]) -> tuple[str, str]:
        """Bind the unchanged local handler to the reviewed destination, never to a grant."""
        checkout = self.checkout
        requirements = self.requirements
        if (requirements is None or not path or any(side["manifest"] in {*_DIRECT_04, _MATERIAL_MANIFEST}
                                                  for side in (source, target))
                or read(checkout.common / SharedPair.state) is not None
                or _git(checkout.root, "config", "--get-regexp", r"^hook\.", optional=True)):
            raise Refusal("Use a compatible ordered client and the reviewed private Git selection.")

        # The helper must belong to the verified migration client. Do not
        # import a project-provided implementation or run the selected hooks.
        runtime = Runtime.selected()
        client = self.source if self.source.runtime == runtime else self.target
        if (client.runtime != runtime or runtime.version not in _ordered_clients()
                or "inspection.py" not in Bundle(client.folder).providers(runtime)):
            raise Refusal("Verify the migration client's inspection provider before transfer.")
        from . import inspection
        if (Path(inspection.__file__).resolve() != runtime.package / "inspection.py"
                or not callable(getattr(inspection, "project_hook_binding", None))):
            raise Refusal("Keep the installed project hooks until the selected client supports review.")

        saved = read(requirements)
        if saved is None or saved.stamp is None:
            raise Refusal("Restore the independently reviewed project requirements.")
        reviewed = inspection.upgrade_requirements(requirements)
        if self.local_without_notice:
            declared = {*reviewed["roles"], *reviewed.get("owners", {}), *reviewed["alternatives"],
                        *(case["item"] for case in reviewed["cases"])}
            if "license" in declared or "method" not in reviewed["roles"]:
                raise Refusal("Confirm the independent method and notice requirements with the project owner.")
        missing = {}
        bound = {}
        for event, spec in self.selection.handlers.items():
            if spec is None:
                continue
            entry = self.entries[event]
            slot = checkout.slots[event]
            local = read(slot)
            if (entry.owner != "project" or entry.phase != "installed"
                    or entry.target != "hooks/" + event or entry.source != "integrations/git/" + event
                    or slot != checkout.git_dir / entry.target or local is None
                    or entry.outcome(local) != "installed" or entry.installed["sha256"] != spec["sha256"]
                    or not os.access(slot, os.X_OK)):
                raise Refusal("Keep the original project handler. Reconcile its recorded owner and slot.")
            binding = inspection.project_hook_binding(checkout, self.selection, event, target["manifest"])
            decision = reviewed["alternatives"].get(event)
            if (event not in reviewed["roles"] or not decision or decision["binding"] != binding):
                missing[event] = binding
            if not same_file(local, read(slot)):
                raise Refusal("A project Git handler changed during review. Preview again.")
            bound[event] = binding
        if not same_file(saved, read(requirements)):
            raise Refusal("The project decision changed during review. Preview again.")
        if missing:
            raise Refusal("Review each project handler and its target binding with the owner before "
                          "including an existing decision in --requirements: " + canonical_json(missing))
        if not bound:
            raise Refusal("No selected project Git handler can use this review.")
        return content_digest([str(requirements), saved.identity(), bound]), saved.stamp

    def _observe(self) -> dict:
        checkout = self.checkout
        git = self.selection.needs_profile
        inputs, instances = _inputs(checkout, self.profile, self.selection)
        if self.selection.codex:
            if self.codex_settings is None:
                raise Refusal("Supply the active client inventory with --codex-settings.")
            inventory = read(self.codex_settings)
            _, paths = _settings_paths(inventory, checkout.root)
            for role, path in [("inventory", self.codex_settings),
                               *(("settings:" + scope, path) for scope, path in paths.items())]:
                if role == "settings:project" and self.entries["codex"].owner == "graphvon":
                    continue  # The journal and file guard bind the managed registration.
                file = read(path)
                inputs["codex:" + role] = content_digest([str(path), identity(file)])
                instances["codex:" + role] = stamp(file)
        materials = self.client is not None or self.project_only
        # Validate both kits, including their notices, even when no local
        # notice was selected. A real Git profile is not a materials-only route.
        full_inputs = materials or self.requirements is not None
        source = self.source.observe(git, materials=full_inputs)
        target = self.target.observe(git, materials=full_inputs)
        consumers = None
        if self.client:
            earlier = source if self.client is self.target else target
            if (earlier["manifest"] != _MATERIAL_MANIFEST
                    or source["material_contract"] != target["material_contract"]):
                raise Refusal("The earlier release or material reader contract differs.")
        if self.recovery is not None:
            # The original intent never depended on a third kit. Bind it and
            # the live registration list only to the fresh approval and guards.
            instances["direct_recovery"] = _direct_recovery_scope(checkout, self.source, self.target, self.profile)
        client = _check_readers(self.source, self.target, source, target, self.selection, entry=self.entry,
                                material_switch=self.material_switch, recovery=self.recovery)
        path = _migration_path(source["version"], target["version"])
        held = False
        if self.material_switch is not None:
            # This internal handoff is deliberately absent from transition's
            # command line. The caller holds the original and both endpoint
            # directories across this attempt. Verify them again on every guard.
            from graphvon.obtain import _MaterialSwitch

            if type(self.material_switch) is not _MaterialSwitch or not self.project_only or client is None:
                raise Refusal("Restore the installed obtain client and its original material transfer.")
            proof = _MaterialSwitch.check(self.material_switch, checkout, self.source, self.target,
                                          self.profile, writing=self._material_writing)
            if not is_digest(proof):
                raise Refusal("Reconcile the active method installation and the selected target.")
            inputs["material_switch"] = proof
            inputs["retained_method"] = _preserved_input(checkout.root / self.selection.method)
            adoption_state.inspect_destination(checkout.root / NOTICE, "Project notice location")
            inputs["unclaimed_notice"] = _preserved_input(checkout.root / NOTICE)
            held = True
        if self.requirements is not None:
            inputs["project_hooks"], instances["project_hooks"] = self._project_hook_inputs(source, target, path)
            # Keep the notice path, including a foreign file or absence,
            # across preview, the writer's guards and a later resume.
            role = "unclaimed_notice" if self.local_without_notice else "recorded_notice"
            adoption_state.inspect_destination(checkout.root / NOTICE, "Project notice location")
            inputs[role] = _preserved_input(checkout.root / NOTICE)
        if self.local_without_notice:
            inputs["retained_profile_inputs"] = content_digest({
                key: _preserved_input(checkout.destination(key, entry.target))
                for key, entry in self.entries.items()
            })
        if client is not None:
            instances["transition_client"] = client
        if self.project_only or self.local_without_notice:
            _check_monitor(checkout.root)
        if self.shared_transfer:
            self.shared_transfer.check()
            consumers = self.shared_transfer.inventory
        elif materials:
            consumers = (_earlier_git_consumers(checkout, codex=self.selection.codex) if git else
                         _material_consumers(checkout, self.common,
                                             unpinned=self.project_only and not held))
        observations = content_digest([instances, source.pop("instances"), target.pop("instances")])
        hooks = checkout.git_dir / "hooks"
        private = not checkout.shared and not checkout.configured
        return {
            "checkout": content_digest([[str(p), _directory(p)] for p in (checkout.root, checkout.git_dir)]),
            "private_hooks": content_digest(_directory(hooks)) if private and hooks.exists() else None,
            "from": source, "to": target, "inputs": inputs,
            **({"migration_path": [contract.version for contract in path]} if path else {}),
            "material_consumers": consumers,
            "instances": observations,
            "git_pair": self.selection.handlers.keys() == set(EVENTS),
            "shared_hooks": checkout.shared, "configured_hooks": checkout.configured,
        }

    def _recovery_basis(self) -> dict:
        # Fresh approval covers the live instances. Restoring the same
        # read-only inputs can resume the original intent. Ownership of
        # destinations still requires the journal's publication evidence.
        return {key: value for key, value in self.basis.items() if key != "instances"}

    def _recovery(self) -> dict:
        pending = self.journal.release_change
        if pending is None:
            return {}
        fields = {"basis", "plan", "order", "files"} | ({"shared"} if self.shared_transfer else set())
        if (self.repeat or set(pending) != fields
                or pending["basis"] != self._recovery_basis() or not is_digest(pending["plan"])
                or not isinstance(pending["order"], list) or not isinstance(pending["files"], dict)
                or pending["order"] != sorted((k for k in self.old.items if k in self.journal.entries),
                                             key=lambda k: k == "profile")):
            raise Refusal("Resume requires the original release pair, environments and selection.")
        for key, proof in pending["files"].items():
            if (key not in pending["order"] or self.journal.entries[key].owner != "graphvon"
                    or not (_material(key) or key in {*_GIT, "method", "codex"})
                    or not isinstance(proof, list) or len(proof) != 2 or not is_digest(proof[0])
                    or (proof[1] is not None and not is_digest(proof[1]))):
                raise Refusal("Unrecognized publication evidence. Preserve the pending change.")
        return pending["files"].copy()

    def _validate_source(self) -> set[str]:
        retain = set()
        for key, entry in self.journal.entries.items():
            item = self.old.items[key]
            if (item.reason or item.local is None or not item.proposed or not item.supplied
                    or item.choice != entry.choice or item.dependencies != entry.dependencies
                    or item.supplied.identity() != entry.supplied
                    or (entry.owner == "graphvon" and entry.prior is not None and key != "codex")
                    or (not (item.project and (_material(key) or key == "method"))
                        and item.proposed.identity() != entry.installed)):
                raise Refusal(f"{key} cannot reconstruct the original binding. Check its owner and inputs.")
            if key in self.proofs and _confirmed(self.proofs[key], item.local):
                continue
            changed = entry.outcome(item.local) != "installed"
            if self.repeat and changed:
                raise Refusal(f"{key} changed after activation. Resolve the local binding.")
            if _material(key) or key == "method":
                if entry.outcome(item.local) == "unconfirmed ownership":
                    # An interrupted operation may retain an explicitly mapped
                    # copy of the verified original supply as project content.
                    # The unchanged recovery basis and choice bind that reuse;
                    # fresh approval binds this instance without claiming it.
                    # Never use this to confirm an attempted publication.
                    if not (self.journal.release_change is not None and _material(key)
                            and key not in self.proofs and item.target in self.selection.reuse
                            and item.local.identity() == entry.installed == entry.supplied):
                        raise Refusal(f"{key} lacks confirmed ownership for the transfer.")
                if (key == "method" or key in self.selection.project_roles) and item.project and not changed:
                    continue
                if (changed or item.project or item.tracked
                        or self.old._method_roles(item.target, self.selection)):
                    retain.add(key)
            elif changed:
                raise Refusal(f"{key} changed or has uncertain ownership. Retain it and reconcile.")
        return retain

    def _effect(self, key: str) -> dict:
        entry = self.entries[key]
        old, item = self.old.items[key], self.new.items[key]
        if (item.reason or not item.proposed or not item.supplied
                or not same_file(old.local, item.local) or item.tracked != old.tracked
                or item.path != old.path or set(item.requires) - (
                    self.entries.keys() | (set(EVENTS) if self.shared_transfer else set()))
                or item.proposed.mode != item.local.mode):
            raise Refusal(f"{key} is held. Resolve its selection, permissions or prerequisites.")
        if self.repeat and not old.matches_choice():
            raise Refusal(f"{key} differs from the recorded destination.")
        proof = self.proofs.get(key)
        if key in EVENTS and (item.project or entry.owner == "project"):
            if (self.requirements is None or not item.project or entry.owner != "project"
                    or proof is not None or item.local != item.proposed
                    or self.selection.handlers.get(key) != {"sha256": entry.installed["sha256"]}):
                raise Refusal("Keep the project handler at its reviewed path without changing ownership.")
        if item.project:
            action = "retain project"
            self.proofs.pop(key, None)
        elif proof and _confirmed(proof, item.local):
            if item.local != item.proposed:
                raise Refusal(f"{key} no longer matches the pending publication.")
            action = "confirm"
        elif entry.owner != "graphvon" or entry.outcome(item.local) != "installed":
            raise Refusal(f"{key} lacks confirmed ownership. Preserve the current file.")
        elif item.local == item.proposed:
            action = "reuse"
        elif key in {*_GIT, "codex"} or ((_material(key) or key == "method") and not item.tracked):
            action = "replace"
        else:
            raise Refusal(f"{key} needs an independent change. Keep its original binding.")
        if key == "license" and old.supplied != item.supplied:
            raise Refusal("Release notices differ. Retain both and review their terms.")
        if self.repeat and (action == "replace" or item.project != (entry.owner == "project")):
            raise Refusal("The destination selection differs. Reconcile it with its owner.")
        return {
            "item": key, "target": item.target, "action": action,
            "from_release": entry.release, "to_release": self.new.component_bundle(key).sha,
            "owner": entry.owner, "next_owner": "project" if item.project else "graphvon",
            "installed": entry.installed, "local": item.local.identity(), "instance": stamp(item.local),
            "proposed": item.proposed.identity(), "supplied": item.supplied.identity(),
            "tracked": item.tracked, "tracking": old.tracking, "choice": item.choice,
            "consumers": self.old._consumers(old, self.selection)[0],
            "method_inputs": self.old._method_roles(item.target, self.selection),
            "requires": list(item.requires), "observed": entry.outcome(item.local),
        }

    def preview(self) -> dict:
        result = {**self.snapshot, "plan_id": self.plan_id,
                  "status": "unchanged" if self.repeat else "ready"}
        if self.repeat:
            result["verification"] = self._verification()
        return result

    def _verification(self) -> dict:
        client = self.new.component_bundle("codex") if self.selection.codex else None
        return {"local_record": self.journal.binding,
                "profile": identity(read(self.checkout.profile)) if self.selection.needs_profile else None,
                "shared_record": self.shared_transfer.pair.binding if self.shared_transfer else None,
                "client": self.new.client,
                "client_release": ({"version": client.version, "revision": client.revision,
                                    "manifest": client.sha} if client else None)}

    def _verify_providers(self, *, live: bool, client_change: dict | None = None) -> None:
        # During a partial activation the two slots can legitimately
        # disagree with the old profile. Check the projected inputs then
        # require the effective pair again before settling the journal.
        # Validate both Git providers even on a repeat. Material-only transfers
        # retain the existing identical-reader route through the newer client.
        if self.client and not self.selection.needs_profile:
            readers = ((self.new, self.client.runtime),)
        else:
            readers = ((self.old, self.source.runtime), (self.new, self.target.runtime))
            if self.shared_transfer and not self.shared_transfer.inherited:
                executor = self.shared_transfer.executor
                readers += ((self.old, executor), (self.new, executor))
        inherited = bool(self.shared_transfer and self.shared_transfer.inherited
                         and not self.shared_transfer.pair.entries and self.journal.release_change is None)
        for plan, runtime in readers:
            inputs = {
                "method": plan.items["method"].proposed.data.decode(),
                "profile": _json(plan.items["profile"].proposed) if self.selection.needs_profile else None,
                "templates": {key: plan.items["template:" + key].proposed.data.decode()
                              for key in self.selection.templates if self.selection.needs_profile},
                "live": live,
                "client_change": client_change,
                "inherited": inherited,
                "installed_profile": _json(self.old.items["profile"].local) if inherited else None,
            }
            # Only the verified interpreter, standard library and checked
            # package directory participate. Skip site startup scripts and
            # cached imports. Never dispatch a hook or evaluate project data.
            _executor(runtime)
            result = subprocess.run(
                [runtime.python, "-I", "-B", "-S", "-X", "pycache_prefix=/dev/null", "-c",
                 "import sys\nsys.path.append(sys.argv[1])\n"
                 + _PROVIDER_CHECK,
                 str(runtime.package.parent)],
                cwd=self.checkout.root, input=canonical_json(inputs).encode(),
                capture_output=True, timeout=30, check=False,
            )
            if result.returncode or result.stdout != b"validated\n":
                raise Refusal("Check the selected method, templates, Git pair and both providers.")

    def _guard(self) -> None:
        """Repeat checks inside the writer window, including just before rename."""
        self.journal.check_current()
        checkout = Checkout.discover(self.checkout.root)
        if checkout != self.checkout or self._observe() != self.basis:
            raise Refusal("Release, checkout, interpreter or selection changed. Preview again.")
        if self.shared_transfer:
            shared = self.shared_transfer
            members = {k: v for k, v in shared.pair.members.items()
                       if k in shared.pair.keys_for(self.journal)}
            if members != shared.previous:
                # Only a confirmed result of this reserved publication may
                # replace the original membership, including after a crash.
                profile = self._result("profile")
                expected = dict.fromkeys(shared.pair.keys_for(self.journal), content_digest([
                    checkout_identity(checkout.root, checkout.git_dir), asdict(profile),
                ]))
                if members != expected:
                    raise Refusal("The shared selection changed outside this handoff.")
        paths = [self.new.items[k].target for k in self.order if k not in _GIT]
        tracked = checkout.tracked(paths)
        for plan in (self.old, self.new):
            bundle = Bundle(plan.bundle.folder)
            if bundle.sha != plan.bundle.sha or bundle.providers(plan.runtime) != plan.providers:
                raise Refusal("Release or installed provider changed. Verify both installations.")
            client_bundle = None
            if plan.client_installation:
                client_bundle = Bundle(plan.client_installation.folder)
                if (client_bundle.sha != plan.client_bundle.sha
                        or client_bundle.providers(plan.client_installation.runtime) != plan.client_providers):
                    raise Refusal("The retained client release changed. Preserve its installation.")
            for key in self.order:
                item = plan.items[key]
                supplied = client_bundle if key == "codex" and client_bundle else bundle
                if key != "profile" and item.read_source(supplied) != item.supplied:
                    raise Refusal(f"{key} supplier changed. Verify both archives.")
        for key in self.order:
            item = self.new.items[key]
            tracking = self.old.items[key].tracking
            tracked_file = (self.entries[key].previous()
                            if key == "codex" and self.entries[key].before is not None
                            and self.entries[key].owner == "graphvon" else item.local)
            if (not same_file(read(item.path), item.local)
                    or (key in EVENTS and not os.access(item.path, os.X_OK))
                    or (item.target in tracked) != item.tracked
                    or (tracking and checkout.tracking(item.target, tracked_file) != tracking)):
                raise Refusal(f"{key} changed. Preserve it and preview again.")

    def _publish(self, item: Item) -> None:
        def record(file: File, published: bool) -> None:
            if published:
                item.local = file
                self.proofs[item.key][1] = file.stamp
            else:
                self.proofs[item.key] = [file.birth or file.stamp, None]
            self.journal.save(recheck=self._guard)

        self._guard()
        _change(item.path, item.local, item.proposed, location=self.journal.location(item.path),
                recheck=self._guard, record=record)

    def _result(self, key: str) -> Entry:
        """Carry forward only an existing claim or our own attributable publication."""
        old = self.entries[key]
        item = self.new.items[key]
        local = read(item.path)
        if not same_file(local, item.local) or local != item.proposed:
            raise Refusal(f"{key} not confirmed. Preserve the pending selection.")
        if item.project:
            return replace(item, record=None).intent(self.new.component_bundle(key))
        proof = self.proofs.get(key)
        if proof and _confirmed(proof, local):
            prepared = proof[0]
        elif old.outcome(local) == "installed":
            prepared = old.prepared
        else:
            raise Refusal(f"{key} has no attributable publication.")
        bundle = self.new.component_bundle(key)
        return replace(old, version=bundle.version, revision=bundle.revision, release=bundle.sha,
                       choice=item.choice, dependencies=item.dependencies, supplied=item.supplied.identity(),
                       installed=local.identity(), observed=local.identity(),
                       prepared=prepared, published=local.stamp)

    def change(self, operation: str, plan_id: str, *, coordinated: bool) -> dict:
        if not coordinated or operation != self.operation or plan_id != self.plan_id:
            raise Refusal("Require the current approved operation, plan and --coordinated.")
        journal = self.journal
        with ExitStack() as locks:
            locks.enter_context(writer(self.common))
            if self.common != self.checkout.git_dir:
                locks.enter_context(writer(self.checkout.git_dir))
            if self.material_switch is not None:
                # The approved choice must already name both pins before the
                # first write. Keep this check active even after release_change
                # is cleared in memory and throughout publication and readback.
                self._material_writing = True
            self._guard()
            if self.repeat:
                return self.preview()
            self._check_pair_staging()
            intent = {"basis": self._recovery_basis(), "order": self.order,
                      "plan": plan_id, "files": self.proofs}
            if self.recovery is not None:
                # Keep the original approval and publication evidence intact
                # until both installed readers have verified the live result.
                intent["plan"] = self.snapshot["previous_plan"]
                if operation != "resume" or journal.release_change != intent:
                    raise Refusal("Restore the original pending release and preview its exact publications.")
            else:
                journal.release_change = intent
                if self.shared_transfer:
                    shared = self.shared_transfer
                    journal.release_change["shared"] = {"members": shared.previous, "inherited": shared.inherited}
                journal.save(recheck=self._guard)
                for effect in self.effects:
                    if effect["action"] == "replace":
                        self._publish(self.new.items[effect["item"]])
            self._guard()
            client_change = None
            if (self.shared_transfer is None and len(self.checkout.roots) > 1
                    and self.selection.codex and not self.selection.handlers):
                # Both release readers see the target profile while the
                # journal still records the source and this writer's intent.
                profile = self.new.items["profile"]
                client_change = {
                    "git_dir": str(self.checkout.git_dir),
                    "roots": list(map(str, self.checkout.roots)),
                    "binding": journal.binding,
                    "intent": {"basis": self._recovery_basis(), "order": self.order,
                               "plan": intent["plan"], "files": self.proofs},
                    "profile": _json(profile.proposed),
                    "profile_stamp": stamp(profile.local),
                }
            self._verify_providers(live=self.shared_transfer is None, client_change=client_change)
            if client_change is not None:
                self._guard()
            results = {key: self._result(key) for key in self.order}
            journal.entries = {key: value for key, value in results.items()
                               if not self.shared_transfer or key not in EVENTS}
            if self.shared_transfer:
                shared = self.shared_transfer
                if shared.inherited:
                    hooks = {key: replace(results[key], choice=shared.binding,
                                           version=shared.bundle.version, revision=shared.bundle.revision,
                                           release=shared.bundle.sha,
                                           dependencies=shared.pair.dependency(journal)) for key in EVENTS}
                    shared.pair.inherit(journal, hooks, recheck=self._guard)
                else:
                    shared.pair.replace_selection(journal, shared.previous, recheck=self._guard)
            journal.release_change = None
            journal.save(recheck=self._guard)
            self._guard()
            current = _Projection(self.checkout.root, self.target, self.profile,
                                  codex_settings=self.codex_settings, shared_python=self.shared_python,
                                  client_installation=self.retained_client, settled=True)
            current.journal.check_current()
            self._guard()
            if (current.checkout != self.checkout or current.selection != self.selection
                    or current.journal.binding != journal.binding or not current.same_release or current.unmapped
                    or any(current.items[k].action != "unchanged" for k in self.order)):
                raise Refusal("Check the resulting adoption record and destinations before continuing.")
            self._verify_providers(live=True)
            return {**self.preview(), "status": "done", "result": current.journal.binding,
                    "verification": self._verification(),
                    "next": "Verify the selected materials and observe real events before resuming work."}


def _observe_transition(checked: list[Path], operation: str, outcome: str, started: int) -> None:
    try:
        if not checked or os.environ.get("_GRAPHVON_OBTAIN_CHILD") == "1":
            return
        root, = checked
        elapsed = (perf_counter_ns() - started) // 1_000_000
        from .feedback_store import observe

        observe(root, "transition_" + operation, outcome, elapsed)
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -I -B -m graphvon.transition", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("operation", choices=("compare", "preview", "apply", "resume"))
    parser.add_argument("--from-python", type=Path, required=True)
    parser.add_argument("--from-bundle", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True, help="destination release directory")
    parser.add_argument("--to-python", type=Path, help="original 0.6.2a1 interpreter for direct client recovery")
    parser.add_argument("--recovery-bundle", type=Path, help="separately verified 0.6.2a2 recovery bundle")
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--requirements", type=Path,
                        help="existing decision references for retaining reviewed local project hooks")
    parser.add_argument("--codex-settings", type=Path,
                        help="active client scopes and reviewed registrations")
    parser.add_argument("--shared-python", type=Path,
                        help="verified common executor, retained through transfer and return")
    parser.add_argument("--shared-bundle", type=Path,
                        help="verified release directory of the installed common executor")
    parser.add_argument("--plan")
    parser.add_argument("--coordinated", action="store_true")
    parser.add_argument("--reverse", action="store_true",
                        help="return to the checked original --from-bundle using this client")
    args = parser.parse_args(argv)
    if (args.to_python or args.recovery_bundle) and (
            not args.to_python or not args.to_python.is_absolute() or not args.recovery_bundle
            or args.operation not in ("preview", "resume") or args.reverse or not args.codex_settings
            or args.requirements or args.shared_python or args.shared_bundle):
        parser.error("Use --to-python and --recovery-bundle only to preview or resume the original direct client.")
    if args.operation == "preview" and (args.plan or args.coordinated):
        parser.error("Preview takes neither --plan nor --coordinated.")
    started = perf_counter_ns()
    checked = []
    try:
        if args.operation == "compare" and (args.plan is not None or args.coordinated):
            raise Refusal("Comparison takes neither --plan nor --coordinated.")
        runtime = Runtime.selected()
        if Path(__file__).resolve() != runtime.package / "transition.py":
            raise Refusal("Load graphvon.transition from the selected installation.")
        source = Bundle(args.from_bundle.absolute())
        package = args.from_python.parent.parent / runtime.package.relative_to(Path(sys.prefix).resolve())
        previous = Runtime(source.version, package, str(args.from_python))
        before = Installation(source.folder, previous)
        recovery = None
        if args.to_python is not None:
            recovery = Installation(args.recovery_bundle.absolute(), runtime)
            package = args.to_python.parent.parent / runtime.package.relative_to(Path(sys.prefix).resolve())
            runtime = Runtime(Bundle(args.bundle.absolute()).version, package, str(args.to_python))
        after = Installation(args.bundle.absolute(), runtime)
        if args.reverse:
            if source.sha not in {kit.manifest for kit in _DIRECT.values()}:
                raise Refusal("--reverse requires a reviewed original installation manifest.")
            before, after = after, before
        options = {
            "codex_settings": args.codex_settings.absolute() if args.codex_settings else None,
            "shared_python": args.shared_python,
            "shared_bundle": args.shared_bundle.absolute() if args.shared_bundle else None,
        }
        if args.operation == "compare":
            if args.requirements is not None:
                raise Refusal("Use preview for the reviewed local Git handoff.")
            result = compare(Path.cwd(), before, after, args.profile.absolute(), **options)
        else:
            change = Transition(Path.cwd(), before, after, args.profile.absolute(),
                                requirements=args.requirements.absolute() if args.requirements else None,
                                recovery=recovery, _observed=checked, **options)
            result = (change.preview() if args.operation == "preview" else
                      change.change(args.operation, args.plan, coordinated=args.coordinated))
        print(canonical_json(result))
    except Refusal as error:
        reason = str(error)
        outcome = "held"
    except (OSError, ValueError, ImportError, metadata.PackageNotFoundError, BadZipFile,
            subprocess.SubprocessError, RecursionError):
        reason = "Check both environments, archives, Git access and the recovery record before retrying."
        outcome = "error"
    else:
        _observe_transition(checked, args.operation, "ok", started)
        return 0
    print(canonical_json({"status": "held", "reason": reason}), file=sys.stderr)
    _observe_transition(checked, args.operation, outcome, started)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
