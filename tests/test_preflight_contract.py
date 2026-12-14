"""Focused v1 context and patch checks with synthetic, local evidence.

Patch inspection uses disposable Git checkouts. Source observation and the
hook's checkout responses are controlled. These tests do not establish native
hook loading, trust, real GitHub currentness or acceptance.
Run from the source checkout with PYTHONPATH=src, or with the candidate's
interpreter to exercise the installed implementation.
"""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import asdict
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from graphvon import hook
from graphvon.contracts import (
    Grant, Refusal, context_from_dict, parse_json, scope_digest,
)
from graphvon.installation import Installation, resolve_installation
from graphvon.patches import Effect, inspect_patch
from graphvon.sources import check_source_basis, load_context, observe_basis


def synthetic_basis():
    return {
        "complete": True,
        "repository": {"name": "example/project", "id": "R_example"},
        "issue": {
            "number": 2, "id": "I_example", "state": "open",
            "content_sha256": "a" * 64,
        },
        "proposal": {
            "number": 4, "id": "PR_example", "state": "open", "draft": True,
            "content_sha256": "b" * 64,
            "head_repository_id": "R_example", "head_ref": "feature/example",
            "base_repository_id": "R_example", "base_ref": "main",
        },
        "discussions": {
            "issue_comments": [], "pull_request_issue_comments": [],
            "pull_request_reviews": [], "pull_request_review_comments": [],
        },
    }


def synthetic_context(root, kind="implementation"):
    grants = (Grant("update", "sample.txt"),)
    effect = "Apply the admitted synthetic sample change"
    scope = scope_digest(kind, effect, grants)
    value = {
        "version": 1, "kind": kind, "root": str(root),
        "repository": {"name": "example/project", "id": "R_example", "remote": "origin"},
        "owner": "synthetic-owner", "generation": "synthetic-generation",
        "effect": effect, "grants": [asdict(grant) for grant in grants],
        "admission": {
            "reference": "synthetic-admission", "sha256": "c" * 64,
            "scope_sha256": scope,
        },
    }
    if kind == "implementation":
        basis = synthetic_basis()
        value["implementation"] = {
            "issue_number": 2, "pull_number": 4, "basis": basis,
            "review": {
                "reference": "synthetic-review", "sha256": "d" * 64,
                "requirement_sha256": basis["issue"]["content_sha256"],
                "proposal_sha256": basis["proposal"]["content_sha256"],
                "scope_sha256": scope, "provenance": "Separate synthetic reviewer",
                "conclusion": "proceed", "limits": ["Controlled fixture only"],
            },
        }
    return value


def native_patch(body):
    return "*** Begin Patch\n" + body + "\n*** End Patch\n"


class CheckoutFixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="graphvon-preflight-contract-")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name).resolve()
        self.root = self.directory / "checkout"
        self.root.mkdir()
        self.sample = self.root / "sample.txt"
        self.sample.write_text("before\n", encoding="utf-8")

    def snapshot(self):
        return {str(p.relative_to(self.root)): p.read_bytes()
                for p in self.root.rglob("*") if p.is_file()}


class LocalFixture(CheckoutFixture):
    def setUp(self):
        super().setUp()
        self.record = synthetic_context(self.root)
        self.locator = self.directory / "context.json"
        self.locator.write_text(json.dumps(self.record), encoding="utf-8")
        # An omitted mock must not turn a synthetic check into a real Git/gh call.
        process = patch("subprocess.run", side_effect=AssertionError("Unexpected external process"))
        process.start()
        self.addCleanup(process.stop)


class ContextTests(LocalFixture):
    def test_valid_implementation_loads_and_preparation_has_no_review_prerequisite(self):
        context = load_context(self.locator)
        self.assertEqual(context.root, self.root)
        self.assertEqual(context.grants, (Grant("update", "sample.txt"),))
        self.assertEqual(context.implementation.basis.to_dict(), synthetic_basis())
        prepared = context_from_dict(synthetic_context(self.root, "preparation"))
        self.assertIsNone(prepared.implementation)
        with patch("graphvon.sources.observe_basis") as observe:
            check_source_basis(prepared, time.monotonic() + 5)
        observe.assert_not_called()

    def test_missing_or_invalid_required_evidence_is_refused(self):
        absent = object()
        mutations = [
            (("version",), 2),
            (("approved",), True),
            (("admission",), absent),
            (("implementation",), absent),
            (("implementation", "basis"), absent),
            (("implementation", "review"), absent),
            (("implementation", "basis", "complete"), False),
            (("implementation", "basis", "discussions", "issue_comments"), absent),
            (("implementation", "review", "conclusion"), "hold"),
            (("implementation", "review", "provenance"), ""),
            (("implementation", "review", "requirement_sha256"), "f" * 64),
            (("implementation", "review", "proposal_sha256"), "f" * 64),
            (("implementation", "review", "scope_sha256"), "f" * 64),
            (("implementation", "basis", "issue", "state"), "closed"),
            (("implementation", "basis", "proposal", "draft"), False),
            (("implementation", "basis", "repository", "id"), "R_other"),
            (("implementation", "issue_number"), 3),
            (("grants",), [{"operation": "delete", "path": "sample.txt"}]),
        ]
        for keys, replacement in mutations:
            with self.subTest(field=keys, replacement=replacement is absent):
                value = deepcopy(self.record)
                parent = value
                for key in keys[:-1]:
                    parent = parent[key]
                if replacement is absent:
                    del parent[keys[-1]]
                else:
                    parent[keys[-1]] = replacement
                with self.assertRaises(Refusal):
                    context_from_dict(value)

    def test_preparation_cannot_carry_implementation_evidence(self):
        value = synthetic_context(self.root, "preparation")
        value["implementation"] = self.record["implementation"]
        with self.assertRaises(Refusal):
            context_from_dict(value)

    def test_grants_reject_ambiguous_paths_operations_and_replacements(self):
        for args in [
            ("execute", "sample.txt"), ("add", "../sample.txt"),
            ("update", "/sample.txt"), ("add", "a//b.txt"),
            ("update", "sample.txt", True), ("add", "sample.txt", "true"),
        ]:
            with self.subTest(grant=args), self.assertRaises(Refusal):
                Grant(*args)
        value = deepcopy(self.record)
        value["grants"].append(value["grants"][0].copy())
        with self.assertRaises(Refusal):
            context_from_dict(value)

    def test_scope_identity_is_independent_of_grant_order(self):
        grants = (Grant("mkdir", "new"), Grant("add", "new/sample.txt"))
        self.assertEqual(scope_digest("preparation", "Synthetic effect", grants),
                         scope_digest("preparation", "Synthetic effect", grants[::-1]))

    def test_duplicate_json_and_unavailable_context_are_refused(self):
        for text in ('{"kind":"preparation","kind":"implementation"}', '{"value":NaN}'):
            with self.subTest(text=text), self.assertRaises(Refusal):
                parse_json(text)
        for locator in ("relative.json", self.directory / "missing.json"):
            with self.subTest(locator=str(locator)), self.assertRaises(Refusal):
                load_context(locator)
        self.locator.write_text("{", encoding="utf-8")
        with self.assertRaises(Refusal) as caught:
            load_context(self.locator)
        self.assertNotIn(str(self.locator), str(caught.exception))

    def test_current_requirement_proposal_and_discussions_must_match(self):
        context = context_from_dict(self.record)
        basis = synthetic_basis()
        with patch("graphvon.sources.observe_basis", return_value=basis):
            check_source_basis(context, time.monotonic() + 5)
        changed = []
        for kind in ("issue", "proposal"):
            current = deepcopy(basis)
            current[kind]["content_sha256"] = "e" * 64
            changed.append(current)
        for collection in basis["discussions"]:
            current = deepcopy(basis)
            current["discussions"][collection] = [{
                "id": "COMMENT_example", "updated_at": "2026-01-01T00:00:00Z",
                "submitted_at": None, "content_sha256": "e" * 64,
            }]
            changed.append(current)
        for current in changed:
            with self.subTest(current=current), patch(
                "graphvon.sources.observe_basis", return_value=current
            ), self.assertRaises(Refusal):
                check_source_basis(context, time.monotonic() + 5)

    def test_two_observation_passes_must_agree_and_failures_do_not_use_partial_data(self):
        basis = synthetic_basis()
        changed = deepcopy(basis)
        changed["issue"]["content_sha256"] = "e" * 64
        for replies in ([basis, changed], [basis, Refusal("Incomplete read")]):
            with self.subTest(replies=replies), patch(
                "graphvon.sources._observe_once", side_effect=replies
            ), self.assertRaises(Refusal):
                observe_basis("example/project", 2, 4, time.monotonic() + 5)
        with patch("graphvon.sources._observe_once", side_effect=[basis, deepcopy(basis)]):
            self.assertEqual(observe_basis("example/project", 2, 4, time.monotonic() + 5), basis)


@unittest.skipUnless(os.name == "posix", "The supported patch profile is POSIX.")
class PatchTests(CheckoutFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, {
            "PATH": os.environ["PATH"], "HOME": str(self.directory),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        }, clear=True))
        self.init_checkout(self.root)

    def init_checkout(self, directory):
        subprocess.run(["git", "init", "-q", "--template=", str(directory)],
                       check=True, capture_output=True)

    def inspect(self, body, grants, cwd=None):
        return inspect_patch(native_patch(body), cwd or self.root, self.root, grants)

    def test_supported_operations_and_parents_are_inspected_without_writing(self):
        (self.root / "removed.txt").write_text("remove\n", encoding="utf-8")
        (self.root / "moved.txt").write_text("move\n", encoding="utf-8")
        body = (
            "*** Add File: new/nested/added.txt\n+added\n"
            "*** Update File: sample.txt\n@@\n-before\n+after\n"
            "*** Delete File: removed.txt\n"
            "*** Update File: moved.txt\n*** Move to: new/moved.txt\n@@\n-move\n+moved"
        )
        grants = (
            Grant("mkdir", "new"), Grant("mkdir", "new/nested"),
            Grant("add", "new/nested/added.txt"), Grant("update", "sample.txt"),
            Grant("delete", "removed.txt"), Grant("move_from", "moved.txt"),
            Grant("move_to", "new/moved.txt"),
        )
        before = self.snapshot()
        self.assertEqual(self.inspect(body, grants), (
            Effect("mkdir", "new"), Effect("mkdir", "new/nested"),
            Effect("add", "new/nested/added.txt"), Effect("update", "sample.txt"),
            Effect("delete", "removed.txt"), Effect("move_from", "moved.txt"),
            Effect("move_to", "new/moved.txt"),
        ))
        for missing in range(len(grants)):
            with self.subTest(missing=grants[missing]), self.assertRaises(Refusal):
                self.inspect(body, grants[:missing] + grants[missing + 1:])
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / "new").exists())

    def test_mixed_out_of_scope_patch_refuses_without_changing_either_file(self):
        body = (
            "*** Update File: sample.txt\n@@\n-before\n+after\n"
            "*** Add File: undeclared.txt\n+extra"
        )
        before = self.snapshot()
        with self.assertRaises(Refusal):
            self.inspect(body, (Grant("update", "sample.txt"),))
        self.assertEqual(self.snapshot(), before)

    def test_add_and_move_replacement_require_explicit_permission(self):
        (self.root / "moved.txt").write_text("before\n", encoding="utf-8")
        for body, initial, operation in [
            ("*** Add File: sample.txt\n+replacement", (), "add"),
            ("*** Update File: moved.txt\n*** Move to: sample.txt\n@@\n-before\n+after",
             (Grant("move_from", "moved.txt"),), "move_to"),
        ]:
            with self.subTest(operation=operation):
                with self.assertRaises(Refusal):
                    self.inspect(body, initial + (Grant(operation, "sample.txt"),))
                effects = self.inspect(body, initial + (Grant(operation, "sample.txt", True),))
                self.assertIn(Effect(operation, "sample.txt", True), effects)
        self.assertEqual(self.sample.read_text(), "before\n")

    def test_event_cwd_resolution_preserves_checkout_and_operation_boundaries(self):
        child = self.root / "child"
        child.mkdir()
        self.assertEqual(self.inspect(
            "*** Update File: ../sample.txt\n@@\n-before\n+after",
            (Grant("update", "sample.txt"),), cwd=child,
        ), (Effect("update", "sample.txt"),))
        for body, grants in [
            ("*** Add File: ../outside.txt\n+extra", (Grant("add", "outside.txt"),)),
            ("*** Delete File: sample.txt", (Grant("update", "sample.txt"),)),
            ("*** Update File: absent.txt\n@@\n-old\n+new", (Grant("update", "absent.txt"),)),
        ]:
            with self.subTest(body=body), self.assertRaises(Refusal):
                self.inspect(body, grants)
        self.assertFalse((self.directory / "outside.txt").exists())
        self.assertEqual(self.sample.read_text(), "before\n")

    def test_exact_grants_cannot_cover_a_different_checkout(self):
        nested = self.root / "child"
        self.init_checkout(nested)
        (nested / "item").write_bytes(b"old\n")
        before = self.snapshot()
        local = "*** Update File: sample.txt\n@@\n-before\n+after"
        foreign = "*** Update File: child/item\n@@\n-old\n+new"
        for body, grants in (
            (foreign, (Grant("update", "child/item"),)),
            (local + "\n" + foreign, (Grant("update", "sample.txt"), Grant("update", "child/item"))),
            ("*** Add File: child/new/item\n+new",
             (Grant("mkdir", "child/new"), Grant("add", "child/new/item"))),
            ("*** Update File: sample.txt\n*** Move to: child/new/item\n@@\n-before\n+new",
             (Grant("move_from", "sample.txt"), Grant("mkdir", "child/new"),
              Grant("move_to", "child/new/item"))),
            ("*** Update File: child/item\n*** Move to: here\n@@\n-old\n+new",
             (Grant("move_from", "child/item"), Grant("move_to", "here"))),
        ):
            with self.subTest(body=body), self.assertRaises(Refusal):
                self.inspect(body, grants)
        with self.assertRaises(Refusal):
            self.inspect("*** Delete File: ../sample.txt", (Grant("delete", "sample.txt"),), nested)
        self.assertEqual(inspect_patch(
            native_patch("*** Delete File: item"), nested, nested, (Grant("delete", "item"),),
        ), (Effect("delete", "item"),))
        self.assertEqual(before, self.snapshot())
        self.assertFalse((nested / "new").exists())

    def test_exact_grants_cannot_change_git_ownership_during_a_patch(self):
        child = self.root / "ordinary"
        child.mkdir()
        (child / "item").write_bytes(b"before\n")
        edit = "*** Update File: ordinary/item\n@@\n-before\n+after"
        before = self.snapshot()
        for body, grants in (
            ("*** Add File: ordinary/.git\n+gitdir: ../.git\n" + edit,
             (Grant("add", "ordinary/.git"), Grant("update", "ordinary/item"))),
            ("*** Add File: ordinary/.git/config\n+setting",
             (Grant("mkdir", "ordinary/.git"), Grant("add", "ordinary/.git/config"))),
            ("*** Update File: sample.txt\n*** Move to: ordinary/.git\n@@\n-before\n+gitdir: ../.git",
             (Grant("move_from", "sample.txt"), Grant("move_to", "ordinary/.git"))),
        ):
            with self.subTest(body=body), self.assertRaises(Refusal):
                self.inspect(body, grants)
        self.assertEqual(self.inspect(
            "*** Add File: ordinary/.gitignore\n+out\n" + edit,
            (Grant("add", "ordinary/.gitignore"), Grant("update", "ordinary/item")),
        ), (Effect("add", "ordinary/.gitignore"), Effect("update", "ordinary/item")))
        self.assertEqual(before, self.snapshot())

    def test_path_cancellation_checks_the_original_directories_before_grants(self):
        (self.root / "ordinary").mkdir()
        (self.root / "linked").symlink_to(self.root / "ordinary", target_is_directory=True)
        self.init_checkout(self.root / "nested")
        before = self.snapshot()
        for prefix in ("linked/..", "missing/..", "sample.txt/..", "nested/..",
                       "missing/inner/../..", "../checkout", f"{self.root}/linked/.."):
            with self.subTest(prefix=prefix):
                with self.assertRaises(Refusal):
                    self.inspect(f"*** Delete File: {prefix}/sample.txt", (Grant("delete", "sample.txt"),))
                with self.assertRaises(Refusal):
                    self.inspect(
                        f"*** Update File: sample.txt\n*** Move to: {prefix}/new\n@@\n-before\n+after",
                        (Grant("move_from", "sample.txt"), Grant("move_to", "new")),
                    )
        self.assertEqual(before, self.snapshot())
        self.assertFalse((self.root / "missing").exists())

    def test_incomplete_grammar_repeated_paths_and_links_are_refused(self):
        invalid = [
            "*** Begin Patch\n*** Add File: new.txt\n+new",
            native_patch("*** Add File: new.txt\nunprefixed content"),
            native_patch("*** Environment ID: remote\n*** Add File: new.txt\n+new"),
            native_patch("*** Add File: new.txt\n+one\n*** Add File: new.txt\n+two"),
        ]
        for command in invalid:
            with self.subTest(command=command), self.assertRaises(Refusal):
                inspect_patch(command, self.root, self.root, (Grant("add", "new.txt"),))
        link = self.root / "linked.txt"
        link.symlink_to(self.sample)
        with self.assertRaises(Refusal):
            self.inspect("*** Delete File: linked.txt", (Grant("delete", "linked.txt"),))
        self.assertEqual(self.sample.read_text(), "before\n")


class BindingTests(LocalFixture):
    def setUp(self):
        super().setUp()
        self.config_home = self.directory / "config"
        self.config = self.config_home / "graphvon/config.toml"
        self.config.parent.mkdir(parents=True)
        self.config.write_text(
            "version = 1\n[projects." + json.dumps(str(self.root)) + "]\n"
            "context = " + json.dumps(str(self.locator)) + "\n"
            "working_record = " + json.dumps(str(self.directory / "working.md")) + "\n",
            encoding="utf-8",
        )
        environment = patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.config_home)}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        # Only Git's root observation is controlled; registration and context loading are real.
        reader = patch("graphvon.installation._run", return_value=str(self.root) + "\n")
        reader.start()
        self.addCleanup(reader.stop)

    def resolve(self):
        return resolve_installation(self.root, time.monotonic() + 5)

    def test_exact_registration_loads_the_record_without_mutation(self):
        before = self.config.read_bytes(), self.locator.read_bytes()
        resolved = self.resolve()
        self.assertEqual(resolved.context_path, self.locator)
        self.assertEqual(resolved.context.root, self.root)
        self.assertEqual(resolved.working_record, self.directory / "working.md")
        self.assertEqual((self.config.read_bytes(), self.locator.read_bytes()), before)

    def test_invalid_override_never_falls_back_to_valid_registration(self):
        invalid = self.directory / "invalid.json"
        invalid.write_text("{", encoding="utf-8")
        for value in ("", "relative.json", str(self.directory / "missing.json"), str(invalid)):
            with self.subTest(override=value), patch.dict(os.environ, {"GRAPHVON_CONTEXT": value}):
                with self.assertRaises(Refusal):
                    self.resolve()

    def test_valid_override_is_independent_of_registration(self):
        self.config.write_text("[", encoding="utf-8")
        with patch.dict(os.environ, {"GRAPHVON_CONTEXT": str(self.locator)}):
            resolved = self.resolve()
        self.assertEqual(resolved.context_path, self.locator)
        self.assertIsNone(resolved.working_record)

    def test_wrong_context_root_and_parent_registration_are_refused(self):
        value = deepcopy(self.record)
        value["root"] = str(self.directory)
        self.locator.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaises(Refusal):
            self.resolve()
        self.locator.write_text(json.dumps(self.record), encoding="utf-8")
        self.config.write_text(self.config.read_text().replace(
            json.dumps(str(self.root)), json.dumps(str(self.directory))), encoding="utf-8")
        with self.assertRaises(Refusal):
            self.resolve()


@unittest.skipUnless(os.name == "posix", "The supported patch profile is POSIX.")
class HookTests(LocalFixture):
    def invoke(self, command, *, basis=None, resolution_error=None, event_changes=None):
        event = {
            "hook_event_name": "PreToolUse", "tool_name": "apply_patch",
            "cwd": str(self.root), "tool_input": {"command": command},
        }
        event.update(event_changes or {})
        installed = Installation(self.locator, context_from_dict(self.record), None)
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(hook, "resolve_installation", return_value=installed,
                          side_effect=resolution_error) as resolve, \
                patch.object(hook, "check_checkout"), \
                patch("graphvon.patches._checkout", return_value=(self.root, self.root / ".git")), \
                patch("graphvon.sources.observe_basis",
                      return_value=basis or synthetic_basis()) as observe, \
                patch("sys.stdin", io.StringIO(json.dumps(event))), \
                redirect_stdout(stdout), redirect_stderr(stderr):
            code = hook.main([])
        self.assertEqual((code, stderr.getvalue()), (0, ""))
        return json.loads(stdout.getvalue()), resolve.call_count, observe.call_count

    def assert_denied(self, output):
        decision = output["hookSpecificOutput"]
        self.assertEqual(decision["hookEventName"], "PreToolUse")
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertTrue(decision["permissionDecisionReason"])
        self.assertNotIn(str(self.directory), json.dumps(output))

    def test_valid_patch_uses_current_basis_without_applying_the_edit(self):
        output, _, observations = self.invoke(native_patch(
            "*** Update File: sample.txt\n@@\n-before\n+after"))
        self.assertEqual(output, {})
        self.assertEqual(observations, 1)
        self.assertEqual(self.sample.read_text(), "before\n")

    def test_out_of_scope_patch_returns_explicit_denial_before_source_reads(self):
        before = self.snapshot()
        output, _, observations = self.invoke(native_patch(
            "*** Update File: sample.txt\n@@\n-before\n+after\n"
            "*** Add File: extra.txt\n+extra"))
        self.assert_denied(output)
        self.assertEqual(observations, 0)
        self.assertEqual(self.snapshot(), before)

    def test_changed_basis_and_unavailable_context_return_explicit_denials(self):
        command = native_patch("*** Update File: sample.txt\n@@\n-before\n+after")
        changed = synthetic_basis()
        changed["issue"]["content_sha256"] = "e" * 64
        output, _, observations = self.invoke(command, basis=changed)
        self.assert_denied(output)
        self.assertEqual(observations, 1)
        output, _, observations = self.invoke(
            command, resolution_error=Refusal(str(self.locator)))
        self.assert_denied(output)
        self.assertEqual(observations, 0)
        self.assertEqual(self.sample.read_text(), "before\n")

    def test_unsupported_event_is_denied_before_private_context_resolution(self):
        output, resolutions, observations = self.invoke(
            native_patch("*** Delete File: sample.txt"),
            event_changes={"hook_event_name": "PostToolUse"},
        )
        self.assert_denied(output)
        self.assertEqual((resolutions, observations), (0, 0))


if __name__ == "__main__":
    unittest.main()
