"""Read a registered project's native installation and separately authorized feedback."""

from __future__ import annotations

from collections import Counter
from contextlib import ExitStack, contextmanager
import math
import os
from pathlib import Path
import select
import subprocess
import sys
from time import monotonic
from zipfile import BadZipFile

from . import feedback_report, feedback_store, inspection, obtain, transition
from .adopt import Bundle, Checkout, Runtime, SKILLS, TEMPLATES
from .adoption_state import EVENTS, Journal, checkout_identity, digest, is_digest, read, same_file, stamp
from .contracts import Refusal, content_digest, parse_json
from .manage_store import Store


_UNAVAILABLE = (*inspection._UNAVAILABLE, BadZipFile, EOFError, IndexError, OverflowError)
_FIXED = {"cli", "method", "license", "profile", *EVENTS, "pre-push", "ai_docs", "preflight",
          "SessionStart", "Stop", *("template:" + key for key in TEMPLATES),
          *("skill:" + key for key in SKILLS),
          *("cli:graphvon-" + name for name in ("obtain", "issue", "draft", "preflight", "push", "evidence"))}


def _require(condition):
    if not condition:
        raise Refusal("Reconcile the selected checkout, provider and current grant.")


def _checkout(entry):
    checkout = Checkout.discover(Path(entry["root"]))
    _require(str(checkout.git_dir) == entry["git_dir"] and str(checkout.common) == entry["common"])
    return checkout, checkout_identity(checkout.root, checkout.git_dir)


def _option(entry, name):
    value = entry["settings"].get(name)
    if value is None:
        return None
    path = Path(value)
    _require(path.is_absolute() and ".." not in path.parts)
    return path


def _present(path):
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def _version(value):
    if isinstance(value, str) and len(value) <= 48:
        try:
            return transition._version("v" + value, True)
        except Refusal:
            pass
    return None


def _roles(report, result):
    """Expose bounded role names and counts, never authority text, keys, paths or example IDs."""
    components, pending = result["components"], result["pending"]
    labels = {}
    gaps = Counter((gap["item"], gap.get("process")) for gap in report["coverage_gaps"])
    for name, row in report["roles"].items():
        label = name
        if name not in _FIXED:
            suffix = name.rsplit(":", 1)[-1]
            event = suffix if name.startswith("worktree:") and suffix in (*EVENTS, "pre-push") else "other"
            label = f"component-{len(labels) + 1}:{event}"
        labels[name] = label
        components[label] = {
            "version": _version(row.get("version")), "state": row["state"],
            "matches_target": row["matches_target"], "requires_observation": row["requires_observation"],
            "observed": row["observed"], "client": row.get("client", False),
            "decision_applies": row.get("decision_applies", False),
            "gaps": {"existing": gaps[name, "existing"], "fresh": gaps[name, "fresh"],
                     "unspecified": gaps[name, None]},
        }
    for key in report["pending"]:
        item = labels.get(key, key if key in {"requirements", "observations", "worktrees", "selection",
                                               "inventory", "license"} else "controls")
        pending.setdefault(item, components.get(item, {}).get("state", "unconfirmed"))
    result["coverage_gaps"] = len(report["coverage_gaps"])
    if report["git_scope"]["conflicts"]:
        pending["git_slots"] = "conflict"
    if pending:
        result["status"] = "partial"
    elif report["complete"]:
        result["status"] = "verified with exceptions" if report["exceptions"] else "verified"
    else:
        result["status"] = "unobserved"


def _unresolved(root, entry, result):
    # An unpinned registration can still have live Git or client controls.
    runtime = Runtime(_version(obtain._entry_identity()["version"]) or "unknown",
                      Path(__file__).parent, sys.executable)
    facts = inspection.inspect_checkout(root, runtime, profile=_option(entry, "profile"),
                                        codex_settings=_option(entry, "codex_settings"))
    if facts["status"] != "stable":
        result["status"] = "unsettled"
        return
    for key, row in facts["diagnosis"].items():
        if key in _FIXED or key == "codex":
            result["components"][key] = {
                "version": _version(row.get("version")), "observed": None,
                "state": "present" if row.get("installed") else "missing" if row.get("installed") is False else "unknown",
            }
    if (facts["recovery"]["state"] == "absent" and facts["profile"]["selection"] == "none"
            and not result["pending"]):
        result["status"] = result["installation"] = "missing"
    else:
        result["status"] = "degraded"
        result["pending"].setdefault("installation", "unconfirmed")


@contextmanager
def _input(pending, name):
    """Identify the missing or conflicting source without disclosing any locator."""
    try:
        yield
    except _UNAVAILABLE:
        pending.setdefault(name, "unconfirmed")
        raise


def _publication(release, bundle, pending):
    if release.version in transition._DIRECT:
        _require(obtain._published_supply(release, bundle))
        return "reviewed"
    # The current edition may be newer than the last independently reviewed
    # manifest. Check its actual contents against the operator's record.
    _require(obtain._bundle_archive_digest(bundle) == release.archive_sha256)
    pending["publication"] = "unconfirmed"
    return "unconfirmed"


def _direct(paths, pending, journal):
    """Verify the original inputs as data, without invoking the selected Python."""
    with _input(pending, "from_record"):
        record = obtain._required_file(paths["from_record"])
        data = parse_json(record.data.decode())
        release = obtain.Release.select(data, *obtain._identity(data))
    with _input(pending, "profile"):
        profile = obtain._required_file(paths["profile"])
        selected = obtain._git_selection(paths["profile"])
        obtain._check_selection_reader(selected, release.version)
    with _input(pending, "from_bundle"):
        folder = paths["from_bundle"]
        manifest = obtain._required_file(folder / "manifest.json")
        bundle = Bundle(folder)
        _require(bundle.sha == digest(manifest.data))
        for name in bundle.files:
            bundle.source(name)
    with _input(pending, "from_record"):
        if ((bundle.version, bundle.revision, bundle.wheel) != (release.version, release.revision, release.wheel)
                or bundle.files[bundle.wheel]["sha256"] != release.wheel_sha256):
            pending["from_record"] = "conflict"
            raise Refusal("Release and supplied files disagree.")
        publication = _publication(release, bundle, pending)
    with _input(pending, "from_python"):
        runtime = _runtime(paths["from_python"], release.version)
        observed = transition.Installation(folder, runtime).observe(False, materials=True)
        _require(observed["manifest"] == bundle.sha)
    try:
        transition._v2(journal.entries, selected)
    except Refusal:
        pending["selection"] = "different"
    identity = (record, stamp(record), stamp(manifest), profile, stamp(profile), observed)
    return release, bundle, runtime, publication, identity


def _inspect(entry, checkout, result, stack):
    root = checkout.root
    pending = result["pending"]
    initial = Path.home() / ".local/share/graphvon/releases" / obtain._scope(checkout)
    _require(all(not initial.is_relative_to(p) and not p.is_relative_to(initial)
                 for p in (checkout.root, checkout.git_dir, checkout.common)))
    result["assignment"] = inspection._assignment(root)["state"]
    with _input(pending, "journal"):
        journal = Journal(root, checkout.git_dir, recover_release=True)
    method = journal.entries.get("method")
    result["recorded_version"] = _version(method.version) if method else None
    if journal.release_change is not None or any(row.phase != "installed" for row in journal.entries.values()):
        pending["journal"] = "interrupted"
    receipt = read(initial.with_suffix(".upgrade"))
    if receipt is not None:
        pending["providers"] = "interrupted"
    with _input(pending, "pin"):
        choice = obtain._Choice.load(initial)
    for field in ("pending", "preparing", "staging", "retiring"):
        value = getattr(choice, field)
        if value is not None:
            if field == "staging":
                value = value["release"]["version"]
            pending[field] = _version(value) or "unresolved"

    installed = None
    if _present(initial):
        with _input(pending, "pin"):
            fd = obtain._hold(initial, stack, exclusive=False)
            choice.check_pin("initial")
            if obtain.PREPARATION in os.listxattr(fd):
                pending["reference"] = "unconfirmed"
            home = choice.home(choice.active)
            if home != initial:
                fd = obtain._hold(home, stack, exclusive=False)
            choice.check_pin(choice.active)
            installed, bundle, pin = obtain._supply(home, fd)
            profile = home / "selection.json"
            release = installed.release
            publication = _publication(release, bundle, pending)
            runtime = installed.direct().runtime
    else:
        _require(choice.active == "initial" and not choice.pins)
        paths = {key: _option(entry, key) for key in ("from_bundle", "from_record", "from_python", "profile")}
        if not method or not all(paths.values()):
            _unresolved(root, entry, result)
            if result["status"] != "missing":
                pending.update({key: "missing" for key, path in paths.items() if path is None})
                if not method:
                    pending.setdefault("journal", "missing")
            journal.check_current()
            choice.check()
            return
        missing = {name: "missing" for name, path in paths.items() if not _present(path)}
        if missing:
            pending.update(missing)
            journal.check_current()
            choice.check()
            return
        profile = paths["profile"]
        release, bundle, runtime, publication, before = _direct(paths, pending, journal)

    if (not method or (method.version, method.revision, method.release)
            != (release.version, release.revision, bundle.sha)):
        pending.setdefault("journal", "different")
    config = _option(entry, "requirements")
    expected = inspection.upgrade_requirements(config)
    report = inspection.upgrade_report(root, runtime, bundle.folder, profile, _option(entry, "codex_settings"),
                                       expected, _option(entry, "observations"), obtain._entry_identity())
    _require(expected == inspection.upgrade_requirements(config))
    if installed:
        with _input(pending, "pin"):
            installed.check()
            _require(same_file(pin, read(home / "pin.json")))
            choice.check_pin(choice.active)
    else:
        with _input(pending, "direct"):
            _require(before == _direct(paths, pending, journal)[-1])
    with _input(pending, "journal"):
        journal.check_current()
    choice.check()
    _require(same_file(receipt, read(initial.with_suffix(".upgrade"))))
    if not report["binding"]:
        result["status"] = "unsettled"
        pending["inspection"] = "changed"
        return
    result.update(installation="pinned" if installed else "direct", version=release.version,
                  preview=release.preview, publication=publication)
    _roles(report, result)


def inspect_project(entry: dict) -> dict:
    """Observe native facts without changing the caller's directory or evaluating hook commands."""
    Store().verify(entry, "status")
    result = dict(status="degraded", version=None, preview=None, recorded_version=None, installation="unknown",
                  publication=None, assignment="unknown", pending={}, components={}, coverage_gaps=None)
    try:
        checkout, identity = _checkout(entry)
        with ExitStack() as stack:
            _inspect(entry, checkout, result, stack)
            _require(_checkout(entry) == (checkout, identity))
    except _UNAVAILABLE:
        result.update(status="degraded", installation="unknown", version=None, preview=None, publication=None,
                      components={}, coverage_gaps=None)
        result["pending"]["inspection"] = "unavailable"
    Store().verify(entry, "status")
    return result


def _runtime(python, version):
    package, = (python.parent.parent / "lib").glob("python*/site-packages/graphvon")
    return Runtime(version, package, str(python))


# The earlier reader alone authorizes this summary. Its private consent
# stamp never enters the public response, even on a failed handoff.
_REVIEW = r"""
import json, sys
from pathlib import Path
sys.path.append(sys.argv[1])
from graphvon import feedback_report, feedback_store
from graphvon.contracts import content_digest

with feedback_store.locked(Path(sys.argv[3]), shared=True) as state:
    if not state.revision or feedback_store._version() != sys.argv[2] or not state["enabled"] or not state["review"]:
        raise SystemExit(1)
    response = [content_digest(state.revision), feedback_report.summary(state)]
    if sys.argv[2] == "0.6.2a5":
        counts = feedback_report.judgments(len(state["events"]), state["notes"])
        response.extend([state.remaining, state["incomplete"], counts["events_with_notes"], counts["mixed_events"]])
    output = json.dumps(response, allow_nan=False, separators=(",", ":"))
    state["events"].clear()
    state["notes"].clear()
    state.recheck()
    print(output, flush=True)
    for query in sys.stdin.buffer:
        if query != b"check\n":
            raise SystemExit(1)
        state.recheck()
        print("ok", flush=True)
"""


def _reader(python, root, entry):
    prefix = python.parent.parent
    _require(not prefix.is_relative_to(root) and not root.is_relative_to(prefix)
             and all(feedback_store.outside_git(parent) for parent in (prefix, *prefix.parents)))
    folder = prefix.parent / "bundle"
    if not _present(folder):
        folder = _option(entry, "from_bundle")
    _require(folder and folder.resolve(strict=True) == folder and not folder.is_relative_to(root))
    kit = Bundle(folder)
    verified = transition._DIRECT.get(kit.version)
    _require(verified and verified.manifest == kit.sha and kit.version in ("0.6.2a3", "0.6.2a4", "0.6.2a5"))
    runtime = _runtime(python, kit.version)
    observed = transition.Installation(folder, runtime).observe(False, materials=True)
    _require(observed["manifest"] == verified.manifest and "feedback.py" in kit.providers(runtime))
    return runtime, observed


# Match Runtime.probe's local interpreter allowance. Each individual
# exchange has a deadline, including partial reads of a single frame.
_PROBE_SECONDS = 15


def _wait_for(pipe, event, deadline):
    poll = select.poll()
    poll.register(pipe, event)
    remaining = deadline - monotonic()
    _require(remaining > 0 and poll.poll(math.ceil(remaining * 1000)) and monotonic() <= deadline)


def _receive(reader, deadline, limit):
    data = bytearray()
    while len(data) < limit:
        _wait_for(reader.stdout, select.POLLIN, deadline)
        block = os.read(reader.stdout.fileno(), min(65536, limit - len(data)))
        _require(block)
        data.extend(block)
        if b"\n" in block:
            _require(data.count(b"\n") == 1 and data.endswith(b"\n"))
            return bytes(data)
    raise Refusal("Earlier reader exceeded the response limit.")


def _exchange(reader, seconds, *, check=False):
    deadline = monotonic() + seconds
    try:
        if check:
            _wait_for(reader.stdin, select.POLLOUT, deadline)
            _require(os.write(reader.stdin.fileno(), b"check\n") == 6)
        return _receive(reader, deadline, 3 if check else 4 * 1024 * 1024)
    except BaseException:
        # A stalled or interrupted child may still own the project's lock.
        reader.kill()
        raise


def _finish_reader(reader, seconds):
    try:
        with reader.stdin, reader.stdout:
            pass
        reader.wait(timeout=seconds)
    except BaseException:
        reader.kill()
        reader.wait(timeout=_PROBE_SECONDS)
        raise


def _earlier_session(stack, entry, root, python):
    seconds = float(os.environ.get("GRAPHVON_FEEDBACK_WAIT_SECONDS", _PROBE_SECONDS))
    _require(0.001 <= seconds <= (2**31 - 1) / 1000)
    runtime, observed = _reader(python, root, entry)
    # Neither the project nor a site startup file may choose the reader.
    reader = subprocess.Popen(
        [python, "-I", "-B", "-S", "-X", "pycache_prefix=/dev/null", "-c", _REVIEW,
         runtime.package.parent, runtime.version, root],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
        cwd=python.parent.parent, env={"HOME": str(Path.home()), "PATH": os.defpath, "LC_ALL": "C"})
    stack.callback(_finish_reader, reader, seconds)
    os.set_blocking(reader.stdin.fileno(), False)
    os.set_blocking(reader.stdout.fileno(), False)
    response = parse_json(_exchange(reader, seconds).decode())
    size = 6 if runtime.version == "0.6.2a5" else 2
    _require(isinstance(response, list) and len(response) == size and is_digest(response[0]))
    revision, summary, *snapshot = response
    fields = feedback_report.summary({"events": [], "notes": [], "incomplete": False})
    _require(isinstance(summary, dict) and summary.keys() == fields.keys())
    if snapshot:
        remaining, incomplete, linked, mixed = snapshot
        notes = summary["notes"] - summary["unlinked"]
        _require(type(remaining) is int and type(incomplete) is bool and type(linked) is int and type(mixed) is int
                 and remaining + summary["events"] + summary["notes"] == feedback_store.MAX_ROWS
                 and 0 <= mixed <= linked <= min(summary["events"], notes)
                 and bool(linked) == bool(notes) and linked + mixed <= notes)

    def confirm():
        _require(reader.poll() is None and _reader(python, root, entry) == (runtime, observed))
        _require(_exchange(reader, seconds, check=True) == b"ok\n" and reader.poll() is None)

    return summary, confirm, revision, (runtime, observed), reader, snapshot


def _source(root, version):
    scope, git = feedback_store._checkout(root)
    folder = feedback_store._location() / scope
    directory = folder.lstat()
    db = (folder / "local.db").lstat()
    return (scope, feedback_store._binding(git, version), directory.st_dev, directory.st_ino,
            db.st_dev, db.st_ino, db.st_size, db.st_ctime_ns, db.st_mtime_ns)


def _feedback_view(summary, state, *, earlier=None):
    """Keep each aggregate beside its original summary under the same consent."""
    if earlier is not None:
        # Only the fifth Alpha counts distinct calls and mixed judgments.
        # Earlier totals alone cannot distinguish repeated notes on one call.
        judgments = feedback_report.judgments(summary["events"], [])
        if summary["notes"]:
            judgments.update(status="reported", notes=summary["notes"], unlinked_notes=summary["unlinked"])
            if earlier:
                linked, mixed = earlier
                judgments.update(events_with_notes=linked, events_without_notes=summary["events"] - linked,
                                 mixed_events=mixed)
            elif summary["notes"] != summary["unlinked"]:
                judgments.update(events_with_notes=None, events_without_notes=None, mixed_events=None)
    else:
        judgments = feedback_report.judgments(summary["events"], state["notes"])
    # The summary can also be incomplete because a timing is missing.
    coverage = "incomplete" if state["incomplete"] else "unknown"
    # The metadata view for an earlier reader is usable only while its
    # revision, database instance and grant still match the prior snapshot.
    limit = feedback_store.MAX_ROWS
    capacity = dict(limit=limit, used=limit - state.remaining, remaining=state.remaining, full=state.remaining == 0)
    return dict(summary=summary, capacity=capacity, recording_coverage=coverage, judgments=judgments)


def prepare_review(entry: dict, *, details=False):
    """Finish any earlier interpreter work before taking *any* group output lock."""
    python = _option(entry, "feedback_python")
    if python is None:
        return _session(entry, None, details=details)
    root = Path(entry["root"])
    try:
        Store().verify(entry, "feedback")
        with ExitStack() as stack:
            summary, confirm, revision, provider, reader, snapshot = _earlier_session(stack, entry, root, python)
            # Bracket the source identity with the old reader's own live
            # consent checks, under its uninterrupted native lock.
            confirm()
            source = _source(root, provider[0].version)
            confirm()
        # A failed shutdown invalidates this handoff. Check only on normal
        # return so cancellation never becomes a per-project refusal.
        _require(reader.returncode == 0)
    except _UNAVAILABLE:
        raise Refusal("No current feedback review is available for this project.") from None
    return _session(entry, (summary, revision, provider, source, snapshot), details=details)


def review_session(entry: dict):
    """Keep a single reader's native lock throughout its caller's use."""
    return _session(entry, None)


@contextmanager
def _session(entry, previous, *, details=False):
    """Hold this reader's live grant through output. Recheck just before disclosure."""
    unavailable = "No current feedback review is available for this project."
    locks = ExitStack()
    try:
        try:
            Store().verify(entry, "feedback")
            # A grant for a summary does not authorize an inventory of neighboring projects.
            root = Path(entry["root"])
            python = _option(entry, "feedback_python")
            if previous is not None:
                summary, revision, provider, source, snapshot = previous
                # Serialize output with consent changes without reading an
                # earlier installation's observations in this interpreter.
                # Only the exact grant checked by that reader is applicable.
                state = locks.enter_context(feedback_store.locked(root, rows=False))
                # An automatic write in the fifth Alpha can commit after
                # its read transaction but before we capture the file stamp.
                if snapshot:
                    _require(snapshot[:2] == [state.remaining, state["incomplete"]])
                if details:
                    summary = _feedback_view(summary, state, earlier=snapshot[2:])

                def confirm():
                    _require(_reader(python, root, entry) == provider and _source(root, provider[0].version) == source
                             and state.revision and content_digest(state.revision) == revision)
                    state.recheck()
            elif python is None:
                state = locks.enter_context(feedback_store.locked(root, shared=True))
                summary = feedback_report.summary(state)
                if details:
                    summary = _feedback_view(summary, state)
                state["events"].clear()
                state["notes"].clear()
                confirm = state.recheck
            else:
                summary, confirm, *_ = _earlier_session(locks, entry, root, python)
        except _UNAVAILABLE:
            raise Refusal(unavailable) from None

        def recheck():
            try:
                Store().verify(entry, "feedback")
                confirm()
            except _UNAVAILABLE:
                raise Refusal(unavailable) from None

        recheck()
        yield summary, recheck
    finally:
        # The storage reader must not reinterpret a caller's refusal as
        # a failure of its own journal while releasing this read-only lock.
        locks.close()


def review_project(entry: dict) -> dict:
    """Return one current observation. For a group prepare all readers before taking output locks."""
    with review_session(entry) as (summary, _):
        return summary
