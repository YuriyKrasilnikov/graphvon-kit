"""Inspection through a second installation in disposable, offline checkouts."""

import json
import os
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from graphvon import adopt, inspection
from graphvon.contracts import content_digest


# Reuse the isolated adoption fixture even under python -I, without adding
# either the tests directory or the receiving checkout to the import path.
fixture = runpy.run_path(str(Path(__file__).with_name("test_adoption.py")))
write = fixture["write"]
tree = fixture["tree"]


class ProcessEvidenceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="graphvon-process-evidence-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.report = self.root / "observations.json"
        self.runtime = adopt.Runtime("0.5.1", self.root, "/example/bin/python")
        self.facts = {
            "profile": {"selection": "selected", "handlers": {"pre-commit": {}, "commit-msg": {}}},
            "git": {key: {"requested": True, "state": "present", "role": "selected",
                          "executable": True, "availability": "files present", "ownership": "graphvon",
                          "path": key, "next": "Check handler."} for key in ("pre-commit", "commit-msg")},
            "bundle": {"client_events": ["PreToolUse", "Stop"]},
            "codex": {"inventory": {"state": "present"}, "requested": True, "sources": {},
                      "preflight": {"state": "locally bound", "budget_seconds": 6,
                                    "assignment_sha256": "a" * 64},
                      "registrations": [
                          {"event": "Stop" if item == "Stop" else "PreToolUse", "source": "project",
                           "item": item, "timeout_seconds": 10, "synchronous": True, "ownership": "graphvon",
                           "definition_sha256": content_digest(item), "provider": {"version": "0.5.1"},
                           "availability": "files present", "enabled": None, "trusted": None}
                          for item in ("preflight", "codex", "Stop")]},
        }
        self.enterContext(patch.object(inspection, "_snapshot", return_value=self.facts))
        self.before = inspection.inspect_checkout(self.root, self.runtime)

    def event(self, item, **changes):
        client = item not in ("pre-commit", "commit-msg")
        return {"item": item, "process": "fresh", "invocation": "automatic", "example": "private case",
                "loaded_sha256": self.before["diagnosis"][item]["expected_sha256"],
                "enabled": True if client else None, "trusted": True if client else None,
                "outcome": "allowed", "effect": "applied", "elapsed_ms": 12, "total_ms": 48,
                "timeout_ms": 10000 if client else None, **changes}

    def inspect(self, *events):
        write(self.report, json.dumps({"version": 2, "binding": self.before["binding"], "events": events}))
        before = tree(self.root)
        result = inspection.inspect_checkout(self.root, self.runtime, observations=self.report)
        self.assertEqual(tree(self.root), before)
        self.assertNotIn("private case", json.dumps(result))
        return result

    def planned(self, plan, events, **changes):
        report = {"version": 3, "binding": self.before["binding"], "plan": plan,
                  "plan_sha256": content_digest(plan), "events": events, **changes}
        write(self.report, json.dumps(report))
        before = tree(self.root)
        result = inspection.inspect_checkout(self.root, self.runtime, observations=self.report)
        self.assertEqual(tree(self.root), before)
        self.assertNotIn("private case", json.dumps(result))
        return result

    def test_plan_detects_absence_even_when_both_processes_omit_the_same_case(self):
        required = [{"item": item, "process": process, "example": "private case"}
                    for item in ("preflight", "codex") for process in ("existing", "fresh")]
        plan = {"version": 1, "binding": self.before["binding"], "required": required}
        events = [self.event(**case) for case in required]
        neighbors = [dict(event, example="retry") for event in events]
        for mask in range(16):
            with self.subTest(mask=mask):
                reported = [event for i, event in enumerate(events) if mask & (1 << i)]
                missing = {(case["item"], case["process"]) for i, case in enumerate(required)
                           if not mask & (1 << i)}
                result = self.planned(plan, neighbors + reported)
                coverage = result["automatic_coverage"]
                self.assertEqual(coverage["plan_sha256"], content_digest(plan))
                self.assertEqual(coverage["required"], 4)
                self.assertIs(coverage["complete"], not missing)
                self.assertEqual({(gap["item"], gap["process"]) for gap in coverage["gaps"]}, missing)
                for gap in coverage["gaps"]:
                    self.assertEqual(gap["reason"], "unreported")
                    self.assertEqual(gap["example_id"], content_digest("private case"))
                if mask == 0:
                    self.assertTrue(result["diagnosis"]["codex"]["effective"])
        self.assertFalse(self.planned(plan, [])["automatic_coverage"]["complete"])
        self.assertIsNone(self.inspect(*events)["automatic_coverage"]["complete"])

    def test_plan_requires_current_automatic_effects_and_a_bound_digest(self):
        case = {"item": "codex", "process": "fresh", "example": "private case"}
        plan = {"version": 1, "binding": self.before["binding"], "required": [case]}
        for changes, reason in (({"invocation": "explicit"}, "unreported"),
                                ({"outcome": "skipped"}, "ineffective"),
                                ({"loaded_sha256": None}, "unconfirmed"),
                                ({"trusted": False}, "ineffective")):
            result = self.planned(plan, [self.event(**case, **changes)])
            coverage = result["automatic_coverage"]
            self.assertFalse(coverage["complete"])
            self.assertEqual(coverage["gaps"][0]["reason"], reason)
        events = [self.event(**case)]
        for bad in (dict(plan, binding="0" * 64), dict(plan, required=[]), dict(plan, version=True),
                    dict(plan, required=[case, case]), dict(plan, required=[dict(case, item="Stop")]),
                    dict(plan, required=[dict(case, process="other")]),
                    dict(plan, required=[dict(case, example=" ")]), dict(plan, extra=True)):
            self.assertIsNone(self.planned(bad, events)["automatic_coverage"]["complete"])
        mismatch = self.planned(plan, events, plan_sha256="0" * 64)
        self.assertIsNone(mismatch["automatic_coverage"]["complete"])
        self.facts["codex"]["requested"] = False
        stale = self.planned(plan, events)
        self.assertEqual(stale["execution"]["state"], "historical")
        self.assertIsNone(stale["automatic_coverage"]["complete"])

    def test_automatic_invocation_requires_a_current_path_and_actual_effect(self):
        events = [
            self.event("pre-commit", invocation="explicit"),
            self.event("commit-msg", outcome="refused", effect="prevented"),
            self.event("codex", process="existing", loaded_sha256="0" * 64),
            self.event("codex", outcome="refused", effect="visible"),
            self.event("codex", example="corrected retry"),
            self.event("preflight", outcome="skipped", effect="unknown"),
            self.event("Stop", outcome="refused", effect="prevented"),
        ]
        result = self.inspect(*events)
        self.assertEqual(result["execution"]["state"], "reported")
        checks = result["diagnosis"]
        self.assertIsNone(checks["pre-commit"]["effective"])
        self.assertTrue(checks["commit-msg"]["effective"])
        self.assertEqual([row["effective"] for row in checks["codex"]["examples"]], [False, False, True])
        self.assertFalse(checks["preflight"]["invoked"])
        self.assertFalse(checks["preflight"]["effective"])
        self.assertIsNone(checks["Stop"]["effective"])
        for key in ("preflight", "codex"):
            self.assertTrue(checks[key]["trusted"])
            self.assertTrue(checks[key]["loaded"])
        self.assertEqual(checks["codex"]["examples"][0]["process"], "existing")

    def test_automatic_cases_are_compared_per_client_path_and_process(self):
        for first, second in (("existing", "fresh"), ("fresh", "existing")):
            with self.subTest(first=first):
                events = [self.event("codex", process=first),
                          self.event("codex", process=second, invocation="explicit"),
                          self.event("preflight", process=first, example="other"),
                          self.event("preflight", process=second, example="other")]
                checks = self.inspect(*events)["diagnosis"]
                self.assertTrue(checks["preflight"]["effective"])
                path = checks["codex"]
                self.assertIsNone(path["effective"])
                self.assertIsNone(path["invoked"])
                self.assertIn("both", path["next"])
                self.assertTrue(path["processes"][first]["effective"])
                other = path["processes"][second]
                self.assertEqual(other["automatic_examples"], 0)
                self.assertIsNone(other["invoked"])
                self.assertIsNone(other["effective"])
                self.assertEqual(other["missing_example_ids"], [content_digest("private case")])

                retry = self.event("codex", process=second, example="retry")
                unpaired = self.inspect(*events, retry)["diagnosis"]["codex"]
                self.assertIsNone(unpaired["effective"])
                self.assertEqual(unpaired["processes"][first]["missing_example_ids"],
                                 [content_digest("retry")])
                paired = self.inspect(*events, self.event("codex", process=second))["diagnosis"]["codex"]
                self.assertTrue(paired["effective"])
                self.assertTrue(paired["invoked"])
                skipped = self.inspect(*events, retry, self.event(
                    "codex", process=second, outcome="skipped", effect="unknown"))["diagnosis"]["codex"]
                self.assertFalse(skipped["effective"])
                self.assertFalse(skipped["invoked"])
                self.assertFalse(skipped["processes"][second]["effective"])

    def test_different_decisions_preserve_the_effect_of_each_automatic_case(self):
        for first, second in (("existing", "fresh"), ("fresh", "existing")):
            with self.subTest(first=first):
                allowed = self.event("codex", process=first)
                refused = self.event("codex", process=second, outcome="refused", effect="prevented")
                path = self.inspect(allowed, refused)["diagnosis"]["codex"]
                self.assertEqual(path["differing_decision_example_ids"], [content_digest("private case")])
                self.assertTrue(path["effective"])
                self.assertTrue(all(row["effective"] for row in path["examples"]))
                self.assertIn("selected permissions", path["next"])

                failed = self.inspect(allowed, dict(refused, effect="applied"))["diagnosis"]["codex"]
                self.assertFalse(failed["effective"])
                self.assertIn("actual effect", failed["next"])
                self.assertIn("selected permissions", failed["next"])
                for other in (dict(allowed, process=second), dict(refused, invocation="explicit"),
                              dict(refused, example="another case")):
                    separate = self.inspect(allowed, other)["diagnosis"]["codex"]
                    self.assertEqual(separate["differing_decision_example_ids"], [])
                    self.assertNotIn("Decisions differed", separate["next"])

    def test_configured_failure_policy_does_not_supply_activation_or_execution(self):
        definitions = set()
        for fields, expected in (({}, "omitted"), ({"onFailure": "block"}, "block"),
                                 ({"onFailure": "continue"}, "continue"), ({"onFailure": None}, "invalid"),
                                 ({"onFailure": ["private case"]}, "invalid")):
            with self.subTest(expected=expected):
                hook = {"type": "command", "command": "check-local", **fields}
                group = {"matcher": "^apply_patch$", "hooks": [hook]}
                file = adopt.File(json.dumps({"hooks": {"PreToolUse": [group]}}).encode(), 0o600)
                row, = inspection._definitions(file, "project", {})
                definitions.add(row["definition_sha256"])
                self.assertEqual(row["configured_on_failure"], expected)
                self.assertNotIn("private case", json.dumps(row))
                self.facts["codex"]["registrations"][1].update(
                    configured_on_failure=expected, definition_sha256=row["definition_sha256"])
                path = inspection.inspect_checkout(self.root, self.runtime)["diagnosis"]["codex"]
                self.assertEqual(path["configured_on_failure"], expected)
                for key in ("enabled", "trusted", "invoked", "effective"):
                    self.assertIsNone(path[key])
        self.assertEqual(len(definitions), 5)

    def test_local_assignment_does_not_select_a_missing_registration(self):
        settings = self.root / "settings.json"
        write(settings, json.dumps({"version": 1, "reviewed": [],
                                    "settings": {"user": str(self.root / "hooks.json")}}))
        assignment = self.facts["codex"]["preflight"]
        with patch.dict(os.environ, {"CODEX_HOME": str(self.root)}, clear=True), \
                patch.object(inspection, "_assignment", return_value=assignment):
            client = inspection._client(self.root, settings, None, {})
        self.assertEqual(client["preflight"], assignment)
        path = inspection._paths({**self.facts, "codex": client})["preflight"]
        self.assertFalse(path["installed"])
        self.assertIsNone(path["selected"])
        self.assertIsNone(path["configured_on_failure"])
        self.assertIn("assignment", path["next"])

    def test_definition_executor_and_assignment_changes_invalidate_previous_process_reports(self):
        for target, key in ((self.facts["codex"]["registrations"][1], "definition_sha256"),
                            (self.facts["codex"]["registrations"][1]["provider"], "version"),
                            (self.facts["codex"]["preflight"], "assignment_sha256")):
            with self.subTest(key=key), patch.dict(target, {key: "b" * 64}):
                result = self.inspect(self.event("codex"), self.event("preflight"))
                self.assertEqual(result["execution"]["state"], "historical")
                for item in ("preflight", "codex"):
                    self.assertIsNone(result["diagnosis"][item]["effective"])
                    self.assertIsNone(result["diagnosis"][item]["trusted"])

    def test_missing_or_disabled_neighbor_stays_visible(self):
        self.facts["codex"]["registrations"].pop()
        self.facts["git"]["commit-msg"].update(state="absent", role="binding mismatch", executable=None)
        self.before = inspection.inspect_checkout(self.root, self.runtime)
        checks = self.inspect(self.event("pre-commit"), self.event("codex", enabled=False))["diagnosis"]
        self.assertTrue(checks["pre-commit"]["effective"])
        for item in ("commit-msg", "Stop"):
            self.assertFalse(checks[item]["installed"])
            self.assertTrue(checks[item]["requested"])
            self.assertIn("restore", checks[item]["next"])
        self.assertFalse(checks["codex"]["effective"])
        self.assertIn("/hooks", checks["codex"]["next"])

    def test_legacy_trust_and_withdrawal_do_not_claim_automatic_execution(self):
        row = self.facts["codex"]["registrations"][1]
        write(self.report, json.dumps({
            "version": 1, "binding": self.before["binding"],
            "client": {"source": row["source"], "definition_sha256": row["definition_sha256"],
                       "enabled": True, "trusted": True},
            "events": [{"item": "codex", "outcome": "allowed", "example": "private case"}],
        }))
        legacy = inspection.inspect_checkout(self.root, self.runtime, observations=self.report)
        observed = legacy["diagnosis"]["codex"]
        self.assertTrue(observed["trusted"])
        self.assertIsNone(observed["loaded"])
        self.assertIsNone(observed["invoked"])
        self.assertIsNone(observed["effective"])
        row.update(enabled=None, trusted=None)
        self.facts["codex"]["requested"] = False
        self.assertEqual(self.inspect(self.event("codex"))["execution"]["state"], "historical")
        self.before = inspection.inspect_checkout(self.root, self.runtime)
        withdrawn = self.inspect(self.event("codex"))["diagnosis"]["codex"]
        self.assertTrue(withdrawn["installed"])
        self.assertFalse(withdrawn["requested"])
        self.assertIsNone(withdrawn["effective"])
        self.assertIn("withdrawal", withdrawn["next"])

    def test_partial_evidence_preserves_unknowns_and_separate_confirmed_negatives(self):
        for change in ({"loaded_sha256": None}, {"enabled": None}, {"trusted": None},
                       {"timeout_ms": None}, {"outcome": "invoked"}, {"effect": "unknown"}):
            with self.subTest(change=change):
                checks = self.inspect(self.event("codex", **change),
                                      self.event("codex", example="retry"))["diagnosis"]["codex"]
                partial, retry = checks["examples"]
                self.assertIsNone(partial["effective"])
                self.assertTrue(retry["effective"])
                self.assertIsNone(checks["effective"])
                self.assertTrue(partial["invoked"])
                if "loaded_sha256" in change:
                    self.assertIsNone(checks["loaded"])
                    self.assertIsNone(partial["matches_loaded"])
        for change in ({"outcome": "skipped"}, {"outcome": "failed"}, {"trusted": False},
                       {"enabled": False}, {"loaded_sha256": "1" * 64}, {"timeout_ms": 5000},
                       {"outcome": "refused", "effect": "visible"}):
            with self.subTest(change=change):
                missing = dict(loaded_sha256=None, enabled=None, trusted=None, timeout_ms=None, effect="unknown")
                checks = self.inspect(self.event("codex", **(missing | change)))["diagnosis"]["codex"]
                self.assertFalse(checks["effective"])
        for item in ("commit-msg", "pre-commit"):
            with self.subTest(item=item):
                missing = self.inspect(self.event(item, loaded_sha256=None))["diagnosis"][item]
                self.assertIsNone(missing["loaded"])
                self.assertIsNone(missing["effective"])
                self.assertIsNone(self.inspect(self.event(item, effect="unknown"))["diagnosis"][item]["effective"])

    def test_timeout_review_and_strict_observation_fields(self):
        for changes in ({"elapsed_ms": True}, {"total_ms": 1}, {"timeout_ms": 0},
                        {"trusted": 1}, {"extra": True}, {"loaded_sha256": "private case"}):
            with self.subTest(changes=changes):
                result = self.inspect(self.event("codex", **changes))
                self.assertEqual(result["execution"]["state"], "unknown")
                self.assertIsNone(result["diagnosis"]["codex"]["effective"])
        result = self.inspect(self.event("codex", elapsed_ms=10000, total_ms=12345),
                              self.event("preflight", total_ms=12345))
        self.assertIn("timeout", result["diagnosis"]["codex"]["next"])
        preflight = result["diagnosis"]["preflight"]
        self.assertTrue(preflight["processes"]["fresh"]["effective"])
        self.assertIsNone(preflight["effective"])
        paired = self.inspect(self.event("preflight", total_ms=12345),
                              self.event("preflight", process="existing", total_ms=12345))
        self.assertTrue(paired["diagnosis"]["preflight"]["effective"])
        self.facts["codex"]["preflight"]["budget_seconds"] = 10
        self.assertIn("timeout", self.inspect()["diagnosis"]["preflight"]["next"])

    def test_local_definition_resolution_preserves_reviewed_alternative_and_independent_handler(self):
        method = adopt.File(fixture["METHOD"], 0o644)
        profile = {"version": 1, "root": str(self.root), "method": "rules.toml",
                   "method_sha256": adopt.digest(method.data), "templates": {}, "handlers": {},
                   "message": {"subject_required": True}}
        groups = [{"matcher": "^apply_patch$", "hooks": [{"type": "command", "command": command}]}
                  for command in ("check-local", "graphvon-preflight", "check-separate")]
        groups[0]["hooks"][0]["onFailure"] = "block"
        stop = {"hooks": [{"type": "command", "command": "finish-local"}]}
        client = write(self.root / adopt.CODEX, json.dumps({"hooks": {"PreToolUse": groups, "Stop": [stop]}}))
        supplied = adopt.File(json.dumps({"hooks": {
            "PreToolUse": [{"matcher": "^apply_patch$", "hooks": [
                {"type": "command", "command": "@GRAPHVON_PYTHON@ -I -B -m graphvon.ai_docs"}]}],
            "Stop": [{"hooks": [
                {"type": "command", "command": "@GRAPHVON_PYTHON@ -I -B -m graphvon.evidence_check stop"}]}],
        }}).encode(), 0o600)
        reviews = [{"source": "project", "role": role, "definition": group, "profile": profile}
                   for role, group in zip(("equivalent", "independent", "independent"), groups)]
        reviews.append({"source": "project", "role": "equivalent", "definition": stop, "profile": profile})
        settings = self.root / "settings.json"
        write(settings, json.dumps({"version": 1, "reviewed": reviews,
                                    "settings": {"user": str(self.root / "hooks.json")}}))
        write(self.root / "check-local", "#!/bin/sh\nexit 1\n", 0o755)
        with patch.dict(os.environ, {"CODEX_HOME": str(self.root), "PATH": str(self.root)}, clear=True), \
                patch.object(inspection, "_assignment", return_value={"state": "unavailable", "next": "Rebind."}), \
                patch("subprocess.run", side_effect=AssertionError("unexpected command")):
            observed = inspection._client(self.root, settings, None, {}, profile=profile)
            for active in (profile, dict(profile, message={"subject_required": False})):
                planned, _, _ = adopt._select_client(
                    settings, self.root, adopt.read(client), adopt.File(json.dumps(active).encode(), 0o600),
                    method, supplied, self.runtime.python,
                )
                current = inspection._client(self.root, settings, None, {}, profile=active)
                controls = inspection._paths({**self.facts, "codex": current})
                self.assertEqual(planned["events"]["PreToolUse"]["action"], "reuse")
                self.assertTrue(controls["codex"]["installed"])
                self.assertTrue(controls["codex"]["selected"])
                self.assertEqual(controls["codex"]["configured_on_failure"], "block")
                self.assertEqual(controls["preflight"]["configured_on_failure"], "omitted")
                self.assertIsNone(controls["codex"]["trusted"])
                self.assertIsNotNone(controls["codex"]["expected_sha256"])
                self.assertEqual(planned["events"]["Stop"]["action"], "reuse" if active == profile else "propose")
                self.assertEqual(controls["Stop"]["installed"], active == profile)
            changed = inspection._client(self.root, settings, None, {}, profile=dict(profile, method="other.toml"))
        rows = observed["registrations"]
        self.assertEqual([row.get("item") for row in rows], ["codex", "preflight", None, "Stop"])
        self.assertEqual(rows[0]["availability"], "files present")
        self.assertEqual(rows[1]["availability"], "command unavailable")
        self.assertIsNone(changed["registrations"][0].get("item"))
        self.assertIsNone(changed["registrations"][2].get("review"))


class InspectionTests(unittest.TestCase):
    def setUp(self):
        self.project = p = fixture["AdoptionTests"]()
        self.addCleanup(p.doCleanups)
        p.setUp()
        self.enterContext(patch.dict(os.environ, p.environment, clear=True))
        # Use the real validators, launchers and recovery reader in both copies.
        for source in Path(adopt.__file__).parent.glob("*.py"):
            shutil.copyfile(source, p.package / source.name)
        with ZipFile(p.bundle / p.wheel, "w") as archive:
            for path in [*p.package.glob("*.py"), *p.package.parent.glob("graphvon-*.dist-info/METADATA")]:
                archive.write(path, path.relative_to(p.package.parent))
        p.inventory()
        observer = p.base / "observer"
        shutil.copytree(Path(p.python).parent.parent, observer, symlinks=True)
        self.python = str(observer / "bin/python")
        self.observations = p.base / "observations.json"
        self.state = p.state / "state.json"
        p.small_profile()

    def inspect(self, *args, cwd=None):
        process = self.project.run_process(
            [self.python, "-I", "-B", "-m", "graphvon.adopt", "inspect", *args], cwd=cwd,
        )
        result = json.loads(process.stdout)
        self.assertEqual(result["status"], "stable")
        self.assertNotIn("plan_id", result)
        self.assertNotIn("removal_id", result)
        return result

    def report(self, binding, outcome="allowed", **extra):
        event = {"item": "pre-commit", "outcome": outcome, "example": "Proposed guide heading"}
        write(self.observations, json.dumps({"version": 1, "binding": binding, "events": [event], **extra}))
        return ("--observations", self.observations)

    def test_selected_turn_changes_the_private_completion_binding(self):
        p = self.project
        p.supply_completion(fixture_handler=False)
        p.small_profile(codex=True)
        p.change()
        args = ("--bundle", p.bundle, "--codex-settings", p.settings)
        target = p.base / "private-target.json"
        p.environment["GRAPHVON_COMPLETION_TARGET"] = str(target)
        missing = self.inspect(*args)["codex"]["completion"]
        self.assertEqual((missing["configuration"], missing["target"]), ("incomplete", "unavailable"))
        p.environment.update(GRAPHVON_COMPLETION_INPUT=str(p.base / "input.json"),
                             GRAPHVON_COMPLETION_INVENTORY=str(p.base / "inventory.json"),
                             GRAPHVON_COMPLETION_INVENTORY_SHA256="a" * 64)
        target.write_text("{}")
        self.assertEqual(self.inspect(*args)["codex"]["completion"]["configuration"], "incomplete")
        target.chmod(0o600)
        def select(turn):
            target.write_text(json.dumps(dict(version=1, session_id="private identity", turn_id=turn)))
            state = self.inspect(*args)
            self.assertNotIn("private identity", json.dumps(state))
            self.assertNotIn(str(target), json.dumps(state))
            self.assertNotIn(turn, json.dumps(state))
            selected = state["codex"]["completion"]
            self.assertEqual(selected["configuration"], "configured")
            self.assertEqual(selected["target"], "selected turn")
            return state["binding"], selected["settings_sha256"]
        first = select("actual-delivery-1")
        second = select("actual-delivery-2")
        self.assertNotEqual(first[0], second[0])
        self.assertNotEqual(first[1], second[1])

    def test_completion_has_separate_dependencies_configuration_and_observations(self):
        p = self.project
        p.supply_completion(fixture_handler=False)
        p.small_profile(codex=True)
        p.change()
        args = ("--bundle", p.bundle, "--codex-settings", p.settings)
        result = self.inspect(*args)
        registrations = {row["event"]: row for row in result["codex"]["registrations"]}
        self.assertEqual(set(registrations), {"PreToolUse", "Stop"})
        for row in registrations.values():
            self.assertEqual(row["ownership"], "graphvon")
            self.assertEqual(row["availability"], "files present")
            self.assertTrue(row["provider"]["matches_wheel"])
            self.assertIsNone(row["enabled"])
        self.assertEqual(result["codex"]["completion"]["configuration"], "unconfigured")
        p.environment["GRAPHVON_COMPLETION_INPUT"] = str(p.base / "completion.json")
        configured = self.inspect(*args)
        self.assertEqual(configured["codex"]["completion"]["configuration"], "incomplete")
        self.assertNotEqual(configured["binding"], result["binding"])
        write(self.observations, json.dumps({"version": 1, "binding": configured["binding"],
              "events": [{"item": "Stop", "outcome": "refused", "example": "Incomplete settings"}]}))
        observed = self.inspect(*args, "--observations", self.observations)
        self.assertEqual(observed["execution"]["state"], "reported")
        (p.package / "draft_sources.py").unlink()
        missing = self.inspect(*args, "--observations", self.observations)
        self.assertEqual(missing["execution"]["state"], "historical")
        rows = {row["event"]: row for row in missing["codex"]["registrations"]}
        self.assertEqual(rows["PreToolUse"]["availability"], "files present")
        self.assertEqual(rows["Stop"]["availability"], "missing modules")
        self.assertIn("graphvon/draft_sources.py", rows["Stop"]["provider"]["missing"])
        self.assertEqual(missing["git"]["pre-commit"]["availability"], "files present")

    def test_client_ownership_distinguishes_retained_groups_and_replacement(self):
        p = self.project
        p.supply_completion(fixture_handler=False)
        p.small_profile(codex=True)
        independent = {"hooks": [{"type": "command", "command": "project-stop"}]}
        write(p.client, json.dumps({"hooks": {"Stop": [independent]}}))
        p.change()
        result = self.inspect("--codex-settings", p.settings)
        rows = {row["definition_sha256"]: row for row in result["codex"]["registrations"]}
        self.assertEqual(rows[content_digest(independent)]["ownership"], "project")
        self.assertEqual([row["ownership"] for row in rows.values()].count("graphvon"), 2)
        original = p.client.rename(p.base / "saved-client.json")
        write(p.client, original.read_bytes(), original.stat().st_mode & 0o777)
        replacement = self.inspect("--codex-settings", p.settings)
        self.assertEqual({row["ownership"] for row in replacement["codex"]["registrations"]}, {"unknown"})

    def test_no_defaults_partial_and_prepared_with_original_interfaces(self):
        p = self.project
        empty = self.inspect()
        self.assertEqual(empty["request"]["state"], "unspecified")
        self.assertEqual(empty["profile"]["selection"], "none")
        self.assertIsNone(empty["git"]["pre-commit"]["requested"])
        self.assertEqual(empty["execution"]["state"], "unobserved")
        p.change("apply", "license", "method")
        partial = self.inspect("--profile", p.selection)
        self.assertEqual(partial["materials"]["method"]["state"], "present")
        self.assertEqual(partial["profile"]["selection"], "none")
        self.assertTrue(partial["git"]["commit-msg"]["requested"])
        self.assertEqual(partial["git"]["commit-msg"]["availability"], "absent")
        self.assertEqual(p.cli("verify", status=1)["status"], "incomplete")
        p.change()
        self.assertEqual(p.cli("verify")["status"], "prepared")
        full = self.inspect("--profile", p.selection, "--bundle", p.bundle)
        self.assertEqual(full["profile"]["selection"], "selected")
        self.assertEqual(full["profile"]["working_setup_gaps"], [])
        self.assertEqual(full["profile"]["request_differences"], [])
        self.assertTrue(full["bundle"]["matches_record"])
        self.assertEqual(full["records"]["profile"]["revision"], "a" * 40)
        self.assertEqual(full["inspector"]["python"], self.python)
        for event in full["git"].values():
            self.assertEqual(event["role"], "selected")
            self.assertEqual(event["availability"], "files present")
            self.assertTrue(event["provider"]["matches_wheel"])
            self.assertEqual(event["provider"]["python"], p.python)
            self.assertEqual(event["provider"]["version"], full["inspector"]["version"])
        self.assertEqual(full["execution"]["state"], "unobserved")

    def test_same_plan_after_losing_bound_python_and_inactive_neighbor(self):
        p = self.project
        p.change()
        neighbor = p.base / "neighbor"
        p.git("worktree", "add", "-q", "--orphan", str(neighbor))
        before = self.inspect()
        evidence = self.report(before["binding"])
        self.assertEqual(self.inspect(*evidence)["execution"]["state"], "reported")
        inherited = self.inspect(cwd=neighbor)
        self.assertEqual(inherited["profile"]["selection"], "none")
        for event in inherited["git"].values():
            self.assertEqual(event["role"], "inactive inherited hook")
            self.assertEqual(event["provider"]["python"], p.python)
        bound = Path(p.python)
        with patch.object(p, "python", self.python):
            plan = p.cli("plan")["plan_id"]
            bound.unlink()
            self.assertEqual(plan, p.cli("plan")["plan_id"])
        result = self.inspect(*evidence)
        self.assertEqual(result["execution"]["state"], "historical")
        self.assertEqual(result["execution"]["events"][0]["outcome"], "allowed")
        for root in (p.root, neighbor):
            for event in self.inspect(cwd=root)["git"].values():
                self.assertEqual(event["availability"], "python unavailable")
                self.assertEqual(event["provider"]["python"], str(bound))
                if root == neighbor:
                    self.assertIn("inactive", event["role"])
                    self.assertIn("executor", event["next"])

    def test_environment_versions_require_complete_agreeing_declarations(self):
        for config in ("version_info = 3.14", "version = 3.14.2\n",
                       "version_info = 3.14.2\r\n", "version = 3.14.2\nversion_info = 3.14\n"):
            with self.subTest(config=config):
                self.assertEqual(inspection._environment_version(config), "3.14")
        for config in ("home = /python3.14", "version_info = 3.14.bad", "version = 3.14.",
                       "version_info = 3.14.1.2", "version = 3.14.2\nversion_info = 3.13",
                       "version = 3.14.1\nversion_info = 3.14.2", "version_info = 3.14\nversion =",
                       "version = 3.14.2\nversion_info = 3.14.bad",
                       "version_info = 3.14.bad\nversion_info = 3.14"):
            with self.subTest(config=config):
                self.assertIsNone(inspection._environment_version(config))

    def test_short_version_in_bound_environment_and_malformed_second_declaration(self):
        p = self.project
        p.small_profile(codex=True)
        p.change()
        config = Path(p.python).parent.parent / "pyvenv.cfg"
        minor = p.package.parent.parent.name.removeprefix("python")
        write(config, f"implementation = CPython\nversion_info = {minor}\n")
        before = self.inspect("--bundle", p.bundle)
        for row in (*before["git"].values(), *before["codex"]["registrations"]):
            self.assertEqual(row["availability"], "files present")
            self.assertEqual(row["provider"]["package"], str(p.package))
            self.assertTrue(row["provider"]["matches_wheel"])
        evidence = self.report(before["binding"])
        write(config, f"version_info = {minor}.1\nversion = {minor}.bad\n")
        after = self.inspect("--bundle", p.bundle, *evidence)
        self.assertEqual(after["execution"]["state"], "historical")
        for row in (*after["git"].values(), *after["codex"]["registrations"]):
            self.assertEqual(row["availability"], "unknown")
            self.assertNotIn("package", row["provider"])

    def test_shared_launchers_expose_dependencies_without_a_verified_binding(self):
        p = self.project
        prefix = f"#!/bin/sh\nexec {shlex.quote(p.python)} -I -B -m graphvon.git_docs --shared "
        write(p.hooks / "pre-commit", prefix + "pre-commit\n", 0o755)
        write(p.hooks / "commit-msg", prefix + 'commit-msg "$1"\n', 0o755)
        neighbor = p.base / "neighbor"
        p.git("worktree", "add", "-q", "--orphan", str(neighbor))
        config = Path(p.python).parent.parent / "pyvenv.cfg"
        minor = p.package.parent.parent.name.removeprefix("python")
        write(config, f"version_info = {minor}\n")
        write(p.package.parent / "unexpected.pth", "import pathlib; pathlib.Path('executed').touch()\n")

        def check(result, availability):
            self.assertTrue(result["checkout"]["shared_hooks"])
            self.assertEqual(result["profile"]["selection"], "none")
            self.assertEqual(result["records"], {})
            for event in ("pre-commit", "commit-msg"):
                row = result["git"][event]
                self.assertEqual(row["path"], str(p.hooks / event))
                self.assertTrue(row["provider"]["shared_launcher"])
                self.assertEqual(row["provider"]["python"], p.python)
                self.assertEqual(row["availability"], availability)
                self.assertEqual(row["role"], "unknown")
                self.assertEqual(row["ownership"], "unknown")

        before = tree(p.base)
        initial = self.inspect(cwd=neighbor)
        check(initial, "files present")
        self.assertEqual(initial["execution"]["state"], "unobserved")
        requested = self.inspect("--profile", p.selection)
        check(requested, "files present")
        self.assertIsNone(requested["git"]["pre-commit"]["matches_request"])
        self.assertEqual(tree(p.base), before)

        evidence = self.report(initial["binding"], "failed")
        module = p.package / "git_docs.py"
        original = module.read_bytes()
        module.unlink()
        missing = self.inspect(*evidence, cwd=neighbor)
        check(missing, "missing modules")
        self.assertEqual(missing["execution"]["state"], "historical")
        for row in missing["git"].values():
            self.assertIn("graphvon/git_docs.py", row["provider"]["missing"])
        write(module, original)
        Path(p.python).unlink()
        lost = self.inspect(*evidence, cwd=neighbor)
        check(lost, "python unavailable")
        self.assertEqual(lost["execution"]["state"], "historical")

    def test_only_exact_shared_launchers_identify_the_executor(self):
        python = shlex.quote(self.project.python)
        prefix = f"#!/bin/sh\nexec {python} -I -B -m graphvon.git_docs "
        malformed = (
            ("pre-commit", prefix + "pre-commit --shared\n"),
            ("pre-commit", prefix + "--shared --shared pre-commit\n"),
            ("pre-commit", prefix + '--shared pre-commit "$1"\n'),
            ("pre-commit", prefix + '--shared commit-msg "$1"\n'),
            ("pre-commit", prefix + "--shared pre-commit\nexit 0\n"),
            ("commit-msg", prefix + "--shared commit-msg\n"),
            ("commit-msg", prefix + '--shared commit-msg "$2"\n'),
            ("commit-msg", prefix + '--shared commit-msg "$1" && exit 0\n'),
            ("codex", f"{python} -I -B -m graphvon.ai_docs --shared"),
        )
        with patch.object(inspection, "_provider", side_effect=AssertionError("unexpected provider lookup")):
            for event, command in malformed:
                with self.subTest(command=command):
                    result = inspection._launcher(command, event, {})
                    self.assertEqual(result["availability"], "unknown")
                    self.assertNotIn("python", result)

    def test_provider_loss_and_permission_loss_are_separate(self):
        p = self.project
        p.change()
        module = p.package / "git_docs.py"
        source = module.read_bytes()
        module.unlink()
        for event in self.inspect()["git"].values():
            self.assertTrue(event["provider"]["executable"])
            self.assertIn("graphvon/git_docs.py", event["provider"]["missing"])
            self.assertEqual(event["availability"], "missing modules")
        write(module, "# changed source\n")
        changed = self.inspect("--bundle", p.bundle)
        self.assertEqual(changed["git"]["pre-commit"]["availability"], "provider mismatch")
        write(module, source)
        (p.hooks / "commit-msg").chmod(0o644)
        result = self.inspect()
        self.assertEqual(result["git"]["commit-msg"]["availability"], "not executable")
        self.assertEqual(result["git"]["pre-commit"]["availability"], "files present")
        self.assertTrue(result["profile"]["working_setup_gaps"])

    def test_missing_yaml_loader_invalidates_both_git_events_and_client(self):
        p = self.project
        p.small_profile(codex=True)
        p.change()
        before = self.inspect()
        definition, = before["codex"]["registrations"]
        client = {"source": "project", "definition_sha256": definition["definition_sha256"],
                  "enabled": True, "trusted": True}
        evidence = self.report(before["binding"], client=client)
        current = self.inspect(*evidence)
        self.assertEqual(current["execution"]["state"], "reported")
        self.assertTrue(current["codex"]["registrations"][0]["trusted"])
        yaml = p.package.parent / "yaml"
        (yaml / "loader.py").unlink()
        self.assertTrue((yaml / "__init__.py").is_file())
        after = self.inspect(*evidence)
        self.assertEqual(after["execution"]["state"], "historical")
        registration, = after["codex"]["registrations"]
        self.assertIsNone(registration["trusted"])
        for row in (registration, after["git"]["pre-commit"], after["git"]["commit-msg"]):
            self.assertEqual(row["availability"], "missing modules")
            self.assertTrue(row["provider"]["executable"])
            self.assertIn("yaml/loader.py", row["provider"]["missing"])

    def test_identical_reused_hook_at_new_effective_path_has_no_current_owner(self):
        p = self.project
        hook = write(p.hooks / "pre-commit", "#!/bin/sh\nexit 0\n", 0o755)
        selection = json.loads(p.selection.read_bytes())
        selection["handlers"] = {"pre-commit": {"sha256": fixture["sha"](hook)}, "commit-msg": None}
        write(p.selection, json.dumps(selection))
        p.change()
        original = self.inspect()
        self.assertEqual(original["git"]["pre-commit"]["ownership"], "project")
        self.assertEqual(original["records"]["pre-commit"]["outcome"], "installed")
        copy = write(p.root / "elsewhere/pre-commit", hook.read_bytes(), 0o755)
        p.environment.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.hooksPath",
                             GIT_CONFIG_VALUE_0=str(copy.parent))
        moved = self.inspect()
        event = moved["git"]["pre-commit"]
        self.assertEqual(event["path"], str(copy))
        self.assertEqual(event["sha256"], original["git"]["pre-commit"]["sha256"])
        self.assertFalse(event["matches_profile"])
        self.assertEqual(event["ownership"], "unknown")
        record = moved["records"]["pre-commit"]
        self.assertEqual(record["recorded_owner"], "project")
        self.assertEqual(record["owner"], "unknown")
        self.assertEqual(record["outcome"], "unknown")
        self.assertIn("ownership", record["next"])

    def test_method_inputs_are_observed_even_without_request_and_bound_across_reads(self):
        p = self.project
        startup = write(p.root / "START.md", "Start here")
        decisions = write(p.root / "decisions.md", "First decision")
        source = write(p.root / "source.md", "Reviewed version")
        selection = json.loads(p.selection.read_bytes())
        selection.update(startup=startup.name, decisions=decisions.name,
                         sources={"local": {"path": source.name, "revision": "1", "sha256": fixture["sha"](source)}})
        write(p.selection, json.dumps(selection))
        p.change()
        for role, path in (("startup", startup), ("decisions", decisions), ("sources.local.path", source)):
            with self.subTest(role=role):
                baseline = self.inspect()
                evidence = self.report(baseline["binding"])
                self.assertEqual(baseline["profile"]["working_setup_gaps"], [])
                self.assertEqual(baseline["profile"]["inputs"][role]["comparison"], "matches")
                saved = path.read_bytes()
                expected = fixture["sha"](path)
                if path == startup:
                    path.unlink()
                else:
                    write(path, "Revised contents")
                after = self.inspect(*evidence)
                self.assertEqual(after["execution"]["state"], "historical")
                observed = after["profile"]["inputs"][role]
                self.assertEqual(observed["path"], str(path))
                self.assertEqual(observed["expected_sha256"], expected)
                self.assertEqual(observed["comparison"], "absent" if path == startup else "changed")
                if path != startup:
                    self.assertEqual(observed["sha256"], fixture["sha"](path))
                self.assertIn(str(path), " ".join(after["profile"]["working_setup_gaps"]))
                write(path, saved)
        selection["startup"] = "other.md"
        write(p.selection, json.dumps(selection))
        changed = self.inspect("--profile", p.selection)
        self.assertIn("startup", changed["profile"]["request_differences"])
        self.assertEqual(changed["request"]["inputs"]["startup"]["state"], "absent")
        self.assertEqual(changed["profile"]["inputs"]["startup"]["path"], str(startup))
        original = inspection._snapshot

        def change_source(*args):
            snapshot = original(*args)
            if source.exists():
                source.unlink()
            return snapshot

        with patch.object(inspection, "_snapshot", side_effect=change_source):
            result = inspection.inspect_checkout(p.root, adopt.Runtime("0.2.0", p.package, p.python))
        self.assertEqual(result["status"], "unsettled")
        self.assertIn("profile", result["changed"])
        self.assertIsNone(result["binding"])

    def test_observations_stay_scoped_to_the_operation(self):
        p = self.project
        p.change()
        verify = p.cli("verify")
        evidence = self.report(verify["binding"])
        self.assertEqual(p.cli("verify", *evidence)["execution"]["pre-commit"][0]["outcome"], "allowed")
        self.assertEqual(self.inspect(*evidence)["execution"]["state"], "historical")
        result = p.run_process([self.python, "-I", "-B", "-m", "graphvon.adopt", "plan",
                                "--bundle", p.bundle, *evidence], status=2)
        self.assertIn("--observations is for verify", result.stderr)

    def test_lost_release_and_recovery_records_preserve_bindings(self):
        p = self.project
        p.change()
        report = self.inspect("--bundle", p.base / "lost", "--profile", p.base / "lost-profile")
        self.assertEqual(report["request"]["state"], "unknown")
        self.assertEqual(report["bundle"]["state"], "unavailable")
        self.assertIn("original bundle", report["bundle"]["next"])
        self.assertEqual(report["bundle"]["recorded_manifests"], [fixture["sha"](p.bundle / "manifest.json")])
        data = json.loads(self.state.read_bytes())
        del data["sha256"]
        data["version"] = 1
        # Version 1 used device and inode pairs, including on filesystems
        # where the current format cannot record directory creation time.
        for name in set(data["directories"]) | {".graphvon"}:
            directory = (p.root / name).stat()
            data["directories"][name] = [directory.st_dev, directory.st_ino]
        for item in data["items"].values():
            for field in ("prior_stamp", "prepared", "published"):
                del item[field]
        data["sha256"] = content_digest(data)
        write(self.state, json.dumps(data), 0o600)
        legacy = self.inspect()
        self.assertEqual(legacy["recovery"]["state"], "legacy")
        self.assertEqual(legacy["records"]["pre-commit"]["owner"], "unknown")
        del data["sha256"]
        data["directories"][".graphvon"] = [1]
        data["sha256"] = content_digest(data)
        write(self.state, json.dumps(data), 0o600)
        self.assertEqual(self.inspect()["recovery"]["state"], "unrecognized")
        write(self.state, '{"version":999}', 0o600)
        before = tree(p.root)
        unsupported = self.inspect()
        self.assertEqual(tree(p.root), before)
        self.assertEqual(unsupported["recovery"]["state"], "unrecognized")
        self.assertIn("compatible reader", unsupported["recovery"]["next"])
        self.state.unlink()
        missing = self.inspect()
        self.assertIn("ownership", missing["recovery"]["next"])
        for report in (unsupported, missing):
            self.assertEqual(report["profile"]["selection"], "selected")
            self.assertEqual(report["git"]["pre-commit"]["ownership"], "unknown")
            self.assertEqual(report["git"]["pre-commit"]["availability"], "files present")

    def test_interrupted_pair_and_inactive_observation(self):
        p = self.project
        p.interrupt_pair("apply")
        result = self.inspect()
        self.assertEqual(result["recovery"]["state"], "interrupted")
        self.assertEqual(result["records"]["pre-commit"]["phase"], "preparing")
        self.assertEqual(result["git"]["pre-commit"]["role"], "inactive during transition")
        self.assertEqual(result["git"]["commit-msg"]["state"], "absent")
        seen = self.inspect(*self.report(result["binding"], "inactive"))
        self.assertEqual(seen["execution"]["events"][0]["outcome"], "inactive")
        self.assertEqual(seen["recovery"]["state"], "interrupted")

    def test_settings_and_observations_follow_the_exact_selection(self):
        p = self.project
        p.small_profile(codex=True)
        p.change()
        inputs = ("--profile", p.selection, "--codex-settings", p.settings)
        before = self.inspect(*inputs)
        definition, = before["codex"]["registrations"]
        self.assertIsNone(definition["trusted"])
        self.assertEqual(definition["provider"]["python"], p.python)
        client = {"source": "project", "definition_sha256": definition["definition_sha256"],
                  "enabled": True, "trusted": False}
        observation = self.report(before["binding"], client=client)
        current = self.inspect(*inputs, *observation)
        observed, = current["codex"]["registrations"]
        self.assertTrue(observed["enabled"])
        self.assertFalse(observed["trusted"])
        p.small_profile(codex=False)
        changed = self.inspect(*inputs, *observation)
        self.assertFalse(changed["codex"]["requested"])
        self.assertIsNone(changed["codex"]["registrations"][0]["enabled"])
        self.assertEqual(changed["execution"]["state"], "historical")
        (p.package / "ai_docs.py").unlink()
        result = self.inspect(*inputs)
        self.assertEqual(result["codex"]["registrations"][0]["availability"], "missing modules")
        self.assertEqual(result["git"]["pre-commit"]["availability"], "files present")

    def test_no_handler_project_import_network_or_state_change(self):
        p = self.project
        p.change()
        write(p.root / "graphvon/__init__.py", "raise RuntimeError('checkout import')\n")
        write(p.package.parent / "unexpected.pth", "import pathlib; pathlib.Path('executed').touch()\n")
        write(p.hooks / "pre-commit", "#!/bin/sh\ntouch executed\n", 0o755)
        write(p.user_hooks, json.dumps({"hooks": {"PreToolUse": [
            {"matcher": "^apply_patch$", "hooks": [{"type": "command", "command": "touch executed"}]}
        ]}}))
        before = tree(p.base)
        args = ("--codex-settings", p.settings)
        result = self.inspect(*args)
        self.assertEqual(result["git"]["pre-commit"]["availability"], "unknown")
        self.assertEqual(result["codex"]["registrations"][0]["source"], "user")
        self.assertEqual(result["codex"]["registrations"][0]["availability"], "unknown")
        runtime = adopt.Runtime("0.2.0", p.package, p.python)
        original = subprocess.run

        def local_git_only(argv, **kwargs):
            self.assertEqual(argv[0], "git")
            self.assertTrue({"rev-parse", "config", "worktree"}.intersection(argv))
            return original(argv, **kwargs)

        with patch("socket.socket", side_effect=AssertionError("unexpected network access")), \
                patch("subprocess.run", side_effect=local_git_only):
            inspection.inspect_checkout(p.root, runtime, codex_settings=p.settings)
        self.assertEqual(tree(p.base), before)

    def test_change_between_reads_withholds_binding_and_current_evidence(self):
        p = self.project
        p.change()
        runtime = adopt.Runtime("0.2.0", p.package, p.python)
        original = inspection._snapshot
        self.report(inspection.inspect_checkout(p.root, runtime)["binding"])

        def change_after_read(*args):
            snapshot = original(*args)
            if p.profile.exists():
                p.profile.unlink()
            return snapshot

        with patch.object(inspection, "_snapshot", side_effect=change_after_read):
            result = inspection.inspect_checkout(p.root, runtime, observations=self.observations)
        self.assertEqual(result["status"], "unsettled")
        self.assertIn("profile", result["changed"])
        self.assertIsNone(result["binding"])
        self.assertNotIn("git", result)
        self.assertEqual(result["execution"]["state"], "historical")
        self.assertEqual(self.inspect()["profile"]["selection"], "unknown")


if __name__ == "__main__":
    unittest.main()
