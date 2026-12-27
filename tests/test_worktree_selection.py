"""Exercise the installed Git modules in disposable, isolated worktree groups."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import shlex
import shutil
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from graphvon import adopt
from graphvon.adoption_state import EVENTS, SharedPair, writer

if __package__:
    from .test_adoption import AdoptionFixture, METHOD, sha, write
else:
    from test_adoption import AdoptionFixture, METHOD, sha, write


class WorktreeSelectionTests(AdoptionFixture):
    real_git_provider = True

    def setUp(self):
        super().setUp()
        self.environment.update(GIT_AUTHOR_NAME="Contributor", GIT_COMMITTER_NAME="Contributor",
                                GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid")
        self.linked = self.add_worktree("linked")
        self.common = self.root / ".git"
        self.record = self.common / SharedPair.state
        self.config = sha(self.common / "config")
        self.shared = self.environment_copy("common interpreter's environment")
        self.options = ("--shared-python", self.shared)

    def environment_copy(self, name):
        destination = self.base / name
        shutil.copytree(Path(self.python).parent.parent, destination, symlinks=True)
        return str(destination / "bin/python")

    def add_worktree(self, name):
        root = self.base / name
        self.git("worktree", "add", "-q", "--orphan", str(root))
        return root

    def git_at(self, root, *args, status=0):
        return self.run_process(["git", *args], cwd=root, status=status)

    def private(self, root, name):
        path = self.git_at(root, "rev-parse", "--git-path", "graphvon/adoption/" + name)
        return root / path.stdout.rstrip("\n")

    def select(self, title, section, **extra):
        write(self.selection, json.dumps({
            "version": 1, "codex": False, "templates": {}, "skills": {},
            "documents": [{"path": "README.md", "headings": [title]}],
            "message": {"subject_required": True, "required_sections": [section]}, **extra,
        }))

    def preview(self, root):
        return self.cli("plan", *self.options, cwd=root)

    def operate(self, root, operation="apply", *, status=0, only=()):
        plan = self.preview(root)
        key = "plan_id" if operation == "apply" else "removal_id"
        args = [arg for item in only for arg in ("--only", item)]
        return self.cli(operation, *self.options, "--plan", plan[key], "--shared-owner",
                        "--coordinated", *args, cwd=root, status=status)

    def event(self, root, event, outcome, message="Subject\n", detail=""):
        args = []
        if event == "commit-msg":
            args = ["--", str(write(self.base / "proposed message", message))]
        result = self.git_at(root, "hook", "run", event, *args, status=int(outcome == "blocked"))
        self.assertIn(f"graphvon {event}: {outcome}", result.stderr)
        self.assertIn(detail, result.stderr)
        if outcome != "passed":
            self.assertNotIn(": passed", result.stderr)

    def both(self, root, outcome):
        for event in EVENTS:
            self.event(root, event, outcome)

    def rules(self, root, title, section, other_title="Other", other_section="Other"):
        document = write(root / "README.md", "## " + other_title + "\n")
        self.git_at(root, "add", "--all")
        self.event(root, "pre-commit", "blocked", detail=f"lacks heading '{title}'")
        write(document, "## " + title + "\n")
        self.git_at(root, "add", "--", "README.md")
        self.event(root, "pre-commit", "passed")
        self.event(root, "commit-msg", "blocked", f"Subject\n\n{other_section}: detail\n",
                   f"Missing commit section '{section}'")
        self.event(root, "commit-msg", "passed", f"Subject\n\n{section}: detail\n")
        self.assertEqual(sha(self.common / "config"), self.config)

    def slots(self):
        return [(path.stat().st_ino, path.stat().st_ctime_ns, sha(path))
                for path in (self.hooks / event for event in EVENTS)]

    def assert_released(self):
        self.assertFalse(self.record.exists())
        for event in EVENTS:
            self.assertFalse((self.hooks / event).exists())
        self.assertEqual(sha(self.common / "config"), self.config)

    def local_plan(self, root):
        runtime = adopt.Runtime("0.2.0", self.package, self.python)
        return adopt.Plan(root, self.bundle, runtime, self.selection, shared_python=Path(self.shared))

    def test_common_lock_encloses_one_local_lock(self):
        self.select("One", "Why")
        calls = []

        @contextmanager
        def observe(directory):
            with writer(directory) as descriptor:
                calls.append(("enter", directory))
                yield descriptor
                calls.append(("leave", directory))

        with patch.dict(os.environ, self.environment, clear=True), patch.object(adopt, "writer", observe):
            for root in (self.root, self.linked):
                plan = self.local_plan(root)
                calls.clear()
                result = plan.change("apply", plan.plan_id, coordinated=True, shared_owner=True)
                self.assertEqual(result["status"], "done", result)
                directories = [self.common] if root == self.root else [self.common, plan.checkout.git_dir]
                self.assertEqual(calls, [("enter", path) for path in directories]
                                 + [("leave", path) for path in reversed(directories)])

    def test_transition_projection_requires_only_the_shared_executor_interface(self):
        self.select("One", "Why")
        with patch.dict(os.environ, self.environment, clear=True):
            plan = self.local_plan(self.linked)
            self.assertIsNotNone(plan.shared)
            plan.shared = SimpleNamespace(executor=plan.shared.executor)
            plan._check_git_profile(plan.items["profile"])

    def test_shared_executor_must_read_the_proposed_method_before_selection(self):
        self.select("One", "Why")
        with patch.dict(os.environ, self.environment, clear=True):
            plan = self.local_plan(self.linked)
            profile = plan.items["profile"].proposed
            original = [adopt.read(self.hooks / event) for event in EVENTS]
            with self.assertRaisesRegex(adopt.Refusal, "profile or method"):
                adopt._validate_executor_profile(plan.shared.executor, profile,
                                                 adopt.File(b"version = 2\n", 0o644))
            self.assertFalse(self.private(self.linked, "profile.json").exists())
            self.assertFalse(self.record.exists())
            self.assertEqual([adopt.read(self.hooks / event) for event in EVENTS], original)

    def test_shared_validation_reuses_only_confirmed_executor_and_exact_inputs(self):
        self.select("One", "Why")
        with patch.dict(os.environ, self.environment, clear=True), patch.object(
                adopt, "_validate_executor_profile", wraps=adopt._validate_executor_profile) as validate:
            plan = self.local_plan(self.linked)
            self.assertEqual(plan.revalidate(), plan.plan_id)
            result = plan.change("apply", plan.plan_id, coordinated=True, shared_owner=True)
            self.assertEqual(result["status"], "done", result)
            self.assertEqual(validate.call_count, 1)
            fresh = self.local_plan(self.linked)
            before = self.slots(), sha(self.record), sha(self.private(self.linked, "profile.json"))
            provider = fresh.shared.executor.package / "git_docs.py"
            write(provider, provider.read_bytes() + b"\n# Changed after preview.\n")
            with self.assertRaisesRegex(adopt.Refusal, "executor changed"):
                fresh.revalidate()
            result = fresh.change("apply", fresh.plan_id, coordinated=True, shared_owner=True)
            self.assertEqual(result["status"], "incomplete")
            self.assertFalse(result["results"])
            self.assertEqual(validate.call_count, 2)
            self.assertEqual((self.slots(), sha(self.record), sha(self.private(self.linked, "profile.json"))), before)

    def test_old_executor_cannot_silently_ignore_selected_pre_action(self):
        self.select("One", "Why")
        with patch.dict(os.environ, self.environment, clear=True):
            plan = self.local_plan(self.linked)
            profile = adopt._json(plan.items["profile"].proposed)
            profile["pre_action"] = {"commit-msg": {"scope": "project", "operation": "commit",
                                                     "authority": str(self.base / "authority.json"),
                                                     "authority_sha256": "a" * 64}}
            # The unextended fixture accepts extra profile fields. It must
            # still declare and validate this selected capability explicitly.
            provider = plan.shared.executor.package / "git_docs.py"
            write(provider, provider.read_bytes() + b"\nglobals().pop('validate_pre_action', None)\n")
            with self.assertRaisesRegex(adopt.Refusal, "profile or method"):
                adopt._validate_executor_profile(plan.shared.executor,
                    adopt.File(json.dumps(profile).encode(), 0o600), plan.items["method"].proposed)
            self.assertFalse(self.private(self.linked, "profile.json").exists())
            self.assert_released()

    def test_group_inspection_lists_once_at_each_boundary_and_rechecks_every_route(self):
        self.select("One", "Why")
        self.operate(self.root)
        late = [self.add_worktree(f"neighbor-{n}") for n in range(35)]
        before = self.slots()
        with patch.dict(os.environ, self.environment, clear=True):
            plan = self.local_plan(self.linked)
            roots = plan.checkout.roots
            self.assertEqual(len(roots), 37)
            self.assertEqual(set(roots), {self.root, self.linked, *late})
            with patch.object(adopt.subprocess, "run", wraps=adopt.subprocess.run) as run:
                plan.shared.check(plan.bundle)
            commands = [call.args[0] for call in run.call_args_list]
            lists = [args for args in commands if "worktree" in args and "list" in args]
            routes = [Path(args[args.index("-C") + 1]) for args in commands
                      if "rev-parse" in args and "--git-common-dir" in args]
            self.assertEqual(len(lists), 2)
            self.assertCountEqual(routes, roots)
            with patch.object(adopt.Checkout, "registrations", side_effect=[roots, roots[:-1]]):
                with self.assertRaises(adopt.Refusal):
                    plan.shared.check(plan.bundle)
            foreign = write(self.private(late[-1], "profile.json"), "Unclaimed\n")
            result = plan.change("apply", plan.plan_id, coordinated=True, shared_owner=True)
            self.assertIn("profile", result["blocked"])
            self.assertFalse(result["results"])
            self.assertEqual(foreign.read_text(), "Unclaimed\n")
        self.assertEqual(self.slots(), before)
        self.rules(self.root, "One", "Why")

    def prepare_newer_release(self):
        old_bundle = self.base / "original-bundle"
        shutil.copytree(self.bundle, old_bundle)
        old_python = self.python
        self.python = self.environment_copy("new installer")
        site = Path(self.run_process([self.python, "-I", "-B", "-c",
                                     "import sysconfig; print(sysconfig.get_path('purelib'))"]).stdout.strip())
        self.package = site / "graphvon"
        metadata = site / "graphvon-0.2.0.dist-info"
        metadata.rename(site / "graphvon-0.4.0.dist-info")
        write(site / "graphvon-0.4.0.dist-info/METADATA", "Name: graphvon\nVersion: 0.4.0\n")
        (self.bundle / self.wheel).unlink()
        self.wheel = "graphvon-0.4.0-py3-none-any.whl"
        with ZipFile(self.bundle / self.wheel, "w") as archive:
            for path in [*self.package.glob("*.py"), site / "graphvon-0.4.0.dist-info/METADATA"]:
                archive.write(path, path.relative_to(site))
        self.inventory("b", "0.4.0")
        return old_bundle, old_python

    def install_newer_consumer(self):
        old_bundle, old_python = self.prepare_newer_release()
        self.select("Two", "How", codex=True)
        self.operate(self.linked)
        return old_bundle, old_python

    def test_different_local_release_keeps_shared_executor_active_client_and_ownership(self):
        from graphvon.inspection import inspect_checkout

        self.select("One", "Why", codex=True)
        self.operate(self.root)
        self.rules(self.root, "One", "Why")
        original_slots = self.slots()
        old_bundle, old_python = self.install_newer_consumer()
        self.rules(self.linked, "Two", "How", "One", "Why")
        self.rules(self.root, "One", "Why", "Two", "How")
        self.assertEqual(self.slots(), original_slots)
        for root, python in ((self.root, old_python), (self.linked, self.python)):
            client = json.loads((root / ".codex/hooks.json").read_bytes())
            command = shlex.split(client["hooks"]["PreToolUse"][0]["hooks"][0]["command"])
            self.assertEqual(command[0], python)
            before = (root / ".graphvon/method.toml").read_bytes()
            event = {"hook_event_name": "PreToolUse", "tool_name": "apply_patch", "cwd": str(root),
                     "tool_input": {"command": "*** Begin Patch\n*** Delete File: .graphvon/method.toml\n*** End Patch\n"}}
            response = json.loads(self.run_process(command, cwd=root, data=json.dumps(event)).stdout)
            self.assertEqual(response["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertEqual((root / ".graphvon/method.toml").read_bytes(), before)
        with patch.dict(os.environ, self.environment, clear=True):
            runtime = adopt.Runtime("0.4.0", self.package, self.python)
            observed = inspect_checkout(self.linked, runtime, codex_settings=self.settings)
        self.assertTrue(observed["shared_pair"]["selected_here"])
        self.assertEqual(observed["shared_pair"]["recovery"]["selections"], 2)
        for event in observed["git"].values():
            self.assertEqual(event["ownership"], "graphvon")
            self.assertEqual(event["provider"]["version"], "0.2.0")
        for root in (self.root, self.linked):
            self.git_at(root, "rm", "--cached", "--", ".codex/hooks.json")
        self.operate(self.linked, "remove")
        self.assertEqual(self.slots(), original_slots)
        self.both(self.linked, "inactive")
        self.select("One", "Why", codex=True)
        self.bundle, self.python = old_bundle, old_python
        self.operate(self.root, "remove")
        self.assert_released()

    def withdraw_original_first(self):
        self.select("One", "Why", codex=True)
        self.operate(self.root)
        old_bundle, old_python = self.install_newer_consumer()
        self.rules(self.linked, "Two", "How")
        self.git_at(self.linked, "rm", "--cached", "--", ".codex/hooks.json")
        profile = self.private(self.linked, "profile.json")
        journal = self.private(self.linked, "state.json")
        before = self.slots(), sha(profile), sha(journal)
        newer = self.bundle, self.python
        self.bundle, self.python = old_bundle, old_python
        self.select("One", "Why", codex=True)
        self.operate(self.root, "remove")
        self.assertEqual((self.slots(), sha(profile), sha(journal)), before)
        self.both(self.root, "inactive")
        self.event(self.linked, "pre-commit", "passed")
        self.event(self.linked, "commit-msg", "passed", "Subject\n\nHow: checked\n")
        self.bundle, self.python = newer
        self.select("Two", "How", codex=True)
        self.assertEqual(self.preview(self.linked)["shared_pair"]["selections"], 1)
        return profile, journal

    def test_last_newer_consumer_releases_older_pair(self):
        profile, journal = self.withdraw_original_first()
        method = self.linked / ".graphvon/method.toml"
        before = sha(method)
        result = self.operate(self.linked, "remove")
        self.assertEqual(result["worktree_exit"], {"local_record": False, "remaining_bindings": []})
        self.assert_released()
        for path in (profile, journal, self.linked / ".codex/hooks.json"):
            self.assertFalse(path.exists())
        self.assertEqual(sha(method), before)

    def test_new_pair_still_requires_matching_executor(self):
        # Prepare the newer release without installing an original pair.
        self.select("Two", "How", codex=True)
        self.prepare_newer_release()
        result = self.operate(self.linked, status=1)
        self.assertIn("profile", result["blocked"])
        self.assertFalse(result["results"])
        self.assert_released()
        for path in (self.private(self.linked, "profile.json"), self.private(self.linked, "state.json"),
                     self.linked / ".codex/hooks.json", self.linked / ".graphvon/method.toml"):
            self.assertFalse(path.exists())

    def test_resume_last_newer_consumer_after_pair_confirmation(self):
        profile, journal = self.withdraw_original_first()
        old_id = self.preview(self.linked)["removal_id"]
        script = """
import os, sys
from graphvon import adopt, adoption_state
confirm = adoption_state.SharedPair.confirm
def stop(pair, local, *, removing):
    confirm(pair, local, removing=removing)
    if removing:
        os._exit(73)
adoption_state.SharedPair.confirm = stop
sys.exit(adopt.main())
"""
        self.run_process([self.python, "-I", "-B", "-c", script, "remove", "--bundle", str(self.bundle),
                          "--profile", str(self.selection), "--codex-settings", str(self.settings), *self.options,
                          "--plan", old_id, "--shared-owner", "--coordinated"], status=73, cwd=self.linked)
        self.assert_released()
        self.assertFalse((self.linked / ".codex/hooks.json").exists())
        method = self.linked / ".graphvon/method.toml"
        before = sha(profile), sha(journal), sha(method)
        fresh = self.preview(self.linked)
        self.assertNotEqual(fresh["removal_id"], old_id)
        self.assertEqual(fresh["shared_pair"]["selections"], 0)
        self.assertFalse(fresh["shared_pair"]["selected_here"])
        self.assertTrue(fresh["shared_pair"]["withdrawal_only"])
        self.assertFalse(self.operate(self.linked, "remove", only=("method",), status=1)["results"])
        self.cli("remove", *self.options, "--plan", fresh["removal_id"], "--coordinated",
                 cwd=self.linked, status=1)
        self.assertFalse(self.operate(self.linked, status=1)["results"])
        self.assertFalse((self.linked / ".codex/hooks.json").exists())
        replacement = self.environment_copy("replacement executor")
        other = ("--shared-python", replacement)
        plan = self.cli("plan", *other, cwd=self.linked)
        refused = self.cli("remove", *other, "--plan", plan["removal_id"], "--coordinated",
                           "--shared-owner", cwd=self.linked, status=1)
        self.assertFalse(refused["results"])
        foreign = write(self.hooks / "pre-commit", "#!/bin/sh\nexit 1\n", 0o755)
        self.assertFalse(self.operate(self.linked, "remove", status=1)["results"])
        self.assertEqual(foreign.read_text(), "#!/bin/sh\nexit 1\n")
        foreign.rename(self.base / "retained foreign hook")
        self.add_worktree("late")
        self.cli("remove", *self.options, "--plan", fresh["removal_id"], "--coordinated",
                 "--shared-owner", cwd=self.linked, status=2)
        self.assertEqual((sha(profile), sha(journal), sha(method)), before)
        self.assert_released()
        result = self.operate(self.linked, "remove")
        self.assertEqual(result["worktree_exit"], {"local_record": False, "remaining_bindings": []})
        self.assert_released()
        self.assertFalse(profile.exists())
        self.assertFalse(journal.exists())
        self.assertEqual(sha(method), before[-1])

    def test_intermediate_directory_link_blocks_activation_and_stale_recheck(self):
        self.select("One", "Why")
        python = Path(self.shared)
        executable = python.resolve(strict=True)
        redirect = Path(self.python).parent.parent / "upstream-python"
        redirect.symlink_to(executable.parent, target_is_directory=True)
        with patch.dict(os.environ, self.environment, clear=True):
            plan = self.local_plan(self.linked)
            self.assertIsNotNone(plan.shared)
            registered = adopt.Checkout.registrations

            def redirect_during_inspection(root):
                if not python.readlink().is_relative_to(redirect):
                    python.unlink()
                    python.symlink_to(redirect / executable.name)
                return registered(root)

            with patch.object(adopt.Checkout, "registrations", side_effect=redirect_during_inspection):
                result = plan.change("apply", plan.plan_id, coordinated=True, shared_owner=True)
            self.assertEqual(python.resolve(strict=True), executable)
            self.assertIn("profile", result["blocked"])
            self.assertFalse(result["results"])
        self.operate(self.linked, status=1)
        self.assertFalse(self.private(self.linked, "profile.json").exists())
        self.assert_released()

    def test_managed_directory_alias_is_bound_even_when_the_binary_is_unchanged(self):
        self.select("One", "Why")
        launcher = Path(self.shared)
        binary = launcher.resolve(strict=True)
        base = self.base / "managed"
        base.mkdir()
        version = base / "version"
        version.symlink_to(binary.parent, target_is_directory=True)
        alias = base / "current"
        alias.symlink_to(version.name, target_is_directory=True)
        launcher.unlink()
        launcher.symlink_to(alias / binary.name)
        self.operate(self.root)
        self.rules(self.root, "One", "Why")
        self.both(self.linked, "inactive")
        before = self.slots(), sha(self.record)
        with patch.dict(os.environ, self.environment, clear=True):
            plan = self.local_plan(self.linked)
            self.assertIsNotNone(plan.shared)
            alias.unlink()
            alias.symlink_to(binary.parent, target_is_directory=True)
            self.assertEqual(launcher.resolve(strict=True), binary)
            result = plan.change("apply", plan.plan_id, coordinated=True, shared_owner=True)
            self.assertIn("profile", result["blocked"])
            self.assertFalse(result["results"])
        self.assertTrue(all(self.setup_gaps(self.root)))
        self.operate(self.linked, status=1)
        self.assertEqual((self.slots(), sha(self.record)), before)
        alias.unlink()
        alias.symlink_to(version.name, target_is_directory=True)
        self.rules(self.root, "One", "Why")
        self.operate(self.root, "remove")
        self.assert_released()

    @unittest.skipUnless(shutil.which("uv"), "uv is needed for the offline venv check")
    def test_uv_venv_from_the_installed_base_python(self):
        # Exercise uv's actual launcher layout, including managed directory
        # aliases when the test interpreter comes from a managed installation.
        env = self.base / "uv shared"
        self.run_process(["uv", "venv", "--offline", "--no-config", "--no-cache",
                          "--no-python-downloads", "--python", str(Path(self.python).resolve()), str(env)])
        self.shared = str(env / "bin/python")
        self.options = ("--shared-python", self.shared)
        site = Path(self.run_process([self.shared, "-I", "-B", "-c",
                                      "import sysconfig; print(sysconfig.get_path('purelib'))"]).stdout.strip())
        for name in ("graphvon", "graphvon-0.2.0.dist-info", "yaml"):
            shutil.copytree(self.package.parent / name, site / name)
        self.select("One", "Why")
        self.operate(self.linked)
        self.rules(self.linked, "One", "Why")
        self.both(self.root, "inactive")
        self.operate(self.linked, "remove")
        self.assert_released()

    def setup_gaps(self, root):
        script = """
import json
from pathlib import Path
from graphvon.git_docs import check_setup
print(json.dumps([check_setup(Path.cwd(), staged=staged) for staged in (False, True)]))
"""
        return json.loads(self.run_process([self.python, "-I", "-B", "-c", script], cwd=root).stdout)

    def client_check(self, root):
        event = {"hook_event_name": "PreToolUse", "tool_name": "apply_patch", "cwd": str(root),
                 "tool_input": {"command": "*** Begin Patch\n*** Add File: example.md\n+Example\n*** End Patch\n"}}
        response = self.run_process([self.python, "-I", "-B", "-m", "graphvon.ai_docs"],
                                    cwd=root, data=json.dumps(event))
        self.assertFalse((root / "example.md").exists())
        return json.loads(response.stdout)

    def test_shared_interpreter_loss_is_visible_to_setup_and_client(self):
        self.select("One", "Why")
        self.operate(self.root)
        self.rules(self.root, "One", "Why")
        self.assertEqual(self.setup_gaps(self.root), [[], []])
        self.assertEqual(self.client_check(self.root), {})
        launcher = Path(self.shared)
        offline = launcher.rename(launcher.with_name("offline"))
        for event in EVENTS:
            args = ["--", "unused"] if event == "commit-msg" else []
            failure = self.git_at(self.root, "hook", "run", event, *args, status=127)
            self.assertNotIn(": passed", failure.stderr)
        for gaps in self.setup_gaps(self.root):
            self.assertIn("executor", " ".join(gaps))
        denial = self.client_check(self.root)["hookSpecificOutput"]
        self.assertEqual(denial["permissionDecision"], "deny")
        self.assertIn("executor", denial["permissionDecisionReason"])
        self.operate(self.root, "remove", status=1)
        offline.rename(launcher)
        self.rules(self.root, "One", "Why")
        self.assertEqual(self.client_check(self.root), {})

    def test_shared_yaml_loader_loss_stops_dispatch_setup_and_client_until_restored(self):
        self.select("One", "Why")
        self.operate(self.root)
        self.rules(self.root, "One", "Why")
        self.both(self.linked, "inactive")
        before = self.slots(), sha(self.record)
        loader, = Path(self.shared).parent.parent.glob("lib/python*/site-packages/yaml/loader.py")
        offline = loader.rename(self.base / "loader.py")
        command = [self.shared, "-I", "-B", "-c", "import yaml, graphvon.git_docs"]
        self.assertIn("yaml.loader", self.run_process(command, status=1).stderr)
        for root in (self.root, self.linked):
            for event in EVENTS:
                args = ["--", "unused"] if event == "commit-msg" else []
                failure = self.git_at(root, "hook", "run", event, *args, status=1)
                self.assertIn("yaml.loader", failure.stderr)
                self.assertNotIn(": inactive", failure.stderr)
                self.assertNotIn(": passed", failure.stderr)
        for gaps in self.setup_gaps(self.root):
            self.assertIn("executor", " ".join(gaps))
        denial = self.client_check(self.root)["hookSpecificOutput"]
        self.assertEqual(denial["permissionDecision"], "deny")
        self.assertIn("executor", denial["permissionDecisionReason"])
        self.operate(self.root, "remove", status=1)
        self.assertEqual((self.slots(), sha(self.record)), before)
        offline.rename(loader)
        self.run_process(command)
        self.assertEqual(self.setup_gaps(self.root), [[], []])
        self.assertEqual(self.client_check(self.root), {})
        self.rules(self.root, "One", "Why")
        self.both(self.linked, "inactive")

        # An importable change outside the loader must also invalidate setup.
        resolver = loader.with_name("resolver.py")
        original = resolver.read_bytes()
        resolver.write_bytes(original + b"\n# changed\n")
        self.run_process(command)
        self.assertTrue(all(self.setup_gaps(self.root)))
        resolver.write_bytes(original)
        self.operate(self.root, "remove")
        self.assert_released()

    def test_earlier_mixed_pair_keeps_its_owner_and_installer_until_original_layout_returns(self):
        self.git("worktree", "remove", "--force", str(self.linked))
        for supplied, retained in (EVENTS, EVENTS[::-1]):
            with self.subTest(supplied=supplied):
                owner = write(self.hooks / retained, "#!/bin/sh\necho retained >&2\n", 0o755)
                self.select("One", "Why", handlers={supplied: None, retained: {"sha256": sha(owner)}})
                self.change()
                self.git("add", "--all")
                self.assertEqual(self.setup_gaps(self.root), [[], []])
                linked = self.add_worktree("linked")
                before = self.slots()
                state = sha(self.state / "state.json")
                for gaps in self.setup_gaps(self.root):
                    self.assertIn("checkout-local", " ".join(gaps))
                self.event(linked, supplied, "inactive")
                self.change("remove", status=1)
                self.operate(self.root, status=1)
                self.assertEqual(self.slots(), before)
                self.assertEqual(sha(self.state / "state.json"), state)
                self.assertFalse(self.record.exists())
                interpreter = Path(self.python)
                offline = interpreter.rename(interpreter.with_name("offline"))
                args = ["--", "unused"] if supplied == "commit-msg" else []
                self.git_at(linked, "hook", "run", supplied, *args, status=127)
                args = ["--", "unused"] if retained == "commit-msg" else []
                self.assertIn("retained", self.git_at(linked, "hook", "run", retained, *args).stderr)
                offline.rename(interpreter)
                self.git("worktree", "remove", "--force", str(linked))
                self.change("remove")
                self.assertTrue(owner.exists())
                self.assertFalse((self.hooks / supplied).exists())
                owner.unlink()

    def test_partial_withdrawal_needs_checked_material_handoff_before_move(self):
        self.select("One", "Why")
        self.operate(self.root)
        write(self.linked / "decision.md", "Keep the local form.\n")
        write(self.linked / "form.md", "Use this form.\n")
        self.select("Two", "How", decisions="decision.md", templates={"task": "form.md"},
                    skills={"graphvon-adopt": "skill.md"})
        self.operate(self.linked)
        self.rules(self.linked, "Two", "How")
        retained = ("decision.md", "form.md", "skill.md", ".graphvon/method.toml",
                    ".graphvon/GRAPHVON-LICENSE")
        original = {name: sha(self.linked / name) for name in retained}
        result = self.operate(self.linked, "remove", only=("profile", *EVENTS))
        self.assertTrue(result["worktree_exit"]["local_record"])
        self.assertIn("method", result["worktree_exit"]["remaining_bindings"])
        self.both(self.linked, "inactive")

        # An early move must not confer ownership on the new path.
        moved = self.base / "moved"
        self.git("worktree", "move", str(self.linked), str(moved))
        self.both(moved, "blocked")
        self.assertIn("original worktree", self.cli("plan", *self.options, cwd=moved, status=2)["reason"])
        self.select("One", "Why")
        self.operate(self.root, "remove", status=1)
        self.rules(self.root, "One", "Why")
        self.git("worktree", "move", str(moved), str(self.linked))

        self.select("Two", "How", decisions="decision.md", templates={"task": "form.md"},
                    skills={"graphvon-adopt": "skill.md"})
        items = self.preview(self.linked)["items"]
        for key in ("method", "skill:graphvon-adopt"):
            self.assertEqual(items[key]["removal"], "hand off to project")
        result = self.operate(self.linked, "remove")
        self.assertEqual(result["worktree_exit"], {"local_record": False, "remaining_bindings": []})
        self.assertFalse(self.private(self.linked, "state.json").exists())
        self.assertFalse(self.private(self.linked, "profile.json").exists())
        self.git("worktree", "move", str(self.linked), str(moved))
        self.assertEqual({name: sha(moved / name) for name in retained}, original)
        self.both(moved, "inactive")
        self.rules(self.root, "One", "Why")
        self.select("One", "Why")
        self.operate(self.root, "remove")
        self.assert_released()

    def test_existing_main_then_linked_with_partial_local_choices_and_later_event(self):
        self.select("Installation", "Why")
        self.operate(self.root)
        self.rules(self.root, "Installation", "Why")
        self.both(self.linked, "inactive")
        before = self.slots()
        later = self.add_worktree("later")
        self.both(later, "inactive")
        existing = [
            write(self.linked / "method.toml", METHOD + b"\n# Local source\n"),
            write(self.linked / "forms/task.md", "Local form\n"),
            write(self.linked / "skills/local.md", "Local instructions\n"),
        ]
        saved = [(path.stat().st_ino, sha(path)) for path in existing]
        choices = {"method": "method.toml", "templates": {"task": "forms/task.md"},
                   "skills": {"graphvon-adopt": "skills/local.md"}}
        self.select("Use", "How", handlers={}, **choices)
        plan = self.cli("plan", cwd=self.linked)
        self.cli("apply", "--plan", plan["plan_id"], cwd=self.linked)
        self.select("Use", "How", **choices)
        self.operate(self.linked, only=("license", "profile", *EVENTS))
        self.rules(self.linked, "Use", "How", "Installation", "Why")
        self.rules(self.root, "Installation", "Why", "Use", "How")
        self.both(later, "inactive")
        self.assertEqual(self.cli("verify", *self.options, cwd=self.linked)["status"], "prepared")
        extra = write(self.hooks / "post-commit", "#!/bin/sh\necho retained >&2\n", 0o755)
        for root in (later, self.linked, self.root):
            self.assertIn("retained", self.git_at(root, "hook", "run", "post-commit").stderr)
        self.operate(self.linked, "remove")
        self.assertEqual(saved, [(path.stat().st_ino, sha(path)) for path in existing])
        self.assertEqual(self.slots(), before)
        self.both(self.linked, "inactive")
        self.rules(self.root, "Installation", "Why")
        self.select("Installation", "Why")
        self.operate(self.root, "remove")
        self.assert_released()
        self.assertTrue(extra.is_file())
        self.assertIn("retained", self.git_at(later, "hook", "run", "post-commit").stderr)

    def test_missing_common_hooks_after_partial_setup_without_git_templates(self):
        main = self.base / "empty template"
        selected = self.base / "selected"
        neighbor = self.base / "neighbor"
        self.git("init", "-q", "--template=", str(main))
        for root in (selected, neighbor):
            self.git_at(main, "worktree", "add", "-q", "--orphan", str(root))
        common = main / ".git"
        hooks = common / "hooks"
        config = sha(common / "config")
        self.select("One", "Why", handlers={})
        plan = self.cli("plan", cwd=selected)
        self.cli("apply", "--plan", plan["plan_id"], cwd=selected)
        self.select("One", "Why")
        plan = self.preview(selected)
        self.cli("apply", *self.options, "--plan", plan["plan_id"], "--coordinated",
                 cwd=selected, status=1)
        self.assertFalse(hooks.exists())
        self.assertFalse(self.private(selected, "profile.json").exists())
        self.operate(selected, only=("profile", *EVENTS))
        self.assertEqual(hooks.stat().st_mode & 0o777, 0o700)
        self.both(main, "inactive")
        self.both(neighbor, "inactive")
        with patch.object(self, "common", common), patch.object(self, "config", config):
            self.rules(selected, "One", "Why")
        extra = write(hooks / "post-commit", "#!/bin/sh\necho retained >&2\n", 0o755)
        result = self.operate(selected, "remove")
        self.assertFalse((common / SharedPair.state).exists())
        for event in EVENTS:
            self.assertFalse((hooks / event).exists())
        self.assertTrue(result["retained"]["Git hooks"]["reason"])
        self.assertTrue(extra.is_file())
        self.assertIn("retained", self.git_at(neighbor, "hook", "run", "post-commit").stderr)
        self.assertEqual(sha(common / "config"), config)

    def test_recreated_common_hooks_preserve_the_new_owner(self):
        self.select("One", "Why")
        self.hooks.mkdir(exist_ok=True)
        preview = self.preview(self.linked)
        with patch.dict(os.environ, self.environment, clear=True):
            plan = self.local_plan(self.linked)
            self.assertIsNotNone(plan.shared)
            original = self.hooks.rename(self.base / "original hooks")
            self.hooks.mkdir(mode=original.stat().st_mode & 0o777)
            result = plan.change("apply", plan.plan_id, coordinated=True, shared_owner=True)
            self.assertIn("profile", result["blocked"])
            self.assertFalse(result["results"])
        self.cli("apply", *self.options, "--plan", preview["plan_id"], "--shared-owner",
                 "--coordinated", cwd=self.linked, status=2)
        self.assert_released()
        owner = write(self.hooks / "other", "Keep this file.\n")
        instance = self.hooks.stat().st_ino
        self.operate(self.linked)
        self.rules(self.linked, "One", "Why")
        self.operate(self.linked, "remove")
        self.assert_released()
        self.assertEqual(self.hooks.stat().st_ino, instance)
        self.assertEqual(owner.read_text(), "Keep this file.\n")
        self.assertTrue(original.is_dir())

    def test_last_selection_releases_only_proved_empty_common_directories(self):
        self.select("One", "Why")
        if self.hooks.exists():
            self.hooks.rename(self.base / "original hooks")
        absent = self.preview(self.root)
        self.hooks.mkdir(mode=0o700)
        self.cli("apply", *self.options, "--plan", absent["plan_id"], "--shared-owner",
                 "--coordinated", cwd=self.root, status=2)
        self.assert_released()
        self.hooks.rename(self.base / "replacement")
        self.operate(self.root)
        self.operate(self.linked)
        paths = (self.hooks, self.record.parent, self.record.parent.parent)
        instances = [path.stat().st_ino for path in paths]
        result = self.operate(self.root, "remove")
        self.assertIn("Common Git pair", result["retained"])
        self.assertEqual([path.stat().st_ino for path in paths], instances)
        self.rules(self.linked, "One", "Why")

        pair = SharedPair(self.common)
        if hasattr(pair, "observe_private_hooks"):
            pair.observe_private_hooks()
            claims = pair.retained()
        else:
            claims = {}
        owned = {path for path in paths if claims.get(pair.location(path), {}).get("owner") == "graphvon"}
        if self.record.parent not in owned:
            owned.discard(self.record.parent.parent)
        result = self.operate(self.linked, "remove")
        self.assert_released()
        for path in paths:
            key = pair.location(path)
            if path in owned:
                self.assertFalse(path.exists(), key)
                self.assertNotIn(key, result["retained"])
            else:
                self.assertTrue(path.is_dir(), key)
                self.assertTrue(result["retained"][key]["reason"])
                if not claims:
                    self.assertIn("cannot verify", result["retained"][key]["reason"])

    def test_preexisting_empty_hooks_survive_last_main_withdrawal(self):
        if self.hooks.exists():
            self.hooks.rename(self.base / "original hooks")
        self.hooks.mkdir(mode=0o700)
        instance = self.hooks.stat().st_ino
        self.select("One", "Why")
        self.operate(self.root)
        result = self.operate(self.root, "remove")
        self.assert_released()
        self.assertEqual(self.hooks.stat().st_ino, instance)
        self.assertEqual(result["retained"]["Git hooks"]["owner"], "unresolved")

    def withdraw_sole_main(self):
        pair = SharedPair(self.common)
        owned = False
        if hasattr(pair, "observe_private_hooks"):
            pair.observe_private_hooks()
            owned = pair.retained()["Git hooks"]["owner"] == "graphvon"
        method = sha(self.method)
        result = self.operate(self.root, "remove")
        self.assertEqual(result["worktree_exit"], {"local_record": False, "remaining_bindings": []})
        self.assertFalse(self.profile.exists())
        self.assertFalse((self.state / "state.json").exists())
        self.assertEqual(sha(self.method), method)
        self.assert_released()
        if owned:
            self.assertFalse(self.hooks.exists())
            self.assertNotIn("Git hooks", result["retained"])
        else:
            self.assertTrue(self.hooks.is_dir())
            self.assertEqual(result["retained"]["Git hooks"]["owner"], "unresolved")

    def test_sole_main_shared_pair_creates_and_releases_missing_hooks_after_materials(self):
        self.git("worktree", "remove", "--force", str(self.linked))
        if self.hooks.exists():
            self.hooks.rename(self.base / "original hooks")
        self.select("One", "Why", handlers={})
        self.change()
        method = sha(self.method)
        self.assertFalse(self.hooks.exists())
        self.select("One", "Why")
        self.operate(self.root, only=("profile", *EVENTS))
        self.assertEqual(sha(self.method), method)
        self.rules(self.root, "One", "Why")
        self.withdraw_sole_main()

    def test_last_main_withdrawal_after_linked_registration_leaves(self):
        if self.hooks.exists():
            self.hooks.rename(self.base / "original hooks")
        self.select("One", "Why")
        self.operate(self.root)
        self.operate(self.linked)
        before = self.slots()
        self.operate(self.linked, "remove")
        self.git("worktree", "remove", "--force", str(self.linked))
        self.assertEqual(self.slots(), before)
        stale = self.preview(self.root)["removal_id"]
        self.hooks.chmod(0o750)
        self.cli("remove", *self.options, "--plan", stale, "--shared-owner", "--coordinated", status=2)
        self.assertEqual(self.slots(), before)
        self.assertTrue(self.profile.exists())
        self.assertTrue(self.record.exists())
        self.hooks.chmod(0o700)
        self.rules(self.root, "One", "Why")
        self.withdraw_sole_main()

    @unittest.skipUnless(hasattr(SharedPair, "observe_private_hooks"), "requires directory ownership evidence")
    def test_sole_main_shared_selection_cannot_take_over_local_directory_cleanup(self):
        self.git("worktree", "remove", "--force", str(self.linked))
        if self.hooks.exists():
            self.hooks.rename(self.base / "original hooks")
        self.select("One", "Why")
        self.change()
        other = write(self.hooks / "other", "Independent file\n")
        result = self.change("remove")
        if result["retained"]["Git hooks"]["owner"] != "graphvon":
            self.skipTest("Storage cannot attest creation of the local hooks directory")
        result = self.operate(self.root, status=1)
        self.assertIn("local hook directory claim", result["blocked"]["profile"])
        self.assertFalse(result["results"])
        self.assertEqual(other.read_text(), "Independent file\n")
        self.assert_released()
        other.rename(self.base / "saved file")
        self.change("remove")
        self.assertFalse(self.hooks.exists())

    @unittest.skipUnless(hasattr(SharedPair, "observe_private_hooks"), "requires directory ownership evidence")
    def test_interrupted_common_cleanup_needs_fresh_authority_to_retry(self):
        self.select("One", "Why")
        self.operate(self.linked)
        pair = SharedPair(self.common)
        claims = pair.retained()
        if any(claims[pair.location(path)]["owner"] != "graphvon"
               for path in (self.record.parent.parent, self.record.parent)):
            self.skipTest("Storage cannot attest creation of common directories")
        rmdir = Path.rmdir

        def refuse_common(path):
            if path == self.record.parent.parent:
                raise PermissionError("Common directory in use")
            return rmdir(path)

        with patch.dict(os.environ, self.environment, clear=True):
            plan = self.local_plan(self.linked)
            with patch.object(Path, "rmdir", refuse_common):
                result = plan.change("remove", plan.removal_id, coordinated=True, shared_owner=True)
        self.assertEqual(result["status"], "incomplete")
        self.assertTrue(result["blocked"])
        self.assertEqual(result["retained"]["Common Git directories"]["owner"], "unresolved")
        self.assert_released()
        self.assertFalse(self.record.parent.exists())
        self.assertTrue(self.record.parent.parent.is_dir())
        preview = self.preview(self.linked)
        self.assertTrue(preview["shared_pair"]["cleanup_pending"])
        self.cli("remove", *self.options, "--plan", preview["removal_id"], "--coordinated",
                 cwd=self.linked, status=1)
        self.assertTrue(self.record.parent.parent.is_dir())
        self.operate(self.linked, "remove")
        self.assertFalse(self.record.parent.parent.exists())

    def test_common_recovery_survives_main_withdrawal_and_refuses_parent_replacement(self):
        self.select("One", "Why")
        parent = self.common / "graphvon-shared"
        self.assertEqual(self.record, parent / "pair/state.json")
        self.assertFalse(parent.exists())
        self.assertFalse(self.state.parent.exists())
        self.operate(self.root)
        self.operate(self.linked)
        self.rules(self.linked, "One", "Why")
        self.assertEqual(self.record.stat().st_mode & 0o777, 0o600)
        for directory in (parent, self.record.parent):
            self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
        local = write(self.state.parent / "other", "Local owner\n")
        sibling = write(self.record.parent / "other", "Common owner\n")
        before = self.slots(), sha(self.record), sha(self.profile)
        with patch.dict(os.environ, self.environment, clear=True):
            plan = self.local_plan(self.root)
            self.assertTrue(plan.shared.active)
            # Keep the journal file and its immediate directory identical.
            original = parent.rename(self.common / "original")
            parent.mkdir(mode=0o700)
            (original / "pair").rename(self.record.parent)
            result = plan.change("remove", plan.removal_id, coordinated=True, shared_owner=True)
            self.assertIn("profile", result["blocked"])
            self.assertFalse(result["results"])
            self.assertEqual((self.slots(), sha(self.record), sha(self.profile)), before)
            self.record.parent.rename(original / "pair")
            parent.rmdir()
            original.rename(parent)
        self.operate(self.root, "remove")
        self.assertFalse(self.profile.exists())
        self.assertFalse((self.state / "state.json").exists())
        self.assertEqual(self.slots(), before[0])
        self.assertEqual(self.preview(self.linked)["shared_pair"]["selections"], 1)
        self.both(self.root, "inactive")
        self.rules(self.linked, "One", "Why")
        self.operate(self.linked, "remove")
        self.assert_released()
        self.assertEqual(local.read_text(), "Local owner\n")
        self.assertEqual(sibling.read_text(), "Common owner\n")

    def test_linked_first_installer_loss_then_withdraw_first_owner(self):
        first = Path(self.python).parent.parent
        second = self.environment_copy("second installer")
        neighbor = self.add_worktree("neighbor")
        self.select("Use", "How")
        self.operate(self.linked)
        self.rules(self.linked, "Use", "How")
        self.both(self.root, "inactive")
        before = self.slots()
        self.python = second
        self.select("Installation", "Why")
        self.operate(self.root)
        first.rename(self.base / "offline")
        self.rules(self.root, "Installation", "Why", "Use", "How")
        self.rules(self.linked, "Use", "How", "Installation", "Why")
        self.both(neighbor, "inactive")
        write(neighbor / "README.md", "No required heading\n")
        self.git_at(neighbor, "add", "README.md")
        log = self.git_at(neighbor, "commit", "-q", "-m", "Independent").stderr
        for event in EVENTS:
            self.assertIn(f"graphvon {event}: inactive", log)
        self.git_at(neighbor, "rev-parse", "--verify", "HEAD")
        self.select("Use", "How")
        self.assertEqual(self.preview(self.linked)["shared_pair"]["selections"], 2)
        self.operate(self.linked, "remove")
        self.assertEqual(self.slots(), before)
        self.both(self.linked, "inactive")
        self.rules(self.root, "Installation", "Why")
        self.git("worktree", "remove", "--force", str(self.linked))
        self.select("Installation", "Why")
        self.operate(self.root, "remove")
        self.assert_released()

    def test_authority_stale_plans_locks_and_incompatible_executor(self):
        self.select("One", "Why")
        plan = self.preview(self.linked)
        for flags in (("--coordinated",), ("--shared-owner",), ("--shared-owner", "--coordinated",
                                                               "--only", "profile", "--only", "pre-commit")):
            self.cli("apply", *self.options, "--plan", plan["plan_id"], *flags, cwd=self.linked, status=1)
        self.assert_released()
        self.assertFalse(self.private(self.linked, "profile.json").exists())
        self.add_worktree("late")
        self.cli("apply", *self.options, "--plan", plan["plan_id"], "--shared-owner",
                 "--coordinated", cwd=self.linked, status=2)
        for directory in (self.common, self.private(self.linked, "state.json").parents[2]):
            with writer(directory):
                self.assertIn("progress", self.operate(self.linked, status=2)["reason"])
        self.operate(self.linked)
        before = self.slots()
        self.select("Two", "How")
        other = self.environment_copy("other executor")
        for executor in (self.python, other):
            self.options = ("--shared-python", executor)
            self.operate(self.root, status=1)
        metadata, = Path(other).parent.parent.rglob("graphvon-0.2.0.dist-info/METADATA")
        write(metadata, "Name: graphvon\nVersion: 9.0.0\n")
        report = self.operate(self.root, status=1)
        self.assertIn("incompatible", report["blocked"]["profile"])
        self.options = ("--shared-python", self.shared)
        provider, = Path(self.shared).parent.parent.rglob("graphvon/git_docs.py")
        original_provider = provider.read_bytes()
        write(provider, original_provider + b"\n# Different provider at the same command.\n")
        report = self.operate(self.root, status=1)
        self.assertIn("profile", report["blocked"])
        self.assertFalse(self.profile.exists())
        self.assertEqual(self.slots(), before)
        write(provider, original_provider)

        stale = self.preview(self.root)
        manifest = (self.bundle / "manifest.json").read_bytes()
        source = self.bundle / "docs/method/base.toml"
        original_method = source.read_bytes()
        write(source, original_method.replace(b"Identify the reader.", b"Identify the project maintainer."))
        self.inventory("b")
        self.cli("apply", *self.options, "--plan", stale["plan_id"], "--shared-owner",
                 "--coordinated", cwd=self.root, status=2)
        self.assertFalse(self.profile.exists())
        self.assertEqual(self.slots(), before)
        self.rules(self.linked, "One", "Why")
        self.both(self.root, "inactive")
        self.operate(self.root)
        self.assertEqual(self.method.read_bytes(), source.read_bytes())
        with patch.dict(os.environ, self.environment, clear=True):
            plan = self.local_plan(self.root)
            self.assertEqual(plan.journal.entries["profile"].revision, "b" * 40)
            self.assertEqual(plan.shared.executor.python, self.shared)
            self.assertTrue(all(entry.revision == "a" * 40 for entry in plan.shared.pair.entries.values()))
            self.assertEqual(plan.verify()["status"], "prepared")
        self.assertEqual(self.slots(), before)
        self.rules(self.root, "Two", "How", "One", "Why")
        self.rules(self.linked, "One", "Why", "Two", "How")
        self.operate(self.root, "remove")
        self.assertEqual(self.slots(), before)
        self.both(self.root, "inactive")
        write(source, original_method)
        write(self.bundle / "manifest.json", manifest)
        self.select("One", "Why")
        self.operate(self.linked, "remove")
        self.assert_released()

    def test_occupied_mixed_and_reviewed_slots_keep_their_behavior(self):
        for event in EVENTS:
            path = write(self.hooks / event, "#!/bin/sh\necho original >&2\nexit 1\n", 0o755)
            handlers = dict.fromkeys(EVENTS)
            handlers[event] = {"sha256": sha(path)}
            for choices in (dict.fromkeys(EVENTS), handlers):
                self.select("One", "Why", handlers=choices)
                self.operate(self.linked, status=1)
                for root in (self.root, self.linked):
                    args = ["--", "unused"] if event == "commit-msg" else []
                    result = self.git_at(root, "hook", "run", event, *args, status=1)
                    self.assertIn("original", result.stderr)
                self.assertEqual(sha(path), handlers[event]["sha256"])
                self.assertFalse(self.record.exists())
            path.chmod(0o644)
            self.select("One", "Why")
            self.operate(self.root, status=1)
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)
            path.unlink()
            self.assert_released()
        handlers = {}
        for event in EVENTS:
            hook = write(self.hooks / event, f"#!/bin/sh\necho {event} >&2\n", 0o755)
            handlers[event] = {"sha256": sha(hook)}
        before = self.slots()
        self.select("One", "Why", handlers=handlers)
        self.change()
        self.change("remove")
        self.assertEqual(self.slots(), before)
        self.assertFalse(self.record.exists())
        for event in EVENTS:
            args = ["--", "unused"] if event == "commit-msg" else []
            self.assertIn(event, self.git_at(self.linked, "hook", "run", event, *args).stderr)

    def interrupt(self, operation):
        plan = self.preview(self.linked)
        key = "plan_id" if operation == "apply" else "removal_id"
        script = """
import os, sys
from graphvon import adopt, adoption_state
change = adoption_state._change
def stop(path, before, after, **kwargs):
    observed = change(path, before, after, **kwargs)
    if path.parent.name == "hooks":
        os._exit(73)
    return observed
adoption_state._change = stop
sys.exit(adopt.main())
"""
        self.run_process([self.python, "-I", "-B", "-c", script, operation, "--bundle", str(self.bundle),
                          "--profile", str(self.selection), *self.options, "--plan", plan[key],
                          "--shared-owner", "--coordinated"], status=73, cwd=self.linked)
        self.assertTrue((self.hooks / "pre-commit").exists())
        self.assertFalse((self.hooks / "commit-msg").exists())
        self.event(self.linked, "pre-commit", "blocked")
        self.event(self.root, "pre-commit", "inactive")

    def test_interrupted_publication_and_last_withdrawal_resume(self):
        self.select("One", "Why")
        self.interrupt("apply")
        first = (self.hooks / "pre-commit").stat().st_ino
        self.operate(self.root, status=1)
        self.operate(self.linked)
        self.assertEqual((self.hooks / "pre-commit").stat().st_ino, first)
        self.rules(self.linked, "One", "Why")
        self.interrupt("remove")
        self.operate(self.linked, "remove")
        self.assert_released()
        self.assertFalse(self.private(self.linked, "profile.json").exists())

    def test_moved_replaced_and_unregistered_consumers(self):
        self.select("One", "Why")
        self.operate(self.linked)
        self.operate(self.root)
        moved = self.base / "moved"
        self.git("worktree", "move", str(self.linked), str(moved))
        self.both(moved, "blocked")
        self.operate(self.root, "remove", status=1)
        self.rules(self.root, "One", "Why")
        self.git("worktree", "move", str(moved), str(self.linked))
        self.rules(self.linked, "One", "Why")
        self.git("worktree", "remove", "--force", str(self.linked))
        self.operate(self.root, "remove", status=1)
        self.add_worktree("linked")
        self.both(self.linked, "blocked")
        self.operate(self.root, "remove", status=1)
        self.rules(self.root, "One", "Why")

    def test_single_checkout_then_late_route_and_identical_slot_replacement(self):
        self.git("worktree", "remove", "--force", str(self.linked))
        self.select("One", "Why")
        self.operate(self.root)
        self.rules(self.root, "One", "Why")
        removal = self.preview(self.root)["removal_id"]
        later = self.add_worktree("later")
        self.cli("remove", *self.options, "--shared-owner", "--coordinated",
                 "--plan", removal, status=2)
        self.both(later, "inactive")
        before = self.slots()
        original = self.environment.copy()
        self.environment.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.hooksPath",
                                GIT_CONFIG_VALUE_0=str(self.hooks))
        self.operate(self.root, "remove", status=1)
        self.environment = original
        self.assertEqual(self.slots(), before)
        self.rules(self.root, "One", "Why")
        target = self.hooks / "commit-msg"
        replacement = write(self.base / "replacement", target.read_bytes(), 0o755)
        replacement.replace(target)
        changed = self.slots()
        self.assertNotEqual(changed, before)
        self.operate(self.root, "remove", status=1)
        self.assertEqual(self.slots(), changed)
        self.assertTrue(self.profile.exists())
        self.assertTrue(self.record.exists())

    def test_damage_is_not_an_opt_out_or_authority_to_remove(self):
        self.select("One", "Why")
        self.operate(self.linked)
        self.operate(self.root)
        before = self.slots()
        local = self.private(self.linked, "profile.json")
        original = local.read_bytes()
        local.unlink()
        self.both(self.linked, "blocked")
        self.operate(self.root, "remove", status=1)
        for content in (b"{", original):
            write(local, content, 0o600)
            self.both(self.linked, "blocked")
            self.operate(self.root, "remove", status=1)
        self.assertEqual(self.slots(), before)
        self.rules(self.root, "One", "Why")
        self.record.unlink()
        self.both(self.root, "blocked")
        self.both(self.linked, "blocked")
        self.operate(self.root, "remove", status=1)
        self.assertEqual(self.slots(), before)


if __name__ == "__main__":
    unittest.main()
