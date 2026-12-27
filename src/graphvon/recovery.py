"""Explicitly accept current direct-installation instances without inferring continuity."""

from __future__ import annotations

from base64 import b64decode, b64encode
from copy import deepcopy
from dataclasses import asdict
import os
from pathlib import Path
import stat

from .adopt import Bundle, Checkout, Plan, Runtime, _git, _settings_paths
from .adoption_state import (
    EVENTS, File, Journal, SharedPair, _change, inspect_destination, is_digest,
    read, same_file, stamp, writer,
)
from .contracts import Refusal, canonical_json, content_digest, parse_json
from .git_docs import check_setup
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
