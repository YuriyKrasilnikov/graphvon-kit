"""Exercise the direct archive with an offline uv build and controlled components.

Run with the chosen Python and -I -B. The uv cache must contain the build backend.
These checks do not install a package or qualify the real companion components.
"""

from contextlib import redirect_stderr, redirect_stdout
from copy import copy
from email.parser import BytesParser
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import tomllib
import unittest
from unittest.mock import patch
from urllib.parse import unquote, urlsplit
import warnings
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = Path(os.environ.get("GRAPHVON_TEST_SOURCE_ROOT", str(ROOT))).resolve()
spec = importlib.util.spec_from_file_location("release_build", ROOT / "release/build.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

HOOKS = {"integrations/git/pre-commit", "integrations/git/commit-msg"}
DATA = HOOKS | {
    "README.md", "release/README.md", "LICENSE", "src/graphvon/LICENSE",
    "docs/method/README.md", "docs/method/base.toml", "docs/method/NOTICE",
    ".agents/skills/graphvon-adopt/SKILL.md",
    ".agents/skills/graphvon-documentation/SKILL.md",
    "templates/README.md", "templates/task.md", "templates/decision.md",
    "templates/guide.md", "templates/commit.txt", "templates/release.md",
    "templates/site.md", "templates/issue.md", "templates/draft.md",
    "integrations/codex/hooks.json",
}
NOTICES = [
    "guides=LICENSE", "method=LICENSE", "adopt=LICENSE",
    "documentation=LICENSE", "templates=LICENSE", "git=LICENSE", "codex=LICENSE",
]
# Keep the exact target and its channel independent of the package under test.
REVIEWED_STABLE = ("0.6.1", "stable")
FIRST_PREVIEW = ("0.6.2a1", "preview")
SECOND_PREVIEW = ("0.6.2a2", "preview")
THIRD_PREVIEW = ("0.6.2a3", "preview")
FOURTH_PREVIEW = ("0.6.2a4", "preview")
FIFTH_PREVIEW = ("0.6.2a5", "preview")
SIXTH_PREVIEW = ("0.6.2a6", "preview")
REVIEWED_RELEASE = SIXTH_PREVIEW
STAGE_CASES = (
    (FIRST_PREVIEW[0], "0.6.2"),
    (SECOND_PREVIEW[0], FIRST_PREVIEW[0]),
    (THIRD_PREVIEW[0], SECOND_PREVIEW[0]),
    (FOURTH_PREVIEW[0], THIRD_PREVIEW[0]),
    (FIFTH_PREVIEW[0], FOURTH_PREVIEW[0]),
    (SIXTH_PREVIEW[0], FIFTH_PREVIEW[0]),
    ("0.6.2b1", "0.6.2a1"),
    ("0.6.2rc1", "0.6.2b1"),
    ("0.6.2", "0.6.2rc1"),
)


def references_tag(text, version):
    # A final tag can prefix an already available RC. Compare the whole
    # destination path without the query or fragment, even in bare links.
    paths = re.findall(r"""/releases/tag/v[^\s'"`<>()\[\]]+""", text)
    return any(unquote(urlsplit(path).path).rstrip("/.,") == f"/releases/tag/v{version}" for path in paths)


def check_recipient_examples(case, text, reviewed):
    blocks = re.findall(r"^```bash\n(.*?)\n```$", text, re.MULTILINE | re.DOTALL)
    examples = "\n".join(line.split("#", 1)[0] for block in blocks for line in block.splitlines())
    commands = "\n".join(line for line in examples.replace("\\\n", " ").splitlines()
                         if re.search(r"(?<!\S)(?:graphvon-obtain|-m[ \t]+graphvon\.obtain)[ \t]", line))
    required = {reviewed}
    if reviewed[1] == "preview":
        required.add(REVIEWED_STABLE)
    for version, channel in sorted(required):
        # Require an explicit request even when the other channel is also present.
        case.assertRegex(commands, rf"(?<!\S)--{channel}[ \t]+{re.escape(version)}(?=\s|$)")
    # Numeric previews have their own recorded channel. An old example is
    # optional, and its presence says nothing about current availability.
    previews = {FIRST_PREVIEW, SECOND_PREVIEW, THIRD_PREVIEW, FOURTH_PREVIEW, FIFTH_PREVIEW, SIXTH_PREVIEW,
                ("0.5.1", "preview"), ("0.5.2", "preview")}
    for version, channel in sorted(required | previews):
        other = {"stable": "preview", "preview": "stable"}[channel]
        case.assertNotRegex(examples, rf"--{other}(?:[ \t]+|=)[\"']?{re.escape(version)}[\"']?(?=\s|$)")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fixture():
    files = {name: f"Sample for {name}\n".encode() for name in DATA}
    for path in ("pyproject.toml", "README.md", "release/README.md", "LICENSE", "src/graphvon/LICENSE"):
        files[path] = (ROOT / path).read_bytes()
    for path in (ROOT / "src/graphvon").glob("*.py"):
        files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    for module in ("adopt", "adoption_state", "method", "ai_docs", "git_docs"):
        files.setdefault(f"src/graphvon/{module}.py", b'"""Sample component."""\n')
    files["local/notes"] = b"outside the inventory"
    files["src/graphvon/unlisted.py"] = b"outside the wheel"
    notices = release.select_notices([*NOTICES, "method=docs/method/NOTICE"])
    return release.Source("a" * 40, files, notices)


def edited_tar(original, path, *, replace=None, remove=False, duplicate=False, mode=None, link=False):
    output = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(original), mode="r:") as incoming, \
            tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as outgoing:
        for member in incoming:
            data = incoming.extractfile(member).read()
            if member.name == path:
                if remove:
                    continue
                if replace is not None:
                    data = replace
                if duplicate:
                    outgoing.addfile(member, io.BytesIO(data))
                if mode is not None:
                    member.mode = mode
                if link:
                    member.type = tarfile.SYMTYPE
                    member.linkname = "README.md"
                    data = b""
            member.size = len(data)
            outgoing.addfile(member, io.BytesIO(data))
    return output.getvalue()


def edited_wheel(original, name, *, remove=False, duplicate=False, extra=False):
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(original)) as incoming, zipfile.ZipFile(output, "w") as outgoing:
        for member in incoming.infolist():
            data = incoming.read(member)
            if member.filename == name:
                if remove:
                    continue
                if duplicate:
                    outgoing.writestr(copy(member), data)
                else:
                    data += b"changed\n"
            outgoing.writestr(copy(member), data)
        if extra:
            outgoing.writestr(name, b"extra")
    return output.getvalue()


class NoticeTests(unittest.TestCase):
    def test_version_and_seven_companion_groups_keep_historical_inventory(self):
        configuration = (ROOT / "pyproject.toml").read_bytes()
        release.check_build_configuration(configuration)
        current = tomllib.loads(configuration.decode())["project"]["version"]
        self.assertEqual(set(release.COMPONENTS),
                         {"guides", "method", "adopt", "documentation", "templates", "git", "codex"})
        self.assertEqual(release.COMPONENTS["guides"], ("README.md", "release/README.md"))
        self.assertEqual(current, REVIEWED_RELEASE[0])
        original = f'version = "{current}"'.encode()
        for version in ("0.2.0", "0.3.0", "0.4.0", "0.4.1", "0.5.0", "0.5.1", "0.5.2", "0.6.0", "0.6.1",
                        "0.6.2a0", "0.6.2b0", "0.6.2rc0", "0.6.2rc10", *(v for v, _ in STAGE_CASES)):
            with self.subTest(version=version):
                release.check_build_configuration(configuration.replace(
                    original, f'version = "{version}"'.encode(), 1))
        for version in ("", "0.4", "04.0.0", "0.4.0/local", "0.06.2", "0.6.2-rc.1", "0.6.2a01",
                        "0.6.2b01", "0.6.2rc01", "0.6.2a", "0.6.2b", "0.6.2rc", "0.6.2a1rc1",
                        "0.6.2.1", "v0.6.2", "0.6.2RC1", "0.6.2a1 ", "0.6.2a1\u0662"):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "version"):
                release.check_build_configuration(configuration.replace(
                    original, f'version = "{version}"'.encode(), 1))

    def test_separate_applicability_for_every_component(self):
        selected = release.select_notices(NOTICES)
        self.assertEqual(selected["python"], ["src/graphvon/LICENSE"])
        for item in NOTICES:
            name = item.split("=")[0]
            remaining = [other for other in NOTICES if other != item]
            extra = f"{name}=NOTICE"
            with self.subTest(component=name):
                self.assertEqual(selected[name], ["LICENSE"])
                supplemented = release.select_notices([*NOTICES, extra])
                self.assertEqual(supplemented[name], ["LICENSE", "NOTICE"])
                with self.assertRaisesRegex(ValueError, item):
                    release.select_notices(remaining)
                with self.assertRaisesRegex(ValueError, item):
                    release.select_notices([*remaining, extra])
        for item in ("method=src/graphvon/LICENSE", "git=../LICENSE", "codex=/NOTICE",
                     "git=integrations/codex/NOTICE", "method=README.md", "unknown=LICENSE",
                     "method=LICENSE", "guides=./LICENSE"):
            with self.subTest(invalid=item), self.assertRaises(ValueError):
                release.select_notices([*NOTICES, item])


class DocumentationTests(unittest.TestCase):
    """Check real documents; GRAPHVON_TEST_SOURCE_ROOT selects an integrated tree."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="graphvon-pages-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.pages = self.root / "pages"
        source = Path(os.environ.get("GRAPHVON_TEST_SOURCE_ROOT", str(ROOT)))
        configuration = (source / "pyproject.toml").read_bytes()
        (self.root / "pyproject.toml").write_bytes(configuration)
        self.version = tomllib.loads(configuration.decode())["project"]["version"]
        workflow = (ROOT / ".github/workflows/documentation.yml").read_text()

        def program(marker):
            start = f'          python3 -I -B - "$RUNNER_TEMP/pages" <<\'{marker}\'\n'
            body = workflow.split(start, 1)[1].split(f"\n          {marker}\n", 1)[0]
            return textwrap.dedent(body)

        # Use the workflow's exact source inventory and landing-page rewrite.
        assembled = subprocess.run([sys.executable, "-I", "-B", "-", str(self.pages)],
                                   input=program("ASSEMBLE"), cwd=source, text=True,
                                   capture_output=True, timeout=20)
        self.assertEqual(assembled.returncode, 0, assembled.stderr)
        layout = Path("_layouts/default.html")
        self.assertEqual((self.pages / layout).read_bytes(), (source / "docs/site" / layout).read_bytes())
        self.current = self.pages / "releases/active-projects.md"
        self.script = program("PY")
        self.readme = self.root / "README.md"
        self.readme.write_bytes((source / "README.md").read_bytes())
        self.archive_guide = self.root / "release/README.md"
        self.archive_guide.parent.mkdir()
        self.archive_guide.write_bytes((source / "release/README.md").read_bytes())

    def check(self, error=None):
        result = subprocess.run([sys.executable, "-I", "-B", "-", str(self.pages), str(SOURCE_ROOT / "docs/site")],
                                input=self.script, cwd=self.root, text=True,
                                capture_output=True, timeout=20)
        if error is None:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)

    def test_candidate_and_historical_pages_need_no_unpublished_tag_link(self):
        for page in (self.current, self.pages / "releases/index.md",
                     self.pages / f"releases/alpha-{THIRD_PREVIEW[0]}.md",
                     self.pages / f"releases/alpha-{FOURTH_PREVIEW[0]}.md",
                     self.pages / f"releases/alpha-{FIFTH_PREVIEW[0]}.md",
                     self.pages / f"releases/alpha-{SIXTH_PREVIEW[0]}.md"):
            self.assertFalse(references_tag(page.read_text(), self.version), page)
        self.check()

    def test_preview_and_feedback_routes_cannot_silently_change_destination(self):
        releases = self.pages / "releases"
        second = f"alpha-{SECOND_PREVIEW[0]}.md"
        third = f"alpha-{THIRD_PREVIEW[0]}.md"
        fourth = f"alpha-{FOURTH_PREVIEW[0]}.md"
        fifth = f"alpha-{FIFTH_PREVIEW[0]}.md"
        sixth = f"alpha-{SIXTH_PREVIEW[0]}.md"
        for page, old, replacement, failure in (
                (releases / "index.md", sixth, fifth, "Check required internal navigation"),
                (releases / "index.md", fifth, fourth, "Check required internal navigation"),
                (releases / "index.md", fourth, third, "Check required internal navigation"),
                (releases / "index.md", third, second, "Check required internal navigation"),
                (releases / "index.md", second, third, "Check required internal navigation"),
                (releases / third, THIRD_PREVIEW[0], SECOND_PREVIEW[0], "Alpha heading and destination"),
                (releases / fourth, FOURTH_PREVIEW[0], THIRD_PREVIEW[0], "Alpha heading and destination"),
                (releases / fifth, FIFTH_PREVIEW[0], FOURTH_PREVIEW[0], "Alpha heading and destination"),
                (releases / sixth, SIXTH_PREVIEW[0], FIFTH_PREVIEW[0], "Alpha heading and destination"),
                (self.pages / "_layouts/default.html", sixth, fifth, "Preview shortcut"),
                (self.pages / "guide/maintenance.md", "../operate/manage.md", "../operate/switch.md",
                 "Check required internal navigation"),
                (self.pages / "work/index.md", "feedback.md", "learning.md", "Check required internal navigation")):
            with self.subTest(page=page.name, removed=old):
                original = page.read_text()
                self.assertIn(old, original)
                try:
                    page.write_text(original.replace(old, replacement))
                    self.check(failure)
                finally:
                    page.write_text(original)

    def test_candidate_tag_and_older_stages_are_distinct_destinations(self):
        for version, other in (*STAGE_CASES, ("0.6.2rc1", "0.6.2rc10"), ("0.6.1", "0.6.10")):
            with self.subTest(version=version, other=other):
                self.assertFalse(references_tag(f"[Earlier](/releases/tag/v{other})", version))
                for suffix in ("", "?view=all", "#assets"):
                    self.assertTrue(references_tag(f"[Current](/releases/tag/v{version}{suffix})", version))

    def test_recipient_selector_on_the_assembled_installation_page(self):
        self.assertEqual(self.version, REVIEWED_RELEASE[0])
        check_recipient_examples(self, (self.pages / "guide/installation.md").read_text(), REVIEWED_RELEASE)

    def test_first_preview_keeps_the_explicit_stable_choice(self):
        def examples(*commands):
            return "```bash\n" + "\n".join("graphvon-obtain " + args for args in commands) + "\n```"

        stable, alpha, old = "--stable 0.6.1", "--preview 0.6.2a1", "--preview 0.5.2"
        check_recipient_examples(self, examples(stable, old), REVIEWED_STABLE)
        check_recipient_examples(self, examples(alpha, stable, old), FIRST_PREVIEW)
        for invalid in ((alpha, old), (stable, old), (alpha, "--stable 0.6.10"),
                        (alpha, stable, "--stable=0.6.2a1"), (alpha, stable, "--preview 0.6.1"),
                        (alpha, stable, "--stable 0.5.2")):
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                check_recipient_examples(self, examples(*invalid), FIRST_PREVIEW)

        second = "--preview 0.6.2a2"
        check_recipient_examples(self, examples(second, stable, alpha), SECOND_PREVIEW)
        for invalid in ((alpha, stable), (second, alpha), (second, stable, "--stable=0.6.2a2"),
                        (second, stable, "--stable 0.6.2a1"), (second, stable, "--preview=0.6.1")):
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                check_recipient_examples(self, examples(*invalid), SECOND_PREVIEW)

        third = "--preview 0.6.2a3"
        check_recipient_examples(self, examples(third, stable, second, alpha), THIRD_PREVIEW)
        for invalid in ((second, stable), (third, second), (third, stable, "--stable=0.6.2a3"),
                        (third, stable, "--stable 0.6.2a2"), (third, stable, "--preview=0.6.1")):
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                check_recipient_examples(self, examples(*invalid), THIRD_PREVIEW)

        fourth = "--preview 0.6.2a4"
        check_recipient_examples(self, examples(fourth, stable, third, second, alpha), FOURTH_PREVIEW)
        for invalid in ((third, stable), (fourth, third), (fourth, stable, "--stable=0.6.2a4"),
                        (fourth, stable, "--stable 0.6.2a3"), (fourth, stable, "--preview=0.6.1")):
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                check_recipient_examples(self, examples(*invalid), FOURTH_PREVIEW)

        fifth = "--preview 0.6.2a5"
        check_recipient_examples(self, examples(fifth, stable, fourth, third, second, alpha), FIFTH_PREVIEW)
        for invalid in ((fourth, stable), (fifth, fourth), (fifth, stable, "--stable=0.6.2a5"),
                        (fifth, stable, "--stable 0.6.2a4"), (fifth, stable, "--preview=0.6.1")):
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                check_recipient_examples(self, examples(*invalid), FIFTH_PREVIEW)

        sixth = "--preview 0.6.2a6"
        check_recipient_examples(self, examples(sixth, stable, fifth, fourth, third, second, alpha), SIXTH_PREVIEW)
        for invalid in ((fifth, stable), (sixth, fifth), (sixth, stable, "--stable=0.6.2a6"),
                        (sixth, stable, "--stable 0.6.2a5"), (sixth, stable, "--preview=0.6.1")):
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                check_recipient_examples(self, examples(*invalid), SIXTH_PREVIEW)

    def test_workflow_preserves_the_complete_stage_in_headings_and_release_links(self):
        config = self.root / "pyproject.toml"
        pages = (self.current, self.pages / "index.md", self.pages / "guide/installation.md",
                 self.pages / "guide/maintenance.md", self.archive_guide)
        originals = {path: path.read_text() for path in (*pages, config, self.readme)}
        # Use the existing historical release link as the repository reference.
        prefix = re.search(r"\(([^()\s]+/releases/tag/v)0\.2\.0\)", originals[self.readme])[1]
        for version, other in STAGE_CASES:
            with self.subTest(version=version):
                config.write_text(originals[config].replace(
                    f'version = "{self.version}"', f'version = "{version}"', 1))
                for path in pages:
                    heading, body = originals[path].split("\n", 1)
                    if path == self.archive_guide:
                        body = body.replace(f"version={self.version}\n", f"version={version}\n", 1)
                    path.write_text(heading.replace(self.version, version, 1) + "\n" + body)
                # Isolated link fixtures describe syntax only, never public availability.
                context = originals[self.readme] + f"\nGraphvon {version} and {other}.\n"
                self.readme.write_text(context + f"[Graphvon {version}]({prefix}{version})\n")
                self.check()
                self.readme.write_text(context + f"[Graphvon {version}]({prefix}{other})\n")
                self.check("Release link and named version disagree")
                if version == "0.6.2":
                    for label in ("0.6.2rc01", "0.6.2-rc.1", "0.6.2.1", "0.6.2RC1"):
                        with self.subTest(label=label):
                            self.readme.write_text(context + f"[Graphvon {label}]({prefix}{version})\n")
                            self.check("Release link and named version disagree")

    def test_current_notes_and_landing_heading_must_match_metadata(self):
        original = self.current.read_text()
        self.current.write_text(original.replace(f"# Graphvon {self.version}", "# Graphvon 9.9.9", 1))
        self.check("release notes for the package version")
        self.current.write_text(original)
        index = self.pages / "index.md"
        index.write_text(index.read_text().replace(f"# Graphvon {self.version}", "# Graphvon 9.9.9", 1)
                         + f"\nGraphvon {self.version}\n")
        self.check("heading must identify")

    def test_readme_candidate_assets_and_navigation_are_checked(self):
        original = self.readme.read_text()
        bootstrap = "release/README.md#bootstrap-an-exact-preview-with-standard-tools"
        for target in ("docs/releases/active-projects.md", "release/README.md#missing"):
            self.readme.write_text(original.replace(bootstrap, target))
            self.check("bootstrap navigation")
        self.readme.write_text(original)
        archive = self.archive_guide.read_text()
        for old, new in ((f"version={self.version}", "version=9.9.9"),
                         ('--pattern "graphvon-$version.tar.sha256"', '--pattern "wrong.sha256"')):
            with self.subTest(asset=old):
                self.archive_guide.write_text(archive.replace(old, new))
                self.check("exact preview version and archive asset patterns")
        self.archive_guide.write_text(archive)
        for target in ("9.9.9", "0.3.0"):
            self.readme.write_text(original + "\nGraphvon 0.3.0 remains historical.\n"
                                   + f"[Graphvon {self.version}](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v{target})\n")
            self.check("Release link and named version disagree")

    def test_missing_page_cannot_be_hidden_by_valid_navigation_labels(self):
        self.current.write_text(self.current.read_text() + "\n[More](missing.md)\n")
        self.check("Broken local navigation")

    def test_section_navigation_requires_its_entry_and_a_real_article(self):
        index = self.pages / "index.md"
        original = index.read_text()
        self.assertIn("](work/index.md", original)
        index.write_text(original.replace("](work/index.md", "](method/index.md"))
        self.check("Check required internal navigation in index.md")
        index.write_text(original)

        page = self.pages / "work/index.md"
        content = page.read_text()
        for destination, error in (
                ("missing.md", "Broken local navigation"),
                ("../_layouts/default.html", "Broken local navigation"),
                ("../method/index.md#missing-section", "Broken local fragment")):
            with self.subTest(destination=destination):
                page.write_text(content + f"\n[Follow up]({destination})\n")
                self.check(error)

    def test_pages_reject_extra_files_and_missing_layout(self):
        extra = self.pages / "work/notes.txt"
        extra.write_text("Unlisted")
        self.check("Expected the selected Markdown pages")
        extra.unlink()
        (self.pages / "_layouts/default.html").unlink()
        self.check("Expected the selected Markdown pages")

    def test_menu_and_explicit_destinations_survive_assembly(self):
        path = self.pages / "_layouts/default.html"
        original = path.read_text()
        for entry, change, result in (
                ("#stable-061", "#missing-stable", "Unknown local anchor"),
                ("/operate/troubleshoot.html", "/operate/missing.html", "Broken local navigation"),
                ("{{ chapters }}", "", "seven destinations")):
            with self.subTest(entry=entry):
                self.assertIn(entry, original)
                path.write_text(original.replace(entry, change))
                self.check(result)
        path.write_text(original)
        article = self.pages / "work/index.md"
        self.assertIn('id="priorities"', article.read_text())
        article.write_text(article.read_text() + '\n<a id="priorities"></a>\n')
        self.check("Duplicate explicit anchor")

    def test_installation_title_punctuation_preserves_exact_current_version(self):
        install = self.pages / "guide/installation.md"
        original = install.read_text()
        _, body = original.split("\n", 1)
        for separator in (" ", ": "):
            install.write_text(f"# Install Graphvon{separator}{self.version} preview candidate\n" + body)
            self.check()
        install.write_text("# Install Graphvon: 9.9.9 preview candidate\n" + body)
        self.check("heading must identify")
        for suffix in (".1", "rc", "rc01"):
            install.write_text(f"# Install Graphvon: {self.version}{suffix} preview candidate\n" + body)
            self.check("versioned Graphvon heading")
        other = "0.6.2rc1" if self.version != "0.6.2rc1" else "0.6.2"
        install.write_text(f"# Install Graphvon: {other} preview candidate\n" + body)
        self.check(f"guide/installation.md heading must identify Graphvon {self.version}.")

    def test_historical_manual_identity_cannot_follow_the_candidate_version(self):
        install = self.pages / "guide/installation.md"
        original = install.read_text()
        historical = re.search(r"## Original (\d+\.\d+\.\d+) manual installation", original)[1]
        self.assertNotEqual(historical, self.version)
        install.write_text(original.replace(f"version `{historical}`", f"version `{self.version}`"))
        self.check("Check the manifest and installed version")


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = fixture()
        cls.wheel = release.build_wheel(cls.source, offline=True)
        cls.files = release.inventory(cls.source, cls.wheel)
        cls.archive = release.pack(cls.files)

    def source_checkout(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve() / "source"
        root.mkdir()
        for name in set(release.WHEEL_INPUTS) | DATA:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.source.files[name])
            path.chmod(0o755 if name in HOOKS else 0o644)
        self.enterContext(patch.object(release, "ROOT", root))
        release.git("init", "--quiet", "--template=")
        return root

    def select_tree(self, notices=None):
        release.git("add", "--force", "--", ".")
        tree = release.git("write-tree").decode().strip()
        with patch.object(release, "clean_revision", return_value=tree):
            return release.read_source(self.source.notices if notices is None else notices)

    def test_root_license_discovery_is_independent_of_component_notices(self):
        root = self.source_checkout()
        (root / "notes.txt").write_bytes(b"Unrelated text\n")
        source = self.select_tree()
        wheel = release.build_wheel(source, offline=True)
        self.assertEqual(digest(wheel), digest(self.wheel))
        self.assertNotIn("notes.txt", release.inventory(source, wheel))

        notice = root / "NOTICE"
        notice.symlink_to("notes.txt")
        with self.assertRaisesRegex(ValueError, "NOTICE"):
            self.select_tree()
        notice.unlink()
        notice.write_bytes(b"Additional notice\n")
        for supplemental in (False, True):
            with self.subTest(component_notice=supplemental):
                selections = [*NOTICES, "method=docs/method/NOTICE"]
                if supplemental:
                    selections.append("guides=NOTICE")
                source = self.select_tree(release.select_notices(selections))
                self.assertEqual("NOTICE" in source.files, supplemental)
                with self.assertRaisesRegex(ValueError, "licenses/NOTICE"):
                    release.build_wheel(source, offline=True)

    def test_selection_matches_backend_package_discovery(self):
        root = self.source_checkout()
        config = root / "pyproject.toml"
        config.write_bytes(config.read_bytes().replace(
            b'where = ["src"]', b'where = ["src"]\nexclude = ["graphvon.experimental*"]'
        ).replace(b'graphvon = ["LICENSE"]', b'graphvon = ["LICENSE", "assets/*.txt"]'))
        excluded = "src/graphvon/experimental/nested.py"
        controls = [excluded, "src/loose.py", "tests/example.py", "src/graphvon/notes.txt"]
        additions = [
            "src/graphvon/extra.py",
            "src/graphvon/plugins/nested/reader.py",
            "src/another_package/__init__.py",
            "src/graphvon/assets/example.txt",
        ]
        for group in (controls, additions):
            for name in group:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"sample = True\n")
            source = self.select_tree()
            self.assertEqual(set(source.files), set(release.WHEEL_INPUTS) | DATA)
            if group is controls:
                selected_wheel = release.build_wheel(source, offline=True)
                release.check_wheel(source, selected_wheel)
            else:
                with self.assertRaises(ValueError) as refused:
                    release.build_wheel(source, offline=True)
                for name in additions:
                    self.assertIn(name, str(refused.exception))
                for name in controls:
                    self.assertNotIn(name, str(refused.exception))

        # Compare with a regular build directly from the complete checkout.
        wheels = root.parent / "wheels"
        subprocess.run([
            "uv", "build", "--offline", "--no-config", "--no-python-downloads",
            "--python", sys.executable, "--wheel", "--out-dir", str(wheels),
        ], cwd=root, check=True)
        with (zipfile.ZipFile(wheels / self.source.wheel) as full,
              zipfile.ZipFile(io.BytesIO(selected_wheel)) as selected):
            self.assertEqual(set(full.namelist()), set(selected.namelist()) |
                             {name.removeprefix("src/") for name in additions})
            for name in selected.namelist():
                if name.startswith("graphvon/"):
                    self.assertEqual(full.read(name), selected.read(name), name)

    def test_source_links_and_unapproved_build_controls_stop_before_the_backend(self):
        root = self.source_checkout()
        (root / "extras").mkdir()
        (root / "extras/read.py").write_bytes(b"sample = True\n")
        (root / "src/graphvon/notes.txt").write_bytes(b"sample data\n")
        with patch.object(release, "backend_wheel", side_effect=AssertionError("backend started")):
            link = root / "src/graphvon/plugins"
            link.symlink_to("../../extras")
            with self.assertRaisesRegex(ValueError, "src/graphvon/plugins"):
                release.build_wheel(self.select_tree(), offline=True)
            link.unlink()
            for name, contents in [
                ("MANIFEST.in", b"include src/graphvon/notes.txt\n"),
                ("setup.cfg", b"[options]\ninclude_package_data = True\n"),
                ("setup.py", b"raise AssertionError('unexpected setup script')\n"),
            ]:
                with self.subTest(control=name):
                    path = root / name
                    path.write_bytes(contents)
                    with self.assertRaisesRegex(ValueError, name):
                        release.build_wheel(self.select_tree(), offline=True)
                    path.unlink()
            config = root / "pyproject.toml"
            config.write_bytes(config.read_bytes().replace(b"setuptools.build_meta", b"other_backend"))
            with self.assertRaisesRegex(ValueError, "pyproject.toml"):
                release.build_wheel(self.select_tree(), offline=True)

    def command(self, *arguments, error=None):
        """Exercise the operator commands with the same already built wheel."""
        notices = [*NOTICES, "method=docs/method/NOTICE"]
        options = [item for notice in notices for item in ("--notice", notice)]
        with (patch.object(sys, "argv", ["build.py", *options, *map(str, arguments)]),
              patch.object(release, "read_source", return_value=self.source),
              patch.object(release, "clean_revision", return_value=self.source.revision),
              patch.object(release, "build_wheel", return_value=self.wheel),
              redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as errors):
            if error is None:
                release.main()
                self.assertIn(self.source.revision, output.getvalue())
            else:
                with self.assertRaises(SystemExit) as stopped:
                    release.main()
                self.assertEqual(stopped.exception.code, 2)
                self.assertIn(error, errors.getvalue())
                self.assertEqual(output.getvalue(), "")
            return output.getvalue(), errors.getvalue()

    def test_interruption_requires_a_fresh_directory_for_a_complete_pair(self):
        # Keep the simulated source and output as siblings even when TMPDIR
        # is inside the developer checkout. The real source guard stays active.
        with (tempfile.TemporaryDirectory() as temporary,
              patch.object(release, "ROOT", Path(temporary) / "source")):
            output = Path(temporary) / "interrupted"
            archive = output / f"graphvon-{self.source.project['version']}.tar"
            checksum = archive.with_suffix(".tar.sha256")
            expected = digest(self.archive)
            original_open = Path.open

            def stop_before_checksum(path, *args, **kwargs):
                if path == checksum:
                    raise KeyboardInterrupt
                return original_open(path, *args, **kwargs)

            with patch.object(Path, "open", stop_before_checksum), self.assertRaises(KeyboardInterrupt):
                self.command("build", "--out-dir", output)
            self.assertEqual(archive.read_bytes(), self.archive)
            self.assertFalse(checksum.exists())
            verify = ("verify", archive, "--sha256", expected)
            self.command(*verify, "--require-pair", error="missing " + checksum.name)
            standalone, diagnostic = self.command(*verify)
            self.assertTrue(standalone.startswith("Archive only (incomplete delivery)"))
            self.assertIn("--require-pair", diagnostic)
            self.command("build", "--out-dir", output, error="new output directory")
            fresh = output.parent / "retry"
            complete = f"{self.source.revision}  {expected}  {archive.name}\n"
            self.assertEqual(self.command("build", "--out-dir", fresh), (complete, ""))
            self.assertEqual(archive.read_bytes(), self.archive)
            self.assertFalse(checksum.exists())
            self.assertEqual((fresh / archive.name).read_bytes(), self.archive)
            self.assertEqual((fresh / checksum.name).read_bytes(), f"{expected}  {archive.name}\n".encode())
            for _ in range(2):
                verified = self.command("verify", fresh / archive.name, "--sha256", expected, "--require-pair")
                self.assertEqual(verified, (complete, ""))
            self.command("verify", fresh / archive.name, "--sha256", "0" * 64, error="SHA-256 mismatch")

    def test_checksum_conflict_and_incomplete_or_mismatched_receipts(self):
        with (tempfile.TemporaryDirectory() as temporary,
              patch.object(release, "ROOT", Path(temporary) / "source")):
            output = Path(temporary) / "delivery"
            archive = output / f"graphvon-{self.source.project['version']}.tar"
            checksum = archive.with_suffix(".tar.sha256")
            original_open = Path.open

            def occupy_checksum(path, *args, **kwargs):
                if path == checksum:
                    with original_open(path, "xb") as earlier:
                        earlier.write(b"previous delivery\n")
                return original_open(path, *args, **kwargs)

            with patch.object(Path, "open", occupy_checksum):
                self.command("build", "--out-dir", output, error=checksum.name)
            self.assertEqual(checksum.read_bytes(), b"previous delivery\n")
            self.assertEqual(archive.read_bytes(), self.archive)
            expected = digest(self.archive)
            for receipt in ("", expected, f"{expected}  different.tar\n", f"{'0' * 64}  {archive.name}\n"):
                with self.subTest(receipt=receipt):
                    checksum.write_bytes(receipt.encode())
                    self.command("verify", archive, "--sha256", expected, error="Invalid checksum")
            archive.unlink()
            self.command("build", "--out-dir", output, error="new output directory")
            self.assertFalse(archive.exists())
            self.assertEqual(checksum.read_bytes(), f"{'0' * 64}  {archive.name}\n".encode())

    def test_build_refuses_output_inside_the_selected_checkout(self):
        self.command("build", "--out-dir", release.ROOT / "candidate", error="outside the checkout")

    def test_complete_archive_and_wheel_match_selected_sources(self):
        release.verify(self.source, self.archive, digest(self.archive))
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        wheel = f"graphvon-{project['version']}-py3-none-any.whl"
        with tarfile.open(fileobj=io.BytesIO(self.archive)) as archive:
            self.assertEqual(archive.getnames(), sorted(DATA | {wheel, "manifest.json"}))
            manifest = json.load(archive.extractfile("manifest.json"))
            self.assertEqual(manifest["format"], 1)
            self.assertEqual(manifest["revision"], self.source.revision)
            self.assertEqual(manifest["version"], project["version"])
            self.assertEqual(manifest["wheel"], wheel)
            self.assertEqual(manifest["dependencies"], project["dependencies"])
            self.assertEqual(manifest["notices"], self.source.notices)
            self.assertEqual(manifest["notices"]["method"], ["LICENSE", "docs/method/NOTICE"])
            python_notice = (ROOT / "src/graphvon/LICENSE").read_bytes()
            self.assertEqual(archive.extractfile("src/graphvon/LICENSE").read(), python_notice)
            root_notice = archive.extractfile("LICENSE").read()
            self.assertTrue(root_notice.endswith(b"\n\n" + python_notice))
            listed = {line.strip() for line in root_notice.decode().splitlines() if line.startswith("  ")}
            self.assertEqual(listed, DATA - {"LICENSE", "src/graphvon/LICENSE", "docs/method/NOTICE"})
            self.assertIn("setuptools", manifest["build"]["backend"])
            modules = {path.relative_to(ROOT).as_posix() for path in (ROOT / "src/graphvon").glob("*.py")}
            inputs = modules | {"pyproject.toml", "README.md", "LICENSE", "src/graphvon/LICENSE"}
            self.assertEqual(manifest["build"]["inputs"], sorted(inputs))
            expected = []
            for name in sorted(DATA | {wheel}):
                data = self.wheel if name == wheel else self.source.files[name]
                mode = 0o755 if name in HOOKS else 0o644
                self.assertEqual(archive.getmember(name).mode, mode)
                self.assertEqual(archive.extractfile(name).read(), data)
                expected.append({"path": name, "mode": mode, "sha256": digest(data)})
            self.assertEqual(manifest["files"], expected)
        with zipfile.ZipFile(io.BytesIO(self.wheel)) as package:
            self.assertNotIn("graphvon/unlisted.py", package.namelist())
            for name, data in self.source.files.items():
                if name.startswith("src/graphvon/") and name != "src/graphvon/unlisted.py":
                    self.assertEqual(package.read(name.removeprefix("src/")), data)
            prefix = f"graphvon-{project['version']}.dist-info/"
            self.assertEqual(package.read(prefix + "licenses/LICENSE"), root_notice)
            self.assertEqual(package.read("graphvon/LICENSE"), python_notice)
            metadata = BytesParser().parsebytes(package.read(prefix + "METADATA"))
            self.assertEqual(metadata.get_all("License-File"), ["LICENSE"])
            self.assertEqual(metadata["Summary"], project["description"])
            description = (ROOT / "README.md").read_text(encoding="utf-8")
            if not description.endswith("\n"):
                description += "\n"
            self.assertEqual(metadata.get_payload(decode=True), description.encode())

    def test_wheel_name_and_metadata_keep_the_exact_stage(self):
        current = self.source.project["version"]
        with zipfile.ZipFile(io.BytesIO(self.wheel)) as package:
            metadata = package.read(f"graphvon-{current}.dist-info/METADATA")
        header = f"\nVersion: {current}".encode()
        self.assertIn(header, metadata)
        original = f'version = "{current}"'.encode()
        configuration = self.source.files["pyproject.toml"]
        for version, wrong in STAGE_CASES:
            with self.subTest(version=version, wrong=wrong):
                data = configuration.replace(original, f'version = "{version}"'.encode(), 1)
                release.check_build_configuration(data)
                source = self.source._replace(files={**self.source.files, "pyproject.toml": data})
                self.assertEqual(source.wheel, f"graphvon-{version}-py3-none-any.whl")
                # Only the header changes here. Actual wheel checks use the selected release.
                exact = f"\nVersion: {version}".encode()
                release.check_metadata(source, metadata.replace(header, exact, 1))
                for invalid in (f"\nVersion: {wrong}".encode(), exact + exact, b""):
                    with self.assertRaisesRegex(ValueError, "Version"):
                        release.check_metadata(source, metadata.replace(header, invalid, 1))
                if current != version:
                    with self.assertRaisesRegex(ValueError, "package discovery"):
                        release.wheel_files(source, self.wheel)

    def test_beta_rejects_the_record_from_a_verified_release_candidate(self):
        def checked_wheel(version):
            source, wheel = self.source, self.wheel
            current = source.project["version"]
            if current != version:
                data = source.files["pyproject.toml"].replace(
                    f'version = "{current}"'.encode(), f'version = "{version}"'.encode(), 1)
                release.check_build_configuration(data)
                source = source._replace(files={**source.files, "pyproject.toml": data})
                wheel = release.build_wheel(source, offline=True)
            self.assertEqual(source.wheel, f"graphvon-{version}-py3-none-any.whl")
            release.check_wheel(source, wheel)
            return source, wheel

        beta, beta_wheel = checked_wheel("0.6.2b1")
        rc, rc_wheel = checked_wheel("0.6.2rc1")
        with zipfile.ZipFile(io.BytesIO(rc_wheel)) as candidate:
            foreign = candidate.read(f"graphvon-{rc.project['version']}.dist-info/RECORD")

        prefix = "graphvon-0.6.2b1.dist-info/"
        record = prefix + "RECORD"
        before = release.wheel_files(beta, beta_wheel)
        self.assertNotEqual(before[record], foreign)
        output = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(beta_wheel)) as original, zipfile.ZipFile(output, "w") as mixed:
            for item in original.infolist():
                mixed.writestr(copy(item), foreign if item.filename == record else original.read(item))
        changed = output.getvalue()
        after = release.wheel_files(beta, changed)
        self.assertEqual(after, {**before, record: foreign})
        release.check_metadata(beta, after[prefix + "METADATA"])
        with self.assertRaisesRegex(ValueError, r"^Wheel RECORD disagrees with its contents$"):
            release.check_wheel(beta, changed)

    def test_recipient_readme_links_exist_in_the_physical_two_guide_archive(self):
        notices = release.select_notices(NOTICES)
        inputs = set(release.WHEEL_INPUTS) | release.companion_paths(notices)
        files = {name: (SOURCE_ROOT / name).read_bytes() for name in inputs}
        identity = digest(json.dumps({name: digest(data) for name, data in sorted(files.items())}).encode())
        source = release.Source(identity, files, notices)
        wheel = release.build_wheel(source, offline=True)
        packed = release.pack(release.inventory(source, wheel))
        with tempfile.TemporaryDirectory(prefix="graphvon-offline-guides-") as temporary:
            work = Path(temporary)
            tar_path = work / f"graphvon-{source.project['version']}.tar"
            tar_path.write_bytes(packed)
            release.verify(source, tar_path.read_bytes(), digest(packed))
            bundle = work / "bundle"
            bundle.mkdir()
            with tarfile.open(tar_path) as archive:
                archive.extractall(bundle, filter="data")
            manifest = json.loads((bundle / "manifest.json").read_bytes())
            self.assertEqual(manifest["components"]["guides"], ["README.md", "release/README.md"])
            self.assertEqual(manifest["notices"]["guides"], ["LICENSE"])
            paths = {row["path"] for row in manifest["files"]}
            self.assertEqual(paths, (DATA - {"docs/method/NOTICE"}) | {source.wheel})
            readme = bundle / "README.md"
            self.assertEqual(readme.read_bytes(), files["README.md"])
            recipient, separator, _ = readme.read_text().partition("\n## Build the wheel from a source checkout\n")
            self.assertTrue(separator, "Keep an explicit boundary before development-only instructions.")
            prose = re.sub(r"^```[^\n]*\n.*?^```[ \t]*$", "", recipient,
                           flags=re.MULTILINE | re.DOTALL)
            links = re.findall(r"(?<![!\\])\[[^\]\n]+\]\(([^)\n]+)\)", prose)
            guide = (bundle / "release/README.md").read_text()
            for kind in ("stable release", "preview"):
                heading = f"Bootstrap an exact {kind} with standard tools"
                self.assertIn(f"## {heading}", guide.splitlines())
                self.assertIn("release/README.md#" + heading.lower().replace(" ", "-"), links)
            self.assertEqual(manifest["version"], REVIEWED_RELEASE[0])
            for text in (recipient, guide):
                check_recipient_examples(self, text, REVIEWED_RELEASE)
            reached = set()
            for link in links:
                destination = urlsplit(link)
                if destination.scheme or destination.netloc or not destination.path:
                    continue
                target = (bundle / unquote(destination.path)).resolve()
                relative = os.path.relpath(target, bundle)
                with self.subTest(link=link):
                    self.assertTrue(target.is_relative_to(bundle), link)
                    self.assertTrue(target.is_file(), f"Missing recipient destination: {link}")
                    self.assertIn(relative, paths)
                    reached.add(relative)
            self.assertIn("release/README.md", reached)
            self.assertIn("docs/method/README.md", reached)

    def test_release_requires_identical_mit_terms_after_scope(self):
        notice = self.source.files["LICENSE"]
        for invalid in (self.source.files["src/graphvon/LICENSE"], notice.rstrip(),
                        notice.replace(b"Copyright", b"COPYRIGHT"), notice + b"extra terms"):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "LICENSE"):
                files = {**self.source.files, "LICENSE": invalid}
                release.inventory(self.source._replace(files=files), self.wheel)

    def test_same_sources_and_toolchain_reproduce_the_archive(self):
        backend = json.loads(self.files["manifest.json"])["build"]["backend"]
        with tempfile.TemporaryDirectory(prefix="graphvon-constraints-") as temporary:
            constraints = Path(temporary) / "constraints.txt"
            version = backend.removeprefix("setuptools (").removesuffix(")")
            constraints.write_text(f"setuptools=={version}\n", encoding="ascii")
            wheel = release.build_wheel(self.source, offline=True, constraints=constraints)
        self.assertEqual(digest(wheel), digest(self.wheel))
        rebuilt = release.pack(release.inventory(self.source, wheel))
        self.assertEqual(digest(rebuilt), digest(self.archive))

    def test_readme_only_change_requires_new_wheel_at_same_version(self):
        files = self.source.files.copy()
        files["README.md"] += "\nUpdated description — café.\n".encode()
        revised = release.Source("b" * 40, files, self.source.notices)
        self.assertEqual(revised.wheel, self.source.wheel)
        with self.assertRaisesRegex(ValueError, "README.md"):
            release.inventory(revised, self.wheel)
        new_wheel = release.build_wheel(revised, offline=True)
        self.assertNotEqual(digest(new_wheel), digest(self.wheel))
        rebuilt = release.pack(release.inventory(revised, new_wheel))
        release.verify(revised, rebuilt, digest(rebuilt))
        with self.assertRaises(ValueError):
            release.verify(self.source, rebuilt, digest(rebuilt))

    def test_archive_rejects_alterations_even_with_recomputed_digest(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            release.verify(self.source, self.archive, "0" * 64)
        for name, change in [
            ("integrations/codex/hooks.json", {"remove": True}),
            ("src/graphvon/LICENSE", {"remove": True}),
            ("docs/method/NOTICE", {"remove": True}),
            ("LICENSE", {"remove": True}),
            ("LICENSE", {"replace": b"changed"}),
            ("src/graphvon/LICENSE", {"replace": b"changed"}),
            ("manifest.json", {"duplicate": True}),
            ("templates/task.md", {"duplicate": True}),
            ("templates/release.md", {"link": True}),
            ("integrations/git/pre-commit", {"mode": 0o644}),
            ("templates/site.md", {"replace": b"altered"}),
            ("manifest.json", {"replace": b"{}"}),
        ]:
            with self.subTest(member=name, change=change), self.assertRaisesRegex(ValueError, name):
                data = edited_tar(self.archive, name, **change)
                release.verify(self.source, data, digest(data))
        for name in ("extra", "../outside", "/unknown"):
            data = release.pack({**self.files, name: b"extra"})
            with self.subTest(name=name), self.assertRaises(ValueError):
                release.verify(self.source, data, digest(data))
        changed = self.archive + b"unlisted"
        with self.assertRaises(ValueError):
            release.verify(self.source, changed, digest(changed))

    def test_matching_manifest_cannot_replace_the_source_comparison(self):
        files = self.files.copy()
        files["docs/method/base.toml"] = b"edited = true\n"
        manifest = json.loads(files["manifest.json"])
        for row in manifest["files"]:
            row["sha256"] = digest(files[row["path"]])
        files["manifest.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
        data = release.pack(files)
        with self.assertRaisesRegex(ValueError, "base.toml"):
            release.verify(self.source, data, digest(data))
        different = release.Source("c" * 40, self.source.files, self.source.notices)
        with self.assertRaisesRegex(ValueError, "manifest"):
            release.verify(different, self.archive, digest(self.archive))

    def test_wheel_must_declare_the_root_notice_once(self):
        prefix = f"graphvon-{self.source.project['version']}.dist-info/"
        with zipfile.ZipFile(io.BytesIO(self.wheel)) as package:
            original = package.read(prefix + "METADATA")
        field = b"License-File: LICENSE\n"
        self.assertIn(field, original)
        for replacement in (b"", b"License-File: NOTICE\n", field * 2):
            with self.subTest(replacement=replacement), self.assertRaisesRegex(ValueError, "License-File"):
                release.check_metadata(self.source, original.replace(field, replacement, 1))

    def test_unexpected_missing_duplicate_and_changed_wheel_entries(self):
        prefix = f"graphvon-{self.source.project['version']}.dist-info/"
        for name, change in [
            ("graphvon/other.py", {"extra": True}),
            ("graphvon/adopt.py", {"remove": True}),
            ("graphvon/claims.py", {"remove": True}),
            ("graphvon/dispatch.py", {}),
            ("graphvon/LICENSE", {}),
            ("graphvon/LICENSE", {"remove": True}),
            (prefix + "licenses/LICENSE", {}),
            (prefix + "licenses/LICENSE", {"remove": True}),
            ("graphvon/hook.py", {}),
            (prefix + "METADATA", {"duplicate": True}),
            (prefix + "RECORD", {}),
        ]:
            with self.subTest(member=name), warnings.catch_warnings():
                warnings.filterwarnings("ignore", message="Duplicate name")
                data = edited_wheel(self.wheel, name, **change)
                with self.assertRaises(ValueError):
                    release.inventory(self.source, data)


if __name__ == "__main__":
    unittest.main()
