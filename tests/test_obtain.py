"""Offline direct-release fixtures, native uv environments and real Git dispatch.

Run with python -I -B and a cached build backend and PyYAML wheel. Alternatively
set GRAPHVON_TEST_PYYAML_WHEEL to a compatible trusted wheel for the recipients.
Synthetic records exercise selection without claiming a public release observation.
"""

from argparse import Namespace
from contextlib import chdir, redirect_stderr, redirect_stdout
from dataclasses import asdict, replace
import base64
import errno
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import select
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlunsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
try:
    from graphvon import adoption_state, obtain
    from graphvon.contracts import Refusal
    from release import build
finally:
    del sys.path[:2]


# This local target must not claim a published numeric preview as stable.
SYNTHETIC_STABLE = "0.4.2"


# These published previews have their own archive digests and channel.
# Keep the Alpha's expected identity independent of the migration registry.
ALPHA_MANIFEST = "2977a517b42146124a033483da6926b29d6e7bbf1dd7f4711a3aaa39f717c763"
ALPHA2_MANIFEST = "23474c3e06216fe19ca0400d5130910f06ba0fa7a5a51f4deed72e5d12436122"
ALPHA3_MANIFEST = "eadefe8b77a6666b43bb0c8160527f618ad010f75a54bff15c35816294486cae"
ALPHA4_MANIFEST = "a9d5e359d0b790330a718587ade260c0935b5ca9d15f0e953a20a0ac52ffa6b0"
ALPHA5_MANIFEST = "17a757258cf41e22f2388f3dc92e2fe66ef55667feb3217385390c609a045e29"
ALPHA_INPUTS = {
    # Release ID, source revision and wheel digest from the published records.
    "0.6.2a1": (506205186, "227ca29d0a9a14209d33be39762f327b7585ace9",
                "cbccdacb89a45586d973bf0cc1ef5b59b1f50b8bb80cae568ecf637c6420e4b8"),
    "0.6.2a2": (506271815, "2d9f7ce36514267c93f1d6363a917de29a2af2e9",
                "c7a150e122f204f6dc393e9385503369cf10b820b6e4b1d432a480f856209a48"),
    "0.6.2a3": (506486581, "f39111b6a5229604e1e6dfe0c59aab43f561e544",
                "a717465e36c6af44051e6390dbf6c7abd623be3f466c903dbf4371842947d1da"),
    "0.6.2a4": (506671137, "208f11c7241c0db879d3237a0ff2b945ae13a682",
                "6a5dd1c878404c25ff95371f09a2daf8d911af814728470a98468f83f908890b"),
    "0.6.2a5": (506764391, "7accc16111a1761fdd2660c023677bd77f33ab79",
                "d7b7b3745c9e00c1f4f4b4000a8494313199ee0c36a769b30c68b294895be472"),
}
PUBLISHED_ARCHIVES = {
    "0.3.0": "7ef9caccc9c3114a0ead64c335ccd43cf8c1ef5d5baa5169008c2aa6d2752876",
    "0.4.0": "fe63c529b7d90540cfe1713ec066c09be4e6cc8299ca3d090e4288a4b7bf4c6f",
    "0.4.1": "91700cc24ee57ef85dcf50f3435adb31038d03ca6ae5a5e6d90834619628617b",
    "0.5.0": "ebed3b5f44ee390a65adaef9970789134cd62aa83e24a9291fe2ee6c6953cf83",
    "0.5.1": "3915e44923d3eee6a6d5fc67cfd0ea64e6e42399a1b58116ca192c2c657eacee",
    "0.5.2": "6b153347a0ccba34abba8dc2f8e3897c20d29ca68ab43fbaa23c9fc5332dd440",
    "0.6.2a1": "5bd6c11bb43e38470e3d2a6fc75aa7c52329cebf3a014993940fc70b4c74c5af",
    "0.6.2a2": "01c7ea74f7155f896e52234e76e81ac0ada256158ff272362dc72f88b44b0b70",
    "0.6.2a3": "75bd481c1221a6eac12286c0d506d0b3f6582315d82069eb4daad1084e8a4ed0",
    "0.6.2a4": "858abfacebe2c5ae69373c42c832facfa8f2eec722ba2209e39144e998dc2041",
    "0.6.2a5": "6f13a136d441d74e260a345d02686ca365b2759e2db6a98a1ae7dc8e358c5e33",
}


def record(version="0.2.0", preview=True, number=1):
    tag = "v" + version
    path = f"/{obtain.REPOSITORY}/releases/tag/{tag}"
    return {
        "tag_name": tag, "prerelease": preview, "draft": False,
        "id": number, "node_id": f"release-{number}",
        "html_url": urlunsplit(("https", "github.com", path, "", "")),
        "body": ("## Verified inputs\n\n"
                 f"- Source revision: {'a' * 40}\n"
                 f"- Archive SHA-256: {'b' * 64}\n"
                 f"- Wheel SHA-256: {'c' * 64}\n"),
        "assets": [{"id": 1, "name": f"graphvon-{version}.tar"},
                   {"id": 2, "name": f"graphvon-{version}.tar.sha256"}],
    }


class DirectObservationTests(unittest.TestCase):
    """Verify the historical identity boundary without building another distribution."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="graphvon-direct-observation-")))
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()
        self.manifest = self.bundle / "manifest.json"
        self.manifest.write_text("{}\n")
        self.manifest.chmod(0o644)
        (self.root / "venv/lib/python3.11/site-packages/graphvon").mkdir(parents=True)
        self.profile = self.root / "selection.json"
        self.profile.write_text("{}\n")
        self.kit = self.enterContext(patch.object(obtain, "Bundle")).return_value
        self.kit.revision = "a" * 40
        self.kit.wheel = "graphvon.whl"
        self.kit.source.return_value = adoption_state.File(b"wheel", 0o644)
        self.observer = self.enterContext(patch.object(obtain, "TransitionInstallation")).return_value.observe
        self.observer.return_value = {"checked": True}

    def installation(self, version):
        from graphvon.transition import DIRECT_040, DIRECT_041, DIRECT_050, DIRECT_051, DIRECT_052

        self.kit.version = version
        self.kit.sha = {"0.3.0": obtain._MATERIAL_MANIFEST, "0.4.0": DIRECT_040, "0.4.1": DIRECT_041,
                        "0.5.0": DIRECT_050, "0.5.1": DIRECT_051, "0.5.2": DIRECT_052,
                        "0.6.2a1": ALPHA_MANIFEST, "0.6.2a2": ALPHA2_MANIFEST,
                        "0.6.2a3": ALPHA3_MANIFEST, "0.6.2a4": ALPHA4_MANIFEST,
                        "0.6.2a5": ALPHA5_MANIFEST}[version]
        archive = PUBLISHED_ARCHIVES[version]
        release = replace(obtain.Release.select(record(version), version, True),
                          archive_sha256=archive, wheel_sha256=obtain.digest(b"wheel"))
        return obtain.Installation(self.root, release, "", -1,
                                   {"bundle": str(self.bundle), "python": str(self.root / "venv/bin/python")})

    def test_full_upgrade_direct_participant_uses_original_publication_channel(self):
        peer = Namespace(root=self.root, git_dir=self.bundle)
        publication = self.root / "release.json"
        request = Namespace(path=self.root / "selection.upgrade", checkout=None, saved=True,
                            direct={str(self.root): {"record": str(publication), "profile": str(self.profile),
                                                     "bundle": str(self.bundle),
                                                     "python": str(self.root / "venv/bin/python")}})
        for version, preview in (("0.4.0", True), ("0.6.0", False),
                                 *((v, True) for v in ALPHA_INPUTS)):
            with self.subTest(version=version), patch.object(obtain.Installation, "observation",
                                                           autospec=True, return_value="verified") as verify:
                publication.write_text(json.dumps(record(version, preview)))
                installed, selection = obtain._FullUpgrade._participant(request, peer)
                self.assertEqual(installed.release, obtain.Release.select(record(version, preview), version, preview))
                self.assertEqual(selection, self.profile)
                verify.assert_called_once_with(replace(installed, seal=""), selection)
        publication.write_text(json.dumps(dict(record("0.6.0", False), draft=True)))
        with self.assertRaises(Refusal):
            obtain._FullUpgrade._participant(request, peer)

    def test_archive_identity_is_checked_for_each_original_release_before_provider_use(self):
        for version in PUBLISHED_ARCHIVES:
            with self.subTest(version=version):
                installed = self.installation(version)
                self.assertTrue(installed.observation())
                self.observer.reset_mock()
                before = snapshot(self.root)
                for changed in (replace(installed.release, archive_sha256="0" * 64),
                                replace(installed.release, preview=False)):
                    with self.subTest(release=changed), self.assertRaisesRegex(Refusal, "matching published"):
                        replace(installed, release=changed).observation()
                    self.observer.assert_not_called()
                    self.assertEqual(snapshot(self.root), before)

    def test_rejects_unpublished_manifest_before_provider_use(self):
        for version in ("0.5.0", "0.5.1", "0.5.2", *ALPHA_INPUTS):
            with self.subTest(version=version):
                installed = self.installation(version)
                self.kit.sha = "0" * 64
                with self.assertRaisesRegex(Refusal, "matching published"):
                    installed.observation()
                self.observer.assert_not_called()

    def test_pinned_hotfix_rejects_mixed_release_inputs_before_provider_use(self):
        installed = replace(self.installation("0.5.2"), manual=None)
        manifest = self.kit.sha
        previous = self.installation("0.5.1")
        old_manifest = self.kit.sha
        self.kit.version = "0.5.2"
        release = installed.release
        for identity, record_input in (
            (old_manifest, release),
            (manifest, replace(release, archive_sha256=previous.release.archive_sha256)),
            (manifest, replace(release, preview=False)),
        ):
            with self.subTest(identity=identity, record=record_input):
                self.kit.sha = identity
                before = snapshot(self.root)
                with self.assertRaisesRegex(Refusal, "published 0.5.2"):
                    obtain._providers(replace(installed, release=record_input), self.profile.read_bytes())
                self.kit.providers.assert_not_called()
                self.assertEqual(snapshot(self.root), before)

    def test_041_keeps_original_selection_and_manifest_bound(self):
        installed = self.installation("0.4.1")
        sealed = replace(installed, seal=installed.observation())
        self.profile.write_text('{"version":1,"codex":false}')
        with self.assertRaisesRegex(Refusal, "retained installation changed"):
            sealed.check()
        self.kit.sha = "0" * 64
        with self.assertRaisesRegex(Refusal, "matching published"):
            installed.observation()

    def test_030_keeps_the_exact_legacy_seal(self):
        installed = self.installation("0.3.0")
        expected = obtain.content_digest([installed.manual, self.observer.return_value,
                                          adoption_state.stamp(adoption_state.read(self.profile))])
        self.assertEqual(installed.observation(), expected)
        self.manifest.chmod(0o600)
        self.assertEqual(installed.observation(), expected)

    def test_040_binds_manifest_mode_and_file_instance(self):
        installed = self.installation("0.4.0")
        for change in ("mode", "instance"):
            with self.subTest(change=change):
                sealed = replace(installed, seal=installed.observation())
                if change == "mode":
                    self.manifest.chmod(0o600)
                else:
                    replacement = self.bundle / "replacement"
                    replacement.write_bytes(self.manifest.read_bytes())
                    replacement.chmod(self.manifest.stat().st_mode & 0o777)
                    replacement.replace(self.manifest)
                with self.assertRaisesRegex(Refusal, "retained installation changed"):
                    sealed.check()

    def test_040_manifest_changed_during_observation_is_refused(self):
        installed = self.installation("0.4.0")

        def change(*args, **kwargs):
            self.manifest.chmod(0o600)
            return {"checked": True}

        self.observer.side_effect = change
        with self.assertRaisesRegex(Refusal, "manifest changed"):
            installed.observation()


class TransitionProcessTests(unittest.TestCase):
    def test_waits_for_the_same_child_and_parses_only_the_final_stdout(self):
        # Hold back the rest of the response until the notice has been flushed.
        script = """
import os, select, sys
gate, other = map(int, sys.argv[1:])
os.fstat(other)
assert sys.stdin.buffer.read() == b""
os.write(1, b'{"pid":')
if not select.select([gate], [], [], 5)[0] or os.read(gate, 1) != b"g":
    sys.exit(73)
print(str(os.getpid()) + "}")
"""
        self.assertEqual(obtain._TRANSITION_NOTICE_SECONDS, 240)
        for phase in ("preview", "approved plan check", "apply", "resume",
                      "final verification", "return verification"):
            read_fd, write_fd = os.pipe()
            with (self.subTest(phase=phase), os.fdopen(read_fd, "rb") as gate,
                  os.fdopen(write_fd, "wb") as release, open(os.devnull, "rb") as other):
                descriptors = gate.fileno(), other.fileno()
                command = [sys.executable, "-I", "-B", "-c", script, *map(str, descriptors)]
                notices = io.StringIO()
                waits = []

                class Child(subprocess.Popen):
                    def communicate(child, input=None, timeout=None):
                        waits.append((child.pid, timeout))
                        if len(waits) == 1:
                            # Exclude interpreter startup from the short test threshold.
                            self.assertTrue(select.select([child.stdout], [], [], 5)[0])
                        else:
                            self.assertEqual(len(waits), 2)
                            self.assertTrue(notices.flush.called)
                            self.assertEqual(output.getvalue(), "")
                            self.assertIsNone(child.poll())
                            release.write(b"g")
                            release.flush()
                        return super().communicate(input, timeout)

                with (patch.object(subprocess, "Popen", side_effect=Child) as start,
                      patch.object(obtain, "_TRANSITION_NOTICE_SECONDS", 0.05),
                      patch.object(notices, "flush", wraps=notices.flush),
                      redirect_stderr(notices), redirect_stdout(io.StringIO()) as output):
                    report = obtain._transition_report(command, descriptors, phase, "0.6.0")
                start.assert_called_once_with(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                              pass_fds=descriptors)
                pid = waits[0][0]
                self.assertEqual(waits, [(pid, 0.05), (pid, None)])
                self.assertEqual(report, {"pid": pid})
                self.assertEqual(output.getvalue(), "")
                warning = json.loads(notices.getvalue())
                self.assertEqual((warning["status"], warning["phase"], warning["target"], warning["pid"]),
                                 ("switch waiting", phase, "0.6.0", pid))
                self.assertIn("unknown", warning["reason"])
                self.assertIn("Do not start another switch", warning["next"])

    def test_unavailable_notice_does_not_abort_the_writer(self):
        with (patch.object(subprocess, "Popen") as start,
              patch.object(sys, "stderr") as diagnostics):
            child = start.return_value
            child.__enter__.return_value = child
            child.pid, child.returncode = 42, 0
            child.communicate.side_effect = [subprocess.TimeoutExpired([], 240, output=b'{"status":'),
                                             (b'{"status":"done"}', None)]
            diagnostics.write.side_effect = OSError("closed")
            report = obtain._transition_report(["client"], (), "apply", "0.6.0")
            self.assertTrue(diagnostics.write.called)
            start.assert_called_once()
            self.assertEqual(report, {"status": "done"})
            child.kill.assert_not_called()

    def test_absent_stderr_keeps_the_wait_notice_off_stdout(self):
        child = Mock(pid=42)
        child.communicate.side_effect = [subprocess.TimeoutExpired([], 240), (b"done", None)]
        with patch.object(sys, "stderr", None), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(obtain._read_transition(child, "apply", "0.6.0"), b"done")
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(child.communicate.call_count, 2)

    def test_interrupt_and_read_failure_reap_the_unresponsive_child(self):
        for error in (KeyboardInterrupt(), OSError("read failed")):
            processes = []

            class Child(subprocess.Popen):
                def communicate(child, input=None, timeout=None):
                    processes.append(child)
                    if timeout is not None:
                        raise subprocess.TimeoutExpired(child.args, timeout)
                    raise error

            command = [sys.executable, "-I", "-B", "-c", "import time; time.sleep(5)"]
            with (self.subTest(error=error), patch.object(subprocess, "Popen", Child),
                  redirect_stderr(io.StringIO()), self.assertRaisesRegex(Refusal, "Transition unconfirmed") as held):
                obtain._transition_report(command, (), "resume", "0.5.1")
            first, second = processes
            self.assertIs(first, second)
            self.assertEqual(first.returncode, -signal.SIGKILL)
            with self.assertRaises(ChildProcessError):
                os.waitpid(first.pid, os.WNOHANG)
            if isinstance(error, KeyboardInterrupt):
                self.assertIn("Interrupted during resume for 0.5.1", str(held.exception))

    def test_sigint_during_launch_wait_and_cleanup_leaves_no_writer(self):
        # Signal the parent only. A surviving child would write after we return.
        script = """
import os, sys, time
source, target = map(int, sys.argv[1:3])
os.fstat(source)
os.fstat(target)
if sys.argv[3] == 'after wait':
    print('{}')
else:
    os.write(1, b'{')
    deadline = time.monotonic() + 5
    while not os.path.exists('released'):
        if time.monotonic() >= deadline:
            sys.exit(73)
        time.sleep(0.01)
    os.write(target, b'late publication')
"""
        prior = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, prior)
        for boundary in ("launched", "waiting", "before kill", "after wait"):
            with self.subTest(boundary=boundary), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                paths = (root / "source", root / "target")
                sent, children = [], []

                def interrupt(point):
                    if point not in sent and (boundary == point or
                                             (boundary == "before kill" and point == "waiting")):
                        sent.append(point)
                        os.kill(os.getpid(), signal.SIGINT)

                class Child(subprocess.Popen):
                    def __init__(child, *args, **kwargs):
                        super().__init__(*args, cwd=root, **kwargs)
                        children.append(child)
                        self.assertTrue(select.select([child.stdout], [], [], 5)[0])
                        interrupt("launched")

                    def communicate(child, *args, **kwargs):
                        interrupt("waiting")
                        return super().communicate(*args, **kwargs)

                    def kill(child):
                        interrupt("before kill")
                        super().kill()

                    def wait(child, *args, **kwargs):
                        status = super().wait(*args, **kwargs)
                        interrupt("after wait")
                        return status

                try:
                    with paths[0].open("xb") as source, paths[1].open("xb") as target:
                        descriptors = source.fileno(), target.fileno()
                        for fd in descriptors:
                            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        command = [sys.executable, "-I", "-B", "-c", script, *map(str, descriptors), boundary]
                        with (patch.object(subprocess, "Popen", Child),
                              self.assertRaisesRegex(Refusal, "Interrupted")):
                            obtain._transition_report(command, descriptors, "apply", "0.6.0")
                        self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)
                        self.assertEqual(sent, ["waiting", "before kill"] if boundary == "before kill" else [boundary])
                        child, = children
                        self.assertTrue(child.stdout.closed)
                        with self.assertRaises(ChildProcessError):
                            os.waitpid(child.pid, os.WNOHANG)
                        for path in paths:
                            with path.open("rb") as competing, self.assertRaises(BlockingIOError):
                                fcntl.flock(competing, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    (root / "released").touch()
                    for path in paths:
                        with path.open("rb") as competing:
                            fcntl.flock(competing, fcntl.LOCK_EX | fcntl.LOCK_NB)
                            self.assertEqual(competing.read(), b"")
                except KeyboardInterrupt:
                    self.fail("SIGINT escaped the transition")
                finally:
                    for child in children:
                        if child.poll() is None:
                            subprocess.Popen.kill(child)
                            subprocess.Popen.wait(child, timeout=5)
                        child.stdout.close()

    def test_bad_exit_wins_over_stdout_and_unreadable_success_is_unconfirmed(self):
        for script, reason in (
            ("print('{}'); raise SystemExit(2)", "exited with code 2"),
            ("import os, signal; os.kill(os.getpid(), signal.SIGTERM)", "stopped by signal 15"),
            ("print('[]')", "Invalid response"),
            ("print('{')", "Invalid response"),
            ("import os; os.write(1, bytes([255]))", "Invalid response"),
        ):
            command = [sys.executable, "-I", "-B", "-c", script]
            with (self.subTest(script=script), self.assertRaisesRegex(Refusal, "Transition unconfirmed") as held):
                obtain._transition_report(command, (), "apply", "0.6.0")
            self.assertIn(reason, str(held.exception))
            self.assertIn("apply", str(held.exception))
            self.assertIn("0.6.0", str(held.exception))


class SelectionTests(unittest.TestCase):
    def test_full_upgrade_rejects_ambiguous_or_unapproved_pending_members(self):
        from graphvon import transition

        trees = {name: Namespace(root=Path(name), git_dir=Path(name) / ".git") for name in ("one", "two")}
        pair = Mock(entries={})
        pair.selected.return_value = False
        profile = Namespace(owner="graphvon", phase="installed", dependencies={"shared_git": "previous"})
        approved = {"previous": "previous", "executor": "next", "original": "old", "target": "new",
                    "members": dict.fromkeys(trees)}
        with patch.object(transition, "Journal", return_value=Namespace(entries={"profile": profile})):
            with self.assertRaisesRegex(Refusal, "Ambiguous"):
                transition._pending_shared_member(pair, trees, approved)
            del approved["members"]["two"]
            with self.assertRaisesRegex(Refusal, "Unconfirmed"):
                transition._pending_shared_member(pair, trees, approved)
            profile.phase = "installing"
            with self.assertRaisesRegex(Refusal, "Ambiguous"):
                transition._pending_shared_member(pair, {"one": trees["one"]}, approved)

    def test_full_upgrade_uses_one_switch_target_and_keeps_narrow_actions_separate(self):
        with patch.object(obtain, "_run", return_value=0) as run:
            self.assertEqual(obtain.main(["--full-upgrade", "--stable", "1.2.3", "--requirements", "roles.json",
                                          "--coordinated", "--push-owner"]), 0)
            args, = run.call_args.args
            self.assertTrue(args.switch and args.full_upgrade and args.push_owner)
            self.assertEqual(args.version, "1.2.3")
            self.assertTrue(args.requirements.is_absolute())
            run.reset_mock()
            for flags in (["--switch", "--push-owner", "--coordinated"],
                          ["--check-update", "--observations", "events.json"],
                          ["--full-upgrade", "--preview", "2.0.0"],
                          ["--full-upgrade", "--switch"], ["--full-upgrade", "--apply"],
                          ["--full-upgrade", "--push-owner"]):
                with self.subTest(flags=flags), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    obtain.main(["--stable", "1.2.3", *flags])
                run.assert_not_called()

    def test_full_upgrade_reports_the_project_hook_conflict_instead_of_repeating_the_request(self):
        selected = Namespace(needs_profile=True, handlers={"pre-commit": {"sha256": "a" * 64}})
        for configured, shared, extra, cause in (
                (True, False, [], "core.hooksPath"),
                (False, True, [], "shared across worktrees"),
                (False, False, ["--shared-python", "env/bin/python"], "--shared-python")):
            checkout = Namespace(configured=configured, shared=shared)
            error = io.StringIO()

            def check(args):
                return obtain._handler_requirements(args, checkout, selected)

            with (self.subTest(cause=cause), patch.object(obtain, "_run", side_effect=check),
                  redirect_stderr(error)):
                status = obtain.main(["--full-upgrade", "--stable", "1.2.3", "--requirements", "roles.json", *extra])
                self.assertEqual(status, 2)
                report = json.loads(error.getvalue())
                self.assertEqual(report["status"], "full upgrade unconfirmed")
                self.assertIn(cause, report["reason"])
                self.assertNotIn("--requirements", report["reason"])
                self.assertIn("hook owner", report["next"])
                self.assertNotIn("repeat --full-upgrade", report["next"])

    def test_project_hook_still_requires_the_full_local_request(self):
        selected = Namespace(needs_profile=True, handlers={"commit-msg": {"sha256": "b" * 64}})
        checkout = Namespace(configured=False, shared=False)
        roles = Path("roles.json")
        for full, requirements in ((False, None), (True, None)):
            with self.subTest(full=full), self.assertRaisesRegex(Refusal, "--full-upgrade.*--requirements"):
                args = Namespace(full_upgrade=full, requirements=requirements)
                obtain._handler_requirements(args, checkout, selected)
        args = Namespace(full_upgrade=True, requirements=roles)
        self.assertEqual(obtain._handler_requirements(args, checkout, selected), roles)
        pair = Namespace(needs_profile=True, handlers=dict.fromkeys(obtain.EVENTS))
        self.assertIsNone(obtain._handler_requirements(args, Namespace(shared=True), pair))

    def test_adoption_revalidation_keeps_the_old_api_fallback_and_fresh_verification(self):
        for supported, changed in ((False, False), (True, False), (True, True), (True, "refused")):
            constructions, calls = [], []

            class Plan:
                plan_id = "a" * 64

                def __init__(self, *args, **kwargs):
                    constructions.append(self)

                def preview(self):
                    return {"plan_id": self.plan_id}

                def change(self, operation, approved, **kwargs):
                    calls.append((operation, approved))
                    return {"status": "done"}

                def verify(self):
                    if self is constructions[0]:
                        raise AssertionError("Post-change verification reused the original snapshot")
                    return {"status": "prepared"}

            if supported:
                def revalidate(self):
                    if changed == "refused":
                        raise Refusal("Missing or stale plan.")
                    return "b" * 64 if changed else self.plan_id
                Plan.revalidate = revalidate
            with (self.subTest(supported=supported, changed=changed),
                  patch("graphvon.adopt.Plan", Plan), patch("importlib.metadata.version", return_value="0.4.0"),
                  patch("graphvon.adopt.Runtime.selected", return_value=None),
                  patch.object(sys, "argv", ["driver", "/bundle", "/selection", "apply", "{}"]),
                  patch("builtins.input", side_effect=["a" * 64, "apply"]), redirect_stdout(io.StringIO())):
                if changed:
                    with self.assertRaisesRegex(SystemExit, "plan changed" if changed == "refused" else "fresh plan"):
                        exec(obtain._ADOPTION, {})
                else:
                    exec(obtain._ADOPTION, {})
            self.assertEqual(len(constructions), 1 if changed else 2 if supported else 3)
            self.assertEqual(calls, [] if changed else [("apply", "a" * 64)])

    def test_selected_plan_refusal_reaches_the_entry(self):
        message = "The plan changed. Review a fresh preview. Missing or stale plan."
        with subprocess.Popen([sys.executable, "-I", "-B", "-c",
                               "import json, sys; print(json.dumps({'refusal': sys.argv[1]}), flush=True)", message],
                              stdout=subprocess.PIPE) as process:
            with self.assertRaisesRegex(Refusal, message):
                obtain._response(process)
            self.assertEqual(process.wait(timeout=30), 0)

    def test_retained_switch_needs_unchanged_transition_and_current_binding(self):
        report = {"status": "prepared", "same_release": True, "matching_installation": True,
                  "unmapped": [], "version": "0.4.0", "revision": "a" * 40,
                  "release_sha256": "b" * 64, "installed_version": "0.4.0"}
        cases = [(earlier, status, changed) for earlier in (False, True)
                 for status, changed in ((None, False), ("unchanged", False), ("done", False),
                                         ("unchanged", True), (None, True))]
        for earlier, status, changed in cases:
            retained = earlier and status == "unchanged"
            refusal = ("Verify this selection" if status == "done" else
                       ("Destination changed" if retained else "Unconfirmed destination") if changed else None)
            target = Namespace(bundle=Path("/bundle"), release=Namespace(version="0.4.0", revision="a" * 40),
                               inspect=Mock(return_value=(None, report)))
            journal = Namespace(entries={"template:task": Namespace(owner="project")})
            with (self.subTest(earlier=earlier, status=status, changed=changed),
                  patch.object(obtain, "Journal", return_value=journal),
                  patch.object(obtain, "Bundle", return_value=Namespace(sha="b" * 64)),
                  patch.object(obtain, "_settled", side_effect=["binding", "changed" if changed else "binding"]),
                  patch.object(obtain, "_returned_consumers", return_value=False),
                  patch.object(obtain, "_pair")):
                checkout = Namespace(root=Path("/project"), git_dir=Path("/project/.git"))
                transition = None if status is None else {
                    "status": status,
                    "from": {"manifest": obtain._MATERIAL_MANIFEST if earlier else "c" * 64},
                    "to": {"manifest": "b" * 64},
                }
                if refusal:
                    with self.assertRaisesRegex(Refusal, refusal):
                        obtain._verify_switch(checkout, target, transition=transition)
                else:
                    obtain._verify_switch(checkout, target, transition=transition)
                self.assertEqual(target.inspect.call_count, int(status != "done" and not retained))

    def test_ordinary_unchanged_transition_still_requires_prepared_destination(self):
        target = Namespace(bundle=Path("/bundle"), inspect=Mock(return_value=(None, {"status": "incomplete"})))
        checkout = Namespace(root=Path("/project"), git_dir=Path("/project/.git"))
        with (patch.object(obtain, "_settled", return_value="binding"),
              patch.object(obtain, "Bundle", return_value=Namespace(sha="b" * 64)),
              patch.object(obtain, "_returned_consumers", return_value=False)):
            with self.assertRaisesRegex(Refusal, "Unconfirmed destination"):
                obtain._verify_switch(checkout, target, transition={"status": "unchanged"})
        target.inspect.assert_called_once()

    def test_tool_launchers_accept_only_interpreters_from_the_selected_environment(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            home = root / "tool with spaces"
            foreign = root / "other"
            for directory in (home, foreign):
                (directory / "bin").mkdir(parents=True)
                (directory / "bin/python").symlink_to(Path(sys.executable).resolve())
                (directory / "bin/python3").symlink_to("python")
                (directory / "bin/python3.14").symlink_to("python")
            for name in ("python", "python3", "python3.14"):
                python = home / "bin" / name
                for header in (f"#!{python}\n", f"#!/bin/sh\n'''exec' {shlex.quote(str(python))} \"$0\" \"$@\"\n' '''\n"):
                    with self.subTest(name=name, header=header):
                        self.assertEqual(obtain._tool_python(home, header.encode()), python)
                        changed = header.replace(str(home), str(foreign))
                        with self.assertRaisesRegex(Refusal, "another interpreter"):
                            obtain._tool_python(home, changed.encode())

    def test_pin_publication_keeps_instance_checks_and_named_storage_support(self):
        for named in (False, True):
            with self.subTest(named=named), tempfile.TemporaryDirectory() as temporary:
                home = Path(temporary).resolve()
                fd = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                record = {"release": {"version": "0.4.0"}, "seal": "a" * 64}

                def staging(path, directory, create):
                    return adoption_state._temporary(path, directory, not named)

                def interrupted(stream, after):
                    stream.write(after.data[:17])
                    self.assertFalse((home / "pin.json").exists())
                    raise KeyboardInterrupt

                try:
                    with patch.object(obtain, "_temporary", staging):
                        with patch.object(obtain, "_write", interrupted), self.assertRaises(KeyboardInterrupt):
                            obtain._save_record(home, fd, "pin.json", record)
                        self.assertEqual(list(home.iterdir()), [])
                        saved = obtain._save_record(home, fd, "pin.json", record)
                    self.assertEqual(obtain._record(home, "pin.json"), saved)
                    pin = home / "pin.json"
                    contents = pin.read_bytes()
                    pin.rename(home / "original")
                    pin.write_bytes(contents)
                    pin.chmod(0o600)
                    with self.assertRaisesRegex(Refusal, "instance"):
                        obtain._record(home, "pin.json")
                    pin.write_bytes(b"")
                    before = snapshot(home)
                    with self.assertRaisesRegex(Refusal, "existing pin.json"):
                        obtain._save_record(home, fd, "pin.json", record)
                    self.assertEqual(snapshot(home), before)
                finally:
                    os.close(fd)

    def test_unsealed_preparation_never_discards_nested_contents(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary).resolve() / "preparation"
            home.mkdir(mode=0o700)
            nested = home / "bundle/templates/owner.md"
            nested.parent.mkdir(parents=True)
            nested.write_text("Work added after interruption.\n")
            fd = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                pending = obtain.Preparation(home, fd)
                before = snapshot(home)
                with self.assertRaisesRegex(Refusal, "Unconfirmed preparation contents retained"):
                    pending.discard()
                self.assertEqual(snapshot(home), before)
            finally:
                os.close(fd)

    def test_hook_requires_a_decision_and_preserves_warnings_and_failures(self):
        for code, message, expected in [
            (0, "graphvon pre-commit: passed", 0),
            (0, "graphvon pre-commit: warning\nMissing heading", 0),
            (1, "graphvon pre-commit: blocked", 1),
            (2, "Git could not run the handler", 2),
            (0, "graphvon pre-commit: inactive during an incomplete transition.", None),
            (0, "graphvon pre-commit: inactive. This checkout has no selection for the inherited hook.", None),
            (0, "graphvon commit-msg: passed", None),
            (0, "", None),
        ]:
            result = subprocess.CompletedProcess([], code, stderr=message.encode())
            with (self.subTest(message=message), redirect_stderr(io.StringIO()) as error,
                  patch.object(subprocess, "run", return_value=result)):
                if expected is None:
                    with self.assertRaisesRegex(Refusal, "No confirmed pre-commit decision"):
                        obtain._pre_commit()
                else:
                    self.assertEqual(obtain._pre_commit(), expected)
                self.assertIn(message, error.getvalue())

    def test_isolated_uv_keeps_source_constraints_and_confines_scratch(self):
        home = Path("/private/installation")
        cache = Path("/private/cache")
        sources = {"UV_INDEX": "/selected", "UV_DEFAULT_INDEX": "/fallback",
                   "UV_INDEX_STRATEGY": "first-index", "UV_FIND_LINKS": "/wheels"}
        with patch.dict(os.environ, {**sources, "UV_NO_INDEX": "1", "TMPDIR": "/project"}, clear=True):
            env, options = obtain._uv_environment(home, cache, Path("/supply"))
            self.assertEqual(options, ["--no-index"])
            self.assertEqual({k: env[k] for k in sources}, sources)
            self.assertEqual({env[k] for k in ("TMPDIR", "TEMP", "TMP")}, {str(home)})
            self.assertEqual(env["UV_CACHE_DIR"], str(cache))
        with patch.dict(os.environ, {"UV_INDEX": "/selected"}, clear=True):
            env, options = obtain._uv_environment(home, cache, Path("/supply"))
            self.assertEqual(env["UV_DEFAULT_INDEX"], "/selected")
            self.assertEqual(options, [])
        with patch.dict(os.environ, {"UV_FIND_LINKS": "/wheels"}, clear=True):
            _, options = obtain._uv_environment(home, cache, None)
            self.assertIn("--no-index", options)

    def test_empty_channel_differs_from_failed_read_and_exact_preview(self):
        sample = record()
        with patch.object(obtain, "_github", return_value=json.dumps([sample]).encode()):
            with self.assertRaises(obtain.EmptyChannel):
                obtain._stable()
        with patch.object(subprocess, "check_output", side_effect=OSError):
            with self.assertRaisesRegex(Refusal, "service unavailable"):
                obtain._stable()
        release = obtain.Release.select(sample, "0.2.0", True)
        self.assertEqual(release.revision, "a" * 40)
        for version, preview in [("", False), ("0.2.0", False), ("0.1.0", True)]:
            with self.assertRaises(Refusal):
                obtain.Release.select(sample, version, preview)

    def test_stable_search_covers_pages_and_ignores_higher_preview(self):
        first = [record("1.2.0", False, 1), record("2.0.0", True, 2)]
        second = [record("1.10.0", False, 3)]
        response = "\n".join(map(json.dumps, (first, second))).encode()
        with patch.object(obtain, "_github", return_value=response) as github:
            self.assertEqual(obtain._stable(), (second[0], None))
            github.assert_called_once_with("", "--paginate")
        with patch.object(obtain, "_github", return_value=b"{}"):
            with self.assertRaisesRegex(Refusal, "unexpected shape"):
                obtain._stable()

    def test_known_numeric_channels_are_checked_before_receiving_assets(self):
        for label, preview in (("0.3.0", True), ("0.4.0", True), ("0.4.1", True),
                               ("0.5.0", True), ("0.5.1", True), ("0.5.2", True),
                               ("0.6.0", False), ("0.6.1", False)):
            with self.subTest(version=label, preview=preview):
                metadata = record(label, preview)
                selected = obtain.Release.select(metadata, label, preview)
                selected.check_channel()
                self.assertEqual(obtain._version("v" + label, True), label)
                # A conflicting catalogue row and an already loaded object must both stop.
                wrong = {**metadata, "prerelease": not preview}
                with self.assertRaisesRegex(Refusal, "channel"):
                    obtain.Release.select(wrong, label, not preview)
                with patch.object(obtain, "_github", return_value=json.dumps([wrong]).encode()):
                    with self.assertRaisesRegex(Refusal, "channel"):
                        obtain._stable(label)
                changed = replace(selected, preview=not preview)
                with self.assertRaisesRegex(Refusal, "channel"):
                    changed.check_channel()
                with patch.object(obtain, "_github") as download, patch.object(obtain, "_bytes") as local:
                    for supply in (None, Path("/unused")):
                        with self.assertRaisesRegex(Refusal, "channel"):
                            changed.obtain(metadata["assets"], supply)
                    download.assert_not_called()
                    local.assert_not_called()
        # Channel recognition is independent of authenticating the actual artifact.
        obtain.Release.select(record(SYNTHETIC_STABLE, False), SYNTHETIC_STABLE, False).check_channel()


    def test_stable_ignores_each_preview_and_keeps_the_pinned_observation(self):
        prior = record("0.6.1", False, 1)
        alpha = record("0.6.2a1", True, 2)
        alpha2 = record("0.6.2a2", True, 7)
        alpha3 = record("0.6.2a3", True, 8)
        alpha4 = record("0.6.2a4", True, 9)
        alpha5 = record("0.6.2a5", True, 10)
        alpha6 = record("0.6.2a6", True, 11)
        beta = record("0.6.2b1", True, 3)
        rc = record("0.6.2rc1", True, 4)
        final = record("0.6.2", False, 5)
        old = record("0.5.2", True, 6)
        for offer, expected in (([], prior), ([{**final, "draft": True}], prior), ([final], final)):
            for pages in (([prior, alpha, alpha3, alpha5], [alpha6, alpha4, alpha2, beta, rc, old, *offer]),
                          ([old, rc, beta, alpha2, alpha4, alpha6, *offer], [alpha3, alpha5, alpha, prior])):
                response = "\n".join(map(json.dumps, pages)).encode()
                with patch.object(obtain, "_github", return_value=response):
                    self.assertEqual(obtain._stable("0.6.1"), (expected, prior))
                    self.assertEqual(obtain._stable("0.5.2"), (expected, old))
                    self.assertEqual(obtain._stable("0.6.2a3"), (expected, alpha3))
                    self.assertEqual(obtain._stable("0.6.2a4"), (expected, alpha4))
                    self.assertEqual(obtain._stable("0.6.2a5"), (expected, alpha5))
                    self.assertEqual(obtain._stable("0.6.2a6"), (expected, alpha6))
        for metadata in (alpha, alpha2, alpha3, alpha4, alpha5, alpha6, beta, rc, old):
            version = metadata["tag_name"][1:]
            self.assertEqual(obtain.Release.select(metadata, version, True).version, version)
            with self.assertRaises(Refusal):
                obtain.Release.select(metadata, version, False)
        for metadata in (alpha, alpha2, alpha3, alpha4, alpha5, alpha6, beta, rc):
            with self.assertRaises(Refusal):
                obtain._identity({**metadata, "prerelease": False})
        for label in ("0.6.1", "0.6.2"):
            with self.assertRaises(Refusal):
                obtain.Release.select(record(label, True), label, True).check_channel()

    def test_preview_order_does_not_conflate_a_final_with_its_rc(self):
        def release(label):
            preview = label != "0.6.2"
            return obtain.Release.select(record(label, preview), label, preview)

        labels = ("0.6.2a1", "0.6.2a2", "0.6.2a3", "0.6.2a4", "0.6.2a5", "0.6.2a6", "0.6.2a10",
                  "0.6.2b1", "0.6.2rc1", "0.6.2")
        for left, right in zip(labels, labels[1:]):
            offered = obtain._comparison(release(left), release(right))
            self.assertEqual(offered["direction"], "newer")
            self.assertEqual(offered["status"], "channel change" if right == labels[-1] else "newer")
            self.assertEqual(obtain._comparison(release(right), release(left))["direction"], "older")
        retained = release("0.6.2rc1")
        changed = replace(retained, wheel_sha256="d" * 64)
        self.assertEqual(obtain._comparison(retained, changed)["status"], "identity conflict")

    def test_stable_search_refuses_one_published_tag_on_both_channels(self):
        stable = record("1.0.0", False, 1)
        preview = record("1.0.0", True, 2)
        for first, second in [(stable, preview), (preview, stable)]:
            pages = "\n".join(map(json.dumps, ([first], [second]))).encode()
            with (self.subTest(first=first["id"]), patch.object(obtain, "_github", return_value=pages),
                  self.assertRaisesRegex(Refusal, "Ambiguous stable")):
                obtain._stable()
        listing = [stable, preview | {"draft": True}]
        with patch.object(obtain, "_github", return_value=json.dumps(listing).encode()):
            self.assertEqual(obtain._stable(), (stable, None))

    def test_highest_stable_keeps_conflicting_evidence_for_the_retained_tag(self):
        current = record("1.0.0", False, 1)
        retained = obtain.Release.select(current, "1.0.0", False)
        newer = record("2.0.0", False, 2)
        unrelated = record("0.9.0", False, 3) | {"body": None}
        changed = current | {"body": current["body"].replace("c" * 64, "d" * 64)}
        args = Namespace(version="", preview=False, record=None, offline=None)
        checkout = Namespace(root=Path("/projects/recipient"))
        home = Path("/private/releases/recipient")
        for rows, conflict in [([changed], True), ([current], False), ([], False)]:
            pages = "\n".join(map(json.dumps, ([unrelated, newer], rows))).encode()
            with (self.subTest(rows=rows), patch.object(obtain, "_hold", return_value=1),
                  patch.object(obtain, "_pinned", return_value=Namespace(python=home / "venv/bin/python")),
                  patch.object(obtain, "_comparison_basis", return_value=(retained, "binding")) as basis,
                  patch.object(obtain, "_github", return_value=pages) as api,
                  redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as error):
                self.assertEqual(obtain._check_update(args, checkout, home), 2 if conflict else 0)
                api.assert_called_once_with("", "--paginate")
                self.assertEqual(basis.call_count, 2)
                self.assertEqual((output if conflict else error).getvalue(), "")
                result = json.loads((error if conflict else output).getvalue())
                self.assertEqual(result["status"], "identity conflict" if conflict else "newer")
                self.assertEqual(result["retained"], asdict(retained))
                self.assertEqual(result["target"]["version"], "2.0.0")
                self.assertEqual(result["project"], str(checkout.root))
                self.assertEqual(result["python"], str(home / "venv/bin/python"))
                if conflict:
                    self.assertEqual(result["listed"], asdict(replace(retained, wheel_sha256="d" * 64)))

    def test_comparison_orders_preview_stages_and_distinguishes_channel_and_identity(self):
        retained = obtain.Release.select(record("1.2.0rc2"), "1.2.0rc2", True)
        for version, expected in [
            ("1.2.0a10", "older"), ("1.2.0b2", "older"), ("1.2.0rc1", "older"),
            ("1.2.0rc2", "current"), ("1.2.0rc10", "newer"), ("1.2.0", "newer"),
            ("1.10.0a1", "newer"),
        ]:
            with self.subTest(version=version):
                target = obtain.Release.select(record(version), version, True)
                result = obtain._comparison(retained, target)
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["identical"], version == retained.version)
                self.assertFalse(result["channel_change"])

        stable = obtain.Release.select(record("1.2.0", False), "1.2.0", False)
        for source, target, direction in [(retained, stable, "newer"), (stable, retained, "older")]:
            result = obtain._comparison(source, target)
            self.assertEqual(result["status"], "channel change")
            self.assertEqual(result["direction"], direction)
            self.assertTrue(result["channel_change"])
        for change in [{"preview": True}, {"revision": "d" * 40},
                       {"archive_sha256": "d" * 64}, {"wheel_sha256": "d" * 64}]:
            with self.subTest(change=change):
                result = obtain._comparison(stable, replace(stable, **change))
                self.assertEqual(result["status"], "identity conflict")
                self.assertEqual(result["direction"], "same")
                self.assertFalse(result["identical"])
                self.assertEqual(result["channel_change"], "preview" in change)

    def test_comparison_and_switch_accept_the_saved_selection_but_remain_separate_actions(self):
        compare = ["--check-update", "--stable"]
        for options in [
            ["--stable"], ["--check-update"],
            [*compare, "--preview", "0.2.0"], [*compare, "--git", "--profile", "selection.json"],
            *([*compare, "--git", flag] for flag in ("--apply", "--withdraw", "--rebind", "--coordinated", "--switch")),
            ["--switch"], ["--switch", "--stable", "--git", "--profile", "selection.json"],
            *(["--switch", "--stable", flag] for flag in ("--apply", "--withdraw", "--rebind")),
        ]:
            with (self.subTest(options=options), redirect_stderr(io.StringIO()),
                  patch.object(obtain, "_run") as run, self.assertRaises(SystemExit) as exit_status):
                obtain.main(options)
            self.assertEqual(exit_status.exception.code, 2)
            run.assert_not_called()
        with patch.object(obtain, "_run", return_value=0) as run:
            for action in ("--check-update", "--switch", "--apply"):
                self.assertEqual(obtain.main(["--stable", action]), 0)
                args, = run.call_args.args
                self.assertFalse(args.git or args.profile)
                self.assertEqual(args.switch, action == "--switch")

    def test_starter_is_explicit_and_rejects_conflicting_or_client_selections(self):
        for flags in (("--git",), ("--profile", "selected.json"),
                      ("--codex-settings", "clients.json"), ("--global-tool",)):
            with (self.subTest(flags=flags), redirect_stderr(io.StringIO()),
                  patch.object(obtain, "_run") as run, self.assertRaises(SystemExit) as result):
                obtain.main(["--stable", SYNTHETIC_STABLE, "--starter", *flags])
            self.assertEqual(result.exception.code, 2)
            run.assert_not_called()
        with patch.object(obtain, "_run", return_value=0) as run:
            self.assertEqual(obtain.main(["--stable", SYNTHETIC_STABLE, "--starter", "--apply"]), 0)
        self.assertEqual(json.loads(obtain._requested_selection(run.call_args.args[0])),
                         {"version": 1, "codex": False})

    def test_tool_wheel_requires_global_offline_selection_and_a_stable_absolute_path(self):
        for flags in (["--git", "--offline", "supply", "--tool-wheel", "/input.whl"],
                      ["--global-tool", "--tool-wheel", "/input.whl"],
                      ["--global-tool", "--offline", "supply", "--tool-wheel", "input.whl"]):
            with (self.subTest(flags=flags), redirect_stderr(io.StringIO()),
                  patch.object(obtain, "_run") as run, self.assertRaises(SystemExit) as result):
                obtain.main(["--stable", SYNTHETIC_STABLE, *flags])
            self.assertEqual(result.exception.code, 2)
            run.assert_not_called()

    def test_global_tool_rechecks_selected_inputs_after_command_inspection(self):
        for change in ("wheel", "record", None):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                tools = root / "tools"
                (tools / "graphvon/lib/python3/site-packages/graphvon").mkdir(parents=True)
                wheel = root / "graphvon-0.2.0-py3-none-any.whl"
                with obtain.ZipFile(wheel, "w") as archive:
                    archive.writestr("graphvon/obtain.py", b"")
                release = record()
                release["body"] = release["body"].replace("c" * 64, obtain.digest(wheel.read_bytes()))
                trusted = root / "release.json"
                trusted.write_text(json.dumps(release))
                args = Namespace(tool_wheel=wheel, offline=root, record=trusted, version="0.2.0",
                                 preview=True, coordinated=True)
                bundle = Mock(folder=root, wheel=wheel.name)
                bundle.source.return_value = obtain.read(wheel)
                bundle.providers.return_value = {"obtain.py": "verified"}

                def inspect(*args):
                    if not install.called:
                        return False
                    if change == "wheel":
                        wheel.unlink()
                    elif change == "record":
                        trusted.write_text(json.dumps(release) + "\n")
                    return True

                with (patch.dict(os.environ, {"HOME": str(root)}, clear=True),
                      patch.object(obtain.Release, "obtain", return_value=b"archive"),
                      patch.object(obtain.Release, "unpack", return_value=bundle),
                      patch.object(obtain, "_confirm", return_value=True),
                      patch.object(subprocess, "check_output", return_value=str(tools)),
                      patch.object(subprocess, "run") as install,
                      patch.object(obtain, "_global_current", side_effect=inspect),
                      redirect_stdout(io.StringIO()) as output):
                    if change is None:
                        self.assertEqual(obtain._global_tool(args), 0)
                        self.assertIn("global tool selected", output.getvalue())
                    else:
                        with self.assertRaisesRegex(Refusal, "Inspect uv tool list"):
                            obtain._global_tool(args)
                        self.assertNotIn("global tool selected", output.getvalue())
                install.assert_called_once()

    def test_tool_wheel_rejects_links_writable_inputs_and_replaceable_uv_storage(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        release = replace(obtain.Release.select(record(), "0.2.0", True), wheel_sha256=obtain.digest(b"data"))
        folder = root / "bundle"
        folder.mkdir(mode=0o755)
        path = folder / release.wheel
        path.write_bytes(b"data")
        path.chmod(0o644)
        tools, cache = root / "tools", root / "cache"
        self.assertEqual(obtain._tool_wheel(path, release, tools, cache).data, b"data")
        for name in (tools, cache):
            name.mkdir()
            target = name / release.wheel
            target.write_bytes(b"data")
            with self.assertRaises(Refusal):
                obtain._tool_wheel(target, release, tools, cache)
        for entry in (folder, path):
            mode = entry.stat().st_mode
            entry.chmod(mode | stat.S_IWOTH)
            with self.assertRaises(Refusal):
                obtain._tool_wheel(path, release, tools, cache)
            entry.chmod(mode)
        path.unlink()
        path.symlink_to(target)
        with self.assertRaises(Refusal):
            obtain._tool_wheel(path, release, tools, cache)

    def test_missing_or_ambiguous_origin_and_record_fields(self):
        original = record()
        for change in [
            {"draft": True}, {"prerelease": 1}, {"html_url": "other"},
            {"tag_name": "v0.2.0/other"}, {"body": ""},
            {"body": original["body"] + "- Archive SHA-256: " + "d" * 64},
            {"body": original["body"].replace("a" * 40, "1234")},
            {"body": original["body"].replace("Wheel SHA-256", "Checksum")},
        ]:
            with self.subTest(change=change), self.assertRaises(Refusal):
                obtain.Release.select(original | change, "0.2.0", True)


def fixture(version, preview, *, materials=None, transition_source=None):
    notices = build.select_notices([group + "=LICENSE" for group in build.COMPONENTS])
    paths = set(build.WHEEL_INPUTS) | build.companion_paths(notices)
    siblings = Path(os.environ.get("GRAPHVON_TEST_SIBLINGS", ROOT))
    files = {name: ((ROOT if name in {"src/graphvon/obtain.py", "src/graphvon/transition.py"}
                     else siblings) / name).read_bytes()
             for name in paths}
    if transition_source is not None:
        files["src/graphvon/transition.py"] = transition_source
    if materials:
        for name in files:
            if name in materials and name.startswith(("docs/method/", "templates/", ".agents/skills/")):
                files[name] = materials[name]
    source = build.Source(("a" if preview else "d") * 40, files, notices)
    original = source.project["version"]
    files["pyproject.toml"] = files["pyproject.toml"].replace(
        f'version = "{original}"'.encode(), f'version = "{version}"'.encode(), 1
    )
    # One target predates the entry. It still owns its adoption preview.
    before_entry = preview and version == "0.2.0"
    inputs = tuple(p for p in build.WHEEL_INPUTS if not before_entry or not p.endswith("/obtain.py"))
    if before_entry:
        files["pyproject.toml"] = files["pyproject.toml"].replace(
            b'graphvon-obtain = "graphvon.obtain:console"\n', b""
        )
    with patch.object(build, "WHEEL_INPUTS", inputs):
        wheel = build.build_wheel(source, offline=True)
        inventory = build.inventory(source, wheel)
    archive = build.pack(inventory)
    metadata = record(version, preview)
    metadata["body"] = (metadata["body"].replace("a" * 40, source.revision)
                        .replace("b" * 64, build.sha256(archive)).replace("c" * 64, build.sha256(wheel)))
    return metadata, inventory, archive


def original_record(version):
    """Read the saved REST response separately from the archive-only fixture."""
    release_id, revision, wheel = ALPHA_INPUTS[version]
    key = "GRAPHVON_TEST_" + version.replace(".", "").upper()
    supplied = os.environ.get(key + "_RECORD")
    if supplied:
        path = Path(supplied).resolve(strict=True)
    else:
        archive = os.environ.get(key + "_ARCHIVE")
        if not archive or not (path := Path(archive).resolve(strict=True).with_name("release.json")).is_file():
            raise unittest.SkipTest(f"Supply the published response via {key}_RECORD or release.json")
    record = json.loads(path.read_bytes())
    release = obtain.Release.select(record, version, True)
    if (record["id"], release.revision, release.archive_sha256, release.wheel_sha256) != (
            release_id, revision, PUBLISHED_ARCHIVES[version], wheel):
        raise ValueError(f"Expected the published {version} release inputs.")
    # Download counts and asset order can change. Each required name and digest must agree.
    checksum = build.checksum_bytes(Path(release.archive), release.archive_sha256)
    for name, digest in ((release.archive, release.archive_sha256), (release.wheel, wheel),
                         (release.archive + ".sha256", build.sha256(checksum))):
        if [item["digest"] for item in record["assets"] if item["name"] == name] != ["sha256:" + digest]:
            raise ValueError(f"Missing, ambiguous or different published asset {name}.")
    return path


def original_fixture(version="0.3.0"):
    # Archive-only exercises use the published bytes with a synthetic metadata envelope.
    variable = "GRAPHVON_TEST_" + version.replace(".", "").upper() + "_ARCHIVE"
    data = Path(os.environ[variable]).read_bytes()
    stable = version in ("0.6.0", "0.6.1")
    if version == "0.6.1" and build.sha256(data) != (
            "21aa16804bbe5daf8ceaba5b15a9fa9823b74df3dfd0b30e41a6808b9077657f"):
        raise ValueError("Expected the original 0.6.1 stable archive.")
    if not stable and build.sha256(data) != PUBLISHED_ARCHIVES[version]:
        raise ValueError(f"Expected the published {version} tar.")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        files = {p.name: archive.extractfile(p).read() for p in archive if p.isfile()}
    manifest = json.loads(files["manifest.json"])
    if version == "0.6.1" and (manifest["revision"] != "79023e784bc078d16c66469a6795821167e77d8f"
                              or build.sha256(files[manifest["wheel"]]) !=
                              "8fbc650770a145962879113127424405c81d15b8075d764bd371f33764d2694c"):
        raise ValueError("Expected the published 0.6.1 revision and wheel.")
    if version in ALPHA_INPUTS:
        _, revision, wheel = ALPHA_INPUTS[version]
        if (manifest["revision"] != revision or manifest["wheel"] != f"graphvon-{version}-py3-none-any.whl"
                or build.sha256(files[manifest["wheel"]]) != wheel):
            raise ValueError(f"Expected the published {version} revision and wheel.")
    verified_manifests = {
        "0.6.0": "0b0cc67a0e2b4e322386b9a6c69eab3ac7a88f028a5c78565d2ef419af2d58bc",
        "0.6.1": "6f198c9f23ab9fa9c71430368e0109ecd2042adca45af36693dd3565d7f9925e",
        "0.6.2a1": ALPHA_MANIFEST,
        "0.6.2a2": ALPHA2_MANIFEST,
        "0.6.2a3": ALPHA3_MANIFEST,
        "0.6.2a4": ALPHA4_MANIFEST,
        "0.6.2a5": ALPHA5_MANIFEST,
    }
    if version in verified_manifests and (
            manifest["version"] != version or build.sha256(files["manifest.json"]) != verified_manifests[version]
            or build.pack(files) != data
            or any(build.sha256(files[row["path"]]) != row["sha256"] for row in manifest["files"])):
        raise ValueError(f"Expected the original {version} archive and manifest.")
    metadata = record(version, not stable)
    metadata["body"] = (metadata["body"].replace("a" * 40, manifest["revision"])
                        .replace("b" * 64, build.sha256(data))
                        .replace("c" * 64, build.sha256(files[manifest["wheel"]])))
    return metadata, files, data


def snapshot(root):
    def entry(path):
        info = path.lstat()
        if path.is_symlink():
            value = os.readlink(path)
        elif path.is_file():
            value = build.sha256(path.read_bytes())
        else:
            value = None
        return info.st_mode, info.st_ino, info.st_mtime_ns, value
    return {str(p.relative_to(root)): entry(p) for p in root.rglob("*")}


class ObtainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.preview = fixture("0.2.0", True)
        cls.stable = fixture("0.1.0", False)
        cls.cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.base = Path(scratch.name).resolve()
        self.home = self.base / "user"
        (self.home / ".local/share").mkdir(parents=True)
        self.storage = self.home / ".local/share/graphvon/releases"
        self.supply = self.base / "supply"
        self.supply.mkdir()
        if wheel := os.environ.get("GRAPHVON_TEST_PYYAML_WHEEL"):
            self.cache = self.base / "cache"
            shutil.copyfile(wheel, self.supply / Path(wheel).name)
        self.env = {
            "HOME": str(self.home), "PATH": os.environ["PATH"], "UV_CACHE_DIR": str(self.cache),
            "UV_OFFLINE": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Contributor", "GIT_AUTHOR_EMAIL": "author@example.invalid",
            "GIT_COMMITTER_NAME": "Contributor", "GIT_COMMITTER_EMAIL": "author@example.invalid",
            "LC_ALL": "C", "TMPDIR": str(self.base), "PYTHONDONTWRITEBYTECODE": "1",
        }
        self.root = self.base / "project"
        self.git(self.base, "init", "--quiet", "--template=", str(self.root))
        self.entry = self.base / "source/src/graphvon/obtain.py"
        siblings = Path(os.environ.get("GRAPHVON_TEST_SIBLINGS", ROOT))
        shutil.copytree(siblings / "src/graphvon", self.entry.parent, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(ROOT / "src/graphvon/obtain.py", self.entry)
        shutil.copyfile(ROOT / "src/graphvon/transition.py", self.entry.with_name("transition.py"))
        self.metadata = self.supply_release(self.preview)
        self.no_tools = self.base / "git-only"
        self.no_tools.mkdir()
        (self.no_tools / "git").symlink_to(shutil.which("git"))

    def supply_release(self, fixture):
        metadata, _, data = fixture
        name, = [asset["name"] for asset in metadata["assets"] if asset["name"].endswith(".tar")]
        archive = self.supply / name
        archive.write_bytes(data)
        archive.with_suffix(".tar.sha256").write_bytes(build.checksum_bytes(archive, build.sha256(data)))
        trusted = self.base / (metadata["tag_name"] + ".json")
        trusted.write_text(json.dumps(metadata))
        return trusted

    def git(self, root, *arguments, status=0):
        result = subprocess.run(["git", *arguments], cwd=root, env=self.env, capture_output=True,
                                text=True, timeout=30)
        self.assertEqual(result.returncode, status, result.stderr)
        return result

    def call(self, *options, root=None, reply="", status=0, repeat=False, umask=-1):
        env = self.env.copy()
        env.update(PYTHONPATH=str(self.root), UV_PROJECT_ENVIRONMENT=str(self.root / "wrong"))
        if repeat:
            env.update(PATH=str(self.no_tools), UV_CACHE_DIR=str(self.base / "absent"))
        result = subprocess.run([sys.executable, "-I", "-B", self.entry, *options],
                                cwd=root or self.root, env=env, input=reply, capture_output=True,
                                text=True, umask=umask, timeout=getattr(self, "command_timeout", 120))
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result

    def first(self, *extra, reply="apply\n", status=1):
        return self.call("--preview", "0.2.0", "--git", "--record", self.metadata,
                         "--offline", self.supply, *extra, reply=reply, status=status)

    def compare(self, *options, root=None, status=0):
        # The fresh shell has Git, no gh or uv, and a nonexistent cache inside the inventory.
        before = snapshot(self.base)
        result = self.call("--check-update", *options, root=root, status=status, repeat=True)
        self.assertEqual(snapshot(self.base), before)
        self.assertEqual(result.stdout if status else result.stderr, "")
        return json.loads(result.stderr if status else result.stdout)

    def switch_inputs(self):
        self.first("--apply")
        self.git(self.root, "add", "--", ".graphvon")
        original, = self.storage.iterdir()
        trusted = self.supply_release(self.stable)
        return original, ("--stable", "0.1.0", "--record", trusted, "--offline", self.supply)

    def switch(self, *target, reply="switch\n", status=0, repeat=False, umask=-1):
        flags = ["--coordinated"] if reply is not None else []
        return self.call("--switch", *target, *flags, reply=reply or "", status=status, repeat=repeat, umask=umask)

    def assert_active(self, home, target, selection=("--git",)):
        pin = json.loads((home / "pin.json").read_bytes())
        manifest = build.sha256((home / "bundle/manifest.json").read_bytes())
        journal = json.loads((self.root / ".git/graphvon/adoption/state.json").read_bytes())
        self.assertNotIn("release_change", journal)
        self.assertEqual(set(journal["items"]), {"method", "license", "profile", *obtain.EVENTS})
        for entry in journal["items"].values():
            self.assertEqual(entry["release"], manifest)
            self.assertEqual(entry["version"], pin["release"]["version"])
            self.assertEqual(entry["revision"], pin["release"]["revision"])
        compared = self.compare(*target)
        self.assertEqual(compared["status"], "current")
        self.assertEqual(compared["retained"], pin["release"])
        before = snapshot(self.base)
        result = self.call(*target[:2], *selection, "--apply", repeat=True)
        self.assertEqual(snapshot(self.base), before)
        self.assertIn("graphvon pre-commit: passed", result.stderr)
        loaded = json.loads(result.stdout.splitlines()[0])
        self.assertEqual(loaded["release"], pin["release"])
        self.assertEqual(loaded["python"], str(home / "venv/bin/python"))
        for event in obtain.EVENTS:
            self.assertIn(loaded["python"], (self.root / ".git/hooks" / event).read_text())
        message = self.base / "message"
        for text, status, outcome in [("", 1, "blocked"), ("Keep the selected checks\n\nWhy: Verify use\n", 0, "passed")]:
            message.write_text(text)
            check = self.git(self.root, "hook", "run", "commit-msg", "--", str(message), status=status)
            self.assertIn("graphvon commit-msg: " + outcome, check.stderr)

    def test_full_upgrade_switches_real_pair_and_pre_push_and_keeps_missing_role_pending(self):
        original, target = self.switch_inputs()
        policy = self.base / "policy.json"
        policy.write_text(json.dumps({"version": 1, "checkout": str(self.root), "destinations": "all",
                                      "owner": "project", "protected_literals": [],
                                      "authority": [{"locator": "local decision", "description": "all sends"}]}))
        request = {"version": 1, "checkout": str(self.root), "policy": str(policy), "intent": "create"}
        install = subprocess.run([original / "venv/bin/python", "-I", "-B", "-m", "graphvon.push_check", "install"],
                                 cwd=self.root, env=self.env, input=json.dumps(request), text=True,
                                 capture_output=True, timeout=30)
        self.assertEqual(install.returncode, 0, install.stdout + install.stderr)
        binding = self.root / ".git/graphvon/push-binding.json"
        before = json.loads(binding.read_bytes())
        saved = obtain.read(policy)
        required = self.base / "requirements.json"
        required.write_text(json.dumps({"version": 1, "roles": ["SessionStart", "skill:project"], "cases": []}))
        flags = ("--full-upgrade", *target, "--requirements", required)
        previous = snapshot(self.root)
        self.call(*flags)
        self.assertEqual(previous, snapshot(self.root))
        reply = self.call(*flags, "--push-owner", "--coordinated", reply="upgrade\n", status=1)
        result = json.loads(reply.stdout.splitlines()[-1])
        self.assertFalse(result["complete"])
        self.assertIn("SessionStart", result["pending"])
        self.assertIn("skill:project", result["pending"])
        self.assertEqual(result["status"], "upgrade pending")
        python = Path(result["python"])
        self.assertNotEqual(python, original / "venv/bin/python")
        for event in (*obtain.EVENTS, "pre-push"):
            self.assertIn(str(python), (self.root / ".git/hooks" / event).read_text())
            self.assertEqual(result["roles"][event]["version"], "0.1.0")
            self.assertTrue(result["roles"][event]["matches_target"])
        self.assertTrue(result["roles"]["profile"]["matches_target"])
        self.assertTrue(obtain.same_file(saved, obtain.read(policy)))
        after = json.loads(binding.read_bytes())
        self.assertEqual(after, {**before, "launcher_sha256": after["launcher_sha256"]})
        self.assertNotEqual(before["launcher_sha256"], after["launcher_sha256"])
        self.assertFalse(original.with_suffix(".upgrade").exists())
        receipt = snapshot(self.root), snapshot(self.storage)
        self.call(*flags, repeat=True, status=1)
        self.assertEqual(receipt, (snapshot(self.root), snapshot(self.storage)))
        self.assertIn("passed", self.git(self.root, "hook", "run", "pre-commit").stderr)
        checked = subprocess.run(["git", "hook", "run", "pre-push", "--", "fixture", "local"],
                                 cwd=self.root, env=self.env, input="", capture_output=True, text=True, timeout=30)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertIn('"installation_verified": true', checked.stdout + checked.stderr)

    def test_full_upgrade_reselects_shared_pair_for_all_members_only(self):
        self._upgrade_shared_pair(interrupt=False)

    def test_full_upgrade_recovers_peer_after_withdrawal_and_before_rejoining(self):
        self._upgrade_shared_pair(interrupt=True)

    def _upgrade_shared_pair(self, *, interrupt):
        self.command_timeout = 300
        target_record = self.supply_release(self.stable)
        executors = []
        for source in (self.preview, self.stable):
            release = obtain.Release.select(source[0], source[0]["tag_name"][1:], source[0]["prerelease"])
            folder = self.base / ("shared-" + release.version)
            folder.mkdir()
            bundle = release.unpack(source[2], folder / "bundle")
            python = folder / "venv/bin/python"
            for command in (["uv", "venv", "--no-config", "--no-python-downloads", "--offline",
                             "--python", sys.executable, python.parent.parent],
                            ["uv", "pip", "install", "--no-config", "--offline", "--python", python,
                             "--find-links", self.supply, "--link-mode", "copy", bundle.folder / bundle.wheel]):
                built = subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=120)
                self.assertEqual(built.returncode, 0, built.stderr)
            executors.append(python)
        old, new = executors
        peer, inactive = self.base / "selected", self.base / "inactive"
        for root in (peer, inactive):
            self.git(self.root, "worktree", "add", "--orphan", "--quiet", str(root))
        for root in (self.root, peer):
            self.call("--preview", "0.2.0", "--git", "--record", self.metadata, "--offline", self.supply,
                      "--shared-python", old, "--shared-owner", "--coordinated", "--apply", root=root,
                      reply="apply\n", status=1)
            self.git(root, "add", "--", ".graphvon")
        kept = snapshot(inactive), snapshot(peer / ".graphvon")
        target = ("--stable", "0.1.0", "--record", target_record, "--offline", self.supply)
        flags = ("--full-upgrade", *target, "--shared-python", old, "--shared-bundle", old.parents[2] / "bundle",
                 "--target-shared-python", new, "--shared-owner", "--coordinated")
        if interrupt:
            update = adoption_state.SharedPair.update_selection

            def lose_reply(pair, local, *, removing):
                if local.root == peer:
                    if removing:
                        update(pair, local, removing=True)
                    raise KeyboardInterrupt
                update(pair, local, removing=removing)

            for expected in (old, new):
                output = io.StringIO()
                with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
                      patch("builtins.input", return_value="upgrade"),
                      patch.object(adoption_state.SharedPair, "update_selection", lose_reply),
                      redirect_stdout(output), redirect_stderr(output)):
                    status = obtain.main(list(map(str, flags)))
                self.assertEqual(status, 2, output.getvalue())
                self.assertIn("Interrupted", output.getvalue())
                checkout = obtain.Checkout.discover(peer)
                local = adoption_state.Journal(peer, checkout.git_dir)
                self.assertFalse(adoption_state.SharedPair(checkout.common).selected(local))
                self.assertEqual(json.loads(checkout.profile.read_bytes())["shared_executor"]["python"], str(expected))
        result = self.call(*flags, reply="upgrade\n", status=1)
        report = json.loads(result.stdout.splitlines()[-1])
        # The two selected roots use the same physical slots. Each needs its own evidence.
        linked = {item: role for item, role in report["roles"].items() if role.get("worktree") == str(peer)}
        self.assertEqual({row["event"] for row in linked.values()}, {"pre-commit", "commit-msg"})
        self.assertFalse(report["complete"])
        for item, row in linked.items():
            self.assertFalse(row["observed"])
            self.assertNotEqual(row["binding"], report["roles"][row["event"]]["binding"])
            gaps = {(gap["process"], gap["outcome"]) for gap in report["coverage_gaps"]
                    if gap["item"] == item}
            self.assertEqual(gaps, {(proc, outcome) for proc in ("existing", "fresh")
                                    for outcome in ("allowed", "refused")})
        self.assertNotIn("shared", report["held"])
        for event in obtain.EVENTS:
            self.assertIn(str(new), (self.root / ".git/hooks" / event).read_text())
            self.assertEqual(report["roles"][event]["version"], "0.1.0")
        for root in (self.root, peer):
            private = Path(self.git(root, "rev-parse", "--absolute-git-dir").stdout.strip())
            profile = json.loads((private / "graphvon/adoption/profile.json").read_bytes())
            self.assertEqual(profile["shared_executor"]["python"], str(new))
            self.assertIn("passed", self.git(root, "hook", "run", "pre-commit").stderr)
        self.assertEqual(kept, (snapshot(inactive), snapshot(peer / ".graphvon")))
        self.assertIn("inactive", self.git(inactive, "hook", "run", "pre-commit").stderr)
        before = snapshot(self.root), snapshot(self.storage), snapshot(peer)
        retry = self.call(*flags, repeat=True, status=1)
        self.assertNotIn("shared", json.loads(retry.stdout.splitlines()[-1])["held"])
        self.assertEqual(before, (snapshot(self.root), snapshot(self.storage), snapshot(peer)))

    def test_same_version_local_build_cannot_claim_the_published_stable_origin(self):
        local = self.supply_release(fixture("0.6.0", False))
        self.call("--stable", "0.6.0", "--git", "--record", local, "--offline", self.supply,
                  "--apply", reply="apply\n", status=1)
        self.git(self.root, "add", "--", ".graphvon")
        target = self.base / "target.json"
        target.write_text(json.dumps(record("0.6.1", False)))
        before = snapshot(self.base)
        result = self.switch("--stable", "0.6.1", "--record", target, "--offline", self.supply,
                             status=2, repeat=True)
        self.assertIn("published original kit", result.stderr)
        self.assertNotIn("preparation", result.stdout)
        self.assertEqual(snapshot(self.base), before)

    def test_switch_preview_decline_bad_supply_and_changed_approval_keep_the_previous_pair(self):
        original, target = self.switch_inputs()
        before = snapshot(self.root), snapshot(self.storage)
        preview = self.switch(*target, reply=None)
        self.assertIn('"operation":"apply"', preview.stdout)
        self.assertIn("Preview only", preview.stdout)
        self.switch(*target, reply="apply\n", status=1)
        self.switch(*target, reply="\n", status=1)
        self.assertIn("Interrupted", self.switch(*target, reply="", status=2).stderr)
        self.assertEqual((snapshot(self.root), snapshot(self.storage)), before)
        archive = self.supply / self.stable[0]["assets"][0]["name"]
        archive.write_bytes(b"changed")
        self.assertIn("Archive SHA-256", self.switch(*target, status=2).stderr)
        trusted = self.supply_release(self.stable)
        self.assertEqual((snapshot(self.root), snapshot(self.storage)), before)
        args = Namespace(switch=True, coordinated=True, version="0.1.0", preview=False,
                         offline=self.supply, record=trusted, git=False, profile=None)

        def change_record(prompt):
            self.assertIn("Cannot lock", self.withdraw("withdraw\n", status=2).stderr)
            trusted.write_bytes(trusted.read_bytes() + b"\n")
            return "switch"

        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch("builtins.input", change_record), redirect_stdout(io.StringIO()),
              self.assertRaisesRegex(Refusal, "inputs changed")):
            obtain._run(args)
        self.assertEqual((snapshot(self.root), snapshot(self.storage)), before)
        self.assert_active(original, ("--preview", "0.2.0", "--record", self.metadata))

    def test_cancel_switch_releases_only_an_unchanged_unused_preparation(self):
        original, target = self.switch_inputs()
        candidate = original.with_suffix(".versions") / target[1]
        before = snapshot(self.root), snapshot(self.storage)
        args = Namespace(switch=True, coordinated=True, version=target[1], preview=False,
                         offline=self.supply, record=target[3], git=False, profile=None)
        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch("builtins.input", side_effect=KeyboardInterrupt), redirect_stdout(io.StringIO()),
              self.assertRaises(KeyboardInterrupt)):
            obtain._run(args)
        self.assertEqual((snapshot(self.root), snapshot(self.storage)), before)

        consumer = self.root / ".git/hooks/post-commit"
        retained = {}

        def claim(prompt):
            consumer.write_text(f"#!/bin/sh\nexec '{candidate}/venv/bin/python' -V\n")
            consumer.chmod(0o755)
            retained.update(snapshot(self.base))
            return ""

        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch("builtins.input", claim), redirect_stdout(io.StringIO()),
              self.assertRaisesRegex(Refusal, "Another registration")):
            obtain._run(args)
        self.assertTrue((candidate / "venv/bin/python").is_file())
        self.assertFalse((candidate / "pin.json").exists())
        self.assertEqual(snapshot(self.base), retained)
        self.assertIn("pre-commit: passed", self.git(self.root, "hook", "run", "pre-commit").stderr)

    def test_rejected_wheel_releases_preparation_and_repeats_the_prior_pin(self):
        original, target = self.switch_inputs()
        previous = ("--preview", self.preview[0]["tag_name"][1:], "--record", self.metadata)
        trusted = Path(target[3])
        metadata = json.loads(trusted.read_bytes())
        release = obtain.Release.select(metadata, target[1], False)
        metadata["body"] = metadata["body"].replace(release.wheel_sha256, "0" * 64)
        trusted.write_text(json.dumps(metadata))
        before = snapshot(self.root), snapshot(self.storage)
        # The tar and companion still match the record exactly. Only its
        # wheel claim conflicts, after the complete archive was extracted.
        refused = self.switch(*target, status=2)
        self.assertIn("Wheel SHA-256 mismatch", refused.stderr)
        self.assertEqual((snapshot(self.root), snapshot(self.storage)), before)
        self.assertFalse(original.with_suffix(".versions").exists())
        self.assertFalse(original.with_suffix(".switch").exists())
        self.assert_active(original, previous)
        self.assertEqual(json.loads(self.switch(*previous, repeat=True).stdout.splitlines()[-1])["status"], "current")
        self.supply_release(self.stable)
        self.switch(*target)
        self.assert_active(original.with_suffix(".versions") / target[1], target)

    def test_rejected_wheel_preserves_a_late_nested_file(self):
        original, target = self.switch_inputs()
        candidate = original.with_suffix(".versions") / target[1]
        trusted = Path(target[3])
        metadata = json.loads(trusted.read_bytes())
        release = obtain.Release.select(metadata, target[1], False)
        metadata["body"] = metadata["body"].replace(release.wheel_sha256, "0" * 64)
        trusted.write_text(json.dumps(metadata))
        args = Namespace(switch=True, coordinated=True, version=target[1], preview=False,
                         offline=self.supply, record=trusted, git=False, profile=None)
        check_notices = obtain.Bundle.check_notices
        retained = {}

        def later(bundle):
            result = check_notices(bundle)
            if bundle.folder == candidate / "bundle":
                (bundle.folder / "templates/owner.md").write_text("Preserve later work.\n")
                retained.update(snapshot(self.base))
            return result

        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch.object(obtain.Bundle, "check_notices", later), redirect_stdout(io.StringIO()),
              self.assertRaisesRegex(Refusal, "Unconfirmed preparation contents retained")):
            obtain._run(args)
        self.assertTrue(retained)
        self.assertEqual(snapshot(self.base), retained)
        self.assertIn("pre-commit: passed", self.git(self.root, "hook", "run", "pre-commit").stderr)

    def interrupted_preparation(self, boundary, *, later=None, changed_bundle=False):
        original, target = self.switch_inputs()
        previous = ("--preview", self.preview[0]["tag_name"][1:], "--record", self.metadata)
        before = snapshot(self.root), snapshot(original)
        script = f"""
import os, sys
sys.path.insert(0, {str(self.entry.parent.parent)!r})
from graphvon import obtain
boundary = {boundary!r}
if boundary == 'unpack':
    unpack = obtain.Release.unpack
    def stop(self, *args, **kwargs):
        unpack(self, *args, **kwargs)
        os._exit(73)
    obtain.Release.unpack = stop
elif boundary == 'installed':
    install = obtain._install
    def stop(*args):
        install(*args)
        os._exit(73)
    obtain._install = stop
elif boundary == 'incomplete':
    run = obtain.subprocess.run
    def stop(command, **kwargs):
        result = run(command, **kwargs)
        if list(command[:2]) == ['uv', 'venv']:
            os._exit(73)
        return result
    obtain.subprocess.run = stop
elif boundary == 'ready':
    obtain._confirm = lambda *args: os._exit(73)
else:
    record = obtain._Choice.record
    def stop(self, **kwargs):
        result = record(self, **kwargs)
        os._exit(73)
    obtain._Choice.record = stop
raise SystemExit(obtain.main())
"""
        result = subprocess.run([sys.executable, "-I", "-B", "-c", script, "--switch", *target,
                                 "--coordinated"], cwd=self.root, env=self.env, input="switch\n",
                                capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 73, result.stdout + result.stderr)
        self.assertEqual((snapshot(self.root), snapshot(original)), before)
        folder = original.with_suffix(".versions")
        candidate = folder / target[1]
        self.assertFalse((folder / "choice.json").exists())
        self.assertEqual(original.with_suffix(".switch").exists(), boundary == "receipt")
        preparation = json.loads(os.getxattr(folder, obtain.PREPARATION))
        self.assertEqual(preparation["seal"] is not None, boundary not in {"unpack", "incomplete"})
        retained = snapshot(self.base)
        self.switch(*previous, status=2, repeat=True)
        self.assertEqual(snapshot(self.base), retained)
        if later:
            nested = candidate / later
            nested.parent.mkdir(parents=True, exist_ok=True)
            nested.write_text("Work added after interruption.\n")
        if changed_bundle:
            manifest = candidate / "bundle/manifest.json"
            contents = json.loads(manifest.read_bytes())
            contents["revision"] = "f" * 40
            manifest.write_text(json.dumps(contents))
        if later or changed_bundle or boundary == "incomplete":
            retained = snapshot(self.base)
            for reply in ("switch\n", "\n"):
                refused = self.switch(*target, reply=reply, status=2)
                expected = ("Unsealed environment retained" if boundary == "incomplete" else
                            "Private preparation changed" if preparation["seal"] else "changed preparation bundle")
                self.assertIn(expected, refused.stderr)
                self.assertEqual(snapshot(self.base), retained)
            return
        if boundary in {"ready", "installed"}:
            # A complete unapproved preparation can be reused without uv or assets.
            shutil.rmtree(self.supply)
        if boundary == "ready":
            unknown = candidate / "unclaimed"
            unknown.write_text("Keep another owner's work.\n")
            changed = snapshot(self.base)
            self.switch(*target, status=2, repeat=True)
            self.assertEqual(snapshot(self.base), changed)
            unknown.unlink()
        self.switch(*target, repeat=boundary in {"ready", "receipt", "installed"})
        self.assert_active(candidate, target)
        self.assertNotIn(obtain.PREPARATION, os.listxattr(folder))

    def test_retry_after_interrupted_unpack_before_first_receipt(self):
        self.interrupted_preparation("unpack")

    def test_retry_after_interrupted_install_before_first_receipt(self):
        self.interrupted_preparation("installed")

    def test_retry_preserves_genuinely_incomplete_environment(self):
        self.interrupted_preparation("incomplete")

    def test_retry_preserves_later_nested_bundle_file(self):
        self.interrupted_preparation("unpack", later="bundle/templates/owner.md")

    def test_retry_preserves_later_nested_environment_file(self):
        self.interrupted_preparation("installed", later="venv/lib/owner.md")

    def test_completed_preparation_preserves_later_nested_bundle_file(self):
        self.interrupted_preparation("installed", later="bundle/templates/owner.md")

    def test_retry_compares_surviving_bundle_to_the_trusted_archive(self):
        self.interrupted_preparation("unpack", changed_bundle=True)

    def test_error_cleanup_preserves_later_nested_environment_file(self):
        original, target = self.switch_inputs()
        candidate = original.with_suffix(".versions") / target[1]
        args = Namespace(switch=True, coordinated=True, version=target[1], preview=False,
                         offline=self.supply, record=target[3], git=False, profile=None)
        native = obtain._install
        retained = {}

        def failed_install(*arguments):
            native(*arguments)
            (candidate / "venv/lib/owner.md").write_text("Keep after failure.\n")
            retained.update(snapshot(self.base))
            raise OSError("Interrupted after recording completion")

        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch.object(obtain, "_install", failed_install), redirect_stdout(io.StringIO()),
              redirect_stderr(io.StringIO()), self.assertRaisesRegex(Refusal, "Private preparation changed")):
            obtain._run(args)
        self.assertEqual(snapshot(self.base), retained)

    def test_decline_cleanup_preserves_later_nested_bundle_file(self):
        original, target = self.switch_inputs()
        candidate = original.with_suffix(".versions") / target[1]
        args = Namespace(switch=True, coordinated=True, version=target[1], preview=False,
                         offline=self.supply, record=target[3], git=False, profile=None)
        retained = {}

        def decline(prompt):
            (candidate / "bundle/templates/owner.md").write_text("Keep after cancellation.\n")
            retained.clear()
            retained.update(snapshot(self.base))
            return ""

        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch("builtins.input", decline), redirect_stdout(io.StringIO()),
              self.assertRaisesRegex(Refusal, "Private preparation changed")):
            obtain._run(args)
        self.assertEqual(snapshot(self.base), retained)

    def failed_dependency_preserves(self, relative):
        args = Namespace(preview=True, version="0.2.0", profile=None, record=self.metadata,
                         offline=self.supply, apply=False)
        native = subprocess.run
        retained = {}

        def fail(command, **kwargs):
            if list(command[:3]) == ["uv", "pip", "install"]:
                home, = self.storage.iterdir()
                late = home / relative
                self.assertTrue(late.parent.is_dir())
                late.write_text("A late file must survive a dependency failure.\n")
                retained.update(snapshot(self.base))
                raise subprocess.CalledProcessError(1, command)
            return native(command, **kwargs)

        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch.object(subprocess, "run", fail), redirect_stdout(io.StringIO()),
              self.assertRaisesRegex(Refusal, "Unconfirmed preparation contents retained")):
            obtain._run(args)
        self.assertTrue(retained)
        self.assertEqual(snapshot(self.base), retained)

    def test_dependency_failure_preserves_late_nested_bundle_file(self):
        self.failed_dependency_preserves("bundle/templates/owner.md")

    def test_dependency_failure_preserves_late_nested_environment_file(self):
        self.failed_dependency_preserves("venv/lib/owner.md")

    def test_dependency_failure_preserves_changed_native_lock(self):
        self.failed_dependency_preserves("venv/.lock")

    def test_retry_prepared_supply_before_first_approval_or_receipt(self):
        self.interrupted_preparation("ready")

    def test_retry_after_receipt_before_first_choice(self):
        self.interrupted_preparation("receipt")

    def test_unmarked_preparation_is_not_owned_by_its_filename(self):
        original, target = self.switch_inputs()
        folder = original.with_suffix(".versions")
        folder.mkdir(mode=0o700)
        (folder / "someone-elses-work").write_text("Preserve\n")
        before = snapshot(self.base)
        self.switch(*target, status=2)
        self.assertEqual(snapshot(self.base), before)

    def test_target_pin_retries_after_interruption_during_and_after_publication(self):
        original, target = self.switch_inputs()
        candidate = original.with_suffix(".versions") / target[1]
        before = snapshot(self.root), snapshot(original)
        prepared = None
        for boundary in ("writing", "publication", "published"):
            script = f"""
import os, sys
sys.path.insert(0, {str(self.entry.parent.parent)!r})
from graphvon import obtain
boundary = {boundary!r}
publish = obtain._publish
def stop_write(stream, after):
    stream.write(after.data[:17])
    os.fsync(stream.fileno())
    os._exit(73)
def stop_publish(*args, **kwargs):
    if boundary == 'published':
        publish(*args, **kwargs)
    os._exit(73)
if boundary == 'writing':
    obtain._write = stop_write
else:
    obtain._publish = stop_publish
raise SystemExit(obtain.main())
"""
            env = self.env if boundary == "writing" else {**self.env, "PATH": str(self.no_tools)}
            result = subprocess.run([sys.executable, "-I", "-B", "-c", script,
                                     "--switch", *target, "--coordinated"],
                                    cwd=self.root, env=env, input="switch\n",
                                    capture_output=True, text=True, timeout=180)
            self.assertEqual(result.returncode, 73, result.stdout + result.stderr)
            self.assertEqual((snapshot(self.root), snapshot(original)), before)
            self.assertEqual((candidate / "pin.json").exists(), boundary == "published")
            self.assertFalse((candidate.parent / "choice.json").exists())
            self.assertEqual({p.name for p in candidate.iterdir()},
                             obtain.SUPPLY | ({"pin.json"} if boundary == "published" else set()))
            supply = {key: value for key, value in snapshot(candidate).items() if key != "pin.json"}
            if prepared is None:
                prepared = supply
                shutil.rmtree(self.supply)
            self.assertEqual(supply, prepared)
        pin = (candidate / "pin.json").read_bytes()
        self.switch(*target, repeat=True)
        self.assertEqual((candidate / "pin.json").read_bytes(), pin)
        self.assert_active(candidate, target)

    def test_target_pin_never_overwrites_an_unknown_partial_record(self):
        original, target = self.switch_inputs()
        candidate = original.with_suffix(".versions") / target[1]
        args = Namespace(switch=True, coordinated=True, version=target[1], preview=False,
                         offline=self.supply, record=target[3], git=False, profile=None)
        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch("builtins.input", return_value="switch"), redirect_stdout(io.StringIO()),
              patch.object(obtain, "_save_record", side_effect=KeyboardInterrupt),
              self.assertRaises(KeyboardInterrupt)):
            obtain._run(args)
        (candidate / "pin.json").write_bytes(b"")
        before = snapshot(self.base)
        self.switch(*target, status=2, repeat=True)
        self.assertEqual(snapshot(self.base), before)
        self.assertIn("pre-commit: passed", self.git(self.root, "hook", "run", "pre-commit").stderr)

    def test_switch_retries_approved_preparation_before_and_after_the_second_pin(self):
        original, target = self.switch_inputs()
        previous = ("--preview", "0.2.0", "--record", self.metadata)
        folder = original.with_suffix(".versions")
        candidate = folder / target[1]
        choice = folder / "choice.json"
        before = snapshot(self.root), snapshot(original)
        args = Namespace(switch=True, coordinated=True, version=target[1], preview=target[0] == "--preview",
                         offline=self.supply, record=target[3], git=False, profile=None)

        def interrupt(owner, method, effect=KeyboardInterrupt):
            with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
                  patch("builtins.input", return_value="switch"), redirect_stdout(io.StringIO()),
                  patch.object(owner, method, autospec=True, side_effect=effect),
                  self.assertRaises(KeyboardInterrupt)):
                obtain._run(args)
            self.assertEqual((snapshot(self.root), snapshot(original)), before)
            self.assertIn("pre-commit: passed", self.git(self.root, "hook", "run", "pre-commit").stderr)

        # Cancel between publication of approval and disarming preview cleanup.
        record = obtain._Choice.record

        def after_approval(current, **kwargs):
            saved = record(current, **kwargs)
            if saved.preparing == target[1]:
                raise KeyboardInterrupt
            return saved

        interrupt(obtain._Choice, "record", after_approval)
        self.assertEqual(json.loads(original.with_suffix(".switch").read_bytes())["target"], target[1])
        self.assertFalse((candidate / "pin.json").exists())
        self.assertFalse(choice.exists())
        self.assertTrue((candidate / "venv/bin/python").is_file())
        shutil.rmtree(self.supply)
        interrupt(obtain, "_save_record")
        interrupt(obtain._Choice, "save")
        self.assertEqual(set(self.storage.rglob("pin.json")), {home / "pin.json" for home in (candidate, original)})
        self.assertFalse(choice.exists())
        prepared = snapshot(candidate)
        retained = snapshot(self.base)
        reason = self.compare(*previous, status=2)["reason"]
        self.assertIn("Interrupted release preparation", reason)
        self.assertIn("--switch", reason)
        self.assertNotIn("restore choice.json", reason)
        self.switch(*previous, status=2, repeat=True)
        self.assertIn("finish interrupted preparation", self.switch(*target, reply=None, repeat=True).stdout)
        self.switch(*target, reply="\n", status=1, repeat=True)
        self.assertEqual(snapshot(self.base), retained)

        unknown = candidate / "someone-elses-data"
        unknown.write_text("preserve")
        changed = snapshot(self.base)
        self.assertIn("inventory", self.switch(*target, status=2, repeat=True).stderr)
        self.assertEqual(snapshot(self.base), changed)
        unknown.unlink()

        # A pending choice can also survive before its receipt is finalized.
        interrupt(obtain._Choice, "record")
        self.assertEqual(json.loads(choice.read_bytes())["pending"], target[1])
        self.switch(*target, repeat=True)
        self.assert_active(candidate, target)
        self.switch(*previous, repeat=True)
        self.assert_active(original, previous)
        self.assertEqual(snapshot(candidate), prepared)
        self.assertEqual(set(self.storage.rglob("venv")), {home / "venv" for home in (candidate, original)})

    def test_return_to_initial_still_requires_the_established_choice(self):
        original, target = self.switch_inputs()
        previous = ("--preview", "0.2.0", "--record", self.metadata)
        self.switch(*target)
        self.switch(*previous, repeat=True)
        folder = original.with_suffix(".versions")
        choice = folder / "choice.json"
        self.assertEqual(json.loads(choice.read_bytes())["active"], "initial")
        saved = self.base / "saved"
        for path in (choice, folder, original.with_suffix(".switch")):
            with self.subTest(missing=path.name):
                path.rename(saved)
                before = snapshot(self.base)
                reason = self.compare(*previous, status=2)["reason"]
                self.assertIn("receipt" if path.suffix == ".switch" else "choice.json", reason)
                self.assertEqual(self.call(*previous[:2], "--git", "--apply", repeat=True, status=2).stdout, "")
                self.switch(*target, status=2, repeat=True)
                self.switch(*previous, status=2, repeat=True)
                self.withdraw("withdraw\n", status=2)
                self.assertEqual(snapshot(self.base), before)
                saved.rename(path)

        staging = folder / (adoption_state._prefix(choice) + "foreign")
        staging.write_text("unresolved publication")
        before = snapshot(self.base)
        self.assertIn("staging name", self.switch(*target, repeat=True, status=2).stderr)
        self.assertEqual(snapshot(self.base), before)
        staging.unlink()
        self.assert_active(original, previous)

    def test_switch_preserves_project_selection_neighbor_and_bounded_return(self):
        profile = self.base / "profile.json"
        method = self.root / "practice.toml"
        method.write_bytes((ROOT / "docs/method/base.toml").read_bytes())
        self.git(self.root, "add", "--", method.name)
        profile.write_text(json.dumps(obtain.GIT_ONLY | {
            "method": method.name, "message": {"required_sections": ["Why"], "subject_required": True},
        }))
        previous = ("--preview", "0.2.0", "--record", self.metadata)
        selected = ("--profile", profile)
        self.call(*previous, *selected, "--offline", self.supply, "--apply", reply="apply\n")
        original, = self.storage.iterdir()
        other = self.base / "neighbor"
        self.git(self.base, "init", "--quiet", "--template=", str(other))
        self.call(*previous, "--offline", self.supply, "--git", "--apply",
                  root=other, reply="apply\n", status=1)
        self.git(other, "add", "--", ".graphvon")
        neighbor, = set(self.storage.iterdir()) - {original}
        unrelated = self.root / ".git/hooks/post-commit"
        unrelated.write_text("Keep this file\n")
        preserved = [method, unrelated, self.root / ".git/index", self.root / ".graphvon/GRAPHVON-LICENSE"]
        files = [obtain.read(path) for path in preserved]
        retained = snapshot(other), snapshot(neighbor), snapshot(original)
        trusted = self.supply_release(self.stable)
        target = ("--stable", "0.1.0", "--record", trusted)
        self.assertIn("Different project selection", self.switch(*target, "--git", status=2).stderr)
        result = self.switch(*target, "--offline", self.supply)
        switched = json.loads(result.stdout.splitlines()[-1])
        self.assertEqual(switched["status"], "switched")
        candidate = Path(switched["python"]).parents[2]
        self.assertNotEqual(candidate, original)
        self.assertEqual((candidate / "selection.json").read_bytes(), profile.read_bytes())
        shutil.rmtree(self.supply)
        environments = {home / "venv" for home in (original, candidate, neighbor)}
        saved = snapshot(candidate)
        for home, request in ((candidate, target), (original, previous), (candidate, target)):
            self.switch(*request, repeat=True)
            self.assert_active(home, request, selected)
            self.assertEqual(set(self.storage.rglob("venv")), environments)
            self.assertEqual(snapshot(candidate), saved)
            self.assertEqual((snapshot(other), snapshot(neighbor), snapshot(original)), retained)
            for path, earlier in zip(preserved, files):
                self.assertTrue(obtain.same_file(obtain.read(path), earlier))
            message = self.base / "subject"
            message.write_text("Subject alone\n")
            denied = self.git(self.root, "hook", "run", "commit-msg", "--", str(message), status=1)
            self.assertIn("Missing commit section 'Why'", denied.stderr)
        self.call(*previous[:2], *selected, "--apply", status=2, repeat=True)
        self.call(*previous[:2], "--git", "--apply", root=other, repeat=True)
        self.git(self.root, "rm", "--cached", "--", method.name)
        self.assertIn("pre-commit: blocked", self.git(self.root, "hook", "run", "pre-commit", status=1).stderr)
        self.git(self.root, "add", "--", method.name)
        self.assertIn("pre-commit: passed", self.git(self.root, "hook", "run", "pre-commit").stderr)
        self.call(*target[:2], *selected, "--withdraw", "--coordinated", reply="withdraw\n", repeat=True)
        self.assertFalse(candidate.exists())
        self.assertFalse(original.exists())
        self.assertEqual((snapshot(other), snapshot(neighbor)), retained[:2])
        self.assertTrue(obtain.same_file(obtain.read(method), files[0]))

    def interrupt_switch(self, target, after, *, operation=None):
        # Stop the installed writer on either side of a real journal publication.
        script = f"""
import os, sys
from graphvon import transition
save = transition.Journal.save
def stop(journal, **kwargs):
    key = {after!r}
    pending = journal.release_change
    initial = pending is not None and not pending["files"]
    if key == "before journal" and initial:
        os._exit(73)
    save(journal, **kwargs)
    if (key == "initial journal" and initial) or (key is None and pending is None) or (
            pending and key in pending["files"] and pending["files"][key][1]):
        os._exit(73)
transition.Journal.save = stop
sys.exit(transition.main())
"""
        start = subprocess.Popen
        operations = []

        def interrupt(command, **kwargs):
            if command[3:5] == ["-m", "graphvon.transition"] and command[5] != "preview":
                operations.append(command[5])
                command = [*command[:3], "-c", script, *command[5:]]
            return start(command, **kwargs)

        args = Namespace(switch=True, coordinated=True, version=target[1], preview=False,
                         offline=self.supply, record=target[3], git=False, profile=None)
        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch("builtins.input", return_value="switch"), redirect_stdout(io.StringIO()),
              patch.object(subprocess, "Popen", interrupt),
              self.assertRaisesRegex(Refusal, "Transition unconfirmed.*exited with code 73")):
            args.preview = target[0] == "--preview"
            obtain._run(args)
        self.assertEqual(operations, [operation or ("apply" if after == "pre-commit" else "resume")])

    def test_switch_rejects_an_old_pending_or_settled_choice_from_the_same_pair(self):
        original, target = self.switch_inputs()
        previous = ("--preview", "0.2.0", "--record", self.metadata)
        choice = original.with_suffix(".versions") / "choice.json"

        def replay(stale, request):
            current = choice.read_bytes()
            choice.write_bytes(stale)
            before = snapshot(self.base)
            self.assertIn("Stale release choice", self.compare(*request, status=2)["reason"])
            self.assertEqual(self.call(*request[:2], "--git", "--apply", status=2, repeat=True).stdout, "")
            self.assertIn("Stale release choice", self.switch(*target, status=2, repeat=True).stderr)
            self.assertEqual(snapshot(self.base), before)
            choice.write_bytes(current)

        self.interrupt_switch(target, "pre-commit")
        pending = choice.read_bytes()
        self.switch(*target, repeat=True)
        settled = choice.read_bytes()
        self.switch(*previous, repeat=True)
        replay(pending, previous)
        self.assert_active(original, previous)

        # The journal names B again, but this activation still needs confirmation.
        self.interrupt_switch(target, None, operation="apply")
        replay(settled, target)
        self.assertIn("switch pending", self.compare(*target, status=2)["reason"])
        published = snapshot(self.root)
        self.confirm_published(target)
        self.assertEqual(snapshot(self.root), published)
        self.assert_active(choice.parent / target[1], target)

    def confirm_published(self, target, *, hold=False):
        args = Namespace(switch=True, coordinated=True, version=target[1], preview=False,
                         offline=self.supply, record=target[3], git=False, profile=None)
        report = obtain._transition_report

        def confirm_only(command, descriptors, phase, version):
            self.assertEqual(command[5], "preview")
            result = report(command, descriptors, phase, version)
            self.assertEqual(result["status"], "unchanged")
            return result

        with (patch.dict(os.environ, {**self.env, "PATH": str(self.no_tools)}, clear=True),
              chdir(self.root), patch("builtins.input", return_value="switch"),
              patch.object(obtain, "_transition_report", side_effect=confirm_only) as previews,
              redirect_stdout(io.StringIO()) as output):
            if hold:
                with (patch.object(obtain, "_verify_switch", side_effect=Refusal("verification held")),
                      self.assertRaisesRegex(Refusal, "verification held")):
                    obtain._run(args)
                self.assertNotIn('"status":"switched"', output.getvalue())
            else:
                self.assertEqual(obtain._run(args), 0)
                self.assertEqual(json.loads(output.getvalue().splitlines()[-1])["status"], "switched")
        self.assertEqual([call.args[2] for call in previews.call_args_list],
                         ["preview", "approved plan check", "final verification"])
        self.assertIn("confirm the already published release", output.getvalue())

    def test_switch_resumes_both_publications_then_confirms_only_the_settled_destination(self):
        original, target = self.switch_inputs()
        previous = ("--preview", "0.2.0", "--record", self.metadata)
        journal = self.root / ".git/graphvon/adoption/state.json"
        choice = original.with_suffix(".versions") / "choice.json"
        project = snapshot(self.root)
        self.interrupt_switch(target, "before journal", operation="apply")
        self.assertEqual(snapshot(self.root), project)
        pending = json.loads(choice.read_bytes())
        self.assertEqual((pending["active"], pending["pending"]), ("initial", target[1]))
        self.assertEqual(set(pending["pins"]), {"initial", target[1]})
        self.interrupt_switch(target, "initial journal", operation="apply")
        self.assertEqual(json.loads(journal.read_bytes())["release_change"]["files"], {})
        self.assertEqual(json.loads(choice.read_bytes()), pending)
        paths = {event: self.root / ".git/hooks" / event for event in obtain.EVENTS}
        paths["profile"] = journal.parent / "profile.json"
        confirmed = {}
        for boundary in ("pre-commit", "profile", None):
            self.interrupt_switch(target, boundary, operation="resume")
            for key, prior in confirmed.items():
                self.assertTrue(obtain.same_file(prior, obtain.read(paths[key])), key)
            partial = json.loads(journal.read_bytes()).get("release_change", {})
            for key, (_, stamp) in partial.get("files", {}).items():
                if stamp and key in paths:
                    observed = obtain.read(paths[key])
                    self.assertEqual(observed.stamp, stamp)
                    confirmed[key] = observed
            self.assertEqual(json.loads(choice.read_bytes()), pending)
            state = json.loads(journal.read_bytes())
            if boundary:
                self.assertTrue(state["release_change"]["files"][boundary][1])
            else:
                self.assertNotIn("release_change", state)
                self.assertEqual({item["version"] for item in state["items"].values()}, {"0.1.0"})
            before = snapshot(self.base)
            for request in (previous, target):
                self.assertIn("switch pending", self.compare(*request, status=2)["reason"])
                result = self.call(*request[:2], "--git", "--apply", repeat=True, status=2)
                self.assertEqual(result.stdout, "")
            self.withdraw("withdraw\n", status=2)
            self.switch(*previous, status=2, repeat=True)
            retry = self.switch(*target, reply=None, repeat=True)
            self.assertIn('"operation":"resume"' if boundary else "confirm the already published", retry.stdout)
            self.assertEqual(snapshot(self.base), before)

        candidate, = [pin.parent for pin in self.storage.rglob("pin.json") if pin.parent != original]
        saved = self.base / "saved"
        choice = candidate.parent / "choice.json"
        for missing in (choice, journal, candidate, original):
            with self.subTest(missing=missing.name):
                missing.rename(saved)
                before = snapshot(self.base)
                self.compare(*target, status=2)
                self.switch(*target, status=2, repeat=True)
                self.assertEqual(snapshot(self.base), before)
                saved.rename(missing)
        # An exact version with a different archive digest cannot confirm this switch.
        other = self.base / "changed.json"
        record = json.loads(target[3].read_bytes())
        record["body"] = record["body"].replace(build.sha256(self.stable[2]), "e" * 64)
        other.write_text(json.dumps(record))
        before = snapshot(self.base)
        self.switch(*target[:2], "--record", other, status=2, repeat=True)
        self.assertEqual(snapshot(self.base), before)
        published = snapshot(self.root)
        self.assertEqual(set(confirmed), set(paths))
        self.confirm_published(target, hold=True)
        self.assertEqual(json.loads(choice.read_bytes()), pending)
        self.assertEqual(snapshot(self.root), published)
        result = self.switch(*target, repeat=True)
        self.assertIn("confirm the already published release", result.stdout)
        self.assertEqual(json.loads(result.stdout.splitlines()[-1])["status"], "switched")
        self.assertEqual(snapshot(self.root), published)
        self.assert_active(candidate, target)
        self.switch(*previous, repeat=True)
        self.assert_active(original, previous)

    def test_switch_never_loads_a_lost_retiring_or_changed_supply(self):
        original, target = self.switch_inputs()
        report = self.switch(*target)
        home = Path(json.loads(report.stdout.splitlines()[-1])["python"]).parents[2]
        previous = ("--preview", "0.2.0", "--record", self.metadata)

        def held():
            before = snapshot(self.base)
            self.compare(*target, status=2)
            for request in (previous, target):
                self.assertEqual(self.call(*request[:2], "--git", "--apply", status=2, repeat=True).stdout, "")
                self.switch(*request, status=2, repeat=True)
            self.assertEqual(snapshot(self.base), before)

        saved = self.base / "saved"
        for path in (home, home.parent / "choice.json", home.parent):
            path.rename(saved)
            held()
            saved.rename(path)
        os.setxattr(home, obtain.RETIREMENT, b"unconfirmed", os.XATTR_CREATE)
        held()
        os.removexattr(home, obtain.RETIREMENT)
        pin = home / "pin.json"
        pin.rename(saved)
        shutil.copy2(saved, pin)
        held()
        pin.unlink()
        saved.rename(pin)
        self.assert_active(home, target)
        (original / "retirement.json").write_text("{}")
        held()
        (original / "retirement.json").unlink()
        module, = (home / "venv/lib").glob("python*/site-packages/graphvon/transition.py")
        module.write_text("raise RuntimeError('changed program')\n")
        held()

    def check_interrupted_switch_withdrawal(self, *, returned):
        original, target = self.switch_inputs()
        previous = ("--preview", "0.2.0", "--record", self.metadata)
        self.switch(*target)
        candidate = original.with_suffix(".versions") / target[1]
        if returned:
            self.switch(*previous, repeat=True)
        home, retained = (original, candidate) if returned else (candidate, original)
        request, other = (previous, target) if returned else (target, previous)

        def finish(*options, reply="finish\n", status=0):
            flags = [] if reply is None else ["--coordinated"]
            return self.call(*options, "--git", "--withdraw", *flags, reply=reply or "", status=status, repeat=True)

        # A missing directory alone never authorizes clearing a choice.
        moved = self.base / "moved"
        home.rename(moved)
        before = snapshot(self.base)
        finish(*request, status=2)
        self.assertEqual(snapshot(self.base), before)
        moved.rename(home)
        args = Namespace(withdraw=True, coordinated=True, apply=False, git=True, profile=None,
                         version=request[1], preview=returned, record=request[3], offline=None)
        with patch.dict(os.environ, self.env, clear=True), chdir(self.root), redirect_stdout(io.StringIO()):
            if returned:
                with (patch("builtins.input", return_value="withdraw"),
                      patch.object(Path, "rmdir", side_effect=PermissionError), self.assertRaises(PermissionError)):
                    obtain._run(args)
                self.assertEqual(list(home.iterdir()), [])
                self.assertIsNotNone(obtain._Choice.load(original).retiring)
            with (patch("builtins.input", return_value="finish" if returned else "withdraw"),
                  patch.object(obtain._Choice, "save", side_effect=KeyboardInterrupt),
                  self.assertRaises(KeyboardInterrupt)):
                obtain._run(args)
        self.assertFalse(home.exists())
        choice = obtain._Choice.load(original)
        self.assertEqual(choice.retiring["pin"], choice.pins[choice.active])
        before = snapshot(self.base)
        self.assertIn("--withdraw", self.compare(*request, status=2)["reason"])
        self.assertIn("finish recording retirement", finish(*request, reply=None).stdout)
        finish(*other, status=2)
        finish(*request[:2], "--record", other[3], status=2)
        finish(*request, reply="withdraw\n", status=1)
        self.assertEqual(snapshot(self.base), before)

        home.mkdir(mode=0o700)
        (home / "foreign").write_text("keep")
        changed = snapshot(self.base)
        finish(*request, status=2)
        self.assertEqual(snapshot(self.base), changed)
        home.rename(moved)
        self.assertIn('"status":"retired"', finish(*request).stdout)
        final = obtain._Choice.load(original)
        self.assertIsNone(final.retiring)
        self.assertNotIn(choice.active, final.pins)
        self.assertFalse(retained.exists())
        self.assertFalse(home.exists())
        self.assertEqual((moved / "foreign").read_text(), "keep")

    def test_withdraw_finishes_after_removing_the_switched_directory(self):
        self.check_interrupted_switch_withdrawal(returned=False)

    def test_withdraw_finishes_after_removing_the_returned_initial_directory(self):
        self.check_interrupted_switch_withdrawal(returned=True)

    def test_switched_withdrawal_after_pin_removal_requires_the_original_marker(self):
        original, target = self.switch_inputs()
        self.switch(*target)
        home = original.with_suffix(".versions") / target[1]
        args = Namespace(withdraw=True, coordinated=True, apply=False, git=True, profile=None,
                         version=target[1], preview=False, record=target[3], offline=None)
        unlink = os.unlink

        def interrupt(name, *args, **kwargs):
            if name == "retirement.json":
                raise KeyboardInterrupt
            return unlink(name, *args, **kwargs)

        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root), redirect_stdout(io.StringIO()),
              patch("builtins.input", return_value="withdraw"), patch.object(os, "unlink", interrupt),
              self.assertRaises(KeyboardInterrupt)):
            obtain._run(args)
        self.assertEqual(list(home.iterdir()), [home / "retirement.json"])
        marker = os.getxattr(home, obtain.RETIREMENT)
        options = (*target, "--git", "--withdraw", "--coordinated")
        os.removexattr(home, obtain.RETIREMENT)
        before = snapshot(self.base)
        refusal = self.call(*options, reply="finish\n", status=2, repeat=True)
        self.assertIn("Directory evidence changed", refusal.stderr)
        self.assertEqual(snapshot(self.base), before)
        os.setxattr(home, obtain.RETIREMENT, marker, os.XATTR_CREATE)
        self.assertIn('"status":"retired"', self.call(*options, reply="finish\n", repeat=True).stdout)
        self.assertFalse(home.exists())
        self.assertNotIn(target[1], obtain._Choice.load(original).pins)
        self.assertFalse(original.exists())

    def test_offline_comparison_needs_only_metadata_and_preserves_conflicting_inputs(self):
        self.first("--apply")
        shutil.rmtree(self.supply)
        options = ("--preview", "0.2.0", "--offline", self.supply)
        self.assertIn("--record", self.compare(*options, status=2)["reason"])
        result = self.compare(*options, "--record", self.metadata)
        selected = obtain.Release.select(self.preview[0], "0.2.0", True)
        self.assertEqual(result["status"], "current")
        self.assertTrue(result["identical"])
        self.assertEqual(result["source"], "record")
        self.assertEqual(result["retained"], asdict(selected))
        self.assertEqual(result["target"], asdict(selected))
        self.assertIn("metadata only", result["limits"])
        self.assertIn("Keep", result["next"])

        changed = self.preview[0].copy()
        changed["body"] = changed["body"].replace(selected.wheel_sha256, "f" * 64)
        self.metadata.write_text(json.dumps(changed))
        result = self.compare(*options, "--git", "--record", self.metadata, status=2)
        self.assertEqual(result["status"], "identity conflict")
        self.assertFalse(result["identical"])
        self.assertEqual(result["retained"], asdict(selected))
        self.assertEqual(result["target"], asdict(replace(selected, wheel_sha256="f" * 64)))
        self.assertIn("Reconcile", result["next"])

        changed["body"] += "- Wheel SHA-256: " + "e" * 64
        self.metadata.write_text(json.dumps(changed))
        result = self.compare(*options, "--record", self.metadata, status=2)
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("ambiguous", result["reason"])
        self.metadata.unlink()
        self.assertIn("Missing", self.compare(*options, "--record", self.metadata, status=2)["reason"])

    def test_comparison_requires_local_adoption_before_target_lookup(self):
        options = ("--stable", "--record", self.base / "missing")
        self.assertIn("No checkout pin", self.compare(*options, status=2)["reason"])
        self.assertFalse(self.storage.exists())
        self.first("--apply")
        home, = self.storage.iterdir()
        moved = self.base / "retained"
        home.rename(moved)
        self.assertIn("Existing adoption", self.compare(*options, status=2)["reason"])
        moved.rename(home)
        (home / "pin.json").unlink()
        self.assertIn("Missing checkout pin", self.compare(*options, status=2)["reason"])

    def test_requested_lookup_reads_only_metadata_and_never_dispatches_hooks(self):
        self.first("--apply")
        args = Namespace(check_update=True, git=False, preview=False, version="", profile=None,
                         record=None, offline=None)
        preview = self.preview[0]
        stable = record("1.10.0", False, 2)
        pages = [[preview], [record("1.2.0", False, 3), stable],
                 [stable, record("1.10.0", False, 4)]]
        before = snapshot(self.base)
        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch.object(subprocess, "Popen", wraps=subprocess.Popen) as starts,
              patch.object(obtain, "_github") as api, redirect_stdout(io.StringIO()) as output):
            api.return_value = json.dumps(pages[0]).encode()
            with self.assertRaises(obtain.EmptyChannel):
                obtain._run(args)
            api.assert_called_once_with("", "--paginate")
            api.return_value = json.dumps(pages[2]).encode()
            with self.assertRaisesRegex(Refusal, "Ambiguous stable"):
                obtain._run(args)
            self.assertEqual(output.getvalue(), "")
            api.return_value = json.dumps(pages[1]).encode()
            self.assertEqual(obtain._run(args), 0)
            args.version, args.preview = "0.2.0", True
            api.return_value = json.dumps(preview).encode()
            self.assertEqual(obtain._run(args), 0)
            self.assertEqual([call.args for call in api.call_args_list],
                             [("", "--paginate")] * 3 + [("/tags/v0.2.0",)])
            api.reset_mock()
            args.record, args.offline = self.metadata, self.supply
            self.assertEqual(obtain._run(args), 0)
            api.assert_not_called()
        highest, exact, offline = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(highest["status"], "channel change")
        self.assertEqual(highest["direction"], "newer")
        self.assertEqual(highest["target"]["version"], "1.10.0")
        self.assertEqual(exact["status"], "current")
        self.assertEqual(exact["source"], "exact tag")
        self.assertEqual(offline["target"], exact["target"])
        for start in starts.call_args_list:
            command = start.args[0]
            self.assertEqual(command[0], "git")
            self.assertIn(command[4], ("rev-parse", "config", "worktree"))
        self.assertEqual(snapshot(self.base), before)

    def test_recheck_rejects_changed_pin_journal_selection_and_record(self):
        self.first("--apply")
        home, = self.storage.iterdir()
        args = Namespace(check_update=True, git=False, preview=True, version="0.2.0", profile=None,
                         record=None, offline=None)
        select = obtain.Release.select
        for path in (self.metadata, home / "pin.json", self.root / ".git/graphvon/adoption/state.json",
                     home / "selection.json"):
            after = {}

            def change_during_lookup(*inputs):
                path.write_bytes(path.read_bytes() + b"\n")
                after.update(snapshot(self.base))
                return select(*inputs)

            args.record = self.metadata
            with (self.subTest(path=path.name), patch.dict(os.environ, self.env, clear=True),
                  chdir(self.root), patch.object(obtain.Release, "select", side_effect=change_during_lookup),
                  redirect_stdout(io.StringIO()) as output, self.assertRaisesRegex(Refusal, "changed")):
                obtain._run(args)
            self.assertEqual(output.getvalue(), "")
            self.assertEqual(snapshot(self.base), after)

    def withdraw(self, reply=None, status=0):
        flags = [] if reply is None else ["--coordinated"]
        return self.call("--preview", "0.2.0", "--git", "--withdraw", *flags,
                         reply=reply or "", status=status, repeat=True)

    def test_global_tool_uses_uv_and_leaves_project_selection_independent(self):
        self.first("--apply")
        self.env.update(UV_TOOL_DIR=str(self.base / "tools"), UV_TOOL_BIN_DIR=str(self.base / "bin"))
        trusted = self.supply_release(self.stable)
        options = ("--global-tool", "--stable", "0.1.0", "--record", trusted, "--offline", self.supply)
        before = snapshot(self.root), snapshot(self.storage)
        self.call(*options, root=self.base)
        self.assertFalse((self.base / "tools").exists())
        result = self.call(*options, "--coordinated", reply="tool\n", root=self.base)
        self.assertEqual(json.loads(result.stdout.splitlines()[-1])["status"], "global tool selected")
        self.assertEqual((snapshot(self.root), snapshot(self.storage)), before)
        launcher = self.base / "bin/graphvon-obtain"
        self.assertTrue(launcher.is_file())
        check = subprocess.run([launcher, "--help"], env=self.env, cwd=self.base,
                               capture_output=True, text=True, timeout=30)
        self.assertEqual(check.returncode, 0, check.stderr)
        self.assertIn("--global-tool", check.stdout)

        def repeat():
            result = subprocess.run([launcher, *options, "--coordinated"], env=self.env, cwd=self.base,
                                    input="tool\n", capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return result

        command = [self.base / "tools/graphvon/bin/python", "-I", "-B", "-c",
                   "print('ready', flush=True); input()"]
        with subprocess.Popen(command, env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True) as consumer:
            self.assertEqual(consumer.stdout.readline(), "ready\n")
            unchanged = snapshot(self.base)
            repeated = repeat()
            self.assertEqual(json.loads(repeated.stdout.splitlines()[-1])["status"], "global tool current")
            self.assertEqual(snapshot(self.base), unchanged)
            self.assertEqual(repeated.stderr, "")
            held = self.call("--global-tool", "--preview", "0.2.0", "--record", self.metadata,
                             "--offline", self.supply, "--coordinated", root=self.base, status=2)
            self.assertIn("running consumer", held.stderr)
            self.assertEqual(snapshot(self.base), unchanged)
            consumer.communicate("\n", timeout=30)
        shutil.rmtree(self.supply)
        unchanged = snapshot(self.base)
        repeat()
        self.assertEqual(snapshot(self.base), unchanged)
        self.assertEqual((snapshot(self.root), snapshot(self.storage)), before)

    def test_global_tool_uses_the_selected_wheel_on_each_change_and_checks_it_on_repeat(self):
        tools = self.base / "tools"
        self.env.update(UV_TOOL_DIR=str(tools), UV_TOOL_BIN_DIR=str(self.base / "bin"))
        retained = self.base / "release wheels"
        retained.mkdir()
        choices = []
        for kit in (self.stable, fixture("0.1.1", False)):
            metadata, inventory, _ = kit
            version = metadata["tag_name"][1:]
            wheel = retained / json.loads(inventory["manifest.json"])["wheel"]
            wheel.write_bytes(inventory[wheel.name])
            wheel.chmod(0o644)
            options = ("--global-tool", "--stable", version, "--record", self.supply_release(kit),
                       "--offline", self.supply, "--tool-wheel", wheel)
            choices.append(options)
        before = snapshot(retained), snapshot(self.supply), snapshot(self.root)
        for options in choices * 2:
            wheel = options[-1]
            preview = self.call(*options, root=self.base)
            self.assertEqual(json.loads(preview.stdout.splitlines()[0])["tool_wheel"], str(wheel))
            selected = self.call(*options, "--coordinated", reply="tool\n", root=self.base)
            self.assertEqual(json.loads(selected.stdout.splitlines()[-1])["status"], "global tool selected")
            origin, = (tools / "graphvon/lib").glob("python*/site-packages/graphvon-*.dist-info/direct_url.json")
            self.assertEqual(json.loads(origin.read_text())["url"],
                             wheel.as_uri() + "#sha256=" + build.sha256(wheel.read_bytes()))
        self.assertEqual((snapshot(retained), snapshot(self.supply), snapshot(self.root)), before)
        unchanged = snapshot(tools)
        result = self.call(*options, root=self.base)
        self.assertEqual(json.loads(result.stdout)["status"], "global tool current")
        wheel.write_bytes(b"changed")
        self.call(*options, root=self.base, status=2)
        wheel.unlink()
        self.call(*options, root=self.base, status=2)
        self.assertEqual(snapshot(tools), unchanged)

    def test_global_tool_checks_installed_bytes_even_with_consistent_local_metadata(self):
        self.env.update(UV_TOOL_DIR=str(self.base / "tools"), UV_TOOL_BIN_DIR=str(self.base / "bin"))
        release = obtain.Release.select(self.stable[0], "0.1.0", False)
        wheel = self.base / release.wheel
        wheel.write_bytes(self.stable[1][wheel.name])
        wheel.chmod(0o644)
        options = ("--global-tool", "--stable", release.version, "--record", self.supply_release(self.stable),
                   "--offline", self.supply, "--tool-wheel", wheel)
        self.call(*options, "--coordinated", reply="tool\n", root=self.base)
        site, = (self.base / "tools/graphvon/lib").glob("python*/site-packages")
        module = site / "graphvon/obtain.py"
        receipt, = site.glob("graphvon-*.dist-info/RECORD")
        changed = module.read_bytes() + b"\n# changed\n"
        module.write_bytes(changed)
        digest = base64.urlsafe_b64encode(hashlib.sha256(changed).digest()).decode().rstrip("=")
        rows = receipt.read_text().splitlines()
        receipt.write_text("".join(f"graphvon/obtain.py,sha256={digest},{len(changed)}\n"
                                   if row.startswith("graphvon/obtain.py,") else row + "\n" for row in rows))
        before = snapshot(self.base / "tools")
        result = self.call(*options, "--coordinated", reply="tool\n", root=self.base, status=2)
        self.assertIn("Installed files differ from the verified wheel", result.stderr)
        self.assertEqual(snapshot(self.base / "tools"), before)

    def test_global_tool_checks_the_retained_wheel_even_when_uv_fails(self):
        tools = self.base / "tools"
        self.env.update(UV_TOOL_DIR=str(tools), UV_TOOL_BIN_DIR=str(self.base / "bin"))
        release = obtain.Release.select(self.stable[0], "0.1.0", False)
        wheel = self.base / release.wheel
        args = Namespace(tool_wheel=wheel, offline=self.supply, version=release.version, preview=False,
                         record=self.supply_release(self.stable), coordinated=True)
        for failure, remove in ((None, True), (subprocess.CalledProcessError(1, "uv"), True),
                                (subprocess.TimeoutExpired("uv", 240), False)):
            def install(command, **kwargs):
                self.assertEqual(command[:3], ["uv", "tool", "install"])
                if remove:
                    wheel.unlink()
                if failure:
                    raise failure

            wheel.write_bytes(self.stable[1][wheel.name])
            wheel.chmod(0o644)
            reason = "Tool wheel unavailable" if remove else "installation unconfirmed"
            with (self.subTest(failure=failure, remove=remove), patch.dict(os.environ, self.env, clear=True),
                  patch.object(obtain, "_confirm", return_value=True),
                  patch.object(subprocess, "check_output", return_value=str(tools)),
                  patch.object(subprocess, "run", side_effect=install) as run, redirect_stdout(io.StringIO()),
                  self.assertRaisesRegex(Refusal, reason + ".*Inspect uv tool list")):
                obtain._global_tool(args)
            run.assert_called_once()

    def test_global_tool_never_falls_back_when_the_selected_file_changes(self):
        tools = self.base / "tools"
        self.env.update(UV_TOOL_DIR=str(tools), UV_TOOL_BIN_DIR=str(self.base / "bin"))
        trusted = self.supply_release(self.stable)
        inventory = self.stable[1]
        wheel = self.base / json.loads(inventory["manifest.json"])["wheel"]
        args = Namespace(tool_wheel=wheel, offline=self.supply, version="0.1.0", preview=False,
                         record=trusted, coordinated=True)
        for change in ("remove", "modify", "replace"):
            def confirm(*_):
                wheel.unlink()
                if change != "remove":
                    wheel.write_bytes(b"wrong" if change == "modify" else inventory[wheel.name])
                    wheel.chmod(0o644)
                return True

            wheel.write_bytes(inventory[wheel.name])
            wheel.chmod(0o644)
            options = ("--global-tool", "--stable", "0.1.0", "--record", trusted,
                       "--offline", self.supply, "--tool-wheel", wheel)
            self.call(*options, root=self.base)
            wheel.unlink()
            self.call(*options, "--coordinated", reply="tool\n", status=2, root=self.base)
            wheel.write_bytes(inventory[wheel.name])
            wheel.chmod(0o644)
            with (self.subTest(change=change), patch.dict(os.environ, self.env, clear=True),
                  patch.object(obtain, "_confirm", side_effect=confirm) as approval,
                  patch.object(subprocess, "check_output", return_value=str(tools)),
                  patch.object(subprocess, "run") as run, redirect_stdout(io.StringIO()),
                  self.assertRaises(Refusal)):
                obtain._global_tool(args)
            approval.assert_called_once_with(args, "tool")
            run.assert_not_called()
            self.assertFalse(tools.exists())

    def test_global_repeat_holds_changed_files_commands_and_wheel_identity(self):
        self.env.update(UV_TOOL_DIR=str(self.base / "tools"), UV_TOOL_BIN_DIR=str(self.base / "bin"))
        trusted = self.supply_release(self.stable)
        options = ("--global-tool", "--stable", "0.1.0", "--record", trusted, "--offline", self.supply)
        self.call(*options, "--coordinated", reply="tool\n", root=self.base)
        tool = self.base / "tools/graphvon"
        package, = tool.glob("lib/python*/site-packages/graphvon")
        for path in (package / "obtain.py", tool / "bin/graphvon-obtain"):
            original = path.read_bytes()
            path.write_bytes(original + b"\n# changed\n")
            changed = snapshot(self.base)
            self.call(*options, "--coordinated", root=self.base, status=2)
            self.assertEqual(snapshot(self.base), changed)
            path.write_bytes(original)
        command = self.base / "bin/graphvon-obtain"
        target = os.readlink(command)
        command.unlink()
        changed = snapshot(self.base)
        self.call(*options, "--coordinated", root=self.base, status=2)
        self.assertEqual(snapshot(self.base), changed)
        command.symlink_to(target)
        metadata = json.loads(trusted.read_text())
        metadata["body"] = metadata["body"].replace(obtain.Release.select(metadata, "0.1.0", False).wheel_sha256,
                                                  "f" * 64)
        trusted.write_text(json.dumps(metadata))
        changed = snapshot(self.base)
        self.call(*options, "--coordinated", root=self.base, status=2)
        self.assertEqual(snapshot(self.base), changed)

    def test_global_repeat_accepts_native_python3_and_quoted_shell_launchers(self):
        trusted = self.supply_release(self.stable)
        release = obtain.Release.select(self.stable[0], "0.1.0", False)
        bundle = release.unpack(self.stable[2], self.base / "verified-bundle")
        for spelling, hashed in (("tools", False), ("tools with spaces", True)):
            with self.subTest(spelling=spelling):
                tool = self.base / spelling
                self.env.update(UV_TOOL_DIR=str(tool), UV_TOOL_BIN_DIR=str(self.base / (spelling + " commands")))
                wheel = bundle.folder / bundle.wheel
                requirement = "graphvon @ " + wheel.as_uri() + "#sha256=" + release.wheel_sha256 if hashed else str(wheel)
                result = subprocess.run(["uv", "tool", "install", "--no-config", "--offline",
                                         "--no-python-downloads", "--python", shutil.which("python3"),
                                         "--link-mode", "copy", requirement], env=self.env,
                                        capture_output=True, text=True, timeout=120)
                self.assertEqual(result.returncode, 0, result.stderr)
                launcher = self.base / (spelling + " commands") / "graphvon-obtain"
                contents = launcher.read_text()
                selected = obtain._tool_python(tool / "graphvon", contents.encode())
                self.assertEqual(selected.parent, tool / "graphvon/bin")
                if hashed:
                    self.assertTrue(contents.startswith("#!/bin/sh\n'''exec' "), contents)
                help_result = subprocess.run([launcher, "--help"], env=self.env, cwd=self.base,
                                             capture_output=True, text=True, timeout=60)
                self.assertEqual(help_result.returncode, 0, help_result.stderr)
                self.assertIn("--starter", help_result.stdout)
                python3 = tool / "graphvon/bin/python3"
                alias = subprocess.run([python3, "-I", "-B", "-c", obtain._TOOL_CHECK,
                                        json.dumps([str(launcher)])], env=self.env, cwd=self.base,
                                       capture_output=True, text=True, timeout=60)
                self.assertEqual(alias.returncode, 0, alias.stderr)
                self.assertEqual(json.loads(alias.stdout)[:2], [str(python3), str(tool / "graphvon")])
                before = snapshot(self.base)
                repeated = subprocess.run([launcher, "--global-tool", "--stable", "0.1.0", "--record", trusted,
                                           "--offline", self.supply, "--coordinated"], env=self.env,
                                          cwd=self.base, capture_output=True, text=True, timeout=120)
                self.assertEqual(repeated.returncode, 0, repeated.stdout + repeated.stderr)
                self.assertEqual(json.loads(repeated.stdout.splitlines()[-1])["status"], "global tool current")
                self.assertEqual(snapshot(self.base), before)

    def test_installed_starter_retries_staged_inputs_and_repeats_without_source_or_writes(self):
        self.env.update(UV_TOOL_DIR=str(self.base / "tools"), UV_TOOL_BIN_DIR=str(self.base / "bin"))
        trusted = self.supply_release(self.stable)
        release = ("--stable", "0.1.0", "--record", trusted, "--offline", self.supply)
        self.call("--global-tool", *release, "--coordinated", reply="tool\n", root=self.base)
        launcher = self.base / "bin/graphvon-obtain"
        shutil.rmtree(self.entry.parents[2])

        def installed(*flags, reply="", status=0):
            result = subprocess.run([launcher, *flags], env=self.env, cwd=self.root, input=reply,
                                    capture_output=True, text=True, timeout=180)
            self.assertEqual(result.returncode, status, result.stdout + result.stderr)
            return result

        installed(*release, "--starter")
        self.assertFalse(self.storage.exists())
        initial = installed(*release, "--starter", "--apply", reply="apply\n", status=1)
        self.assertIn("graphvon pre-commit: blocked", initial.stderr)
        home, = self.storage.iterdir()
        selection = obtain.Selection.load(home / "selection.json", None)
        self.assertTrue(selection.templates and selection.skills)
        self.assertFalse(selection.codex)
        self.assertEqual(selection.handlers, dict.fromkeys(obtain.EVENTS))
        for name in (selection.method, *selection.templates.values(), *selection.skills.values()):
            self.assertTrue((self.root / name).is_file(), name)
        self.assertFalse((self.root / obtain.CODEX).exists())
        self.git(self.root, "add", "--", ".graphvon", ".agents")
        shutil.rmtree(self.supply)
        trusted.unlink()
        before = snapshot(self.base)
        repeated = installed("--stable", "0.1.0", "--apply")
        self.assertIn("graphvon pre-commit: passed", repeated.stderr)
        self.assertEqual(snapshot(self.base), before)
        installed("--stable", "0.1.0", "--git", "--apply", status=2)
        self.assertEqual(snapshot(self.base), before)
        message = self.base / "message"
        message.write_text("Use the full starter\n")
        self.assertIn("graphvon commit-msg: passed",
                      self.git(self.root, "hook", "run", "commit-msg", "--", str(message)).stderr)

    def test_global_tool_preserves_an_unowned_command(self):
        self.env.update(UV_TOOL_DIR=str(self.base / "tools"), UV_TOOL_BIN_DIR=str(self.base / "bin"))
        command = self.base / "bin/graphvon-obtain"
        command.parent.mkdir()
        command.write_text("#!/bin/sh\nexit 17\n")
        command.chmod(0o755)
        original = obtain.read(command)
        trusted = self.supply_release(self.stable)
        self.call("--global-tool", "--stable", "0.1.0", "--record", trusted, "--offline", self.supply,
                  "--coordinated", reply="tool\n", root=self.base, status=2)
        self.assertTrue(obtain.same_file(original, obtain.read(command)))

    def test_full_withdrawal_keeps_a_busy_previous_supply_then_finishes(self):
        original, target = self.switch_inputs()
        self.switch(*target)
        candidate = original.with_suffix(".versions") / target[1]
        command = [original / "venv/bin/python", "-I", "-B", "-c", "print('ready', flush=True); input()"]
        options = (*target, "--git", "--withdraw", "--coordinated")
        with subprocess.Popen(command, env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True) as consumer:
            self.assertEqual(consumer.stdout.readline(), "ready\n")
            refused = self.call(*options, reply="withdraw\n", status=2, repeat=True)
            self.assertIn("running consumer", refused.stderr)
            self.assertTrue(original.exists())
            self.assertFalse(candidate.exists())
            self.assertIsNotNone(obtain._Choice.load(original).retiring)
            consumer.communicate("\n", timeout=30)
        self.call(*options, reply="finish\n", repeat=True)
        self.assertFalse(original.exists())
        self.assertEqual(obtain._Choice.load(original).pins, {})

    def test_full_withdrawal_keeps_unknown_previous_contents_until_reconciled(self):
        original, target = self.switch_inputs()
        self.switch(*target)
        foreign = original / "foreign"
        foreign.write_text("Another owner's data\n")
        options = (*target, "--git", "--withdraw", "--coordinated")
        refused = self.call(*options, reply="withdraw\n", status=2, repeat=True)
        self.assertIn("unexpected private inventory", refused.stderr)
        self.assertEqual(foreign.read_text(), "Another owner's data\n")
        self.assertIsNotNone(obtain._Choice.load(original).retiring)
        foreign.unlink()
        self.call(*options, reply="finish\n", repeat=True)
        self.assertFalse(original.exists())

    def test_first_preview_keeps_a_preparation_with_a_late_process(self):
        consumer = None
        prepared = None

        def decline(prompt):
            nonlocal consumer, prepared
            prepared, = self.storage.iterdir()
            consumer = subprocess.Popen(
                [prepared / "venv/bin/python", "-I", "-B", "-c", "print('ready', flush=True); input()"],
                env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            self.assertEqual(consumer.stdout.readline(), "ready\n")
            return ""

        args = Namespace(preview=True, version="0.2.0", profile=None, record=self.metadata,
                         offline=self.supply, apply=True, git=True, coordinated=False)
        try:
            with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
                  patch("builtins.input", decline), redirect_stdout(io.StringIO()),
                  self.assertRaisesRegex(Refusal, "running consumer")):
                obtain._run(args)
            self.assertTrue((prepared / "venv/bin/python").is_file())
            self.assertFalse((prepared / "pin.json").exists())
            self.assertFalse((self.root / ".git/graphvon/adoption/profile.json").exists())
        finally:
            if consumer is not None:
                consumer.communicate("\n", timeout=30)

    def coordinated(self, decide):
        args = Namespace(preview=True, version="0.2.0", profile=None, record=None,
                         offline=None, apply=False, withdraw=True, coordinated=True)
        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch("builtins.input", decide), redirect_stdout(io.StringIO())):
            return obtain._run(args)

    def test_withdrawal_preview_and_repeated_reinstall_keep_handoff_and_notice(self):
        self.first("--apply")
        method = ".graphvon/method.toml"
        notice = ".graphvon/GRAPHVON-LICENSE"
        self.git(self.root, "add", "--", method, notice)
        preserved = {path: obtain.read(self.root / path) for path in (method, notice, ".git/index")}
        before = snapshot(self.base)
        preview = self.withdraw()
        self.assertIn('"removal_id"', preview.stdout)
        self.assertIn("hand off to project", preview.stdout)
        resources = json.loads(preview.stdout.splitlines()[0])
        self.assertEqual(resources["owner_uid"], os.geteuid())
        self.assertGreater(resources["resources"]["venv"]["bytes"], 0)
        self.withdraw("apply\n", status=1)
        self.assertEqual(snapshot(self.base), before)
        for cycle in range(2):
            if cycle:
                result = self.first("--apply", status=0)
                self.assertIn("graphvon pre-commit: passed", result.stderr)
            home, = self.storage.iterdir()
            result = self.withdraw("withdraw\n")
            self.assertIn('"status":"retired"', result.stdout)
            self.assertFalse(home.exists())
            self.assertEqual(list(self.storage.iterdir()), [])
            for name in ("hooks/pre-commit", "hooks/commit-msg", "graphvon/adoption/profile.json",
                         "graphvon/adoption/state.json"):
                self.assertFalse((self.root / ".git" / name).exists())
            for path, original in preserved.items():
                self.assertTrue(obtain.same_file(obtain.read(self.root / path), original))
            retired = snapshot(self.base)
            self.assertIn("nothing removed", self.withdraw("withdraw\n").stdout)
            self.assertEqual(snapshot(self.base), retired)

    def check_incomplete_removal_report(self, *, withdraw):
        inspect = obtain.Installation.inspect
        args = Namespace(preview=True, version="0.2.0", profile=None, record=self.metadata,
                         offline=None, apply=False, withdraw=withdraw, rebind=not withdraw, coordinated=True)
        before = snapshot(self.base)
        notice = obtain.read(self.root / obtain.NOTICE)

        def incomplete(installation, execution, operation, **options):
            process, plan = inspect(installation, execution, operation, **options)
            item = plan if key is None else plan["items"][key]
            if isinstance(change, str):
                del item[change]
            else:
                item.update(change)
            return process, plan

        for key, change in (
            (None, "removal_order"),
            ("license", "instance_sha256"),
            ("license", "target"),
            ("license", {"target": "../LICENSE"}),
            ("method", {"target": ".git/config"}),
            ("license", {"target": "docs/other.md"}),
            ("method", {"target": "docs/other.md"}),
            ("license", {"local": {**notice.identity(), "sha256": "0" * 64}}),
            ("license", {"instance_sha256": "0" * 64}),
            ("license", {"local": None, "instance_sha256": None}),
            ("method", {"instance_sha256": "0" * 64}),
        ):
            with (self.subTest(key=key, change=change, withdraw=withdraw),
                  patch.dict(os.environ, self.env, clear=True), chdir(self.root),
                  patch.object(obtain.Installation, "inspect", incomplete),
                  patch.object(obtain, "_confirm", return_value=False) as confirm,
                  redirect_stdout(io.StringIO())):
                with self.assertRaisesRegex(Refusal, r"removal report.*graphvon\.adopt plan"):
                    obtain._run(args)
                confirm.assert_not_called()
                self.assertEqual(snapshot(self.base), before)

    def test_manual_full_removal_requires_explicit_rebind_with_verified_inputs(self):
        self.first("--apply")
        home, = self.storage.iterdir()
        saved = snapshot(home)

        def adopt(operation, *extra):
            command = [home / "venv/bin/python", "-I", "-B", "-m", "graphvon.adopt", operation,
                       "--bundle", home / "bundle", "--profile", home / "selection.json", *extra]
            return json.loads(subprocess.check_output(command, cwd=self.root, env=self.env, timeout=120))

        self.check_incomplete_removal_report(withdraw=True)
        removal = adopt("plan")["removal_id"]
        self.assertEqual(adopt("remove", "--plan", removal, "--coordinated")["status"], "done")
        self.check_incomplete_removal_report(withdraw=False)
        self.assertFalse((self.root / ".graphvon/method.toml").exists())
        notice = self.root / ".graphvon/GRAPHVON-LICENSE"
        self.assertTrue(notice.is_file())
        before = snapshot(self.base)
        self.assertIn("--rebind", self.withdraw("withdraw\n", status=2).stderr)
        options = ("--preview", "0.2.0", "--git", "--rebind", "--coordinated")
        self.call(*options, reply="rebind\n", status=2, repeat=True)
        self.call(*options, "--record", self.metadata, reply="apply\n", status=1, repeat=True)
        self.assertEqual(snapshot(self.base), before)
        notice.rename(self.base / "notice")
        self.call(*options, "--record", self.metadata, reply="rebind\n", status=2, repeat=True)
        (self.base / "notice").rename(notice)
        # A separate user of the environment still holds rebind. The completed
        # plan child must not be mistaken for that independent consumer.
        with subprocess.Popen([home / "venv/bin/python", "-I", "-B", "-c",
                               "print('ready', flush=True); input()"], env=self.env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as consumer:
            self.assertEqual(consumer.stdout.readline(), "ready\n")
            result = self.call(*options, "--record", self.metadata, reply="rebind\n", status=2, repeat=True)
            self.assertIn("running consumer", result.stderr)
            self.assertEqual(snapshot(home), saved)
            self.assertFalse((self.root / ".git/graphvon/adoption/profile.json").exists())
            consumer.communicate("\n", timeout=30)
        result = self.call(*options, "--record", self.metadata, reply="rebind\n", status=1, repeat=True)
        self.assertIn("graphvon pre-commit: blocked", result.stderr)
        self.assertEqual(snapshot(home), saved)
        self.git(self.root, "add", "--", ".graphvon/method.toml", ".graphvon/GRAPHVON-LICENSE")
        self.assertIn("graphvon pre-commit: passed", self.git(self.root, "hook", "run", "pre-commit").stderr)

    def test_entry_lock_excludes_retirement_and_new_consumers_in_both_directions(self):
        self.first("--apply")
        before = snapshot(self.base)
        args = Namespace(preview=True, version="0.2.0", profile=None, record=None, offline=None, apply=True)
        dispatch = obtain._pre_commit

        def busy(descriptor):
            refusal = self.withdraw("withdraw\n", status=2)
            self.assertIn("Cannot lock", refusal.stderr)
            return dispatch(descriptor)

        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch.object(obtain, "_pre_commit", busy), redirect_stdout(io.StringIO()),
              redirect_stderr(io.StringIO()) as error):
            self.assertEqual(obtain._run(args), 1)
        self.assertIn("graphvon pre-commit: blocked", error.getvalue())

        def competing_use(prompt):
            result = self.call("--preview", "0.2.0", "--git", "--apply", repeat=True, status=2)
            self.assertIn("Cannot lock", result.stderr)
            return ""

        self.assertEqual(self.coordinated(competing_use), 1)
        self.assertEqual(snapshot(self.base), before)

    def test_retirement_refuses_extra_names_other_consumers_and_replaced_pin(self):
        self.first("--apply")
        home, = self.storage.iterdir()
        extra = home / "private"
        extra.write_text("keep")
        before = snapshot(self.base)
        self.withdraw("withdraw\n", status=2)
        self.assertEqual(snapshot(self.base), before)
        extra.unlink()
        consumer = self.root / ".git/hooks/pre-push"
        consumer.write_text(f'#!/bin/sh\nexec "{home}/venv/bin/python" -I -B -V\n')
        consumer.chmod(0o755)
        before = snapshot(self.base)
        self.assertIn("Another registration", self.withdraw("withdraw\n", status=2).stderr)
        self.assertEqual(snapshot(self.base), before)
        consumer.unlink()
        with patch.dict(self.env, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.hooksPath",
                        GIT_CONFIG_VALUE_0=str(self.root / ".git/hooks")):
            self.assertIn("configured hooks", self.withdraw("withdraw\n", status=2).stderr)
        pin = home / "pin.json"
        pin.rename(self.base / "old-pin")
        shutil.copy2(self.base / "old-pin", pin)
        before = snapshot(self.base)
        self.assertIn("instance", self.withdraw("withdraw\n", status=2).stderr)
        self.assertEqual(snapshot(self.base), before)

    def test_withdrawal_holds_linked_supply_and_replaced_checkout(self):
        self.first("--apply")
        home, = self.storage.iterdir()
        saved = snapshot(home)
        original = self.base / "original"
        self.root.rename(original)
        self.git(self.base, "init", "--quiet", "--template=", str(self.root))
        self.assertIn("nothing removed", self.withdraw("withdraw\n").stdout)
        self.assertEqual(snapshot(home), saved)
        self.root.rename(self.base / "replacement")
        original.rename(self.root)
        os.link(home / "bundle/LICENSE", self.base / "other-owner")
        before = snapshot(self.base)
        self.withdraw("withdraw\n", status=2)
        self.assertEqual(snapshot(self.base), before)

    def test_withdrawal_rechecks_project_and_private_inputs_before_removal(self):
        self.first("--apply")
        home, = self.storage.iterdir()
        project = snapshot(self.root)

        def add_foreign_file(prompt):
            (home / "extra").write_text("keep")
            return "withdraw"

        with self.assertRaisesRegex(Refusal, "inputs changed"):
            self.coordinated(add_foreign_file)
        self.assertEqual(snapshot(self.root), project)
        self.assertEqual((home / "extra").read_text(), "keep")
        (home / "extra").unlink()
        method = self.root / ".graphvon/method.toml"
        old = method.read_bytes()

        def edit_method(prompt):
            method.write_bytes(old + b"\n# local edit\n")
            return "withdraw"

        with self.assertRaisesRegex(Refusal, "Withdrawal incomplete"):
            self.coordinated(edit_method)
        self.assertEqual(method.read_bytes(), old + b"\n# local edit\n")
        self.assertTrue((home / "venv/bin/python").is_file())
        self.assertTrue((self.root / ".git/hooks/pre-commit").exists())
        self.assertFalse((home / "retirement.json").exists())

    def _t2_interrupt_retirement_record(self, *, published):
        """Stop at the parent receipt boundary after real coordinated removal."""
        self.first("--apply")
        home, = self.storage.iterdir()
        method = self.root / ".graphvon/method.toml"
        notice = self.root / obtain.NOTICE
        self.git(self.root, "add", "--", ".graphvon/method.toml", obtain.NOTICE)
        kept = (method, notice, self.root / ".git/index")
        original = {path: obtain.read(path) for path in kept}
        self.assertTrue(all(original.values()))
        local = self.root / ".git/graphvon/adoption"
        detached = (local / "state.json", local / "profile.json",
                    self.root / ".git/hooks/pre-commit", self.root / ".git/hooks/commit-msg")
        self.assertTrue(all(path.is_file() for path in detached))
        pin = obtain._record(home, "pin.json")
        selection = (home / "selection.json").read_bytes()
        supply = snapshot(home)
        receipt = home / "retirement.json"
        self.assertFalse(os.path.lexists(receipt))
        self.assertIn("instance", pin)
        self.assertTrue({"pin.json", "selection.json", "bundle", "venv"} <= supply.keys())
        real_save = obtain._save_record
        real_run = subprocess.run
        removals = []
        boundaries = []

        class LostReply(Exception):
            pass

        def observe_run(*args, **kwargs):
            command = args[0] if args else kwargs["args"]
            remove = list(command[3:6]) == ["-m", "graphvon.adopt", "remove"]
            if remove:
                self.assertFalse(removals, "The original release was asked to remove twice")
            result = real_run(*args, **kwargs)
            if remove:
                self.assertEqual(result.returncode, 0, result.stderr)
                report = json.loads(result.stdout)
                self.assertEqual(report["status"], "done")
                self.assertFalse(report["blocked"])
                self.assertFalse(report["unmapped"])
                self.assertEqual(report["results"]["method"], "hand off to project")
                self.assertEqual(report["results"]["license"], "retain Graphvon notice")
                removals.append(command[command.index("--plan") + 1])
            return result

        def interrupt(directory, descriptor, name, data):
            if name != "retirement.json":
                return real_save(directory, descriptor, name, data)
            self.assertEqual(directory, home)
            self.assertEqual(removals, [data["removal_id"]])
            self.assertEqual(data["release"], pin["release"])
            self.assertEqual(data["selection"], obtain.digest(selection))
            self.assertEqual(data["notice"], obtain.stamp(original[notice]))
            self.assertEqual(data["entries"], obtain._inventory(descriptor, withdrawing=True))
            self.assertEqual(snapshot(home), supply)
            self.assertFalse(any(os.path.lexists(path) for path in detached))
            if published:
                saved = real_save(directory, descriptor, name, data)
                self.assertEqual(saved, obtain._record(home, name))
            boundaries.append(name)
            raise LostReply()

        # Keep observing direct child launches during the in-process retry.
        monitor = patch.object(subprocess, "run", observe_run)
        monitor.start()
        self.addCleanup(monitor.stop)
        with patch.object(obtain, "_save_record", interrupt), self.assertRaises(LostReply):
            self.coordinated(lambda prompt: "withdraw")
        self.assertEqual(boundaries, ["retirement.json"])
        self.assertEqual(len(removals), 1)
        self.assertEqual(os.path.lexists(receipt), published)
        self.assertEqual(receipt.is_file(), published)
        self.assertNotIn(obtain.RETIREMENT, os.listxattr(home))
        self.assertIsNone(obtain._Choice.load(home).retiring)
        self.assertEqual(obtain._record(home, "pin.json"), pin)
        for path, prior in original.items():
            self.assertTrue(obtain.same_file(obtain.read(path), prior))
        self.assertFalse(any(os.path.lexists(path) for path in detached))
        return home, removals

    def test_t2_withdrawal_lost_before_retirement_record_keeps_supply(self):
        home, removals = self._t2_interrupt_retirement_record(published=False)
        before = snapshot(self.base)
        refusal = self.withdraw("finish\n", status=2)
        response = json.loads(refusal.stderr)
        self.assertEqual(response["status"], "retirement or reuse unconfirmed")
        self.assertIn("Incomplete adoption", response["reason"])
        self.assertTrue(response["next"])
        self.assertEqual(snapshot(self.base), before)
        with self.assertRaisesRegex(Refusal, "Incomplete adoption"):
            self.coordinated(lambda prompt: self.fail("No retirement evidence to approve"))
        self.assertEqual(len(removals), 1)
        self.assertEqual(snapshot(self.base), before)
        self.assertNotIn(obtain.RETIREMENT, os.listxattr(home))
        self.assertEqual({p.name for p in home.iterdir()},
                         {"pin.json", "selection.json", "bundle", "venv"})

    def test_t2_withdrawal_lost_after_retirement_record_finishes_only_cleanup(self):
        home, removals = self._t2_interrupt_retirement_record(published=True)
        before = snapshot(self.base)
        preview = self.withdraw()
        row = json.loads(preview.stdout.splitlines()[0])
        self.assertEqual(row["status"], "interrupted retirement")
        self.assertEqual(row["removal_id"], removals[0])
        self.assertEqual(snapshot(self.base), before)
        self.withdraw("withdraw\n", status=1)
        self.assertEqual(snapshot(self.base), before)
        project = snapshot(self.root)
        decisions = []

        def finish(prompt):
            decisions.append(prompt)
            return "finish"

        with patch.object(obtain, "_save_record",
                          side_effect=AssertionError("Cannot recreate the original retirement receipt")):
            self.assertEqual(self.coordinated(finish), 0)
        self.assertEqual(len(decisions), 1)
        self.assertEqual(len(removals), 1)
        self.assertFalse(os.path.lexists(home))
        self.assertEqual(list(self.storage.iterdir()), [])
        self.assertEqual(snapshot(self.root), project)

    def test_t2_identical_retirement_record_copy_cannot_authorize_cleanup(self):
        home, removals = self._t2_interrupt_retirement_record(published=True)
        receipt = home / "retirement.json"
        saved = receipt.read_bytes()
        inode = receipt.stat().st_ino
        replacement = self.base / "replacement-receipt"
        shutil.copy2(receipt, replacement)
        replacement.replace(receipt)
        self.assertEqual(receipt.read_bytes(), saved)
        self.assertNotEqual(receipt.stat().st_ino, inode)
        before = snapshot(self.base)
        refused = self.withdraw("finish\n", status=2)
        self.assertIn("Changed retirement.json instance", json.loads(refused.stderr)["reason"])
        self.assertEqual(snapshot(self.base), before)
        with self.assertRaisesRegex(Refusal, "Changed retirement.json instance"):
            self.coordinated(lambda prompt: self.fail("A different receipt must not reach approval"))
        self.assertEqual(len(removals), 1)
        self.assertEqual(snapshot(self.base), before)
        self.assertNotIn(obtain.RETIREMENT, os.listxattr(home))

    def test_interrupted_release_checks_survivors_before_explicit_finish(self):
        self.first("--apply")
        home, = self.storage.iterdir()
        unlink = os.unlink

        def fail_pin(name, *args, **kwargs):
            if name == "pin.json":
                raise PermissionError("private pin busy")
            return unlink(name, *args, **kwargs)

        with patch.object(os, "unlink", fail_pin), self.assertRaises(PermissionError):
            self.coordinated(lambda prompt: "withdraw")
        self.assertEqual({p.name for p in home.iterdir()}, {"pin.json", "retirement.json"})
        self.assertIn("--withdraw", self.compare("--stable", status=2)["reason"])
        self.assertTrue((self.root / ".graphvon/GRAPHVON-LICENSE").is_file())
        extra = home / "selection.json"
        extra.write_text("new owner")
        before = snapshot(self.base)
        self.withdraw("finish\n", status=2)
        self.assertEqual(snapshot(self.base), before)
        extra.unlink()
        self.withdraw("withdraw\n", status=1)
        self.assertTrue((home / "pin.json").is_file())
        self.assertIn('"status":"retired"', self.withdraw("finish\n").stdout)
        self.assertFalse(home.exists())

    def test_last_rmdir_failure_retries_only_the_proven_empty_directory(self):
        self.first("--apply")
        home, = self.storage.iterdir()
        with (patch.object(Path, "rmdir", side_effect=PermissionError("directory busy")) as remove,
              self.assertRaises(PermissionError)):
            self.coordinated(lambda prompt: "withdraw")
        remove.assert_called_once()
        self.assertEqual(list(home.iterdir()), [])
        proof = os.getxattr(home, obtain.RETIREMENT)
        self.assertIn("--withdraw", self.compare("--stable", status=2)["reason"])
        self.assertEqual(os.getxattr(home, obtain.RETIREMENT), proof)
        original = self.base / "original"
        home.rename(original)
        home.mkdir(mode=0o700)
        self.withdraw("finish\n", status=2)
        self.assertTrue(home.is_dir())
        os.setxattr(home, obtain.RETIREMENT, proof, os.XATTR_CREATE)
        self.withdraw("finish\n", status=2)
        self.assertEqual(os.getxattr(home, obtain.RETIREMENT), proof)
        home.rename(self.base / "replacement")
        original.rename(home)
        extra = home / "another-owner"
        extra.write_text("keep")
        self.withdraw("finish\n", status=2)
        self.assertEqual(extra.read_text(), "keep")
        extra.unlink()
        self.assertIn("interrupted retirement", self.withdraw().stdout)
        self.withdraw("withdraw\n", status=1)
        self.assertEqual(os.getxattr(home, obtain.RETIREMENT), proof)
        self.assertIn('"status":"retired"', self.withdraw("finish\n").stdout)
        self.assertFalse(home.exists())
        self.first(status=0)

    def test_no_directory_birth_survives_interruption_after_first_child_unlink(self):
        self.first("--apply")
        home, = self.storage.iterdir()
        birth, unlink = obtain._birth, os.unlink

        def no_directory_birth(fd, info):
            return None if stat.S_ISDIR(info.st_mode) else birth(fd, info)

        def interrupt(name, *, dir_fd):
            unlink(name, dir_fd=dir_fd)
            if not os.path.samestat(os.fstat(dir_fd), home.lstat()):
                raise KeyboardInterrupt

        with patch.object(obtain, "_birth", no_directory_birth):
            with patch.object(os, "unlink", interrupt), self.assertRaises(KeyboardInterrupt):
                self.coordinated(lambda prompt: "withdraw")
            self.assertTrue((home / "retirement.json").is_file())
            self.assertFalse((self.root / ".git/hooks/pre-commit").exists())
            self.assertEqual(self.coordinated(lambda prompt: "finish"), 0)
        self.assertFalse(home.exists())
        self.assertTrue((self.root / ".graphvon/GRAPHVON-LICENSE").is_file())

    def test_unsupported_directory_attributes_hold_before_withdrawal(self):
        self.first("--apply")
        before = snapshot(self.base)
        unsupported = OSError(errno.ENOTSUP, "unsupported")
        with (patch.object(os, "getxattr", side_effect=unsupported),
              self.assertRaisesRegex(Refusal, "Keep the installation")):
            self.coordinated(lambda prompt: self.fail("unexpected approval prompt"))
        self.assertEqual(snapshot(self.base), before)

    def test_public_record_and_asset_selection_with_offline_transport(self):
        metadata, _, data = self.preview
        checksum = build.checksum_bytes(Path(metadata["assets"][0]["name"]), build.sha256(data))
        args = Namespace(preview=True, version="0.2.0", profile=None, record=None, offline=None, apply=False)
        before = snapshot(self.root)
        local_install = obtain._install

        def install_offline(home, bundle, offline, cache, pending, complete):
            self.assertIsNone(offline)
            local_install(home, bundle, self.supply, cache, pending, complete)

        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch.object(obtain, "_github", side_effect=[json.dumps(metadata).encode(), checksum, data]) as api,
              patch.object(obtain, "_install", side_effect=install_offline) as install,
              redirect_stdout(io.StringIO()) as output):
            self.assertEqual(obtain._run(args), 0)
        self.assertEqual([item.args[0] for item in api.call_args_list],
                         ["/tags/v0.2.0", "/assets/2", "/assets/1"])
        install.assert_called_once()
        self.assertIn('"plan_id"', output.getvalue())
        self.assertEqual(before, snapshot(self.root))
        self.assertFalse(self.storage.exists())

    def test_offline_cache_permission_and_explicit_local_supply(self):
        before = snapshot(self.root)
        # Exercise both recipient configurations. With no wheel the first
        # preview requires a warm index cache. With one it must work cold.
        wheels = list(self.supply.glob("*.whl"))
        if wheels:
            self.env["UV_NO_INDEX"] = "1"
        self.first(status=0)
        incomplete = self.base / "without-wheels"
        incomplete.mkdir()
        for asset in self.supply.glob("graphvon-*.tar*"):
            shutil.copyfile(asset, incomplete / asset.name)
        self.env["UV_NO_INDEX"] = "1"
        options = ("--preview", "0.2.0", "--git", "--record", self.metadata, "--offline", incomplete)
        refused = self.call(*options, "--apply", reply="apply\n", status=2)
        self.assertNotIn("Type apply", refused.stdout)
        self.assertFalse(self.storage.exists())
        if wheels:
            self.env["UV_FIND_LINKS"] = str(self.supply)
            self.call(*options)
        self.assertEqual(snapshot(self.root), before)

    def test_unsafe_cache_and_project_scratch_leave_checkout_unchanged(self):
        alias = self.base / "alias"
        alias.symlink_to(self.root)
        before = snapshot(self.root)
        for cache in [self.root / "cache", self.root / ".git/cache", alias / "cache",
                      self.storage / "cache", Path("relative")]:
            with self.subTest(cache=cache), patch.dict(self.env, UV_CACHE_DIR=str(cache)):
                refused = self.first("--apply", status=2)
                self.assertNotIn("Preparing", refused.stdout)
        with patch.dict(self.env, XDG_CACHE_HOME=str(self.root)):
            del self.env["UV_CACHE_DIR"]
            self.first("--apply", status=2)
        with patch.dict(self.env, TMPDIR=str(self.root), TEMP=str(self.root), TMP=str(self.root)):
            self.first("--apply", reply="\n")
        self.assertEqual(before, snapshot(self.root))
        self.assertFalse(self.storage.exists())

    def test_refuse_corruption_before_install_and_preserve_checkout(self):
        before = snapshot(self.root)
        archive = self.supply / "graphvon-0.2.0.tar"
        archive.write_bytes(b"changed")
        result = self.first("--apply", status=2)
        self.assertIn("Archive SHA-256 mismatch", result.stderr)
        checksum = archive.with_suffix(".tar.sha256")
        checksum.write_bytes(build.checksum_bytes(archive, build.sha256(archive.read_bytes())))
        self.assertIn("Companion checksum", self.first("--apply", status=2).stderr)
        self.assertFalse(self.storage.exists())
        self.assertEqual(before, snapshot(self.root))

    def test_cross_check_manifest_inventory_wheel_and_notices(self):
        metadata, files, data = self.preview
        selected = obtain.Release.select(metadata, "0.2.0", True)
        original = json.loads(files["manifest.json"])
        for change in [{"revision": "b" * 40}, {"version": "0.1.0"}, {"requires_python": ">=4"},
                       {"dependencies": []}, {"notices": {}}, {"files": original["files"][1:]}]:
            changed = build.pack(files | {"manifest.json": json.dumps(original | change).encode()})
            release = replace(selected, archive_sha256=build.sha256(changed))
            with (self.subTest(change=next(iter(change))), tempfile.TemporaryDirectory() as folder,
                  self.assertRaises(Refusal)):
                release.unpack(changed, Path(folder).resolve())
        with self.assertRaisesRegex(Refusal, "Wheel SHA-256"):
            replace(selected, wheel_sha256="0" * 64).unpack(data, self.base / "wrong wheel")
        escaped = build.pack(files | {"../outside": b"wrong"})
        with self.assertRaises(Refusal):
            replace(selected, archive_sha256=build.sha256(escaped)).unpack(escaped, self.base / "escape")
        self.assertFalse((self.base / "outside").exists())

    def test_decline_and_changed_inputs_discard_only_new_preparations(self):
        before = snapshot(self.root)
        result = self.first("--apply", reply="\n")
        self.assertLess(result.stdout.index('"plan_id"'), result.stdout.index("Type apply"))
        self.assertFalse(self.storage.exists())
        args = Namespace(preview=True, version="0.2.0", profile=None, record=self.metadata,
                         offline=self.supply, apply=True, git=True)

        def change_record(prompt):
            self.metadata.write_text("{}")
            return "apply"

        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch("builtins.input", change_record), redirect_stdout(io.StringIO()),
              self.assertRaisesRegex(Refusal, "Inputs changed")):
            obtain._run(args)
        self.assertEqual(before, snapshot(self.root))
        self.assertFalse(self.storage.exists())

    def pending(self, decide, reason, profile=None):
        args = Namespace(preview=True, version="0.2.0", profile=profile, record=self.metadata,
                         offline=self.supply, apply=True, git=profile is None)
        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch("builtins.input", decide), redirect_stdout(io.StringIO()),
              self.assertRaisesRegex(Refusal, reason)):
            obtain._run(args)

    def test_profile_and_method_changes_invalidate_the_displayed_plan(self):
        profile = self.base / "profile.json"
        profile.write_text(json.dumps(obtain.GIT_ONLY))
        before = snapshot(self.root)

        def change_profile(prompt):
            profile.write_text(json.dumps(obtain.GIT_ONLY | {"method": "practice.toml"}))
            return "apply"

        self.pending(change_profile, "Inputs changed", profile)
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse(self.storage.exists())

        # Changing a project input leaves the selection and installation intact.
        # Only a new plan from the selected release can confirm the current ID.
        method = self.root / "practice.toml"
        method.write_bytes((ROOT / "docs/method/base.toml").read_bytes())
        after_edit = {}

        def change_method(prompt):
            method.write_bytes(method.read_bytes() + b"\n# Local decision\n")
            after_edit.update(snapshot(self.root))
            return "apply"

        self.pending(change_method, "plan changed", profile)
        self.assertEqual(snapshot(self.root), after_edit)
        self.assertFalse(self.storage.exists())

    def test_replaced_or_missing_preparation_cannot_be_bound_or_deleted(self):
        before = snapshot(self.root)
        for case in ("removed", "identical", "other", "nested"):
            saved = self.base / case

            def replace_storage(prompt):
                home, = self.storage.iterdir()
                if case == "nested":
                    (home / "venv/unrelated").write_text("preserve")
                else:
                    home.rename(saved)
                    if case == "identical":
                        shutil.copytree(saved, home, symlinks=True)
                    elif case == "other":
                        home.mkdir(mode=0o700)
                        (home / "unrelated").write_text("preserve")
                return "" if case == "other" else "apply"

            with self.subTest(case=case):
                self.pending(replace_storage, "Private preparation changed")
                self.assertEqual(snapshot(self.root), before)
                if case != "nested":
                    self.assertTrue((saved / "venv/bin/python").is_file())
                if case != "removed":
                    retained, = self.storage.iterdir()
                    self.assertFalse((retained / "pin.json").exists())
                    if case == "identical":
                        self.assertTrue((retained / "venv/bin/python").is_file())
                    else:
                        item, = retained.rglob("unrelated")
                        self.assertEqual(item.read_text(), "preserve")
                    retained.rename(self.base / ("retained-" + case))

    def test_reinitialized_git_directory_invalidates_pending_approval(self):
        def reinitialize(prompt):
            (self.root / ".git").rename(self.base / "previous")
            self.git(self.base, "init", "--quiet", "--template=", str(self.root))
            return "apply"

        self.pending(reinitialize, "Git directory changed")
        self.assertFalse((self.root / ".graphvon").exists())
        self.assertFalse((self.root / ".git/graphvon").exists())
        self.assertFalse(self.storage.exists())

    def test_reinitialized_checkout_keeps_a_late_preparation_consumer(self):
        prepared = None

        def reinitialize(prompt):
            nonlocal prepared
            prepared, = self.storage.iterdir()
            (self.root / ".git").rename(self.base / "previous")
            self.git(self.base, "init", "--quiet", "--template=", str(self.root))
            hooks = self.root / ".git/hooks"
            hooks.mkdir()
            handler = hooks / "pre-push"
            handler.write_text(f'#!/bin/sh\nexec "{prepared}/venv/bin/python" -I -B -V\n')
            handler.chmod(0o755)
            return "apply"

        self.pending(reinitialize, "Another registration")
        self.assertTrue((prepared / "venv/bin/python").is_file())
        self.assertFalse((prepared / "pin.json").exists())
        self.assertFalse((self.root / ".graphvon").exists())

    def test_declined_preparation_keeps_a_new_worktree_registration(self):
        self.git(self.root, "commit", "--allow-empty", "-m", "Create the project")
        prepared = None

        def register(prompt):
            nonlocal prepared
            prepared, = self.storage.iterdir()
            other = self.base / "late-worktree"
            self.git(self.root, "worktree", "add", "--detach", str(other))
            client = other / obtain.CODEX
            client.parent.mkdir()
            client.write_text(json.dumps({"command": str(prepared / "venv/bin/python")}))
            return ""

        self.pending(register, "Another registration")
        self.assertTrue((prepared / "venv/bin/python").is_file())
        self.assertFalse((prepared / "pin.json").exists())
        self.assertFalse((self.root / ".graphvon").exists())

    def test_reused_path_gets_independent_pin_without_disturbing_previous_consumer(self):
        self.first("--apply")
        self.git(self.root, "add", "--", ".graphvon")
        original, = self.storage.iterdir()
        before = snapshot(original)
        moved = self.base / "moved"
        self.root.rename(moved)
        old = snapshot(moved)
        self.git(self.base, "init", "--quiet", "--template=", str(self.root))
        trusted = self.supply_release(self.stable)
        result = self.call("--stable", "--git", "--apply", "--offline", self.supply,
                           "--record", trusted, reply="apply\n", status=1)
        self.assertIn("graphvon pre-commit: blocked", result.stderr)
        second, = set(self.storage.iterdir()) - {original}
        for event in ("pre-commit", "commit-msg"):
            self.assertIn(str(second / "venv/bin/python"), (self.root / ".git/hooks" / event).read_text())
        self.assertEqual(old, snapshot(moved))
        self.assertEqual(before, snapshot(original))
        self.root.rename(self.base / "second")
        moved.rename(self.root)
        repeat = self.call("--preview", "0.2.0", "--git", "--apply", repeat=True)
        self.assertEqual(json.loads(repeat.stdout.splitlines()[0])["python"], str(original / "venv/bin/python"))

    def test_missing_recovery_record_never_prompts_for_fresh_apply(self):
        self.first("--apply")
        journal = self.root / ".git/graphvon/adoption/state.json"
        journal.rename(self.base / "saved")
        before = snapshot(self.base)
        self.assertIn("Incomplete adoption", self.compare("--stable", status=2)["reason"])
        result = self.call("--preview", "0.2.0", "--git", "--apply", reply="apply\n", status=2, repeat=True)
        self.assertIn("Incomplete adoption", result.stderr)
        self.assertNotIn("Type apply", result.stdout)
        self.assertEqual(snapshot(self.base), before)
        (self.base / "saved").rename(journal)
        self.git(self.root, "add", "--", ".graphvon")
        before = snapshot(self.base)
        repaired = self.call("--preview", "0.2.0", "--apply", repeat=True)
        self.assertIn("graphvon pre-commit: passed", repaired.stderr)
        self.assertEqual(snapshot(self.base), before)

    def test_existing_hook_is_preserved(self):
        hooks = self.root / ".git/hooks"
        hooks.mkdir(exist_ok=True)
        handler = hooks / "commit-msg"
        handler.write_text("#!/bin/sh\nexit 1\n")
        handler.chmod(0o755)
        before = snapshot(self.root)
        result = self.first("--apply", status=2)
        self.assertIn("Occupied Git slot", result.stdout)
        self.assertNotIn("Type apply", result.stdout)
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse(self.storage.exists())

    def test_uncertain_apply_retains_paths_for_recovery(self):
        args = Namespace(preview=True, version="0.2.0", profile=None, record=self.metadata,
                         offline=self.supply, apply=True, git=True)
        original = obtain.Installation.adopt

        def interrupt(installed, *args):
            report, _ = original(installed, *args)
            self.assertEqual(report["status"], "done")
            raise KeyboardInterrupt

        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch("builtins.input", return_value="apply"), redirect_stdout(io.StringIO()),
              patch.object(obtain.Installation, "adopt", interrupt), self.assertRaises(KeyboardInterrupt)):
            obtain._run(args)
        retained, = self.storage.iterdir()
        python = retained / "venv/bin/python"
        self.assertTrue(python.is_file())
        self.assertTrue((retained / "pin.json").is_file())
        self.assertIn(str(python), (self.root / ".git/hooks/pre-commit").read_text())
        self.git(self.root, "add", "--", ".graphvon")
        before = snapshot(self.root)
        self.call("--preview", "0.2.0", "--git", "--apply", repeat=True)
        self.assertEqual(snapshot(self.root), before)

    def test_drift_is_refused_before_loading_selected_code(self):
        self.first("--apply")
        home, = self.storage.iterdir()
        module, = (home / "venv/lib").glob("python*/site-packages/graphvon/git_docs.py")
        module.write_text("raise RuntimeError('unexpected import')\n")
        before = snapshot(self.root)
        self.assertIn("retained installation changed", self.compare("--stable", status=2)["reason"])
        result = self.call("--preview", "0.2.0", "--git", "--apply", status=2, repeat=True)
        self.assertIn("retained installation changed", result.stderr)
        self.assertNotIn("unexpected import", result.stderr)
        self.assertEqual(snapshot(self.root), before)

    def test_one_selected_interpreter_per_entry_and_direct_retry_after_review(self):
        args = Namespace(preview=True, version="0.2.0", profile=None, record=self.metadata,
                         offline=self.supply, apply=True, git=True)

        def run_entry(status, decision):
            with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
                  patch("builtins.input", return_value="apply") as approve,
                  patch.object(subprocess, "Popen", wraps=subprocess.Popen) as starts,
                  redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as error):
                self.assertEqual(obtain._run(args), status)
            home, = self.storage.iterdir()
            commands = [call.args[0] for call in starts.call_args_list]
            if args.record is None:
                self.assertFalse(any(cmd[0] == "gh" for cmd in commands))
            selected = [cmd for cmd in commands if Path(cmd[0]) == home / "venv/bin/python"]
            self.assertEqual(len(selected), 1)
            self.assertEqual(selected[0][1:3], ["-I", "-B"])
            self.assertEqual(commands.count(["git", "--no-optional-locks", "hook", "run", "pre-commit"]), 1)
            self.assertIn("graphvon pre-commit: " + decision, error.getvalue())
            return approve

        run_entry(1, "blocked").assert_called_once()
        self.assertEqual(self.git(self.root, "ls-files").stdout, "")
        method = ".graphvon/method.toml"
        notice = ".graphvon/GRAPHVON-LICENSE"
        reviewed = (self.root / method).read_bytes()
        self.git(self.root, "add", "--", method, notice)
        self.assertEqual(set(self.git(self.root, "ls-files").stdout.splitlines()), {method, notice})
        self.env.update(PATH=str(self.no_tools), UV_CACHE_DIR=str(self.base / "absent"))
        hook = ("hook", "run", "pre-commit")
        self.assertIn("graphvon pre-commit: passed", self.git(self.root, *hook).stderr)
        self.git(self.root, "rm", "--cached", "--", method)
        blocked = self.git(self.root, *hook, status=1)
        self.assertIn("graphvon pre-commit: blocked", blocked.stderr)
        self.assertIn("Missing from the staged tree", blocked.stderr)
        self.assertEqual((self.root / method).read_bytes(), reviewed)
        self.git(self.root, "add", "--", method)
        args.record = args.offline = None
        before = snapshot(self.base)
        run_entry(0, "passed").assert_not_called()
        self.assertEqual(snapshot(self.base), before)

    def test_two_pins_actual_dispatch_and_repeat_after_cache_loss(self):
        shadow = self.root / "graphvon"
        shadow.mkdir()
        (shadow / "__init__.py").write_text("raise RuntimeError('wrong package')\n")
        result = self.first("--apply")
        self.assertIn("graphvon pre-commit: blocked", result.stderr)
        self.assertIn("Missing from the staged tree", result.stderr)
        self.assertIn("git hook run pre-commit", result.stderr)
        self.assertIn('"status":"prepared"', result.stdout)
        self.assertFalse((self.root / "wrong").exists())
        self.assertFalse((self.root / ".codex").exists())
        self.assertEqual(self.git(self.root, "ls-files").stdout, "")
        self.git(self.root, "add", "--", ".graphvon/method.toml", ".graphvon/GRAPHVON-LICENSE")
        other = self.base / "second"
        self.git(self.base, "init", "--quiet", "--template=", str(other))
        method = other / "practice.toml"
        method.write_bytes((ROOT / "docs/method/base.toml").read_bytes())
        self.git(other, "add", "--", method.name)
        self.git(other, "commit", "-m", "Keep the project method")
        profile = self.base / "selection.json"
        profile.write_text(json.dumps(obtain.GIT_ONLY | {"method": method.name}))
        trusted = self.supply_release(self.stable)
        self.call("--stable", "--profile", profile, "--apply", "--offline", self.supply,
                  "--record", trusted, root=other, reply="apply\n")
        self.assertEqual(method.read_bytes(), (ROOT / "docs/method/base.toml").read_bytes())
        self.assertFalse((other / ".graphvon/method.toml").exists())

        target = ("--stable", "0.1.0", "--record", trusted)
        first = self.compare(*target)
        second = self.compare(*target, root=other)
        self.assertEqual(first["retained"], asdict(obtain.Release.select(self.preview[0], "0.2.0", True)))
        self.assertEqual(second["retained"], asdict(obtain.Release.select(self.stable[0], "0.1.0", False)))
        self.assertEqual(first["target"], second["retained"])
        self.assertEqual(second["target"], first["target"])
        self.assertEqual((first["status"], first["direction"], first["identical"]),
                         ("channel change", "older", False))
        self.assertEqual((second["status"], second["identical"]), ("current", True))
        self.assertEqual(self.compare("--stable", "--record", trusted, "--profile", profile, root=other), second)
        mismatch = self.compare(*target, "--git", root=other, status=2)
        self.assertIn("Different project selection", mismatch["reason"])
        mismatch = self.compare(*target, "--profile", profile, status=2)
        self.assertIn("Different project selection", mismatch["reason"])
        self.assertEqual(self.compare("--stable", "--record", self.metadata, status=2)["status"], "unavailable")
        self.assertEqual(self.compare("--stable", status=2)["status"], "unavailable")

        # Only the disposable inputs go away. Never clear an operator's uv cache.
        shutil.rmtree(self.supply)
        if self.cache == self.base / "cache":
            shutil.rmtree(self.cache, ignore_errors=True)
        trusted.unlink()
        self.metadata.unlink()
        before = snapshot(self.base)
        for request in (["--stable"], ["--preview", "0.1.0"]):
            refusal = self.call(*request, "--git", "--apply", status=2, repeat=True)
            self.assertIn("Different release", refusal.stderr)
        expected = [(self.root, "0.2.0", ["--preview", "0.2.0", "--git"]),
                    (other, "0.1.0", ["--stable", "--profile", profile])]
        interpreters = {}
        for root, version, arguments in expected:
            result = self.call(*arguments, "--apply", root=root, repeat=True)
            self.assertNotIn("Type apply", result.stdout)
            self.assertIn("graphvon pre-commit: passed", result.stderr)
            evidence = json.loads(result.stdout.splitlines()[0])
            self.assertEqual(evidence["release"]["version"], version)
            python = Path(evidence["python"])
            interpreters[root] = python
            self.assertTrue(Path(evidence["module"]).is_relative_to(python.parents[1]))
            for event in ("pre-commit", "commit-msg"):
                self.assertIn(str(python), (root / ".git/hooks" / event).read_text())
        self.assertEqual(len(set(interpreters.values())), 2)
        self.assertEqual(snapshot(self.base), before)

        for root, _, _ in expected:
            bad = self.git(root, "commit", "--allow-empty", "-m", "", status=1)
            self.assertIn("graphvon commit-msg: blocked", bad.stderr)
            self.assertIn("Missing commit subject", bad.stderr)
            good = self.git(root, "commit", "--allow-empty", "-m", "Exercise the selected method")
            for event in ("pre-commit", "commit-msg"):
                self.assertIn(f"graphvon {event}: passed", good.stderr)

        second = interpreters[other].parents[2]
        retained = snapshot(second), snapshot(other)
        self.withdraw("withdraw\n")
        self.assertEqual(list(self.storage.iterdir()), [second])
        self.assertEqual((snapshot(second), snapshot(other)), retained)
        result = self.call("--stable", "--profile", profile, "--apply", root=other, repeat=True)
        self.assertIn("graphvon pre-commit: passed", result.stderr)


class LocalWithdrawalReceiptTests(unittest.TestCase):
    """Offline first installation, supplied local pair, candidate stable 0.6.1 only."""

    setUp = ObtainTests.setUp
    supply_release = ObtainTests.supply_release
    git = ObtainTests.git
    call = ObtainTests.call
    command_timeout = 300
    request = ("--stable", "0.6.1", "--git", "--withdraw")

    @classmethod
    def setUpClass(cls):
        # The inherited setup puts self.preview in the offline supply.
        cls.preview = fixture("0.6.1", False)
        cls.cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()

    def install_pair(self, root):
        old = set(self.storage.iterdir()) if self.storage.exists() else set()
        self.call("--stable", "0.6.1", "--git", "--record", self.metadata,
                  "--offline", self.supply, "--apply", root=root, reply="apply\n", status=1)
        home, = set(self.storage.iterdir()) - old
        self.git(root, "add", "--", ".graphvon/method.toml", obtain.NOTICE)
        self.assertEqual(obtain._record(home, "pin.json")["release"]["version"], "0.6.1")
        for event in obtain.EVENTS:
            self.assertIn(str(home / "venv/bin/python"), (root / ".git/hooks" / event).read_text())
        return home

    def neighbor(self):
        peer = self.base / "neighbor"
        self.git(self.base, "init", "--quiet", "--template=", str(peer))
        return peer, self.install_pair(peer)

    def coordinated(self, root, decide, *, allow_remove=False):
        args = Namespace(preview=False, version="0.6.1", git=True, profile=None, record=None,
                         offline=None, apply=False, withdraw=True, coordinated=True,
                         codex_settings=None, shared_python=None, shared_owner=False)
        spawn = subprocess.Popen

        def watch(command, *pos, **kwargs):
            if (list(command[3:6]) == ["-m", "graphvon.adopt", "remove"]
                    or (len(command) > 7 and command[3] == "-c" and command[7] == "remove")):
                self.assertTrue(allow_remove, "The original removal must not be dispatched again")
            return spawn(command, *pos, **kwargs)

        output = io.StringIO()
        with (patch.dict(os.environ, self.env, clear=True), chdir(root),
              patch("builtins.input", decide), patch.object(subprocess, "Popen", watch),
              redirect_stdout(output)):
            status = obtain._run(args)
        return status, output.getvalue()

    def interrupt(self, root, home, phase):
        # Instrument only the disposable installed child. Keep its actual validation,
        # plan, filesystem operation and receipt writer. Never synthesize success.
        trace = self.base / (home.name + "-" + phase + ".jsonl")
        probe = f"""
import sys
if sys.argv[3] == 'remove':
    import os, json
    from graphvon import adopt as _adopt, obtain as _obtain
    _phase = {phase!r}
    def _trace(*fields):
        with open({str(trace)!r}, 'a', encoding='utf-8') as stream:
            print(json.dumps(fields), file=stream)
    _trace('reader', sys.executable, _obtain.__file__)
    _original = _obtain._remove_local_and_record
    _change = _adopt.Plan.change
    _save = _obtain._save_record

    def _remove(plan, home, fd, approved):
        _trace('proposal', plan.removal_id)
        if _phase == 'wrong-approval':
            approved = '0' * 64 if approved != '0' * 64 else '1' * 64
        try:
            return _original(plan, home, fd, approved)
        except _obtain.Refusal as error:
            _trace('refused', str(error))
            raise

    def _observe_change(plan, operation, *args, **kwargs):
        _trace('enter', operation)
        result = _change(plan, operation, *args, **kwargs)
        _trace('return', result['status'], result['results'], result['blocked'], result['unmapped'])
        return result

    def _stop(home, directory, name, data):
        if name != 'withdrawal.json':
            return _save(home, directory, name, data)
        _trace('before-receipt', data['removal_id'])
        if _phase == 'before-receipt':
            os._exit(73)
        saved = _save(home, directory, name, data)
        _trace('after-receipt', saved['instance'])
        os._exit(73)

    _obtain._remove_local_and_record = _remove
    _adopt.Plan.change = _observe_change
    _obtain._save_record = _stop
"""
        kept = (root / ".graphvon/method.toml", root / obtain.NOTICE, root / ".git/index")
        original = {path: obtain.read(path) for path in kept}
        self.assertTrue(all(original.values()))
        local = root / ".git/graphvon/adoption"
        removed = [local / "state.json", local / "profile.json",
                   *(root / ".git/hooks" / event for event in obtain.EVENTS)]
        self.assertTrue(all(path.is_file() for path in removed))
        project, supply = snapshot(root), snapshot(home)
        pin = obtain._pin_identity(home)
        release = obtain._record(home, "pin.json")["release"]
        fd = os.open(home, os.O_RDONLY | os.O_DIRECTORY)
        try:
            entries = obtain._inventory(fd, withdrawing=True)
        finally:
            os.close(fd)
        receipt = home / "withdrawal.json"
        self.assertFalse(os.path.lexists(receipt))
        with (patch.object(obtain, "_ADOPTION", probe + obtain._ADOPTION),
              self.assertRaises(Refusal) as lost):
            self.coordinated(root, lambda prompt: "withdraw", allow_remove=True)
        self.assertIn("Withdrawal outcome unknown", str(lost.exception))
        rows = [json.loads(line) for line in trace.read_text().splitlines()]
        module, = (home / "venv/lib").glob("python*/site-packages/graphvon/obtain.py")
        self.assertEqual(rows[0], ["reader", str(home / "venv/bin/python"), str(module)])
        self.assertEqual(rows[1][0], "proposal")
        self.assertTrue(obtain.is_digest(rows[1][1]))
        self.assertFalse(os.path.lexists(home / "retirement.json"))
        self.assertNotIn(obtain.RETIREMENT, os.listxattr(home))
        self.assertEqual(obtain._pin_identity(home), pin)
        if phase == "wrong-approval":
            self.assertEqual(len(rows), 3)
            self.assertEqual(rows[2][0], "refused")
            self.assertIn("approved withdrawal no longer matches", rows[2][1])
            self.assertEqual((snapshot(root), snapshot(home)), (project, supply))
            return
        self.assertEqual(rows[2], ["enter", "remove"])
        self.assertEqual(rows[3][:2], ["return", "done"])
        self.assertFalse(rows[3][3])
        self.assertFalse(rows[3][4])
        self.assertEqual(rows[3][2]["method"], "hand off to project")
        self.assertEqual(rows[3][2]["license"], "retain Graphvon notice")
        self.assertEqual(rows[4], ["before-receipt", rows[1][1]])
        self.assertFalse(any(os.path.lexists(path) for path in removed))
        for path, prior in original.items():
            self.assertTrue(obtain.same_file(obtain.read(path), prior))
        if phase == "before-receipt":
            self.assertEqual(len(rows), 5)
            self.assertEqual(snapshot(home), supply)
            return
        self.assertEqual(len(rows), 6)
        saved = obtain._record(home, receipt.name)
        self.assertEqual(rows[5], ["after-receipt", saved["instance"]])
        self.assertEqual(saved["scope"], home.name)
        self.assertEqual(saved["pin"], pin)
        self.assertEqual(saved["release"], release)
        self.assertEqual(saved["selection"], obtain.digest((home / "selection.json").read_bytes()))
        self.assertEqual(saved["notice"], obtain.stamp(original[root / obtain.NOTICE]))
        self.assertEqual(saved["removal_id"], rows[1][1])
        self.assertEqual(saved["status"], "done")
        self.assertEqual(saved["results"], rows[3][2])
        self.assertEqual(saved["entries"], entries)
        self.assertTrue(obtain.is_digest(saved["readback"]))
        self.assertEqual({k: v for k, v in snapshot(home).items() if k != receipt.name}, supply)
        return saved

    def held_before_confirmation(self, home):
        before = snapshot(self.base)
        with self.assertRaises(Refusal) as failure:
            self.coordinated(self.root, lambda prompt: self.fail("Unconfirmed effects cannot be approved"))
        self.assertEqual(snapshot(self.base), before)
        self.assertNotIn(obtain.RETIREMENT, os.listxattr(home))
        self.assertFalse(os.path.lexists(home / "retirement.json"))
        return str(failure.exception)

    def test_local_finish_resumes_after_both_receipts_are_published(self):
        home = self.install_pair(self.root)
        proof = self.interrupt(self.root, home, "after-receipt")
        project, supply = snapshot(self.root), snapshot(home)
        save = obtain._save_record

        def publish_then_stop(directory, fd, name, data):
            self.assertEqual((directory, name), (home, "retirement.json"))
            save(directory, fd, name, data)
            raise InterruptedError("after terminal publication")

        decide = Mock(return_value="finish")
        with (patch.object(obtain, "_save_record", side_effect=publish_then_stop) as published,
              self.assertRaisesRegex(InterruptedError, "after terminal publication")):
            self.coordinated(self.root, decide)
        published.assert_called_once()
        decide.assert_called_once()
        self.assertIn("Type finish to proceed", decide.call_args.args[0])
        self.assertEqual(set(os.listdir(home)), obtain.SUPPLY | {"pin.json", "withdrawal.json", "retirement.json"})
        self.assertNotIn(obtain.RETIREMENT, os.listxattr(home))
        self.assertEqual(obtain._record(home, "withdrawal.json"), proof)
        terminal = obtain._record(home, "retirement.json")
        keys = ("release", "selection", "notice", "removal_id", "entries")
        self.assertEqual({k: terminal[k] for k in keys}, {k: proof[k] for k in keys})
        current = snapshot(home)
        self.assertEqual({k: v for k, v in current.items() if k != "retirement.json"}, supply)
        self.assertEqual(snapshot(self.root), project)

        preview = self.call(*self.request, root=self.root, repeat=True)
        report = json.loads(preview.stdout.splitlines()[0])
        self.assertEqual(report["status"], "confirmed local withdrawal")
        self.assertEqual(report["removal_id"], proof["removal_id"])
        self.assertEqual((snapshot(self.root), snapshot(home)), (project, current))
        decide.reset_mock()
        with patch.object(obtain, "_save_record", side_effect=AssertionError("Do not republish either receipt")):
            status, output = self.coordinated(self.root, decide)
        decide.assert_called_once()
        self.assertIn("Type finish to proceed", decide.call_args.args[0])
        self.assertEqual(status, 0, output)
        self.assertEqual(json.loads(output.splitlines()[-1])["status"], "retired")
        self.assertFalse(os.path.lexists(home))
        self.assertEqual(snapshot(self.root), project)

    def test_local_finish_resumes_after_only_the_terminal_receipt_remains(self):
        home = self.install_pair(self.root)
        proof = self.interrupt(self.root, home, "after-receipt")
        project, supply = snapshot(self.root), snapshot(home)
        decide = Mock(return_value="finish")
        with (patch.object(obtain, "_finish", side_effect=InterruptedError("before private retirement")) as finish,
              self.assertRaisesRegex(InterruptedError, "before private retirement")):
            self.coordinated(self.root, decide)
        finish.assert_called_once()
        decide.assert_called_once()
        self.assertIn("Type finish to proceed", decide.call_args.args[0])
        self.assertEqual(set(os.listdir(home)), obtain.SUPPLY | {"pin.json", "retirement.json"})
        self.assertFalse(os.path.lexists(home / "withdrawal.json"))
        self.assertNotIn(obtain.RETIREMENT, os.listxattr(home))
        terminal = obtain._record(home, "retirement.json")
        self.assertEqual(finish.call_args.args[3], terminal)
        keys = ("release", "selection", "notice", "removal_id", "entries")
        self.assertEqual({k: terminal[k] for k in keys}, {k: proof[k] for k in keys})
        current = snapshot(home)
        self.assertEqual({k: v for k, v in current.items() if k != "retirement.json"},
                         {k: v for k, v in supply.items() if k != "withdrawal.json"})
        self.assertEqual(snapshot(self.root), project)

        preview = self.call(*self.request, root=self.root, repeat=True)
        report = json.loads(preview.stdout.splitlines()[0])
        self.assertEqual(report["status"], "interrupted retirement")
        self.assertEqual(report["removal_id"], proof["removal_id"])
        self.assertEqual((snapshot(self.root), snapshot(home)), (project, current))
        decide.reset_mock()
        with patch.object(obtain, "_save_record", side_effect=AssertionError("Do not republish either receipt")):
            status, output = self.coordinated(self.root, decide)
        decide.assert_called_once()
        self.assertIn("Type finish to proceed", decide.call_args.args[0])
        self.assertEqual(status, 0, output)
        self.assertEqual(json.loads(output.splitlines()[-1])["status"], "retired")
        self.assertFalse(os.path.lexists(home))
        self.assertEqual(snapshot(self.root), project)

    def test_real_child_rejects_different_approval_before_removal(self):
        home = self.install_pair(self.root)
        self.interrupt(self.root, home, "wrong-approval")
        # The unchanged installation must also complete without fault injection.
        status, output = self.coordinated(self.root, lambda prompt: "withdraw", allow_remove=True)
        self.assertEqual(status, 0, output)
        self.assertEqual(json.loads(output.splitlines()[-1])["status"], "retired")
        self.assertFalse(os.path.lexists(home))

    def test_completed_effect_without_child_evidence_keeps_supply(self):
        home = self.install_pair(self.root)
        self.interrupt(self.root, home, "before-receipt")
        self.assertIn("Incomplete adoption", self.held_before_confirmation(home))

    def test_child_receipt_survives_lost_reply_and_only_cleanup_resumes(self):
        home = self.install_pair(self.root)
        peer, other = self.neighbor()
        neighbor = snapshot(peer), snapshot(other)
        receipt = self.interrupt(self.root, home, "after-receipt")
        before = snapshot(self.base)
        preview = self.call(*self.request, repeat=True)
        report = json.loads(preview.stdout.splitlines()[0])
        self.assertEqual(report["status"], "confirmed local withdrawal")
        self.assertEqual(report["removal_id"], receipt["removal_id"])
        self.assertEqual(self.coordinated(self.root, lambda prompt: "withdraw")[0], 1)
        self.assertEqual(snapshot(self.base), before)
        project = snapshot(self.root)
        status, output = self.coordinated(self.root, lambda prompt: "finish")
        self.assertEqual(status, 0, output)
        self.assertFalse(os.path.lexists(home))
        self.assertEqual(snapshot(self.root), project)
        self.assertEqual((snapshot(peer), snapshot(other)), neighbor)
        self.assertEqual(list(self.storage.iterdir()), [other])
        self.assertIn("passed", self.git(peer, "hook", "run", "pre-commit").stderr)

    def test_empty_copied_and_foreign_receipts_do_not_release_either_supply(self):
        home = self.install_pair(self.root)
        peer, other = self.neighbor()
        self.interrupt(self.root, home, "before-receipt")
        foreign = self.interrupt(peer, other, "after-receipt")
        self.assertNotEqual(foreign["scope"], home.name)
        receipt = home / "withdrawal.json"
        receipt.touch(mode=0o600)
        self.assertIn("Invalid JSON record", self.held_before_confirmation(home))
        receipt.unlink()
        shutil.copy2(other / receipt.name, receipt)
        self.assertIn("Changed withdrawal.json instance", self.held_before_confirmation(home))
        receipt.unlink()
        # Isolate the semantic check from the instance check. The foreign body
        # is deliberately inconsistent and is used for refusal only.
        fd = os.open(home, os.O_RDONLY | os.O_DIRECTORY)
        try:
            obtain._save_record(home, fd, receipt.name,
                                {k: v for k, v in foreign.items() if k != "instance"})
        finally:
            os.close(fd)
        self.assertEqual(obtain._record(home, receipt.name)["scope"], other.name)
        self.assertIn("Withdrawal effects differ", self.held_before_confirmation(home))

    @unittest.skipUnless(os.environ.get("GRAPHVON_TEST_060_ARCHIVE"), "Supply the original stable 0.6.0 archive")
    def test_original_060_reader_preserves_a_pending_061_child_receipt(self):
        home = self.install_pair(self.root)
        proof = self.interrupt(self.root, home, "after-receipt")
        self.preview = original_fixture("0.6.0")
        _, python = EarlierObtainTests.install_preview(self, self.base / "reader-060", "0.6.0")
        receipt = home / "withdrawal.json"
        original = obtain.read(receipt)
        self.assertEqual(obtain._record(home, receipt.name), proof)
        before = snapshot(self.base)
        result = subprocess.run([python, "-I", "-B", "-m", "graphvon.obtain", *self.request, "--coordinated"],
                                cwd=self.root, env=self.env, input="finish\n", capture_output=True,
                                text=True, timeout=120)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("Unexpected private inventory", json.loads(result.stderr)["reason"])
        self.assertEqual(obtain._record(home, receipt.name), proof)
        self.assertTrue(obtain.same_file(obtain.read(receipt), original))
        self.assertEqual(snapshot(self.base), before)
        self.assertEqual(self.coordinated(self.root, lambda prompt: "finish")[0], 0)
        self.assertFalse(os.path.lexists(home))


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_030_ARCHIVE"), "Supply the verified 0.3.0 tar")
class EarlierObtainTests(unittest.TestCase):
    setUp = ObtainTests.setUp
    supply_release = ObtainTests.supply_release
    git = ObtainTests.git
    call = ObtainTests.call
    compare = ObtainTests.compare
    switch = ObtainTests.switch
    assert_active = ObtainTests.assert_active
    interrupt_switch = ObtainTests.interrupt_switch
    interrupted_preparation = ObtainTests.interrupted_preparation
    test_retry_prepared_supply_before_first_approval_or_receipt = (
        ObtainTests.test_retry_prepared_supply_before_first_approval_or_receipt
    )
    test_retry_after_interrupted_unpack_before_first_receipt = (
        ObtainTests.test_retry_after_interrupted_unpack_before_first_receipt
    )
    test_retry_after_interrupted_install_before_first_receipt = (
        ObtainTests.test_retry_after_interrupted_install_before_first_receipt
    )
    test_rejected_wheel_releases_preparation_and_repeats_the_prior_pin = (
        ObtainTests.test_rejected_wheel_releases_preparation_and_repeats_the_prior_pin
    )
    test_target_pin_retries_after_interruption_during_and_after_publication = (
        ObtainTests.test_target_pin_retries_after_interruption_during_and_after_publication
    )
    test_target_pin_never_overwrites_an_unknown_partial_record = (
        ObtainTests.test_target_pin_never_overwrites_an_unknown_partial_record
    )

    @classmethod
    def setUpClass(cls):
        cls.preview = original_fixture()
        cls.stable = fixture(SYNTHETIC_STABLE, False)
        cls.cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()

    def switch_inputs(self, *, documents=False, action="block"):
        extra = ["--git"]
        if documents:
            profile = self.base / "project-selection.json"
            profile.write_text(json.dumps({**obtain.GIT_ONLY,
                "documents": [{"path": "note.md", "headings": ["Why"], "action": action}],
                "message": {"subject_required": True, "required_sections": ["Why"], "action": action}}))
            extra = ["--profile", profile]
            (self.root / "note.md").write_text("# Why\nKeep both checks.\n")
        self.call("--preview", "0.3.0", *extra, "--record", self.metadata, "--offline", self.supply,
                  "--apply", reply="apply\n", status=1)
        self.git(self.root, "add", "--", ".graphvon", *(["note.md"] if documents else []))
        original, = self.storage.iterdir()
        trusted = self.supply_release(self.stable)
        return original, ("--stable", SYNTHETIC_STABLE, "--record", trusted, "--offline", self.supply)

    def install_preview(self, manual, previous, *, umask=-1):
        manual.mkdir()
        release = obtain.Release.select(self.preview[0], previous, self.preview[0]["prerelease"])
        bundle = release.unpack(self.preview[2], manual / "bundle")
        python = manual / "venv/bin/python"
        environment = {**self.env, "TMPDIR": str(self.base), "PYTHONDONTWRITEBYTECODE": "1"}
        for command in (
            ["uv", "venv", "--no-config", "--no-python-downloads", "--offline", "--python", sys.executable,
             python.parent.parent],
            ["uv", "pip", "install", "--no-config", "--offline", "--python", python,
             "--find-links", self.supply, "--link-mode", "copy", bundle.folder / bundle.wheel],
        ):
            result = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=120, umask=umask)
            self.assertEqual(result.returncode, 0, result.stderr)
        return bundle, python

    def manual_inputs(self, *, codex=False, full=False, previous="0.3.0", destination=SYNTHETIC_STABLE, umask=-1,
                      handlers=None):
        """Install and adopt with the published wheel, without invoking obtain."""
        manual = self.base / "manual"
        bundle, python = EarlierObtainTests.install_preview(self, manual, previous, umask=umask)
        environment = {**self.env, "TMPDIR": str(self.base), "PYTHONDONTWRITEBYTECODE": "1"}
        selection = self.base / "manual-selection.json"
        material = {"version": 1} if full else obtain.GIT_ONLY
        if handlers is not None:
            material = {**material, "handlers": dict.fromkeys(handlers)}
        selection.write_text(json.dumps({**material, "codex": codex, "documents": [
            {"path": "note.md", "headings": ["Why"], "action": "block"}],
            "message": {"subject_required": True, "required_sections": ["Why"], "action": "block"}}))
        (self.root / "note.md").write_text("# Why\nPreserve the manual project selection.\n")
        command = [python, "-I", "-B", "-m", "graphvon.adopt"]
        inputs = ["--bundle", bundle.folder, "--profile", selection]
        settings = None
        if codex:
            settings = self.base / "client-inventory.json"
            settings.write_text(json.dumps({"version": 1,
                "settings": {"user": str(self.home / ".codex/hooks.json")}, "reviewed": []}))
            client = self.root / obtain.CODEX
            client.parent.mkdir()
            client.write_text('{"hooks": {}, "project_setting": true}\n')
            self.git(self.root, "add", "--", obtain.CODEX)
            inputs.extend(["--codex-settings", settings])
        def adoption(*options):
            result = subprocess.run([*command, *options, *inputs], cwd=self.root, env=environment,
                                    capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return json.loads(result.stdout)
        preview = adoption("plan")
        self.assertEqual(adoption("apply", "--plan", preview["plan_id"], "--coordinated")["status"], "done")
        self.git(self.root, "add", "--", ".graphvon", "note.md", *([".agents"] if full else []))
        message = self.base / "manual-message"
        message.write_text("Preserve the checks\n\nWhy: Confirm manual adoption.\n")
        for event in obtain.EVENTS:
            if handlers is not None and event not in handlers:
                self.assertFalse(os.path.lexists(self.root / ".git/hooks" / event))
                continue
            args = ("--", str(message)) if event == "commit-msg" else ()
            self.assertIn(f"graphvon {event}: passed", self.git(self.root, "hook", "run", event, *args).stderr)
        self.assertFalse(self.storage.exists())
        target_record = self.supply_release(self.stable)
        target = ("--stable", destination, "--record", target_record, "--offline", self.supply)
        if settings:
            target += ("--codex-settings", settings)
        takeover = ("--from-bundle", bundle.folder, "--from-record", self.metadata, "--profile", selection)
        return manual, selection, target, takeover

    def test_manual_full_client_and_shared_executor_return_and_repeat(self):
        self.command_timeout = 300
        manual, selection, target, takeover = self.manual_inputs(codex=True, full=True)
        self.git(self.root, "worktree", "add", "--orphan", "--quiet", str(self.base / "neighbor"))
        original = snapshot(manual), selection.read_bytes()
        shared = self.base / "common-executor"
        shared.mkdir()
        release = obtain.Release.select(self.stable[0], SYNTHETIC_STABLE, False)
        bundle = release.unpack(self.stable[2], shared / "bundle")
        python = shared / "venv/bin/python"
        for command in (
            ["uv", "venv", "--no-config", "--no-python-downloads", "--offline", "--python", sys.executable,
             python.parent.parent],
            ["uv", "pip", "install", "--no-config", "--offline", "--python", python,
             "--find-links", self.supply, "--link-mode", "copy", bundle.folder / bundle.wheel],
        ):
            result = subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stderr)
        settings = ("--codex-settings", self.base / "client-inventory.json", "--shared-python", python)
        self.switch(*target, *takeover, "--shared-python", python)
        shutil.rmtree(self.supply)
        self.metadata.unlink()
        for channel, version in (("--stable", SYNTHETIC_STABLE), ("--preview", "0.3.0"), ("--stable", SYNTHETIC_STABLE)):
            self.switch(channel, version, *settings, repeat=True)
            self.git(self.root, "add", "--", ".graphvon", ".agents")
            before = snapshot(self.base)
            result = self.call(channel, version, "--apply", *settings, repeat=True)
            self.assertIn("graphvon pre-commit: passed", result.stderr)
            self.assertEqual(snapshot(self.base), before)
            profile = json.loads((self.root / ".git/graphvon/adoption/profile.json").read_text())
            self.assertEqual(profile["shared_executor"]["python"], str(python))
            self.assertEqual((snapshot(manual), selection.read_bytes()), original)

    def test_manual_client_return_keeps_newer_pinned_client_and_repeats_offline(self):
        manual, selection, target, takeover = self.manual_inputs(codex=True)
        before = snapshot(manual)
        self.switch(*target, *takeover)
        initial = next(path for path in self.storage.iterdir() if len(path.name) == 64)
        newer = initial.with_suffix(".versions") / SYNTHETIC_STABLE
        settings = ("--codex-settings", self.base / "client-inventory.json")
        shutil.rmtree(self.supply)
        returned = json.loads(self.switch("--preview", "0.3.0", *settings, repeat=True).stdout.splitlines()[-1])
        self.assertEqual(returned["status"], "switched")
        journal = json.loads((self.root / ".git/graphvon/adoption/state.json").read_text())
        self.assertEqual(journal["items"]["codex"]["version"], SYNTHETIC_STABLE)
        self.assertIn(str(newer / "venv/bin/python"), (self.root / obtain.CODEX).read_text())
        unchanged = snapshot(self.base)
        result = self.call("--preview", "0.3.0", "--apply", *settings, repeat=True)
        self.assertIn("graphvon pre-commit: passed", result.stderr)
        self.assertEqual(snapshot(self.base), unchanged)
        self.switch("--stable", SYNTHETIC_STABLE, *settings, repeat=True)
        self.assertEqual(snapshot(manual), before)

    def test_manual_takeover_preserves_original_supply_and_offline_return(self):
        manual, selection, target, takeover = self.manual_inputs()
        before = snapshot(manual)
        original_project = snapshot(self.root)
        self.switch(*target, *takeover, reply=None)
        self.assertEqual(snapshot(self.root), original_project)
        self.assertEqual(snapshot(manual), before)
        self.assertFalse(self.storage.exists())
        switched = json.loads(self.switch(*target, *takeover).stdout.splitlines()[-1])
        self.assertEqual(switched["status"], "switched")
        initial = next(path for path in self.storage.iterdir() if len(path.name) == 64)
        self.assertEqual(set(path.name for path in initial.iterdir()), {"selection.json", "pin.json"})
        self.assertEqual((initial / "selection.json").read_bytes(), selection.read_bytes())
        self.assertEqual(snapshot(manual), before)
        shutil.rmtree(self.supply)
        self.metadata.unlink()
        for version, channel in (("0.3.0", "--preview"), (SYNTHETIC_STABLE, "--stable"), ("0.3.0", "--preview")):
            result = json.loads(self.switch(channel, version, repeat=True).stdout.splitlines()[-1])
            self.assertEqual(result["status"], "switched")
            if version == "0.3.0":
                self.assertEqual(result["python"], str(manual / "venv/bin/python"))
            self.assertEqual(snapshot(manual), before)
        result = self.call("--preview", "0.3.0", "--apply", repeat=True)
        self.assertIn("graphvon pre-commit: passed", result.stderr)

    def test_manual_takeover_holds_missing_and_changed_ownership_before_installing(self):
        manual, selection, target, takeover = self.manual_inputs()
        journal = self.root / ".git/graphvon/adoption/state.json"
        original = journal.read_bytes()
        journal.unlink()
        before = snapshot(self.base)
        self.switch(*target, *takeover, status=2)
        self.assertEqual(snapshot(self.base), before)
        journal.write_bytes(original)
        hook = self.root / ".git/hooks/pre-commit"
        hook.write_bytes(hook.read_bytes() + b"\n# unrelated owner\n")
        before = snapshot(self.base)
        self.switch(*target, *takeover, status=2)
        self.assertEqual(snapshot(self.base), before)

    def test_manual_takeover_refuses_changed_policy_before_preparation(self):
        _, selection, target, takeover = self.manual_inputs()
        selected = json.loads(selection.read_bytes())
        selected["message"]["subject_required"] = False
        selection.write_text(json.dumps(selected))
        before = snapshot(self.base)
        result = self.switch(*target, *takeover, status=2)
        self.assertIn("Changed project selection", result.stderr)
        self.assertEqual(snapshot(self.base), before)
        self.assertFalse(self.storage.exists())

    def test_manual_takeover_preserves_unknown_private_remnants(self):
        manual, selection, target, takeover = self.manual_inputs()
        with patch.dict(os.environ, self.env, clear=True), chdir(self.root):
            initial = self.storage / obtain._scope(obtain.Checkout.discover(self.root))
        initial.mkdir(parents=True, mode=0o700)
        (initial / "unknown").write_text("Independent data\n")
        before = snapshot(self.base)
        self.switch(*target, *takeover, status=2)
        self.assertEqual(snapshot(self.base), before)

    def observe(self, target, message, *, pre="passed", msg="passed", status=0):
        before = snapshot(self.base)
        result = self.call("--check-git", *target, "--message", message,
                           "--expect-pre-commit", pre, "--expect-commit-msg", msg,
                           status=status, repeat=True)
        self.assertEqual(snapshot(self.base), before)
        if status != 2:
            report = json.loads(result.stdout)
            self.assertEqual(report["events"]["pre-commit"]["expected"], pre)
            self.assertEqual(report["events"]["commit-msg"]["expected"], msg)
        return result

    def test_real_original_pair_switch_return_forward_and_fresh_decisions(self):
        original, target = self.switch_inputs(documents=True)
        previous = ("--preview", "0.3.0", "--record", self.metadata)
        selection = (original / "selection.json").read_bytes()
        self.assertFalse(next((original / "venv/lib").glob("python*/site-packages/graphvon")).joinpath(
            "transition.py").exists())
        message = self.base / "message"
        for request in (target, previous, target):
            switched = json.loads(self.switch(*request).stdout.splitlines()[-1])
            self.assertEqual((switched["status"], switched["events"]), ("switched", "not observed"))
            selected = Path(switched["python"]).parents[2]
            self.assertEqual((selected / "selection.json").read_bytes(), selection)
            self.assertEqual(self.compare(*request)["status"], "current")
            before = snapshot(self.base)
            self.assertEqual(json.loads(self.switch(*request, repeat=True).stdout.splitlines()[-1])["status"], "current")
            self.assertEqual(snapshot(self.base), before)
            for valid in (True, False, True):
                (self.root / "note.md").write_text("# Why\nChecked\n" if valid else "Heading omitted\n")
                self.git(self.root, "add", "note.md")
                message.write_text("Keep the checks\n\nWhy: Confirm the rules.\n" if valid else "Keep the checks\n")
                expected = "passed" if valid else "blocked"
                report = json.loads(self.observe(request, message, pre=expected, msg=expected).stdout)
                self.assertEqual(report["status"], "observed")
                self.assertEqual(report["release"]["version"], request[1])
                self.assertEqual(report["python"], switched["python"])
                self.assertEqual(self.compare(*request)["status"], "current")
            # A different expected decision reports a mismatch without changing the release.
            self.observe(request, message, msg="blocked", status=1)

    def test_real_pair_recovers_partial_publication_and_return(self):
        original, target = self.switch_inputs()
        previous = ("--preview", "0.3.0", "--record", self.metadata)
        for request, returning in ((target, False), (previous, True)):
            for boundary, operation in (("pre-commit", "apply"), ("profile", "resume"), (None, "resume")):
                self.interrupt_switch(request, boundary, operation=operation)
                self.switch(*(target if returning else previous), status=2, repeat=True)
            self.assertIn("confirm the already published", self.switch(*request, repeat=True).stdout)
            selected = original if returning else original.with_suffix(".versions") / SYNTHETIC_STABLE
            self.assert_active(selected, request)
        self.switch(*target, repeat=True)

    def check_rule_outcomes_and_unreadable_inputs(self, action):
        _, target = self.switch_inputs(documents=True, action=action)
        previous = ("--preview", "0.3.0", "--record", self.metadata)
        message, document = self.base / "message", self.root / "note.md"
        expected = "warning" if action == "warn" else "blocked"
        for request in (previous, target):
            self.switch(*request)
            document.write_text("# Why\nReadable staged document.\n")
            self.git(self.root, "add", "note.md")
            message.write_text("Keep the checks\n\nWhy: Read the selected inputs.\n")
            self.assertEqual(json.loads(self.observe(request, message).stdout)["status"], "observed")

            message.write_bytes(b"\xff")
            refused = self.observe(request, message, msg=expected, status=2)
            self.assertEqual(json.loads(refused.stderr)["status"], "events unconfirmed")
            self.assertEqual(refused.stdout, "")
            message.write_text("Keep the checks\n\nWhy: Read the selected inputs.\n")
            document.write_bytes(b"\xff")
            self.git(self.root, "add", "note.md")
            # A readable working copy cannot repair an unreadable staged blob.
            document.write_text("# Why\nOnly the working file is corrected.\n")
            refused = self.observe(request, message, pre=expected, status=2)
            self.assertEqual(json.loads(refused.stderr)["status"], "events unconfirmed")
            self.assertEqual(refused.stdout, "")
            self.git(self.root, "rm", "--cached", "--force", "note.md")
            self.observe(request, message, pre=expected, status=2)

            # These are readable rule violations, including a genuinely empty
            # message. They must remain successful expected observations.
            document.write_text("The required heading is missing.\n")
            self.git(self.root, "add", "note.md")
            message.write_bytes(b"")
            result = self.observe(request, message, pre=expected, msg=expected)
            self.assertEqual(json.loads(result.stdout)["status"], "observed")
            self.assertIn("Missing commit subject", result.stderr)
            self.assertIn("lacks heading 'Why'", result.stderr)

            native = subprocess.run
            args = Namespace(check_git=True, version=request[1], preview=request[0] == "--preview",
                             record=request[3], git=False, profile=None, message=message,
                             expect_pre_commit=expected, expect_commit_msg=expected)

            def failure(command, **kwargs):
                observed = native(command, **kwargs)
                if list(command[:5]) == ["git", "--no-optional-locks", "hook", "run", "pre-commit"]:
                    observed.stderr += b"Cannot inspect this checkout. Verify access and retry.\n"
                return observed

            before = snapshot(self.base)
            with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
                  patch.object(subprocess, "run", failure), redirect_stderr(io.StringIO()),
                  redirect_stdout(io.StringIO()) as output,
                  self.assertRaisesRegex(Refusal, "No confirmed pre-commit decision")):
                obtain._run(args)
            self.assertEqual(output.getvalue(), "")
            self.assertEqual(snapshot(self.base), before)

            document.write_text("# Why\nCorrected staged document.\n")
            self.git(self.root, "add", "note.md")
            document.write_bytes(b"\xff")
            (self.root / "unselected.md").write_bytes(b"\xff")
            self.git(self.root, "add", "unselected.md")
            message.write_text("Keep the checks\n\nWhy: Corrected inputs.\n")
            # Only the selected staged documents determine the rule result.
            self.assertEqual(json.loads(self.observe(request, message).stdout)["status"], "observed")
            self.assertEqual(self.compare(*request)["status"], "current")

    def test_blocking_rules_distinguish_unreadable_inputs_on_both_releases(self):
        self.check_rule_outcomes_and_unreadable_inputs("block")

    def test_warning_rules_distinguish_unreadable_inputs_on_both_releases(self):
        self.check_rule_outcomes_and_unreadable_inputs("warn")

    def check_prepared_user_consumer(self, *, explicit):
        settings_home = self.base / "client" if explicit else self.home / ".codex"
        if explicit:
            self.env["CODEX_HOME"] = str(settings_home)
        original, target = self.switch_inputs()
        candidate = original.with_suffix(".versions") / target[1]
        python = candidate / "venv/bin/python"
        other = self.base / "other-project"
        self.git(self.base, "init", "--quiet", "--template=", str(other))
        self.call("--preview", "0.3.0", "--git", "--record", self.metadata,
                  "--offline", self.supply, "--apply", root=other, reply="apply\n", status=1)
        self.git(other, "add", "--", ".graphvon")
        other_home, = set(self.storage.iterdir()) - {original}
        before = snapshot(self.root), snapshot(original)
        unrelated = snapshot(other), snapshot(other_home)

        # Stop the real switch with verified installation completion, before
        # approval or the first receipt. No client registration is executed.
        script = f"""
import os, sys
sys.path.insert(0, {str(self.entry.parent.parent)!r})
from graphvon import obtain
obtain._confirm = lambda *args: os._exit(73)
raise SystemExit(obtain.main())
"""
        stopped = subprocess.run([sys.executable, "-I", "-B", "-c", script,
                                  "--switch", *target, "--coordinated"],
                                 cwd=self.root, env=self.env, input="switch\n",
                                 capture_output=True, text=True, timeout=180)
        self.assertEqual(stopped.returncode, 73, stopped.stdout + stopped.stderr)
        self.assertTrue(python.is_file())
        self.assertFalse((candidate / "pin.json").exists())
        self.assertFalse(original.with_suffix(".switch").exists())
        stage = os.getxattr(candidate.parent, obtain.PREPARATION)
        self.assertIsNotNone(json.loads(stage)["seal"])
        self.assertEqual((snapshot(self.root), snapshot(original)), before)

        settings_home.mkdir(parents=True, exist_ok=True)
        settings = settings_home / "hooks.json"
        registration = json.dumps({"hooks": {"PreToolUse": [{"matcher": "apply_patch", "hooks": [
            {"type": "command", "command": f"'{python}' -I -B -m graphvon.hook"}
        ]}]}})
        settings.write_text(registration)
        retained = snapshot(self.base)
        for reply in ("switch\n", "\n"):
            refused = self.switch(*target, reply=reply, status=2, repeat=True)
            self.assertIn("Another registration", refused.stderr)
            self.assertEqual(snapshot(self.base), retained)
            self.assertEqual(os.getxattr(candidate.parent, obtain.PREPARATION), stage)
            self.assertTrue(python.is_file())

        # This registration does not consume the other project's preparation.
        # Its unsupported client setup can hold a transition without retaining
        # unused supply or disturbing that project's working original pair.
        prepared = snapshot(candidate)
        refused = self.call("--switch", *target, "--coordinated", root=other,
                            reply="switch\n", status=2)
        self.assertIn("Transition unconfirmed", refused.stderr)
        self.assertFalse(other_home.with_suffix(".versions").exists())
        self.assertFalse(other_home.with_suffix(".switch").exists())
        repeated = self.call("--preview", "0.3.0", "--git", "--apply", root=other, repeat=True)
        self.assertIn("graphvon pre-commit: passed", repeated.stderr)
        self.assertEqual((snapshot(other), snapshot(other_home)), unrelated)
        self.assertEqual(snapshot(candidate), prepared)
        self.assertEqual(settings.read_text(), registration)
        self.assertEqual(os.getxattr(candidate.parent, obtain.PREPARATION), stage)
        settings.unlink()

        args = Namespace(switch=True, coordinated=True, version=target[1], preview=False,
                         offline=self.supply, record=target[3], git=False, profile=None)
        for answer in ("", "switch", None):
            retained = {}

            def claim(prompt):
                settings.write_text(registration)
                retained.update(snapshot(self.base))
                if answer is None:
                    raise KeyboardInterrupt
                return answer

            # A consumer can arrive at confirmation, after the last preview.
            # Decline, approval recheck and interruption must all preserve it.
            with (patch.dict(os.environ, {**self.env, "PATH": str(self.no_tools)}, clear=True),
                  chdir(self.root), patch("builtins.input", claim), redirect_stdout(io.StringIO()),
                  self.assertRaisesRegex(Refusal, "Another registration")):
                obtain._run(args)
            self.assertTrue(retained)
            self.assertEqual(snapshot(self.base), retained)
            self.assertEqual(os.getxattr(candidate.parent, obtain.PREPARATION), stage)
            self.assertTrue(python.is_file())
            self.assertEqual(settings.read_text(), registration)
            settings.unlink()

        self.assertEqual((snapshot(self.root), snapshot(original)), before)
        # The simulated owner removes the consumer, not the preparation.
        # The exact retained target can then activate without uv or downloads.
        self.switch(*target, repeat=True)
        self.assert_active(candidate, target)
        self.assertEqual((snapshot(other), snapshot(other_home)), unrelated)

    def test_retry_and_confirmation_keep_default_user_consumers(self):
        self.check_prepared_user_consumer(explicit=False)

    def test_retry_and_confirmation_keep_explicit_codex_home_consumers(self):
        self.check_prepared_user_consumer(explicit=True)

    def test_missing_inactive_wrong_and_interrupted_observations_do_not_count(self):
        original, _ = self.switch_inputs()
        previous = ("--preview", "0.3.0", "--record", self.metadata)
        message = self.base / "message"
        message.write_text("Keep the checks\n\nWhy: Confirm execution.\n")
        args = Namespace(check_git=True, version="0.3.0", preview=True, record=self.metadata,
                         offline=None, git=False, profile=None, message=message,
                         expect_pre_commit="passed", expect_commit_msg="passed")
        native = subprocess.run
        events = []

        def execute(command, **kwargs):
            if list(command[:4]) == ["git", "--no-optional-locks", "hook", "run"]:
                events.append(command[4])
                if command[4] == "commit-msg":
                    raise OSError("Interrupted observation")
            return native(command, **kwargs)

        before = snapshot(self.base)
        with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
              patch.object(subprocess, "run", execute), redirect_stderr(io.StringIO()),
              redirect_stdout(io.StringIO()) as output, self.assertRaises(OSError)):
            obtain._run(args)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(events, ["pre-commit", "commit-msg"])
        self.assertEqual(snapshot(self.base), before)
        self.observe(previous, message)
        for code, diagnostic in ((0, b""), (0, b"graphvon pre-commit: inactive\n"),
                                 (0, b"graphvon commit-msg: passed\n"), (2, b"execution error\n")):
            def absent(command, **kwargs):
                if list(command[:4]) == ["git", "--no-optional-locks", "hook", "run"]:
                    return subprocess.CompletedProcess(command, code, stdout=b"", stderr=diagnostic)
                return native(command, **kwargs)
            with (patch.dict(os.environ, self.env, clear=True), chdir(self.root),
                  patch.object(subprocess, "run", absent), redirect_stderr(io.StringIO()),
                  self.assertRaisesRegex(Refusal, "No confirmed pre-commit decision")):
                obtain._run(args)
        hook = self.root / ".git/hooks/pre-commit"
        retained = hook.read_bytes()
        hook.write_text("#!/bin/sh\necho 'graphvon pre-commit: passed' >&2\n")
        self.observe(previous, message, status=2)
        hook.write_bytes(retained)
        # Restoring bytes does not restore the journal's original file instance.
        self.observe(previous, message, status=2)


if __name__ == "__main__":
    unittest.main()
