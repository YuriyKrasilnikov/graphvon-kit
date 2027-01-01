"""Manage only explicitly admitted local checkouts, including linked Git members."""

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SOURCE))
try:
    from graphvon import feedback_store, manage_store
    from graphvon.contracts import Refusal
    from graphvon.manage_store import Store
finally:
    del sys.path[0]


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.base / "home"
        self.home.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, {
            "HOME": str(self.home), "PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_OPTIONAL_LOCKS": "0",
        }, clear=True))
        self.root = self.base / "πроект"
        self.other = self.base / "neighbor"
        for root in (self.root, self.other):
            self.init(root)
        self.store = Store()

    @staticmethod
    def init(root):
        subprocess.run(["git", "init", "-q", "--template=", root], check=True)

    def first(self, grants=("status",), **kwargs):
        return self.store.register(self.root, "Мой проект", grants=list(grants),
                                   groups=["工場", "Проверка 1"], **kwargs)

    def test_visibility_is_not_an_operation_or_inferred_from_installation(self):
        self.assertEqual(self.store.entries(), [])
        self.assertFalse(any(self.home.iterdir()))
        feedback_store.configure(self.other, "enable")
        feedback_store.configure(self.other, "grant")
        self.assertEqual(self.store.entries(), [])
        with patch.object(subprocess, "run", side_effect=AssertionError("unexpected execution")):
            entry = self.first([])
            self.assertEqual(Store().entries(), [entry])
            self.assertEqual(entry["groups"], ["工場", "Проверка 1"])
            Store().verify(json.loads(json.dumps(entry)))
            for grant in ("status", "feedback", "update", "shared", "push", "unknown"):
                with self.assertRaises(Refusal):
                    self.store.verify(entry, grant)
            self.assertEqual(self.store.detach(self.root), entry)
        self.assertEqual(Store().entries(), [])
        self.assertEqual([p.name for p in self.root.iterdir()], [".git"])
        self.assertTrue(feedback_store.read(self.other)["review"])

    def test_renewal_invalidates_plans_even_if_the_decision_is_repeated(self):
        args = dict(channel="stable", settings={"profile": str(self.base / "profile.json")})
        old = self.first(["update", "status"], **args)
        self.store.verify(old, "update")
        replacement = self.first(["update", "status"], **args)
        self.assertNotEqual(old["generation"], replacement["generation"])
        with self.assertRaises(Refusal):
            Store().verify(old, "update")
        current = self.first()
        self.assertEqual((current["channel"], current["settings"]), ("any", {}))
        for entry in (replacement, current, dict(current, grants=["status", "update"]),
                      dict(current, groups=[]), dict(current, root=str(self.other))):
            with self.assertRaises(Refusal):
                Store().verify(entry, "update")
        self.store.detach(self.root)
        with self.assertRaises(Refusal):
            with Store().authorize(current, "status"):
                self.fail("withdrawn project admitted")

    def test_admission_holds_one_decision_and_releases_on_caller_failure(self):
        a = self.first()
        b = self.store.register(self.other, "二", grants=["push"], groups=["工場"])
        with self.assertRaisesRegex(OSError, "caller"):
            with self.store.authorize(a, "status"):
                Store().verify(a)
                with self.assertRaises(Refusal):
                    Store().detach(self.root)
                with self.assertRaises(Refusal):
                    self.first([])
                self.assertEqual(Store().detach(self.other), b)
                raise OSError("caller")
        self.store.detach(self.root)
        self.assertEqual(self.store.entries(), [])

    def test_missing_moved_and_recreated_checkout_remain_listed_but_unavailable(self):
        old = self.first(["update"])
        other = self.store.register(self.other, "neighbor", grants=["status"], groups=[])
        self.root.rename(self.base / "moved")
        for create in (False, True):
            if create:
                self.init(self.root)
            self.assertIn(old, Store().entries())
            with self.assertRaises(Refusal):
                Store().verify(old, "update")
            with self.assertRaises(Refusal):
                Store().detach(self.root)
            Store().verify(other, "status")
        self.assertIn(old, self.store.entries())

    def test_replacing_just_git_or_using_nonroot_or_alias_is_refused(self):
        project = self.first()
        alias = self.base / "alias"
        alias.symlink_to(self.root)
        child = self.root / "nested"
        child.mkdir()
        self.store.verify(project, "status")
        for path in (child, alias):
            with self.assertRaises(Refusal):
                self.store.register(path, "other", grants=[], groups=[])
        (self.root / ".git").rename(self.base / "previous")
        self.init(self.root)
        with self.assertRaises(Refusal):
            self.store.verify(project)

    def test_common_directory_does_not_confer_membership(self):
        # A minimal linked Git layout. Do not create a real secondary worktree.
        common = self.root / ".git"
        git = common / "worktrees/member"
        linked = self.base / "member"
        linked.mkdir()
        git.mkdir(parents=True)
        (linked / ".git").write_text(f"gitdir: {git}\n")
        (git / "HEAD").write_text("ref: refs/heads/example\n")
        (git / "commondir").write_text("../..\n")
        (git / "gitdir").write_text(f"{linked / '.git'}\n")
        original = self.first(["shared"])
        self.assertEqual(self.store.entries(), [original])
        member = self.store.register(linked, "member", grants=[], groups=[])
        self.assertEqual(member["common"], original["common"])
        self.assertEqual(member["git_dir"], str(git))
        with self.assertRaises(Refusal):
            self.store.verify(member, "shared")
        self.store.verify(member)
        (git / "gitdir").write_text(f"{self.other / '.git'}\n")
        with self.assertRaises(Refusal):
            self.store.verify(member)
        self.store.verify(original, "shared")

    def test_invalid_inputs_and_duplicate_names_never_broaden_access(self):
        first = self.first()
        for changes in (
                {"name": first["name"]}, {"name": " "}, {"name": "x\n"}, {"name": "\u202eabc"},
                {"groups": ["a", "a"]}, {"groups": ["x\u0000y"]}, {"grants": ["unknown"]},
                {"grants": ["push", "push"]}, {"grants": "update"}, {"channel": "all"},
                {"settings": {"other": "/outside"}}, {"settings": {"feedback_python": "relative"}},
                {"settings": {"profile": "/unknown/../file"}}, {"settings": {"from_python": 5}}):
            with self.subTest(changes=changes), self.assertRaises(Refusal):
                self.store.register(self.other, **dict(dict(name="B", groups=[], grants=[]), **changes))
        self.assertEqual(self.store.entries(), [first])

    def test_owner_only_outside_git_and_refusal_on_record_damage(self):
        with patch.dict(os.environ, HOME=str(self.root)):
            with self.assertRaises(Refusal):
                self.first()
            self.assertFalse((self.root / ".local").exists())
        (self.home / ".local").symlink_to(self.other)
        with self.assertRaises(Refusal):
            self.first()
        (self.home / ".local").unlink()
        item = self.first()
        folder = self.store.directory()
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)
        record, = folder.rglob("*.json")
        self.assertEqual(stat.S_IMODE(record.stat().st_mode), 0o600)
        record.chmod(0o644)
        with self.assertRaises(Refusal):
            Store().verify(item)
        record.chmod(0o600)
        link = self.base / "link"
        os.link(record, link)
        with self.assertRaises(Refusal):
            Store().entries()
        link.unlink()
        record.write_bytes(b"{")
        with self.assertRaises(Refusal):
            Store().entries()
        with self.assertRaises(Refusal):
            Store().verify(item)


if __name__ == "__main__":
    unittest.main()
