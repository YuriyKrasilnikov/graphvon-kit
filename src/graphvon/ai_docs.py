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
import time
from typing import Literal, Mapping, Sequence
import unicodedata

from . import hook, patches
from .contracts import Refusal, content_digest, parse_json


def _binding_digest(profile: dict) -> str:
    """Bind the patch prerequisites, excluding unrelated Git rules and bookkeeping."""
    binding = {
        "version": profile["version"],
        "root": profile["root"],
        "method": profile["method"],
        "method_sha256": profile["method_sha256"],
        "templates": profile["templates"],
        "handlers": {
            event: {"path": handler["path"], "sha256": handler["sha256"]}
            for event, handler in profile["handlers"].items()
        },
    }
    if profile["version"] == 2:
        binding["project_templates"] = profile["project_templates"]
        binding["selected_events"] = profile["selected_events"]
    if profile.get("pre_action", {}).get("edit") is not None:
        binding["pre_action"] = profile["pre_action"]["edit"]
        binding["sources"] = profile.get("sources", {})
    return content_digest(binding)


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
            or profile["version"] not in (1, 2) or not isinstance(method, bytes)
            or sha256(method).hexdigest() != profile.get("method_sha256")):
        return False
    from .method import parse_method

    try:
        if profile["version"] == 2:
            from .git_docs import validate_profile

            validate_profile(profile, Path(profile["root"]))
        return parse_method(method.decode("utf-8")).version == 1
    except (KeyError, TypeError, ValueError):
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


def _usable_template(contents: bytes | str) -> bool:
    try:
        text = contents.decode("utf-8") if isinstance(contents, bytes) else contents
    except UnicodeDecodeError:
        return False
    has_text = False
    for char in text:
        if char.isspace():
            continue
        if unicodedata.category(char) == "Cc":
            return False
        if char.isprintable():
            has_text = True
    return has_text


def _broken_templates(root: Path, profile: dict) -> dict[str, bytes | None]:
    """Check working bytes even when setup reports only missing files."""
    broken = {}
    for key, name in profile["templates"].items():
        path = root / name
        exists, _ = patches._observe(path, root)
        contents = path.read_bytes() if exists else None
        if contents is None or not _usable_template(contents):
            broken[key] = contents
    return broken


def _matches_index(root: Path, path: Path, contents: bytes) -> bool:
    """Use one ordinary stage-zero blob as a byte reference, never as permission."""
    relative = path.relative_to(root).as_posix()
    try:
        entry = _git(root, "ls-files", "--stage", "-z", "--", relative)
        header, _, name = entry.partition(b"\t")
        if name != os.fsencode(relative) + b"\0":
            return False
        match = re.fullmatch(rb"100644 ([0-9a-f]{40}|[0-9a-f]{64}) 0", header)
        if not match:
            return False
        reference = _git(root, "cat-file", "blob", match[1].decode("ascii"))
        return _usable_template(reference) and reference == contents
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _whole_replacement(update: patches._Update, source: bytes) -> bytes | None:
    """Accept one exact removal of the entire input followed by literal additions."""
    if update.move_to is not None or len(update.chunks) != 1:
        return None
    chunk = update.chunks[0]
    if chunk.context is not None:
        return None
    removed = []
    added = []
    for line in chunk.lines:
        if line.kind == "remove" and not added:
            removed.append(line.text.encode("utf-8"))
        elif line.kind == "add":
            added.append(line.text.encode("utf-8"))
        else:
            return None
    original = source.removesuffix(b"\n").split(b"\n") if source else []
    # Do not infer a missing match or how a trailing empty addition is written.
    if removed != original or not added or not added[-1]:
        return None
    return b"\n".join(added) + b"\n"


def _exact_repair(
    root: Path, profile: dict, targets: dict[Path, patches._Endpoint],
    broken: dict[str, bytes | None],
) -> bool:
    if len(targets) != 1 or len(broken) != 1:
        return False
    key, source = next(iter(broken.items()))
    path = root / profile["templates"][key]
    target = targets.get(path)
    if target is None or target.missing_parents:
        return False
    operation = target.operation
    if isinstance(operation, patches._Add):
        # Replacing an existing file still needs a separate replacement grant.
        contents = operation.contents.encode("utf-8")
    elif isinstance(operation, patches._Update) and source is not None:
        contents = _whole_replacement(operation, source)
    else:
        return False
    return contents is not None and _matches_index(root, path, contents)


def _verified_repair(root: Path, profile: dict, cwd: Path, command: str) -> dict[str, bytes]:
    """Observe the sole exact restoration supported by the native patch route."""
    from .git_docs import check_setup

    targets, directories = patches._endpoints(command, cwd, root)
    broken = _broken_templates(root, profile)
    if not broken:
        return {}
    if _binding_gap(root, profile, targets) or not _exact_repair(root, profile, targets, broken):
        return {}
    patches._check_ownership(root, directories)
    gaps = check_setup(root, staged=False)
    if (not isinstance(gaps, list) or len(gaps) > 1
            or any(not isinstance(gap, str) or not gap.strip() for gap in gaps)
            or check_setup(root, staged=True) != []):
        return {}
    key, source = next(iter(broken.items()))
    name = profile["templates"][key]
    operation = targets[root / name].operation
    contents = (operation.contents.encode("utf-8") if isinstance(operation, patches._Add)
                else _whole_replacement(operation, source))
    return {name: contents}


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
    return _usable_template("\n".join(result))


def _binding_gap(root: Path, profile: dict, targets: dict[Path, patches._Endpoint]) -> str | None:
    """Protect the original bindings even during an isolated template repair."""
    for key in profile.get("project_templates", {}):
        if root / profile["templates"][key] in targets:
            return "The patch changes a reviewed project template. Restore or rebind it separately."
    if root / profile["method"] in targets:
        return "The patch changes the bound method. Review and rebind it separately."
    if "edit" in profile.get("pre_action", {}):
        from .git_docs import _action_source_paths

        for name in _action_source_paths(root, profile, "edit"):
            if root / name in targets:
                return "The patch changes a bound authority source. Review and rebind it separately."
    for event, handler in profile["handlers"].items():
        if Path(handler["path"]) in targets:
            return f"The patch changes the required {event} handler. Restore its verified binding separately."
    if patches._changes_git_metadata(root, targets):
        return "The patch changes Git metadata. Verify the checkout and handler bindings separately."
    return None


def _proposed_gap(root: Path, profile: dict, targets: dict[Path, patches._Endpoint]) -> str | None:
    for key, name in profile["templates"].items():
        target = targets.get(root / name)
        if target is None:
            continue
        operation = target.operation
        if isinstance(operation, patches._Update) and operation.move_to is None:
            try:
                if _template_remains(root / name, operation):
                    continue
            except (Refusal, OSError, UnicodeError):
                return (
                    f"Cannot verify the update to required template {key}. "
                    "Read the current UTF-8 file and use exact, ordered patch context."
                )
        if isinstance(operation, patches._Add) and _usable_template(operation.contents):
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


def _check(observed: list[tuple[Path, Path]] | None = None) -> dict:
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
        patches._directory(cwd)
        root, _ = patches._checkout(cwd)
        if observed is not None:
            observed.append((cwd, root))
        targets, directories = patches._endpoints(command, cwd, root)
    except (Refusal, ValueError, OSError):
        return _deny(
            "Unsupported patch or checkout. Use direct paths within the owning Git worktree."
        )

    from .git_docs import check_setup, read_action_profile

    try:
        profile = read_action_profile(root)
        if profile is None or Path(profile["root"]) != root:
            raise ValueError
        if "edit" in profile.get("pre_action", {}):
            result = hook.check_edit(cwd, root, command)
            if result["status"] != "checked":
                return _deny("Current project edit authority is unavailable. Reconcile it with its owner and retry.")
        gap = _binding_gap(root, profile, targets)
        if gap:
            return _deny(gap)
        try:
            patches._check_ownership(root, directories)
        except Refusal:
            return _deny("Cannot verify one checkout for this patch. Retry separately in each owning checkout.")
        gaps = check_setup(root, staged=False)
        method = root / profile["method"]
        if not patches._observe(method, root)[0] or not _supported(profile, method.read_bytes()):
            return _deny("The bound method is missing, unsupported or changed. Verify its version and binding.")
        broken = _broken_templates(root, profile)
    except (Refusal, ValueError, OSError):
        return _deny("Invalid project profile. Verify the active method and checkout binding.")
    if not isinstance(gaps, list) or any(not isinstance(gap, str) or not gap.strip() for gap in gaps):
        return _deny("Setup verification is unavailable. Verify the Git documentation check.")
    if gaps or broken:
        if (len(gaps) <= 1 and _exact_repair(root, profile, targets, broken)
                and check_setup(root, staged=True) == []):
            return {}
        detail = " ".join(gaps) or " ".join(
            f"Required template {key} is missing or unusable." for key in broken
        )
        if str(root) in detail or re.search(r"""(?:^|[\s"'=(])/""", detail):
            detail = "A required template or Git handler failed verification. Inspect the local setup report."
        return _deny(
            detail + " Separately restore the verified prerequisite and recheck setup. "
            "Repair only the affected template with its exact, valid indexed contents. "
            "Add the file or replace all its lines in one exact update."
        )
    gap = _proposed_gap(root, profile, targets)
    return _deny(gap) if gap else {}


def main() -> int:
    observed = []
    started = time.perf_counter_ns()
    try:
        result = _check(observed)
    except Exception:
        # Never put an exception, a private locator or patch contents in the response.
        result = _deny("The check is unavailable. Verify the installation and project setup.")
    json.dump(result, sys.stdout)
    sys.stdout.write("\n")
    hook._observe_patch(observed, "ai_docs", result, started)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
