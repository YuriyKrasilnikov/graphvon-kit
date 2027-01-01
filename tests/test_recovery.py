"""Receipt validation and in-place recovery in disposable direct-release recipients."""

import base64
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import asdict
import io
import json
import os
from pathlib import Path
import shutil
import stat
import tarfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import test_obtain as direct
import test_transition as pair

from graphvon import recovery
from graphvon.adoption_state import Entry, File
from graphvon.contracts import Refusal, canonical_json, content_digest


class ReceiptTests(unittest.TestCase):
    """Exercise retained evidence independently of provider and filesystem setup."""

    def setUp(self):
        review = self.review = object.__new__(recovery.Review)
        review.checkout = SimpleNamespace(root=Path("/project"), git_dir=Path("/project/.git"))
        hook = File(b"#!/bin/sh\n", 0o755).identity()
        method = File(b"Project method\n", 0o600).identity()
        common = {"version": "0.4.0", "revision": "a" * 40, "release": recovery.DIRECT_040,
                  "choice": "b" * 64, "dependencies": {}, "phase": "installed"}
        entries = {
            "pre-commit": Entry(target="hooks/pre-commit", source="integrations/git/pre-commit",
                                owner="graphvon", prior=None, supplied=hook, installed=hook,
                                observed=hook, prepared="c" * 64, published="d" * 64, **common),
            "method": Entry(target="practice.toml", source="docs/method/base.toml", owner="project",
                            prior=method, supplied=method, installed=method, observed=method, **common),
        }
        review.new = SimpleNamespace(entries=entries, directories={"forms": "f" * 64})
        review.basis = {"checkout": ["/project", 1, 2, 0o40700, 1000, 1000]}
        review.changes = {}
        review.plan_id = "0" * 64
        proposed = {key: asdict(entry) for key, entry in entries.items()}
        prior = {"version": 2, "root": "/project", "git_dir": "/project/.git",
                 "items": deepcopy(proposed), "directories": review.new.directories}
        prior["items"]["pre-commit"]["published"] = "e" * 64
        prior["sha256"] = content_digest(prior)
        previous = (canonical_json(prior) + "\n").encode()
        self.saved = {
            "version": 1, "operation": "accept current instances", "plan": "",
            "snapshot": {"basis": review.basis, "journal": "f" * 64,
                         "old": File(previous, 0o600).identity(), "review": {
                             "pre-commit": {"target": "hooks/pre-commit", "owner": "graphvon",
                                            "prior": "e" * 64, "observed": "d" * 64,
                                            "material": hook}}},
            "previous": base64.b64encode(previous).decode(), "proposed": proposed,
            "directories": review.new.directories,
        }

    def receipt(self, saved):
        decision = content_digest(["accept-current-v1", saved["snapshot"]])
        saved["plan"] = decision
        return File((canonical_json(saved) + "\n").encode(), 0o600), decision

    def replace_previous(self, saved, change, *, checksum=True):
        prior = json.loads(base64.b64decode(saved["previous"]))
        prior.pop("sha256")
        change(prior)
        prior["sha256"] = content_digest(prior) if checksum else "0" * 64
        data = (canonical_json(prior) + "\n").encode()
        saved["previous"] = base64.b64encode(data).decode()
        saved["snapshot"]["old"] = File(data, 0o600).identity()

    def test_intact_receipt_describes_only_the_reviewed_publication(self):
        retained, decision = self.receipt(self.saved)
        self.review._check_receipt(retained, decision)

    def test_missing_or_corrupt_previous_cannot_return_unchanged(self):
        for damage in ("missing receipt", "missing previous", "base64", "bytes", "mode"):
            with self.subTest(damage=damage):
                saved = deepcopy(self.saved)
                if damage == "missing previous":
                    del saved["previous"]
                elif damage == "base64":
                    saved["previous"] = "not base64!"
                elif damage == "bytes":
                    saved["previous"] = base64.b64encode(b"{}\n").decode()
                elif damage == "mode":
                    saved["snapshot"]["old"]["mode"] = 0o644
                retained, decision = self.receipt(saved)
                path = Mock()
                path.lstat.return_value.st_uid = os.geteuid()
                with (patch.object(self.review, "_evidence", return_value=path),
                      patch.object(recovery, "inspect_destination"),
                      patch.object(recovery, "read", return_value=None if damage == "missing receipt" else retained),
                      patch.object(self.review, "_verified") as verified):
                    with self.assertRaises(Refusal):
                        self.review.accept(decision)
                    verified.assert_not_called()

    def test_previous_requires_checksum_roles_paths_keys_and_only_admitted_stamps(self):
        changes = {
            "root": lambda old: old.update(root="/another"),
            "git": lambda old: old.update(git_dir="/another/.git"),
            "version": lambda old: old.update(version=True),
            "extra key": lambda old: old.update(release_change={}),
            "missing role": lambda old: old["items"].pop("method"),
            "path": lambda old: old["items"]["pre-commit"].update(target="hooks/commit-msg"),
            "owner": lambda old: old["items"]["pre-commit"].update(owner="project"),
            "preparation": lambda old: old["items"]["pre-commit"].update(prepared="9" * 64),
            "unreviewed stamp": lambda old: old["items"]["method"].update(published="9" * 64),
            "directory": lambda old: old["directories"].update(forms="9" * 64),
            "checksum": lambda old: None,
        }
        for name, change in changes.items():
            with self.subTest(damage=name):
                saved = deepcopy(self.saved)
                self.replace_previous(saved, change, checksum=name != "checksum")
                with self.assertRaises(Refusal):
                    self.review._check_receipt(*self.receipt(saved))

    def test_receipt_schema_and_review_must_match_the_current_selection(self):
        changes = {
            "extra": lambda saved: saved.update(unrecognized=True),
            "version": lambda saved: saved.update(version=True),
            "snapshot extra": lambda saved: saved["snapshot"].update(extra=True),
            "journal": lambda saved: saved["snapshot"].update(journal=None),
            "old extra": lambda saved: saved["snapshot"]["old"].update(extra=True),
            "empty review": lambda saved: saved["snapshot"].update(review={}),
            "unknown role": lambda saved: saved["snapshot"]["review"].update(unknown={}),
            "target": lambda saved: saved["snapshot"]["review"]["pre-commit"].update(target="other"),
            "observed": lambda saved: saved["snapshot"]["review"]["pre-commit"].update(observed="1" * 64),
            "prior": lambda saved: saved["snapshot"]["review"]["pre-commit"].update(prior="d" * 64),
            "proposed": lambda saved: saved["proposed"].pop("method"),
        }
        for name, change in changes.items():
            with self.subTest(damage=name):
                saved = deepcopy(self.saved)
                change(saved)
                with self.assertRaises(Refusal):
                    self.review._check_receipt(*self.receipt(saved))


class SharedJournalRecoveryTests(unittest.TestCase):
    """Storage checks after the caller has verified registrations and supplies."""

    def setUp(self):
        fixture = self.fixture = pair.SharedTransferPublicationTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.state = fixture.state
        self.selected = {fixture.neighbor_root: fixture.common, fixture.root: fixture.git_dir}
        other = fixture.base / "other"
        other.mkdir()
        other_git = fixture.common / "worktrees/other"
        other_git.mkdir()
        (other / "keep").write_bytes(b"local work")
        self.review = SimpleNamespace(
            common=fixture.common, registered={**self.selected, other: other_git},
            selected=tuple(self.selected), basis={"executor": fixture.executor},
            old_device=None, tracked_skills={}, check_plans=lambda selected, shared, preserved: None,
            recheck=lambda: None, check_result=lambda: None,
        )
        self.profiles = [directory / "graphvon/adoption/profile.json"
                         for directory in self.selected.values()]
        self.hooks = [fixture.common / "hooks" / event for event in self.state.EVENTS]

    @staticmethod
    def replace_instance(path):
        temporary = path.with_suffix(".replacement")
        shutil.copy2(path, temporary)
        temporary.replace(path)

    def recover(self, decision=None, *, coordinated=False):
        return recovery._recover_shared_journals(
            self.review, decision=decision, coordinated=coordinated)

    def test_new_instances_require_one_current_decision_for_every_member(self):
        fixture = self.fixture
        for path in self.profiles + self.hooks:
            self.replace_instance(path)
        before = fixture.snapshot()
        offer = self.recover()
        self.assertEqual(offer["status"], "decision required")
        stale = offer["plan_id"]
        with self.assertRaises(Refusal):
            self.recover(stale)
        self.review.selected = (fixture.root,)
        with self.assertRaises(Refusal):
            self.recover()
        self.review.selected = (fixture.neighbor_root,)
        del self.review.registered[fixture.root]
        with self.assertRaises(Refusal):
            self.recover()
        self.review.registered[fixture.root] = fixture.git_dir
        self.review.selected = tuple(self.selected)
        self.assertEqual(fixture.snapshot(), before)

        self.replace_instance(self.profiles[0])
        before = fixture.snapshot()
        with self.assertRaises(Refusal):
            self.recover(stale, coordinated=True)
        fresh = self.recover()
        decision = fresh["plan_id"]
        self.assertNotEqual(decision, stale)
        self.assertEqual(fixture.snapshot(), before)
        self.assertEqual(self.recover(decision, coordinated=True)["status"], "accepted")

        shared = self.state.SharedPair(fixture.common)
        shared.check_slots()
        expected = {}
        for root, directory in self.selected.items():
            local = self.state.Journal(root, directory)
            local.check_profile()
            self.assertTrue(shared.selected(local))
            expected.update(shared.dependency(local))
        self.assertEqual(len(expected), 4)
        for event in self.state.EVENTS:
            self.assertEqual(shared.entries[event].dependencies, expected)
        journals = {fixture.local.path, fixture.neighbor.path, fixture.pair_path}
        after = fixture.snapshot()
        evidence = Path(fresh["evidence"])
        self.assertEqual(after.keys() - before.keys(), {evidence})
        receipt = json.loads(evidence.read_bytes())
        self.assertEqual(content_digest(["accept-shared-current-v1", receipt["snapshot"]]), decision)
        records = receipt["snapshot"]["journals"]
        self.assertEqual(set(records), {str(path) for path in journals})
        for path, snapshot in before.items():
            if path in journals:
                self.assertEqual(base64.b64decode(records[str(path)]["previous"]), snapshot[-1])
            else:
                self.assertEqual(after[path], snapshot, path)
        self.assertEqual(self.recover(decision, coordinated=True)["status"], "unchanged")
        self.assertEqual(fixture.snapshot(), after)
        self.replace_instance(self.profiles[1])
        replaced = fixture.snapshot()
        with self.assertRaises(Refusal):
            self.recover(decision, coordinated=True)
        self.assertEqual(fixture.snapshot(), replaced)

    def test_changed_material_holds_the_whole_group(self):
        self.replace_instance(self.profiles[0])
        decision = self.recover()["plan_id"]
        self.hooks[1].write_bytes(b"local edit")
        before = self.fixture.snapshot()
        with self.assertRaises(Refusal):
            self.recover()
        with self.assertRaises(Refusal):
            self.recover(decision, coordinated=True)
        self.assertEqual(self.fixture.snapshot(), before)

    def test_unchanged_group_and_contended_writer_do_not_publish(self):
        before = self.fixture.snapshot()
        offer = self.recover()
        self.assertEqual(offer["status"], "unchanged")
        self.assertEqual(self.recover(offer["plan_id"], coordinated=True)["status"], "unchanged")
        self.assertEqual(self.fixture.snapshot(), before)
        self.replace_instance(self.hooks[0])
        offer = self.recover()
        before = self.fixture.snapshot()
        for directory in self.review.registered.values():
            with self.state.writer(directory), self.assertRaisesRegex(Refusal, "in progress"):
                self.recover(offer["plan_id"], coordinated=True)
        self.assertEqual(self.fixture.snapshot(), before)

    def test_interruption_keeps_every_key_and_resumes_only_unpublished_records(self):
        fixture = self.fixture
        for path in self.profiles:
            self.replace_instance(path)
        offer = self.recover()
        evidence = Path(offer["evidence"])
        save = self.state.Journal.save
        published = []

        def interrupt(journal, *, recheck):
            self.assertTrue(evidence.is_file())
            for directory in self.review.registered.values():
                with self.assertRaisesRegex(Refusal, "in progress"), self.state.writer(directory):
                    pass
            save(journal, recheck=recheck)
            published.append(journal.path)
            raise OSError("Stopped after one local record")

        with patch.object(self.state.Journal, "save", interrupt):
            with self.assertRaisesRegex(OSError, "one local record"):
                self.recover(offer["plan_id"], coordinated=True)
        self.assertEqual(len(published), 1)
        shared = self.state.SharedPair(fixture.common)
        shared.check_slots()
        for event in self.state.EVENTS:
            self.assertEqual(shared.entries[event].dependencies,
                             {**fixture.previous, **fixture.neighbor_binding})
        # An interrupted group cannot be the basis for a new, partial decision.
        with self.assertRaises(Refusal):
            self.recover()
        kept = {path: fixture.file_snapshot(path) for path in [evidence, *published]}
        self.assertEqual(self.recover(offer["plan_id"], coordinated=True)["status"], "accepted")
        self.assertEqual({path: fixture.file_snapshot(path) for path in kept}, kept)
        self.assertEqual(self.recover()["status"], "unchanged")

    def test_damaged_evidence_during_pair_publication_holds_then_refuses_retry(self):
        fixture = self.fixture
        self.replace_instance(self.hooks[0])
        offer = self.recover()
        evidence = Path(offer["evidence"])
        before = fixture.file_snapshot(fixture.pair_path)
        save = self.state.SharedPair.save

        def damage(shared, *, recheck):
            def late_change():
                saved = json.loads(evidence.read_bytes())
                del saved["snapshot"]["journals"][str(fixture.neighbor.path)]["previous"]
                evidence.write_text(canonical_json(saved) + "\n")
                recheck()
            save(shared, recheck=late_change)

        with patch.object(self.state.SharedPair, "save", damage), self.assertRaises(Refusal):
            self.recover(offer["plan_id"], coordinated=True)
        self.assertEqual(fixture.file_snapshot(fixture.pair_path), before)
        damaged = fixture.snapshot()
        with self.assertRaises(Refusal):
            self.recover(offer["plan_id"], coordinated=True)
        self.assertEqual(fixture.snapshot(), damaged)

    def test_late_inventory_change_holds_before_the_first_local_publication(self):
        fixture = self.fixture
        self.replace_instance(self.profiles[0])
        decision = self.recover()["plan_id"]
        before = fixture.snapshot()
        save = self.state.Journal.save

        def changed(journal, *, recheck):
            def late_change():
                self.review.basis["executor"] = "d" * 64
                recheck()
            save(journal, recheck=late_change)

        with patch.object(self.state.Journal, "save", changed), self.assertRaisesRegex(Refusal, "inventory"):
            self.recover(decision, coordinated=True)
        self.assertEqual({path: fixture.file_snapshot(path) for path in before}, before)

    @contextmanager
    def directory_devices(self, devices):
        """Let the unchanged reader observe the original directory devices."""
        by_node = {(path.stat().st_dev, path.stat().st_ino): device for path, device in devices.items()}
        native_stat, native_fstat = Path.stat, os.fstat

        def observed(info):
            device = by_node.get((info.st_dev, info.st_ino))
            if device is None:
                return info
            fields = list(info)
            fields[stat.ST_DEV] = device
            return os.stat_result(fields)

        def path_stat(path, **kwargs):
            return observed(native_stat(path, **kwargs))

        # Path.lstat can call os.lstat directly, independently of Path.stat.
        with patch.object(Path, "stat", path_stat), \
                patch.object(Path, "lstat", lambda path: path_stat(path, follow_symlinks=False)), \
                patch.object(os, "fstat", lambda fd: observed(native_fstat(fd))):
            yield

    def test_previous_device_applies_to_each_directory_on_the_remounted_volume_only(self):
        fixture = self.fixture
        current = fixture.common.stat().st_dev
        old, independent = current + 1, current + 2
        shared = self.state.SharedPair(fixture.common)
        previous = {}
        with self.directory_devices({fixture.common: old, fixture.git_dir: old,
                                     fixture.neighbor_root: old, fixture.root: independent}):
            for root, directory in self.selected.items():
                previous.update(shared.dependency(self.state.Journal(root, directory)))
        for entry in shared.entries.values():
            entry.dependencies = previous.copy()
        shared.save()
        for path in self.profiles + self.hooks:
            self.replace_instance(path)
        with self.directory_devices({fixture.root: independent}):
            before = fixture.snapshot()
            self.review.old_device = independent
            with self.assertRaises(Refusal):
                self.recover()
            self.review.old_device = old
            offer = self.recover()
            self.assertEqual(offer["previous_members"], previous)
            self.assertNotEqual(offer["proposed_members"], previous)
            self.assertEqual(fixture.snapshot(), before)
            self.assertEqual(self.recover(offer["plan_id"], coordinated=True)["status"], "accepted")
            actual = self.state.SharedPair(fixture.common)
            for root, directory in self.selected.items():
                self.assertTrue(actual.selected(self.state.Journal(root, directory)))
            after = fixture.snapshot()
            self.assertEqual(self.recover(offer["plan_id"], coordinated=True)["status"], "unchanged")
            self.assertEqual(self.recover()["status"], "unchanged")
            self.assertEqual(fixture.snapshot(), after)

    def test_changed_project_skills_are_bound_but_never_adopted_or_rewritten(self):
        fixture = self.fixture
        original = {}
        for local in (fixture.neighbor, fixture.local):
            path = local.root / "skill.md"
            path.write_bytes(b"original skill")
            material = self.state.read(path).identity()
            entry = Entry("skill.md", "project", "skill.md", pair.OLD, "a" * 40, "b" * 64,
                          "c" * 64, {}, material, material, material, material, "installed")
            local.entries["skill:guide"] = entry
            local.save()
            original[path] = entry
            path.write_bytes(b"project changes")
        self.replace_instance(self.profiles[0])
        with self.assertRaises(Refusal):
            self.recover()
        self.review.tracked_skills = {root: {"skill.md"} for root in self.selected}
        offer = self.recover()
        self.assertEqual(set(offer["preserved_project_skills"]), set(map(str, original)))
        self.assertEqual(offer["review"], [str(self.profiles[0])])
        self.replace_instance(fixture.root / "skill.md")
        before = fixture.snapshot()
        with self.assertRaises(Refusal):
            self.recover(offer["plan_id"], coordinated=True)
        self.assertEqual(fixture.snapshot(), before)
        fresh = self.recover()
        self.assertEqual(self.recover(fresh["plan_id"], coordinated=True)["status"], "accepted")
        for path, entry in original.items():
            local = self.state.Journal(path.parent, self.selected[path.parent])
            self.assertEqual(local.entries["skill:guide"], entry)
            self.assertEqual(fixture.file_snapshot(path), before[path])

    def test_group_requires_explicit_unique_selections_and_both_approvals(self):
        root = self.fixture.root
        inputs = root, self.fixture.base / "bundle", self.fixture.base / "bin/python"
        row = root, root / "selection.json"
        for profiles in ([], [row, row], [(self.fixture.neighbor_root, row[1])]):
            with self.assertRaises(Refusal):
                recovery.recover_shared(*inputs, profiles, 1)
        for coordinated, owner in ((True, False), (False, True), (False, False)):
            with self.assertRaises(Refusal):
                recovery.recover_shared(*inputs, [row], 1, decision="a" * 64,
                                        coordinated=coordinated, shared_owner=owner)

    def test_substitute_executor_or_manifest_refused_before_profile_probe(self):
        review = object.__new__(recovery._GroupReview)
        review.manifest = "b" * 64
        review.basis = {"provider": {"version": pair.OLD, "revision": "a" * 40},
                        "binding": self.fixture.executor}
        shared = self.state.SharedPair(self.fixture.common)
        for name in ("choice", "release"):
            wrong = deepcopy(shared)
            for entry in wrong.entries.values():
                setattr(entry, name, "d" * 64)
            with patch.object(recovery, "_SharedPlan") as plan, self.assertRaises(Refusal):
                review.check_plans([self.fixture.neighbor, self.fixture.local], wrong, set())
            plan.assert_not_called()

    def test_cli_dispatches_every_selection_and_refuses_ambiguous_modes(self):
        flags = SimpleNamespace(isolated=True, dont_write_bytecode=True)
        argv = ["--from-bundle", "/bundle", "--from-python", "/shared/bin/python",
                "--shared-profile", "/main", "/first", "--shared-profile", "/linked", "/second"]
        with patch.object(direct.obtain, "sys", SimpleNamespace(flags=flags)), \
                patch.object(direct.obtain, "_entry_identity", return_value={}), \
                patch.object(recovery, "recover_shared", return_value={}) as run, \
                redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            for extra in ([], ["--old-device", "1", "--profile", "/first"],
                          ["--old-device", "1", "--accept-current", "a" * 64, "--coordinated"]):
                with self.assertRaises(SystemExit):
                    direct.obtain._recover(argv + extra)
            run.assert_not_called()
            self.assertEqual(direct.obtain._recover(argv + ["--old-device", "1"]), 0)
            run.assert_called_once_with(Path.cwd(), Path("/bundle"), Path("/shared/bin/python"),
                                        [(Path("/main"), Path("/first")), (Path("/linked"), Path("/second"))],
                                        1, decision=None, coordinated=False, shared_owner=False)


def original_040():
    data = Path(os.environ["GRAPHVON_TEST_040_ARCHIVE"]).read_bytes()
    if direct.build.sha256(data) != "fe63c529b7d90540cfe1713ec066c09be4e6cc8299ca3d090e4288a4b7bf4c6f":
        raise ValueError("Use the published direct 0.4.0 archive.")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        files = {p.name: archive.extractfile(p).read() for p in archive if p.isfile()}
    manifest = json.loads(files["manifest.json"])
    record = direct.record("0.4.0", True)
    record["body"] = (record["body"].replace("a" * 40, manifest["revision"])
                      .replace("b" * 64, direct.build.sha256(data))
                      .replace("c" * 64, direct.build.sha256(files[manifest["wheel"]])))
    return record, files, data


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_040_ARCHIVE"), "Supply the published 0.4.0 kit")
class RecoveryTests(pair._Recipients):
    @classmethod
    def setUpClass(cls):
        _, files, _ = original_040()
        cls.kits = {"0.4.0": (json.loads(files["manifest.json"])["wheel"], files)}

    def setUp(self):
        super().setUp()
        environment = patch.dict(os.environ, self.env, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        self.run_process(["git", "init", "-q", "--template="])
        self.profile.write_text(json.dumps({"version": 1, "codex": True}))
        self.client_settings = self.base / "inventory.json"
        self.client_settings.write_text(json.dumps({
            "version": 1, "settings": {"user": str(self.base / "client/hooks.json")}, "reviewed": [],
        }))
        plan = self.adopt("0.4.0", "plan")
        self.assertEqual(self.adopt("0.4.0", "apply", "--plan", plan["plan_id"],
                                   "--coordinated")["status"], "done")
        self.run_process(["git", "add", ".graphvon", ".agents"])
        self.assertEqual(self.adopt("0.4.0", "verify")["status"], "prepared")
        self.targets = [self.root / name for name in (
            ".git/hooks/pre-commit", ".git/hooks/commit-msg",
            ".git/graphvon/adoption/profile.json", ".codex/hooks.json")]
        self.before = self.state.read_bytes()
        self.options = (self.root, self.bundle["0.4.0"], self.python["0.4.0"],
                        self.profile, self.client_settings)

    def replace(self, destination):
        temporary = destination.with_suffix(".replacement")
        shutil.copy2(destination, temporary)
        temporary.replace(destination)

    def preview(self):
        return recovery.recover(*self.options, None, False)

    def changed(self):
        for target in self.targets:
            self.replace(target)
        return self.preview()

    def accept(self, offer):
        return recovery.recover(*self.options, offer["plan_id"], True)

    def test_healthy_selection_is_unchanged_without_a_receipt(self):
        before = self.snapshot()
        offer = self.preview()
        self.assertEqual(offer["status"], "unchanged")
        self.assertEqual(self.accept(offer)["status"], "unchanged")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(list(self.state.parent.glob("accepted-*.json")), [])

    def test_original_reader_and_events_work_without_replacing_project_files(self):
        neighbor = self.root / "unfinished.txt"
        neighbor.write_text("Keep this unrelated work.\n")
        offer = self.changed()
        self.assertEqual(self.adopt("0.4.0", "verify", status=1)["status"], "incomplete")
        files = [pair.observed(p) for p in [*self.targets, neighbor]]
        self.assertEqual(set(offer["source"]["review"]), {"profile", "pre-commit", "commit-msg", "codex"})
        self.assertEqual(self.state.read_bytes(), self.before)
        self.assertFalse(Path(offer["evidence"]).exists())
        result = self.accept(offer)
        self.assertEqual(result["status"], "accepted")
        evidence = Path(result["evidence"])
        saved = json.loads(evidence.read_bytes())
        self.assertEqual(base64.b64decode(saved["previous"], validate=True), self.before)
        self.assertEqual(evidence.stat().st_mode & 0o777, 0o600)
        self.assertEqual([pair.observed(p) for p in [*self.targets, neighbor]], files)
        self.assertEqual(self.adopt("0.4.0", "verify")["status"], "prepared")
        before = self.snapshot()
        self.assertEqual(self.accept(offer)["status"], "unchanged")
        self.assertEqual(self.preview()["status"], "unchanged")
        self.assertEqual(self.snapshot(), before)
        self.run_process(["git", "hook", "run", "pre-commit"])
        message = self.base / "message"
        message.write_text("")
        self.run_process(["git", "hook", "run", "commit-msg", "--", message], status=1)
        message.write_text("Preserve the original controls\n")
        self.run_process(["git", "hook", "run", "commit-msg", "--", message])

    def test_replacement_after_preview_requires_a_new_decision(self):
        offer = self.changed()
        self.replace(self.targets[1])
        with self.assertRaises(Refusal):
            self.accept(offer)
        self.assertEqual(self.state.read_bytes(), self.before)
        self.assertFalse(Path(offer["evidence"]).exists())

    def test_replacement_after_acceptance_cannot_replay_the_old_receipt(self):
        offer = self.changed()
        self.accept(offer)
        before = self.state.read_bytes()
        self.replace(self.targets[0])
        with self.assertRaises(Refusal):
            self.accept(offer)
        self.assertEqual(self.state.read_bytes(), before)

    def test_modes_links_and_content_changes_are_refused(self):
        self.changed()
        target = self.targets[0]
        target.chmod(0o600)
        with self.assertRaises(Refusal):
            self.preview()
        target.chmod(0o755)
        extra = self.base / "extra-link"
        os.link(target, extra)
        with self.assertRaises(Refusal):
            self.preview()
        extra.unlink()
        target.write_bytes(target.read_bytes() + b"# changed\n")
        with self.assertRaises(Refusal):
            self.preview()
        self.assertEqual(self.state.read_bytes(), self.before)

    def test_manifest_instance_and_mode_changes_invalidate_the_decision(self):
        offer = self.changed()
        manifest = self.bundle["0.4.0"] / "manifest.json"
        self.assertIn(str(manifest), offer["source"]["basis"]["inputs"])
        self.replace(manifest)
        with self.assertRaises(Refusal):
            self.accept(offer)
        offer = self.preview()
        manifest.chmod(0o600)
        with self.assertRaises(Refusal):
            self.accept(offer)
        self.assertEqual(self.state.read_bytes(), self.before)
        self.assertEqual(list(self.state.parent.glob("accepted-*.json")), [])

    def test_supplied_identity_must_match_the_record(self):
        self.changed()
        journal = json.loads(self.before)
        journal.pop("sha256")
        journal["items"]["pre-commit"]["supplied"]["mode"] = 0o600
        journal["sha256"] = content_digest(journal)
        self.state.write_text(canonical_json(journal) + "\n")
        before = pair.observed(self.state)
        with self.assertRaises(Refusal):
            self.preview()
        self.assertEqual(pair.observed(self.state), before)

    def test_provider_is_validated_without_probing_or_importing_it(self):
        self.changed()
        provider = self.site["0.4.0"] / "graphvon/contracts.py"
        provider.write_bytes(provider.read_bytes() + b"\nraise RuntimeError('Unvalidated provider ran')\n")
        with patch.object(recovery.Runtime, "probe", side_effect=AssertionError("Unexpected import")) as probe:
            with self.assertRaises(Refusal):
                self.preview()
            probe.assert_not_called()
        self.assertEqual(self.state.read_bytes(), self.before)

    def test_setup_is_checked_before_acceptance_and_before_journal_publication(self):
        offer = self.changed()
        access = os.access

        def unavailable(path, mode, *args, **kwargs):
            return False if Path(path) == self.targets[0] else access(path, mode, *args, **kwargs)

        with patch("graphvon.git_docs.os.access", side_effect=unavailable):
            with self.assertRaisesRegex(Refusal, "Git setup"):
                self.accept(offer)
        self.assertFalse(Path(offer["evidence"]).exists())
        save = recovery.Journal.save

        def late_setup_change(journal, **kwargs):
            with patch("graphvon.git_docs.os.access", side_effect=unavailable):
                return save(journal, **kwargs)

        with patch.object(recovery.Journal, "save", new=late_setup_change):
            with self.assertRaisesRegex(Refusal, "Git setup"):
                self.accept(offer)
        self.assertTrue(Path(offer["evidence"]).is_file())
        self.assertEqual(self.state.read_bytes(), self.before)
        self.assertEqual(self.accept(offer)["status"], "accepted")

    def test_interruption_after_evidence_preserves_it_on_retry(self):
        offer = self.changed()
        with patch.object(recovery.Journal, "save", side_effect=OSError("Publication stopped")):
            with self.assertRaises(OSError):
                self.accept(offer)
        self.assertEqual(self.state.read_bytes(), self.before)
        evidence = Path(offer["evidence"])
        before = pair.observed(evidence)
        self.assertEqual(self.accept(offer)["status"], "accepted")
        self.assertEqual(pair.observed(evidence), before)

    def test_lost_response_after_publication_replays_without_another_write(self):
        offer = self.changed()
        with patch.object(recovery.Review, "_verified", side_effect=OSError("Response lost")):
            with self.assertRaises(OSError):
                self.accept(offer)
        before = self.snapshot()
        self.assertEqual(self.accept(offer)["status"], "unchanged")
        self.assertEqual(self.snapshot(), before)

    def test_damaged_or_missing_retained_previous_is_not_unchanged(self):
        offer = self.changed()
        self.accept(offer)
        evidence = Path(offer["evidence"])
        saved = json.loads(evidence.read_bytes())
        saved.pop("previous")
        evidence.write_text(canonical_json(saved) + "\n")
        before = pair.observed(self.state)
        with self.assertRaises(Refusal):
            self.accept(offer)
        evidence.unlink()
        with self.assertRaises(Refusal):
            self.accept(offer)
        self.assertEqual(pair.observed(self.state), before)

    def test_new_worktree_and_changed_selection_hold_before_effect(self):
        offer = self.changed()
        original = self.profile.read_bytes()
        selection = json.loads(original)
        selection["message"] = {"subject_required": False, "required_sections": []}
        self.profile.write_text(json.dumps(selection))
        with self.assertRaises(Refusal):
            self.accept(offer)
        self.profile.write_bytes(original)
        self.run_process(["git", "worktree", "add", "--orphan", "--quiet", self.base / "neighbor"])
        with self.assertRaises(Refusal):
            self.accept(offer)
        self.assertEqual(self.state.read_bytes(), self.before)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_040_ARCHIVE"), "Supply the published 0.4.0 kit")
class DirectUpdateTests(unittest.TestCase):
    setUp = direct.ObtainTests.setUp
    supply_release = direct.ObtainTests.supply_release
    git = direct.ObtainTests.git
    call = direct.ObtainTests.call
    switch = direct.ObtainTests.switch
    manual_inputs = direct.EarlierObtainTests.manual_inputs

    @classmethod
    def setUpClass(cls):
        cls.preview = original_040()
        cls.stable = direct.fixture(direct.SYNTHETIC_STABLE, False)
        cls.cache = direct.subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()

    def test_direct_update_return_and_repeat_preserve_original_supplies(self):
        self.command_timeout = 300
        manual, profile, target, inputs = self.manual_inputs(previous="0.4.0", destination=direct.SYNTHETIC_STABLE)
        original = direct.snapshot(manual), profile.read_bytes()
        before = direct.snapshot(self.root)
        self.switch(*target, *inputs, reply=None)
        self.assertEqual(direct.snapshot(self.root), before)
        self.switch(*target, *inputs)
        shutil.rmtree(self.supply)
        self.metadata.unlink()
        for channel, version in (("--stable", direct.SYNTHETIC_STABLE), ("--preview", "0.4.0"),
                                 ("--stable", direct.SYNTHETIC_STABLE)):
            self.switch(channel, version, repeat=True)
            state = json.loads((self.root / ".git/graphvon/adoption/state.json").read_bytes())
            self.assertEqual({entry["version"] for entry in state["items"].values()}, {version})
            self.assertNotIn("release_change", state)
            before = direct.snapshot(self.root)
            self.call(channel, version, "--apply", repeat=True)
            self.assertEqual(direct.snapshot(self.root), before)
            for event in direct.obtain.EVENTS:
                extra = ("--", self.base / "manual-message") if event == "commit-msg" else ()
                self.git(self.root, "hook", "run", event, *extra)
            self.assertEqual((direct.snapshot(manual), profile.read_bytes()), original)

    def test_changed_manual_policy_is_refused_before_preparation(self):
        _, selection, target, inputs = self.manual_inputs(previous="0.4.0", destination=direct.SYNTHETIC_STABLE)
        selected = json.loads(selection.read_bytes())
        selected["message"]["subject_required"] = False
        selection.write_text(json.dumps(selected))
        before = direct.snapshot(self.base)
        result = self.switch(*target, *inputs, status=2)
        self.assertIn("Changed project selection", result.stderr)
        self.assertEqual(direct.snapshot(self.base), before)
        self.assertFalse(self.storage.exists())

    def test_changed_unselected_bundle_material_is_refused_before_handoff(self):
        manual, _, target, inputs = self.manual_inputs(previous="0.4.0", destination=direct.SYNTHETIC_STABLE)
        template = manual / "bundle/templates/task.md"
        template.write_bytes(template.read_bytes() + b"\nChanged companion\n")
        before = direct.snapshot(self.base)
        self.switch(*target, *inputs, status=2)
        self.assertEqual(direct.snapshot(self.base), before)
        self.assertFalse(self.storage.exists())

    def test_changed_original_archive_digest_is_refused_before_creating_a_pin(self):
        _, _, target, inputs = self.manual_inputs(previous="0.4.0", destination=direct.SYNTHETIC_STABLE)
        original = json.loads(self.metadata.read_bytes())
        original["body"] = original["body"].replace(
            "fe63c529b7d90540cfe1713ec066c09be4e6cc8299ca3d090e4288a4b7bf4c6f", "0" * 64)
        self.metadata.write_text(json.dumps(original))
        before = direct.snapshot(self.base)
        result = self.switch(*target, *inputs, status=2)
        self.assertIn("matching published", result.stderr)
        self.assertEqual(direct.snapshot(self.base), before)
        self.assertFalse(self.storage.exists())
