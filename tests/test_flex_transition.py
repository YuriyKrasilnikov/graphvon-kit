"""Release changes with independent project materials and selected controls."""

import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import tarfile
import unittest
from unittest.mock import patch

import test_transition as pair
from graphvon import recovery, transition


def reference(path):
    return {"path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


class FlexibleTransferTests(pair._Recipients):
    @classmethod
    def setUpClass(cls):
        cls.kits = {pair.OLD: pair.kit(pair.OLD, "a"), pair.NEW: pair.kit(pair.NEW, "b")}

    def project_selection(self):
        method = self.root / "practice.toml"
        method.write_text(pair.METHOD)
        skill = self.root / "reports.md"
        skill.write_text("# Saved reports\nCheck the declared format before reading.\n")
        form = self.root / "report.md"
        form.write_text("# Report\n")
        self.select_materials(method=method.name, skills={"check-saved-reports": reference(skill)},
                              templates={"report": reference(form)})
        return method, skill, form

    def test_project_only_keeps_files_across_interruption_and_return(self):
        paths = self.project_selection()
        before = list(map(pair.observed, paths))
        for reverse, version in ((False, pair.NEW), (True, pair.OLD)):
            compared = self.switch("compare", reverse=reverse)["items"]
            self.assertEqual(set(compared), {"method", "skill:check-saved-reports", "template:report"})
            self.assertFalse(compared["template:report"]["supplier_changed"])
            plan = self.switch(reverse=reverse)
            self.assertEqual({row["action"] for row in plan["effects"]}, {"retain project"})
            if not reverse:
                self.interrupt_after_intent(plan)
                plan = self.switch()
                self.assertEqual(plan["operation"], "resume")
            self.assertEqual(self.approve(plan, reverse=reverse)["status"], "done")
            self.assertEqual(self.switch(reverse=reverse)["status"], "unchanged")
            self.assertEqual(self.adopt(version, "verify")["status"], "prepared")
            self.assertEqual(list(map(pair.observed, paths)), before)
            self.assertFalse((self.root / ".graphvon/GRAPHVON-LICENSE").exists())

    def test_pin_change_and_loss_never_replace_project_files(self):
        _, skill, form = self.project_selection()
        plan = self.switch()
        skill.write_text("New project decision\n")
        for update in ("stale reference", "new reference", "missing form"):
            with self.subTest(update=update):
                if update == "new reference":
                    selection = json.loads(self.profile.read_text())
                    selection["skills"]["check-saved-reports"] = reference(skill)
                    self.profile.write_text(json.dumps(selection))
                elif update == "missing form":
                    skill.write_text("# Saved reports\nCheck the declared format before reading.\n")
                    selection["skills"]["check-saved-reports"] = reference(skill)
                    self.profile.write_text(json.dumps(selection))
                    form.unlink()
                before = self.snapshot()
                self.assertEqual(self.switch(status=2)["status"], "held")
                self.approve(plan, status=2)
                self.assertEqual(self.snapshot(), before)

    def check_profile(self, handlers, codex):
        self.run_process(["git", "init", "-q", "--template="])
        if codex:
            self.client_settings = self.base / "inventory.json"
            self.client_settings.write_text(json.dumps({
                "version": 1, "settings": {"user": str(self.base / "client/hooks.json")}, "reviewed": [],
            }))
        form = self.root / "report.md"
        form.write_text("# Local report\n")
        saved = pair.observed(form)
        self.profile.write_text(json.dumps({
            "version": 1, "skills": {}, "templates": {"report": reference(form)},
            "handlers": handlers, "codex": codex,
        }))
        plan = self.adopt(pair.OLD, "plan")
        self.adopt(pair.OLD, "apply", "--coordinated", "--plan", plan["plan_id"])
        for reverse, version in ((False, pair.NEW), (True, pair.OLD)):
            preview = self.switch(reverse=reverse)
            self.assertFalse(preview["git_pair"])
            result = self.approve(preview, reverse=reverse)
            self.assertIsNotNone(result["verification"]["profile"])
            self.assertEqual(self.adopt(version, "verify")["status"], "prepared")
            profile = json.loads((self.state.parent / "profile.json").read_bytes())
            self.assertEqual(set(profile["selected_events"]), set(handlers))
            self.assertEqual(profile["project_templates"], {"report": reference(form)["sha256"]})
            self.assertEqual(pair.observed(form), saved)
            for event in ("pre-commit", "commit-msg"):
                self.assertEqual((self.root / ".git/hooks" / event).exists(), event in handlers)

    def test_one_event(self):
        self.check_profile({"commit-msg": None}, False)

    def test_client_without_git_events(self):
        self.check_profile({}, True)


class ClientSelectionTests(unittest.TestCase):
    def test_newer_client_for_each_direction_without_extending_recovery(self):
        current = "a" * 64
        previous = transition.DIRECT_050
        self.assertNotIn(previous, transition._DIRECT_04)
        for older, newer in ((previous, current), (transition.DIRECT_041, previous),
                             (transition._MATERIAL_MANIFEST, previous)):
            self.assertTrue(transition._reverse_transition(newer, older))
            self.assertFalse(transition._reverse_transition(older, newer))
        self.assertFalse(transition._reverse_transition(current, "b" * 64))


class _PublishedTransfer(pair._Recipients):
    destination = pair.NEW
    earlier = True

    @classmethod
    def setUpClass(cls):
        data = Path(os.environ[cls.archive]).read_bytes()
        if hashlib.sha256(data).hexdigest() != cls.expected:
            raise ValueError("Supply the original published archive.")
        with tarfile.open(fileobj=BytesIO(data), mode="r:") as archive:
            files = {p.name: archive.extractfile(p).read() for p in archive if p.isfile()}
        cls.kits = {pair.OLD: (json.loads(files["manifest.json"])["wheel"], files),
                    pair.NEW: pair.kit(cls.destination, "b", original_materials=True)}

    def check_published(self):
        self.run_process(["git", "init", "-q", "--template="])
        self.profile.write_text(json.dumps({"version": 1, "codex": False}))
        preview = self.adopt(pair.OLD, "plan")
        self.adopt(pair.OLD, "apply", "--plan", preview["plan_id"], "--coordinated")
        hook = self.root / ".git/hooks/commit-msg"
        replacement = hook.with_suffix(".new")
        shutil.copy2(hook, replacement)
        replacement.replace(hook)
        before = pair.observed(hook)
        inputs = (self.root, self.bundle[pair.OLD], self.python[pair.OLD], self.profile, None)
        with patch.dict(os.environ, self.env, clear=True):
            offer = recovery.recover(*inputs, None, False)
            self.assertEqual(set(offer["source"]["review"]), {"commit-msg"})
            result = recovery.recover(*inputs, offer["plan_id"], True)
            self.assertEqual(result["status"], "accepted")
        self.assertEqual(pair.observed(hook), before)
        self.assertEqual(self.adopt(pair.OLD, "verify")["status"], "prepared")
        for reverse, version in ((False, pair.NEW), (True, pair.OLD)):
            self.assertEqual(self.switch("compare", reverse=reverse)["status"], "compared")
            plan = self.switch(reverse=reverse)
            self.assertEqual(self.approve(plan, reverse=reverse)["status"], "done")
            self.assertEqual(self.adopt(version, "verify")["status"], "prepared")


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_040_ARCHIVE"), "Supply the published 0.4.0 kit")
class Published040Tests(_PublishedTransfer):
    archive = "GRAPHVON_TEST_040_ARCHIVE"
    expected = "fe63c529b7d90540cfe1713ec066c09be4e6cc8299ca3d090e4288a4b7bf4c6f"

    def test_recover_and_return(self):
        self.check_published()


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_050_ARCHIVE"), "Supply the published 0.5.0 kit")
class Published050Tests(_PublishedTransfer):
    archive = "GRAPHVON_TEST_050_ARCHIVE"
    expected = "ebed3b5f44ee390a65adaef9970789134cd62aa83e24a9291fe2ee6c6953cf83"
    destination = "0.5.1"

    def test_switch_and_return_with_project_form(self):
        self.run_process(["git", "init", "-q", "--template="])
        form = self.root / "report.md"
        form.write_text("# Saved report\n")
        original = pair.observed(form)
        self.profile.write_text(json.dumps({
            "version": 1, "codex": False, "templates": {"report": reference(form)},
        }))
        preview = self.adopt(pair.OLD, "plan")
        self.adopt(pair.OLD, "apply", "--plan", preview["plan_id"], "--coordinated")
        for reverse, version in ((False, pair.NEW), (True, pair.OLD)):
            plan = self.switch(reverse=reverse)
            self.assertTrue(plan["git_pair"])
            self.assertEqual(self.approve(plan, reverse=reverse)["status"], "done")
            self.assertEqual(self.switch(reverse=reverse)["status"], "unchanged")
            self.assertEqual(self.adopt(version, "verify")["status"], "prepared")
            self.assertEqual(pair.observed(form), original)


@unittest.skipUnless(os.environ.get("GRAPHVON_TEST_041_ARCHIVE"), "Supply the published 0.4.1 kit")
class Published041Tests(_PublishedTransfer):
    archive = "GRAPHVON_TEST_041_ARCHIVE"
    expected = "91700cc24ee57ef85dcf50f3435adb31038d03ca6ae5a5e6d90834619628617b"

    def test_recover_and_return(self):
        self.check_published()
