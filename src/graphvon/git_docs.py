"""Read-only checks for the selected local Git events.

Adoption supplies a reviewed selection and the digest of its method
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

from .contracts import Refusal, content_digest, parse_json
from .draft_contracts import plain_heading, scan_markdown
from .issue_contracts import digest, obj, relative_path, strings, text


EVENTS = ("pre-commit", "commit-msg")
ACTION_EVENTS = frozenset({"edit", *EVENTS, "send", "integrate"})
ADOPTION_TRANSITION_VERSION = 1
SHARED_GIT_VERSION = 1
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
    if not isinstance(profile, dict) or type(profile.get("version")) is not int or profile["version"] not in (1, 2):
        raise ValueError("Unsupported documentation profile. Verify the selected version and retry.")
    if profile.get("root") != str(root):
        raise ValueError("Documentation profile belongs to another checkout. Verify adoption here.")
    try:
        _validate_bindings(profile)
        _validate_rules(profile)
        validate_pre_action(profile.get("pre_action", {}))
    except (Refusal, KeyError, TypeError, UnicodeError):
        raise ValueError("Invalid documentation profile. Verify its rules and bindings, then retry.") from None


def validate_pre_action(selection: dict) -> None:
    """Validate the optional selection, also copied unchanged into a v1 profile."""
    if not isinstance(selection, dict) or selection.keys() - ACTION_EVENTS:
        raise Refusal("Invalid pre-action selection.")
    for action, binding in selection.items():
        obj(binding, {"scope", "operation", "authority", "authority_sha256"},
            {"completion"} if action == "integrate" else set())
        if _line(binding["scope"]) == "*":
            raise Refusal("Choose a concrete pre-action scope.")
        _line(binding["operation"])
        path = _line(binding["authority"])
        if not Path(path).is_absolute() or os.path.normpath(path) != path:
            raise Refusal("Select an absolute authority file.")
        digest(binding["authority_sha256"])
        if "completion" in binding:
            completion = obj(binding["completion"], {"submission", "inventory", "inventory_sha256"})
            for name in ("submission", "inventory"):
                location = _line(completion[name])
                if not Path(location).is_absolute() or os.path.normpath(location) != location:
                    raise Refusal("Select absolute completion inputs.")
            digest(completion["inventory_sha256"])


def action_subject(root: Path, action: str, material: object) -> str:
    """Identify exact action inputs, without granting permission or executing them."""
    if action not in ACTION_EVENTS:
        raise ValueError("Unsupported pre-action event.")
    return content_digest({"root": str(root), "action": action, "material": material})


def git_subject(root: Path, event: str, message: Path | None = None) -> str:
    """Observe the actual Git index, including Git's temporary partial-commit index."""
    if event in (*EVENTS, "integrate"):
        material = {
            "head": _git(root, "rev-parse", "--revs-only", "HEAD").hex(),
            "index": _git(root, "ls-files", "--stage", "-z").hex(),
        }
        if event == "integrate":
            merge = _git_path(root, "MERGE_HEAD")
            try:
                material["merge_heads"] = _ordinary(merge).hex()
            except FileNotFoundError:
                material["merge_heads"] = None
        if event == "commit-msg":
            if message is None:
                raise ValueError("Supply the actual commit message file.")
            material["message"] = _ordinary(Path(os.path.abspath(root / message))).hex()
    else:
        raise ValueError("Unsupported Git authority event.")
    return action_subject(root, event, material)


def _revision_files(root: Path, profile: dict, revision: str, sources: list[str]) -> dict[str, str]:
    names = {profile["method"], *profile["templates"].values()}
    names.update(sources)
    revision = _git(root, "rev-parse", "--verify", "--end-of-options",
                    revision + "^{tree}").strip().decode("ascii")
    entries = {}
    for row in _git(root, "ls-tree", "-r", "-z", revision, "--", *sorted(names)).split(b"\0"):
        if not row:
            continue
        header, name = row.split(b"\t", 1)
        mode, kind, oid = header.split()
        if mode in (b"100644", b"100755") and kind == b"blob":
            entries[os.fsdecode(name)] = oid.decode("ascii")
    return entries


def _action_requirements(method, binding: dict) -> tuple[dict, set[str]]:
    from .method import Facts, resolve

    pending = resolve(method, binding["scope"], Facts({}, {}, {}, {}))
    relevant = {key: result for key, result in pending.results.items()
                if binding["operation"] in result.operations}
    sources = {result.requirement.source for result in relevant.values()}
    sources.update(method.practices[result.selected].source for result in relevant.values()
                   if result.selected is not None)
    return relevant, sources


def _action_source_paths(root: Path, profile: dict, action: str) -> set[str]:
    from .method import parse_method

    source = _ordinary(root / profile["method"])
    _check_method(source, profile["method_sha256"])
    _, names = _action_requirements(parse_method(source.decode("utf-8")), profile["pre_action"][action])
    return {_project_path(profile["sources"][name]["path"]) for name in names}


def check_action(root: Path, action: str, subject: str, *, revision: str | None = None,
                 patch: tuple[Path, str] | None = None) -> dict:
    """Read the project's selected authority before an action; never perform it.

    A missing selection is inactive, not a checked action. The profile's owner
    selects a stable authority descriptor whose approval file is refreshed by
    the project's decision owner. Digests establish consistency, not authority.
    Sources and materials are observed again on every call. Commit events also
    check the effective index; a supplied revision checks the outgoing tree.
    A native edit caller may supply (cwd, command) for the existing exact
    template-restoration route. Its index is a reference, never authority.
    These reads provide no lock, client interception or server-side protection.
    """
    try:
        if action not in ACTION_EVENTS:
            raise ValueError("Unsupported pre-action event.")
        profile = read_action_profile(root)
        if profile is None:
            return {"status": "inactive", "problems": []}
        binding = profile.get("pre_action", {}).get(action)
        if binding is None:
            return {"status": "inactive", "problems": []}
        digest(subject)
        repair = {}
        if patch is not None:
            from .ai_docs import _verified_repair
            from .hook import patch_subject

            if (action != "edit" or revision is not None or not isinstance(patch, tuple) or len(patch) != 2
                    or patch_subject(patch[0], root, patch[1]) != subject):
                raise Refusal("The native patch does not match the selected action.")
            repair = _verified_repair(root, profile, *patch)
        observed = {}
        git_directories = tuple(map(Path, os.fsdecode(_git(
            root, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir"
        )).splitlines()))

        def read(path: Path) -> bytes:
            data = _ordinary(path)
            observed[path] = data
            return data

        def private_file(location: str) -> Path:
            path = Path(_line(location))
            if (not path.is_absolute() or path.is_relative_to(root)
                    or any(path.is_relative_to(directory) for directory in git_directories)
                    or path.resolve(strict=True) != path or path.stat().st_nlink != 1):
                raise Refusal("Keep project authority outside editable project material.")
            return path

        authority = read(private_file(binding["authority"]))
        if sha256(authority).hexdigest() != binding["authority_sha256"]:
            raise ValueError("Authority changed or was withdrawn. Ask its owner to reassess and rebind it.")
        descriptor = obj(parse_json(authority.decode("utf-8")), {"version", "approval"})
        if type(descriptor["version"]) is not int or descriptor["version"] != 1:
            raise Refusal("Unsupported authority descriptor.")
        approval = private_file(descriptor["approval"])
        if approval == Path(binding["authority"]):
            raise Refusal("Keep the approval separate from its descriptor.")
        value = obj(parse_json(read(approval).decode("utf-8")),
                    {"version", "decision", "subject", "mechanisms", "evidence"})
        if value["decision"] != "admit":
            raise Refusal("Current authority does not admit this action.")
        if type(value["version"]) is not int or value["version"] != 1 or value["subject"] != subject:
            raise ValueError("Authority does not cover the current action material. Reassess before retrying.")
        from .method import Evidence, Facts, parse_method, resolve

        source = read(root / profile["method"])
        _check_method(source, profile["method_sha256"])
        method = parse_method(source.decode("utf-8"))
        if not isinstance(value["mechanisms"], dict) or not isinstance(value["evidence"], dict):
            raise Refusal("Invalid method observations.")
        for name, version in value["mechanisms"].items():
            _line(name)
            _line(version)
        # Resolve applicability first. Only source mappings used by this action
        # are critical here; other project operations keep their own checks.
        relevant, names = _action_requirements(method, binding)
        if not isinstance(profile.get("sources", {}), dict):
            raise Refusal("Invalid source mappings.")
        sources = {}
        for name in names:
            record = obj(profile.get("sources", {}).get(name), {"path", "sha256", "revision"})
            path = _project_path(record["path"])
            digest(record["sha256"])
            if sha256(read(root / path)).hexdigest() != record["sha256"]:
                raise ValueError("A required source changed. Reassess its authority before retrying.")
            sources[name] = _line(record["revision"])
        facts = Facts(sources, value["mechanisms"], {key: subject for key in relevant},
                      {key: Evidence(**row) for key, row in value["evidence"].items() if key in relevant})
        result = resolve(method, binding["scope"], facts)
        problems = []
        if binding["operation"] not in result.available:
            problems.append("The selected method holds this action. Reconcile its requirements and current evidence.")
        for key, name in profile["templates"].items():
            _bound_template(profile, key, repair[name] if name in repair else read(root / name))
        for event, handler in profile["handlers"].items():
            path = Path(handler["path"])
            if (path != _git_path(root, "hooks/" + event) or not os.access(path, os.X_OK)
                    or sha256(read(path)).hexdigest() != handler["sha256"]):
                raise Refusal("A required native Git handler is unavailable or changed.")
        paths = [profile["sources"][name]["path"] for name in sources]
        index = (_revision_files(root, profile, revision, paths) if revision is not None else
                 _index(root, profile, extra=paths) if action in (*EVENTS, "integrate") else None)
        if index is not None:
            problems.extend(check_materials(root, profile, index))
            for name in sources:
                record = profile["sources"][name]
                if sha256(_project_file(root, record["path"], index)).hexdigest() != record["sha256"]:
                    raise ValueError("A required source differs in the proposed tree. Reassess before retrying.")
        if "completion" in binding:
            from .evidence_check import completion_decision

            selection = binding["completion"]
            completion = completion_decision(selection["submission"], selection["inventory"],
                                             selection["inventory_sha256"], cwd=root)
            if completion["decision"] != "allow":
                problems.append("The selected current completion check holds integration. Reconcile its remaining obligations.")
        if read_action_profile(root) != profile or any(_ordinary(path) != data for path, data in observed.items()):
            raise ValueError("Action prerequisites changed during the check. Read current authority and retry.")
        if patch is not None and (patch_subject(patch[0], root, patch[1]) != subject
                                  or _verified_repair(root, profile, *patch) != repair):
            raise ValueError("The patch or its restoration reference changed. Reassess and retry.")
        return {"status": "held" if problems else "checked", "problems": problems}
    except (ImportError, OSError, RuntimeError, Refusal, ValueError, TypeError, KeyError):
        # Project facts and failures can contain private paths or source text.
        return {"status": "held", "problems": [
            "Current action authority or required material is missing, changed or invalid. "
            "Ask its owner to reconcile the selected method, source bindings and authority, then retry."
        ]}


def _validate_bindings(profile: dict) -> None:
    _project_path(profile["method"])
    digest(profile["method_sha256"])
    if not isinstance(profile["templates"], dict):
        raise Refusal("Invalid template selection.")
    for key, path in profile["templates"].items():
        _line(key)
        _project_path(path)
    handlers = profile["handlers"]
    if not isinstance(handlers, dict) or handlers.keys() - set(EVENTS):
        raise Refusal("Unknown Git event selection.")
    if profile["version"] == 1:
        if set(handlers) != set(EVENTS) or "selected_events" in profile or "project_templates" in profile:
            raise ValueError("Verify the required pre-commit and commit-msg handler bindings.")
    else:
        templates = profile["project_templates"]
        if (profile["selected_events"] != sorted(handlers)
                or not isinstance(templates, dict) or templates.keys() - profile["templates"].keys()
                or ("shared_git" in profile and set(handlers) != set(EVENTS))
                or set(profile.get("pre_action", {})).intersection(EVENTS) - handlers.keys()):
            raise Refusal("Inconsistent selected events or project template bindings.")
        for expected in templates.values():
            digest(expected)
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


def read_action_profile(root: Path) -> dict | None:
    """Read the current selection after verifying its retained adoption claim.

    Unclaimed project profiles remain usable; unclaimed absence returns None.
    A retained claim requires its exact installed profile and current owner,
    even when the proposed action is no longer selected. This is read-only:
    it neither renews an assignment nor changes a historical recovery record.
    Unresolved ownership raises ValueError without disclosing private paths.
    """
    try:
        root = _checkout(root)
        directory = Path(os.fsdecode(_git(root, "rev-parse", "--absolute-git-dir")).removesuffix("\n"))
        path = _git_path(root, _PROFILE)
        state = directory / "graphvon/adoption/state.json"
        try:
            _ordinary(state)
        except FileNotFoundError:
            # Independent project profiles do not require an adoption reader
            # when the checkout has no recovery record to interpret.
            try:
                profile = _read_profile(root, path)
            except _MissingProfile:
                profile = None
            try:
                _ordinary(state)
            except FileNotFoundError:
                return profile
            raise Refusal("A recovery claim appeared during observation.")
        from .adoption_state import Journal, identity, read

        journal = Journal(root, directory, recover_release=True)
        claim = journal.entries.get("profile")

        def verify() -> None:
            if claim is None:
                return
            if journal.release_change is not None:
                raise Refusal("A profile release change is pending.")
            if path != directory / _PROFILE:
                raise Refusal("The profile location changed.")
            if journal.legacy:
                # Version 1 has no publication stamps. Preserve its exact
                # read contract without granting migration or write authority.
                if (claim.owner != "graphvon" or claim.phase != "installed" or claim.target != _PROFILE
                        or identity(read(path)) != claim.installed):
                    raise Refusal("The historical profile claim does not match.")
            else:
                journal.check_profile()

        verify()
        try:
            profile = _read_profile(root, path)
        except _MissingProfile:
            profile = None
        verify()
        if Journal(root, directory, recover_release=True).binding != journal.binding:
            raise Refusal("The profile owner changed during observation.")
        return profile
    except (ImportError, OSError, RuntimeError, Refusal, TypeError, KeyError):
        raise ValueError("Current profile ownership or material is unavailable or changed. "
                         "Reconcile the checkout's adoption record and exact profile before retrying.") from None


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


def _index(root: Path, profile: dict, *, extra: list[str] | tuple[str, ...] = ()) -> dict[str, str]:
    """Map selected ordinary files in the proposed tree to their blob IDs."""
    names = {profile["method"], *profile["templates"].values()}
    names.update(rule["path"] for rule in profile["documents"])
    names.update(extra)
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


def _bound_template(profile: dict, key: str, content: bytes) -> None:
    expected = profile.get("project_templates", {}).get(key)
    if expected is not None and sha256(content).hexdigest() != expected:
        raise ValueError("Project template changed. Restore the reviewed file or rebind its digest.")
    _check_template(content)


def check_materials(root: Path, profile: dict, index: dict[str, str] | None) -> list[str]:
    """Check the method and templates for an already validated selection."""
    problems = []
    name = profile["method"]
    try:
        _check_method(_project_file(root, name, index), profile["method_sha256"])
    except ValueError as error:
        problems.append(f"Method {name}. {error}")
    for key, name in profile["templates"].items():
        try:
            _bound_template(profile, key, _project_file(root, name, index))
        except ValueError as error:
            problems.append(f"Required template {key} ({name}). {error}")
    return problems


def _setup(root: Path, profile: dict, index: dict[str, str] | None) -> list[str]:
    problems = check_materials(root, profile, index)
    for event, choice in select_hooks(root, verified=profile["handlers"]).items():
        if event in profile["handlers"] and choice.action != "reuse":
            problems.append(f"Required {event} handler. {choice.reason}")
    return problems


def check_setup(root: Path, *, staged: bool = False) -> list[str]:
    """Return setup gaps only. Use the working files unless checking a Git commit."""
    try:
        profile = read_profile(root)
        root = Path(profile["root"])
        if "shared_git" in profile:
            if _shared_profile(root) != profile:
                return ["Shared Git selection is incomplete. Verify the common and local records."]
        elif b"\0\0worktree " in _git(root, "worktree", "list", "--porcelain", "-z"):
            from .adoption_state import Journal

            directory = _git(root, "rev-parse", "--absolute-git-dir").removesuffix(b"\n")
            local = Journal(root, Path(os.fsdecode(directory)))
            if local.has_local_launcher():
                return ["Earlier checkout-local Git handler now reaches linked worktrees. Keep its "
                        "interpreter and restore the original layout before withdrawal."]
        return _setup(root, profile, _index(root, profile) if staged else None)
    except (ImportError, OSError, Refusal):
        return ["Cannot verify Git recovery state. Check the worktree and its recorded handlers."]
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


def _shared_profile(root: Path, event: str | None = None) -> dict | None:
    """Only an intact common claim and no local claim can establish inactivity."""
    try:
        from .adoption_state import Journal, SharedPair, read

        paths = _git(root, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir")
        git_dir, common = map(Path, os.fsdecode(paths).splitlines())
        registrations = _git(root, "worktree", "list", "--porcelain", "-z").split(b"\0\0")
        if (not any(row.startswith(b"worktree " + os.fsencode(root) + b"\0") for row in registrations)
                or _git_path(root, _PROFILE) != git_dir / _PROFILE
                or any(_git_path(root, "hooks/" + name) != common / "hooks" / name for name in EVENTS)
                or b"core.hookspath" in _git(root, "config", "--list", "--name-only", "-z").lower().split(b"\0")):
            raise Refusal("Cannot establish the registered default Git route.")
        pair = SharedPair(common)
        pair.check_slots()
        if not pair.entries:
            raise Refusal("Missing common record.")
        executor = pair.entries[EVENTS[0]].choice
        if event:
            from .adopt import Runtime

            if (Runtime.selected().git_identity() != executor
                    or read(common / "hooks" / event) is None):
                raise Refusal("The shared executor or event changed.")
        local = Journal(root, git_dir)
        if not pair.selected(local):
            if "profile" in local.entries or read(git_dir / _PROFILE) is not None:
                raise Refusal("Unresolved local profile.")
            return None
        if pair.phase != "installed":
            raise Refusal("Incomplete shared transition.")
        profile = _read_profile(root, git_dir / _PROFILE)
        if profile.get("shared_git") != executor:
            raise Refusal("Unexpected profile binding.")
        if event is None:
            # Setup and the patch client may run in a different environment.
            # Inspect the recorded files only after checking profile ownership.
            # Never start a command from a recovery record or project input.
            from .adopt import Runtime

            command = profile["shared_executor"]
            python, package = Path(command["python"]), Path(command["package"])
            if (not python.is_absolute() or python.parent.name != "bin"
                    or not package.is_relative_to(python.parent.parent) or package.resolve() != package):
                raise Refusal("Invalid shared executor paths.")
            recorded = Runtime(pair.entries[EVENTS[0]].version, package, str(python))
            if recorded.git_identity() != executor:
                raise Refusal("Shared executor changed.")
        return profile
    except (ImportError, OSError, RuntimeError, Refusal, TypeError, ValueError, KeyError):
        raise ValueError("Shared Git binding unavailable or changed. Check the executor, its PyYAML "
                         "installation, worktree, profile and recovery records before retry.") from None


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["integrate"]:
        return _integration()
    shared = args[:1] == ["--shared"]
    if shared:
        args = args[1:]
    if args != ["pre-commit"] and not (len(args) == 2 and args[0] == "commit-msg"):
        print("Expected pre-commit or commit-msg with a message file.", file=sys.stderr)
        return 2
    event = args[0]
    warnings = []
    try:
        root = _checkout(Path.cwd())
        current = read_action_profile(root)
        if shared:
            profile = _shared_profile(root, event)
            if profile != current:
                raise ValueError("The shared profile changed during the check. Reconcile adoption before retrying.")
            if profile is None:
                print(f"graphvon {event}: inactive. No shared selection in this checkout.", file=sys.stderr)
                return 0
        elif _inactive_during_transition(root, event):
            selected = current.get("pre_action", {}) if current is not None else {}
            if set(EVENTS).intersection(selected):
                raise ValueError("A selected critical Git check is inactive during transition. Reconcile adoption before retrying.")
            print(f"graphvon {event}: inactive during an incomplete transition. Verify or resume adoption.",
                  file=sys.stderr)
            return 0
        else:
            path = _git_path(root, _PROFILE)
            profile = current
            if profile is None:
                if not _inherited_hook(root, path, event):
                    raise _MissingProfile("Missing documentation profile. Verify adoption in this checkout.")
                print(f"graphvon {event}: inactive. This checkout has no selection for the inherited hook.",
                      file=sys.stderr)
                return 0
            if "shared_git" in profile:
                raise ValueError("Use the selected shared Git pair for this profile.")
        if event not in profile["handlers"]:
            raise ValueError("Git event is outside the selected profile. Verify the effective hook slot.")
        index = _index(root, profile)
        problems = _setup(root, profile, index)
        if not problems and event in profile.get("pre_action", {}):
            message = Path(args[1]) if event == "commit-msg" else None
            subject = git_subject(root, event, message)
            result = check_action(root, event, subject)
            problems.extend(result["problems"])
            if result["status"] != "checked" and not problems:
                problems.append("The selected action check did not run. Restore its current binding.")
            if git_subject(root, event, message) != subject:
                problems.append("Git action material changed during the check. Reassess and retry.")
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


def _integration() -> int:
    """An on-demand check usable by an admitted native integration caller.

    No merge or hosting configuration is changed. The caller must run this
    before integration and preserve the checked index and parents through it.
    """
    import json

    try:
        root = _checkout(Path.cwd())
        subject = git_subject(root, "integrate")
        result = check_action(root, "integrate", subject)
        if result["status"] == "inactive":
            result = {"status": "held", "problems": ["Select and verify a project integration check before relying on it."]}
        if git_subject(root, "integrate") != subject:
            result = {"status": "held", "problems": ["Integration inputs changed during the check. Reassess and retry."]}
    except (OSError, ValueError, Refusal):
        result = {"status": "held", "problems": ["Integration inputs are unavailable. Reconcile the current checkout."]}
    result["enforcement"] = "on-demand; native caller coverage must be verified separately"
    print(json.dumps(result))
    return 0 if result["status"] == "checked" else 1


if __name__ == "__main__":
    raise SystemExit(main())
