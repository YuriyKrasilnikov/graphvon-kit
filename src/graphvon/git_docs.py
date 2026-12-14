"""Read-only checks for the local pre-commit and commit-msg pair.

Adoption supplies a reviewed version-1 selection and the digest of its method
source. Only the selected paths and rules apply. A matching setup says nothing
about invocation, document accuracy or the authority to install a handler.

For example, select {"path": "README.md", "headings": ["Installation"]} in
documents for a plain Markdown ATX heading. Set message.required_sections to
["Why"] for a nonempty "Why: ..." section after the subject. Document and
message rules block by default and can specify "action": "warn" separately.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import stat
import subprocess
import sys
from typing import Literal
from unicodedata import category
from urllib.parse import urlsplit, uses_netloc

from .contracts import Refusal, parse_json
from .draft_contracts import plain_heading, scan_markdown
from .issue_contracts import digest, obj, relative_path, strings, text


EVENTS = ("pre-commit", "commit-msg")
ADOPTION_TRANSITION_VERSION = 1
_PROFILE = "graphvon/adoption/profile.json"
_SCISSORS = b"------------------------ >8 ------------------------\n"


def _git(root: Path, *args: str, data: bytes = b"") -> bytes:
    # Inherit Git's index, including the temporary index for a partial commit.
    env = {**os.environ, "GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1",
           "GIT_OPTIONAL_LOCKS": "0"}
    try:
        return subprocess.run(
            ["git", "--literal-pathspecs", *args], cwd=root, env=env, input=data,
            capture_output=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        raise ValueError("Git inspection failed. Check the checkout and index, then retry.") from None


def _checkout(root: Path) -> Path:
    try:
        root = root.resolve(strict=True)
    except (OSError, RuntimeError):
        raise ValueError("Cannot resolve the project root. Check the checkout and retry.") from None
    if _git(root, "rev-parse", "--show-toplevel") != os.fsencode(root) + b"\n":
        raise ValueError("Run the documentation check at the Git checkout root.")
    return root


def _git_path(root: Path, name: str) -> Path:
    raw = _git(root, "rev-parse", "--git-path", name).removesuffix(b"\n")
    return Path(os.path.abspath(root / os.fsdecode(raw)))


def _ordinary(path: Path) -> bytes:
    if path.resolve() != path or not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("Expected an ordinary file without symbolic links.")
    return path.read_bytes()


def _line(value: str) -> str:
    if not text(value).isprintable() or value.strip() != value:
        raise Refusal("Expected a single line.")
    value.encode("utf-8")
    return value


def _project_path(value: str) -> str:
    path = relative_path(_line(value))
    if ".git" in Path(path).parts:
        raise Refusal("Expected a project file.")
    return path


def validate_profile(profile: dict, root: Path) -> None:
    """Check a projected or installed profile without I/O. Raise ValueError on invalid input."""
    if not isinstance(profile, dict) or type(profile.get("version")) is not int or profile["version"] != 1:
        raise ValueError("Unsupported documentation profile. Verify the selected version and retry.")
    if profile.get("root") != str(root):
        raise ValueError("Documentation profile belongs to another checkout. Verify adoption here.")
    try:
        _validate_bindings(profile)
        _validate_rules(profile)
    except (Refusal, KeyError, TypeError, UnicodeError):
        raise ValueError("Invalid documentation profile. Verify its rules and bindings, then retry.") from None


def _validate_bindings(profile: dict) -> None:
    _project_path(profile["method"])
    digest(profile["method_sha256"])
    if not isinstance(profile["templates"], dict):
        raise Refusal("Invalid template selection.")
    for key, path in profile["templates"].items():
        _line(key)
        _project_path(path)
    handlers = profile["handlers"]
    if not isinstance(handlers, dict) or set(handlers) != set(EVENTS):
        raise ValueError("Verify the required pre-commit and commit-msg handler bindings.")
    for handler in handlers.values():
        path = _line(handler["path"])
        if not Path(path).is_absolute() or os.path.normpath(path) != path:
            raise Refusal("Invalid hook path.")
        digest(handler["sha256"])


def _validate_rules(profile: dict) -> None:
    seen = set()
    if not isinstance(profile["documents"], list):
        raise Refusal("Invalid document selection.")
    for index, rule in enumerate(profile["documents"]):
        obj(rule, {"path", "headings"}, {"action"})
        path = _project_path(rule["path"])
        if path in seen:
            raise Refusal("Duplicate document selection.")
        seen.add(path)
        for position, heading in enumerate(strings(rule["headings"])):
            try:
                plain_heading(_line(heading))
            except Refusal:
                raise ValueError(
                    f"Invalid documents[{index}].headings[{position}]. "
                    "Use a plain single-line heading without Markdown formatting and preview again."
                ) from None
    message = obj(profile["message"], {"subject_required", "required_sections"}, {"action"})
    if type(message["subject_required"]) is not bool:
        raise Refusal("Invalid subject rule.")
    for index, section in enumerate(strings(message["required_sections"])):
        try:
            if ":" in _line(section):
                raise Refusal("Use section names without colons.")
        except Refusal:
            raise ValueError(
                f"Invalid message.required_sections[{index}]. Use a single line without colons."
            ) from None
    for rule in [*profile["documents"], message]:
        if rule.get("action", "block") not in ("block", "warn"):
            raise Refusal("Unknown response to a violation.")


class _MissingProfile(ValueError):
    """Only an absent profile can belong to an unselected checkout."""


def read_profile(root: Path) -> dict:
    """Read this worktree's selection or raise ValueError without leaking local paths."""
    root = _checkout(root)
    return _read_profile(root, _git_path(root, _PROFILE))


def _read_profile(root: Path, path: Path) -> dict:
    profile = _profile_data(path)
    validate_profile(profile, root)
    return profile


def _profile_data(path: Path) -> dict:
    try:
        return parse_json(_ordinary(path).decode("utf-8"))
    except FileNotFoundError:
        raise _MissingProfile("Missing documentation profile. Verify adoption in this checkout.") from None
    except (OSError, RuntimeError, UnicodeError, Refusal):
        raise ValueError("Invalid documentation profile. Verify its rules and bindings, then retry.") from None


@dataclass(frozen=True)
class HookChoice:
    path: Path
    action: Literal["propose", "reuse", "resolve"]
    reason: str


def select_hooks(root: Path, *, verified: dict | None = None) -> dict[str, HookChoice]:
    """Inspect each slot. The caller supplies independently verified equivalents.

    Supply the approved path and sha256 per event, including an owner's existing
    connection when verified. Never infer equivalence from an occupied slot.
    """
    root = _checkout(root)
    choices = {}
    for event in EVENTS:
        path = _git_path(root, "hooks/" + event)
        binding = (verified or {}).get(event)
        try:
            if binding is not None and binding["path"] != str(path):
                reason = "Git hook location changed. Reconcile core.hooksPath with the hook owner."
            elif path.resolve() != path:
                reason = "Linked hook path. Ask its owner to verify a supported connection."
            elif not stat.S_ISREG(path.lstat().st_mode) or not os.access(path, os.X_OK):
                reason = "Expected an executable hook file. Ask its owner to restore the connection."
            elif binding is None:
                reason = "Occupied slot. Ask its owner to verify equivalence or provide a connection."
            elif sha256(path.read_bytes()).hexdigest() != binding["sha256"]:
                reason = "Hook changed. Ask its owner to verify the current handler."
            else:
                choices[event] = HookChoice(path, "reuse", "Matches the verified handler.")
                continue
        except FileNotFoundError:
            choices[event] = HookChoice(path, "propose", "Missing hook. Connect the selected handler.")
            continue
        except (OSError, RuntimeError, KeyError, TypeError):
            reason = "Cannot verify the hook. Check the binding and access with its owner."
        choices[event] = HookChoice(path, "resolve", reason)
    return choices


def _index(root: Path, profile: dict) -> dict[str, str]:
    """Map selected ordinary files in the proposed tree to their blob IDs."""
    names = {profile["method"], *profile["templates"].values()}
    names.update(rule["path"] for rule in profile["documents"])
    # A comparison to the empty tree includes unchanged paths even with no
    # HEAD. Unlike ls-files, it can exclude intent-to-add placeholders. Git
    # computes the repository's empty tree ID without writing an object.
    empty = _git(root, "hash-object", "-t", "tree", "--stdin").strip().decode("ascii")
    raw = _git(root, "diff", "--cached", "--raw", "--no-abbrev", "--no-renames",
               "--no-ext-diff", "--no-textconv", "--ita-invisible-in-index",
               "-z", empty, "--", *sorted(names))
    entries = {}
    fields = iter(raw.split(b"\0")[:-1])
    for header, filename in zip(fields, fields, strict=True):
        _, mode, _, oid, status = header.split()
        if status == b"A" and mode in (b"100644", b"100755"):
            entries[os.fsdecode(filename)] = oid.decode("ascii")
    return entries


def _project_file(root: Path, name: str, index: dict[str, str] | None) -> bytes:
    if index is None:
        try:
            return _ordinary(root / name)
        except (OSError, RuntimeError, ValueError):
            raise ValueError("Missing or unreadable working file. Restore it and retry.") from None
    if name not in index:
        raise ValueError("Missing from the staged tree. Stage an ordinary file and retry.")
    return _git(root, "cat-file", "blob", index[name])


def _check_method(source: bytes, expected: str) -> None:
    if sha256(source).hexdigest() != expected:
        raise ValueError("Source changed. Refresh the reviewed rules or restore the source and retry.")
    try:
        from .method import parse_method
    except ImportError:
        raise ValueError("Method reader unavailable. Verify the selected Graphvon installation.") from None
    try:
        # Parse exactly the bytes checked above. Selection and acceptance of
        # practices require project facts outside a commit hook.
        parse_method(source.decode("utf-8"))
    except ValueError:
        raise ValueError("Invalid or unsupported method. Verify the selected version and rules.") from None


def _check_template(source: bytes) -> None:
    try:
        content = source.decode("utf-8")
    except UnicodeError:
        raise ValueError("Supply a UTF-8 text template and retry.") from None
    if (not any(c.isprintable() and not c.isspace() for c in content)
            or any(category(c) == "Cc" and not c.isspace() for c in content)):
        raise ValueError("Supply printable text without binary control characters and retry.")


def _setup(root: Path, profile: dict, index: dict[str, str] | None) -> list[str]:
    problems = []
    name = profile["method"]
    try:
        _check_method(_project_file(root, name, index), profile["method_sha256"])
    except ValueError as error:
        problems.append(f"Method {name}. {error}")
    for key, name in profile["templates"].items():
        try:
            _check_template(_project_file(root, name, index))
        except ValueError as error:
            problems.append(f"Required template {key} ({name}). {error}")
    for event, choice in select_hooks(root, verified=profile["handlers"]).items():
        if choice.action != "reuse":
            problems.append(f"Required {event} handler. {choice.reason}")
    return problems


def check_setup(root: Path, *, staged: bool = False) -> list[str]:
    """Return setup gaps only. Use the working files unless checking a Git commit."""
    try:
        profile = read_profile(root)
        root = Path(profile["root"])
        return _setup(root, profile, _index(root, profile) if staged else None)
    except ValueError as error:
        return [str(error)]


def _document(root: Path, rule: dict, index: dict[str, str]) -> list[str]:
    name = rule["path"]
    try:
        content = _project_file(root, name, index).decode("utf-8")
    except UnicodeError:
        return [f"Document {name}. Stage a UTF-8 document and retry."]
    except ValueError as error:
        return [f"Document {name}. {error}"]
    headings = {row["heading"] for row in scan_markdown(content)["headings"]}
    return [f"Document {name} lacks heading '{title}'. Stage the corrected document and retry."
            for title in rule["headings"] if title not in headings]


def _standalone_url(line: str) -> bool:
    # Trailer names can also be syntactically valid URI schemes.
    if any(c.isspace() or not c.isprintable() for c in line):
        return False
    try:
        url = urlsplit(line)
        if url.scheme == "file":
            return url.path.startswith("/")
        if not url.scheme or (url.scheme not in uses_netloc and url.scheme not in ("ssh", "ftps")):
            return False
        # Accessing the port checks its syntax and range.
        _ = url.port
        return bool(url.hostname)
    except ValueError:
        return False


def _message(root: Path, path: Path, rule: dict) -> list[str]:
    try:
        data = _ordinary(Path(os.path.abspath(path)))
        # A verbose editor buffer contains an uncommented diff below Git's
        # scissors line. Find the full line with Git's configured comment
        # prefix before stripspace removes the marker and leaves the diff.
        if _SCISSORS in data:
            marker = _git(root, "stripspace", "--comment-lines", data=_SCISSORS)
            data = b"" if data.startswith(marker) else data.partition(b"\n" + marker)[0]
        lines = _git(root, "stripspace", "--strip-comments", data=data).decode("utf-8").splitlines()
    except (OSError, RuntimeError, ValueError):
        return ["Cannot read the proposed commit message. Check its file and UTF-8 encoding, then retry."]
    required = rule["required_sections"]
    found = set()
    problems = []
    if rule["subject_required"] and (not lines or any(lines[0].startswith(s + ":") for s in required)):
        problems.append("Missing commit subject. Supply a subject before the sections and retry.")
    current = None
    for line in lines:
        label, marker, body = line.partition(":")
        if marker and label and not label[0].isspace() and (label in required or not _standalone_url(line)):
            # Another label, including a Git trailer, ends an empty section.
            # The colon in a standalone URL belongs to the content.
            current = label if label in required else None
        else:
            body = line
        if current and body.strip():
            found.add(current)
    for section in required:
        if section not in found:
            problems.append(f"Missing commit section '{section}'. Supply '{section}: ...' and retry.")
    return problems


def _inactive_during_transition(root: Path, event: str) -> bool:
    """Only adoption can confirm this exact hook belongs to an incomplete pair."""
    try:
        from .adoption_state import pending_git_transition
        return pending_git_transition(root, event) is True
    except Exception:
        # Standalone checks and unreadable recovery state retain enforcement.
        return False


def _registered_owner(root: Path, common: Path, owner: Path) -> bool:
    if not owner.is_absolute() or owner == root:
        return False
    records = _git(root, "worktree", "list", "--porcelain", "-z").split(b"\0\0")
    primary = records[0].split(b"\0")
    if (b"bare" in primary
            or not any(row.startswith(b"worktree " + os.fsencode(root) + b"\0") for row in records[1:])):
        return False

    # Git can list a separate Git directory as the main worktree. Resolve
    # the candidate's gitfile from the active checkout, without changing cwd.
    entry = owner / ".git"
    listed = primary[0] == b"worktree " + os.fsencode(owner)
    if entry == common:
        return listed
    if not listed and primary[0] != b"worktree " + os.fsencode(common):
        return False
    return (entry.resolve(strict=True) == entry and stat.S_ISREG(entry.lstat().st_mode)
            and _git(root, "rev-parse", "--resolve-git-dir", str(entry)) == os.fsencode(common) + b"\n")


def _inherited_hook(root: Path, path: Path, event: str) -> bool:
    """Confirm a shared hook belongs to the main checkout when the local profile is absent."""
    try:
        from .adoption_state import Journal

        paths = _git(root, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir")
        git_dir, common = map(Path, os.fsdecode(paths).splitlines())
        if git_dir == common or path != git_dir / _PROFILE:
            return False
        if Journal(root, git_dir).entries.keys() & {"profile", *EVENTS}:
            return False

        profile = _profile_data(common / _PROFILE)
        owner = Path(profile["root"])
        validate_profile(profile, owner)
        choice = select_hooks(root, verified=profile["handlers"])[event]
        if choice.path != common / "hooks" / event or choice.action != "reuse":
            return False
        if b"core.hookspath" in _git(root, "config", "--list", "--name-only", "-z").lower().split(b"\0"):
            return False
        if not _registered_owner(root, common, owner):
            return False
        journal = Journal(owner, common)
        if journal.entries.keys() & {"profile", *EVENTS}:
            journal.check_profile()
            handler = journal.entries.get(event)
            if not handler or handler.owner != "graphvon" or handler.target != "hooks/" + event:
                return False
        return True
    except (ImportError, OSError, RuntimeError, ValueError, Refusal, KeyError, TypeError):
        return False


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args != ["pre-commit"] and not (len(args) == 2 and args[0] == "commit-msg"):
        print("Expected pre-commit or commit-msg with a message file.", file=sys.stderr)
        return 2
    event = args[0]
    warnings = []
    try:
        root = _checkout(Path.cwd())
        if _inactive_during_transition(root, event):
            print(f"graphvon {event}: inactive during an incomplete transition. Verify or resume adoption.",
                  file=sys.stderr)
            return 0
        path = _git_path(root, _PROFILE)
        try:
            profile = _read_profile(root, path)
        except _MissingProfile:
            if not _inherited_hook(root, path, event):
                raise
            print(f"graphvon {event}: inactive. This checkout has no selection for the inherited hook.",
                  file=sys.stderr)
            return 0
        index = _index(root, profile)
        problems = _setup(root, profile, index)
        if not problems:
            rules = profile["documents"] if event == "pre-commit" else [profile["message"]]
            for rule in rules:
                issues = (_document(root, rule, index) if event == "pre-commit"
                          else _message(root, Path(args[1]), rule))
                if rule.get("action") == "warn":
                    warnings.extend(issues)
                else:
                    problems.extend(issues)
    except ValueError as error:
        problems = [str(error)]
    except OSError:
        problems = ["Cannot inspect this checkout. Verify access and retry."]
    if warnings:
        print(f"graphvon {event}: warning", *warnings, sep="\n", file=sys.stderr)
    if problems:
        print(f"graphvon {event}: blocked", *problems, sep="\n", file=sys.stderr)
        return 1
    if not warnings:
        print(f"graphvon {event}: passed", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
