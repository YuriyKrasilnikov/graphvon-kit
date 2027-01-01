"""Owned local pre-push launcher and explicit interruption recovery."""

from __future__ import annotations

import hashlib
import json
import os
from copy import deepcopy
from pathlib import Path
import shlex
import stat
import sys
import tempfile
import uuid

from .contracts import Refusal, content_digest, parse_json
from .issue_contracts import obj, text
from .push_check import InvalidInput, Unsupported, check_push, git, identity, policy_from_bytes, profile, read_ordinary, updates_from_bytes


PUSH_LAUNCHER_VERSION = 2


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _command(binding: dict, python: str, *, legacy: bool) -> bytes:
    args = [python]
    if not legacy:
        args.append("-B")
    args.extend(["-m", "graphvon.push_installation", "--installed", binding["installation_id"],
                 binding["checkout"], binding["git_directory"], binding["common_directory"],
                 binding["binding_path"], binding["launcher_path"]])
    return ("#!/bin/sh\nexec " + " ".join(shlex.quote(x) for x in args) + ' "$@"\n').encode()


def launcher(binding: dict, *, python: str | None = None) -> bytes:
    """Disable bytecode writes before the first import in the selected interpreter."""
    return _command(binding, python or sys.executable, legacy=False)


def _bound_launcher(binding: dict, python: str) -> bytes:
    """Recognize only the exact command recorded for this installation."""
    for legacy in (False, True):
        command = _command(binding, python, legacy=legacy)
        if sha(command) == binding["launcher_sha256"]:
            return command
    raise Refusal("Launcher identity differs.")


def _path(value) -> Path:
    try: path = Path(text(value))
    except (Refusal, TypeError, ValueError): raise InvalidInput("Explicit absolute path required.") from None
    if not path.is_absolute(): raise InvalidInput("Explicit absolute path required.")
    return path


def _absent(path: Path) -> bool:
    return not path.exists() and not path.is_symlink()


def _save(path: Path, value: dict, *, create: bool = False, expected: dict | None = None) -> None:
    temporary = None
    try:
        if create and not _absent(path): raise Refusal("Binding already exists.")
        if not create and (expected is None or _load(path) != expected): raise Refusal("Binding ownership changed.")
        fd, temporary = tempfile.mkstemp(prefix=".push-binding-", dir=path.parent)
        with os.fdopen(fd, "wb") as stream:
            stream.write((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())
            stream.flush(); os.fsync(stream.fileno())
        if create:
            os.link(temporary, path, follow_symlinks=False); os.unlink(temporary)
        else:
            if _load(path) != expected: raise Refusal("Binding ownership changed.")
            os.replace(temporary, path)
        temporary = None
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(directory)
        finally: os.close(directory)
    except OSError: raise Refusal("Binding persistence unavailable.") from None
    finally:
        if temporary is not None:
            try: os.unlink(temporary)
            except OSError: pass


def _load(path: Path) -> dict:
    try: value = parse_json(read_ordinary(path).decode("utf-8"))
    except UnicodeError: raise Refusal("Invalid binding.") from None
    obj(value, {"version", "installation_id", "checkout", "git_directory", "common_directory", "policy_path", "policy_sha256", "launcher_path", "launcher_sha256", "binding_path", "lifecycle"})
    if type(value["version"]) is not int or value["version"] != 1 or value["lifecycle"] not in {"installing", "active", "removing"}: raise Refusal("Invalid binding.")
    for key in value:
        if key != "version": text(value[key])
    return value


def _owned(binding: dict, root: Path, gitdir: Path, common: Path, binding_path: Path, hook: Path,
           expected: str, *, python: str | None = None) -> bytes:
    expected_values = {"installation_id": expected, "checkout": str(root), "git_directory": str(gitdir), "common_directory": str(common),
                       "binding_path": str(binding_path), "launcher_path": str(hook)}
    if any(binding[key] != value for key, value in expected_values.items()): raise Refusal("Installation identity differs.")
    generated = _bound_launcher(binding, python or sys.executable)
    if not _absent(hook):
        if read_ordinary(hook) != generated or not (os.lstat(hook).st_mode & 0o111): raise Refusal("Foreign or modified hook.")
    return generated


def inspect_binding(root: Path, gitdir: Path, common: Path, hook: Path) -> dict:
    """Identify an existing local launcher without running its interpreter or exposing policy text."""
    binding_path = gitdir / "graphvon" / "push-binding.json"
    binding = _load(binding_path)
    command = shlex.split(read_ordinary(hook).decode())
    if (hook != common / "hooks/pre-push" or binding["lifecycle"] != "active"
            or len(command) < 3 or not Path(command[2]).is_absolute()):
        raise Refusal("Check the effective pre-push slot and finish the original installation or removal.")
    python = command[2]
    _owned(binding, root, gitdir, common, binding_path, hook, binding["installation_id"], python=python)
    policy = read_ordinary(_path(binding["policy_path"]))
    if sha(policy) != binding["policy_sha256"]:
        raise Refusal("Policy binding changed.")
    policy_from_bytes(policy, root)
    return {"python": python, "policy_sha256": binding["policy_sha256"],
            "policy_binding": content_digest([binding["policy_path"], binding["policy_sha256"]])}


def plan_transfer(root: Path, gitdir: Path, common: Path, python: Path) -> dict:
    """Bind the exact new command, including a format change at an unchanged interpreter path."""
    from .adoption_state import read, stamp

    hook = common / "hooks/pre-push"
    path = gitdir / "graphvon/push-binding.json"
    before, installed = read(path), read(hook)
    current = inspect_binding(root, gitdir, common, hook)
    binding = _load(path)
    policy = read(_path(binding["policy_path"]))
    if (not python.is_absolute() or not os.access(hook, os.X_OK) or policy is None
            or sha(policy.data) != binding["policy_sha256"] or not before or not installed
            or parse_json(before.data.decode()) != binding or sha(installed.data) != binding["launcher_sha256"]):
        raise Refusal("Reconcile the pre-push launcher, policy and owner before transferring it.")
    return {**current, "root": str(root), "git_directory": str(gitdir), "target": str(python),
            "binding_mode": before.mode, "launcher_mode": installed.mode,
            "policy_instance": stamp(policy), "binding_instance": stamp(before), "launcher_instance": stamp(installed),
            "binding": content_digest(binding), "launcher": binding["launcher_sha256"],
            "target_launcher": sha(launcher(binding, python=str(python)))}


def _transfer_commands(plan: dict, binding: dict) -> tuple[bytes, bytes]:
    previous = {**binding, "launcher_sha256": plan["launcher"]}
    if (content_digest(previous) != plan["binding"]
            or binding["launcher_sha256"] not in (plan["launcher"], plan["target_launcher"])):
        raise Refusal("Restore the approved pre-push binding before resuming the transfer.")
    original = _bound_launcher(previous, plan["python"])
    command = launcher(binding, python=plan["target"])
    if sha(command) != plan["target_launcher"]:
        raise Refusal("The approved target command differs. Preserve both files and review the original transfer.")
    return original, command


def require_target_launcher(plan: dict) -> None:
    """Check a retained command decision before starting any dependent work."""
    binding = _load(Path(plan["git_directory"]) / "graphvon/push-binding.json")
    _transfer_commands(plan, binding)


def transfer(common: Path, plan: dict, *, recheck) -> None:
    """Reconcile an approved transfer under the common writer, including a lost publication reply."""
    from .adoption_state import File, _change, inspect_destination, read, same_file, stamp

    root, gitdir = Path(plan["root"]), Path(plan["git_directory"])
    path, hook = gitdir / "graphvon/push-binding.json", common / "hooks/pre-push"
    for destination in (path, hook):
        inspect_destination(destination, "Pre-push transfer")
    before, installed = read(path), read(hook)
    binding = _load(path)
    previous = {**binding, "launcher_sha256": plan["launcher"]}
    updated = {**binding, "launcher_sha256": plan["target_launcher"]}
    original, command = _transfer_commands(plan, binding)
    if (before is None or installed is None or not os.access(hook, os.X_OK)
            or before.mode != plan["binding_mode"] or installed.mode != plan["launcher_mode"]
            or (binding == previous and stamp(before) != plan["binding_instance"])
            or (installed.data != command and (binding != previous
                or stamp(installed) != plan["launcher_instance"] or installed.data != original))):
        raise Refusal("Pre-push transfer conflicts with the approved installation. Preserve both files.")

    def check():
        recheck()
        policy = read(_path(binding["policy_path"]))
        if (policy is None or stamp(policy) != plan["policy_instance"]
                or sha(policy.data) != binding["policy_sha256"]
                or before.mode != plan["binding_mode"] or installed.mode != plan["launcher_mode"]
                or not same_file(before, read(path)) or not same_file(installed, read(hook))):
            raise Refusal("Pre-push inputs changed. Restore the approved policy and reconcile the installation.")
        policy_from_bytes(policy.data, root)

    check()
    if installed.data != command:
        installed = _change(hook, installed, File(command, plan["launcher_mode"]), location="Pre-push launcher",
                            recheck=check)
        check()
    # A new launcher cannot pass the old binding. Only the matching approved
    # operation may finish this interval after interruption.
    if binding != updated:
        data = (json.dumps(updated, ensure_ascii=False, indent=2) + "\n").encode()
        before = _change(path, before, File(data, plan["binding_mode"]), location="Pre-push binding", recheck=check)
    check()
    current = inspect_binding(root, gitdir, common, hook)
    if current["python"] != plan["target"] or current["policy_binding"] != plan["policy_binding"]:
        raise Refusal("Unconfirmed pre-push transfer. Recheck the original installation and policy.")
    check()


def _install_hook(hook: Path, data: bytes) -> None:
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".graphvon-launcher-", dir=hook.parent)
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o700)
            stream.write(data); stream.flush(); os.fsync(stream.fileno())
        os.link(temporary, hook, follow_symlinks=False)
        os.unlink(temporary); temporary = None
        directory = os.open(hook.parent, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(directory)
        finally: os.close(directory)
    except OSError: raise Refusal("Hook installation unavailable.") from None
    finally:
        if temporary is not None:
            try: os.unlink(temporary)
            except OSError: pass


def _partial(path: Path, expected: str) -> dict:
    """Report only attributable observed lifecycle state after a failed mutation."""
    state = "unknown"
    try:
        observed = _load(path)
        if observed["installation_id"] == expected: state = observed["lifecycle"]
    except (Refusal, OSError, ValueError, TypeError):
        pass
    return {"status": "unavailable", "installation_id": expected,
            "observed_lifecycle": state, "installation_verified": False}


def _unlink_owned(path: Path, expected: bytes) -> None:
    if read_ordinary(path) != expected: raise Refusal("Owned file changed.")
    path.unlink()
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try: os.fsync(directory)
    finally: os.close(directory)


def lifecycle(operation: str, request: dict) -> dict:
    try:
        if operation == "install":
            obj(request, {"version", "checkout", "policy", "intent"}, {"expected_installation_id"})
            allowed = {"create", "verify", "finish_install", "update_policy"}
        elif operation == "uninstall":
            obj(request, {"version", "checkout", "intent", "expected_installation_id"}); allowed = {"remove", "finish_removal"}
        else: raise InvalidInput("Invalid lifecycle operation.")
        if type(request["version"]) is not int or request["version"] != 1 or request["intent"] not in allowed: raise InvalidInput("Invalid lifecycle request.")
    except Refusal: raise InvalidInput("Invalid lifecycle request.") from None
    intent = request["intent"]
    if (intent == "create") != ("expected_installation_id" not in request): raise InvalidInput("Installation identity required.")
    root, gitdir, common = identity(_path(request["checkout"]))
    profile(root, gitdir, common)
    if git(root, "config", "--name-only", "--get-regexp", r"^core\.hookspath$", allow_missing=True).strip(): raise Unsupported("Configured hook path unsupported.")
    hook = common / "hooks" / "pre-push"; binding_path = gitdir / "graphvon" / "push-binding.json"
    if hook.parent.is_symlink() or not hook.parent.is_dir(): raise Unsupported("Unsupported hook directory.")
    if intent == "create":
        policy_path = _path(request["policy"]); data = read_ordinary(policy_path); policy_from_bytes(data, root)
        if not _absent(hook) or not _absent(binding_path): raise Unsupported("Hook slot or binding occupied.")
        try: binding_path.parent.mkdir(mode=0o700, exist_ok=True)
        except OSError: raise Refusal("Binding directory unavailable.") from None
        if binding_path.parent.is_symlink() or not binding_path.parent.is_dir(): raise Refusal("Unsupported binding directory.")
        binding = {"version": 1, "installation_id": str(uuid.uuid4()), "checkout": str(root), "git_directory": str(gitdir),
                   "common_directory": str(common), "policy_path": str(policy_path), "policy_sha256": sha(data),
                   "launcher_path": str(hook), "binding_path": str(binding_path), "lifecycle": "installing", "launcher_sha256": ""}
        binding["launcher_sha256"] = sha(launcher(binding))
        try:
            _save(binding_path, binding, create=True)
            _install_hook(hook, launcher(binding))
            _owned(binding, root, gitdir, common, binding_path, hook, binding["installation_id"])
            previous = deepcopy(binding); binding["lifecycle"] = "active"; _save(binding_path, binding, expected=previous)
        except (Refusal, OSError):
            return _partial(binding_path, binding["installation_id"])
        return {"status": "active", "installation_id": binding["installation_id"]}
    binding = _load(binding_path); expected = text(request["expected_installation_id"])
    recorded = _owned(binding, root, gitdir, common, binding_path, hook, expected)
    state = binding["lifecycle"]
    if intent in {"verify", "update_policy"} and (state != "active" or _absent(hook)): raise Refusal("Installation is not active.")
    if intent == "finish_install":
        if state != "installing": raise Refusal("No interrupted installation.")
        if recorded != launcher(binding):
            raise Refusal("The pending installation has a legacy command. Review it with its original owner.")
        data = read_ordinary(_path(binding["policy_path"]))
        if sha(data) != binding["policy_sha256"]: raise Refusal("Policy changed.")
        policy_from_bytes(data, root)
        try:
            if _absent(hook): _install_hook(hook, launcher(binding))
            _owned(binding, root, gitdir, common, binding_path, hook, expected)
            previous = deepcopy(binding); binding["lifecycle"] = "active"; _save(binding_path, binding, expected=previous)
        except (Refusal, OSError):
            return _partial(binding_path, expected)
    elif intent == "verify":
        data = read_ordinary(_path(binding["policy_path"]))
        if str(_path(request["policy"])) != binding["policy_path"] or sha(data) != binding["policy_sha256"]: raise Refusal("Policy binding changed.")
        policy_from_bytes(data, root)
    elif intent == "update_policy":
        policy_path = _path(request["policy"]); data = read_ordinary(policy_path); policy_from_bytes(data, root)
        _owned(binding, root, gitdir, common, binding_path, hook, expected)
        previous = deepcopy(binding); binding["policy_path"] = str(policy_path); binding["policy_sha256"] = sha(data)
        try: _save(binding_path, binding, expected=previous)
        except (Refusal, OSError): return _partial(binding_path, expected)
    elif intent in {"remove", "finish_removal"}:
        if intent == "remove" and (state != "active" or _absent(hook)): raise Refusal("No active installation.")
        if intent == "finish_removal" and state != "removing": raise Refusal("No interrupted removal.")
        try:
            if intent == "remove":
                previous = deepcopy(binding); binding["lifecycle"] = "removing"; _save(binding_path, binding, expected=previous)
            if not _absent(hook):
                command = _owned(binding, root, gitdir, common, binding_path, hook, expected)
                _unlink_owned(hook, command)
            current = _load(binding_path); _owned(current, root, gitdir, common, binding_path, hook, expected)
            current_bytes = read_ordinary(binding_path)
            if parse_json(current_bytes.decode("utf-8")) != current: raise Refusal("Binding ownership changed.")
            _unlink_owned(binding_path, current_bytes)
        except (Refusal, OSError):
            return _partial(binding_path, expected)
        return {"status": "removed", "installation_id": expected}
    return {"status": "active", "installation_id": expected}


def _linked_pre_push(root: Path, gitdir: Path, common: Path, update_stream: bytes) -> dict:
    """Check this checkout's send selection without inheriting another owner's policy."""
    from .git_docs import action_subject, check_action, read_action_profile

    selected = read_action_profile(root)
    subject = action_subject(root, "send", {"updates": update_stream.hex()})
    result = check_action(root, "send", subject)
    unselected = result["status"] == "inactive" and (selected is None or "send" not in selected.get("pre_action", {}))
    if not unselected and result["status"] != "checked":
        raise Refusal("Current project send authority or required material is unavailable.")

    if not unselected:
        width = profile(root, gitdir, common)
        for _, new, remote, _ in updates_from_bytes(update_stream, width):
            if new == b"0" * width:
                continue
            revision = new.decode("ascii")
            kind = git(root, "cat-file", "-t", revision).strip()
            if remote.startswith(b"refs/heads/") and kind != b"commit":
                raise Refusal("Branch target is not a commit.")
            if remote.startswith(b"refs/tags/"):
                # The supported send profile permits tags that ultimately name commits.
                git(root, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}")
            if check_action(root, "send", subject, revision=revision)["status"] != "checked":
                raise Refusal("Current project send authority or required material is unavailable.")
    if read_action_profile(root) != selected:
        raise Refusal("Project send selection changed during the check.")
    return {"status": "not_adopted" if unselected else "checked", "invocation": "installed", "installation_verified": False}


def installed_pre_push(installation_id: str, adopted_root: str, adopted_git_directory: str, adopted_common_directory: str,
                       binding_path: str, launcher_path: str, remote_name: str, remote_location: str, update_stream: bytes) -> dict:
    root, gitdir, common = identity(Path.cwd())
    if str(common) == adopted_common_directory and str(gitdir) != adopted_git_directory:
        return _linked_pre_push(root, gitdir, common, update_stream)
    if str(root) != adopted_root or str(gitdir) != adopted_git_directory or str(common) != adopted_common_directory: raise Refusal("Checkout identity differs.")
    binding_file, hook = _path(binding_path), _path(launcher_path)
    binding = _load(binding_file); _owned(binding, root, gitdir, common, binding_file, hook, installation_id)
    if binding["lifecycle"] != "active" or _absent(hook): raise Refusal("Installation inactive.")
    data = read_ordinary(_path(binding["policy_path"]))
    if sha(data) != binding["policy_sha256"]: raise Refusal("Policy binding changed.")
    policy = policy_from_bytes(data, root)
    result = check_push(root, policy, update_stream)
    result.update(invocation="installed", installation_verified=True)
    return result


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        if len(args) != 9 or args[0] != "--installed": raise Refusal("Invalid installed invocation.")
        result = installed_pre_push(*args[1:], sys.stdin.buffer.read())
        print(json.dumps(result, ensure_ascii=False))
        if result["status"] == "literal_found": return 1
        return 0 if result["status"] in {"checked", "not_adopted"} else 2
    except InvalidInput:
        print(json.dumps({"status": "invalid_input", "invocation": "installed", "installation_verified": False}))
        return 2
    except Unsupported:
        print(json.dumps({"status": "unsupported", "invocation": "installed", "installation_verified": False}))
        return 2
    except (Refusal, OSError, ValueError, TypeError, RecursionError):
        print(json.dumps({"status": "unavailable", "invocation": "installed", "installation_verified": False}))
        return 2


if __name__ == "__main__": raise SystemExit(main())
