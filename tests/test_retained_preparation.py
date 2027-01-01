"""Offline metadata comparison when an older release preparation survives."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict, replace
import errno
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlunsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
try:
    from graphvon import obtain
    from graphvon.adoption_state import Entry, File
finally:
    del sys.path[0]


class RetainedPreparationTests(unittest.TestCase):
    """Keep storage synthetic. Parse the marker, supplied commands and CLI output."""

    def setUp(self):
        root = Path("/fixture/tree")
        git = root / ".git"
        slots = {event: git / "hooks" / event for event in obtain.EVENTS}
        self.checkout = obtain.Checkout(root, git, git / "profile.json", slots, False, False, git, (root,))
        home = Path("/fixture/home")
        self.initial = home / ".local/share/graphvon/releases/scope"
        self.pin = "3" * 64
        self.retained = obtain.Release("0.5.1", True, "a" * 40, "b" * 64, "c" * 64)
        self.target = obtain.Release("0.6.0", False, "d" * 40, "e" * 64, "f" * 64)
        self.installed = obtain.Installation(self.initial, self.retained, "4" * 64, 91)
        self.bundle = SimpleNamespace(version="0.5.1", revision="a" * 40, sha=obtain.DIRECT_051,
                                      source=lambda name: File((ROOT / name).read_bytes(), 0o755))
        self.journal = Mock(legacy=False)
        self.journal.entries = {"method": SimpleNamespace(
            version=self.bundle.version, revision=self.bundle.revision, release=self.bundle.sha)}
        self.files = {}
        self.stage = None
        self.directory = (1, 2, "5" * 64)
        self.python = "/fixture/other user's installation/bin/python"

        def stub(owner, name, **kwargs):
            return self.enterContext(patch.object(owner, name, **kwargs))

        stub(Path, "home", return_value=home)
        stub(obtain.Checkout, "discover", return_value=self.checkout)
        stub(obtain, "_scope", return_value="scope")
        stub(obtain, "_hold", return_value=91)
        stub(obtain, "_private")
        stub(obtain, "_directory", return_value=self.directory)
        stub(obtain, "_directory_birth", return_value=self.directory[2])
        stub(obtain, "inspect_destination")
        stub(obtain, "missing_parents", side_effect=lambda path: (
            [path.parent] if self.stage is None and path.name == "choice.json" else []))
        stub(obtain, "read", side_effect=self.files.get)
        stub(obtain.os, "listxattr", return_value=[])
        stub(obtain.os, "listdir", return_value=[])

        def marker(*args, **kwargs):
            if self.stage is None:
                raise OSError(errno.ENODATA, "No preparation")
            return self.stage

        stub(obtain.os, "getxattr", side_effect=marker)
        stub(obtain.os, "access", side_effect=lambda slot, mode: slot in slots.values())
        stub(obtain, "_git", return_value=b"")
        stub(obtain, "_pinned", return_value=self.installed)
        stub(obtain, "_pin_identity", return_value=self.pin)
        stub(obtain, "_supply", return_value=(self.installed, self.bundle, File(b"pin", 0o600, self.pin)))
        stub(obtain, "Journal", return_value=self.journal)
        stub(obtain, "_git_selection", return_value=SimpleNamespace(handlers=dict.fromkeys(obtain.EVENTS)))
        stub(obtain, "_check_migration", return_value=self.retained)
        self.settled = stub(obtain, "_settled", return_value="binding")
        stub(obtain, "_entry_identity", return_value={})
        for owner, names in ((obtain, ("_save_record", "_write", "_switch", "_github", "_lookup")),
                             (obtain.os, ("setxattr", "removexattr", "unlink", "rename", "mkdir")),
                             (obtain.subprocess, ("Popen",))):
            for name in names:
                stub(owner, name, side_effect=AssertionError(f"Unexpected operation: {name}"))

    def interrupt(self):
        self.stage = obtain.canonical_json({
            "scope": obtain.content_digest([self.initial.name, self.directory]),
            "source": self.pin, "release": asdict(self.target), "directory": None, "seal": None,
        }).encode()

    def direct(self, *, second_python=None):
        method = SimpleNamespace(version="0.6.2a1", revision="9" * 40, release="8" * 64, phase="installed")
        self.journal.entries["method"] = method
        self.settled.side_effect = obtain.Refusal("The direct installation differs from the pin.")
        handlers = {}
        for event, path in self.checkout.slots.items():
            name = "integrations/git/" + event
            supplied = self.bundle.source(name)
            python = second_python if event == "commit-msg" and second_python else self.python
            hook = obtain._git_hook(event, supplied, python)
            self.files[path] = replace(hook, stamp=obtain.digest(hook.data))
            handlers[event] = {"path": str(path), "sha256": obtain.digest(hook.data)}
            self.journal.entries[event] = Entry(
                target="hooks/" + event, owner="graphvon", source=name, version=method.version,
                revision=method.revision, release=method.release, choice="7" * 64, dependencies={},
                prior=None, supplied=supplied.identity(), installed=hook.identity(), observed=hook.identity(),
                phase="installed", published=self.files[path].stamp)
        profile = {"root": str(self.checkout.root), "handlers": handlers}
        self.files[self.checkout.profile] = File(obtain.canonical_json(profile).encode(), 0o600)

    def compare(self, release, expected):
        tag = "v" + release.version
        path = f"/{obtain.REPOSITORY}/releases/tag/{tag}"
        record = {
            "tag_name": tag, "draft": False, "prerelease": release.preview,
            "html_url": urlunsplit(("https", "github.com", path, "", "")),
            "body": (f"## Verified inputs\nSource revision: {release.revision}\n"
                     f"Archive SHA-256: {release.archive_sha256}\nWheel SHA-256: {release.wheel_sha256}\n"),
        }
        source = Path("/fixture/release.json")
        self.files[source] = File(obtain.canonical_json(record).encode(), 0o600, "6" * 64)
        before = self.stage, dict(self.files)
        channel = "--preview" if release.preview else "--stable"
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = obtain.main(["--check-update", channel, release.version, "--record", str(source)])
        self.assertEqual((self.stage, self.files), before)
        self.assertEqual(code, expected, err.getvalue())
        self.assertEqual((out if expected else err).getvalue(), "")
        result = json.loads((err if expected else out).getvalue())
        if expected:
            self.assertEqual(result["status"], "unavailable")
            self.assertIn("Interrupted release preparation for 0.6.0.", result["reason"])
            self.assertIn("Retained pin 0.5.1.", result["reason"])
        return result

    def test_settled_selection_still_compares_exact_metadata(self):
        result = self.compare(self.retained, 0)
        self.assertEqual(result["status"], "current")
        self.assertEqual(result["retained"], asdict(self.retained))
        self.assertEqual(result["target"], asdict(self.retained))
        self.assertEqual(self.settled.call_count, 2)

    def test_matching_interruption_preserves_conditional_preview(self):
        self.interrupt()
        result = self.compare(self.target, 2)
        self.assertIn("If the owner confirms", result["reason"])
        self.assertIn("--switch preview", result["reason"])
        self.assertNotIn("repeat --switch", result["reason"])
        self.assertEqual(self.settled.call_count, 2)

    def test_direct_pair_and_retained_preparation_are_distinct(self):
        self.interrupt()
        self.direct()
        result = self.compare(self.target, 2)
        self.assertIn("journal records 0.6.2a1 at " + "9" * 40, result["reason"])
        self.assertIn(repr(self.python), result["reason"])
        self.assertIn("Runtime not verified", result["reason"])
        self.assertNotIn("--switch", json.dumps(result))

    def test_individually_valid_hooks_with_different_interpreters_are_unconfirmed(self):
        self.interrupt()
        self.direct(second_python="/fixture/other/bin/python")
        result = self.compare(self.target, 2)
        self.assertIn("Git interpreter unconfirmed", result["reason"])
        self.assertNotIn("select ", result["reason"])
        self.assertNotIn("--switch", json.dumps(result))
