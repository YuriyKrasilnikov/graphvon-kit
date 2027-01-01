"""Local, opt-in feedback for one checkout and explicitly selected summaries."""

from __future__ import annotations

import argparse
from contextlib import ExitStack
import errno
import json
from pathlib import Path
import re
import sys
from typing import Sequence

from . import feedback_report as reports
from . import feedback_store as store


_CHANGES = {
    "enable": ("enabled", "Start local collection here. Review access and export are separate choices."),
    "disable": ("disabled", "Stop collection and live review here. Keep existing records."),
    "grant": ("granted", "Permit this account to review this checkout's summary from another directory."),
    "revoke": ("revoked", "End live review of this checkout. Copies already shared remain with their owners."),
    "clear": ("cleared", "Delete local feedback here and disable collection and live review. Copies remain."),
}


class _InputError(ValueError):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse's normal diagnostic can quote the user's private comment or a path.
        raise _InputError


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise _InputError
        setattr(namespace, self.dest, True if self.nargs == 0 else values)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="python -I -B -m graphvon.feedback", allow_abbrev=False,
        description="Review optional feedback. Collection is off by default. No command sends data over a network.",
        epilog="Run at the exact Git root except for review and combine. Treat local reports as private. "
               "Exit 0 returns the requested result. On exit 2 read the recovery hint before retrying.",
    )
    commands = parser.add_subparsers(dest="operation", required=True)

    def command(name, description):
        return commands.add_parser(name, help=description, description=description, allow_abbrev=False)

    command("status", "Read flags and remaining slots for calls and notes. Recording coverage is "
                      "incomplete for a known gap and unknown otherwise. Check expected calls separately.")
    for name, (_, description) in _CHANGES.items():
        command(name, description)
    command("report", "Read a private snapshot of calls and notes, remaining slots and explicit judgments. "
                      "A later call appears on the next read. Compare expected calls independently. "
                      "Summary incomplete also covers no events, missing timings or unknown outcomes.")
    note = command("note", "Save an optional judgment while collection is enabled. Link it to an event "
                           "only when that call is known. Reuse its ID only for an exact retry.")
    note.add_argument("kind", choices=sorted(store.KINDS))
    note.add_argument("--topic", choices=sorted(store.TOPICS), action=_Once, help="Default is general.")
    note.add_argument("--event", metavar="ID", action=_Once, help="Existing local event, 32 lowercase hex digits.")
    note.add_argument("--id", metavar="ID", action=_Once,
                      help="Note ID, 32 lowercase hex digits. Generated if omitted.")
    comment = note.add_mutually_exclusive_group()
    comment.add_argument("--stdin", action=_Once, nargs=0,
                         help=f"Read UTF-8 to EOF, up to {store.MAX_TEXT} characters. Drop one final line ending.")
    comment.add_argument("--text", action=_Once, help="Inline text may appear in shell history. Prefer --stdin.")
    review = command("review", "Read up to 64 selected Git roots. Each must grant live review to this account.")
    review.epilog = "Read in first occurrence order. Duplicate roots count once. Any refusal withholds all results."
    review.add_argument("roots", metavar="PATH", nargs="+")
    share = command("share", "Preview a private summary file. Review its contents and destination before approval.")
    share.add_argument("--to", metavar="FILE", action=_Once, required=True,
                       help="New absolute path outside Git in a private directory.")
    share.add_argument("--describe", metavar="NOTE_ID", action=_Once,
                       help="Select one local note by ID. Write a new description with --stdin. "
                            "The stored comment stays private.")
    share.add_argument("--stdin", action=_Once, nargs=0,
                       help=f"With --describe, read one UTF-8 line of 1 to {reports.MAX_DESCRIPTION} printable "
                            "characters to EOF. No surrounding spaces. One final LF or CRLF is optional.")
    share.add_argument("--approve", metavar="DIGEST", action=_Once,
                       help="Repeat the exact destination and any selected note and description with the "
                            "reviewed plan_id to create the file.")
    share.epilog = ("Review the complete summary before approval. Observation handles can link a retained "
                    "observation across copies. If any input changes, preview again.")
    combine = command("combine", "Combine up to 64 named offline files and their approved descriptions.")
    combine.epilog = ("Overlapping copies count each observation once. Handles link observations across "
                      "copies. Older summaries without observation handles cannot distinguish a repeat "
                      "from independent observations with equal totals.")
    combine.add_argument("files", metavar="FILE", nargs="+")
    return parser


def _hex(value: str | None, size: int) -> str | None:
    if value is not None and not re.fullmatch(rf"[0-9a-f]{{{size}}}", value):
        raise _InputError
    return value


def _path(value: str) -> Path:
    path = Path(value)
    if not value.strip() or ".." in path.parts or "\0" in value:
        raise _InputError
    # Preserve links for validation by the storage or report reader.
    return path.absolute()


def _stdin_text(limit: int) -> str:
    # Read one extra byte beyond the largest UTF-8 value plus CRLF.
    incoming = getattr(sys.stdin, "buffer", None)
    try:
        text = (incoming.read(4 * limit + 3).decode("utf-8")
                if incoming is not None else sys.stdin.read(limit + 3))
    except UnicodeError:
        raise _InputError from None
    text = text[:-2] if text.endswith("\r\n") else text.removesuffix("\n")
    if len(text) > limit or "\0" in text:
        raise _InputError
    return text


def _comment(args: argparse.Namespace) -> str:
    text = _stdin_text(store.MAX_TEXT) if args.stdin else args.text or ""
    if len(text) > store.MAX_TEXT or "\0" in text:
        raise _InputError
    try:
        text.encode("utf-8")
    except UnicodeError:
        raise _InputError from None
    return text


def _run(args: argparse.Namespace, locks: ExitStack, views: list[store._View]) -> dict:
    op = args.operation
    if op == "review":
        roots = list(dict.fromkeys(_path(path) for path in args.roots))
        if len(roots) > 64:
            raise _InputError
        # Retain each grant under its lock, but keep only one project's
        # private rows in memory while computing the summaries.
        projects, judgments, coverage = [], [], []
        for root in roots:
            state = locks.enter_context(store.locked(root, shared=True))
            views.append(state)
            if state["enabled"] is not True or state["review"] is not True:
                raise ValueError
            projects.append(reports.summary(state))
            judgments.append(reports.judgments(len(state["events"]), state["notes"]))
            coverage.append("incomplete" if state["incomplete"] else "unknown")
            state["events"].clear()
            state["notes"].clear()
        return {"projects": projects, "judgments": judgments, "recording_coverage": coverage}
    if op == "combine":
        return reports.combine([_path(path) for path in args.files])

    root = Path.cwd()
    if op in _CHANGES:
        store.configure(root, op)
        return {"status": _CHANGES[op][0]}
    if op in ("status", "report"):
        state = locks.enter_context(store.locked(root, rows=op == "report", snapshot=True))
        views.append(state)
        result = {key: state[key] for key in ("enabled", "review", "incomplete")}
        result["recording_coverage"] = "incomplete" if state["incomplete"] else "unknown"
        result["capacity"] = {"limit": store.MAX_ROWS, "used": store.MAX_ROWS - state.remaining,
                              "remaining": state.remaining, "full": state.remaining == 0}
        if op == "report":
            result.update(events=state["events"], notes=state["notes"], summary=reports.summary(state),
                          judgments=reports.judgments(len(state["events"]), state["notes"]))
        return result
    if op == "note":
        event, note_id = _hex(args.event, 32), _hex(args.id, 32)
        if args.stdin and not store.read(root, rows=False)["enabled"]:
            raise ValueError
        return store.note(root, args.kind, topic=args.topic or "general", event=event,
                          text=_comment(args), id=note_id)
    if op == "share":
        path = Path(args.to)
        if not path.is_absolute() or str(path) != args.to:
            raise _InputError
        destination = _path(args.to)
        approve = _hex(args.approve, 64)
        note_id = _hex(args.describe, 32)
        if (note_id is not None) != bool(args.stdin):
            raise _InputError
        if note_id is None:
            return reports.share(root, destination, approve)
        # Never hold a store lock across input. The report checks current
        # consent and this note again when it binds the exact preview.
        if not store.read(root, rows=False)["enabled"]:
            raise ValueError
        try:
            description = reports.validate_description(_stdin_text(reports.MAX_DESCRIPTION))
        except ValueError:
            raise _InputError from None
        return reports.share(root, destination, approve, describe=note_id, description=description)
    raise _InputError


def _unavailable(op: str | None, error: Exception | KeyboardInterrupt) -> dict:
    result = {"status": "unavailable"}
    if isinstance(error, _InputError):
        result.update(code="input", next="Check the command's --help and supply each option only once.")
        if op == "share":
            result["next"] = ("Check share --help. Use --describe and --stdin together for one new line of text. "
                              "Preview the intended contents before approval.")
    elif op == "review":
        result["next"] = "Confirm all selected roots and current review grants with their owners."
    elif op == "combine" and isinstance(error, reports.LegacySummary):
        result.update(code="legacy_summary", next="Older totals cannot identify repeated observations. "
                      "Ask each owner for a newly reviewed summary with observation handles.")
    elif op == "combine":
        result["next"] = "Check the selected files, their permissions and any conflicting observations."
    elif op == "note" and isinstance(error, store.CapacityError):
        result.update(code="capacity", next="Storage is full. The new note was not saved. "
                      "Check report before retrying an existing ID. Never repeat the underlying action. "
                      "Preserve any needed private report. Only clear if you intend to delete local history "
                      "and end review access. Enable separately to start a new history.")
    elif isinstance(error, BlockingIOError):
        result.update(code="busy", next="Wait for the active operation to finish, then inspect the local result.")
    elif isinstance(error, OSError) and error.errno in (errno.ENOSPC, errno.EDQUOT, errno.EROFS):
        result.update(code="storage", next="Check writable space and permissions, then inspect the previous result.")
    elif op == "share":
        result["next"] = ("Inspect any existing file. Check local consent and any selected note. "
                          "Preview the exact contents and unused destination again before approval.")
    elif op == "note":
        result["next"] = "Check local status, the event and any saved note before an exact retry."
    else:
        result["next"] = "Check the Git root and private storage. Confirm any previous effect before retrying."
    return result


def main(argv: Sequence[str] | None = None) -> int:
    op = None
    emitting = False
    try:
        args = _parser().parse_args(argv)
        op = args.operation
        with ExitStack() as locks:
            views = []
            result = _run(args, locks, views)
            line = json.dumps(result, allow_nan=False, separators=(",", ":"))
            # A checkout or its selected installation can change independently
            # of the feedback locks. Recheck every view before any disclosure.
            for state in views:
                state.recheck()
            emitting = True
            print(line, flush=True)
        return 0
    except (Exception, KeyboardInterrupt) as error:
        if not emitting:
            print(json.dumps(_unavailable(op, error)), flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
