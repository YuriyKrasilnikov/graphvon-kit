"""Recovery checks use only temporary checkout and state locations."""

import errno
from dataclasses import replace
import json
from multiprocessing import Pipe
import os
from pathlib import Path
import shutil
import stat
import tempfile
import unittest
from unittest.mock import patch

from graphvon import adopt, adoption_state as state
from graphvon.contracts import Refusal, content_digest


class Interruption(Exception):
    pass


def named_only():
    native_open = os.open

    def open_file(path, flags, *args, **kwargs):
        if hasattr(os, "O_TMPFILE") and flags & os.O_TMPFILE == os.O_TMPFILE:
            raise OSError(errno.EOPNOTSUPP, "unnamed files unavailable")
        return native_open(path, flags, *args, **kwargs)

    return patch.object(os, "open", open_file)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.git_dir = self.root / ".git"
        self.git_dir.mkdir()
        self.target = self.root / ".codex/hooks.json"
        self.value = state.File(b'{"hooks":{}}\n', 0o600)
        self.original = state.File(b"{}\n", 0o640)
        self.target.parent.mkdir()
        self.target.write_bytes(self.original.data)
        self.target.chmod(self.original.mode)

    def journal(self):
        return state.Journal(self.root, self.git_dir)

    def intent(self):
        return state.Entry(
            ".codex/hooks.json", "graphvon", "integrations/codex/hooks.json",
            "0.2.0", "1" * 40, "a" * 64, "b" * 64, {"profile": "c" * 64},
            state.prior(self.original, "graphvon"), self.value.identity(), self.value.identity(),
        )

    def interrupt(self, operation, *, after):
        change = state._change

        def interrupted(path, old, new, **options):
            if path == self.target:
                if after:
                    change(path, old, new, **options)
                raise Interruption
            return change(path, old, new, **options)

        with patch.object(state, "_change", interrupted), self.assertRaises(Interruption):
            operation()

    def install(self):
        journal = self.journal()
        journal.install("codex", self.target, journal.entries.get("codex") or self.intent(),
                        self.value, lambda: None)

    def remove(self):
        self.journal().remove("codex", self.target, lambda: None)

    def test_intent_before_write_and_retry(self):
        self.interrupt(self.install, after=False)
        journal = self.journal()
        self.assertEqual(journal.entries["codex"].outcome(state.read(self.target)), "pending installation")
        self.assertEqual(state.read(self.target), self.original)
        self.assertEqual(state.read(journal.path).mode, 0o600)
        self.assertEqual(journal.path.parent.stat().st_mode & 0o777, 0o700)
        self.install()
        self.assertEqual(state.read(self.target), self.value)
        self.assertEqual(self.journal().entries["codex"].observed, self.value.identity())

    def test_process_exit_inside_first_publication_of_record_and_destination(self):
        if not hasattr(os, "O_TMPFILE"):
            self.skipTest("This Python lacks O_TMPFILE")
        try:
            fd = os.open(self.root, os.O_TMPFILE | os.O_RDWR, 0o600)
        except OSError as error:
            if error.errno in (errno.EOPNOTSUPP, errno.EISDIR, errno.EINVAL, errno.ENOSYS):
                self.skipTest("Use the named publication crash test on this mount")
            raise
        os.close(fd)
        self.target.unlink()
        self.original = None
        real_link = os.link
        for name in ("state.json", "hooks.json"):
            def publish_and_stop(source, destination, **options):
                real_link(source, destination, **options)
                if destination == name:
                    os._exit(73)

            child = os.fork()
            if child == 0:
                try:
                    with patch.object(os, "link", publish_and_stop):
                        self.install()
                finally:
                    os._exit(1)
            self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]), 73)
            journal = self.journal()
            self.assertEqual(journal.entries["codex"].phase, "installing")
            self.assertEqual(journal.path.stat().st_nlink, 1)
            self.assertFalse(list(self.root.rglob(".adopt-*")))
        self.assertEqual(self.target.stat().st_nlink, 1)
        inode = self.target.stat().st_ino
        self.install()
        self.assertEqual(self.target.stat().st_ino, inode)
        self.remove()
        self.assertFalse(self.target.exists())

    def test_publication_never_replaces_a_competing_creation(self):
        path = self.root / "new"
        real_link = os.link

        def intervene(*args, **kwargs):
            path.write_bytes(b"other owner")
            real_link(*args, **kwargs)

        with patch.object(os, "link", intervene), self.assertRaises(Refusal):
            state._change(path, None, self.value)
        self.assertEqual(path.read_bytes(), b"other owner")
        self.assertEqual(path.stat().st_nlink, 1)

    def test_named_first_record_exit_before_and_after_real_link(self):
        self.target.unlink()
        self.original = None
        path = self.journal().path
        real_link = os.link
        for linked in (False, True):
            def stop(source, destination, **options):
                if destination != "state.json" or source.startswith("/proc/"):
                    os._exit(1)
                if linked:
                    real_link(source, destination, **options)
                os._exit(73)

            child = os.fork()
            if child == 0:
                try:
                    with named_only(), patch.object(os, "link", stop):
                        self.install()
                finally:
                    os._exit(1)
            self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]), 73)
            staged, = path.parent.glob(".adopt-*")
            self.assertEqual(staged.stat().st_nlink, 2 if linked else 1)
            self.assertEqual(staged.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(staged.read_bytes())["items"]["codex"]["phase"], "installing")
            self.assertEqual(path.exists(), linked)
            if linked:
                self.assertTrue(staged.samefile(path))
                with self.assertRaises(state.Refusal):
                    state.read(path)
            with patch.object(state, "read", side_effect=AssertionError("premature journal read")):
                with self.assertRaisesRegex(Refusal, "extra links" if linked else "staging name"):
                    self.journal()
            self.assertFalse(self.target.exists())
            # The fixture knows the exact source of this link.
            staged.unlink()
        with named_only():
            self.install()
            self.assertEqual(state.read(self.target), self.value)
            self.remove()
        self.assertFalse(self.target.exists())
        self.assertFalse(list(self.root.rglob(".adopt-*")))

    def test_named_create_and_replace_record_the_post_close_stamp_without_birth(self):
        path = self.root / "published"
        write, sync = state._write, os.fsync
        streams = []
        confirmed = []

        def prepare(stream, value):
            streams.append(stream)
            write(stream, value)

        def synchronize(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                self.assertTrue(streams[-1].closed)
            sync(fd)

        def record(file, published):
            self.assertEqual(streams[-1].closed, published)
            if published:
                self.assertTrue(state.same_file(file, state.read(path)))
                confirmed.append(file)
            else:
                info = os.fstat(streams[-1].fileno())
                self.assertEqual(file.node, (info.st_dev, info.st_ino))

        with (named_only(), patch.object(state, "_birth", return_value=None),
              patch.object(state, "_write", prepare), patch.object(os, "fsync", synchronize)):
            created = state._change(path, None, self.original, record=record)
            self.assertTrue(state.same_file(created, state.read(path)))
            replaced = state._change(path, created, self.value, record=record)
            self.assertTrue(state.same_file(replaced, state.read(path)))
        self.assertEqual(confirmed, [self.original, self.value])
        self.assertNotEqual(created.node, replaced.node)

    def test_matching_copy_before_post_close_readback_is_preserved(self):
        sync = os.fsync
        copy = self.root / "other"
        copy.write_bytes(self.value.data)
        copy.chmod(self.value.mode)
        inode = copy.stat().st_ino

        def exchange(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                copy.replace(self.target)
            sync(fd)

        with (patch.object(state, "_birth", return_value=None), patch.object(os, "fsync", exchange),
              self.assertRaisesRegex(Refusal, "outcome unknown")):
            state._change(self.target, state.read(self.target), self.value)
        self.assertEqual(self.target.stat().st_ino, inode)
        self.assertEqual(state.read(self.target), self.value)

    def test_named_competitor_and_reused_staging_name_survive(self):
        self.target.unlink()
        self.original = None
        real_link = os.link

        def compete(source, destination, **options):
            if destination == self.target.name:
                self.assertFalse(source.startswith("/proc/"))
                staged = self.target.parent / source
                self.assertEqual(state.read(staged), self.value)
                self.target.write_bytes(self.value.data)
                self.target.chmod(self.value.mode)
            return real_link(source, destination, **options)

        with named_only(), patch.object(os, "link", compete), self.assertRaisesRegex(Refusal, "conflict"):
            self.install()
        self.assertFalse(list(self.root.rglob(".adopt-*")))
        for operation in (self.remove, self.install, self.remove):
            with self.assertRaises(Refusal):
                operation()
            self.assertEqual(state.read(self.target), self.value)

        path = self.root / "new"
        real_unlink = Path.unlink
        reused = []

        def occupy(name, *args, **kwargs):
            real_unlink(name, *args, **kwargs)
            name.write_bytes(b"new owner")
            reused.append(name)

        with named_only(), patch.object(Path, "unlink", occupy):
            state._change(path, None, self.value)
        other, = reused
        self.assertEqual(other.read_bytes(), b"new owner")
        self.assertEqual(state.read(path), self.value)

    def test_ambiguous_link_never_retries_or_cleans_up(self):
        real_link = os.link
        path = self.root / "new"
        calls = []

        def uncertain(source, destination, **options):
            calls.append(source)
            real_link(source, destination, **options)
            raise OSError(errno.EIO, "after effect")

        with named_only(), patch.object(os, "link", uncertain), self.assertRaisesRegex(
                Refusal, "named link outcome unknown"):
            state._change(path, None, self.value)
        source, = calls
        self.assertTrue((self.root / source).samefile(path))
        self.assertEqual(path.stat().st_nlink, 2)
        with self.assertRaisesRegex(Refusal, "extra links"):
            state.inspect_destination(path, "Project new")
        with self.assertRaises(Refusal):
            state.read(path)

    def test_prepared_inode_without_birth_or_readback_cannot_authorize_removal(self):
        self.target.unlink()
        self.original = None
        publish = state._publish

        def stop(path, *args, **kwargs):
            observed = publish(path, *args, **kwargs)
            if path == self.target:
                raise Interruption
            return observed

        with patch.object(state, "_birth", return_value=None), named_only():
            with patch.object(state, "_publish", stop), self.assertRaises(Interruption):
                self.install()
            self.assertIsNone(self.journal().entries["codex"].published)
            with self.assertRaisesRegex(Refusal, "unconfirmed"):
                self.remove()
            self.assertEqual(state.read(self.target), self.value)

    def test_legacy_record_is_readable_without_new_removal_authority(self):
        self.install()
        path = self.journal().path
        data = json.loads(path.read_bytes())
        del data["sha256"]
        data["version"] = 1
        for key in ("prior_stamp", "prepared", "published"):
            del data["items"]["codex"][key]
        data["sha256"] = content_digest(data)
        path.write_text(json.dumps(data))
        before = path.read_bytes()
        self.assertTrue(self.journal().legacy)
        self.assertEqual(self.journal().entries["codex"].previous(), self.original)
        for operation in (self.remove, self.install):
            with self.assertRaisesRegex(Refusal, "Legacy"):
                operation()
        self.assertEqual(state.read(self.target), self.value)
        self.assertEqual(path.read_bytes(), before)

    def test_version_two_record_does_not_claim_existing_private_directories(self):
        path = self.journal().path
        path.parent.mkdir(mode=0o700, parents=True)
        before = [folder.stat() for folder in (path.parent, path.parent.parent)]
        self.install()
        self.assertEqual(json.loads(path.read_bytes())["version"], 2)
        self.remove()
        self.assertFalse(path.exists())
        journal = self.journal()
        self.assertFalse(journal.cleanup_pending)
        self.assertEqual(state.read(self.target), self.original)
        for folder, info in zip((path.parent, path.parent.parent), before):
            self.assertTrue(os.path.samestat(info, folder.stat()))
            self.assertEqual(journal.retained()[journal.location(folder)]["owner"], "unresolved")

    def test_private_hook_observation_preserves_existing_journal_and_first_identity(self):
        self.install()
        journal = self.journal()
        hooks = self.git_dir / "hooks"
        hooks.mkdir(mode=0o700)
        saved = state.read(journal.path)
        self.assertNotIn("Git hooks", journal.retained())
        journal.observe_private_hooks()
        self.assertEqual(journal.retained()["Git hooks"]["owner"], "unresolved")
        self.assertEqual(journal.entries["codex"].previous(), self.original)
        journal.check_current()

        hooks.rename(self.git_dir / "previous-hooks")
        hooks.mkdir(mode=0o700)
        journal.observe_private_hooks()
        with self.assertRaisesRegex(state.StorageError, "Private directory changed"):
            journal.check_current()
        self.assertTrue(state.same_file(saved, state.read(journal.path)))
        self.assertTrue(hooks.is_dir())

    def test_missing_birth_preserves_private_directories_across_restarts(self):
        with patch.object(state, "_birth", return_value=None):
            self.install()
            self.remove()
        journal = self.journal()
        self.assertFalse(journal.cleanup_pending)
        self.assertEqual(set(journal.retained()), {"Git graphvon", "Git graphvon/adoption"})
        self.assertTrue(all(item["owner"] == "unresolved" for item in journal.retained().values()))

    def test_old_version_two_birth_alone_cannot_prove_directory_permissions(self):
        folder = self.root / "forms"
        folder.mkdir()
        birth = state._directory_birth(folder)
        if birth is None:
            self.skipTest("Requires a directory birth time")
        journal = self.journal()
        journal.directories["forms"] = birth
        journal.save()
        self.assertEqual(json.loads(journal.path.read_bytes())["version"], 2)
        with state.writer(self.git_dir) as locked:
            kept = self.journal().prune(locked, lambda: None)
        self.assertEqual(kept["Project forms"]["owner"], "unresolved")
        self.assertTrue(folder.is_dir())

    def test_cancelled_preparation_releases_only_an_unpublished_open_file(self):
        full = OSError(errno.ENOSPC, "full")

        def stop(stream, value):
            stream.write(value.data[:3])
            raise full

        def cancel():
            raise KeyboardInterrupt

        before = state.read(self.target)
        with named_only():
            with patch.object(state, "_write", stop), self.assertRaisesRegex(Refusal, "preparation") as error:
                state._change(self.target, before, self.value)
            self.assertIs(error.exception.__cause__, full)
            with self.assertRaises(KeyboardInterrupt):
                state._change(self.target, before, self.value, recheck=cancel)
        self.assertTrue(state.same_file(before, state.read(self.target)))
        self.assertFalse(list(self.root.rglob(".adopt-*")))

    def test_buffered_partial_write_is_flushed_before_inspecting_its_stamp(self):
        fdopen = os.fdopen

        def buffered(fd, mode, **options):
            if mode == "w+b":
                options["buffering"] = 8192
            return fdopen(fd, mode, **options)

        def stop(stream, value):
            stream.write(value.data[:3])
            self.assertEqual(os.fstat(stream.fileno()).st_size, 0)
            raise OSError(errno.ENOSPC, "full")

        before = state.read(self.target)
        with (patch.object(os, "fdopen", buffered), patch.object(state, "_write", stop),
              self.assertRaisesRegex(state.StorageError, "preparation") as error):
            state._change(self.target, before, self.value)
        self.assertEqual(error.exception.__cause__.errno, errno.ENOSPC)
        self.assertTrue(state.same_file(before, state.read(self.target)))
        self.assertFalse(list(self.root.rglob(".adopt-*")))

    def test_truncated_partial_write_is_not_mistaken_for_our_output(self):
        def truncate(stream, value):
            stream.write(value.data[:4])
            staged, = self.target.parent.glob(".adopt-*")
            os.truncate(staged, 2)
            raise OSError(errno.ENOSPC, "full")

        with patch.object(state, "_write", truncate), self.assertRaisesRegex(Refusal, "staging conflict"):
            state._change(self.target, state.read(self.target), self.value)
        staged, = self.target.parent.glob(".adopt-*")
        self.assertEqual(staged.read_bytes(), self.value.data[:2])
        self.assertEqual(state.read(self.target), self.original)

    def test_changed_staging_file_survives_cancellation(self):
        def edit():
            staged, = self.target.parent.glob(".adopt-*")
            staged.write_bytes(b"local edit")
            raise InterruptedError

        with named_only(), self.assertRaisesRegex(Refusal, "staging conflict"):
            state._change(self.target, state.read(self.target), self.value, recheck=edit)
        staged, = self.target.parent.glob(".adopt-*")
        self.assertEqual(staged.read_bytes(), b"local edit")
        with self.assertRaisesRegex(Refusal, "10 bytes"):
            state.inspect_destination(self.target, "Settings")
        self.assertEqual(state.read(self.target), self.original)

    def test_rename_does_not_release_a_reoccupied_source_name(self):
        replace = os.replace
        reused = []

        def occupy(source, destination):
            replace(source, destination)
            if destination == self.target:
                Path(source).write_bytes(b"other owner")
                reused.append(Path(source))

        with patch.object(os, "replace", occupy):
            self.install()
        other, = reused
        self.assertEqual(other.read_bytes(), b"other owner")
        self.assertEqual(state.read(self.target), self.value)

    def test_completed_unconfirmed_write_is_never_repeated(self):
        self.interrupt(self.install, after=True)
        self.assertEqual(self.journal().entries["codex"].phase, "installing")
        stamp = self.target.stat()
        self.install()
        self.assertEqual(self.target.stat().st_ino, stamp.st_ino)
        self.assertEqual(self.target.stat().st_mtime_ns, stamp.st_mtime_ns)
        self.assertEqual(self.journal().entries["codex"].phase, "installed")

    def test_third_state_including_mode_change_preserves_owner_work(self):
        self.interrupt(self.install, after=True)
        self.target.chmod(0o644)
        with self.assertRaises(Refusal):
            self.install()
        self.target.write_bytes(b"project edit")
        with self.assertRaises(Refusal):
            self.remove()
        self.assertEqual(self.target.read_bytes(), b"project edit")
        self.assertIn("codex", self.journal().entries)

    def test_removal_retries_on_both_sides_of_restore(self):
        self.install()
        self.interrupt(self.remove, after=False)
        self.assertEqual(self.journal().entries["codex"].phase, "removing")
        self.assertEqual(state.read(self.target), self.value)
        self.interrupt(self.remove, after=True)
        self.assertEqual(state.read(self.target), self.original)
        inode = self.target.stat().st_ino
        self.remove()
        self.assertEqual(self.target.stat().st_ino, inode)
        self.assertFalse(self.journal().entries)

    def test_late_edit_while_preparing_a_replacement_is_retained(self):
        write = state._write

        def edit(stream, after):
            write(stream, after)
            if after == self.value:
                self.target.write_bytes(b"owner edit after approval")

        with patch.object(state, "_write", edit), self.assertRaisesRegex(Refusal, "conflict"):
            self.install()
        self.assertEqual(self.target.read_bytes(), b"owner edit after approval")
        self.assertFalse(list(self.target.parent.glob(".adopt-*")))
        with self.assertRaises(Refusal):
            self.install()
        self.assertEqual(self.target.read_bytes(), b"owner edit after approval")

    def test_prior_configuration_instance_is_bound_across_retry(self):
        self.interrupt(self.install, after=False)
        copy = self.root / "other"
        copy.write_bytes(self.original.data)
        copy.chmod(self.original.mode)
        copy.replace(self.target)
        for operation in (self.install, self.remove):
            with self.assertRaises(Refusal):
                operation()
        self.assertEqual(state.read(self.target), self.original)

    def test_stale_record_and_unknown_version_do_not_allow_replacement(self):
        stale = self.journal()
        self.install()
        with self.assertRaises(Refusal):
            stale.check_current()
        path = self.journal().path
        path.write_bytes(b'{"version":2}')
        with self.assertRaises(Refusal):
            self.remove()
        self.assertEqual(state.read(self.target), self.value)
        self.assertEqual(path.read_bytes(), b'{"version":2}')

    def test_linked_parents_special_files_and_second_writer(self):
        link = self.root / "link"
        link.symlink_to(self.target.parent)
        with self.assertRaises(Refusal):
            state.read(link / self.target.name)
        with self.assertRaises(Refusal):
            state.read(self.target.parent)
        with state.writer(self.git_dir):
            with self.assertRaises(Refusal), state.writer(self.git_dir):
                self.fail("concurrent writer entered")

    def test_comparison_includes_deletions_and_mode(self):
        base = self.value.identity()
        other = self.original.identity()
        local = dict(base, mode=0o700)
        for changed, proposed, expected in (
            (base, base, "unchanged"), (base, other, "proposed replacement"),
            (base, None, "proposed deletion"), (None, base, "local deletion"),
            (local, base, "local edit"), (local, local, "converged without transfer of ownership"),
            (local, other, "conflicting changes"), (None, other, "conflicting changes"),
        ):
            self.assertEqual(state.comparison(base, changed, proposed), expected)


class SharedHandoffTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.common = self.root / ".git"
        self.common.mkdir()
        self.local = state.Journal(self.root, self.common)
        self.local.observe_private_hooks()
        self.executor = "e" * 64
        profile = state.File(b'{"selected": true}\n', 0o600)
        entry = state.Entry("graphvon/adoption/profile.json", "graphvon", "manifest.json",
                            "1.0.0", "a" * 40, "b" * 64, "c" * 64,
                            {"shared_git": self.executor}, None, profile.identity(), profile.identity())
        self.local.install("profile", self.common / entry.target, entry, profile, lambda: None)
        self.hooks = {}
        for event in state.EVENTS:
            value = state.File(b"#!/bin/sh\nexit 1\n", 0o755)
            entry = state.Entry("hooks/" + event, "graphvon", "integrations/git/" + event,
                                "1.0.0", "a" * 40, "b" * 64, self.executor, {}, None,
                                value.identity(), value.identity())
            self.local.install(event, self.common / entry.target, entry, value, lambda: None)
            self.hooks[event] = entry
        self.local.release_change = {"files": {event: [entry.prepared, entry.published]
                                               for event, entry in self.hooks.items()}}
        self.local.save()
        self.original = state.read(self.local.path)
        self.local.entries = {"profile": self.local.entries["profile"]}
        binding = state.SharedPair.dependency(self.local)
        self.hooks = {event: replace(entry, dependencies=binding.copy())
                      for event, entry in self.hooks.items()}
        self.pair = state.SharedPair(self.common)

    def inherit(self):
        self.pair.inherit(self.local, self.hooks, recheck=self.local.check_current)

    def test_inheritance_preserves_local_reservation_and_is_repeatable(self):
        self.inherit()
        self.assertTrue(state.same_file(self.original, state.read(self.local.path)))
        self.assertTrue(self.pair.selected(self.local))
        saved = state.read(self.pair.path)
        self.inherit()
        self.assertTrue(state.same_file(saved, state.read(self.pair.path)))
        # A fresh reader cannot treat the unfinished local handoff as settled.
        with self.assertRaisesRegex(Refusal, "Release change pending"):
            state.Journal(self.root, self.common)

    def test_inheritance_requires_both_publication_receipts(self):
        del self.local.release_change["files"]["commit-msg"]
        with self.assertRaisesRegex(Refusal, "publication evidence"):
            self.inherit()
        self.assertFalse(self.pair.path.exists())

    def test_identical_replacement_is_not_claimed(self):
        path = self.common / "hooks/pre-commit"
        duplicate = path.with_suffix(".replacement")
        shutil.copyfile(path, duplicate)
        duplicate.chmod(0o755)
        duplicate.replace(path)
        before = state.read(path)
        with self.assertRaisesRegex(Refusal, "publication evidence"):
            self.inherit()
        self.assertTrue(state.same_file(before, state.read(path)))

    def test_membership_replacement_retains_neighbor_and_retries(self):
        self.inherit()
        previous = self.pair.dependency(self.local)
        neighbor = {"1" * 64: "3" * 64, "2" * 64: "3" * 64}
        for entry in self.pair.entries.values():
            entry.dependencies.update(neighbor)
        self.pair.save()
        self.local.entries["profile"] = replace(self.local.entries["profile"], choice="d" * 64)
        changed = self.pair.dependency(self.local)
        for _ in range(2):
            self.pair.replace_selection(self.local, previous, recheck=self.local.check_current)
            self.assertEqual(self.pair.members, {**neighbor, **changed})
        self.assertTrue(state.same_file(self.original, state.read(self.local.path)))

    def test_membership_replacement_refuses_a_competing_claim(self):
        self.inherit()
        previous = self.pair.dependency(self.local)
        for entry in self.pair.entries.values():
            entry.dependencies = dict.fromkeys(previous, "f" * 64)
        self.pair.save()
        saved = state.read(self.pair.path)
        with self.assertRaisesRegex(Refusal, "outside the pending release"):
            self.pair.replace_selection(self.local, previous, recheck=self.local.check_current)
        self.assertTrue(state.same_file(saved, state.read(self.pair.path)))


class RegistrationRecoveryTests(unittest.TestCase):
    original = state.File(
        b'{ "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "project-check"}]}]} }\n',
        0o640,
    )
    supplied = state.File(
        b'{"hooks":{"PreToolUse":[{"matcher":"^apply_patch$","hooks":[{"type":"command",'
        b'"command":"@GRAPHVON_PYTHON@ -I -B -m graphvon.ai_docs"}]}]}}\n', 0o644,
    )

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.git_dir = self.root / ".git"
        self.git_dir.mkdir()
        self.target = self.root / adopt.CODEX
        self.target.parent.mkdir()
        self.target.write_bytes(self.original.data)
        self.target.chmod(self.original.mode)
        self.neighbor = self.target.with_name("config.toml")
        self.neighbor.write_bytes(b'model = "example"\n')
        self.neighbor.chmod(0o600)
        self.settings = state.read(self.neighbor)

        self.extended = adopt._client(self.supplied, self.original, "python")
        expected = json.loads(self.original.data)
        expected["hooks"].update(json.loads(self.supplied.data.replace(b"@GRAPHVON_PYTHON@", b"python"))["hooks"])
        self.assertEqual(json.loads(self.extended.data), expected)
        self.assertEqual(self.extended.mode, 0o640)

    def tearDown(self):
        self.assertTrue(state.same_file(self.settings, state.read(self.neighbor)))
        self.assertEqual(set(self.target.parent.iterdir()), {self.target, self.neighbor})

    def journal(self):
        return state.Journal(self.root, self.git_dir)

    def change(self, *, restoring):
        with state.writer(self.git_dir):
            journal = self.journal()
            state.inspect_destination(self.target, journal.location(self.target))
            if restoring:
                journal.remove("codex", self.target, lambda: None)
            else:
                entry = journal.entries.get("codex") or state.Entry(
                    adopt.CODEX, "graphvon", "integrations/codex/hooks.json",
                    "0.2.0", "1" * 40, "a" * 64, "b" * 64, {"profile": "c" * 64},
                    state.prior(self.original, "graphvon"), self.supplied.identity(), self.extended.identity(),
                )
                journal.install("codex", self.target, entry, self.extended, lambda: None)

    def extend(self):
        self.change(restoring=False)
        local = state.read(self.target)
        self.assertEqual(local, self.extended)
        entry = self.journal().entries["codex"]
        self.assertEqual(entry.phase, "installed")
        self.assertEqual(entry.previous(), self.original)
        self.assertEqual(entry.published, local.stamp)
        self.assertEqual(entry.observed, self.extended.identity())

    def restore(self):
        self.change(restoring=True)
        self.assertEqual(state.read(self.target), self.original)
        self.assertFalse(self.journal().entries)

    def test_registration_round_trip(self):
        self.extend()
        self.restore()

    def exit_at_replace(self, *, restoring, after):
        replace = os.replace
        reader, sender = Pipe(duplex=False)

        def stop(source, destination):
            if destination != self.target:
                return replace(source, destination)
            info = source.stat()
            sender.send((source, (info.st_dev, info.st_ino)))
            if after:
                replace(source, destination)
                os._exit(74)
            os._exit(73)

        with reader, sender:
            child = os.fork()
            if child == 0:
                try:
                    with patch.object(os, "replace", stop):
                        self.change(restoring=restoring)
                finally:
                    os._exit(1)
            sender.close()
            status = os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])
            self.assertEqual(status, 74 if after else 73)
            name, node = reader.recv()
        self.assertEqual(name.parent, self.target.parent)
        self.assertTrue(name.name.startswith(state._prefix(self.target)))
        self.assertEqual(state.read(self.target if after else name).node, node)
        self.assertEqual(name.exists(), not after)
        return name

    def assert_unconfirmed(self):
        journal = self.journal()
        local = state.read(self.target)
        self.assertEqual(local, self.extended)
        self.assertEqual(journal.entries["codex"].outcome(local), "unconfirmed ownership")
        for restoring in (False, True):
            with self.assertRaisesRegex(Refusal, "[Rr]econcile"):
                self.change(restoring=restoring)
            self.assertTrue(state.same_file(local, state.read(self.target)))
            self.assertEqual(self.journal().binding, journal.binding)

    def retry(self, before, *, restoring, after):
        entry = self.journal().entries["codex"]
        local = state.read(self.target)
        result = self.original if restoring else self.extended
        self.assertEqual(local, result if after else before)
        if not after:
            self.assertEqual(local.stamp, before.stamp)
        self.assertEqual(entry.previous(), self.original)
        self.assertIsNotNone(entry.prepared)
        if restoring:
            self.assertEqual(entry.phase, "removing")
            self.assertEqual(entry.published, before.stamp)
            self.assertEqual(entry.outcome(local), "removed" if after else "pending removal")
        else:
            self.assertEqual(entry.phase, "installing")
            self.assertEqual(entry.prior_stamp, before.stamp)
            self.assertIsNone(entry.published)
            self.assertIsNone(entry.observed)
            if after:
                if local.birth is None:
                    self.assert_unconfirmed()
                    return
                self.assertEqual(entry.prepared, local.birth)
            self.assertEqual(entry.outcome(local), "installed" if after else "pending installation")

        with patch.object(os, "replace", wraps=os.replace) as replace:
            if restoring:
                self.restore()
            else:
                self.extend()
        replacements = [call for call in replace.call_args_list if call.args[1] == self.target]
        self.assertEqual(len(replacements), 0 if after else 1)
        if after:
            self.assertTrue(state.same_file(local, state.read(self.target)))
        if not restoring:
            self.restore()

    def check_exit(self, *, restoring, after):
        if restoring:
            self.extend()
        before = state.read(self.target)
        name = self.exit_at_replace(restoring=restoring, after=after)
        journal = self.journal()
        local = state.read(self.target)
        if after:
            foreign = state.File(b"other owner\n", 0o604)
            with name.open("xb") as stream:
                stream.write(foreign.data)
            name.chmod(foreign.mode)
            expected = foreign
        else:
            expected = self.original if restoring else self.extended
        staged = state.read(name)
        self.assertEqual(staged, expected)
        with self.assertRaises(state.StorageError) as refused:
            state.inspect_destination(self.target, journal.location(self.target))
        message = str(refused.exception)
        self.assertIn("Project .codex/hooks.json has a staging name", message)
        self.assertIn("Preserve all names", message)
        self.assertIn("owner reconcile", message)
        self.assertIn(state._prefix(self.target) + "*", message)
        self.assertTrue(state.same_file(local, state.read(self.target)))
        self.assertTrue(state.same_file(staged, state.read(name)))
        self.assertEqual(self.journal().binding, journal.binding)

        # Only the fixture knows who left or reoccupied this exact name.
        preserved = self.root / "preserved"
        name.rename(preserved)
        self.retry(before, restoring=restoring, after=after)
        self.assertEqual(state.read(preserved), expected)
        self.assertEqual(state.read(preserved).node, staged.node)

    def test_exit_before_extending_registration(self):
        self.check_exit(restoring=False, after=False)

    def test_exit_after_extending_registration(self):
        self.check_exit(restoring=False, after=True)

    def test_exit_after_extending_registration_without_birth_evidence(self):
        with patch.object(state, "_birth", return_value=None):
            self.check_exit(restoring=False, after=True)

    def test_exit_before_restoring_registration(self):
        self.check_exit(restoring=True, after=False)

    def test_exit_after_restoring_registration(self):
        self.check_exit(restoring=True, after=True)

    def test_identical_copy_after_extension_exit_is_never_claimed(self):
        self.exit_at_replace(restoring=False, after=True)
        published = self.target.rename(self.root / "published")
        shutil.copy2(published, self.target)
        self.assertNotEqual(state.read(published).node, state.read(self.target).node)
        self.assert_unconfirmed()
        self.assertEqual(state.read(published), self.extended)

    def check_denied_read(self, *, restoring, after):
        if restoring:
            self.extend()
        before = state.read(self.target)
        native_open = os.open
        denied = PermissionError(errno.EACCES, "registration read denied")
        prefix = state._prefix(self.target)

        def open_file(path, flags, *args, **kwargs):
            if path == self.target and flags & os.O_ACCMODE == os.O_RDONLY:
                if after:
                    if self.target.stat().st_ino != before.node[1]:
                        raise denied
                elif any(p.name.startswith(prefix) for p in self.target.parent.iterdir()):
                    raise denied
            return native_open(path, flags, *args, **kwargs)

        stage = "publication readback" if after else "publication check"
        with patch.object(os, "open", open_file), self.assertRaises(state.StorageError) as refused:
            self.change(restoring=restoring)
        self.assertIs(refused.exception.__cause__, denied)
        self.assertIn(f"Project .codex/hooks.json {stage} outcome unknown", str(refused.exception))
        self.assertIn("reconcile before retry", str(refused.exception))
        self.retry(before, restoring=restoring, after=after)

    def test_denied_reads_during_extension(self):
        for after in (False, True):
            with self.subTest(after=after):
                self.check_denied_read(restoring=False, after=after)

    def test_denied_reads_during_restoration(self):
        for after in (False, True):
            with self.subTest(after=after):
                self.check_denied_read(restoring=True, after=after)


if __name__ == "__main__":
    unittest.main()
