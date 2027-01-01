"""Adapt the supported native patch event to Graphvon's scoped checks."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys
import time
from typing import Any, Sequence

from .contracts import Refusal, parse_json
from .installation import Installation, resolve_installation
from .patches import inspect_patch
from .sources import (
    COORDINATOR_ADMISSION,
    ReadDeadline,
    ReadFailure,
    StaleAssignment,
    check_checkout,
    check_coordinator_admission,
    check_source_basis,
    observe_basis,
)


READ_BUDGET_SECONDS = 6.0
# The POSIX subprocess pipe selector rounds up to signed 32-bit milliseconds.
_MAX_POLL_SECONDS = (2**31 - 1) / 1000
SESSION_SOURCES = frozenset({"startup", "resume", "clear", "compact", "fork"})
_DEADLINE_REASON = "Graphvon's internal deadline expired; the assignment and project action were not validated."


class _DeadlineExpired(TimeoutError):
    """The selected operation budget elapsed, rather than an unrelated I/O timeout."""

_REFUSAL_REASONS = {
    "event": "Graphvon requires a supported native PreToolUse apply_patch event.",
    "context": "Graphvon requires a valid scoped context via exact-checkout registration or an explicit GRAPHVON_CONTEXT override.",
    "admission": "Ask the coordinator to verify the active decision, assignment and dedicated session before retrying.",
    "checkout": "Graphvon could not confirm the admitted checkout boundary.",
    "patch": "The patch is unsupported or exceeds the admitted operations and paths.",
    "sources": "Graphvon could not read and validate the current source basis. Check source access and retry.",
    "stale": "The assignment is stale. Ask the coordinator to reassess it against the current sources and decision.",
    "read": "Graphvon could not read a required input. Restore access in the hook environment and retry.",
    "project": "Graphvon could not complete the independent project check. Reconcile it with the project owner.",
}


def _deny(reason: str) -> dict[str, Any]:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def _read_budget(start: float) -> float:
    setting = os.environ.get("GRAPHVON_READ_BUDGET_SECONDS")
    seconds = READ_BUDGET_SECONDS if setting is None else float(setting)
    deadline = start + seconds
    if (not 0 < seconds <= _MAX_POLL_SECONDS or not math.isfinite(deadline)
            or not 0 < deadline - start <= _MAX_POLL_SECONDS):
        raise ValueError("Invalid read budget.")
    return seconds


def _read_deadline() -> float:
    start = time.monotonic()
    return start + _read_budget(start)


def _within_deadline(deadline: float) -> None:
    if time.monotonic() >= deadline:
        raise _DeadlineExpired


def _event_fields(event: Any) -> tuple[Path, str]:
    if not isinstance(event, dict):
        raise Refusal("Expected event object.")
    if event.get("hook_event_name") != "PreToolUse":
        raise Refusal("Unsupported event.")
    if event.get("tool_name") != "apply_patch":
        raise Refusal("Unsupported tool.")
    cwd = event.get("cwd")
    tool_input = event.get("tool_input")
    if not isinstance(cwd, str) or not cwd or not Path(cwd).is_absolute():
        raise Refusal("Expected absolute working directory.")
    if not isinstance(tool_input, dict):
        raise Refusal("Expected native tool input.")
    command = tool_input.get("command")
    if not isinstance(command, str) or not command:
        raise Refusal("Expected patch command.")
    return Path(cwd), command


def _check_assignment(
    cwd: Path, session_id: str | None, deadline: float, command: str | None = None,
    *, observed: list[tuple[Path, Path]] | None = None,
) -> Installation:
    dedicated = COORDINATOR_ADMISSION in os.environ
    if command is None and not dedicated:
        raise Refusal(_REFUSAL_REASONS["admission"])
    phase = "admission" if dedicated else "context"
    try:
        _within_deadline(deadline)
        installation = resolve_installation(cwd, deadline)
        context = installation.context
        if dedicated:
            decision = check_coordinator_admission(context, installation.context_path, session_id)
        _within_deadline(deadline)

        phase = "checkout"
        check_checkout(context, cwd, deadline)
        if observed is not None:
            observed.append((cwd, context.root))
        _within_deadline(deadline)

        if command is not None:
            phase = "patch"
            inspect_patch(command, cwd, context.root, context.grants)
            _within_deadline(deadline)

        phase = "sources"
        check_source_basis(context, deadline)
        _within_deadline(deadline)
        if dedicated:
            phase = "admission"
            current = resolve_installation(cwd, deadline)
            if (current != installation
                    or check_coordinator_admission(current.context, current.context_path, session_id) != decision):
                raise StaleAssignment("The active assignment changed during source observation.")
            _within_deadline(deadline)
        return installation
    except (_DeadlineExpired, ReadDeadline):
        raise Refusal(_DEADLINE_REASON) from None
    except (Refusal, ValueError, TypeError, OSError) as error:
        # Exception text can contain a private locator or source payload.
        if not isinstance(error, TimeoutError) and time.monotonic() >= deadline:
            raise Refusal(_DEADLINE_REASON) from None
        if isinstance(error, StaleAssignment):
            phase = "stale"
        elif isinstance(error, (ReadFailure, OSError)):
            phase = "read"
        raise Refusal(_REFUSAL_REASONS[phase]) from None


def verify_assignment(cwd: Path, session_id: str) -> Installation:
    """Require the dedicated profile and recheck the binding without a patch."""
    try:
        deadline = _read_deadline()
    except (ValueError, OverflowError):
        raise Refusal("Graphvon requires a positive, representable read budget in seconds.") from None
    return _check_assignment(cwd, session_id, deadline)


def patch_subject(cwd: Path, root: Path, command: str) -> str:
    """Bind an approval to the native patch and the current endpoint contents."""
    from .git_docs import action_subject
    from .patches import _endpoints

    targets, _ = _endpoints(command, cwd, root)
    return action_subject(root, "edit", {
        "cwd": cwd.relative_to(root).as_posix(), "patch": command,
        "before": {path.relative_to(root).as_posix():
                   sha256(path.read_bytes()).hexdigest() if target.exists else None
                   for path, target in targets.items()},
    })


def check_edit(cwd: Path, root: Path, command: str) -> dict:
    """Apply optional project authority in addition to the assignment route."""
    from .git_docs import check_action

    subject = patch_subject(cwd, root, command)
    result = check_action(root, "edit", subject, patch=(cwd, command))
    if result["status"] == "checked":
        from .ai_docs import _binding_gap, _proposed_gap
        from .git_docs import read_action_profile
        from .patches import _endpoints

        profile = read_action_profile(root)
        if profile is None:
            return {"status": "held", "problems": ["The project selection changed during the edit check."]}
        targets, _ = _endpoints(command, cwd, root)
        gap = _binding_gap(root, profile, targets) or _proposed_gap(root, profile, targets)
        if gap:
            return {"status": "held", "problems": [gap]}
        if patch_subject(cwd, root, command) != subject:
            return {"status": "held", "problems": ["Patch inputs changed during the authority check. Retry with current inputs."]}
    return result


def _observe_patch(observed: list[tuple[Path, Path]], operation: str, decision: dict, started: int) -> None:
    """Record only a completed native check on the checkout it established."""
    try:
        if not observed:
            return
        (cwd, root), = observed
        if Path.cwd() != cwd:
            return
        elapsed = (time.perf_counter_ns() - started) // 1_000_000
        from .feedback_store import observe

        observe(root, operation, "denied" if decision else "neutral", elapsed)
    except Exception:
        # Collection is optional even when the installation predates this module.
        pass


def _check_hook(observed: list[tuple[Path, Path]] | None = None) -> dict[str, Any]:
    try:
        deadline = _read_deadline()
    except (ValueError, OverflowError):
        return _deny("Graphvon requires a positive, representable read budget in seconds.")
    try:
        raw = sys.stdin.read()
        _within_deadline(deadline)
        event = parse_json(raw)
        cwd, command = _event_fields(event)
        _within_deadline(deadline)
        dedicated = COORDINATOR_ADMISSION in os.environ
        try:
            installation = _check_assignment(cwd, event.get("session_id"), deadline, command, observed=observed)
        except Refusal as error:
            # _check_assignment has already replaced private details.
            return _deny(str(error))
        phase = "project"
        try:
            _within_deadline(deadline)
            result = check_edit(cwd, installation.context.root, command)
            _within_deadline(deadline)
            if result["status"] == "held":
                return _deny(" ".join(result["problems"]))
            if dedicated:
                phase = "admission"
                current = resolve_installation(cwd, deadline)
                if current != installation:
                    raise StaleAssignment("The assignment changed during the project check.")
                check_coordinator_admission(current.context, current.context_path, event.get("session_id"))
            _within_deadline(deadline)
        except (_DeadlineExpired, ReadDeadline):
            return _deny(_DEADLINE_REASON)
        except (Refusal, ValueError, TypeError, OSError) as error:
            if not isinstance(error, TimeoutError):
                _within_deadline(deadline)
            if isinstance(error, StaleAssignment):
                phase = "stale"
            elif isinstance(error, (ReadFailure, OSError)):
                phase = "read"
            return _deny(_REFUSAL_REASONS[phase])
        return {}
    except _DeadlineExpired:
        return _deny(_DEADLINE_REASON)
    except OSError:
        return _deny(_REFUSAL_REASONS["read"])
    except (Refusal, ValueError, TypeError):
        return _deny(_DEADLINE_REASON if time.monotonic() >= deadline else _REFUSAL_REASONS["event"])
    except Exception:
        # An unexpected adapter failure is unavailable control, never approval.
        return _deny("Graphvon could not complete its checks; treat the control as unavailable.")


def _session_start() -> dict[str, Any]:
    try:
        deadline = _read_deadline()
        event = parse_json(sys.stdin.read())
        if not isinstance(event, dict) or event.get("hook_event_name") != "SessionStart":
            raise Refusal("Expected a native SessionStart event.")
        if not isinstance(event.get("source"), str) or event["source"] not in SESSION_SOURCES:
            raise Refusal("Unsupported session source.")
        cwd = event.get("cwd")
        if not isinstance(cwd, str) or not cwd or not Path(cwd).is_absolute():
            raise Refusal("Expected an absolute working directory.")
        installation = resolve_installation(Path(cwd), deadline)
        _within_deadline(deadline)
        references = {
            "checkout": str(installation.context.root),
            "context": str(installation.context_path),
            "working_record": (str(installation.working_record)
                               if installation.working_record is not None else None),
        }
        message = (
            "Graphvon private continuation references (local session only; do not publish): "
            + json.dumps(references, ensure_ascii=True)
            + "\nFollow the project's current instructions for resuming work. Reconcile the "
            "current assignment, prior tool results "
            "and actual checkout effects before continuing writes. Read current working state "
            "only as needed; these references grant no new authority or generation. "
            "An explicit override supplies no registered working-record reference."
        )
    except Exception:
        # No exception text or partially resolved locator enters session output.
        message = (
            "Graphvon continuation state is unavailable. Confirm the exact checkout's private "
            "registration or explicit GRAPHVON_CONTEXT override. Read-only investigation may "
            "continue; covered writes require a valid reconciled assignment and the pre-tool "
            "checks. This startup message grants no authority."
        )
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": message}}


def _positive_number(value: str) -> int:
    try:
        result = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("expected a positive integer") from error
    if result < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return result


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="graphvon-preflight",
        description="Check a native patch event, restore session references, or read a public source basis.",
    )
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("session-start", help="offer private continuation references without granting authority")
    snapshot = commands.add_parser(
        "snapshot", help="read public sources without granting implementation authority"
    )
    snapshot.add_argument("--repository", required=True, help="GitHub owner/name")
    snapshot.add_argument("--issue", required=True, type=_positive_number)
    snapshot.add_argument("--pull", required=True, type=_positive_number)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    if arguments.command == "session-start":
        json.dump(_session_start(), sys.stdout, ensure_ascii=False)
        sys.stdout.write("\n")
        return 0
    if arguments.command == "snapshot":
        try:
            deadline = _read_deadline()
            basis = observe_basis(
                arguments.repository, arguments.issue, arguments.pull, deadline
            )
            _within_deadline(deadline)
        except Exception:
            print(
                "Graphvon could not obtain a complete current source basis.",
                file=sys.stderr,
            )
            return 1
        json.dump(basis, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return 0

    observed = []
    started = time.perf_counter_ns()
    result = _check_hook(observed)
    json.dump(result, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    _observe_patch(observed, "preflight", result, started)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
