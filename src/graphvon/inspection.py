"""Offline checkout inspection. Observe bindings without invoking their executors."""

from __future__ import annotations

from configparser import ConfigParser, Error as ConfigError
from copy import deepcopy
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
    BASE, CODEX, GIT_MODULES, NOTICE, SKILLS, TEMPLATES, Bundle, Checkout, Runtime, Selection,
    _client_groups, _json, _required,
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
            extra = {name for name in names if name.startswith("graphvon/") and name.endswith(".py")}
            hashes = {name: digest(wheel.read(name)) for name in expected | extra if name in names}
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
        required = _required(event)
        if event == "pre-push":
            required = GIT_MODULES | {"push_installation.py", "push_check.py"}
        elif event == "cli":
            # This entry imports the upgrade reader even when no launcher is on PATH.
            required = GIT_MODULES | {"obtain.py", "transition.py", "inspection.py"}
        elif event == "command":
            required = GIT_MODULES | {relative(name).removeprefix("graphvon/") for name in hashes
                                      if name.startswith("graphvon/") and name.endswith(".py")}
        sources = {"graphvon/" + name for name in required}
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
        if event == "cli":
            # Check the source backing this reader independently of the declared
            # entry and target runtime. Static files cannot attest loaded bytecode.
            origin = Path(__file__)
            reader = "graphvon/inspection.py"
            observed = modules[reader] if origin == site / reader else _module_hash(origin)
            result["inspection_source"] = {"path": str(origin), "sha256": observed}
            if hashes and observed != hashes.get(reader):
                result["matches_wheel"] = False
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


def _preflight_provider(command: str, hashes: dict[str, str], *, startup: bool = False) -> dict | None:
    """Resolve only simple command forms in the inspector's environment. Never run them."""
    try:
        args = shlex.split(command)
        if startup:
            if not args or args[-1] != "session-start" or command != shlex.join(args):
                return None
            args.pop()
            command = shlex.join(args)
        # Recognize the documented single budget assignment. Do not
        # execute a shell or treat an arbitrary environment as equivalent.
        if (len(args) == 7 and args[0] in ("env", "/usr/bin/env")
                and args[1].startswith("GRAPHVON_READ_BUDGET_SECONDS=")
                and args[3:] == ["-I", "-B", "-m", "graphvon.hook"]
                and Path(args[2]).is_absolute() and command == shlex.join(args)):
            from .hook import _MAX_POLL_SECONDS

            budget = float(args[1].split("=", 1)[1])
            launcher = shutil.which(args[0])
            if not 0 < budget <= _MAX_POLL_SECONDS or not launcher or not Path(launcher).is_absolute():
                return None
            provider = _provider(Path(args[2]), "codex", hashes)
            provider.update(read_budget_seconds=budget, environment_launcher=launcher)
            return provider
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
        launcher, file = _file(Path(resolved).resolve(strict=True))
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


def _launcher_form(command: str, event: str) -> tuple[str, bool] | None:
    """Compare the complete rendering without opening the interpreter or its package."""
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
        if (command == expected or shared) and "\0" not in python:
            return python, shared
    except (IndexError, ValueError):
        pass
    return None


def _launcher(command: str, event: str, hashes: dict[str, str]) -> dict:
    """Only an exact rendering with an absolute interpreter selects a provider."""
    form = _launcher_form(command, event)
    if form is not None:
        python, shared = form
        if Path(python).is_absolute():
            provider = _provider(Path(python), event, hashes)
            if shared:
                provider["shared_launcher"] = True
            return provider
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


def _git_module_switch(command: str) -> bool:
    """A module switch suggests a possible route, not a proven Graphvon installation."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    previous = None
    for word in lexer:
        if ((previous == "-m" and word == "graphvon.git_docs")
                or word == "-mgraphvon.git_docs"):
            return True
        previous = word
    return False


def project_hook_binding(checkout: Checkout, selection: Selection, event: str, manifest: str) -> str:
    """Identify the reviewed local slot across a change of the adoption journal.

    Callers must still verify the live project claim and the applicable decision.
    No registration, provider or owner-supplied executable is run here.
    """
    from .adoption_state import checkout_identity

    spec = selection.handlers.get(event)
    if (event not in EVENTS or not spec or not is_digest(manifest)
            or checkout.shared or checkout.configured
            or checkout.slots.get(event) != checkout.git_dir / "hooks" / event):
        raise Refusal("Require one selected, pinned local project hook in the original checkout.")
    path = checkout.slots[event]
    local = read(path)
    if (local is None or not local.data or local.identity()["sha256"] != spec["sha256"]
            or not os.access(path, os.X_OK)):
        raise Refusal("Reconcile the project hook with its original executable and approved digest.")
    # The local and shared templates for either event belong to the
    # provider even in the wrong slot. Inspect syntax only. In particular,
    # no provider lookup or project execution is needed to reject them.
    try:
        command = local.data.decode()
        if "\0" in command:
            raise ValueError
        for role in EVENTS:
            form = _launcher_form(command, role)
            if form is not None:
                if Path(form[0]).is_absolute():
                    raise Refusal("Verify or update the supplied Git provider before reviewing this slot.")
                # An unexpanded template or relative provider is unresolved.
                raise ValueError
        # A bare mention in a comment or diagnostic is not a module
        # invocation. Flag a noncanonical module switch for owner review
        # without attributing it to the supplied launcher.
        if _git_module_switch(command):
            raise ValueError
    except (UnicodeError, ValueError):
        raise Refusal("Unresolved Git command. Have its owner identify the effective provider.") from None
    info = path.lstat()
    if ((info.st_dev, info.st_ino) != local.node or not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1 or stamp(read(path)) != stamp(local)):
        raise Refusal("The project hook changed during inspection. Review it again with its owner.")
    choice = {**asdict(selection), "reuse": sorted(selection.reuse)}
    return content_digest(["project Git hook", checkout_identity(checkout.root, checkout.git_dir),
                           manifest, choice, event, str(path), local.identity(), local.stamp,
                           info.st_uid, info.st_gid])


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
    if info["executable"] and selection and event not in selection.handlers and "python" not in provider:
        # A launcher placed in the wrong slot can still be invoked by Git.
        # Keep this separate from the recognized provider and its version.
        try:
            if _git_module_switch(command):
                info["unresolved_graphvon_command"] = True
        except ValueError:
            # A parse error in a foreign script is not evidence of a
            # Graphvon command. Preserve the unknown role as observed.
            info["command_form"] = "unknown"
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
    if event in ("Stop", "SessionStart"):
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
    for event in ("PreToolUse", "Stop", "SessionStart"):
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
            if event == "SessionStart" and isinstance(matcher, str):
                applicable = True
            if applicable and isinstance(hooks, list) and len(hooks) == 1:
                hook = hooks[0]
                if (isinstance(hook, dict) and hook.get("type") == "command"
                        and isinstance(hook.get("command"), str)):
                    item = "codex" if event == "PreToolUse" else event
                    command = hook["command"]
                    preflight = (_preflight_provider(command, hashes, startup=event == "SessionStart")
                                 if event != "Stop" else None)
                    provider = preflight or (_alternative_provider(command) if event == "SessionStart"
                                             else _launcher(command, item, hashes))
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
                        row["item"] = "SessionStart" if event == "SessionStart" else "preflight"
                    elif role == "equivalent" or ("python" in provider and role != "independent"):
                        row["item"] = item
            result.append(row)
    return result


def _client(root: Path, path: Path | None, selection: Selection | None, hashes: dict[str, str],
            journal: Journal | None = None, profile: dict | None = None, *, include_user: bool = False) -> dict:
    paths = {"project": root / CODEX}
    if include_user:
        paths["user"] = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "hooks.json"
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
    if path or any(row.get("item") in ("preflight", "SessionStart") for row in result["registrations"]):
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


def _commands(kit: Bundle, hashes: dict) -> dict:
    """Follow the release's actual console entry points on this process's PATH without executing them."""
    from .obtain import _tool_python

    config = ConfigParser(interpolation=None)
    config.optionxform = str
    try:
        with ZipFile(BytesIO(kit.source(kit.wheel).data)) as wheel:
            config.read_string(wheel.read(f"graphvon-{kit.version}.dist-info/entry_points.txt").decode())
    except (ConfigError, KeyError, UnicodeError):
        return {}
    result = {}
    # Separate environments can share a base Python. Group the verified
    # launchers by their exact bin path for this snapshot only.
    by_python = {}
    for name, entry in config.items("console_scripts") if config.has_section("console_scripts") else ():
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            raise Refusal("Check the selected wheel's console command names.")
        path = shutil.which(name)
        command = result["cli:" + name] = {"path": path, "entry": entry, "availability": "unknown"}
        if not path or not Path(path).is_absolute():
            continue
        try:
            launcher = Path(path).resolve(strict=True)
            command["launcher"], file = _file(launcher)
            if not file:
                continue
            python = _tool_python(launcher.parent.parent, file.data)
            module, symbol = entry.split(":")
            if f"from {module} import {symbol}" not in file.data.decode().splitlines():
                continue
            by_python.setdefault(python, []).append(command)
        except _UNAVAILABLE:
            continue
    # Observe providers after reading even the last launcher. A change
    # during discovery must be visible to the second snapshot.
    for python, commands in by_python.items():
        try:
            provider = _provider(python, "command", hashes)
        except _UNAVAILABLE:
            continue
        for command in commands:
            command.update(deepcopy(provider))
    return result


def _linked_profiles(checkout: Checkout, hashes: dict) -> dict:
    """Bind every shared consumer separately, including absent or replaced registrations."""
    result = {"members": {}, "complete": False}
    try:
        pair = SharedPair(checkout.common)
        if not pair.entries:
            result["complete"] = True
            return result
        pair.check_slots()
        covered = {}
        for root in checkout.roots:
            tree = Checkout.discover(root, registrations=checkout.roots)
            if tree.common != checkout.common or tree.slots != checkout.slots or tree.configured:
                return result
            journal = Journal(root, tree.git_dir)
            if not pair.selected(journal):
                if read(tree.profile) or "profile" in journal.entries:
                    return result
                continue
            covered.update(pair.dependency(journal))
            if tree == checkout:
                continue
            info, profile = _profile(tree, journal)
            from .git_docs import check_setup

            result["members"][content_digest([str(root), str(tree.git_dir)])] = {
                "root": str(root), "profile": info, "journal": journal.binding,
                "setup": profile is not None and not check_setup(root),
                "events": {key: _git_event(tree, key, profile, journal, None, hashes, False) for key in EVENTS},
            }
        pair.check_current()
        result["complete"] = covered == pair.members and pair.phase == "installed"
    except _UNAVAILABLE:
        pass
    return result


def _push_registration(checkout: Checkout, hashes: dict) -> dict:
    """A send policy and its executor have independent owners and recovery state."""
    from .push_installation import inspect_binding

    hook = checkout.common / "hooks/pre-push"
    slot, _ = _file(hook)
    info = {"slot": slot, "bindings": {}, "state": "unresolved",
            "next": "Check the effective slot, installation ID and original policy with the pre-push owner."}
    try:
        owners = []
        for root in checkout.roots:
            tree = Checkout.discover(root, registrations=checkout.roots)
            binding, _ = _file(tree.git_dir / "graphvon/push-binding.json")
            info["bindings"][str(root)] = binding
            if tree.common != checkout.common or tree.configured or binding["state"] == "unknown":
                return info
            if binding["state"] == "present":
                owners.append(tree)
        if not owners and slot["state"] == "absent":
            info["state"] = "absent"
        elif len(owners) == 1 and slot["state"] == "present" and os.access(hook, os.X_OK):
            owner, = owners
            bound = inspect_binding(owner.root, owner.git_dir, owner.common, hook)
            provider = _provider(Path(bound["python"]), "pre-push", hashes)
            info.update(state="active", owner=str(owner.root), provider=provider, **bound)
    except _UNAVAILABLE:
        pass
    return info


def _notice_projection(checkout: Checkout, runtime: Runtime, kit: Bundle, request: Path | None,
                       selection: Selection | None, journal: Journal | None, records: dict,
                       material: dict, events: dict) -> dict:
    """Resolve the local obligation independently of the directory or profile alone.

    The transfer reader checks both endpoint plans. This inspector can
    substantiate the local journal and the offered plan, not an old supply
    it was never given. It never runs a recorded hook or interpreter.
    """
    known = journal is not None and journal.recorded and not journal.legacy
    entries = journal.entries if known else {}
    slot = entries.get("license")
    result = {
        "state": "unknown", "recorded": slot is not None if known else None,
        "file": material["state"], "target_checked": False,
        "reason": "The project notice obligation is unresolved.",
        "next": "Ask the installation owner to reconcile the original selection, journal and both release plans.",
    }
    dependent = any("license" in entry.dependencies for entry in entries.values())
    if "method" in entries and content_digest(NOTICE) in entries["method"].dependencies.values():
        dependent = True
    supplied = any(k != "profile" and e.owner == "graphvon" for k, e in entries.items())
    if selection:
        dependent |= (NOTICE in selection.method_inputs().values()
                      or any(rule["path"] == NOTICE for rule in selection.documents))
        supplied |= selection.needs_profile and not (selection.handlers and all(selection.handlers.values()))
    required = bool(slot or dependent or supplied)
    if required:
        result.update(state="required", reason="The binding, selection or a consumer requires the notice.",
                      next="Have the notice owner restore the recorded file and binding before changing this selection.")
    try:
        # A project may legitimately have no copy. Both suppliers still
        # need complete notices. This side checks the offered kit.
        offered = kit.check_notices()
        result["offered"] = offered.identity()
        if (not known or not selection or not request or not entries or journal.release_change is not None
                or any(e.phase != "installed" for e in entries.values())):
            return result
        journal.check_current()
        file = read(checkout.root / NOTICE)
        if (material["state"] != ("present" if file else "absent")
                or stamp(file) != material.get("instance")):
            return result
        if file:
            info = (checkout.root / NOTICE).lstat()
            if file.node != (info.st_dev, info.st_ino) or info.st_nlink != 1:
                return result
            result["local_binding"] = content_digest([file.stamp, file.identity(), info.st_uid, info.st_gid])
        if slot:
            if (slot.target != NOTICE or slot.source != "LICENSE" or slot.dependencies
                    or file is None or slot.outcome(file) != "installed" or records["license"]["owner"] != slot.owner):
                return result
            if (slot.release, slot.version, slot.revision) != (kit.sha, kit.version, kit.revision):
                return dict(result, reason="The retained notice belongs to a different release.",
                            next="Keep the notice and verify the source and target plans with their owner.")
            if slot.supplied != offered.identity() or file.data != offered.data:
                return result
            # Retain a project copy's permitted narrower mode exactly.
            from .adopt import _static_copy

            if file != offered and not (slot.owner == "project" and _static_copy(file, offered)):
                return result
            journal.check_current()
            return dict(result, target_checked=True, reason="The local notice matches the verified release.",
                        next="Retain the verified notice and its ownership.")
        if required:
            return result
        if (selection.codex or "codex" in entries
                or (selection.needs_profile and (checkout.shared or checkout.configured))):
            return result

        # Project hooks and material-only adoption have different
        # ownership rules. A generated profile is not a supplied hook.
        if selection.needs_profile:
            from .transition import project_profile_without_notice

            if (not project_profile_without_notice(selection, entries)
                    or any(not is_digest(events[k].get("project_binding")) for k in selection.handlers)):
                return result
        elif (entries.keys() != {"method", *selection.project_roles}
              or len(selection.templates) + len(selection.skills) != len(selection.project_roles)
              or journal.directories or any(
                  e.owner != "project" or e.prior_stamp or e.prepared or e.published for e in entries.values())):
            return result
        from .adopt import Plan

        # Only local project materials and possibly their bound profile reach this projection.
        # Do not supply shared or client runtimes to probe.
        plan = Plan(checkout.root, kit.folder, runtime, request)
        if (plan.checkout != checkout or plan.selection != selection or plan.bundle.sha != kit.sha
                or plan.journal.entries != entries or plan.journal.directories != journal.directories
                or not plan.compatible or plan.git_problem or plan.unmapped or plan.items.keys() != entries.keys()
                or plan._method_roles(NOTICE, selection)):
            return result
        if len({(e.version, e.revision, e.release) for e in entries.values()}) != 1:
            return result
        for key, item in plan.items.items():
            entry = entries[key]
            record = records[key]
            if (item.local is None or item.supplied is None or item.proposed is None
                    or record["owner"] != entry.owner or record["outcome"] != "installed"
                    or item.project != (entry.owner == "project")
                    or (item.target, item.source) != (entry.target, entry.source)
                    or item.local.identity() != entry.installed or item.local != item.proposed
                    or stamp(item.local) != record["local"].get("instance")
                    or set(item.requires) - entries.keys()
                    or plan.same_release and (item.reason or item.action != "unchanged"
                                              or not item.matches_choice()
                                              or item.supplied.identity() != entry.supplied)):
                return result
        journal.check_current()
        plan.journal.check_current()
        return dict(result, state="not selected", target_checked=plan.same_release,
                    reason="The project selection and local bindings have no notice dependency.",
                    next=("Keep any unrelated file at the notice path untouched." if plan.same_release else
                          "Verify both original and destination plans before transfer. Reinspect after activation."))
    except (*_UNAVAILABLE, BadZipFile, EOFError, zlib.error):
        return result


def _notice_scope(facts: dict, requirements: dict) -> dict:
    """A supplied requirement can add a duty but cannot erase a recorded one."""
    notice = facts["notice"]
    roles = set(requirements["roles"])
    expected = roles | set(requirements["alternatives"]) | set(requirements.get("owners", {}))
    expected.update(case["item"] for case in requirements["cases"])
    if "license" in expected and notice["state"] != "required":
        return dict(notice, state="required", target_checked=False,
                    reason="The independent inventory requires the notice.",
                    next="Review the required notice with the project owner before changing any binding.")
    if notice["state"] == "not selected" and not {"method", *facts["request"]["handlers"]} <= roles:
        return dict(notice, state="unknown", target_checked=False,
                    reason="The independent inventory does not confirm this local selection.",
                    next="Have the owner identify the method and each selected project hook in the original inventory.")
    return notice


def _snapshot(root: Path, runtime: Runtime, bundle: Path | None, request: Path | None,
              method: str | None, settings: Path | None, *, upgrade_entry: dict | None = None) -> dict:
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
    client = _client(root, settings, selection, hashes, journal, profile, include_user=upgrade_entry is not None)
    extra = {}
    if upgrade_entry is not None:
        cli = _provider(Path(upgrade_entry["python"]), "cli", hashes)
        cli["entry"] = upgrade_entry
        extra = {"pre-push": _push_registration(checkout, hashes), "cli": cli}
        kit = Bundle(bundle)
        # Keep the physical identity available on both sides of a handoff.
        # The old and new journal versions are checked independently.
        if selection:
            for key, spec in selection.handlers.items():
                event = events[key]
                if (spec and event["ownership"] == "project" and event.get("matches_request")
                        and event.get("matches_profile") and "python" not in event.get("provider", {})):
                    try:
                        event["project_binding"] = project_hook_binding(checkout, selection, key, kit.sha)
                    except _UNAVAILABLE:
                        event["project_binding"] = None
        extra["notice"] = _notice_projection(checkout, runtime, kit, request, selection,
                                             journal, records, materials["license"], events)
        extra["commands"] = _commands(kit, hashes)
        extra["linked"] = _linked_profiles(checkout, hashes)
        sources = {"method": BASE, "license": "LICENSE",
                   **{"template:" + key: value for key, value in TEMPLATES.items()},
                   **{"skill:" + key: value for key, value in SKILLS.items()}}
        for key, info in materials.items():
            if key in sources and sources[key] in kit.files:
                info["offered_sha256"] = digest(kit.source(sources[key]).data)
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
        "git": events, "codex": client, **extra,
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


def _examples(report: dict, binding: str | None, *, upgrade: dict | None = None) -> dict:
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
        if upgrade is not None and item == "codex":
            item = "ai_docs"
            event = {**event, "item": item}
        if (not isinstance(item, str) or (item not in upgrade if upgrade is not None else
                item not in (*EVENTS, *_CLIENT_ITEMS) and not re.fullmatch("registration:[0-9a-f]{64}", item))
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
        if (not upgrade[item]["client"] if upgrade is not None else item in EVENTS):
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
        elif assignment and timeout <= row.get("provider", {}).get(
                "read_budget_seconds", assignment["budget_seconds"]):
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


def upgrade_requirements(path: Path | None) -> dict:
    """Read the operator's independent inventory. Keep case text and decision references private."""
    if path is None:
        return {"specified": False, "roles": [], "cases": [], "alternatives": {}}
    data = _json(read(path))
    _versioned(data)
    if (set(data) - {"version", "roles", "cases", "alternatives", "owners"} or not isinstance(data.get("roles"), list)
            or not isinstance(data.get("owners", {}), dict)
            or not isinstance(data.get("cases"), list) or not isinstance(data.get("alternatives", []), list)):
        raise Refusal("Supply project roles, behavior cases and optional alternative decisions.")

    def role(item):
        if not isinstance(item, str) or not item.strip() or item != item.strip() or not item.isprintable():
            raise Refusal("Give each required upgrade role a nonempty name.")
        return "ai_docs" if item == "codex" else item

    roles = list(map(role, data["roles"]))
    if len(roles) != len(set(roles)):
        raise Refusal("Resolve duplicate required roles.")
    cases, seen = [], set()
    for case in data["cases"]:
        if (not isinstance(case, dict) or set(case) != {"item", "example", "outcome", "effect"}
                or not isinstance(case["example"], str) or not case["example"].strip()
                or (case["outcome"], case["effect"]) not in (
                    ("allowed", "applied"), ("refused", "prevented"), ("invoked", "visible"))):
            raise Refusal("Give each upgrade case an item, example, expected decision and actual effect.")
        item, example = role(case["item"]), content_digest(case["example"])
        if (item, example) in seen:
            raise Refusal("Resolve duplicate or conflicting expectations for one example.")
        seen.add((item, example))
        cases.append({"item": item, "example_id": example, "outcome": case["outcome"], "effect": case["effect"]})
    alternatives = {}
    for decision in data.get("alternatives", []):
        if (not isinstance(decision, dict) or set(decision) != {"item", "binding", "owner", "decision"}
                or not is_digest(decision["binding"]) or any(not isinstance(decision[key], str)
                    or not decision[key].strip() for key in ("owner", "decision"))):
            raise Refusal("Identify the owner, applicable decision, item and exact alternative binding.")
        item = role(decision["item"])
        if item in alternatives:
            raise Refusal("Resolve competing alternative decisions before upgrading.")
        if item in EVENTS and (item not in roles
                               or data.get("owners", {}).get(item, decision["owner"]) != decision["owner"]):
            raise Refusal("Declare the selected project Git role and reconcile its decision owner.")
        alternatives[item] = {"binding": decision["binding"], "decision_sha256": content_digest(decision)}
    owners = {}
    for key, owner in data.get("owners", {}).items():
        item = role(key)
        if item in owners or not isinstance(owner, str) or not owner.strip():
            raise Refusal("Identify one responsible owner for each independent client registration.")
        owners[item] = content_digest(owner)
    return {"specified": True, "roles": roles, "cases": cases, "alternatives": alternatives, "owners": owners}


def _upgrade_roles(facts: dict, requirements: dict) -> dict:
    """Union independent requirements, recorded choices, live profile and effective registrations."""
    kit, profile, request = facts["bundle"], facts["profile"], facts["request"]
    records, shared = facts["records"], facts["shared_pair"]
    client = facts["codex"]
    # The independent inventory survives a missing registration. Conversely
    # a slot being probed by Checkout.discover does not select that event.
    required = {"cli", "method", *requirements["roles"], *requirements["alternatives"],
                *requirements.get("owners", {}), *(case["item"] for case in requirements["cases"]),
                *records, *profile.get("handlers", {}), *request.get("handlers", {})}
    required.update(key for key in facts["materials"] if key != "license")
    if shared.get("selected_here") is True:
        # Both physical slots are inseparable for a member of a shared pair.
        required.update(EVENTS)
    if (request.get("handlers") or request.get("codex")
            or profile.get("selection") != "none" or "profile" in records):
        required.add("profile")
    if facts["notice"]["state"] == "required":
        required.add("license")
    if request.get("codex") or "codex" in required:
        required.discard("codex")
        required.add("ai_docs")
        if "Stop" in kit.get("client_events", ()):
            required.add("Stop")
    if (facts["pre-push"]["state"] != "absent" or "send" in profile.get("pre_action", {})
            or "send" in request.get("pre_action", {})):
        required.add("pre-push")
    if client.get("preflight", {}).get("state") == "locally bound":
        required.add("preflight")
    commands = facts.get("commands", {})
    required.update(item for item, command in commands.items() if command["path"])
    linked = {f"worktree:{key}:{event}": (member, event)
              for key, member in facts.get("linked", {}).get("members", {}).items() for event in EVENTS}
    # The common launcher dispatches a different decision in a selected
    # linked checkout. A successful send in its owning checkout proves neither.
    senders = dict(facts.get("linked", {}).get("members", {}))
    here = facts["checkout"]
    if "send" in profile.get("pre_action", {}) and facts["pre-push"].get("owner") != here["root"]:
        senders[content_digest([here["root"], here["git_dir"]])] = {
            "root": here["root"], "profile": profile, "setup": profile.get("working_setup_gaps") == []}
    for key, member in senders.items():
        if ("send" in member["profile"].get("pre_action", {})
                and member["root"] != facts["pre-push"].get("owner")):
            linked[f"worktree:{key}:pre-push"] = (member, "pre-push")
            required.add("pre-push")
    required.update(linked)
    groups = {}
    for row in client["registrations"]:
        item = row.get("item") or "registration:" + content_digest(
            [row["event"], row["source"], row["definition_sha256"]])
        item = "ai_docs" if item == "codex" else item
        required.add(item)
        groups.setdefault(item, []).append(row)

    def matches(provider):
        return (provider.get("availability") == "files present" and provider.get("matches_wheel") is True
                and provider.get("version") == kit.get("version"))

    def recorded(row, owner):
        return (row.get("owner") == owner and row.get("phase") == "installed"
                and row.get("outcome") == "installed" and row.get("manifest_sha256") == kit.get("manifest_sha256")
                and (row.get("version"), row.get("revision")) == (kit.get("version"), kit.get("revision")))

    roles = {}
    for item in sorted(required):
        record = records.get(item, {})
        current = alternative = False
        provider = {}
        evidence = None
        project_binding = None
        owner = record.get("owner", "unknown")
        timeout = None
        is_client = item in groups or item in ("ai_docs", "Stop", "SessionStart", "preflight")
        action = "Ask the project owner to identify and restore this required role."
        if item == "cli":
            provider = evidence = facts["cli"]
            entry = provider["entry"]
            current = (matches(provider) and entry["version"] == kit.get("version")
                       and Path(entry["module"]) == Path(provider["package"]) / "obtain.py")
            action = "Invoke the verified target installation's graphvon-obtain and recheck the actual entry."
        elif item in commands:
            provider = evidence = commands[item]
            current = matches(provider)
            action = "Have the command owner verify the exported launcher and target interpreter on PATH."
        elif item in linked:
            member, event = linked[item]
            if event == "pre-push":
                push = facts["pre-push"]
                provider, evidence = push.get("provider", {}), [member, push]
                owner = push.get("owner", "unknown")
                current = member["setup"] and push["state"] == "active" and matches(provider)
                action = "Check this worktree's send authority and observe its own outgoing updates."
            else:
                row = member["events"][event]
                provider, evidence = row.get("provider", {}), member
                owner = shared["records"].get(event, {}).get("owner", "unknown")
                current = (member["setup"] and row["role"] == "selected" and row["executable"]
                           and provider.get("shared_launcher") is True and matches(provider)
                           and recorded(shared["records"].get(event, {}), "graphvon"))
                action = "Verify the selected neighboring profile and observe its own Git index and message."
        elif item == "profile":
            evidence = [profile, record]
            current = (recorded(record, "graphvon") and profile["selection"] == "selected"
                       and profile.get("working_setup_gaps") == [] and profile.get("request_differences") == []
                       and record.get("local", {}).get("sha256") == profile.get("sha256"))
            action = "Reconcile the checkout's active profile, selection, working inputs and recovery journal."
        elif item in EVENTS:
            event = facts["git"][item]
            provider = event.get("provider", {})
            if provider.get("shared_launcher"):
                record = shared["records"].get(item, {})
                action = "Coordinate all members with --target-shared-python, --shared-owner and --coordinated."
            else:
                action = "Restore the effective Git slot and the selected target executor with its owner."
            selected = request.get("handlers", {})
            spec = selected.get(item)
            evidence = [event, record, spec]
            owner = event["ownership"]
            bound = (item in selected and event["role"] == "selected" and event["executable"]
                     and event.get("matches_profile") is True
                     and record.get("local", {}).get("path") == event["path"]
                     and record.get("local", {}).get("instance") == event.get("instance"))
            current = (bound and spec is None and recorded(record, "graphvon") and owner == "graphvon"
                       and matches(provider)
                       and (not provider.get("shared_launcher") or shared["selected_here"] is True))
            if spec is not None:
                key = event.get("project_binding")
                if (bound and is_digest(key) and event.get("matches_request") is True
                        and event.get("sha256") == spec["sha256"] and owner == "project"
                        and "python" not in provider and not provider.get("shared_launcher")):
                    # A valid original record can supply the binding for an
                    # owner's proposal. Only the target record can settle it.
                    project_binding = key
                    alternative = recorded(record, "project")
                action = "Preserve the project handler. Verify the selected path, executable and owner decision."
            elif item not in selected:
                action = "Reconcile this required event with the retained project selection before changing a slot."
        elif item == "pre-push":
            evidence = facts[item]
            provider = evidence.get("provider", {})
            current = evidence["state"] == "active" and matches(provider)
            owner = evidence.get("owner", "unknown")
            action = ("Review the active policy with its owner and repeat with --push-owner and --coordinated."
                      if evidence["state"] == "active" else evidence["next"])
        elif is_client:
            rows = groups.get(item, [])
            evidence = rows
            action = "Review this exact registration and its provider in every client scope, then verify /hooks."
            if len(rows) == 1:
                row, = rows
                provider = row.get("provider", {})
                owner = row["ownership"]
                timeout = row.get("timeout_seconds")
                ready = bool(timeout and row.get("synchronous"))
                if item in ("preflight", "SessionStart"):
                    assignment = client.get("preflight", {})
                    ready = (ready and assignment.get("state") == "locally bound"
                             and timeout > provider.get("read_budget_seconds", assignment.get("budget_seconds", 0)))
                    evidence = [row, assignment]
                    if not ready:
                        action = "Check the assignment, session registration and outer timeout with the client owner."
                if item == "Stop":
                    completion = client.get("completion", {})
                    ready = ready and completion.get("configuration") == "configured"
                    evidence = [row, completion]
                    if not ready:
                        action = "Review completion inputs and observe an actual Stop continuation."
                if owner != "graphvon" and item in requirements.get("owners", {}):
                    owner = "operator identified"
                current = ready and matches(provider) and owner in ("graphvon", "operator identified")
                if ready and matches(provider) and not current:
                    action = "Identify the responsible registration owner in --requirements and confirm the loaded hook."
                alternative = (ready and row.get("review") in ("equivalent", "independent")
                               and "launcher_sha256" in provider and "python" not in provider)
            elif len(rows) > 1:
                action = "Resolve overlapping registrations with the client owner and inspect each scope again."
        elif item in facts["materials"]:
            material = facts["materials"][item]
            evidence = [material, record]
            present = (material.get("state") == "present" and material.get("matches_request") is not False
                       and record.get("local", {}).get("instance") == material.get("instance")
                       and "requested_file" not in material)
            current = (present and recorded(record, owner) and owner in ("project", "graphvon")
                       and material.get("sha256") == material.get("offered_sha256"))
            alternative = present and item != "license" and recorded(record, "project") and not current
            action = "Preserve the local file. Review the selected path, offered content and project decision."
            if item == "license":
                current = current and facts["notice"]["target_checked"]
                evidence = [*evidence, facts["notice"]]
                action = facts["notice"]["next"]
        identity = project_binding or content_digest([facts["checkout"], kit.get("manifest_sha256"), item, evidence])
        decision = requirements["alternatives"].get(item)
        accepted = bool(alternative and decision and decision["binding"] == identity)
        if alternative and not accepted:
            action = "Keep the project copy. Obtain the owner's decision for this exact binding and test it."
        roles[item] = {
            "state": "target" if current else "alternative pending" if alternative else "pending",
            "owner": owner, "version": provider.get("version") if provider else record.get("version"),
            "event": groups[item][0]["event"] if item in groups else linked[item][1] if item in linked else item,
            "provider": provider.get("python"), "binding": identity, "client": is_client,
            "timeout_seconds": timeout, "matches_target": current, "decision_applies": accepted,
            "expected_sha256": identity if current or accepted else None,
            "next": "Observe the required behavior in both processes." if current or accepted else action,
        }
        if item in linked:
            roles[item]["worktree"] = linked[item][0]["root"]
        if (evidence is None or is_client and not evidence
                or item == "pre-push" and facts[item]["state"] == "absent"
                or item in facts["materials"] and facts["materials"][item].get("state") == "absent"
                or item in EVENTS and facts["git"][item]["state"] == "absent"
                or item in commands and not commands[item].get("path")):
            roles[item]["state"] = "missing"
    return roles


def _upgrade_coverage(roles: dict, requirements: dict, examples: list[dict]) -> list[dict]:
    """Compare expectations from a separate input, including cases absent from both processes."""
    automatic = {(row["item"], row["process"], row["example_id"]): row
                 for row in examples if row["invocation"] == "automatic"}
    gaps = []
    for item, role in roles.items():
        cases = [case for case in requirements["cases"] if case["item"] == item]
        behavior = (role["client"] or item in ("cli", *EVENTS, "pre-push")
                    or item.startswith(("skill:", "cli:", "worktree:"))
                    or role["decision_applies"] or item in requirements["roles"])
        # A selected ordinary template may only need to be present.
        # Require actual use for a declared role, case or accepted substitute.
        role["requires_observation"] = bool(behavior or cases)
        missing = []
        event_type = role.get("event", item)
        decision = event_type in (*EVENTS, "pre-push", "PreToolUse", "preflight", "ai_docs")
        material_alternative = role["decision_applies"] and item.startswith(("template:", "skill:"))
        if decision:
            for outcome, effect in (("allowed", "applied"), ("refused", "prevented")):
                if not any((case["outcome"], case["effect"]) == (outcome, effect) for case in cases):
                    missing.extend({"item": item, "process": process, "outcome": outcome, "effect": effect,
                                    "reason": "Declare and observe both decision outcomes for this handler."}
                                   for process in ("existing", "fresh"))
        elif (item == "method" or material_alternative) and role["requires_observation"] and not any(
                (case["outcome"], case["effect"]) in (("invoked", "visible"), ("allowed", "applied"))
                for case in cases):
            # The loop below verifies every declared case in both processes.
            # A refusal alone cannot demonstrate use of the method or an approved alternative.
            missing.extend({"item": item, "process": process,
                            "reason": f"Declare and observe {item} use as invoked/visible or allowed/applied."}
                           for process in ("existing", "fresh"))
        elif not cases and behavior:
            missing.append({"item": item, "reason": "Define an applicable behavior case in --requirements."})
        for case in cases:
            for process in ("existing", "fresh"):
                event = automatic.pop((item, process, case["example_id"]), None)
                reason = None
                if not event:
                    reason = "Observe the automatic event in this process."
                elif not role["expected_sha256"] or event["loaded_sha256"] != role["expected_sha256"]:
                    reason = "Reconcile the loaded provider and the selected binding."
                elif role["client"] and (event["trusted"] is not True or event["enabled"] is not True
                        or not event["timeout_ms"] or event["timeout_ms"] != role["timeout_seconds"] * 1000
                        or event["elapsed_ms"] >= event["timeout_ms"]):
                    reason = "Check trust, activation and the loaded timeout with the client operator."
                elif (event["outcome"], event["effect"]) != (case["outcome"], case["effect"]):
                    reason = "Resolve the different decision or actual effect and repeat this example."
                elif event_type in ("Stop", "SessionStart") and event["effect"] != "visible":
                    reason = "Observe the visible continuation or startup context. This event cannot prove prevention."
                elif decision and event["outcome"] == "invoked":
                    reason = "Verify a handler decision and its effect, beyond invocation."
                if reason:
                    missing.append({**case, "process": process, "reason": reason})
        gaps.extend(missing)
        role["observed"] = bool(cases) and not missing
        if role["decision_applies"] and role["observed"]:
            role["state"] = "approved exception"
        if role["observed"] and role["expected_sha256"]:
            role["next"] = "Keep both observations with the current release and exact role binding."
        elif missing and role["expected_sha256"]:
            role["next"] = missing[0]["reason"]
        elif not behavior and not cases and role["matches_target"]:
            role["next"] = "Retain the verified selection and project material."
    for item, process, example in automatic:
        gaps.append({"item": item, "process": process, "example_id": example,
                     "reason": "Reconcile this extra automatic observation with the independent requirements."})
    return gaps


def _unselected_git_conflicts(facts: dict) -> dict[str, str]:
    """An enabled Git slot may fire even though the selection does not claim it."""
    selected = facts["request"].get("handlers", {})
    shared = facts["shared_pair"]
    result = {}
    for key, slot in facts["git"].items():
        if key in selected:
            continue
        if slot["state"] == "unknown":
            result[key] = "Have the Git owner identify this unreadable slot. Preserve the current selection."
            continue
        if not slot["executable"]:
            continue
        provider = slot.get("provider", {})
        if "python" not in provider:
            if slot.get("unresolved_graphvon_command"):
                result[key] = "Have the Git owner identify this ambiguous command before an affected change."
            continue  # An unrelated executable alone does not select Graphvon.
        # These roles require positive evidence from the existing Git
        # reader. An interrupted transition is never proof of inactivity.
        ready = provider.get("availability") == "files present" and provider.get("matches_wheel") is True
        if (slot["role"] == "inactive shared hook" and provider.get("shared_launcher")
                and shared.get("selected_here") is False and slot["ownership"] == "graphvon"
                and shared["recovery"].get("state") == "present"
                and shared["recovery"].get("phase") == "installed" and facts["linked"]["complete"]):
            # An older pair may be valid for its own members. Their actual
            # target versions and decisions are checked on separate roles.
            members = facts["linked"]["members"]
            if ready or (provider.get("availability") == "provider mismatch"
                         and provider.get("version") == shared["records"][key]["version"]
                         and members and all(m["setup"] for m in members.values())):
                continue
        if (ready and slot["role"] == "inactive inherited hook"
                and not provider.get("shared_launcher")):
            continue
        result[key] = ("Git can invoke this Graphvon launcher outside the selection. Preserve it and "
                       "have its owner reconcile the effective slot before the affected change.")
    return result


def upgrade_report(root: Path, runtime: Runtime, bundle: Path, profile: Path, settings: Path | None,
                   requirements: dict, observations: Path | None, entry: dict) -> dict:
    """Compare one release with all observed consumers without activating any client or hook."""
    def snapshot():
        return _snapshot(root, runtime, bundle, profile, None, settings, upgrade_entry=entry)

    facts = snapshot()
    observation = _file(observations) if observations else None
    if facts != snapshot() or observations and observation != _file(observations):
        return {"status": "unsettled", "binding": None, "complete": False,
                "notice": {"state": "unknown", "recorded": None, "file": "unknown", "target_checked": False,
                           "reason": "Inputs changed during inspection.",
                           "next": "Wait for the writer and inspect the original selection again."}}
    notice = _notice_scope(facts, requirements)
    facts = {**facts, "notice": notice}
    roles = _upgrade_roles(facts, requirements)
    binding = content_digest(["project upgrade", facts, requirements])
    pending = {}
    if not facts["linked"]["complete"]:
        pending["worktrees"] = "Reconcile every selected shared profile with the registered worktree inventory."
    if not requirements["specified"] or not requirements["roles"]:
        pending["requirements"] = "Supply the operator's independent roles and expected cases with --requirements."
    client = facts["codex"]
    if (not isinstance(client["inventory"], dict) or client["inventory"]["state"] != "present"
            or any(info["state"] != "present" and not (scope in ("project", "user") and info["state"] == "absent")
                   for scope, info in client["sources"].items())):
        pending["inventory"] = "Declare all applicable sources with --codex-settings and reconcile missing scopes."
    if facts["request"]["state"] != "specified" or facts["recovery"]["state"] != "present":
        pending["selection"] = "Reconcile the retained selection and finish any interrupted local adoption."
    events = []
    if observation:
        try:
            report = _json(observation[1])
            if type(report.get("version")) is not int or report["version"] != 2:
                raise ValueError
            observed = _examples(report, binding, upgrade=roles)
            if observed["state"] != "reported":
                pending["observations"] = "Repeat the examples for this release, selection and role inventory."
            else:
                events = observed["events"]
        except _UNAVAILABLE:
            pending["observations"] = "Check the version 2 observation format and each item against this inventory."
    gaps = _upgrade_coverage(roles, requirements, events)
    pending.update({item: row["next"] for item, row in roles.items()
                    if row["state"] not in ("target", "approved exception")})
    exceptions = sorted(item for item, row in roles.items() if row["state"] == "approved exception")
    # Keep discovery distinct from an obligation or a grant to change
    # a slot. Missing required handlers remain in roles and pending.
    if not notice["target_checked"]:
        if notice["state"] == "not selected":
            pending.setdefault("selection", notice["next"])
        else:
            pending["license"] = notice["next"]
    conflicts = _unselected_git_conflicts(facts)
    pending.update(conflicts)
    git_scope = {
        "declared": sorted(set(EVENTS).intersection(requirements["roles"])),
        "selected": sorted(facts["request"].get("handlers", {})),
        "profile": sorted(facts["profile"].get("handlers", {})),
        "journal": sorted(set(EVENTS).intersection(facts["records"])),
        "shared_member": facts["shared_pair"]["selected_here"],
        "shared_state": facts["shared_pair"]["recovery"]["state"],
        "shared_phase": facts["shared_pair"]["recovery"].get("phase"),
        "shared_complete": facts["linked"]["complete"],
        "conflicts": conflicts,
        "required": sorted(set(EVENTS).intersection(roles)),
        "unselected": {key: {"state": observed["state"], "ownership": observed["ownership"],
                             "role": observed["role"]}
                       for key, observed in facts["git"].items() if key not in roles},
    }
    complete = not pending and not gaps
    return {"status": ("upgrade pending" if not complete else
                       "verified with exceptions" if exceptions else "upgrade verified"),
            "binding": binding, "complete": complete, "roles": roles, "pending": pending,
            "coverage_gaps": gaps, "exceptions": exceptions,
            "git_scope": git_scope, "notice": notice, "same_attempt_verified": None,
            "limits": "Operator-reported automatic effects for these examples only. Confirm the independent "
                      "inventory and owner decisions separately. Matching text and process labels do not "
                      "identify one attempt or verify its recipient effect. No trust or authority granted."}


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
