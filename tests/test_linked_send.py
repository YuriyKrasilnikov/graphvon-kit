"""Inherited pre-push decisions and actual receipt in disposable local repositories."""

from contextlib import chdir, redirect_stdout
from dataclasses import asdict
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from graphvon import adoption_state, git_docs, push_installation
from graphvon.contracts import Refusal
from graphvon.method import Evidence, Facts, parse_method, resolve
from test_git_docs import METHOD, SELECTION, TEMPLATE, sha


DELIVERY = (("refs/heads/neighbor", "refs/heads/delivery"),)


class LinkedSendTests(unittest.TestCase):
    def setUp(self):
        checkout = Path(__file__).resolve().parents[1]
        temporary = tempfile.TemporaryDirectory(prefix=".linked-send-", dir=checkout)
        self.addCleanup(temporary.cleanup)
        self.scratch = Path(temporary.name).resolve()
        environment = {
            "PATH": os.environ["PATH"], "LC_ALL": "C",
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_ALLOW_PROTOCOL": "file",
            "GIT_AUTHOR_NAME": "Contributor", "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "Contributor", "GIT_COMMITTER_EMAIL": "test@example.invalid",
            "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1",
            "PYTHONPATH": str(Path(git_docs.__file__).resolve().parents[1]),
            "TMPDIR": str(self.scratch),
        }
        patched = patch.dict(os.environ, environment, clear=True)
        patched.start()
        self.addCleanup(patched.stop)
        self.owner = self.scratch / "adopting project"
        self.owner.mkdir()
        self.git(self.owner, "init", "-q", "-b", "main", "--template=")
        method = SELECTION.replace('operations = ["commit"]', 'operations = ["send"]')
        self.write(self.owner / METHOD, method)
        self.write(self.owner / TEMPLATE, "# Project form\n")
        source = self.write(self.owner / "requirements.md", "Current authorization is required.\n")
        self.commit(self.owner)
        self.root = self.scratch / "linked project"
        self.git(self.owner, "worktree", "add", "-q", "-b", "neighbor", str(self.root))
        self.gitdir = Path(self.git(self.root, "rev-parse", "--absolute-git-dir"))
        self.common = Path(self.git(self.owner, "rev-parse", "--absolute-git-dir"))
        self.profile_path = self.gitdir / "graphvon/adoption/profile.json"
        self.profile = {
            "version": 1, "root": str(self.root), "method": METHOD,
            "method_sha256": sha(method.encode()), "templates": {"guide": TEMPLATE},
            "handlers": {}, "documents": [],
            "message": {"subject_required": True, "required_sections": []},
            "sources": {"handbook": {"path": "requirements.md", "revision": "one",
                                       "sha256": sha(source.read_bytes())}},
            "pre_action": {},
        }
        # Existing project-owned commit handlers are independent of this send check.
        for event in git_docs.EVENTS:
            handler = self.write(self.common / "hooks" / event, "#!/bin/sh\nexit 0\n")
            handler.chmod(0o755)
            self.profile["handlers"][event] = {
                "path": str(handler), "sha256": sha(handler.read_bytes()),
            }
        self.policy = {
            "version": 1, "checkout": str(self.owner), "destinations": "all",
            "owner": "Adopting project owner",
            "authority": [{"locator": "Project decision", "description": "Local fixture"}],
            "protected_literals": [{
                "id": "owner-only", "value": "owner-only-marker", "owner": "Adopting project owner",
                "sources": [{"locator": "Project decision", "description": "Local fixture"}],
                "applicability": "Adopting checkout only", "retirement_condition": "Owner withdraws",
            }],
        }
        self.policy_file = self.write(self.scratch / "push-policy.json", json.dumps(self.policy))
        installed = push_installation.lifecycle("install", {
            "version": 1, "checkout": str(self.owner), "policy": str(self.policy_file), "intent": "create",
        })
        self.assertEqual(installed["status"], "active")
        self.installation_id = installed["installation_id"]
        self.receiver = self.scratch / "receiver.git"
        self.git(self.scratch, "init", "--bare", "-q", "--template=", str(self.receiver))
        self.authority = self.scratch / "send-authority.json"
        self.approval = self.scratch / "send-approval.json"

    def git(self, root, *arguments):
        result = subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout.strip()

    def write(self, path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def commit(self, root):
        self.git(root, "add", "--all")
        self.git(root, "commit", "-q", "-m", "Record project material")
        return self.git(root, "rev-parse", "HEAD")

    def save_profile(self):
        self.profile_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.profile_path.write_text(json.dumps(self.profile), encoding="utf-8")

    def select(self):
        self.authority.write_text(json.dumps({"version": 1, "approval": str(self.approval)}))
        self.profile["pre_action"]["send"] = {
            "scope": "project", "operation": "send", "authority": str(self.authority),
            "authority_sha256": sha(self.authority.read_bytes()),
        }
        self.save_profile()

    def refs(self):
        return dict(line.split() for line in self.git(
            self.receiver, "for-each-ref", "--format=%(refname) %(objectname)"
        ).splitlines())

    def updates(self, pairs=DELIVERY, *, root=None):
        root = root or self.root
        before = self.refs()
        zero = "0" * len(self.git(root, "rev-parse", "HEAD"))
        return "".join(
            f"{local or '(delete)'} {self.git(root, 'rev-parse', local) if local else zero} "
            f"{remote} {before.get(remote, zero)}\n" for local, remote in pairs
        ).encode()

    def approve(self, pairs=DELIVERY):
        subject = git_docs.action_subject(self.root, "send", {"updates": self.updates(pairs).hex()})
        mechanisms = {"Git documentation checks": "1"}
        facts = Facts({"handbook": "one"}, mechanisms, {"instructions": subject}, {})
        method = parse_method((self.root / METHOD).read_text())
        basis = resolve(method, "project", facts).results["instructions"].basis
        evidence = Evidence(basis, "pass", "Project decision owner", "Current local send", "Local fixture")
        self.approval.write_text(json.dumps({
            "version": 1, "decision": "admit", "subject": subject, "mechanisms": mechanisms,
            "evidence": {"instructions": asdict(evidence)},
        }))

    def send(self, status, pairs=DELIVERY, *, root=None, category=None):
        root = root or self.root
        before = self.refs()
        expected = dict(before)
        for local, remote in pairs:
            if local:
                expected[remote] = self.git(root, "rev-parse", local)
            else:
                expected.pop(remote, None)
        result = subprocess.run(
            ["git", "-C", str(root), "push", str(self.receiver),
             *(f"{local}:{remote}" for local, remote in pairs)],
            capture_output=True, text=True,
        )
        output = result.stdout + result.stderr
        allowed = status in {"checked", "not_adopted"}
        self.assertEqual(result.returncode == 0, allowed, output)
        records = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
        expected_record = {
            "status": status, "invocation": "installed",
            "installation_verified": root == self.owner and status in {"checked", "literal_found"},
        }
        if category is not None:
            expected_record["category"] = category
        self.assertEqual(records, [expected_record], output)
        self.assertEqual(self.refs(), expected if allowed else before)

    def install_owned_profile(self):
        self.select()
        content = self.profile_path.read_bytes()
        self.profile_path.unlink()
        journal = adoption_state.Journal(self.root, self.gitdir)
        value = adoption_state.File(content, 0o600)
        entry = adoption_state.Entry(
            "graphvon/adoption/profile.json", "graphvon", "profile", "0.4.0",
            "1" * 40, "a" * 64, "b" * 64, {}, None, value.identity(), value.identity(),
        )
        journal.install("profile", self.profile_path, entry, value, lambda: None)
        return journal

    def invoke(self, stream):
        with chdir(self.root):
            return push_installation.installed_pre_push(
                self.installation_id, str(self.owner), str(self.common), str(self.common),
                str(self.common / "graphvon/push-binding.json"), str(self.common / "hooks/pre-push"),
                "fixture", str(self.receiver), stream,
            )

    def legacy_registration(self):
        hook = self.common / "hooks/pre-push"
        path = self.common / "graphvon/push-binding.json"
        binding = json.loads(path.read_bytes())
        # Reconstruct the previous release's literal grammar independently.
        args = [sys.executable, "-m", "graphvon.push_installation", "--installed", self.installation_id,
                str(self.owner), str(self.common), str(self.common), str(path), str(hook)]
        original = ('#!/bin/sh\nexec ' + shlex.join(args) + ' "$@"\n').encode()
        hook.write_bytes(original)
        binding["launcher_sha256"] = sha(original)
        path.write_text(json.dumps(binding))
        return hook, path, binding

    def test_git_decisions_do_not_create_bytecode_without_a_caller_opt_out(self):
        self.assertEqual(push_installation.PUSH_LAUNCHER_VERSION, 2)
        hook = self.common / "hooks/pre-push"
        self.assertEqual(shlex.split(hook.read_text())[2:6], [sys.executable, "-B", "-m",
                                                               "graphvon.push_installation"])
        # A writable private prefix makes any bytecode write observable,
        # including imports before the installed command starts running.
        cache = self.scratch / "bytecode"
        os.environ.pop("PYTHONDONTWRITEBYTECODE", None)
        os.environ["PYTHONPYCACHEPREFIX"] = str(cache)
        self.send("checked", (("refs/heads/main", "refs/heads/owner"),), root=self.owner)
        self.write(self.owner / "payload.txt", "owner-only-marker\n")
        self.commit(self.owner)
        self.send("literal_found", (("refs/heads/main", "refs/heads/owner"),),
                  root=self.owner, category="blob")
        self.select()
        self.send("unavailable")
        self.approve()
        self.send("checked")
        self.assertFalse(cache.exists())

    def test_same_interpreter_legacy_transfer_resumes_without_rewriting_the_launcher(self):
        hook, path, prior = self.legacy_registration()
        policy = adoption_state.read(self.policy_file)
        command = adoption_state.read(hook)
        binding = adoption_state.read(path)
        plan = push_installation.plan_transfer(self.owner, self.common, self.common, Path(sys.executable))
        self.assertEqual(plan["python"], plan["target"])
        self.assertNotEqual(plan["launcher"], plan["target_launcher"])
        push_installation.require_target_launcher(plan)
        self.assertTrue(adoption_state.same_file(command, adoption_state.read(hook)))
        self.assertTrue(adoption_state.same_file(binding, adoption_state.read(path)))
        publish = adoption_state._change

        def interrupt(destination, *args, **kwargs):
            self.assertEqual(destination, hook)
            publish(destination, *args, **kwargs)
            raise InterruptedError

        with (adoption_state.writer(self.common), patch.object(adoption_state, "_change", interrupt),
              self.assertRaises(InterruptedError)):
            push_installation.transfer(self.common, plan, recheck=lambda: None)
        self.assertTrue(adoption_state.same_file(binding, adoption_state.read(path)))
        with self.assertRaises(Refusal):
            push_installation.inspect_binding(self.owner, self.common, self.common, hook)
        installed = adoption_state.read(hook)
        self.assertEqual(sha(installed.data), plan["target_launcher"])
        self.assertEqual(installed.mode, command.mode)
        push_installation.require_target_launcher(plan)
        with adoption_state.writer(self.common):
            push_installation.transfer(self.common, plan, recheck=lambda: None)
            committed = adoption_state.read(path)
            push_installation.require_target_launcher(plan)
            push_installation.transfer(self.common, plan, recheck=lambda: None)
        self.assertEqual(committed.mode, binding.mode)
        self.assertEqual(json.loads(committed.data), {**prior, "launcher_sha256": sha(installed.data)})
        self.assertTrue(adoption_state.same_file(installed, adoption_state.read(hook)))
        self.assertTrue(adoption_state.same_file(committed, adoption_state.read(path)))
        self.assertTrue(adoption_state.same_file(policy, adoption_state.read(self.policy_file)))
        repeated = push_installation.plan_transfer(self.owner, self.common, self.common, Path(sys.executable))
        self.assertEqual(repeated["launcher"], repeated["target_launcher"])

    def test_legacy_verification_and_removal_preserve_the_owned_command(self):
        hook, path, binding = self.legacy_registration()
        prior = adoption_state.read(hook)
        request = {"version": 1, "checkout": str(self.owner), "expected_installation_id": self.installation_id}
        result = push_installation.lifecycle("install", dict(request, intent="verify", policy=str(self.policy_file)))
        self.assertEqual(result["status"], "active")
        self.assertEqual(result["installation_id"], self.installation_id)
        self.assertTrue(adoption_state.same_file(prior, adoption_state.read(hook)))
        path.write_text(json.dumps({**binding, "lifecycle": "removing"}))
        result = push_installation.lifecycle("uninstall", dict(request, intent="finish_removal"))
        self.assertEqual(result["status"], "removed")
        self.assertFalse(hook.exists())
        self.assertFalse(path.exists())
        self.assertEqual(sha(self.policy_file.read_bytes()), binding["policy_sha256"])

    def test_legacy_binding_cannot_authorize_a_different_command_or_unreviewed_format(self):
        hook, path, binding = self.legacy_registration()
        original = hook.read_bytes()
        replacement = original.replace(b" -m graphvon.", b" -B -m graphvon.")
        hook.write_bytes(replacement)
        with self.assertRaises(Refusal):
            push_installation.inspect_binding(self.owner, self.common, self.common, hook)
        for flag in (b"-BB", b"-B -B", b"-B -s"):
            with self.subTest(flag=flag):
                foreign = replacement.replace(b" -B ", b" " + flag + b" ")
                hook.write_bytes(foreign)
                path.write_text(json.dumps({**binding, "launcher_sha256": sha(foreign)}))
                with self.assertRaises(Refusal):
                    push_installation.inspect_binding(self.owner, self.common, self.common, hook)

    def test_old_target_digest_does_not_approve_different_bytes_on_resume(self):
        hook, path, binding = self.legacy_registration()
        plan = push_installation.plan_transfer(self.owner, self.common, self.common, Path(sys.executable))
        plan["target_launcher"] = binding["launcher_sha256"]
        paths = (hook, path, self.policy_file)
        before = [adoption_state.read(p) for p in paths]
        with self.assertRaises(Refusal):
            push_installation.require_target_launcher(plan)
        with adoption_state.writer(self.common), self.assertRaises(Refusal):
            push_installation.transfer(self.common, plan, recheck=lambda: None)
        for p, saved in zip(paths, before):
            self.assertTrue(adoption_state.same_file(saved, adoption_state.read(p)))
        path.write_text(json.dumps({**binding, "lifecycle": "installing"}))
        pending = adoption_state.read(path)
        with self.assertRaises(Refusal):
            push_installation.lifecycle("install", {"version": 1, "checkout": str(self.owner),
                "expected_installation_id": self.installation_id, "intent": "finish_install",
                "policy": str(self.policy_file)})
        self.assertTrue(adoption_state.same_file(pending, adoption_state.read(path)))
        self.assertTrue(adoption_state.same_file(before[0], adoption_state.read(hook)))

    def interrupted_transfer(self, destination):
        target = self.scratch / "new installation/bin/python"
        plan = push_installation.plan_transfer(self.owner, self.common, self.common, target)
        real_change = adoption_state._change

        def lost_reply(path, *args, **kwargs):
            result = real_change(path, *args, **kwargs)
            if path == destination:
                raise InterruptedError
            return result

        with (adoption_state.writer(self.common), patch.object(adoption_state, "_change", lost_reply),
              self.assertRaises(InterruptedError)):
            push_installation.transfer(self.common, plan, recheck=lambda: None)
        return plan

    def check_mode_after_lost_reply(self, destination, changed_mode):
        plan = self.interrupted_transfer(destination)
        destination.chmod(changed_mode)
        paths = (self.common / "hooks/pre-push", self.common / "graphvon/push-binding.json", self.policy_file)
        before = [adoption_state.read(path) for path in paths]
        with adoption_state.writer(self.common), self.assertRaises(Refusal):
            push_installation.transfer(self.common, plan, recheck=lambda: None)
        for path, expected in zip(paths, before):
            self.assertTrue(adoption_state.same_file(adoption_state.read(path), expected))

    def test_lost_launcher_reply_does_not_accept_mode_change(self):
        self.check_mode_after_lost_reply(self.common / "hooks/pre-push", 0o740)

    def test_lost_binding_reply_does_not_accept_mode_change(self):
        self.check_mode_after_lost_reply(self.common / "graphvon/push-binding.json", 0o640)

    def test_transfer_resumes_only_the_missing_effect_and_preserves_policy(self):
        hook = self.common / "hooks/pre-push"
        binding = self.common / "graphvon/push-binding.json"
        before = json.loads(binding.read_bytes())
        policy = adoption_state.read(self.policy_file)
        plan = self.interrupted_transfer(hook)
        installed = adoption_state.read(hook)
        with adoption_state.writer(self.common):
            push_installation.transfer(self.common, plan, recheck=lambda: None)
            published = adoption_state.read(binding)
            push_installation.transfer(self.common, plan, recheck=lambda: None)
        self.assertTrue(adoption_state.same_file(installed, adoption_state.read(hook)))
        self.assertTrue(adoption_state.same_file(published, adoption_state.read(binding)))
        self.assertTrue(adoption_state.same_file(policy, adoption_state.read(self.policy_file)))
        self.assertEqual(json.loads(published.data), {**before, "launcher_sha256": sha(installed.data)})

    def test_transfer_cannot_rebind_a_changed_policy_after_interruption(self):
        plan = self.interrupted_transfer(self.common / "hooks/pre-push")
        self.policy_file.write_text(json.dumps({**self.policy, "owner": "Another owner"}))
        before = adoption_state.read(self.common / "graphvon/push-binding.json")
        with adoption_state.writer(self.common), self.assertRaises(Refusal):
            push_installation.transfer(self.common, plan, recheck=lambda: None)
        self.assertTrue(adoption_state.same_file(before, adoption_state.read(self.common / "graphvon/push-binding.json")))

    def test_missing_stale_and_withdrawn_approval_refuse_then_retry(self):
        self.select()
        self.send("unavailable")
        self.approve()
        self.send("checked")
        self.write(self.root / "next.txt", "Next outgoing revision\n")
        self.commit(self.root)
        self.send("unavailable")
        self.approve()
        value = json.loads(self.approval.read_text())
        self.approval.write_text(json.dumps(value | {"decision": "withdrawn"}))
        self.send("unavailable")
        self.approval.unlink()
        self.send("unavailable")
        self.approve()
        descriptor = self.authority.read_bytes()
        self.authority.write_bytes(descriptor + b"\n")
        self.send("unavailable")
        self.authority.write_bytes(descriptor)
        self.send("checked")

    def test_required_working_material_and_handler_must_remain_current(self):
        self.select()
        self.approve()
        for path in (self.root / METHOD, self.root / TEMPLATE, self.root / "requirements.md",
                     self.common / "hooks/pre-commit"):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                mode = path.stat().st_mode
                path.unlink()
                self.send("unavailable")
                path.write_bytes(original)
                path.chmod(mode)
        source = self.root / "requirements.md"
        original = source.read_bytes()
        source.write_text("Changed requirement\n")
        self.send("unavailable")
        source.write_bytes(original)
        self.send("checked")

    def test_every_outgoing_revision_is_checked_even_with_a_valid_working_tree(self):
        self.select()
        for index, relative in enumerate((METHOD, TEMPLATE, "requirements.md")):
            branch = "incomplete-" + str(index)
            self.git(self.root, "checkout", "-q", "-b", branch, "neighbor")
            self.git(self.root, "rm", "--", relative)
            self.commit(self.root)
            self.git(self.root, "checkout", "-q", "neighbor")
            pairs = (*DELIVERY, ("refs/heads/" + branch, "refs/heads/incomplete"))
            self.approve(pairs)
            with self.subTest(material=relative):
                self.send("unavailable", pairs)
        self.git(self.root, "checkout", "-q", "incomplete-2")
        self.git(self.root, "checkout", "neighbor", "--", "requirements.md")
        self.commit(self.root)
        self.git(self.root, "checkout", "-q", "neighbor")
        self.approve(pairs)
        self.send("checked", pairs)

    def test_exact_destination_tags_and_deletion_need_current_approval(self):
        self.select()
        other = (("refs/heads/neighbor", "refs/heads/another"),)
        self.approve(other)
        self.send("unavailable")
        self.git(self.root, "tag", "-a", "release", "-m", "Project release")
        pairs = (*DELIVERY, ("refs/tags/release", "refs/tags/release"))
        self.approve(pairs)
        self.send("checked", pairs)
        deletion = (("", "refs/heads/delivery"),)
        self.send("unavailable", deletion)
        self.approve(deletion)
        self.send("checked", deletion)

    def test_unselected_worktree_and_unselected_send_remain_inactive(self):
        self.policy_file.unlink()
        self.send("not_adopted")
        self.save_profile()
        self.send("not_adopted", (("refs/heads/neighbor", "refs/heads/no-send"),))

    def test_missing_claimed_profile_and_damaged_configuration_are_not_cleanup(self):
        journal = self.install_owned_profile()
        content = self.profile_path.read_bytes()
        self.approve()
        moved = self.profile_path.with_name("retained-profile.json")
        self.profile_path.rename(moved)
        self.send("unavailable")
        state = journal.path.read_bytes()
        journal.path.write_text("{}")
        self.send("unavailable")
        journal.path.write_bytes(state)
        moved.rename(self.profile_path)
        self.send("unavailable")
        restored = adoption_state.Journal(self.root, self.gitdir)
        self.assertEqual(restored.entries["profile"].outcome(adoption_state.read(self.profile_path)),
                         "unconfirmed ownership")
        with self.assertRaisesRegex(Refusal, "Changed or unconfirmed file retained"):
            restored.remove("profile", self.profile_path, lambda: None)
        self.assertEqual(self.profile_path.read_bytes(), content)
        self.assertEqual(journal.path.read_bytes(), state)

    def test_prior_profile_without_send_cannot_cancel_a_retained_claim(self):
        self.save_profile()
        prior = self.profile_path.read_bytes()
        journal = self.install_owned_profile()
        selected = self.profile_path.read_bytes()
        state = journal.path.read_bytes()
        self.approve()
        self.send("checked")
        self.write(self.root / "next.txt", "Next outgoing revision\n")
        self.commit(self.root)
        self.approve()

        self.profile_path.write_bytes(prior)
        self.assertNotIn("send", git_docs.read_profile(self.root).get("pre_action", {}))
        self.assertEqual(journal.entries["profile"].outcome(adoption_state.read(self.profile_path)),
                         "local change")
        self.send("unavailable")
        self.assertEqual(journal.path.read_bytes(), state)

        self.profile_path.write_bytes(selected)
        self.assertEqual(journal.entries["profile"].outcome(adoption_state.read(self.profile_path)),
                         "unconfirmed ownership")
        self.send("unavailable")
        self.assertEqual(journal.path.read_bytes(), state)

    def test_legitimate_removal_releases_the_selected_send_obligation(self):
        journal = self.install_owned_profile()
        self.approve()
        self.send("checked")
        adoption_state.Journal(self.root, self.gitdir).remove("profile", self.profile_path, lambda: None)
        self.assertFalse(self.profile_path.exists())
        self.assertFalse(journal.path.exists())
        self.send("not_adopted", (("refs/heads/neighbor", "refs/heads/after-cleanup"),))

    def test_invalid_or_foreign_profile_refuses_then_accepts_restored_selection(self):
        self.select()
        self.approve()
        original = self.profile_path.read_bytes()
        for content in (b"{}", b"not json", json.dumps(self.profile | {"root": str(self.owner)}).encode()):
            with self.subTest(content=content[:20]):
                self.profile_path.write_bytes(content)
                self.send("unavailable")
        self.profile_path.write_bytes(original)
        self.send("checked")

    def test_literal_policy_stays_with_its_owner(self):
        self.write(self.root / "payload.txt", "owner-only-marker\n")
        self.commit(self.root)
        self.select()
        self.approve()
        self.send("checked")
        self.write(self.owner / "payload.txt", "owner-only-marker\n")
        self.commit(self.owner)
        self.send("literal_found", (("refs/heads/main", "refs/heads/owner"),),
                  root=self.owner, category="blob")
        self.policy_file.unlink()
        pairs = (("refs/heads/neighbor", "refs/heads/independent"),)
        self.approve(pairs)
        self.send("checked", pairs)

    def test_selected_send_refuses_unsupported_namespace_and_object_store(self):
        self.select()
        unsupported = (("refs/heads/neighbor", "refs/notes/project"),)
        self.approve(unsupported)
        self.send("unsupported", unsupported)
        self.approve()
        replacement = "refs/replace/" + self.git(self.root, "rev-parse", "HEAD")
        self.git(self.root, "update-ref", replacement, "HEAD")
        self.send("unsupported")
        self.git(self.root, "update-ref", "-d", replacement)
        self.send("checked")

    def test_inactive_or_unknown_check_is_not_success_for_selected_send(self):
        self.select()
        self.approve()
        stream = self.updates()
        for status in ("inactive", "unavailable", "not_adopted"):
            with self.subTest(status=status):
                with patch.object(git_docs, "check_action", return_value={"status": status}):
                    with self.assertRaises(Refusal):
                        self.invoke(stream)
                with patch.object(git_docs, "check_action", side_effect=[
                    {"status": "checked"}, {"status": status},
                ]):
                    with self.assertRaises(Refusal):
                        self.invoke(stream)
        self.send("checked")

    def test_retained_ownership_change_after_revision_check_refuses(self):
        journal = self.install_owned_profile()
        self.approve()
        stream = self.updates()
        original = self.profile_path.read_bytes()
        selected = git_docs.read_profile(self.root)
        check = git_docs.check_action

        def change_ownership(*args, **kwargs):
            result = check(*args, **kwargs)
            if kwargs.get("revision") and result["status"] == "checked":
                journal.entries["profile"].phase = "removing"
                journal.save()
            return result

        with patch.object(git_docs, "check_action", side_effect=change_ownership):
            with self.assertRaises(ValueError):
                self.invoke(stream)
        self.assertEqual(self.profile_path.read_bytes(), original)
        self.assertEqual(git_docs.read_profile(self.root), selected)
        self.send("unavailable")
        journal.entries["profile"].phase = "installed"
        journal.save()
        self.approve()
        self.send("checked")

    def test_selection_change_during_revision_check_refuses(self):
        self.select()
        self.approve()
        stream = self.updates()
        check = git_docs.check_action

        def change_selection(*args, **kwargs):
            result = check(*args, **kwargs)
            if kwargs.get("revision"):
                self.profile["pre_action"] = {}
                self.save_profile()
            return result

        with patch.object(git_docs, "check_action", side_effect=change_selection):
            with self.assertRaises(Refusal):
                self.invoke(stream)
        self.select()
        self.send("checked")

    def test_installed_command_does_not_report_unrecognized_results_as_success(self):
        output = StringIO()
        with patch.object(push_installation, "installed_pre_push", return_value={"status": "held"}), \
                patch("sys.stdin", SimpleNamespace(buffer=BytesIO(b""))), redirect_stdout(output):
            self.assertEqual(push_installation.main(["--installed", *("fixture" for _ in range(8))]), 2)
        self.assertEqual(json.loads(output.getvalue()), {"status": "held"})


if __name__ == "__main__":
    unittest.main()
