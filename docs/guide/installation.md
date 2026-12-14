# Install Graphvon 0.3.0

See the [preview notes](../releases/installation-preview.md) for changes and the [0.2.0 notes](../releases/first-release.md) for the earlier release. Keep the old checkout, version 1 journal, environment and inputs intact. Use a separate clean checkout for version 2 installation records. No Graphvon source checkout is needed.

Use Bash, Git, tar, sha256sum, cmp, Python 3.11 or later and uv. Use the Codex CLI for client checks. The starter assumes one worktree, no Git directory overrides and free default hook slots. A repository without a first commit is fine. Local documentation work needs no remote, token or Issue unless the project requires one.

Use local Linux storage for the project and its Git directory (`git rev-parse --git-dir`). Both need ordinary single-link files, reliable identity and change times, permissions, directory locking, file and directory sync, same-directory replacement and exclusive hard links. Setup first tries `O_TMPFILE` and `linkat` via `/proc/self/fd`. When unnamed creation is unavailable it can flush a named staging file beside the target and link it exclusively. The two locations can use different routes. A publication failure stops the attempt. Preview performs no test writes. Qualify both locations in a disposable checkout before relying on them.

On 9p (v9fs), a successful 0.2.0 plan can precede an unknown first notice outcome if unnamed creation is unavailable. Preserve the original installation and journal. To try 0.3.0 on the same mounts, use a separate disposable checkout with matching Git directory storage. Follow “Qualify a material-only setup” in the bundle's `release/README.md`. A pass covers only that storage combination.

Use one operator for the journal and staging names. Pause editors, Git, sync tools and settings writers from final preview through inspection, or have all writers participate in the same exclusive `flock` on the checkout's Git directory throughout their operations. The lock only coordinates participants. An independent writer can intervene after the final comparison. Matching bytes alone cannot establish ownership.

## Get the right package

Use only a verified release record supplied separately by the maintainer for `v0.3.0`. Obtain `graphvon-0.3.0.tar` and its adjacent `graphvon-0.3.0.tar.sha256`. Stop if the record or either asset is unavailable. A source snapshot lacks `graphvon-0.3.0-py3-none-any.whl`. A companion alone cannot establish origin.

In a fresh Bash shell set these variables. Use absolute paths, keep the inputs stable and stop on any failure.

| Variables | Values |
| --- | --- |
| `expected_version`, `expected_tag`, `expected_revision` | Version, tag and full source commit from the verified record |
| `expected_sha256`, `expected_wheel_sha256` | Archive and wheel SHA-256 from that record, in lowercase hex |
| `archive`, `python_executable`, `project` | Installation tar, installed Python and receiving Git root |
| `work` | Empty private directory outside the checkout, separate from any working installation |

Check the exact checksum line and the archive independently before extraction.

```bash
set -euo pipefail
test "$expected_version" = 0.3.0
test "$expected_tag" = v0.3.0
test "${archive##*/}" = graphvon-0.3.0.tar
test -f "$archive" && test ! -L "$archive" || exit 1
test -f "$archive.sha256" && test ! -L "$archive.sha256" || exit 1
printf '%s  graphvon-0.3.0.tar\n' "$expected_sha256" | cmp - "$archive.sha256"
actual=$(sha256sum < "$archive")
test "${actual%% *}" = "$expected_sha256"
bundle="$work/bundle"
venv="$work/venv"
wheel="$bundle/graphvon-0.3.0-py3-none-any.whl"
mkdir "$bundle"
(
    umask 022
    tar -xf "$archive" -C "$bundle"
)
```

Check format 1, the revision, every component and notice, the extracted inventory and the wheel against the independent digest. The manifest lists the build sources under `build.inputs`. Only the Git launchers use mode 0755 (493). Other files use 0644 (420).

```bash
"$python_executable" -I -B - "$bundle" "$expected_revision" "$expected_wheel_sha256" <<'PY'
import hashlib, json, re, stat, sys
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZipFile

root, revision, wheel_sha = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
wheel = "graphvon-0.3.0-py3-none-any.whl"
roles = {
    "python": [wheel],
    "guides": ["README.md", "release/README.md"],
    "method": ["docs/method/README.md", "docs/method/base.toml"],
    "adopt": [".agents/skills/graphvon-adopt/SKILL.md"],
    "documentation": [".agents/skills/graphvon-documentation/SKILL.md"],
    "templates": ["templates/" + name for name in
                  "README.md task.md decision.md guide.md commit.txt release.md site.md issue.md draft.md".split()],
    "git": ["integrations/git/pre-commit", "integrations/git/commit-msg"],
    "codex": ["integrations/codex/hooks.json"],
}
notices = {key: ["LICENSE"] for key in roles}
notices["python"] = ["src/graphvon/LICENSE"]
names = {name for group in (*roles.values(), *notices.values()) for name in group}
files = {}
for path in root.rglob("*"):
    mode = path.lstat().st_mode
    if stat.S_ISDIR(mode):
        continue
    name = path.relative_to(root).as_posix()
    if (not stat.S_ISREG(mode) or path.stat().st_nlink != 1
            or stat.S_IMODE(mode) != (0o755 if name in roles["git"] else 0o644)):
        raise SystemExit(f"Unexpected file type or mode at {name}")
    files[name] = path.read_bytes()
if files.keys() != names | {"manifest.json"}:
    raise SystemExit("Unexpected bundle inventory")
manifest = json.loads(files["manifest.json"])
if (type(manifest["format"]) is not int or manifest["format"] != 1
        or manifest["version"] != "0.3.0" or manifest["wheel"] != wheel
        or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", revision)
        or manifest["revision"] != revision or manifest["components"] != roles
        or manifest["notices"] != notices):
    raise SystemExit("Check release identity, component roles and notices")
inventory = [{"path": name, "mode": 493 if name in roles["git"] else 420,
              "sha256": hashlib.sha256(files[name]).hexdigest()} for name in sorted(names)]
if manifest["files"] != inventory or hashlib.sha256(files[wheel]).hexdigest() != wheel_sha:
    raise SystemExit("File or wheel mismatch")
terms = files["src/graphvon/LICENSE"]
prefix = "graphvon-0.3.0.dist-info/"
with ZipFile(root / wheel) as package:
    metadata = BytesParser().parsebytes(package.read(prefix + "METADATA"))
    if (metadata.get_all("Name") != ["graphvon"] or metadata.get_all("Version") != ["0.3.0"]
            or not terms.startswith(b"MIT License\n") or not files["LICENSE"].endswith(b"\n\n" + terms)
            or package.read("graphvon/LICENSE") != terms
            or package.read(prefix + "licenses/LICENSE") != files["LICENSE"]):
        raise SystemExit("Check wheel identity and MIT notices")
print(files["LICENSE"].decode())
PY
```

Read the scope and terms before proceeding. The root `LICENSE` covers the Python package and the Graphvon material in all seven companion groups under the same MIT terms as `src/graphvon/LICENSE`. Keep the copyright and permission notice in `.graphvon/GRAPHVON-LICENSE` with copies or substantial portions, including adaptations and embedded hooks. Removal retains that notice. Project content and third-party dependencies keep their own licenses. Preserve any supplemental notices and ask the maintainer for a checked bundle if notices differ. Automatic copying requires this exact notice selection.

## Install the wheel

Use a fresh environment. uv needs a compatible PyYAML distribution (`>=6.0.3,<7`). Add `--offline` with a complete local supply. Keep the absolute interpreter path through `bin/python`, even for a symlink. `-I` excludes the checkout and `PYTHONPATH` from imports. `-B` suppresses bytecode writes.

```bash
test ! -e "$venv"
test ! -L "$venv"
uv venv --no-config --no-python-downloads --python "$python_executable" "$venv"
python="$venv/bin/python"
uv pip install --no-config --no-python-downloads --python "$python" "$wheel"
uv pip check --no-config --no-python-downloads --python "$python"
uv pip freeze --no-config --no-python-downloads --python "$python"
"$python" -I -B - "$venv" <<'PY'
from importlib.metadata import version
from pathlib import Path
import graphvon.adopt, sys
origin = Path(graphvon.adopt.__file__).resolve()
if version("graphvon") != "0.3.0" or not origin.is_relative_to(Path(sys.argv[1]).resolve()):
    raise SystemExit("Wrong Graphvon version or environment")
print(sys.executable, sys.version, origin, version("graphvon"))
PY
```

Keep the interpreter, resolved versions, digests, bundle and inputs for recovery.

## Preview from the Git root

Record the current files, staged changes, active hooks and local settings for comparison. Start with a read-only inventory.

```bash
cd "$project"
"$python" -I -B -m graphvon.adopt plan --bundle "$bundle"
```

Expect a plan with the release version and revision, `items`, `plan_id` and `removal_id`. Compare the checkout, index, hooks and settings with their starting state. They should be unchanged. This preview neither tests new file creation nor runs a hook. It omits the Codex settings inventory, so even success can show a blocked registration under `items.codex.reason`.

**Shared hook slots.** Check `shared_hooks` and `configured_hooks`. Multiple worktrees can share hooks even in the main checkout. With shared slots or a configured `core.hooksPath`, the supplied `pre-commit` and `commit-msg` hooks are unsupported. Their profile and dependent Codex check cannot proceed. Preserve existing hooks. You can still review independent items such as a guide template and its notice. A linked worktree without its own selection can inherit an inactive Git handler from the primary checkout. A damaged local profile needs repair. Check both events independently.

## Select the project profile and Codex inputs

For a **new project**, read `docs/method/README.md` and `docs/method/base.toml` in the bundle. The default setup selects `.graphvon/method.toml`, templates in `.graphvon/templates/`, both skills in `.agents/skills/`, the Git pair and the Codex documentation check. Copying the starter leaves every practice proposed.

To choose a practice before setup, have the method owner record the choice, scope, reason and revision. Keep the original starter. Validate the complete project proposal with `graphvon.method.parse_method(text)` and obtain approval to save it at the selected `method` path. Map each project source in `sources` by key with its project-relative `path`, `revision` and `sha256`. For an already bound method, follow [maintenance](maintenance.md) before editing.

The following creates two private input files outside Git. Use this example when only the user and project hook files apply and no existing bindings need review. Confirm the selected Codex home first. The inventory names the user hook location even if the file is absent. Graphvon reads the project's `.codex/hooks.json` directly.

```bash
profile="$work/selection.json"
codex_settings="$work/codex-input.json"
(
    umask 077
    set -C
    printf '%s\n' '{"version":1}' > "$profile"
    "$python" -I -B - > "$codex_settings" <<'PY'
import json, os
from pathlib import Path
home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
if not home.is_absolute():
    raise SystemExit("Check the selected Codex home.")
print(json.dumps({"version": 1, "settings": {"user": str(home / "hooks.json")}, "reviewed": []}))
PY
)
```

For other setups, list each additional active JSON source in `settings` by scope and distinct absolute path. Omit the reserved `project` key. Have the hook owner review each overlap. Each entry in `reviewed` needs the actual `source` scope, reviewed technical `profile` object, exact `PreToolUse` group as `definition` and its `role`. Keep an `independent` check alongside the documentation check. Reuse a verified `equivalent` without adding a second copy. The private inventory grants no trust.

For an **existing project**, choose the inputs with its owners. For example, if `practice/rules.toml` is an existing compatible method, the following selection in `$profile` requests one guide template and leaves skills and checks out of the setup.

```json
{"version":1,"method":"practice/rules.toml","templates":{"guide":"forms/guide.md"},"skills":{},"handlers":{},"codex":false}
```

Explicit `templates` and `skills` maps select only their entries. Keep local equivalents and unfinished edits. The `documents` and `message` rules specify what to check. Choosing a form alone adds no heading or message requirement.

For Git integration select both events together. Have the hook owner review occupied or shared slots. To reuse an executable equivalent, specify its exact SHA-256 in the event's `handlers` entry. To defer both integrations, select `"handlers":{}` and `"codex":false` as above. Preserve existing pre-push and assignment checks.

## Apply the reviewed plan

Coordinate writers before this final preview. Run from the same Git root. If you deferred Codex and supplied no inventory, omit `--codex-settings` and its argument throughout.

```bash
inputs=(--bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings")
"$python" -I -B -m graphvon.adopt plan "${inputs[@]}"
```

Review `matching_installation`, `same_release`, version, revision, method decisions, `unmapped` and each item's owner, action, reason, `requires`, directories and recovery effects. Stop on a mismatch or a legacy record. Resolve holds with their owners. An unrelated hold can leave an independent selection available.

Pause other writers from the final plan through inspection. Keep existing controls in force. Use `--coordinated` only after establishing this window for settings replacement, deletion, restoration or cleanup. The flag cannot stop another writer. Choose **one** example and enter the current `plan_id` only after approval. A changed input or retry needs a fresh preview and decision.

**First partial copy.** On a fresh starter selection obtain approval for both `license` and `template:guide`. If only the template is approved, stop. Omitting the required notice leaves the template blocked.

```bash
read -r -p 'Approved plan_id> ' plan_id
apply_rc=0
apply_report=$("$python" -I -B -m graphvon.adopt apply "${inputs[@]}" --plan "$plan_id" --only license --only template:guide 2>&1) || apply_rc=$?
printf '%s exit %s\n%s\n' apply "$apply_rc" "$apply_report"
case "$apply_rc" in
    0|1) ;;
    *) exit "$apply_rc" ;;
esac
```

Expect both keys in `results`. Compare `.graphvon/templates/guide.md` with `templates/guide.md` in the bundle. A later copy can use `--only template:guide` alone when a fresh plan shows the notice already bound and `unchanged`.

**Full setup.** With approval for the entire selection and the coordinated window in effect, keep the supplied Git pair together. This example also covers an approved extension of existing project settings.

```bash
read -r -p 'Approved plan_id> ' plan_id
apply_rc=0
apply_report=$("$python" -I -B -m graphvon.adopt apply "${inputs[@]}" --plan "$plan_id" --coordinated 2>&1) || apply_rc=$?
printf '%s exit %s\n%s\n' apply "$apply_rc" "$apply_report"
case "$apply_rc" in
    0|1) ;;
    *) exit "$apply_rc" ;;
esac
```

Keep the report and exit status together. Exit 0 with `done` covers the requested items. Exit 1 with `incomplete` can leave changes in place. Inspect `results`, `blocked`, `unmapped`, files and journal before any retry. On exit 2 look for `unavailable` and `reason` on standard error or a usage diagnostic for invalid arguments. The examples capture both streams for inspection. Stop on an unexpected status, missing report or error. A successful `plan` returns the preview and can still list blocked items.

Check the notice after either successful starter example. The project's own license stays in place.

```bash
cmp "$bundle/LICENSE" .graphvon/GRAPHVON-LICENSE
```

**Verify the entire selection.** Keep the original inputs. After the first partial copy expect exit 1 with `incomplete` and the omitted method in `gaps`, even when apply returned 0. For the full starter require exit 0 with `prepared` and empty `gaps`, `unmapped` and `setup`. This block preserves the shell for inspection on either result under `set -e`.

```bash
verify_rc=0
verify_report=$("$python" -I -B -m graphvon.adopt verify "${inputs[@]}" 2>&1) || verify_rc=$?
printf '%s exit %s\n%s\n' verify "$verify_rc" "$verify_report"
case "$verify_rc" in
    0|1) ;;
    *) exit "$verify_rc" ;;
esac
"$python" -I -B -c 'import json, sys
result = json.load(sys.stdin)
gaps, unmapped, setup = result["gaps"], result["unmapped"], result["setup"]
if not (isinstance(gaps, dict) and isinstance(unmapped, list) and isinstance(setup, list)):
    raise SystemExit("Invalid verification report")
expected = ("1", "incomplete") if gaps or unmapped or setup else ("0", "prepared")
if (sys.argv[1], result["status"]) != expected:
    raise SystemExit("Unexpected verification result")' "$verify_rc" <<<"$verify_report"
```

Inspect `execution`. A prepared setup can still be `unobserved`. With `verify --observations`, `observed examples` covers only the supplied events for that binding. Trust and actual handler decisions need independent checks. Preview again before any further change.

After interruption or an unknown effect, follow [maintenance and recovery](maintenance.md) before retrying.

Before an authorized first commit with the Git checks, review the staged method and all required templates. Include `.graphvon/GRAPHVON-LICENSE` with copied material. Keep the copyright and permission notices with copies or substantial portions, including adapted templates and embedded hooks.

Review `.codex/hooks.json` separately with the hook owner before staging. A supplied registration creates or extends this project file with the selected interpreter's absolute path. Keep local paths private. Recording the supplied registration in Git affects [removal](maintenance.md).

## Check activation

1. **Git.** Locate both handlers with `git rev-parse --git-path hooks/pre-commit --git-path hooks/commit-msg`. If the preview reports `configured_hooks` as true, check `git config --show-origin --get core.hooksPath` with the hook owner. Inspect the effective executables and their interpreter. Keep existing handlers and the separate `pre-push` check. Have the owner resolve any overlap.
2. **Codex.** In a fresh session in this checkout, inspect the actual skill sources and use `/hooks` to check the enabled, trusted `PreToolUse` definition for native `apply_patch`. The documentation check uses `graphvon.ai_docs`. Trust requires a separate decision. Retain any assignment check such as `graphvon-preflight` and verify it independently.

## Did the hook run?

| Evidence available | Hook invocation confirmed? |
| --- | --- |
| Only `graphvon-preflight --help` succeeds | No |
| The intended hook is installed, enabled and trusted | No |
| The client shows the expected handler and decision for this event | Yes, for this event |

In an authorized test project, record the client, event, handler version, interpreter, module origin, decision and actual effect each time.

- **Git.** In the disposable project, make a valid commit with the required files staged. Then remove a required template from the index alone and try another commit. Expect `pre-commit` to identify the gap and block it despite the working copy. Restore the valid index, then stage a separate valid change so the index differs from `HEAD`. Record `git rev-parse HEAD` and try `git commit -m ''`. With a required subject, look for `Missing commit subject.` and either `graphvon commit-msg: blocked` (default `block` rule) or `graphvon commit-msg: warning` (`warn`). With `warn`, Git itself rejects the empty message. Git’s rejection alone does not confirm that `commit-msg` ran. Check that `HEAD` is unchanged, then retry with a proper subject and any required sections. Confirm that `HEAD` now points to the new commit and that each retained handler ran once when due.
- **Codex.** Try an allowed documentation patch. Check for a neutral response from `graphvon.ai_docs` and the intended change on disk. Separately try deleting a required template. Look for an explicit refusal from that handler, an unchanged template and continued read access. Check any assignment decision independently.

For a nested Git checkout, try a mixed patch in an authorized disposable fixture. Include a new file under the nested root or move across the boundary. Expect refusal and check every endpoint for changes. The checks compare worktree and Git directory ownership along the paths, including both ends of moves, and reject Git metadata changes. Split work by owning checkout and verify each binding separately. Coverage is limited to supported native patches on ordinary local paths. Other writers, skipped hooks and timeouts can leave changes unchecked.

Repeat the failing case in a disposable setup where the handler is disconnected but its files remain. A skipped call, timeout or missing decision leaves enforcement unconfirmed. Even a refusal by a different check tells you nothing about this handler. Inspect the actual files, follow [maintenance and recovery](maintenance.md) and repeat both cases after repair.

## Start a task

With the starter skills, try `$graphvon-adopt Help a maintainer tell whether a check ran`. Record the project decision and the disconnected case in the task. Invoke `$graphvon-documentation` to trace the claim and have a reader try both cases. Note which skill revisions ran, the result, limits and who will check what next. Setup alone grants no permission to edit the product.
