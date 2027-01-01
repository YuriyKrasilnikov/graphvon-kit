"""Offline release exercises with two disposable kits and real v2 journals.

Use the cached build backend required by test_release and an interpreter
with PyYAML. The fixture versions and revisions belong only to these tests.
"""

import fcntl
from dataclasses import replace
from functools import cache
import hashlib
from importlib import metadata
import importlib.util
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import venv

import yaml


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("release_build", ROOT / "release/build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
OLD, NEW = "1.0.1", "1.0.2"
BASE = "docs/method/base.toml"
METHOD = """version = 1
[sources.team]
revision = "3"
owner = "Project"
[requirements.local]
source = "team"
condition = "Give the reason for this decision."
scopes = ["*"]
operations = ["commit"]
applies = "required"
reason = "Allow a later contributor to revisit the choice."
acceptor = "Project"
revisit = "New evidence."
"""


def delivery_sample(starter, version):
    """Hold the other starter rules fixed across the two test kits."""
    unchanged = re.sub(rb"(?ms)^\[(sources\.delivery|requirements\.delivery|practices\.handoff)\].*?(?=^\[|\Z)",
                       b"", starter)
    supply = b"""
[requirements.delivery]
source = "starter"
condition = "Compare the original request, early plan, actual outcome and remaining work before deciding acceptance."
scopes = ["*"]
operations = ["accept"]
applies = "required"
reason = "A finished step can leave part of the request open."
acceptor = "Project maintainer"
revisit = "The plan, delivery, observation or decision changes."
requires = ["readers", "evidence"]

[practices.handoff]
requirement = "delivery"
source = "starter"
decision = "proposed"
view = "Decision and next action in the task record"
consumer = "Recipient and next contributor"
owner = "Project maintainer"
mechanism = "record-review"
version = "1"
mode = "manual"
check = "Account for every outcome."
"""
    if version == NEW:
        supply = supply.replace(b'source = "starter"', b'source = "delivery"')
        supply = re.sub(rb'(?m)^condition = .*',
                        b'condition = "The coordinator verifies every criterion for each affected task."', supply)
        supply = supply.replace(b"Account for every outcome.", b"Record a technical conclusion for each task.")
        supply += b'\n[sources.delivery]\nrevision = "2"\nowner = "Graphvon maintainers"\n'
    return unchanged + supply


@cache
def kit(version, revision, *, original_materials=False, legacy_materials=False):
    notices = build.select_notices([f"{name}=LICENSE" for name in build.COMPONENTS])
    files = {path: (ROOT / path).read_bytes()
             for path in set(build.WHEEL_INPUTS) | build.companion_paths(notices)}
    files["pyproject.toml"] = re.sub(
        rb'(?m)^version = "[^"]+"$', f'version = "{version}"'.encode(), files["pyproject.toml"], count=1,
    )
    if not original_materials:
        files[BASE] = delivery_sample(files[BASE], version)
        if version == NEW:
            files[".agents/skills/graphvon-adopt/SKILL.md"] += b"\nReview each delivery decision.\n"
        for form in ("decision", "guide", "task"):
            files[f"templates/{form}.md"] = f"# {form} from {version}\n".encode()
    if legacy_materials:
        _, original = original_kit()
        for name in files.keys() & original.keys():
            if name == BASE or name.startswith(("templates/", ".agents/skills/")):
                files[name] = original[name]
    # Observe which provider actually handled the event in a fresh process.
    provider = "src/graphvon/git_docs.py"
    files[provider] = files[provider].replace(
        b"    raise SystemExit(main())",
        f'    print("Fixture {version}", file=sys.stderr)\n    raise SystemExit(main())'.encode(),
    )
    source = build.Source(revision * 40, files, notices)
    payload = build.inventory(source, build.build_wheel(source, offline=True))
    archive = build.pack(payload)
    build.verify(source, archive, build.sha256(archive))
    return source.wheel, payload


def observed(path):
    info = path.stat()
    return info.st_ino, info.st_ctime_ns, info.st_mode, path.read_bytes()


class MigrationTests(unittest.TestCase):
    versions = ("0.3.0", "0.4.0", "0.4.1", "0.5.0", "0.5.1", "0.5.2", "0.6.0", "0.6.1", "0.6.2")

    def setUp(self):
        from graphvon import transition

        self.module = transition
        self.selection = SimpleNamespace(method="practice.toml", project_roles={}, codex=False,
                                         needs_profile=False, handlers={})
        identity = {"mode": 0o644, "sha256": "a" * 64}
        self.entries = {"method": transition.Entry(
            "practice.toml", "project", "practice.toml", "0.3.0", "b" * 40,
            transition._MATERIAL_MANIFEST, "c" * 64, {}, identity, identity, identity,
            observed=identity, phase="installed",
        )}

    def test_each_origin_checks_only_its_ordered_suffix_in_both_directions(self):
        t = self.module
        for index, version in enumerate(self.versions[:-1]):
            path = t._migration_path(version, self.versions[-1])
            self.assertEqual(tuple(c.version for c in path), self.versions[index:])
            self.assertEqual(t._migration_path(self.versions[-1], version), path[::-1])
            self.assertEqual(t._migrate(path, self.entries, self.selection), self.entries)
        self.assertEqual(t._migration_path("0.6.1", "0.6.1"), ())
        self.assertEqual(t._migration_path("0.5.0", "0.5.1"), ())
        with self.assertRaisesRegex(t.Refusal, "Unknown"):
            t._migration_path("0.2.0", "0.6.1")

    def test_reviewed_editions_keep_one_state_and_change_the_exact_supply(self):
        t = self.module
        versions = ("0.6.2a1", "0.6.2a2", "0.6.2a3", "0.6.2a4", "0.6.2a5", "0.6.2a6",
                    "0.6.2b1", "0.6.2rc1", "0.6.2")
        for version, manifest in (("0.6.2a1", t.DIRECT_062A1), ("0.6.2a2", t.DIRECT_062A2),
                                  ("0.6.2a3", t.DIRECT_062A3), ("0.6.2a4", t.DIRECT_062A4),
                                  ("0.6.2a5", t.DIRECT_062A5)):
            self.assertEqual(t._DIRECT[version].manifest, manifest)
            self.assertIs(t._DIRECT[version].preview, True)
            self.assertEqual(t._PREVIEW_STATE[version], "0.6.2")
        # Only real publications can be earlier inputs. Later fixtures
        # derive their own identifiers from built archives in the route tests.
        for index, version in enumerate(versions):
            incoming = t._migration_path("0.6.1", version)
            self.assertEqual([c.version for c in incoming], ["0.6.1", "0.6.2"])
            self.assertEqual(t._migration_path(version, "0.6.1"), incoming[::-1])
            self.assertEqual(t._migration_path(version, version), ())
            for other in versions[index + 1:]:
                with self.subTest(source=version, target=other):
                    self.assertFalse(t._ordered_reverse(version, other))
                    self.assertTrue(t._ordered_reverse(other, version))
                    for pair in ((version, other), (other, version)):
                        if version not in t._DIRECT:
                            with self.assertRaises(t.Refusal):
                                t._migration_path(*pair)
                            continue
                        path = t._migration_path(*pair)
                        self.assertEqual([c.version for c in path], ["0.6.2"])
                        self.assertEqual(t._migrate(path, self.entries, self.selection), self.entries)
        with self.assertRaises(t.Refusal):
            t._migration_path("0.6.2rc2", "0.6.2")
        self.assertNotIn("0.6.2a6", t._DIRECT)
        for previous, candidate in (("0.6.2a2", "0.6.2a3"), ("0.6.2a3", "0.6.2a4"),
                                    ("0.6.2a4", "0.6.2a5"), ("0.6.2a5", "0.6.2a6")):
            with self.subTest(previous=previous), patch.dict(t._DIRECT):
                t._DIRECT[previous] = replace(t._DIRECT[previous], preview=False)
                with self.assertRaises(t.Refusal):
                    t._migration_path(previous, candidate)
                t._DIRECT.pop(previous)
                with self.assertRaises(t.Refusal):
                    t._migration_path(previous, candidate)

    def test_missing_late_step_prevents_even_the_first_conversion(self):
        t = self.module
        steps = list(t._CONTRACTS)
        steps[1] = replace(steps[1], forward=lambda state: self.fail("ran first step"))
        steps[-1] = replace(steps[-1], forward=None)
        with patch.object(t, "_CONTRACTS", tuple(steps)):
            for start, end in (("0.3.0", "0.6.2"), ("0.6.2", "0.3.0")):
                with self.assertRaisesRegex(t.Refusal, "Missing migration"):
                    t._migrate(t._migration_path(start, end), self.entries, self.selection)

    def test_rejects_incompatible_intermediate_state_before_a_later_step_can_hide_it(self):
        t = self.module
        def damage(state):
            state["method"].phase = "removing"
            return state

        steps = list(t._CONTRACTS)
        index = self.versions.index("0.5.1")
        steps[index] = replace(steps[index], forward=damage)
        steps[index + 1] = replace(steps[index + 1], forward=lambda state: self.fail("used incompatible output"))
        with patch.object(t, "_CONTRACTS", tuple(steps)):
            with self.assertRaisesRegex(t.Refusal, "settled version 2"):
                t._migrate(t._migration_path("0.3.0", "0.6.1"), self.entries, self.selection)
        self.assertEqual(self.entries["method"].phase, "installed")
        for key in ("codex", "profile", "pre-commit"):
            with self.subTest(key=key), self.assertRaises(t.Refusal):
                t._migrate(t._migration_path("0.6.0", "0.6.1"),
                           {**self.entries, key: self.entries["method"]}, self.selection)

    def test_future_adjacent_conversion_and_inverse_compose_with_all_prior_steps(self):
        t = self.module
        def upgrade(state):
            method = state["method"]
            return {**state, "method": replace(method, dependencies={"method_source": method.supplied["sha256"]})}

        def restore(state):
            return {**state, "method": replace(state["method"], dependencies={})}

        def require_source(state, selection):
            t._v2(state, selection)
            method = state["method"]
            if method.dependencies != {"method_source": method.supplied["sha256"]}:
                raise t.Refusal("Missing method source binding.")

        step = t._Contract("0.6.2", "0.6.3", require_source, upgrade, restore)
        with (patch.object(t, "_CONTRACTS", (*t._CONTRACTS, step)),
              patch.dict(t._DIRECT, {"0.6.2": t._Published("d" * 64, False)})):
            path = t._migration_path("0.3.0", "0.6.3")
            result = t._migrate(path, self.entries, self.selection)
            self.assertEqual(result["method"].dependencies, {"method_source": "a" * 64})
            self.assertEqual(self.entries["method"].dependencies, {})
            self.assertEqual(t._migrate(path[::-1], result, self.selection), self.entries)
            with self.assertRaisesRegex(t.Refusal, "Missing method source"):
                t._migrate((*path[:-1], replace(step, forward=t._unchanged)), self.entries, self.selection)


class GitControlTests(unittest.TestCase):
    def test_pair_diagnosis_requires_both_project_handlers_and_matching_digests(self):
        from graphvon.transition import Checkout, Entry, Refusal, Selection, _check_controls

        root = Path("/project")
        git = root / ".git"
        handlers = {"pre-commit": {"sha256": "a" * 64}, "commit-msg": {"sha256": "b" * 64}}
        slots = {key: git / "hooks" / key for key in handlers}
        checkout = Checkout(root, git, git / "graphvon/adoption/profile.json", slots, False, False, git, (root,))

        def entry(key, owner):
            identity = {**handlers[key], "mode": 0o755} if key in handlers else {"sha256": "c" * 64, "mode": 0o600}
            target = "hooks/" + key if key in handlers else "graphvon/adoption/profile.json"
            source = "integrations/git/" + key if key in handlers else "manifest.json"
            return Entry(target, owner, source, OLD, "a" * 40, "b" * 64, "c" * 64, {},
                         identity if owner == "project" else None, identity, identity, identity, "installed")

        profile = entry("profile", "graphvon")
        pair = {key: entry(key, "project") for key in handlers}
        for event in handlers:
            other = next(key for key in handlers if key != event)
            for case, selected, records in (
                ("single", {event: handlers[event]}, {event: pair[event]}),
                ("changed", {**handlers, event: {"sha256": "d" * 64}}, pair),
                ("mixed", {**handlers, other: None}, {**pair, other: entry(other, "graphvon")}),
            ):
                with self.subTest(case=case, event=event):
                    selection = Selection("method.toml", {}, {}, selected, [], {}, False, frozenset(), "", {}, {})
                    with self.assertRaises(Refusal) as held:
                        _check_controls(checkout, selection, {"profile": profile, **records})
                    self.assertIn("recorded ownership", str(held.exception))
                    self.assertNotIn("project ownership", str(held.exception))



class SharedTransferPublicationTests(unittest.TestCase):
    """Exercise real journals without building kits or changing Git registration.

    The old SharedPair reader remains independent of the transition writer.
    Installed executor events and the full release route have separate tests.
    """

    def setUp(self):
        from graphvon import adoption_state, transition

        self.state, self.transition = adoption_state, transition
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.neighbor_root = self.base / "neighbor"
        self.neighbor_root.mkdir()
        self.common = self.neighbor_root / ".git"
        self.common.mkdir()
        self.root = self.base / "local"
        self.root.mkdir()
        self.git_dir = self.common / "worktrees/local"
        self.git_dir.mkdir(parents=True)
        self.executor = "e" * 64
        self.neighbor = self.make_journal(self.neighbor_root, self.common)
        hooks = {}
        for event in self.state.EVENTS:
            value = self.state.File(b"#!/bin/sh\nexit 1\n", 0o755)
            entry = self.state.Entry("hooks/" + event, "graphvon", "integrations/git/" + event,
                                     OLD, "a" * 40, "b" * 64, self.executor, {}, None,
                                     value.identity(), value.identity())
            self.neighbor.install(event, self.common / entry.target, entry, value, lambda: None)
            hooks[event] = entry
        self.neighbor.release_change = {
            "files": {event: [entry.prepared, entry.published] for event, entry in hooks.items()},
        }
        self.neighbor.save()
        self.neighbor.entries = {"profile": self.neighbor.entries["profile"]}
        binding = self.state.SharedPair.dependency(self.neighbor)
        hooks = {event: replace(entry, dependencies=binding.copy()) for event, entry in hooks.items()}
        pair = self.state.SharedPair(self.common)
        pair.inherit(self.neighbor, hooks, recheck=self.neighbor.check_current)
        self.neighbor.release_change = None
        self.neighbor.save()
        self.local = self.make_journal(self.root, self.git_dir)
        pair.update_selection(self.local, removing=False)
        self.previous = pair.dependency(self.local)
        self.neighbor_binding = pair.dependency(self.neighbor)
        self.pair_path = pair.path
        self.protected = {
            path: self.file_snapshot(path) for path in (
                self.neighbor.path, self.common / "graphvon/adoption/profile.json",
                self.git_dir / "graphvon/adoption/profile.json",
                *(self.common / "hooks" / event for event in self.state.EVENTS),
            )
        }
        self.assert_neighbor()

    def make_journal(self, root, git_dir):
        journal = self.state.Journal(root, git_dir)
        journal.observe_private_hooks()
        value = self.state.File(json.dumps({"project": root.name}).encode(), 0o600)
        entry = self.state.Entry("graphvon/adoption/profile.json", "graphvon", "manifest.json",
                                 OLD, "a" * 40, "b" * 64, "c" * 64,
                                 {"shared_git": self.executor}, None, value.identity(), value.identity())
        journal.install("profile", git_dir / entry.target, entry, value, lambda: None)
        return journal

    @staticmethod
    def file_snapshot(path):
        info = path.stat()
        return (info.st_dev, info.st_ino, info.st_ctime_ns, info.st_mode,
                info.st_uid, info.st_gid, info.st_nlink, path.read_bytes())

    def snapshot(self):
        return {path: self.file_snapshot(path) for path in self.base.rglob("*") if path.is_file()}

    def pair(self):
        # The fallback lets the unchanged reader/writer expose the regression.
        pair_type = getattr(self.transition, "_TransferPair", self.state.SharedPair)
        return pair_type(self.common)

    def assert_neighbor(self):
        pair = self.state.SharedPair(self.common)
        neighbor = self.state.Journal(self.neighbor_root, self.common)
        pair.check_slots()
        self.assertTrue(pair.selected(neighbor))
        self.assertEqual({key: pair.members[key] for key in self.neighbor_binding}, self.neighbor_binding)
        self.assertEqual({path: self.file_snapshot(path) for path in self.protected}, self.protected)
        return pair

    def prepare(self):
        self.local.release_change = {
            "files": {}, "shared": {"members": self.previous, "inherited": False},
        }
        self.local.save()
        self.local.entries["profile"] = replace(self.local.entries["profile"], version=NEW, choice="d" * 64)
        return self.state.SharedPair.dependency(self.local)

    def write_membership(self, pair=None, *, recheck=None):
        with self.state.writer(self.common), self.state.writer(self.git_dir):
            (pair or self.pair()).replace_selection(
                self.local, self.previous, recheck=recheck or self.local.check_current)

    def transition_call(self, *, repeat=False):
        # Keep the production mutation ordering and both writer locks. The
        # installed-runtime/Git checks are outside this storage-unit fixture.
        value = object.__new__(self.transition.Transition)
        value.operation, value.plan_id = "apply", "p" * 64
        value.journal, value.common = self.local, self.common
        value.checkout = SimpleNamespace(git_dir=self.git_dir)
        value.shared_transfer = SimpleNamespace(pair=self.pair(), previous=self.previous, inherited=False)
        value.repeat, value.order, value.proofs = repeat, [], {}
        value._recovery_basis = lambda: {}
        value.preview = lambda: {"status": "unchanged"}

        def guard():
            for directory in (self.common, self.git_dir):
                with self.assertRaisesRegex(self.state.Refusal, "in progress"):
                    with self.state.writer(directory):
                        pass
        value._guard = guard
        return value

    def test_known_cross_device_staging_holds_before_local_intent(self):
        value = self.transition_call()
        before = self.snapshot()
        native_lstat = Path.lstat

        def other_device(path, *args, **kwargs):
            info = native_lstat(path, *args, **kwargs)
            if path == self.local.path.parent:
                return SimpleNamespace(st_dev=info.st_dev + 1, st_ino=info.st_ino,
                                       st_mode=info.st_mode, st_uid=info.st_uid)
            return info

        # Only mount identity is simulated. Do not let the existing directory
        # identity check turn this into an unrelated stale-journal refusal.
        with patch.object(Path, "lstat", other_device), \
                patch.object(self.local, "check_current"), \
                patch.object(self.local, "save", side_effect=AssertionError("Local intent was reached")) as save:
            with self.assertRaisesRegex(self.state.Refusal, "same filesystem"):
                value.change("apply", value.plan_id, coordinated=True)
            save.assert_not_called()
        self.assertIsNone(self.local.release_change)
        self.assertEqual(self.snapshot(), before)

    def test_unchanged_transition_requires_no_staging_or_intent(self):
        value = self.transition_call(repeat=True)
        before = self.snapshot()
        with patch.object(self.local, "save", side_effect=AssertionError("Unexpected intent")) as save, \
                patch.object(value.shared_transfer.pair, "check_staging", create=True,
                             side_effect=AssertionError("Unexpected staging requirement")) as staging:
            self.assertEqual(value.change("apply", value.plan_id, coordinated=True), {"status": "unchanged"})
            save.assert_not_called()
            staging.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def crash_at_replacement(self, *, after):
        receive, send = os.pipe()
        child = os.fork()
        if child == 0:
            os.close(receive)
            native_replace = os.replace

            def cut(source, destination, *args, **kwargs):
                if Path(destination) == self.pair_path:
                    os.write(send, os.fsencode(source))
                    if after:
                        native_replace(source, destination, *args, **kwargs)
                    os._exit(73)
                return native_replace(source, destination, *args, **kwargs)

            try:
                os.replace = cut
                self.write_membership()
            except BaseException as error:
                os.write(send, ("ERROR " + repr(error)).encode())
            os._exit(74)
        os.close(send)
        with os.fdopen(receive, "rb") as stream:
            source = stream.read()
        _, status = os.waitpid(child, 0)
        self.assertEqual(os.waitstatus_to_exitcode(status), 73, source)
        return Path(os.fsdecode(source))

    def test_exit_before_replacement_keeps_neighbor_readable_and_local_residue(self):
        self.prepare()
        original = self.file_snapshot(self.pair_path)
        source = self.crash_at_replacement(after=False)
        self.assert_neighbor()
        self.assertEqual(self.file_snapshot(self.pair_path), original)
        self.assertEqual(source.parent, self.local.path.parent)
        self.assertTrue(source.name.startswith(".adopt-"))
        self.assertFalse(list(self.pair_path.parent.glob(".adopt-*")))
        residue = self.file_snapshot(source)
        with self.assertRaisesRegex(self.state.Refusal, "staging name"):
            self.state.Journal(self.root, self.git_dir, recover_release=True)
        self.assertEqual(self.file_snapshot(source), residue)
        self.assertIn("release_change", json.loads(self.local.path.read_bytes()))

    def test_exit_after_replacement_preserves_neighbor_and_repeat_does_not_publish(self):
        expected = self.prepare()
        source = self.crash_at_replacement(after=True)
        self.assertEqual(source.parent, self.local.path.parent)
        self.assertFalse(source.exists())
        pair = self.assert_neighbor()
        self.assertEqual(pair.members, {**self.neighbor_binding, **expected})
        original = self.file_snapshot(self.pair_path)
        with self.assertRaisesRegex(self.state.Refusal, "Release change pending"):
            self.state.Journal(self.root, self.git_dir)
        with patch.object(os, "replace", side_effect=AssertionError("Repeated publication")):
            self.write_membership()
        self.assertEqual(self.file_snapshot(self.pair_path), original)
        self.local.release_change = None
        self.local.save()
        self.assertTrue(self.assert_neighbor().selected(self.state.Journal(self.root, self.git_dir)))

    def test_replacement_changes_only_membership_and_syncs_both_directories(self):
        expected = self.prepare()
        original = json.loads(self.pair_path.read_bytes())
        before_mode = self.pair_path.stat().st_mode
        published, synced = [], []
        native_replace, native_fsync = os.replace, os.fsync

        def replace_file(source, destination, *args, **kwargs):
            published.append((Path(source), Path(destination)))
            return native_replace(source, destination, *args, **kwargs)

        def sync(fd):
            info = os.fstat(fd)
            synced.append((info.st_dev, info.st_ino))
            return native_fsync(fd)

        with patch.object(os, "replace", replace_file), patch.object(os, "fsync", sync):
            self.write_membership()
        self.assertEqual(len(published), 1)
        self.assertEqual(published[0][0].parent, self.local.path.parent)
        self.assertEqual(published[0][1], self.pair_path)
        for directory in (self.local.path.parent, self.pair_path.parent):
            info = directory.stat()
            self.assertIn((info.st_dev, info.st_ino), synced)
        changed = json.loads(self.pair_path.read_bytes())
        for event in self.state.EVENTS:
            self.assertEqual(changed["items"][event]["dependencies"], {**self.neighbor_binding, **expected})
            changed["items"][event]["dependencies"] = original["items"][event]["dependencies"]
        changed.pop("sha256")
        original.pop("sha256")
        self.assertEqual(changed, original)
        self.assertEqual(self.pair_path.stat().st_mode, before_mode)
        self.assertEqual(self.pair_path.stat().st_nlink, 1)
        self.assertFalse(list(self.local.path.parent.glob(".adopt-*")))
        self.assertFalse(list(self.pair_path.parent.glob(".adopt-*")))
        self.assert_neighbor()
        before = self.snapshot()
        with patch.object(os, "replace", side_effect=AssertionError("Repeated publication")):
            self.write_membership()
        self.assertEqual(self.snapshot(), before)

    def test_unknown_preparation_in_either_directory_is_preserved(self):
        self.prepare()
        for directory in (self.local.path.parent, self.pair_path.parent):
            with self.subTest(directory=directory.name):
                pair = self.pair()
                foreign = directory / ".adopt-unrelated"
                foreign.write_bytes(b"Unconfirmed preparation from another operation\n")
                foreign.chmod(0o600)
                before = self.snapshot()
                with self.assertRaises(self.state.Refusal):
                    self.write_membership(pair)
                self.assertEqual(self.snapshot(), before)
                foreign.unlink()  # This test created and retained this exact file.
        self.assert_neighbor()

    def test_replace_error_keeps_local_preparation_and_original_common_record(self):
        import errno

        self.prepare()
        original = self.file_snapshot(self.pair_path)
        native_replace = os.replace
        attempts = []

        def cross_device(source, destination, *args, **kwargs):
            if Path(destination) == self.pair_path:
                attempts.append(Path(source))
                raise OSError(errno.EXDEV, "Mount rejected replacement")
            return native_replace(source, destination, *args, **kwargs)

        with patch.object(os, "replace", cross_device), self.assertRaises(self.state.Refusal):
            self.write_membership()
        self.assertEqual(len(attempts), 1)
        source = attempts[0]
        self.assertEqual(source.parent, self.local.path.parent)
        self.assertTrue(source.is_file())
        self.assertEqual(self.file_snapshot(self.pair_path), original)
        self.assert_neighbor()
        before = self.snapshot()
        with self.assertRaisesRegex(self.state.Refusal, "staging name"):
            self.state.Journal(self.root, self.git_dir, recover_release=True)
        self.assertEqual(self.snapshot(), before)


class _Recipients(unittest.TestCase):
    earlier = False

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "recipient"
        self.root.mkdir()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("GIT_", "GRAPHVON_", "PYTHON"))}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, HOME=str(self.base))
        self.env["CODEX_HOME"] = str(self.base / "client")
        self.python, self.bundle, self.site = {}, {}, {}
        for version, (wheel, files) in self.kits.items():
            folder = self.bundle[version] = self.base / version
            for name, data in files.items():
                path = folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                path.chmod(build.mode(name))
            prefix = self.base / ("env " + version)
            venv.EnvBuilder(symlinks=True, with_pip=False).create(prefix)
            python = self.python[version] = prefix / "bin/python"
            self.run_process(["uv", "pip", "install", "--offline", "--no-config", "--no-deps",
                              "--link-mode", "copy", "--python", python, folder / wheel])
            site = self.site[version] = Path(self.run_process([
                python, "-I", "-B", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))",
            ]).stdout.strip())
            shutil.copytree(Path(yaml.__file__).parent, site / "yaml", ignore=shutil.ignore_patterns("__pycache__"))
            info = next(p for p in metadata.files("PyYAML")
                        if p.name == "METADATA" and p.parent.name.endswith(".dist-info"))
            shutil.copytree(info.locate().parent, site / info.parent.name)
        self.profile = self.base / "selection.json"
        self.state = self.root / ".git/graphvon/adoption/state.json"
        self.decision = self.root / "forms/decision.md"
        self.guide = self.root / "forms/guide.md"
        self.task = self.root / "forms/task.md"
        self.skill = self.root / "skills/adopt.md"
        self.client_settings = None
        self.shared_python = None

    def run_process(self, command, *, status=0, cwd=None):
        result = subprocess.run(command, cwd=cwd or self.root, env=self.env, text=True,
                                capture_output=True, timeout=getattr(self, "command_timeout", 90))
        self.assertEqual(result.returncode, status, result.stderr + result.stdout)
        return result

    def adopt(self, version, *args, cwd=None, status=0):
        if self.client_settings:
            args = (*args, "--codex-settings", self.client_settings)
        result = self.run_process([self.python[version], "-I", "-B", "-m", "graphvon.adopt", *args,
                                   "--profile", self.profile, "--bundle", self.bundle[version]],
                                  cwd=cwd, status=status)
        return json.loads(result.stderr if status == 2 else result.stdout)

    def install(self, *, git=False, cwd=None, partial=False, documents=()):
        root = cwd or self.root
        self.run_process(["git", "init", "-q", "--template="], cwd=root)
        (root / "practice.toml").write_text(METHOD)
        (root / "decisions.md").write_text("Require a reason.\n")
        selection = {
            "version": 1, "method": "practice.toml", "decisions": "decisions.md",
            "templates": {"task": "forms/task.md"}, "skills": {"graphvon-adopt": "skills/adopt.md"},
            "handlers": dict.fromkeys(("pre-commit", "commit-msg")) if git else {}, "codex": False,
            "message": {"subject_required": True, "required_sections": ["Why"]},
            "documents": list(documents),
        }
        if not git:
            selection["templates"].update(decision="forms/decision.md", guide="forms/guide.md")
        if partial:
            selection["templates"]["site"] = "forms/site.md"
        if not self.profile.exists():
            self.profile.write_text(json.dumps(selection))
        preview = self.adopt(OLD, "plan", cwd=root)
        keys = [key for key in preview["items"] if key != "template:site"]
        only = [arg for key in keys for arg in ("--only", key)]
        self.adopt(OLD, "apply", "--plan", preview["plan_id"], "--coordinated", *only, cwd=root)
        (root / "forms/task.md").write_text("Local task form\n")
        (root / "forms/task.md").chmod(0o600)
        (root / "skills/adopt.md").write_text("Local skill\n")

    def switch(self, operation="preview", *args, reverse=False, script=None, status=0, cwd=None):
        before, after = (NEW, OLD) if reverse and not self.earlier else (OLD, NEW)
        if reverse and self.earlier:
            args = ("--reverse", *args)
        if self.client_settings:
            args = (*args, "--codex-settings", self.client_settings)
        entry = ["-c", script] if script else ["-m", "graphvon.transition"]
        if self.shared_python:
            args = (*args, "--shared-python", self.shared_python)
        result = self.run_process([
            self.python[after], "-I", "-B", *entry, operation, "--profile", self.profile,
            "--from-python", self.python[before], "--from-bundle", self.bundle[before],
            "--bundle", self.bundle[after], *args,
        ], cwd=cwd, status=status)
        if status == 73:
            return
        self.assertNotIn(str(self.base), result.stderr + result.stdout)
        return json.loads(result.stderr if status == 2 else result.stdout)

    def approve(self, preview, **options):
        return self.switch(preview["operation"], "--coordinated", "--plan", preview["plan_id"], **options)

    def select_materials(self, **selection):
        self.run_process(["git", "init", "-q", "--template="])
        self.profile.write_text(json.dumps({"version": 1, "handlers": {}, "codex": False,
                                            "templates": {}, "skills": {}, **selection}))
        plan = self.adopt(OLD, "plan")
        self.adopt(OLD, "apply", "--plan", plan["plan_id"])

    def snapshot(self):
        return {path: observed(path) for path in [self.profile, *self.root.rglob("*")] if path.is_file()}

    def select_project_method(self):
        method = self.root / "practice.toml"
        method.write_text(METHOD + """
[practices.explain]
requirement = "local"
source = "team"
decision = "selected"
view = "Project decisions"
consumer = "Contributor"
owner = "Project"
mechanism = "review"
version = "1"
mode = "manual"
check = "Read the reason for the decision."
""")
        method.chmod(0o600)
        source = self.root / "rules.md"
        source.write_text("Explain each decision.\n")
        (self.root / "decisions.md").write_text("Record the reason in the review.\n")
        binding = {"path": source.name, "revision": "3", "sha256": build.sha256(source.read_bytes())}
        self.select_materials(method=method.name, decisions="decisions.md", sources={"team": binding})
        return source

    def interrupt_after_intent(self, preview):
        script = """
import os, sys
from graphvon import transition
save = transition.Journal.save
def stop(self, **kwargs):
    save(self, **kwargs)
    if self.release_change is not None:
        os._exit(73)
transition.Journal.save = stop
sys.exit(transition.main())
"""
        self.approve(preview, script=script, status=73)

    def check_project_method_transfer(self):
        source = self.select_project_method()
        original = json.loads(self.state.read_bytes())
        self.assertEqual(original["version"], 2)
        self.assertEqual(set(original["items"]), {"method"})
        initial = self.adopt(OLD, "verify")
        self.assertEqual(initial["method"]["decisions"]["local"]["selected"], "explain")
        self.assertTrue(initial["method"]["sources"]["team"]["observed"])
        before = self.snapshot()
        for reverse, version in ((False, NEW), (True, OLD)):
            report = self.switch("compare", reverse=reverse)
            self.assertEqual(report["notice"], "no recorded notice dependency")
            self.assertEqual(report["method"]["decisions"]["local"]["selected"], "explain")
            self.assertEqual(set(report["items"]), {"method"})
            plan = self.switch(reverse=reverse)
            self.assertEqual(plan["status"], "ready")
            self.assertEqual(plan["method"], initial["method"])
            self.assertEqual(plan["records"], initial["records"])
            self.assertNotIn("Graphvon notice", plan["retained"])
            effect, = plan["effects"]
            self.assertEqual((effect["item"], effect["action"], effect["requires"]),
                             ("method", "retain project", []))
            self.assertEqual((effect["owner"], effect["next_owner"]), ("project", "project"))
            self.assertEqual(effect["proposed"], effect["local"])
            self.assertEqual(self.snapshot(), before)

            if not reverse:
                self.interrupt_after_intent(plan)
                pending = json.loads(self.state.read_bytes())
                self.assertEqual(pending["items"], original["items"])
                self.assertEqual(pending["release_change"]["plan"], plan["plan_id"])
                self.assertEqual(pending["release_change"]["files"], {})
                saved = observed(self.state)
                self.adopt(OLD, "plan", status=2)
                self.approve(plan, status=2)
                self.switch(reverse=True, status=2)
                stale = self.switch()
                contents = source.read_bytes()
                source.write_text("Changed rule.\n")
                changed = self.snapshot()
                self.switch(status=2)
                self.approve(stale, status=2)
                self.assertEqual(self.snapshot(), changed)
                source.write_bytes(contents)
                self.approve(stale, status=2)
                self.assertEqual(observed(self.state), saved)
                before[source] = observed(source)
                plan = self.switch()
                self.assertEqual(plan["operation"], "resume")
                self.assertNotEqual(plan["plan_id"], stale["plan_id"])

            self.assertEqual(self.approve(plan, reverse=reverse)["status"], "done")
            current = self.adopt(version, "verify")
            self.assertEqual(current["status"], "prepared")
            self.assertEqual(current["method"], initial["method"])
            self.assertEqual(current["records"], initial["records"])
            self.assertEqual(current["items"]["method"]["removal"], "retain project content")
            expected = original["items"]["method"] | {
                "version": report["to"]["version"], "revision": report["to"]["revision"],
                "release": report["to"]["manifest"], "supplied": report["items"]["method"]["offered"],
            }
            self.assertEqual(json.loads(self.state.read_bytes())["items"], {"method": expected})
            before[self.state] = observed(self.state)
            repeat = self.switch(reverse=reverse)
            self.assertEqual(self.approve(repeat, reverse=reverse)["status"], "unchanged")
            self.assertEqual(self.snapshot(), before)
        self.assertEqual(json.loads(self.state.read_bytes()), original)

    def check_competing_distribution(self, version, name, *, reverse=False):
        plan = self.switch(reverse=reverse)
        paths = (self.state, self.guide, self.decision, self.task, self.skill)
        before = [observed(path) for path in paths]
        duplicate = self.site[version] / name
        duplicate.mkdir()
        record = duplicate / ("PKG-INFO" if name.endswith(".egg-info") else "METADATA")
        record.write_text("Metadata-Version: 2.1\nName: Graphvon\nVersion: 0.1.0\n")
        conflict = observed(record)
        for result in (self.switch(reverse=reverse, status=2),
                       self.approve(plan, reverse=reverse, status=2)):
            self.assertEqual(result["status"], "held")
            self.assertIn("exactly one Graphvon distribution", result["reason"])
        self.assertEqual([observed(path) for path in paths], before)
        self.assertEqual(observed(record), conflict)
        record.unlink()
        duplicate.rmdir()


class TransitionTests(_Recipients):
    @classmethod
    def setUpClass(cls):
        cls.kits = {OLD: kit(OLD, "a"), NEW: kit(NEW, "b")}

    def test_project_method_switch_resume_repeat_and_return(self):
        other = self.base / ".local/share/graphvon/releases" / build.sha256(b"other checkout")
        choice = other.with_suffix(".versions") / "choice.json"
        choice.parent.mkdir(parents=True)
        receipt = other.with_suffix(".switch")
        choice.write_text("Unresolved choice\n")
        receipt.write_text("Unresolved receipt\n")
        saved = observed(choice), observed(receipt)
        self.check_project_method_transfer()
        self.assertEqual((observed(choice), observed(receipt)), saved)

    def check_refusal(self, plan=None):
        before = self.snapshot()
        result = self.switch(status=2)
        self.assertEqual(result["status"], "held")
        if plan:
            self.approve(plan, status=2)
        self.assertEqual(self.snapshot(), before)
        return result["reason"]

    def write_journal(self, data):
        data.pop("sha256", None)
        encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        data["sha256"] = hashlib.sha256(encoded.encode()).hexdigest()
        self.state.write_text(json.dumps(data))

    def test_notice_or_binding_lost_from_supplied_selection(self):
        self.install()
        plan = self.switch()
        self.assertIn("Graphvon notice", plan["retained"])
        notice = self.root / ".graphvon/GRAPHVON-LICENSE"
        notice.unlink()
        self.check_refusal(plan)
        notice.write_bytes((self.bundle[OLD] / "LICENSE").read_bytes())
        data = json.loads(self.state.read_bytes())
        del data["items"]["license"]
        self.write_journal(data)
        self.assertIn("notice", self.switch("compare", status=2)["reason"])
        self.assertIn("notice", self.check_refusal(plan))

    def test_project_method_requires_consistent_origin_and_no_notice_dependency(self):
        self.select_project_method()
        plan = self.switch()
        data = json.loads(self.state.read_bytes())
        method = data["items"]["method"]
        for change in ({"owner": "graphvon", "prior": None, "prepared": "a" * 64, "published": "b" * 64},
                       {"dependencies": method["dependencies"] | {"license": "a" * 64}},
                       {"supplied": method["installed"]}, {"prepared": "b" * 64},
                       {"published": "c" * 64}, {"prior_stamp": "d" * 64}):
            with self.subTest(change=change):
                data["items"]["method"] = method | change
                self.write_journal(data)
                self.check_refusal(plan)

    def test_matching_offer_cannot_change_project_source_evidence(self):
        method = self.root / "practice.toml"
        method.write_bytes((self.bundle[NEW] / BASE).read_bytes())
        method.chmod(0o644)
        self.select_materials(method=method.name)
        report = self.switch("compare")
        self.assertEqual(report["items"]["method"]["owner"], "project")
        self.assertEqual(report["items"]["method"]["current"], report["items"]["method"]["offered"])
        self.assertFalse(report["method"]["sources"]["delivery"]["observed"])
        self.assertIn("source evidence", self.check_refusal())

    def test_notice_used_as_an_input_is_still_a_dependency(self):
        notice = self.root / ".graphvon/GRAPHVON-LICENSE"
        notice.parent.mkdir()
        notice.write_bytes((self.bundle[OLD] / "LICENSE").read_bytes())
        (self.root / "practice.toml").write_text(METHOD)
        self.select_materials(method="practice.toml", startup=str(notice.relative_to(self.root)))
        self.assertEqual(set(json.loads(self.state.read_bytes())["items"]), {"method"})
        self.assertIn("notice", self.check_refusal())

    def test_project_method_refuses_extra_choices_and_active_consumers(self):
        self.select_project_method()
        plan = self.switch()
        profile = json.loads(self.profile.read_bytes())
        for extra in ({"templates": {"task": "forms/task.md"}}, {"skills": {"graphvon-adopt": "guide.md"}},
                      {"handlers": {"pre-commit": None, "commit-msg": None}}):
            self.profile.write_text(json.dumps(profile | extra))
            self.check_refusal(plan)
        self.profile.write_text(json.dumps(profile))
        for path in (self.root / ".git/hooks/pre-commit", self.root / ".codex/hooks.json",
                     self.state.with_name("profile.json"), self.root / ".git/graphvon-shared/pair/state.json"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("Independent control\n")
            self.check_refusal()
            path.unlink()
        self.env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.fsmonitor", GIT_CONFIG_VALUE_0="/bin/false")
        self.assertIn("core.fsmonitor", self.check_refusal())

    def test_private_installation_appearing_after_preview_blocks_intent(self):
        self.select_project_method()
        plan = self.switch()
        before = self.snapshot()
        releases = self.base / ".local/share/graphvon/releases"
        releases.mkdir(parents=True)
        script = """
import sys
from contextlib import contextmanager
from pathlib import Path
from graphvon import transition
from graphvon.obtain import _scope
writer = transition.writer
@contextmanager
def occupy(directory):
    with writer(directory) as fd:
        checkout = transition.Checkout.discover(Path.cwd())
        home = Path.home() / ".local/share/graphvon/releases" / _scope(checkout)
        path = home.with_suffix({suffix!r})
        if path.suffix == ".switch":
            path.touch()
        else:
            path.mkdir()
        yield fd
transition.writer = occupy
sys.exit(transition.main())
"""
        for suffix, reason, name in (("", "private installation", "pin.json"),
                                     (".versions", "alternate release directory", "choice.json"),
                                     (".switch", "switch receipt", None)):
            with self.subTest(suffix=suffix):
                result = self.approve(plan, script=script.format(suffix=suffix), status=2)
                self.assertIn(reason, result["reason"])
                self.assertEqual(self.snapshot(), before)
                path, = releases.iterdir()
                self.assertEqual(path.suffix, suffix)
                self.assertEqual(self.check_refusal(), result["reason"])
                if name:
                    self.assertEqual(list(path.iterdir()), [])
                else:
                    self.assertEqual(path.read_bytes(), b"")

                record = path / name if name else path
                record.write_text("Unresolved selection\n")
                saved = observed(record)
                self.assertIn(reason, self.check_refusal(plan))
                self.assertEqual(observed(record), saved)
                record.unlink()
                if name:
                    path.rmdir()
                path.symlink_to("missing")
                self.assertIn(reason, self.check_refusal())
                self.assertEqual(path.readlink(), Path("missing"))
                path.unlink()

    def test_compare_refuses_monitor_before_reading_the_index(self):
        self.select_materials(templates={"task": "forms/task.md"})
        self.run_process(["git", "add", "--", "forms/task.md"])
        before = self.snapshot()
        ordinary = self.switch("compare")
        self.assertTrue(ordinary["items"]["template:task"]["tracked"])

        # Establish that a successful read really invokes this harmless
        # monitor. Keep traces outside the checkout and config process-local.
        control = self.base / "control.trace"
        self.env.update(GIT_TRACE=str(control), GIT_CONFIG_COUNT="1",
                        GIT_CONFIG_KEY_0="core.fsmonitor", GIT_CONFIG_VALUE_0="/bin/false")
        self.run_process(["git", "--no-optional-locks", "--literal-pathspecs", "ls-files",
                          "-z", "--", "forms/task.md"])
        self.assertIn("/bin/false", control.read_text())

        trace = self.base / "compare.trace"
        self.env["GIT_TRACE"] = str(trace)
        held = self.switch("compare", status=2)
        self.assertIn("core.fsmonitor", held["reason"])
        self.assertNotIn("/bin/false", json.dumps(held))
        calls = trace.read_text()
        self.assertIn("core.fsmonitor", calls)
        self.assertNotIn("ls-files", calls)
        self.assertNotIn("/bin/false", calls)

        # The effective disabled value takes precedence over the earlier path.
        self.env.update(GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_1="core.fsmonitor", GIT_CONFIG_VALUE_1="off")
        self.assertEqual(self.switch("compare"), ordinary)
        self.assertIn("ls-files", trace.read_text())
        self.assertNotIn("/bin/false", trace.read_text())
        self.assertEqual(self.snapshot(), before)

    def test_compare_original_starter_before_transfer_eligibility(self):
        self.select_materials(templates={"task": "forms/task.md"}, skills={"graphvon-adopt": "skills/adopt.md"})
        before = self.snapshot()
        self.assertEqual(self.switch()["status"], "ready")
        report = self.switch("compare")
        self.assertEqual(report["status"], "compared")
        self.assertFalse({"operation", "effects", "plan_id", "removal_id"} & report.keys())
        self.assertEqual((report["from"]["revision"], report["to"]["revision"]), ("a" * 40, "b" * 40))
        method = report["method"]
        self.assertEqual(set(method["requirements"]), {"delivery"})
        self.assertEqual(set(method["practices"]), {"handoff"})
        rule = method["requirements"]["delivery"]
        self.assertEqual(rule["supplier_changes"], ["condition", "revision", "source"])
        self.assertEqual(rule["project_changes"], [])
        self.assertEqual(rule["original"], rule["current"])
        self.assertEqual(rule["current"], {"source": "starter", "revision": "1"})
        self.assertEqual(rule["offered"], {"source": "delivery", "revision": "2"})
        self.assertEqual(method["practices"]["handoff"]["offered"]["decision"], "proposed")
        self.assertEqual(method["sources"], {"starter": {"revision": "1", "observed": True}})
        self.assertEqual(len(method["decisions"]), 7)
        for decision in method["decisions"].values():
            self.assertIsNone(decision["selected"])
            self.assertNotIn("source-unknown", decision["holds"])
        for key in ("template:task", "skill:graphvon-adopt"):
            item = report["items"][key]
            self.assertTrue(item["supplier_changed"])
            self.assertEqual((item["owner"], item["observed"]), ("graphvon", "installed"))
            self.assertEqual(item["current"], item["original"])
            self.assertNotEqual(item["current"], item["offered"])
        self.assertIn("skill:graphvon-adopt", report["items"]["method"]["consumers"])
        self.assertIn("template:task", report["items"]["license"]["consumers"])
        for option in (("--coordinated",), ("--plan", "0" * 64)):
            self.switch("compare", *option, status=2)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.adopt(OLD, "verify")["status"], "prepared")

    def test_compare_project_decision_and_input_without_managed_notice(self):
        decision = self.root / "review.md"
        decision.write_text("Private review notes")
        method = self.root / "practice.toml"
        method.write_bytes((self.bundle[OLD] / BASE).read_bytes() + b"""
[sources.team]
owner = "Private team"
revision = "3"
[practices.review]
requirement = "delivery"
decision = "selected"
source = "team"
view = "Private view"
consumer = "Private consumer"
owner = "Private team"
mechanism = "review"
version = "3"
mode = "manual"
check = "Private instructions"
""")
        binding = {"path": decision.name, "revision": "3", "sha256": build.sha256(decision.read_bytes())}
        self.select_materials(method=method.name, decisions=decision.name, sources={"team": binding},
                              templates={"task": decision.name})
        before = self.snapshot()
        report = self.switch("compare")
        self.assertNotIn("Private", json.dumps(report))
        self.assertEqual(report["notice"], "no recorded notice dependency")
        self.assertNotIn("license", report["items"])
        item = report["items"]["template:task"]
        self.assertEqual((item["target"], item["owner"], item["observed"]), ("review.md", "project", "installed"))
        self.assertEqual(item["method_inputs"], "decisions, sources.team.path")
        self.assertIn("method", item["consumers"])
        current = report["method"]
        self.assertEqual(current["decisions"]["delivery"]["selected"], "review")
        self.assertEqual(current["sources"]["team"], {"revision": "3", "observed": True})
        self.assertFalse(current["sources"]["starter"]["observed"])
        review = current["practices"]["review"]
        self.assertEqual(review["project_changes"], ["added"])
        self.assertEqual(review["supplier_changes"], [])
        self.assertIsNone(review["offered"])
        self.assertEqual(review["current"]["decision"], "selected")
        self.switch(status=2)
        self.assertEqual(self.snapshot(), before)
        decision.write_text("Private revised decision")
        held = self.switch("compare", status=2)
        self.assertIn("sources.team.path", held["reason"])
        self.assertNotIn("Private", json.dumps(held))
        decision.unlink()
        self.assertIn("sources.team.path", self.switch("compare", status=2)["reason"])
        selection = json.loads(self.profile.read_bytes())
        selection["sources"] = {"Private unknown key": binding}
        self.profile.write_text(json.dumps(selection))
        held = self.switch("compare", status=2)
        self.assertIn("absent from the current method", held["reason"])
        self.assertNotIn("Private", json.dumps(held))

    def test_compare_local_edit_and_identical_replacement_preserves_git_bindings(self):
        self.install(git=True)
        other = self.skill.with_suffix(".copy")
        shutil.copy(self.bundle[OLD] / ".agents/skills/graphvon-adopt/SKILL.md", other)
        other.replace(self.skill)
        before = self.snapshot()
        report = self.switch("compare")
        self.assertNotIn("Local task form", json.dumps(report))
        edited = report["items"]["template:task"]
        self.assertEqual((edited["recorded_owner"], edited["observed"]), ("graphvon", "local change"))
        self.assertEqual(edited["consumers"], ["profile"])
        replaced = report["items"]["skill:graphvon-adopt"]
        self.assertEqual(replaced["current"], replaced["installed"])
        self.assertEqual(replaced["observed"], "unconfirmed ownership")
        self.assertEqual(replaced["owner"], "unresolved")
        self.assertEqual(replaced["recorded_owner"], "graphvon")
        self.switch("apply", "--coordinated", "--plan", report["to"]["manifest"], status=2)
        self.assertEqual(self.snapshot(), before)
        self.switch(status=2)

    def test_compare_refuses_missing_unsafe_and_changing_inputs(self):
        self.select_materials(templates={"task": "forms/task.md"})
        notice = self.root / ".graphvon/GRAPHVON-LICENSE"
        original = self.task.read_bytes()
        script = """
import sys
from pathlib import Path
from graphvon import transition
snapshot = transition._comparison_snapshot
def disturb(*args, **kwargs):
    result = snapshot(*args, **kwargs)
    Path("forms/task.md").write_text("Private intervening change")
    return result
transition._comparison_snapshot = disturb
sys.exit(transition.main())
"""
        journal = observed(self.state)
        self.assertIn("changed", self.switch("compare", script=script, status=2)["reason"])
        self.assertEqual(self.task.read_text(), "Private intervening change")
        self.task.unlink()
        self.task.symlink_to(self.bundle[OLD] / "templates/task.md")
        self.switch("compare", status=2)
        self.task.unlink()
        self.task.write_bytes(original)
        for path in (notice, self.state, self.bundle[NEW] / BASE):
            saved = self.base / "saved"
            path.rename(saved)
            result = self.switch("compare", status=2)
            if path == notice:
                self.assertIn("notice", result["reason"])
            self.assertFalse(path.exists())
            saved.rename(path)
        self.assertEqual(self.state.read_bytes(), journal[-1])

    def test_competing_distributions_hold_both_environments_until_restored(self):
        self.install()
        self.check_competing_distribution(OLD, "graphvon-0.1.0.dist-info")
        self.check_competing_distribution(NEW, "GraphVon.egg-info")
        self.assertEqual(self.approve(self.switch())["status"], "done")
        self.check_competing_distribution(NEW, "GRAPHVON-0.1.0.DIST-INFO", reverse=True)
        self.assertEqual(self.approve(self.switch(reverse=True), reverse=True)["status"], "done")
        self.assertEqual(self.adopt(OLD, "verify")["status"], "prepared")
        self.check_competing_distribution(OLD, "graphvon.dist-info", reverse=True)
        self.assertEqual(self.switch(reverse=True)["status"], "unchanged")

    def test_distribution_added_after_cached_lookup_holds_before_intent(self):
        self.install()
        before = observed(self.state), observed(self.guide)
        script = r"""
import os, sys
from graphvon import transition
change = transition.Transition.change
def compete(self, *args, **kwargs):
    site = self.source.runtime.package.parent
    saved = site.stat()
    other = site / "graphvon-0.1.0.dist-info"
    other.mkdir()
    (other / "METADATA").write_text("Name: graphvon\nVersion: 0.1.0\n")
    os.utime(site, ns=(saved.st_atime_ns, saved.st_mtime_ns))
    return change(self, *args, **kwargs)
transition.Transition.change = compete
sys.exit(transition.main())
"""
        result = self.approve(self.switch(), script=script, status=2)
        self.assertIn("exactly one Graphvon distribution", result["reason"])
        self.assertEqual((observed(self.state), observed(self.guide)), before)

    def test_journal_and_private_hooks_are_bound_even_without_handlers(self):
        self.install()
        hooks = self.root / ".git/hooks"
        hooks.mkdir(exist_ok=True)
        before = observed(self.state)
        plan = self.switch()
        hooks.rename(self.base / "original-hooks")
        hooks.mkdir()
        self.approve(plan, status=2)
        self.assertEqual(observed(self.state), before)
        plan = self.switch()
        copy = self.state.with_suffix(".copy")
        shutil.copy(self.state, copy)
        copy.replace(self.state)
        replaced = observed(self.state)
        self.approve(plan, status=2)
        self.assertEqual(observed(self.state), replaced)
        self.approve(self.switch())
        self.assertEqual(self.adopt(NEW, "verify")["status"], "prepared")

    def test_recheck_between_raw_and_projected_journal_reads(self):
        self.install()
        plan = self.switch()
        before = self.state.read_bytes()
        script = """
from pathlib import Path
import shutil, sys
from graphvon import transition
read = transition._Projection._read_journal
def replace(self):
    state = Path(".git/graphvon/adoption/state.json")
    other = state.with_suffix(".replacement")
    shutil.copy(state, other)
    other.replace(state)
    return read(self)
transition._Projection._read_journal = replace
sys.exit(transition.main())
"""
        result = self.approve(plan, script=script, status=2)
        self.assertIn("recovery record changed", result["reason"])
        self.assertEqual(before, self.state.read_bytes())
        self.assertIn(OLD, self.guide.read_text())

    def interrupt(self, after):
        preview = self.switch()
        script = f"""
import os, sys
from graphvon import transition
publish = transition.Transition._publish
def stop(self, item):
    if {after is None}:
        os._exit(73)
    publish(self, item)
    if item.key == {after!r}:
        os._exit(73)
transition.Transition._publish = stop
sys.exit(transition.main())
"""
        self.approve(preview, script=script, status=73)
        self.assertEqual(json.loads(self.state.read_bytes())["release_change"]["plan"], preview["plan_id"])
        self.assertIn("pending", self.adopt(OLD, "plan", status=2)["reason"])
        self.approve(preview, status=2)

    def test_partial_return_repeat_and_independent_consumer(self):
        self.install(partial=True)
        other = self.base / "neighbor"
        other.mkdir()
        self.install(partial=True, cwd=other)
        retained = [self.task, self.skill, self.root / "practice.toml", self.root / "decisions.md",
                    self.root / ".graphvon/GRAPHVON-LICENSE", other / "forms/guide.md",
                    other / ".git/graphvon/adoption/state.json"]
        prior = [observed(p) for p in retained]
        for reverse, version in ((False, NEW), (True, OLD), (False, NEW)):
            plan = self.switch(reverse=reverse)
            self.assertIn("template:task", plan["held"])
            self.assertIn("skill:graphvon-adopt", plan["held"])
            self.assertEqual(self.approve(plan, reverse=reverse)["status"], "done")
            self.assertEqual(self.guide.read_bytes(), (self.bundle[version] / "templates/guide.md").read_bytes())
            self.assertFalse((self.root / "forms/site.md").exists())
            current = self.adopt(version, "verify", status=1)
            self.assertEqual(set(current["gaps"]), {"template:site"})
            self.assertTrue(current["same_release"])
            self.assertEqual(current["items"]["template:task"]["owner"], "project")
            self.assertEqual([observed(p) for p in retained], prior)
            unchanged = [observed(p) for p in (self.state, self.guide, self.decision)]
            self.assertEqual(self.approve(self.switch(reverse=reverse), reverse=reverse)["status"], "unchanged")
            self.assertEqual([observed(p) for p in (self.state, self.guide, self.decision)], unchanged)
            self.assertTrue(self.adopt(OLD, "plan", cwd=other)["same_release"])

    def test_pending_intent_and_identical_replacement_after_publication(self):
        self.install()
        self.interrupt(None)
        self.assertIn(OLD, self.decision.read_text())
        self.interrupt("template:decision")
        completed = observed(self.decision)
        self.assertIn(NEW, self.decision.read_text())
        stale = self.switch()
        replacement = self.guide.with_suffix(".new")
        shutil.copyfile(self.guide, replacement)
        replacement.chmod(self.guide.stat().st_mode & 0o777)
        replacement.replace(self.guide)
        protected = observed(self.guide)
        record = observed(self.state)
        self.approve(stale, status=2)
        self.assertEqual(observed(self.state), record)
        self.assertEqual(observed(self.guide), protected)
        self.assertEqual(observed(self.decision), completed)
        recovery = self.switch()
        self.assertEqual(recovery["operation"], "resume")
        actions = {row["item"]: row["action"] for row in recovery["effects"]}
        self.assertEqual(actions["template:decision"], "confirm")
        self.assertEqual(actions["template:guide"], "retain project")
        guide = next(row for row in recovery["effects"] if row["item"] == "template:guide")
        self.assertEqual((guide["owner"], guide["next_owner"], guide["observed"]),
                         ("graphvon", "project", "unconfirmed ownership"))
        original = json.loads(self.state.read_bytes())["items"]["template:guide"]
        self.assertEqual(guide["local"], original["supplied"])
        self.approve(recovery)
        self.assertEqual(observed(self.decision), completed)
        retained = json.loads(self.state.read_bytes())["items"]["template:guide"]
        self.assertEqual(retained["owner"], "project")
        self.assertIsNone(retained["prepared"])
        self.assertIsNone(retained["published"])
        for reverse in (True, False):
            self.approve(self.switch(reverse=reverse), reverse=reverse)
            self.assertEqual(observed(self.guide), protected)
        current = self.adopt(NEW, "verify")
        self.assertEqual(current["items"]["template:guide"]["removal"], "retain project content")
        self.adopt(NEW, "remove", "--plan", current["removal_id"], "--only", "template:guide")
        self.assertEqual(observed(self.guide), protected)

    def test_pending_identical_copy_requires_existing_explicit_reuse(self):
        self.run_process(["git", "init", "-q", "--template="])
        self.profile.write_text(json.dumps({"version": 1, "handlers": {}, "codex": False, "skills": {}}))
        plan = self.adopt(OLD, "plan")
        self.adopt(OLD, "apply", "--plan", plan["plan_id"])
        self.interrupt(None)
        guide = self.root / ".graphvon/templates/guide.md"
        replacement = guide.with_suffix(".copy")
        shutil.copy(guide, replacement)
        replacement.replace(guide)
        before = self.snapshot()
        self.assertIn("ownership", self.switch(status=2)["reason"])
        self.assertEqual(self.snapshot(), before)

    def test_pending_reuse_cannot_adopt_an_unconfirmed_publication(self):
        self.install()
        original = self.guide.read_bytes()
        self.interrupt("template:guide")
        pending = json.loads(self.state.read_bytes())["release_change"]
        self.assertIn("template:guide", pending["files"])
        replacement = self.guide.with_suffix(".copy")
        replacement.write_bytes(original)
        replacement.chmod(self.guide.stat().st_mode & 0o777)
        replacement.replace(self.guide)
        before = self.snapshot()
        self.assertIn("ownership", self.switch(status=2)["reason"])
        self.assertEqual(self.snapshot(), before)

    def test_approval_requires_live_release_selection_interpreter_and_lock(self):
        self.install()
        original = [observed(p) for p in (self.state, self.guide, self.decision)]
        preview = self.switch()
        self.switch("apply", "--plan", preview["plan_id"], status=2)
        other = self.base / "second"
        other.mkdir()
        self.install(cwd=other)
        self.approve(preview, cwd=other, status=2)
        fd = os.open(self.root / ".git", os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertIn("progress", self.approve(preview, status=2)["reason"])
        finally:
            os.close(fd)
        for path in (self.task, self.root / "decisions.md", self.profile):
            preview = self.switch()
            original_bytes = path.read_bytes()
            path.write_bytes(original_bytes + b"\n")
            self.approve(preview, status=2)
            path.write_bytes(original_bytes)
        preview = self.switch()
        manifest = self.bundle[NEW] / "manifest.json"
        data = json.loads(manifest.read_bytes())
        data["revision"] = "c" * 40
        manifest.write_text(json.dumps(data))
        self.approve(preview, status=2)
        preview = self.switch()
        previous = self.python[OLD]
        substitute = previous.with_name("other")
        substitute.symlink_to(previous.resolve())
        substitute.replace(previous)
        self.approve(preview, status=2)
        preview = self.switch()
        previous.unlink()
        previous.write_text("#!/bin/sh\ntouch invoked\n")
        previous.chmod(0o755)
        self.approve(preview, status=2)
        self.assertFalse((self.root / "invoked").exists())
        self.assertEqual([observed(p) for p in (self.state, self.guide, self.decision)], original)

    def test_missing_inputs_and_ordinary_operations_preserve_original(self):
        self.install()
        original = observed(self.state)
        plan = self.adopt(NEW, "plan")
        for action, key in (("apply", "plan_id"), ("remove", "removal_id")):
            refused = self.adopt(NEW, action, "--plan", plan[key], "--coordinated", status=1)
            self.assertIn("release", refused["blocked"])
        for version in (OLD, NEW):
            for path in (self.site[version] / "graphvon/method.py",
                         self.bundle[version] / "templates/guide.md", self.bundle[version] / "LICENSE"):
                with self.subTest(version=version, file=path.name):
                    preview = self.switch()
                    saved = path.with_suffix(".saved")
                    path.rename(saved)
                    self.approve(preview, status=2)
                    saved.rename(path)
        self.assertEqual(observed(self.state), original)

    def test_legacy_comparison_does_not_create_a_claim(self):
        # A schema fixture exercises the refusal. Historical client checks
        # need the original release and its own installation.
        self.install()
        data = json.loads(self.state.read_bytes())
        data.update(version=1, directories={})
        for entry in data["items"].values():
            for field in ("prior_stamp", "prepared", "published"):
                entry.pop(field)
        self.write_journal(data)
        prior = observed(self.state)
        self.assertTrue(self.adopt(OLD, "plan")["legacy_record"])
        self.assertIn("version 2", self.switch("compare", status=2)["reason"])
        self.assertIn("Version 1", self.switch(status=2)["reason"])
        self.switch("apply", "--plan", "0" * 64, "--coordinated", status=2)
        self.assertEqual(observed(self.state), prior)

    def events(self, version, *, cwd=None):
        message = self.base / "message"
        command = ["git", "hook", "run"]
        checked = self.run_process([*command, "pre-commit"], cwd=cwd)
        self.assertIn("Fixture " + version, checked.stderr)
        message.write_text("Explain the change\n")
        refused = self.run_process([*command, "commit-msg", "--", message], cwd=cwd, status=1)
        self.assertIn("Fixture " + version, refused.stderr)
        self.assertIn("Missing commit section 'Why'", refused.stderr)
        message.write_text("Explain the change\n\nWhy: Keep the decision.\n")
        accepted = self.run_process([*command, "commit-msg", "--", message], cwd=cwd)
        self.assertIn("Fixture " + version, accepted.stderr)

    def bindings(self):
        hooks = self.root / ".git/hooks"
        return [observed(p) for p in (self.state, self.state.with_name("profile.json"),
                                      hooks / "pre-commit", hooks / "commit-msg")]

    def test_project_git_pair_stays_with_its_owners_during_transfer_preview(self):
        self.run_process(["git", "init", "-q", "--template="])
        hooks = self.root / ".git/hooks"
        hooks.mkdir(exist_ok=True)
        handlers = {}
        for event in ("pre-commit", "commit-msg"):
            hook = hooks / event
            hook.write_text("#!/bin/sh\nexit 0\n")
            hook.chmod(0o755)
            handlers[event] = {"sha256": build.sha256(hook.read_bytes())}
        self.select_materials(handlers=handlers)
        reason = self.check_refusal()
        for term in ("project ownership", *handlers, "Keep the handlers", "hook owners", "project maintainer"):
            self.assertIn(term, reason)
        for term in ("shared", "configured", "partial"):
            self.assertNotIn(term, reason)

        self.run_process(["git", "config", "core.hooksPath", ".git/hooks"])
        configured = self.check_refusal()
        self.assertIn("configured", configured)
        self.assertNotIn("project ownership", configured)

    def test_selected_digests_do_not_establish_project_ownership(self):
        self.install(git=True)
        selection = json.loads(self.profile.read_text())
        for event in selection["handlers"]:
            hook = self.root / ".git/hooks" / event
            selection["handlers"][event] = {"sha256": build.sha256(hook.read_bytes())}
        self.profile.write_text(json.dumps(selection))
        reason = self.check_refusal()
        self.assertIn("recorded ownership", reason)
        self.assertNotIn("project ownership", reason)

    def test_both_git_environments_need_live_transitive_dependencies(self):
        self.install(git=True)
        before = self.bindings()
        for version in (OLD, NEW):
            scanner = self.site[version] / "yaml/scanner.py"
            saved = self.base / "scanner.py"
            with self.subTest(version=version):
                plan = self.switch()
                scanner.rename(saved)
                self.assertIn("PyYAML", self.approve(plan, status=2)["reason"])
                self.assertIn("PyYAML", self.switch(status=2)["reason"])
                saved.rename(scanner)
                self.approve(plan, status=2)
                self.assertEqual(self.bindings(), before)

        # Remove the destination dependency in the process that has just
        # imported it. An import from the module cache would still work.
        script = """
import sys
from pathlib import Path
from graphvon import transition
from yaml import scanner
change = transition.Transition.change
def disappear(self, *args, **kwargs):
    Path(scanner.__file__).unlink()
    return change(self, *args, **kwargs)
transition.Transition.change = disappear
sys.exit(transition.main())
"""
        self.assertIn("PyYAML", self.approve(self.switch(), script=script, status=2)["reason"])
        self.assertEqual(self.bindings(), before)

    def test_dependency_lost_after_one_slot_requires_repair_before_resume(self):
        self.install(git=True)
        script = """
import sys
from graphvon import transition
publish = transition.Transition._publish
def disappear(self, item):
    publish(self, item)
    if item.key == "pre-commit":
        scanner = self.source.runtime.package.parent / "yaml/scanner.py"
        scanner.rename(scanner.parent.parent / "scanner.saved")
transition.Transition._publish = disappear
sys.exit(transition.main())
"""
        old = self.bindings()
        self.assertIn("PyYAML", self.approve(self.switch(), script=script, status=2)["reason"])
        pending = self.bindings()
        self.assertNotEqual(pending[2], old[2])
        self.assertEqual(pending[3], old[3])
        self.assertIn("PyYAML", self.switch(status=2)["reason"])
        self.assertEqual(self.bindings(), pending)
        (self.site[OLD] / "scanner.saved").rename(self.site[OLD] / "yaml/scanner.py")
        resume = self.switch()
        self.assertEqual(resume["operation"], "resume")
        self.approve(resume)
        self.assertEqual(self.bindings()[2], pending[2])
        self.approve(self.switch(reverse=True), reverse=True)
        self.assertEqual(self.adopt(OLD, "verify")["status"], "prepared")

    def test_invalid_effective_inputs_hold_before_intent(self):
        self.install(git=True)
        before = self.bindings()
        plan = self.switch()
        valid = self.task.read_bytes()
        self.task.write_bytes(b"")
        self.assertIn("templates", self.switch(status=2)["reason"])
        self.approve(plan, status=2)
        self.assertEqual(self.bindings(), before)
        self.task.write_bytes(valid)
        plan = self.switch()
        handler = self.root / ".git/hooks/commit-msg"
        copy = self.base / "copy"
        shutil.copy(handler, copy)
        copy.replace(handler)
        replaced = self.bindings()
        self.switch(status=2)
        self.approve(plan, status=2)
        self.assertEqual(self.bindings(), replaced)

    def test_owned_pair_rebinds_real_events_and_neighbor_keeps_working(self):
        other = self.base / "other"
        other.mkdir()
        for root in (self.root, other):
            self.install(git=True, cwd=root)
            self.run_process(["git", "add", "practice.toml", "forms/task.md"], cwd=root)
            self.events(OLD, cwd=root)
        foreign = self.root / ".git/hooks/post-commit"
        foreign.write_text("Independent handler\n")
        retained = observed(foreign)
        self.interrupt("pre-commit")
        self.events(OLD, cwd=other)
        self.run_process(["git", "hook", "run", "pre-commit"], status=1)
        partial = self.bindings()
        stale = self.switch()
        selection = self.profile.read_bytes()
        self.profile.write_bytes(selection + b"\n")
        self.switch(status=2)
        self.profile.write_bytes(selection)
        self.approve(stale, status=2)
        self.assertEqual(self.bindings(), partial)
        self.assertIn("pending", self.adopt(OLD, "plan", status=2)["reason"])
        self.assertNotEqual(self.switch()["plan_id"], stale["plan_id"])
        for reverse, version in ((False, NEW), (True, OLD), (False, NEW)):
            self.approve(self.switch(reverse=reverse), reverse=reverse)
            self.assertEqual(self.adopt(version, "verify")["status"], "prepared")
            self.events(version)
            self.events(OLD, cwd=other)
            self.assertEqual(observed(foreign), retained)
            confirmed = self.bindings()
            repeat = self.approve(self.switch(reverse=reverse), reverse=reverse)
            self.assertEqual(repeat["status"], "unchanged")
            self.assertEqual(self.bindings(), confirmed)
        self.run_process(["git", "config", "core.hooksPath", ".git/hooks"])
        self.assertIn("configured", self.switch(reverse=True, status=2)["reason"])

    def test_recheck_between_effects_keeps_a_late_edit(self):
        self.install()
        script = """
import sys
from pathlib import Path
from graphvon import transition
publish = transition.Transition._publish
def edit(self, item):
    publish(self, item)
    Path("forms/guide.md").write_text("Edited after approval")
transition.Transition._publish = edit
sys.exit(transition.main())
"""
        self.approve(self.switch(), script=script, status=2)
        self.assertIn(NEW, self.decision.read_text())
        self.assertEqual(self.guide.read_text(), "Edited after approval")
        resume = self.switch()
        self.assertEqual(resume["operation"], "resume")
        self.approve(resume)
        self.assertEqual(self.guide.read_text(), "Edited after approval")
        self.assertEqual(self.adopt(NEW, "verify")["status"], "prepared")


def original_kit():
    # Pin the independent archive digest before installing or invoking
    # the original adoption client. Never construct a legacy lookalike.
    data = Path(os.environ["GRAPHVON_TEST_030_ARCHIVE"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != "7ef9caccc9c3114a0ead64c335ccd43cf8c1ef5d5baa5169008c2aa6d2752876":
        raise ValueError("Expected the published 0.3.0 tar.")
    with tarfile.open(fileobj=BytesIO(data), mode="r:") as archive:
        files = {p.name: archive.extractfile(p).read() for p in archive if p.isfile()}
    return json.loads(files["manifest.json"])["wheel"], files


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_030_ARCHIVE"), "Supply the verified 0.3.0 tar")
class EarlierGitTests(_Recipients):
    earlier = True

    @classmethod
    def setUpClass(cls):
        cls.kits = {OLD: original_kit(), NEW: kit(NEW, "b", original_materials=True)}

    def prepare_pair(self):
        self.install(git=True, documents=[{"path": "note.md", "headings": ["Why"]}])
        (self.root / "note.md").write_text("# Why\nKeep the selected checks.\n")
        self.run_process(["git", "add", "practice.toml", "forms/task.md", "note.md"])

    def decisions(self, version):
        message = self.base / "message"
        for valid in (True, False, True):
            (self.root / "note.md").write_text("# Why\nChecked\n" if valid else "Missing heading\n")
            self.run_process(["git", "add", "note.md"])
            message.write_text("Keep the checks\n\nWhy: Verify both events.\n" if valid else "Keep the checks\n")
            for event in ("pre-commit", "commit-msg"):
                args = ["--", message] if event == "commit-msg" else []
                result = self.run_process(["git", "hook", "run", event, *args], status=0 if valid else 1)
                self.assertIn(f"graphvon {event}: " + ("passed" if valid else "blocked"), result.stderr)
                if version == NEW:
                    self.assertIn("Fixture " + NEW, result.stderr)
                self.assertIn(str(self.python[version]), (self.root / ".git/hooks" / event).read_text())

    def test_original_pair_forward_resume_return_and_forward_again(self):
        self.prepare_pair()
        self.assertFalse((self.site[OLD] / "graphvon/transition.py").exists())
        selection = observed(self.profile)
        notice = observed(self.root / ".graphvon/GRAPHVON-LICENSE")
        self.decisions(OLD)
        for reverse, version in ((False, NEW), (True, OLD), (False, NEW)):
            preview = self.switch(reverse=reverse)
            script = """
import os, sys
from graphvon import transition
publish = transition.Transition._publish
def stop(self, item):
    publish(self, item)
    if item.key == 'pre-commit':
        os._exit(73)
transition.Transition._publish = stop
sys.exit(transition.main())
"""
            self.approve(preview, reverse=reverse, script=script, status=73)
            resumed = self.switch(reverse=reverse)
            self.assertEqual(resumed["operation"], "resume")
            self.assertEqual(self.approve(resumed, reverse=reverse)["status"], "done")
            self.assertEqual(self.adopt(version, "verify")["status"], "prepared")
            self.decisions(version)
            before = self.snapshot()
            self.assertEqual(self.approve(self.switch(reverse=reverse), reverse=reverse)["status"], "unchanged")
            self.assertEqual(self.snapshot(), before)
        self.assertEqual(observed(self.profile), selection)
        self.assertEqual(observed(self.root / ".graphvon/GRAPHVON-LICENSE"), notice)

    def test_original_pair_rechecks_both_providers_selection_and_consumers(self):
        self.prepare_pair()
        for version in (OLD, NEW):
            plan = self.switch()
            provider = self.site[version] / "graphvon/git_docs.py"
            contents = provider.read_bytes()
            provider.write_bytes(contents + b"\n# changed provider\n")
            before = self.snapshot()
            self.switch(status=2)
            self.approve(plan, status=2)
            self.assertEqual(self.snapshot(), before)
            provider.write_bytes(contents)
            scanner = self.site[version] / "yaml/scanner.py"
            saved = self.base / "scanner.py"
            plan = self.switch()
            scanner.rename(saved)
            self.approve(plan, status=2)
            saved.rename(scanner)
        plan = self.switch()
        self.profile.write_bytes(self.profile.read_bytes() + b"\n")
        before = self.snapshot()
        self.approve(plan, status=2)
        self.assertEqual(self.snapshot(), before)
        plan = self.switch()
        self.run_process(["git", "-c", "user.name=Contributor", "-c", "user.email=test@example.invalid",
                          "-c", "core.hooksPath=/dev/null", "commit", "-qm", "Record the example"])
        self.run_process(["git", "worktree", "add", "--detach", "-q", self.base / "neighbor", "HEAD"])
        before = self.snapshot()
        self.approve(plan, status=2)
        self.switch(status=2)
        self.assertEqual(self.snapshot(), before)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_030_ARCHIVE"), "Supply the verified 0.3.0 tar")
class EarlierComparisonTests(_Recipients):
    earlier = True

    @classmethod
    def setUpClass(cls):
        cls.kits = {OLD: original_kit(), NEW: kit(NEW, "b")}

    def test_original_project_method_switch_resume_repeat_and_return(self):
        self.check_project_method_transfer()

    def test_compare_published_starter_with_changed_method_and_materials(self):
        self.select_materials(templates={"task": "forms/task.md"}, skills={"graphvon-adopt": "skills/adopt.md"})
        before = self.snapshot()
        report = self.switch("compare")
        self.assertEqual(report["from"]["version"], "0.3.0")
        self.assertEqual(set(report["method"]["requirements"]), {"delivery"})
        self.assertEqual(set(report["method"]["practices"]), {"handoff"})
        self.assertTrue(report["method"]["sources"]["starter"]["observed"])
        for key in ("template:task", "skill:graphvon-adopt"):
            self.assertTrue(report["items"][key]["supplier_changed"])
        self.assertEqual(self.switch()["status"], "ready")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.adopt(OLD, "verify")["status"], "prepared")


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_030_ARCHIVE"), "Supply the verified 0.3.0 tar")
class EarlierMaterialTests(_Recipients):
    earlier = True

    @classmethod
    def setUpClass(cls):
        cls.kits = {OLD: original_kit(), NEW: kit(NEW, "b", legacy_materials=True)}

    def test_return_requires_unique_earlier_distribution_even_on_repeat(self):
        self.install()
        self.assertEqual(self.approve(self.switch())["status"], "done")
        self.assertEqual(self.switch("compare", reverse=True)["to"]["version"], "0.3.0")
        self.check_competing_distribution(OLD, "graphvon-0.1.0.dist-info", reverse=True)
        self.check_competing_distribution(NEW, "Graphvon-0.1.0.dist-info", reverse=True)
        self.assertEqual(self.adopt(NEW, "verify")["status"], "prepared")
        self.assertEqual(self.approve(self.switch(reverse=True), reverse=True)["status"], "done")
        self.assertEqual(self.adopt(OLD, "verify")["status"], "prepared")
        self.check_competing_distribution(OLD, "graphvon-0.1.0.dist-info", reverse=True)
        self.assertEqual(self.approve(self.switch(reverse=True), reverse=True)["status"], "unchanged")

    def test_material_transfer_return_and_reselection_with_worktree(self):
        self.install(partial=True)
        self.assertFalse((self.site[OLD] / "graphvon/transition.py").exists())
        self.run_process(["git", "-c", "user.name=Contributor", "-c", "user.email=test@example.invalid",
                          "commit", "--allow-empty", "-qm", "Start the example"])
        other = self.base / "neighbor"
        self.run_process(["git", "worktree", "add", "--detach", "-q", other, "HEAD"])
        neighbor = other / "local.md"
        neighbor.write_text("Independent work\n")
        unrelated = self.root / ".git/graphvon/shared/state.json"
        unrelated.parent.mkdir()
        unrelated.write_text("Unrelated checkout data\n")
        protected = [neighbor, unrelated, self.root / "practice.toml", self.root / "decisions.md",
                     self.task, self.skill, self.guide, self.decision, self.root / ".graphvon/GRAPHVON-LICENSE"]
        original = [observed(p) for p in protected]
        original_item = json.loads(self.state.read_bytes())["items"]["template:guide"]
        self.assertEqual(original_item["version"], "0.3.0")
        self.interrupt_after_intent(self.switch())
        self.adopt(OLD, "plan", status=2)
        self.assertEqual(self.switch()["operation"], "resume")
        for reverse, version in ((False, NEW), (True, OLD), (False, NEW)):
            plan = self.switch(reverse=reverse)
            self.assertNotIn("replace", {row["action"] for row in plan["effects"]})
            if reverse:
                pair = self.root / ".git/graphvon-shared/pair/state.json"
                pair.parent.mkdir(parents=True)
                pair.write_text("Unresolved pair\n")
                pending = observed(self.state), observed(pair)
                self.switch(reverse=True, status=2)
                self.approve(plan, reverse=True, status=2)
                self.assertEqual((observed(self.state), observed(pair)), pending)
                pair.unlink()
                plan = self.switch(reverse=True)
            self.approve(plan, reverse=reverse)
            selected = self.adopt(version, "verify", status=1)
            self.assertTrue(selected["same_release"])
            self.assertEqual(set(selected["gaps"]), {"template:site"})
            items = json.loads(self.state.read_bytes())["items"]
            self.assertEqual(items["template:task"]["owner"], "project")
            self.assertEqual(items["skill:graphvon-adopt"]["owner"], "project")
            for key in ("owner", "prepared", "published"):
                self.assertEqual(items["template:guide"][key], original_item[key])
            saved = observed(self.state)
            self.assertEqual(self.approve(self.switch(reverse=reverse), reverse=reverse)["status"], "unchanged")
            self.assertEqual(observed(self.state), saved)
            self.assertEqual([observed(p) for p in protected], original)
            self.run_process(["git", "rev-parse", "--show-toplevel"], cwd=other)

    def test_incompatible_inputs_and_foreign_controls_preserve_both_sides(self):
        self.install()
        before = observed(self.state)
        plan = self.switch()
        for path in (self.root / ".git/graphvon-shared/pair/state.json",
                     self.root / ".git/hooks/pre-commit", self.root / ".codex/hooks.json"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("Independent control\n")
            path.chmod(0o755)
            untouched = observed(path)
            self.switch(status=2)
            self.approve(plan, status=2)
            self.assertEqual(observed(path), untouched)
            path.unlink()
        for version in (OLD, NEW):
            missing = self.bundle[version] / "templates/site.md"
            saved = missing.read_bytes()
            missing.unlink()
            self.switch(status=2)
            missing.write_bytes(saved)
            missing.chmod(0o644)
        self.switch()
        manifest = self.bundle[OLD] / "manifest.json"
        data = json.loads(manifest.read_bytes())
        data["revision"] = "f" * 40
        manifest.write_text(json.dumps(data))
        self.switch(status=2)
        self.switch(reverse=True, status=2)
        self.assertEqual(observed(self.state), before)

    def test_earlier_transfer_requires_the_original_publication(self):
        self.install()
        plan = self.switch()
        other = self.guide.with_suffix(".copy")
        shutil.copy(self.guide, other)
        other.replace(self.guide)
        before = observed(self.state), observed(self.guide)
        item = self.switch("compare")["items"]["template:guide"]
        self.assertEqual((item["observed"], item["owner"]), ("unconfirmed ownership", "unresolved"))
        self.switch(status=2)
        self.approve(plan, status=2)
        self.assertEqual((observed(self.state), observed(self.guide)), before)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_030_ARCHIVE"), "Supply the verified 0.3.0 tar")
@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_030_ARCHIVE"), "Supply the verified 0.3.0 tar")
class EarlierChangedMaterialTests(_Recipients):
    earlier = True

    @classmethod
    def setUpClass(cls):
        cls.kits = {OLD: original_kit(), NEW: kit(NEW, "b", original_materials=True)}

    def prepare_default(self, *, codex=False):
        self.run_process(["git", "init", "-q", "--template="])
        self.profile.write_text(json.dumps({"version": 1, "codex": codex}))
        plan = self.adopt(OLD, "plan")
        self.assertFalse({key: row["reason"] for key, row in plan["items"].items() if row["reason"]})
        self.adopt(OLD, "apply", "--plan", plan["plan_id"], "--coordinated")
        self.run_process(["git", "add", ".graphvon", ".agents"])
        entries = json.loads(self.state.read_bytes())["items"]
        return {key: self.root / entry["target"] for key, entry in entries.items()
                if key == "method" or key.startswith(("template:", "skill:"))}

    def test_default_tracked_starter_preserves_automatic_mapping_through_resume_and_return(self):
        materials = self.prepare_default()
        selection = observed(self.profile)
        draft = materials["template:draft"]
        self.assertNotEqual(draft.read_bytes(), (self.bundle[NEW] / "templates/draft.md").read_bytes())
        stale = self.switch()
        task, skill = materials["template:task"], materials["skill:graphvon-adopt"]
        task.write_bytes(task.read_bytes() + b"\nProject task adaptation.\n")
        skill.write_bytes(skill.read_bytes() + b"\nProject skill adaptation.\n")
        protected = {key: observed(path) for key, path in materials.items()}
        record = observed(self.state)
        self.approve(stale, status=2)
        self.assertEqual(observed(self.state), record)
        index = self.run_process(["git", "ls-files", "--stage"]).stdout
        for reverse in (False, True, False):
            plan = self.switch(reverse=reverse)
            effects = {row["item"]: row for row in plan["effects"]}
            for key in materials:
                self.assertEqual(effects[key]["action"], "retain project")
                self.assertEqual(effects[key]["next_owner"], "project")
            script = """
import os, sys
from graphvon import transition
publish = transition.Transition._publish
def stop(self, item):
    publish(self, item)
    if item.key == 'pre-commit':
        os._exit(73)
transition.Transition._publish = stop
sys.exit(transition.main())
"""
            self.approve(plan, reverse=reverse, script=script, status=73)
            resumed = self.switch(reverse=reverse)
            self.assertEqual(resumed["operation"], "resume")
            self.assertEqual(self.approve(resumed, reverse=reverse)["status"], "done")
            repeat = self.switch(reverse=reverse)
            self.assertEqual(repeat["status"], "unchanged")
            self.assertEqual(observed(self.profile), selection)
            self.assertEqual({key: observed(path) for key, path in materials.items()}, protected)
            self.assertEqual(self.run_process(["git", "ls-files", "--stage"]).stdout, index)
            entries = json.loads(self.state.read_bytes())["items"]
            self.assertTrue(all(entries[key]["owner"] == "project" for key in materials))
            self.assertIn("passed", self.run_process(["git", "hook", "run", "pre-commit"]).stderr)
            message = self.base / "message"
            message.write_text("Keep project decisions\n")
            self.assertIn("passed", self.run_process([
                "git", "hook", "run", "commit-msg", "--", message,
            ]).stderr)
            message.write_text("")
            self.assertIn("blocked", self.run_process([
                "git", "hook", "run", "commit-msg", "--", message,
            ], status=1).stderr)
            relative = str(draft.relative_to(self.root))
            self.run_process(["git", "update-index", "--force-remove", relative])
            self.assertIn("blocked", self.run_process([
                "git", "hook", "run", "pre-commit",
            ], status=1).stderr)
            self.run_process(["git", "add", relative])

    def test_default_mapping_requires_original_choices_and_ownership(self):
        materials = self.prepare_default()
        original = self.state.read_bytes()
        for field, value in (("choice", "0" * 64), ("source", "templates/task.md"),
                             ("target", ".graphvon/templates/other.md")):
            with self.subTest(field=field):
                data = json.loads(original)
                data["items"]["template:draft"][field] = value
                TransitionTests.write_journal(self, data)
                before = self.snapshot()
                self.assertEqual(self.switch(status=2)["status"], "held")
                self.assertEqual(self.snapshot(), before)
        data = json.loads(original)
        del data["items"]["template:draft"]
        TransitionTests.write_journal(self, data)
        before = self.snapshot()
        self.assertEqual(self.switch(status=2)["status"], "held")
        self.assertEqual(self.snapshot(), before)
        self.state.write_bytes(original)
        draft = materials["template:draft"]
        replacement = draft.with_suffix(".replacement")
        shutil.copyfile(draft, replacement)
        replacement.chmod(draft.stat().st_mode & 0o777)
        replacement.replace(draft)
        before = self.snapshot()
        self.assertIn("ownership", self.switch(status=2)["reason"])
        self.assertEqual(self.snapshot(), before)

    def test_actual_starter_change_resume_return_and_repeat_preserves_edits(self):
        self.select_materials(templates={"task": "forms/task.md", "guide": "forms/guide.md"},
                              skills={"graphvon-adopt": "skills/adopt.md"})
        method = self.root / ".graphvon/method.toml"
        original = method.read_bytes()
        self.assertNotEqual(original, (self.bundle[NEW] / BASE).read_bytes())
        self.guide.write_text("Local guide survives each release.\n")
        preserved = observed(self.guide)
        for reverse, version in ((False, NEW), (True, OLD), (False, NEW)):
            plan = self.switch(reverse=reverse)
            effects = {row["item"]: row for row in plan["effects"]}
            self.assertEqual(effects["method"]["action"], "replace")
            self.assertEqual(effects["template:guide"]["action"], "retain project")
            self.assertEqual(effects["skill:graphvon-adopt"]["action"], "replace")
            script = """
import os, sys
from graphvon import transition
publish = transition.Transition._publish
def stop(self, item):
    publish(self, item)
    if item.key == 'method':
        os._exit(73)
transition.Transition._publish = stop
sys.exit(transition.main())
"""
            self.approve(plan, reverse=reverse, script=script, status=73)
            resumed = self.switch(reverse=reverse)
            self.assertEqual(resumed["operation"], "resume")
            self.assertEqual(self.approve(resumed, reverse=reverse)["status"], "done")
            self.assertEqual(method.read_bytes(), (self.bundle[version] / BASE).read_bytes())
            self.assertEqual(self.skill.read_bytes(),
                             (self.bundle[version] / ".agents/skills/graphvon-adopt/SKILL.md").read_bytes())
            self.assertEqual(observed(self.guide), preserved)
            self.assertEqual(self.adopt(version, "verify")["status"], "prepared")
            before = self.snapshot()
            self.assertEqual(self.approve(self.switch(reverse=reverse), reverse=reverse)["status"], "unchanged")
            self.assertEqual(self.snapshot(), before)

    def prepare_client(self, *, default=False):
        self.client_settings = self.base / "client-inventory.json"
        self.client_settings.write_text(json.dumps({
            "version": 1, "settings": {"user": str(self.base / "client/hooks.json")}, "reviewed": [],
        }))
        client = self.root / ".codex/hooks.json"
        client.parent.mkdir()
        client.write_text('{"hooks": {}, "project_setting": true}\n')
        client.chmod(0o640)
        original = client.read_bytes()
        self.run_process(["git", "init", "-q", "--template="])
        self.run_process(["git", "add", ".codex/hooks.json"])
        if default:
            self.prepare_default(codex=True)
            return client, original
        self.profile.write_text(json.dumps({
            "version": 1, "method": "practice.toml", "decisions": "decisions.md",
            "templates": {"task": "forms/task.md"}, "skills": {"graphvon-adopt": "skills/adopt.md"},
            "handlers": dict.fromkeys(("pre-commit", "commit-msg")), "codex": True,
        }))
        self.install(git=True)
        return client, original

    def test_owned_client_extension_transfers_without_changing_prior_settings(self):
        client, original = self.prepare_client()
        prior = json.loads(self.state.read_bytes())["items"]["codex"]["prior"]
        for reverse, version in ((False, NEW), (True, OLD), (False, NEW)):
            plan = self.switch(reverse=reverse)
            self.assertEqual(self.approve(plan, reverse=reverse)["status"], "done")
            self.assertIn(str(self.python[NEW]), client.read_text())
            self.assertTrue(json.loads(client.read_bytes())["project_setting"])
            self.assertEqual(json.loads(self.state.read_bytes())["items"]["codex"]["prior"], prior)
            self.assertEqual(json.loads(self.state.read_bytes())["items"]["codex"]["version"], NEW)
            repeat = self.switch(reverse=reverse)
            self.assertEqual(repeat["status"], "unchanged")
            self.assertEqual(repeat["verification"]["client_release"]["version"], NEW)
            offered = json.loads((self.bundle[NEW] / "integrations/codex/hooks.json").read_bytes())["hooks"]
            self.assertTrue(offered.keys() <= json.loads(client.read_bytes())["hooks"].keys())
            if not reverse:
                self.assertEqual(self.adopt(version, "verify")["status"], "prepared")
        import base64
        self.assertEqual(base64.b64decode(prior["data"]), original)

    def test_client_scope_and_local_edits_hold_before_transfer_intent(self):
        client, _ = self.prepare_client()
        self.approve(self.switch())
        self.approve(self.switch(reverse=True), reverse=True)
        compared = self.switch("compare")
        client_release = json.loads(self.state.read_bytes())["items"]["codex"]["release"]
        self.assertEqual(compared["items"]["codex"]["from_release"], client_release)
        self.assertEqual(compared["items"]["codex"]["to_release"], client_release)
        plan = self.switch()
        settings = self.base / "client/hooks.json"
        settings.parent.mkdir()
        settings.write_text('{"hooks": {}}\n')
        before = observed(self.state), observed(client)
        self.approve(plan, status=2)
        self.assertEqual((observed(self.state), observed(client)), before)
        settings.unlink()
        plan = self.switch()
        client.write_bytes(client.read_bytes() + b"\n")
        before = observed(self.state), observed(client)
        self.approve(plan, status=2)
        self.assertEqual((observed(self.state), observed(client)), before)
        self.assertNotIn("release_change", json.loads(self.state.read_bytes()))

    def test_inherited_private_pair_with_active_client_resumes_and_keeps_shared_neighbors(self):
        client, _ = self.prepare_client(default=True)
        entries = json.loads(self.state.read_bytes())["items"]
        materials = {key: self.root / entry["target"] for key, entry in entries.items()
                     if key == "method" or key.startswith(("template:", "skill:"))}
        protected_materials = {key: observed(path) for key, path in materials.items()}
        other = self.base / "neighbor"
        self.run_process(["git", "worktree", "add", "-q", "--orphan", other])
        shared = self.base / "shared-executor"
        shutil.copytree(self.python[NEW].parent.parent, shared, symlinks=True)
        self.shared_python = shared / "bin/python"
        plan = self.switch()
        self.assertEqual(plan["shared_pair"]["handoff"], "inherit")
        script = """
import os, sys
from graphvon import transition
inherit = transition.SharedPair.inherit
def stop(self, *args, **kwargs):
    inherit(self, *args, **kwargs)
    os._exit(73)
transition.SharedPair.inherit = stop
sys.exit(transition.main())
"""
        self.approve(plan, script=script, status=73)
        pending = json.loads(self.state.read_bytes())
        self.assertTrue({"pre-commit", "commit-msg"} <= pending["items"].keys())
        for event in ("pre-commit", "commit-msg"):
            args = ["--", self.profile] if event == "commit-msg" else []
            result = self.run_process(["git", "hook", "run", event, *args], status=1)
            self.assertIn("blocked", result.stderr)
        resumed = self.switch()
        self.assertEqual(resumed["operation"], "resume")
        self.assertEqual(self.approve(resumed)["status"], "done")
        self.assertFalse({"pre-commit", "commit-msg"} & json.loads(self.state.read_bytes())["items"].keys())
        self.assertIn(str(self.python[NEW]), client.read_text())

        # A different worktree selects its own rules and index under this pair.
        original_profile = self.profile
        self.profile = self.base / "neighbor-selection.json"
        self.profile.write_text(json.dumps({
            "version": 1, "method": "practice.toml", "templates": {}, "skills": {}, "codex": False,
            "documents": [{"path": "note.md", "headings": ["Neighbor"]}],
            "message": {"subject_required": True, "required_sections": ["Neighbor"]},
        }))
        (other / "practice.toml").write_text(METHOD)
        (other / "note.md").write_text("# Neighbor\nIndependent project rules.\n")
        selection = self.adopt(NEW, "plan", "--shared-python", self.shared_python, cwd=other)
        self.adopt(NEW, "apply", "--plan", selection["plan_id"], "--coordinated", "--shared-owner",
                   "--shared-python", self.shared_python, cwd=other)
        self.profile = original_profile
        self.run_process(["git", "add", "practice.toml", "note.md"], cwd=other)
        pair_path = self.root / ".git/graphvon-shared/pair/state.json"
        pair = json.loads(pair_path.read_bytes())
        slots = [observed(self.root / ".git/hooks" / event) for event in ("pre-commit", "commit-msg")]
        neighbor_profile = Path(self.run_process([
            "git", "rev-parse", "--path-format=absolute", "--git-path", "graphvon/adoption/profile.json",
        ], cwd=other).stdout.strip())
        protected = observed(neighbor_profile)
        for reverse, version in ((True, OLD), (False, NEW)):
            plan = self.switch(reverse=reverse)
            self.assertEqual(plan["shared_pair"]["selections"], 2)
            self.assertEqual(plan["shared_pair"]["handoff"], "retain")
            self.assertNotIn("pre-commit", {row["item"] for row in plan["effects"]})
            if reverse:
                script = """
import os, sys
from graphvon import transition
replace = transition.SharedPair.replace_selection
def stop(self, *args, **kwargs):
    replace(self, *args, **kwargs)
    os._exit(73)
transition.SharedPair.replace_selection = stop
sys.exit(transition.main())
"""
                self.approve(plan, reverse=True, script=script, status=73)
                plan = self.switch(reverse=True)
                self.assertEqual(plan["operation"], "resume")
            self.assertEqual(self.approve(plan, reverse=reverse)["status"], "done")
            repeat = self.switch(reverse=reverse)
            self.assertEqual(repeat["status"], "unchanged")
            self.assertIsNotNone(repeat["verification"]["shared_record"])
            self.assertIn(str(self.python[NEW]), client.read_text())
            self.assertEqual(repeat["verification"]["client_release"]["version"], NEW)
            self.assertEqual({key: observed(path) for key, path in materials.items()}, protected_materials)
            if reverse:
                before = observed(self.state), observed(pair_path), observed(client)
                withdrawal = self.adopt(NEW, "plan", "--shared-python", self.shared_python)
                self.assertFalse(withdrawal["same_release"])
                held = self.adopt(NEW, "remove", "--plan", withdrawal["removal_id"], "--coordinated",
                                  "--shared-owner", "--shared-python", self.shared_python, status=1)
                self.assertTrue(held["blocked"])
                self.assertEqual((observed(self.state), observed(pair_path), observed(client)), before)
            self.assertEqual(observed(neighbor_profile), protected)
            self.assertEqual([observed(self.root / ".git/hooks" / event)
                              for event in ("pre-commit", "commit-msg")], slots)
            message = self.base / "neighbor-message"
            message.write_text("Change\n\nNeighbor: Preserve separate checks.\n")
            for event in ("pre-commit", "commit-msg"):
                args = ["--", message] if event == "commit-msg" else []
                result = self.run_process(["git", "hook", "run", event, *args], cwd=other)
                self.assertIn("passed", result.stderr)
            (other / "note.md").write_text("Missing the selected heading.\n")
            self.run_process(["git", "add", "note.md"], cwd=other)
            self.assertIn("blocked", self.run_process(["git", "hook", "run", "pre-commit"],
                                                       cwd=other, status=1).stderr)
            (other / "note.md").write_text("# Neighbor\nIndependent project rules.\n")
            self.run_process(["git", "add", "note.md"], cwd=other)
        self.assertEqual(json.loads(pair_path.read_bytes())["items"]["pre-commit"]["choice"],
                         pair["items"]["pre-commit"]["choice"])
        stale = self.switch(reverse=True)
        self.run_process(["git", "worktree", "add", "-q", "--orphan", self.base / "late"])
        before = observed(self.state), observed(pair_path), observed(client)
        self.approve(stale, reverse=True, status=2)
        self.assertEqual((observed(self.state), observed(pair_path), observed(client)), before)
        self.assertEqual(self.approve(self.switch(reverse=True), reverse=True)["status"], "done")


if __name__ == "__main__":
    unittest.main()
