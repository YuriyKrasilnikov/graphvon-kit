"""Offline transfer from a published installation to a local candidate.

Use original archives for released inputs and isolated local candidates.
Published Alpha round trips use the original archives and saved REST responses.
Local candidates do not establish a publication or recipient acceptance.
"""

from contextlib import chdir, redirect_stdout
from dataclasses import asdict, replace
from functools import cache
from io import StringIO
import json
import os
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import test_obtain as entry
import test_transition as pair
from graphvon import adopt, transition


PRIOR = "0.5.1"
DESTINATION = "0.6.0"
ORDERED = "0.6.2"
ALPHA = "0.6.2a1"
ALPHA2 = "0.6.2a2"
ALPHA3 = "0.6.2a3"
ALPHA4 = "0.6.2a4"
ALPHA5 = "0.6.2a5"
ALPHA6 = "0.6.2a6"
BETA = "0.6.2b1"
SHARED = "0.5.0"


@cache
def candidate(version=DESTINATION, *, preview=False):
    return entry.fixture(version, preview)


def reader(home):
    path, = (home / "venv/lib").glob("python*/site-packages/graphvon/contracts.py")
    return path


class ClientTests(unittest.TestCase):
    def test_selects_the_compatible_client_in_each_direction(self):
        for earlier, client in ((transition.DIRECT_050, transition.DIRECT_051),
                                (transition.DIRECT_051, "a" * 64),
                                (transition.DIRECT_052, "a" * 64),
                                (transition.DIRECT_060, "a" * 64)):
            self.assertTrue(transition._reverse_transition(client, earlier))
            self.assertFalse(transition._reverse_transition(earlier, client))

    def test_hotfix_requires_the_selected_060_client_and_matching_adoption_readers(self):
        old = transition.Installation(Path("old"), transition.Runtime("0.5.2", Path("old"), "old/python"))
        new = transition.Installation(Path("new"), transition.Runtime(DESTINATION, Path("new"), "new/python"))
        selection = SimpleNamespace(project_roles=False, needs_profile=False)
        earlier = {"manifest": transition.DIRECT_052}
        current = {"manifest": "a" * 64}

        with patch.object(transition.Runtime, "selected", return_value=old.runtime):
            with self.assertRaisesRegex(transition.Refusal, "newer transition client"):
                transition._check_readers(old, new, earlier, current, selection)
        wrong = transition.Installation(Path("new"), transition.Runtime("0.6.1", Path("new"), "new/python"))
        with patch.object(transition.Runtime, "selected", return_value=wrong.runtime):
            with self.assertRaisesRegex(transition.Refusal, "0.6.0 client"):
                transition._check_readers(wrong, old, current, earlier, selection)

        def contents(path):
            return b"changed" if path == Path("new/adopt.py") else b"original"

        with (patch.object(transition.Runtime, "selected", return_value=new.runtime),
              patch.object(Path, "read_bytes", contents),
              self.assertRaisesRegex(transition.Refusal, "adopt.py")):
            transition._check_readers(old, new, earlier, current, selection)

    def test_skip_must_apply_the_data_change_even_when_the_list_of_versions_is_correct(self):
        # An isolated conversion example. This does not claim that released schemas need this change.
        identity = {"mode": 0o644, "sha256": "a" * 64}
        original = transition.Entry("policy.toml", "project", "policy.toml", "0.5.0",
                                    "b" * 40, transition.DIRECT_050, "c" * 64, {},
                                    identity, identity, identity, observed=identity, phase="installed")
        selected = SimpleNamespace(method="policy.toml", project_roles={}, codex=False,
                                   needs_profile=False, handlers={})
        initial = {"method": original}
        path = transition._migration_path("0.5.0", "0.6.1")
        self.assertEqual([c.version for c in path], ["0.5.0", "0.5.1", "0.5.2", "0.6.0", "0.6.1"])

        def bind_source(state):
            method = state["method"]
            return {"method": replace(method, dependencies={"source": method.supplied["sha256"]})}

        def require_source(state, selection):
            if state["method"].dependencies != {"source": "a" * 64}:
                raise transition.Refusal("Missing source evidence.")

        def bind_choice(state):
            method = state["method"]
            return {"method": replace(method, dependencies={**method.dependencies, "choice": method.choice})}

        first = replace(path[1], forward=bind_source, validate=require_source)
        second = replace(path[2], forward=bind_choice)
        route = (path[0], first, second, *path[3:])
        expected = {"method": replace(original, dependencies={"source": "a" * 64, "choice": "c" * 64})}
        self.assertEqual(transition._migrate(route, initial, selected), expected)
        self.assertEqual(initial["method"].dependencies, {})
        omitted = replace(first, forward=lambda state: state)
        with self.assertRaisesRegex(transition.Refusal, "Missing source evidence"):
            transition._migrate((path[0], omitted, *route[2:]), initial, selected)
        self.assertEqual(initial["method"].dependencies, {})

    def test_ordered_client_requires_the_original_manifest_and_its_own_selected_runtime(self):
        old = transition.Installation(Path("old"), transition.Runtime("0.6.0", Path("old"), "old/python"))
        package = Path(transition.__file__).resolve().parent
        new = transition.Installation(Path("new"), transition.Runtime(ORDERED, package, "new/python"))
        selection = SimpleNamespace(project_roles=False, needs_profile=False)
        before = {"version": "0.6.0", "manifest": transition.DIRECT_060}
        after = {"version": ORDERED, "manifest": "a" * 64}
        with (patch.object(transition.Runtime, "selected", return_value=old.runtime),
              self.assertRaisesRegex(transition.Refusal, "migration client")):
            transition._check_readers(old, new, before, after, selection)
        with (patch.object(transition.Runtime, "selected", return_value=new.runtime),
              self.assertRaisesRegex(transition.Refusal, "verified original")):
            transition._check_readers(old, new, {**before, "manifest": "b" * 64}, after, selection)

        def contents(path):
            return b"changed" if path == Path("old/adopt.py") else b"original"

        with (patch.object(transition.Runtime, "selected", return_value=new.runtime),
              patch.object(Path, "read_bytes", contents),
              self.assertRaisesRegex(transition.Refusal, "adopt.py")):
            transition._check_readers(new, old, after, before, selection)


class _ObtainFixtures(unittest.TestCase):
    destination = DESTINATION
    setUp = entry.ObtainTests.setUp
    supply_release = entry.ObtainTests.supply_release
    git = entry.ObtainTests.git
    call = entry.ObtainTests.call
    switch = entry.ObtainTests.switch
    install_preview = entry.EarlierObtainTests.install_preview
    manual_inputs = entry.EarlierObtainTests.manual_inputs
    command_timeout = 300

    def pinned_inputs(self, *options, previous=PRIOR):
        channel = "--preview" if self.preview[0]["prerelease"] else "--stable"
        self.call(channel, previous, "--git", *options, "--record", self.metadata, "--offline", self.supply,
                  "--apply", reply="apply\n", status=1, umask=0o022)
        self.git(self.root, "add", "--", ".graphvon")
        initial, = self.storage.iterdir()
        return initial, ("--stable", self.destination, "--record", self.supply_release(self.stable),
                         "--offline", self.supply)

    def _omit_storage_birth(self, folder):
        birth = entry.adoption_state._birth

        def no_directory_birth(fd, info):
            # Only the preparation volume lacks directory birth times. Keep
            # the original checkout and pin identities and real file stamps.
            if stat.S_ISDIR(info.st_mode):
                path = Path(os.readlink(f"/proc/self/fd/{fd}"))
                if path in (self.storage, self.base / "prior-empty-directory") or path.is_relative_to(folder):
                    return None
            return birth(fd, info)

        self.enterContext(chdir(self.root))
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.object(entry.adoption_state, "_birth", no_directory_birth))
        self.enterContext(patch.object(entry.obtain, "_birth", no_directory_birth))
        self.assertIsNone(entry.obtain._directory(self.storage)[2])

    def _reject_unproved_switch(self, args, reason):
        before = entry.snapshot(self.root), entry.snapshot(self.storage)
        with (patch.object(entry.obtain._Choice, "stage", side_effect=AssertionError("unexpected staging")),
              patch.object(entry.obtain, "_prepare", side_effect=AssertionError("unexpected installation")),
              patch.object(entry.obtain, "_transition", side_effect=AssertionError("unexpected transfer")),
              patch("builtins.input", side_effect=AssertionError("unexpected approval")),
              self.assertRaisesRegex(entry.Refusal, reason)):
            entry.obtain._run(args)
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(self.storage)), before)

    def interrupt(self, boundary, *inputs, umask=-1):
        script = f"""
import os, sys
sys.path.insert(0, {str(self.entry.parent.parent)!r})
from graphvon import obtain
boundary = {boundary!r}
def interrupt(*args, **kwargs):
    os._exit(73)
if boundary == 'before pin':
    save = obtain._save_record
    def stop(home, directory, name, data, **kwargs):
        if name == 'pin.json' and 'manual' in data:
            interrupt()
        return save(home, directory, name, data, **kwargs)
    obtain._save_record = stop
elif boundary == 'after pin':
    obtain._switch = interrupt
elif boundary == 'before approval':
    obtain._confirm = interrupt
elif boundary in ('discard pin', 'discard selection'):
    removed = 'pin.json' if boundary == 'discard pin' else 'selection.json'
    change = obtain._change
    def stop(path, before, after, **kwargs):
        result = change(path, before, after, **kwargs)
        if path.name == removed and after is None:
            interrupt()
        return result
    obtain._change = stop
elif boundary == 'target selection':
    obtain._install = interrupt
elif boundary == 'discard target':
    discard = obtain.Preparation.discard
    def stop(self, *args, **kwargs):
        discard(self, *args, **kwargs)
        interrupt()
    obtain.Preparation.discard = stop
else:
    raise ValueError(boundary)
raise SystemExit(obtain.main())
"""
        result = subprocess.run([sys.executable, "-I", "-B", "-c", script, "--switch", *inputs],
                                env=self.env, cwd=self.root, capture_output=True, text=True,
                                timeout=self.command_timeout, umask=umask)
        self.assertEqual(result.returncode, 73, result.stderr + result.stdout)
        return result

    def events(self):
        message = self.base / "manual-message"
        message.write_text("Explain the change\n")
        rejected = self.git(self.root, "hook", "run", "commit-msg", "--", str(message), status=1)
        self.assertIn("Missing commit section 'Why'", rejected.stderr)
        message.write_text("Explain the change\n\nWhy: Keep the project decision.\n")
        for event in ("pre-commit", "commit-msg"):
            args = ("--", str(message)) if event == "commit-msg" else ()
            result = self.git(self.root, "hook", "run", event, *args)
            self.assertIn(f"graphvon {event}: passed", result.stderr)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_050_ARCHIVE") and os.environ.get("GRAPHVON_TEST_051_ARCHIVE"),
                     "Supply the published 0.5.0 and 0.5.1 archives")
class HistoricalUpdateTests(_ObtainFixtures):
    @classmethod
    def setUpClass(cls):
        cls.preview = entry.original_fixture("0.5.0")
        cls.stable = entry.original_fixture("0.5.1")
        cls.cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()

    def check_launcher(self, result, original, target):
        rows = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
        report, = [row for row in rows if "plan" in row]
        self.assertEqual(report["entry"]["python"], sys.executable)
        self.assertEqual(report["executors"]["transition"], sys.executable)
        plan = report["plan"]
        self.assertEqual((plan["from"]["manifest"], plan["to"]["manifest"]), (original, target))
        self.assertEqual(plan["status"], "ready")

    def test_both_published_kits_use_the_new_launcher_even_on_return(self):
        manual, selection, request, takeover = self.manual_inputs(
            previous="0.5.0", destination="0.5.1", umask=0o077,
        )
        target = "--preview", *request[1:]
        source = reader(manual)
        self.assertEqual(stat.S_IMODE(source.stat().st_mode), 0o600)
        self.assertEqual(source.stat().st_uid, os.geteuid())
        before = entry.snapshot(self.root), entry.snapshot(manual), pair.observed(selection)
        # Observe the control before declining, while the actual installed
        # target is still available for comparison.
        control = self.interrupt("before approval", *target, *takeover, umask=0o077)
        self.check_launcher(control, transition.DIRECT_050, transition.DIRECT_051)
        prepared, = self.storage.glob("*.versions/0.5.1")
        control_reader = reader(prepared)
        self.assertEqual(stat.S_IMODE(control_reader.stat().st_mode), 0o600)
        self.assertEqual(control_reader.stat().st_uid, source.stat().st_uid)
        self.assertEqual(control_reader.read_bytes(), source.read_bytes())
        self.switch(*target, *takeover, reply=None, umask=0o077)
        self.assertEqual(list(self.storage.glob("*")), [])
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(manual), pair.observed(selection)), before)

        preview = self.switch(*target, *takeover, reply=None, umask=0o022)
        self.check_launcher(preview, transition.DIRECT_050, transition.DIRECT_051)
        self.assertEqual(list(self.storage.glob("*")), [])
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(manual), pair.observed(selection)), before)
        result = self.switch(*target, *takeover, umask=0o022)
        self.check_launcher(result, transition.DIRECT_050, transition.DIRECT_051)
        active = json.loads(result.stdout.splitlines()[-1])
        self.assertEqual(active["status"], "switched")
        updated = Path(active["python"]).parents[2]
        installed = reader(updated)
        self.assertEqual(stat.S_IMODE(installed.stat().st_mode), 0o644)
        self.assertEqual(installed.stat().st_uid, source.stat().st_uid)
        self.assertEqual(installed.read_bytes(), source.read_bytes())
        note = self.root / "note.md"
        saved = note.read_bytes()
        note.write_text("Missing required heading.\n")
        self.git(self.root, "add", "--", note.name)
        note.write_bytes(saved)
        refused = self.git(self.root, "hook", "run", "pre-commit", status=1)
        self.assertIn("graphvon pre-commit: blocked", refused.stderr)
        self.git(self.root, "add", "--", note.name)
        self.events()
        shutil.rmtree(self.supply)
        self.metadata.unlink()
        target[3].unlink()
        back = self.switch("--preview", "0.5.0", repeat=True)
        self.check_launcher(back, transition.DIRECT_051, transition.DIRECT_050)
        self.assertEqual(json.loads(back.stdout.splitlines()[-1])["python"], str(manual / "venv/bin/python"))
        self.assertEqual((entry.snapshot(manual), pair.observed(selection)), before[1:])
        self.assertEqual(stat.S_IMODE(installed.stat().st_mode), 0o644)
        self.events()


class _ManualRoundTrip:
    @classmethod
    def setUpClass(cls):
        cls.preview = entry.original_fixture(cls.previous)
        cls.stable = candidate(cls.destination)
        cls.cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()

    def test_mixed_modes_manual_takeover_return_and_repeat_without_supply(self):
        manual, selection, target, takeover = self.manual_inputs(
            previous=self.previous, destination=self.destination, umask=0o077,
        )
        source = reader(manual)
        self.assertEqual(stat.S_IMODE(source.stat().st_mode), 0o600)
        self.assertEqual(source.stat().st_uid, os.geteuid())
        before = entry.snapshot(self.root), entry.snapshot(manual), pair.observed(selection)
        for mask in (0o077, 0o022):
            with self.subTest(umask=oct(mask)):
                preview = self.switch(*target, *takeover, umask=mask, reply=None)
                reports = [json.loads(line) for line in preview.stdout.splitlines() if line.startswith("{")]
                plan, = [row["plan"] for row in reports if "plan" in row]
                self.assertEqual(plan["status"], "ready")
                self.assertEqual(plan["from"]["manifest"], self.manifest)
                if self.destination != DESTINATION:
                    self.assertEqual(plan["migration_path"], self.expected_path())
                staging, = [row["preparation"] for row in reports
                            if row.get("preparation", {}).get("directory", "").endswith("/" + self.destination)]
                self.assertEqual(staging["owner_uid"], os.geteuid())
                self.assertTrue(staging["lifetime"])
                self.assertEqual((entry.snapshot(self.root), entry.snapshot(manual), pair.observed(selection)), before)
                self.assertFalse(self.storage.exists())

        result = self.switch(*target, *takeover, umask=0o022)
        active = json.loads(result.stdout.splitlines()[-1])
        self.assertEqual(active["status"], "switched")
        updated = Path(active["python"]).parents[2]
        installed = reader(updated)
        self.assertEqual(stat.S_IMODE(installed.stat().st_mode), 0o644)
        self.assertEqual(installed.stat().st_uid, source.stat().st_uid)
        self.assertEqual(installed.read_bytes(), source.read_bytes())
        self.assertEqual((updated / "selection.json").read_bytes(), selection.read_bytes())
        self.assertEqual(set(self.storage.rglob("venv")), {updated / "venv"})
        self.events()
        shutil.rmtree(self.supply)
        self.metadata.unlink()
        target[3].unlink()
        channel = "--preview" if self.preview[0]["prerelease"] else "--stable"
        for request, python in (((channel, self.previous), manual / "venv/bin/python"),
                                (("--stable", self.destination), updated / "venv/bin/python")):
            output = self.switch(*request, repeat=True).stdout.splitlines()
            reports = [json.loads(line) for line in output if line.startswith("{")]
            executors, = [row["executors"] for row in reports if "executors" in row]
            self.assertEqual(executors["transition"], str(updated / "venv/bin/python"))
            switched = reports[-1]
            self.assertEqual((switched["status"], switched["python"]), ("switched", str(python)))
            saved = entry.snapshot(self.storage), entry.snapshot(self.root)
            current = json.loads(self.switch(*request, repeat=True).stdout.splitlines()[-1])
            self.assertEqual(current["status"], "current")
            self.assertEqual((entry.snapshot(self.storage), entry.snapshot(self.root)), saved)
            self.assertEqual((entry.snapshot(manual), pair.observed(selection)), before[1:])
            self.events()


class _OrderedRoundTrip(_ManualRoundTrip):
    destination = ORDERED
    compare = entry.ObtainTests.compare
    assert_active = entry.ObtainTests.assert_active
    interrupt_switch = entry.ObtainTests.interrupt_switch

    def expected_path(self):
        versions = pair.MigrationTests.versions
        return list(versions[versions.index(self.previous):])

    def test_pin_uses_only_the_two_endpoints_and_returns_offline(self):
        initial, target = self.pinned_inputs(previous=self.previous)
        channel = "--preview" if self.preview[0]["prerelease"] else "--stable"
        previous = channel, self.previous, "--record", self.metadata
        updated = initial.with_suffix(".versions") / self.destination
        saved = entry.snapshot(initial)
        self.assertEqual(entry.build.sha256((initial / "bundle/manifest.json").read_bytes()), self.manifest)
        versions = self.expected_path()
        for request, home, path in ((target, updated, versions), (previous, initial, versions[::-1]),
                                    (target[:4], updated, versions)):
            with self.subTest(request=request[:2]):
                result = self.switch(*request, repeat=request != target)
                rows = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
                report, = [row for row in rows if "plan" in row]
                self.assertEqual(report["plan"]["migration_path"], path)
                self.assertEqual(report["executors"]["transition"], str(updated / "venv/bin/python"))
                self.assertEqual(rows[-1]["status"], "switched")
                if request == target:
                    shutil.rmtree(self.supply)
                self.assertEqual(set(self.storage.rglob("venv")), {initial / "venv", updated / "venv"})
                self.assertEqual((updated / "selection.json").read_bytes(), (initial / "selection.json").read_bytes())
                self.assert_active(home, request[:4])
                before = entry.snapshot(self.base)
                current = self.switch(*request[:2], repeat=True)
                self.assertEqual(json.loads(current.stdout.splitlines()[-1])["status"], "current")
                self.assertEqual(entry.snapshot(self.base), before)
                self.assertEqual(entry.snapshot(initial), saved)


class FutureStableTests(_OrderedRoundTrip, _ObtainFixtures):
    """Exercise a newly published stable through the normal entry and installed clients."""

    previous = ORDERED
    destination = "0.6.3"

    @classmethod
    def setUpClass(cls):
        cls.preview = candidate(cls.previous)
        cls.manifest = entry.build.sha256(cls.preview[1]["manifest.json"])
        source = (entry.ROOT / "src/graphvon/transition.py").read_text()
        head, guard, tail = source.rpartition('\nif __name__ == "__main__":')
        if not guard:
            raise AssertionError("Missing transition entry point")
        # The next wheel adds just the verified origin and one adjacent step.
        # A selected client exercises a change the existing writer cannot represent.
        extension = f"""
_DIRECT["{cls.previous}"] = _Published({cls.manifest!r}, False)

def _upgrade(state):
    if "codex" in state:
        state["method"].dependencies["client_definition"] = state["codex"].supplied["sha256"]
    return state

def _restore(state):
    state["method"].dependencies.pop("client_definition", None)
    return state

_CONTRACTS += (_Contract("{cls.previous}", "{cls.destination}", _v2, _upgrade, _restore),)
"""
        cls.module = (head + extension + guard + tail).encode()
        cls.stable = entry.fixture(cls.destination, False, transition_source=cls.module)
        cls.cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()

    def setUp(self):
        super().setUp()
        self.entry.with_name("transition.py").write_bytes(self.module)

    def expected_path(self):
        return [self.previous, self.destination]

    def test_unpublishable_conversion_holds_before_intent(self):
        manual, selection, target, takeover = self.manual_inputs(
            previous=self.previous, destination=self.destination, codex=True,
        )
        before = entry.snapshot(self.root), entry.snapshot(manual), pair.observed(selection)
        refused = self.switch(*target, *takeover, reply=None, status=2)
        self.assertIn("Cannot publish the migrated method", refused.stderr)
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(manual), pair.observed(selection)), before)
        self.assertFalse(self.storage.exists())


def published_alpha(version):
    record = entry.original_record(version)
    metadata, files, archive = entry.original_fixture(version)
    # The record is independent of the inventory derived from the verified tar.
    received = json.loads(record.read_bytes())
    if entry.obtain.Release.select(received, version, True) != entry.obtain.Release.select(metadata, version, True):
        raise ValueError("The Alpha record and the published kit disagree.")
    return record, (received, files, archive)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A1_ARCHIVE") and os.environ.get("GRAPHVON_TEST_062A2_ARCHIVE"),
                     "Supply both published Alpha archives")
class PublishedAlphaTests(_ObtainFixtures):
    """Preserve the original Alpha 1 to Alpha 2 route with both actual kits."""

    compare = entry.ObtainTests.compare
    assert_active = entry.ObtainTests.assert_active

    @classmethod
    def setUpClass(cls):
        cls.alpha_record, cls.preview = published_alpha(ALPHA)
        cls.alpha2_record, cls.alpha2 = published_alpha(ALPHA2)
        cls.cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()

    def test_published_alpha1_rejects_a_different_manifest_then_switches_to_alpha2_and_back(self):
        # The fixture lays out the original tar and checksum. The CLI consumes
        # the saved release response, whose assets can arrive in any order.
        actual = entry.obtain.Release.select(json.loads(self.alpha_record.read_bytes()), ALPHA, True)
        self.assertEqual(actual.archive_sha256, entry.build.sha256(self.preview[2]))
        registered = transition._DIRECT[ALPHA]
        self.assertEqual((transition._PREVIEW_STATE[ALPHA], transition._PREVIEW_STATE[ALPHA2]), (ORDERED, ORDERED))
        self.assertIs(registered.preview, True)
        self.assertEqual(registered.archive, actual.archive_sha256)
        self.assertEqual(registered.manifest, entry.build.sha256(self.preview[1]["manifest.json"]))
        start = ("--preview", ALPHA, "--record", self.alpha_record)
        self.call(*start, "--git", "--offline", self.supply, "--apply", reply="apply\n", status=1)
        self.git(self.root, "add", "--", ".graphvon")
        initial, = self.storage.iterdir()
        self.assert_active(initial, start)
        original = entry.snapshot(initial)
        pin = entry.obtain._pin_identity(initial)
        self.assertEqual(entry.obtain._record(initial, "pin.json")["release"], asdict(actual))
        self.assertEqual(entry.build.sha256((initial / "bundle/manifest.json").read_bytes()), registered.manifest)
        self.supply_release(self.alpha2)
        target_record = self.alpha2_record
        target_manifest = entry.build.sha256(self.alpha2[1]["manifest.json"])
        self.assertEqual(transition._DIRECT[ALPHA2].manifest, target_manifest)
        self.assertEqual(transition._DIRECT[ALPHA2].archive, entry.build.sha256(self.alpha2[2]))
        self.assertNotEqual(target_manifest, registered.manifest)
        folder = initial.with_suffix(".versions")
        updated = folder / ALPHA2

        target_release = entry.obtain.Release.select(json.loads(target_record.read_bytes()), ALPHA2, True)
        trusted = entry.obtain.read(target_record)
        self.assertTrue(entry.obtain._live_preparation_release(actual, target_release, trusted))
        self.assertFalse(entry.obtain._live_preparation_release(actual, target_release, None))

        # Inject a byte change only when the migration reader reopens the
        # original manifest. Neither the release registry nor the pin changes.
        verify = entry.obtain._check_migration
        original_read = adopt.read
        manifest = initial / "bundle/manifest.json"

        mismatched = []

        def changed(path):
            file = original_read(path)
            if path == manifest:
                mismatched.append(path)
                return replace(file, data=file.data + b"\n")
            return file

        def recheck(*args, **kwargs):
            with patch.object(adopt, "read", changed):
                return verify(*args, **kwargs)

        args = SimpleNamespace(switch=True, coordinated=True, version=ALPHA2, preview=True,
                               offline=self.supply, record=target_record, git=False, profile=None)
        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch.object(entry.obtain, "_check_migration", recheck),
              patch.object(Path, "mkdir", side_effect=AssertionError("unexpected preparation directory"))):
            self._reject_unproved_switch(args, "published original kit")
        self.assertIn(manifest, mismatched)
        self.assertIs(transition._DIRECT[ALPHA], registered)
        self.assertFalse(os.path.lexists(folder))
        self.assertFalse(os.path.lexists(initial.with_suffix(".switch")))

        target = ("--preview", ALPHA2, "--record", target_record)
        for request, home, source, destination in (
                (target, updated, registered.manifest, target_manifest),
                (start, initial, target_manifest, registered.manifest)):
            with self.subTest(version=request[1]):
                result = (self.switch(*target, "--offline", self.supply) if home == updated else
                          self.switch(*start[:2], repeat=True))
                rows = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
                review, = [row for row in rows if "plan" in row]
                plan = review["plan"]
                self.assertEqual(plan["migration_path"], [ORDERED])
                self.assertEqual((plan["from"]["version"], plan["to"]["version"]),
                                 (ALPHA, ALPHA2) if home == updated else (ALPHA2, ALPHA))
                self.assertEqual((plan["from"]["manifest"], plan["to"]["manifest"]), (source, destination))
                self.assertEqual(review["executors"]["transition"], str(updated / "venv/bin/python"))
                self.assertEqual(rows[-1]["status"], "switched")
                self.assertEqual(rows[-1]["release"]["version"], request[1])
                self.assertIs(rows[-1]["release"]["preview"], True)
                self.assert_active(home, request)
                choice = entry.obtain._Choice.load(initial)
                self.assertEqual(choice.active, ALPHA2 if home == updated else "initial")
                self.assertIsNone(choice.pending)
                self.assertEqual(choice.pins, {"initial": pin, ALPHA2: entry.obtain._pin_identity(updated)})
                self.assertEqual(entry.snapshot(initial), original)
                self.assertEqual(set(self.storage.rglob("venv")), {initial / "venv", updated / "venv"})
                if home == updated:
                    self.supply.rename(self.base / "unavailable-supply")
        self.assertEqual(entry.obtain._pin_identity(initial), pin)


class _PublishedAlphaTransfer(_ObtainFixtures):
    """Use the original source, installer and migration registry, including on return."""

    compare = entry.ObtainTests.compare
    assert_active = entry.ObtainTests.assert_active

    @classmethod
    def setUpClass(cls):
        cls.alpha_record, cls.preview = published_alpha(cls.origin)
        cls.cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()

    def transfer(self, version, *, preview, return_offline=False, inspect_active=None):
        # No edits to the release registry, the entry script or either reader.
        registered = transition._DIRECT[self.origin]
        self.assertTrue(registered.preview)
        self.assertEqual(registered.manifest, entry.build.sha256(self.preview[1]["manifest.json"]))
        self.assertEqual(registered.archive, entry.build.sha256(self.preview[2]))
        start = ("--preview", self.origin, "--record", self.alpha_record)
        setup = self.call(*start, "--git", "--offline", self.supply, "--apply", reply="apply\n", status=1)
        self.assertIn("graphvon pre-commit: blocked", setup.stderr)
        self.assertIn("Missing from the staged tree", setup.stderr)
        self.git(self.root, "add", "--", ".graphvon")
        initial, = self.storage.iterdir()
        self.assert_active(initial, start)
        original = entry.snapshot(initial)
        pin = entry.obtain._pin_identity(initial)
        if inspect_active:
            inspect_active(initial, self.origin, "original")
        alpha = entry.obtain.Release.select(json.loads(self.alpha_record.read_bytes()), self.origin, True)
        self.assertEqual(entry.obtain._record(initial, "pin.json")["release"], asdict(alpha))

        # A released destination must come from its own archived bytes and
        # saved response. Only an unpublished destination uses a local build.
        if version in entry.ALPHA_INPUTS:
            offered, kit = published_alpha(version)
            self.supply_release(kit)
            publication = transition._DIRECT[version]
            self.assertEqual(publication.manifest, entry.build.sha256(kit[1]["manifest.json"]))
            self.assertEqual(publication.archive, entry.build.sha256(kit[2]))
        else:
            self.assertNotIn(version, transition._DIRECT)
            kit = candidate(version, preview=preview)
            offered = self.supply_release(kit)
        target = entry.obtain.Release.select(kit[0], version, preview)
        self.assertEqual({p.name for p in self.supply.glob("graphvon-*.tar")}, {alpha.archive, target.archive})
        self.assertTrue(entry.obtain._live_preparation_release(alpha, target, entry.obtain.read(offered)))
        self.assertFalse(entry.obtain._live_preparation_release(alpha, target, None))
        request = ("--preview" if preview else "--stable", version, "--record", offered)
        updated = initial.with_suffix(".versions") / version
        manifest = entry.build.sha256(kit[1]["manifest.json"])
        self.assertNotEqual(manifest, registered.manifest)
        self.assertNotEqual(target.wheel_sha256, alpha.wheel_sha256)

        def verify(result, old, new, source, destination, selected, home):
            rows = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
            review, = [row for row in rows if "plan" in row]
            self.assertEqual((review["source"], review["target"]), (asdict(old), asdict(new)))
            plan = review["plan"]
            self.assertEqual(plan["migration_path"], [ORDERED])
            for side, release, expected in (("from", old, source), ("to", new, destination)):
                self.assertEqual((plan[side]["version"], plan[side]["manifest"], plan[side]["wheel"]),
                                 (release.version, expected, release.wheel_sha256))
            self.assertEqual(review["executors"]["transition"], str(updated / "venv/bin/python"))
            self.assertEqual((rows[-1]["status"], rows[-1]["release"]), ("switched", asdict(new)))
            self.assertEqual(rows[-1]["python"], str(home / "venv/bin/python"))
            self.assertEqual(entry.obtain._record(home, "pin.json")["release"], asdict(new))
            choice = entry.obtain._Choice.load(initial)
            self.assertEqual(choice.active, "initial" if home == initial else version)
            self.assertIsNone(choice.pending)
            self.assertIsNone(choice.preparing)
            self.assertIsNone(choice.staging)
            self.assertEqual(choice.pins, {"initial": pin, version: entry.obtain._pin_identity(updated)})
            self.assertEqual(set(self.storage.rglob("venv")), {initial / "venv", updated / "venv"})
            self.assertEqual((updated / "selection.json").read_bytes(), (initial / "selection.json").read_bytes())
            self.assertEqual(entry.build.sha256((home / "bundle/manifest.json").read_bytes()), destination)
            self.assert_active(home, selected)
            self.assertEqual(entry.snapshot(initial), original)
            self.assertIs(transition._DIRECT[self.origin], registered)

        forward = self.switch(*request, "--offline", self.supply)
        verify(forward, alpha, target, registered.manifest, manifest, request, updated)
        if inspect_active:
            inspect_active(updated, version, "target")
        if return_offline:
            retained = entry.snapshot(updated)
            self.supply.rename(self.base / "unavailable-supply")
            # The return command has no --record, --offline, gh, uv or cache.
            back = self.switch(*start[:2], repeat=True)
            verify(back, target, alpha, manifest, registered.manifest, start, initial)
            if inspect_active:
                inspect_active(initial, self.origin, "returned")
            self.assertEqual(entry.snapshot(updated), retained)
            before = entry.snapshot(self.base)
            repeated = self.switch(*start[:2], repeat=True, reply=None)
            self.assertEqual(json.loads(repeated.stdout.splitlines()[-1])["status"], "current")
            self.assertEqual(entry.snapshot(self.base), before)



@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A2_ARCHIVE"), "Supply the published 0.6.2a2 archive")
class PublishedAlpha2Tests(_PublishedAlphaTransfer):
    origin = ALPHA2

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A3_ARCHIVE"), "Supply the published 0.6.2a3 archive")
    def test_alpha2_to_alpha3_and_back_to_retained_alpha2_offline(self):
        self.transfer(ALPHA3, preview=True, return_offline=True)

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A4_ARCHIVE"), "Supply the published 0.6.2a4 archive")
    def test_alpha2_to_alpha4_without_an_intermediate_supply(self):
        self.transfer(ALPHA4, preview=True)

    def test_alpha2_to_beta_and_back_to_retained_alpha2_offline(self):
        self.transfer(BETA, preview=True, return_offline=True)

    def test_alpha2_to_rc_without_beta(self):
        self.transfer("0.6.2rc1", preview=True)

    def test_alpha2_to_final_without_beta_or_rc(self):
        self.transfer(ORDERED, preview=False)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A3_ARCHIVE"), "Supply the published 0.6.2a3 archive")
class PublishedAlpha3Tests(_PublishedAlphaTransfer):
    origin = ALPHA3

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A4_ARCHIVE"), "Supply the published 0.6.2a4 archive")
    def test_alpha3_to_alpha4_and_back_to_retained_alpha3_offline(self):
        self.transfer(ALPHA4, preview=True, return_offline=True)

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A5_ARCHIVE"), "Supply the published 0.6.2a5 archive")
    def test_alpha3_to_alpha5_without_an_intermediate_supply(self):
        self.transfer(ALPHA5, preview=True)


class _PublishedFeedbackTransfer(_PublishedAlphaTransfer):
    """Feedback records survive a release switch. Permissions require a new decision."""

    def check_feedback(self, home, version, phase):
        # Exercise the installed reader at each endpoint. A new grant for a
        # new binding must not discard the earlier observation or relink it.
        def run(*args, module="feedback", status=0):
            result = subprocess.run([home / "venv/bin/python", "-I", "-B", "-m", "graphvon." + module, *args],
                                    cwd=self.root, env=self.env, capture_output=True, text=True,
                                    stdin=subprocess.DEVNULL, timeout=self.command_timeout)
            self.assertEqual(result.returncode, status, result.stderr or result.stdout)
            return json.loads(result.stdout)

        flags = run("status")
        self.assertFalse(flags["enabled"] or flags["review"])
        self.assertEqual(run("review", self.root, status=2)["status"], "unavailable")

        if phase == "original":
            self.assertEqual(run("enable")["status"], "enabled")
            checked = run("--check-git", "--preview", version, "--message", self.base / "message",
                          module="obtain")
            self.assertEqual(checked["status"], "observed")
            self.event, = run("report")["events"]
            self.assertEqual((self.event["version"], self.event["operation"], self.event["outcome"]),
                             (self.origin, "check_git", "ok"))
            self.note = run("note", "helpful", "--topic", "hooks", "--event", self.event["id"])
            self.assertEqual(self.note["event"], self.event["id"])
        else:
            report = run("report")
            self.assertEqual(report["events"], [self.event])
            self.assertEqual(report["notes"], [self.note] if phase == "target" else [self.note, self.other])
            self.assertEqual(run("enable")["status"], "enabled")
            self.assertFalse(run("status")["review"])
            if phase == "target":
                retry = ("--topic", "hooks", "--event", self.event["id"], "--id", self.note["id"])
                self.assertEqual(run("note", "helpful", *retry), self.note)
                self.assertEqual(run("note", "missed", *retry, status=2)["status"], "unavailable")
                self.other = run("note", "suggestion", "--topic", "upgrade")
                self.assertEqual(self.other["version"], self.feedback_target)

        self.assertEqual(run("grant")["status"], "granted")
        summary, = run("review", self.root)["projects"]
        self.assertEqual(summary["linked"], {"ok": {"helpful": 1}})
        self.assertEqual(summary["notes"], 1 if phase == "original" else 2)
        if phase == "returned":
            combined = run("combine", self.base / self.origin, self.base / self.feedback_target)
            self.assertEqual(combined["repeated_observations"], 2)
            self.assertEqual(combined["summary"]["events"], 1)
            self.assertEqual(combined["summary"]["notes"], 2)
            self.assertEqual(combined["summary"]["versions"], {self.origin: 2, self.feedback_target: 1})
            self.assertEqual(combined["summary"]["linked"], summary["linked"])
            return

        path = self.base / version
        preview = run("share", "--to", path)
        self.assertFalse(path.exists())
        self.assertEqual(preview["summary"]["format"], 2)
        self.assertEqual(run("share", "--to", path, "--approve", preview["plan_id"])["status"], "shared")
        self.assertEqual(json.loads(path.read_bytes()), preview["summary"])


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A4_ARCHIVE"), "Supply the published 0.6.2a4 archive")
class PublishedAlpha4Tests(_PublishedFeedbackTransfer):
    origin = ALPHA4
    feedback_target = ALPHA5

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A5_ARCHIVE"), "Supply the published 0.6.2a5 archive")
    def test_alpha4_to_alpha5_and_back_to_retained_alpha4_offline(self):
        self.transfer(ALPHA5, preview=True, return_offline=True, inspect_active=self.check_feedback)

    def test_alpha4_to_alpha6_without_an_intermediate_supply(self):
        self.transfer(ALPHA6, preview=True)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A5_ARCHIVE"), "Supply the published 0.6.2a5 archive")
class PublishedAlpha5Tests(_PublishedFeedbackTransfer):
    origin = ALPHA5
    feedback_target = ALPHA6

    def test_alpha5_to_alpha6_and_back_to_retained_alpha5_offline(self):
        self.transfer(ALPHA6, preview=True, return_offline=True, inspect_active=self.check_feedback)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_061_ARCHIVE"), "Supply the original stable 0.6.1 archive")
class PreviewRouteTests(_ObtainFixtures):
    """Rehearse with isolated test kits. No synthetic record qualifies a publication."""

    compare = entry.ObtainTests.compare
    assert_active = entry.ObtainTests.assert_active

    @classmethod
    def setUpClass(cls):
        cls.preview = entry.original_fixture("0.6.1")
        cls.cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()
        source = (entry.ROOT / "src/graphvon/transition.py").read_text()
        head, guard, tail = source.rpartition('\nif __name__ == "__main__":')
        if not guard:
            raise AssertionError("Missing transition entry point")
        # Published versions retain their own reader and archive. Extend only
        # the later test readers with identities from the preceding local builds.
        cls.kits = {}
        for version in (ALPHA, ALPHA2, ALPHA3, ALPHA4, ALPHA5):
            if os.environ.get("GRAPHVON_TEST_" + version.replace(".", "").upper() + "_ARCHIVE"):
                cls.kits[version] = entry.original_fixture(version)
        for version in (ALPHA6, BETA, "0.6.2rc1", ORDERED):
            preview = version != ORDERED
            module = (head + guard + tail).encode()
            kit = (candidate(ALPHA6, preview=True) if version == ALPHA6 else
                   entry.fixture(version, preview, transition_source=module))
            cls.kits[version] = kit
            if preview:
                manifest = entry.build.sha256(kit[1]["manifest.json"])
                archive = entry.build.sha256(kit[2])
                head += f"\n_DIRECT[{version!r}] = _Published({manifest!r}, True, {archive!r})\n"
        cls.entry_client = module

    def setUp(self):
        super().setUp()
        self.entry.with_name("transition.py").write_bytes(self.entry_client)

    def _start_without_birth(self):
        self.call("--stable", "0.6.1", "--git", "--record", self.metadata, "--offline", self.supply,
                  "--apply", reply="apply\n", status=1)
        self.git(self.root, "add", "--", ".graphvon")
        initial, = self.storage.iterdir()
        self.assertEqual(entry.build.sha256((initial / "bundle/manifest.json").read_bytes()), transition.DIRECT_061)
        self._omit_storage_birth(initial.with_suffix(".versions"))
        # The in-process entry needs the same test publications as the
        # separate entry script. Real publications remain untouched.
        origins = {version: transition._Published(entry.build.sha256(files["manifest.json"]), True,
                                                  entry.build.sha256(archive))
                   for version, (_, files, archive) in self.kits.items()
                   if version != ORDERED and version not in entry.ALPHA_INPUTS}
        self.enterContext(patch.dict(transition._DIRECT, origins))
        return initial

    def _offer_without_birth(self, version):
        return SimpleNamespace(switch=True, coordinated=True, version=version, preview=version != ORDERED,
                               offline=self.supply, record=self.supply_release(self.kits[version]),
                               git=False, profile=None)

    def _switch_without_birth(self, initial, args, previous, executor):
        folder = initial.with_suffix(".versions")
        target = folder / args.version
        with (redirect_stdout(StringIO()) as output, patch("builtins.input", return_value="switch") as decide):
            self.assertEqual(entry.obtain._run(args), 0)
        decide.assert_called_once()
        self.assertIn("Type switch", decide.call_args.args[0])
        rows = [json.loads(line) for line in output.getvalue().splitlines() if line.startswith("{")]
        report, = [row for row in rows if "plan" in row]
        plan = report["plan"]
        self.assertEqual((plan["from"]["version"], plan["to"]["version"]), (previous, args.version))
        self.assertEqual(plan["migration_path"], ["0.6.1", ORDERED] if previous == "0.6.1" else [ORDERED])
        self.assertEqual(report["executors"]["transition"], str(folder / executor / "venv/bin/python"))
        self.assertEqual(rows[-1]["status"], "switched")
        self.assertIs(rows[-1]["release"]["preview"], args.preview)
        self.assertEqual(rows[-1]["release"]["version"], args.version)
        self.assertIsNone(entry.obtain._directory(target)[2])
        choice = entry.obtain._Choice.load(initial)
        self.assertEqual(choice.active, args.version)
        self.assertIsNone(choice.staging)
        self.assertIsNone(choice.pending)
        self.assertIsNone(choice.preparing)
        self.assertEqual(choice.pins[args.version], entry.obtain._pin_identity(target))
        self.assertEqual((target / "selection.json").read_bytes(), (initial / "selection.json").read_bytes())
        manifest = entry.build.sha256(self.kits[args.version][1]["manifest.json"])
        journal = json.loads((self.root / ".git/graphvon/adoption/state.json").read_bytes())
        self.assertNotIn("release_change", journal)
        self.assertEqual(set(journal["items"]), {"license", "method", "profile", *entry.obtain.EVENTS})
        for item in journal["items"].values():
            self.assertEqual((item["release"], item["version"], item["phase"]), (manifest, args.version, "installed"))
        for event in entry.obtain.EVENTS:
            self.assertIn(str(target / "venv/bin/python"), (self.root / ".git/hooks" / event).read_text())

    def test_missing_birth_requires_an_explicit_record_and_the_selected_channel(self):
        initial = self._start_without_birth()
        final = self._offer_without_birth(ORDERED)
        # A valid catalogue response alone is not the independently retained record.
        with patch.object(entry.obtain, "_lookup", return_value=(self.kits[ORDERED][0], None)):
            self._reject_unproved_switch(SimpleNamespace(**{**vars(final), "record": None}),
                                         "Preparation recovery requires")
        wrong = self.base / "wrong-channel.json"
        wrong.write_text(json.dumps(dict(self.kits[ORDERED][0], prerelease=True)))
        self._reject_unproved_switch(SimpleNamespace(**{**vars(final), "record": wrong, "preview": True}),
                                     "channel")
        unknown = "0.6.2rc2"
        wrong.write_text(json.dumps(entry.record(unknown, True)))
        self._reject_unproved_switch(SimpleNamespace(**{**vars(final), "record": wrong,
                                                       "version": unknown, "preview": True}), "Missing migration")
        self._switch_without_birth(initial, final, "0.6.1", ORDERED)
        self.assertEqual(set(self.storage.rglob("venv")), {initial / "venv",
                                                           initial.with_suffix(".versions") / ORDERED / "venv"})

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A1_ARCHIVE"), "Supply the published 0.6.2a1 archive")
    def test_missing_birth_checks_each_origin_and_resumes_the_exact_final_pin(self):
        initial = self._start_without_birth()
        folder = initial.with_suffix(".versions")
        original = entry.snapshot(initial)
        alpha, rc = "0.6.2a1", "0.6.2rc1"
        first = self._offer_without_birth(alpha)
        # Keep the registered target, stage, revision and wheel fixed. Only
        # the proposed archive digest disagrees with the known publication.
        row = json.loads(first.record.read_bytes())
        expected = transition._DIRECT[alpha].archive
        self.assertEqual(entry.obtain.Release.select(row, alpha, True).archive_sha256, expected)
        other = entry.build.sha256(self.kits[rc][2])
        self.assertNotEqual(expected, other)
        row["body"] = row["body"].replace(expected, other)
        altered = self.base / "changed-target.json"
        altered.write_text(json.dumps(row))
        wrong = SimpleNamespace(**{**vars(first), "record": altered})
        self.assertFalse(os.path.lexists(folder))
        with patch.object(Path, "mkdir", side_effect=AssertionError("unexpected preparation directory")):
            self._reject_unproved_switch(wrong, "Target archive differs from the reviewed publication")
        self.assertFalse(os.path.lexists(folder))
        self._switch_without_birth(initial, first, "0.6.1", alpha)
        old = entry.snapshot(folder / alpha)
        next_offer = self._offer_without_birth(rc)
        self._switch_without_birth(initial, next_offer, alpha, rc)
        self.assertFalse((self.supply / "graphvon-0.6.2b1.tar").exists())
        self.assertFalse((folder / "0.6.2b1").exists())
        earlier = self.base / "unused-beta.json"
        earlier.write_text(json.dumps(self.kits["0.6.2b1"][0]))
        reverse = SimpleNamespace(**{**vars(next_offer), "version": "0.6.2b1", "record": earlier})
        self._reject_unproved_switch(reverse, "Preparation recovery requires")
        self.assertFalse((folder / "0.6.2b1").exists())

        # A separate recipient already uses its own 0.6.1 selection in this store.
        peer = self.base / "neighbor"
        self.git(self.base, "init", "--quiet", "--template=", str(peer))
        peer_selection = self.base / "neighbor.json"
        peer_selection.write_text(json.dumps(entry.obtain.GIT_ONLY | {
            "message": {"subject_required": True, "required_sections": ["Neighbor"]}}))
        known_homes = set(self.storage.iterdir())
        self.call("--stable", "0.6.1", "--profile", peer_selection, "--record", self.metadata,
                  "--offline", self.supply, "--apply", root=peer, reply="apply\n", status=1)
        self.git(peer, "add", "--", ".graphvon")
        peer_home, = set(self.storage.iterdir()) - known_homes
        profile = peer / ".git/graphvon/adoption/profile.json"
        prior = entry.obtain.read(profile)
        self.assertEqual(json.loads(prior.data)["message"]["required_sections"], ["Neighbor"])
        retained = entry.snapshot(peer), entry.snapshot(peer_home)

        def check_neighbor():
            self.assertTrue(entry.obtain.same_file(prior, entry.obtain.read(profile)))
            self.assertEqual((entry.snapshot(peer), entry.snapshot(peer_home)), retained)
            self.assertEqual(entry.snapshot(folder / alpha), old)

        final = self._offer_without_birth(ORDERED)
        area = folder / ORDERED
        before = entry.snapshot(self.root), entry.snapshot(folder / rc)

        # Inspect a real registration through an independently declared
        # settings source. A confirmed RC path must not hide a second
        # command that would consume the proposed stable installation.
        team = self.base / "team-hooks.json"
        settings = self.base / "settings.json"
        settings.write_text(json.dumps({"version": 1, "reviewed": [], "settings": {
            "user": str(self.home / ".codex/hooks.json"), "team": str(team)}}))
        final.codex_settings = settings

        def register(*editions):
            hooks = [{"type": "command", "command": shlex.join([
                str(folder / name / "venv/bin/python"), "-I", "-B", "-m", "graphvon.hook", "session-start",
            ])} for name in editions]
            team.write_text(json.dumps({"hooks": {"SessionStart": [{"hooks": hooks}]}}))

        register(rc, ORDERED)
        inventory, mixed = entry.obtain.read(settings), entry.obtain.read(team)
        self.assertFalse(os.path.lexists(area))
        self.assertNotIn(entry.obtain.PREPARATION, os.listxattr(folder))
        with patch.object(Path, "mkdir", side_effect=AssertionError("unexpected directory creation")):
            reason = r"Another registration at .*team-hooks\.json refers to the installation"
            self._reject_unproved_switch(final, reason)
        self.assertTrue(entry.obtain.same_file(mixed, entry.obtain.read(team)))
        self.assertTrue(entry.obtain.same_file(inventory, entry.obtain.read(settings)))
        self.assertFalse(os.path.lexists(area))
        self.assertNotIn(entry.obtain.PREPARATION, os.listxattr(folder))
        check_neighbor()

        # Remove only the fixture's reference to the target. The same
        # inventory, RC command and both active Git hooks remain in use.
        register(rc)
        kept = entry.obtain.read(team)
        saved_versions = entry.snapshot(folder)
        receipt = entry.obtain.read(initial.with_suffix(".switch"))
        with (redirect_stdout(StringIO()) as output, patch("builtins.input", return_value="") as decline,
              patch.object(entry.obtain, "_save_record", side_effect=AssertionError("unexpected pin"))):
            self.assertEqual(entry.obtain._run(final), 1)
        decline.assert_called_once()
        self.assertIn("Type switch", decline.call_args.args[0])
        rows = [json.loads(line) for line in output.getvalue().splitlines() if line.startswith("{")]
        plan, = [row["plan"] for row in rows if "plan" in row]
        self.assertEqual((plan["status"], plan["from"]["version"], plan["to"]["version"]),
                         ("ready", rc, ORDERED))
        self.assertFalse(os.path.lexists(area))
        self.assertNotIn(entry.obtain.PREPARATION, os.listxattr(folder))
        self.assertEqual(entry.snapshot(folder), saved_versions)
        self.assertTrue(entry.obtain.same_file(receipt, entry.obtain.read(initial.with_suffix(".switch"))))
        self.assertEqual(entry.obtain._Choice.load(initial).active, rc)
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(folder / rc)), before)
        self.assertTrue(entry.obtain.same_file(inventory, entry.obtain.read(settings)))
        self.assertTrue(entry.obtain.same_file(kept, entry.obtain.read(team)))
        check_neighbor()

        save = entry.obtain._save_record

        def interrupt(home, fd, name, data):
            self.assertEqual((home, name), (area, "pin.json"))
            save(home, fd, name, data)
            raise KeyboardInterrupt

        with (patch("builtins.input", return_value="switch"),
              patch.object(entry.obtain, "_save_record", side_effect=interrupt),
              self.assertRaises(KeyboardInterrupt)):
            entry.obtain._run(final)
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(folder / rc)), before)
        check_neighbor()
        pin = entry.obtain.read(area / "pin.json")
        self.assertIsNotNone(pin)
        marker = os.getxattr(folder, entry.obtain.PREPARATION)
        self.assertIsNone(json.loads(marker)["directory"])
        with patch.object(entry.obtain, "_lookup", return_value=(self.kits[ORDERED][0], None)):
            self._reject_unproved_switch(SimpleNamespace(**{**vars(final), "record": None}),
                                         "Approved preparation differs|trusted.*record")
        self.assertEqual(os.getxattr(folder, entry.obtain.PREPARATION), marker)
        check_neighbor()

        with (patch.object(entry.obtain, "_prepare", side_effect=AssertionError("unexpected reinstall")),
              patch.object(entry.obtain, "_save_record", side_effect=AssertionError("unexpected second pin"))):
            self._switch_without_birth(initial, final, rc, ORDERED)
            check_neighbor()
            self.assertTrue(entry.obtain.same_file(pin, entry.obtain.read(area / "pin.json")))
            # Returning to an already verified pin requires no new preparation.
            first.record = None
            with patch.object(entry.obtain, "_lookup", side_effect=AssertionError("unexpected lookup")):
                self._switch_without_birth(initial, first, ORDERED, ORDERED)
                unchanged = entry.snapshot(self.storage), entry.snapshot(self.root)
                with patch("builtins.input", side_effect=AssertionError("unexpected activation")):
                    self.assertEqual(entry.obtain._run(first), 0)
                self.assertEqual((entry.snapshot(self.storage), entry.snapshot(self.root)), unchanged)
        self.assertEqual(entry.snapshot(initial), original)
        check_neighbor()

    def test_missing_birth_lost_preview_before_pin_cannot_be_reused(self):
        initial = self._start_without_birth()
        beta, rc = "0.6.2b1", "0.6.2rc1"
        self._switch_without_birth(initial, self._offer_without_birth(beta), "0.6.1", beta)
        folder = initial.with_suffix(".versions")
        before = entry.snapshot(self.root), entry.snapshot(folder / beta)
        args = self._offer_without_birth(rc)
        # Vary only an unpublished fixture origin. Keep the published Alpha 1 entry intact.
        with patch.dict(transition._DIRECT):
            known = transition._DIRECT.pop(beta)
            self._reject_unproved_switch(args, "publication and channel")
            transition._DIRECT[beta] = replace(known, archive="0" * 64)
            self._reject_unproved_switch(args, "published")
            transition._DIRECT[beta] = replace(known, preview=False)
            self._reject_unproved_switch(args, "channel|published")
        with (patch("builtins.input", return_value="switch"),
              patch.object(entry.obtain, "_save_record", side_effect=KeyboardInterrupt) as publish,
              self.assertRaises(KeyboardInterrupt)):
            entry.obtain._run(args)
        publish.assert_called_once()
        self.assertEqual((publish.call_args.args[0], publish.call_args.args[2]), (folder / rc, "pin.json"))
        self.assertFalse(os.path.lexists(folder / rc / "pin.json"))
        self.assertEqual(entry.obtain._Choice.load(initial).preparing, rc)
        self._reject_unproved_switch(args, "Unconfirmed preparation directory")
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(folder / beta)), before)

    def _route(self, destinations):
        start = "0.6.1"
        self.call("--stable", start, "--git", "--record", self.metadata, "--offline", self.supply,
                  "--apply", reply="apply\n", status=1)
        self.git(self.root, "add", "--", ".graphvon")
        original, = self.storage.iterdir()
        records = {start: self.metadata}
        homes = {start: original}
        selected = start
        previous = entry.snapshot(original)
        for target, executor in destinations:
            with self.subTest(source=selected, target=target):
                channel = "--stable" if target in (start, "0.6.2") else "--preview"
                cached = target in records
                if not cached:
                    records[target] = self.supply_release(self.kits[target])
                    homes[target] = original.with_suffix(".versions") / target
                request = (channel, target, "--record", records[target])
                result = (self.switch(channel, target, repeat=True) if cached else
                          self.switch(*request, "--offline", self.supply))
                rows = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
                report, = [row for row in rows if "plan" in row]
                plan = report["plan"]
                self.assertEqual((plan["from"]["version"], plan["to"]["version"]), (selected, target))
                states = ["0.6.2"]
                if selected == start:
                    states.insert(0, start)
                if target == start:
                    states.append(start)
                self.assertEqual(plan["migration_path"], states)
                self.assertEqual(report["executors"]["transition"], str(homes[executor] / "venv/bin/python"))
                self.assertEqual(rows[-1]["status"], "switched")
                self.assertEqual(rows[-1]["release"]["version"], target)
                self.assertIs(rows[-1]["release"]["preview"], channel == "--preview")
                self.assertEqual(set(self.storage.rglob("venv")), {home / "venv" for home in homes.values()})
                self.assert_active(homes[target], request)
                self.assertEqual(entry.snapshot(original), previous)
                before = entry.snapshot(self.base)
                same = self.switch(channel, target, repeat=True)
                self.assertEqual(json.loads(same.stdout.splitlines()[-1])["status"], "current")
                self.assertEqual(entry.snapshot(self.base), before)
                selected = target

    @unittest.skipUnless(all(os.environ.get(f"GRAPHVON_TEST_062A{n}_ARCHIVE") for n in (1, 2, 3, 4, 5)),
                         "Supply the first five published Alpha archives")
    def test_all_editions_use_their_own_executables_without_extra_state_steps(self):
        editions = (ALPHA, ALPHA2, ALPHA3, ALPHA4, ALPHA5, ALPHA6, BETA, "0.6.2rc1", ORDERED)
        self._route(tuple((v, v) for v in editions))

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A1_ARCHIVE"), "Supply the published 0.6.2a1 archive")
    def test_skip_beta_then_move_rc_to_final_and_return_offline_to_alpha(self):
        self._route((("0.6.2a1", "0.6.2a1"), ("0.6.2rc1", "0.6.2rc1"),
                     ("0.6.2", "0.6.2"), ("0.6.2a1", "0.6.2")))
        self.assertFalse((self.supply / "graphvon-0.6.2b1.tar").exists())

    def test_enter_beta_directly_then_return_offline_from_rc_to_the_original_stable(self):
        self._route((("0.6.2b1", "0.6.2b1"), ("0.6.2rc1", "0.6.2rc1"), ("0.6.1", "0.6.2rc1")))


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_061_ARCHIVE"), "Supply the original stable 0.6.1 archive")
class Ordered061Tests(_OrderedRoundTrip, _ObtainFixtures):
    previous = "0.6.1"
    manifest = transition.DIRECT_061

    def _live_method_entry(self):
        # Reuse only the method fixture, with this class's genuine 0.6.1 archive.
        case = Ordered060Tests._method_only_installation(self)
        target = case.initial.with_suffix(".versions") / self.destination
        python = case.full[0].with_name("python")
        # Keep the actual installed reader, plans, writer and receipts. Hide only
        # directory birth times for the version store in the isolated process.
        launch = """
import builtins, os, stat, sys
from pathlib import Path
from graphvon import adoption_state, obtain
target = Path(sys.argv.pop(1))
fault = sys.argv.pop(1)
birth = adoption_state._birth
seen = set()
def missing(fd, info):
    if stat.S_ISDIR(info.st_mode):
        path = Path(os.readlink(f'/proc/self/fd/{fd}'))
        if path == target.parent.parent or path.is_relative_to(target.parent):
            seen.add(path)
            return None
    return birth(fd, info)
adoption_state._birth = obtain._birth = missing
if fault == 'replace':
    ask = builtins.input
    def change(prompt):
        answer = ask(prompt)
        if answer == 'upgrade':
            path = target / 'selection.json'
            original = path.stat()
            other = target / 'replacement'
            other.write_bytes(path.read_bytes())
            other.chmod(stat.S_IMODE(original.st_mode))
            other.replace(path)
            assert not os.path.samestat(original, path.stat())
        return answer
    builtins.input = change
status = obtain.main()
assert target in seen and target.parent in seen
sys.exit(status)
"""
        return case, target, [python, "-I", "-B", "-c", launch, target]

    def test_live_method_preview_and_approved_transfer_without_directory_birth(self):
        case, target, launcher = self._live_method_entry()
        command = [*launcher, "keep", *case.full[1:], *case.handoff]
        before = case.snapshot()
        rows = case.run(command)
        reviewed, = [row for row in rows if "effects" in row.get("plan", {})]
        plan = reviewed["plan"]
        self.assertEqual((plan["status"], plan["operation"]), ("ready", "apply"))
        self.assertEqual(plan["migration_path"], [self.previous, self.destination])
        self.assertEqual((plan["from"]["manifest"], plan["to"]["manifest"]), (self.manifest, case.target.sha))
        self.assertEqual(Path(reviewed["executors"]["transition"]), launcher[0])
        effect, = plan["effects"]
        self.assertEqual((effect["item"], effect["action"]), ("method", "retain project"))
        self.assertEqual(case.snapshot(), before)
        self.assertFalse(self.storage.exists())
        case.check_state(case.source)

        result = case.run([*command, "--coordinated"], reply="upgrade\n", status=1)[-1]
        self.assertEqual(result["status"], "upgrade pending")
        self.assertFalse(result["complete"])
        self.assertEqual(set(result["pending"]), {"method"})
        self.assertEqual(result["notice"]["state"], "not selected")
        self.assertTrue(result["notice"]["target_checked"])
        self.assertEqual(Path(result["python"]), target / "venv/bin/python")
        case.check_state(case.target)
        choice = json.loads((target.parent / "choice.json").read_bytes())
        self.assertEqual((choice["active"], choice["pending"]), (self.destination, None))
        self.assertEqual(set(choice["pins"]), {"initial", self.destination})
        for home in (case.initial, target):
            self.assertTrue((home / "pin.json").is_file())
            self.assertEqual((home / "selection.json").read_bytes(), case.selection.read_bytes())
        self.assertNotIn(entry.obtain.PREPARATION, os.listxattr(target.parent))

    def test_live_method_rejects_replaced_selection_and_lost_handle_before_pin(self):
        case, target, launcher = self._live_method_entry()
        request = [*case.full[1:], *case.handoff]
        before = pair.observed(case.journal)
        result = case.run([*launcher, "replace", *request, "--coordinated"], reply="upgrade\n", status=2)[-1]
        self.assertEqual(result["status"], "full upgrade unconfirmed")
        self.assertIn("Private preparation changed", result["reason"])
        self.assertEqual((target / "selection.json").read_bytes(), case.selection.read_bytes())
        self.assertFalse(os.path.lexists(target / "pin.json"))
        self.assertFalse(os.path.lexists(target.parent / "choice.json"))
        marker = os.getxattr(target.parent, entry.obtain.PREPARATION)
        staged = json.loads(marker)
        self.assertIsNone(staged["directory"])
        self.assertIsNone(staged["seal"])
        self.assertEqual(pair.observed(case.journal), before)
        case.check_state(case.source)

        # A new process cannot inherit the prior open directory from a null marker.
        preserved = case.snapshot()
        retry = case.run([*launcher, "keep", *request], status=2)[-1]
        self.assertIn("Unconfirmed preparation directory", retry["reason"])
        self.assertEqual(os.getxattr(target.parent, entry.obtain.PREPARATION), marker)
        self.assertEqual(case.snapshot(), preserved)
        self.assertEqual(pair.observed(case.journal), before)
        case.check_state(case.source)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_060_ARCHIVE"), "Supply the original stable 0.6.0 archive")
class Ordered060Tests(_OrderedRoundTrip, _ObtainFixtures):
    previous = "0.6.0"
    manifest = transition.DIRECT_060

    def _method_only_installation(self, *, occupied=False):
        # Exercise the installed entry from the same wheel as the destination.
        # The normal self.call runs a source script and cannot attest this provider.
        previous, source_python = self.install_preview(self.base / "manual", self.previous)
        with patch.object(self, "preview", self.stable):
            target, target_python = self.install_preview(self.base / "entry", self.destination)
        previous.check_notices()
        target.check_notices()
        self.assertEqual(previous.sha, self.manifest)
        self.assertEqual(target.sha, entry.build.sha256(self.stable[1]["manifest.json"]))
        self.assertEqual(target.version, self.destination)
        launcher = target_python.with_name("graphvon-obtain")
        self.assertTrue(os.access(launcher, os.X_OK))
        # No globally installed Graphvon command or client definition participates.
        (self.no_tools / "uv").symlink_to(shutil.which("uv"))
        env = {**self.env, "PATH": str(self.no_tools)}
        method = self.root / "practice.toml"
        method.write_text(pair.METHOD)
        method.chmod(0o640)
        self.git(self.root, "add", "--", method.name)
        terms = self.root / "LICENSE"
        terms.write_text("Project terms\n")
        notice = self.root / ".graphvon/GRAPHVON-LICENSE"
        if occupied:
            notice.parent.mkdir(exist_ok=True)
            notice.write_text("Unrelated file at the notice path\n")
            notice.chmod(0o640)
        selection = self.base / "method-only.json"
        selection.write_text(json.dumps({"version": 1, "method": method.name, "templates": {},
                                         "skills": {}, "handlers": {}, "codex": False}))
        requirements = self.base / "method-requirements.json"
        requirements.write_text(json.dumps({"version": 1, "roles": ["cli", "method"], "cases": [
            {"item": item, "example": "read " + item, "outcome": "invoked", "effect": "visible"}
            for item in ("cli", "method")]}))
        settings = self.base / "method-settings.json"
        settings.write_text(json.dumps({"version": 1, "reviewed": [],
                                        "settings": {"user": str(self.home / ".codex/hooks.json")}}))
        journal = self.root / ".git/graphvon/adoption/state.json"
        with patch.dict(os.environ, env, clear=True), chdir(self.root):
            checkout = entry.obtain.Checkout.discover(self.root)
            home = self.storage / entry.obtain._scope(checkout)
        self.assertFalse(any(os.path.lexists(f) for f in
                             (home, home.with_suffix(".versions"), home.with_suffix(".switch"), journal)))
        fixed = [method, terms, notice, selection, settings, checkout.profile,
                 self.root / ".git/index", self.root / ".codex/hooks.json",
                 self.home / ".codex/hooks.json", *checkout.slots.values()]

        def fingerprints():
            current = {}
            for path in fixed:
                if not os.path.lexists(path):
                    current[path] = None
                    continue
                info = path.lstat()
                current[path] = pair.observed(path), info.st_dev, info.st_uid, info.st_gid, info.st_nlink
            return current

        baseline = fingerprints()

        def run(command, *, status=0, reply=""):
            output = subprocess.run(command, cwd=self.root, env=env, text=True, input=reply,
                                    capture_output=True, timeout=self.command_timeout)
            self.assertEqual(output.returncode, status, output.stdout + output.stderr)
            self.assertEqual(fingerprints(), baseline)
            channel = output.stderr if status == 2 else output.stdout
            return [json.loads(line) for line in channel.splitlines() if line.startswith("{")]

        def check_state(bundle):
            state = json.loads(journal.read_bytes())
            self.assertEqual(state["version"], 2)
            self.assertNotIn("release_change", state)
            self.assertEqual(set(state["items"]), {"method"})
            row = state["items"]["method"]
            self.assertEqual((row["target"], row["owner"], row["phase"]), (method.name, "project", "installed"))
            self.assertEqual((row["version"], row["revision"], row["release"]),
                             (bundle.version, bundle.revision, bundle.sha))
            self.assertNotIn("license", row["dependencies"])
            self.assertEqual(row["installed"], {"sha256": entry.build.sha256(method.read_bytes()), "mode": 0o640})
            self.assertEqual(fingerprints(), baseline)

        def adopt(operation, *options):
            command = [source_python, "-I", "-B", "-m", "graphvon.adopt", operation,
                       "--bundle", previous.folder, "--profile", selection, *options]
            return run(command)[-1]

        preview = adopt("plan")
        self.assertEqual(set(preview["items"]), {"method"})
        self.assertEqual(adopt("apply", "--plan", preview["plan_id"], "--coordinated")["status"], "done")
        self.assertEqual(adopt("verify")["status"], "prepared")
        check_state(previous)
        self.assertFalse(self.storage.exists())
        source = ["--from-python", source_python, "--from-bundle", previous.folder, "--profile", selection]
        record = self.supply_release(self.stable)
        full = [launcher, "--full-upgrade", "--stable", self.destination, "--record", record,
                "--offline", self.supply, "--requirements", requirements, "--codex-settings", settings]
        handoff = [*source, "--from-record", self.metadata]

        def direct(operation, *options, status=0):
            return run([target_python, "-I", "-B", "-m", "graphvon.transition", operation,
                        "--bundle", target.folder, *source, *options], status=status)[-1]

        def snapshot():
            return (entry.snapshot(self.root), entry.snapshot(self.storage),
                    entry.snapshot(self.base / "manual"), entry.snapshot(self.base / "entry"))

        return SimpleNamespace(run=run, direct=direct, full=full, handoff=handoff, target=target,
                               source=previous, journal=journal, selection=selection, requirements=requirements,
                               initial=home, check_state=check_state, snapshot=snapshot)

    def _check_method_plan(self, plan, status):
        self.assertEqual(plan["status"], status)
        self.assertEqual(plan["migration_path"], ["0.6.0", "0.6.1", "0.6.2"])
        self.assertFalse(plan["git_pair"])
        self.assertNotIn("Graphvon notice", plan["retained"])
        self.assertEqual(plan["from"]["manifest"], self.manifest)
        effect, = plan["effects"]
        self.assertEqual((effect["item"], effect["action"]), ("method", "retain project"))
        self.assertEqual((effect["owner"], effect["next_owner"]), ("project", "project"))
        self.assertNotIn("license", effect["requires"])
        if status in ("done", "unchanged"):
            self.assertIsNone(plan["verification"]["profile"])

    def _preview_method_pin(self, case):
        before = case.snapshot()
        rows = case.run([*case.full, *case.handoff])
        plan, = [row["plan"] for row in rows if "effects" in row.get("plan", {})]
        self._check_method_plan(plan, "ready")
        self.assertEqual(plan["operation"], "apply")
        self.assertEqual(plan["to"]["manifest"], case.target.sha)
        self.assertEqual(case.snapshot(), before)
        case.check_state(case.source)
        self.assertFalse(self.storage.exists())

    def _activate_method_pin(self, case):
        self._preview_method_pin(case)
        rows = case.run([*case.full, *case.handoff, "--coordinated"], reply="upgrade\n", status=1)
        result = rows[-1]
        self.assertEqual(result["status"], "upgrade pending")
        self.assertEqual(result["release"]["version"], self.destination)
        self.assertEqual(result["entry"]["version"], self.destination)
        self.assertEqual(Path(result["entry"]["python"]).parent, case.full[0].parent)
        self.assertNotEqual(result["entry"]["python"], result["python"])
        self.assertFalse(result["complete"])
        self.assertEqual(result["notice"]["state"], "not selected")
        self.assertIs(result["notice"]["recorded"], False)
        self.assertIs(result["notice"]["target_checked"], True)
        self.assertEqual(set(result["roles"]), {"cli", "method"})
        self.assertEqual(result["roles"]["method"]["state"], "alternative pending")
        self.assertTrue(result["roles"]["cli"]["matches_target"])
        self.assertEqual(set(result["pending"]), {"method"})
        self.assertFalse(result["held"])
        for field in ("declared", "selected", "profile", "journal", "required"):
            self.assertEqual(result["git_scope"][field], [])
        self.assertFalse(result["git_scope"]["conflicts"])
        case.check_state(case.target)
        choice = entry.obtain._Choice.load(case.initial)
        self.assertEqual(choice.active, self.destination)
        self.assertIsNone(choice.pending)
        self.assertIsNone(choice.preparing)
        self.assertIsNone(choice.staging)
        self.assertEqual(set(choice.pins), {"initial", self.destination})
        for name, kit in (("initial", case.source), (self.destination, case.target)):
            choice.check_pin(name)
            home = choice.home(name)
            retained = entry.obtain._pinned(home, -1)
            self.assertEqual((retained.release.version, entry.obtain.Bundle(retained.bundle).sha),
                             (kit.version, kit.sha))
            if name == "initial":
                self.assertEqual(retained.bundle, case.source.folder)
                self.assertIsNotNone(retained.manual)
            else:
                self.assertIsNone(retained.manual)
                self.assertEqual(retained.bundle, home / "bundle")
            self.assertEqual((home / "selection.json").read_bytes(), case.selection.read_bytes())
            self.assertNotIn(entry.obtain.PREPARATION, os.listxattr(home))
            self.assertNotIn(entry.obtain.RETIREMENT, os.listxattr(home))
        self.assertEqual(Path(result["python"]), choice.home(choice.active) / "venv/bin/python")
        self.assertFalse(case.initial.with_suffix(".upgrade").exists())
        choice.check()
        before = case.snapshot()
        repeated = case.run(case.full, status=1)[-1]
        self.assertEqual(repeated["binding"], result["binding"])
        self.assertEqual(repeated["pending"], result["pending"])
        self.assertEqual(case.snapshot(), before)
        choice.check()
        return repeated

    def test_direct_method_transfer_never_creates_an_obtain_pin(self):
        case = self._method_only_installation(occupied=True)
        before = case.snapshot()
        plan = case.direct("preview")
        self._check_method_plan(plan, "ready")
        self.assertEqual(case.snapshot(), before)
        result = case.direct("apply", "--plan", plan["plan_id"], "--coordinated")
        self._check_method_plan(result, "done")
        case.check_state(case.target)
        after = case.snapshot()
        self._check_method_plan(case.direct("preview"), "unchanged")
        self.assertEqual(case.snapshot(), after)
        self.assertFalse(self.storage.exists())

    def test_full_upgrade_receives_method_from_unpinned_source_and_reuses_the_target(self):
        case = self._method_only_installation()
        result = self._activate_method_pin(case)
        self.assertEqual(result["notice"]["file"], "absent")
        # Supply a fresh model of the project decision, then observations of both roles.
        request = json.loads(case.requirements.read_bytes())
        request["alternatives"] = [{"item": "method", "owner": "fixture owner",
                                    "decision": "retain the local rule",
                                    "binding": result["roles"]["method"]["binding"]}]
        case.requirements.write_text(json.dumps(request))
        before = case.snapshot()
        current = case.run(case.full, status=1)[-1]
        self.assertNotEqual(current["binding"], result["binding"])
        observations = self.base / "reported-material-events.json"
        cases = [{"item": item, "example": "read " + item, "outcome": "invoked", "effect": "visible",
                  "process": process, "invocation": "automatic", "elapsed_ms": 4, "total_ms": 7,
                  "loaded_sha256": current["roles"][item]["expected_sha256"],
                  "enabled": None, "trusted": None, "timeout_ms": None}
                 for item in ("cli", "method") for process in ("existing", "fresh")]
        observations.write_text(json.dumps({"version": 2, "binding": current["binding"], "events": cases}))
        accepted = case.run([*case.full, "--observations", observations])[-1]
        self.assertEqual(accepted["status"], "verified with exceptions")
        self.assertEqual(accepted["exceptions"], ["method"])
        self.assertTrue(accepted["complete"])
        self.assertTrue(accepted["roles"]["method"]["observed"])
        self.assertEqual(accepted["roles"]["method"]["state"], "approved exception")
        self.assertIsNone(accepted["same_attempt_verified"])
        self.assertEqual(case.snapshot(), before)

    def test_method_pin_resumes_after_persisting_the_intent_before_activation(self):
        case = self._method_only_installation(occupied=True)
        self._preview_method_pin(case)
        original = json.loads(case.journal.read_bytes())
        python = case.full[0].with_name("python")
        # Use interrupt_after_intent's existing save boundary in the installed obtain process.
        # The method transfer runs in that process, without a separate transition subprocess.
        interrupt = """
import os, sys
from graphvon import obtain, transition
save = transition.Journal.save
def stop(journal, **kwargs):
    save(journal, **kwargs)
    if journal.release_change is not None and not journal.release_change["files"]:
        os._exit(73)
transition.Journal.save = stop
sys.exit(obtain.main())
"""
        first = case.run([python, "-I", "-B", "-c", interrupt, *case.full[1:],
                          *case.handoff, "--coordinated"], reply="upgrade\n", status=73)
        reviewed, = [row for row in first if "effects" in row.get("plan", {})]
        plan = reviewed["plan"]
        self._check_method_plan(plan, "ready")
        self.assertEqual(plan["operation"], "apply")
        self.assertEqual(reviewed["entry"]["version"], self.destination)
        self.assertEqual(Path(reviewed["executors"]["transition"]), python)

        state = json.loads(case.journal.read_bytes())
        self.assertEqual(state["items"], original["items"])
        intent = state["release_change"]
        self.assertEqual(intent["plan"], plan["plan_id"])
        self.assertEqual(intent["order"], ["method"])
        self.assertEqual(intent["files"], {})
        self.assertEqual(intent["basis"]["migration_path"], ["0.6.0", "0.6.1", "0.6.2"])
        self.assertEqual(intent["basis"]["from"]["manifest"], case.source.sha)
        self.assertEqual(intent["basis"]["to"]["manifest"], case.target.sha)
        pending = entry.obtain._Choice.load(case.initial)
        self.assertEqual((pending.active, pending.pending), ("initial", self.destination))
        self.assertEqual(set(pending.pins), {"initial", self.destination})
        self.assertIsNone(pending.preparing)
        self.assertIsNone(pending.staging)
        pending.check()
        pins = {}
        for key in pending.pins:
            pending.check_pin(key)
            pins[key] = pair.observed(pending.home(key) / "pin.json")

        # A fresh normal console must recover the recorded request, without another manual takeover.
        rows = case.run([*case.full, "--coordinated"], reply="upgrade\n", status=1)
        retry, = [row for row in rows if "effects" in row.get("plan", {})]
        resumed = retry["plan"]
        self._check_method_plan(resumed, "ready")
        self.assertEqual(resumed["operation"], "resume")
        self.assertEqual(resumed["previous_plan"], intent["plan"])
        self.assertNotEqual(resumed["plan_id"], intent["plan"])
        self.assertEqual(resumed["to"]["manifest"], case.target.sha)
        self.assertEqual(retry["executors"]["transition"], retry["entry"]["python"])
        self.assertEqual(retry["entry"]["version"], self.destination)
        result = rows[-1]
        self.assertEqual(result["status"], "upgrade pending")
        self.assertFalse(result["complete"])
        self.assertEqual(set(result["pending"]), {"method"})
        self.assertEqual(result["notice"]["state"], "not selected")
        self.assertTrue(result["notice"]["target_checked"])
        case.check_state(case.target)
        current = entry.obtain._Choice.load(case.initial)
        self.assertEqual((current.active, current.pending), (self.destination, None))
        self.assertEqual(current.pins, pending.pins)
        self.assertEqual(Path(result["python"]), current.home(current.active) / "venv/bin/python")
        for key, saved in pins.items():
            current.check_pin(key)
            self.assertEqual(pair.observed(current.home(key) / "pin.json"), saved)
        before = case.snapshot()
        readback = case.run(case.full, status=1)[-1]
        self.assertEqual(readback["binding"], result["binding"])
        self.assertEqual(case.snapshot(), before)
        current.check()

    def test_missing_method_journal_holds_before_creating_a_manual_reference(self):
        case = self._method_only_installation()
        self._preview_method_pin(case)
        saved = case.journal.rename(self.base / "retained-original-journal")
        before = case.snapshot()
        failed = case.run([*case.full, *case.handoff, "--coordinated"], reply="upgrade\n", status=2)[-1]
        self.assertEqual(failed["status"], "full upgrade unconfirmed")
        self.assertRegex(failed["reason"].lower(), "journal|recovery record|adoption record")
        self.assertEqual(case.snapshot(), before)
        self.assertFalse(self.storage.exists())
        saved.rename(case.journal)
        self._preview_method_pin(case)

    def test_live_pin_holds_a_competing_selection_and_an_earlier_direct_plan(self):
        case = self._method_only_installation(occupied=True)
        earlier = case.direct("preview")
        self._check_method_plan(earlier, "ready")
        current = self._activate_method_pin(case)
        self.assertEqual(current["notice"]["file"], "present")
        other = self.base / "another-selection.json"
        alternative = json.loads(case.selection.read_bytes())
        other.write_text(json.dumps({**alternative, "scope": "different-project-rule"}))
        self.assertNotEqual(entry.obtain.Selection.load(other, None),
                            entry.obtain.Selection.load(case.selection, None))
        before = case.snapshot()
        refused = case.run([*case.full, "--profile", other, "--coordinated"], reply="upgrade\n", status=2)[-1]
        self.assertEqual(refused["status"], "full upgrade unconfirmed")
        self.assertRegex(refused["reason"].lower(), "different project selection|recorded selection")
        self.assertEqual(case.snapshot(), before)
        for options in (("preview",), ("apply", "--plan", earlier["plan_id"], "--coordinated")):
            blocked = case.direct(*options, status=2)
            self.assertEqual(blocked["status"], "held")
            self.assertRegex(blocked["reason"].lower(), "private installation|checkout.s pin|pinned selection")
            self.assertEqual(case.snapshot(), before)
        confirmed = case.run(case.full, status=1)[-1]
        self.assertEqual(confirmed["binding"], current["binding"])
        self.assertEqual(case.snapshot(), before)

    def _notice_transition(self, *, foreign=False, retained=False, damage=None, stale=False):
        from graphvon import inspection

        manual = self.base / "manual"
        bundle, python = self.install_preview(manual, self.previous)
        bundle.check_notices()
        self.assertEqual(bundle.sha, self.manifest)
        selection = self.base / "notice-selection.json"
        settings = self.base / "notice-settings.json"
        settings.write_text(json.dumps({"version": 1, "reviewed": [],
            "settings": {"user": str(self.home / ".codex/hooks.json")}}))
        notice = self.root / ".graphvon/GRAPHVON-LICENSE"
        state = self.root / ".git/graphvon/adoption/state.json"
        profile = state.with_name("profile.json")
        hook = self.root / ".git/hooks/pre-commit"
        other = hook.with_name("commit-msg")
        hook.parent.mkdir(exist_ok=True)
        self.assertFalse(os.path.lexists(hook))
        self.assertFalse(os.path.lexists(other))
        terms = self.root / "LICENSE"
        method = self.root / "practice.toml"
        readme = self.root / "README.md"
        terms.write_text("Museum project terms\n")
        method.write_text(pair.METHOD)
        method.chmod(0o600)
        readme.write_text("A valid document\n")
        self.git(self.root, "add", "--", method.name, readme.name)
        readme.write_text("Local edits must survive\n")
        other.write_text("#!/bin/sh\nexit 0\n")
        other.chmod(0o755)
        spec = None
        if not damage:
            hook.write_text(f"""#!/bin/sh
echo project-check >&2
exec {shlex.quote(sys.executable)} -I -B - <<'PY'
from subprocess import check_output
item = check_output(["git", "ls-files", "--stage", "--", "README.md"])
if not item.startswith((b"100644 ", b"100755 ")):
    raise SystemExit("Expected a regular README.md")
try:
    check_output(["git", "cat-file", "blob", ":README.md"]).decode("utf-8")
except UnicodeDecodeError:
    raise SystemExit("Expected a UTF-8 README.md")
PY
""")
            hook.chmod(0o755)
            spec = {"sha256": entry.build.sha256(hook.read_bytes())}
        if foreign:
            notice.parent.mkdir(exist_ok=True)
            notice.write_text("Unrelated notice\n")
            notice.chmod(0o640)

        def adopt(operation, *options):
            cmd = [python, "-I", "-B", "-m", "graphvon.adopt", operation, "--bundle", bundle.folder,
                   "--profile", selection, "--codex-settings", settings, *options]
            result = subprocess.run(cmd, cwd=self.root, env=self.env, capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return json.loads(result.stdout)

        if retained:
            selection.write_text(json.dumps({"version": 1, "method": method.name, "skills": {},
                "templates": {"task": "forms/task.md"}, "handlers": {}, "codex": False}))
            initial = adopt("plan")
            adopt("apply", "--plan", initial["plan_id"], "--coordinated", "--only", "license")
            self.assertEqual(set(json.loads(state.read_bytes())["items"]), {"license"})
        handlers = {"pre-commit": spec}
        selection.write_text(json.dumps({"version": 1, "method": method.name, "templates": {}, "skills": {},
                                         "handlers": handlers, "codex": False}))

        def preserved(paths):
            result = {}
            for path in paths:
                if os.path.lexists(path):
                    info = path.lstat()
                    result[path] = (pair.observed(path), info.st_dev, info.st_uid, info.st_gid, info.st_nlink)
                else:
                    result[path] = None
            return result

        protected = preserved([terms, method, selection, settings, readme, other, self.root / ".git/index",
                              *([] if damage else [notice, hook])])
        keys = {"method", "profile", "pre-commit"}
        if damage or retained:
            keys.add("license")
        start = adopt("plan")
        self.assertEqual(set(start["items"]), keys)
        self.assertEqual(adopt("apply", "--plan", start["plan_id"], "--coordinated")["status"], "done")
        self.assertEqual(adopt("verify")["status"], "prepared")
        self.assertEqual(preserved(protected), protected)
        original = json.loads(state.read_bytes())["items"]
        self.assertEqual(set(original), keys)
        if not damage:
            self.assertEqual(original["pre-commit"]["owner"], "project")
            self.assertEqual(original["method"]["owner"], "project")
            self.assertTrue(all("license" not in row["dependencies"] for row in original.values()))

        requirements = self.base / "required-roles.json"
        target_manifest = entry.build.sha256(self.stable[1]["manifest.json"])
        request = {"version": 1, "roles": ["cli", "method", *handlers], "cases": []}
        if spec:
            # A fixture decision for the exact target provider. A previous decision is not carried forward.
            with patch.dict(os.environ, self.env, clear=True), chdir(self.root):
                checkout = entry.obtain.Checkout.discover(self.root)
                selected = entry.obtain.Selection.load(selection, None)
                binding = inspection.project_hook_binding(checkout, selected, "pre-commit", target_manifest)
            request["alternatives"] = [{"item": "pre-commit", "owner": "fixture project",
                                        "binding": binding, "decision": "retain the staged document check"}]
        requirements.write_text(json.dumps(request))
        options = ("--full-upgrade", "--stable", self.destination, "--requirements", requirements,
                   "--record", self.supply_release(self.stable), "--offline", self.supply, "--codex-settings", settings)
        source = ("--from-record", self.metadata, "--from-bundle", bundle.folder,
                  "--from-python", python, "--profile", selection)

        def preview_plan():
            untouched = entry.snapshot(self.root), entry.snapshot(manual)
            result = self.call(*options, *source)
            self.assertEqual(untouched, (entry.snapshot(self.root), entry.snapshot(manual)))
            self.assertEqual(preserved(protected), protected)
            rows = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
            plan, = [row["plan"] for row in rows if "effects" in row.get("plan", {})]
            before, = [row["before"] for row in rows if "before" in row and "held" in row]
            self.assertEqual(plan["migration_path"], ["0.6.0", "0.6.1", "0.6.2"])
            self.assertEqual(plan["to"]["manifest"], target_manifest)
            self.assertEqual(before["notice"]["state"], "required" if retained or damage else "not selected")
            self.assertIs(before["notice"]["recorded"], bool(retained or damage))
            effects = {row["item"]: row for row in plan["effects"]}
            self.assertEqual(set(effects), keys)
            if "license" in effects:
                self.assertEqual(effects["license"]["action"], "reuse")
            if not damage:
                for name in ("method", *handlers):
                    self.assertEqual(effects[name]["action"], "retain project")
                    self.assertEqual(effects[name]["next_owner"], "project")
                self.assertEqual(effects["profile"]["action"], "reuse")
            return effects

        preview_plan()
        if stale:
            # The original selection still resolves. Only the decision has lost its target binding.
            request["alternatives"][0]["binding"] = "0" * 64
            requirements.write_text(json.dumps(request))
            frozen = entry.snapshot(self.root), entry.snapshot(manual)
            refusal = self.call(*options, *source, "--coordinated", reply="upgrade\n", status=2)
            stopped = json.loads(refusal.stderr.splitlines()[-1])
            self.assertRegex(stopped["reason"].lower(), "pre-commit|project hook|equivalent|binding")
            self.assertEqual(frozen, (entry.snapshot(self.root), entry.snapshot(manual)))
            self.assertEqual(preserved(protected), protected)
            return
        if damage:
            # Damage a known working fixture only after a successful transition preview.
            if damage in ("file", "both"):
                notice.rename(self.base / "prior-notice")
            if damage in ("record", "both"):
                journal = json.loads(state.read_bytes())
                del journal["items"]["license"]
                journal.pop("sha256")
                journal["sha256"] = entry.obtain.content_digest(journal)
                state.write_text(json.dumps(journal))
            frozen = entry.snapshot(self.root), entry.snapshot(manual), entry.snapshot(self.storage)
            protected_after_loss = preserved([state, profile, notice, hook, *protected])
            refusal = self.call(*options, *source, "--coordinated", reply="upgrade\n", status=2)
            stopped = json.loads(refusal.stderr.splitlines()[-1])
            self.assertRegex(stopped["reason"].lower(), "notice|license")
            self.assertEqual(frozen, (entry.snapshot(self.root), entry.snapshot(manual), entry.snapshot(self.storage)))
            self.assertEqual(preserved(protected_after_loss), protected_after_loss)
            return

        result = self.call(*options, *source, "--coordinated", reply="upgrade\n", status=1)
        finish = json.loads(result.stdout.splitlines()[-1])
        self.assertEqual(finish["status"], "upgrade pending")
        self.assertFalse(finish["complete"])
        self.assertFalse(finish["roles"]["method"]["observed"])
        self.assertFalse(finish["roles"]["pre-commit"]["observed"])
        self.assertEqual(finish["release"]["version"], self.destination)
        self.assertEqual(finish["notice"]["state"], "required" if retained else "not selected")
        self.assertIs(finish["notice"]["recorded"], retained)
        self.assertEqual(finish["notice"]["file"], "present" if retained or foreign else "absent")
        self.assertNotIn("license", finish["pending"])
        self.assertFalse(any(gap["item"] == "license" for gap in finish["coverage_gaps"]))
        if retained:
            self.assertTrue(finish["roles"]["license"]["matches_target"])
        else:
            self.assertNotIn("license", finish["roles"])
        self.assertEqual(preserved(protected), protected)
        installed = Path(finish["python"]).parents[2]
        destination = entry.obtain.Bundle(installed / "bundle")
        destination.check_notices()
        self.assertEqual(destination.sha, target_manifest)
        self.assertEqual((installed / "selection.json").read_bytes(), selection.read_bytes())
        actual = json.loads(state.read_bytes())["items"]
        self.assertEqual(set(actual), keys)
        for key in keys:
            self.assertEqual(actual[key]["owner"], original[key]["owner"])
            self.assertEqual(actual[key]["release"], target_manifest)
            self.assertEqual(actual[key]["phase"], "installed")
        self.assertEqual(json.loads(profile.read_bytes())["selected_events"], ["pre-commit"])
        before = entry.snapshot(self.root), entry.snapshot(self.storage)
        again = self.call(*options, repeat=True, status=1)
        self.assertEqual(json.loads(again.stdout.splitlines()[-1])["notice"], finish["notice"])
        self.assertEqual(before, (entry.snapshot(self.root), entry.snapshot(self.storage)))
        self.assertEqual(preserved(protected), protected)

        # Explicit Git checks exercise the installed equivalent, not automatic client acceptance.
        working = readme.read_bytes()
        for data, status in ((b"Valid\n", 0), (b"\xff\n", 1), (b"Corrected\n", 0)):
            readme.write_bytes(data)
            self.git(self.root, "add", "--", "README.md")
            readme.write_bytes(working)
            decision = self.git(self.root, "hook", "run", "pre-commit", status=status)
            self.assertIn("project-check", decision.stderr)
            if status:
                self.assertIn("Expected a UTF-8 README.md", decision.stderr)
        self.assertEqual(readme.read_bytes(), working)
        remaining = {k: v for k, v in protected.items() if k not in (readme, self.root / ".git/index")}
        self.assertEqual(preserved(remaining), remaining)

    def test_update_of_local_method_and_hook_needs_no_new_notice(self):
        self._notice_transition()

    def test_update_leaves_the_foreign_notice_and_unselected_slot_alone(self):
        self._notice_transition(foreign=True)

    def test_update_refuses_an_unrelated_project_hook_decision(self):
        self._notice_transition(stale=True)

    def test_update_preserves_the_prior_confirmed_notice(self):
        self._notice_transition(retained=True)

    def test_update_refuses_a_lost_required_notice_file(self):
        self._notice_transition(damage="file")

    def test_update_refuses_a_lost_required_notice_record(self):
        self._notice_transition(damage="record")

    def test_update_refuses_a_lost_required_notice_and_record(self):
        self._notice_transition(damage="both")

    def _assert_client_definition(self, path, python):
        def unique(pairs):
            values = dict(pairs)
            self.assertEqual(len(values), len(pairs), "Duplicate registration or setting")
            return values

        document = json.loads(path.read_bytes(), object_pairs_hook=unique)
        launcher = shlex.quote(str(python))
        # These are the two synchronous definitions in the reviewed fixture.
        expected = {
            "project_setting": True,
            "hooks": {
                "PreToolUse": [{"matcher": "^apply_patch$", "hooks": [
                    {"type": "command", "command": f"{launcher} -I -B -m graphvon.ai_docs", "timeout": 45}
                ]}],
                "Stop": [{"hooks": [
                    {"type": "command", "command": f"{launcher} -I -B -m graphvon.evidence_check stop",
                     "timeout": 10}
                ]}],
            },
        }
        self.assertEqual(document, expected)

    def _full_selected(self, handlers, *, codex=False):
        manual, selection, target, takeover = self.manual_inputs(
            previous=self.previous, destination=self.destination, codex=codex, handlers=handlers)
        roles = ["cli", *handlers, *(["ai_docs", "Stop"] if codex else [])]
        requirements = self.base / "required-roles.json"
        requirements.write_text(json.dumps({"version": 1, "roles": roles, "cases": []}))
        options = ("--full-upgrade", *target, "--requirements", requirements)
        source = (*takeover, "--from-python", manual / "venv/bin/python")
        client = self.root / entry.obtain.CODEX
        if codex:
            self._assert_client_definition(client, manual / "venv/bin/python")
        before = entry.snapshot(self.root)
        saved = selection.read_bytes(), entry.snapshot(manual)
        self.call(*options, *source)
        self.assertEqual(entry.snapshot(self.root), before)
        reply = self.call(*options, *source, "--coordinated", reply="upgrade\n", status=1)
        result = json.loads(reply.stdout.splitlines()[-1])
        # The transfer happened, but the operator has supplied no actual event evidence.
        self.assertEqual(result["status"], "upgrade pending")
        self.assertFalse(result["complete"])
        self.assertEqual(result["release"]["version"], self.destination)
        self.assertNotEqual(result["python"], str(manual / "venv/bin/python"))
        self.assertEqual(saved, (selection.read_bytes(), entry.snapshot(manual)))
        profile_path = self.root / ".git/graphvon/adoption/profile.json"
        profile = json.loads(profile_path.read_bytes())
        self.assertEqual(set(profile["handlers"]), set(handlers))
        self.assertTrue(result["roles"]["profile"]["matches_target"])
        for event in entry.obtain.EVENTS:
            hook = self.root / ".git/hooks" / event
            if event not in handlers:
                self.assertFalse(os.path.lexists(hook))
                self.assertNotIn(event, result["pending"])
                self.assertFalse(any(row["item"] == event for row in result["coverage_gaps"]))
                continue
            self.assertIn(result["python"], hook.read_text())
            self.assertTrue(result["roles"][event]["matches_target"])
            if event == "commit-msg":
                message = self.base / "message"
                message.write_text("")
                denied = self.git(self.root, "hook", "run", event, "--", message, status=1)
                message.write_text("Document the decision\n\nWhy: Confirm the chosen role.\n")
                retry = self.git(self.root, "hook", "run", event, "--", message)
            else:
                note = self.root / "note.md"
                saved_note = note.read_bytes()
                note.write_text("The required heading is missing.\n")
                self.git(self.root, "add", "--", note.name)
                note.write_bytes(saved_note)
                denied = self.git(self.root, "hook", "run", event, status=1)
                self.git(self.root, "add", "--", note.name)
                retry = self.git(self.root, "hook", "run", event)
            self.assertIn(f"graphvon {event}: blocked", denied.stderr)
            self.assertIn(f"graphvon {event}: passed", retry.stderr)
        if codex:
            self._assert_client_definition(client, result["python"])
            for name in ("ai_docs", "Stop"):
                row = result["roles"][name]
                self.assertEqual(row["provider"], result["python"])
                self.assertFalse(row["observed"])
            self.assertTrue(result["roles"]["ai_docs"]["matches_target"])
            # This environment has no completion inputs. Correct registration alone is insufficient.
            self.assertIn("Stop", result["pending"])
            self.assertEqual(result["roles"]["Stop"]["state"], "pending")
            self.assertIsNone(result["same_attempt_verified"])
        else:
            self.assertFalse(client.exists())
        current = entry.snapshot(self.root), entry.snapshot(self.storage)
        self.call(*options, repeat=True, status=1)
        self.assertEqual(current, (entry.snapshot(self.root), entry.snapshot(self.storage)))

    def test_full_upgrade_preserves_only_pre_commit(self):
        self._full_selected(["pre-commit"])

    def test_full_upgrade_preserves_only_commit_msg(self):
        self._full_selected(["commit-msg"])

    def test_full_upgrade_preserves_only_the_client(self):
        self._full_selected([], codex=True)

    def test_rejects_the_wrong_archive_or_channel_before_manual_preparation(self):
        manual, _, target, takeover = self.manual_inputs(previous=self.previous, destination=self.destination)
        record = self.preview[0]
        for change in ({"prerelease": True},
                       {"body": record["body"].replace(entry.build.sha256(self.preview[2]), "0" * 64)}):
            self.metadata.write_text(json.dumps({**record, **change}))
            before = entry.snapshot(self.root), entry.snapshot(manual)
            self.switch(*target, *takeover, status=2, reply=None)
            self.assertEqual((entry.snapshot(self.root), entry.snapshot(manual)), before)
            self.assertFalse(self.storage.exists())

    def test_existing_client_keeps_its_events_prior_settings_and_owner_on_return(self):
        manual, _, target, takeover = self.manual_inputs(previous=self.previous, destination=self.destination,
                                                         codex=True)
        client = self.root / entry.obtain.CODEX
        journal = self.root / ".git/graphvon/adoption/state.json"
        original = json.loads(journal.read_bytes())["items"]["codex"]
        definition = json.loads(client.read_bytes())
        before = entry.snapshot(self.root)
        self.switch(*target[:-2], *takeover, status=2, reply=None)
        self.assertEqual(entry.snapshot(self.root), before)
        result = self.switch(*target, *takeover)
        active = json.loads(result.stdout.splitlines()[-1])
        self.assertIn(active["python"], client.read_text())
        self.assertEqual(json.loads(client.read_bytes())["hooks"].keys(), definition["hooks"].keys())
        self.assertTrue(json.loads(client.read_bytes())["project_setting"])
        self.events()
        shutil.rmtree(self.supply)
        self.switch("--stable", self.previous, *target[-2:], repeat=True)
        self.assertIn(str(manual / "venv/bin/python"), client.read_text())
        self.assertEqual(json.loads(client.read_bytes()), definition)
        returned = json.loads(journal.read_bytes())["items"]["codex"]
        for key in ("owner", "prior", "release", "choice"):
            self.assertEqual(returned[key], original[key])
        self.events()


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_060_ARCHIVE") and os.environ.get("GRAPHVON_TEST_061_ARCHIVE"),
                     "Supply the original stable 0.6.0 and 0.6.1 archives")
class MissingBirthRecoveryTests(_ObtainFixtures):
    previous = "0.6.0"
    destination = "0.6.1"

    @classmethod
    def setUpClass(cls):
        cls.preview = entry.original_fixture(cls.previous)
        cls.stable = entry.original_fixture(cls.destination)
        cls.cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()

    def _switch_with_missing_birth(self, *, stranded):
        initial, target = self.pinned_inputs(previous=self.previous)
        folder = initial.with_suffix(".versions")
        destination = folder / target[1]
        args = SimpleNamespace(switch=True, coordinated=True, version=target[1], preview=False,
                               offline=self.supply, record=target[3], git=False, profile=None)
        self._omit_storage_birth(folder)
        if stranded:
            # State left after the earlier entry recorded the intent and
            # created the empty directory, before it could identify it.
            choice = entry.obtain._Choice.load(initial)
            release = entry.obtain.Release.select(json.loads(args.record.read_bytes()), args.version, False)
            folder.mkdir(mode=0o700)
            choice.stage({"source": entry.obtain._pin_identity(initial), "release": asdict(release),
                          "directory": None, "seal": None})
            destination.mkdir(mode=0o700)
            self.assertIsNone(entry.obtain._directory(destination)[2])
        return initial, destination, args

    def test_missing_birth_prior_route_still_requires_its_original_channel_record_and_target(self):
        _, _, args = self._switch_with_missing_birth(stranded=False)
        # The published source is 0.6.0. Its existing 0.6.1 path does not
        # permit a new directory for a later release on this storage.
        with patch.object(entry.obtain, "_lookup", return_value=(self.stable[0], None)):
            self._reject_unproved_switch(SimpleNamespace(**{**vars(args), "record": None}),
                                         "Preparation recovery requires")
        self._reject_unproved_switch(SimpleNamespace(**{**vars(args), "preview": True}), "channel")
        offer = self.base / "ordered.json"
        offer.write_text(json.dumps(entry.record(ORDERED, False)))
        self._reject_unproved_switch(SimpleNamespace(**{**vars(args), "record": offer, "version": ORDERED}),
                                     "Preparation recovery requires")

    def test_missing_birth_corrupt_archive_leaves_empty_directory_available_for_retry(self):
        initial, destination, args = self._switch_with_missing_birth(stranded=True)
        original = destination.lstat()
        marker = os.getxattr(destination.parent, entry.obtain.PREPARATION)
        before = entry.snapshot(self.root), entry.snapshot(initial)
        release = entry.obtain.Release.select(json.loads(args.record.read_bytes()), args.version, args.preview)
        archive = args.offline / release.archive
        authentic = archive.read_bytes()
        self.assertEqual(archive.with_suffix(".tar.sha256").read_bytes(),
                         entry.build.checksum_bytes(archive, release.archive_sha256))

        def assert_preserved():
            self.assertTrue(os.path.samestat(original, destination.lstat()))
            self.assertEqual(list(destination.iterdir()), [])
            self.assertEqual(os.getxattr(destination.parent, entry.obtain.PREPARATION), marker)
            self.assertFalse(os.path.lexists(initial.with_suffix(".switch")))
            self.assertEqual((entry.snapshot(self.root), entry.snapshot(initial)), before)

        archive.write_bytes(b"corrupt archive")
        with (patch("builtins.input", return_value="use empty preparation") as decide,
              self.assertRaisesRegex(entry.Refusal, "Archive SHA-256 mismatch")):
            entry.obtain._run(args)
        decide.assert_called_once()
        self.assertIn("use empty preparation", decide.call_args.args[0])
        self.assertEqual(destination.lstat().st_ctime_ns, original.st_ctime_ns)
        assert_preserved()

        archive.write_bytes(authentic)
        with patch("builtins.input", side_effect=["use empty preparation", ""]) as decline:
            self.assertEqual(entry.obtain._run(args), 1)
        self.assertEqual(decline.call_count, 2)
        self.assertIn("use empty preparation", decline.call_args_list[0].args[0])
        self.assertIn("Type switch", decline.call_args_list[1].args[0])
        assert_preserved()

    def test_missing_birth_never_claims_an_occupied_or_replaced_directory(self):
        initial, destination, args = self._switch_with_missing_birth(stranded=True)
        marker = os.getxattr(destination.parent, entry.obtain.PREPARATION)
        self.assertIsNone(json.loads(marker)["directory"])
        before = entry.snapshot(self.root), entry.snapshot(initial)
        original = destination.lstat()
        parked = self.base / "prior-empty-directory"

        def replace_during_review(prompt):
            self.assertIn("use empty preparation", prompt)
            destination.rename(parked)
            destination.mkdir(mode=0o700)
            return "use empty preparation"

        with (patch.object(entry.obtain, "_prepare", side_effect=AssertionError("unexpected installation")),
              patch.object(entry.obtain, "_transition", side_effect=AssertionError("unexpected transition"))):
            # Normal switch approval is not a decision about an existing directory.
            saved = entry.snapshot(self.storage)
            with (patch("builtins.input", return_value="switch") as decide,
                  self.assertRaisesRegex(entry.Refusal, "Unconfirmed preparation directory")):
                entry.obtain._run(args)
            decide.assert_called_once()
            self.assertIn("use empty preparation", decide.call_args.args[0])
            self.assertEqual(entry.snapshot(self.storage), saved)

            owner_file = destination / "owner.txt"
            owner_file.write_text("Keep this independent file.\n")
            occupied = entry.snapshot(self.storage)
            with (patch("builtins.input", return_value="use empty preparation"),
                  self.assertRaisesRegex(entry.Refusal, "Unconfirmed preparation directory")):
                entry.obtain._run(args)
            self.assertEqual(entry.snapshot(self.storage), occupied)
            self.assertEqual(os.getxattr(destination.parent, entry.obtain.PREPARATION), marker)
            owner_file.unlink()

            with (patch("builtins.input", side_effect=replace_during_review) as decide,
                  self.assertRaisesRegex(entry.Refusal, "Unconfirmed preparation directory")):
                entry.obtain._run(args)
            decide.assert_called_once()
        self.assertTrue(os.path.samestat(original, parked.lstat()))
        self.assertFalse(os.path.samestat(original, destination.lstat()))
        self.assertEqual(list(parked.iterdir()), [])
        self.assertEqual(list(destination.iterdir()), [])
        self.assertEqual(list(destination.parent.iterdir()), [destination])
        self.assertEqual(os.getxattr(destination.parent, entry.obtain.PREPARATION), marker)
        self.assertFalse(os.path.lexists(initial.with_suffix(".switch")))
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(initial)), before)

    def test_missing_birth_lost_handle_before_target_pin_cannot_authorize_reuse(self):
        initial, destination, args = self._switch_with_missing_birth(stranded=False)
        before = entry.snapshot(self.root), entry.snapshot(initial)
        self.assertIsNone(entry.obtain._directory(self.storage)[2])
        with (patch.object(shutil.rmtree, "avoids_symlink_attacks", False),
              patch.object(entry.obtain, "_prepare", side_effect=AssertionError("unsupported storage")),
              self.assertRaisesRegex(entry.Refusal, "Preparation recovery requires")):
            entry.obtain._run(args)
        self.assertFalse(os.path.lexists(destination.parent))
        self.assertFalse(os.path.lexists(initial.with_suffix(".switch")))
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(initial)), before)

        with (patch("builtins.input", return_value="switch") as decide,
              patch.object(entry.obtain, "_save_record", side_effect=KeyboardInterrupt) as publish,
              self.assertRaises(KeyboardInterrupt)):
            entry.obtain._run(args)
        decide.assert_called_once()
        self.assertIn("Type switch", decide.call_args.args[0])
        publish.assert_called_once()
        self.assertEqual(publish.call_args.args[0], destination)
        self.assertEqual(publish.call_args.args[2], "pin.json")
        self.assertIsNone(entry.obtain._directory(destination)[2])
        self.assertEqual(entry.obtain._Choice.load(initial).preparing, args.version)
        self.assertFalse(os.path.lexists(destination / "pin.json"))
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(initial)), before)
        retained = entry.snapshot(self.storage)
        with (patch("builtins.input", side_effect=AssertionError("lost directory handle")),
              patch.object(entry.obtain, "_prepare", side_effect=AssertionError("unexpected installation")),
              patch.object(entry.obtain, "_transition", side_effect=AssertionError("unexpected transition")),
              self.assertRaisesRegex(entry.Refusal, "Unconfirmed preparation directory")):
            entry.obtain._run(args)
        self.assertEqual(entry.snapshot(self.storage), retained)
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(initial)), before)

    def test_missing_birth_approved_old_empty_directory_resumes_from_verified_pin(self):
        initial, destination, args = self._switch_with_missing_birth(stranded=True)
        original = destination.lstat()
        marker = os.getxattr(destination.parent, entry.obtain.PREPARATION)
        note = self.root / "recipient-note.txt"
        note.write_text("Keep this local edit.\n")
        retained = {p: entry.obtain.read(p) for p in (note, self.root / ".git/index", initial / "selection.json")}
        before = entry.snapshot(self.root), entry.snapshot(initial)
        # Permission to use an existing empty directory does not authorize activation.
        with patch("builtins.input", side_effect=["use empty preparation", ""]) as decline:
            self.assertEqual(entry.obtain._run(args), 1)
        self.assertEqual(decline.call_count, 2)
        self.assertTrue(os.path.samestat(original, destination.lstat()))
        self.assertEqual(list(destination.iterdir()), [])
        self.assertEqual(os.getxattr(destination.parent, entry.obtain.PREPARATION), marker)
        self.assertFalse(os.path.lexists(initial.with_suffix(".switch")))
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(initial)), before)

        publish = entry.obtain._save_record

        def stop_after_pin(home, fd, name, data):
            self.assertEqual((home, name), (destination, "pin.json"))
            publish(home, fd, name, data)
            raise KeyboardInterrupt

        with (patch("builtins.input", side_effect=["use empty preparation", "switch"]) as decide,
              patch.object(entry.obtain, "_save_record", side_effect=stop_after_pin) as save,
              self.assertRaises(KeyboardInterrupt)):
            entry.obtain._run(args)
        save.assert_called_once()
        self.assertEqual(decide.call_count, 2)
        self.assertIn("use empty preparation", decide.call_args_list[0].args[0])
        self.assertIn("Type switch", decide.call_args_list[1].args[0])
        self.assertTrue(os.path.samestat(original, destination.lstat()))
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(initial)), before)
        self.assertEqual(entry.obtain._Choice.load(initial).preparing, args.version)
        self.assertEqual(os.getxattr(destination.parent, entry.obtain.PREPARATION), marker)
        pin = entry.obtain.read(destination / "pin.json")
        self.assertIsNotNone(pin)
        self.assertEqual(entry.obtain._record(destination, "pin.json")["release"]["version"], args.version)

        with (patch("builtins.input", return_value="switch") as decide,
              patch.object(entry.obtain, "_prepare", side_effect=AssertionError("unexpected reinstallation")),
              patch.object(entry.obtain, "_save_record", side_effect=AssertionError("unexpected second pin"))):
            self.assertEqual(entry.obtain._run(args), 0)
        decide.assert_called_once()
        self.assertIn("Type switch", decide.call_args.args[0])
        active = entry.obtain._Choice.load(initial)
        self.assertEqual(active.active, args.version)
        self.assertTrue(os.path.samestat(original, destination.lstat()))
        self.assertEqual(active.pins, {"initial": entry.obtain._pin_identity(initial),
                                      args.version: entry.obtain._pin_identity(destination)})
        self.assertIsNone(active.staging)
        self.assertIsNone(active.pending)
        self.assertIsNone(active.preparing)
        self.assertTrue(entry.obtain.same_file(pin, entry.obtain.read(destination / "pin.json")))
        self.assertEqual(entry.snapshot(initial), before[1])
        for path, saved in retained.items():
            self.assertTrue(entry.obtain.same_file(saved, entry.obtain.read(path)))
        self.assertEqual((initial / "selection.json").read_bytes(), (destination / "selection.json").read_bytes())
        journal = json.loads((self.root / ".git/graphvon/adoption/state.json").read_bytes())
        self.assertNotIn("release_change", journal)
        self.assertEqual(set(journal["items"]), {"license", "method", "profile", *entry.obtain.EVENTS})
        manifest = entry.build.sha256((destination / "bundle/manifest.json").read_bytes())
        for row in journal["items"].values():
            self.assertEqual(row["release"], manifest)
            self.assertEqual(row["version"], args.version)
            self.assertEqual(row["phase"], "installed")
        for event in entry.obtain.EVENTS:
            self.assertIn(str(destination / "venv/bin/python"), (self.root / ".git/hooks" / event).read_text())
        self.assertIn("pre-commit: passed", self.git(self.root, "hook", "run", "pre-commit").stderr)
        message = self.base / "message"
        message.write_text("Check both roles after activation\n")
        self.assertIn("commit-msg: passed", self.git(self.root, "hook", "run", "commit-msg", "--", message).stderr)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_052_ARCHIVE"), "Supply the original 0.5.2 archive")
class Ordered052Tests(_OrderedRoundTrip, _ObtainFixtures):
    previous = "0.5.2"
    manifest = transition.DIRECT_052


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_050_ARCHIVE"), "Supply the original 0.5.0 archive")
class Ordered050Tests(_OrderedRoundTrip, _ObtainFixtures):
    previous = "0.5.0"
    manifest = transition.DIRECT_050

    def test_skip_retains_the_independent_method_and_each_git_decision(self):
        manual, selection, target, takeover = self.manual_inputs(
            previous=self.previous, destination=self.destination)
        original_profile = self.root / ".git/graphvon/adoption/profile.json"
        method = self.root / ".graphvon/method.toml"
        source = json.loads(original_profile.read_bytes())
        self.assertEqual(set(source["handlers"]), {"pre-commit", "commit-msg"})
        # Every historical step on this input preserves these owner decisions.
        # No expected field is derived from the updater's plan or its migration table.
        fields = ("method", "method_sha256", "documents", "message", "skills", "templates", "sources", "records")
        expected = {field: source[field] for field in fields}
        kept = method.read_bytes(), selection.read_bytes(), entry.snapshot(manual)
        self.events()
        result = self.switch(*target, *takeover)
        reports = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
        plan, = [report["plan"] for report in reports if "plan" in report]
        self.assertEqual(plan["migration_path"], ["0.5.0", "0.5.1", "0.5.2", "0.6.0", "0.6.1", "0.6.2"])
        current = json.loads(original_profile.read_bytes())
        self.assertEqual({key: current[key] for key in fields}, expected)
        self.assertEqual(set(current["handlers"]), {"pre-commit", "commit-msg"})
        self.assertEqual(kept, (method.read_bytes(), selection.read_bytes(), entry.snapshot(manual)))
        target_python = Path(reports[-1]["python"])
        self.assertEqual(reports[-1]["release"]["version"], "0.6.2")
        self.assertEqual(set(self.storage.rglob("venv")), {target_python.parent.parent})
        for name in ("pre-commit", "commit-msg"):
            hook = self.root / ".git/hooks" / name
            self.assertIn(str(target_python), hook.read_text())
            self.assertEqual(current["handlers"][name]["sha256"], entry.build.sha256(hook.read_bytes()))
        self.events()

    def test_missing_final_step_holds_before_even_the_manual_reference(self):
        manual, selection, target, _ = self.manual_inputs(previous=self.previous, destination=self.destination)
        args = SimpleNamespace(switch=True, version=self.destination, preview=False,
                               from_record=self.metadata, from_bundle=manual / "bundle",
                               from_python=manual / "venv/bin/python", profile=selection,
                               record=target[3], offline=self.supply)
        before = entry.snapshot(self.base)
        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch.object(transition, "_CONTRACTS", transition._CONTRACTS[:-1]),
              patch.object(entry.obtain, "_manual_selection") as reference,
              patch.object(entry.obtain, "_prepare") as prepare,
              self.assertRaisesRegex(transition.Refusal, "Missing migration")):
            entry.obtain._run(args)
        reference.assert_not_called()
        prepare.assert_not_called()
        self.assertEqual(entry.snapshot(self.base), before)

    def test_resume_partial_publication_in_each_direction_without_a_middle_kit(self):
        initial, target = self.pinned_inputs(previous=self.previous)
        previous = "--preview", self.previous, "--record", self.metadata
        journal = self.root / ".git/graphvon/adoption/state.json"
        updated = initial.with_suffix(".versions") / self.destination
        for request, home in ((target, updated), (previous, initial)):
            self.interrupt_switch(request, "pre-commit", operation="apply")
            partial = json.loads(journal.read_bytes())["release_change"]
            self.assertTrue(partial["files"]["pre-commit"][1])
            self.assertEqual(partial["basis"]["migration_path"][-1], request[1])
            published = pair.observed(self.root / ".git/hooks/pre-commit")
            self.assertIn('"operation":"resume"', self.switch(*request, repeat=True).stdout)
            self.assertEqual(pair.observed(self.root / ".git/hooks/pre-commit"), published)
            self.assert_active(home, request[:4])
            self.assertEqual(set(self.storage.rglob("venv")), {initial / "venv", updated / "venv"})


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_041_ARCHIVE"), "Supply the original 0.4.1 archive")
class Ordered041Tests(_OrderedRoundTrip, _ObtainFixtures):
    previous = "0.4.1"
    manifest = transition.DIRECT_041


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_040_ARCHIVE"), "Supply the original 0.4.0 archive")
class Ordered040Tests(_OrderedRoundTrip, _ObtainFixtures):
    previous = "0.4.0"
    manifest = transition.DIRECT_040


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_030_ARCHIVE"), "Supply the original 0.3.0 archive")
class Ordered030Tests(_OrderedRoundTrip, _ObtainFixtures):
    previous = "0.3.0"
    manifest = transition._MATERIAL_MANIFEST


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_052_ARCHIVE"), "Supply the original 0.5.2 archive")
class HotfixUpdateTests(_ManualRoundTrip, _ObtainFixtures):
    previous = "0.5.2"
    manifest = transition.DIRECT_052
    compare = entry.ObtainTests.compare
    assert_active = entry.ObtainTests.assert_active

    def test_pinned_hotfix_returns_offline_with_the_candidate_client(self):
        initial, target = self.pinned_inputs(previous=self.previous)
        self.assertEqual(entry.build.sha256((initial / "bundle/manifest.json").read_bytes()), self.manifest)
        saved = entry.snapshot(initial)
        updated = initial.with_suffix(".versions") / DESTINATION
        previous = ("--preview", self.previous, "--record", self.metadata)
        for request, home in ((target, updated), (previous, initial), (target[:4], updated)):
            result = self.switch(*request, repeat=request != target)
            rows = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
            executors, = [row["executors"] for row in rows if "executors" in row]
            self.assertEqual(executors["transition"], str(updated / "venv/bin/python"))
            self.assertEqual(rows[-1]["status"], "switched")
            if request == target:
                shutil.rmtree(self.supply)
            self.assert_active(home, request[:4])
            self.assertEqual(entry.snapshot(initial), saved)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_051_ARCHIVE"), "Supply the original 0.5.1 archive")
class ManualUpdateTests(_ManualRoundTrip, _ObtainFixtures):
    previous = PRIOR
    manifest = transition.DIRECT_051

    def interrupted_reference(self, boundary):
        manual, selection, target, takeover = self.manual_inputs(previous=PRIOR, destination=DESTINATION)
        before = entry.snapshot(self.root), entry.snapshot(manual)
        self.interrupt(boundary, *target, *takeover)
        saved, = self.storage.glob("*/selection.json")
        self.assertEqual(saved.with_name("pin.json").exists(), boundary == "after pin")
        self.assertEqual(saved.read_bytes(), selection.read_bytes())
        self.assertIn(entry.obtain.PREPARATION, os.listxattr(saved.parent))
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(manual)), before)
        return manual, saved, (*target, *takeover)

    def test_resume_the_interrupted_manual_reference(self):
        _, saved, args = self.interrupted_reference("before pin")
        before = pair.observed(saved)
        self.switch(*args)
        self.assertEqual(pair.observed(saved), before)
        self.assertNotIn(entry.obtain.PREPARATION, os.listxattr(saved.parent))
        self.events()

    def test_declining_after_interrupted_pin_and_discard_releases_only_the_reference(self):
        manual, saved, args = self.interrupted_reference("after pin")
        before = entry.snapshot(self.root), entry.snapshot(manual), pair.observed(saved)
        self.interrupt("discard pin", *args)
        self.assertFalse(saved.with_name("pin.json").exists())
        self.assertIn(entry.obtain.PREPARATION, os.listxattr(saved.parent))
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(manual), pair.observed(saved)), before)
        self.interrupt("discard selection", *args)
        self.assertEqual(list(saved.parent.iterdir()), [])
        self.assertIn(entry.obtain.PREPARATION, os.listxattr(saved.parent))
        self.switch(*args, reply=None)
        self.assertEqual(list(self.storage.glob("*")), [])
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(manual)), before[:2])
        self.events()

    def replace_selection(self, saved):
        before = pair.observed(saved)
        replacement = self.base / "copy"
        shutil.copy2(saved, replacement)
        replacement.replace(saved)
        after = pair.observed(saved)
        self.assertNotEqual(after[0], before[0])
        self.assertEqual(after[2:], before[2:])

    def check_manual_replacement(self, boundary):
        _, saved, args = self.interrupted_reference(boundary)
        self.replace_selection(saved)
        marker = os.getxattr(saved.parent, entry.obtain.PREPARATION)
        before = entry.snapshot(self.base)
        refused = self.switch(*args, status=2, reply=None)
        self.assertIn("selection instance changed", refused.stderr.lower())
        self.assertEqual(entry.snapshot(self.base), before)
        self.assertEqual(os.getxattr(saved.parent, entry.obtain.PREPARATION), marker)
        self.events()

    def test_reject_an_identical_replacement_before_the_first_pin(self):
        self.check_manual_replacement("before pin")

    def test_reject_an_identical_replacement_halfway_through_discard(self):
        self.check_manual_replacement("discard pin")

    def test_repeat_uses_the_verified_pin_serving_the_shared_executor(self):
        _, python = self.install_preview(self.base / "executor", PRIOR)
        shared = "--shared-python", python
        initial, target = self.pinned_inputs(*shared, "--shared-owner", "--coordinated")
        self.assertNotEqual(python, initial / "venv/bin/python")
        slots = [self.root / ".git/hooks" / event for event in ("pre-commit", "commit-msg")]
        saved = entry.snapshot(initial), list(map(pair.observed, slots))
        message = self.base / "message"
        message.write_text("Keep the original executor\n")
        for request in (target, ("--preview", PRIOR), target[:2]):
            result = self.switch(*request, *shared, repeat=request != target)
            rows = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
            plan, = [row["plan"] for row in rows if "plan" in row]
            self.assertEqual(plan["shared_pair"]["manifest"], transition.DIRECT_051)
            self.assertEqual(rows[-1]["status"], "switched")
            if request == target:
                shutil.rmtree(self.supply)
                self.metadata.unlink()
                target[3].unlink()
            before = entry.snapshot(self.root), entry.snapshot(self.storage)
            check = self.switch(*request[:2], *shared, repeat=True)
            current = json.loads(check.stdout.splitlines()[-1])
            self.assertEqual((current["status"], current["release"]["version"]), ("current", request[1]))
            self.assertEqual((entry.snapshot(self.root), entry.snapshot(self.storage)), before)
            self.assertEqual((entry.snapshot(initial), list(map(pair.observed, slots))), saved)
            profile = json.loads((self.root / ".git/graphvon/adoption/profile.json").read_bytes())
            self.assertEqual(profile["shared_executor"]["python"], str(python))
            for event in ("pre-commit", "commit-msg"):
                args = ("--", str(message)) if event == "commit-msg" else ()
                observed = self.git(self.root, "hook", "run", event, *args)
                self.assertIn(f"graphvon {event}: passed", observed.stderr)

        # Only the inactive 0.5.1 pin supplies the retained executor's kit.
        (initial / "bundle").rename(self.base / "unavailable")
        before = entry.snapshot(self.root), entry.snapshot(self.storage)
        self.switch(*target[:2], *shared, repeat=True, status=2)
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(self.storage)), before)

    def interrupted_target(self):
        initial, target = self.pinned_inputs()
        before = entry.snapshot(self.root), entry.snapshot(initial)
        self.interrupt("target selection", *target, umask=0o077)
        updated = initial.with_suffix(".versions") / DESTINATION
        self.assertFalse((updated / "venv").exists())
        self.assertEqual((updated / "selection.json").read_bytes(), (initial / "selection.json").read_bytes())
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(initial)), before)
        return initial, updated, target

    def interrupted_discard(self):
        initial, target = self.pinned_inputs()
        before = entry.snapshot(self.root), entry.snapshot(initial)
        self.interrupt("discard target", *target)
        folder = initial.with_suffix(".versions")
        self.assertEqual(list(folder.iterdir()), [])
        marker = json.loads(os.getxattr(folder, entry.obtain.PREPARATION))
        self.assertTrue(marker["seal"])
        self.assertEqual(marker["discard"], marker["seal"])
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(initial)), before)
        return initial, folder, target

    def test_retry_after_target_discard_finishes_only_the_interrupted_cleanup(self):
        initial, folder, target = self.interrupted_discard()
        before = entry.snapshot(self.root), entry.snapshot(initial)
        result = self.switch(*target, reply=None)
        self.assertIn("Preview only", result.stdout)
        self.assertFalse(folder.exists())
        self.assertEqual(list(self.storage.iterdir()), [initial])
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(initial)), before)
        self.assertIn("graphvon pre-commit: passed", self.git(self.root, "hook", "run", "pre-commit").stderr)

    def assert_preparation_held(self, folder, target, reason):
        before = entry.snapshot(self.root), entry.snapshot(self.storage)
        marker = os.getxattr(folder, entry.obtain.PREPARATION)
        refused = self.switch(*target, reply=None, status=2)
        self.assertIn(reason, refused.stderr.lower())
        self.assertEqual((entry.snapshot(self.root), entry.snapshot(self.storage)), before)
        self.assertEqual(os.getxattr(folder, entry.obtain.PREPARATION), marker)
        self.assertIn("graphvon pre-commit: passed", self.git(self.root, "hook", "run", "pre-commit").stderr)

    def test_empty_replacement_after_discard_is_never_adopted_or_removed(self):
        _, folder, target = self.interrupted_discard()
        (folder / DESTINATION).mkdir(mode=0o700)
        self.assert_preparation_held(folder, target, "preparation directory was replaced")

    def test_missing_target_without_discard_evidence_stays_unconfirmed(self):
        _, updated, target = self.interrupted_target()
        moved = updated.rename(self.base / "unconfirmed")
        before = entry.snapshot(moved)
        self.assert_preparation_held(updated.parent, target, "missing")
        self.assertEqual(entry.snapshot(moved), before)

    def test_replaced_target_selection_survives_an_interrupted_preview(self):
        _, updated, target = self.interrupted_target()
        self.replace_selection(updated / "selection.json")
        self.assert_preparation_held(updated.parent, target, "selection instance changed")

    def test_resume_owned_target_then_return_to_the_original_pin(self):
        previous = "--preview", PRIOR
        initial, updated, target = self.interrupted_target()
        saved = entry.snapshot(initial)
        self.switch(*target, umask=0o077)
        self.assertEqual(stat.S_IMODE(reader(initial).stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE(reader(updated).stat().st_mode), 0o600)
        shutil.rmtree(self.supply)
        for request, home in ((previous, initial), (target[:2], updated)):
            result = json.loads(self.switch(*request, repeat=True).stdout.splitlines()[-1])
            self.assertEqual(result["python"], str(home / "venv/bin/python"))
            self.assertEqual(entry.snapshot(initial), saved)
            check = self.call(*request, "--git", "--apply", repeat=True)
            self.assertIn("graphvon pre-commit: passed", check.stderr)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_051_ARCHIVE"), "Supply the original 0.5.1 archive")
class Ordered051Tests(_OrderedRoundTrip, _ObtainFixtures):
    previous = PRIOR
    manifest = transition.DIRECT_051
    test_repeat_uses_the_verified_pin_serving_the_shared_executor = (
        ManualUpdateTests.test_repeat_uses_the_verified_pin_serving_the_shared_executor
    )


class ReaderTests(pair._Recipients):
    @classmethod
    def setUpClass(cls):
        cls.kits = {pair.OLD: pair.kit(pair.OLD, "a"), pair.NEW: pair.kit(pair.NEW, "b")}

    def test_access_content_and_binding_failures_are_distinct(self):
        source = self.site[pair.OLD] / "graphvon/contracts.py"
        target = self.site[pair.NEW] / "graphvon/contracts.py"
        source.chmod(0o600)
        target.chmod(0o644)
        self.install(git=True)
        self.run_process(["git", "add", "practice.toml", "forms/task.md"])
        self.assertEqual(source.read_bytes(), target.read_bytes())
        before = self.snapshot()
        with (patch.object(os, "geteuid", return_value=os.geteuid() + 1),
              self.assertRaisesRegex(transition.Refusal, r"graphvon/.+\.py.*owner")):
            transition._reader_access(target.parent, pair.NEW)
        for mode in (0o664, 0o602, 0o700, 0o4600):
            with self.subTest(mode=oct(mode)):
                target.chmod(mode)
                reason = self.switch(status=2)["reason"]
                self.assertIn("graphvon/contracts.py", reason)
                self.assertIn("mode", reason)
                self.assertEqual(stat.S_IMODE(target.stat().st_mode), mode)
                self.assertEqual(self.snapshot(), before)
        target.chmod(0o644)
        source.write_bytes(source.read_bytes() + b"\n")
        reason = self.switch(status=2)["reason"]
        self.assertIn("contracts.py", reason)
        self.assertIn("content", reason)
        self.assertEqual(self.snapshot(), before)
        source.write_bytes(target.read_bytes())
        self.assertEqual(self.switch()["status"], "ready")
        # Both permissions are permitted at install time. An adopted
        # provider still has to match the selection it was bound to.
        source.chmod(0o644)
        self.assertEqual(self.switch(status=2)["status"], "held")
        self.assertEqual(self.snapshot(), before)
        source.chmod(0o600)
        self.assertEqual(self.switch()["status"], "ready")


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_050_ARCHIVE") and os.environ.get("GRAPHVON_TEST_051_ARCHIVE"),
                     "Supply the published 0.5.0 and 0.5.1 archives")
class SharedUpdateTests(pair._Recipients):
    earlier = True
    command_timeout = 360
    destination = DESTINATION

    @classmethod
    def setUpClass(cls):
        def kit(release):
            _, files, _ = release
            return json.loads(files["manifest.json"])["wheel"], files

        executor = kit(entry.original_fixture(SHARED))
        cls.kits = {pair.OLD: kit(entry.original_fixture(PRIOR)), pair.NEW: kit(candidate(cls.destination)),
                    "neighbor": executor, "shared": executor}

    def select(self, version, root, heading):
        self.profile = self.base / (heading + ".json")
        self.profile.write_text(json.dumps({
            "version": 1, "method": "practice.toml", "templates": {}, "skills": {}, "codex": False,
            "documents": [{"path": "note.md", "headings": [heading]}],
            "message": {"subject_required": True, "required_sections": [heading]},
        }))
        (root / "practice.toml").write_text(pair.METHOD)
        (root / "note.md").write_text(f"# {heading}\nPreserve this project decision.\n")
        self.run_process(["git", "add", "practice.toml", "note.md"], cwd=root)
        shared = "--shared-python", self.shared_python
        plan = self.adopt(version, "plan", *shared, cwd=root)
        applied = self.adopt(version, "apply", "--plan", plan["plan_id"], "--coordinated",
                             "--shared-owner", *shared, cwd=root)
        self.assertEqual(applied["status"], "done")

    def events(self, root, heading):
        run = ["git", "hook", "run"]
        result = self.run_process([*run, "pre-commit"], cwd=root)
        self.assertIn("graphvon pre-commit: passed", result.stderr)
        message = self.base / "proposed"
        message.write_text("Change\n")
        result = self.run_process([*run, "commit-msg", "--", message], cwd=root, status=1)
        self.assertIn(f"Missing commit section '{heading}'", result.stderr)
        message.write_text(f"Change\n\n{heading}: Preserve this project decision.\n")
        result = self.run_process([*run, "commit-msg", "--", message], cwd=root)
        self.assertIn("graphvon commit-msg: passed", result.stderr)

    def check_current_provider(self, shared):
        record = self.base / "source-release.json"
        record.write_text(json.dumps(entry.original_fixture(PRIOR)[0]))
        command = [sys.executable, "-I", "-B", entry.ROOT / "src/graphvon/obtain.py",
                   "--switch", "--preview", PRIOR, "--record", record, "--from-record", record,
                   "--profile", self.profile, "--from-bundle", self.bundle[pair.OLD],
                   "--from-python", self.python[pair.OLD], "--shared-python", self.shared_python]
        before = self.snapshot()
        self.assertIn("--shared-bundle", self.run_process(command, status=2).stderr)
        self.assertIn("--shared-bundle", self.run_process(
            [*command, "--shared-bundle", self.bundle[pair.OLD]], status=2,
        ).stderr)
        module = self.site["shared"] / "graphvon/contracts.py"
        mode = stat.S_IMODE(module.stat().st_mode)
        module.chmod(0o664)
        refused = self.run_process([*command, *shared], status=2)
        self.assertIn("graphvon/contracts.py", refused.stderr)
        self.assertIn("0664", refused.stderr)
        self.assertEqual(stat.S_IMODE(module.stat().st_mode), 0o664)
        module.chmod(mode)
        result = self.run_process([*command, *shared])
        self.assertEqual(json.loads(result.stdout.splitlines()[-1])["status"], "current")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(list((self.base / ".local/share/graphvon/releases").glob("*")), [])

    def test_third_provider_stays_bound_to_its_original_supply_and_both_consumers(self):
        self.run_process(["git", "init", "-q", "--template="])
        other = self.base / "second-project"
        self.run_process(["git", "worktree", "add", "-q", "--orphan", other])
        self.shared_python = self.python["shared"]
        self.select("neighbor", other, "Neighbor")
        self.select(pair.OLD, self.root, "Project")
        shared = "--shared-bundle", self.bundle["shared"]
        self.check_current_provider(shared)
        manifest = self.bundle["shared"] / "manifest.json"
        original = manifest.read_bytes()
        before = self.snapshot()
        self.assertIn("--shared-bundle", self.switch(status=2)["reason"])
        # Same version, same installed providers, different supply identity.
        manifest.write_bytes(original + b"\n")
        self.assertEqual(self.switch("preview", *shared, status=2)["status"], "held")
        self.assertEqual(self.snapshot(), before)
        manifest.write_bytes(original)
        method = other / "practice.toml"
        method.write_text("Independent edit.\n")
        damaged = self.snapshot(), pair.observed(method)
        self.assertEqual(self.switch("compare", *shared, status=2)["status"], "held")
        self.assertEqual((self.snapshot(), pair.observed(method)), damaged)
        method.write_text(pair.METHOD)

        neighbor = Path(self.run_process([
            "git", "rev-parse", "--path-format=absolute", "--git-path", "graphvon/adoption/profile.json",
        ], cwd=other).stdout.strip())
        keep = [neighbor, neighbor.with_name("state.json"), self.root / "practice.toml", other / "practice.toml",
                *(self.root / ".git/hooks" / event for event in ("pre-commit", "commit-msg"))]
        saved = list(map(pair.observed, keep))
        for reverse, version in ((False, self.destination), (True, PRIOR)):
            plan = self.switch("preview", *shared, reverse=reverse)
            retained = plan["shared_pair"]
            self.assertEqual((retained["version"], retained["manifest"]), (SHARED, transition.DIRECT_050))
            self.assertEqual((retained["handoff"], retained["selections"]), ("retain", 2))
            self.assertEqual(plan["to"]["version"], version)
            result = self.switch(plan["operation"], *shared, "--coordinated", "--plan", plan["plan_id"],
                                 reverse=reverse)
            self.assertEqual(result["status"], "done")
            self.assertEqual(self.switch("preview", *shared, reverse=reverse)["status"], "unchanged")
            self.assertEqual(list(map(pair.observed, keep)), saved)
            self.events(self.root, "Project")
            self.events(other, "Neighbor")


class OrderedSharedUpdateTests(SharedUpdateTests):
    destination = ORDERED
