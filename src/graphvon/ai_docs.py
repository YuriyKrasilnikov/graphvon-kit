"""Select and run a project documentation check for native Codex patches.

Selection consumes observed definitions and current project decisions without
installing anything. The handler can veto a patch or return the neutral native
response. Assignment, trust and evidence of actual execution remain separate.
"""

from __future__ import annotations

from dataclasses import InitVar, dataclass, field
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Literal, Mapping, Sequence

from . import hook, patches
from .contracts import Refusal, content_digest, parse_json


def _binding_digest(profile: dict) -> str:
    """Bind the patch prerequisites, excluding unrelated Git rules and bookkeeping."""
    return content_digest({
        "version": profile["version"],
        "root": profile["root"],
        "method": profile["method"],
        "method_sha256": profile["method_sha256"],
        "templates": profile["templates"],
        "handlers": {
            event: {"path": handler["path"], "sha256": handler["sha256"]}
            for event, handler in profile["handlers"].items()
        },
    })


@dataclass(frozen=True)
class ReviewedHook:
    """Snapshot the assessed PreToolUse group and its validated project bindings."""

    source: str
    profile: InitVar[dict]
    definition: InitVar[dict]
    role: Literal["equivalent", "independent"]
    binding_sha256: str = field(init=False)
    definition_sha256: str = field(init=False)

    def __post_init__(self, profile: dict, definition: dict) -> None:
        object.__setattr__(self, "binding_sha256", _binding_digest(profile))
        object.__setattr__(self, "definition_sha256", content_digest(definition))


@dataclass(frozen=True)
class Selection:
    action: Literal["propose", "reuse", "conflict"]
    source: str | None
    reason: str


def _supported(profile: dict, method: bytes) -> bool:
    """Check the two versions independently against the same source bytes."""
    if (not isinstance(profile, dict) or type(profile.get("version")) is not int
            or profile["version"] != 1 or not isinstance(method, bytes)
            or sha256(method).hexdigest() != profile.get("method_sha256")):
        return False
    from .method import parse_method

    try:
        return parse_method(method.decode("utf-8")).version == 1
    except ValueError:
        return False


def _synchronous(group: dict) -> bool:
    commands = group.get("hooks")
    if not isinstance(commands, list) or len(commands) != 1:
        return False
    command = commands[0]
    return (
        isinstance(command, dict) and command.get("type") == "command"
        and isinstance(command.get("command"), str) and bool(command["command"].strip())
        and command.get("async", False) is False
        and type(command.get("timeout", 10)) is int and command.get("timeout", 10) > 0
    )


def select_check(
    profile: dict, settings: Mapping[str, dict], *, method: bytes,
    reviewed: Sequence[ReviewedHook] = (),
) -> Selection:
    """Compare a validated profile with parsed hook documents by source.

    Supply the selected method bytes and the complete applicable set, including
    empty documents for observed absence. Unknown definitions and uncertain
    matcher overlap need a decision.
    A command name or a declaration alone never establishes equivalence.
    """
    if not _supported(profile, method):
        return Selection("conflict", None, "Ask the maintainer to verify the method version and binding.")
    conflict = (
        "The maintainer must resolve PreToolUse overlap for apply_patch "
        "before changing the project registration."
    )
    if not settings:
        return Selection("conflict", None, conflict)
    try:
        binding = _binding_digest(profile) if reviewed else None
    except (KeyError, AttributeError, TypeError, ValueError):
        return Selection("conflict", None, "Ask the maintainer to verify the assessed project bindings.")
    equivalent = None
    for source, document in settings.items():
        hooks = document.get("hooks", {}) if isinstance(document, dict) else None
        groups = hooks.get("PreToolUse", []) if isinstance(hooks, dict) else None
        if not isinstance(groups, list):
            return Selection("conflict", source, conflict)
        seen = set()
        for group in groups:
            matcher = group.get("matcher") if isinstance(group, dict) else None
            if matcher != "^apply_patch$":
                # Only a distinct, anchored literal is known to be disjoint.
                if isinstance(matcher, str) and re.fullmatch(r"\^[A-Za-z0-9_]+\$", matcher):
                    continue
                return Selection("conflict", source, conflict)
            if not _synchronous(group):
                return Selection("conflict", source, conflict)
            digest = content_digest(group)
            matches = [
                item.role for item in reviewed
                if item.source == source and item.binding_sha256 == binding
                and item.definition_sha256 == digest
            ]
            if digest in seen or len(matches) != 1:
                return Selection("conflict", source, conflict)
            seen.add(digest)
            if matches[0] == "independent":
                continue
            if matches[0] != "equivalent" or equivalent is not None:
                return Selection("conflict", source, conflict)
            equivalent = source
    if equivalent is not None:
        return Selection("reuse", equivalent, "Keep the reviewed PreToolUse check for apply_patch.")
    return Selection(
        "propose", "integrations/codex/hooks.json",
        "No equivalent covers apply_patch. Review the project registration and verify activation.",
    )


def _git(cwd: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(cwd), "--literal-pathspecs", *args],
        capture_output=True, check=True, timeout=2,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0",
             "GIT_NO_REPLACE_OBJECTS": "1"},
    ).stdout


def _targets(command: str, cwd: Path, root: Path) -> dict[Path, patches._Operation]:
    """Use the native grammar and path checks without manufacturing grants."""
    patches._directory(root)
    patches._directory(cwd)
    if os.name != "posix" or not cwd.is_relative_to(root):
        raise Refusal("Unsupported checkout.")
    targets = {}
    for operation in patches._parse(command):
        paths = [operation.path]
        if isinstance(operation, patches._Update) and operation.move_to is not None:
            paths.append(operation.move_to)
        for index, name in enumerate(paths):
            path = patches._resolve(name, cwd, root)
            # A cancelled path component could conceal a link or an extra
            # directory creation. Leading parents from a real cwd are safe.
            parts = Path(name).parts
            if any(part == ".." and i and parts[i - 1] != ".." for i, part in enumerate(parts)):
                raise Refusal("Ambiguous patch path.")
            exists, _ = patches._observe(path, root)
            if not exists and index == 0 and not isinstance(operation, patches._Add):
                raise Refusal("Missing patch source.")
            if path in targets:
                raise Refusal("Repeated endpoint.")
            targets[path] = operation
    if any(parent in targets for path in targets for parent in path.parents):
        raise Refusal("Overlapping patch endpoints.")
    return targets


def _matches_index(root: Path, path: Path, contents: bytes) -> bool:
    """Use one ordinary stage-zero blob as a byte reference, never as permission."""
    relative = path.relative_to(root).as_posix()
    try:
        entry = _git(root, "ls-files", "--stage", "-z", "--", relative)
        header, _, name = entry.partition(b"\t")
        if name != os.fsencode(relative) + b"\0":
            return False
        mode, oid, stage = header.split()
        if mode != b"100644" or stage != b"0":
            return False
        return _git(root, "cat-file", "blob", oid.decode("ascii")) == contents
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _exact_repair(
    root: Path, profile: dict, targets: dict[Path, patches._Operation],
) -> bool:
    if len(targets) != 1:
        return False
    path, operation = next(iter(targets.items()))
    if not isinstance(operation, patches._Add) or not operation.contents.strip() or "\0" in operation.contents:
        return False
    templates = {root / name for name in profile["templates"].values()}
    if path not in templates or patches._observe(path, root) != (False, ()):
        return False
    # A staged check alone cannot show that the other templates still exist
    # in the worktree. Never extend this exception to a handler or Git state.
    if path.is_relative_to(root / ".git") or any(
        path == Path(handler["path"]) for handler in profile["handlers"].values()
    ):
        return False
    if any(not patches._observe(other, root)[0] for other in templates - {path}):
        return False
    return _matches_index(root, path, operation.contents.encode("utf-8"))


def _template_remains(path: Path, update: patches._Update) -> bool:
    """Check the resulting text for exact, ordered native update chunks.

    Keep unmatched lines from the working file. Do not guess at fuzzy matches
    or modify the file to determine what a patch would leave behind.
    """
    source = path.read_bytes().decode("utf-8").split("\n")
    if source[-1] == "":
        source.pop()
    source = [line.removesuffix("\r") for line in source]

    def locate(pattern: list[str], start: int, at_end: bool = False) -> int:
        last = len(source) - len(pattern)
        if at_end:
            start = max(start, last)
        for index in range(start, last + 1):
            if source[index] == pattern[0] and source[index:index + len(pattern)] == pattern:
                return index
        raise Refusal("No exact match for the template update.")

    cursor = 0
    result = []
    appended = []
    for chunk in update.chunks:
        if chunk.context is not None:
            after_anchor = locate([chunk.context], cursor) + 1
            result.extend(source[cursor:after_anchor])
            cursor = after_anchor
        old = [line.text for line in chunk.lines if line.kind != "add"]
        new = [line.text for line in chunk.lines if line.kind != "remove"]
        if not old:
            appended.extend(new)
            continue
        start = locate(old, cursor, chunk.at_end)
        result.extend(source[cursor:start])
        result.extend(new)
        cursor = start + len(old)
    result.extend(source[cursor:])
    result.extend(appended)
    return any(line.strip() for line in result) and all("\0" not in line for line in result)


def _proposed_gap(root: Path, profile: dict, targets: dict[Path, patches._Operation]) -> str | None:
    """Test both endpoints under the original bindings, before a writer runs."""
    if root / profile["method"] in targets:
        return "The patch changes the bound method. Review and rebind it separately."
    for event, handler in profile["handlers"].items():
        if Path(handler["path"]) in targets:
            return f"The patch changes the required {event} handler. Restore its verified binding separately."
    if any(path.is_relative_to(root / ".git") for path in targets):
        return "The patch changes Git metadata. Verify the checkout and handler bindings separately."
    for key, name in profile["templates"].items():
        operation = targets.get(root / name)
        if operation is None:
            continue
        if isinstance(operation, patches._Update) and operation.move_to is None:
            try:
                if _template_remains(root / name, operation):
                    continue
            except (Refusal, OSError, UnicodeError):
                return (
                    f"Cannot verify the update to required template {key}. "
                    "Read the current UTF-8 file and use exact, ordered patch context."
                )
        if isinstance(operation, patches._Add) and operation.contents.strip() and "\0" not in operation.contents:
            continue
        return f"The patch would remove, move or invalidate required template {key}. Keep it in place."
    return None


def _deny(reason: str) -> dict:
    return hook._deny("Graphvon documentation check. " + reason)


@dataclass(frozen=True)
class PatchObservation:
    """Separate a selected handler's response from the actual target state."""

    call: Literal["unknown", "inactive", "skipped", "repeated", "invalid", "neutral", "deny"]
    effect: Literal["unknown", "unchanged", "applied", "different"]


def assess_observation(
    *, loaded: bool | None, responses: Sequence[str | None],
    before: Mapping[str, bytes | None], proposed: Mapping[str, bytes | None],
    after: Mapping[str, bytes | None] | None,
) -> PatchObservation:
    """Compare one observed event and its complete endpoint readbacks.

    The operator supplies the loaded state and only this handler's calls for
    that event. A missing response is None. In file snapshots None means an
    observed absence. A partial readback cannot confirm an unchanged target.
    """
    call = "unknown"
    if loaded is False and not responses:
        call = "inactive"
    elif loaded is True:
        if not responses:
            call = "skipped"
        elif len(responses) != 1:
            call = "repeated"
        else:
            call = "invalid"
            try:
                output = parse_json(responses[0])
            except Refusal:
                output = None
            if output == {}:
                call = "neutral"
            elif isinstance(output, dict) and isinstance(output.get("hookSpecificOutput"), dict):
                reason = output["hookSpecificOutput"].get("permissionDecisionReason")
                if isinstance(reason, str) and reason.strip() and output == hook._deny(reason):
                    call = "deny"

    effect = "unknown"
    if (before and before != proposed and after is not None
            and before.keys() == proposed.keys() == after.keys()):
        if after == before:
            effect = "unchanged"
        elif after == proposed:
            effect = "applied"
        else:
            effect = "different"
    return PatchObservation(call, effect)


def _check() -> dict:
    try:
        event = parse_json(sys.stdin.read())
        if (isinstance(event, dict) and event.get("hook_event_name") == "PreToolUse"
                and isinstance(event.get("tool_name"), str) and event["tool_name"]
                and event["tool_name"] != "apply_patch"):
            return {}
        cwd, command = hook._event_fields(event)
    except (Refusal, ValueError, OSError):
        return _deny("Invalid native patch event. Verify the PreToolUse registration.")
    try:
        root = Path(os.fsdecode(_git(cwd, "rev-parse", "--show-toplevel")).removesuffix("\n"))
        targets = _targets(command, cwd, root)
    except (Refusal, ValueError, OSError, subprocess.SubprocessError):
        return _deny("Unsupported patch or checkout. Check the native operations and their paths.")

    from .git_docs import check_setup, read_profile

    try:
        profile = read_profile(root)
        if Path(profile["root"]) != root:
            raise ValueError
        gaps = check_setup(root, staged=False)
        method = root / profile["method"]
        if not patches._observe(method, root)[0] or not _supported(profile, method.read_bytes()):
            return _deny("The bound method is missing, unsupported or changed. Verify its version and binding.")
    except (Refusal, ValueError, OSError):
        return _deny("Invalid project profile. Verify the active method and checkout binding.")
    if not isinstance(gaps, list) or any(not isinstance(gap, str) or not gap.strip() for gap in gaps):
        return _deny("Setup verification is unavailable. Verify the Git documentation check.")
    if gaps:
        if len(gaps) == 1 and _exact_repair(root, profile, targets) and check_setup(root, staged=True) == []:
            return {}
        detail = " ".join(gaps)
        if str(root) in detail or re.search(r"""(?:^|[\s"'=(])/""", detail):
            detail = "A required template or Git handler failed verification. Inspect the local setup report."
        return _deny(
            detail + " Separately restore the verified prerequisite and recheck setup. "
            "A patch repair must add only the missing template with its exact indexed contents."
        )
    gap = _proposed_gap(root, profile, targets)
    return _deny(gap) if gap else {}


def main() -> int:
    try:
        result = _check()
    except Exception:
        # Never put an exception, a private locator or patch contents in the response.
        result = _deny("The check is unavailable. Verify the installation and project setup.")
    json.dump(result, sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
