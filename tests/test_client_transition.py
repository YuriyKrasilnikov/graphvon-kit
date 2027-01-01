"""Client-only transfers with two locked Git registration records and no extra working files."""

from collections import Counter
from functools import cache
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import test_obtain as entry


FIRST = "0.6.2a1"
RECOVERY = "0.6.2a2"
THIRD = "0.6.2a3"
FOURTH = "0.6.2a4"
PREVIOUS = "0.6.2a5"
CANDIDATE = "0.6.2a6"
STABLE_INPUT = os.environ.get("GRAPHVON_TEST_060_ARCHIVE")
FIRST_INPUT = os.environ.get("GRAPHVON_TEST_062A1_ARCHIVE")
RECOVERY_INPUT = os.environ.get("GRAPHVON_TEST_062A2_ARCHIVE")
THIRD_INPUT = os.environ.get("GRAPHVON_TEST_062A3_ARCHIVE")
FOURTH_INPUT = os.environ.get("GRAPHVON_TEST_062A4_ARCHIVE")
PREVIOUS_INPUT = os.environ.get("GRAPHVON_TEST_062A5_ARCHIVE")


@cache
def kit(version):
    if version == CANDIDATE:
        return entry.fixture(version, True)
    metadata, files, archive = entry.original_fixture(version)
    if version in entry.ALPHA_INPUTS:
        actual = json.loads(entry.original_record(version).read_bytes())
        if entry.obtain.Release.select(actual, version, True) != entry.obtain.Release.select(metadata, version, True):
            raise ValueError("The saved preview record and verified archive disagree.")
        metadata = actual
    return metadata, files, archive


class ClientTransitionTests(unittest.TestCase):
    git = entry.ObtainTests.git
    install_preview = entry.EarlierObtainTests.install_preview

    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="graphvon-client-transfer-")
        self.addCleanup(scratch.cleanup)
        self.base = Path(scratch.name).resolve()
        self.root = self.base / "main"
        self.supply = self.base / "supply"
        self.supply.mkdir()
        home = self.base / "home"
        home.mkdir()
        client = self.base / "client"
        client.mkdir()
        cache_path = subprocess.check_output(["uv", "cache", "dir", "--no-config"], text=True).strip()
        if wheel := os.environ.get("GRAPHVON_TEST_PYYAML_WHEEL"):
            shutil.copyfile(wheel, self.supply / Path(wheel).name)
            cache_path = str(self.base / "cache")
        self.env = {
            "HOME": str(home), "PATH": os.environ["PATH"], "CODEX_HOME": str(client),
            "UV_CACHE_DIR": cache_path, "UV_OFFLINE": "1", "TMPDIR": str(self.base),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_OPTIONAL_LOCKS": "0",
            "PYTHONDONTWRITEBYTECODE": "1", "LC_ALL": "C",
        }
        self.git(self.base, "init", "-q", "--template=", "-b", "main", str(self.root))
        # Exercise the real multi-registration reader. This fixture cannot
        # establish that a live neighboring checkout has received an update.
        for name in ("left", "right"):
            slot = self.root / ".git/worktrees" / name
            slot.mkdir(parents=True)
            (slot / "gitdir").write_text(str(self.base / name / ".git") + "\n")
            (slot / "commondir").write_text("../..\n")
            (slot / "HEAD").write_text(f"ref: refs/heads/{name}\n")
            (slot / "locked").write_text("offline registration\n")
        self.layout = self.registrations()
        self.assertEqual(self.layout.count("worktree "), 3)
        self.selection = self.base / "selection.json"
        self.selection.write_text(json.dumps({"version": 1, "handlers": {}, "codex": True, "documents": []}))
        self.settings = self.base / "settings.json"
        self.settings.write_text(json.dumps({"version": 1, "settings": {"user": str(client / "hooks.json")},
                                             "reviewed": []}))
        self.state = self.root / ".git/graphvon/adoption/state.json"

    def start(self, version):
        self.source = self.install(version)
        plan = self.invoke(self.source, "adopt", "plan")
        result = self.invoke(self.source, "adopt", "apply", "--plan", plan["plan_id"], "--coordinated")
        self.assertEqual(result["status"], "done")
        self.assertEqual(self.invoke(self.source, "adopt", "verify")["status"], "prepared")
        self.original = self.journal()["items"]
        self.assertEqual(len(self.original), 15)
        self.assertEqual({row["version"] for row in self.original.values()}, {version})
        self.assertEqual({row["release"] for row in self.original.values()}, {self.source[0].sha})

    def registrations(self):
        return self.git(self.root, "worktree", "list", "--porcelain", "-z").stdout

    def install(self, version):
        self.preview = kit(version)
        return self.install_preview(self.base / version, version)

    def journal(self):
        return json.loads(self.state.read_bytes())

    def files(self, *, include_journal=False):
        paths = [path for path in self.root.rglob("*") if path.is_file()
                 and (include_journal or path != self.state)]
        result = {}
        for path in [*paths, self.selection, self.settings]:
            info = path.lstat()
            result[path] = (entry.build.sha256(path.read_bytes()), info.st_mode, info.st_ino, info.st_ctime_ns)
        return result

    def invoke(self, target, module, operation, *extra, source=None, recover=False, profile=None, status=0):
        bundle, python = target
        if recover:
            reader, executable = self.reader
            extra = (*extra, "--to-python", python, "--recovery-bundle", reader.folder)
        else:
            executable = python
        if source:
            extra = (*extra, "--from-python", source[1], "--from-bundle", source[0].folder)
        command = [executable, "-I", "-B", "-m", "graphvon." + module, operation, "--bundle", bundle.folder,
                   "--profile", profile or self.selection, "--codex-settings", self.settings, *extra]
        result = subprocess.run(command, cwd=self.root, env=self.env, capture_output=True, text=True,
                                stdin=subprocess.DEVNULL, timeout=300)
        self.assertEqual(result.returncode, status, result.stderr or result.stdout)
        report = json.loads(result.stderr if status else result.stdout)
        if status:
            self.assertEqual(report["status"], "held")
        return report

    def settled(self, source, target):
        bundle, python = target
        state = self.journal()
        self.assertNotIn("release_change", state)
        self.assertEqual(state["items"].keys(), self.original.keys())
        for row in state["items"].values():
            self.assertEqual((row["version"], row["revision"], row["release"], row["phase"]),
                             (bundle.version, bundle.revision, bundle.sha, "installed"))
        self.assertEqual((self.root / ".graphvon/templates/release.md").read_bytes(),
                         bundle.source("templates/release.md").data)
        self.assertIn(str(python), (self.root / ".codex/hooks.json").read_text())
        self.assertEqual(self.invoke(target, "adopt", "verify")["status"], "prepared")
        self.assertEqual(self.invoke(target, "transition", "preview", source=source)["status"], "unchanged")
        self.assertEqual(self.registrations(), self.layout)
        self.assertFalse((self.root / ".git/index").exists())
        for event in ("pre-commit", "commit-msg"):
            self.assertFalse(os.path.lexists(self.root / ".git/hooks" / event))

    def move(self, source, target):
        plan = self.invoke(target, "transition", "preview", source=source)
        self.assertEqual((plan["status"], plan["operation"]), ("ready", "apply"))
        self.assertNotIn("recovery_client", plan)
        self.assertIsNone(plan["previous_plan"])
        self.assertEqual(plan["from"]["manifest"], source[0].sha)
        self.assertEqual(plan["to"]["manifest"], target[0].sha)
        if source[0].version in entry.ALPHA_INPUTS:
            self.assertEqual(plan["migration_path"], ["0.6.2"])
        result = self.invoke(target, "transition", "apply", "--plan", plan["plan_id"], "--coordinated",
                             source=source)
        self.assertEqual(result["status"], "done")
        self.settled(source, target)

    @unittest.skipUnless(STABLE_INPUT, "Supply the original stable 0.6.0 archive")
    def test_current_client_commits_the_direct_transfer(self):
        self.start("0.6.0")
        self.move(self.source, self.install(CANDIDATE))

    @unittest.skipUnless(RECOVERY_INPUT and THIRD_INPUT, "Supply the published second and third Alphas")
    def test_published_second_alpha_uses_a_fresh_plan_to_reach_the_third_alpha(self):
        self.start(RECOVERY)
        target = self.install(THIRD)
        self.assertEqual(self.source[0].sha, entry.ALPHA2_MANIFEST)
        self.assertEqual(target[0].sha, entry.ALPHA3_MANIFEST)
        self.move(self.source, target)

    @unittest.skipUnless(THIRD_INPUT and FOURTH_INPUT, "Supply the published third and fourth Alphas")
    def test_published_third_alpha_uses_a_fresh_plan_to_reach_the_fourth_alpha(self):
        self.start(THIRD)
        target = self.install(FOURTH)
        self.assertEqual(self.source[0].sha, entry.ALPHA3_MANIFEST)
        self.assertEqual(target[0].sha, entry.ALPHA4_MANIFEST)
        self.move(self.source, target)

    @unittest.skipUnless(FOURTH_INPUT and PREVIOUS_INPUT, "Supply the published fourth and fifth Alphas")
    def test_published_fourth_alpha_uses_a_fresh_plan_to_reach_the_fifth_alpha(self):
        self.start(FOURTH)
        target = self.install(PREVIOUS)
        self.assertEqual(self.source[0].sha, entry.ALPHA4_MANIFEST)
        self.assertEqual(target[0].sha, entry.ALPHA5_MANIFEST)
        self.move(self.source, target)

    @unittest.skipUnless(PREVIOUS_INPUT, "Supply the published fifth Alpha")
    def test_published_fifth_alpha_uses_a_fresh_plan_to_reach_the_sixth_alpha(self):
        self.start(PREVIOUS)
        candidate = self.install(CANDIDATE)
        self.assertEqual(self.source[0].sha, entry.ALPHA5_MANIFEST)
        self.assertEqual(candidate[0].version, CANDIDATE)
        self.move(self.source, candidate)

    @unittest.skipUnless(STABLE_INPUT and FIRST_INPUT and RECOVERY_INPUT,
                         "Supply stable 0.6.0 and the original first and second Alphas")
    def test_confirm_prior_publications_once_then_upgrade_the_client(self):
        self.start("0.6.0")
        self.reader = self.install(RECOVERY)
        target = self.install(FIRST)
        pending = self.invoke(target, "transition", "preview", source=self.source)
        self.assertEqual((pending["status"], pending["operation"]), ("ready", "apply"))
        before = self.files()
        failed = self.invoke(target, "transition", "apply", "--plan", pending["plan_id"], "--coordinated",
                             source=self.source, status=2)
        self.assertIn("both providers", failed["reason"])
        journal = self.journal()
        self.assertEqual(journal["items"], self.original)
        intent = journal["release_change"]
        self.assertEqual(intent["plan"], pending["plan_id"])
        self.assertEqual(set(intent["files"]), {"codex", "template:release"})
        written = self.files()
        self.assertEqual(before.keys(), written.keys())
        self.assertEqual({k for k in before if written[k] != before[k]},
                         {self.root / ".codex/hooks.json", self.root / ".graphvon/templates/release.md"})
        unchanged = self.files(include_journal=True)
        old = self.invoke(target, "transition", "preview", source=self.source)
        self.assertEqual((old["status"], old["operation"]), ("ready", "resume"))
        request = {"source": self.source, "recover": True}
        new = self.invoke(target, "transition", "preview", **request)
        self.assertEqual((new["status"], new["operation"]), ("ready", "resume"))
        self.assertEqual(new["recovery_client"]["version"], RECOVERY)
        self.assertEqual(new["recovery_client"]["manifest"], entry.ALPHA2_MANIFEST)
        self.assertEqual(Path(new["recovery_client"]["python"]), self.reader[1])
        self.assertEqual((new["to"]["version"], new["to"]["manifest"]), (FIRST, entry.ALPHA_MANIFEST))
        wrong_target = self.invoke(self.reader, "transition", "preview", status=2, **request)
        self.assertIn("original direct client transfer", wrong_target["reason"])
        self.assertEqual(self.files(include_journal=True), unchanged)
        self.assertEqual(new["previous_plan"], pending["plan_id"])
        self.assertNotEqual(new["plan_id"], old["plan_id"])
        for plan in (old, new):
            self.assertEqual(Counter(row["action"] for row in plan["effects"]), {"confirm": 2, "reuse": 13})
            self.assertEqual({row["item"] for row in plan["effects"] if row["action"] == "confirm"},
                             {"codex", "template:release"})
        changed = self.base / "different.json"
        changed.write_text(json.dumps({**json.loads(self.selection.read_bytes()), "codex": False}))
        altered = self.invoke(target, "transition", "preview", profile=changed, status=2, **request)
        self.assertIn("original profile", altered["reason"])
        self.assertEqual(self.files(include_journal=True), unchanged)
        stale = self.invoke(target, "transition", "resume", "--plan", old["plan_id"], "--coordinated",
                            status=2, **request)
        self.assertIn("approved operation", stale["reason"])
        self.assertEqual(self.files(include_journal=True), unchanged)
        done = self.invoke(target, "transition", "resume", "--plan", new["plan_id"], "--coordinated", **request)
        self.assertEqual(done["status"], "done")
        self.assertEqual(self.files(), written)
        self.settled(self.source, target)
        final = self.files(include_journal=True)
        self.invoke(target, "transition", "preview", status=2, **request)
        self.assertEqual(self.files(include_journal=True), final)
        self.move(target, self.reader)
