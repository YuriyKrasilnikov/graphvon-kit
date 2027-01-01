"""Actual pre-push launchers in disposable pinned installations, without Git sends."""

from dataclasses import asdict
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import test_obtain as entry
    from test_upgrade_compat import published_alpha
    from graphvon import push_installation
    from graphvon.contracts import Refusal
finally:
    del sys.path[0]


PRIOR = "0.6.2a4"
CURRENT = "0.6.2a6"
published = unittest.skipUnless(os.environ.get("GRAPHVON_TEST_062A4_ARCHIVE"), "Supply the fourth Alpha")


class PushUpgradeTests(unittest.TestCase):
    git = entry.ObtainTests.git
    supply_release = entry.ObtainTests.supply_release
    install_preview = entry.EarlierObtainTests.install_preview

    @classmethod
    def setUpClass(cls):
        cls.candidate = entry.fixture(CURRENT, True)

    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.base / "checkout"
        self.supply = self.base / "offline"
        home = self.base / "user"
        tools = self.base / "tools"
        self.storage = home / ".local/share/graphvon/releases"
        for folder in (self.supply, home, tools):
            folder.mkdir(mode=0o700)
        for name in ("uv", "git"):
            (tools / name).symlink_to(shutil.which(name))
        if wheel := os.environ.get("GRAPHVON_TEST_PYYAML_WHEEL"):
            shutil.copyfile(wheel, self.supply / Path(wheel).name)
            cache = self.base / "cache"
        else:
            cache = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()
        self.env = {
            "HOME": str(home), "PATH": str(tools), "GIT_OPTIONAL_LOCKS": "0",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_NO_LAZY_FETCH": "1",
            "UV_OFFLINE": "1", "UV_CACHE_DIR": str(cache), "UV_PYTHON_DOWNLOADS": "never",
            "LC_ALL": "C", "TMPDIR": str(self.base), "CODEX_HOME": str(home / ".codex"),
        }
        self.git(self.base, "init", "-q", "--template=", "--object-format=sha1", str(self.root))
        self.gitdir = self.root / ".git"
        self.binding = self.gitdir / "graphvon/push-binding.json"
        self.hook = self.gitdir / "hooks/pre-push"
        self.message = self.base / "message"
        self.message.write_text("Verify the selected handlers\n")
        self.policy = self.base / "policy.json"
        sources = [dict(locator="Local decision", description="Exercise destination checks")]
        self.policy.write_text(json.dumps(dict(
            version=1, checkout=str(self.root), destinations="all", owner="project", authority=sources,
            protected_literals=[dict(id="restricted", value="reserved-name", owner="project",
                                     sources=sources, applicability="all", retirement_condition="withdrawal")],
        )))
        self.records = {}
        self.clients = {}
        self.expected = {}

    def command(self, *argv, code=0, data=""):
        result = subprocess.run(argv, cwd=self.root, env=self.env, text=True, input=data,
                                capture_output=True, timeout=300)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def client(self, version):
        if version not in self.clients:
            if version == PRIOR:
                record, self.preview = published_alpha(PRIOR)
                self.supply_release(self.preview)
            else:
                self.assertEqual(version, CURRENT)
                self.preview = self.candidate
                record = self.supply_release(self.preview)
            self.records[version] = record
            self.expected[version] = asdict(entry.obtain.Release.select(self.preview[0], version, True))
            _, self.clients[version] = self.install_preview(self.base / version, version)
        return self.clients[version]

    def target(self, version):
        self.client(version)
        return ("--preview", version, "--record", self.records[version], "--offline", self.supply)

    def obtain(self, version, *args, **kwargs):
        return self.command(self.client(version), "-IB", "-m", "graphvon.obtain", *args, **kwargs)

    def install(self, version):
        result = self.obtain(version, *self.target(version), "--git", "--apply", data="apply\n", code=1)
        self.assertIn("Missing from the staged tree", result.stderr)
        self.git(self.root, "add", "--", ".graphvon")
        self.initial, = self.storage.iterdir()
        python = self.initial / "venv/bin/python"
        request = dict(version=1, checkout=str(self.root), policy=str(self.policy), intent="create")
        response = self.command(python, "-IB", "-m", "graphvon.push_check", "install", data=json.dumps(request))
        self.original = json.loads(self.binding.read_bytes())
        self.assertEqual(json.loads(response.stdout)["installation_id"], self.original["installation_id"])
        self.policy_file = entry.obtain.read(self.policy)
        self.assert_binding(python)
        self.check(version)

    def assert_binding(self, python):
        state = push_installation.inspect_binding(self.root, self.gitdir, self.gitdir, self.hook)
        self.assertEqual(state["python"], str(python))
        self.assertEqual(json.loads(self.binding.read_bytes()),
                         dict(self.original, launcher_sha256=entry.build.sha256(self.hook.read_bytes())))
        self.assertTrue(entry.obtain.same_file(entry.obtain.read(self.policy), self.policy_file))

    def check(self, version, *, code=0):
        for op, suffix in (("--check-git", ("--message", self.message)), ("--check-update", ())):
            result = self.obtain(version, op, *self.target(version), *suffix, code=code)
            if code:
                self.assertIn("retained installation changed", result.stderr)

    def exercise(self, *, deny=False):
        self.assertNotIn("PYTHONDONTWRITEBYTECODE", self.env)
        if deny:
            # The destination policy is checked before opening a source object.
            line = f"refs/heads/test {'a' * 40} refs/heads/reserved-name {'0' * 40}\n"
            result = self.command(self.hook, "origin", ".", data=line, code=1)
        else:
            result = self.command("git", "hook", "run", "pre-push", "--", "origin", ".")
        report = json.loads((result.stdout or result.stderr).strip())
        self.assertTrue(report["installation_verified"])
        self.assertEqual(report["status"], "literal_found" if deny else "checked")
        if deny:
            self.assertEqual(report["category"], "destination_ref")

    def unchanged(self, version, *homes):
        before = [entry.snapshot(home) for home in homes]
        for denied in (False, True):
            self.exercise(deny=denied)
            self.check(version)
            self.assertEqual([entry.snapshot(home) for home in homes], before)

    def damage(self):
        self.install(PRIOR)
        before = entry.snapshot(self.initial)
        self.exercise()
        after = entry.snapshot(self.initial)
        additions = after.keys() - before.keys()
        self.assertTrue(any(name.endswith(".pyc") for name in additions))
        self.assertTrue(all("__pycache__" in Path(name).parts for name in additions))
        self.assertEqual(before["pin.json"], after["pin.json"])
        self.assertNotEqual(entry.obtain._seal(self.initial), json.loads(
            (self.initial / "pin.json").read_bytes())["seal"])
        self.check(PRIOR, code=2)
        self.assertEqual(entry.snapshot(self.initial), after)

    def admission(self, version, *, code):
        requirements = self.base / "requirements.json"
        if not requirements.exists():
            requirements.write_text(json.dumps(dict(version=1, roles=[
                "cli", "method", "pre-commit", "commit-msg", "pre-push",
            ], cases=[])))
        return self.obtain(CURRENT, "--full-upgrade", *self.target(version), "--requirements", requirements,
                           "--push-owner", "--coordinated", data="upgrade\n", code=code)

    @published
    def test_return_keeps_a_verified_independent_sender_for_the_earlier_pin(self):
        self.install(PRIOR)
        original = entry.snapshot(self.initial)
        changed = self.admission(CURRENT, code=1)
        report = json.loads(changed.stdout.splitlines()[-1])
        sender = report["roles"]["pre-push"]
        self.assertEqual(report["status"], "upgrade pending")
        self.assertFalse(report["complete"])
        self.assertTrue(sender["matches_target"])
        self.assertEqual(sender["version"], CURRENT)
        choice = entry.obtain._Choice.load(self.initial)
        updated = choice.home(choice.active)
        self.assertEqual(entry.obtain._record(updated, "pin.json")["release"], self.expected[CURRENT])
        self.assert_binding(updated / "venv/bin/python")
        self.assertEqual(entry.snapshot(self.initial), original)
        self.unchanged(CURRENT, self.initial, updated)

        installed = entry.snapshot(self.storage), entry.snapshot(self.gitdir)
        stopped = self.admission(PRIOR, code=2)
        self.assertIn("pre-push", stopped.stderr)
        self.assertIn("omit --push-owner", stopped.stderr.lower())
        self.assertNotIn("--switch", stopped.stderr)
        self.assertEqual((entry.snapshot(self.storage), entry.snapshot(self.gitdir)), installed)

        sender_files = [entry.obtain.read(path) for path in (self.hook, self.binding)]
        returned = self.obtain(CURRENT, "--full-upgrade", *self.target(PRIOR),
                               "--requirements", self.base / "requirements.json", "--coordinated",
                               data="upgrade\n", code=1)
        reports = [json.loads(line) for line in returned.stdout.splitlines() if line.startswith("{")]
        preview, = [row for row in reports if "before" in row and "held" in row]
        result = reports[-1]
        self.assertEqual(result["release"], self.expected[PRIOR])
        self.assertEqual(result["status"], "upgrade pending")
        self.assertFalse(result["complete"])
        advice = result["held"]["pre-push"]
        self.assertIsInstance(advice, str)
        self.assertIn("Keep the independent sender", advice)
        self.assertNotIn("--push-owner", advice)
        self.assertNotIn("--switch", advice)
        for stage, envelope, report in (("preview", preview, preview["before"]), ("result", result, result)):
            with self.subTest(stage=stage):
                self.assertEqual(envelope["held"]["pre-push"], advice)
                self.assertEqual(report["roles"]["pre-push"]["next"], advice)
                self.assertEqual(report["pending"]["pre-push"], advice)
        self.assertFalse(result["roles"]["pre-push"]["matches_target"])
        self.assertEqual(result["roles"]["pre-push"]["version"], CURRENT)
        for path, prior in zip((self.hook, self.binding), sender_files):
            self.assertTrue(entry.obtain.same_file(prior, entry.obtain.read(path)), path)
        self.assertEqual(entry.obtain._Choice.load(self.initial).active, "initial")
        self.assertEqual(entry.snapshot(self.initial), original)
        self.assert_binding(updated / "venv/bin/python")
        self.unchanged(PRIOR, self.initial, updated)

    @published
    def test_the_earlier_launcher_can_invalidate_its_own_pin(self):
        self.damage()

    def test_new_installation_keeps_its_pin_on_both_verdicts(self):
        self.install(CURRENT)
        self.unchanged(CURRENT, self.initial)
        peer = self.base / "peer"
        self.git(self.root, "worktree", "add", "--orphan", "--quiet", str(peer))
        before = entry.snapshot(self.initial)
        result = self.git(peer, "hook", "run", "pre-push", "--", "origin", ".")
        reply = json.loads(result.stdout or result.stderr)
        self.assertEqual(reply["status"], "not_adopted")
        self.assertFalse(reply["installation_verified"])
        self.assertEqual(entry.snapshot(self.initial), before)
        self.policy.write_bytes(self.policy.read_bytes() + b"\n")
        with self.assertRaises(Refusal):
            push_installation.inspect_binding(self.root, self.gitdir, self.gitdir, self.hook)

    @published
    def test_foreign_edit_cannot_be_adopted_as_an_earlier_launcher(self):
        self.install(PRIOR)
        self.hook.write_bytes(self.hook.read_bytes() + b"\n")
        before = entry.snapshot(self.storage), entry.snapshot(self.gitdir)
        with self.assertRaises(Refusal):
            push_installation.plan_transfer(self.root, self.gitdir, self.gitdir, self.client(CURRENT))
        self.assertEqual((entry.snapshot(self.storage), entry.snapshot(self.gitdir)), before)


if __name__ == "__main__":
    unittest.main()
