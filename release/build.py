"""Build or check the direct Graphvon release from a clean POSIX checkout."""

import argparse
import base64
import configparser
import csv
from email.parser import BytesParser
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from typing import NamedTuple
import zipfile


ROOT = Path(__file__).resolve().parents[1]
GIT_HOOKS = ("integrations/git/pre-commit", "integrations/git/commit-msg")
COMPONENTS = {
    "guides": ("README.md", "release/README.md"),
    "method": ("docs/method/README.md", "docs/method/base.toml"),
    "adopt": (".agents/skills/graphvon-adopt/SKILL.md",),
    "documentation": (".agents/skills/graphvon-documentation/SKILL.md",),
    "templates": (
        "templates/README.md", "templates/task.md", "templates/decision.md",
        "templates/guide.md", "templates/commit.txt", "templates/release.md",
        "templates/site.md", "templates/issue.md", "templates/draft.md",
    ),
    "git": GIT_HOOKS,
    "codex": ("integrations/codex/hooks.json",),
}
PYTHON_NOTICE = "src/graphvon/LICENSE"
MODULES = (
    "__init__", "adopt", "adoption_state", "ai_docs", "contracts",
    "obtain", "recovery", "claims", "delivery", "dispatch", "learning", "priorities",
    "draft_check", "draft_contracts", "draft_sources", "evidence_check",
    "evidence_contracts", "evidence_sources", "git_docs", "hook", "inspection", "installation",
    "feedback_store", "feedback_report", "feedback",
    "manage", "manage_store", "manage_status", "manage_transfer",
    "issue_check", "issue_contracts", "issue_publish", "issue_records", "method",
    "patches", "push_check", "push_installation", "sources",
    "transition",
)
WHEEL_INPUTS = (
    "pyproject.toml", "README.md", "LICENSE", PYTHON_NOTICE,
    *(f"src/graphvon/{module}.py" for module in MODULES),
)
OTHER_BUILD_CONTROLS = {"MANIFEST", "MANIFEST.in", "setup.cfg", "setup.py", "uv.toml"}
DIST_FILES = ("METADATA", "WHEEL", "entry_points.txt", "top_level.txt", "RECORD")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def select_notices(selections):
    """Select specific tracked notices. Only the Python notice is implicit."""
    notices = {name: [] for name in COMPONENTS}
    for selection in selections:
        name, _, path = selection.partition("=")
        if name not in notices:
            raise ValueError(f"Unknown component {name!r}")
        directories = {Path("."), Path("release")}
        directories.update(Path(item).parent for item in COMPONENTS[name])
        allowed = {
            (directory / (notice + extension)).as_posix()
            for directory in directories
            for notice in ("LICENSE", "NOTICE", "COPYING")
            for extension in ("", ".md", ".txt")
        }
        if path not in allowed or path in notices[name]:
            raise ValueError(f"Invalid or duplicate notice for {name}: {path!r}")
        notices[name].append(path)
    for name, paths in notices.items():
        if "LICENSE" not in paths:
            raise ValueError(f"Include the root LICENSE with --notice {name}=LICENSE")
        paths.sort()
    return {"python": [PYTHON_NOTICE], **notices}


def companion_paths(notices):
    return {path for group in (*COMPONENTS.values(), *notices.values()) for path in group}


def mode(path):
    return 0o755 if path in GIT_HOOKS else 0o644


class Source(NamedTuple):
    revision: str
    files: dict[str, bytes]
    notices: dict[str, list[str]]
    comparison_only: dict[str, bytes] | None = None

    @property
    def project(self):
        return tomllib.loads(self.files["pyproject.toml"].decode())["project"]

    @property
    def wheel(self):
        return f"graphvon-{self.project['version']}-py3-none-any.whl"


def git(*arguments):
    return subprocess.check_output(["git", "--no-optional-locks", *arguments], cwd=ROOT)


def clean_revision():
    if Path(os.fsdecode(git("rev-parse", "--show-toplevel").rstrip(b"\n"))) != ROOT:
        raise ValueError("Run from the selected source checkout")
    if git("status", "--porcelain=v1", "--untracked-files=all"):
        raise ValueError("Release checks require a clean checkout, including untracked files")
    return git("rev-parse", "--verify", "HEAD^{commit}").decode().strip()


def check_build_configuration(data):
    """Keep the backend and its input roots fixed. Setuptools owns discovery."""
    config = tomllib.loads(data.decode())
    backend = {"build-backend": "setuptools.build_meta", "requires": ["setuptools>=61"]}
    if config.get("build-system") != backend or "uv" in config["tool"]:
        raise ValueError("Review the changed build configuration in pyproject.toml before release")
    project = config["project"]
    version = project.get("version")
    part = r"(?:0|[1-9][0-9]*)"
    if (project.get("name") != "graphvon" or not isinstance(version, str)
            or not re.fullmatch(rf"{part}\.{part}\.{part}(?:(?:a|b|rc){part})?", version)):
        raise ValueError("Expected graphvon and a three-part version with an optional numbered a, b or rc suffix")
    if (project.get("dynamic") or "license-files" in project or project.get("readme") != "README.md"
            or project.get("license") != {"file": PYTHON_NOTICE}):
        raise ValueError("Review the project metadata inputs in pyproject.toml before release")
    settings = config["tool"]["setuptools"]
    allowed = {"packages", "package-data", "exclude-package-data", "include-package-data"}
    if unknown := settings.keys() - allowed:
        raise ValueError(f"Review unapproved setuptools options in pyproject.toml: {sorted(unknown)}")
    packages = settings.get("packages")
    if not isinstance(packages, dict) or packages.get("find", {}).get("where") != ["src"]:
        raise ValueError("Review the release inputs for the changed package discovery root")
    for patterns in settings.get("package-data", {}).values():
        for pattern in patterns:
            if Path(pattern).is_absolute() or ".." in Path(pattern).parts:
                raise ValueError(f"Review package data outside the package directory: {pattern}")


def read_source(notices):
    revision = clean_revision()
    paths = companion_paths(notices).union(WHEEL_INPUTS)
    # Setuptools also discovers license files at the project root. Let the
    # backend select them without bringing unrelated directories into staging.
    entries = git("ls-tree", "-z", revision)
    nested = {"src"} | {name for name in paths if "/" in name}
    entries += git("ls-tree", "-r", "-z", revision, "--", *sorted(nested))
    files = {}
    comparison_only = {}
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        header, filename = entry.decode().split("\t", 1)
        permissions, kind, oid = header.split()
        relative = Path(filename)
        if (relative.parts[0] in OTHER_BUILD_CONTROLS
                or any(part.endswith(".egg-info") for part in relative.parts)):
            raise ValueError(f"Review unapproved build input {filename} before release")
        if kind == "tree":
            continue
        selected = filename in paths
        backend_input = len(relative.parts) == 1 or filename.startswith("src/")
        if not selected and not backend_input:
            raise ValueError(f"Unexpected release input {filename}")
        path = ROOT / relative
        if (kind != "blob" or permissions not in {"100644", "100755"}
                or (selected and permissions != f"100{mode(filename):o}")
                or any(not stat.S_ISDIR((ROOT / parent).lstat().st_mode)
                       for parent in reversed(relative.parents))
                or not stat.S_ISREG(path.lstat().st_mode)):
            raise ValueError(f"Expected a regular file with no links and the correct mode at {filename}")
        data = path.read_bytes()
        # Compare actual bytes even when a Git filter or index flag hides a difference.
        algorithm = "sha1" if len(oid) == 40 else "sha256"
        obj = hashlib.new(algorithm, f"blob {len(data)}\0".encode() + data)
        if obj.hexdigest() != oid or (selected and not data.strip()):
            raise ValueError(f"Empty or changed source file {filename}")
        if selected:
            files[filename] = data
        # A component notice can also be a candidate for the wheel. Its
        # selection for a component does not approve it as a wheel input.
        if backend_input and filename not in WHEEL_INPUTS:
            comparison_only[filename] = data
    missing = paths.difference(files)
    if missing:
        raise ValueError("Missing release inputs: " + ", ".join(sorted(missing)))
    check_build_configuration(files["pyproject.toml"])
    return Source(revision, files, notices, comparison_only)


def build_wheel(source, *, offline=False, constraints=None):
    """Check the normal package payload before building from the approved inputs."""
    approved = {name: source.files[name] for name in WHEEL_INPUTS}
    if source.comparison_only:
        # Only the disposable wheel sees additional root and package files.
        full = backend_wheel(source, approved | source.comparison_only, offline, constraints)
        wheel_files(source, full)
    return backend_wheel(source, approved, offline, constraints)


def backend_wheel(source, inputs, offline, constraints):
    with tempfile.TemporaryDirectory(prefix="graphvon-build-") as directory:
        work = Path(directory)
        staging = work / "source"
        for name, contents in inputs.items():
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(contents)
            path.chmod(0o644)
        output = work / "wheels"
        command = [
            "uv", "build", "--no-config", "--no-python-downloads",
            "--python", sys.executable, "--wheel", "--out-dir", str(output),
        ]
        if offline:
            command.append("--offline")
        if constraints is not None:
            command.extend(["--build-constraints", str(constraints.resolve(strict=True))])
        env = dict(os.environ, SOURCE_DATE_EPOCH="315532800", PYTHONHASHSEED="0",
                   PYTHONDONTWRITEBYTECODE="1", PYTHONSAFEPATH="1", TZ="UTC")
        for name in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
            env.pop(name, None)
        subprocess.run(command, cwd=staging, env=env, umask=0o022, check=True)
        wheel = output / source.wheel
        if list(output.glob("*.whl")) != [wheel] or not wheel.is_file() or wheel.is_symlink():
            raise ValueError(f"Expected exactly {source.wheel} from uv build")
        return wheel.read_bytes()


def check_metadata(source, data):
    project = source.project
    metadata = BytesParser().parsebytes(data)
    required = {
        "Name": "graphvon", "Version": project["version"], "Summary": project["description"],
        "License-File": "LICENSE",
        "Requires-Python": ">=3.11", "Description-Content-Type": "text/markdown",
    }
    for key, expected in required.items():
        if metadata.get_all(key) != [expected]:
            raise ValueError(f"Wheel METADATA disagrees with {key}")
    requirements = metadata.get_all("Requires-Dist", [])
    if (project["requires-python"] != ">=3.11" or project["dependencies"] != ["PyYAML>=6.0.3,<7"]
            or requirements not in (["PyYAML<7,>=6.0.3"], ["PyYAML>=6.0.3,<7"])):
        raise ValueError("Unexpected runtime requirements")
    readme = source.files["README.md"].replace(b"\r\n", b"\n")
    if not readme.endswith(b"\n"):
        readme += b"\n"
    if project["readme"] != "README.md" or metadata.get_payload(decode=True) != readme:
        raise ValueError("Wheel METADATA description differs from README.md")
    notice = source.files[PYTHON_NOTICE].decode().strip()
    if (project["license"] != {"file": PYTHON_NOTICE}
            or len(metadata.get_all("License", [])) != 1
            or metadata.get("License", "").replace("\n        ", "\n").strip() != notice):
        raise ValueError("Wheel METADATA differs from the Python license")


def check_record(files, record):
    expected = {}
    for name, data in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=")
        expected[name] = ["sha256=" + digest.decode(), str(len(data))]
    expected[record] = ["", ""]
    rows = list(csv.reader(io.StringIO(files[record].decode()), strict=True))
    if len(rows) != len(expected) or {name: fields for name, *fields in rows} != expected:
        raise ValueError("Wheel RECORD disagrees with its contents")


def wheel_files(source, data):
    """Require the approved inventory and exact package bytes in either wheel."""
    prefix = f"graphvon-{source.project['version']}.dist-info/"
    payload = {name.removeprefix("src/"): source.files[name]
               for name in WHEEL_INPUTS if name.startswith("src/")}
    payload[prefix + "licenses/LICENSE"] = source.files["LICENSE"]
    expected = set(payload).union(prefix + name for name in DIST_FILES)
    with zipfile.ZipFile(io.BytesIO(data)) as wheel:
        names = wheel.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Duplicate wheel entries")
        if unmatched := set(names) ^ expected:
            paths = sorted(name if name.startswith(prefix) else "src/" + name for name in unmatched)
            raise ValueError("Review package discovery and WHEEL_INPUTS for: " + ", ".join(paths))
        files = {}
        for member in wheel.infolist():
            if (member.orig_filename != member.filename
                    or not stat.S_ISREG(member.external_attr >> 16)
                    or member.external_attr >> 16 & 0o7111):
                raise ValueError(f"Unexpected wheel member mode or type: {member.filename}")
            files[member.filename] = wheel.read(member)
    for name, contents in payload.items():
        if files[name] != contents:
            raise ValueError(f"Wheel differs from source at {name}")
    return files


def check_wheel(source, data):
    prefix = f"graphvon-{source.project['version']}.dist-info/"
    files = wheel_files(source, data)
    check_metadata(source, files[prefix + "METADATA"])
    entries = configparser.ConfigParser(interpolation=None)
    entries.optionxform = str
    entries.read_string(files[prefix + "entry_points.txt"].decode())
    if (entries.sections() != ["console_scripts"] or entries.defaults()
            or dict(entries["console_scripts"]) != source.project["scripts"]):
        raise ValueError("Unexpected wheel command targets")
    info = BytesParser().parsebytes(files[prefix + "WHEEL"])
    if (info.get_all("Tag") != ["py3-none-any"] or info.get_all("Root-Is-Purelib") != ["true"]
            or not re.fullmatch(r"setuptools \([0-9.]+\)", info.get("Generator", ""))
            or files[prefix + "top_level.txt"] != b"graphvon\n"):
        raise ValueError("Unexpected wheel format or generator")
    check_record(files, prefix + "RECORD")
    return info["Generator"]


def inventory(source, wheel):
    terms = b"\n\n" + source.files[PYTHON_NOTICE]
    scope, separator, trailing = source.files["LICENSE"].partition(terms)
    if not scope.strip() or not separator or trailing:
        raise ValueError("Root LICENSE must include the exact Python MIT license after its scope")
    generator = check_wheel(source, wheel)
    files = {name: source.files[name] for name in companion_paths(source.notices)}
    files[source.wheel] = wheel
    manifest = {
        "format": 1,
        "version": source.project["version"],
        "revision": source.revision,
        "wheel": source.wheel,
        "requires_python": source.project["requires-python"],
        "dependencies": source.project["dependencies"],
        "build": {
            "python": platform.python_implementation() + " " + platform.python_version(),
            "uv": subprocess.check_output(["uv", "--version"], text=True).split()[1],
            "backend": generator,
            "inputs": sorted(WHEEL_INPUTS),
        },
        "components": {**COMPONENTS, "python": [source.wheel]},
        "notices": source.notices,
        "files": [
            {"path": name, "mode": mode(name), "sha256": sha256(files[name])}
            for name in sorted(files)
        ],
    }
    files["manifest.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    return files


def pack(files):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for path, data in sorted(files.items()):
            member = tarfile.TarInfo(path)
            member.mode = mode(path)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    return buffer.getvalue()


def verify(source, data, digest):
    """Inspect members without extracting. The expected digest comes from outside the tar."""
    if sha256(data) != digest:
        raise ValueError("Archive SHA-256 mismatch")
    expected = companion_paths(source.notices) | {source.wheel, "manifest.json"}
    observed = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for member in archive:
            if member.name in observed or member.name not in expected:
                raise ValueError(f"Duplicate or unexpected archive member {member.name!r}")
            if member.type != tarfile.REGTYPE or member.mode != mode(member.name):
                raise ValueError(f"Unexpected archive mode or type for {member.name}")
            observed[member.name] = archive.extractfile(member).read()
    if missing := expected.difference(observed):
        raise ValueError("Missing archive members: " + ", ".join(sorted(missing)))
    selected = inventory(source, observed[source.wheel])
    for name in sorted(expected):
        if observed[name] != selected[name]:
            raise ValueError(f"Archive differs from the selected release at {name}")
    if data != pack(selected):
        raise ValueError("Unexpected tar headers or trailing data")


def checksum_bytes(archive, digest):
    return f"{digest}  {archive.name}\n".encode("ascii")


def verify_output(source, archive, digest, *, require_pair):
    """Always use the trusted digest, even when a checksum file is present."""
    verify(source, archive.read_bytes(), digest)
    checksum = archive.with_name(archive.name + ".sha256")
    try:
        permissions = checksum.lstat().st_mode
    except FileNotFoundError:
        if require_pair:
            raise ValueError(f"Incomplete release: missing {checksum.name}") from None
        return False
    if not stat.S_ISREG(permissions) or checksum.read_bytes() != checksum_bytes(archive, digest):
        raise ValueError(f"Invalid checksum file {checksum.name} for {archive.name}")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notice", action="append", default=[], metavar="COMPONENT=PATH",
                        help="Select LICENSE and any additional notices for each of " + ", ".join(COMPONENTS))
    commands = parser.add_subparsers(dest="operation", required=True)
    build = commands.add_parser("build", help="Build into a new directory outside the checkout")
    build.add_argument("--out-dir", type=Path, required=True)
    build.add_argument("--offline", action="store_true")
    build.add_argument("--build-constraints", type=Path,
                       help="Pass a constraints file to uv to reproduce the selected backend")
    check = commands.add_parser(
        "verify", help="Compare an archive with this revision and toolchain",
        description="Check the archive against a trusted digest. Use --require-pair for a complete delivery.",
    )
    check.add_argument("archive", type=Path)
    check.add_argument("--sha256", required=True)
    check.add_argument("--require-pair", action="store_true",
                       help="Require the matching .sha256 file beside the archive")
    args = parser.parse_args()
    try:
        source = read_source(select_notices(args.notice))
        if args.operation == "build":
            output = args.out_dir.resolve()
            if output.is_relative_to(ROOT) or output.exists() or args.out_dir.is_symlink():
                raise ValueError("Choose a new output directory outside the checkout")
            archive = output / f"graphvon-{source.project['version']}.tar"
            wheel = build_wheel(source, offline=args.offline, constraints=args.build_constraints)
            data = pack(inventory(source, wheel))
            digest = sha256(data)
            verify(source, data, digest)
            if clean_revision() != source.revision:
                raise ValueError("Source revision changed during assembly")
            output.mkdir()
            with archive.open("xb") as destination:
                destination.write(data)
            if archive.read_bytes() != data:
                raise ValueError("Archive write failed. Retry in a new output directory")
            with archive.with_name(archive.name + ".sha256").open("xb") as receipt:
                receipt.write(checksum_bytes(archive, digest))
        else:
            archive = args.archive
            digest = args.sha256
        require_pair = args.operation == "build" or args.require_pair
        result = f"{source.revision}  {digest}  {archive.name}"
        if verify_output(source, archive, digest, require_pair=require_pair):
            print(result)
        else:
            print(f"Archive only (incomplete delivery)  {result}")
            print(f"Missing {archive.name}.sha256. Use --require-pair to verify a complete delivery.",
                  file=sys.stderr)
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError, configparser.Error,
            zipfile.BadZipFile, csv.Error, tarfile.TarError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
