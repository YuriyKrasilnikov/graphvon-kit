# Install Graphvon 0.2.0

Use this candidate in a project where you can test changes. The bundle includes its own instructions in `release/README.md`. You need no Graphvon source checkout. See the [release notes](../releases/first-release.md) for the limits of this trial.

## Get the right package

Use a local **Linux** Git checkout, Bash, tar, sha256sum, Python 3.11 or later, uv and the Codex CLI. For new files, Python and the destination filesystems must support `O_TMPFILE` and linking the open file into place with `linkat` via `/proc/self/fd`. Check both the project and its Git directory. POSIX compatibility alone is insufficient.

The starter example assumes one worktree, ordinary files without links, no Git directory overrides and free default hook slots. A repository without a first commit is fine. Outside Git, decide whether to run `git init` first. Local documentation work needs no remote, token or GitHub Issue unless your project requires one.

Obtain the **0.2.0** bundle from the release maintainer. Get its expected lowercase SHA-256 and full source revision from a trusted release record. In a fresh Bash shell set `expected_sha256` to that digest and supply four absolute paths.

| Variable | Select |
| --- | --- |
| `archive` | The candidate tar file |
| `python_executable` | The installed Python interpreter |
| `project` | The receiving Git root |
| `work` | An empty private directory outside the project |

Stop on failure. Keep any working installation available.

```bash
set -eu
bundle="$work/bundle"
venv="$work/venv"
actual=$(sha256sum < "$archive")
test "${actual%% *}" = "$expected_sha256"
mkdir "$bundle"
(
    umask 022
    tar -xf "$archive" -C "$bundle"
)
cat "$bundle/manifest.json"
```

Check `manifest.json` for format 1, version `0.2.0` and the expected revision. Match the extracted files, SHA-256 values and permission modes to `files`, including the wheel named by `wheel` at the bundle root. Stop on a mismatch.

Read `components` and `notices`. The root `LICENSE` covers the Python package and Graphvon material in the seven listed companion groups under the same MIT terms as `src/graphvon/LICENSE`. This includes adapted Graphvon portions. Your own content and third-party dependencies keep their own terms. Missing or additional notices block automatic copying. Ask the release maintainer for a checked bundle and retain all notices.

```bash
wheel=$("$python_executable" -I -B -c 'import json, sys
print(json.load(sys.stdin)["wheel"])' < "$bundle/manifest.json")
test ! -e "$venv"
test ! -L "$venv"
uv venv --no-config --no-python-downloads --python "$python_executable" "$venv"
uv pip install --no-config --no-python-downloads --python "$venv/bin/python" "$bundle/$wheel"
uv pip check --no-config --no-python-downloads --python "$venv/bin/python"
uv pip freeze --no-config --no-python-downloads --python "$venv/bin/python"
"$venv/bin/python" -I -B -c 'from importlib.metadata import version; from importlib.util import find_spec; print(version("graphvon"), find_spec("graphvon.adopt").origin)'
```

uv needs access to compatible dependencies including PyYAML `>=6.0.3,<7`. Use `--offline` with a complete local supply. Check for `0.2.0` and a module inside this environment before continuing. Retain the interpreter, resolved versions and archive and wheel digests. Keep the absolute path through `bin/python` even if it is a symlink. `-I` keeps the checkout and `PYTHONPATH` out of import resolution, including a local package named `graphvon`. `-B` suppresses bytecode writes.

## Preview from the Git root

Record the current files, staged changes, active hooks and local settings for comparison. Start with a read-only inventory.

```bash
cd "$project"
"$venv/bin/python" -I -B -m graphvon.adopt plan --bundle "$bundle"
```

Expect no project changes. This first preview omits the Codex settings inventory. Even a successful preview can show a blocked registration under `items.codex.reason`. Use the configured preview below for the actual decision.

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
    "$venv/bin/python" -I -B - > "$codex_settings" <<'PY'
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

For Git integration select both events together. Configured or shared hook paths and occupied slots need the hook owner's decision. Reuse a reviewed executable equivalent by its exact SHA-256 in the event's `handlers` entry. Preserve existing pre-push and assignment checks. To defer Codex registration, choose `"codex":false` before setup.

## Apply the reviewed plan

Run from the same Git root. Keep the bundle, interpreter, selection and private inventory for recovery. With `"codex":false` the private inventory can be omitted throughout.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt plan --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings"
```

Check the revision, `matching_installation`, `same_release`, method decisions and any `unmapped` items. Review each target, owner, action, reason, `requires`, new directories and private recovery records. Resolve conflicts with the responsible owner. Compare the project and index to the starting state. Keep existing controls in force for the first write.

Choose **one** operation below. Enter the current preview's `plan_id` only after approval. The ID checks the inputs and grants no authority.

**First partial copy.** On a fresh starter profile, `template:guide` requires `license`. Obtain approval for **both** the notice and the guide template. If only the template is approved, stop here. Omitting the required notice leaves `template:guide` in `blocked`.

```bash
read -r -p 'Approved plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.adopt apply --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings" --plan "$plan_id" --only license --only template:guide
```

Expect both items in `results`. Compare `.graphvon/GRAPHVON-LICENSE` with the bundle's `LICENSE` and `.graphvon/templates/guide.md` with `templates/guide.md`. Your project's `LICENSE` stays unchanged. Use `--only template:guide` alone for a later copy only when a fresh preview shows the required notice already bound and `unchanged`. A file on disk alone is insufficient.

**Full setup.** Use this command only with approval for the entire selection. Keep the supplied Git pair together.

```bash
read -r -p 'Approved plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.adopt apply --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings" --plan "$plan_id"
```

Inspect `results`, `blocked`, `unmapped` and the files. An `incomplete` operation can leave some changes in place. For an interruption, stale ID or unexpected effect, follow [maintenance and recovery](maintenance.md) before retrying.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt verify --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings"
```

`verify` checks the whole selection. After the partial copy, expect `incomplete` for the remaining starter items (exit 1 ends a `set -e` shell). Inspect `gaps` and `setup`. Preview again before approving more work. Even a `prepared` setup can show `unobserved` under `execution`.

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

Repeat the failing case in a disposable setup where the handler is disconnected but its files remain. A skipped call, timeout or missing decision leaves enforcement unconfirmed. Even a refusal by a different check tells you nothing about this handler. Inspect the actual files, follow [maintenance and recovery](maintenance.md) and repeat both cases after repair.

## Start a task

With the starter skills, try `$graphvon-adopt Help a maintainer tell whether a check ran`. Record the project decision and the disconnected case in the task. Invoke `$graphvon-documentation` to trace the claim and have a reader try both cases. Note which skill revisions ran, the result, limits and who will check what next. Setup alone grants no permission to edit the product.
