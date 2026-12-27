"""Preview and manage one local checkout from a selected Graphvon release.

Run the selected environment's absolute python -I -B -m graphvon.adopt at
the Git top level. Use plan --bundle DIR, then apply --bundle DIR --plan ID
with the reviewed plan_id. Omit --only to approve the whole plan. For a first
partial copy include --only license with the selected item keys. Review and
commit .graphvon/GRAPHVON-LICENSE with the Graphvon material you distribute.
Use --plan with the removal_id for remove. Keep the notice after removal.
Re-plan on retry. Choose "codex":false before setup to defer registration.
If Git records the supplied registration, reconcile it with its owner before
withdrawing its prerequisites.
An ID checks the inputs to an operator's decision. It grants no permission.
Pause independent writers to the selected files and Git state through the
whole change. Use --coordinated to confirm this for replacement and removal.
The checkout lock only serializes writers that participate in its protocol.

Checkout inspection (development candidate)
Run inspect from a healthy installation, even without the original bundle.
It prints private local paths. Omit unavailable inputs. Only an explicit
--profile requests a selection for comparison. Use --bundle DIR to compare
the original release and --codex-settings FILE for extra hook sources.
Compare request.inputs with profile.inputs for startup, decisions and
declared sources. Check working_setup_gaps before relying on these files.
No hook runs. A stable report describes files, not successful execution.
For inspect --observations FILE use the event format below with the binding
from inspect. Additional outcomes are inactive and failed. An optional
"client" object records source, definition_sha256, enabled and trusted
from the effective client. Earlier bindings describe historical examples.

--profile accepts a version 1 JSON object. Omitted fields select the starter.
For example, {"version":1,"method":"practice/rules.toml",
"templates":{"task":"forms/work.md"},"documents":[{"path":"README.md",
"headings":["Installation"]}],"message":{"subject_required":true,
"required_sections":["Verification"]}} selects a project source and form.
Explicit template and skill maps select just those entries and allow reuse of
reviewed existing files. For a new role, use an existing project file, e.g.
"skills":{"check-saved-reports":{"path":"skills/reports/SKILL.md","sha256":"..."}}.
The same format selects a project template. These files are never installed
or run by adoption. Select Git events with a handlers object keyed by
event (null for a supplied hook, {"sha256":"..."} for a reviewed equivalent
in its effective slot). Select either event, both or neither. Use "handlers":{}
to select only the client, and add "codex":false for materials alone.
A shared installation still requires both supplied handlers. The optional scope is a
concrete method scope. Map a project source with e.g. "sources":{"local":
{"path":"handbook.md","revision":"3","sha256":"..."}}. "decisions" and
"startup" name existing project-relative records for the next contributor.
The profile contains data only. Keep it available for retry and removal.

For a new supplied pair in free default slots across registered worktrees, pass
--shared-python with a trusted, independent environment for the same release.
An existing pair keeps its recorded executor across compatible local releases.
Preview runs that interpreter in isolated mode and checks the projected profile.
Supply it on every retry.
To withdraw an original shared 0.4.1 or 0.5.0 selection with the maintenance
command, use plan with --bundle ORIGINAL --material-python ORIGINAL_PYTHON,
--profile, --shared-python and the original --codex-settings if selected.
Review original_withdrawal and use the same inputs for a full remove with
--plan REMOVAL_ID --shared-owner --coordinated. This route cannot install.
Changing the pair requires --shared-owner and --coordinated and approval
of profile, pre-commit and commit-msg together.

For the client registration use --codex-settings FILE with the complete
applicable settings list, e.g. {"version":1,"settings":{"user":"<absolute
user hooks.json>"},"reviewed":[]}. Name any additional active JSON sources
by scope and absolute path. The project file is read directly. The user path
must match the selected CODEX_HOME (default ~/.codex). Keep this file private.
Each review preserves source, role ("independent" or "equivalent"), profile
(the reviewed technical profile object) and definition (the assessed
event group object). Legacy PreToolUse reviews retain their existing meaning.
An optional supplied Stop event uses graphvon.evidence_check stop. Preserve
independent checks and reuse an exact or explicitly reviewed equivalent event.
Completion activation uses GRAPHVON_COMPLETION_INPUT and the inventory settings;
registering its command does not establish invocation or completion acceptance.
Unknown overlap holds only the client registration.
After a return that retains the newer client, run this newer environment with
--bundle OLD --material-python OLD_PYTHON --client-bundle NEW. These explicit
inputs verify each component against its own release for plan, apply, verify
and remove. Keep both installations until their remaining consumers finish.

For verify --observations FILE, supply {"version":1,"binding":"...",
"events":[{"item":"pre-commit","outcome":"allowed","example":"..."}]}.
Use the current verify binding and identify a specific observed example.
Outcomes are invoked, allowed, refused or skipped. Operator reports are
scoped to those examples and never grant authority or prove future calls.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass, field
from importlib import import_module, metadata
from io import BytesIO
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
import sysconfig
from zipfile import BadZipFile, ZipFile

from .adoption_state import (
    EVENTS, PAIR_PHASES, Entry, File, Journal, SharedPair, StorageError, checkout_identity,
    comparison, digest, identity,
    inspect_destination, is_digest, missing_parents, prior, read, relative, same_file, stamp, writer,
)
from .contracts import Refusal, canonical_json, content_digest, parse_json


NOTICE = ".graphvon/GRAPHVON-LICENSE"
PYTHON_NOTICE = "src/graphvon/LICENSE"
METHOD = ".graphvon/method.toml"
BASE = "docs/method/base.toml"
CODEX = ".codex/hooks.json"
GIT_GROUP = ("profile", *EVENTS)
# The first direct profile includes lazy imports as well as the modules
# imported at startup. Missing dependencies must not disappear from the
# expected set merely because they are absent from an installation.
CORE = {"__init__.py", "contracts.py", "adopt.py", "adoption_state.py"}
GIT_MODULES = CORE | {"method.py", "git_docs.py", "draft_contracts.py", "issue_contracts.py", "sources.py"}
CLIENT_MODULES = GIT_MODULES | {"ai_docs.py", "hook.py", "installation.py", "patches.py"}
COMPLETION_MODULES = CORE | {"evidence_check.py", "evidence_contracts.py", "evidence_sources.py",
                             "draft_sources.py", "issue_check.py", "draft_contracts.py",
                             "issue_contracts.py", "sources.py"}
TOKEN = "@GRAPHVON_PYTHON@"
TEMPLATES = {Path(name).stem.lower(): f"templates/{name}" for name in (
    "README.md", "task.md", "decision.md", "guide.md", "commit.txt",
    "release.md", "site.md", "issue.md", "draft.md",
)}
SKILLS = {name: f".agents/skills/{name}/SKILL.md"
          for name in ("graphvon-adopt", "graphvon-documentation")}


def _json(file: File | None) -> dict:
    if file is None:
        raise Refusal("Required JSON file is missing.")
    value = parse_json(file.data.decode("utf-8"))
    if not isinstance(value, dict):
        raise Refusal("Expected a JSON object.")
    return value


def _size(path: Path) -> int | None:
    """Report only an observed regular file size, without traversing links."""
    try:
        if not missing_parents(path):
            info = path.lstat()
            if stat.S_ISREG(info.st_mode):
                return info.st_size
    except (OSError, Refusal):
        pass
    return None


def _versioned(value: dict, key: str = "version") -> None:
    if type(value.get(key)) is not int or value[key] != 1:
        raise Refusal("Unsupported record format. Ask the source owner to reconcile versions.")


def _git(root: Path, *arguments: str, optional: bool = False, data: bytes | None = None) -> bytes | None:
    result = subprocess.run(
        ["git", "--no-optional-locks", "-C", str(root), *arguments],
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"},
        input=data, capture_output=True, timeout=15, check=False,
    )
    if optional and result.returncode == 1:
        return None
    if result.returncode:
        raise Refusal("Cannot inspect this Git checkout. Run git init first for a new project.")
    return result.stdout


@dataclass(frozen=True)
class Checkout:
    root: Path
    git_dir: Path
    profile: Path
    slots: dict[str, Path]
    configured: bool
    shared: bool
    common: Path
    roots: tuple[Path, ...]

    @staticmethod
    def registrations(root: Path) -> tuple[Path, ...]:
        worktrees = _git(root, "worktree", "list", "--porcelain", "-z")
        return tuple(Path(os.fsdecode(line.removeprefix(b"worktree ")))
                     for line in worktrees.split(b"\0") if line.startswith(b"worktree "))

    @classmethod
    def discover(cls, root: Path, *, registrations: tuple[Path, ...] | None = None) -> Checkout:
        if os.name != "posix" or any(key in os.environ for key in (
            "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
        )):
            raise Refusal("Use an ordinary POSIX checkout without Git directory overrides.")
        # These native observations are independent. Join every reader before
        # a caller can use the result or enter a publication step.
        with ThreadPoolExecutor(max_workers=3) as readers:
            route = readers.submit(
                _git, root, "rev-parse", "--path-format=absolute", "--show-toplevel",
                "--git-dir", "--git-common-dir", "--git-path", "graphvon/adoption/profile.json",
                "--git-path", "hooks/pre-commit", "--git-path", "hooks/commit-msg",
            )
            setting = readers.submit(_git, root, "config", "--get", "core.hooksPath", optional=True)
            members = readers.submit(cls.registrations, root) if registrations is None else None
            paths = route.result().decode().splitlines()
            configured = setting.result() is not None
            roots = members.result() if members is not None else registrations
        if len(paths) != 6 or not all(Path(p).is_absolute() for p in paths):
            raise Refusal("Git did not resolve all checkout locations.")
        top, git_dir, common, profile, pre, msg = map(Path, paths)
        if root != top or profile != git_dir / "graphvon/adoption/profile.json":
            raise Refusal("Run from the exact Git top level with checkout-local state.")
        if missing_parents(git_dir / "graphvon") or (
            git_dir.is_relative_to(root) and git_dir != root / ".git"
        ):
            raise Refusal("Cannot establish a private Git directory.")
        return cls(root, git_dir, profile, dict(zip(EVENTS, (pre, msg))), configured,
                   git_dir != common or len(roots) != 1, common, roots)

    def tracked(self, paths: list[str]) -> set[str]:
        if not paths:
            return set()
        literal = ["--literal-pathspecs"]
        def committed():
            head = _git(self.root, "rev-parse", "--verify", "--quiet", "HEAD", optional=True)
            return (_git(self.root, *literal, "ls-tree", "-rz", "--name-only", "HEAD", "--", *paths)
                    if head else b"")

        with ThreadPoolExecutor(max_workers=2) as readers:
            staged = readers.submit(_git, self.root, *literal, "ls-files", "-z", "--", *paths)
            head = readers.submit(committed)
            index = staged.result() + head.result()
        return set(os.fsdecode(index).split("\0")) - {""}

    def tracking(self, target: str, expected: File) -> tuple[str, bool]:
        """Require a single normal index entry and no conflicting HEAD version."""
        args = ["--literal-pathspecs"]
        index = _git(self.root, *args, "ls-files", "--stage", "-z", "--", target)
        head = _git(self.root, "rev-parse", "--verify", "--quiet", "HEAD", optional=True)
        tree = _git(self.root, *args, "ls-tree", "-z", "HEAD", "--", target) if head else b""
        oid = _git(self.root, "hash-object", "--stdin", data=expected.data).strip()
        mode = b"100755" if expected.mode & 0o100 else b"100644"
        name = os.fsencode(target) + b"\0"
        staged = index == mode + b" " + oid + b" 0\t" + name
        committed = tree == mode + b" blob " + oid + b"\t" + name
        return digest(index + b"\0" + tree), staged and (not tree or committed)

    def destination(self, key: str, target: str) -> Path:
        if key == "profile":
            return self.profile
        if key in EVENTS:
            return self.slots[key]
        return self.root / relative(target)


@dataclass(frozen=True)
class Runtime:
    version: str
    package: Path
    python: str

    @classmethod
    def selected(cls) -> Runtime:
        if (not sys.flags.isolated or not sys.flags.dont_write_bytecode
                or sys.prefix == sys.base_prefix or not Path(sys.executable).is_absolute()):
            raise Refusal("Use the selected virtual environment's absolute python -I -B -m graphvon.adopt.")
        package = Path(sysconfig.get_path("purelib")).resolve() / "graphvon"
        distribution = metadata.distribution("graphvon")
        if (Path(__file__).resolve() != package / "adopt.py"
                or distribution.locate_file("graphvon").resolve() != package
                or package.is_symlink() or not package.is_relative_to(Path(sys.prefix).resolve())):
            raise Refusal("The loaded module does not belong to the selected installation.")
        return cls(distribution.version, package, sys.executable)

    @classmethod
    def probe(cls, python: Path) -> Runtime:
        """Observe only an interpreter explicitly selected by the operator."""
        if not python.is_absolute() or not str(python).isprintable():
            raise Refusal("Select an absolute trusted material interpreter.")
        script = """
from graphvon.adopt import Runtime, canonical_json
runtime = Runtime.selected()
print(canonical_json([runtime.version, str(runtime.package), runtime.python]))
"""
        try:
            result = subprocess.run([str(python), "-I", "-B", "-c", script],
                                    capture_output=True, check=True, timeout=15)
            version, package, command = parse_json(result.stdout.decode())
            if command != str(python) or not isinstance(version, str) or not Path(package).is_absolute():
                raise ValueError
            return cls(version, Path(package), command)
        except (OSError, ValueError, TypeError, Refusal, subprocess.SubprocessError) as error:
            raise Refusal("The selected material interpreter is unavailable or incompatible.") from error

    @staticmethod
    def _launcher_paths(python: Path) -> list[str]:
        # A managed Python can have a directory alias as well as a launcher
        # link. Keep every traversed name, even one followed by a link or
        # ".." that takes the final executable outside that directory.
        if not python.is_absolute() or not python.is_file() or not os.access(python, os.X_OK):
            raise Refusal("Shared interpreter is unavailable.")
        pending = list(reversed(python.parts[1:]))
        path = Path("/")
        paths = []
        links = 0
        while pending:
            part = pending.pop()
            path = path.parent if part == ".." else path / part
            paths.append(str(path))
            if path.is_symlink():
                links += 1
                if links > 40:  # Linux pathname resolution limit.
                    raise Refusal("Cannot resolve the shared interpreter.")
                target = path.readlink()
                path = Path("/") if target.is_absolute() else path.parent
                pending.extend(reversed(target.parts[1:] if target.is_absolute() else target.parts))
        if path != python.resolve(strict=True):
            raise Refusal("Shared interpreter route changed. Check the environment and retry.")
        return paths

    def locations(self) -> dict[str, str]:
        return {"python": self.python, "package": str(self.package)}

    def git_identity(self) -> str:
        """Pin the common command and provider independently of the local installer."""
        python = Path(self.python)
        executable = python.stat()
        sources = {name: digest((self.package / name).read_bytes()) for name in GIT_MODULES}
        metadata_file = self.package.parent / f"graphvon-{self.version}.dist-info/METADATA"
        # Bind the complete flat PyYAML package found by the isolated probe,
        # including any native extension. Setup can repeat this inventory
        # without importing a second installation into the local process.
        yaml = self.package.parent / "yaml"
        modules = {}
        if yaml.is_symlink():
            raise Refusal("Use a local PyYAML package in the shared environment.")
        with os.scandir(yaml) as files:
            for module in files:
                if module.name == "__pycache__":
                    continue
                if not module.is_file(follow_symlinks=False):
                    raise Refusal("Cannot verify the shared PyYAML package.")
                modules[module.name] = digest(Path(module.path).read_bytes())
        if not {"__init__.py", "loader.py"} <= modules.keys():
            raise Refusal("Restore the complete shared PyYAML package.")
        return content_digest([self.python, self._launcher_paths(python), executable.st_dev,
                               executable.st_ino, executable.st_mtime_ns, str(self.package), self.version,
                               digest(metadata_file.read_bytes()), modules,
                               digest((python.parent.parent / "pyvenv.cfg").read_bytes()), sources])

    def shared_executor(self, python: Path, roots: tuple[Path, ...]) -> tuple[Runtime, str]:
        """Probe only an absolute command explicitly supplied by the operator."""
        env = python.parent.parent
        local = Path(self.python).parent.parent.resolve()
        if (not python.is_absolute() or python.parent.name != "bin" or not str(python).isprintable()
                or python.parent.resolve() != python.parent or local.is_relative_to(env)):
            raise Refusal("Use a separate shared environment outside the local installation and worktrees.")
        route = self._launcher_paths(python)
        if any(Path(path).is_relative_to(root) for path in route for root in (*roots, local)):
            raise Refusal("Use a separate shared environment outside the local installation and worktrees.")
        probe = """
from pathlib import Path
import yaml
from graphvon.adopt import Runtime, _git_provider, canonical_json
runtime = Runtime.selected()
if (_git_provider().SHARED_GIT_VERSION != 1
        or Path(yaml.__file__).resolve() != runtime.package.parent / "yaml/__init__.py"):
    raise SystemExit(1)
print(canonical_json([runtime.version, str(runtime.package), runtime.python, runtime.git_identity()]))
"""
        try:
            result = subprocess.run([str(python), "-I", "-B", "-c", probe], check=True,
                                    capture_output=True, timeout=15)
            version, package, command, binding = parse_json(result.stdout.decode())
            shared = Runtime(version, Path(package), command)
            if (command != str(python) or not shared.package.is_relative_to(env)
                    or shared.git_identity() != binding or self._launcher_paths(python) != route):
                raise ValueError
            return shared, binding
        except (OSError, TypeError, ValueError, Refusal, subprocess.SubprocessError) as error:
            raise Refusal("Shared Git executor unavailable or incompatible. Check its release and imports.") from error


class Bundle:
    """A manifest identifies supplied bytes. Each consumer checks its own inputs."""

    def __init__(self, folder: Path):
        self.folder = folder
        manifest = read(folder / "manifest.json")
        data = _json(manifest)
        _versioned(data, "format")
        self.sha = digest(manifest.data)
        self.version = data.get("version")
        self.revision = data.get("revision")
        self.wheel = relative(data.get("wheel"))
        if (not isinstance(self.version, str) or not self.version
                or not isinstance(self.revision, str)
                or not re.fullmatch("[0-9a-f]{40}(?:[0-9a-f]{24})?", self.revision)
                or "/" in self.wheel or not self.wheel.endswith(".whl")
                or not isinstance(data.get("files"), list)):
            raise Refusal("Invalid release identity or inventory.")
        self.notices = data.get("notices")
        self.components = data.get("components")
        self.files = {}
        previous = ""
        for row in data["files"]:
            if not isinstance(row, dict):
                raise Refusal("Invalid inventory entry.")
            name = relative(row.get("path"))
            mode = row.get("mode")
            if (name <= previous or name == "manifest.json" or not is_digest(row.get("sha256"))
                    or type(mode) is not int or not 0 <= mode <= 0o777):
                raise Refusal("Invalid, unsorted or duplicate inventory entry.")
            self.files[name] = {"sha256": row["sha256"], "mode": mode}
            previous = name
        if self.wheel not in self.files:
            raise Refusal("Release wheel is missing from the inventory.")

    def check_notices(self) -> File:
        """Return the scoped notice after checking both sources against the inventory."""
        if (not isinstance(self.components, dict) or not isinstance(self.notices, dict)
                or self.components.keys() != self.notices.keys()
                or self.components.get("python") != [self.wheel]
                or self.notices.get("python") != [PYTHON_NOTICE]
                or any(paths != ["LICENSE"] for key, paths in self.notices.items() if key != "python")
                or not all(_strings(paths) for paths in self.components.values())):
            raise Refusal("Review missing or additional release notices before copying Graphvon material.")
        covered = {path for paths in self.components.values() for path in paths}
        if self.files.keys() - {"LICENSE", PYTHON_NOTICE} != covered:
            raise Refusal("Review release components and their notice coverage before copying.")
        root = self.source("LICENSE")
        terms = self.source(PYTHON_NOTICE).data
        scope, separator, trailing = root.data.partition(b"\n\n" + terms)
        if not terms.strip() or not scope.strip() or not separator or trailing:
            raise Refusal("Root LICENSE must include the exact Python license after its scope.")
        return root

    def source(self, name: str) -> File:
        if name not in self.files:
            raise Refusal("Missing supplier entry. Check the release inventory.")
        file = read(self.folder / name)
        if identity(file) != self.files[name]:
            raise Refusal("Missing or changed supplier bytes or mode. Check the release.")
        return file

    def providers(self, runtime: Runtime) -> dict[str, str]:
        """Check installed Python sources against the selected wheel, without importing it."""
        if self.version != runtime.version:
            return {}
        providers = {}
        with ZipFile(BytesIO(self.source(self.wheel).data)) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise Refusal("Ambiguous wheel inventory.")
            metadata_name = f"graphvon-{runtime.version}.dist-info/METADATA"
            installed = runtime.package.parent / metadata_name
            if (metadata_name not in names or not installed.is_file()
                    or installed.read_bytes() != archive.read(metadata_name)):
                return {}
            for name in names:
                if name.startswith("graphvon/") and name.endswith(".py"):
                    module = relative(name).removeprefix("graphvon/")
                    path = runtime.package / module
                    # uv may hard-link installed files to its cache.
                    if path.resolve() == path and path.is_file():
                        installed = path.read_bytes()
                        supplied = archive.read(name)
                        if installed == supplied:
                            providers[module] = content_digest([digest(supplied), path.stat().st_mode])
        return providers


def _required(key: str, supplied: File | None = None) -> set[str]:
    if key == "codex":
        return CLIENT_MODULES | (COMPLETION_MODULES if supplied is not None
                                 and "Stop" in _client_groups(supplied) else set())
    if key == "Stop":
        return COMPLETION_MODULES
    if key in (*EVENTS, "profile"):
        return GIT_MODULES
    if key == "method" or key.startswith("skill:"):
        return CORE | {"method.py"}
    return CORE


def _git_provider():
    """Load only after checking the selected wheel's Git modules."""
    dependency = ("Git checks require the yaml module. Restore PyYAML in the selected "
                  "environment and preview again.")
    try:
        yaml = import_module("yaml")
        # An earlier import may outlive the package on disk.
        if not getattr(yaml, "__file__", None) or not Path(yaml.__file__).is_file():
            raise Refusal(dependency)
        for name, module in tuple(sys.modules.items()):
            if name.startswith("yaml.") and module is not None:
                location = getattr(module, "__file__", None)
                if location and not Path(location).is_file():
                    raise Refusal(dependency)
        # issue_contracts subclasses the loader and registers a mapping
        # constructor at import time. An empty module can still import.
        loader = getattr(yaml, "SafeLoader", None)
        resolver = getattr(getattr(yaml, "resolver", None), "BaseResolver", None)
        if (not isinstance(loader, type) or not callable(getattr(loader, "add_constructor", None))
                or not hasattr(resolver, "DEFAULT_MAPPING_TAG")):
            raise Refusal("Git checks require a working yaml.SafeLoader. "
                          "Restore PyYAML in the selected environment and preview again.")
        provider = import_module(".git_docs", __package__)
    except ImportError as error:
        if (error.name or "").partition(".")[0] == "yaml":
            raise Refusal(dependency) from error
        raise Refusal("Cannot import the Git provider. Check the selected installation and retry.") from error
    if not callable(getattr(provider, "validate_profile", None)):
        raise Refusal("Git profile validator unavailable. Verify the selected installation and retry.")
    return provider


def _strings(values: object) -> bool:
    return (isinstance(values, list)
            and all(isinstance(value, str) and value.strip() for value in values)
            and len(set(values)) == len(values))


@dataclass(frozen=True)
class Selection:
    method: str
    templates: dict[str, str]
    skills: dict[str, str]
    handlers: dict[str, dict | None]
    documents: list
    message: dict
    codex: bool
    reuse: frozenset[str]
    scope: str
    sources: dict
    records: dict[str, str]
    pre_action: dict | None = None
    project_roles: dict[str, str] = field(default_factory=dict)

    @property
    def needs_profile(self) -> bool:
        return bool(self.handlers or self.codex)

    @property
    def project_templates(self) -> dict[str, str]:
        return {key.removeprefix("template:"): value for key, value in self.project_roles.items()
                if key.startswith("template:")}

    @staticmethod
    def _materials(kind: str, mapping: object, defaults: dict, roles: dict[str, str]) -> dict[str, str]:
        if not isinstance(mapping, dict):
            raise Refusal(f"Select a mapping of {kind} roles to project files.")
        paths = {}
        for role, spec in mapping.items():
            if role in defaults:
                paths[role] = relative(spec)
                continue
            if (not role or role.strip() != role or not role.isprintable() or ":" in role
                    or not isinstance(spec, dict) or set(spec) != {"path", "sha256"}
                    or not is_digest(spec["sha256"])):
                raise Refusal(f"Give each new {kind} a distinct name, local path and reviewed sha256.")
            paths[role] = relative(spec["path"])
            roles[f"{kind}:{role}"] = spec["sha256"]
        return paths

    def method_inputs(self) -> dict[str, str]:
        """Include declared consumers even when a source or record cannot be read."""
        return {**self.records, **{f"sources.{key}.path": binding["path"]
                                   for key, binding in self.sources.items()}}

    @classmethod
    def load(cls, path: Path | None, method: str | None) -> Selection:
        data = _json(read(path)) if path is not None else {"version": 1}
        _versioned(data)
        if set(data) - {"version", "method", "templates", "skills", "handlers",
                         "documents", "message", "codex", "scope", "sources", "startup", "decisions", "pre_action"}:
            raise Refusal("Unknown selection fields.")
        if method is not None and method != data.get("method", method):
            raise Refusal("Conflicting method sources. Ask the method owner to select one.")
        source = relative(data.get("method", METHOD if method is None else method))
        templates = data.get("templates", {k: ".graphvon/" + v for k, v in TEMPLATES.items()})
        skills = data.get("skills", SKILLS)
        handlers = data.get("handlers", dict.fromkeys(EVENTS))
        roles = {}
        templates = cls._materials("template", templates, TEMPLATES, roles)
        skills = cls._materials("skill", skills, SKILLS, roles)
        if not isinstance(handlers, dict) or handlers.keys() - set(EVENTS):
            raise Refusal("Select pre-commit, commit-msg, both events or an empty handlers map.")
        for spec in handlers.values():
            if spec is not None and (not isinstance(spec, dict) or set(spec) != {"sha256"}
                                     or not is_digest(spec["sha256"])):
                raise Refusal("A project hook requires an exact reviewed digest.")
        targets = [source, CODEX, NOTICE, *templates.values(), *skills.values()]
        for name in targets:
            relative(name)
        if len(set(targets)) != len(targets) or any(
            str(parent) in targets for name in targets for parent in Path(name).parents
        ):
            raise Refusal("Project destinations overlap.")
        documents = data.get("documents", [])
        message = data.get("message", {"required_sections": [], "subject_required": True})
        codex = data.get("codex", True)
        if (not isinstance(documents, list) or type(codex) is not bool
                or not isinstance(message, dict) or set(message) - {"required_sections", "subject_required", "action"}
                or not _strings(message.get("required_sections")) or type(message.get("subject_required")) is not bool
                or message.get("action", "block") not in ("block", "warn")
                or any(":" in section for section in message["required_sections"])):
            raise Refusal("Invalid document, message or Codex selection.")
        seen = set()
        for doc in documents:
            if (not isinstance(doc, dict) or set(doc) - {"path", "headings", "action"}
                    or doc.get("action", "block") not in ("block", "warn")
                    or not _strings(doc.get("headings")) or relative(doc.get("path")) in seen):
                raise Refusal("Ambiguous document requirements.")
            seen.add(doc["path"])
        reuse = frozenset(path for key, group in (("templates", templates), ("skills", skills))
                          if key in data for path in group.values())
        scope = data.get("scope", "project")
        sources = data.get("sources", {})
        if (not isinstance(scope, str) or not scope.strip() or scope == "*"
                or not isinstance(sources, dict)):
            raise Refusal("Invalid method scope or source mapping.")
        records = {key: relative(data[key]) for key in ("decisions", "startup") if key in data}
        for binding in sources.values():
            if (not isinstance(binding, dict) or set(binding) != {"path", "sha256", "revision"}
                    or not is_digest(binding["sha256"]) or not isinstance(binding["revision"], str)):
                raise Refusal("Each source needs its reviewed path, digest and revision.")
            relative(binding["path"])
        pre_action = data.get("pre_action")
        if "pre_action" in data:
            validator = getattr(_git_provider(), "validate_pre_action", None)
            if not callable(validator):
                raise Refusal("The selected Git provider cannot validate pre-action selections.")
            validator(pre_action)
            if pre_action and not (handlers or codex):
                raise Refusal("Selected pre-action checks require an effective profile. Select Git or Codex, "
                              "or omit pre_action for materials-only adoption.")
            if set(pre_action).intersection(EVENTS) - handlers.keys():
                raise Refusal("Select the matching Git handler for each required Git pre-action check.")
        return cls(source, templates, skills, handlers, documents, message, codex, reuse,
                   scope, sources, records, pre_action, roles)


def _static_copy(local: File, supplied: File) -> bool:
    # A Git checkout may narrow read access under its umask. Preserve that
    # exact local mode in the binding and in every subsequent comparison.
    return local == supplied or (supplied.mode == 0o644 and local.mode in (0o600, 0o640)
                                 and local.data == supplied.data)


def _procedure(file: File, selection: Selection, root: Path, starter: bool) -> dict:
    from .method import Facts, parse_method, resolve

    method = parse_method(file.data.decode())
    sources = {}
    # A copied starter identifies the supplied revision. Do not infer an
    # external source, a working mechanism or passing evidence from a claim.
    if starter:
        sources = {key: value.revision for key, value in method.sources.items()}
    for key, binding in selection.sources.items():
        source = read(root / binding["path"])
        if (key not in method.sources or source is None
                or digest(source.data) != binding["sha256"]
                or binding["revision"] != method.sources[key].revision):
            raise Refusal("Project source missing or stale. Reconcile its revision with the rule owner.")
        sources[key] = binding["revision"]
    result = resolve(method, selection.scope, Facts(sources, {}, {}, {}))
    return {
        "version": method.version, "scope": selection.scope,
        "sources": {key: {"revision": value.revision, "owner": value.owner,
                          "observed": key in sources} for key, value in method.sources.items()},
        "available": list(result.available), "held": list(result.held),
        "decisions": {
            key: {"selected": item.selected, "status": item.status,
                  "holds": [{"code": hold.code, "owner": hold.owner} for hold in item.holds]}
            for key, item in result.results.items()
        },
    }


def _git_hook(event: str, supplied: File, python: str, *, shared: bool = False) -> File:
    args = event + (' "$1"' if event == "commit-msg" else "")
    expected = f"#!/bin/sh\nexec {TOKEN} -I -B -m graphvon.git_docs {args}\n"
    if supplied.data != expected.encode():
        raise Refusal("Unsupported Git provider. Check its event and isolated command.")
    if shared:
        expected = expected.replace("graphvon.git_docs ", "graphvon.git_docs --shared ")
    return File(expected.replace(TOKEN, shlex.quote(python)).encode(), 0o755)


def _client_groups(supplied: File) -> dict[str, dict]:
    """Accept the original patch definition and its optional completion companion."""
    definition = _json(supplied)
    commands = {"PreToolUse": f"{TOKEN} -I -B -m graphvon.ai_docs",
                "Stop": f"{TOKEN} -I -B -m graphvon.evidence_check stop"}
    try:
        events = definition["hooks"]
        if (set(definition) != {"hooks"} or not isinstance(events, dict)
                or "PreToolUse" not in events or events.keys() - commands.keys()):
            raise ValueError
        result = {}
        for event, groups in events.items():
            group, = groups
            hook, = group["hooks"]
            keys = {"matcher", "hooks"} if event == "PreToolUse" else {"hooks"}
            if (set(group) != keys or (event == "PreToolUse" and group["matcher"] != "^apply_patch$")
                    or set(hook) - {"type", "command", "timeout"} or hook["type"] != "command"
                    or hook["command"] != commands[event] or type(hook.get("timeout", 10)) is not int
                    or hook.get("timeout", 10) <= 0):
                raise ValueError
            result[event] = group
        return result
    except (AttributeError, ValueError, TypeError, KeyError) as exc:
        raise Refusal("Unsupported client definition. Ask the Codex hook owner to resolve it.") from exc


def _client(supplied: File, previous: File | None, python: str, *, events=None) -> File:
    """Extend only selected events, preserving independently configured registrations."""
    groups = _client_groups(supplied)
    definition = _json(previous) if previous else {"hooks": {}}
    try:
        for event, group in groups.items():
            if events is not None and event not in events:
                continue
            hook = group["hooks"][0]
            hook["command"] = hook["command"].replace(TOKEN, shlex.quote(python))
            definition.setdefault("hooks", {}).setdefault(event, []).append(group)
    except (AttributeError, ValueError, TypeError) as exc:
        raise Refusal("Unsupported client settings. Preserve the original registrations.") from exc
    return File((canonical_json(definition) + "\n").encode(), previous.mode if previous else 0o600)


def _settings_paths(inventory: File | None, root: Path) -> tuple[dict, dict[str, Path]]:
    inputs = _json(inventory)
    _versioned(inputs)
    settings = inputs.get("settings")
    if (set(inputs) != {"version", "settings", "reviewed"} or not isinstance(settings, dict)
            or "user" not in settings or "project" in settings or not isinstance(inputs["reviewed"], list)):
        raise Refusal("Identify all applicable Codex settings and their reviewed bindings.")
    user = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "hooks.json"
    if settings["user"] != str(user):
        raise Refusal("The user hook location differs from the selected Codex home.")
    paths = {"project": root / CODEX}
    for scope, name in settings.items():
        if (not re.fullmatch("[A-Za-z0-9_-]+", scope) or not isinstance(name, str)
                or not Path(name).is_absolute() or Path(name) in paths.values()):
            raise Refusal("Expected distinct absolute paths for the applicable Codex sources.")
        paths[scope] = Path(name)
    return inputs, paths


def _select_client(path: Path | None, root: Path, previous: File | None,
                   profile: File, method: File, supplied: File, python: str) -> tuple[dict, Path, File]:
    if path is None:
        raise Refusal("Supply the active scopes and reviewed bindings with --codex-settings.")
    from .ai_docs import ReviewedHook, select_check

    inventory = read(path)
    inputs, paths = _settings_paths(inventory, root)
    files = {"project": previous}
    for scope in inputs["settings"]:
        files[scope] = read(paths[scope])
        if files[scope] is None and scope != "user":
            raise Refusal("An additional Codex settings source is unavailable.")
    documents = {scope: _json(file) if file else {} for scope, file in files.items()}
    supplied_groups = _client_groups(supplied)
    reviews = []
    try:
        for review in inputs["reviewed"]:
            if (not isinstance(review, dict) or set(review) != {"source", "profile", "definition", "role"}
                    or review["source"] not in paths or review["role"] not in ("independent", "equivalent")
                    or not isinstance(review["profile"], dict) or not isinstance(review["definition"], dict)):
                raise ValueError
            # Do not bind yesterday's review to today's definition or profile.
            reviews.append(ReviewedHook(**review))
        technical = _json(profile)
        decision = select_check(technical, documents, method=method.data, reviewed=reviews)
        if decision.action == "conflict":
            raise Refusal("Resolve Codex PreToolUse overlap with the hook owner. Review the exact bindings.")
        if decision.action not in ("propose", "reuse"):
            raise ValueError
        source = decision.source if decision.action == "reuse" else "project"
        if source not in paths or (decision.action == "reuse" and files[source] is None):
            raise ValueError
        if decision.action == "reuse":
            proposed = files[source]
            selected, = (
                group for group in documents[source]["hooks"]["PreToolUse"]
                if group.get("matcher") == "^apply_patch$"
                and ReviewedHook(source=source, profile=technical, definition=group, role="equivalent") in reviews
            )
        else:
            proposed = _client(supplied, previous, python, events={"PreToolUse"})
            documents["project"] = _json(proposed)
            selected = documents["project"]["hooks"]["PreToolUse"][-1]
        # Each matching group has one validated synchronous command. Explicit
        # defaults, timeouts and labels do not make a second invocation independent.
        command = selected["hooks"][0]["command"]
        if sum(group["hooks"][0]["command"] == command for document in documents.values()
               for group in document.get("hooks", {}).get("PreToolUse", [])
               if group.get("matcher") == selected["matcher"]) != 1:
            raise Refusal("Resolve Codex PreToolUse overlap with the hook owner. Duplicate registration.")
        events = {"PreToolUse": {"action": decision.action, "source": source,
                                 "definition_sha256": content_digest(selected)}}
        action = decision.action
        definition_sha256 = content_digest(selected)
        if "Stop" in supplied_groups:
            expected = [python, "-I", "-B", "-m", "graphvon.evidence_check", "stop"]
            matches = []
            for scope, document in documents.items():
                groups = document.get("hooks", {}).get("Stop", [])
                if not isinstance(groups, list):
                    raise ValueError
                for group in groups:
                    hooks = group["hooks"]
                    if not isinstance(hooks, list):
                        raise ValueError
                    equivalent = {"source": scope, "profile": technical, "definition": group,
                                  "role": "equivalent"} in inputs["reviewed"]
                    for hook in hooks:
                        command = hook.get("command")
                        if hook.get("type") != "command" or not isinstance(command, str):
                            continue
                        args = shlex.split(command)
                        module = args.index("-m") + 1 if "-m" in args else len(args)
                        completion = args[module:module + 2] == ["graphvon.evidence_check", "stop"]
                        if not completion and not equivalent:
                            continue
                        if ((args != expected and not equivalent) or len(hooks) != 1
                                or group.get("matcher", "") != ""
                                or hook.get("async", False) is not False
                                or type(hook.get("timeout", 10)) is not int or hook.get("timeout", 10) <= 0):
                            raise Refusal("Resolve the existing Codex Stop binding with the client owner.")
                        matches.append((scope, group))
            if len(matches) > 1:
                raise Refusal("Resolve duplicate Codex Stop registrations with the client owner.")
            additions = {"PreToolUse"} if decision.action == "propose" else set()
            if matches:
                stop_source, stop_group = matches[0]
                stop_action = "reuse"
            else:
                additions.add("Stop")
                stop_source, stop_action = "project", "propose"
                stop_group = _json(_client(supplied, None, python, events={"Stop"}))["hooks"]["Stop"][0]
            events["Stop"] = {"action": stop_action, "source": stop_source,
                              "definition_sha256": content_digest(stop_group)}
            if additions:
                proposed = _client(supplied, previous, python, events=additions)
                action, source = "propose", "project"
            definition_sha256 = content_digest(events)
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise Refusal("Invalid Codex review or settings. Verify the original profile and definition.") from error
    return {
        "action": action, "source": source, "definition_sha256": definition_sha256,
        "events": events,
        "inventory_sha256": content_digest([str(path), identity(inventory)]),
        "inputs_sha256": content_digest([inputs, {k: identity(v) for k, v in files.items()}]),
    }, paths[source], proposed


def _ownership(entry: Entry | None, local: File | None, *, project: bool = False,
               unreadable: bool = False) -> tuple[str, str | None]:
    """Use one observation for the reported binding owner and recovery state."""
    if unreadable:
        return "unresolved", "unknown"
    if entry is None:
        return ("project" if project or local else "graphvon"), None
    recovery = entry.outcome(local)
    return ("unresolved" if recovery == "unconfirmed ownership" else entry.owner), recovery


@dataclass
class Item:
    key: str
    target: str
    source: str
    path: Path
    record: Entry | None
    requires: tuple[str, ...] = ()
    local: File | None = None
    supplied: File | None = None
    proposed: File | None = None
    project: bool = False
    tracked: bool = False
    tracking: tuple[str, bool] | None = None
    action: str = "create"
    reason: str = ""
    choice: str = ""
    dependencies: dict[str, str] = field(default_factory=dict)
    directories: list[str] = field(default_factory=list)
    project_digest: str | None = None

    def hold(self, reason: str, action: str = "conflict") -> None:
        if not self.reason:
            self.reason = reason
            self.action = action

    def read_source(self, bundle: Bundle) -> File:
        if self.project_digest is not None:
            local = read(self.path)
            if local is None or digest(local.data) != self.project_digest:
                raise Refusal("Project material missing or changed. Restore it or review a new binding.")
            if self.key.startswith("template:"):
                from .git_docs import _check_template

                try:
                    _check_template(local.data)
                except ValueError as error:
                    raise Refusal(str(error)) from error
            elif not local.data.decode("utf-8").strip() or b"\0" in local.data:
                raise Refusal("Supply a nonempty UTF-8 project document and review its digest.")
            return local
        return bundle.check_notices() if self.key == "license" else bundle.source(self.source)

    def bind_shared_hook(self, shared: SharedSelection | None) -> None:
        if shared and self.key in EVENTS:
            # Profiles join or leave without replacing the common launcher.
            self.choice = shared.binding
            self.dependencies = self.record.dependencies if self.record else {}

    def matches_choice(self) -> bool:
        return (self.record is not None and self.record.installed == identity(self.proposed)
                and self.record.choice == self.choice and self.record.dependencies == self.dependencies)

    def check_extension_tracking(self, tracking: tuple[str, bool] | None) -> None:
        # An interrupted installation may already have published the extension.
        # Only replacement of the original needs Git to confirm that original.
        if self.record and self.record.outcome(self.local) != "pending installation":
            return
        if self.tracked and not (tracking and tracking[1]):
            raise Refusal("Reconcile the project settings with the index and HEAD before extension.")

    def describe(self, removal_hold: str = "") -> dict:
        entry = self.record
        local, proposed = identity(self.local), identity(self.proposed)
        owner, recovery = _ownership(
            entry, self.local, project=self.project,
            unreadable=self.key == "license" and self.local is None and self.action == "unknown",
        )
        description = {
            "target": self.target, "source": self.source, "directories": self.directories,
            "choice_sha256": self.choice,
            "owner": owner, "instance_sha256": stamp(self.local),
            "local_bytes": len(self.local.data) if self.local is not None else None,
            "action": self.action, "reason": self.reason, "requires": list(self.requires),
            "tracked": self.tracked, "tracking_sha256": self.tracking[0] if self.tracking else None,
            "prior": entry.before if entry else local,
            "supplied": entry.supplied if entry else identity(self.supplied),
            "installed": entry.installed if entry else None, "local": local, "proposed": proposed,
            "comparison": comparison(entry.installed, local, proposed) if entry else "no recorded base",
            "recovery": recovery,
            "transition": entry.phase if entry and entry.phase in PAIR_PHASES else None,
            "removal": removal_hold or self.removal(),
        }
        if self.key == "codex":
            description["registration"] = self._registration(description["prior"], removal_hold)
        return description

    def _registration(self, before: dict | None, removal_hold: str) -> dict:
        """Separate the original settings from the proposed or recorded registration."""
        prior_owner = "project" if before else None
        if not self.record and not before and (self.action == "unknown" or self.tracked):
            prior_owner = "unresolved"
        manager = None
        if self.record:
            if self.record.target == self.target and self.record.source == self.source:
                manager = self.record.owner
        elif not self.reason:
            manager = "project" if self.project else "graphvon"
        after_apply = None
        if not self.reason and not removal_hold:
            if manager == "project":
                after_apply = "retain project content"
            elif manager == "graphvon" and (not self.tracked or (self.tracking and self.tracking[1])):
                after_apply = "restore" if before else "delete"
        return {
            "prior_owner": prior_owner, "manager": manager,
            "after_apply": after_apply, "restore": before if manager == "graphvon" else None,
        }

    def removal(self) -> str:
        record = self.record
        if not record:
            return "unmanaged"
        if record.target != self.target or record.source != self.source:
            return "resolve mapping"
        if self.action == "unknown":
            return "retain local change"
        outcome = record.outcome(self.local)
        if outcome == "unconfirmed ownership":
            return "reconcile ownership"
        if self.key == "license" and outcome != "pending installation":
            if (self.reason or record.phase != "installed" or self.local != self.proposed
                    or record.supplied != identity(self.supplied)):
                return "retain local change"
            return "retain Graphvon notice"
        if record.owner == "project":
            return "retain project content"
        if self.key == "codex" and self.tracked and not (self.tracking and self.tracking[1]):
            return "reconcile tracked registration"
        if (self.tracking and self.tracking[1] and not self.reason
                and record.phase == "installed" and record.before is None
                and self.local == self.supplied and record.supplied == record.installed
                and outcome == "installed"):
            return "hand off to project"
        if outcome == "local change" or (self.tracked and record.before is None):
            return "retain local change"
        if outcome in ("pending installation", "removed"):
            return "reconcile"
        return "restore" if record.before else "delete"

    def intent(self, bundle: Bundle) -> Entry:
        if self.record:
            return self.record
        owner = "project" if self.project else "graphvon"
        return Entry(
            self.target, owner, self.source, bundle.version, bundle.revision, bundle.sha,
            self.choice, self.dependencies, prior(self.local, owner), self.supplied.identity(),
            self.proposed.identity(), identity(self.local) if self.project else None,
            "installed" if self.project else "installing",
            prior_stamp=None if self.project else stamp(self.local),
        )


class SharedSelection:
    """Inspect all registered consumers before changing a default common pair."""

    def __init__(self, checkout: Checkout, local: Journal, bundle: Bundle, runtime: Runtime, python: Path):
        self.checkout = checkout
        self.local = local
        self.pair = SharedPair(checkout.common)
        self.executor, self.binding = runtime.shared_executor(python, checkout.roots)
        self.active = self.pair.selected(local)
        # Remember the basis for this operation before either record disappears.
        # An earlier withdrawal may have released the common pair first.
        profile = local.entries.get("profile")
        self.withdrawal_only = bool(
            not self.pair.entries and profile and profile.phase in ("installed", "removing")
            and profile.outcome(read(checkout.profile)) in ("installed", "pending removal", "removed")
            and not GIT_MODULES <= bundle.providers(self.executor).keys()
        )
        self.inventory = self.inspect(bundle, withdrawing=self.withdrawal_only)
        # Every registered route now names the default common slots. Bind
        # their parent once, including absence, on journals that track it.
        observe_hooks = getattr(self.pair, "observe_private_hooks", None)
        if observe_hooks is not None:
            observe_hooks()
        if self.pair.phase in PAIR_PHASES and not self.active:
            raise Refusal("Another checkout has an unfinished Git transition. Recover it there first.")

    def _inspect_tree(self, root: Path, bundle: Bundle):
        checkout, pair = self.checkout, self.pair
        here = root == checkout.root
        tree = Checkout.discover(root, registrations=checkout.roots)
        if (tree.common != checkout.common or tree.configured or (here and tree != checkout)
                or (root == checkout.roots[0]) != (tree.git_dir == checkout.common)
                or tree.slots != {name: checkout.common / "hooks" / name for name in EVENTS}):
            raise Refusal("Worktree membership or Git route changed. Resolve all default slots first.")
        local = self.local if here else Journal(root, tree.git_dir)
        identity = [checkout_identity(root, tree.git_dir), None if here else local.binding]
        profile = local.entries.get("profile")
        if pair.selected(local):
            if not here:
                # This pass checks membership, the executor and both effective
                # slots for the group. Check this consumer's exact local inputs
                # without rediscovering the whole group through check_setup.
                provider = _git_provider()
                selected = _json(read(tree.profile))
                provider.validate_profile(selected, root)
                handlers = {event: {"path": str(tree.slots[event]), "sha256": entry.installed["sha256"]}
                            for event, entry in pair.entries.items()}
                if (pair.phase != "installed" or selected["handlers"] != handlers
                        or selected.get("shared_git") != self.binding
                        or selected.get("shared_executor") != self.executor.locations()
                        or provider.check_materials(root, selected, None)):
                    raise Refusal("Restore the selected neighbor's Git setup before changing the pair.")
            return tree.git_dir, identity, pair.dependency(local)
        if profile or read(tree.profile) is not None:
            # Only the issuing checkout can resume between profile and membership writes.
            if (not here or not profile or profile.dependencies.get("shared_git") != self.binding
                    or profile.owner != "graphvon" or profile.target != "graphvon/adoption/profile.json"):
                raise Refusal("Resolve the existing or incomplete Git profile in its checkout first.")
        return tree.git_dir, identity, {}

    def inspect(self, bundle: Bundle, *, withdrawing: bool = False) -> str:
        pair, checkout = self.pair, self.checkout
        pair.check_current()
        self.local.check_current()
        # A verified exit can reach empty slots with an older executor.
        # Creating a pair still requires the selected release's providers.
        exiting = withdrawing and (self.active or self.withdrawal_only)
        if (self.executor.git_identity() != self.binding
                or (not pair.entries and not exiting and not GIT_MODULES <= bundle.providers(self.executor).keys())):
            raise Refusal("Shared Git executor changed or incompatible. Keep the original release.")
        for event, entry in pair.entries.items():
            supplied = bundle.source(entry.source)
            if (entry.choice != self.binding or entry.version != self.executor.version
                    or entry.supplied != identity(supplied)
                    or entry.installed != identity(_git_hook(event, supplied, self.executor.python, shared=True))):
                raise Refusal("Different shared executor or release. Keep the working Git pair.")
        pair.check_slots()
        roots = Checkout.registrations(checkout.root)
        if (roots != checkout.roots or checkout.root not in roots or len(set(roots)) != len(roots)
                or roots[0] / ".git" != checkout.common):
            raise Refusal("Verify current worktree membership and the main .git directory. Plan again.")
        inventory = []
        seen = set()
        members = {}
        # Bound outstanding reads as well as worker count. Preserve Git's
        # order in the plan and finish all readers before a writer proceeds.
        width = min(8, len(roots))
        with ThreadPoolExecutor(max_workers=width) as readers:
            for start in range(0, len(roots), width):
                batch = [readers.submit(self._inspect_tree, root, bundle) for root in roots[start:start + width]]
                for task in batch:
                    directory, observation, dependencies = task.result()
                    if directory in seen:
                        raise Refusal("Two registered roots resolve to the same Git directory.")
                    seen.add(directory)
                    inventory.append(observation)
                    members.update(dependencies)
        if members != pair.members or Checkout.registrations(checkout.root) != roots:
            raise Refusal("A selected worktree is missing or replaced. Restore it before changing the pair.")
        if self.executor.git_identity() != self.binding:
            raise Refusal("Shared executor changed during worktree inspection. Restore it before retry.")
        pair.check_current()
        self.local.check_current()
        pair.check_slots()
        return content_digest(inventory)

    def check(self, bundle: Bundle, *, withdrawing: bool = False) -> None:
        if self.inspect(bundle, withdrawing=withdrawing) != self.inventory:
            raise Refusal("Worktree or neighbor binding changed. Review a fresh plan.")

def _validate_executor_profile(executor: Runtime, profile: File, method: File) -> None:
    """Check the effective executor's profile and method readers without a Git event."""
    script = """
from pathlib import Path
import sys
sys.path.append(sys.argv[1])
from graphvon.contracts import parse_json
from graphvon import git_docs
from graphvon.method import parse_method
request = parse_json(sys.stdin.read())
profile = request["profile"]
git_docs.validate_profile(profile, Path(profile["root"]))
if "pre_action" in profile:
    git_docs.validate_pre_action(profile["pre_action"])
parse_method(request["method"])
"""
    inputs = canonical_json({"profile": _json(profile), "method": method.data.decode("utf-8")}).encode()
    try:
        subprocess.run([executor.python, "-I", "-B", "-S", "-X", "pycache_prefix=/dev/null",
                        "-c", script, str(executor.package.parent)], input=inputs,
                       capture_output=True, check=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as error:
        raise Refusal("The selected Git executor cannot validate this profile or method. "
                      "Preserve the bindings and reconcile its release.") from error


class Plan:
    """A read-only inventory. The order is also the installation order."""

    def __init__(self, root: Path, folder: Path, runtime: Runtime,
                 profile: Path | None = None, method: str | None = None,
                 codex_settings: Path | None = None, *, shared_python: Path | None = None,
                 client_bundle: Path | None = None, client_runtime: Runtime | None = None):
        self.checkout = Checkout.discover(root)
        self.runtime = runtime
        self.bundle = Bundle(folder)
        if (client_bundle is None) != (client_runtime is None):
            raise Refusal("Select both the retained client bundle and its verified runtime.")
        self._client_bundle = Bundle(client_bundle) if client_bundle is not None else None
        self._client_runtime = client_runtime
        self._client_providers = (self._client_bundle.providers(client_runtime) if client_runtime else None)
        self._validated_executor = None
        self.profile, self.method = profile, method
        self.codex_settings = codex_settings
        self.client = None
        self.selection = s = Selection.load(profile, method)
        self.journal = self._read_journal()
        self.same_release = all(
            (entry.release, entry.revision, entry.version)
            == (self.component_bundle(key).sha, self.component_bundle(key).revision,
                self.component_bundle(key).version)
            for key, entry in self.journal.entries.items()
        )
        self._observe_private_hooks(self.journal)
        self.providers = self.bundle.providers(runtime)
        self.compatible = CORE <= self.providers.keys()
        self.items: dict[str, Item] = {}
        self.procedure = {}
        self.records = {}
        self.git_problem = ""
        self.shared: SharedSelection | None = None
        self.shared_problem = ""
        self._shared_requested = shared_python is not None
        self.tracked = self.checkout.tracked([s.method, *s.templates.values(), *s.skills.values(), CODEX, NOTICE])
        self._prepare(self._item("license", NOTICE, "LICENSE"))
        self._prepare(self._item("method", s.method, BASE))
        for key, target in sorted(s.templates.items()):
            self._prepare(self._item("template:" + key, target, TEMPLATES.get(key, target)))
        for key, target in sorted(s.skills.items()):
            self._prepare(self._item("skill:" + key, target, SKILLS.get(key, target), ("method",)))
        if s.needs_profile:
            try:
                profile_entry = self.journal.entries.get("profile")
                if shared_python is not None:
                    if set(s.handlers) != set(EVENTS) or any(s.handlers.values()):
                        raise Refusal("Shared installation requires two supplied handlers. Preserve existing slots.")
                    if (not GIT_MODULES <= self.providers.keys()
                            or getattr(_git_provider(), "SHARED_GIT_VERSION", None) != 1):
                        raise Refusal("Use a matching installation with shared Git support.")
                    self.shared = self._shared_selection(shared_python)
                elif ((profile_entry and "shared_git" in profile_entry.dependencies)
                      or read(self.checkout.common / SharedPair.state) is not None):
                    raise Refusal("Use the recorded --shared-python and obtain the shared owner's approval.")
                elif self.checkout.shared and self.journal.has_local_launcher():
                    raise Refusal("Earlier checkout-local Git handler now reaches linked worktrees. Keep its "
                                  "interpreter and restore the original layout before withdrawal.")
            except Refusal as error:
                self.shared_problem = str(error)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                self.shared_problem = "Cannot verify the shared Git installation, worktrees or executor."
            self.git_problem = self.shared_problem
            hooks = [self._item(event, "hooks/" + event, "integrations/git/" + event, ("profile",))
                     for event in EVENTS if event in s.handlers]
            for hook in hooks:
                self._prepare(hook, finish=False)
            requires = ("method", *("template:" + k for k in sorted(s.templates)))
            # The supplied Git pair shares a single, validated profile prerequisite.
            if not s.handlers or not all(s.handlers.values()):
                requires += ("license",)
            profile_item = self._item("profile", "graphvon/adoption/profile.json", "manifest.json", requires)
            if not GIT_MODULES <= self.providers.keys():
                missing = ", ".join(sorted(GIT_MODULES - self.providers.keys()))
                for item in [profile_item, *hooks]:
                    item.hold("Missing or stale Git dependencies: " + missing, "blocked")
            else:
                if all(h.proposed for h in hooks) and self.items["method"].proposed:
                    profile_item.proposed = self._projection(hooks)
                    profile_item.supplied = read(folder / "manifest.json")
                try:
                    provider = self._check_git_profile(profile_item)
                    if (len(hooks) == len(EVENTS) and not any(s.handlers.values())
                            and getattr(provider, "ADOPTION_TRANSITION_VERSION", None) != 1):
                        for hook in hooks:
                            hook.hold("Git provider lacks the paired transition interface.", "unsupported")
                except Refusal as error:
                    self.git_problem = str(error)
                    for item in [profile_item, *hooks]:
                        item.hold(self.git_problem, "blocked")
            if any(h.reason or not h.proposed for h in hooks):
                profile_item.hold("Resolve the selected Git bindings with the hook owner.", "blocked")
            self._finish(profile_item)
            for hook in hooks:
                self._finish(hook)
        if s.codex:
            dependencies = ("profile", *(event for event in EVENTS if event in s.handlers))
            self._prepare(self._item("codex", CODEX, "integrations/codex/hooks.json", dependencies))
        if "license" not in self.journal.entries and not any(
            "license" in item.requires for item in self.items.values()
        ):
            del self.items["license"]
        self.unmapped = sorted(self.journal.entries.keys() - self.items.keys())
        self.snapshot = self._snapshot()
        self.plan_id = content_digest(["apply", self.snapshot])
        self.removal_id = content_digest(["remove", self.snapshot])

    def _read_journal(self) -> Journal:
        return Journal(self.checkout.root, self.checkout.git_dir)

    def component_bundle(self, key: str) -> Bundle:
        return self._client_bundle if key == "codex" and self._client_bundle else self.bundle

    def component_runtime(self, key: str) -> Runtime:
        return self._client_runtime if key == "codex" and self._client_runtime else self.runtime

    def component_providers(self, key: str) -> dict[str, str]:
        return self._client_providers if key == "codex" and self._client_providers is not None else self.providers

    def _shared_selection(self, shared_python: Path) -> SharedSelection:
        return SharedSelection(self.checkout, self.journal, self.bundle, self.runtime, shared_python)

    def _item(self, key: str, target: str, source: str, requires: tuple[str, ...] = ()) -> Item:
        path = self.checkout.destination(key, target)
        journal = self.shared.pair if self.shared and key in EVENTS else self.journal
        item = Item(key, target, source, path, journal.entries.get(key), requires,
                    project_digest=self.selection.project_roles.get(key))
        try:
            inspect_destination(path, self.journal.location(path))
            item.local = read(path)
            if key not in (*EVENTS, "profile"):
                item.tracked = target in self.tracked
                if (item.tracked and item.local and item.record and item.record.owner == "graphvon"
                        and (key == "method" or key.startswith(("skill:", "template:")))):
                    item.tracking = self.checkout.tracking(target, item.local)
                if (key == "codex" and item.tracked and item.record
                        and item.record.owner == "graphvon" and item.record.before is not None):
                    # Restore a local extension only if Git still records the prior project file.
                    item.tracking = self.checkout.tracking(target, item.record.previous())
                if Path(target).parts[0] == "LICENSE" and item.local is None:
                    item.hold("The project license path is reserved. Choose another destination.")
                item.directories = [str(p.relative_to(self.checkout.root)) for p in missing_parents(path)]
                if path in self.checkout.slots.values() or (self.profile and self.profile == path):
                    item.hold("Destination overlaps an existing binding or selection.")
                if item.tracked and item.local is None:
                    item.hold("Preserving a local deletion. Reconcile the index and working file.")
            if item.record and (item.record.target != target or item.record.source != source):
                item.hold("Destination mapping changed. Resolve the previous binding first.")
            if item.record is None and item.local is not None and key == "profile":
                item.hold("Occupied profile without ownership evidence. Ask the checkout owner.")
        except StorageError as exc:
            item.hold(str(exc), "unknown")
        except (OSError, Refusal):
            item.hold("Unresolved destination. Check permissions, file type and links.", "unknown")
        return item

    def _retained_material(self, item: Item) -> bool:
        """Recognize a project role already confirmed by this release's journal."""
        entry = item.record
        if (not item.key.startswith(("template:", "skill:")) or entry is None
                or self.journal.legacy or entry.owner != "project" or entry.phase != "installed"):
            return False
        bundle = self.component_bundle(item.key)
        return ((entry.target, entry.source) == (item.target, item.source)
                and (entry.version, entry.revision, entry.release) == (bundle.version, bundle.revision, bundle.sha)
                and entry.supplied == identity(item.supplied)
                and entry.outcome(item.local) == "installed")

    def _prepare(self, item: Item, *, finish: bool = True) -> None:
        key, s = item.key, self.selection
        project = item.record is None or item.record.owner == "project"
        try:
            if item.project_digest is not None:
                if not project:
                    raise Refusal("Release the supplied binding before selecting a project role.")
                item.project = True
            item.supplied = item.read_source(self.component_bundle(key))
            if item.project_digest is not None and not same_file(item.local, item.supplied):
                raise Refusal("Project material changed during inspection. Review a fresh plan.")
            item.proposed = item.supplied
            if key in EVENTS:
                binding = s.handlers[key]
                if self.shared_problem:
                    raise Refusal(self.shared_problem)
                if self.shared:
                    item.proposed = _git_hook(key, item.supplied, self.shared.executor.python, shared=True)
                elif binding is not None:
                    if (not project or item.local is None or digest(item.local.data) != binding["sha256"]
                            or not os.access(item.path, os.X_OK)):
                        raise Refusal("The hook owner's reviewed equivalent is absent, changed or inactive.")
                    item.project, item.proposed = True, item.local
                else:
                    item.proposed = _git_hook(key, item.supplied, self.runtime.python)
                    if (self.checkout.configured or self.checkout.shared
                            or item.path != self.checkout.git_dir / item.target):
                        item.hold("Configured or shared Git hooks. Ask the hook owner for a binding.", "unsupported")
                    elif item.local and project:
                        item.hold("Occupied Git slot. Ask its owner for a verified equivalent.")
            elif key == "codex":
                missing = _required(key, item.supplied) - self.component_providers(key).keys()
                if missing:
                    raise Refusal("Missing or stale client dependencies: " + ", ".join(sorted(missing)))
                if any(self.items[name].reason for name in item.requires):
                    reason = "Resolve the Git setup before selecting the client check."
                    roles = self._method_roles(CODEX, s)
                    if roles:
                        reason += f" Preserve {CODEX} for method input {roles} and preview again."
                    raise Refusal(reason)
                previous = item.local if project else item.record.previous()
                self.client, path, item.proposed = _select_client(
                    self.codex_settings, self.checkout.root, previous,
                    self.items["profile"].proposed, self.items["method"].proposed, item.supplied,
                    self.component_runtime(key).python,
                )
                if self.client["action"] == "reuse":
                    if not project:
                        raise Refusal("Reconcile the installed client registration before changing owners.")
                    item.project, item.path, item.directories = True, path, []
                    item.local = item.proposed
                else:
                    self._check_registration_change(item, s)
                    if previous is not None and not item.reason:
                        if item.tracked and not item.record:
                            item.tracking = self.checkout.tracking(item.target, previous)
                        item.check_extension_tracking(item.tracking)
                        item.action = "extend registration"
            elif item.local is not None and project:
                if (key == "method" or item.target in s.reuse or _static_copy(item.local, item.supplied)
                        or self._retained_material(item)):
                    item.project, item.proposed = True, item.local
                else:
                    item.hold("Occupied project file. Review and explicitly map a local equivalent.")
            if key == "method":
                if item.local is None and s.method != METHOD:
                    raise Refusal("Selected project method is missing. Restore its source.")
                if "method.py" not in self.providers:
                    raise Refusal("The selected method provider is unavailable or stale.")
                self.procedure = _procedure(item.local or item.proposed, s, self.checkout.root,
                                            _static_copy(item.local or item.proposed, item.supplied))
                for role, path in s.records.items():
                    record = read(self.checkout.root / path)
                    if record is None:
                        raise Refusal("Restore the selected local decisions or startup record.")
                    self.records[role] = {"path": path, **record.identity()}
            if item.project:
                item.action = "reuse"
        except Refusal as error:
            item.hold(str(error))
        except (OSError, ValueError, ImportError):
            item.hold("Check the source format, version and access with its owner.", "unknown")
        if (not item.project and key not in (*EVENTS, "license")
                and (item.record is not None or item.local is None or key == "codex")):
            item.requires += ("license",)
        if finish:
            self._finish(item)

    def _projection(self, hooks: list[Item]) -> File:
        s = self.selection
        data = {
            "version": 1, "root": str(self.checkout.root), "method": s.method,
            "method_sha256": digest(self.items["method"].proposed.data),
            "templates": s.templates, "documents": s.documents, "message": s.message,
            "handlers": {h.key: {"path": str(h.path), "sha256": digest(h.proposed.data)}
                         for h in hooks},
            "skills": s.skills, "sources": s.sources, "records": self.records,
        }
        if self.shared:
            data["shared_git"] = self.shared.binding
            data["shared_executor"] = self.shared.executor.locations()
        if set(s.handlers) != set(EVENTS) or s.project_templates:
            data.update(version=2, selected_events=sorted(s.handlers), project_templates=s.project_templates)
        if s.pre_action is not None:
            data["pre_action"] = s.pre_action
        return File((canonical_json(data) + "\n").encode(), 0o600)

    def _bind(self, item: Item, *, recorded: bool = False) -> None:
        """Derive a choice from projected prerequisites or their installed bases."""
        self.items[item.key] = item
        record = item.record
        for name in item.requires:
            dep = self.items[name]
            if dep.reason:
                item.hold("Resolve prerequisite " + name + " first.", "blocked")
            base = dep.record.installed if recorded and dep.record else identity(dep.proposed)
            item.dependencies[name] = content_digest([dep.choice, base])
        if item.key == "method" and (not record or record.dependencies.keys() - item.requires):
            # Retain the bound paths across selection changes. Earlier entries
            # with only installation prerequisites keep their original choice.
            item.dependencies.update({role: content_digest(path)
                                      for role, path in self.selection.method_inputs().items()})
        if self.shared and item.key == "profile":
            item.dependencies["shared_git"] = self.shared.binding
        choice = [item.key, str(item.path), item.project, item.dependencies]
        if item.project_digest is not None:
            choice.append(item.project_digest)
        if item.key == "profile" and (set(self.selection.handlers) != set(EVENTS)
                                      or self.selection.project_templates):
            choice.append(identity(item.proposed))
        if item.key == "method":
            choice.extend([self.records, self.selection.scope, self.selection.sources])
        if item.key in (*EVENTS, "codex", "profile"):
            try:
                required = _required(item.key, item.supplied)
            except Refusal as error:
                item.hold(str(error))
                required = _required(item.key)
            provider = [self.component_runtime(item.key).python,
                        {k: self.component_providers(item.key).get(k) for k in required}]
            if self.shared and item.key == "profile":
                provider = [self.shared.binding]
            if item.key == "codex" and self.client:
                # The preview binds every input. The installed choice binds
                # the selected group, even when a neighbor comes or goes.
                binding = {k: self.client[k] for k in ("action", "source", "definition_sha256")}
                if record:
                    # Earlier records included the full inventory. Recognize
                    # only an exact reconstruction, without rewriting the record.
                    earlier = {k: self.client[k] for k in ("action", "source", "inputs_sha256")}
                    if record.choice == content_digest([*choice, earlier, *provider]):
                        binding = earlier
                choice.append(binding)
            choice.extend(provider)
            if set(self.procedure.get("held", ())).intersection({item.key, "profile"}):
                item.hold("The project method holds this operation. Ask the rule owner.", "blocked")
        item.choice = content_digest(choice)

    def _finish(self, item: Item) -> None:
        self._bind(item)
        record = item.record
        if record:
            item.bind_shared_hook(self.shared)
            outcome = record.outcome(item.local)
            if outcome == "unconfirmed ownership":
                item.hold("Cannot confirm the current file instance. Preserve it and reconcile with its owner.")
            elif outcome == "local change":
                item.hold("Local change retained. Reconcile it with the recorded base.")
            elif record.phase in ("removing", "retiring"):
                item.hold("Finish removal before applying another setup.")
            elif ((record.release != self.component_bundle(item.key).sha and not (self.shared and item.key in EVENTS))
                  or not item.matches_choice()):
                item.hold("Release, provider or choice changed. Compare only and resolve with its owner.")
            elif not item.reason:
                item.action = ("unchanged" if record.phase == "installed" else
                               "resume" if outcome == "pending installation" else "reconcile")
                if (self.shared and item.key in EVENTS and not self.shared.active
                        and record.phase == "installed"):
                    item.action = "select"
        else:
            item.bind_shared_hook(self.shared)
        if self.journal.legacy:
            item.hold("Legacy recovery record. Compare only and reconcile with the checkout owner.", "unsupported")
        if not self.same_release:
            item.hold("Comparison only. The checkout contains a different release.", "unsupported")
        if not self.compatible:
            item.hold("Comparison only. Use the matching installed release to apply.", "unsupported")

    def _method_roles(self, target: str, selection: Selection) -> str:
        roles = {role for role, path in selection.method_inputs().items() if path == target}
        method = self.journal.entries.get("method")
        if method:
            binding = content_digest(target)
            roles.update(role for role, value in method.dependencies.items() if value == binding)
        return ", ".join(sorted(roles))

    def _check_registration_change(self, item: Item, selection: Selection) -> None:
        if item.local != item.proposed and item.path == self.checkout.root / CODEX:
            roles = self._method_roles(CODEX, selection)
            if roles:
                raise Refusal(f"Codex registration would change {CODEX}, used for method input {roles}. "
                              'Select a separate input or defer registration with "codex":false and preview again.')

    def _removal_hold(self, item: Item, selection: Selection) -> str:
        if ("method" not in self.journal.entries or item.key == "method"
                or item.path != self.checkout.root / item.target
                or item.removal() not in ("delete", "restore")):
            return ""
        roles = self._method_roles(item.target, selection)
        if not roles:
            return ""
        return (f"Retain for method input {roles}. "
                f"{item.removal().capitalize()} only after retiring the method binding.")

    def _consumers(self, item: Item, selection: Selection) -> tuple[list[str], str]:
        """Only retained bindings count, including ones outside this selection."""
        names = {key for key, entry in self.journal.entries.items() if item.key in entry.dependencies}
        hold = self._removal_hold(item, selection)
        if hold:
            names.add("method")
        if item.removal() in ("delete", "restore"):
            # A later selection can reuse the same file under a different
            # key. Its recorded destination survives remapping and omission.
            users = sorted(key for key, entry in self.journal.entries.items()
                           if key != item.key and self.checkout.destination(key, entry.target) == item.path)
            if users:
                names.update(users)
                hold = (hold + " Retain this destination for " + canonical_json(users)
                        + ". Withdraw those bindings with their original mapping first.").strip()
        return sorted(names), hold

    def _consumer_hold(self, item: Item, selection: Selection) -> str:
        consumers, hold = self._consumers(item, selection)
        if not consumers:
            return ""
        reason = f"Resolve dependent bindings {canonical_json(consumers)} first."
        return f"{hold} {reason}" if hold else reason

    def _registration_unresolved(self, item: Item) -> bool:
        return (item.key == "codex" and item.record is not None
                and (self.client is None or not item.matches_choice()))

    def _removing_pair(self) -> bool:
        # A narrower request cannot release the other recorded slot.
        entries = self.shared.pair.entries if self.shared else self.journal.entries
        return all(key in entries and entries[key].owner == "graphvon" for key in EVENTS)

    def _removal_order(self) -> list[str]:
        # Defer destructive changes to method inputs until after retirement.
        # A failed retirement leaves the live entry in place for each recheck.
        return sorted(reversed(self.items), key=lambda key: (
            key == "license", bool(self._removal_hold(self.items[key], self.selection))
        ))

    def _describe(self, item: Item) -> dict:
        consumers, hold = self._consumers(item, self.selection)
        description = item.describe(hold)
        together = []
        if item.key in EVENTS and self._removing_pair():
            together = [key for key in EVENTS if key != item.key]
        effect = item.removal()
        if self._registration_unresolved(item) and effect in ("delete", "restore", "reconcile", "retain project content"):
            description["removal"] = hold or "resolve registration"
            effect = None
        if (self.journal.legacy or not self.same_release or not self.compatible
                or effect not in ("delete", "restore", "reconcile", "hand off to project",
                                  "retain project content", "retain Graphvon notice")):
            effect = None
        if together and not set(together) <= self.items.keys():
            description["removal"] = "restore the recorded Git pair selection"
            effect = None
        if item.key in GIT_GROUP and self.shared_problem:
            description["removal"] = "resolve shared Git binding"
            effect = None
        elif item.key in GIT_GROUP and self.shared:
            together = [key for key in GIT_GROUP if key != item.key]
            if item.key in EVENTS:
                if not self.shared.active:
                    description["removal"] = "no local selection"
                    effect = None
                elif len(self.shared.pair.members) > 2:
                    effect = description["removal"] = "withdraw selection and retain shared pair"
        description["withdrawal"] = {
            "consumers": consumers, "together": together, "effect": effect,
            "standalone": effect is not None and not consumers and not together,
        }
        return description

    def _observe_private_hooks(self, journal: Journal) -> None:
        checkout = self.checkout
        if (not checkout.configured and not checkout.shared
                and all(checkout.slots[event] == checkout.git_dir / "hooks" / event for event in EVENTS)):
            journal.observe_private_hooks()

    def _readback(self) -> Journal:
        journal = Journal(self.checkout.root, self.checkout.git_dir)
        self._observe_private_hooks(journal)
        return journal

    def _cleanup(self, locked: int, blocked: dict) -> dict:
        def recheck():
            if (Checkout.discover(self.checkout.root) != self.checkout
                    or Selection.load(self.profile, self.method) != self.selection):
                raise Refusal("Git binding or selection changed. Plan again before cleanup.")
            self._current_bundle()
            inspect_destination(self.journal.path, "Git recovery record state.json", journal=True)

        try:
            return self.journal.prune(locked, recheck)
        except Refusal as error:
            blocked["directories"] = str(error)
        except (OSError, ValueError, subprocess.SubprocessError):
            blocked["directories"] = (
                "Cleanup uncertain. Have the checkout owner check access, remaining names "
                "and recovery data before a fresh removal preview."
            )
        return {}

    def _retained(self, journal: Journal, *, notice: Item | None = None) -> dict:
        retained = journal.retained()
        retained["Release inputs"] = {
            "owner": "release operator",
            "manifest_bytes": _size(self.bundle.folder / "manifest.json"),
            "wheel_bytes": _size(self.bundle.folder / self.bundle.wheel),
            "reason": "The selected bundle and original archive may be needed for verification and recovery.",
            "next": "Keep until all installations and recovery obligations for this release are settled.",
        }
        retained["Selected environment"] = {
            "owner": "environment operator", "bytes": None,
            "reason": "The checkout lock cannot exclude users of the interpreter, dependencies or caches.",
            "next": "Prevent new use and verify other worktrees, inherited hooks, optional clients and "
                    "running sessions have finished. Leave third-party caches with their owners.",
        }
        if self._client_bundle:
            retained["Retained client installation"] = {
                "owner": "client operator", "bytes": None,
                "reason": "The client uses a separately selected release and interpreter.",
                "next": "Keep its bundle and environment through verification, withdrawal and all active sessions.",
            }
        if self.checkout.shared or self.checkout.configured:
            retained["Git hook locations"] = {
                "owner": "Git hook owner",
                "reason": "Shared or configured hooks can serve other checkouts.",
                "next": "Preserve the directory and registrations until the owner verifies all consumers.",
            }
        if self.profile:
            retained["Selection"] = {
                "owner": "project", "bytes": _size(self.profile),
                "reason": "Original mappings are needed for retry and withdrawal.",
                "next": "Keep until all recorded bindings have been reconciled.",
            }
        if self.codex_settings and self.selection.codex:
            retained["Client inventory"] = {
                "owner": "client operator", "bytes": _size(self.codex_settings),
                "reason": "Reviewed settings may include independent checks and shared registrations.",
                "next": "Keep private through restoration. Verify all active scopes before retiring any check.",
            }
        # Preview shares the item's observation. After a change, the file
        # may still be present even though its journal claim was released.
        path = self.checkout.root / NOTICE
        if notice is not None:
            local = notice.local
            unreadable = local is None and notice.action == "unknown"
        else:
            try:
                inspect_destination(path, journal.location(path))
                local = read(path)
                unreadable = False
            except (OSError, Refusal):
                local, unreadable = None, True
        if local is not None or unreadable:
            owner, recovery = _ownership(journal.entries.get("license"), local, unreadable=unreadable)
            uncertain = owner == "unresolved" or recovery == "local change"
            retained["Project " + NOTICE] = {
                "owner": owner, "bytes": len(local.data) if local is not None else _size(path),
                "recovery": recovery,
                "reason": "Retained or distributed material may require the notice.",
                "next": ("Preserve the notice and reconcile the file and journal with the checkout owner."
                         if uncertain else
                         "Check the notice against the release and keep it with all applicable copies."),
            }
        return retained

    def _snapshot(self) -> dict:
        retained = self._retained(self.journal, notice=self.items.get("license"))
        effects = ["private per-checkout recovery records", "parent directories listed with each item"]
        effects.append("After the last withdrawal, remove verified empty installation directories "
                       "with --coordinated. Keep shared tools, release inputs and environments for their owners.")
        if "license" in self.items:
            effects.append(f"Keep {NOTICE} with Graphvon material, including after removal.")
        shared = None
        if self.shared:
            pair = self.shared.pair
            effects.append("Common Git pair and recovery record. Confirm --shared-owner and --coordinated.")
            if hasattr(pair, "cleanup_pending"):
                effects.append("Last withdrawal can remove verified empty common recovery and hook directories.")
            else:
                effects.append("Keep common directories. This installation cannot verify their creation.")
            shared = {"executor_sha256": self.shared.binding, "worktrees_sha256": self.shared.inventory,
                      "recovery_sha256": pair.binding, "phase": pair.phase,
                      "cleanup_pending": not pair.entries and getattr(pair, "cleanup_pending", False),
                      "selections": len(pair.members) // 2, "selected_here": self.shared.active}
            if getattr(self.shared, "withdrawal_only", False):
                shared["withdrawal_only"] = True
                effects.append("Only removal of the original shared selection is available. "
                               "A new pair needs an executor from the selected release.")
        snapshot = {
            "checkout_id": content_digest([str(self.checkout.root), str(self.checkout.git_dir)]),
            "version": self.bundle.version, "revision": self.bundle.revision,
            "release_sha256": self.bundle.sha, "installed_version": self.runtime.version,
            "matching_installation": self.compatible,
            "recovery_sha256": self.journal.binding, "legacy_record": self.journal.legacy,
            "retained": retained,
            "coordination": "Pause other writers. Confirm replacement and removal with --coordinated.",
            "same_release": self.same_release,
            "configured_hooks": self.checkout.configured, "shared_hooks": self.checkout.shared,
            "shared_pair": shared,
            "method": self.procedure, "records": self.records, "unmapped": self.unmapped,
            "client": self.client,
            "items": {key: self._describe(item) for key, item in self.items.items()},
            "removal_order": [key for key in self._removal_order() if self.items[key].record],
            "effects": effects,
            "startup": [
                "Review the selected project method, outstanding decisions and applicable template.",
                "Verify the selected project skills and invoke them explicitly in a fresh session.",
                "Have the client operator check the effective hook and trust separately.",
                "Check real Git and patch outcomes. File presence leaves execution unconfirmed.",
            ],
        }
        if self._client_bundle:
            client = self._client_bundle
            snapshot["client_release"] = {"version": client.version, "revision": client.revision,
                                          "manifest": client.sha, "installed_version": self._client_runtime.version}
        return snapshot

    def preview(self) -> dict:
        return {**self.snapshot, "plan_id": self.plan_id, "removal_id": self.removal_id}

    def revalidate(self) -> str:
        """Reobserve an actionable preview without rebuilding its projections.

        Return the same approval ID or refuse. This is read-only and does not
        replace change()'s locks and checks at each mutation boundary. A used
        or blocked plan requires a new Plan; verify() after change likewise
        needs a fresh inventory of the resulting installation.
        """
        def require(condition):
            if not condition:
                raise Refusal("Missing or stale plan. Preview again before approving a change.")

        require(self.compatible and self.same_release and not self.journal.legacy and not self.unmapped
                and not any(item.reason for item in self.items.values()))
        require(self.journal.binding == self.snapshot["recovery_sha256"])
        require(Selection.load(self.profile, self.method) == self.selection)
        require(Checkout.discover(self.checkout.root) == self.checkout)
        self.journal.check_current()
        current = self._current_bundle()
        require(current.providers(self.runtime) == self.providers)
        client_source = current
        if self.component_bundle("codex") is not self.bundle:
            client_source = self._current_component("codex")
            require(client_source.providers(self.component_runtime("codex")) == self.component_providers("codex"))
        if self.shared:
            self.shared.check(current)
        s = self.selection
        require(self.checkout.tracked([s.method, *s.templates.values(), *s.skills.values(), CODEX, NOTICE])
                == self.tracked)
        for key, item in self.items.items():
            inspect_destination(item.path, self.journal.location(item.path))
            require(same_file(read(item.path), item.local))
            supplied = (read(current.folder / "manifest.json") if key == "profile" else
                        item.read_source(client_source if key == "codex" else current))
            require(supplied == item.supplied)
            if key not in (*EVENTS, "profile"):
                directories = ([str(p.relative_to(self.checkout.root)) for p in missing_parents(item.path)]
                               if item.path.is_relative_to(self.checkout.root) else [])
                require(directories == item.directories)
            if item.tracking:
                previous = (item.record.previous() if key == "codex" and item.record
                            and item.record.before is not None else item.local)
                require(self.checkout.tracking(item.target, previous) == item.tracking)
        method = self.items["method"]
        require(_procedure(method.proposed, s, self.checkout.root, _static_copy(method.proposed, method.supplied))
                == self.procedure)
        for record in self.records.values():
            require(identity(read(self.checkout.root / record["path"]))
                    == {"sha256": record["sha256"], "mode": record["mode"]})
        if "profile" in self.items:
            self._check_git_profile(self.items["profile"], executor_observed=bool(self.shared))
        if "codex" in self.items:
            item = self.items["codex"]
            previous = (item.record.previous() if item.record and item.record.owner == "graphvon"
                        else read(self.checkout.root / CODEX))
            decision, target, proposed = _select_client(
                self.codex_settings, self.checkout.root, previous, self.items["profile"].proposed,
                method.proposed, item.supplied, self.component_runtime("codex").python,
            )
            require((decision, target, proposed) == (self.client, item.path, item.proposed))
        require(self._snapshot() == self.snapshot)
        return self.plan_id

    def _current_bundle(self) -> Bundle:
        current = Bundle(self.bundle.folder)
        if current.sha != self.bundle.sha:
            raise Refusal("The release changed. Plan again.")
        return current

    def _current_component(self, key: str) -> Bundle:
        selected = self.component_bundle(key)
        if selected is self.bundle:
            return self._current_bundle()
        current = Bundle(selected.folder)
        if current.sha != selected.sha:
            raise Refusal("The retained client release changed. Preserve it and preview again.")
        return current

    def _prerequisites(self, item: Item) -> dict[str, Item]:
        dependencies = {}
        pending = list(item.requires)
        while pending:
            name = pending.pop()
            if name not in dependencies:
                dependencies[name] = self.items[name]
                pending.extend(self.items[name].requires)
        return dependencies

    def _check_retained_notice(self, current: Bundle) -> None:
        notice = self.items["license"]
        if (not same_file(read(notice.path), notice.local) or notice.local != notice.proposed
                or current.check_notices() != notice.supplied):
            raise Refusal("The Graphvon notice changed. Check the release and project copy.")

    def _guard(self, item: Item, removing: bool, approved: set[str]) -> None:
        """Repeat the live checks even after recording intent and on resume."""
        checkout = self.checkout
        selection = Selection.load(self.profile, self.method)
        if removing:
            hold = self._consumer_hold(item, selection)
            if hold:
                raise Refusal(hold)
            if self._registration_unresolved(item):
                raise Refusal(item.reason or "Resolve the recorded Codex registration before removal.")
        elif item.key == "codex":
            self._check_registration_change(item, selection)
        group_check = self.shared and item.key in (*GIT_GROUP, "codex")
        if selection != self.selection or (not group_check and Checkout.discover(checkout.root) != checkout):
            raise Refusal("Git binding or selection changed. Plan again.")
        current = self._current_bundle()
        client_source = (self._current_component("codex") if item.key == "codex"
                         and self.component_bundle("codex") is not self.bundle else current)
        if group_check:
            # The group inspection includes fresh discovery of this checkout.
            self.shared.check(current, withdrawing=removing)
        if not same_file(read(item.path), item.local):
            raise Refusal("The destination changed. Inspect the local edit.")
        if item.key not in (*EVENTS, "profile"):
            if (item.target in checkout.tracked([item.target])) != item.tracked:
                raise Refusal("Git ownership changed. Check the index and plan again.")
        if item.key == "codex" and item.tracking:
            previous = item.record.previous() if item.record else item.local
            current_tracking = checkout.tracking(item.target, previous)
            if not removing:
                item.check_extension_tracking(current_tracking)
            if current_tracking != item.tracking:
                raise Refusal("Tracked registration changed. Check the project binding and plan again.")
        # Withdrawal of a client binding still depends on the reviewed
        # selection and all active settings, including after recording intent.
        if removing and item.key != "codex":
            effect = item.removal()
            if effect == "hand off to project" and checkout.tracking(item.target, item.local) != item.tracking:
                raise Refusal("Tracked content changed. Review the index and plan again.")
            if effect in ("hand off to project", "retain Graphvon notice"):
                notice = self.items["license"]
                entry = self.journal.entries.get("license")
                if not entry or entry.phase != "installed" or notice.removal() != "retain Graphvon notice":
                    raise Refusal("Reconcile the Graphvon notice before handing off project files.")
                self._check_retained_notice(current)
            if self.shared and item.key in EVENTS:
                for name in EVENTS:
                    peer = self.items[name]
                    hold = self._consumer_hold(peer, selection)
                    if hold or not same_file(read(peer.path), peer.local):
                        raise Refusal(hold or "Shared Git slot changed. Preserve the pair and plan again.")
                self.journal.check_profile()
                return
            if item.key in EVENTS and item.record.owner == "graphvon":
                if checkout.configured or checkout.shared or item.path != checkout.git_dir / item.target:
                    raise Refusal("Git binding changed. Reconcile with the hook owner before removal.")
                self.journal.check_profile()
            if (item.key in EVENTS and effect == "delete"
                    and item.record.phase not in PAIR_PHASES):
                for event in EVENTS:
                    other = self.journal.entries.get(event)
                    if event == item.key or not other or other.owner == "project":
                        continue
                    peer = self.items.get(event)
                    if (peer is None or event not in approved or peer.removal() not in ("delete", "reconcile")
                            or not same_file(read(peer.path), peer.local)):
                        raise Refusal("Resolve the remaining Git consumer and remove the pair together.")
            return

        relevant = self._prerequisites(item)
        for name, dep in relevant.items():
            journal = self.shared.pair if self.shared and name in EVENTS else self.journal
            entry = journal.entries.get(name)
            local = read(dep.path)
            if (not entry or entry.phase != "installed" or dep.reason
                    or not same_file(local, dep.local) or entry.outcome(local) != "installed"
                    or local != dep.proposed or entry.installed != identity(dep.proposed)
                    or entry.choice != dep.choice):
                raise Refusal("Missing, changed or unapproved prerequisite " + name + ".")
        relevant[item.key] = item
        if item.key in (*EVENTS, "profile"):
            for event in self.selection.handlers:
                peer = self.items[event]
                installed = (self.shared.pair if self.shared else self.journal).entries.get(event)
                ready = installed is not None and installed.phase == "installed"
                if peer.reason or (not ready and event not in approved):
                    raise Refusal("All selected Git bindings must be available and approved.")
                if not same_file(read(peer.path), peer.local) or (ready and peer.local != peer.proposed):
                    raise Refusal("Git slot changed. Reconcile with the hook owner.")
                relevant[event] = peer
        for name, component in relevant.items():
            source = client_source if name == "codex" else current
            if name != "profile" and component.read_source(source) != component.supplied:
                raise Refusal("Supplier changed. Check the selected release.")
        source = client_source if item.key == "codex" else current
        live = source.providers(self.component_runtime(item.key))
        if any(name not in live or live[name] != self.component_providers(item.key).get(name)
               for name in _required(item.key, item.supplied)):
            raise Refusal("A required installed dependency changed. Verify the release before retry.")
        if "profile" in relevant:
            self._check_git_profile(self.items["profile"], executor_observed=bool(group_check))
        if "method" in relevant:
            s = self.selection
            method = self.items["method"]
            if (_procedure(method.proposed, s, checkout.root, _static_copy(method.proposed, method.supplied))
                    != self.procedure):
                raise Refusal("Provider or applicable rule changed. Review the selection.")
            for record in self.records.values():
                if identity(read(checkout.root / record["path"])) != {
                    "sha256": record["sha256"], "mode": record["mode"]
                }:
                    raise Refusal("A local decision or startup record changed.")
        if item.key in EVENTS:
            from .git_docs import read_profile

            if read_profile(checkout.root) != _json(self.items["profile"].proposed):
                raise Refusal("Effective documentation profile changed.")
        elif item.key == "codex":
            from .git_docs import check_setup

            if check_setup(checkout.root):
                raise Refusal("Git setup is incomplete. Verify its effective bindings first.")
            previous = (item.record.previous() if item.record and item.record.owner == "graphvon"
                        else read(checkout.root / CODEX))
            decision, target, proposed = _select_client(
                self.codex_settings, checkout.root, previous,
                self.items["profile"].proposed, self.items["method"].proposed, item.supplied,
                self.component_runtime(item.key).python,
            )
            if decision != self.client or target != item.path or proposed != item.proposed:
                raise Refusal("Codex settings or review changed. Check applicable scopes and plan again.")

    def _check_git_profile(self, item: Item, *, executor_observed: bool = False):
        if self.git_problem:
            raise Refusal(self.git_problem)
        provider = _git_provider()
        if item.proposed is not None:
            try:
                provider.validate_profile(_json(item.proposed), self.checkout.root)
                if self.shared or (self._client_runtime and self._client_runtime != self.runtime):
                    executor = self.shared.executor if self.shared else self.runtime
                    method = self.items["method"].proposed
                    binding = getattr(self.shared, "binding", None)
                    observed = (binding, executor, item.proposed, method) if binding else None
                    if not executor_observed or observed is None or observed != self._validated_executor:
                        _validate_executor_profile(executor, item.proposed, method)
                        self._validated_executor = observed
            except ValueError as error:
                raise Refusal(str(error)) from error
        return provider

    def _operate(self, item: Item, removing: bool, approved: set[str]) -> str:
        def recheck():
            self._guard(item, removing, approved)

        if removing:
            if not item.record:
                if ((item.key == "profile" and (item.local or item.action == "unknown"))
                        or (item.key in EVENTS and item.local and not item.project
                            and item.local == item.proposed)):
                    raise Refusal("Missing ownership record. Ask the binding owner to reconcile it.")
                return "unmanaged"
            if item.action == "unknown":
                raise Refusal(item.reason)
            if item.record.release != self.component_bundle(item.key).sha:
                raise Refusal("Cannot establish the original binding. Check the release and destination.")
            effect = item.removal()
            if effect == "reconcile ownership":
                raise Refusal("Unconfirmed file instance. Retain it and reconcile with its owner.")
            if effect == "reconcile tracked registration":
                raise Refusal("Git records a different registration. Reconcile it with the Codex hook owner.")
            if effect in ("resolve mapping", "retain local change"):
                raise Refusal("Local change or different mapping retained for its owner.")
            if (item.record.owner == "graphvon"
                    and effect in ("hand off to project", "retain Graphvon notice")):
                self.journal.relinquish(item.key, item.path, recheck)
            else:
                self.journal.remove(item.key, item.path, recheck)
            return effect
        if item.reason:
            raise Refusal(item.reason)
        if item.action == "unchanged":
            recheck()
            if item.local != item.proposed:
                raise Refusal("The installed item changed. Plan again.")
            if item.key == "license" or "license" in self._prerequisites(item):
                self._check_retained_notice(self._current_bundle())
            return item.action
        entry = self.journal.entries.get(item.key) or item.intent(self.component_bundle(item.key))
        item.local = self.journal.install(item.key, item.path, entry, item.proposed, recheck)
        return "reused" if item.project else "applied"

    def _pair(self, removing: bool, approved: set[str], results: dict, blocked: dict) -> None:
        """Switch only the two supplied native handlers. Reused slots stay independent."""
        if not set(EVENTS) <= approved:
            raise Refusal("Approve the Git pair together.")
        hooks = [self.items[key] for key in EVENTS]
        records = [hook.record for hook in hooks]
        if any(records) and not all(records):
            raise Refusal("Incomplete ownership evidence. Resolve both Git slots with their owner.")
        transitioning = all(entry and entry.phase in PAIR_PHASES for entry in records)
        if any(hook.removal() == "reconcile ownership" or hook.action == "unknown" for hook in hooks):
            raise Refusal("Unconfirmed Git slot. Preserve both handlers and reconcile with their owner.")
        if not removing:
            if any(hook.reason for hook in hooks):
                raise Refusal("Resolve both Git prerequisites before activation.")
            if any(records) and not transitioning:
                raise Refusal("Check the existing Git pair before activation.")
        for hook in hooks:
            self._guard(hook, removing, approved)
        if not transitioning or (removing and records[0].phase == "preparing"):
            entries = {hook.key: hook.intent(self.bundle) for hook in hooks}
            self.journal.begin_pair(entries, removing=removing)
        for hook in reversed(hooks) if removing else hooks:
            if removing and hook.removal() == "retain local change":
                blocked[hook.key] = "Changed Git slot retained. Reconcile with its owner."
                continue
            results[hook.key] = self._operate(hook, removing, approved)
            if removing:
                hook.local = None
        if not any(key in blocked for key in EVENTS):
            if not removing:
                from .git_docs import check_setup

                if check_setup(self.checkout.root):
                    raise Refusal("The Git pair requires verification before confirmation.")
            self.journal.finish_pair(removing=removing)

    def _check_shared_withdrawal(self, approved: set[str]) -> None:
        """Check the complete Git selection before releasing any client."""
        profile = self.items["profile"]
        if Selection.load(self.profile, self.method) != self.selection:
            raise Refusal("Git selection changed. Review a fresh withdrawal plan.")
        for key in GIT_GROUP:
            item = self.items[key]
            inspect_destination(item.path, self.journal.location(item.path))
            if item.action == "unknown" or not same_file(read(item.path), item.local):
                raise Refusal("Shared Git destination changed. Preserve the selection and plan again.")
            if key in approved:
                consumers, hold = self._consumers(item, self.selection)
                if hold or set(consumers) - (approved & {"codex"}):
                    raise Refusal(hold or "Withdraw the dependent client before releasing shared Git.")
        if profile.record is None:
            if profile.local is not None or self.shared.active or self.shared.withdrawal_only:
                raise Refusal("Missing ownership record. Reconcile the local Git profile.")
            return
        if (profile.record.owner != "graphvon" or profile.removal() not in ("delete", "reconcile")
                or not profile.matches_choice() or profile.record.supplied != identity(profile.supplied)):
            raise Refusal("Restore the original profile, selection and Git slots before withdrawal.")
        self._check_git_profile(profile, executor_observed=True)

    def _shared_group(self, removing: bool, approved: set[str], results: dict) -> None:
        """Publish a profile before joining. Release it only after verified withdrawal."""
        shared = self.shared
        pair = shared.pair
        profile = self.items["profile"]
        hooks = [self.items[key] for key in EVENTS]
        for item in [profile, *hooks]:
            inspect_destination(item.path, self.journal.location(item.path))
        if removing:
            if profile.record is None:
                results.update(dict.fromkeys(GIT_GROUP, "unmanaged"))
                return
            self._guard(profile, True, approved)
        else:
            if profile.reason or any(hook.reason for hook in hooks):
                raise Refusal(profile.reason or "Resolve both shared Git prerequisites before activation.")
            results["profile"] = self._operate(profile, False, approved)

        def check_hooks():
            # Both slots have the same profile prerequisite. The event guard
            # verifies both instances and both sets of consumers in one pass.
            self._guard(hooks[0], removing, approved)

        if removing and not shared.active:
            # Between membership withdrawal and local profile cleanup, or
            # interrupted after creating the profile but before joining.
            results.update(dict.fromkeys(EVENTS, "unmanaged"))
        elif pair.phase == "installed" and (not removing or len(pair.members) > 2):
            check_hooks()
            if removing or not shared.active:
                if not removing:
                    self._check_activation()
                pair.update_selection(self.journal, removing=removing)
                action = "withdraw selection and retain shared pair" if removing else "selected"
            else:
                action = "unchanged"
            results.update(dict.fromkeys(EVENTS, action))
        else:
            check_hooks()
            if pair.phase != ("retiring" if removing else "preparing"):
                entries = {hook.key: hook.intent(self.bundle) for hook in hooks}
                pair.start(self.journal, entries, removing=removing)
            for hook in reversed(hooks) if removing else hooks:
                if removing:
                    pair.remove(hook.key, hook.path, check_hooks)
                    hook.local = None
                    results[hook.key] = "delete"
                else:
                    hook.local = pair.install(hook.key, hook.path, pair.entries[hook.key],
                                              hook.proposed, check_hooks)
                    results[hook.key] = "applied"
            check_hooks()
            if not removing:
                self._check_activation()
            pair.confirm(self.journal, removing=removing)

        shared.check(self._current_bundle(), withdrawing=removing)
        if pair.selected(self.journal) == removing:
            raise Refusal("Unconfirmed shared Git membership. Verify recovery before retry.")
        if removing:
            results["profile"] = self._operate(profile, True, approved)
        elif _git_provider().check_setup(self.checkout.root):
            raise Refusal("Verify the selected checkout and shared Git pair before continuing.")

    def _check_activation(self) -> None:
        provider = _git_provider()
        root = self.checkout.root
        if provider._setup(root, provider.read_profile(root), None):
            raise Refusal("Restore the selected method, templates and Git handlers before activation.")

    def change(self, operation: str, plan_id: str, only: list[str] | None = None, *,
               coordinated: bool = False, shared_owner: bool = False) -> dict:
        common = self.checkout.common
        with writer(common) if common != self.checkout.git_dir else nullcontext() as common_locked:
            result = self._change_local(operation, plan_id, only, coordinated, shared_owner, common_locked)
            if "shared_directories" in result["results"]:
                directories = result["results"].pop("shared_directories")
                result.setdefault("retained", {}).update(directories)
                result["retained"].pop("Git hook locations", None)
            if (self.shared and operation == "remove" and not result["blocked"]
                    and "profile" in result["results"]):
                # Report the final journal readback, including any successful
                # pruning. Do not reopen a path after releasing its writer.
                result["worktree_exit"] = {"local_record": self.journal.recorded,
                                           "remaining_bindings": sorted(self.journal.entries)}
                if self.journal.recorded:
                    result["next"] = ("Keep this checkout in place. Review a fresh removal plan and hand "
                                      "off or withdraw remaining bindings before moving it.")
            return result

    def _check_shared_exit(self) -> None:
        self.shared.check(self._current_bundle(), withdrawing=True)
        self.journal.check_current()
        if self.shared.pair.selected(self.journal) or read(self.checkout.profile) is not None:
            raise Refusal("Unresolved Git selection. Keep this worktree in place.")

    def _cleanup_shared(self, locked: int | None) -> None:
        pair = self.shared.pair
        if pair.entries or not getattr(pair, "cleanup_pending", False):
            return
        if locked is None:
            raise StorageError("Cannot verify the common writer. Keep the directories and plan again.")

        def recheck():
            # The exit scan just verified every registered checkout. Within
            # the same writer window recheck the registration list and the
            # issuing route, without rescanning every neighbor per directory.
            if (Checkout.discover(self.checkout.root) != self.checkout
                    or Selection.load(self.profile, self.method) != self.selection
                    or pair.recorded or pair.entries or "profile" in self.journal.entries
                    or read(self.checkout.profile) is not None):
                raise StorageError("Git binding changed. Preserve common directories and plan again.")
            self._current_bundle()
            self.journal.check_current()
            pair.check_slots()

        pair.prune(locked, recheck)
        recheck()

    def _finish_shared_removal(self, locked: int | None, results: dict, retained: dict) -> None:
        pair = self.shared.pair
        try:
            self._cleanup_shared(locked)
            pair.check_current()
            retained.update(pair.retained_common())
        except (Refusal, OSError, ValueError, subprocess.SubprocessError) as error:
            retained["Common Git directories"] = {
                "owner": "unresolved",
                "reason": "Cleanup or readback failed. Directory ownership and contents need review.",
                "next": "Preserve remaining names. Recheck all worktrees and authorize a fresh shared removal.",
            }
            raise StorageError("Common directory cleanup incomplete. Inspect retained data before retry.") from error
        finally:
            results["shared_directories"] = dict(retained)

    def _change_local(self, operation: str, plan_id: str, only: list[str] | None,
                      coordinated: bool, shared_owner: bool, common_locked: int | None) -> dict:
        if operation not in ("apply", "remove"):
            raise Refusal("Expected apply or remove.")
        removing = operation == "remove"
        if not self.compatible or plan_id != (self.removal_id if removing else self.plan_id):
            raise Refusal("Missing or stale plan. Preview the matching release and review the current ID.")
        approved = set(only) if only is not None else set(self.items)
        if not approved or approved - self.items.keys():
            raise Refusal("Select item keys from the current plan.")
        if self.journal.legacy:
            return {"status": "incomplete", "results": {}, "unmapped": self.unmapped,
                    "retained": self.snapshot["retained"],
                    "blocked": {"journal": "Legacy recovery record. Reconcile ownership before migration."}}
        if not self.same_release:
            return {"status": "incomplete", "results": {}, "unmapped": self.unmapped,
                    "retained": self.snapshot["retained"],
                    "blocked": {"release": "Comparison only. Use the recorded release for this checkout."}}
        results = {}
        blocked = {}
        keys = self._removal_order() if removing else self.items
        # A new selection cannot split the pair owned by a previous installation.
        hooks = [self.items[key] for key in self.selection.handlers]
        if removing:
            pair = self._removing_pair()
        else:
            pair = (len(hooks) == len(EVENTS) and not any(self.selection.handlers.values())
                    and any(hook.action != "unchanged" for hook in hooks))
        processed_pair = False
        needs_window = {
            key for key in approved
            if (self.items[key].removal() in ("delete", "restore") if removing else
                key == "codex" and self.items[key].local and not self.items[key].project
                and not self.items[key].reason and self.items[key].action in ("extend registration", "resume"))
        }
        if pair and needs_window.intersection(EVENTS):
            needs_window.update(EVENTS)
        coordination = "Pause other writers through completion and confirm with --coordinated."
        retained = {}
        with writer(self.checkout.git_dir) as locked:
            inspect_destination(self.journal.path, "Git recovery record state.json", journal=True)
            self.journal.check_current()
            if self._shared_requested or approved.intersection((*GIT_GROUP, "codex")):
                try:
                    if self.shared_problem:
                        raise Refusal(self.shared_problem)
                    if self.shared:
                        if self.shared.withdrawal_only and (not removing or not set(GIT_GROUP) <= approved):
                            raise Refusal("Only withdrawal of the original profile and both Git events is available.")
                        if approved.intersection(GIT_GROUP):
                            if not shared_owner or not coordinated:
                                raise Refusal("Confirm shared authority with --shared-owner and --coordinated.")
                            if not set(GIT_GROUP) <= approved:
                                raise Refusal("Approve profile and the shared Git pair together.")
                        inspect_destination(self.shared.pair.path, "Common Git recovery record", journal=True)
                        current = self._current_bundle()
                        self.shared.check(current, withdrawing=removing)
                        if self.shared.pair.binding != self.snapshot["shared_pair"]["recovery_sha256"]:
                            raise Refusal("Common Git directory changed. Review a fresh plan.")
                        if removing:
                            if current.providers(self.runtime) != self.providers:
                                raise Refusal("The local installation changed. Verify the original release.")
                            self._check_shared_withdrawal(approved)
                        if not self.checkout.shared and approved.intersection(GIT_GROUP):
                            self.shared.pair.coordinate_hooks(self.journal)
                except Refusal as error:
                    return {"status": "incomplete", "results": {}, "unmapped": self.unmapped,
                            "blocked": {"profile": str(error)}}
            if (not removing and approved.intersection((*EVENTS, "profile", "codex"))
                    and GIT_MODULES <= self.providers.keys()):
                try:
                    self._check_git_profile(self.items["profile"], executor_observed=bool(self.shared))
                except Refusal as error:
                    return {"status": "incomplete", "results": {}, "unmapped": self.unmapped,
                            "retained": self.snapshot["retained"],
                            "blocked": {"profile": str(error)}}
            # A full withdrawal may visit other consumers before either
            # hook. Check the pair prerequisite before changing any of them.
            if not self.shared and removing and pair and approved.intersection(EVENTS):
                try:
                    self.journal.check_profile()
                except Refusal as error:
                    return {"status": "incomplete", "results": {}, "unmapped": self.unmapped,
                            "retained": self.snapshot["retained"],
                            "blocked": {"profile": str(error)}}
            for key in keys:
                if key not in approved:
                    continue
                if key in needs_window and not coordinated:
                    hold = self._consumer_hold(self.items[key], self.selection) if removing else ""
                    blocked[key] = f"{hold} {coordination}" if hold else coordination
                    continue
                try:
                    item = self.items[key]
                    inspect_destination(item.path, self.journal.location(item.path))
                    if self.shared and key in GIT_GROUP:
                        if not processed_pair:
                            processed_pair = True
                            self._shared_group(removing, approved, results)
                            if removing:
                                self._check_shared_exit()
                                if not blocked and not self.unmapped:
                                    if self.checkout.common == self.checkout.git_dir:
                                        common_locked = locked
                                    self._finish_shared_removal(common_locked, results, retained)
                    elif pair and key in EVENTS:
                        if not processed_pair:
                            processed_pair = True
                            self._pair(removing, approved, results, blocked)
                    else:
                        results[key] = self._operate(self.items[key], removing, approved)
                except StorageError as error:
                    blocked[key] = str(error)
                    break
                except Refusal as error:
                    blocked[key] = str(error)
                    if self.shared and key in GIT_GROUP:
                        break
                    # Intent may already be durable. Do not let an unconfirmed
                    # in-memory result satisfy another item's prerequisites.
                    self.journal = self._readback()
                except (OSError, ValueError, ImportError, BadZipFile, subprocess.SubprocessError):
                    blocked[key] = "Outcome unknown. Verify the record and destination before retry."
                    break
            if (removing and not self.journal.entries and not self.unmapped
                    and self.journal.cleanup_pending):
                if coordinated and not blocked:
                    retained.update(self._cleanup(locked, blocked))
                elif not coordinated:
                    blocked["directories"] = coordination
            # Even a failed save may have taken effect. Report the durable
            # state, never pending in-memory edits as confirmed bindings.
            try:
                retained.update(self._retained(self._readback()))
            except Refusal as error:
                blocked["journal"] = str(error)
            except OSError:
                blocked["journal"] = "Recovery inspection failed. Preserve the Git directory and check access."
        return {"status": "incomplete" if blocked or self.unmapped else "done",
                "results": results, "blocked": blocked, "unmapped": self.unmapped,
                "retained": retained,
                "next": ("Review retained data and resolve blocked items with their owners before a fresh plan."
                         if blocked or self.unmapped else
                         "Use verify to check bindings. Execution requires separate observation.")}

    def verify(self, observations: Path | None = None) -> dict:
        gaps = {key: item.reason or item.action for key, item in self.items.items()
                if item.action != "unchanged"}
        setup = []
        if self.selection.needs_profile:
            if not GIT_MODULES <= self.providers.keys():
                setup = ["Verify the installed Git provider."]
            else:
                try:
                    setup = _git_provider().check_setup(self.checkout.root)
                except Refusal as error:
                    setup = [str(error)]
        binding = content_digest([self.snapshot, setup])
        calls = {key: [] for key in self.items if key.startswith("skill:") or key in (*EVENTS, "codex")}
        if observations is not None:
            report = _json(read(observations))
            _versioned(report)
            if (set(report) != {"version", "binding", "events"} or report["binding"] != binding
                    or not isinstance(report["events"], list)):
                raise Refusal("Observation belongs to another binding or format. Observe the current setup.")
            for event in report["events"]:
                if (not isinstance(event, dict) or set(event) != {"item", "outcome", "example"}
                        or not isinstance(event["item"], str) or event["item"] not in calls
                        or event["outcome"] not in ("invoked", "allowed", "refused", "skipped")
                        or not isinstance(event["example"], str) or not event["example"].strip()):
                    raise Refusal("Identify the component, observed outcome and concrete example.")
                calls[event["item"]].append({"outcome": event["outcome"],
                                             "example_id": content_digest(event["example"])})
        status = "prepared"
        if gaps or self.unmapped or setup:
            status = "incomplete"
        elif calls and all(events and not any(row["outcome"] == "skipped" for row in events)
                           for events in calls.values()):
            status = "observed examples"
        return {**self.preview(), "binding": binding, "status": status, "gaps": gaps,
                "setup": setup, "execution": {k: v or "unobserved" for k, v in calls.items()},
                "limits": "Operator observations cover only the identified examples. Trust is separate."}


class _OriginalWithdrawal(Plan):
    """Use the maintenance command with the original selection's verified providers."""

    def __init__(self, root: Path, folder: Path, command: Runtime, python: Path,
                 profile: Path, settings: Path | None, shared_python: Path):
        from .transition import DIRECT_041, DIRECT_050, Installation

        kit = Bundle(folder)
        if {DIRECT_041: "0.4.1", DIRECT_050: "0.5.0"}.get(kit.sha) != kit.version:
            raise Refusal("Select the verified original 0.4.1 or 0.5.0 release for shared withdrawal.")
        if not python.is_absolute() or python.name != "python" or python.parent.name != "bin":
            raise Refusal("Select the original installation's absolute bin/python.")
        # Inspect the old installation as data. Only the separately supplied
        # shared executor can run the isolated Git probes.
        packages = tuple((python.parent.parent / "lib").glob("python*/site-packages/graphvon"))
        if len(packages) != 1:
            raise Refusal("Select the original interpreter with one installed Graphvon package.")
        runtime = Runtime(kit.version, packages[0], str(python))
        self._original = Installation(folder, runtime)
        self._command = command
        self._evidence = self._observe(root, profile, settings)
        super().__init__(root, folder, runtime, profile, codex_settings=settings, shared_python=shared_python)
        if self.bundle.sha != kit.sha or not self.same_release or not self.compatible or self.unmapped:
            raise Refusal("Restore the exact original release and selection before shared withdrawal.")
        if not self.shared:
            raise Refusal(self.shared_problem or "Select both original shared Git handlers.")
        # The client is withdrawn first and may already be absent. The
        # remaining local entries must still agree with the original plan.
        if self.items.keys() - {*EVENTS, "codex"} != self.journal.entries.keys() - {"codex"}:
            raise Refusal("Restore the full original selection before shared withdrawal.")
        for key, entry in self.journal.entries.items():
            item = self.items[key]
            if (entry.supplied != identity(item.supplied) or not item.matches_choice()
                    or entry.outcome(item.local) not in ("installed", "pending removal", "removed")
                    or self.snapshot["items"][key]["withdrawal"]["effect"] is None):
                raise Refusal(f"Reconcile the original {key} binding and ownership before withdrawal.")
        self._current_bundle()

    def _read_journal(self) -> Journal:
        journal = super()._read_journal()
        profile = journal.entries.get("profile")
        if (journal.legacy or not profile or profile.owner != "graphvon"
                or profile.target != "graphvon/adoption/profile.json"
                or profile.phase not in ("installed", "removing")
                or not is_digest(profile.dependencies.get("shared_git"))
                or journal.entries.keys() & set(EVENTS)
                or set(self.selection.handlers) != set(EVENTS) or any(self.selection.handlers.values())
                or self.selection.codex and self.codex_settings is None
                or journal.path.lstat().st_uid != os.geteuid()):
            raise Refusal("Supply the original shared selection, owner journal and applicable --codex-settings.")
        return journal

    def _observe(self, root: Path, profile: Path, settings: Path | None) -> dict:
        from .transition import _READERS_04

        observed = self._original.observe(True, materials=True)
        if any((self._original.runtime.package / name).read_bytes()
               != Path(__file__).with_name(name).read_bytes() for name in _READERS_04):
            raise Refusal("Use a maintenance client with matching journal, contract and method readers.")
        files = {profile: read(profile)}
        manifest = self._original.folder / "manifest.json"
        files[manifest] = read(manifest)
        if settings is not None:
            files[settings] = read(settings)
            _, paths = _settings_paths(files[settings], root)
            # The project registration has its own item and can be restored
            # during this operation. Independent sources must remain fixed.
            files.update({path: read(path) for name, path in paths.items() if name != "project"})
        return {"command": self._command.version, "installation": observed,
                "inputs_sha256": content_digest([[str(path), identity(file), stamp(file)]
                                                  for path, file in files.items()])}

    def _snapshot(self) -> dict:
        return {**super()._snapshot(), "original_withdrawal": self._evidence}

    def _current_bundle(self) -> Bundle:
        current = super()._current_bundle()
        if self._observe(self.checkout.root, self.profile, self.codex_settings) != self._evidence:
            raise Refusal("Original installation or inputs changed. Review a fresh withdrawal plan.")
        return current

    def preview(self) -> dict:
        return {**self.snapshot, "removal_id": self.removal_id}

    def change(self, operation: str, plan_id: str, only: list[str] | None = None, *,
               coordinated: bool = False, shared_owner: bool = False) -> dict:
        if operation != "remove" or only is not None or not coordinated or not shared_owner:
            raise Refusal("Approve the full shared withdrawal with --shared-owner and --coordinated.")
        return super().change(operation, plan_id, coordinated=coordinated, shared_owner=shared_owner)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -I -B -m graphvon.adopt", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("operation", choices=("plan", "apply", "verify", "remove", "inspect"))
    parser.add_argument("--bundle", type=Path, metavar="DIR", help="release directory, optional for inspect")
    parser.add_argument("--profile", type=Path, help="selected version 1 JSON file")
    parser.add_argument("--method", help="project-relative method TOML path")
    parser.add_argument("--codex-settings", type=Path, help="private active settings inventory and reviews")
    parser.add_argument("--material-python", type=Path, metavar="PYTHON",
                        help="original material interpreter for shared withdrawal or a retained newer client")
    parser.add_argument("--client-bundle", type=Path, metavar="DIR",
                        help="retained client release matching the currently executing environment")
    parser.add_argument("--plan", help="plan_id for apply or removal_id for remove")
    parser.add_argument("--coordinated", action="store_true",
                        help="confirm other writers are paused through replacement, removal and cleanup")
    parser.add_argument("--shared-python", type=Path, metavar="PYTHON",
                        help="select shared Git checks and probe this trusted independent interpreter")
    parser.add_argument("--shared-owner", action="store_true",
                        help="confirm authority over both common Git slots and the shared recovery record")
    parser.add_argument("--only", action="append", help="one approved item key, repeat for each permitted item")
    parser.add_argument("--observations", type=Path, help="operator observations for verify or inspect")
    args = parser.parse_args(argv)
    if args.operation != "inspect" and args.bundle is None:
        parser.error("--bundle is required except for inspect")
    if args.client_bundle and not args.material_python:
        parser.error("--client-bundle requires --material-python")
    original = args.material_python is not None and args.client_bundle is None
    if original and (args.operation not in ("plan", "remove") or not args.profile or not args.shared_python
                     or args.only or args.method is not None):
        parser.error("Original withdrawal requires plan or full remove with --profile and --shared-python.")
    if original and args.operation == "remove" and not (args.shared_owner and args.coordinated and args.plan):
        parser.error("Original removal requires --plan, --shared-owner and --coordinated.")
    if args.operation == "inspect" and args.material_python:
        parser.error("inspect observes installed bindings without selecting another interpreter")
    if args.operation not in ("apply", "remove") and (args.only or args.plan or args.coordinated):
        parser.error("--only, --plan and --coordinated are for apply or remove")
    if args.operation == "inspect":
        try:
            from .inspection import inspect_checkout

            result = inspect_checkout(Path.cwd(), Runtime.selected(), bundle=args.bundle, profile=args.profile,
                                      method=args.method, codex_settings=args.codex_settings,
                                      observations=args.observations)
            print(canonical_json(result))
            return 1 if result["status"] == "unsettled" else 0
        except Refusal as error:
            reason = str(error)
        except (OSError, ValueError, ImportError, subprocess.SubprocessError, RecursionError):
            reason = "Check the inspecting environment and Git root. Omit unavailable inputs and retry."
        print(canonical_json({"status": "unavailable", "reason": reason}), file=sys.stderr)
        return 2
    if args.operation != "verify" and args.observations:
        parser.error("--observations is for verify")
    if args.shared_owner and (not args.shared_python or args.operation not in ("apply", "remove")):
        parser.error("--shared-owner requires --shared-python and apply or remove")
    try:
        runtime = Runtime.selected()
        profile = args.profile.absolute() if args.profile else None
        settings = args.codex_settings.absolute() if args.codex_settings else None
        if original:
            plan = _OriginalWithdrawal(Path.cwd(), args.bundle.absolute(), runtime, args.material_python,
                                       profile, settings, args.shared_python)
        else:
            client_runtime = runtime if args.client_bundle else None
            if args.material_python:
                runtime = Runtime.probe(args.material_python)
            plan = Plan(Path.cwd(), args.bundle.absolute(), runtime, profile, args.method, settings,
                        shared_python=args.shared_python,
                        client_bundle=args.client_bundle.absolute() if args.client_bundle else None,
                        client_runtime=client_runtime)
        if args.operation == "plan":
            result = plan.preview()
        elif args.operation == "verify":
            result = plan.verify(args.observations.absolute() if args.observations else None)
        else:
            result = plan.change(args.operation, args.plan, args.only, coordinated=args.coordinated,
                                 shared_owner=args.shared_owner)
        print(canonical_json(result))
        return 1 if result.get("status") == "incomplete" else 0
    except Refusal as error:
        reason = str(error)
    except (OSError, ValueError, ImportError, metadata.PackageNotFoundError, BadZipFile,
            subprocess.SubprocessError, RecursionError):
        reason = "Check the selected environment, release files, Git access and recovery record."
    print(canonical_json({"status": "unavailable", "reason": reason}), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
