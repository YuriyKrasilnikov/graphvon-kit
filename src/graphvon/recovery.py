"""Review direct installations and recover a changed installation from verified inputs."""

from __future__ import annotations

from argparse import Namespace
from base64 import b64decode, b64encode, urlsafe_b64encode
from contextlib import ExitStack
from copy import deepcopy
import ctypes
from dataclasses import asdict, dataclass
import errno
from hashlib import sha256
from importlib._bootstrap_external import _code_to_timestamp_pyc
from importlib.util import cache_from_source
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
from typing import Protocol
from zipfile import ZipFile

from .adopt import CODEX, NOTICE, Bundle, Checkout, Item, Plan, Runtime, Selection, _git, _settings_paths
from .adoption_state import (
    EVENTS, File, Journal, SharedPair, _birth, _change, checkout_identity, digest, inspect_destination, is_digest,
    read, same_file, stamp, writer,
)
from .contracts import Refusal, canonical_json, content_digest, parse_json
from .git_docs import check_materials, check_setup, validate_profile
from .transition import (
    DIRECT_040 as DIRECT_040, DIRECT_041 as DIRECT_041, Installation, _DIRECT_04, _READERS_04, _check_monitor,
)


class _ReviewedPlan(Plan):
    """Run normal selection, dependency and destination checks on an in-memory journal."""

    def __init__(self, current: Journal, bundle: Path, runtime: Runtime,
                 profile: Path, settings: Path | None):
        self._proposed = current
        super().__init__(current.root, bundle, runtime, profile, codex_settings=settings)

    def _read_journal(self):
        return self._proposed


def _required(path: Path) -> File:
    value = read(path)
    if value is None:
        raise Refusal("A recovery input is missing. Keep the original installation.")
    return value


def _place(path: Path) -> list:
    info = path.lstat()
    return [str(path), info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid]


def _direct(checkout: Checkout) -> None:
    if (checkout.shared or checkout.configured or checkout.roots != (checkout.root,)
            or any(checkout.slots[e] != checkout.git_dir / "hooks" / e for e in EVENTS)
            or read(checkout.common / SharedPair.state) is not None
            or _git(checkout.root, "config", "--get-regexp", r"^hook\.", optional=True)):
        raise Refusal("Recovery requires one checkout with its original local Git pair, "
                      "without shared selections, configured slots or hook overrides.")
    _check_monitor(checkout.root)


class Review:
    def __init__(self, root: Path, bundle: Path, python: Path, profile: Path,
                 settings: Path | None, *, previous: Journal | None = None):
        self.inputs = (root, bundle, python, profile, settings)
        self.checkout = c = Checkout.discover(root)
        _direct(c)
        self.original = old = previous if previous is not None else Journal(root, c.git_dir)
        if old.legacy or old.release_change or not old.entries:
            raise Refusal("Select the original settled version 2 journal.")
        old.check_current()
        self._private()
        original_file = _required(old.path)
        kit = Bundle(bundle)
        if _DIRECT_04.get(kit.sha) != kit.version:
            raise Refusal("Select the verified published direct 0.4.0 or 0.4.1 bundle and original interpreter.")
        packages = tuple((python.parent.parent / "lib").glob("python*/site-packages/graphvon"))
        if len(packages) != 1:
            raise Refusal("Select the original interpreter with one installed Graphvon package.")
        runtime = Runtime(kit.version, packages[0], str(python))
        observed = Installation(bundle, runtime).observe(True, materials=True)
        providers = kit.providers(runtime)
        if any(name not in providers or (runtime.package / name).read_bytes()
               != Path(__file__).with_name(name).read_bytes() for name in _READERS_04):
            raise Refusal("Use a maintenance client with matching journal, contract and method readers.")

        manifest = bundle / "manifest.json"
        self.files = {profile: _required(profile), manifest: _required(manifest)}
        if settings is not None:
            self.files[settings] = _required(settings)
            _, paths = _settings_paths(self.files[settings], root)
            self.files.update({path: read(path) for path in paths.values()})
        plain = _ReviewedPlan(deepcopy(old), bundle, runtime, profile, settings)
        if (plain.selection.project_roles or plain.selection.handlers.keys() != set(EVENTS)
                or any(plain.selection.handlers.values())
                or any(key not in old.entries or old.entries[key].owner != "graphvon"
                       for key in ("profile", *EVENTS))):
            raise Refusal("The selected installation must use its original supplied Git pair.")
        if (not plain.same_release or not plain.compatible or plain.unmapped
                or set(plain.items) != set(old.entries)):
            raise Refusal("Reconcile the release and exact local selection before recovery.")
        for name in plain.selection.method_inputs().values():
            self.files[root / name] = _required(root / name)
        self.new = proposed = deepcopy(old)
        self.changes = changes = {}
        for key, entry in proposed.entries.items():
            item = plain.items[key]
            if (entry.phase != "installed" or item.target != entry.target
                    or item.source != entry.source or item.local is None
                    or item.supplied is None or item.supplied.identity() != entry.supplied
                    or item.local.identity() != entry.installed):
                raise Refusal(f"Recovery item {key} is missing, changed or unsettled. Keep local work intact.")
            inspect_destination(item.path, "Selected item " + key)
            if item.path != c.destination(key, entry.target):
                raise Refusal("The selected destination differs from its original role.")
            local = _required(item.path)
            if not same_file(local, item.local):
                raise Refusal("A selected file changed during inspection. Preview again.")
            self.files[item.path] = local
            if entry.outcome(local) == "installed":
                continue
            if entry.owner != "graphvon" or entry.outcome(local) != "unconfirmed ownership":
                raise Refusal("The recorded selection needs its owner's attention.")
            changes[key] = {"target": entry.target, "owner": entry.owner, "prior": entry.published,
                            "observed": local.stamp, "material": local.identity()}
            # A new acceptance updates only instance confirmation. Preserve
            # preparation evidence, the original choice and restorable settings.
            entry.published = local.stamp
        self.plan = plan = _ReviewedPlan(proposed, bundle, runtime, profile, settings)
        holds = {key: item.reason or item.action for key, item in plan.items.items()
                 if item.reason or item.action != "unchanged" or not item.matches_choice()}
        if (plan.checkout != c or plan.unmapped or not plan.compatible or not plan.same_release
                or set(plan.items) != set(old.entries) or holds):
            raise Refusal("The current selection has unresolved Plan preconditions: " + canonical_json(holds))
        old.check_current()
        self.check_files()
        # The proposed normal Plan must also be reproducible after Journal.save.
        # Only its old journal binding changes during that publication.
        selection = {key: value for key, value in plan.snapshot.items() if key != "recovery_sha256"}
        self.basis = {
            "checkout": _place(root), "git": _place(c.git_dir),
            "git_config": content_digest(_git(root, "config", "--null", "--list").hex()),
            "bundle": str(bundle), "runtime": runtime.locations(), "provider": observed,
            "inputs": {str(path): {"instance": stamp(file), "material": file.identity() if file else None}
                       for path, file in self.files.items()},
            "selection": content_digest(selection),
        }
        self.snapshot = {"basis": self.basis, "journal": old.binding,
                         "old": original_file.identity(), "review": changes}
        self.plan_id = content_digest(["accept-current-v1", self.snapshot])
        self.evidence = self._evidence(self.plan_id)
        self.receipt = File((canonical_json({
            "version": 1, "operation": "accept current instances", "plan": self.plan_id,
            "snapshot": self.snapshot, "previous": b64encode(original_file.data).decode(),
            "proposed": {key: asdict(entry) for key, entry in proposed.entries.items()},
            "directories": proposed.directories,
        }) + "\n").encode(), 0o600)

    def _private(self) -> None:
        path = self.original.path.parent
        info = path.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077
                or info.st_uid != os.geteuid()):
            raise Refusal("Retain recovery evidence only in the existing owner-only adoption directory.")
        if self.original.path.lstat().st_uid != os.geteuid():
            raise Refusal("The installation owner must reconcile the journal owner before recovery.")

    def _evidence(self, decision: str) -> Path:
        if not is_digest(decision):
            raise Refusal("Use the exact reviewed recovery plan_id.")
        return self.original.path.with_name(f"accepted-{decision}.json")

    def check_files(self) -> None:
        self._private()
        for path, observed in self.files.items():
            inspect_destination(path, "Recovery input")
            if not same_file(read(path), observed):
                raise Refusal("A reviewed input changed. Preserve both states and preview again.")
        if check_setup(self.checkout.root):
            raise Refusal("Git setup is incomplete. Have the checkout owner restore both handlers "
                          "and the selected inputs before recovery.")

    def _check_receipt(self, retained: File, decision: str) -> None:
        """Require a restorable prior journal differing only at reviewed publications."""
        try:
            saved = parse_json(retained.data.decode("utf-8"))
            if (set(saved) != {"version", "operation", "plan", "snapshot", "previous",
                              "proposed", "directories"}
                    or type(saved["version"]) is not int or saved["version"] != 1
                    or saved["operation"] != "accept current instances" or saved["plan"] != decision):
                raise ValueError
            snapshot = saved["snapshot"]
            if (not isinstance(snapshot, dict)
                    or set(snapshot) != {"basis", "journal", "old", "review"}
                    or not is_digest(snapshot["journal"])
                    or content_digest(["accept-current-v1", snapshot]) != decision
                    or canonical_json(snapshot["basis"]) != canonical_json(self.basis)):
                raise ValueError
            proposed = {key: asdict(entry) for key, entry in self.new.entries.items()}
            if (canonical_json(saved["proposed"]) != canonical_json(proposed)
                    or canonical_json(saved["directories"]) != canonical_json(self.new.directories)
                    or not isinstance(saved["previous"], str)):
                raise ValueError
            previous = b64decode(saved["previous"], validate=True)
            if snapshot["old"] != File(previous, 0o600).identity():
                raise ValueError
            prior = parse_json(previous.decode("utf-8"))
            checksum = prior.pop("sha256")
            if checksum != content_digest(prior):
                raise ValueError
            reviewed = snapshot["review"]
            if (not isinstance(reviewed, dict) or not reviewed
                    or not reviewed.keys() <= proposed.keys()):
                raise ValueError
            for key, change in reviewed.items():
                entry = self.new.entries[key]
                if (not isinstance(change, dict) or not is_digest(change.get("prior"))
                        or entry.owner != "graphvon" or change["prior"] == entry.published
                        or canonical_json(change) != canonical_json({
                            "target": entry.target, "owner": entry.owner, "prior": change["prior"],
                            "observed": entry.published, "material": entry.installed,
                        })):
                    raise ValueError
                proposed[key]["published"] = change["prior"]
            # These entries were validated against the current Plan. Reconstructing
            # the prior record from them also binds every role, path and field.
            expected = {"version": 2, "root": str(self.checkout.root),
                        "git_dir": str(self.checkout.git_dir), "items": proposed,
                        "directories": self.new.directories}
            if canonical_json(prior) != canonical_json(expected):
                raise ValueError
        except (TypeError, ValueError, KeyError, AttributeError, RecursionError, Refusal) as exc:
            raise Refusal("Earlier acceptance lacks intact matching prior evidence. "
                          "Preserve the receipt and journal for their owner before retrying.") from exc

    def show(self) -> dict:
        return {"status": "decision required" if self.changes else "unchanged",
                "purpose": "Accept the listed current instances as NEW. No file continuity is inferred.",
                "plan_id": self.plan_id, "source": self.snapshot,
                "items": self.plan.preview()["items"],
                "evidence": str(self.evidence) if self.changes else None,
                "limits": "Bindings only. Event execution, client activation and trust require separate observation."}

    def _verified(self) -> dict:
        current = Review(*self.inputs)
        if (current.changes or current.basis != self.basis
                or current.original.entries != self.new.entries
                or current.original.directories != self.new.directories):
            raise Refusal("Recovery outcome changed. Preserve the journal and evidence and preview again.")
        result = current.plan.verify()
        current.original.check_current()
        current.check_files()
        if result["status"] != "prepared":
            raise Refusal("Recovery bindings remain incomplete: " + canonical_json({
                "gaps": result["gaps"], "setup": result["setup"], "unmapped": result["unmapped"],
            }))
        return result

    def accept(self, decision: str) -> dict:
        evidence = self._evidence(decision)
        inspect_destination(evidence, "Acceptance evidence")
        retained = read(evidence)
        if retained is not None and (retained.mode != 0o600 or evidence.lstat().st_uid != os.geteuid()):
            raise Refusal("Acceptance evidence requires owner-only access. Preserve it for its owner.")
        if not self.changes:
            # A lost response may be retried without publishing another record.
            # A receipt is never permission to accept subsequently changed files.
            if retained is None and decision != self.plan_id:
                raise Refusal("No matching acceptance evidence. Review the current proposal.")
            if retained is not None:
                self._check_receipt(retained, decision)
            result = self._verified()
            if not same_file(read(evidence), retained):
                raise Refusal("Acceptance evidence changed during verification.")
            return {"status": "unchanged", "binding": result["binding"],
                    "evidence": str(evidence) if retained else None}
        if self.plan_id != decision:
            raise Refusal("Review the current proposal and explicitly accept that exact set.")

        def recheck():
            self.original.check_current()
            current = Review(*self.inputs, previous=self.original)
            if current.plan_id != decision or current.receipt != self.receipt:
                raise Refusal("A recovery input changed. Preview the selection again.")
            self.check_files()

        if retained is None:
            retained = _change(evidence, None, self.receipt,
                               location="Acceptance evidence", recheck=recheck)
        if retained != self.receipt:
            raise Refusal("Prior evidence conflicts. Preserve it for the installation owner.")

        def before_publish():
            recheck()
            if not same_file(read(evidence), retained):
                raise Refusal("The retained acceptance record changed before publication.")

        self.new.save(recheck=before_publish)
        self.new.check_current()
        result = self._verified()
        if not same_file(read(evidence), retained):
            raise Refusal("Publication needs a fresh review of its retained evidence.")
        return {"status": "accepted", "binding": result["binding"],
                "evidence": str(evidence), "reviewed": sorted(self.changes),
                "limits": "Current instances accepted as new; event execution and trust are unobserved."}


def recover(root: Path, bundle: Path, python: Path, profile: Path, settings: Path | None,
            decision: str | None, coordinated: bool) -> dict:
    """The checkout and client owners authorize acceptance outside this service."""
    inputs = (root, bundle, python, profile, settings)
    if decision is None:
        return Review(*inputs).show()
    if not coordinated:
        raise Refusal("Pause concurrent writers and confirm coordination before acceptance.")
    c = Checkout.discover(root)
    _direct(c)
    with writer(c.git_dir):
        review = Review(*inputs)
        if review.checkout != c:
            raise Refusal("The active checkout changed. Preview again.")
        return review.accept(decision)


class _VerifiedInventory(Protocol):
    """The outer review owns the routes, selections, providers and material checks."""

    common: Path
    registered: dict[Path, Path]
    selected: tuple[Path, ...]
    old_device: int | None
    tracked_skills: dict[Path, set[str]]
    basis: dict

    def check_plans(self, selected: list[Journal], shared: SharedPair, preserved: set[Path]) -> None:
        """Confirm every proposed binding against the inputs supplied by the owners."""
        ...

    def recheck(self) -> None:
        """Revalidate the inputs without reopening possibly staged journals."""
        ...

    def check_result(self) -> None:
        """Check the ordinary installed reader once all journals have settled."""
        ...


def _original_checkout_identity(root: Path, git_dir: Path, device: int, old_device: int | None) -> str:
    """Reproduce the original two directory observations for the existing membership check."""
    if old_device is None:
        return checkout_identity(root, git_dir)
    nodes = []
    for path in (root, git_dir):
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            current = os.fstat(fd)
            # The reader includes st_dev twice, once in the node and once in
            # the birth digest. Keep the actual inode and descriptor birth time.
            fields = list(current)
            if current.st_dev == device:
                fields[stat.ST_DEV] = old_device
            original = os.stat_result(fields)
            birth = _birth(fd, original)
            if not os.path.samestat(current, path.lstat()):
                raise Refusal("A worktree directory changed during recovery.")
            nodes.append([str(path), original.st_dev, original.st_ino, birth])
        finally:
            os.close(fd)
    return content_digest(nodes)


def _journal_image(journal: Journal) -> File:
    """Predict the exact settled v2 image for comparison. Journal.save owns publication."""
    data = {"version": 2, "root": str(journal.root), "git_dir": str(journal.git_dir),
            "items": {key: asdict(entry) for key, entry in journal.entries.items()},
            "directories": journal.directories}
    data["sha256"] = content_digest(data)
    return File((canonical_json(data) + "\n").encode(), 0o600)


def _private_record(path: Path) -> None:
    directory = path.parent.lstat()
    if (not stat.S_ISDIR(directory.st_mode) or directory.st_mode & 0o077
            or directory.st_uid != os.geteuid() or path.lstat().st_uid != os.geteuid()):
        raise Refusal("Restore the owner's private recovery directory and record.")


class _SharedRecovery:
    """One ordered publication, with the complete common claim present throughout."""

    def __init__(self, review: _VerifiedInventory, decision: str | None):
        self.review = review
        self.pair = shared = SharedPair(review.common)
        shared.observe_private_hooks()
        if shared.phase != "installed":
            raise Refusal("Require the complete installed shared Git pair.")
        self.locals = {root: Journal(root, directory)
                       for root, directory in sorted(review.registered.items())}
        self.selected = [local for root, local in self.locals.items() if root in review.selected]
        if not self.selected or len(self.selected) != len(review.selected):
            raise Refusal("Restore every selected worktree and its private Git directory.")
        self.files = {}
        self.items = {}
        self.preserved = {}
        self.pending = []
        self.records = {}
        self.retained = None
        saved = None
        if decision is not None:
            self.evidence = self._evidence(decision)
            inspect_destination(self.evidence, "Shared acceptance evidence")
            self.retained = read(self.evidence)
            if self.retained is not None:
                _private_record(self.evidence)
                saved = parse_json(self.retained.data.decode("utf-8"))
                if (not isinstance(saved, dict) or not isinstance(saved.get("snapshot"), dict)
                        or content_digest(["accept-shared-current-v1", saved["snapshot"]]) != decision):
                    raise Refusal("Damaged shared acceptance evidence. Preserve the complete group.")
                saved = saved["snapshot"]

        # Reconstruct the prior state using only the reviewed publication stamps.
        # Derive both maps afresh, including the two keys for every checkout.
        previous, proposed = {}, {}
        device = review.common.stat().st_dev
        for root, local in self.locals.items():
            profile = local.git_dir / "graphvon/adoption/profile.json"
            if local.entries.keys() & set(EVENTS):
                raise Refusal("Resolve the competing local Git pair before shared recovery.")
            if root not in review.selected:
                if "profile" in local.entries or read(profile) is not None:
                    raise Refusal("A registered Git profile is missing from the reviewed selection.")
                self.files[profile] = None
                continue
            entry = local.entries.get("profile")
            if (not entry or entry.owner != "graphvon" or entry.target != "graphvon/adoption/profile.json"
                    or entry.dependencies.get("shared_git") != shared.entries[EVENTS[0]].choice):
                raise Refusal("Restore the selected profile and its original shared executor.")
            old = self._project(local, saved)
            # SharedPair.dependency checks a live profile, so it cannot be used
            # to identify the old claim after that instance has been lost.
            original = _original_checkout_identity(root, local.git_dir, device, review.old_device)
            binding = content_digest([original, asdict(old.entries["profile"])])
            previous.update(dict.fromkeys(shared.keys_for(local), binding))
            proposed.update(shared.dependency(local))
            self._record(old, local, saved)
        old = self._project(shared, saved)
        # A fresh inspection of a fully recovered group can use the current
        # membership. A retry always has to reproduce its original evidence.
        if saved is None and not self.pending and shared.members == proposed and old.entries == shared.entries:
            previous = proposed
        for event in EVENTS:
            old.entries[event].dependencies = previous.copy()
            shared.entries[event].dependencies = proposed.copy()
        self._record(old, shared, saved)
        shared.check_slots()
        if len(proposed) != 2 * len(self.selected) or not all(shared.selected(j) for j in self.selected):
            raise Refusal("The proposed shared membership is incomplete.")

        review.check_plans(self.selected, shared, {Path(path) for path in self.preserved})
        self.basis = deepcopy(self._basis())
        self.changes = sorted(name for name, item in self.items.items()
                              if item["owner"] == "graphvon" and item["prior"] != item["observed"])
        self.snapshot = {"basis": self.basis, "items": self.items, "journals": self.records,
                         "preserved_project_skills": self.preserved,
                         "previous_members": previous, "proposed_members": proposed}
        self.plan_id = content_digest(["accept-shared-current-v1", self.snapshot])
        self.evidence = self._evidence(self.plan_id)
        self.receipt = File((canonical_json({
            "version": 1, "operation": "accept shared current instances", "plan": self.plan_id,
            "snapshot": self.snapshot,
        }) + "\n").encode(), 0o600)
        if decision is not None and decision != self.plan_id:
            raise Refusal("Review and accept the exact current group and all its inputs.")
        if self.retained is not None and self.retained != self.receipt:
            raise Refusal("Earlier evidence does not match the complete reviewed group.")
        self._recheck()

    def _evidence(self, decision: str) -> Path:
        if not is_digest(decision):
            raise Refusal("Use the exact shared recovery plan_id.")
        return self.pair.path.with_name(f"accepted-{decision}.json")

    def _project(self, journal: Journal, saved: dict | None) -> Journal:
        if journal.legacy or journal.release_change is not None:
            raise Refusal("Resolve outstanding operations and restore settled version 2 records.")
        old = deepcopy(journal)
        for key, entry in journal.entries.items():
            base = journal.git_dir if key == "profile" or key in EVENTS else journal.root
            path = base / entry.target
            if path in self.files:
                raise Refusal("Recovery destinations overlap. Reconcile the selection.")
            inspect_destination(path, "Shared recovery input")
            local = self.files[path] = _required(path)
            if entry.phase != "installed":
                raise Refusal(f"Unsettled shared recovery input at {path}. Finish the pending operation.")
            if local.identity() != entry.installed:
                if (entry.owner != "project" or not key.startswith("skill:")
                        or entry.target not in self.review.tracked_skills.get(journal.root, set())
                        or any(key in item.dependencies for item in journal.entries.values())):
                    raise Refusal(f"Changed shared recovery input at {path}. Preserve local edits.")
                self.preserved[str(path)] = {"installed": entry.installed, "current": local.identity(),
                                             "instance": local.stamp}
            prior = old.entries[key]
            if entry.owner == "graphvon":
                if saved is not None:
                    prior.published = saved["items"][str(path)]["prior"]
                if not is_digest(prior.published) or not is_digest(entry.published):
                    raise Refusal("Require intact original instance confirmations.")
                entry.published = local.stamp
            self.items[str(path)] = {"owner": entry.owner, "role": key, "prior": prior.published,
                                     "observed": local.stamp, "material": local.identity()}
        return old

    def _record(self, old: Journal, new: Journal, saved: dict | None) -> None:
        path = str(new.path)
        _private_record(new.path)
        current = _required(new.path)
        before, after = _journal_image(old), _journal_image(new)
        instance = current.stamp if saved is None else saved["journals"][path]["instance"]
        if not is_digest(instance):
            raise Refusal("Missing original recovery record identity.")
        self.records[path] = {"previous": b64encode(before.data).decode(), "instance": instance,
                              "proposed": after.identity(), "directory": _place(new.path.parent)}
        # Only a prefix of the deterministic local-then-common sequence is
        # recoverable. A new decision must start from the exact original group.
        if current == before and current.stamp == instance:
            if before != after:
                self.pending.append(new)
        elif saved is None or before == after or current != after or self.pending:
            raise Refusal("Shared journals disagree. Restore the complete membership or retry the "
                          "original acceptance with its retained evidence.")

    def _basis(self) -> dict:
        if (self.review.common != self.pair.git_dir
                or self.review.registered != {root: local.git_dir for root, local in self.locals.items()}
                or sorted(self.review.selected) != [local.root for local in self.selected]):
            raise Refusal("The reviewed checkout inventory changed. Preview the entire selection again.")
        return {"inventory": self.review.basis, "hooks": _place(self.pair.git_dir / "hooks"),
                "old_device": self.review.old_device, "current_device": self.pair.git_dir.stat().st_dev,
                "registered": [[_place(root), _place(local.git_dir), checkout_identity(root, local.git_dir),
                                None if root in self.review.selected else local.binding]
                               for root, local in self.locals.items()]}

    def _recheck(self, *, staging: Path | None = None) -> None:
        self.review.recheck()
        if self._basis() != self.basis:
            raise Refusal("The shared recovery inventory changed. Preview again.")
        for journal in (*self.locals.values(), self.pair):
            journal.check_current()
            if journal.path.parent != staging:
                inspect_destination(journal.path, "Shared recovery record", journal=True)
            if str(journal.path) in self.records:
                _private_record(journal.path)
        for path, value in self.files.items():
            inspect_destination(path, "Shared recovery input")
            if not same_file(read(path), value):
                raise Refusal("A shared recovery input changed. Preserve all journals and preview again.")
        self.pair.check_slots()
        if not all(self.pair.selected(local) for local in self.selected):
            raise Refusal("The projected profiles no longer match the entire shared pair.")
        if self.retained is not None:
            _private_record(self.evidence)
            if self.retained != self.receipt or not same_file(read(self.evidence), self.retained):
                raise Refusal("The retained shared acceptance evidence changed. Stop publication.")

    def show(self) -> dict:
        return {"status": "decision required" if self.pending else "unchanged",
                "purpose": "Accept the listed current instances as NEW. No continuity is inferred.",
                "plan_id": self.plan_id, "review": self.changes, "items": self.items,
                "preserved_project_skills": self.preserved,
                "old_device": self.basis["old_device"], "current_device": self.basis["current_device"],
                "previous_members": self.snapshot["previous_members"],
                "proposed_members": self.snapshot["proposed_members"],
                "evidence": str(self.evidence) if self.pending else None}

    def accept(self) -> dict:
        if self.pending and self.retained is None:
            self.retained = _change(self.evidence, None, self.receipt,
                                    location="Shared acceptance evidence",
                                    recheck=lambda: self._recheck(staging=self.evidence.parent))
            if self.retained is None:
                raise Refusal("Shared acceptance evidence is unconfirmed. Preserve the group.")
        for journal in self.pending:
            self._recheck()
            journal.save(recheck=lambda: self._recheck(staging=journal.path.parent))
            journal.check_current()
            if _required(journal.path) != _journal_image(journal):
                raise Refusal("Shared publication did not match its reviewed record. Preserve the evidence.")
        # Read back through the ordinary, unchanged readers after the last
        # publication, including on a retry after a lost response.
        shared = SharedPair(self.pair.git_dir)
        shared.check_slots()
        for local in self.selected:
            actual = Journal(local.root, local.git_dir)
            if actual.entries != local.entries or not shared.selected(actual):
                raise Refusal("The shared selection is still unconfirmed. Preserve all evidence.")
        if shared.entries != self.pair.entries:
            raise Refusal("The shared Git pair changed during recovery.")
        self.review.check_result()
        self._recheck()
        return {"status": "accepted" if self.pending else "unchanged", "plan_id": self.plan_id,
                "reviewed": self.changes, "evidence": str(self.evidence) if self.retained else None,
                "preserved_project_skills": self.preserved,
                "limits": "Bindings only. Event execution and client trust require separate observation."}


def _recover_shared_journals(review: _VerifiedInventory, *, decision: str | None = None,
                             coordinated: bool = False) -> dict:
    """Private storage step for the complete verified inventory."""
    directories = set(review.registered.values())
    if review.common not in directories or len(directories) != len(review.registered):
        raise Refusal("Require distinct registered Git directories including the main checkout.")
    if decision is not None and not coordinated:
        raise Refusal("Pause all writers and coordinate every shared consumer before acceptance.")

    def inspect() -> _SharedRecovery:
        try:
            return _SharedRecovery(review, decision)
        except (TypeError, ValueError, KeyError, AttributeError, RecursionError) as exc:
            raise Refusal("Cannot confirm shared inputs or evidence. Preserve the original group.") from exc

    # Reject an invalid request before acquiring locks, then reconstruct the
    # same decision from the locked journals before admitting any effect.
    initial = inspect()
    if decision is None:
        return initial.show()
    with ExitStack() as locks:
        locks.enter_context(writer(review.common))
        for directory in sorted(directories - {review.common}):
            locks.enter_context(writer(directory))
        return inspect().accept()


@dataclass(frozen=True)
class _ProjectedPair:
    pair: SharedPair
    executor: Runtime
    binding: str
    inventory: str
    active: bool = True


class _SharedPlan(Plan):
    """Run the installer against the complete projected group without selecting new members."""

    def __init__(self, local: Journal, common: _ProjectedPair, bundle: Path, profile: Path,
                 preserved: set[Path]):
        self._local, self._common, self._preserved = local, common, preserved
        super().__init__(local.root, bundle, common.executor, profile,
                         shared_python=Path(common.executor.python))

    def _read_journal(self):
        return self._local

    def _shared_selection(self, shared_python: Path):
        return self._common

    def _retained_material(self, item: Item) -> bool:
        return item.path in self._preserved or super()._retained_material(item)

    def _finish(self, item: Item) -> None:
        if item.path not in self._preserved:
            return super()._finish(item)
        # Preserve the project's changed copy and its original journal base.
        # Check the same role, choice and dependencies without asserting that
        # today's material is the installed version.
        self._bind(item)
        entry = item.record
        if (not item.key.startswith("skill:") or not item.project or not item.tracked
                or not entry or entry.owner != "project" or item.choice != entry.choice
                or item.dependencies != entry.dependencies or item.target in self.selection.method_inputs().values()):
            raise Refusal("A changed skill is not an independent tracked project binding.")

    def confirm(self, checkout: Checkout) -> None:
        expected = {**self.journal.entries, **self._common.pair.entries}
        if (self.checkout != checkout or self.unmapped or not self.compatible or not self.same_release
                or not self.shared or self.items.keys() != expected.keys()):
            raise Refusal("Restore the complete original shared selection and its providers.")
        for key, entry in expected.items():
            item = self.items[key]
            if (item.reason or item.path != checkout.destination(key, entry.target)
                    or item.target != entry.target or item.source != entry.source
                    or item.supplied is None or item.supplied.identity() != entry.supplied
                    or item.local is None or not same_file(read(item.path), item.local)
                    or (item.path not in self._preserved and (
                        item.action != "unchanged" or not item.matches_choice()
                        or entry.outcome(item.local) != "installed"))):
                raise Refusal(f"Restore the original {key} choice in {checkout.root}. "
                              + (item.reason or "The reviewed mapping or material differs."))
        profile = parse_json(_required(checkout.profile).data.decode("utf-8"))
        validate_profile(profile, checkout.root)
        if check_materials(checkout.root, profile, None):
            raise Refusal("Restore the original profile's method and templates before recovery.")


class _GroupReview:
    """Explicit operator inputs only. The common journal never supplies a command or a selection."""

    def __init__(self, root: Path, bundle: Path, python: Path, profiles: list[tuple[Path, Path]],
                 old_device: int):
        self.root, self.bundle, self.python = root, bundle, python
        self.old_device = old_device
        self.profiles = dict(profiles)
        if (not profiles or len(profiles) != len(self.profiles) or root not in self.profiles
                or type(old_device) is not int or not 0 <= old_device < 2**64):
            raise Refusal("Give the previous device and one selection per selected root, including this one.")
        self.selected = tuple(sorted(self.profiles))
        self.trees = self._routes()
        self.common = self.trees[root].common
        self.registered = {name: tree.git_dir for name, tree in self.trees.items()}
        kit = Bundle(bundle)
        if _DIRECT_04.get(kit.sha) != kit.version:
            raise Refusal("Supply the original published direct 0.4.0 or 0.4.1 shared release.")
        packages = tuple((python.parent.parent / "lib").glob("python*/site-packages/graphvon"))
        if len(packages) != 1:
            raise Refusal("Select the shared interpreter with one original installed Graphvon package.")
        self.executor = Runtime(kit.version, packages[0], str(python))
        self.manifest = kit.sha
        self.basis = self._observe()
        self.tracked_skills = {root: set(self.basis["selections"][str(root)]["tracked_skills"])
                               for root in self.selected}

    def _routes(self) -> dict[Path, Checkout]:
        roots = Checkout.registrations(self.root)
        if (not roots or len(set(roots)) != len(roots) or not set(self.selected) <= set(roots)):
            raise Refusal("Every selected checkout must have its original Git registration.")
        common = roots[0] / ".git"
        trees = {}
        for root in roots:
            _check_monitor(root)
            tree = Checkout.discover(root, registrations=roots)
            if (tree.common != common or tree.configured or (root == roots[0]) != (tree.git_dir == common)
                    or tree.slots != {event: common / "hooks" / event for event in EVENTS}
                    or _git(root, "config", "--get-regexp", r"^hook\.", optional=True)):
                raise Refusal("Restore the registered default Git routes in every worktree.")
            trees[root] = tree
        if len({tree.git_dir for tree in trees.values()}) != len(roots):
            raise Refusal("Registered worktrees must have distinct private Git directories.")
        return trees

    def _supply(self) -> dict:
        route = self.executor._launcher_paths(self.python)
        if any(Path(name).is_relative_to(root) for name in route for root in self.trees):
            raise Refusal("Select the original independent shared environment outside every worktree.")
        supply = Installation(self.bundle, self.executor).observe(True, materials=True)
        if (supply["manifest"] != self.manifest
                or any((self.executor.package / name).read_bytes() != Path(__file__).with_name(name).read_bytes()
                       for name in _READERS_04)):
            raise Refusal("Restore the verified supply and compatible maintenance readers.")
        return supply

    def _observe(self) -> dict:
        if self._routes() != self.trees:
            raise Refusal("Registered worktrees or default Git routes changed. Preview again.")
        supply = self._supply()
        files = {}

        def observe(path: Path) -> None:
            inspect_destination(path, "Shared recovery source")
            value = _required(path)
            files[str(path)] = [value.identity(), value.stamp]

        observe(self.bundle / "manifest.json")
        selections = {}
        for root in self.selected:
            path = self.profiles[root]
            observe(path)
            selection = Selection.load(path, None)
            if (selection.project_roles or selection.codex or set(selection.handlers) != set(EVENTS)
                    or any(selection.handlers.values())):
                raise Refusal("Use the original Git-only selection with both supplied shared handlers.")
            for name in selection.method_inputs().values():
                observe(root / name)
            tracked = self.trees[root].tracked([selection.method, *selection.templates.values(),
                                                *selection.skills.values(), NOTICE, CODEX])
            selections[str(root)] = {"profile": str(path), "scope": selection.scope,
                                     "tracked": sorted(tracked),
                                     "tracked_skills": sorted(tracked.intersection(selection.skills.values()))}
        configs = {str(root): content_digest(_git(root, "config", "--null", "--list").hex())
                   for root in self.trees}
        if Checkout.registrations(self.root) != tuple(self.trees):
            raise Refusal("Worktree registrations changed during inspection.")
        return {"bundle": str(self.bundle), "provider": supply, "executor": self.executor.locations(),
                "binding": self.executor.git_identity(), "inputs": files, "selections": selections,
                "git_config": configs, "registrations": [str(root) for root in self.trees]}

    def check_plans(self, selected: list[Journal], shared: SharedPair, preserved: set[Path]) -> None:
        provider = self.basis["provider"]
        if any((entry.version, entry.revision, entry.release, entry.choice) != (
                provider["version"], provider["revision"], self.manifest, self.basis["binding"])
               for entry in shared.entries.values()):
            raise Refusal("The supplied executor or release does not own both shared Git slots.")
        common = _ProjectedPair(shared, self.executor, self.basis["binding"], content_digest(self.basis))
        for local in selected:
            # Plan's isolated profile reader can run only the explicitly
            # supplied, freshly verified interpreter for this exact release.
            if self._supply() != provider or self.executor.git_identity() != common.binding:
                raise Refusal("The selected shared executor changed before profile verification.")
            plan = _SharedPlan(local, common, self.bundle, self.profiles[local.root], preserved)
            plan.confirm(self.trees[local.root])

    def recheck(self) -> None:
        if self._observe() != self.basis:
            raise Refusal("A shared supply, selection, registration or Git input changed. Preview again.")

    def check_result(self) -> None:
        for root in self.selected:
            if check_setup(root):
                raise Refusal(f"Shared Git setup remains unconfirmed at {root}. Preserve the evidence.")


def recover_shared(root: Path, bundle: Path, python: Path, profiles: list[tuple[Path, Path]],
                   old_device: int, *, decision: str | None = None, coordinated: bool = False,
                   shared_owner: bool = False) -> dict:
    """Review the original shared Git installation, then accept a separately approved group."""
    if decision is not None and not (coordinated and shared_owner):
        raise Refusal("Require the shared owner's approval and a coordinated pause for every checkout.")
    review = _GroupReview(root, bundle, python, profiles, old_device)
    result = _recover_shared_journals(review, decision=decision, coordinated=coordinated)
    return {**result, "shared_executor": review.basis["executor"], "manifest": review.manifest,
            "selections": review.basis["selections"],
            "inactive": sorted(str(root) for root in review.registered if root not in review.selected)}


# A retained 0.6.2a4 installation may have changed when its own pre-push
# launcher imported modules. The aggregate seal cannot establish the original
# inode times. Build a new instance. Never "repair" the old seal or run it.
_A4 = "0.6.2a4"


def _pin_tree(folder: Path, *, without_pin: bool = False) -> tuple[dict, str]:
    """Bind nodes and bytes independently of the enclosing directory's name."""
    entries, observed = {}, {}
    for item in folder.rglob("*"):
        name = item.relative_to(folder)
        if without_pin and name == Path("pin.json"):
            continue
        info = item.lstat()
        if info.st_uid != os.geteuid() or info.st_mode & 0o7000:
            raise Refusal("Unexpected installation owner or permissions. Keep the original installation.")
        if stat.S_ISDIR(info.st_mode):
            value = None
        elif stat.S_ISLNK(info.st_mode) and info.st_nlink == 1:
            value = os.readlink(item)
        elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
            value = digest(item.read_bytes())
        else:
            raise Refusal("Unexpected installation entry or link. Preserve it and inspect its owner.")
        entries[name] = (info.st_mode, value)
        observed[str(name)] = [info.st_mode, info.st_gid, info.st_dev, info.st_ino, info.st_ctime_ns, value]
    return entries, content_digest(observed)


def _record_value(raw: bytes) -> bytes:
    return b"sha256=" + urlsafe_b64encode(sha256(raw).digest()).rstrip(b"=") + b"," + str(len(raw)).encode()


def _comparison_tree(folder: Path, entries: dict, yaml: Path) -> dict:
    """Compare installer timestamps only after verifying the original bytes and each RECORD."""
    site, = (folder / "venv/lib").glob("python*/site-packages")
    result = entries.copy()
    for name in (f"graphvon-{_A4}", "pyyaml-" + yaml.name.split("-")[1]):
        package = site / (name + ".dist-info")
        cache, record = package / "uv_cache.json", package / "RECORD"
        raw, rows = _required(cache).data, _required(record).data
        parsed = parse_json(raw.decode())
        timestamp = parsed.get("timestamp") if isinstance(parsed, dict) else None
        if (not isinstance(timestamp, dict) or set(timestamp) != {"secs_since_epoch", "nanos_since_epoch"}
                or any(type(v) is not int or v < 0 for v in timestamp.values())
                or timestamp["nanos_since_epoch"] >= 10**9
                or json.dumps(parsed, separators=(",", ":")).encode() != raw):
            raise Refusal("Unexpected installer timestamp format. Keep the original installation.")
        entry = str(cache.relative_to(site)).encode() + b","
        expected = entry + _record_value(raw) + b"\n"
        if [row for row in rows.splitlines(keepends=True) if row.startswith(entry)] != [expected]:
            raise Refusal("The installer RECORD does not verify the cache descriptor. Preserve both inputs.")
        # Keep every other byte, including the position of the row. No
        # descriptor, file time or persisted observation is changed here.
        parsed["timestamp"] = None
        for path, original, comparable in (
                (cache, raw, json.dumps(parsed, separators=(",", ":")).encode()),
                (record, rows, rows.replace(expected, entry + b"verified\n"))):
            key = path.relative_to(folder)
            mode, observed = entries[key]
            if observed != digest(original):
                raise Refusal("The installer metadata changed. Review both supplies again.")
            result[key] = mode, digest(comparable)
    return result


def _locate_fresh(ready: Path, home: Path) -> None:
    """Project only uv's generated absolute paths in the new, unused environment."""
    site, = (ready / "venv/lib").glob("python*/site-packages")
    info = site / f"graphvon-{_A4}.dist-info"
    record = info / "RECORD"
    rows = record.read_bytes()
    scripts = ready / "venv/bin"
    before, after = os.fsencode(ready), os.fsencode(home)
    # Preserve the generator's choice between a shebang and a shell trampoline.
    if len(before) != len(after):
        raise Refusal("Cannot reproduce the installed launcher layout. Keep the original installation.")
    for path in (*scripts.glob("activate*"), *scripts.glob("graphvon-*"), info / "direct_url.json"):
        original = _required(path)
        if path.name == "direct_url.json":
            updated = original.data.replace(ready.as_uri().encode(), home.as_uri().encode())
        else:
            updated = original.data.replace(before, after)
        if original.data == updated:
            continue
        _change(path, original, File(updated, original.mode), location="New launcher location")
        if path.name.startswith("activate"):
            continue
        entry = (f"../../../bin/{path.name}" if path.parent == scripts
                 else str(path.relative_to(site))).encode() + b","
        expected = entry + _record_value(original.data) + b"\n"
        if rows.count(expected) != 1:
            raise Refusal("Unrecognized installer RECORD. Use the original installer and verified release.")
        rows = rows.replace(expected, entry + _record_value(updated) + b"\n")
    before_record = _required(record)
    _change(record, before_record, File(rows, before_record.mode), location="New installer RECORD")


def _cache_delta(home: Path, fresh: Path, actual: dict, clean: dict) -> list[str]:
    """Compile trusted sources as data. Never import or deserialize a surviving cache."""
    extra = actual.keys() - clean.keys() - {Path("pin.json")}
    if not extra or any(actual.get(key) != value for key, value in clean.items()):
        raise Refusal("The installation differs beyond generated bytecode. Preserve the files and review providers.")
    site, = (fresh / "venv/lib").glob("python*/site-packages")
    allowed, compiled = set(), {}
    for source in [site / "_virtualenv.py", *(site / "graphvon").glob("*.py"),
                   *(site / "yaml").glob("*.py")]:
        relative = source.relative_to(fresh)
        path = home / relative
        name = Path(cache_from_source(str(path))).relative_to(home)
        if name not in extra:
            continue
        if not stat.S_ISREG(actual[name][0]) or actual[name][0] & 0o1133:
            raise Refusal("Unexpected bytecode mode. Preserve the original files.")
        info = path.stat()
        # Keep the source loader's reference during serialization. CPython
        # can otherwise borrow a lone local and emit a different reference tag.
        code = compiled[name] = compile(source.read_bytes(), str(path), "exec", dont_inherit=True)
        data = _code_to_timestamp_pyc(code, int(info.st_mtime), info.st_size)
        if actual[name][1] != digest(data):
            raise Refusal("Unverified bytecode. Preserve the original files and review their source.")
        allowed.update((name.parent, name))
    if allowed != extra or not any(p.name.startswith("push_installation.") for p in allowed):
        raise Refusal("Unexpected inventory change. Only the earlier send hook's bytecode is supported.")
    return sorted(map(str, allowed))


def _members(checkout: Checkout, bundle: Bundle) -> dict:
    """Verify the selected common command without starting a registered interpreter."""
    pair = SharedPair(checkout.common)
    if not pair.entries:
        if checkout.shared or len(checkout.roots) != 1:
            raise Refusal("Reconcile the shared pair with its owners before recovery.")
        return {}
    pair.check_current()
    pair.check_slots()
    if pair.phase != "installed":
        raise Refusal("Resolve the common Git operation before recovery.")
    profile = parse_json(_required(checkout.profile).data.decode())
    shared = profile["shared_executor"]
    python = Path(shared["python"])
    package = Path(shared["package"])
    if (python.parent.parent != package.parents[3] or
            any(python.is_relative_to(root) for root in checkout.roots)):
        raise Refusal("Keep the verified shared Git provider outside the local installations.")
    runtime = Runtime(_A4, package, str(python))
    proof = Installation(bundle.folder, runtime).observe(True, materials=True)
    # The input archive moves, the executor does not. Its location and
    # modules remain independently bound to the installed shared identity.
    proof["location"] = runtime.locations()
    members, snapshots = {}, {}
    for root in checkout.roots:
        tree = Checkout.discover(root, registrations=checkout.roots)
        local = Journal(root, tree.git_dir)
        if tree.common != checkout.common or tree.configured:
            raise Refusal("Review the registered Git directories and their effective slots.")
        if not pair.selected(local):
            if read(tree.profile) or "profile" in local.entries:
                raise Refusal("Unconfirmed neighboring selection. Resolve its registration first.")
        else:
            data = parse_json(_required(tree.profile).data.decode())
            if any(data.get(key) != profile.get(key) for key in ("handlers", "shared_executor", "shared_git")):
                raise Refusal("The recorded common Git executors differ. Verify every selected profile.")
            members.update(pair.dependency(local))
        snapshots[str(root)] = [checkout_identity(root, tree.git_dir), stamp(read(local.path)),
                                stamp(read(tree.profile))]
    if members != pair.members:
        raise Refusal("Restore every registered Git consumer before recovery.")
    return {"participants": snapshots, "executor": proof, "pair": stamp(read(pair.path))}


def _noreplace(parent: int, source: str, destination: int, target: str) -> int:
    rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if not rename:
        return errno.ENOSYS
    if rename(parent, os.fsencode(source), destination, os.fsencode(target), 1):
        return ctypes.get_errno() or errno.EIO
    return 0


def _move_instance(source: Path, target: Path, *, moving: ExitStack | None = None) -> None:
    """Publish under the coordinated writer. Never adopt an earlier reservation."""
    if source.is_relative_to(target) or target.is_relative_to(source):
        raise Refusal("Recovery requires distinct non-overlapping directories.")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    message = ("Unconfirmed recovery move. Preserve both directories. Review their names and ownership "
               "before repeating the approved plan. An interrupted reservation needs its owner's review.")
    with ExitStack() as handles:
        def opened(path, parent=None, *, stack=handles):
            fd = os.open(path, flags, dir_fd=parent)
            stack.callback(os.close, fd)
            return fd

        def matches(fd, path, parent=None):
            held = os.fstat(fd)
            named = os.stat(path, dir_fd=parent, follow_symlinks=False)
            return (held.st_uid == os.geteuid() and not held.st_mode & 0o022
                    and os.path.samestat(held, named))

        try:
            first, last = opened(source.parent), opened(target.parent)
            origin_handles = handles.enter_context(ExitStack())
            origin = opened(source.name, first, stack=origin_handles)
            before = os.fstat(origin)

            def check():
                if (os.fstat(first).st_dev != os.fstat(last).st_dev
                        or not matches(first, source.parent) or not matches(last, target.parent)
                        or not matches(origin, source.name, first)):
                    raise Refusal(message)

            check()
            error = _noreplace(first, source.name, last, target.name)
            if error:
                if error not in (errno.ENOSYS, errno.EOPNOTSUPP, errno.EINVAL):
                    raise Refusal(f"{message} Native move error: {errno.errorcode.get(error, error)}.")
                # Some filesystems reject the NOREPLACE flag. Exclusively
                # reserve the destination ourselves while the private writer
                # holds the group pause. A lost reservation is never reused.
                check()
                os.mkdir(target.name, mode=0o700, dir_fd=last)
                slot = opened(target.name, last)
                reserved = os.fstat(slot)
                os.fsync(last)
                check()
                if (stat.S_IMODE(reserved.st_mode) != 0o700 or os.listdir(slot)
                        or os.fstat(slot).st_ctime_ns != reserved.st_ctime_ns
                        or not matches(slot, target.name, last)):
                    raise Refusal(message)
                os.rename(source.name, target.name, src_dir_fd=first, dst_dir_fd=last)
            os.fsync(last)
            os.fsync(first)
            # On 9p the source descriptor may go stale and the new name
            # can remain unavailable until it closes. Keep both parent
            # writers throughout. Reopen and prove the destination itself.
            origin_handles.close()
            if moving is not None:
                moving.close()
            current = opened(target.name, last)
            if (not matches(first, source.parent) or not matches(last, target.parent)
                    or not matches(current, target.name, last)
                    or not os.path.samestat(before, os.fstat(current))):
                raise Refusal(message)
            try:
                os.stat(source.name, dir_fd=first, follow_symlinks=False)
            except FileNotFoundError:
                return
            raise Refusal(message)
        except OSError as exc:
            raise Refusal(f"{message} Directory error: {errno.errorcode.get(exc.errno, exc.errno)}.") from exc


class _PinRepair:
    """One recovery per selected original. The old pin is evidence, never a source of code."""

    def __init__(self, checkout: Checkout, record: Path, offline: Path, profile: Path):
        from . import obtain

        self.checkout = checkout
        self.scope = obtain._scope(checkout)
        self.storage = Path.home() / ".local/share/graphvon/releases"
        self.initial = self.storage / self.scope
        self.choice = obtain._Choice.load(self.initial)
        self.home = self.choice.home(self.choice.active)
        self.guard = self.storage / (self.scope + ".a4-recovery")
        self.prior = self.guard / "original"
        self.record, self.offline, self.profile = record, offline, profile
        self.release = obtain.Release.select(parse_json(_required(record).data.decode()), _A4, True)
        self.archive = offline / self.release.archive
        if (not sys.flags.isolated or not sys.flags.dont_write_bytecode
                or self.choice.active not in ("initial", _A4)
                or any(path.resolve().is_relative_to(self.home) or path.resolve().is_relative_to(self.guard)
                       for path in (record, offline, profile, Path(__file__)))
                or Path(sys.executable).is_relative_to(self.home)
                or self.storage.is_relative_to(checkout.root) or self.storage.is_relative_to(checkout.git_dir)
                or self.storage.lstat().st_uid != os.geteuid() or self.storage.lstat().st_mode & 0o022):
            raise Refusal("Use an isolated, independent release client, archive and original selection outside the pin.")
        selected = obtain._git_selection(profile)
        if selected.codex or selected.handlers != dict.fromkeys(EVENTS) or checkout.configured:
            raise Refusal("Select the original supplied Git pair without a client registration or configured hooks.")
        if (self.release.archive_sha256 != obtain._DIRECT[_A4].archive
                or digest(self.release.obtain([], offline)) != self.release.archive_sha256):
            raise Refusal("Select the published fourth Alpha archive, checksum and matching release record.")
        wheels = list(offline.glob("[Pp][Yy][Yy][Aa][Mm][Ll]-*.whl"))
        if len(wheels) != 1:
            raise Refusal("Supply exactly one verified compatible PyYAML wheel in the offline directory.")
        self.yaml = wheels[0]
        self.stage = "s" * (len(str(self.home.relative_to(self.storage))) - 13)

    def _selection(self):
        from . import obtain

        choice = obtain._Choice.load(self.initial)
        if (choice.active != self.choice.active or choice.pending or choice.preparing or choice.staging
                or choice.retiring or read(self.initial.with_suffix(".upgrade"))
                or (choice.saved and choice.active not in choice.pins)):
            raise Refusal("Resolve the existing switch, retirement or provider transfer before recovery.")
        for key in choice.pins.keys() - {choice.active}:
            choice.check_pin(key)
        return choice

    def _controls(self, kit: Path) -> dict:
        from . import obtain
        from .push_installation import plan_transfer

        tree = self.checkout
        obtain._current(tree, self.scope)
        python = self.home / "venv/bin/python"
        installed = obtain.Installation(self.home, self.release, "", -1,
                                        {"python": str(python), "bundle": str(kit)})
        binding = obtain._settled(tree, installed, self.profile)
        group = _members(tree, Bundle(kit))
        send = plan_transfer(tree.root, tree.git_dir, tree.common, python)
        if send["python"] != str(python) or send["launcher"] == send["target_launcher"]:
            raise Refusal("Require this installation's earlier pre-push command, binding and unchanged policy.")
        sources = [self.profile, self.record, self.archive, self.archive.with_suffix(".tar.sha256"), self.yaml]
        return {"adoption": binding, "shared": group, "send": send,
                "inputs": {str(path): [stamp(file), file.identity()] for path in sources
                           for file in (_required(path),)}}

    def _before(self):
        from . import obtain

        choice = self._selection()
        choice.check_pin(choice.active)
        original = obtain._pinned(self.home, -1)
        if (original.manual is not None or self.release != original.release
                or not is_digest(original.seal) or {f.name for f in self.home.iterdir()} != original.names
                or os.listxattr(self.home) or _required(self.home / "selection.json").data != _required(self.profile).data
                or not original.python.samefile("/proc/self/exe")):
            raise Refusal("Require the original installed fourth Alpha, its selection and the same base Python.")
        if original.seal == obtain._seal(self.home):
            raise Refusal("This installation still matches its pin. Use the normal update procedure.")

        def missing_bundle():
            raise Refusal("Restore the original release inventory. Do not use an incomplete installation.")

        bundle = self.release.unpack(self.archive.read_bytes(), original.bundle, reuse=True,
                                     before_write=missing_bundle)
        if not obtain._published_supply(self.release, bundle):
            raise Refusal("The original installation does not match the verified publication.")
        if choice.saved and parse_json(choice.receipt.data.decode())["choice"] != digest(choice.saved.data):
            raise Refusal("Reconcile the earlier switch receipt before recovering this version.")
        return {"checkout": self.scope, "active": choice.active, "pins": choice.pins,
                "choice": stamp(choice.saved), "receipt": stamp(choice.receipt),
                "previous_receipt": digest(choice.receipt.data) if choice.receipt else None,
                "original_pin": obtain._pin_identity(self.home), "directory": _place(self.home)[1:],
                "inventory": _pin_tree(self.home)[1], "controls": self._controls(original.bundle)}

    def prepare(self, decision: str | None) -> dict:
        from . import obtain

        before = self._before()
        if any(os.environ.get(key) for key in ("UV_INDEX", "UV_DEFAULT_INDEX", "UV_INDEX_URL",
                                              "UV_EXTRA_INDEX_URL", "UV_FIND_LINKS")):
            raise Refusal("Use only the explicitly selected offline wheel directory for recovery.")
        with tempfile.TemporaryDirectory(prefix="a4r-", dir=self.storage) as scratch, ExitStack() as handles:
            folder = Path(scratch)
            ready = folder / self.stage
            ready.mkdir(mode=0o700)
            descriptor = obtain._hold(ready, handles, exclusive=True)
            args = Namespace(offline=self.offline, profile=self.profile, version=_A4, preview=True)
            with tempfile.TemporaryDirectory(dir=folder) as cache:
                installed = obtain._prepare(args, obtain.Preparation(ready, descriptor),
                                            parse_json(_required(self.record).data.decode()),
                                            _required(self.profile).data, Path(cache))
            site = installed.direct().runtime.package.parent
            with ZipFile(self.yaml) as wheel:
                expected = {name: digest(wheel.read(name)) for name in wheel.namelist()
                            if name.startswith(("yaml/", "_yaml/")) and not name.endswith("/")}
            actual = {str(path.relative_to(site)): digest(path.read_bytes()) for name in ("yaml", "_yaml")
                      for path in (site / name).rglob("*") if path.is_file()}
            if not expected or actual != expected:
                raise Refusal("Installed PyYAML differs from the selected offline wheel. Check the verified input.")
            installed.check()
            _locate_fresh(ready, self.home)
            clean, observed = _pin_tree(ready)
            clean = _comparison_tree(ready, clean, self.yaml)
            old = _comparison_tree(self.home, _pin_tree(self.home)[0], self.yaml)
            extra = _cache_delta(self.home, ready, old, clean)
            if self._before() != before:
                raise Refusal("The source or its consumers changed during preparation. Repeat the review.")
            before.update(bytecode=extra, replacement=content_digest({str(k): v for k, v in clean.items()}))
            plan = content_digest(before)
            if decision is None:
                return self.report("review", plan, before)
            if decision != plan:
                raise Refusal("The reviewed recovery plan differs. Review the installation and current policy again.")
            receipt = {"basis": before, "plan_id": plan, "prepared": _place(ready)[1:],
                       "folder": _place(folder)[1:], "inventory": observed}
            _change(folder / "review.json", None,
                    File(canonical_json({**receipt, "sha256": content_digest(receipt)}).encode(), 0o600),
                    location="Approved installation recovery")
            # No nested descriptor may remain open across a 9p move.
            handles.close()
            _move_instance(folder, self.guard)
        return self.finish(decision)

    def report(self, status: str, plan: str, basis: dict) -> dict:
        return {"status": status, "plan_id": plan, "release": asdict(self.release),
                "original_pin": basis["original_pin"], "retained": str(self.prior),
                "selection": basis["controls"]["inputs"][str(self.profile)][1],
                "bytecode": basis["bytecode"], "replacement": basis["replacement"],
                "policy_sha256": basis["controls"]["send"]["policy_sha256"],
                "shared": sorted(basis["controls"]["shared"].get("participants", {})),
                "next": "Retain the original. Transfer pre-push to a verified fixed release before using Git send."}

    def finish(self, decision: str | None) -> dict:
        from . import obtain

        obtain._private(self.guard)
        record = _required(self.guard / "review.json")
        transaction = obtain._record(self.guard, "review.json")
        basis = transaction["basis"]
        plan = content_digest(basis)
        if (transaction["plan_id"] != plan or record.mode != 0o600
                or transaction["folder"] != _place(self.guard)[1:]
                or basis["checkout"] != self.scope or basis["active"] != self.choice.active
                or (decision is not None and plan != decision)):
            raise Refusal("Preserve the approved recovery, original record and the matching reviewed decision.")
        fresh = self.guard / self.stage

        def check():
            if (not same_file(record, read(self.guard / "review.json"))
                    or transaction["folder"] != _place(self.guard)[1:]):
                raise Refusal("Recovery record changed. Preserve both instances.")
            old = self.prior if self.prior.exists() else self.home
            clean = fresh if fresh.exists() else self.home
            if (old == clean or _place(old)[1:] != basis["directory"]
                    or _place(clean)[1:] != transaction["prepared"]
                    or old == self.prior and clean == fresh and (self.home.exists() or self.home.is_symlink())
                    or _pin_tree(old)[1] != basis["inventory"]):
                raise Refusal("A recovery directory or earlier installation changed. Keep both instances.")
            observed, identity = _pin_tree(clean, without_pin=clean == self.home)
            observed = _comparison_tree(clean, observed, self.yaml)
            if (identity != transaction["inventory"]
                    or content_digest({str(k): v for k, v in observed.items()}) != basis["replacement"]
                    or self._controls(clean / "bundle") != basis["controls"]):
                raise Refusal("Changed recovery inputs, provider, policy or consumers. Keep both installations.")
            choice = self._selection()
            if choice.pins == basis["pins"]:
                if stamp(choice.saved) != basis["choice"] or stamp(choice.receipt) != basis["receipt"]:
                    raise Refusal("Release selection changed. Preserve both installations and review the receipt.")
            elif (clean != self.home or not choice.saved
                  or choice.pins != {**basis["pins"], choice.active: obtain._pin_identity(clean)}
                  or parse_json(choice.saved.data.decode())["parent"] != basis["previous_receipt"]):
                raise Refusal("Unexpected release selection. Reconcile the approved pins before continuing.")
            return choice

        def result_for(choice):
            installed, _, _ = obtain._supply(self.home, self.lock, switching=True)
            if installed.release != self.release or installed.manual:
                raise Refusal("Unconfirmed recovered installation. Inspect the new pin before proceeding.")
            obtain._providers(installed, _required(self.profile).data)
            obtain._settled(self.checkout, installed, self.profile)
            return {"plan_id": plan, "replacement_pin": obtain._pin_identity(self.home),
                    "choice": stamp(choice.saved), "receipt": stamp(choice.receipt)}

        def confirmed():
            # A completion record is evidence only for an already settled
            # installation. It cannot authorize even one remaining operation.
            choice = check()
            if (fresh.exists() or not self.prior.exists() or self.lock < 0
                    or (choice.saved and (choice.pins == basis["pins"] or
                        parse_json(choice.receipt.data.decode())["choice"] != digest(choice.saved.data)))):
                raise Refusal("Premature recovery completion. Preserve the original and review the operation.")
            choice.check_pin(choice.active)
            result = result_for(choice)
            saved = obtain._record(self.guard, "done.json")
            if not is_digest(saved.pop("instance", None)) or saved != result:
                raise Refusal("Recovery result differs. Keep both pins and check the recorded decision.")
            return {**self.report("recovered", plan, basis), "replacement_pin": result["replacement_pin"]}

        with ExitStack() as handles:
            if read(self.guard / "done.json") is not None:
                return confirmed()
            check()
            if decision is None:
                return self.report("recovery pending", plan, basis)
            if fresh.exists():
                moving = handles.enter_context(ExitStack())
                obtain._hold(fresh, moving, exclusive=True)
                if not self.prior.exists():
                    _move_instance(self.home, self.prior, moving=self.home_lock)
                    check()
                _move_instance(fresh, self.home, moving=moving)
                self.lock = obtain._hold(self.home, handles, exclusive=True)
                check()
            pin = self.home / "pin.json"
            if read(pin) is None:
                seal = obtain._seal(self.home)
                check()
                obtain._save_record(self.home, self.lock, "pin.json", {"release": asdict(self.release), "seal": seal})
            choice = check()
            result = result_for(choice)
            if choice.saved:
                if choice.pins == basis["pins"]:
                    choice = choice.save(choice.active, None, {**choice.pins, choice.active: result["replacement_pin"]})
                elif parse_json(choice.receipt.data.decode())["choice"] != digest(choice.saved.data):
                    choice = choice.record()
                choice.check_pin(choice.active)
            result.update(choice=stamp(choice.saved), receipt=stamp(choice.receipt))
            check()
            fd = obtain._hold(self.guard, handles, exclusive=True)
            obtain._save_record(self.guard, fd, "done.json", result)
            return confirmed()


def recover_pin(root: Path, record: Path, offline: Path, profile: Path, *,
                decision: str | None = None, coordinated: bool = False) -> dict:
    """Recover one owned sender's changed Alpha 4, preserving the independent choices."""
    from . import obtain

    if coordinated != (decision is not None) or decision is not None and not is_digest(decision):
        raise Refusal("Require the reviewed plan and a coordinated pause for all affected users.")
    checkout = Checkout.discover(root)
    _check_monitor(root)
    repair = _PinRepair(checkout, record, offline, profile)
    with ExitStack() as handles:
        for path in sorted({checkout.common, checkout.git_dir, repair.storage}):
            handles.enter_context(writer(path))
        if repair.initial != repair.home:
            obtain._hold(repair.initial, handles, exclusive=True)
        repair.home_lock = handles.enter_context(ExitStack())
        repair.lock = obtain._hold(repair.home, repair.home_lock, exclusive=True) if repair.home.exists() else -1
        if repair.guard.exists() or repair.guard.is_symlink():
            return repair.finish(decision)
        if repair.lock < 0:
            raise Refusal("Original installation missing. Restore it before requesting recovery.")
        return repair.prepare(decision)
