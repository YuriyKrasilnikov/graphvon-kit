"""Independent project bindings with the direct installation fixture."""

import json
from unittest.mock import patch

from graphvon import adopt, git_docs, inspection

if __package__:
    from .test_adoption import AdoptionFixture, sha, write
else:
    from test_adoption import AdoptionFixture, sha, write


class ProjectSelections(AdoptionFixture):
    real_git_provider = True

    def select(self, **changes):
        selection = {"version": 1, "handlers": {}, "codex": False, "templates": {}, "skills": {}}
        write(self.selection, json.dumps({**selection, **changes}))

    def reference(self, path):
        return {"path": path.relative_to(self.root).as_posix(), "sha256": sha(path)}

    def test_only_reviewed_local_roles_are_selected(self):
        source = write(self.root / "reports.md", "Review both formats.")
        spec = self.reference(source)
        for value in ("reports.md", {"path": "reports.md"}, {**spec, "command": "run"},
                      {**spec, "sha256": True}, {**spec, "path": "../outside"}):
            with self.subTest(value=value):
                self.select(skills={"reports": value})
                with self.assertRaises(adopt.Refusal):
                    adopt.Selection.load(self.selection, None)
        self.select(skills={"reports": spec}, templates={"review": spec})
        with self.assertRaisesRegex(adopt.Refusal, "overlap"):
            adopt.Selection.load(self.selection, None)
        self.select(handlers={"commit-msg": None}, pre_action={"pre-commit": {
            "scope": "project", "operation": "save", "authority": str(self.base / "approval.json"),
            "authority_sha256": "a" * 64}})
        with self.assertRaisesRegex(adopt.Refusal, "matching Git handler"):
            adopt.Selection.load(self.selection, None)

    def test_project_templates_are_validated_before_binding_even_without_checks(self):
        form = write(self.root / "form.md", b"form\x1b[0m")
        guide = write(self.root / "practice.md", b"Explain the escape \x1b[0m")
        for handlers in ({}, {"commit-msg": None}):
            with self.subTest(handlers=handlers):
                self.select(handlers=handlers, templates={"form": self.reference(form)},
                            skills={"practice": self.reference(guide)})
                items = self.cli("plan")["items"]
                self.assertIn("binary control", items["template:form"]["reason"])
                self.assertEqual(items["skill:practice"]["action"], "reuse")
                if handlers:
                    self.assertTrue(items["profile"]["reason"])
                result = self.change("apply", "template:form", status=1)
                self.assertIn("template:form", result["blocked"])
                self.assertFalse(self.profile.exists())
                self.assertFalse((self.hooks / "commit-msg").exists())
                self.assertEqual(form.read_bytes(), b"form\x1b[0m")

    def test_local_skill_drift_withdrawal_and_new_revision(self):
        file = write(self.root / "practice/reports/SKILL.md", "Check saved reports.\n")
        name = "check-saved-reports"
        key = "skill:" + name
        self.select(skills={name: self.reference(file)})
        self.assertEqual(self.change()["results"][key], "reused")
        report = self.cli("verify")
        self.assertEqual(report["execution"][key], "unobserved")
        self.assertEqual(report["items"][key]["owner"], "project")
        observations = write(self.base / "calls.json", json.dumps({
            "version": 1, "binding": report["binding"],
            "events": [{"item": key, "outcome": "invoked", "example": example}
                       for example in ("explicit legacy report", "explicit new report")]}))
        observed = self.cli("verify", "--observations", str(observations))
        self.assertEqual(len(observed["execution"][key]), 2)
        file.unlink()
        self.assertIn(key, self.cli("verify", status=1)["gaps"])
        self.change("apply", key, status=1)
        self.assertFalse(file.exists())
        write(file, "Check revised reports.\n")
        updated = self.reference(file)
        self.assertIn(key, self.cli("verify", status=1)["gaps"])
        self.change("remove", key)
        self.assertEqual(self.reference(file), updated)
        self.select(skills={name: updated})
        self.change()
        self.assertEqual(self.cli("verify")["execution"][key], "unobserved")
        stale = self.cli("verify", "--observations", str(observations), status=2)
        self.assertIn("another binding", stale["reason"])

    def test_client_only_preserves_unselected_slots_and_binds_template(self):
        file = write(self.root / "practice/review.md", "Check the source.\n")
        peer = write(self.hooks / "commit-msg", "#!/bin/sh\nexit 1\n", 0o755)
        self.select(codex=True, templates={"review": self.reference(file)})
        before = sha(peer)
        self.change()
        self.assertTrue(self.client.exists())
        profile = json.loads(self.profile.read_text())
        self.assertEqual(profile["selected_events"], [])
        self.assertEqual(profile["project_templates"], {"review": sha(file)})
        self.assertEqual(self.cli("verify")["setup"], [])
        self.assertFalse((self.hooks / "pre-commit").exists())
        write(file, "A different printable document.\n")
        self.assertTrue(self.cli("verify", status=1)["setup"])
        write(file, "Check the source.\n")
        self.change("remove")
        self.assertTrue(file.exists())
        self.assertFalse(self.client.exists())
        self.assertEqual(sha(peer), before)

    def test_commit_message_only_checks_index_and_leaves_other_slot(self):
        other = write(self.hooks / "pre-commit", "#!/bin/sh\nexit 1\n", 0o755)
        template = write(self.root / "report.md", "Describe the result.\n")
        self.select(handlers={"commit-msg": None}, templates={"report": self.reference(template)})
        self.change()
        withdrawal = self.cli("plan")["items"]["commit-msg"]["withdrawal"]
        self.assertEqual(withdrawal["together"], [])
        self.assertTrue(withdrawal["standalone"])
        self.git("add", ".graphvon/method.toml", "report.md")
        hook = self.hooks / "commit-msg"
        message = write(self.base / "message", "Describe the result\n")
        self.run_process([hook, message])
        write(message, "\n")
        self.run_process([hook, message], status=1)
        write(message, "Describe the result\n")
        write(template, "Unreviewed but printable.\n")
        self.git("add", "report.md")
        write(template, "Describe the result.\n")
        failed = self.run_process([hook, message], status=1)
        self.assertIn("Project template changed", failed.stderr)
        self.assertEqual(self.cli("verify")["setup"], [])
        self.change("remove")
        self.assertFalse(hook.exists())
        self.assertEqual(other.read_text(), "#!/bin/sh\nexit 1\n")

    def test_single_project_equivalent_is_retained_and_inspectable(self):
        hook = write(self.hooks / "pre-commit", "#!/bin/sh\nexit 1\n", 0o755)
        self.select(handlers={"pre-commit": {"sha256": sha(hook)}})
        self.assertEqual(self.change()["results"]["pre-commit"], "reused")
        profile = json.loads(self.profile.read_text())
        selection = adopt.Selection.load(self.selection, None)
        with patch.dict("os.environ", self.environment, clear=True):
            checkout = adopt.Checkout.discover(self.root)
            missing = inspection._git_event(checkout, "commit-msg", profile, None, selection, {}, False)
        self.assertEqual(missing["role"], "unselected")
        self.assertFalse(missing["requested"])
        original = sha(hook)
        self.change("remove")
        self.assertEqual(sha(hook), original)

    def test_v1_keeps_pair_requirement_and_v2_rejects_dropped_event(self):
        self.select(handlers=dict.fromkeys(adopt.EVENTS))
        self.change()
        profile = json.loads(self.profile.read_text())
        self.assertEqual(profile["version"], 1)
        profile["handlers"].pop("commit-msg")
        with self.assertRaises(ValueError):
            git_docs.validate_profile(profile, self.root)
        profile.update(version=2, project_templates={}, selected_events=sorted(adopt.EVENTS))
        with self.assertRaises(ValueError):
            git_docs.validate_profile(profile, self.root)
        before = {name: sha(self.hooks / name) for name in adopt.EVENTS}
        for selected, other in (adopt.EVENTS, tuple(reversed(adopt.EVENTS))):
            with self.subTest(selected=selected):
                self.select(handlers={selected: None})
                withdrawal = self.cli("plan")["items"][selected]["withdrawal"]
                self.assertEqual(withdrawal["together"], [other])
                self.assertFalse(withdrawal["standalone"])
                self.assertIsNone(withdrawal["effect"])
                blocked = self.change("remove", selected, status=1)["blocked"]
                self.assertIn("Git pair", blocked[selected])
                self.assertEqual({name: sha(self.hooks / name) for name in adopt.EVENTS}, before)
        self.select(handlers=dict.fromkeys(adopt.EVENTS))
        self.change("remove")
        self.assertFalse(any((self.hooks / name).exists() for name in adopt.EVENTS))
