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


class MethodUseTests(unittest.TestCase):
    def compare(self, outcomes, *, item="method", omit=None, alternative=True):
        # Use the normalized inputs of the comparison, with an independent CLI
        # success and a template selected only for availability.
        roles = {key: {"client": False, "decision_applies": False, "state": "target",
                       "matches_target": True, "expected_sha256": content_digest(key)}
                 for key in ("cli", item, "template:task")}
        if alternative:
            roles[item].update(decision_applies=True, matches_target=False, state="alternative pending")
        cases = [{"item": "cli", "example_id": content_digest("cli"), "outcome": "invoked", "effect": "visible"}]
        cases.extend({"item": item, "example_id": content_digest(outcome), "outcome": outcome, "effect": effect}
                     for outcome, effect in outcomes)
        requirements = {"roles": ["cli", item] if outcomes or alternative else ["cli"], "cases": cases}
        events = [{**case, "invocation": "automatic", "process": process,
                   "loaded_sha256": roles[case["item"]]["expected_sha256"]}
                  for case in cases for process in ("existing", "fresh")
                  if (case["item"], case["outcome"], process) != omit]
        gaps = inspection._upgrade_coverage(roles, requirements, events)
        self.assertTrue(roles["cli"]["observed"])
        self.assertFalse(roles["template:task"]["requires_observation"])
        return roles[item], gaps

    def test_upgrade_refusals_do_not_establish_method_use(self):
        for item, alternative in (("method", True), ("method", False),
                                  ("template:guide", True), ("skill:graphvon-adopt", True)):
            with self.subTest(item=item, alternative=alternative):
                role, gaps = self.compare([("refused", "prevented")], item=item, alternative=alternative)
                self.assertFalse(role["observed"])
                self.assertNotEqual(role["state"], "approved exception")
                self.assertCountEqual([(g["item"], g["process"]) for g in gaps],
                                      [(item, "existing"), (item, "fresh")])

    def test_upgrade_either_success_can_establish_method_use(self):
        for item in ("method", "template:guide", "skill:graphvon-adopt"):
            for pair in (("invoked", "visible"), ("allowed", "applied")):
                with self.subTest(item=item, pair=pair):
                    role, gaps = self.compare([pair], item=item)
                    self.assertEqual(gaps, [])
                    self.assertTrue(role["observed"])
                    self.assertEqual(role["state"], "approved exception")

    def test_upgrade_keeps_each_declared_method_case_in_both_processes(self):
        cases = [("refused", "prevented"), ("invoked", "visible")]
        method, gaps = self.compare(cases)
        self.assertTrue(method["observed"])
        self.assertEqual(gaps, [])
        for process in ("existing", "fresh"):
            for outcome, _ in cases:
                with self.subTest(process=process, outcome=outcome):
                    missing = ("method", outcome, process)
                    method, gaps = self.compare(cases, omit=missing)
                    self.assertFalse(method["observed"])
                    self.assertEqual(method["state"], "alternative pending")
                    self.assertEqual([(g["item"], g["outcome"], g["process"]) for g in gaps], [missing])

    def test_upgrade_method_for_availability_only_needs_no_event(self):
        method, gaps = self.compare([], alternative=False)
        self.assertFalse(method["requires_observation"])
        self.assertFalse(method["observed"])
        self.assertEqual(gaps, [])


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

    def upgrade(self, request, *, entry=None, events=None):
        p = self.project
        runtime = adopt.Runtime("0.2.0", p.package, p.python)
        command = {"version": runtime.version, "python": p.python, "module": str(p.package / "obtain.py")}
        requirements = inspection.upgrade_requirements(write(p.base / "roles.json", json.dumps(request)))
        report = write(self.observations, json.dumps(events)) if events is not None else None
        return inspection.upgrade_report(p.root, runtime, p.bundle, p.selection, p.settings,
                                         requirements, report, entry or command)

    def upgrade_examples(self, before, request):
        events = []
        for case in request["cases"]:
            row = before["roles"][case["item"]]
            for process in ("existing", "fresh"):
                enabled = True if row["client"] else None
                events.append({**case, "process": process, "invocation": "automatic",
                               "loaded_sha256": row["expected_sha256"], "elapsed_ms": 4, "total_ms": 8,
                               "enabled": enabled, "trusted": enabled,
                               "timeout_ms": row["timeout_seconds"] * 1000 if enabled else None})
        return {"version": 2, "binding": before["binding"], "events": events}

    def command_kit(self):
        p = self.project
        names = [f"graphvon-local-{number}" for number in range(6)]
        scripts = "".join(f"{name} = graphvon.hook:main\n" for name in names)
        with ZipFile(p.bundle / p.wheel, "a") as wheel:
            wheel.writestr("graphvon-0.2.0.dist-info/entry_points.txt", "[console_scripts]\n" + scripts)
        p.inventory()
        _, hashes = inspection._release(p.bundle, set())
        self.assertIn("graphvon/hook.py", hashes)
        return adopt.Bundle(p.bundle), hashes, names

    @staticmethod
    def command_file(python, name):
        return write(Path(python).parent / name, f"#!{python}\nfrom graphvon.hook import main\n", 0o755)

    def test_command_snapshot_reads_one_provider_but_checks_every_launcher(self):
        kit, hashes, names = self.command_kit()
        python = self.project.python
        with patch.dict(os.environ, PATH=str(Path(python).parent)):
            for count in (0, 1, 6):
                launchers = [self.command_file(python, name) for name in names[:count]]
                with patch.object(inspection, "_module_hash", wraps=inspection._module_hash) as observe:
                    rows = inspection._commands(kit, hashes)
                paths = [call.args[0] for call in observe.call_args_list]
                self.assertEqual(len(paths), len(set(paths)))
                self.assertEqual(paths.count(self.project.package / "hook.py"), int(count > 0))
                self.assertEqual(sum(r.get("matches_wheel") is True for r in rows.values()), count)
                self.assertEqual([rows["cli:" + name]["path"] for name in names],
                                 [str(path) for path in launchers] + [None] * (len(names) - count))
            # The first valid launcher cannot confirm any neighboring slot.
            launchers[1].chmod(0o600)
            write(launchers[2], f"#!{python}\nfrom graphvon.hook import other\n", 0o755)
            write(launchers[3], f"#!{self.python}\nfrom graphvon.hook import main\n", 0o755)
            rows = inspection._commands(kit, hashes)
            self.assertIsNone(rows["cli:" + names[1]]["path"])
            for index in (1, 2, 3):
                self.assertNotIn("matches_wheel", rows["cli:" + names[index]])
            for index in (0, 4, 5):
                self.assertTrue(rows["cli:" + names[index]]["matches_wheel"])
            self.assertIsNot(rows["cli:" + names[0]]["environment"], rows["cli:" + names[5]]["environment"])

    def test_command_environments_with_the_same_base_python_remain_independent(self):
        kit, hashes, names = self.command_kit()
        first, other = Path(self.project.python), Path(self.python)
        self.assertTrue(first.samefile(other))
        for index, name in enumerate(names):
            self.command_file(first if index % 2 == 0 else other, name)
        module, = (other.parent.parent / "lib").glob("python*/site-packages/graphvon/hook.py")
        with patch.dict(os.environ, PATH=os.pathsep.join((str(first.parent), str(other.parent)))):
            module.write_bytes(module.read_bytes() + b"\n")
            with patch.object(inspection, "_provider", wraps=inspection._provider) as observe:
                rows = inspection._commands(kit, hashes)
            self.assertCountEqual([call.args[0] for call in observe.call_args_list], [first, other])
            for index, name in enumerate(names):
                self.assertEqual(rows["cli:" + name]["matches_wheel"], index % 2 == 0)
            module.unlink()
            rows = inspection._commands(kit, hashes)
            for index, name in enumerate(names):
                self.assertEqual(rows["cli:" + name]["missing"], ["graphvon/hook.py"] if index % 2 else [])

    def test_command_provider_change_between_upgrade_snapshots_withholds_binding(self):
        _, _, names = self.command_kit()
        p = self.project
        for name in names:
            self.command_file(p.python, name)
        p.change()
        commands = inspection._commands
        snapshots = []

        def change_after_first(kit, hashes):
            rows = commands(kit, hashes)
            snapshots.append([rows["cli:" + name]["matches_wheel"] for name in names])
            if len(snapshots) == 1:
                module = p.package / "hook.py"
                module.write_bytes(module.read_bytes() + b"\n")
            return rows

        path = str(Path(p.python).parent) + os.pathsep + os.environ["PATH"]
        with patch.dict(os.environ, PATH=path), patch.object(inspection, "_commands", change_after_first):
            report = self.upgrade({"version": 1, "roles": ["cli"], "cases": []})
        self.assertEqual(snapshots, [[True] * len(names), [False] * len(names)])
        self.assertEqual(report["status"], "unsettled")
        self.assertIsNone(report["binding"])

    def test_command_change_while_reading_second_launcher_of_final_snapshot(self):
        _, _, names = self.command_kit()
        p = self.project
        launchers = [self.command_file(p.python, name) for name in names]
        p.change()
        read = inspection._file
        visits = 0

        def change_during_discovery(path):
            nonlocal visits
            result = read(path)
            if path == launchers[1]:
                visits += 1
                if visits == 2:
                    # This module belongs to the command set, outside the
                    # smaller set checked for the current inspection entry.
                    module = p.package / "manage_status.py"
                    module.write_bytes(module.read_bytes() + b"\n")
            return result

        path = str(Path(p.python).parent) + os.pathsep + os.environ["PATH"]
        with patch.dict(os.environ, PATH=path), patch.object(inspection, "_file", change_during_discovery):
            report = self.upgrade({"version": 1, "roles": ["cli"], "cases": []})
        self.assertEqual(visits, 2)
        self.assertEqual(report["status"], "unsettled")
        self.assertIsNone(report["binding"])

    def test_upgrade_requires_uninstalled_role_and_cases_even_when_both_processes_omit_them(self):
        p = self.project
        p.change()
        cases = [{"item": item, "example": "private " + item, "outcome": "allowed", "effect": "applied"}
                 for item in ("cli", "pre-commit", "commit-msg")]
        request = {"version": 1, "roles": ["cli", "pre-commit", "commit-msg"], "cases": cases}
        positive = self.upgrade(request)
        positive_only = self.upgrade(request, events=self.upgrade_examples(positive, request))
        self.assertFalse(positive_only["complete"])
        self.assertEqual({(gap["item"], gap["process"], gap["outcome"]) for gap in positive_only["coverage_gaps"]},
                         {(item, process, "refused") for item in adopt.EVENTS for process in ("existing", "fresh")})
        cases.extend({"item": item, "example": "missing input " + item, "outcome": "refused", "effect": "prevented"}
                     for item in adopt.EVENTS)
        empty = {**request, "roles": []}
        no_inventory = self.upgrade(empty, events=self.upgrade_examples(self.upgrade(empty), empty))
        self.assertFalse(no_inventory["complete"])
        self.assertIn("requirements", no_inventory["pending"])
        before = self.upgrade(request)
        report = self.upgrade_examples(before, request)
        result = self.upgrade(request, events=report)
        self.assertTrue(result["complete"], result)
        self.assertNotIn("private pre-commit", json.dumps(result))
        for missing in ("existing", "fresh", "both"):
            events = [row for row in report["events"] if row["item"] != "commit-msg" or row["outcome"] == "allowed"
                      or missing not in ("both", row["process"])]
            held = self.upgrade(request, events={**report, "events": events})
            self.assertFalse(held["complete"])
            self.assertEqual(len(held["coverage_gaps"]), 2 if missing == "both" else 1)
        for field, value in (("outcome", "skipped"), ("invocation", "explicit"), ("effect", "unknown"),
                             ("loaded_sha256", "0" * 64)):
            changes = [dict(row, **{field: value}) if row["process"] == "existing" else row
                       for row in report["events"]]
            self.assertFalse(self.upgrade(request, events={**report, "events": changes})["complete"])
        for absent in ("SessionStart", "preflight", "pre-push", "ai_docs", "Stop", "skill:missing"):
            selected = {**request, "roles": [absent]}
            required = self.upgrade(selected)
            current = self.upgrade(selected, events={**report, "binding": required["binding"]})
            self.assertFalse(current["complete"])
            self.assertIn(absent, current["pending"])
            self.assertEqual(current["roles"][absent]["state"], "missing")
        stale = self.upgrade(request, events=report, entry={
            "python": p.python, "module": str(p.package / "obtain.py"), "version": "0.1.0"})
        self.assertFalse(stale["complete"])
        self.assertIn("cli", stale["pending"])
        self.assertIn("observations", stale["pending"])

    def _notice_files(self, paths):
        def snapshot(path):
            if not os.path.lexists(path):
                return None
            info = path.lstat()
            return (path.read_bytes(), info.st_mode, info.st_uid, info.st_gid, info.st_dev,
                    info.st_ino, info.st_nlink, info.st_mtime_ns, info.st_ctime_ns)

        return {path: snapshot(path) for path in paths}

    def _adopt_notice_case(self, *, occupant=None, supplied=None):
        p = self.project
        adopt.Bundle(p.bundle).check_notices()
        terms = write(p.root / "LICENSE", "Project terms\n", 0o640)
        method = write(p.root / "practice.toml", fixture["METHOD"].replace(
            b"Identify the reader.", b"Identify the project reviewer.").replace(
                b'revision = "1"', b'revision = "2"'), 0o600)
        self.assertNotEqual(method.read_bytes(), (p.bundle / "docs/method/base.toml").read_bytes())
        if occupant == "foreign":
            write(p.notice, "Other notice\n", 0o640)
        if occupant == "retained":
            write(p.selection, json.dumps({"version": 1, "templates": {"task": "forms/task.md"},
                                           "handlers": {}, "skills": {}, "codex": False}))
            self.assertEqual(p.change("apply", "license")["status"], "done")
            self.assertEqual(set(json.loads(self.state.read_bytes())["items"]), {"license"})
            self.assertTrue(p.notice.is_file())
        self.assertEqual(os.path.lexists(p.notice), occupant is not None)

        other = write(p.hooks / "commit-msg", "#!/bin/sh\nexit 0\n", 0o755)
        paths = [method, terms, other, p.selection]
        if supplied is None:
            paths.append(p.notice)
        hook = p.hooks / "pre-commit"
        binding = None
        if supplied != "handler":
            write(hook, "#!/bin/sh\nexec git diff --cached --check\n", 0o755)
            paths.append(hook)
            binding = {"sha256": fixture["sha"](hook)}
        templates = {"task": "forms/task.md"} if supplied == "template" else {}
        write(p.selection, json.dumps({"version": 1, "method": method.name, "templates": templates,
                                       "handlers": {"pre-commit": binding}, "skills": {}, "codex": False}))
        protected = self._notice_files(paths)
        required = supplied is not None or occupant == "retained"
        roles = {"method", "profile", "pre-commit"}
        if required:
            roles.add("license")
        if templates:
            roles.add("template:task")

        plan = p.cli("plan")["items"]
        self.assertEqual(set(plan), roles)
        self.assertEqual(plan["pre-commit"]["requires"], ["profile"])
        if supplied == "handler":
            self.assertIn("license", plan["profile"]["requires"])
        elif supplied == "template":
            self.assertIn("template:task", plan["profile"]["requires"])
            self.assertNotIn("license", plan["profile"]["requires"])
            self.assertIn("license", plan["template:task"]["requires"])
        else:
            self.assertEqual(plan["profile"]["requires"], ["method"])
        self.assertEqual(self._notice_files(paths), protected)
        applied = p.change()
        self.assertEqual(applied["status"], "done", applied)
        items = json.loads(self.state.read_bytes())["items"]
        self.assertEqual(set(items), roles)
        self.assertTrue(all(row["phase"] == "installed" for row in items.values()))
        self.assertEqual(items["method"]["owner"], "project")
        self.assertEqual(items["profile"]["owner"], "graphvon")
        self.assertEqual(items["pre-commit"]["owner"], "graphvon" if supplied == "handler" else "project")
        if binding:
            self.assertEqual(applied["results"]["pre-commit"], "reused")
        if supplied is None:
            self.assertFalse(any("license" in row["dependencies"] for row in items.values()))
        if required:
            self.assertEqual(p.notice.read_bytes(), (p.bundle / "LICENSE").read_bytes())
        profile = json.loads(p.profile.read_bytes())
        self.assertEqual(profile["selected_events"], ["pre-commit"])
        self.assertEqual(profile["handlers"], {
            "pre-commit": {"path": str(hook), "sha256": fixture["sha"](hook)}})
        verified = p.cli("verify")
        self.assertEqual(verified["status"], "prepared", verified)
        self.assertEqual(verified["execution"]["pre-commit"], "unobserved")
        self.assertEqual(self._notice_files(paths), protected)

        cases = [{"item": key, "example": "read " + key, "outcome": "invoked", "effect": "visible"}
                 for key in ("cli", "method")]
        cases.extend({"item": "pre-commit", "example": name, "outcome": decision, "effect": effect}
                     for name, decision, effect in (("valid", "allowed", "applied"),
                                                     ("invalid", "refused", "prevented"),
                                                     ("corrected", "allowed", "applied")))
        request = {"version": 1, "roles": ["cli", "method", "pre-commit"], "cases": cases}
        initial = self.upgrade(request)
        self.assertFalse(initial["complete"])
        alternatives = ["method", "pre-commit"] if binding else ["method"]
        request["alternatives"] = [{"item": name, "binding": initial["roles"][name]["binding"],
                                    "owner": "project", "decision": "reviewed " + name} for name in alternatives]
        pending = self.upgrade(request)
        self.assertFalse(pending["complete"])
        # Only the report comparison is simulated. It never grants operational authority.
        observed = self.upgrade_examples(pending, request)
        accepted = self.upgrade(request, events=observed)
        self.assertEqual(accepted["status"], "verified with exceptions", accepted)
        self.assertTrue(accepted["complete"])
        self.assertIsNone(accepted["same_attempt_verified"])
        self.assertEqual(set(accepted["exceptions"]), set(alternatives))
        for item in alternatives:
            row = accepted["roles"][item]
            self.assertEqual(row["state"], "approved exception")
            self.assertFalse(row["matches_target"])
            self.assertTrue(row["observed"])
        notice = accepted["notice"]
        self.assertEqual(notice["state"], "required" if required else "not selected")
        self.assertIs(notice["recorded"], required)
        self.assertEqual(notice["file"], "present" if p.notice.exists() else "absent")
        self.assertNotIn("license", accepted["pending"])
        if required:
            self.assertTrue(accepted["roles"]["license"]["matches_target"])
        else:
            self.assertNotIn("license", accepted["roles"])
            self.assertFalse(any(gap["item"] == "license" for gap in accepted["coverage_gaps"]))
        self.assertEqual(self._notice_files(paths), protected)
        return request, observed, protected

    def test_project_method_and_equivalent_have_no_unrequested_notice(self):
        request, observed, protected = self._adopt_notice_case()
        events = [event for event in observed["events"] if
                  (event["item"], event["process"], event["outcome"]) != ("pre-commit", "existing", "refused")]
        self.assertEqual(len(events) + 1, len(observed["events"]))
        held = self.upgrade(request, events={**observed, "events": events})
        self.assertFalse(held["complete"])
        self.assertFalse(held["roles"]["pre-commit"]["observed"])
        self.assertNotIn("license", held["pending"])
        self.assertEqual(self._notice_files(protected), protected)

    def test_project_only_selection_preserves_a_foreign_file_at_the_notice_path(self):
        _, _, protected = self._adopt_notice_case(occupant="foreign")
        self.assertEqual(self.project.change("remove")["status"], "done")
        self.assertEqual(self._notice_files(protected), protected)

    def test_retained_notice_remains_required_when_the_last_dependency_leaves(self):
        request, observed, protected = self._adopt_notice_case(occupant="retained")
        repeated = self.upgrade(request, events=observed)
        self.assertTrue(repeated["complete"], repeated)
        self.assertTrue(repeated["notice"]["recorded"])
        self.assertEqual(self.project.change("remove")["results"]["license"], "retain Graphvon notice")
        self.assertEqual(self._notice_files(protected), protected)

    def _check_lost_notice(self, supplied, *, lose_file, lose_record):
        p = self.project
        request, accepted, protected = self._adopt_notice_case(supplied=supplied)
        if lose_file:
            p.notice.rename(p.base / "withheld-notice")
        if lose_record:
            # Remove only the fixture entry, leaving a well-formed envelope and dependent records.
            journal = json.loads(self.state.read_bytes())
            del journal["items"]["license"]
            journal.pop("sha256")
            journal["sha256"] = content_digest(journal)
            self.state.write_text(json.dumps(journal))
        after_loss = tree(p.root)
        remaining = self._notice_files([p.notice, self.state, p.profile, p.hooks / "pre-commit"])
        current = self.upgrade(request)
        self.assertNotEqual(current["binding"], accepted["binding"])
        held = self.upgrade(request, events=self.upgrade_examples(current, request))
        self.assertFalse(held["complete"])
        self.assertNotIn("observations", held["pending"])
        self.assertIn("license", held["pending"])
        self.assertEqual(held["notice"]["state"], "required")
        self.assertEqual(held["notice"]["file"], "absent" if lose_file else "present")
        self.assertIs(held["notice"]["recorded"], not lose_record)
        self.assertFalse(held["roles"]["license"]["matches_target"])
        self.assertTrue(held["notice"]["next"])
        self.assertEqual(self._notice_files(remaining), remaining)
        self.assertEqual(self._notice_files(protected), protected)
        self.assertEqual(tree(p.root), after_loss)

    def test_loss_of_notice_file_keeps_the_handler_dependency(self):
        self._check_lost_notice("handler", lose_file=True, lose_record=False)

    def test_loss_of_notice_record_is_not_cured_by_matching_bytes(self):
        self._check_lost_notice("handler", lose_file=False, lose_record=True)

    def test_loss_of_both_notice_inputs_keeps_the_handler_dependency(self):
        self._check_lost_notice("handler", lose_file=True, lose_record=True)

    def test_loss_of_both_notice_inputs_keeps_the_transitive_template_dependency(self):
        self._check_lost_notice("template", lose_file=True, lose_record=True)

    def _check_selected_roles(self, selected, *, client=False):
        p = self.project
        write(p.selection, json.dumps({"version": 1, "templates": {}, "skills": {},
                                       "handlers": dict.fromkeys(selected), "codex": client}))
        self.assertEqual(p.change()["status"], "done")
        self.assertEqual(set(json.loads(p.profile.read_bytes())["handlers"]), set(selected))
        controls = [*selected, *(["ai_docs"] if client else [])]
        cases = [{"item": "cli", "example": "read version", "outcome": "allowed", "effect": "applied"}]
        cases.extend({"item": item, "example": f"{item} {outcome}", "outcome": outcome, "effect": effect}
                     for item in controls
                     for outcome, effect in (("allowed", "applied"), ("refused", "prevented")))
        request = {"version": 1, "roles": ["cli", *controls], "cases": cases}
        before = self.upgrade(request)
        for item in controls:
            self.assertTrue(before["roles"][item]["matches_target"], before)
        events = self.upgrade_examples(before, request)
        accepted = self.upgrade(request, events=events)
        self.assertTrue(accepted["complete"], accepted)
        self.assertIsNone(accepted["same_attempt_verified"])
        self.assertEqual(accepted["git_scope"]["selected"], sorted(selected))
        self.assertEqual(accepted["git_scope"]["required"], sorted(selected))
        self.assertEqual(set(accepted["git_scope"]["unselected"]), set(adopt.EVENTS) - set(selected))
        self.assertTrue(all(accepted["roles"][key]["observed"] for key in controls))

        # Keep the same examples and remove just one automatic refusal in the active process.
        partial = [row for row in events["events"]
                   if (row["item"], row["process"], row["outcome"]) != (controls[0], "existing", "refused")]
        self.assertEqual(len(partial) + 1, len(events["events"]))
        held = self.upgrade(request, events={**events, "events": partial})
        self.assertFalse(held["complete"])
        self.assertTrue(any((gap["item"], gap["process"], gap["outcome"]) ==
                            (controls[0], "existing", "refused") for gap in held["coverage_gaps"]))

        # The identical installation is incomplete if its independent inventory requires another role.
        for absent in set(adopt.EVENTS) - set(selected):
            self.assertFalse(os.path.lexists(p.hooks / absent))
            required = {**request, "roles": [*request["roles"], absent]}
            extra = self.upgrade(required)
            self.assertNotEqual(extra["binding"], before["binding"])
            observed = self.upgrade_examples(extra, request)
            missing = self.upgrade(required, events=observed)
            self.assertFalse(missing["complete"])
            self.assertIn(absent, missing["pending"])
            self.assertFalse(os.path.lexists(p.hooks / absent))

    def test_upgrade_honors_a_pre_commit_only_selection(self):
        self._check_selected_roles(["pre-commit"])

    def test_upgrade_honors_a_commit_msg_only_selection(self):
        self._check_selected_roles(["commit-msg"])

    def test_upgrade_honors_a_client_only_selection(self):
        # This fixture supplies just the documentation check, without a completion hook.
        self._check_selected_roles([], client=True)

    def test_unselected_git_launcher_holds_only_the_conflicting_slot(self):
        p = self.project
        write(p.selection, json.dumps({"version": 1, "handlers": {"pre-commit": None},
                                       "skills": {}, "templates": {}, "codex": False}))
        self.assertEqual(p.change()["status"], "done")
        p.git("add", "--", ".graphvon")
        message = write(p.base / "subject", "Keep the selected role\n")
        slot = p.hooks / "commit-msg"
        location = p.git("rev-parse", "--path-format=absolute", "--git-path", "hooks/commit-msg").strip()
        self.assertEqual(Path(location), slot)
        self.assertFalse(os.path.lexists(slot))
        request = {"version": 1, "roles": ["cli", "pre-commit"], "cases": [
            {"item": "cli", "example": "query", "outcome": "allowed", "effect": "applied"},
            {"item": "pre-commit", "example": "valid index", "outcome": "allowed", "effect": "applied"},
            {"item": "pre-commit", "example": "invalid index", "outcome": "refused", "effect": "prevented"},
        ]}

        def saved(path):
            info = path.lstat()
            return (path.read_bytes(), info.st_dev, info.st_ino, info.st_uid, info.st_gid,
                    info.st_mode, info.st_nlink, info.st_mtime_ns, info.st_ctime_ns)

        protected = (p.selection, p.profile, self.state, p.method, p.hooks / "pre-commit", message)
        unchanged = {path: saved(path) for path in protected}

        def observe():
            # Rebuild synthetic events for this binding. They only cover the two requested roles.
            before = self.upgrade(request)
            report = self.upgrade(request, events=self.upgrade_examples(before, request))
            self.assertEqual(report["binding"], before["binding"])
            self.assertIsNone(report["same_attempt_verified"])
            self.assertFalse(report["coverage_gaps"], report)
            for item in request["roles"]:
                self.assertTrue(report["roles"][item]["observed"], report)
            scope = report["git_scope"]
            for key in ("declared", "selected", "profile", "journal", "required"):
                self.assertEqual(scope[key], ["pre-commit"])
            self.assertNotIn("commit-msg", report["roles"])
            self.assertEqual(set(scope["unselected"]), {"commit-msg"})
            self.assertEqual({path: saved(path) for path in protected}, unchanged)
            return report

        empty = observe()
        self.assertTrue(empty["complete"], empty)
        self.assertEqual(empty["git_scope"]["unselected"]["commit-msg"]["state"], "absent")
        self.assertFalse(os.path.lexists(slot))

        # Exercise the supplied launcher explicitly. This does not establish an automatic invocation.
        source = (p.bundle / "integrations/git/commit-msg").read_text()
        write(slot, source.replace("@GRAPHVON_PYTHON@", shlex.quote(p.python)), 0o755)
        launcher = saved(slot)
        command = ["git", "hook", "run", "commit-msg", "--", str(message)]
        denied = p.run_process(command, status=1)
        self.assertIn("graphvon commit-msg: blocked", denied.stderr)
        self.assertIn("Git event is outside the selected profile.", denied.stderr)
        conflict = observe()
        self.assertNotEqual(conflict["binding"], empty["binding"])
        self.assertFalse(conflict["complete"])
        self.assertEqual(set(conflict["pending"]), {"commit-msg"})
        self.assertEqual(conflict["pending"], conflict["git_scope"]["conflicts"])
        self.assertIn("outside the selection", conflict["pending"]["commit-msg"])
        self.assertIn("owner", conflict["pending"]["commit-msg"])
        unselected = conflict["git_scope"]["unselected"]["commit-msg"]
        self.assertEqual(unselected["state"], "present")
        self.assertEqual(unselected["role"], "unselected")
        self.assertEqual(unselected["ownership"], "unknown")
        repeated = observe()
        self.assertEqual(repeated["binding"], conflict["binding"])
        self.assertEqual(repeated["pending"], conflict["pending"])
        self.assertFalse(repeated["complete"])
        self.assertEqual(saved(slot), launcher)

        # Change only this fixture-owned slot to a working, unrelated local command.
        slot.rename(p.base / "retained-launcher")
        write(slot, "#!/bin/sh\nprintf '%s\\n' 'fixture-local-message'\n", 0o755)
        local = saved(slot)
        invoked = p.run_process(command)
        self.assertEqual((invoked.stdout + invoked.stderr).splitlines().count("fixture-local-message"), 1)
        neutral = observe()
        self.assertNotIn(neutral["binding"], {empty["binding"], conflict["binding"]})
        self.assertTrue(neutral["complete"], neutral)
        self.assertFalse(neutral["pending"])
        self.assertFalse(neutral["git_scope"]["conflicts"])
        external = neutral["git_scope"]["unselected"]["commit-msg"]
        self.assertEqual(external["state"], "present")
        self.assertEqual(external["role"], "unselected")
        self.assertEqual(external["ownership"], "unknown")
        self.assertEqual(saved(slot), local)

    def test_upgrade_does_not_treat_a_lost_handler_as_a_smaller_selection(self):
        p = self.project
        p.change()  # Omission of the handlers map selects the supplied pair.
        expected = ["commit-msg", "pre-commit"]
        cases = [{"item": "cli", "example": "read version", "outcome": "allowed", "effect": "applied"}]
        cases.extend({"item": key, "example": f"{key} {outcome}", "outcome": outcome, "effect": effect}
                     for key in expected
                     for outcome, effect in (("allowed", "applied"), ("refused", "prevented")))
        request = {"version": 1, "roles": ["cli", *expected], "cases": cases}
        before = self.upgrade(request)
        verified = self.upgrade(request, events=self.upgrade_examples(before, request))
        self.assertTrue(verified["complete"], verified)
        self.assertFalse(verified["pending"])
        self.assertFalse(verified["coverage_gaps"])
        for name in expected:
            self.assertTrue(verified["roles"][name]["matches_target"])
            self.assertTrue(verified["roles"][name]["observed"])
        # This is an inventory comparison with synthetic events, not a joint client attempt.
        self.assertIsNone(verified["same_attempt_verified"])
        selection = p.selection.read_bytes()
        (p.hooks / "commit-msg").rename(p.base / "disconnected")
        remaining = tree(p.root)
        after = self.upgrade(request)
        self.assertNotEqual(after["binding"], verified["binding"])
        # Observe the remaining roles against the new binding. The original requirements stay fixed.
        surviving = [case for case in cases if case["item"] != "commit-msg"]
        observations = self.upgrade_examples(after, {**request, "cases": surviving})
        lost = self.upgrade(request, events=observations)
        self.assertEqual(lost["binding"], after["binding"])
        self.assertFalse(lost["complete"])
        self.assertNotIn("observations", lost["pending"])
        self.assertIn("commit-msg", lost["pending"])
        self.assertEqual(lost["roles"]["commit-msg"]["state"], "missing")
        self.assertFalse(lost["roles"]["commit-msg"]["matches_target"])
        self.assertFalse(lost["roles"]["commit-msg"]["observed"])
        for item in ("cli", "pre-commit"):
            self.assertTrue(lost["roles"][item]["observed"])
        for field in ("declared", "selected", "profile", "journal", "required"):
            self.assertEqual(lost["git_scope"][field], expected)
        self.assertNotIn("commit-msg", lost["git_scope"]["unselected"])
        gaps = {(row["item"], row["process"], row["outcome"]) for row in lost["coverage_gaps"]}
        self.assertEqual(gaps, {("commit-msg", process, outcome)
                                for process in ("existing", "fresh") for outcome in ("allowed", "refused")})
        self.assertEqual(p.selection.read_bytes(), selection)
        self.assertEqual(tree(p.root), remaining)

    def test_upgrade_of_materials_only_does_not_require_an_executable_profile(self):
        p = self.project
        write(p.selection, json.dumps({"version": 1, "templates": {"guide": "guide.md"},
                                       "skills": {}, "handlers": {}, "codex": False}))
        self.assertEqual(p.change()["status"], "done")
        item = "template:guide"
        self.assertFalse(p.profile.exists())
        request = {"version": 1, "roles": ["cli", item], "cases": [
            {"item": "cli", "example": "query", "outcome": "allowed", "effect": "applied"},
            {"item": item, "example": "open guide", "outcome": "invoked", "effect": "visible"}]}
        before = self.upgrade(request)
        proof = self.upgrade_examples(before, request)
        received = self.upgrade(request, events=proof)
        self.assertTrue(received["complete"], received)
        self.assertTrue(received["roles"][item]["observed"])
        self.assertFalse(p.profile.exists())
        self.assertFalse(p.client.exists())
        for event in adopt.EVENTS:
            self.assertFalse(os.path.lexists(p.hooks / event))

    def test_upgrade_retained_material_needs_scoped_decision_and_observed_use(self):
        p = self.project
        guide = write(p.root / "handbook.md", "# Reviewed project guide\n")
        write(p.selection, json.dumps({"version": 1, "templates": {"guide": guide.name},
                                       "skills": {}, "codex": False}))
        p.change()
        installed = adopt.read(guide)
        item = "template:guide"
        cases = [{"item": name, "example": name, "outcome": "allowed", "effect": "applied"}
                 for name in ("cli", "pre-commit", "commit-msg", item)]
        cases.extend({"item": name, "example": "reject " + name, "outcome": "refused", "effect": "prevented"}
                     for name in adopt.EVENTS)
        request = {"version": 1, "roles": [item], "cases": cases}
        first = self.upgrade(request)
        self.assertEqual(first["roles"][item]["state"], "alternative pending")
        decision = {"item": item, "owner": "project", "decision": "reviewed reuse",
                    "binding": first["roles"][item]["binding"]}
        selected = {**request, "alternatives": [decision]}
        approved = self.upgrade(selected)
        self.assertFalse(approved["complete"])
        events = self.upgrade_examples(approved, selected)
        verified = self.upgrade(selected, events=events)
        self.assertTrue(verified["complete"], verified)
        self.assertEqual(verified["exceptions"], [item])
        self.assertFalse(verified["roles"][item]["matches_target"])
        self.assertTrue(adopt.same_file(installed, adopt.read(guide)))
        stale = {**request, "alternatives": [{**decision, "binding": "0" * 64}]}
        self.assertFalse(self.upgrade(stale, events=events)["complete"])
        write(guide, "# Changed project decision\n")
        self.assertIn(item, self.upgrade(selected, events=events)["pending"])

    def test_upgrade_owner_send_cannot_cover_linked_send_or_missing_decision(self):
        p = self.project
        p.change()
        provider = {"availability": "files present", "matches_wheel": True, "version": "0.2.0"}
        push = {"owner": str(p.root), "state": "active", "provider": provider}
        linked = {"root": str(p.base / "linked"), "profile": {"pre_action": {"send": {}}},
                  "setup": True, "events": {key: {"provider": provider, "role": "selected", "executable": True}
                                              for key in adopt.EVENTS}}
        key = content_digest(linked["root"])
        sender = f"worktree:{key}:pre-push"
        cases = [{"item": item, "example": outcome, "outcome": outcome, "effect": effect}
                 for item in ("pre-push", sender)
                 for outcome, effect in (("allowed", "applied"), ("refused", "prevented"))]
        request = {"version": 1, "roles": ["pre-push"], "cases": cases}
        with (patch.object(inspection, "_linked_profiles", return_value={"members": {key: linked}, "complete": True}),
              patch.object(inspection, "_push_registration", return_value=push)):
            before = self.upgrade(request)
            self.assertNotEqual(before["roles"][sender]["binding"], before["roles"]["pre-push"]["binding"])
            observed = self.upgrade_examples(before, request)
            observed["events"] = [row for row in observed["events"] if row["item"] != sender]
            result = self.upgrade(request, events=observed)
            self.assertTrue(result["roles"]["pre-push"]["observed"])
            self.assertFalse(result["roles"][sender]["observed"])
            self.assertEqual(len([gap for gap in result["coverage_gaps"] if gap["item"] == sender]), 4)

    def test_upgrade_checks_independent_startup_and_preflight_against_actual_provider(self):
        p = self.project
        p.change()
        command = shlex.join([p.python, "-I", "-B", "-m", "graphvon.hook"])
        groups = {"SessionStart": [{"hooks": [{"type": "command", "command": command + " session-start"}]}],
                  "PreToolUse": [{"matcher": "^apply_patch$", "hooks": [{"type": "command", "command": command}]}]}
        write(p.user_hooks, json.dumps({"hooks": groups}))
        request = {"version": 1, "roles": [], "cases": []}
        with patch.object(inspection, "_assignment", return_value={"state": "locally bound", "budget_seconds": 6}):
            absent = self.upgrade(request)
            for item in ("SessionStart", "preflight"):
                self.assertIn(item, absent["pending"])
            request["owners"] = dict.fromkeys(("SessionStart", "preflight"), "client operator")
            observed = self.upgrade(request)
            for item in ("SessionStart", "preflight"):
                self.assertEqual(observed["roles"][item]["provider"], p.python)
                self.assertTrue(observed["roles"][item]["matches_target"])
            with (p.package / "hook.py").open("ab") as stream:
                stream.write(b"\n# changed installed provider\n")
            stale = self.upgrade(request)
            self.assertTrue({"SessionStart", "preflight"} <= stale["pending"].keys())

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
