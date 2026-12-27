"""Local component checks. The Git setup interface and client calls are controlled.

The scratch checkout has a real Git index and no commits. These tests do not
install a hook, issue trust or establish what a running client actually did.
"""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from importlib.util import find_spec
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from graphvon import ai_docs, hook
from graphvon.contracts import Grant


DECLARATION = Path(__file__).resolve().parents[1] / "integrations/codex/hooks.json"
METHOD = b"""version = 1
[sources.project]
revision = "3"
owner = "Maintainer"
[requirements.forms]
source = "project"
condition = "Keep selected templates available before a patch."
scopes = ["*"]
operations = ["patch"]
applies = "required"
reason = "Authors use these templates for changes."
acceptor = "Maintainer"
revisit = "The selected templates change."
"""
TEMPLATE = "conventions/forms/change.md"
RESTORE = f"*** Add File: {TEMPLATE}\n+# Change\n+Describe the result."
EDIT = "*** Update File: sample.txt\n@@\n-before\n+after"


def setUpModule():
    # Independent component runs have only this versioned method sample.
    # The assembled package uses its own parser.
    if find_spec("graphvon.method") is None:
        module = ModuleType("graphvon.method")

        def parse_method(text: str):
            if text != METHOD.decode("utf-8"):
                raise ValueError("Outside the sample")
            return SimpleNamespace(version=1)

        module.parse_method = parse_method
        modules = patch.dict(sys.modules, {"graphvon.method": module})
        modules.start()
        unittest.addModuleCleanup(modules.stop)


def definition(command, matcher="^apply_patch$", *, timeout=10):
    return {"matcher": matcher, "hooks": [{"type": "command", "command": command, "timeout": timeout}]}


def configuration(*groups):
    return {"hooks": {"PreToolUse": list(groups)}}


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.profile = {
            "version": 1, "root": "/example", "method": "conventions/method.toml",
            "method_sha256": sha256(METHOD).hexdigest(), "templates": {"task": TEMPLATE},
            "handlers": {"pre-commit": {"path": "/example/checks/pre-commit", "sha256": "a" * 64}},
            "documents": [], "message": {"required_sections": [], "subject_required": True},
        }
        self.local = definition("local-docs")
        self.assignment = definition("graphvon-preflight")
        self.settings = {
            "project": configuration(definition("ordinary", "^other_tool$")),
            "user": configuration(),
        }

    def review(self, group, role="equivalent"):
        return ai_docs.ReviewedHook("project", self.profile, group, role)

    def select(self, *reviews):
        before = deepcopy((self.settings, self.profile))
        result = ai_docs.select_check(self.profile, self.settings, method=METHOD, reviewed=reviews)
        self.assertEqual(before, (self.settings, self.profile))
        return result

    def test_uncovered_rule_points_to_one_synchronous_project_registration(self):
        result = self.select()
        self.assertEqual(result.action, "propose")
        self.assertEqual(result.source, "integrations/codex/hooks.json")
        document = json.loads(DECLARATION.read_text(encoding="utf-8"))
        self.assertEqual(document["hooks"]["PreToolUse"], [
            definition("@GRAPHVON_PYTHON@ -I -B -m graphvon.ai_docs", timeout=45),
        ])

    def test_reuse_requires_current_evidence_for_the_exact_definition_and_source(self):
        self.settings["project"] = configuration(self.local)
        review = self.review(self.local)
        self.assertEqual(self.select().action, "conflict")
        result = self.select(review)
        self.assertEqual((result.action, result.source), ("reuse", "project"))
        self.settings["user"] = configuration(self.local)
        self.assertEqual(self.select(review).action, "conflict")
        self.settings["user"] = configuration()
        self.local["hooks"][0]["command"] = "changed"
        self.assertEqual(self.select(review).action, "conflict")
        fresh = self.review(self.local)
        self.profile["method_sha256"] = "a" * 64
        self.assertEqual(self.select(fresh).action, "conflict")

    def test_same_method_and_group_require_reassessment_when_bindings_change(self):
        self.settings["project"] = configuration(self.local)
        original = deepcopy(self.profile)
        review = self.review(self.local)
        self.assertEqual(self.select(review).action, "reuse")
        self.profile["templates"]["guide"] = "guide.md"
        self.assertEqual(self.select(review).action, "conflict")
        self.assertEqual(self.select(self.review(self.local)).action, "reuse")
        for changes in (
            {"templates": {"task": "another.md"}},
            {"templates": {"guide": TEMPLATE}},
            {"handlers": {}},
            {"handlers": {"pre-commit": {"path": "/example/other", "sha256": "a" * 64}}},
            {"handlers": {"pre-commit": {"path": "/example/checks/pre-commit", "sha256": "b" * 64}}},
            {"method": "another-method.toml"},
            {"root": "/another-example"},
        ):
            with self.subTest(changes=changes):
                self.profile = original | changes
                self.assertEqual(self.select(review).action, "conflict")
        self.profile = original | {"bookkeeping": "updated", "message": {"subject_required": False}}
        self.assertEqual(self.select(review).action, "reuse")

    def test_preserve_independent_check_and_defer_unknown_coexistence(self):
        self.settings["project"] = configuration(self.assignment)
        pending = self.select()
        self.assertEqual(pending.action, "conflict")
        for word in ("PreToolUse", "apply_patch", "maintainer"):
            self.assertIn(word, pending.reason)
        compatible = self.review(self.assignment, "independent")
        self.assertEqual(self.select(compatible).action, "propose")
        self.settings["project"] = configuration(self.assignment, self.local)
        self.assertEqual(self.select(compatible, self.review(self.local)).action, "reuse")

    def test_edit_authority_selection_needs_its_own_equivalence_assessment(self):
        self.settings["project"] = configuration(self.local)
        previous = self.review(self.local)
        self.profile["pre_action"] = {"edit": {
            "scope": "project", "operation": "patch", "authority": "/private/authority.json",
            "authority_sha256": "a" * 64,
        }}
        self.assertEqual(self.select(previous).action, "conflict")
        current = self.review(self.local)
        self.assertEqual(self.select(current).action, "reuse")
        self.profile["pre_action"]["integrate"] = dict(self.profile["pre_action"]["edit"])
        self.assertEqual(self.select(current).action, "reuse")
        self.profile["sources"] = {"project": {"path": "rules.md", "revision": "1", "sha256": "b" * 64}}
        self.assertEqual(self.select(current).action, "conflict")

    def test_uncertain_or_duplicate_definitions_and_unknown_versions_are_pending(self):
        for config in (None, {"hooks": []}, configuration({}), configuration(definition("broad", ".*")),
                       configuration(self.local, self.local)):
            with self.subTest(config=config):
                self.settings["project"] = config
                self.assertEqual(self.select(self.review(self.local)).action, "conflict")
        for version in (True, 2, "1"):
            self.profile["version"] = version
            self.settings["project"] = configuration()
            self.assertEqual(self.select().action, "conflict")
        newer = METHOD.replace(b"version = 1", b"version = 2")
        profile = {"version": 1, "method_sha256": sha256(newer).hexdigest()}
        self.assertEqual(ai_docs.select_check(profile, self.settings, method=newer).action, "conflict")


class CommandTests(unittest.TestCase):
    def test_current_declaration_contains_both_exact_independent_events(self):
        document = json.loads(DECLARATION.read_text(encoding="utf-8"))
        self.assertEqual(document, {"hooks": {
            "PreToolUse": [definition("@GRAPHVON_PYTHON@ -I -B -m graphvon.ai_docs", timeout=45)],
            "Stop": [{"hooks": [{
                "type": "command", "command": "@GRAPHVON_PYTHON@ -I -B -m graphvon.evidence_check stop",
                "timeout": 10,
            }]}],
        }})

    def test_legacy_patch_definition_preserves_an_independent_stop_handler(self):
        from graphvon import adopt
        from graphvon.adoption_state import File

        legacy = File(json.dumps(configuration(
            definition("@GRAPHVON_PYTHON@ -I -B -m graphvon.ai_docs"),
        )).encode(), 0o644)
        independent = {"hooks": [{"type": "command", "command": "project-completion"}]}
        previous = File(json.dumps({"hooks": {"Stop": [independent]}, "project_setting": True}).encode(), 0o640)
        selected_python = "/example/project's python"
        rendered = adopt._client(legacy, previous, selected_python)
        document = json.loads(rendered.data)
        self.assertEqual(document["hooks"]["Stop"], [independent])
        self.assertEqual(set(document["hooks"]), {"PreToolUse", "Stop"})
        self.assertTrue(document["project_setting"])
        self.assertEqual(rendered.mode, previous.mode)
        self.assertEqual(document["hooks"]["PreToolUse"], [definition(
            shlex.quote(selected_python) + " -I -B -m graphvon.ai_docs",
        )])

    def test_rendered_commands_use_the_selected_interpreter_and_real_handlers(self):
        from graphvon import adopt
        from graphvon.adoption_state import File

        directory = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="graphvon-client-commands-"))).resolve()
        selected_python = directory / "project's python"
        selected_python.symlink_to(sys.executable)
        isolated = subprocess.check_output(
            [sys.executable, "-I", "-B", "-c", "import sys; print(*sys.path, sep='\\n')"], text=True,
        )
        selected_python.with_suffix("._pth").write_text(
            str(Path(ai_docs.__file__).resolve().parents[1]) + "\n" + isolated, encoding="utf-8",
        )
        environment = {
            "PATH": os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": str(directory),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        }
        subprocess.run(["git", "init", "-q", "--template="], cwd=directory, env=environment, check=True)
        rendered = adopt._client(File(DECLARATION.read_bytes(), 0o644), None, str(selected_python))
        groups = json.loads(rendered.data)["hooks"]
        commands = {}
        for event, suffix in (("PreToolUse", ["graphvon.ai_docs"]),
                              ("Stop", ["graphvon.evidence_check", "stop"])):
            group, = groups[event]
            handler, = group["hooks"]
            commands[event] = shlex.split(handler["command"])
            self.assertEqual(commands[event], [str(selected_python), "-I", "-B", "-m", *suffix])

        def invoke(event, payload, settings=None):
            result = subprocess.run(commands[event], input=json.dumps(payload), text=True,
                                    capture_output=True, cwd=directory, env=environment | (settings or {}),
                                    timeout=20)
            self.assertEqual((result.returncode, result.stderr), (0, ""))
            return json.loads(result.stdout)

        patch_event = {"hook_event_name": "PreToolUse", "tool_name": "apply_patch", "cwd": str(directory),
                       "tool_input": {"command": "*** Begin Patch\n*** Add File: sample\n+content\n*** End Patch\n"}}
        stop_event = {"hook_event_name": "Stop", "cwd": str(directory), "session_id": "fixture-session",
                      "stop_hook_active": False}
        incomplete = {"GRAPHVON_COMPLETION_INPUT": str(directory / "missing-completion.json")}
        refusal = invoke("PreToolUse", patch_event, incomplete)
        self.assertEqual(refusal["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertFalse((directory / "sample").exists())
        self.assertEqual(invoke("PreToolUse", patch_event | {"tool_name": "read_file"}, incomplete), {})
        self.assertEqual(invoke("Stop", stop_event), {})
        held = invoke("Stop", stop_event, incomplete)
        self.assertIs(held["continue"], False)
        self.assertIn("completion", held["stopReason"])
        self.assertIn("cannot retract", held["systemMessage"])
        self.assertIs(invoke("Stop", stop_event | {"stop_hook_active": True}, incomplete)["continue"], False)


class ObservationTests(unittest.TestCase):
    def assess(self, loaded, responses, after):
        return ai_docs.assess_observation(
            loaded=loaded, responses=responses, before={TEMPLATE: b"original"},
            proposed={TEMPLATE: None}, after=after,
        )

    def test_unverified_checks_do_not_hide_an_edit_that_landed(self):
        for loaded, responses, expected in (
            (None, [], "unknown"), (False, [], "inactive"), (True, [], "skipped"),
            (True, ["{}", "{}"], "repeated"), (True, [None], "invalid"),
            (True, ["{"], "invalid"), (True, ['{"hookSpecificOutput":{}}'], "invalid"),
            (True, ['{"permissionDecision":"allow"}'], "invalid"),
        ):
            with self.subTest(loaded=loaded, responses=responses):
                self.assertEqual(self.assess(loaded, responses, {TEMPLATE: None}),
                                 ai_docs.PatchObservation(expected, "applied"))

    def test_recheck_needs_both_a_valid_response_and_complete_readback(self):
        denial = json.dumps(hook._deny("Required template task."))
        self.assertEqual(self.assess(True, [denial], {TEMPLATE: b"original"}),
                         ai_docs.PatchObservation("deny", "unchanged"))
        self.assertEqual(self.assess(True, [denial], {TEMPLATE: None}).effect, "applied")
        for after in (None, {}):
            self.assertEqual(self.assess(True, [denial], after).effect, "unknown")
        self.assertEqual(self.assess(True, ["{}"], {TEMPLATE: b"interrupted"}),
                         ai_docs.PatchObservation("neutral", "different"))


@unittest.skipUnless(os.name == "posix", "The native patch profile is POSIX.")
class PatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="graphvon-docs-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.enterContext(patch.dict(os.environ, {
            "PATH": os.environ["PATH"], "HOME": str(self.root), "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }, clear=True))
        self.git("init", "-q", "--template=")
        self.sample = self.root / "sample.txt"
        self.sample.write_bytes(b"before\n")
        self.template = self.root / TEMPLATE
        self.template.parent.mkdir(parents=True)
        self.template.write_bytes(b"# Change\nDescribe the result.\n")
        self.method = self.root / "conventions/method.toml"
        self.method.write_bytes(METHOD)
        self.handler = self.root / "checks/pre-commit"
        self.handler.parent.mkdir()
        self.handler.write_bytes(b"fixture\n")
        self.handler.chmod(0o755)
        self.git("add", "--", TEMPLATE, "conventions/method.toml")
        self.profile = {
            "version": 1, "root": str(self.root), "method": "conventions/method.toml",
            "method_sha256": sha256(METHOD).hexdigest(), "templates": {"task": TEMPLATE},
            "handlers": {"pre-commit": {
                "path": str(self.handler), "sha256": sha256(self.handler.read_bytes()).hexdigest(),
            }},
            "documents": [], "message": {"required_sections": [], "subject_required": True},
        }
        self.gaps = []
        self.staged_gaps = []

        def read_profile(root: Path) -> dict:
            self.assertEqual(root, self.root)
            return deepcopy(self.profile)

        def check_setup(root: Path, *, staged: bool = False) -> list[str]:
            self.assertEqual(root, self.root)
            return list(self.staged_gaps if staged else self.gaps)

        self.setup_api = ModuleType("graphvon.git_docs")
        self.setup_api.read_profile = Mock(side_effect=read_profile)
        self.setup_api.read_action_profile = Mock(side_effect=read_profile)
        self.addCleanup(self.setup_api.read_profile.assert_not_called)
        self.setup_api.check_setup = Mock(side_effect=check_setup)
        self.enterContext(patch.dict(sys.modules, {"graphvon.git_docs": self.setup_api}))

    def git(self, *args, data=None):
        return subprocess.run(["git", "-C", str(self.root), *args], input=data,
                              check=True, capture_output=True).stdout

    def event(self, body, cwd=None):
        return {
            "hook_event_name": "PreToolUse", "tool_name": "apply_patch",
            "cwd": str(cwd or self.root),
            "tool_input": {"command": f"*** Begin Patch\n{body}\n*** End Patch\n"},
        }

    def snapshot(self):
        return {p: (p.lstat().st_mode, p.read_bytes() if p.is_file() else None)
                for p in self.root.rglob("*")}

    def invoke(self, event):
        before = self.snapshot()
        data = event if isinstance(event, str) else json.dumps(event)
        out, err = io.StringIO(), io.StringIO()
        with patch("sys.stdin", io.StringIO(data)), redirect_stdout(out), redirect_stderr(err):
            code = ai_docs.main()
        self.assertEqual((code, err.getvalue()), (0, ""))
        self.assertEqual(before, self.snapshot())
        self.assertNotIn(str(self.root), out.getvalue())
        return json.loads(out.getvalue())

    def denied(self, event, fragment):
        response = self.invoke(event)["hookSpecificOutput"]
        self.assertEqual(response["hookEventName"], "PreToolUse")
        self.assertEqual(response["permissionDecision"], "deny")
        self.assertIn(fragment, response["permissionDecisionReason"])

    def test_healthy_patch_is_neutral_and_a_read_needs_no_profile(self):
        self.assertEqual(self.invoke({"hook_event_name": "PreToolUse", "tool_name": "read_file"}), {})
        self.setup_api.read_action_profile.assert_not_called()
        self.setup_api.check_setup.assert_not_called()
        self.assertEqual(self.invoke(self.event(EDIT)), {})
        self.setup_api.check_setup.assert_called_once_with(self.root, staged=False)
        self.assertEqual(self.invoke(self.event("*** Add File: docs/new.md\n+# Guide")), {})
        self.assertEqual(self.invoke(self.event("*** Delete File: sample.txt")), {})

    def test_each_endpoint_uses_the_owning_checkout_even_with_a_separate_git_directory(self):
        child = self.root / "child"
        self.git("init", "-q", "--template=", "--separate-git-dir=metadata", "child")
        (child / "item").write_bytes(b"Before\n")
        (child / "settings").write_bytes(METHOD)
        foreign = "*** Delete File: child/item"
        for body in (
            foreign, f"*** Delete File: {child / 'item'}",
            f"{EDIT}\n{foreign}", f"{foreign}\n{EDIT}",
            "*** Add File: child/new/draft\n+new",
            "*** Update File: sample.txt\n*** Move to: child/new/draft\n@@\n-before\n+after",
            "*** Update File: child/item\n*** Move to: sample.txt\n@@\n-Before\n+after",
            "*** Delete File: child/../sample.txt",
        ):
            with self.subTest(body=body):
                self.denied(self.event(body), "checkout")
        self.assertFalse((child / "new").exists())
        self.denied(self.event("*** Delete File: ../sample.txt", child), "checkout")
        self.setup_api.read_action_profile.side_effect = None
        self.setup_api.read_action_profile.return_value = self.profile | {
            "root": str(child), "method": "settings", "templates": {"request": "item"},
        }
        self.setup_api.check_setup.side_effect = None
        self.setup_api.check_setup.return_value = []
        self.denied(self.event("*** Delete File: item", child), "request")
        self.setup_api.read_action_profile.assert_called_with(child)
        self.denied(self.event("*** Update File: .git\n*** Move to: saved\n@@\n+line", child),
                    "Git metadata")
        self.assertEqual(self.invoke(self.event("*** Add File: new/draft\n+new", child)), {})

    def test_patch_cannot_create_a_checkout_before_editing_its_files(self):
        child = self.root / "ordinary"
        child.mkdir()
        (child / "item").write_bytes(b"before\n")
        edit = "*** Update File: ordinary/item\n@@\n-before\n+after"
        marker = "*** Add File: ordinary/.git\n+gitdir: ../.git"
        for body in (
            marker + "\n" + edit, edit + "\n" + marker,
            "*** Add File: ordinary/.git/config\n+setting",
            "*** Update File: sample.txt\n*** Move to: ordinary/.git\n@@\n-before\n+gitdir: ../.git",
        ):
            with self.subTest(body=body):
                self.denied(self.event(body), "Git metadata")
        self.assertEqual(self.invoke(self.event("*** Add File: ordinary/.gitignore\n+out\n" + edit)), {})
        self.assertFalse((child / ".git").exists())

    def test_original_components_and_ordinary_parent_relative_paths(self):
        (self.root / "link").symlink_to(self.template.parent, target_is_directory=True)
        for prefix in ("link", "missing", "sample.txt"):
            with self.subTest(prefix=prefix):
                self.denied(self.event(f"*** Delete File: {prefix}/../sample.txt"), "patch")
                self.denied(self.event(
                    f"*** Update File: sample.txt\n*** Move to: {prefix}/../out\n@@\n-before\n+after"
                ), "patch")
        self.assertEqual(self.invoke(self.event(
            "*** Add File: ../ordinary/new\n+new", self.template.parent,
        )), {})
        self.assertEqual(self.invoke(self.event(
            EDIT.replace("sample.txt", "../../sample.txt"), self.template.parent,
        )), {})
        self.assertFalse((self.root / "missing").exists())

    def test_template_edits_must_leave_nonempty_text(self):
        body = f"*** Update File: {TEMPLATE}\n@@\n-# Change\n-Describe the result."
        self.denied(self.event(body), "task")
        self.assertEqual(self.invoke(self.event(body + "\n+# Revised")), {})
        self.denied(self.event(body + "\n+invalid\0text"), "task")

    def test_templates_need_one_printable_nonspace_character_in_any_language(self):
        addition = f"*** Add File: {TEMPLATE}\n+"
        update = f"*** Update File: {TEMPLATE}\n@@\n-# Change\n-Describe the result.\n+"
        for body in (addition, update):
            with self.subTest(body=body):
                self.denied(self.event(body + "\x01\x02\x03"), "task")
                self.denied(self.event(body + "abc\x01z"), "task")
                self.denied(self.event(body + "文\u009f字"), "task")
                self.assertEqual(self.invoke(self.event(body + "文")), {})
                self.assertEqual(self.invoke(self.event(body + "文\t字\n+例")), {})
        self.template.write_bytes("文\n".encode())
        self.assertEqual(self.invoke(self.event(EDIT)), {})
        self.git("add", "--", TEMPLATE)
        self.template.write_bytes(b"\x01\x02\x03")
        self.denied(self.event(EDIT), "task")
        self.assertEqual(self.invoke(self.event(addition + "文")), {})
        self.template.write_bytes(b"\x01\x02\x03\n")
        self.git("add", "--", TEMPLATE)
        self.template.unlink()
        self.gaps.append("Missing template task.")
        self.denied(self.event(addition + "\x01\x02\x03"), "restore")

    def test_deletion_only_hunk_depends_on_the_remaining_worktree_text(self):
        event = self.event(f"*** Update File: {TEMPLATE}\n@@\n-Describe the result.")
        self.assertEqual(self.invoke(event), {})
        # Keep the two-line index entry. Only the actual working file changes.
        self.template.write_bytes(b"  \nDescribe the result.\n")
        self.denied(event, "task")
        self.template.write_bytes(b"Describe the result.\r\nKeep this line.\r\n")
        self.assertEqual(self.invoke(event), {})

    def test_template_update_checks_all_chunks_and_their_context_in_order(self):
        body = f"*** Update File: {TEMPLATE}\n@@\n-# Change\n@@\n-Describe the result."
        self.denied(self.event(body), "task")
        self.template.write_bytes(b"# Change\nKeep me\nDescribe the result.\n")
        self.assertEqual(self.invoke(self.event(body)), {})
        anchored = f"*** Update File: {TEMPLATE}\n@@ Keep me\n-Describe the result.\n*** End of File"
        self.assertEqual(self.invoke(self.event(anchored)), {})
        for unsupported in (
            anchored.replace("Keep me", "Unknown anchor"),
            anchored.replace("Describe the result.", "Unknown line"),
            f"*** Update File: {TEMPLATE}\n@@\n-# Change\n+Changed\n*** End of File",
            f"*** Update File: {TEMPLATE}\n@@\n-Describe the result.\n@@\n-# Change\n+Changed",
        ):
            with self.subTest(body=unsupported):
                self.denied(self.event(unsupported), "exact")

    def test_current_rule_covers_delete_move_source_destination_and_mixed_edits(self):
        for body, label in (
            (f"*** Delete File: {TEMPLATE}", "task"),
            (f"*** Update File: {TEMPLATE}\n*** Move to: elsewhere\n@@\n-# Change\n+# Moved", "task"),
            (f"*** Update File: sample.txt\n*** Move to: {TEMPLATE}\n@@\n-before\n+after", "task"),
            (f"{EDIT}\n*** Delete File: {TEMPLATE}", "task"),
            ("*** Delete File: checks/pre-commit", "pre-commit"),
            ("*** Update File: checks/pre-commit\n@@\n-fixture\n+changed", "pre-commit"),
            ("*** Update File: conventions/method.toml\n@@\n-version = 1\n+version = 2", "method"),
            (f"*** Add File: {TEMPLATE}\n+ ", "task"),
        ):
            with self.subTest(body=body):
                self.denied(self.event(body), label)
        self.denied(self.event("*** Delete File: ../forms/change.md", self.template.parent), "task")
        self.denied(self.event(f"*** Delete File: {self.template}"), "task")
        del self.profile["templates"]["task"]
        self.assertEqual(self.invoke(self.event(f"*** Delete File: {TEMPLATE}")), {})

    def test_repair_is_one_exact_add_with_known_content_and_no_other_gap(self):
        original = self.template.read_bytes()
        self.template.unlink()
        self.gaps.append("Required template task is missing.")
        for body in (EDIT, RESTORE + "\n" + EDIT, EDIT + "\n" + RESTORE,
                     RESTORE + "\n+extra", RESTORE.replace("Change", "Different"),
                     RESTORE.replace(TEMPLATE, "another.md"), f"*** Add File: {TEMPLATE}"):
            with self.subTest(body=body):
                self.denied(self.event(body), "task")
        self.assertEqual(self.invoke(self.event(RESTORE)), {})
        self.setup_api.check_setup.assert_any_call(self.root, staged=True)
        self.assertFalse(self.template.exists())
        self.gaps.append("Required handler pre-commit is missing.")
        self.staged_gaps.append(self.gaps[-1])
        self.denied(self.event(RESTORE), "pre-commit")
        self.template.write_bytes(original)
        self.gaps.clear()
        self.staged_gaps.clear()
        self.assertEqual(self.invoke(self.event(EDIT)), {})

    def test_unusable_working_templates_require_isolated_exact_replacement(self):
        original = self.template.read_bytes()
        for bad in (b"", " \t\u2003\n".encode(), b"\xff\n", b"text\0here\n", b"abc\x01z"):
            for reported in (False, True):
                with self.subTest(bad=bad, reported=reported):
                    self.template.write_bytes(bad)
                    self.gaps[:] = ["Required template task is unusable."] if reported else []
                    for body in (EDIT, EDIT + "\n" + RESTORE, RESTORE + "\n" + EDIT,
                                 RESTORE + "\n+extra", RESTORE.replace("Change", "Different"),
                                 f"*** Delete File: {TEMPLATE}"):
                        self.denied(self.event(body), "task")
                    self.assertEqual(self.invoke(self.event(RESTORE)), {})
                    self.assertEqual(self.template.read_bytes(), bad)
        self.template.write_bytes(original)
        self.gaps.clear()
        self.assertEqual(self.invoke(self.event(EDIT)), {})

    def test_update_repair_requires_an_exact_whole_file_and_index_match(self):
        header = f"*** Update File: {TEMPLATE}\n@@\n"
        additions = "+# Change\n+Describe the result."
        self.template.write_bytes(b"")
        self.assertEqual(self.invoke(self.event(header + additions)), {})
        self.template.write_bytes(b"  \n\t\n")
        self.gaps.append("Required template task is unusable.")
        exact = header + "-  \n-\t\n" + additions
        self.assertEqual(self.invoke(self.event(exact)), {})
        for body in (header + additions, header + "-  \n" + additions,
                     exact.replace("-  ", "- "), exact.replace("-\t", "@@\n-\t"),
                     exact.replace("Change", "Different"), exact + "\n" + EDIT):
            with self.subTest(body=body):
                self.denied(self.event(body), "task")
        self.staged_gaps.append("Required handler changed.")
        self.denied(self.event(exact), "task")
        self.staged_gaps.clear()
        self.gaps.append("Another setup problem.")
        self.denied(self.event(exact), "Another setup problem")
        self.gaps.pop()
        self.profile["templates"]["other"] = "other"
        (self.root / "other").write_bytes(b"\0")
        self.denied(self.event(exact), "task")

    def test_unusable_or_nonordinary_index_never_supplies_the_repair(self):
        original = self.template.read_bytes()
        self.gaps.append("Required template task is unusable.")
        for staged in (b"", b" \t\n", b"\xff\n", b"bad\0text\n", b"abc\x01z\n", original.rstrip(b"\n")):
            with self.subTest(staged=staged):
                self.template.write_bytes(staged)
                self.git("add", "--", TEMPLATE)
                self.template.write_bytes(b"")
                self.denied(self.event(RESTORE), "restore")
                if staged in (b" \t\n", b"bad\0text\n", b"abc\x01z\n"):
                    matching = staged.decode().removesuffix("\n")
                    self.denied(self.event(f"*** Add File: {TEMPLATE}\n+{matching}"), "restore")
                    self.denied(self.event(f"*** Update File: {TEMPLATE}\n@@\n+{matching}"), "restore")
        self.template.write_bytes(original)
        self.git("add", "--", TEMPLATE)
        oid = self.git("rev-parse", f":{TEMPLATE}").strip()
        self.git("update-index", "--chmod=+x", "--", TEMPLATE)
        self.template.write_bytes(b"")
        self.denied(self.event(RESTORE), "restore")
        self.git("update-index", "--force-remove", "--", TEMPLATE)
        self.denied(self.event(RESTORE), "restore")
        self.git("update-index", "--index-info",
                 data=b"100644 " + oid + b" 2\t" + TEMPLATE.encode() + b"\n")
        self.denied(self.event(RESTORE), "restore")

    def test_indexed_content_alone_cannot_override_another_setup_failure(self):
        self.template.unlink()
        self.gaps.append("Missing task template.")
        self.staged_gaps.append("Invalid handler.")
        self.denied(self.event(RESTORE), "task")
        self.staged_gaps.clear()
        self.profile["templates"]["guide"] = "other.md"
        self.denied(self.event(RESTORE), "task")

    def test_unknown_repair_content_and_invalid_setup_remain_blocked(self):
        self.template.unlink()
        self.gaps.append("Missing template task.")
        self.git("add", "--", TEMPLATE)
        self.denied(self.event(RESTORE), "restore")
        self.gaps[:] = ["Missing pre-commit handler."]
        self.denied(self.event(EDIT), "pre-commit")
        self.gaps[:] = ["The method changed."]
        self.denied(self.event(EDIT), "method")

    def test_invalid_setup_response_cannot_enable_a_repair(self):
        self.template.unlink()
        for invalid in ([None], [""], {}, None, "x"):
            with self.subTest(invalid=invalid):
                self.setup_api.check_setup.side_effect = [invalid, []]
                self.denied(self.event(RESTORE), "unavailable")

    def test_bound_method_must_be_current_even_when_the_index_still_matches(self):
        self.template.unlink()
        self.gaps.append("Missing template task.")
        self.method.write_bytes(METHOD + b"\n")
        self.denied(self.event(RESTORE), "method")
        self.method.unlink()
        self.denied(self.event(RESTORE), "method")

    def test_diagnose_handler_changes_under_git_metadata_without_disclosing_paths(self):
        path = self.root / ".git/hooks/pre-commit"
        path.parent.mkdir(exist_ok=True)
        self.handler.rename(path)
        self.profile["handlers"]["pre-commit"]["path"] = str(path)
        self.denied(self.event("*** Delete File: .git/hooks/pre-commit"), "pre-commit")
        self.gaps.append(f"Handler binding failed at {path}")
        self.denied(self.event(EDIT), "handler")

    def test_unsupported_and_ambiguous_patches_never_get_a_repair_exception(self):
        (self.root / "linked").symlink_to(self.template)
        for body in ("*** Delete File: linked", "*** Delete File: ../outside",
                     "*** Environment ID: other\n" + EDIT, EDIT + "\n" + EDIT,
                     "*** Add File: file\nwrong", "*** Update File: missing\n@@\n+new"):
            with self.subTest(body=body):
                self.denied(self.event(body), "patch")

    def test_invalid_event_or_unavailable_dependencies_return_safe_native_denials(self):
        for event in ("{", '{"tool_name":"apply_patch","tool_name":"other"}', {},
                      self.event(EDIT) | {"tool_input": {}}, self.event(EDIT) | {"cwd": "."}):
            self.denied(event, "event")
        self.setup_api.read_action_profile.reset_mock()
        self.setup_api.read_action_profile.side_effect = ValueError(str(self.root))
        self.denied(self.event(EDIT), "profile")
        self.setup_api.read_action_profile.assert_called_once_with(self.root)
        self.setup_api.read_action_profile.reset_mock()
        self.setup_api.read_action_profile.side_effect = RuntimeError(str(self.root))
        self.denied(self.event(EDIT), "unavailable")
        self.setup_api.read_action_profile.assert_called_once_with(self.root)
        with patch.dict(sys.modules, {"graphvon.git_docs": None}):
            self.denied(self.event(EDIT), "unavailable")

    def assignment(self, event, grants=(Grant("update", "sample.txt"),)):
        with patch.object(hook, "resolve_installation") as resolver, \
                patch.object(hook, "check_checkout"), patch.object(hook, "check_source_basis"), \
                patch.object(hook, "check_edit", return_value={"status": "inactive", "problems": []}), \
                patch("sys.stdin", io.StringIO(json.dumps(event))):
            context = resolver.return_value.context
            context.root = self.root
            context.grants = grants
            return hook._check_hook()

    def test_existing_template_repair_still_requires_replacement_permission(self):
        self.template.write_bytes(b"\xff")
        event = self.event(RESTORE)
        self.assertEqual(self.invoke(event), {})
        denied = self.assignment(event, (Grant("add", TEMPLATE),))
        self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.assignment(event, (Grant("add", TEMPLATE, True),)), {})
        self.assertEqual(self.template.read_bytes(), b"\xff")

    def test_each_check_can_independently_refuse_without_granting_permission(self):
        assigned = self.event(EDIT)
        self.assertEqual((self.assignment(assigned), self.invoke(assigned)), ({}, {}))
        self.template.unlink()
        self.gaps.append("Missing template task.")
        self.assertEqual(self.assignment(assigned), {})
        self.denied(assigned, "task")
        event = self.event(RESTORE)
        self.assertEqual(self.invoke(event), {})
        decision = self.assignment(event)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertFalse(self.template.exists())


if __name__ == "__main__":
    unittest.main()
