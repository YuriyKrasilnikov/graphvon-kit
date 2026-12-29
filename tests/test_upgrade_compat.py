"""Offline transfer from a published preview to a local candidate.

Use the original archived wheels and synthetic release records. These
checks do not establish publication or recipient acceptance.
"""

from functools import cache
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import test_obtain as entry
import test_transition as pair
from graphvon import transition


PRIOR = "0.5.1"
DESTINATION = "0.6.0"
SHARED = "0.5.0"


@cache
def candidate():
    return entry.fixture(DESTINATION, False)


def reader(home):
    path, = (home / "venv/lib").glob("python*/site-packages/graphvon/contracts.py")
    return path


class ClientTests(unittest.TestCase):
    def test_selects_the_compatible_client_in_each_direction(self):
        for earlier, client in ((transition.DIRECT_050, transition.DIRECT_051),
                                (transition.DIRECT_051, "a" * 64),
                                (transition.DIRECT_052, "a" * 64)):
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


class _ObtainFixtures(unittest.TestCase):
    setUp = entry.ObtainTests.setUp
    supply_release = entry.ObtainTests.supply_release
    git = entry.ObtainTests.git
    call = entry.ObtainTests.call
    switch = entry.ObtainTests.switch
    install_preview = entry.EarlierObtainTests.install_preview
    manual_inputs = entry.EarlierObtainTests.manual_inputs
    command_timeout = 300

    def pinned_inputs(self, *options, previous=PRIOR):
        self.call("--preview", previous, "--git", *options, "--record", self.metadata, "--offline", self.supply,
                  "--apply", reply="apply\n", status=1, umask=0o022)
        self.git(self.root, "add", "--", ".graphvon")
        initial, = self.storage.iterdir()
        return initial, ("--stable", DESTINATION, "--record", self.supply_release(self.stable), "--offline", self.supply)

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
        cls.stable = candidate()
        cls.cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()

    def test_mixed_modes_manual_takeover_return_and_repeat_without_supply(self):
        manual, selection, target, takeover = self.manual_inputs(
            previous=self.previous, destination=DESTINATION, umask=0o077,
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
                staging, = [row["preparation"] for row in reports
                            if row.get("preparation", {}).get("directory", "").endswith("/" + DESTINATION)]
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
        self.events()
        shutil.rmtree(self.supply)
        self.metadata.unlink()
        target[3].unlink()
        for request, python in ((("--preview", self.previous), manual / "venv/bin/python"),
                                (("--stable", DESTINATION), updated / "venv/bin/python")):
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

    @classmethod
    def setUpClass(cls):
        def kit(release):
            _, files, _ = release
            return json.loads(files["manifest.json"])["wheel"], files

        executor = kit(entry.original_fixture(SHARED))
        cls.kits = {pair.OLD: kit(entry.original_fixture(PRIOR)), pair.NEW: kit(candidate()),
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
        for reverse, version in ((False, DESTINATION), (True, PRIOR)):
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
