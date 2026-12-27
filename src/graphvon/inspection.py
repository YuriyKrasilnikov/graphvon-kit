"""Offline checkout inspection. Observe bindings without invoking their executors."""

from __future__ import annotations

from io import BytesIO
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
from zipfile import BadZipFile, ZipFile
import zlib

from .adopt import (
    CODEX, NOTICE, Bundle, Checkout, Runtime, Selection, _json, _required,
    _settings_paths, _versioned,
)
from .adoption_state import (
    EVENTS, PAIR_PHASES, File, Journal, SharedPair, digest, identity, is_digest, missing_parents,
    pending_git_transition, read, relative, stamp,
)
from .contracts import Refusal, content_digest


# A single unavailable input must not hide independent observations.
_UNAVAILABLE = (OSError, Refusal, ValueError, TypeError, KeyError, ImportError,
                RuntimeError, AttributeError, subprocess.SubprocessError)

# PyYAML 6 imports both loader and dumper stacks from its initializer.
# The C extension is optional. Keep the required set independent of which
# files survive in the observed environment.
_YAML_SOURCES = {f"yaml/{name}.py" for name in (
    "__init__", "error", "tokens", "events", "nodes", "loader", "reader",
    "scanner", "parser", "composer", "constructor", "resolver", "dumper",
    "emitter", "serializer", "representer",
)}


def _file(path: Path) -> tuple[dict, File | None]:
    try:
        file = read(path)
    except _UNAVAILABLE:
        return {"path": str(path), "state": "unknown",
                "next": "Check access, file type and links with the owner."}, None
    if file is None:
        return {"path": str(path), "state": "absent"}, None
    return {"path": str(path), "state": "present", **file.identity(), "instance": stamp(file)}, file


def _recovery(checkout: Checkout) -> tuple[dict, Journal | None]:
    path = checkout.git_dir / "graphvon/adoption/state.json"
    info, _ = _file(path)
    try:
        journal = Journal(checkout.root, checkout.git_dir)
    except _UNAVAILABLE:
        info.update(state="unrecognized", next="Preserve the record and files for a compatible reader and owner.")
        return info, None
    info["binding"] = journal.binding
    if journal.legacy:
        info.update(state="legacy", next="Compare only. Reconcile ownership before migration.")
    elif info["state"] == "absent":
        info["next"] = "Check ownership with the checkout owner before changing any existing files."
    elif any(entry.phase != "installed" for entry in journal.entries.values()):
        info.update(state="interrupted", next="Preserve both slots and reconcile the interrupted operation.")
    else:
        info["next"] = "Check each recorded instance and its consumers with the owner."
    return info, journal


def _release(folder: Path | None, releases: set[str]) -> tuple[dict, dict[str, str]]:
    info = {"state": "omitted", "recorded_manifests": sorted(releases),
            "next": "Recover the original bundle by recorded revision and manifest digest."
                    if releases else "Confirm the original release with its owner."}
    if folder is None:
        return info, {}
    info.update(path=str(folder), state="unavailable")
    try:
        bundle = Bundle(folder)
        info.update(version=bundle.version, revision=bundle.revision, manifest_sha256=bundle.sha,
                    matches_record=(releases == {bundle.sha}) if releases else None,
                    wheel=bundle.wheel, wheel_sha256=bundle.files[bundle.wheel]["sha256"])
        # Compare only known source names. Do not load or extract wheel code.
        with ZipFile(BytesIO(bundle.source(bundle.wheel).data)) as wheel:
            names = wheel.namelist()
            if len(names) != len(set(names)):
                raise Refusal("Ambiguous wheel.")
            definition = bundle.source("integrations/codex/hooks.json")
            expected = {"graphvon/" + name for name in _required("codex", definition)}
            expected.add(f"graphvon-{bundle.version}.dist-info/METADATA")
            hashes = {name: digest(wheel.read(name)) for name in expected if name in names}
        info.update(state="wheel read", missing_members=sorted(expected - hashes.keys()))
        if info["matches_record"] and not info["missing_members"]:
            info["next"] = "Check the release origin and compare each executor separately."
        return info, hashes
    except (*_UNAVAILABLE, BadZipFile, EOFError, zlib.error):
        return info, {}


def _module_hash(path: Path) -> str | None:
    # Wheel installations can have hard links into a package cache.
    if missing_parents(path):
        return None
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise Refusal("Unknown provider file type.")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise Refusal("Provider changed.")
        return digest(stream.read())


def _environment_version(config: str) -> str | None:
    """Read the site-packages suffix from agreeing uv or venv declarations."""
    versions, patches = set(), set()
    for line in config.splitlines():
        line = line.strip()
        if not re.match(r"version(?:_info)?\b", line, re.IGNORECASE):
            continue
        match = re.fullmatch(r"version(?:_info)?[ \t]*=[ \t]*(3\.[0-9]+)(?:\.([0-9]+))?", line)
        if not match:
            return None
        versions.add(match[1])
        if match[2] is not None:
            patches.add(match[2])
    if len(versions) != 1 or len(patches) > 1:
        return None
    return versions.pop()


def _provider(python: Path, event: str, hashes: dict[str, str]) -> dict:
    """Recognize a direct Linux virtual environment, retaining the bin path through symlinks."""
    result = {"python": str(python), "availability": "unknown",
              "next": "Verify the interpreter layout and imports with the environment owner."}
    try:
        if ".." in python.parts or missing_parents(python):
            result.update(executable=False, availability="python unavailable",
                          next="Check the original interpreter path with its owner.")
            return result
        result["executable"] = python.is_file() and os.access(python, os.X_OK)
        if not result["executable"]:
            result.update(availability="python unavailable",
                          next="Ask the environment owner to check the bound Python path and execute permission.")
        else:
            info = python.stat()
            result.update(resolved_python=str(python.resolve(strict=True)),
                          instance=content_digest([info.st_dev, info.st_ino, info.st_mode, info.st_ctime_ns]))
        if python.parent.name != "bin":
            return result
        prefix = python.parent.parent
        config, file = _file(prefix / "pyvenv.cfg")
        result["environment"] = config
        if file is None:
            return result
        version = _environment_version(file.data.decode())
        if version is None:
            return result
        site = prefix / "lib" / ("python" + version) / "site-packages"
        result["package"] = str(site / "graphvon")
        if missing_parents(site / "graphvon"):
            if result["executable"]:
                result.update(availability="package unavailable", next="Check the bound environment's site-packages.")
            return result
        sources = {"graphvon/" + name for name in _required(event)}
        metadata = list(site.glob("graphvon-*.dist-info"))
        if len(metadata) == 1:
            result["version"] = metadata[0].name.removeprefix("graphvon-").removesuffix(".dist-info")
            sources.add(metadata[0].name + "/METADATA")
        # These are static prerequisites. No .pth files, module imports or
        # startup code from the inspected environment are evaluated.
        modules = {name: _module_hash(site / name) for name in sources | _YAML_SOURCES}
        result["modules_sha256"] = content_digest(modules)
        result["missing"] = sorted(name for name, value in modules.items() if value is None)
        result["matches_wheel"] = (len(metadata) == 1 and all(
            modules[name] and modules[name] == hashes.get(name) for name in sources
        )) if hashes else None
        if result["executable"]:
            if result["missing"]:
                result.update(availability="missing modules", next="Check the missing files in this environment.")
            elif result["matches_wheel"] is False:
                result.update(availability="provider mismatch", next="Compare this installation with the original wheel.")
            elif len(metadata) == 1:
                result.update(availability="files present", next="Verify imports and observe this executor separately.")
    except _UNAVAILABLE:
        pass
    return result


def _launcher(command: str, event: str, hashes: dict[str, str]) -> dict:
    """Match the complete rendering. Only Git accepts --shared immediately before the event."""
    try:
        args = shlex.split(command)
        shared = False
        if event in ("codex", "Stop"):
            python = args[0]
            module = "graphvon.ai_docs" if event == "codex" else "graphvon.evidence_check stop"
            expected = f"{shlex.quote(python)} -I -B -m {module}"
        else:
            python = args[2]
            tail = ' "$1"' if event == "commit-msg" else ""
            prefix = f"#!/bin/sh\nexec {shlex.quote(python)} -I -B -m graphvon.git_docs "
            expected = f"{prefix}{event}{tail}\n"
            shared = command == f"{prefix}--shared {event}{tail}\n"
        if (command == expected or shared) and Path(python).is_absolute() and "\0" not in python:
            provider = _provider(Path(python), event, hashes)
            if shared:
                provider["shared_launcher"] = True
            return provider
    except (IndexError, ValueError):
        pass
    return {"availability": "unknown", "next": "Ask the handler owner to identify the command and dependencies."}


def _request(path: Path | None, method: str | None) -> tuple[dict, Selection | None]:
    if path is None:
        return {"state": "unspecified", "method": method,
                "next": "Supply the original selection to compare requested items."}, None
    info, _ = _file(path)
    try:
        selection = Selection.load(path, method)
    except _UNAVAILABLE:
        info.update(state="unknown", next="Recover the selection or omit it to inspect installed bindings.")
        return info, None
    info.update(state="specified", handlers=selection.handlers, codex=selection.codex,
                method=selection.method, skills=selection.skills, templates=selection.templates,
                records=selection.records, sources=selection.sources)
    if selection.project_roles:
        info["project_roles"] = selection.project_roles
    if selection.pre_action is not None:
        info["pre_action"] = selection.pre_action
    return info, selection


def _profile(checkout: Checkout, journal: Journal | None) -> tuple[dict, dict | None]:
    info, file = _file(checkout.profile)
    if info["state"] == "absent" and journal and not journal.entries.keys() & {"profile", *EVENTS}:
        info.update(selection="none", next="Confirm whether this checkout should select Git checks.")
        return info, None
    try:
        from .git_docs import validate_profile

        profile = _json(file)
        validate_profile(profile, checkout.root)
        info.update(selection="selected", method=profile["method"], templates=profile["templates"],
                    handlers=profile["handlers"])
        if "pre_action" in profile:
            info["pre_action"] = profile["pre_action"]
        return info, profile
    except _UNAVAILABLE:
        info.update(selection="unknown", next="Preserve the profile and check the selection with its owner.")
        return info, None


def _materials(checkout: Checkout, journal: Journal | None, selection: Selection | None,
               method: str | None, profile: dict | None) -> dict:
    """Keep different requested, recorded and active destinations visible."""
    paths = {"license": NOTICE}
    if journal:
        paths.update({key: entry.target for key, entry in journal.entries.items()
                      if key not in (*EVENTS, "profile", "codex")})
    if profile:
        paths.update(method=profile["method"])
        paths.update({"template:" + key: name for key, name in profile["templates"].items()})
        skills = profile.get("skills")
        if isinstance(skills, dict):
            paths.update({"skill:" + key: name for key, name in skills.items()})
    requested = {}
    if selection:
        requested = {"method": selection.method,
                     **{"template:" + key: name for key, name in selection.templates.items()},
                     **{"skill:" + key: name for key, name in selection.skills.items()}}
    elif method:
        requested["method"] = method
    result = {}
    for key, name in {**requested, **paths}.items():
        try:
            info, _ = _file(checkout.root / relative(name))
        except _UNAVAILABLE:
            info = {"state": "unknown"}
        if key in requested:
            info["requested_path"] = requested[key]
            if selection and key in selection.project_roles:
                info["matches_request"] = (requested[key] == name
                                           and info.get("sha256") == selection.project_roles[key])
                if not info["matches_request"]:
                    info["next"] = "Restore the reviewed project material or reconcile the requested digest."
            if requested[key] != name:
                try:
                    info["requested_file"], _ = _file(checkout.root / relative(requested[key]))
                except Refusal:
                    info["requested_file"] = {"state": "unknown"}
                info["next"] = "Reconcile different destinations with the owner."
        if info["state"] != "present":
            info["next"] = "Check this path against the original scope with the owner."
        result[key] = info
    return result


def _method_input(root: Path, binding: dict) -> dict:
    """Compare only declared facts. A requested record may have just a path."""
    try:
        path = root / relative(binding["path"])
    except _UNAVAILABLE:
        return {"state": "unknown", "comparison": "unknown", "next": "Check the method input path."}
    info, _ = _file(path)
    expected = binding.get("sha256")
    if is_digest(expected):
        info["expected_sha256"] = expected
    if "mode" in binding:
        info["expected_mode"] = binding["mode"]
    if "revision" in binding:
        info["revision"] = binding["revision"]
    comparison = info["state"]
    if comparison == "present" and "sha256" in binding:
        if not is_digest(expected):
            comparison = "unknown"
        elif info["sha256"] != expected or info["mode"] != binding.get("mode", info["mode"]):
            comparison = "changed"
        else:
            comparison = "matches"
    info["comparison"] = comparison
    if comparison not in ("matches", "present"):
        info["next"] = "Reconcile this input with the reviewed version and its owner."
    return info


def _method_inputs(root: Path, profile: dict | None, selection: Selection | None,
                   technical: dict, request: dict) -> dict:
    """Keep the installed profile separate from a possibly different request."""
    installed = {}
    if profile:
        gaps = technical["working_setup_gaps"]
        for group in ("records", "sources"):
            bindings = profile.get(group, {})
            if not isinstance(bindings, dict):
                gaps.append(f"Unknown {group} mapping. Check the profile with its owner.")
                continue
            for key, binding in bindings.items():
                role = f"sources.{key}.path" if group == "sources" else key
                if group == "records" and key not in ("startup", "decisions"):
                    gaps.append("Unknown profile record. Check the profile with its owner.")
                    continue
                if not isinstance(binding, dict) or not is_digest(binding.get("sha256")):
                    installed[role] = {"state": "unknown", "comparison": "unknown",
                                       "next": "Check the recorded path and digest with the method owner."}
                else:
                    installed[role] = _method_input(root, binding)
                info = installed[role]
                if info["comparison"] != "matches":
                    gaps.append(f"{role} ({info.get('path', 'unknown path')}) {info['comparison']}. {info['next']}")
    if selection:
        requested = {key: {"path": path} for key, path in selection.records.items()}
        requested.update({f"sources.{key}.path": binding for key, binding in selection.sources.items()})
        request["inputs"] = {role: _method_input(root, binding) for role, binding in requested.items()}
        if profile:
            for role in sorted(installed.keys() | requested.keys()):
                current = installed.get(role)
                wanted = request["inputs"].get(role)
                if (not current or not wanted or current.get("path") != wanted.get("path")
                        or ("expected_sha256" in wanted and (
                            wanted["expected_sha256"] != current.get("expected_sha256")
                            or wanted.get("revision") != current.get("revision")))):
                    technical["request_differences"].append(role)
    return installed


def _shared_role(checkout: Checkout, profile: dict | None, unselected: bool) -> str:
    """Only a reader with common and local binding evidence can confirm a shared role."""
    try:
        from .git_docs import _shared_profile

        # Omit the event. This is the static binding check, independent of
        # which interpreter is running inspection.
        selected = _shared_profile(checkout.root)
    except _UNAVAILABLE:
        return "unknown"
    if selected is None and unselected:
        return "inactive shared hook"
    if profile is not None and selected == profile:
        return "selected"
    return "unknown"


def _git_event(checkout: Checkout, event: str, profile: dict | None, journal: Journal | None,
               selection: Selection | None, hashes: dict[str, str], unselected: bool) -> dict:
    path = checkout.slots[event]
    info, file = _file(path)
    info.update(requested=event in selection.handlers if selection else None,
                executable=os.access(path, os.X_OK) if file else None, role="unknown",
                next="Check the effective slot with the Git hook owner.")
    if profile and event not in profile["handlers"]:
        info["role"] = "unselected"
    elif profile:
        expected = profile["handlers"][event]
        info["matches_profile"] = expected == {"path": str(path), "sha256": info.get("sha256")}
        info["role"] = "selected" if info["matches_profile"] else "binding mismatch"
    if file is None:
        info["availability"] = info["state"]
        return info
    try:
        command = file.data.decode()
    except UnicodeDecodeError:
        command = ""
    provider = _launcher(command, event, hashes)
    info.update(provider=provider, availability=provider["availability"] if info["executable"] else "not executable")
    if selection and event in selection.handlers:
        spec = selection.handlers[event]
        info["matches_request"] = (spec["sha256"] == info.get("sha256") if spec else "python" in provider)
    if provider.get("shared_launcher"):
        if info["role"] != "binding mismatch":
            info["role"] = _shared_role(checkout, profile, unselected)
        if selection and event in selection.handlers and selection.handlers[event] is None:
            info["matches_request"] = None
    elif "python" in provider and info["executable"]:
        if pending_git_transition(checkout.root, event):
            info["role"] = "inactive during transition"
        elif unselected and checkout.shared and journal:
            from .git_docs import _inherited_hook

            if _inherited_hook(checkout.root, checkout.profile, event):
                info["role"] = "inactive inherited hook"
    if info["role"].startswith("inactive"):
        info["next"] = "Even an inactive response needs the listed executor. Check it with the shared hook owner."
    elif info["role"] == "selected" and info["executable"]:
        info["next"] = provider["next"]
    return info


def _definitions(file: File, scope: str, hashes: dict[str, str]) -> list[dict]:
    definitions = _json(file).get("hooks", {})
    result = []
    for event in ("PreToolUse", "Stop"):
        groups = definitions.get(event, [])
        if not isinstance(groups, list):
            raise Refusal("Invalid groups.")
        for group in groups:
            if not isinstance(group, dict):
                raise Refusal("Invalid group.")
            matcher = group.get("matcher")
            if (event == "PreToolUse" and isinstance(matcher, str) and matcher != "^apply_patch$"
                    and re.fullmatch(r"\^[A-Za-z0-9_]+\$", matcher)):
                continue
            row = {"source": scope, "event": event, "definition_sha256": content_digest(group),
                   "enabled": None, "trusted": None, "availability": "unknown", "ownership": "unknown",
                   "next": "Check overlap and activation with the client operator."}
            hooks = group.get("hooks")
            applicable = matcher == "^apply_patch$" if event == "PreToolUse" else matcher in (None, "")
            if applicable and isinstance(hooks, list) and len(hooks) == 1:
                hook = hooks[0]
                if (isinstance(hook, dict) and hook.get("type") == "command"
                        and isinstance(hook.get("command"), str)):
                    provider = _launcher(hook["command"], "codex" if event == "PreToolUse" else event, hashes)
                    row.update(provider=provider, availability=provider["availability"])
                    row["synchronous"] = hook.get("async", False) is False
            result.append(row)
    return result


def _client(root: Path, path: Path | None, selection: Selection | None, hashes: dict[str, str],
            journal: Journal | None = None) -> dict:
    paths = {"project": root / CODEX}
    result = {"requested": selection.codex if selection else None, "inventory": "omitted",
              "sources": {}, "registrations": [],
              "next": "Check all active scopes and the enabled, trusted definition in the client."}
    if path:
        info, file = _file(path)
        result["inventory"] = info
        try:
            _, paths = _settings_paths(file, root)
        except _UNAVAILABLE:
            info.update(state="unknown", next="Confirm the inventory and selected client home.")
    for scope, location in paths.items():
        info, file = _file(location)
        result["sources"][scope] = info
        if file:
            try:
                rows = _definitions(file, scope, hashes)
                entry = journal.entries.get("codex") if journal and not journal.legacy else None
                if (entry and entry.owner == "graphvon" and scope == "project" and entry.target == CODEX
                        and entry.phase == "installed" and entry.outcome(file) == "installed"):
                    previous = entry.previous()
                    retained = {(row["event"], row["definition_sha256"])
                                for row in _definitions(previous, scope, {})} if previous else set()
                    for row in rows:
                        row["ownership"] = ("project" if (row["event"], row["definition_sha256"]) in retained
                                            else "graphvon")
                result["registrations"].extend(rows)
            except _UNAVAILABLE:
                info.update(state="unknown", next="Preserve these settings for the client owner.")
    if any(row["event"] == "Stop" for row in result["registrations"]):
        names = ("GRAPHVON_COMPLETION_INPUT", "GRAPHVON_COMPLETION_INVENTORY",
                 "GRAPHVON_COMPLETION_INVENTORY_SHA256")
        values = {name: os.environ[name] for name in names if name in os.environ}
        result["completion"] = {
            "configuration": ("unconfigured" if not values else "configured" if all(
                values.get(name, "").strip() for name in names) else "incomplete"),
            "settings_sha256": content_digest(values), "execution": "unobserved",
        }
    return result


def _shared_records(checkout: Checkout, journal: Journal | None) -> dict:
    info, file = _file(checkout.common / SharedPair.state)
    result = {"recovery": info, "records": {}, "selected_here": None}
    if file is None:
        return result
    try:
        pair = SharedPair(checkout.common)
        pair.check_current()
        pair.check_slots()
        info.update(binding=pair.binding, phase=pair.phase, selections=len(pair.members) // 2)
        for event, entry in pair.entries.items():
            path = checkout.common / entry.target
            local, current = _file(path)
            outcome = entry.outcome(current)
            result["records"][event] = {
                "local": local, "recorded_owner": entry.owner, "phase": entry.phase,
                "owner": entry.owner if entry.phase == "installed" and outcome == "installed" else "unknown",
                "outcome": outcome, "version": entry.version, "revision": entry.revision,
                "manifest_sha256": entry.release, "executor_sha256": entry.choice,
            }
        if journal:
            result["selected_here"] = pair.selected(journal)
    except _UNAVAILABLE:
        info.update(state="unrecognized", next="Preserve the common pair and reconcile its consumers.")
    return result


def _project_hook_bound(journal: Journal, profile: dict | None, event: str, path: Path) -> bool:
    """A reused hook's journal target is logical. Its actual slot lives in the bound profile."""
    if not profile or event not in profile["handlers"] or journal.legacy:
        return False
    try:
        journal.check_profile()
    except _UNAVAILABLE:
        return False
    record = journal.entries["profile"]
    entry = journal.entries[event]
    binding = profile["handlers"][event]
    return (entry.dependencies.get("profile") == content_digest([record.choice, record.installed])
            and binding["path"] == str(path) and binding["sha256"] == entry.installed["sha256"])


def _records(checkout: Checkout, journal: Journal | None, profile: dict | None) -> dict:
    if journal is None:
        return {}
    result = {}
    for key, entry in journal.entries.items():
        info = {"target": entry.target, "recorded_owner": entry.owner, "phase": entry.phase,
                "version": entry.version, "revision": entry.revision, "manifest_sha256": entry.release,
                "installed": entry.installed, "outcome": "unknown", "owner": "unknown"}
        # Reused settings can live in any active scope. The journal's
        # project-relative target alone cannot identify the source.
        if not (key == "codex" and entry.owner == "project"):
            path = (checkout.git_dir if key in ("profile", *EVENTS) and entry.owner == "graphvon"
                    else checkout.root) / entry.target
            bound = True
            if key in EVENTS and entry.owner == "project":
                path = checkout.slots[key]
                bound = _project_hook_bound(journal, profile, key, path)
            local, file = _file(path)
            info["local"] = local
            if bound and local["state"] != "unknown":
                info["outcome"] = entry.outcome(file)
                if (info["outcome"] == "installed" and entry.phase == "installed"
                        and not journal.legacy):
                    info["owner"] = entry.owner
        if entry.phase in PAIR_PHASES:
            info["next"] = "Preserve both slots and reconcile the paired transition."
        elif info["owner"] == "unknown":
            info["next"] = "Preserve the file and reconcile ownership and mapping with the owner."
        result[key] = info
    return result


def _snapshot(root: Path, runtime: Runtime, bundle: Path | None, request: Path | None,
              method: str | None, settings: Path | None) -> dict:
    checkout = Checkout.discover(root)
    recovery, journal = _recovery(checkout)
    technical, profile = _profile(checkout, journal)
    records = _records(checkout, journal, profile)
    shared = _shared_records(checkout, journal)
    releases = {row["manifest_sha256"] for row in (*records.values(), *shared["records"].values())}
    release, hashes = _release(bundle, releases)
    requested, selection = _request(request, method)
    materials = _materials(checkout, journal, selection, method, profile)
    events = {key: _git_event(checkout, key, profile, journal, selection, hashes,
                              technical["selection"] == "none") for key in EVENTS}
    for key, event in events.items():
        recorded = records.get(key, {})
        if event.get("provider", {}).get("shared_launcher"):
            recorded = shared["records"].get(key, {})
        bound = recorded.get("local", {}).get("path") == event["path"]
        event["ownership"] = recorded.get("owner", "unknown") if bound else "unknown"
    client = _client(root, settings, selection, hashes, journal)
    if profile:
        from .git_docs import check_setup

        try:
            technical["working_setup_gaps"] = check_setup(root)
        except _UNAVAILABLE:
            technical["working_setup_gaps"] = ["Working setup unavailable. Check the profile and access."]
        if selection:
            technical["request_differences"] = [
                key for key in ("method", "templates", "documents", "message", "skills", "sources", "pre_action")
                if profile.get(key) != getattr(selection, key)
            ]
            if profile.get("project_templates", {}) != selection.project_templates:
                technical["request_differences"].append("project_templates")
            if not selection.needs_profile or selection.handlers.keys() != profile["handlers"].keys() or any(
                spec and spec["sha256"] != profile["handlers"][event]["sha256"]
                for event, spec in selection.handlers.items()
            ):
                technical["request_differences"].append("handlers")
    technical["inputs"] = _method_inputs(root, profile, selection, technical, requested)
    return {
        "checkout": {"root": str(root), "git_dir": str(checkout.git_dir),
                     "shared_hooks": checkout.shared, "configured_hooks": checkout.configured},
        "inspector": {"python": runtime.python, "package": str(runtime.package), "version": runtime.version},
        "recovery": recovery, "records": records, "shared_pair": shared, "bundle": release,
        "request": requested, "profile": technical, "materials": materials,
        "git": events, "codex": client,
    }


def _evidence(observation: tuple[dict, File | None] | None, binding: str | None, facts: dict) -> dict:
    evidence = {"state": "unobserved", "events": []}
    if observation is None:
        return evidence
    try:
        report = _json(observation[1])
        _versioned(report)
        if (set(report) - {"version", "binding", "events", "client"}
                or not is_digest(report["binding"]) or not isinstance(report["events"], list)):
            raise ValueError
        events = []
        for event in report["events"]:
            if (not isinstance(event, dict) or set(event) != {"item", "outcome", "example"}
                    or not isinstance(event["item"], str)
                    or (event["item"] not in (*EVENTS, "codex", "Stop") and not event["item"].startswith("skill:"))
                    or event["outcome"] not in ("invoked", "allowed", "refused", "skipped", "inactive", "failed")
                    or not isinstance(event["example"], str) or not event["example"].strip()):
                raise ValueError
            events.append({"item": event["item"], "outcome": event["outcome"],
                           "example_id": content_digest(event["example"])})
        current = report["binding"] == binding
        if "client" in report:
            client = report["client"]
            if (not isinstance(client, dict) or set(client) != {"source", "definition_sha256", "enabled", "trusted"}
                    or not isinstance(client["source"], str) or not is_digest(client["definition_sha256"])
                    or type(client["enabled"]) is not bool or type(client["trusted"]) is not bool):
                raise ValueError
            if current:
                match, = (row for row in facts["codex"]["registrations"]
                          if row["source"] == client["source"]
                          and row["definition_sha256"] == client["definition_sha256"])
                match.update(enabled=client["enabled"], trusted=client["trusted"])
        evidence.update(state="reported" if current else "historical", events=events, binding=report["binding"])
        if not current:
            evidence["next"] = "Repeat observations for the current inspection binding."
    except _UNAVAILABLE:
        evidence.update(state="unknown", next="Check the observation format and exact client definition.")
    return evidence


def inspect_checkout(root: Path, runtime: Runtime, *, bundle: Path | None = None,
                     profile: Path | None = None, method: str | None = None,
                     codex_settings: Path | None = None, observations: Path | None = None) -> dict:
    """A binding covers repeatable local observations. It never supplies an operation ID."""
    inputs = (root, runtime, bundle.absolute() if bundle else None,
              profile.absolute() if profile else None, method,
              codex_settings.absolute() if codex_settings else None)
    observations = observations.absolute() if observations else None
    first = _snapshot(*inputs)
    observation = _file(observations) if observations else None
    try:
        second = _snapshot(*inputs)
    except _UNAVAILABLE:
        second = None
    changed = [key for key in first if second is None or first[key] != second[key]]
    if observations and observation != _file(observations):
        changed.append("observations")
    if changed:
        return {"status": "unsettled", "binding": None, "diagnostic": first,
                "changed": changed,
                "execution": _evidence(observation, None, first),
                "next": "Wait for changes to settle and inspect again. Disregard provisional observations."}
    binding = content_digest(["inspect", first])
    execution = _evidence(observation, binding, first)
    return {**first, "status": "stable", "binding": binding, "execution": execution,
            "limits": "Local file observations only. Imports, staged checks and invocation are untested. "
                      "Operator reports cover individual examples. No trust or write authority is granted."}
