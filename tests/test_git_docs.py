"""Local Git event observations for the paired documentation profile.

Run with graphvon.method and graphvon.git_docs together on the import path,
using PYTHONPATH=src and python -B or the candidate interpreter.
Fixtures bind the module under test directly. They do not exercise adoption.
"""

from contextlib import chdir, redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import asdict
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlunsplit

from graphvon import adoption_state, git_docs, hook, push_check, push_installation
from graphvon.contracts import Refusal
from graphvon.method import Evidence, Facts, parse_method, resolve


ENTRIES = Path(__file__).resolve().parents[1] / "integrations" / "git"
METHOD = ".graphvon/method.toml"
TEMPLATE = "project forms/guide.md"
DOCUMENT = "README.md"
GOOD = "# Project\n\n## Installation\n\nUse the local package.\n"
BAD = "# Project\n\nInstallation is described elsewhere.\n"
MESSAGE = "Explain installation\n\nWhy: Readers need a first step."
EVENTS = ("pre-commit", "commit-msg")
SELECTION = """\
version = 1
[sources.handbook]
revision = "one"
owner = "Project lead"

[requirements.instructions]
source = "handbook"
condition = "Include installation instructions and explain the change."
scopes = ["*"]
operations = ["commit"]
applies = "required"
reason = "Readers need a usable first step."
acceptor = "Documentation maintainer"
revisit = "The installation process changes."

[practices.local]
requirement = "instructions"
source = "handbook"
decision = "selected"
view = "Project guide and commit message"
consumer = "Contributor"
owner = "Project lead"
mechanism = "Git documentation checks"
version = "1"
mode = "local"
check = "Check the selected heading and the reason for the change."
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


class GitDocsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.scratch = Path(temporary.name).resolve()
        self.root = self.scratch / "local project"
        self.root.mkdir()
        self.trace = self.scratch / "events.jsonl"
        self.env = {
            "PATH": os.environ["PATH"], "HOME": str(self.scratch),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_AUTHOR_NAME": "Contributor", "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "Contributor", "GIT_COMMITTER_EMAIL": "test@example.invalid",
            "LC_ALL": "C", "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": str(self.scratch),
        }
        environment = patch.dict(os.environ, self.env, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        self.git("init", "-q", "--template=")
        self.profile_path = self.git_path("graphvon/adoption/profile.json")
        self.profile_path.parent.mkdir(parents=True)

        # Give only this scratch interpreter the source import path. Exercise
        # the actual -I -B -m entry, including a quoted, unresolved symlink.
        self.python = self.scratch / "project's python"
        self.python.symlink_to(sys.executable)
        isolated = subprocess.check_output(
            [sys.executable, "-I", "-B", "-c", "import sys; print(*sys.path, sep='\\n')"],
            text=True,
        )
        package_root = Path(git_docs.__file__).absolute().parents[1]
        self.python.with_suffix("._pth").write_text(f"{package_root}\n{isolated}")

        # The profile is the reviewed selection. The source digest binds it
        # to this independent versioned sample, including its exact bytes.
        method = self.write(METHOD, SELECTION)
        self.write(TEMPLATE, "# Guide\n")
        self.write(DOCUMENT, GOOD)
        self.git("add", "--", METHOD, TEMPLATE, DOCUMENT)
        self.profile = {
            "version": 1, "root": str(self.root),
            "method": METHOD, "method_sha256": sha(method.read_bytes()),
            "templates": {"guide": TEMPLATE}, "handlers": {},
            "documents": [{"path": DOCUMENT, "headings": ["Installation"]}],
            "message": {"subject_required": True, "required_sections": ["Why"]},
        }

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root)

    def git_path(self, name):
        return self.root / os.fsdecode(self.git("rev-parse", "--git-path", name).rstrip(b"\n"))

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def save_profile(self):
        self.profile_path.write_text(json.dumps(self.profile), encoding="utf-8")

    def connect(self, *events):
        for event in events or EVENTS:
            source = (ENTRIES / event).read_text(encoding="utf-8")
            self.assertEqual(source.count("@GRAPHVON_PYTHON@"), 1)
            hook = self.write(self.git_path("hooks/" + event),
                              source.replace("@GRAPHVON_PYTHON@", shlex.quote(str(self.python))))
            hook.chmod(0o755)
            self.profile["handlers"][event] = {"path": str(hook), "sha256": sha(hook.read_bytes())}
        self.save_profile()

    def linked_checkout(self):
        linked = self.scratch / "neighbor"
        main_dir = Path(os.fsdecode(self.git("rev-parse", "--absolute-git-dir").rstrip(b"\n")))
        self.git("worktree", "add", "-q", "--orphan", str(linked))
        with patch.object(self, "root", linked):
            git_dir = Path(os.fsdecode(self.git("rev-parse", "--absolute-git-dir").rstrip(b"\n")))
            self.assertEqual(self.git_path("graphvon/adoption/profile.json"),
                             git_dir / "graphvon/adoption/profile.json")
            hooks = [self.git_path("hooks/" + event) for event in EVENTS]
        self.assertNotEqual(git_dir, main_dir)
        self.assertEqual(hooks, [self.git_path("hooks/" + event) for event in EVENTS])
        return linked, git_dir

    def assert_events(self, root, outcome, pre_commit="", commit_msg=""):
        # Run both events even when pre-commit would stop a commit first.
        message = self.write("message.txt", MESSAGE + "\n")
        for event, detail in zip(EVENTS, (pre_commit, commit_msg)):
            with self.subTest(checkout=root.name, event=event, outcome=outcome):
                args = ["--", str(message)] if event == "commit-msg" else []
                result = subprocess.run(["git", "hook", "run", event, *args], cwd=root,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 1 if outcome == "blocked" else 0, result.stderr)
                self.assertIn(f"graphvon {event}: {outcome}", result.stderr)
                self.assertIn(detail, result.stderr)
                if outcome != "passed":
                    self.assertNotIn("passed", result.stderr)

    def commit(self, message=MESSAGE, *, refuse=False, events=EVENTS, options=(), editor=False):
        before = self.git("rev-list", "--all")
        tree = self.git("write-tree")
        self.trace.unlink(missing_ok=True)
        env = {**self.env, "GIT_TRACE2_EVENT": str(self.trace)}
        if editor:
            # Prepend the author's text, leaving Git's instructions and any
            # verbose diff in the file passed to commit-msg.
            edit = (
                "from pathlib import Path\n"
                "import sys\n"
                "path = Path(sys.argv[2])\n"
                "path.write_bytes(sys.argv[1].encode() + b'\\n' + path.read_bytes())\n"
            )
            env["GIT_EDITOR"] = shlex.join([sys.executable, "-I", "-B", "-c", edit, message])
        args = [] if editor else ["-m", message]
        result = subprocess.run(
            ["git", "commit", "-q", *args, *options], cwd=self.root,
            env=env, capture_output=True, text=True,
        )
        records = [json.loads(line) for line in self.trace.read_text().splitlines()]
        observed = [r["hook_name"] for r in records
                    if r["event"] == "child_start" and r.get("child_class") == "hook"]
        self.assertEqual(observed, list(events), result.stderr)
        if refuse:
            self.assertNotEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.git("rev-list", "--all"), before)
            self.assertEqual(self.git("write-tree"), tree)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotEqual(self.git("rev-list", "--all"), before)
            self.assertEqual(self.git("rev-parse", "HEAD^{tree}"), tree)
            self.assertEqual(self.git("cat-file", "commit", "HEAD").split(b"\n\n", 1)[1],
                             (message + "\n").encode())
        return result.stderr

    def test_first_commit_and_ordinary_commit(self):
        self.assertEqual(self.git("remote"), b"")
        choices = git_docs.select_hooks(self.root)
        self.assertEqual({k: v.action for k, v in choices.items()}, dict.fromkeys(EVENTS, "propose"))
        self.assertFalse(any(choice.path.exists() for choice in choices.values()))
        self.connect()
        self.assertEqual(git_docs.check_setup(self.root), [])
        self.assertEqual(git_docs.check_setup(self.root, staged=True), [])
        self.write("graphvon/__init__.py", "raise RuntimeError('wrong package')\n")
        self.env["PYTHONPATH"] = str(self.root)
        for attempt in range(2):
            if attempt:
                self.write(DOCUMENT, GOOD + "More detail.\n")
                self.git("add", DOCUMENT)
            log = self.commit()
            for event in EVENTS:
                self.assertEqual(log.count(f"graphvon {event}: passed"), 1, log)
        self.assertFalse(list(self.root.rglob("__pycache__")))

    def test_pair_inherited_after_connection_is_inactive_only_with_a_verified_owner(self):
        self.connect()
        protected = [self.profile_path, self.git_path("config"),
                     *(self.git_path("hooks/" + event) for event in EVENTS)]
        before = [path.read_bytes() for path in protected]
        linked, git_dir = self.linked_checkout()
        self.assert_events(self.root, "passed")
        with patch.object(self, "root", linked):
            self.write(DOCUMENT, BAD)
            self.git("add", DOCUMENT)
            log = self.commit("Independent change")
        for event in EVENTS:
            self.assertIn(f"graphvon {event}: inactive", log)
        self.assertNotIn("passed", log)
        self.assertIn("Missing documentation profile", " ".join(git_docs.check_setup(linked)))
        self.assertFalse((git_dir / "graphvon").exists())
        self.assertEqual([path.read_bytes() for path in protected], before)

        # An occupied slot alone cannot establish who selected it.
        for event in EVENTS:
            self.profile["handlers"][event]["sha256"] = sha(b"another handler")
        self.save_profile()
        self.assert_events(linked, "blocked", "profile", "profile")
        self.profile_path.unlink()
        self.assert_events(self.root, "blocked", "Missing documentation profile", "Missing documentation profile")
        self.assert_events(linked, "blocked", "profile", "profile")

    def test_separate_git_directory_requires_the_owners_gitfile_to_resolve_to_the_common_directory(self):
        common = self.scratch / "repository data"
        self.git("init", "-q", "--template=", "--separate-git-dir", str(common))
        self.profile_path = self.git_path("graphvon/adoption/profile.json")
        self.assertEqual(self.profile_path, common / "graphvon/adoption/profile.json")
        self.assertTrue((self.root / ".git").is_file())
        self.connect()
        linked, git_dir = self.linked_checkout()
        self.assert_events(self.root, "passed")
        self.assert_events(linked, "inactive")

        # Matching handler digests cannot establish a missing or misdirected owner.
        self.profile["root"] = str(self.scratch / "unknown checkout")
        self.save_profile()
        self.assert_events(linked, "blocked", "profile", "profile")
        self.profile["root"] = str(self.root)
        self.save_profile()
        (self.root / ".git").write_text(f"gitdir: {git_dir}\n")
        self.assert_events(linked, "blocked", "profile", "profile")

    def test_explicit_hook_path_keeps_project_control_even_at_the_default_location(self):
        self.connect()
        linked, _ = self.linked_checkout()
        hooks = self.git_path("hooks/pre-commit").parent
        self.git("config", "--local", "core.hooksPath", str(hooks))
        protected = [self.git_path("config"), *(hooks / event for event in EVENTS)]
        before = [path.read_bytes() for path in protected]
        self.assert_events(self.root, "passed")
        self.assert_events(linked, "blocked", "profile", "profile")
        self.assertEqual([path.read_bytes() for path in protected], before)

    def test_project_pair_bound_after_linking_respects_local_selection_and_damage(self):
        linked, git_dir = self.linked_checkout()
        # The project supplies the pair in already shared slots.
        self.connect()
        self.assertTrue(all(choice.action == "resolve" for choice in git_docs.select_hooks(linked).values()))
        self.assertEqual(git_docs.check_setup(self.root), [])
        self.assert_events(linked, "inactive")
        with patch.object(self, "root", linked):
            self.write(METHOD, SELECTION)
            self.write(DOCUMENT, GOOD)
            self.git("add", METHOD, DOCUMENT)
        local = git_dir / "graphvon/adoption/profile.json"
        local.parent.mkdir(mode=0o700, parents=True)
        local.write_text(json.dumps({
            **self.profile, "root": str(linked), "templates": {},
            "documents": [{"path": DOCUMENT, "headings": ["Usage"]}],
            "message": {"subject_required": True, "required_sections": ["How"]},
        }))
        self.assert_events(linked, "blocked", "Usage", "How")
        self.assertEqual(git_docs.check_setup(linked), [])
        self.assert_events(self.root, "passed")
        local.write_bytes(b"{")
        self.assert_events(linked, "blocked", "Invalid documentation profile", "Invalid documentation profile")

        # A surviving project handler claim still requires a local profile.
        journal = adoption_state.Journal(linked, git_dir)
        handler = adoption_state.read(self.git_path("hooks/commit-msg")).identity()
        journal.entries["commit-msg"] = adoption_state.Entry(
            "hooks/commit-msg", "project", "integrations/git/commit-msg",
            "1", "1" * 40, "a" * 64, "b" * 64, {}, handler, handler, handler,
            observed=handler, phase="installed",
        )
        journal.save()
        local.unlink()
        self.assert_events(linked, "blocked", "Missing documentation profile", "Missing documentation profile")
        journal.path.write_bytes(b"{")
        self.assert_events(linked, "blocked", "profile", "profile")

    def test_shared_invocation_never_falls_back_to_ordinary_inheritance(self):
        self.connect()
        linked, _ = self.linked_checkout()
        self.assert_events(linked, "inactive")
        # An ordinary main profile cannot substitute for a lost common record.
        for root in (self.root, linked):
            for args in (["--shared", "pre-commit"], ["--shared", "commit-msg", "message"]):
                with chdir(root), redirect_stderr(StringIO()) as log:
                    self.assertEqual(git_docs.main(args), 1)
                self.assertIn("Shared Git binding", log.getvalue())
                self.assertNotIn("inactive", log.getvalue())
        self.profile["shared_git"] = sha(b"missing executor")
        self.save_profile()
        self.assertTrue(git_docs.check_setup(self.root))
        self.assert_events(self.root, "blocked", "shared Git pair", "shared Git pair")

    def test_only_the_matching_transition_is_inactive(self):
        self.connect()
        message = self.write("message.txt", "Subject without a reason\n")
        # Adoption owns the transition record. Check its event boundary using
        # the real checkout and only one of the two selected hooks at a time.
        for event, companion in (EVENTS, EVENTS[::-1]):
            with self.subTest(event=event), chdir(self.root):
                args = [event] if event == "pre-commit" else [event, str(message)]
                self.git_path("hooks/" + companion).unlink()
                reader = Mock(side_effect=lambda root, name: (root, name) == (self.root, event))
                module = SimpleNamespace(pending_git_transition=reader)
                with patch.dict(sys.modules, {"graphvon.adoption_state": module}):
                    log = StringIO()
                    with redirect_stderr(log):
                        self.assertEqual(git_docs.main(args), 0)
                    reader.assert_called_once_with(self.root, event)
                    self.assertIn(f"graphvon {event}: inactive", log.getvalue())
                    self.assertIn("incomplete transition", log.getvalue())
                    self.assertNotIn("passed", log.getvalue())
                    self.assertIn(companion, " ".join(git_docs.check_setup(self.root, staged=True)))

                    # An interrupted pair without positive confirmation still
                    # has to report the missing companion.
                    reader.side_effect = None
                    reader.return_value = False
                    log = StringIO()
                    with redirect_stderr(log):
                        self.assertEqual(git_docs.main(args), 1)
                    self.assertIn(f"Required {companion} handler", log.getvalue())
                self.connect(companion)

    def test_unavailable_or_ambiguous_transition_keeps_both_rules_active(self):
        self.connect()
        self.write(DOCUMENT, BAD)
        self.git("add", DOCUMENT)
        message = self.write("message.txt", "Subject without a reason\n")
        cases = (
            ("standalone", None),
            ("missing state", Mock(side_effect=FileNotFoundError)),
            ("damaged state", Mock(side_effect=ValueError("damaged"))),
            ("reader error", Mock(side_effect=RuntimeError("unavailable"))),
            ("non-boolean", Mock(return_value=1)),
            ("ordinary", Mock(return_value=False)),
        )
        for case, reader in cases:
            module = None if reader is None else SimpleNamespace(pending_git_transition=reader)
            with patch.dict(sys.modules, {"graphvon.adoption_state": module}), chdir(self.root):
                for args, problem in ((["pre-commit"], "Installation"), (["commit-msg", str(message)], "Why")):
                    with self.subTest(case=case, event=args[0]):
                        log = StringIO()
                        with redirect_stderr(log):
                            self.assertEqual(git_docs.main(args), 1)
                        self.assertIn(f"graphvon {args[0]}: blocked", log.getvalue())
                        self.assertIn(problem, log.getvalue())
                        self.assertNotIn("inactive", log.getvalue())

    def test_invalid_invocation_never_consults_transition_state(self):
        reader = Mock(return_value=True)
        module = SimpleNamespace(pending_git_transition=reader)
        with patch.dict(sys.modules, {"graphvon.adoption_state": module}), redirect_stderr(StringIO()):
            with chdir(self.root):
                self.assertEqual(git_docs.main(["commit-msg"]), 2)
                self.assertEqual(git_docs.main(["other"]), 2)
            with chdir(self.root / ".graphvon"):
                self.assertEqual(git_docs.main(["pre-commit"]), 1)
        reader.assert_not_called()

    def test_opposite_staged_and_working_documents(self):
        self.connect()
        self.commit()
        self.write(DOCUMENT, BAD)
        self.git("add", DOCUMENT)
        working = self.write(DOCUMENT, GOOD)
        log = self.commit(refuse=True, events=("pre-commit",))
        self.assertIn("Installation", log)
        self.assertIn(DOCUMENT, log)
        self.assertEqual(working.read_text(), GOOD)
        self.git("add", DOCUMENT)
        self.write(DOCUMENT, BAD)
        self.write("extra", "ordinary change\n")
        self.git("add", "extra")
        self.commit()
        self.assertEqual(self.git("show", "HEAD:" + DOCUMENT), GOOD.encode())
        self.assertEqual(working.read_text(), BAD)

    def test_git_supplied_index_for_a_path_limited_commit(self):
        self.connect()
        self.commit()
        self.write(DOCUMENT, GOOD + "Staged addition.\n")
        self.write("other", "Unrelated staged file.\n")
        self.git("add", DOCUMENT, "other")
        self.write(DOCUMENT, BAD)
        self.assertEqual(git_docs.check_setup(self.root, staged=True), [])
        # Git builds a temporary index from the selected working file. The
        # default index still contains a compliant version of that same file.
        log = self.commit(refuse=True, events=("pre-commit",), options=("--only", "--", DOCUMENT))
        self.assertIn("Installation", log)
        self.assertEqual(self.git("show", ":" + DOCUMENT), (GOOD + "Staged addition.\n").encode())
        self.assertEqual((self.root / DOCUMENT).read_text(), BAD)

    def test_occupied_hook_and_verified_equivalent_in_custom_directory(self):
        self.commit(events=())
        self.git("config", "--local", "core.hooksPath", "team hooks")
        # This project requires a regular UTF-8 guide without prescribed headings.
        self.profile["documents"][0]["headings"] = []
        old = self.write("team hooks/pre-commit", f"""#!/bin/sh
echo project-check >&2
exec {shlex.quote(sys.executable)} -I -B - <<'PY'
from subprocess import check_output
tree = check_output(["git", "write-tree"]).strip().decode("ascii")
entry = check_output(["git", "ls-tree", tree, "--", "README.md"])
if not entry.startswith((b"100644 blob ", b"100755 blob ")):
    raise SystemExit("Expected a regular README.md")
try:
    check_output(["git", "cat-file", "blob", tree + ":README.md"]).decode("utf-8")
except UnicodeDecodeError:
    raise SystemExit("Expected a UTF-8 README.md")
PY
""")
        old.chmod(0o755)
        push = self.write("team hooks/pre-push", "#!/bin/sh\nexit 1\n")
        push.chmod(0o755)
        binding = self.write(".git/graphvon/push-binding.json", '{"owner":"project"}\n')
        edit = self.write("unfinished", "Local draft.\n")
        protected = (old, push, binding, edit, self.root / ".git/config")
        before = [(p.read_bytes(), p.stat().st_mode) for p in protected]
        choices = git_docs.select_hooks(self.root)
        self.assertEqual(choices["pre-commit"].path, old)
        self.assertEqual(choices["pre-commit"].action, "resolve")
        self.assertIn("owner", choices["pre-commit"].reason)
        self.assertEqual(choices["commit-msg"].action, "propose")
        self.assertFalse(choices["commit-msg"].path.exists())

        # Verify the old handler against the proposed tree before selecting it.
        self.git("rm", "--cached", DOCUMENT)
        log = self.commit(refuse=True, events=("pre-commit",))
        self.assertEqual(log.count("project-check"), 1)
        guide = self.root / DOCUMENT
        guide.unlink()
        guide.symlink_to(TEMPLATE)
        self.git("add", DOCUMENT)
        guide.unlink()
        self.write(DOCUMENT, GOOD)
        self.assertTrue(self.git("ls-files", "--stage", DOCUMENT).startswith(b"120000 "))
        log = self.commit(refuse=True, events=("pre-commit",))
        self.assertIn("Expected a regular README.md", log)
        self.assertEqual(guide.read_text(), GOOD)
        guide.write_bytes(b"\xff")
        self.git("add", DOCUMENT)
        self.write(DOCUMENT, GOOD)
        log = self.commit(refuse=True, events=("pre-commit",))
        self.assertIn("Expected a UTF-8 README.md", log)
        self.git("add", DOCUMENT)
        self.profile["handlers"]["pre-commit"] = {"path": str(old), "sha256": sha(old.read_bytes())}
        choices = git_docs.select_hooks(self.root, verified=self.profile["handlers"])
        self.assertEqual(choices["pre-commit"].action, "reuse")
        self.assertEqual(choices["commit-msg"].action, "propose")
        self.connect("commit-msg")
        self.write("change", "Ready.\n")
        self.git("add", "change")
        guide.unlink()
        guide.symlink_to(TEMPLATE)
        log = self.commit()
        self.assertTrue(guide.is_symlink())
        self.assertEqual(self.git("show", "HEAD:" + DOCUMENT), GOOD.encode())
        self.assertEqual(log.count("project-check"), 1)
        self.assertNotIn("graphvon pre-commit", log)
        self.assertEqual(log.count("graphvon commit-msg: passed"), 1)
        self.assertEqual([(p.read_bytes(), p.stat().st_mode) for p in protected], before)
        self.assertFalse((self.root / ".git/hooks/pre-commit").exists())

    def test_message_refusal_and_retry_with_same_index(self):
        self.connect()
        for message in ("Explain installation", "Why: Subject only", "Subject\n\nWhy:\n# Example",
                        "Subject\n\nWhy:\nOther section: More detail",
                        "Subject\n\nWhy:\nSigned-off-by: Contributor"):
            log = self.commit(message, refuse=True)
            self.assertIn("commit-msg", log)
            self.assertIn("Why" if not message.startswith("Why:") else "subject", log)
            self.assertEqual(self.git_path("COMMIT_EDITMSG").read_text(), message + "\n")
        self.commit("Why\n\nWhy:\nReaders need a first step.")

    def test_url_section_body_and_warning_for_a_trailer_only(self):
        self.connect()
        for label, value in (("Other section", "server/share"), ("Signed-off-by", "Alice")):
            with self.subTest(label=label):
                log = self.commit(f"Subject\n\nWhy:\n{label}://{value}", refuse=True)
                self.assertIn("Missing commit section 'Why'", log)
        for scheme in ("http", "https", "ftp", "ssh", "git"):
            with self.subTest(scheme=scheme):
                url = urlunsplit((scheme, "localhost", "/guide", "", ""))
                path = self.write("message.txt", f"Subject\n\nWhy:\n{url}\n")
                self.assertEqual(git_docs._message(self.root, path, self.profile["message"]), [])
        url = (self.root / DOCUMENT).as_uri()
        self.commit(f"Subject\n\nWhy:\n{url}")
        self.profile["message"]["action"] = "warn"
        self.save_profile()
        log = self.commit("Subject\n\nWhy:\nSigned-off-by: Contributor", options=("--allow-empty",))
        self.assertIn("graphvon commit-msg: warning", log)
        self.assertIn("Missing commit section 'Why'", log)
        self.assertNotIn("commit-msg: passed", log)

    def test_verbose_editor_diff_cannot_fill_an_empty_section(self):
        self.connect()
        self.commit(editor=True)
        for prefix in ("#", ";"):
            with self.subTest(prefix=prefix):
                if prefix != "#":
                    self.git("config", "--local", "core.commentChar", prefix)
                self.write("change", f"Example for comment prefix {prefix}\n")
                self.git("add", "change")
                log = self.commit("Subject\n\nWhy:", editor=True, options=("-v",), refuse=True)
                self.assertIn("Missing commit section 'Why'", log)
                proposed = self.git_path("COMMIT_EDITMSG").read_text()
                self.assertTrue(proposed.startswith("Subject\n\nWhy:\n"))
                self.assertIn(f"{prefix} ------------------------ >8 ------------------------", proposed)
                self.assertIn("diff --git a/change b/change", proposed)
                # Compare the raw saved message and tree with the corrected
                # explanation and the same staged content.
                self.commit("Subject\n\nWhy: Explain the change.", editor=True, options=("-v",))

    def test_intent_to_add_is_absent_from_the_proposed_tree(self):
        self.connect()
        self.git("rm", "--cached", "--", TEMPLATE)
        self.git("add", "--intent-to-add", "--", TEMPLATE)
        self.assertTrue(self.git("ls-files", "--stage", "--", TEMPLATE))
        tree = self.git("write-tree").strip().decode()
        self.assertEqual(self.git("ls-tree", tree, "--", TEMPLATE), b"")
        self.assertEqual(git_docs.check_setup(self.root), [])
        self.assertIn(TEMPLATE, self.commit(refuse=True, events=("pre-commit",)))
        self.git("add", "--", TEMPLATE)
        self.commit()

    def test_method_version_and_root_are_checked_independently_of_digest(self):
        self.connect()
        with chdir(self.root):
            self.assertEqual(git_docs.check_setup(Path(".")), [])
            self.assertEqual(git_docs.check_setup(Path("."), staged=True), [])
        method = self.write(METHOD, SELECTION.replace("version = 1", "version = 2"))
        self.git("add", METHOD)
        self.profile["method_sha256"] = sha(method.read_bytes())
        self.save_profile()
        self.assertIn("unsupported method", " ".join(git_docs.check_setup(self.root)))
        self.assertIn("unsupported method", self.commit(refuse=True, events=("pre-commit",)))

    def test_missing_setup_and_recovery(self):
        self.connect()
        self.commit()
        self.write("extra", "an edit to commit\n")
        self.git("add", "extra")
        self.git("rm", "--cached", "--", TEMPLATE)
        self.assertEqual(git_docs.check_setup(self.root), [])
        self.assertIn(TEMPLATE, self.commit(refuse=True, events=("pre-commit",)))
        self.git("add", "--", TEMPLATE)
        for event in EVENTS:
            with self.subTest(event=event):
                hook = self.git_path("hooks/" + event)
                hook.unlink()
                remaining = tuple(e for e in EVENTS if e != event)
                self.assertIn(event, self.commit(refuse=True, events=remaining))
                self.connect(event)
        previous = (self.root / METHOD).read_bytes()
        method = self.write(METHOD, SELECTION.replace('"one"', '"two"'))
        self.assertTrue(git_docs.check_setup(self.root))
        self.assertEqual(git_docs.check_setup(self.root, staged=True), [])
        self.git("add", METHOD)
        method.write_bytes(previous)
        self.assertEqual(git_docs.check_setup(self.root), [])
        self.assertIn(METHOD, self.commit(refuse=True, events=("pre-commit",)))
        self.profile["method_sha256"] = sha(self.git("show", ":" + METHOD))
        self.profile["documents"][0]["headings"] = ["Usage"]
        self.save_profile()
        self.assertIn("Usage", self.commit(refuse=True, events=("pre-commit",)))
        self.write(DOCUMENT, "# Project\n\n## Usage\n")
        self.git("add", DOCUMENT)
        self.commit()
        self.assertEqual(method.read_bytes(), previous)

    def test_skipped_hooks_leave_a_real_violation(self):
        self.connect()
        self.write(DOCUMENT, BAD)
        self.git("add", DOCUMENT)
        self.assertEqual(git_docs.check_setup(self.root, staged=True), [])
        self.assertIn("Installation", self.commit(refuse=True, events=("pre-commit",)))
        log = self.commit("No section", events=(), options=("--no-verify",))
        self.assertNotIn("graphvon", log)
        self.assertEqual(self.git("show", "HEAD:" + DOCUMENT), BAD.encode())
        self.assertEqual(git_docs.check_setup(self.root), [])

    def test_setup_tracks_effective_hook_path_content_and_execution_mode(self):
        self.connect()
        hook = self.git_path("hooks/pre-commit")
        hook.chmod(0o644)
        self.assertIn("executable", " ".join(git_docs.check_setup(self.root)))
        hook.chmod(0o755)
        original = hook.read_bytes()
        hook.write_bytes(original + b"# Changed locally.\n")
        self.assertIn("changed", " ".join(git_docs.check_setup(self.root)))
        hook.write_bytes(original)
        self.assertEqual(git_docs.check_setup(self.root), [])
        self.git("config", "--local", "core.hooksPath", "other hooks")
        problems = git_docs.check_setup(self.root)
        for event in EVENTS:
            self.assertTrue(any(event in item and "core.hooksPath" in item for item in problems))
        self.assertEqual(hook.read_bytes(), original)
        self.assertFalse((self.root / "other hooks").exists())

    def test_only_selected_rules_apply(self):
        self.connect()
        self.profile["documents"] = []
        self.profile["message"]["required_sections"] = []
        self.profile["templates"] = {}
        self.profile["bookkeeping"] = {"revision": "two"}
        self.save_profile()
        self.git("rm", "--cached", DOCUMENT, TEMPLATE)
        self.assertEqual(git_docs.read_profile(self.root), self.profile)
        self.commit("Start with the method")

    def test_projected_profile_and_reader_use_the_same_heading_rules(self):
        self.connect()
        self.profile_path.unlink()
        with patch.object(git_docs, "_git", side_effect=AssertionError("unexpected Git inspection")):
            git_docs.validate_profile(self.profile, self.root)
        self.assertFalse(self.profile_path.exists())
        self.save_profile()
        self.assertEqual(git_docs.read_profile(self.root), self.profile)
        self.profile["documents"][0]["headings"].append("API_KEY")
        with self.assertRaisesRegex(ValueError, r"documents\[0\]\.headings\[1\]") as projected:
            git_docs.validate_profile(self.profile, self.root)
        self.save_profile()
        with self.assertRaises(ValueError) as installed:
            git_docs.read_profile(self.root)
        self.assertEqual(str(installed.exception), str(projected.exception))
        self.assertIn("plain", str(installed.exception))
        self.assertNotIn(str(self.root), str(installed.exception))

    def test_examples_do_not_supply_real_headings(self):
        self.connect()
        self.write(DOCUMENT, "# Guide\n<!--\n## Installation\n-->\n~~~md\n## Installation\n~~~\n")
        self.git("add", DOCUMENT)
        self.assertIn("Installation", self.commit(refuse=True, events=("pre-commit",)))
        self.profile["documents"][0]["action"] = "warn"
        self.save_profile()
        log = self.commit()
        self.assertIn("warning", log)
        self.assertNotIn("pre-commit: passed", log)

    def test_setup_keeps_working_and_staged_template_types_separate(self):
        self.connect()
        template = self.root / TEMPLATE
        template.unlink()
        template.symlink_to(self.root / DOCUMENT)
        self.assertIn(TEMPLATE, " ".join(git_docs.check_setup(self.root)))
        self.assertEqual(git_docs.check_setup(self.root, staged=True), [])
        self.git("add", "--", TEMPLATE)
        template.unlink()
        self.write(TEMPLATE, "# Back in the working tree\n")
        self.assertEqual(git_docs.check_setup(self.root), [])
        self.assertIn(TEMPLATE, " ".join(git_docs.check_setup(self.root, staged=True)))

    def test_required_template_text_is_checked_in_each_tree_and_can_be_repaired(self):
        self.connect()
        template = self.root / TEMPLATE
        for data in (b"", " \t\n\u2003".encode(), b"guide\xff", b"guide\0text",
                     b"\x01\x02\x03", b"guide\x02", "\u200b".encode()):
            with self.subTest(data=data):
                template.write_bytes(data)
                self.assertIn(f"Required template guide ({TEMPLATE})", " ".join(git_docs.check_setup(self.root)))
                self.assertEqual(git_docs.check_setup(self.root, staged=True), [])
                self.git("add", "--", TEMPLATE)
                template.write_bytes(b"x")
                self.assertEqual(git_docs.check_setup(self.root), [])
                self.assertIn(TEMPLATE, " ".join(git_docs.check_setup(self.root, staged=True)))
                self.assertIn(TEMPLATE, self.commit(refuse=True, events=("pre-commit",)))
                self.git("add", "--", TEMPLATE)
        template.write_bytes(b"")
        self.commit()
        self.assertEqual(self.git("show", "HEAD:" + TEMPLATE), b"x")
        self.assertEqual(template.read_bytes(), b"")
        for content in ("文", "\tRésumé\r\n"):
            with self.subTest(content=content):
                template.write_bytes(content.encode())
                self.assertEqual(git_docs.check_setup(self.root), [])
                self.git("add", "--", TEMPLATE)
                self.assertEqual(git_docs.check_setup(self.root, staged=True), [])

    def test_malformed_or_misbound_profiles_are_not_complete(self):
        self.connect()
        for changes in (
            {"version": True}, {"version": 2}, {"root": str(self.scratch)},
            {"method_sha256": "old"}, {"method": "../other"},
            {"templates": {"guide": "/outside"}}, {"handlers": {}},
            {"documents": [{"path": DOCUMENT, "headings": "Installation"}]},
            {"message": {"subject_required": 1, "required_sections": []}},
            {"message": {"subject_required": True, "required_sections": [], "action": "ignore"}},
        ):
            with self.subTest(changes=changes):
                self.profile_path.write_text(json.dumps({**self.profile, **changes}))
                with self.assertRaises(ValueError):
                    git_docs.read_profile(self.root)
                self.assertTrue(git_docs.check_setup(self.root))
        duplicate = '{"root":"other",' + json.dumps(self.profile)[1:]
        self.profile_path.write_text(duplicate)
        with self.assertRaises(ValueError):
            git_docs.read_profile(self.root)
        self.profile_path.unlink()
        self.assertIn("profile", " ".join(git_docs.check_setup(self.root)))


class ActionTests(unittest.TestCase):
    """Project decisions on real local Git material; no hosting or client trust."""

    git = GitDocsTests.git
    git_path = GitDocsTests.git_path
    write = GitDocsTests.write
    save_profile = GitDocsTests.save_profile
    connect = GitDocsTests.connect
    commit = GitDocsTests.commit

    def setUp(self):
        GitDocsTests.setUp(self)
        self.connect()
        source = self.write("requirements.md", "The project requires current authorization.\n")
        self.git("add", "--", "requirements.md")
        self.profile["sources"] = {"handbook": {
            "path": "requirements.md", "sha256": sha(source.read_bytes()), "revision": "one",
        }}
        self.profile["pre_action"] = {}
        self.save_profile()

    def select(self, action):
        approval = self.scratch / (action + "-approval.json")
        authority = self.scratch / (action + "-authority.json")
        authority.write_text(json.dumps({"version": 1, "approval": str(approval)}))
        self.profile["pre_action"][action] = {
            "scope": "project", "operation": "commit", "authority": str(authority),
            "authority_sha256": sha(authority.read_bytes()),
        }
        self.save_profile()
        return approval

    def approve(self, action, subject):
        method = parse_method((self.root / METHOD).read_text())
        mechanisms = {"Git documentation checks": "1"}
        facts = Facts({"handbook": "one"}, mechanisms, {"instructions": subject}, {})
        basis = resolve(method, "project", facts).results["instructions"].basis
        evidence = Evidence(basis, "pass", "Project decision owner", "Observed the current action", "Local fixture")
        approval = self.scratch / (action + "-approval.json")
        approval.write_text(json.dumps({
            "version": 1, "decision": "admit", "subject": subject, "mechanisms": mechanisms,
            "evidence": {"instructions": asdict(evidence)},
        }))
        return approval

    def status(self, action, subject):
        result = git_docs.check_action(self.root, action, subject)
        self.assertNotIn(str(self.scratch), json.dumps(result))
        return result["status"]

    def claim_profile(self):
        """Publish the fixture through the recovery writer, including its instance evidence."""
        value = adoption_state.File(self.profile_path.read_bytes(), 0o600)
        self.profile_path.unlink()
        self.profile_path.parent.chmod(0o700)
        self.profile_path.parent.parent.chmod(0o700)
        journal = adoption_state.Journal(self.root, self.git_path(""))
        entry = adoption_state.Entry(
            "graphvon/adoption/profile.json", "graphvon", "manifest.json",
            "0.3.0", "1" * 40, "a" * 64, "b" * 64, {}, None, value.identity(), value.identity(),
        )
        journal.install("profile", self.profile_path, entry, value, lambda: None)
        return journal

    def interrupted_pair(self):
        files = {event: adoption_state.read(self.git_path("hooks/" + event)) for event in EVENTS}
        for event in EVENTS:
            self.git_path("hooks/" + event).unlink()
        journal = self.claim_profile()
        profile = journal.entries["profile"]
        entries = {event: adoption_state.Entry(
            "hooks/" + event, "graphvon", "integrations/git/" + event,
            profile.version, profile.revision, profile.release, sha(event.encode()),
            {"profile": adoption_state.content_digest([profile.choice, profile.installed])},
            None, value.identity(), value.identity(),
        ) for event, value in files.items()}
        journal.begin_pair(entries, removing=False)
        journal.install("pre-commit", self.git_path("hooks/pre-commit"), entries["pre-commit"],
                        files["pre-commit"], lambda: None)
        self.assertTrue(adoption_state.pending_git_transition(self.root, "pre-commit"))
        return journal, entries, files

    def test_current_mandatory_message_holds_the_interrupted_pair_and_recovers(self):
        self.select("commit-msg")
        message = self.scratch / "message"
        message.write_text(MESSAGE + "\n")
        self.approve("commit-msg", git_docs.git_subject(self.root, "commit-msg", message))
        journal, entries, files = self.interrupted_pair()
        before = self.profile_path.read_bytes()
        self.assertIn("critical Git check", self.commit(refuse=True, events=("pre-commit",)))
        journal.install("commit-msg", self.git_path("hooks/commit-msg"), entries["commit-msg"],
                        files["commit-msg"], lambda: None)
        journal.finish_pair(removing=False)
        self.commit()
        self.assertEqual(self.profile_path.read_bytes(), before)

    def test_current_nonmandatory_interrupted_pair_preserves_legacy_inactivity(self):
        journal, entries, files = self.interrupted_pair()
        self.assertIn("inactive during an incomplete transition", self.commit(events=("pre-commit",)))
        journal.install("commit-msg", self.git_path("hooks/commit-msg"), entries["commit-msg"],
                        files["commit-msg"], lambda: None)
        journal.finish_pair(removing=False)
        self.write(DOCUMENT, GOOD + "\nAnother installation example.\n")
        self.git("add", DOCUMENT)
        self.commit()

    def test_current_profile_claim_precedes_active_and_inactive_action_decisions(self):
        subjects = {}
        for action in git_docs.ACTION_EVENTS:
            self.select(action)
            subjects[action] = git_docs.action_subject(self.root, action, "current fixture action")
            self.approve(action, subjects[action])
        journal = self.claim_profile()
        record = journal.path.read_bytes()
        self.assertEqual(git_docs.read_action_profile(self.root), self.profile)
        for action, subject in subjects.items():
            self.assertEqual(self.status(action, subject), "checked")
        selected = deepcopy(self.profile)
        for changed in ({**selected, "pre_action": {}},
                        {**selected, "documents": []}, selected):
            self.profile_path.write_text(json.dumps(changed, indent=2))
            with self.assertRaisesRegex(ValueError, "profile ownership"):
                git_docs.read_action_profile(self.root)
            for action, subject in subjects.items():
                with self.subTest(action=action, selected=bool(changed["pre_action"])):
                    self.assertEqual(self.status(action, subject), "held")
            self.commit(refuse=True, events=("pre-commit",))
        self.assertEqual(journal.path.read_bytes(), record)

    def test_current_profile_reader_preserves_unclaimed_and_withdrawn_choices(self):
        self.assertEqual(git_docs.read_action_profile(self.root), self.profile)
        with patch.dict(sys.modules, {"graphvon.adoption_state": None}):
            self.assertEqual(git_docs.read_action_profile(self.root), self.profile)
        subject = git_docs.action_subject(self.root, "send", "sample")
        self.assertEqual(self.status("send", subject), "inactive")
        journal = self.claim_profile()
        with patch.dict(sys.modules, {"graphvon.adoption_state": None}), self.assertRaises(ValueError):
            git_docs.read_action_profile(self.root)
        self.assertEqual(self.status("send", subject), "inactive")
        journal.remove("profile", self.profile_path, lambda: None)
        self.assertIsNone(git_docs.read_action_profile(self.root))
        self.assertEqual(self.status("send", subject), "inactive")
        self.save_profile()
        self.assertEqual(git_docs.read_action_profile(self.root), self.profile)

    def test_current_reader_holds_a_pending_claim_but_not_an_unrelated_transition(self):
        journal = self.claim_profile()
        journal.release_change = {"pending": "fixture transition"}
        journal.save()
        with self.assertRaisesRegex(ValueError, "profile ownership"):
            git_docs.read_action_profile(self.root)
        journal.release_change = None
        journal.save()
        self.assertEqual(git_docs.read_action_profile(self.root), self.profile)
        journal.remove("profile", self.profile_path, lambda: None)
        self.save_profile()
        value = adoption_state.read(self.root / METHOD).identity()
        journal.entries["method"] = adoption_state.Entry(
            METHOD, "project", "docs/method/base.toml", "0.3.0", "1" * 40,
            "a" * 64, "b" * 64, {}, value, value, value, observed=value, phase="installed",
        )
        journal.release_change = {"pending": "unrelated fixture transition"}
        journal.save()
        before = journal.path.read_bytes()
        self.assertEqual(git_docs.read_action_profile(self.root), self.profile)
        subject = git_docs.action_subject(self.root, "send", "unselected")
        self.assertEqual(self.status("send", subject), "inactive")
        self.assertEqual(journal.path.read_bytes(), before)

    def test_current_profile_reader_requires_the_recorded_owner(self):
        journal = self.claim_profile()
        data = json.loads(journal.path.read_bytes())
        del data["sha256"]
        claim = data["items"]["profile"]
        claim["owner"] = "project"
        claim["prior"] = claim["installed"]
        data["sha256"] = adoption_state.content_digest(data)
        journal.path.write_text(json.dumps(data))
        before = journal.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "profile ownership"):
            git_docs.read_action_profile(self.root)
        self.assertEqual(journal.path.read_bytes(), before)

    def test_current_profile_reader_preserves_exact_historical_record_without_writing(self):
        journal = self.claim_profile()
        data = json.loads(journal.path.read_bytes())
        del data["sha256"]
        data["version"] = 1
        for item in data["items"].values():
            for name in ("prior_stamp", "prepared", "published"):
                del item[name]
        data["sha256"] = adoption_state.content_digest(data)
        journal.path.write_text(json.dumps(data))
        before = journal.path.read_bytes()
        self.assertEqual(git_docs.read_action_profile(self.root), self.profile)
        self.profile_path.write_text(json.dumps({**self.profile, "documents": []}))
        with self.assertRaises(ValueError):
            git_docs.read_action_profile(self.root)
        self.assertEqual(journal.path.read_bytes(), before)

    def test_refresh_does_not_reinstall_and_missing_or_withdrawn_authority_holds(self):
        first = git_docs.action_subject(self.root, "edit", "first patch")
        second = git_docs.action_subject(self.root, "edit", "second patch")
        self.assertEqual(self.status("edit", first), "inactive")
        approval = self.select("edit")
        before = self.profile_path.read_bytes()
        self.assertEqual(self.status("edit", first), "held")
        self.approve("edit", first)
        self.assertEqual(self.status("edit", first), "checked")
        self.assertEqual(self.status("edit", second), "held")
        self.approve("edit", second)
        self.assertEqual(self.status("edit", second), "checked")
        value = json.loads(approval.read_text())
        approval.write_text(json.dumps(value | {"decision": "withdrawn"}))
        self.assertEqual(self.status("edit", second), "held")
        approval.unlink()
        self.assertEqual(self.status("edit", second), "held")
        self.approve("edit", second)
        self.assertEqual(self.status("edit", second), "checked")
        self.assertEqual(self.profile_path.read_bytes(), before)

    def test_current_sources_and_missing_material_hold_a_fresh_approval(self):
        self.select("pre-commit")
        subject = git_docs.git_subject(self.root, "pre-commit")
        self.approve("pre-commit", subject)
        original = (self.root / "requirements.md").read_bytes()
        for replacement in (b"Changed requirement\n", None):
            with self.subTest(replacement=replacement):
                if replacement is None:
                    (self.root / "requirements.md").unlink()
                else:
                    (self.root / "requirements.md").write_bytes(replacement)
                self.assertEqual(self.status("pre-commit", subject), "held")
                (self.root / "requirements.md").write_bytes(original)
                self.assertEqual(self.status("pre-commit", subject), "checked")
        template = (self.root / TEMPLATE).read_bytes()
        (self.root / TEMPLATE).unlink()
        self.assertEqual(self.status("pre-commit", subject), "held")
        (self.root / TEMPLATE).write_bytes(template)
        self.git("rm", "--cached", "--", "requirements.md")
        current = git_docs.git_subject(self.root, "pre-commit")
        self.approve("pre-commit", current)
        self.assertEqual(self.status("pre-commit", current), "held")
        self.git("add", "--", "requirements.md")
        self.approve("pre-commit", subject)
        self.assertEqual(self.status("pre-commit", subject), "checked")

    def test_native_commit_and_message_hold_before_effect_then_retry(self):
        pre_commit = self.select("pre-commit")
        self.select("commit-msg")
        subject = git_docs.git_subject(self.root, "pre-commit")
        self.approve("pre-commit", subject)
        admitted = pre_commit.read_bytes()
        pre_commit.unlink()
        self.commit(refuse=True, events=("pre-commit",))
        pre_commit.write_bytes(admitted)
        self.commit(refuse=True)
        message = self.scratch / "proposed-message"
        message.write_text(MESSAGE + "\n")
        self.approve("commit-msg", git_docs.git_subject(self.root, "commit-msg", message))
        self.commit(message=MESSAGE + " changed", refuse=True)
        template = (self.root / TEMPLATE).read_bytes()
        (self.root / TEMPLATE).unlink()
        self.commit(refuse=True, events=("pre-commit",))
        (self.root / TEMPLATE).write_bytes(template)
        before = self.profile_path.read_bytes()
        self.commit()
        self.assertEqual(self.profile_path.read_bytes(), before)

    def test_native_patch_response_holds_before_edit_and_allows_current_retry(self):
        from graphvon import ai_docs

        self.write("sample.txt", "before\n")
        command = "*** Begin Patch\n*** Update File: sample.txt\n@@\n-before\n+after\n*** End Patch\n"
        event = {"hook_event_name": "PreToolUse", "tool_name": "apply_patch", "cwd": str(self.root),
                 "tool_input": {"command": command}}
        approval = self.select("edit")

        def invoke():
            out = StringIO()
            with patch("sys.stdin", StringIO(json.dumps(event))), redirect_stdout(out):
                self.assertEqual(ai_docs.main(), 0)
            self.assertEqual((self.root / "sample.txt").read_text(), "before\n")
            return json.loads(out.getvalue())

        self.assertEqual(invoke()["hookSpecificOutput"]["permissionDecision"], "deny")
        subject = hook.patch_subject(self.root, self.root, command)
        self.approve("edit", subject)
        self.assertEqual(invoke(), {})
        self.assertEqual(hook.check_edit(self.root, self.root, command)["status"], "checked")
        approval.write_text(approval.read_text().replace('"admit"', '"withdrawn"'))
        self.assertEqual(invoke()["hookSpecificOutput"]["permissionDecision"], "deny")
        self.approve("edit", subject)
        template = (self.root / TEMPLATE).read_bytes()
        (self.root / TEMPLATE).unlink()
        self.assertEqual(invoke()["hookSpecificOutput"]["permissionDecision"], "deny")
        (self.root / TEMPLATE).write_bytes(template)
        self.assertEqual(invoke(), {})
        deletion = "*** Begin Patch\n*** Delete File: requirements.md\n*** End Patch\n"
        self.approve("edit", hook.patch_subject(self.root, self.root, deletion))
        self.assertEqual(hook.check_edit(self.root, self.root, deletion)["status"], "held")

    def test_current_edit_authority_allows_only_the_exact_indexed_template_repair(self):
        self.select("edit")
        self.claim_profile()
        profile = self.profile_path.read_bytes()
        template = self.root / TEMPLATE
        original = template.read_bytes()
        template.unlink()
        command = f"*** Begin Patch\n*** Add File: {TEMPLATE}\n+# Guide\n*** End Patch\n"
        subject = hook.patch_subject(self.root, self.root, command)

        def invoke(patch_text):
            event = {"hook_event_name": "PreToolUse", "tool_name": "apply_patch", "cwd": str(self.root),
                     "tool_input": {"command": patch_text}}
            result = subprocess.run([str(self.python), "-I", "-B", "-m", "graphvon.ai_docs"],
                                    input=json.dumps(event), capture_output=True, text=True, check=True, timeout=10)
            self.assertFalse(template.exists())
            return json.loads(result.stdout)

        self.assertEqual(invoke(command)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.approve("edit", subject)
        # A subject alone supplies neither the native patch nor a repair proof.
        self.assertEqual(self.status("edit", subject), "held")
        self.assertEqual(invoke(command), {})
        self.assertEqual(hook.check_edit(self.root, self.root, command)["status"], "checked")
        self.write("sample.txt", "before\n")
        combined = command.replace("*** End Patch\n", "*** Update File: sample.txt\n@@\n-before\n+after\n*** End Patch\n")
        self.approve("edit", hook.patch_subject(self.root, self.root, combined))
        self.assertEqual(invoke(combined)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual((self.root / "sample.txt").read_text(), "before\n")
        # Renew the approval for the single repair; no installation rewrite.
        self.approve("edit", subject)
        self.assertEqual(invoke(command), {})
        template.write_bytes(original)
        ordinary = "*** Begin Patch\n*** Update File: sample.txt\n@@\n-before\n+after\n*** End Patch\n"
        self.approve("edit", hook.patch_subject(self.root, self.root, ordinary))
        self.assertEqual(hook.check_edit(self.root, self.root, ordinary)["status"], "checked")
        self.assertEqual(self.profile_path.read_bytes(), profile)

    def test_current_template_repair_preserves_the_other_prerequisites(self):
        self.select("edit")
        template = self.root / TEMPLATE
        template.write_text(" \n")
        command = f"*** Begin Patch\n*** Update File: {TEMPLATE}\n@@\n- \n+# Guide\n*** End Patch\n"
        subject = hook.patch_subject(self.root, self.root, command)
        approval = self.approve("edit", subject)

        def status():
            return hook.check_edit(self.root, self.root, command)["status"]

        self.assertEqual(status(), "checked")
        original = (self.root / METHOD).read_bytes()
        (self.root / METHOD).write_bytes(original + b"\n# changed staged method\n")
        self.git("add", METHOD)
        (self.root / METHOD).write_bytes(original)
        self.assertEqual(status(), "held")
        self.git("add", METHOD)
        source = (self.root / "requirements.md").read_bytes()
        (self.root / "requirements.md").unlink()
        self.assertEqual(status(), "held")
        (self.root / "requirements.md").write_bytes(source)
        handler = self.git_path("hooks/commit-msg")
        handler.chmod(0o644)
        self.assertEqual(status(), "held")
        handler.chmod(0o755)
        approval.unlink()
        self.assertEqual(status(), "held")
        self.approve("edit", subject)
        self.assertEqual(status(), "checked")
        self.assertEqual(template.read_text(), " \n")

    def test_installed_local_push_holds_before_receipt_and_retries(self):
        self.commit()
        remote = self.scratch / "recipient.git"
        subprocess.run(["git", "init", "--bare", "-q", "--template=", str(remote)], check=True)
        policy = {"version": 1, "checkout": str(self.root), "destinations": "all", "owner": "Project lead",
                  "authority": [{"locator": "Project decision", "description": "Fixture only"}],
                  "protected_literals": []}
        policy_file = self.scratch / "push-policy.json"
        policy_file.write_text(json.dumps(policy))
        installed = push_installation.lifecycle("install", {
            "version": 1, "checkout": str(self.root), "policy": str(policy_file), "intent": "create",
        })
        self.assertEqual(installed["status"], "active")
        self.select("send")
        self.claim_profile()
        head = self.git("rev-parse", "HEAD").strip()
        ref = self.git("symbolic-ref", "HEAD").strip()
        stream = ref + b" " + head + b" refs/heads/delivery " + b"0" * len(head) + b"\n"
        subject = push_check.push_subject(self.root, policy, stream)

        def send(allowed):
            environment = {**self.env, "PYTHONPATH": str(Path(git_docs.__file__).absolute().parents[1])}
            result = subprocess.run(["git", "push", str(remote), os.fsdecode(ref) + ":refs/heads/delivery"],
                                    cwd=self.root, env=environment, capture_output=True, text=True)
            self.assertEqual(result.returncode == 0, allowed, result.stderr + result.stdout)
            received = subprocess.check_output(["git", "--git-dir", str(remote), "for-each-ref", "--format=%(objectname)"])
            self.assertEqual(received.strip(), head if allowed else b"")

        send(False)
        self.approve("send", subject)
        source = (self.root / "requirements.md").read_bytes()
        (self.root / "requirements.md").write_text("Stale source\n")
        send(False)
        (self.root / "requirements.md").write_bytes(source)
        template = (self.root / TEMPLATE).read_bytes()
        (self.root / TEMPLATE).unlink()
        send(False)
        (self.root / TEMPLATE).write_bytes(template)
        send(True)
        # The same approved stream sent to another disposable recipient must
        # not become inactive when an edited profile silently drops send.
        remote = self.scratch / "second-recipient.git"
        subprocess.run(["git", "init", "--bare", "-q", "--template=", str(remote)], check=True)
        del self.profile["pre_action"]["send"]
        self.save_profile()
        send(False)

    def test_integration_is_explicit_and_completion_is_optional(self):
        self.select("integrate")
        subject = git_docs.git_subject(self.root, "integrate")

        def invoke(expected):
            output = StringIO()
            with chdir(self.root), redirect_stdout(output):
                self.assertEqual(git_docs.main(["integrate"]), expected)
            return json.loads(output.getvalue())

        self.assertEqual(invoke(1)["status"], "held")
        self.approve("integrate", subject)
        self.assertEqual(invoke(0)["status"], "checked")
        selection = {"submission": str(self.scratch / "completion.json"),
                     "inventory": str(self.scratch / "inventory.json"), "inventory_sha256": "a" * 64}
        self.profile["pre_action"]["integrate"]["completion"] = selection
        self.save_profile()
        # The completion owner's implementation has a separate integration check.
        with patch("graphvon.evidence_check.completion_decision", create=True,
                   return_value={"decision": "hold", "status": "pending", "report": {}}) as completion:
            self.assertEqual(invoke(1)["status"], "held")
            completion.assert_called_once_with(selection["submission"], selection["inventory"],
                                               selection["inventory_sha256"], cwd=self.root)
            completion.return_value = {"decision": "allow", "status": "complete", "report": {}}
            self.assertEqual(invoke(0)["status"], "checked")
            self.assertEqual(completion.call_count, 2)

            def withdraw(*args, **kwargs):
                (self.scratch / "integrate-approval.json").unlink()
                return {"decision": "allow", "status": "complete", "report": {}}
            completion.side_effect = withdraw
            self.assertEqual(invoke(1)["status"], "held")
        self.approve("integrate", subject)
        del self.profile["pre_action"]["integrate"]["completion"]
        self.save_profile()
        self.assertEqual(invoke(0)["status"], "checked")

    def test_current_linked_send_requires_its_own_exact_policy_and_subject(self):
        self.commit()
        original_root = self.root
        original_profile = self.profile_path.read_bytes()
        linked = self.scratch / "selected-linked"
        self.git("worktree", "add", "-q", "-b", "send-linked", str(linked), "HEAD")
        with patch.object(self, "root", linked):
            profile_path = self.git_path("graphvon/adoption/profile.json")
            profile_path.parent.mkdir(parents=True)
            with patch.object(self, "profile_path", profile_path), \
                    patch.object(self, "profile", deepcopy(self.profile) | {"root": str(linked)}):
                self.select("send")
                head = self.git("rev-parse", "HEAD").strip()
                stream = b"refs/heads/send-linked " + head + b" refs/heads/delivery " + b"0" * len(head) + b"\n"
                policy = {"version": 1, "checkout": str(linked), "destinations": "all", "owner": "Linked project lead",
                          "authority": [{"locator": "Linked project decision", "description": "Fixture only"}],
                          "protected_literals": []}
                subject = push_check.push_subject(linked, policy, stream)
                with self.assertRaises(Refusal):
                    push_check.check_push(linked, policy, stream)
                self.approve("send", push_check.push_subject(original_root, policy, stream))
                with self.assertRaises(Refusal):
                    push_check.check_push(linked, policy, stream)
                self.approve("send", subject)
                self.assertEqual(git_docs.check_action(linked, "send", subject)["status"], "checked")
                self.assertEqual(push_check.check_push(linked, policy, stream), {
                    "status": "checked", "invocation": "standalone", "installation_verified": False,
                })
                with self.assertRaises(Refusal):
                    push_check.check_push(linked, policy | {"checkout": str(original_root)}, stream)
                with self.assertRaises(Refusal):
                    push_check.check_push(linked, policy, stream.replace(b"refs/heads/delivery", b"refs/heads/other"))
        self.assertEqual(self.profile_path.read_bytes(), original_profile)

    def test_native_merge_refuses_before_commit_and_accepts_a_current_retry(self):
        self.commit()
        base = os.fsdecode(self.git("symbolic-ref", "--short", "HEAD")).strip()
        self.git("checkout", "-q", "-b", "incoming")
        self.write("incoming.txt", "Incoming result\n")
        self.git("add", "incoming.txt")
        self.commit()
        incoming = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "-q", base)
        self.write("local.txt", "Local result\n")
        self.git("add", "local.txt")
        self.commit()
        before = self.git("rev-parse", "HEAD").strip()
        self.select("integrate")
        observed = self.scratch / "integration-subject"
        script = (
            "from pathlib import Path; from graphvon.git_docs import git_subject, main; "
            f"Path({str(observed)!r}).write_text(git_subject(Path.cwd(), 'integrate')); "
            "raise SystemExit(main(['integrate']))"
        )
        launcher = self.write(self.git_path("hooks/pre-merge-commit"),
                              "#!/bin/sh\nexec " + shlex.join([str(self.python), "-I", "-B", "-c", script]) + "\n")
        launcher.chmod(0o755)

        def merge(allowed):
            result = subprocess.run(["git", "merge", "--no-ff", "-m", MESSAGE, "incoming"],
                                    cwd=self.root, capture_output=True, text=True)
            self.assertEqual(result.returncode == 0, allowed, result.stderr + result.stdout)
            self.assertIn('"status": "checked"' if allowed else '"status": "held"', result.stdout + result.stderr)
            if not allowed:
                self.assertEqual(self.git("rev-parse", "HEAD").strip(), before)
                self.git("merge", "--abort")

        merge(False)
        self.approve("integrate", observed.read_text())
        source = (self.root / "requirements.md").read_bytes()
        (self.root / "requirements.md").write_text("Changed governing source\n")
        merge(False)
        (self.root / "requirements.md").write_bytes(source)
        template = (self.root / TEMPLATE).read_bytes()
        (self.root / TEMPLATE).unlink()
        merge(False)
        (self.root / TEMPLATE).write_bytes(template)
        merge(True)
        parents = self.git("rev-list", "--parents", "-n", "1", "HEAD").split()[1:]
        self.assertEqual(parents, [before, incoming])

    def test_local_alternative_and_unselected_actions_preserve_v1_choices(self):
        self.select("edit")
        source = SELECTION.replace('[practices.local]', '[practices.project_choice]').replace(
            'mechanism = "Git documentation checks"', 'mechanism = "Local reviewed check"').replace(
            'version = "1"', 'version = "7"')
        (self.root / METHOD).write_text(source)
        self.profile["method_sha256"] = sha(source.encode())
        self.save_profile()
        self.assertEqual(self.status("send", "unused"), "inactive")
        subject = git_docs.action_subject(self.root, "edit", "local choice")
        facts = Facts({"handbook": "one"}, {"Local reviewed check": "7"}, {"instructions": subject}, {})
        basis = resolve(parse_method(source), "project", facts).results["instructions"].basis
        (self.scratch / "edit-approval.json").write_text(json.dumps({
            "version": 1, "decision": "admit", "subject": subject, "mechanisms": dict(facts.mechanisms),
            "evidence": {"instructions": asdict(Evidence(basis, "pass", "Project owner", "Local check", "Fixture"))},
        }))
        self.assertEqual(self.status("edit", subject), "checked")

    def test_invalid_selections_and_editable_authority_are_held(self):
        self.select("edit")
        binding = self.profile["pre_action"]["edit"]
        for selection in (None, {"unknown": binding}, {"edit": binding | {"scope": "*"}},
                          {"edit": binding | {"authority": "relative"}},
                          {"edit": binding | {"completion": {}}}):
            with self.subTest(selection=selection), self.assertRaises(Refusal):
                git_docs.validate_pre_action(selection)
        git_docs.validate_pre_action(self.profile["pre_action"])
        subject = git_docs.action_subject(self.root, "edit", "sample")
        self.approve("edit", subject)
        private = Path(binding["authority"])
        editable = self.write("authority.json", private.read_text())
        binding["authority"] = str(editable)
        self.save_profile()
        self.assertEqual(self.status("edit", subject), "held")

    def test_unrelated_source_does_not_block_an_authorized_edit(self):
        self.select("edit")
        source = self.write("another-policy.md", "Another operation owns this source.\n")
        self.profile["sources"]["other"] = {
            "path": "another-policy.md", "revision": "9", "sha256": sha(source.read_bytes()),
        }
        self.save_profile()
        command = "*** Begin Patch\n*** Delete File: another-policy.md\n*** End Patch\n"
        self.approve("edit", hook.patch_subject(self.root, self.root, command))
        self.assertEqual(hook.check_edit(self.root, self.root, command)["status"], "checked")

    def test_retained_profile_claim_cannot_become_inactive_when_material_is_lost(self):
        self.select("edit")
        subject = git_docs.action_subject(self.root, "edit", "sample")
        self.approve("edit", subject)
        journal = self.claim_profile()
        before = journal.path.read_bytes()
        self.assertEqual(self.status("edit", subject), "checked")
        self.profile_path.unlink()
        self.assertEqual(self.status("edit", subject), "held")
        self.assertEqual(journal.path.read_bytes(), before)
