"""Independent read-only boundaries for evidence reports."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import re
import stat
import subprocess

from .contracts import Refusal, parse_json
from .draft_contracts import parse_draft, parse_draft_project, parse_issue, scan_markdown, subjects
from .draft_sources import observe
from .evidence_contracts import completion_policy, fields, identity, string
from .issue_check import SourceReader, read_text
from .issue_contracts import text_digest


def receipt(path: str) -> str:
    path = string(path)
    if not Path(path).is_absolute():
        raise Refusal("An absolute receipt location is required.")
    return read_text(Path(path))


def _file_version(role: str, location: str) -> tuple[int, ...]:
    try:
        path = Path(string(location))
        if not path.is_absolute() or ".." in path.parts or str(path.resolve(strict=True)) != location:
            raise Refusal("Unresolved path.")
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise Refusal("Linked or special file.")
    except (Refusal, OSError, ValueError, RuntimeError):
        raise Refusal(f"Use an existing absolute {role} file without links or path aliases.") from None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _read_input(role: str, location: str) -> str:
    try:
        return receipt(location)
    except (Refusal, OSError, ValueError):
        raise Refusal(f"Cannot read the {role} as UTF-8.") from None


@dataclass(frozen=True)
class ReconciliationInputs:
    submission: dict
    inventory: dict
    submission_sha256: str
    inventory_sha256: str


@contextmanager
def reconciliation_inputs(submission: str, inventory: str, inventory_sha256: str) -> Iterator[ReconciliationInputs]:
    """Check both selected files across the assessment, without claiming a lock."""
    if not isinstance(inventory_sha256, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", inventory_sha256):
        raise Refusal("Supply the approved inventory SHA-256 as 64 hexadecimal digits.")
    paths = {"submission": submission, "inventory": inventory}
    versions = {role: _file_version(role, path) for role, path in paths.items()}
    if versions["submission"][:2] == versions["inventory"][:2]:
        raise Refusal("The submission and inventory must be separate files.")

    texts = {role: _read_input(role, path) for role, path in paths.items()}
    # receipt preserves newlines. Hash the exact UTF-8 inputs used for parsing.
    inventory_digest = text_digest(texts["inventory"])
    if inventory_digest != inventory_sha256.lower():
        raise Refusal("The inventory does not match the approved SHA-256.")
    records = {}
    for role, text in texts.items():
        try:
            records[role] = parse_json(text)
        except Refusal:
            raise Refusal(f"Invalid JSON or duplicate keys in the {role}.") from None

    yield ReconciliationInputs(
        submission=records["submission"], inventory=records["inventory"],
        submission_sha256=text_digest(texts["submission"]), inventory_sha256=inventory_digest,
    )

    for role, path in paths.items():
        if _read_input(role, path) != texts[role]:
            raise Refusal(f"The {role} changed during reconciliation.")
    for role, path in paths.items():
        if _file_version(role, path) != versions[role]:
            raise Refusal(f"The {role} changed during reconciliation.")


@contextmanager
def completion_sources(delivery: dict, reserved: tuple[str, ...]) -> Iterator[dict]:
    """Read project inputs independently, and recheck them before a decision.

    No network, source execution, writes or persistent cache is involved. The
    before/after observations detect changes; they do not lock other writers.
    """
    refs = {"policy": delivery["policy"], "acceptance": delivery["acceptance"],
            **{"source:" + key: ref for key, ref in delivery["sources"].items()}}
    versions = {key: _file_version("completion source", ref["path"]) for key, ref in refs.items()}
    occupied = {_file_version("completion input", path)[:2] for path in reserved}
    identities = [version[:2] for version in versions.values()]
    if len(set(identities)) != len(identities) or occupied.intersection(identities):
        raise Refusal("Completion sources, policy, acceptance and submission must be separate files.")
    texts = {key: _read_input("completion source", ref["path"]) for key, ref in refs.items()}
    matches = {key: text_digest(text) == refs[key]["sha256"] for key, text in texts.items()}
    # Do not interpret replaced or stale authority as current instructions.
    policy = completion_policy(parse_json(texts["policy"])) if matches["policy"] else None
    acceptance = parse_json(texts["acceptance"]) if matches["acceptance"] else None
    yield {"matches": matches, "policy": policy, "acceptance": acceptance}
    for key, ref in refs.items():
        if (_read_input("completion source", ref["path"]) != texts[key]
                or _file_version("completion source", ref["path"]) != versions[key]):
            raise Refusal("A completion source changed during reconciliation.")


def historical(upstream: dict, reader=receipt) -> dict:
    fields(upstream, {"project", "issue", "draft", "current_source_mode", "applicability"})
    if upstream["current_source_mode"] not in {"working", "installed"}:
        raise Refusal("Invalid source mode.")
    records = [parse_json(reader(upstream[key])) for key in ("project", "issue", "draft")]
    project, issue, draft = records
    parse_draft_project(project); parse_issue(issue); parse_draft(draft)
    ids = subjects(project, issue, draft)
    pa, ia, da = project["assessment"], issue["assessment"], draft["assessment"]
    details = {}
    for name, record, key, expected_scope in (
        ("project", pa, "subject_sha256", project["scope"]),
        ("issue", ia, "subject_sha256", issue["scope"]),
        ("draft_local", da, "local_subject_sha256", draft["trace"]["scope"]),
        ("draft_composition", da, "composition_subject_sha256", draft["trace"]["scope"]),
    ):
        subject_key = {"draft_local": "local", "draft_composition": "composition"}.get(name, name)
        details[name] = {"subject_matches": record is not None and record[key] == ids[subject_key],
                         "scope_matches": record is not None and record["scope"] == expected_scope}
    bindings = {name: detail["subject_matches"] and detail["scope_matches"] for name, detail in details.items()}
    return {"records": records, "subjects": ids, "bindings": bindings,
            "binding_details": details,
            "identity": identity("historical_upstream", {"subjects": ids, "assessments": [pa, ia, da]})}


def current(historical_result: dict, mode: str) -> dict:
    project, issue, draft = historical_result["records"]
    parsed = parse_draft_project(project)
    _, issue_sources = parse_issue(issue)
    reader = SourceReader(parsed, mode)
    reader.prepare()
    observations = {}
    for prefix, sources in (("project", parsed.sources), ("issue", issue_sources)):
        for source in sources:
            key = prefix + ":" + source.key
            if source.applicability == "not_applicable":
                observations[key] = {"status": "not_applicable"}
                continue
            try:
                observed = text_digest(reader.read(source))
                observations[key] = {"status": "matches" if observed == source.sha256 else "changed", "sha256": observed}
            except (Refusal, OSError, ValueError):
                observations[key] = {"status": "unavailable"}
    try:
        native = observe(reader, issue["issue"], draft["candidate"]["native_pr"])
    except (Refusal, OSError, ValueError):
        native = None
    return {"sources": observations, "native": native}


def select(text: str, selector: dict) -> str:
    if not isinstance(selector, dict):
        raise Refusal("Invalid selector.")
    kind = selector.get("kind")
    if kind == "whole":
        fields(selector, {"kind"}); return text
    if kind == "exact":
        fields(selector, {"kind", "start", "end"})
        start, end = selector["start"], selector["end"]
        if type(start) is not int or type(end) is not int or not 0 <= start <= end <= len(text):
            raise Refusal("Invalid range.")
        return text[start:end]
    if kind == "markdown_section":
        fields(selector, {"kind", "heading"}); heading = string(selector["heading"])
        scan = scan_markdown(text)
        if scan["findings"]:
            raise Refusal("Invalid Markdown.")
        found = [row for row in scan["headings"] if row["heading"] == heading]
        if len(found) != 1:
            raise Refusal("Ambiguous section.")
        return text[found[0]["content_start"]:found[0]["end"]]
    raise Refusal("Unsupported selector.")


def git_change(change: dict) -> dict:
    fields(change, {"root", "base_commit", "result_commit"})
    root = string(change["root"])
    if not Path(root).is_absolute():
        raise Refusal("Invalid repository path.")
    for key in ("base_commit", "result_commit"):
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", string(change[key])):
            raise Refusal("A full commit ID is required.")
    env = os.environ.copy()
    # `-C` alone does not override inherited repository, common-dir or object routing.
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
                 "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_INDEX_FILE", "GIT_NAMESPACE",
                 "GIT_PREFIX", "GIT_SHALLOW_FILE", "GIT_GRAFT_FILE"):
        env.pop(name, None)
    env.update({"GIT_NO_REPLACE_OBJECTS": "1", "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "LC_ALL": "C"})
    def run(*args: str) -> bytes:
        try:
            result = subprocess.run(["git", "-C", root, "--no-replace-objects", *args], env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        except OSError:
            raise Refusal("Git unavailable.") from None
        if result.returncode:
            raise Refusal("Git observation unavailable.")
        return result.stdout
    commits, trees = [], []
    for key in ("base_commit", "result_commit"):
        obj = change[key]
        if run("cat-file", "-t", obj).strip() != b"commit":
            raise Refusal("Object is not a commit.")
        commits.append(obj)
        trees.append(run("rev-parse", "--verify", obj + "^{tree}").decode("ascii").strip())
    raw = run("diff-tree", "-r", "--raw", "-z", "--no-renames", "--no-ext-diff", "--no-textconv", "--abbrev=64", *trees)
    parts = raw.split(b"\0")
    entries = []
    for index in range(0, len(parts) - 1, 2):
        header, path = parts[index:index + 2]
        if not header or not path:
            raise Refusal("Invalid Git output.")
        match = re.fullmatch(rb":([0-7]{6}) ([0-7]{6}) ([0-9a-f]+) ([0-9a-f]+) ([A-Z])", header)
        if not match:
            raise Refusal("Unsupported Git output.")
        old_mode, new_mode, old_id, new_id, status = (part.decode("ascii") for part in match.groups())
        entry = {"path_hex": path.hex(), "old_mode": old_mode, "new_mode": new_mode,
                 "old_object": old_id, "new_object": new_id, "status": status}
        entry["id"] = identity("git_entry", entry)
        entries.append(entry)
    repository = run("rev-parse", "--absolute-git-dir").decode("utf-8", "surrogateescape").strip()
    result = {"repository": repository, "commits": commits, "trees": trees, "entries": entries}
    result["identity"] = identity("git_change", result)
    return result
