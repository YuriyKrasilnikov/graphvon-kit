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
NEXT = "0.6.2a2"
FIRST_ARCHIVE = "5bd6c11bb43e38470e3d2a6fc75aa7c52329cebf3a014993940fc70b4c74c5af"
FIRST_MANIFEST = "2977a517b42146124a033483da6926b29d6e7bbf1dd7f4711a3aaa39f717c763"
FIRST_INPUT = os.environ.get("GRAPHVON_TEST_062A1_ARCHIVE")


@cache
def kit(version):
    if version == NEXT:
        return entry.fixture(version, True)
    if version == FIRST:
        original = entry.original_fixture(version)
        if (entry.build.sha256(original[2]) != FIRST_ARCHIVE
                or entry.build.sha256(original[1]["manifest.json"]) != FIRST_MANIFEST):
            raise ValueError("Supply the original first Alpha archive and manifest.")
        return original
    return entry.original_fixture(version)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_060_ARCHIVE"), "Supply the original stable 0.6.0 archive")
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
        self.source = self.install("0.6.0")
        self.reader = self.install(NEXT)
        plan = self.invoke(self.source, "adopt", "plan")
        result = self.invoke(self.source, "adopt", "apply", "--plan", plan["plan_id"], "--coordinated")
        self.assertEqual(result["status"], "done")
        self.assertEqual(self.invoke(self.source, "adopt", "verify")["status"], "prepared")
        self.original = self.journal()["items"]
        self.assertEqual(len(self.original), 15)
        self.assertEqual({row["version"] for row in self.original.values()}, {"0.6.0"})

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
        self.assertEqual(plan["to"]["manifest"], target[0].sha)
        result = self.invoke(target, "transition", "apply", "--plan", plan["plan_id"], "--coordinated",
                             source=source)
        self.assertEqual(result["status"], "done")
        self.settled(source, target)

    def test_current_client_commits_the_direct_transfer(self):
        self.move(self.source, self.reader)

    @unittest.skipUnless(FIRST_INPUT, "Supply the published 0.6.2a1 archive")
    def test_confirm_prior_publications_once_then_upgrade_the_client(self):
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
        self.assertEqual(new["recovery_client"]["manifest"], self.reader[0].sha)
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
