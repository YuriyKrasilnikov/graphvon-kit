"""Exercise the direct archive with an offline uv build and controlled components.

Run with the chosen Python and -I -B. The uv cache must contain the build backend.
These checks do not install a package or qualify the real companion components.
"""

from copy import copy
from email.parser import BytesParser
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import tomllib
import unittest
import warnings
import zipfile


ROOT = Path(__file__).resolve().parents[1]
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


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = fixture()
        cls.wheel = release.build_wheel(cls.source, offline=True)
        cls.files = release.inventory(cls.source, cls.wheel)
        cls.archive = release.pack(cls.files)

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
            self.assertIn("README.md", manifest["build"]["inputs"])
            self.assertIn("LICENSE", manifest["build"]["inputs"])
            self.assertIn("src/graphvon/LICENSE", manifest["build"]["inputs"])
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
