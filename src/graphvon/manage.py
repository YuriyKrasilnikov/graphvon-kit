"""Manage explicit local project registrations from the current checkout or as a group."""

from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from typing import Callable, Sequence

from .adoption_state import is_digest
from .contracts import Refusal
from .manage_store import GRANTS, SETTINGS, Store


_Reviews = list[tuple[dict, Callable[[], None]]]


class _InputError(ValueError):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # A parser diagnostic might include an unrecognized private locator.
        raise _InputError


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise _InputError
        setattr(namespace, self.dest, True if self.nargs == 0 else values)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="graphvon-obtain manage", allow_abbrev=False,
        description="Manage explicitly registered projects in this account. No automatic discovery or collection.",
        epilog="Also available as python -I -B -m graphvon.manage. Commands return JSON. "
               "Exit 0 means the request succeeded, 1 leaves unresolved results, 2 indicates refusal or invalid input.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, text):
        return commands.add_parser(name, help=text, description=text, allow_abbrev=False)

    register = command("register", "Enrol the current Git root. Re-register to replace all choices and invalidate plans.")
    register.add_argument("name", metavar="NAME", help="Unique local name visible in the catalogue.")
    register.add_argument("--group", action="append", default=[], help="Join this group. Repeat for several groups.")
    register.add_argument("--allow", choices=sorted(GRANTS), action="append", default=[],
                          help="Repeat for each grant. Default is listing only. Feedback also needs live review consent.")
    register.add_argument("--channel", choices=("any", "stable", "preview"), action=_Once, help="Default is any.")
    for name, text in (
            ("requirements", "Independent inventory for full upgrade. Omit to request a version switch only."),
            ("observations", "Role observations for the current installation."),
            ("codex_settings", "Selected client settings."),
            ("feedback_python", "Trusted installed feedback reader for a compatible earlier release."),
            ("shared_python", "Current common Git interpreter."),
            ("shared_bundle", "Current common Git bundle."),
            ("target_shared_python", "Target common Git interpreter."),
            ("from_bundle", "Original direct installation bundle."),
            ("from_record", "Release record for the original direct installation."),
            ("profile", "Original explicit project selection."),
            ("from_python", "Optional interpreter of the original direct installation.")):
        register.add_argument("--" + name.replace("_", "-"), action=_Once, help=text,
                              metavar="DIR" if name.endswith("bundle") else "FILE")
    register.epilog = ("Choose trusted local inputs. Supply --from-bundle, --from-record and --profile together "
                       "for a direct transfer. No path grants permission to execute a client.")
    command("detach", "Withdraw this Git root from management. Keep its installation and feedback settings.")
    command("list", "List registered names, groups, grants and channels, including unavailable projects.")

    def selection(sub):
        group = sub.add_mutually_exclusive_group()
        group.add_argument("--name", action="append", help="Exact project name. Repeat for a named set.")
        group.add_argument("--group", action=_Once, help="Select members of one registered group.")
        group.add_argument("--all", action=_Once, nargs=0, help="Select all registered projects.")
        group.add_argument("--here", action=_Once, nargs=0, help="Select the current registered Git root.")

    selection(command("status", "Inspect selected installations. Default is all registrations."))
    feedback = command("feedback", "Read permitted live summaries, capacity and explicit judgments. Default is all registrations.")
    selection(feedback)
    feedback.epilog = ("GRAPHVON_FEEDBACK_WAIT_SECONDS limits each earlier reader response or exit "
                       "(0.001 to 2147483.647 seconds, default 15). Retry unavailable readers after "
                       "checking the selected interpreter and current consent.")
    plan = command("plan", "Preview a version change or return to a retained release. Default is this Git root.")
    selection(plan)
    release = plan.add_mutually_exclusive_group(required=True)
    for track in ("stable", "preview"):
        release.add_argument("--" + track, metavar="VERSION", action=_Once, help=f"Exact {track} version.")
    plan.add_argument("--record", metavar="FILE", action=_Once, help="Trusted release record.")
    plan.add_argument("--offline", metavar="DIR", action=_Once, help="Local supply directory. Include --record.")
    plan.add_argument("--strict", action=_Once, nargs=0, help="Require readiness of the entire selection before starting.")
    plan.epilog = ("Preview can prepare temporary inputs. Check every selected project and effect. "
                   "Strict admission does not make updates across projects atomic.")
    for action, text in (("apply", "Apply a reviewed plan."), ("show", "Inspect a saved plan and its outcomes."),
                         ("pause", "Request a pause at the next safe boundary."),
                         ("resume", "Reconcile a saved plan and continue only the unfinished work.")):
        op = command(action, text)
        op.add_argument("plan_id", metavar="PLAN_ID", help="Exact reviewed plan identifier, 64 lowercase hex digits.")
        if action in ("apply", "resume"):
            op.add_argument("--coordinated", action=_Once, nargs=0, required=True,
                            help="Confirm coordination of the affected projects and shared resources.")
    return parser


def _path(value: str | None) -> Path | None:
    if value is None:
        return None
    path = Path(value)
    if not value.strip() or not value.isprintable() or ".." in path.parts:
        raise _InputError
    return path.absolute()


def _select(store: Store, args: argparse.Namespace) -> list[dict]:
    entries = store.entries()
    if args.name:
        indexed = {entry["name"]: entry for entry in entries}
        if len(set(args.name)) != len(args.name) or any(name not in indexed for name in args.name):
            raise _InputError
        return [indexed[name] for name in args.name]
    if args.group is not None:
        entries = [e for e in entries if args.group in e["groups"]]
    elif args.here or (args.command == "plan" and not args.all):
        root = str(Path.cwd())
        entries = [e for e in entries if e["root"] == root]
    elif args.command != "plan":
        return entries
    if not entries:
        raise _InputError
    return entries


def _visible(entry: dict) -> dict:
    return {key: entry[key] for key in ("name", "groups", "grants", "channel")}


def _overview(store: Store, operation: str, entries: list[dict], locks: ExitStack, reviews: _Reviews) -> dict:
    from . import manage_status

    projects = []
    sessions = []
    for entry in entries:
        row = {"name": entry["name"]}
        projects.append(row)
        if operation == "list":
            row.update(_visible(entry))
        elif operation not in entry["grants"]:
            row["status"] = "withheld"
            continue
        try:
            if operation == "list":
                store.verify(entry)
                row["status"] = "registered"
            elif operation == "status":
                row.update(manage_status.inspect_project(entry))
            else:
                sessions.append((row, manage_status.prepare_review(entry, details=True)))
        except (Refusal, OSError, ValueError):
            row["status"] = "unavailable"

    # No project keeps its consent locked while another interpreter is
    # answering. A changed decision invalidates just that reader's result.
    for row, session in sessions:
        try:
            view, recheck = locks.enter_context(session)
            row.update(status="available", **view)
            reviews.append((row, recheck))
        except (Refusal, OSError, ValueError):
            row["status"] = "unavailable"

    # Acquire the catalogue grants after the potentially slow observations.
    # Both these grants and the readers' own consent locks cover output.
    for entry, row in zip(entries, projects):
        if row["status"] in ("unavailable", "withheld"):
            continue
        try:
            grant = None if operation == "list" else operation
            locks.enter_context(store.authorize(entry, grant))
        except (Refusal, OSError, ValueError):
            row.clear()
            row.update(name=entry["name"], status="unavailable")

    current = {e["generation"] for e in store.entries()}
    visible = [row for entry, row in zip(entries, projects) if entry["generation"] in current]
    complete = len(visible) == len(entries) and (operation == "list" or all(
        row["status"] in ("available", "verified", "verified with exceptions") for row in visible))
    return {"status": "complete" if complete else "partial", "projects": visible}


def _run(args: argparse.Namespace, locks: ExitStack, reviews: _Reviews) -> dict:
    command = args.command
    store = Store()
    if command == "register":
        settings = {key: str(_path(getattr(args, key))) for key in SETTINGS if getattr(args, key) is not None}
        direct = {"from_bundle", "from_record", "profile"}
        if settings.keys() & (direct | {"from_python"}) and not settings.keys() >= direct:
            raise _InputError
        entry = store.register(Path.cwd(), args.name, grants=args.allow, groups=args.group,
                               channel=args.channel or "any", settings=settings)
        return {"status": "registered", **_visible(entry)}
    if command == "detach":
        return {"status": "detached", "name": store.detach(Path.cwd())["name"]}
    if command in ("list", "status", "feedback"):
        entries = store.entries() if command == "list" else _select(store, args)
        return _overview(store, command, entries, locks, reviews)

    if command == "plan":
        if args.offline is not None and args.record is None:
            raise _InputError
        entries = _select(store, args)
        from .manage_transfer import plan
        return plan(entries, version=args.preview if args.preview is not None else args.stable,
                    preview=args.preview is not None, record=_path(args.record), offline=_path(args.offline),
                    strict=bool(args.strict))
    if not is_digest(args.plan_id):
        raise _InputError
    from .manage_transfer import operate
    return operate(command, args.plan_id)


def _encode(result: dict, reviews: _Reviews) -> str:
    # An installation can change even while the review grants are locked.
    # Every discarded draft loses at least one summary. Check the remaining
    # views again after encoding the replacement, without rereading raw data.
    while True:
        line = json.dumps(result, allow_nan=False, separators=(",", ":"))
        changed = False
        for row, recheck in reviews:
            if "summary" not in row:
                continue
            try:
                recheck()
            except (Refusal, OSError, ValueError):
                name = row["name"]
                row.clear()
                row.update(name=name, status="unavailable")
                result["status"] = "partial"
                changed = True
        if not changed:
            return line


def main(argv: Sequence[str] | None = None) -> int:
    command = None
    emitting = False
    try:
        try:
            args = _parser().parse_args(argv)
        except SystemExit as end:
            return end.code
        command = args.command
        with ExitStack() as locks:
            reviews = []
            result = _run(args, locks, reviews)
            line = _encode(result, reviews)
            code = 0 if command == "show" or result["status"] in (
                "registered", "detached", "complete", "ready", "current", "paused") else 1
            emitting = True
            print(line, flush=True)
            return code
    except (Exception, KeyboardInterrupt) as error:
        if emitting:
            return 2
        if isinstance(error, _InputError):
            hint = "Check --help and the selected names. Only --allow, --group at registration and --name can repeat."
        elif command in ("apply", "resume", "pause", "show"):
            hint = "Check the reviewed plan with show and reconcile possible effects before another request."
        else:
            hint = "Check the exact Git root, local registration, current grants and private storage."
        unknown = command in ("apply", "resume", "pause") and not isinstance(error, (Refusal, _InputError))
        print(json.dumps({"status": "unknown" if unknown else "refused", "next": hint}), flush=True)
        return 1 if unknown else 2


if __name__ == "__main__":
    raise SystemExit(main())
