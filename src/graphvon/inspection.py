"""Offline checkout inspection. Observe bindings without invoking their executors."""

from __future__ import annotations

from dataclasses import asdict
from io import BytesIO
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import time
from zipfile import BadZipFile, ZipFile
import zlib

from .adopt import (
    CODEX, NOTICE, Bundle, Checkout, Runtime, Selection, _client_groups, _json, _required,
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
            info["client_events"] = sorted(_client_groups(definition))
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


def _preflight_provider(command: str, hashes: dict[str, str]) -> dict | None:
    """Resolve only simple command forms in the inspector's environment. Never run them."""
    try:
        args = shlex.split(command)
        if len(args) == 5 and args[1:] == ["-I", "-B", "-m", "graphvon.hook"]:
            if Path(args[0]).is_absolute() and command == shlex.join(args):
                return _provider(Path(args[0]), "codex", hashes)
        if (len(args) != 1 or command != shlex.join(args)
                or Path(args[0]).name != "graphvon-preflight"
                or (args[0] != "graphvon-preflight" and not Path(args[0]).is_absolute())):
            return None
    except ValueError:
        return None
    provider = {"availability": "command unavailable",
                "next": "Check graphvon-preflight on the client's PATH and its execute permission."}
    try:
        resolved = shutil.which(args[0])
        if not resolved or not Path(resolved).is_absolute():
            return provider
        launcher, file = _file(Path(resolved))
        if file:
            # Record the launcher as well as its direct shebang interpreter.
            # Shell shims and indirect interpreters need their owner's observation.
            provider.update(availability="unknown", launcher=launcher,
                            next="Confirm the launcher and its interpreter in the actual client.")
            first = file.data.partition(b"\n")[0].decode()
            if re.fullmatch(r"#!/\S+", first):
                provider.update(_provider(Path(first[2:]), "codex", hashes))
    except _UNAVAILABLE:
        pass
    return provider


def _alternative_provider(command: str) -> dict:
    """A reviewed direct executable can be identified without running project code."""
    info = {"availability": "unknown",
            "next": "Ask the reviewed command's owner to confirm its executor and dependencies."}
    try:
        args = shlex.split(command)
        if len(args) == 1 and shlex.join(args) == command:
            resolved = shutil.which(args[0])
            if not resolved:
                info.update(availability="command unavailable",
                            next="Restore the reviewed command in the client environment.")
            elif Path(resolved).is_absolute():
                launcher, file = _file(Path(resolved))
                if file:
                    info.update(availability="files present", launcher_sha256=content_digest(launcher))
    except _UNAVAILABLE:
        pass
    return info


def _assignment(root: Path) -> dict:
    """Observe the local assignment only. Do not disclose its inputs or contact a remote."""
    from .hook import _read_budget
    from .installation import resolve_installation
    from .sources import COORDINATOR_ADMISSION, ReadDeadline

    start = time.monotonic()
    try:
        seconds = _read_budget(start)
    except (ValueError, OverflowError):
        return {"state": "invalid budget",
                "next": "Set a positive, representable GRAPHVON_READ_BUDGET_SECONDS in the hook environment."}
    info = {"budget_seconds": seconds, "state": "unavailable",
            "next": "Ask the coordinator to reconcile the exact checkout registration and current assignment."}
    try:
        installed = resolve_installation(root, start + seconds)
        context = installed.context
        admission = os.environ.get(COORDINATOR_ADMISSION)
        if admission is not None:
            if admission != context.admission.reference:
                return info
            decision = read(Path(admission))
            if decision is None or digest(decision.data) != context.admission.sha256:
                return info
        if time.monotonic() >= start + seconds:
            raise ReadDeadline("Assignment inspection reached its deadline.")
        info.update(state="locally bound", assignment_sha256=content_digest([
            str(installed.context_path), {**asdict(context), "root": str(context.root)}, admission,
        ]), next="Verify the active session, current sources and actual patch decision with the coordinator.")
    except ReadDeadline:
        info.update(state="deadline", next="Measure local reads and review the hook budget and outer timeout.")
    except _UNAVAILABLE:
        pass
    return info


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


def _action_bindings(actions: dict) -> dict:
    # Keep authority, submission and inventory locators private.
    return {event: {"operation": value["operation"], "binding_sha256": content_digest(value)}
            for event, value in actions.items()}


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
        info["pre_action"] = _action_bindings(selection.pre_action)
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
            info["pre_action"] = _action_bindings(profile["pre_action"])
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


def _review_matches(event: str, reviewed: dict, current: dict) -> bool:
    """Use adoption's event-specific review boundary."""
    if event == "Stop":
        return content_digest(reviewed) == content_digest(current)
    try:
        from .ai_docs import _binding_digest

        return _binding_digest(reviewed) == _binding_digest(current)
    except _UNAVAILABLE:
        return False


def _definitions(file: File, scope: str, hashes: dict[str, str], *,
                 reviews: tuple[dict, ...] = (), profile: dict | None = None) -> list[dict]:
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
                    item = "codex" if event == "PreToolUse" else event
                    command = hook["command"]
                    preflight = _preflight_provider(command, hashes) if item == "codex" else None
                    provider = preflight or _launcher(command, item, hashes)
                    roles = [review["role"] for review in reviews
                             if profile is not None and review["source"] == scope
                             and content_digest(review["definition"]) == row["definition_sha256"]
                             and _review_matches(event, review["profile"], profile)]
                    role = roles[0] if len(roles) == 1 else None
                    if role and not preflight and "python" not in provider:
                        provider = _alternative_provider(command)
                    timeout = hook.get("timeout", 10)
                    row.update(provider=provider, availability=provider["availability"], review=role,
                               synchronous=hook.get("async", False) is False,
                               timeout_seconds=timeout if type(timeout) is int and timeout > 0 else None)
                    if event == "PreToolUse":
                        policy = hook.get("onFailure")
                        row["configured_on_failure"] = (
                            "omitted" if "onFailure" not in hook else
                            policy if policy in ("block", "continue") else "invalid"
                        )
                    if preflight:
                        row["item"] = "preflight"
                    elif role == "equivalent" or ("python" in provider and role != "independent"):
                        row["item"] = item
            result.append(row)
    return result


def _client(root: Path, path: Path | None, selection: Selection | None, hashes: dict[str, str],
            journal: Journal | None = None, profile: dict | None = None) -> dict:
    paths = {"project": root / CODEX}
    reviews = ()
    result = {"requested": selection.codex if selection else None, "inventory": "omitted",
              "sources": {}, "registrations": [],
              "next": "Check all active scopes and the enabled, trusted definition in the client."}
    if path:
        info, file = _file(path)
        result["inventory"] = info
        try:
            inventory, paths = _settings_paths(file, root)
            reviews = tuple(item for item in inventory["reviewed"]
                            if isinstance(item, dict) and set(item) == {"source", "role", "definition", "profile"}
                            and item["role"] in ("equivalent", "independent")
                            and isinstance(item["profile"], dict) and isinstance(item["definition"], dict))
        except _UNAVAILABLE:
            info.update(state="unknown", next="Confirm the inventory and selected client home.")
    for scope, location in paths.items():
        info, file = _file(location)
        result["sources"][scope] = info
        if file:
            try:
                rows = _definitions(file, scope, hashes, reviews=reviews, profile=profile)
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
    # With an explicit inventory, inspect the assignment even if its hook is missing.
    if path or any(row.get("item") == "preflight" for row in result["registrations"]):
        result["preflight"] = _assignment(root)
    if any(row["event"] == "Stop" for row in result["registrations"]):
        names = ("GRAPHVON_COMPLETION_INPUT", "GRAPHVON_COMPLETION_INVENTORY",
                 "GRAPHVON_COMPLETION_INVENTORY_SHA256")
        values = {name: os.environ[name] for name in names if name in os.environ}
        selection = {}
        unavailable = False
        if "GRAPHVON_COMPLETION_TARGET" in os.environ:
            try:
                from .evidence_check import _completion_target
                _, digest_value = _completion_target(os.environ["GRAPHVON_COMPLETION_TARGET"])
            except _UNAVAILABLE:
                unavailable = True
                selection["target"] = "unavailable"
            else:
                selection.update(target="selected turn", target_sha256=digest_value)
        configured = all(values.get(name, "").strip() for name in names)
        result["completion"] = {
            "configuration": ("unconfigured" if not values and not selection
                              else "configured" if configured and not unavailable else "incomplete"),
            "settings_sha256": content_digest({**values, **selection}), "execution": "unobserved",
            **selection,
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
    client = _client(root, settings, selection, hashes, journal, profile)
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


_CLIENT_ITEMS = ("preflight", "codex", "Stop")
_EVENT_FIELDS = {"item", "process", "invocation", "example", "loaded_sha256", "enabled", "trusted",
                 "outcome", "effect", "elapsed_ms", "total_ms", "timeout_ms"}


def _requirements(plan: dict, fingerprint: str, binding: str) -> list[dict]:
    """Validate the submitted plan without exposing its private case descriptions."""
    if (not isinstance(plan, dict) or set(plan) != {"version", "binding", "required"}
            or plan["binding"] != binding or not isinstance(plan["required"], list)
            or not plan["required"] or content_digest(plan) != fingerprint):
        raise ValueError
    _versioned(plan)
    expected = set()
    for case in plan["required"]:
        if (not isinstance(case, dict) or set(case) != {"item", "process", "example"}
                or not isinstance(case["item"], str)
                or (case["item"] not in ("codex", "preflight")
                    and not re.fullmatch("registration:[0-9a-f]{64}", case["item"]))
                or case["process"] not in ("existing", "fresh")
                or not isinstance(case["example"], str) or not case["example"].strip()):
            raise ValueError
        key = (case["item"], case["process"], content_digest(case["example"]))
        if key in expected:
            raise ValueError
        expected.add(key)
    return [{"item": item, "process": process, "example_id": case_id}
            for item, process, case_id in sorted(expected)]


def _automatic_coverage(evidence: dict, paths: dict) -> dict:
    """Only compare the submitted plan. Its provenance and completeness are unverified."""
    if evidence["state"] != "reported" or evidence.get("version") != 3:
        return {"state": "unknown", "complete": None}
    observed = {(item, row["process"], row["example_id"]): row
                for item, path in paths.items() for row in path["examples"]
                if row["invocation"] == "automatic"}
    gaps = []
    for case in evidence["required"]:
        row = observed.get((case["item"], case["process"], case["example_id"]))
        if row is None or row["effective"] is not True:
            reason = ("unreported" if row is None else
                      "ineffective" if row["effective"] is False else "unconfirmed")
            gaps.append({**case, "reason": reason})
    return {"state": "compared", "plan_sha256": evidence["plan_sha256"],
            "required": len(evidence["required"]), "gaps": gaps, "complete": not gaps,
            "limits": "Submitted plan only. Verify its original digest, scope and source independently. "
                      "This comparison grants no authority and cannot establish enforcement."}


def _examples(report: dict, binding: str | None) -> dict:
    """Keep private example text out of the output, even for historical reports."""
    if (set(report) != {"version", "binding", "events"} or not is_digest(report["binding"])
            or not isinstance(report["events"], list)):
        raise ValueError
    events = []
    seen = set()
    for event in report["events"]:
        if not isinstance(event, dict) or set(event) != _EVENT_FIELDS:
            raise ValueError
        item = event["item"]
        if (not isinstance(item, str) or (item not in (*EVENTS, *_CLIENT_ITEMS)
                and not re.fullmatch("registration:[0-9a-f]{64}", item))
                or event["process"] not in ("existing", "fresh")
                or event["invocation"] not in ("automatic", "explicit")
                or not isinstance(event["example"], str) or not event["example"].strip()
                or (event["loaded_sha256"] is not None and not is_digest(event["loaded_sha256"]))
                or event["outcome"] not in ("invoked", "allowed", "refused", "skipped", "inactive", "failed")
                or event["effect"] not in ("applied", "prevented", "visible", "unknown")
                or any(type(event[k]) is not int or event[k] < 0 for k in ("elapsed_ms", "total_ms"))
                or event["elapsed_ms"] > event["total_ms"]):
            raise ValueError
        timeout = event["timeout_ms"]
        if item in EVENTS:
            if any(event[k] is not None for k in ("enabled", "trusted", "timeout_ms")):
                raise ValueError
        elif (any(event[k] is not None and type(event[k]) is not bool for k in ("enabled", "trusted"))
              or timeout is not None and (type(timeout) is not int or timeout <= 0)):
            raise ValueError
        example = {k: v for k, v in event.items() if k != "example"}
        example["example_id"] = content_digest(event["example"])
        key = (item, event["process"], event["invocation"], example["example_id"])
        if key in seen:
            raise ValueError
        seen.add(key)
        events.append(example)
    return {"state": "reported" if report["binding"] == binding else "historical",
            "version": 2, "binding": report["binding"], "events": events}


def _paths(facts: dict) -> dict:
    """Account for expected slots even when only a neighboring registration remains."""
    paths = {}
    profile = facts["profile"]
    for item, row in facts["git"].items():
        selected = item in profile.get("handlers", {}) if profile["selection"] != "unknown" else None
        ready = (row["role"] == "selected" and row["executable"] and (
            row["availability"] == "files present" or (
                row["ownership"] == "project" and row["availability"] == "unknown"
                and "python" not in row.get("provider", {}))))
        paths[item] = {
            "installed": {"present": True, "absent": False}.get(row["state"]),
            "selected": selected, "requested": row["requested"], "event": item,
            "version": row.get("provider", {}).get("version"),
            "expected_sha256": content_digest(row) if ready else None,
            "next": row["next"],
        }
        if selected and row["requested"] is False:
            paths[item].update(expected_sha256=None,
                               next="Reconcile the active Git handler with the requested withdrawal.")
        elif row["requested"] and not selected:
            paths[item]["next"] = "Reconcile the requested handler with the checkout's active Git profile."
        elif selected and row["state"] == "absent":
            paths[item]["next"] = "Ask the Git hook owner to restore this handler in the effective slot."
        elif selected and row["executable"] is False:
            paths[item]["next"] = "Verify the selected handler and restore execute permission with the Git owner."
        elif selected and row["role"] == "binding mismatch":
            paths[item]["next"] = "Compare the effective Git hook path and bytes with this checkout's profile."

    client = facts["codex"]
    groups = {item: [] for item in _CLIENT_ITEMS}
    for row in client["registrations"]:
        item = row.get("item") or "registration:" + content_digest(
            [row["event"], row["source"], row["definition_sha256"]])
        groups.setdefault(item, []).append(row)
    complete = (isinstance(client["inventory"], dict) and client["inventory"]["state"] == "present"
                and all(source["state"] == "present" or scope in ("project", "user") and source["state"] == "absent"
                        for scope, source in client["sources"].items()))
    for item, matches in groups.items():
        requested = client["requested"] if item == "codex" or (
            item == "Stop" and "Stop" in facts["bundle"].get("client_events", ())) else None
        path = paths[item] = {
            "installed": True if matches else False if complete else None,
            "selected": None, "requested": requested, "expected_sha256": None,
            "event": matches[0]["event"] if matches else "Stop" if item == "Stop" else "PreToolUse",
            "next": "Inspect every applicable scope with --codex-settings and confirm the exact entry in /hooks.",
        }
        assignment = client.get("preflight", {}) if item == "preflight" else {}
        if path["event"] == "PreToolUse":
            path["configured_on_failure"] = (
                matches[0].get("configured_on_failure") if len(matches) == 1 else None
            )
        if len(matches) != 1:
            if matches:
                path["next"] = "Ask the client owner to resolve duplicate registrations before retesting."
            elif complete:
                if assignment.get("state") == "locally bound":
                    path["next"] = "Check whether this assignment requires preflight and review its missing registration."
                else:
                    path["next"] = "If selected, restore this precise client definition and verify it in /hooks."
            continue
        row, = matches
        if item == "preflight":
            selected = True if assignment.get("state") == "locally bound" else None
        else:
            selected = (row["ownership"] == "graphvon" or row.get("review") in ("equivalent", "independent"))
            if not selected:
                selected = None
        timeout = row.get("timeout_seconds")
        path.update(source=row["source"], definition_sha256=row["definition_sha256"],
                    version=row.get("provider", {}).get("version"), selected=selected,
                    enabled=row["enabled"], trusted=row["trusted"], timeout_seconds=timeout)
        if selected and requested is False:
            path["next"] = "Reconcile the active client definition with the requested withdrawal."
        elif assignment and not selected:
            path["next"] = assignment["next"]
        elif not row.get("synchronous") or not timeout:
            path["next"] = "Review the synchronous command, matcher and positive client timeout."
        elif assignment and timeout <= assignment["budget_seconds"]:
            path["next"] = "Review the outer client timeout. Allow for the full preflight budget and startup."
        elif row["availability"] != "files present":
            path["next"] = row.get("provider", row)["next"]
        elif not selected:
            path["next"] = "Reconcile this exact definition and current profile with the client owner."
        elif complete:
            path["expected_sha256"] = content_digest([
                row["source"], row["definition_sha256"], row["provider"], assignment,
            ])
            path["next"] = "Verify trust, loaded command and automatic execution in both existing and fresh clients."
    return paths


def _compare(path: dict, event: dict) -> dict:
    """Compare one observed decision and its effect. No report predicts another invocation."""
    item, outcome = event["item"], event["outcome"]
    loaded = True if event["loaded_sha256"] is not None else None
    invoked = False if outcome == "skipped" else None if outcome == "failed" else True
    result = dict(event, loaded=loaded, invoked=invoked, effective=None,
                  matches_loaded=event["loaded_sha256"] == path["expected_sha256"]
                  if loaded and path["expected_sha256"] else None)
    timeout = event["timeout_ms"]
    expected_effect = {"allowed": "applied", "refused": "prevented"}.get(outcome)
    if event["invocation"] == "explicit":
        result["next"] = "Observe the automatic event in this process separately."
    elif path["event"] == "Stop":
        result["next"] = "Check delivery before sending. Stop can only request continuation."
    elif outcome in ("skipped", "failed"):
        result.update(effective=False, next="Trace automatic dispatch and the handler failure before retrying.")
    elif not path["expected_sha256"]:
        result["next"] = path["next"]
    elif event["enabled"] is False or event["trusted"] is False:
        result.update(effective=False, next="Check the enabled state and trust decision in /hooks.")
    elif result["matches_loaded"] is False:
        result.update(effective=False, next="Confirm the resolved command and definition in a fresh process.")
    elif timeout is not None and (timeout != path["timeout_seconds"] * 1000 or event["elapsed_ms"] >= timeout):
        result.update(effective=False, next="Check the loaded outer timeout and measure the complete handler again.")
    elif outcome == "inactive":
        result.update(effective=False, next="Check why the selected handler returned inactive.")
    elif expected_effect and event["effect"] not in ("unknown", expected_effect):
        result.update(effective=False, next="Verify the actual effect and whether refusal preceded it.")
    elif loaded is None:
        result["next"] = "Observe the loaded command, interpreter and definition in this process."
    elif item not in EVENTS and (event["enabled"] is None or event["trusted"] is None):
        result["next"] = "Observe the enabled state and trust decision in /hooks."
    elif item not in EVENTS and timeout is None:
        result["next"] = "Observe the outer timeout in this client."
    elif expected_effect is None or event["effect"] == "unknown":
        result["next"] = "Observe the handler decision and actual effect on this example."
    else:
        result.update(effective=True, next="Keep this observation with the exact case and process.")
    return result


def _observed(rows: list[dict], key: str) -> bool | None:
    """Preserve a confirmed negative even when other evidence is missing."""
    values = [row[key] for row in rows]
    return False if False in values else None if not values or None in values else True


def _processes(automatic: list[dict]) -> dict:
    """Compare the same reported cases for one path within this inspection binding."""
    cases = {row["example_id"] for row in automatic}
    result = {}
    for process in ("existing", "fresh"):
        rows = [row for row in automatic if row["process"] == process]
        missing = cases.difference(row["example_id"] for row in rows)
        result[process] = {
            "automatic_examples": len(rows),
            "missing_example_ids": sorted(missing),
            "invoked": _observed(rows, "invoked"),
            "effective": _observed(rows, "effective"),
        }
    return result


def _diagnosis(facts: dict, evidence: dict) -> dict:
    paths = _paths(facts)
    current = evidence["state"] == "reported" and evidence.get("version") in (2, 3)
    for item, path in paths.items():
        examples = [_compare(path, event) for event in evidence["events"] if event["item"] == item] if current else []
        path["examples"] = examples
        automatic = [row for row in examples if row["invocation"] == "automatic"]
        for key in ("enabled", "trusted", "loaded", "invoked", "effective"):
            path[key] = _observed(automatic, key) if automatic else path.get(key)
        if path["expected_sha256"] and examples:
            path["next"] = next((row["next"] for state in (False, None)
                                 for row in automatic or examples if row["effective"] is state),
                                "Keep observations scoped to these examples and repeat after any change.")
        if path["event"] == "PreToolUse":
            path["processes"] = _processes(automatic)
            if any(process["missing_example_ids"] for process in path["processes"].values()):
                if path["effective"] is True:
                    path["next"] = "Observe the same automatic cases in both existing and fresh clients."
                for key in ("invoked", "effective"):
                    if path[key] is True:
                        path[key] = None
            # The report allows one automatic observation per process and case.
            # Different decisions can each have produced their intended effect.
            allowed = {row["example_id"] for row in automatic if row["outcome"] == "allowed"}
            refused = {row["example_id"] for row in automatic if row["outcome"] == "refused"}
            differences = sorted(allowed & refused)
            path["differing_decision_example_ids"] = differences
            if differences:
                path["next"] += (
                    " Decisions differed. Compare actual settings, selected permissions and case inputs"
                    " before judging consistency."
                )
    return paths


def _evidence(observation: tuple[dict, File | None] | None, binding: str | None, facts: dict) -> dict:
    evidence = {"state": "unobserved", "events": []}
    if observation is None:
        return evidence
    try:
        report = _json(observation[1])
        if type(report.get("version")) is int and report["version"] in (2, 3):
            if report["version"] == 3:
                plan = report.pop("plan")
                fingerprint = report.pop("plan_sha256")
                required = _requirements(plan, fingerprint, report["binding"])
            examples = _examples(report, binding)
            if report["version"] == 3:
                examples.update(version=3, plan_sha256=fingerprint, required=required)
            if examples["state"] == "historical":
                examples["next"] = "Repeat observations for the current inspection binding."
            else:
                paths = _paths(facts)
                if {event["item"] for event in examples["events"]} - paths.keys():
                    raise ValueError
                if any(paths[case["item"]]["event"] != "PreToolUse" for case in examples.get("required", ())):
                    raise ValueError
            return examples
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
    paths = _diagnosis(first, execution)
    return {**first, "status": "stable", "binding": binding, "execution": execution,
            "diagnosis": paths, "automatic_coverage": _automatic_coverage(execution, paths),
            "limits": "Local file observations only. Imports, staged checks and invocation are untested. "
                      "Only use process observations for the exact example, assignment and checkout. "
                      "The inspector's environment can differ from the client. No trust or write authority is granted."}
