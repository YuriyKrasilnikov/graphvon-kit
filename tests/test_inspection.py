"""Inspection through a second installation in disposable, offline checkouts."""

import json
import os
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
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
