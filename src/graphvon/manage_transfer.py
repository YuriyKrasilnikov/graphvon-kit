"""Run the existing project switch in its own checkout, with a retained selection.

The catalogue and the preview are separate inputs. Neither one can substitute
for a current local grant. A group is a set of decisions, not a transaction.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager, redirect_stdout, redirect_stderr
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
import fcntl
import io
import os
from pathlib import Path
import secrets
import stat
import subprocess
import sys

from . import obtain
from .adoption_state import File, _change, is_digest, read, stamp
from .contracts import Refusal, canonical_json, content_digest, parse_json
from .manage_store import Store
from .transition import _version


def _now():
    return datetime.now(timezone.utc).isoformat()


def _require(ok, reason):
    if not ok:
        raise Refusal(reason)


def _private(path, directory=False):
    info = path.lstat()
    _require(info.st_uid == os.geteuid() and (
        stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700 if directory else
        stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1
    ), "Inspect ownership and permissions of the operation record.")


def _save(path, value, *, new=False):
    before = None if new else read(path)
    if before:
        _private(path)
    _change(path, before, File(canonical_json(value).encode(), 0o600), location="Operation record")


def _read(path):
    _private(path)
    return parse_json(read(path).data.decode())


@contextmanager
def _runner(directory):
    # One driver per operation. Children also lock their own project resource.
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refusal("An operator is already running this plan. Use show or pause.") from None
        yield
    finally:
        os.close(fd)


def _permitted(entry, request):
    Store().verify(entry, "update")
    channel = "preview" if request["preview"] else "stable"
    _require(entry["channel"] in ("any", channel), "The project has not selected this release channel.")


def _input(path):
    value = read(Path(path))
    _require(value is not None, "Restore the reviewed project input.")
    return stamp(value)


def _arguments(entry, request):
    settings = entry["settings"]
    full = "requirements" in settings
    args = ["--full-upgrade" if full else "--switch",
            "--preview" if request["preview"] else "--stable", request["version"], "--coordinated"]
    for key in ("record", "offline"):
        if request[key]:
            args.extend(("--" + key, request[key]))
    for key, value in sorted(settings.items()):
        if key != "feedback_python":
            args.extend(("--" + key.replace("_", "-"), value))
    if full and "push" in entry["grants"]:
        args.append("--push-owner")
    if "target_shared_python" in settings:
        _require(full and "shared" in entry["grants"],
                 "The selected shared executor requires a full inventory and the common owner's grant.")
        args.append("--shared-owner")
    return args


def _basis(payload, entry, request):
    """Bind the actual effects and owners across two separate previews.

    A newly prepared, unpinned destination has a new directory identity on
    every preview. Only its transient identifiers can vary. The source pin,
    selection, material observations, executable and both release identities
    remain bound. The installer compares the exact live plan under its writer.
    """
    reviewed = deepcopy(payload)
    checked = {}
    for key in ("requirements", "observations", "codex_settings", "from_record", "profile"):
        if key in entry["settings"]:
            checked[key] = _input(entry["settings"][key])
    if request["record"]:
        checked["record"] = _input(request["record"])
    plan = reviewed["plan"]
    if plan is not None:
        source, target = map(Path, reviewed["keep"])
        if "direct_basis" in payload:
            # The native manual takeover has just created both copies and
            # removes them on decline. Bind the original supplier instead.
            _require(is_digest(payload["direct_basis"]) and "from_record" in entry["settings"],
                     "Verify the original installation before continuing.")
            checked["selection.json"] = read(source / "selection.json").identity()
        else:
            for name in ("pin.json", "selection.json"):
                checked[name] = stamp(read(source / name))
        if read(target / "pin.json") is None:
            plan.pop("plan_id", None)
            plan.pop("instances", None)
            plan["to"].pop("location", None)
        else:
            checked["retained"] = _input(target / "pin.json")
    return content_digest([reviewed, checked])


def _participants(entry, request, payload):
    providers = payload.get("providers") or {}
    required = {}
    if providers.get("shared"):
        required["shared"] = set(providers["shared"]["members"])
    if (payload.get("plan") or {}).get("shared_pair", {}).get("handoff") == "inherit":
        checkout = obtain.Checkout.discover(Path(entry["root"]))
        required["shared"] = {str(p) for p in checkout.roots}
    if providers.get("push"):
        required["push"] = set(providers["scope"]["worktrees"])
    selected = {item["root"]: item for item in request["members"]}
    grants = [(entry, "update")]
    for grant, roots in required.items():
        _require(roots and roots <= selected.keys(),
                 "The shared operation needs all affected projects in this selection.")
        for root in sorted(roots):
            member = selected[root]
            _require(member["common"] == entry["common"], "The common Git registration changed.")
            _permitted(member, request)
            Store().verify(member, grant)
            grants.append((member, grant))
    return grants


def _group_file(directory, entry):
    return directory / ("pair-" + content_digest(entry["common"]) + ".json")


def _profile_state(entry):
    root = Path(entry["git_dir"]) / "graphvon/adoption"
    return [_input(root / name) for name in ("profile.json", "state.json")]


def _local_intent(entry, request, payload):
    """The local work left after an authorized shared executor replacement.

    Preserve policy, project files, owners, inputs, worktree identities, the
    original release and target. Only native outputs of the common handoff
    may change. Their *new* instances are checked against the operation receipt.
    """
    data = deepcopy(payload)
    plan = data["plan"]
    pair = plan["shared_pair"]
    _require(pair["handoff"] == "retain" and pair["worktrees_sha256"] == plan["material_consumers"],
             "Review the selected shared registration before continuing.")
    profile = Path(entry["git_dir"]) / "graphvon/adoption/profile.json"
    policy = parse_json(read(profile).data.decode())
    policy.pop("shared_git")
    policy.pop("shared_executor")
    for event in obtain.EVENTS:
        policy["handlers"][event].pop("sha256")
    for key in ("executor_sha256", "manifest", "version", "revision", "worktrees_sha256"):
        del pair[key]
    del data["providers"]["shared"], data["executors"]["shared"]
    del plan["material_consumers"], plan["recovery"]
    # These two cover the entire original preview, including peer state.
    # Each native writer still requires its own exact current instance.
    plan.pop("plan_id", None)
    plan.pop("instances", None)
    for item in plan["effects"]:
        if item["item"] == "profile":
            _require(item["owner"] == item["next_owner"] == "graphvon",
                     "The shared handoff requires a managed profile.")
            for key in ("choice", "instance"):
                del item[key]
            for key in ("installed", "local", "proposed"):
                item[key].pop("sha256", None)
    return content_digest([_basis(data, entry, request), policy])


def _shared_ticket(entry, payload):
    common = payload["providers"]["shared"]
    return content_digest([entry["common"], sorted(common["members"]), common["executor"],
                           common["target"], payload["target"]])


def _native_record(entry):
    checkout = obtain.Checkout.discover(Path(entry["root"]))
    _require(str(checkout.common) == entry["common"] and str(checkout.git_dir) == entry["git_dir"],
             "The shared checkout has changed.")
    initial = Path.home() / ".local/share/graphvon/releases" / obtain._scope(checkout)
    return stamp(read(initial.with_suffix(".upgrade")))


def _group_inputs(request, shared):
    """Bind participant files at preview, before any checkout starts its switch."""
    inputs = {}
    for member in request["members"]:
        if member["name"] in shared:
            inputs[member["name"]] = {
                key: _input(member["settings"][key])
                for key in ("requirements", "observations", "codex_settings", "from_record", "profile")
                if key in member["settings"]}
    release_record = _input(request["record"]) if request["record"] else None
    return content_digest([inputs, release_record])


def _reservation(directory, entry, request, approved, payload):
    """Tie a single interrupted native writer to the exact approved operation."""
    native = _native_record(entry)
    _require(native and payload.get("resume_receipt", native) == native
             and approved["ticket"] == _shared_ticket(entry, payload)
             and payload["target"] == approved["release"]
             and approved["group_inputs"] == _group_inputs(request, approved["shared"]),
             "Restore the original shared upgrade and its release before continuing.")
    target = Path(payload["keep"][-1])
    binding = content_digest([directory.name, entry, approved, native,
                              _input(target / "pin.json"), _input(target / "selection.json")])
    return {"plan_id": directory.name, "ticket": approved["ticket"],
            "writer": entry["name"], "binding": binding}


def _check_reservation(path, expected):
    record = _read(path)
    _require(record.get("state") in ("reserved", "verified")
             and all(record.get(k) == v for k, v in expected.items()),
             "Reconcile the previous common writer and its approved inputs.")
    return record


def _publish_pair(directory, entry, request, payload):
    """Attribute a completed common transfer to just this plan and its actual members."""
    common = payload["providers"]["shared"]
    members = {}
    for member in request["members"]:
        if member["root"] in common["members"]:
            local = obtain.Journal(Path(member["root"]), Path(member["git_dir"]))
            pair = obtain.SharedPair(Path(member["common"]))
            pair.check_current()
            pair.check_slots()
            _require(pair.selected(local) and pair.entries[obtain.EVENTS[0]].choice == common["executor"],
                     "The common transfer has not been verified for each selected checkout.")
            members[member["name"]] = _profile_state(member)
    _require(len(members) == len(common["members"]), "A shared participant is missing.")
    bundle = Path(payload["keep"][-1]) / "bundle"
    kit = obtain.Bundle(bundle)
    _require(kit.version == payload["target"]["version"] and kit.revision == payload["target"]["revision"],
             "Check the retained common supply before the next project.")
    path = _group_file(directory, entry)
    _, saved = _load(directory.name)
    approved = next(row["preview"] for row in saved["targets"] if row["entry"] == entry)
    intent = _reservation(directory, entry, request, approved, payload)
    before = read(path)
    previous = _check_reservation(path, intent)
    final = {**intent, "state": "verified", "executor": common["executor"], "python": common["target"],
             "bundle": str(bundle), "manifest": kit.sha, "profiles": members}
    if previous["state"] == "reserved":
        _change(path, before, File(canonical_json(final).encode(), 0o600), location="Common transfer")
    _require(_read(path) == final, "The recorded common transfer differs from the active participants.")


def _recovering(directory, entry, approved, request):
    """Identify the writer before asking its temporarily detached peers for a preview."""
    if directory is None or not approved or "ticket" not in approved:
        return None
    path = _group_file(directory, entry)
    if read(path) is None:
        return None
    record = _check_reservation(path, {"plan_id": directory.name, "ticket": approved["ticket"]})
    writer = next((m for m in request["members"] if m["name"] == record["writer"]), None)
    _require(writer and writer["common"] == entry["common"] and writer["name"] in approved["shared"],
             "Restore the original common writer.")
    _permitted(writer, request)
    Store().verify(writer, "shared")
    if _native_record(writer):
        return writer["name"]
    _require(record["state"] == "verified", "The native receipt is missing for an unfinished handoff.")
    return None


def _continuation(directory, entry, approved):
    if directory is None or not approved or "ticket" not in approved:
        return None
    path = _group_file(directory, entry)
    if not read(path):
        return None
    receipt = _read(path)
    _require(receipt.get("state") == "verified" and receipt["plan_id"] == directory.name
             and receipt["ticket"] == approved["ticket"]
             and receipt["python"] == entry["settings"]["target_shared_python"]
             and sorted(receipt["profiles"]) == sorted(approved["shared"]),
             "Review the authorized common transfer and its participants.")
    return receipt


def _check_continuation(entry, request, payload, receipt, approved):
    plan = payload["plan"]
    shared = plan["shared_pair"]
    _require(not payload["providers"]["shared"] and receipt["writer"] != entry["name"]
             and payload["executors"]["shared"] == receipt["python"]
             and shared["executor_sha256"] == receipt["executor"] and shared["manifest"] == receipt["manifest"]
             and shared["version"] == payload["target"]["version"]
             and shared["revision"] == payload["target"]["revision"]
             and receipt["profiles"][entry["name"]] == _profile_state(entry)
             and approved.get("after_pair") == _local_intent(entry, request, payload),
             "The remaining local work differs from the approved common change. Review a new plan.")


def _describe(entry, request, payload):
    target = payload["target"]
    _require((target["version"], target["preview"]) == (request["version"], request["preview"]),
             "The installer resolved a different release.")
    _require(not payload.get("held"), "Resolve the provider holds before accepting the transfer.")
    participants = _participants(entry, request, payload)
    plan = payload["plan"] or {}
    effects = [{k: item[k] for k in ("item", "action", "owner", "next_owner") if k in item}
               for item in plan.get("effects", [])]
    extra = {}
    if (payload.get("providers") or {}).get("shared"):
        extra["ticket"] = _shared_ticket(entry, payload)
        extra["group_inputs"] = _group_inputs(request, [m["name"] for m, g in participants if g == "shared"])
        if plan.get("shared_pair", {}).get("handoff") == "retain":
            extra["after_pair"] = _local_intent(entry, request, payload)
    return {"status": "ready", "subject": _basis(payload, entry, request), **extra,
            "source": payload["source"]["version"], "release": target, "effects": effects,
            "shared": [member["name"] for member, grant in participants if grant == "shared"],
            "push": [member["name"] for member, grant in participants if grant == "push"]}


class _Control:
    def __init__(self, entry, request, approved, directory):
        self.entry, self.request = entry, request
        self.approved, self.directory = approved, directory
        self.preview = self.refusal = None
        self.grants = []
        self.started = False
        self.receipt = self.original = self.common = None
        self.recovering = None
        self.locks = ExitStack()

    def _check(self):
        _permitted(self.entry, self.request)
        if self.directory is not None:
            _require(not _paused(self.directory), "The operator paused this plan.")

    def confirm(self, payload):
        try:
            self._check()
            _require(self.preview is None, "Review the additional action separately.")
            self.preview = _describe(self.entry, self.request, payload)
            self.grants = _participants(self.entry, self.request, payload)
            if self.recovering is not None:
                _require(payload["action"] == "reconcile" and payload.get("resume_receipt")
                         and payload["plan"] is None and payload["source"] == payload["target"]
                         and self.preview["shared"] == self.original["shared"]
                         and self.preview["push"] == self.original["push"],
                         "The native operation is not the active shared handoff.")
                intent = _reservation(self.recovering, self.entry, self.request, self.original, payload)
                _check_reservation(_group_file(self.recovering, self.entry), intent)
                self.common = payload
                self.preview = self.original
            elif self.receipt is not None:
                _check_continuation(self.entry, self.request, payload, self.receipt, self.original)
                _admit({"entry": self.entry, "preview": self.original}, self.request)
                self.grants.extend((member, "shared") for member in self.request["members"]
                                   if member["name"] in self.original["shared"])
                self.preview = self.original
            elif "ticket" in self.preview:
                self.common = payload
            if self.approved is None:
                return False
            _require(self.preview["subject"] == self.approved.get("subject")
                     and self.preview.get("group_inputs") == self.approved.get("group_inputs")
                     and self.preview["release"] == self.approved["release"],
                     "The native plan changed. Inspect the remaining work and issue a fresh plan.")
            return True
        except Refusal as error:
            self.refusal = str(error)
            raise

    def before_write(self, phase):
        self.locks.close()
        try:
            _require(self.approved and self.preview and self.grants, "A reviewed project plan is required.")
            for member, grant in self.grants:
                self.locks.enter_context(Store().authorize(member, grant))
            self._check()
            if "ticket" in self.approved:
                _require(self.approved["group_inputs"] == _group_inputs(self.request, self.approved["shared"]),
                         "An input changed in the selected group. Review all affected participants.")
            if self.common is not None and (phase == "shared" or self.recovering is not None):
                intent = _reservation(self.directory, self.entry, self.request, self.approved, self.common)
                path = _group_file(self.directory, self.entry)
                if phase == "shared" and self.recovering is None:
                    _save(path, {**intent, "state": "reserved"}, new=True)
                _check_reservation(path, intent)
            if self.receipt is not None:
                _require(phase != "shared" and self.receipt == _continuation(
                    self.directory, self.entry, self.original)
                    and self.receipt["profiles"][self.entry["name"]] == _profile_state(self.entry),
                    "The verified common handoff changed before local activation.")
            self.started = True
            _save(_progress(self.directory, self.entry),
                  {"status": "running", "phase": phase, "observed_at": _now()})
        except Refusal as error:
            self.refusal = str(error)
            raise


    def publish_pair(self):
        # Called while the native writer still holds its receipt. A lost
        # reply leaves enough evidence to verify the very same publication.
        _require(self.common and self.started, "Missing common transfer approval.")
        _publish_pair(self.directory, self.entry, self.request, self.common)


def _progress(directory, entry):
    return directory / (content_digest(entry["name"]) + ".json")


def _paused(directory):
    return read(directory / "pause") is not None


def _settled_target(entry, expected):
    # This is a hint to the native reader, never an activation decision.
    # The caller still needs the installer's complete, locked current check.
    checkout = obtain.Checkout.discover(Path(entry["root"]))
    initial = Path.home() / ".local/share/graphvon/releases" / obtain._scope(checkout)
    choice = obtain._Choice.load(initial)
    if (choice.pending or choice.preparing or choice.staging or choice.retiring
            or read(initial.with_suffix(".upgrade")) or not initial.exists()):
        return False
    choice.check_pin(choice.active)
    installed = obtain._pinned(choice.home(choice.active), -1)
    return asdict(installed.release) == expected


def _local(entry, request, approved, directory):
    _require(Path.cwd() == Path(entry["root"]), "Unexpected working directory.")
    controller = _Control(entry, request, approved, directory)
    controller._check()
    if approved is None and request.get("readback") and _settled_target(entry, request["readback"]):
        # A completed activation may outlive the external record and supply.
        # A preview cannot approve a new operation, even if the pin changes.
        request = {**request, "record": None, "offline": None}
    scope = "full" if entry["settings"].get("requirements") else "selection"
    arguments = entry
    parent = directory
    original = approved
    if approved is None and request.get("resume_plan"):
        parent, saved = _load(request["resume_plan"])
        original = next(row["preview"] for row in saved["targets"] if row["entry"] == entry)
    recovering = _recovering(parent, entry, original, request)
    if recovering is not None:
        _require(entry["name"] == recovering, "Resume the original common writer first.")
        controller.recovering, controller.original = parent, original
    receipt = None if recovering else _continuation(parent, entry, original)
    if receipt is not None:
        controller.receipt, controller.original = receipt, original
        arguments = {**entry, "settings": {**entry["settings"], "shared_python": receipt["python"],
                                           "shared_bundle": receipt["bundle"]}}
    output = io.StringIO()
    try:
        with redirect_stdout(output), redirect_stderr(output):
            code = obtain.main(_arguments(arguments, request), management=controller)
    finally:
        controller.locks.close()
    if controller.refusal:
        return {"status": "pending" if controller.started else "held", "reason": controller.refusal}
    if approved is None and controller.preview and code == 1:
        return {**controller.preview, "scope": scope}
    last = output.getvalue().strip().splitlines()
    try:
        result = parse_json(last[-1]) if last else {}
    except (ValueError, Refusal):
        result = {}
    release = result.get("release")
    if (release and release["version"] == request["version"] and release["preview"] == request["preview"]
            and (approved is None or release == approved["release"])):
        if code == 0 and (result.get("status") in ("current", "switched") or result.get("complete") is True):
            return {"status": "updated" if controller.started else "current",
                    "scope": scope, "release": release, "events": result.get("events", "see component status")}
        if code == 1 and result.get("status") == "upgrade pending":
            return {"status": "pending", "scope": scope, "release": release,
                    "missing_observations": len(result.get("coverage_gaps", [])),
                    "reason": "Review pending providers and automatic observations."}
    return {"status": "unknown" if controller.started else "held",
            "reason": result.get("reason") or "Inspect the local installer and retained project state."}


# Child processes keep separate working directories and installer locks.
_WORKER = """import sys
sys.path.insert(0, sys.argv[1])
from graphvon.manage_transfer import _worker
_worker()
"""


def _worker():
    data = parse_json(sys.stdin.read())
    directory = None
    if data["plan_id"]:
        directory, saved = _load(data["plan_id"])
        _require(saved["request"] == data["request"] and
                 any(row["entry"] == data["entry"] and row["preview"] == data["approved"]
                     for row in saved["targets"]), "The retained operation changed.")
    _require((directory is None) == (data["approved"] is None), "A plan is required to apply changes.")
    try:
        result = _local(data["entry"], data["request"], data["approved"], directory)
    except (Refusal, OSError, ValueError) as error:
        result = {"status": "held" if directory is None else "unknown",
                  "reason": str(error) if isinstance(error, Refusal) else "Check project inputs."}
    print(canonical_json(result))


def _invoke(entry, request, approved=None, directory=None):
    data = {"entry": entry, "request": request, "approved": approved,
            "plan_id": directory.name if directory else None}
    process = subprocess.run(
        [sys.executable, "-I", "-B", "-c", _WORKER, str(Path(__file__).resolve().parents[1])],
        cwd=entry["root"], input=canonical_json(data), capture_output=True, text=True)
    if process.returncode:
        return {"status": "unknown" if approved else "held",
                "reason": "The installer did not return a result. Reconcile before retrying."}
    return parse_json(process.stdout)


def _protected(entry, request, approved=None, directory=None):
    try:
        _permitted(entry, request)
        return _invoke(entry, request, approved, directory)
    except Refusal as error:
        return {"status": "held", "reason": str(error)}
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
        return {"status": "unknown" if directory else "held", "reason": "Inspect this installation locally."}


def _batches(rows, run):
    """Do not race the same shared Git directory or client inventory."""
    batches = []
    for row in rows:
        entry = row["entry"]
        keys = {entry["common"]}
        for name in ("codex_settings", "target_shared_python"):
            if name in entry["settings"]:
                keys.add(os.path.realpath(entry["settings"][name]))
        collisions = [i for i, (seen, _) in enumerate(batches) if seen & keys]
        batch = max(collisions, default=-1) + 1
        if batch == len(batches):
            batches.append((set(), []))
        batches[batch][0].update(keys)
        batches[batch][1].append(row)
    with ThreadPoolExecutor() as executor:
        for _, batch in batches:
            list(executor.map(run, batch))


def _load(plan_id):
    _require(is_digest(plan_id), "Use the exact plan identifier.")
    directory = Store().directory() / plan_id
    _private(directory, True)
    saved = _read(directory / "plan.json")
    _require(content_digest(saved) == plan_id and saved.get("schema") == 1,
             "The retained plan is inconsistent. Inspect the original selection.")
    return directory, saved


def _results(directory, saved):
    projects = []
    for row in saved["targets"]:
        entry = row["entry"]
        path = _progress(directory, entry)
        data = _read(path) if read(path) else row["preview"]
        try:
            _permitted(entry, saved["request"])
        except Refusal:
            data = {"status": "held", "reason": "The selected grant or registration is no longer current."}
        projects.append({"name": entry["name"], **data})
    return projects


def _show(directory, saved):
    projects = _results(directory, saved)
    states = {row["status"] for row in projects}
    if _paused(directory):
        status = "paused"
    elif states <= {"updated", "current"}:
        status = "complete" if read(directory / "started") else "ready"
    elif "running" in states:
        status = "running"
    elif states <= {"ready", "current"}:
        status = "ready"
    elif "held" in states and (saved["request"]["strict"] or states == {"held"}):
        status = "held"
    else:
        status = "partial"
    return {"plan_id": directory.name, "status": status, "version": saved["request"]["version"],
            "strict": saved["request"]["strict"], "created_at": saved["created_at"], "projects": projects}


def plan(entries, *, version, preview, record=None, offline=None, strict=False):
    """Prepare the explicit selection. A declined installer preview cannot activate a project."""
    _version("v" + version, preview)
    _require(entries and len({e["root"] for e in entries}) == len(entries),
             "Select each project once.")
    for path in (record, offline):
        if path is not None:
            _require(path.is_absolute() and ".." not in path.parts, "Use absolute release inputs.")
    request = {"version": version, "preview": preview, "record": str(record) if record else None,
               "offline": str(offline) if offline else None, "strict": strict, "members": entries}
    rows = [{"entry": e} for e in entries]

    def prepare(row):
        row["preview"] = _protected(row["entry"], request)

    _batches(rows, prepare)
    # The first writer will touch every selected profile sharing its pair.
    # A disagreeing member cannot be treated as an independent failure.
    by_name = {row["entry"]["name"]: row["preview"] for row in rows}
    for row in rows:
        preview = row["preview"]
        if "ticket" in preview and any(by_name[n].get("ticket") != preview["ticket"]
                                       for n in preview["shared"]):
            row["preview"] = {"status": "held", "reason": "Review the common executor in all selected projects."}
    releases = {content_digest(row["preview"]["release"]) for row in rows if "release" in row["preview"]}
    _require(len(releases) <= 1, "Conflicting release identities for the selected version.")
    saved = {"schema": 1, "nonce": secrets.token_hex(16), "created_at": _now(),
             "request": request, "targets": rows}
    directory = Store().directory() / content_digest(saved)
    directory.mkdir(mode=0o700)
    _save(directory / "plan.json", saved, new=True)
    return _show(directory, saved)


def _admit(row, request):
    _permitted(row["entry"], request)
    preview = row["preview"]
    _require(preview["status"] in ("ready", "current"), "The original preview needs a fresh decision.")
    for grant in ("shared", "push"):
        for name in preview.get(grant, []):
            member = next(item for item in request["members"] if item["name"] == name)
            _permitted(member, request)
            Store().verify(member, grant)
    if "ticket" in preview:
        _require(preview["group_inputs"] == _group_inputs(request, preview["shared"]),
                 "The reviewed inputs of a shared participant changed.")


def operate(action, plan_id):
    """Pause stops new operations. A lost response always goes back through native inspection."""
    directory, saved = _load(plan_id)
    request = saved["request"]
    marker = directory / "pause"
    if action == "pause":
        if not _paused(directory):
            _save(marker, {"at": _now()}, new=True)
        return _show(directory, saved)
    if action == "show":
        return _show(directory, saved)
    _require(action in ("apply", "resume"), "Choose apply, resume, pause or show.")
    with _runner(directory):
        if _paused(directory):
            if action != "resume":
                return _show(directory, saved)
            _change(marker, read(marker), None, location="Operation pause")
        started = directory / "started"
        if read(started) and action == "apply":
            return _show(directory, saved)
        pending = []
        verify = []
        denied = False
        for row in saved["targets"]:
            entry = row["entry"]
            path = _progress(directory, entry)
            previous = _read(path) if read(path) else {}
            completed = previous.get("status") in ("updated", "current") or bool(
                previous.get("completed_previously"))
            try:
                _admit(row, request)
            except (Refusal, OSError) as error:
                denied = True
                # Report this decision, even if a previous attempt succeeded.
                # A later retry must still verify an earlier effect read-only.
                reason = str(error) if isinstance(error, Refusal) else "Restore the selected input."
                _save(path, {"status": "held", "reason": reason, "observed_at": _now(),
                             "previous_status": previous.get("previous_status") or previous.get("status"),
                             "completed_previously": completed})
                continue
            if completed:
                verify.append(row)
                continue
            pending.append(row)
        if request["strict"] and denied:
            return _show(directory, saved)
        # A completed member is never sent back for another write. On
        # resumption verify that its native installation is still active.
        # Strict groups re-establish every preview before admitting any
        # writes. The installer still rechecks at each actual decision.
        refused = set()
        observed = set()

        def validate(row):
            entry = row["entry"]
            path = _progress(directory, entry)
            expected = row["preview"]
            lookup = ({**request, "readback": expected["release"], "resume_plan": plan_id}
                      if action == "resume" else request)
            fresh = _protected(entry, lookup)
            if fresh.get("release") == expected.get("release"):
                if (fresh["status"] == "pending" and fresh.get("scope") == "full"
                        and "missing_observations" in fresh):
                    # Native activation was observed. Keep the outstanding
                    # cases visible without writing to this project again.
                    _save(path, {**fresh, "observed_at": _now()})
                    observed.add(entry["name"])
                    return
                if fresh["status"] == "current":
                    if row not in verify or _read(path).get("completed_previously"):
                        _save(path, {**fresh, "observed_at": _now()})
                    return
                if row not in verify and fresh == expected:
                    return
            refused.add(entry["name"])
            _save(path, {"status": "held", "reason": "Native state changed. Review a new plan.",
                         "observed_at": _now(), "completed_previously": row in verify})

        # Do not ask an interrupted writer's detached peers to prove a
        # settled membership before the writer can restore that membership.
        deferred = []
        now = []
        for row in pending:
            entry = row["entry"]
            try:
                owner = _recovering(directory, entry, row["preview"], request)
            except (Refusal, OSError, ValueError, KeyError, TypeError):
                refused.add(entry["name"])
                _save(_progress(directory, entry), {"status": "held", "observed_at": _now(),
                      "reason": "Check the common transfer receipt and its original owner."})
                continue
            (deferred if owner and owner != entry["name"] else now).append(row)
        _batches([*verify, *(now if request["strict"] or action == "resume" else [])], validate)
        if request["strict"] and refused:
            return _show(directory, saved)
        if not read(started):
            _save(started, {"at": _now()}, new=True)

        def apply(row):
            entry = row["entry"]
            path = _progress(directory, entry)
            if (_paused(directory) or entry["name"] in refused or entry["name"] in observed
                    or read(path) and _read(path)["status"] == "current"):
                return
            try:
                _admit(row, request)
            except Refusal as error:
                _save(path, {"status": "held", "reason": str(error)})
                return
            _save(path, {"status": "running", "phase": "checking", "observed_at": _now()})
            result = _protected(entry, request, row["preview"], directory)
            if result.get("status") in ("current", "updated") and result.get("release") != row["preview"]["release"]:
                result = {"status": "unknown", "reason": "Verify the resulting release before continuing."}
            _save(path, {**result, "observed_at": _now()})

        _batches(now, apply)
        if deferred and not _paused(directory):
            _batches(deferred, validate)
            if not (request["strict"] and refused):
                _batches(deferred, apply)
        return _show(directory, saved)
