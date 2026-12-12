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

--profile accepts a version 1 JSON object. Omitted fields select the starter.
For example, {"version":1,"method":"practice/rules.toml",
"templates":{"task":"forms/work.md"},"documents":[{"path":"README.md",
"headings":["Installation"]}],"message":{"subject_required":true,
"required_sections":["Verification"]}} selects a project source and form.
Explicit template and skill maps select just those entries and allow reuse of
reviewed existing files. Select Git events with a handlers object keyed by
event (null for a supplied hook, {"sha256":"..."} for a reviewed equivalent
in its effective slot). Select both Git events or use an empty handlers map
and "codex":false for preparation without checks. The optional scope is a
concrete method scope. Map a project source with e.g. "sources":{"local":
{"path":"handbook.md","revision":"3","sha256":"..."}}. "decisions" and
"startup" name existing project-relative records for the next contributor.
The profile contains data only. Keep it available for retry and removal.

For the client registration use --codex-settings FILE with the complete
applicable settings list, e.g. {"version":1,"settings":{"user":"<absolute
user hooks.json>"},"reviewed":[]}. Name any additional active JSON sources
by scope and absolute path. The project file is read directly. The user path
must match the selected CODEX_HOME (default ~/.codex). Keep this file private.
Each review preserves source, role ("independent" or "equivalent"), profile
(the reviewed technical profile object) and definition (the assessed
PreToolUse group object). Unknown overlap holds only the client registration.

For verify --observations FILE, supply {"version":1,"binding":"...",
"events":[{"item":"pre-commit","outcome":"allowed","example":"..."}]}.
Use the current verify binding and identify a specific observed example.
Outcomes are invoked, allowed, refused or skipped. Operator reports are
scoped to those examples and never grant authority or prove future calls.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from importlib import metadata
from io import BytesIO
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import sysconfig
from zipfile import BadZipFile, ZipFile

from .adoption_state import (
    EVENTS, PAIR_PHASES, Entry, File, Journal, comparison, digest, identity, is_digest, missing_parents,
    prior, read, relative, writer,
)
from .contracts import Refusal, canonical_json, content_digest, parse_json


NOTICE = ".graphvon/GRAPHVON-LICENSE"
PYTHON_NOTICE = "src/graphvon/LICENSE"
METHOD = ".graphvon/method.toml"
BASE = "docs/method/base.toml"
CODEX = ".codex/hooks.json"
# The first direct profile includes lazy imports as well as the modules
# imported at startup. Missing dependencies must not disappear from the
# expected set merely because they are absent from an installation.
CORE = {"__init__.py", "contracts.py", "adopt.py", "adoption_state.py"}
GIT_MODULES = CORE | {"method.py", "git_docs.py", "draft_contracts.py", "issue_contracts.py", "sources.py"}
CLIENT_MODULES = GIT_MODULES | {"ai_docs.py", "hook.py", "installation.py", "patches.py"}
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

    @classmethod
    def discover(cls, root: Path) -> Checkout:
        if os.name != "posix" or any(key in os.environ for key in (
            "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
        )):
            raise Refusal("Use an ordinary POSIX checkout without Git directory overrides.")
        paths = _git(
            root, "rev-parse", "--path-format=absolute", "--show-toplevel",
            "--git-dir", "--git-common-dir", "--git-path", "graphvon/adoption/profile.json",
            "--git-path", "hooks/pre-commit", "--git-path", "hooks/commit-msg",
        ).decode().splitlines()
        if len(paths) != 6 or not all(Path(p).is_absolute() for p in paths):
            raise Refusal("Git did not resolve all checkout locations.")
        top, git_dir, common, profile, pre, msg = map(Path, paths)
        if root != top or profile != git_dir / "graphvon/adoption/profile.json":
            raise Refusal("Run from the exact Git top level with checkout-local state.")
        if missing_parents(git_dir / "graphvon") or (
            git_dir.is_relative_to(root) and git_dir != root / ".git"
        ):
            raise Refusal("Cannot establish a private Git directory.")
        configured = _git(root, "config", "--get", "core.hooksPath", optional=True) is not None
        worktrees = _git(root, "worktree", "list", "--porcelain", "-z")
        shared = git_dir != common or sum(
            line.startswith(b"worktree ") for line in worktrees.split(b"\0")
        ) != 1
        return cls(root, git_dir, profile, dict(zip(EVENTS, (pre, msg))), configured, shared)

    def tracked(self, paths: list[str]) -> set[str]:
        if not paths:
            return set()
        literal = ["--literal-pathspecs"]
        index = _git(self.root, *literal, "ls-files", "-z", "--", *paths)
        head = _git(self.root, "rev-parse", "--verify", "--quiet", "HEAD", optional=True)
        if head:
            index += _git(self.root, *literal, "ls-tree", "-rz", "--name-only", "HEAD", "--", *paths)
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
                    if (path.resolve() == path and path.is_file()
                            and path.read_bytes() == archive.read(name)):
                        providers[module] = content_digest([digest(archive.read(name)), path.stat().st_mode])
        return providers


def _required(key: str) -> set[str]:
    if key == "codex":
        return CLIENT_MODULES
    if key in (*EVENTS, "profile"):
        return GIT_MODULES
    if key == "method" or key.startswith("skill:"):
        return CORE | {"method.py"}
    return CORE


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

    @classmethod
    def load(cls, path: Path | None, method: str | None) -> Selection:
        data = _json(read(path)) if path is not None else {"version": 1}
        _versioned(data)
        if set(data) - {"version", "method", "templates", "skills", "handlers",
                         "documents", "message", "codex", "scope", "sources", "startup", "decisions"}:
            raise Refusal("Unknown selection fields.")
        if method is not None and method != data.get("method", method):
            raise Refusal("Conflicting method sources. Ask the method owner to select one.")
        source = relative(data.get("method", METHOD if method is None else method))
        templates = data.get("templates", {k: ".graphvon/" + v for k, v in TEMPLATES.items()})
        skills = data.get("skills", SKILLS)
        handlers = data.get("handlers", dict.fromkeys(EVENTS))
        if (not isinstance(templates, dict) or templates.keys() - TEMPLATES.keys()
                or not isinstance(skills, dict) or skills.keys() - SKILLS.keys()
                or not isinstance(handlers, dict) or (handlers and handlers.keys() != set(EVENTS))):
            raise Refusal("Unknown selected template, skill or Git event.")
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
        if (not isinstance(documents, list) or type(codex) is not bool or (codex and not handlers)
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
        reuse = frozenset(name for group in ("templates", "skills") for name in data.get(group, {}).values())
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
        return cls(source, templates, skills, handlers, documents, message, codex, reuse,
                   scope, sources, records)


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


def _git_hook(event: str, supplied: File, python: str) -> File:
    args = event + (' "$1"' if event == "commit-msg" else "")
    expected = f"#!/bin/sh\nexec {TOKEN} -I -B -m graphvon.git_docs {args}\n"
    if supplied.data != expected.encode():
        raise Refusal("Unsupported Git provider. Check its event and isolated command.")
    return File(expected.replace(TOKEN, shlex.quote(python)).encode(), 0o755)


def _client(supplied: File, previous: File | None, python: str) -> File:
    """Render only a registration already selected by the client component."""
    definition = _json(supplied)
    command = f"{TOKEN} -I -B -m graphvon.ai_docs"
    try:
        group, = definition["hooks"]["PreToolUse"]
        hook, = group["hooks"]
        if (set(definition) != {"hooks"} or set(definition["hooks"]) != {"PreToolUse"}
                or set(group) != {"matcher", "hooks"} or group["matcher"] != "^apply_patch$"
                or set(hook) - {"type", "command", "timeout"} or hook["type"] != "command"
                or hook["command"] != command or type(hook.get("timeout", 10)) is not int
                or hook.get("timeout", 10) <= 0):
            raise ValueError
        hook["command"] = command.replace(TOKEN, shlex.quote(python))
        if previous is not None:
            original = _json(previous)
            groups = original.setdefault("hooks", {}).setdefault("PreToolUse", [])
            groups.append(group)
            definition = original
    except (AttributeError, ValueError, TypeError, KeyError) as exc:
        raise Refusal("Unsupported client definition. Ask the Codex hook owner to resolve it.") from exc
    return File((canonical_json(definition) + "\n").encode(), previous.mode if previous else 0o600)


def _select_client(path: Path | None, root: Path, previous: File | None,
                   profile: File, method: File) -> tuple[dict, Path]:
    if path is None:
        raise Refusal("Supply the active scopes and reviewed bindings with --codex-settings.")
    from .ai_docs import ReviewedHook, select_check

    inputs = _json(read(path))
    _versioned(inputs)
    settings = inputs.get("settings")
    if (set(inputs) != {"version", "settings", "reviewed"} or not isinstance(settings, dict)
            or "user" not in settings or "project" in settings or not isinstance(inputs["reviewed"], list)):
        raise Refusal("Identify all applicable Codex settings and their reviewed bindings.")
    user = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "hooks.json"
    if settings["user"] != str(user):
        raise Refusal("The user hook location differs from the selected Codex home.")
    paths = {"project": root / CODEX}
    files = {"project": previous}
    for scope, name in settings.items():
        if (not re.fullmatch("[A-Za-z0-9_-]+", scope) or not isinstance(name, str)
                or not Path(name).is_absolute() or Path(name) in paths.values()):
            raise Refusal("Expected distinct absolute paths for the applicable Codex sources.")
        paths[scope] = Path(name)
        files[scope] = read(paths[scope])
        if files[scope] is None and scope != "user":
            raise Refusal("An additional Codex settings source is unavailable.")
    documents = {scope: _json(file) if file else {} for scope, file in files.items()}
    reviews = []
    try:
        for review in inputs["reviewed"]:
            if (not isinstance(review, dict) or set(review) != {"source", "profile", "definition", "role"}
                    or review["source"] not in paths or review["role"] not in ("independent", "equivalent")
                    or not isinstance(review["profile"], dict) or not isinstance(review["definition"], dict)):
                raise ValueError
            # Do not bind yesterday's review to today's definition or profile.
            reviews.append(ReviewedHook(**review))
        decision = select_check(_json(profile), documents, method=method.data, reviewed=reviews)
        if decision.action == "conflict":
            raise Refusal("Resolve Codex PreToolUse overlap with the hook owner. Review the exact bindings.")
        if decision.action not in ("propose", "reuse"):
            raise ValueError
        source = decision.source if decision.action == "reuse" else "project"
        if source not in paths or (decision.action == "reuse" and files[source] is None):
            raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise Refusal("Invalid Codex review or settings. Verify the original profile and definition.") from error
    return {"action": decision.action, "source": source,
            "inputs_sha256": content_digest([inputs, {k: identity(v) for k, v in files.items()}])}, paths[source]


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

    def hold(self, reason: str, action: str = "conflict") -> None:
        if not self.reason:
            self.reason = reason
            self.action = action

    def read_source(self, bundle: Bundle) -> File:
        return bundle.check_notices() if self.key == "license" else bundle.source(self.source)

    def describe(self) -> dict:
        entry = self.record
        local, proposed = identity(self.local), identity(self.proposed)
        return {
            "target": self.target, "source": self.source, "directories": self.directories,
            "choice_sha256": self.choice,
            "owner": entry.owner if entry else ("project" if self.project or self.local else "graphvon"),
            "action": self.action, "reason": self.reason, "requires": list(self.requires),
            "tracked": self.tracked, "tracking_sha256": self.tracking[0] if self.tracking else None,
            "prior": entry.before if entry else local,
            "supplied": entry.supplied if entry else identity(self.supplied),
            "installed": entry.installed if entry else None, "local": local, "proposed": proposed,
            "comparison": comparison(entry.installed, local, proposed) if entry else "no recorded base",
            "recovery": entry.outcome(local) if entry else None,
            "transition": entry.phase if entry and entry.phase in PAIR_PHASES else None,
            "removal": self.removal(),
        }

    def removal(self) -> str:
        record = self.record
        if not record:
            return "unmanaged"
        if record.target != self.target or record.source != self.source:
            return "resolve mapping"
        outcome = record.outcome(identity(self.local))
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
        )


class Plan:
    """A read-only inventory. The order is also the installation order."""

    def __init__(self, root: Path, folder: Path, runtime: Runtime,
                 profile: Path | None = None, method: str | None = None,
                 codex_settings: Path | None = None):
        self.checkout = Checkout.discover(root)
        self.runtime = runtime
        self.bundle = Bundle(folder)
        self.profile, self.method = profile, method
        self.codex_settings = codex_settings
        self.client = None
        self.selection = s = Selection.load(profile, method)
        self.journal = Journal(root, self.checkout.git_dir)
        self.same_release = all(
            (entry.release, entry.revision, entry.version)
            == (self.bundle.sha, self.bundle.revision, self.bundle.version)
            for entry in self.journal.entries.values()
        )
        self.providers = self.bundle.providers(runtime)
        self.compatible = CORE <= self.providers.keys()
        self.items: dict[str, Item] = {}
        self.procedure = {}
        self.records = {}
        self.tracked = self.checkout.tracked([s.method, *s.templates.values(), *s.skills.values(), CODEX, NOTICE])
        self._prepare(self._item("license", NOTICE, "LICENSE"))
        self._prepare(self._item("method", s.method, BASE))
        for key, target in sorted(s.templates.items()):
            self._prepare(self._item("template:" + key, target, TEMPLATES[key]))
        for key, target in sorted(s.skills.items()):
            self._prepare(self._item("skill:" + key, target, SKILLS[key], ("method",)))
        if s.handlers:
            hooks = [self._item(event, "hooks/" + event, "integrations/git/" + event, ("profile",))
                     for event in EVENTS]
            for hook in hooks:
                self._prepare(hook, finish=False)
            requires = ("method", *("template:" + k for k in sorted(s.templates)))
            # The supplied Git pair shares a single, validated profile prerequisite.
            if not all(s.handlers.values()):
                requires += ("license",)
            profile_item = self._item("profile", "graphvon/adoption/profile.json", "manifest.json", requires)
            if any(h.reason or not h.proposed for h in hooks):
                profile_item.hold("Resolve the selected Git bindings with the hook owner.", "blocked")
            elif not any(self.items[key].reason for key in requires):
                profile_item.proposed = self._projection(hooks)
                profile_item.supplied = read(folder / "manifest.json")
            self._finish(profile_item)
            for hook in hooks:
                self._finish(hook)
        if s.codex:
            self._prepare(self._item("codex", CODEX, "integrations/codex/hooks.json", ("profile", *EVENTS)))
        if "license" not in self.journal.entries and not any(
            "license" in item.requires for item in self.items.values()
        ):
            del self.items["license"]
        self.unmapped = sorted(self.journal.entries.keys() - self.items.keys())
        self.snapshot = self._snapshot()
        self.plan_id = content_digest(["apply", self.snapshot])
        self.removal_id = content_digest(["remove", self.snapshot])

    def _item(self, key: str, target: str, source: str, requires: tuple[str, ...] = ()) -> Item:
        path = self.checkout.destination(key, target)
        item = Item(key, target, source, path, self.journal.entries.get(key), requires)
        try:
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
        except (OSError, Refusal):
            item.hold("Unresolved destination. Check permissions, file type and links.", "unknown")
        return item

    def _prepare(self, item: Item, *, finish: bool = True) -> None:
        key, s = item.key, self.selection
        project = item.record is None or item.record.owner == "project"
        try:
            item.supplied = item.read_source(self.bundle)
            item.proposed = item.supplied
            if key in EVENTS:
                binding = s.handlers[key]
                if binding is not None:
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
                if not GIT_MODULES <= self.providers.keys():
                    missing = ", ".join(sorted(GIT_MODULES - self.providers.keys()))
                    item.hold("Missing or stale Git dependencies: " + missing, "blocked")
                elif not any(s.handlers.values()):
                    from . import git_docs

                    if getattr(git_docs, "ADOPTION_TRANSITION_VERSION", None) != 1:
                        item.hold("Git provider lacks the paired transition interface.", "unsupported")
            elif key == "codex":
                missing = CLIENT_MODULES - self.providers.keys()
                if missing:
                    raise Refusal("Missing or stale client dependencies: " + ", ".join(sorted(missing)))
                if any(self.items[name].reason for name in item.requires):
                    raise Refusal("Resolve the Git setup before selecting the client check.")
                previous = item.local if project else item.record.previous()
                self.client, path = _select_client(
                    self.codex_settings, self.checkout.root, previous,
                    self.items["profile"].proposed, self.items["method"].proposed,
                )
                if self.client["action"] == "reuse":
                    if not project:
                        raise Refusal("Reconcile the installed client registration before changing owners.")
                    item.project, item.path, item.directories = True, path, []
                    item.local = item.proposed = read(path)
                else:
                    item.proposed = _client(item.supplied, previous, self.runtime.python)
                    if previous is not None:
                        item.action = "extend registration"
            elif item.local is not None and project:
                if key == "method" or item.target in s.reuse or _static_copy(item.local, item.supplied):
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
        return File((canonical_json(data) + "\n").encode(), 0o600)

    def _finish(self, item: Item) -> None:
        self.items[item.key] = item
        record = item.record
        for name in item.requires:
            dep = self.items[name]
            if dep.reason:
                item.hold("Resolve prerequisite " + name + " first.", "blocked")
            item.dependencies[name] = content_digest([dep.choice, identity(dep.proposed)])
        choice = [item.key, str(item.path), item.project, item.dependencies]
        if item.key == "method":
            choice.extend([self.records, self.selection.scope, self.selection.sources])
        if item.key == "codex":
            choice.append(self.client)
        if item.key in (*EVENTS, "codex", "profile"):
            choice.extend([self.runtime.python, {k: self.providers.get(k) for k in _required(item.key)}])
            if set(self.procedure.get("held", ())).intersection({item.key, "profile"}):
                item.hold("The project method holds this operation. Ask the rule owner.", "blocked")
        item.choice = content_digest(choice)
        if record:
            outcome = record.outcome(identity(item.local))
            if outcome == "local change":
                item.hold("Local change retained. Reconcile it with the recorded base.")
            elif record.phase in ("removing", "retiring"):
                item.hold("Finish removal before applying another setup.")
            elif (record.release != self.bundle.sha or record.installed != identity(item.proposed)
                    or record.choice != item.choice or record.dependencies != item.dependencies):
                item.hold("Release, provider or choice changed. Compare only and resolve with its owner.")
            elif not item.reason:
                item.action = ("unchanged" if record.phase == "installed" else
                               "resume" if outcome == "pending installation" else "reconcile")
        if not self.same_release:
            item.hold("Comparison only. The checkout contains a different release.", "unsupported")
        if not self.compatible:
            item.hold("Comparison only. Use the matching installed release to apply.", "unsupported")

    def _snapshot(self) -> dict:
        effects = ["private per-checkout recovery records", "parent directories listed with each item"]
        if "license" in self.items:
            effects.append(f"Keep {NOTICE} with Graphvon material, including after removal.")
        return {
            "checkout_id": content_digest([str(self.checkout.root), str(self.checkout.git_dir)]),
            "version": self.bundle.version, "revision": self.bundle.revision,
            "release_sha256": self.bundle.sha, "installed_version": self.runtime.version,
            "matching_installation": self.compatible,
            "same_release": self.same_release,
            "configured_hooks": self.checkout.configured, "shared_hooks": self.checkout.shared,
            "method": self.procedure, "records": self.records, "unmapped": self.unmapped,
            "client": self.client,
            "items": {key: item.describe() for key, item in self.items.items()},
            "effects": effects,
            "startup": [
                "Review the selected project method, outstanding decisions and applicable template.",
                "Verify the selected project skills and invoke them explicitly in a fresh session.",
                "Have the client operator check the effective hook and trust separately.",
                "Check real Git and patch outcomes. File presence leaves execution unconfirmed.",
            ],
        }

    def preview(self) -> dict:
        return {**self.snapshot, "plan_id": self.plan_id, "removal_id": self.removal_id}

    def _current_bundle(self) -> Bundle:
        current = Bundle(self.bundle.folder)
        if current.sha != self.bundle.sha:
            raise Refusal("The release changed. Plan again.")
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
        if read(notice.path) != notice.proposed or current.check_notices() != notice.supplied:
            raise Refusal("The Graphvon notice changed. Check the release and project copy.")

    def _guard(self, item: Item, removing: bool, approved: set[str]) -> None:
        """Repeat the live checks even after recording intent and on resume."""
        checkout = self.checkout
        if (Checkout.discover(checkout.root) != checkout
                or Selection.load(self.profile, self.method) != self.selection):
            raise Refusal("Git binding or selection changed. Plan again.")
        current = self._current_bundle()
        if read(item.path) != item.local:
            raise Refusal("The destination changed. Inspect the local edit.")
        if item.key not in (*EVENTS, "profile"):
            if (item.target in checkout.tracked([item.target])) != item.tracked:
                raise Refusal("Git ownership changed. Check the index and plan again.")
        if removing:
            if (item.key == "codex" and item.tracking
                    and checkout.tracking(item.target, item.record.previous()) != item.tracking):
                raise Refusal("Tracked registration changed. Check the project binding and plan again.")
            effect = item.removal()
            if effect == "hand off to project" and checkout.tracking(item.target, item.local) != item.tracking:
                raise Refusal("Tracked content changed. Review the index and plan again.")
            if effect in ("hand off to project", "retain Graphvon notice"):
                notice = self.items["license"]
                entry = self.journal.entries.get("license")
                if not entry or entry.phase != "installed" or notice.removal() != "retain Graphvon notice":
                    raise Refusal("Reconcile the Graphvon notice before handing off project files.")
                self._check_retained_notice(current)
            if item.key in EVENTS and item.record.owner == "graphvon" and (
                checkout.configured or checkout.shared or item.path != checkout.git_dir / item.target
            ):
                raise Refusal("Git binding changed. Reconcile with the hook owner before removal.")
            if (item.key in EVENTS and effect == "delete"
                    and item.record.phase not in PAIR_PHASES):
                for event in EVENTS:
                    other = self.journal.entries.get(event)
                    if event == item.key or not other or other.owner == "project":
                        continue
                    peer = self.items[event]
                    if (event not in approved or peer.removal() not in ("delete", "reconcile")
                            or read(peer.path) != peer.local):
                        raise Refusal("Resolve the remaining Git consumer and remove the pair together.")
            if any(item.key in entry.dependencies for entry in self.journal.entries.values()):
                raise Refusal("A dependent binding remains. Resolve that consumer first.")
            return

        relevant = self._prerequisites(item)
        for name, dep in relevant.items():
            entry = self.journal.entries.get(name)
            if (not entry or entry.phase != "installed" or dep.reason
                    or read(dep.path) != dep.proposed or entry.installed != identity(dep.proposed)
                    or entry.choice != dep.choice):
                raise Refusal("Missing, changed or unapproved prerequisite " + name + ".")
        relevant[item.key] = item
        if item.key in (*EVENTS, "profile"):
            for event in EVENTS:
                peer = self.items[event]
                installed = self.journal.entries.get(event)
                ready = installed is not None and installed.phase == "installed"
                if peer.reason or (not ready and event not in approved):
                    raise Refusal("Both selected Git bindings must be available and approved.")
                if read(peer.path) != (peer.proposed if ready else peer.local):
                    raise Refusal("Git slot changed. Reconcile with the hook owner.")
                relevant[event] = peer
        for name, component in relevant.items():
            if name != "profile" and component.read_source(current) != component.supplied:
                raise Refusal("Supplier changed. Check the selected release.")
        live = current.providers(self.runtime)
        if any(name not in live or live[name] != self.providers.get(name) for name in _required(item.key)):
            raise Refusal("A required installed dependency changed. Verify the release before retry.")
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
            selection, target = _select_client(
                self.codex_settings, checkout.root, previous,
                self.items["profile"].proposed, self.items["method"].proposed,
            )
            if selection != self.client or target != item.path:
                raise Refusal("Codex settings or review changed. Check applicable scopes and plan again.")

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
            if item.record.release != self.bundle.sha or item.action == "unknown":
                raise Refusal("Cannot establish the original binding. Check the release and destination.")
            effect = item.removal()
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
            if read(item.path) != item.proposed:
                raise Refusal("The installed item changed. Plan again.")
            if item.key == "license" or "license" in self._prerequisites(item):
                self._check_retained_notice(self._current_bundle())
            return item.action
        entry = self.journal.entries.get(item.key) or item.intent(self.bundle)
        self.journal.install(item.key, item.path, entry, item.proposed, recheck)
        return "reused" if item.project else "applied"

    def _pair(self, removing: bool, approved: set[str], results: dict, blocked: dict) -> None:
        """Switch only the two supplied native handlers. Reused slots stay independent."""
        hooks = [self.items[key] for key in EVENTS]
        if not set(EVENTS) <= approved:
            raise Refusal("Approve the Git pair together.")
        records = [hook.record for hook in hooks]
        if any(records) and not all(records):
            raise Refusal("Incomplete ownership evidence. Resolve both Git slots with their owner.")
        transitioning = all(entry and entry.phase in PAIR_PHASES for entry in records)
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
            if not removing:
                hook.local = hook.proposed
        if not any(key in blocked for key in EVENTS):
            if not removing:
                from .git_docs import check_setup

                if check_setup(self.checkout.root):
                    raise Refusal("The Git pair requires verification before confirmation.")
            self.journal.finish_pair(removing=removing)

    def change(self, operation: str, plan_id: str, only: list[str] | None = None) -> dict:
        if operation not in ("apply", "remove"):
            raise Refusal("Expected apply or remove.")
        removing = operation == "remove"
        if not self.compatible or plan_id != (self.removal_id if removing else self.plan_id):
            raise Refusal("Missing or stale plan. Preview the matching release and review the current ID.")
        approved = set(only) if only is not None else set(self.items)
        if not approved or approved - self.items.keys():
            raise Refusal("Select item keys from the current plan.")
        if not self.same_release:
            return {"status": "incomplete", "results": {}, "unmapped": self.unmapped,
                    "blocked": {"release": "Comparison only. Use the recorded release for this checkout."}}
        results = {}
        blocked = {}
        keys = reversed(self.items) if removing else iter(self.items)
        # A new selection cannot split the pair owned by a previous installation.
        hooks = [self.items[key] for key in self.selection.handlers]
        if removing:
            pair = bool(hooks) and all(hook.record and hook.record.owner == "graphvon" for hook in hooks)
        else:
            pair = (not any(self.selection.handlers.values())
                    and any(hook.action != "unchanged" for hook in hooks))
        processed_pair = False
        with writer(self.checkout.git_dir):
            self.journal.check_current()
            for key in keys:
                if key not in approved:
                    continue
                try:
                    if pair and key in EVENTS:
                        if not processed_pair:
                            processed_pair = True
                            self._pair(removing, approved, results, blocked)
                    else:
                        results[key] = self._operate(self.items[key], removing, approved)
                except Refusal as error:
                    blocked[key] = str(error)
                    # Intent may already be durable. Do not let an unconfirmed
                    # in-memory result satisfy another item's prerequisites.
                    self.journal = Journal(self.checkout.root, self.checkout.git_dir)
                except (OSError, ValueError, ImportError, BadZipFile, subprocess.SubprocessError):
                    blocked[key] = "Outcome unknown. Verify the record and destination before retry."
                    break
            if removing and not self.journal.entries and not self.unmapped:
                self.journal.prune()
        return {"status": "incomplete" if blocked or self.unmapped else "done",
                "results": results, "blocked": blocked, "unmapped": self.unmapped,
                "next": "Use verify to check bindings. Execution requires separate observation."}

    def verify(self, observations: Path | None = None) -> dict:
        gaps = {key: item.reason or item.action for key, item in self.items.items()
                if item.action != "unchanged"}
        setup = []
        if self.selection.handlers:
            if not GIT_MODULES <= self.providers.keys():
                setup = ["Verify the installed Git provider."]
            else:
                try:
                    from .git_docs import check_setup

                    setup = check_setup(self.checkout.root)
                except ImportError:
                    setup = ["Verify the installed Git dependencies."]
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -I -B -m graphvon.adopt", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("operation", choices=("plan", "apply", "verify", "remove"))
    parser.add_argument("--bundle", type=Path, required=True, metavar="DIR")
    parser.add_argument("--profile", type=Path, help="selected version 1 JSON file")
    parser.add_argument("--method", help="project-relative method TOML path")
    parser.add_argument("--codex-settings", type=Path, help="private active settings inventory and reviews")
    parser.add_argument("--plan", help="plan_id for apply or removal_id for remove")
    parser.add_argument("--only", action="append", help="one approved item key, repeat for each permitted item")
    parser.add_argument("--observations", type=Path, help="per-example operator observations for verify")
    args = parser.parse_args(argv)
    if args.operation not in ("apply", "remove") and (args.only or args.plan):
        parser.error("--only and --plan are for apply or remove")
    if args.operation != "verify" and args.observations:
        parser.error("--observations is for verify")
    try:
        runtime = Runtime.selected()
        plan = Plan(Path.cwd(), args.bundle.absolute(), runtime,
                    args.profile.absolute() if args.profile else None, args.method,
                    args.codex_settings.absolute() if args.codex_settings else None)
        if args.operation == "plan":
            result = plan.preview()
        elif args.operation == "verify":
            result = plan.verify(args.observations.absolute() if args.observations else None)
        else:
            result = plan.change(args.operation, args.plan, args.only)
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
