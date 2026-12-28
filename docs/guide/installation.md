# Install Graphvon 0.5.2 preview

<a id="install-graphvon-051-preview"></a>

<a id="install-graphvon-050-preview"></a>

<a id="install-graphvon-041-preview"></a>

Open the Graphvon 0.5.2 preview release record. Stop if the preview or its required files are unavailable. For a first installation, use Bash at the root of a Linux Git checkout with one worktree and free default hook slots. Have Python 3.11 or later, uv, sha256sum, Git with `git hook run`, authenticated GitHub CLI read access and an approved PyYAML source ready.

For a new checkout use the starter command in that record. Check that it verifies the wheel against **Wheel SHA-256** before launch and selects `--preview 0.5.2 --starter`. Review the files, method and hooks before typing `apply`. Press Enter to stop. For offline setup save the full response from `gh api repos/YuriyKrasilnikov/graphvon-kit/releases/tags/v0.5.2` at a fresh absolute path, verify the installation tar against **Archive SHA-256** before extracting it and check its full **Source revision** and wheel digest. Stop on any mismatch. GitHub source snapshots omit the built wheel.

The [0.5.2 release notes](../releases/active-projects.md) explain the preview and its operating limits. Use the 0.5.2 procedure below for its exact verified inputs. Historical 0.2.0 and 0.3.0 installations keep their own archive instructions. Do not mix a guide, wheel and manifest from different releases.

<a id="start-the-041-preview-without-a-source-checkout"></a>

<a id="start-the-051-preview-without-a-source-checkout"></a>

<a id="start-the-050-preview-without-a-source-checkout"></a>

## Start the 0.5.2 preview without a source checkout

No previous Graphvon installation is required. Obtain the exact installation tar, checksum, source revision and archive and wheel digests from the published v0.5.2 release. Read **Bootstrap an exact preview with standard tools** in its `release/README.md`. That route uses GitHub CLI, tar, Python and uv before any Graphvon command. A source snapshot lacks the wheel. Use the installation tar.

Check the archive before extraction, then its manifest, wheel and companion files as described below. The offline 0.5.2 starter launches the trusted wheel through `uv tool run`. For direct adoption of 0.5.2, use **Install and preview** in that archive's guide. The separately labelled historical manual procedure on this page applies only to 0.2.0. In every route require agreement between the trusted record, manifest and installed package version. Begin with a preview from the intended Git root before approving the selected effects.

Review the project, method, notice, selection, ownership and dependencies. Preview does not activate or test a handler. Use the archive's exact version and preview selection for any obtain operation. A fresh installation of the entry command, an existing project's selected release and a requested update are distinct; neither installation nor an unchanged repeat requests an update.

For a new project, ask `$graphvon-adopt` to turn the actual request into a task and identify missing practice. Keep adequate project alternatives. Confirm the method owner's decisions, load the selected templates by role and invoke `$graphvon-documentation` for the affected reader instructions. Copying the starter leaves its practices proposed. The version 1 mapping and decision route remain unchanged.

Before enabling controls, identify the project's required actions and checks, their owners and actual invocation points. Observe a permitted case, the required refusal before effect and a corrected retry. Check source and authority changes and a disconnected handler independently. Treat installed, active and observed as different states. Graphvon 0.5.2 has no blanket qualification for edits, commits, sends or integration across clients.

Before delivery, `require-completion --input …` needs version 2 delivery inputs, an independent current inventory and its approved digest. Required sources, policy and coordinator acceptance are reread; a legacy `completion` report's success is insufficient. Check the matching archive guide for the invocation and verify that the actual caller honors a hold before effect. Stop can request continuation only after a first message is already visible; it cannot establish a refusal before delivery.

Retain the installation handoff: verified inputs and dependencies, original selection, method decisions, interpreter paths, bindings, event observations and unresolved actions with an owner and next check. Keep private paths and diagnostics with their intended audience. Follow [operation and return](maintenance.md#operate-and-return-from-the-052-preview) before replacing or retiring an existing installation.

<a id="choose-the-exact-candidate"></a>

## Choose the exact release

Download `graphvon-0.5.2.tar` and `graphvon-0.5.2.tar.sha256` from the 0.5.2 release. The historical [Graphvon 0.2.0 installation preview](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v0.2.0) and [release notes](../releases/first-release.md) retain their original identity and instructions. You need no Graphvon source checkout.

## Get the right package

Use a local **Linux** Git checkout, Bash, tar, sha256sum, Python 3.11 or later and uv. Use the Codex CLI for separately reviewed client checks. Check the 0.5.2 archive guide's storage requirements for the project, Git directory and installation storage. The original 0.2.0 archive requires `O_TMPFILE` and `linkat` via `/proc/self/fd`; do not transfer that requirement to a different archive without checking its implementation.

The starter example assumes one worktree, ordinary files without links, no Git directory overrides and free default hook slots. A repository without a first commit is fine. Outside Git, decide whether to run `git init` first. Local documentation work needs no remote, token or GitHub Issue unless your project requires one.

Use the 0.5.2 installation tar. It contains the wheel and companion files; GitHub's source snapshots omit the wheel. In a fresh Bash shell set `expected_sha256` to **Archive SHA-256** from the trusted release record. Confirm the checksum file lists that digest for the tar. A checksum supplied with a download alone cannot establish its origin.

Supply four absolute paths and keep any working installation available.

| Variable | Select |
| --- | --- |
| `archive` | The downloaded installation tar |
| `python_executable` | The installed Python interpreter |
| `project` | The receiving Git root |
| `work` | An empty private directory outside the project |

Stop on any failure. Check the archive before extracting it.

```bash
set -eu
actual=$(sha256sum < "$archive")
test "${actual%% *}" = "$expected_sha256"
bundle="$work/bundle"
venv="$work/venv"
mkdir "$bundle"
(
    umask 022
    tar -xf "$archive" -C "$bundle"
)
cat "$bundle/manifest.json"
```

Check `manifest.json` for format 1, version `0.5.2` and a `revision` matching the trusted record's full **Source revision**. Use the archive guide in `release/README.md` to check the extracted files, SHA-256 values and modes against `files`. Compare the wheel named by `wheel` at the bundle root with **Wheel SHA-256** in the record. Stop on any mismatch, even if another build reports the same version.

Read `components` and `notices`. The root `LICENSE` covers the Python package and Graphvon material in the seven listed companion groups under the same MIT terms as `src/graphvon/LICENSE`. This includes adapted Graphvon portions. Your own content and third-party dependencies keep their own terms. Missing or additional notices block automatic copying. Ask the release maintainer for a checked bundle and retain all notices.

## Short source-free starter

Before the first offline invocation, follow **Save the REST release record** in `release/README.md` at the extracted bundle root. Save the complete `gh api` response at a fresh absolute path in the initial download directory, before changing to the receiving Git root. Confirm `tag_name`, `draft`, `prerelease`, the release identity and **Verified inputs** as that procedure requires. `gh release view --json` uses different field names and is display-only; do not pass it to `--record`.

Set `wheel` to the absolute path of the verified wheel, retain `record` as that saved REST file, and set `supply` to the directory containing its tar, checksum and compatible dependency wheels. Keep the uv cache and private installation storage on approved Linux storage outside the checkout and Git directory. From the receiving Git root, use the verified 0.5.2 launcher:

```bash
UV_FIND_LINKS="$supply" UV_NO_INDEX=1 \
  uv tool run --offline --no-config --no-python-downloads \
    --python "$python_executable" --from "$wheel" \
    graphvon-obtain --preview 0.5.2 --starter \
    --record "$record" --offline "$supply" --apply
```

Omit `--apply` for the preview. With it, inspect the complete plan and type `apply` only after approval. This launches the trusted wheel without installing a global command or obtaining a Graphvon source checkout. The launcher wheel and the requested project release have separate identities. Check for `0.5.2` in the selected release and compare its revision and digests with the record.

`--starter` selects the method, both Git checks, the two adoption/documentation skills and all supplied template roles. Codex stays disabled until its separate review and activation; use a reviewed `--profile` with `--codex-settings` for that choice. Do not combine `--starter` with a Codex inventory. `--git` is the minimal method and Git-pair selection; it omits skills and templates. Use `--profile "$profile"` for the project's own selection and preserve its decisions. These selection flags are alternatives. Help output alone does not qualify the resulting setup.

Before 0.5.0, one first-launch trial used a trusted wheel with `--starter`. A separate full-profile trial used a v9fs worktree and Linux installation storage. Its first Git check refused unstaged inputs; after the approved materials were staged, both Git events passed and a repeat left a clean worktree. That storage trial used `--profile`. These trials do not establish faster installation or coverage of every storage, client or transition combination.

The entry stages nothing. Review the notice, method, selected skills and templates against the bundle, then stage only their approved project paths. Repeat `git hook run pre-commit` on the real index and check `commit-msg` with a reviewed message. A `prepared` report alone leaves execution unconfirmed. Keep the verified inputs for [recovery](maintenance.md).

### Choose the checks your project uses

In a version 1 selection, new skill and template roles can reference an existing project file by its project-relative `path` and full `sha256`. Keep every other needed role in the map. Graphvon checks the reviewed file in place. It neither supplies nor runs that file. Invoke the selected skill and verify the resulting decision or form on a real task.

With direct `graphvon.adopt`, select either or both Git events in `handlers`. Use `null` for a supplied handler or an object with `sha256` for an existing equivalent. For a client alone, choose `"handlers":{}` and `"codex":true` and review its settings and trust separately. Bind Git action checks only to selected events. Shared Git setup and `graphvon-obtain` require the supplied pair. Verify permitted, refused and skipped cases through the real caller. An omitted event has no coverage from that selection.

For a worked example, open **Use a local skill or form** in the extracted archive’s `docs/method/README.md`. For an existing project, [preview the update](maintenance.md#update-a-project-to-052) before changing anything.

## Original 0.2.0 manual installation

This is a separate historical route, not the next step after the 0.5.2 starter. Use it only with the original [Graphvon 0.2.0 installation preview](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v0.2.0) and its [release notes](../releases/first-release.md). Obtain `graphvon-0.2.0.tar` and `graphvon-0.2.0.tar.sha256` and retain that release's trusted **Verified inputs**. Its project and Git directory filesystems require `O_TMPFILE` and `linkat` via `/proc/self/fd`.

Start a separate Bash shell. Set `archive` to that tar, `expected_sha256` to its trusted archive digest, `python_executable` to the chosen interpreter, `project` to the receiving Git root and `work` to a new empty private directory outside the project. Use absolute paths and preserve every working installation. Confirm that the companion checksum names this archive and digest, then check it before extraction:

```bash
set -eu
actual=$(sha256sum < "$archive")
test "${actual%% *}" = "$expected_sha256"
bundle="$work/bundle"
venv="$work/venv"
mkdir "$bundle"
(
    umask 022
    tar -xf "$archive" -C "$bundle"
)
cat "$bundle/manifest.json"
```

Check `manifest.json` for format 1, version `0.2.0` and a `revision` matching the original record's full **Source revision**. Use this archive's `release/README.md` to verify every extracted file, digest and mode, and compare the named wheel with the record's **Wheel SHA-256**. Retain its notices. Stop on any mismatch; a newer release is not a substitute for the original bytes.

### Install the original wheel

The following manual environment, preview, selection and apply examples belong to the original 0.2.0 kit. Use its own method and templates for a partial copy or separately reviewed client setup.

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

Expect a plan with the release version and revision, `items`, `plan_id` and `removal_id`. Compare the checkout, index, hooks and settings with their starting state. They should be unchanged. This preview neither tests new file creation nor runs a hook. It omits the Codex settings inventory, so even success can show a blocked registration under `items.codex.reason`.

**Shared hook slots.** Check `shared_hooks` and `configured_hooks`. Multiple worktrees can share hooks even in the main checkout. The original 0.2.0 client does not support the supplied pair in shared slots or a configured `core.hooksPath`; its dependent profile and Codex setup cannot proceed there. Preserve existing hooks and continue independent items such as a guide template and its notice. Shared setup in 0.5.2 has its own reviewed [maintenance procedure](maintenance.md).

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

For this historical 0.2.0 setup select both Git events together. Have the hook owner review occupied or shared slots. To reuse an executable equivalent, specify its exact SHA-256 in the event's `handlers` entry. To defer both integrations, select `"handlers":{}` and `"codex":false` as above. Preserve existing pre-push and assignment checks.

## Apply the reviewed plan

Before setup, coordinate with other editors and tools to prevent overlapping writes through the final preview, application and inspection. Matching bytes alone do not prove who created a file. If ownership is uncertain, preserve the file and hold removal until its owner resolves it.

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

Inspect `results`, `blocked`, `unmapped` and the files. An `incomplete` operation can leave some changes in place. If `blocked.license` reports an unknown outcome, inspect both the Git recovery journal and the project notice. For any interruption, stale ID or unexpected effect, follow [maintenance and recovery](maintenance.md) before retrying.

`verify` checks the whole selection. After the first partial copy, expect `incomplete` (exit 1) for the remaining starter items. A fully prepared selection returns `prepared` (exit 0). Run the entire block to keep your `set -eu` shell open for read-only inspection on either result and stop on any other exit status.

```bash
verify_status=0
"$venv/bin/python" -I -B -m graphvon.adopt verify --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings" || verify_status=$?
case "$verify_status" in
    0) : ;;
    1) printf '%s\n' 'Verification incomplete. Inspect the report.' >&2 ;;
    *) exit "$verify_status" ;;
esac
```

Inspect `gaps` and `setup`. Even a `prepared` setup can show `unobserved` under `execution`. Neither result authorizes further changes. Preview again and obtain approval before applying more items.

Before an authorized first commit with the Git checks, review the staged method and all required templates. Include `.graphvon/GRAPHVON-LICENSE` with copied material. Keep the copyright and permission notices with copies or substantial portions, including adapted templates and embedded hooks.

Review `.codex/hooks.json` separately with the hook owner before staging. A supplied registration creates or extends this project file with the selected interpreter's absolute path. Keep local paths private. Recording the supplied registration in Git affects [removal](maintenance.md).

## Linked worktrees in the preview

If a previous removal left the local profile but both Git hooks are missing, pause commits across the affected worktrees. A remaining profile cannot enforce those checks. Keep the original checkout, interpreters, profile and journal. For an interrupted removal, use [Finish shared Git withdrawal](maintenance.md#finish-shared-git-withdrawal) before setting up a new pair.

The published 0.2.0 preview still refuses to supply shared hooks. This is a separate procedure using a verified 0.5.2 archive whose help lists `--shared-python`. Check its revision and digests. Follow that archive's **Install and preview** and storage instructions for both environments; do not use the historical 0.2.0 wheel above.

Inspect `git worktree list --porcelain`. Use a main checkout with a normal `.git` directory and accessible registered neighbors. Check both effective paths in every checkout. First installation requires both default slots free in the common hooks directory. Leave configured paths, mixed ownership and occupied slots with their owners. For two reviewed equivalents, use their individual digests without the shared option.

If the project already supplied one event and an earlier local installation supplied the other, keep the original interpreter. Adding a worktree can expose that existing pair to every neighbor. Have the owners test both events in each checkout and resolve the earlier installation before requesting a new pair. Shared setup cannot take it over.

Have the common hook owner maintain a separate virtual environment outside every worktree and local installation. Choose a fresh absolute `shared_env` with ordinary parent directories. Use the 0.5.2 archive's installation procedure for its verified wheel in that environment. Set `shared_python` to `"$shared_env/bin/python"`. Even preview runs this command. All worktrees need it while either hook exists, including those without a selection.

An existing uv-managed Python can supply the base interpreter. Give `uv venv` its absolute path as `python_executable`. Keep the virtual environment's launcher path for `--shared-python`. A directory alias on the way to the managed binary is supported if every hop stays outside the local installer and all worktrees. Keep that route stable, including the managed version. Verify the shared environment imports `yaml` and `graphvon.git_docs` in isolated mode. Preserve the full PyYAML package, including any native extension.

Review the separate common record at `graphvon-shared/pair/state.json` under the common Git directory. Its two parent directories must be private to the common owner. Leave the checkout's own `graphvon/adoption` records in its Git directory. If the default `hooks` directory is missing, include its creation in the common owner's review. Replacing that directory requires a fresh preview even when both slots are still free.

Set `venv` and `bundle` to the local 0.5.2 environment and extracted 0.5.2 bundle. Retain a separate `profile` input for each selected checkout. Keep any existing method, template and skill mappings. Select both supplied events by omitting `handlers` or setting both entries to `null`. This example defers the client check and requires an installation heading and a reason for the commit.

```json
{"version":1,"templates":{},"skills":{},"codex":false,"documents":[{"path":"README.md","headings":["Installation"]}],"message":{"subject_required":true,"required_sections":["Why"]}}
```

Pause writes and Git operations across the worktrees. Preview at the intended main or linked root.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt plan --bundle "$bundle" --profile "$profile" --shared-python "$shared_python"
```

Review `shared_pair`, the executor digest, item actions and dependencies. Only after the common owner authorizes both slots and recovery state, and the checkout owner approves the full selection, run the following command.

```bash
read -r -p 'Approved plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.adopt apply --bundle "$bundle" --profile "$profile" --shared-python "$shared_python" --shared-owner --coordinated --plan "$plan_id"
```

For partial setup, approve `--only profile --only pre-commit --only commit-msg` together and add each missing prerequisite, including `--only license` when needed. Run `verify` with the preview inputs. In a disposable group, stage the selected method, templates and document. Exercise both events with valid input, then try a missing heading and a missing message section separately. Check that each unselected neighbor reports `inactive` for both events and can commit. Repeat after adding a worktree. Before moving or removing a checkout, follow the full exit procedure in [maintenance](maintenance.md). Withdrawing just the Git selection can leave other bindings tied to the old path.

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

## Obtain a verified release for Git checks

This retained example selects the published 0.3.0 preview with the minimal `--git` selection. The short starter above uses verified 0.5.2 inputs; the separately labelled manual environment belongs to 0.2.0. For an existing installation keep its original version, selection and storage requirements and use its own archive guide.

The verified 0.5.2 wheel supplies `graphvon-obtain` in addition to the five existing commands. Follow **Check the delivery before installation** and **Use the installed command** in the 0.5.2 archive guide, then resolve the command in a fresh shell. Use a trusted Python startup environment without import-path overrides. The installed command performs operational work with its own interpreter and `-I -B`; it needs no source checkout or manual interpreter selection. The published previews retain their original commands and version metadata.

The source route remains available: keep an independently verified distribution as `source` outside the project and substitute `python3 -I -B "$source/src/graphvon/obtain.py"` for `graphvon-obtain` in the examples below.

Use a single local worktree with free default hook slots, Git supporting `git hook run`, uv and an approved compatible PyYAML wheel source. Online use needs authenticated GitHub CLI read access. Keep the base Python available. Pause other writers to the project, Git directory and private installation through inspection of the result.

Keep the uv cache on a separate absolute path without links, outside the checkout, Git directory and private release storage. The entry directs uv scratch files to its new private directory. An unsafe cache location stops preparation even for a preview.

From the exact Git root, choose the preview and the starter Git pair in one operation. Use a project without prior adoption for the first setup. An existing project can keep its own method and approved requirements.

```bash
command -v graphvon-obtain
graphvon-obtain --help
graphvon-obtain --preview 0.3.0 --git --apply
```

- **Version choice.** Use `--preview VERSION` for an exact preview, `--stable VERSION` for an exact stable release or `--stable` for the highest published stable version on first discovery. An empty stable channel and an unavailable service have different diagnostics. Neither selects a preview. The checkout retains the approved pin even if a higher version appears.
- **Project choice.** `--git` selects the starter method path, both Git handlers and a required commit subject. It leaves templates, skills and Codex out. For an existing project, replace `--git` with `--profile "$profile"` for its approved version 1 selection with both supplied handlers and `"codex":false`. Keep project sources and decisions. Use the manual procedure for reviewed equivalents, partial adoption or Codex settings.
- **Offline supply.** Add `--record "$record" --offline "$supply"`. Use an independent trusted copy of the GitHub release API response for the exact tag. Put the installation tar and companion checksum in the supply directory. Keep the record separate. Never infer a release identity from the download's checksum alone.

For a local wheel supply, put the approved compatible PyYAML wheel in that directory and set `UV_NO_INDEX=1` for the invocation. An explicit `UV_FIND_LINKS` selects its own wheel location instead. A missing local dependency then stops setup even with a populated index cache. Where the project allows index use, offline resolution can use a compatible cached wheel from the selected index. Use absolute paths for local sources. The entry uses explicit uv environment settings and disables configuration file discovery.

The entry checks the release and prepares a checkout-specific environment outside Git. Compare `entry` (the global command), `project`, and the selected `release` and `python`. A global command installation does not change the active project pin. Compare the full revision, digests and loaded module with the intended selection. Review the permanent interpreter's plan, including the notice, method, dependencies, hook slots and recovery effects. Type `apply` only with approval for all of it. Press Enter to stop. Omit `--apply` to inspect without changing the checkout. A new preview can still download and install into private storage for inspection.

After approval the selected release rebuilds the plan and checks its ID before applying. If an input changed, inspect a new plan. After setup the entry verifies the result and Git runs `pre-commit` on the actual index. The entry stages nothing.

With this minimal `--git` selection, expect `prepared` followed by `graphvon pre-commit: blocked` for the missing staged method. Check the method and notice against the bundle. Once authorized, stage only `.graphvon/method.toml` and `.graphvon/GRAPHVON-LICENSE`. For the full starter or a custom profile, review and stage all its actual required materials, including selected skills and templates. Inspect the index.

If the pair is healthy and only the staged files needed attention, run `git hook run pre-commit` directly from the same Git root. Expect `graphvon pre-commit: passed` and exit zero for the valid starter. Review warnings under the selected rules. An inactive handler can exit zero without checking the files. Exercise the message check separately as described above. See [maintenance](maintenance.md) to recheck the installation or recover an interrupted setup.

Keep the original selection and independently trusted release record outside the private installation. For the published 0.2.0 preview, keep the private installation and use its own client for removal and restoration. For the 0.3.0 example, replace `--apply` with `--withdraw` to preview full removal, project handoffs and private storage use. After a confirmed manual withdrawal, use `--rebind` with that record to review reuse of an intact installation. Follow [maintenance](maintenance.md) for the owner decision, coordination and checks before either change. A missing journal alone cannot authorize reuse or deletion.

### Compare a pinned release

After setup with the 0.5.2 entry, you can ask which release a checkout could move to. From its Git root, use the verified installed command. This example looks up the highest published stable version.

```bash
graphvon-obtain --check-update --stable
```

Use `--stable VERSION` or `--preview VERSION` for an exact target. An empty stable channel leaves the preview choice to you. For a local comparison, supply a separately trusted release record for the requested tag. The comparison needs no archive, checksum file or dependency wheels.

```bash
graphvon-obtain --check-update --preview 0.2.0 --record "$record" --offline "$supply"
```

Repeat from another Git root with the same target. Each checkout supplies its own pin and selection, even when the launcher has a different version. Omit `--git` and `--profile` to use the retained selection. Supplying either asks the entry to check it against that selection.

Compare `retained` and `target` in the JSON report. Only a full identity match gives `current`. The command leaves the checkout, installation and cache alone and runs no project hooks. It checks release metadata only. See [maintenance](maintenance.md) for how to interpret differences or recover missing inputs.

### Switch the original 0.3.0 pair and observe it

This retained example switches an original published 0.3.0 pin in one worktree with the supplied private Git pair, unchanged project selection and compatible materials. Keep both installations and their base Python. It uses the newer transition client in both directions and validates both providers without modifying the old wheel. For manual adoption, shared worktrees or active clients, use the current coordinated interfaces in the archive guide and [maintenance](maintenance.md). Qualify those actual consumers separately. Configured slots, foreign handlers and the original 0.2.0 journal keep their own constraints.

Set `target` to the exact compatible stable version requested by the project. This example does not assert that a stable release exists. Pause all affected writers and Git events, then preview. For offline use add the trusted target `--record "$record" --offline "$supply"` to both commands.

```bash
graphvon-obtain --switch --stable "$target"
graphvon-obtain --switch --stable "$target" --coordinated
```

Run these separately. Review the identities, interpreter paths, retained inputs and effects. Type `switch` to approve or press Enter to cancel. Use `--preview VERSION` for an explicit preview. The saved selection remains in force; supplying `--git` or `--profile` must match it. `switched` confirms bindings, while `events: not observed` leaves event execution outstanding.

In a fresh shell, use the reviewed index and an approved message file at absolute path `message`. The following runs only the supplied pair through Git and stages or commits nothing.

```bash
graphvon-obtain --check-git --stable "$target" --message "$message"
```

Expect `observed` with both decisions `passed`. In a disposable copy, exercise valid, violating and corrected examples for each selected rule. For deliberate blocking violations add `--expect-pre-commit blocked --expect-commit-msg blocked`; use `warning` for warning rules. Readable inputs missing a subject or required heading can establish an expected rule outcome. An unreadable message or selected staged document cannot, even under warning rules. Expected rule refusals do not roll back the release. Missing or inactive handlers, changed bindings, setup or execution failures and interrupted observations cannot establish success. Repeat both events after repair; the command keeps no observation registry.

To return, use the original preview's trusted `previous_record`, then observe both events again:

```bash
graphvon-obtain --switch --preview 0.3.0 --record "$previous_record" --coordinated
graphvon-obtain --check-git --preview 0.3.0 --message "$message"
```

Retained installations allow local repeats, return and another forward switch without new downloads. If interrupted, keep the same target and recovery records and follow [maintenance](maintenance.md). A completed verified preparation resumes automatically if unchanged. Incomplete or changed contents remain for their owner; their names alone never authorize deletion.

## Start a task

With the starter skills, try `$graphvon-adopt Help a maintainer tell whether a check ran`. Record the project decision and the disconnected case in the task. Invoke `$graphvon-documentation` to trace the claim and have a reader try both cases. Note which skill revisions ran, the result, limits and who will check what next. Setup alone grants no permission to edit the product.

Graphvon 0.5.2 can compare an owner's priorities with a separate plan. It suggests eligible work, estimates completion and flags missing steps for investigation. Estimates depend on the supplied durations, workers and handoffs. A predicted delay can change with a different schedule.

To try it, open **Check priorities and learn from a missed case** in `docs/method/README.md` inside the verified installation tar. Use the verified 0.5.2 environment's `graphvon-evidence coordinate` command. Remove the step that opens the earlier report from the example plan. Leave the order intact. Look for `missing_action`, restore the step and check the independent review. The command runs once on supplied data. It cannot dispatch work, approve a proposal or replace the required delivery check.

## Checkout inspection

Graphvon 0.5.2 provides `inspect`. For the published 0.2.0 wheel, use preview and verification from its own archive guide. For inspection, open a fresh shell, set `venv` to the absolute path of a separately checked 0.5.2 environment and run from the receiving Git root.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt inspect
```

An empty checkout should show `request.state` as `unspecified` and `profile.selection` as `none`. Add `--profile "$profile"` to compare the intended selection, including items still missing after a partial copy. Add `--bundle "$bundle"` for comparison with the selected wheel and `--codex-settings "$codex_settings"` for the other inventoried hook sources. Omit unavailable inputs. The report includes private paths.

Compare the inspector with each event's executor. Check the method, templates and recorded startup, decisions and source files. Read `profile.working_setup_gaps`, then check the staged tree and actual events separately. A registration alone leaves client activation and trust unknown. See [maintenance](maintenance.md) for changed bindings and recovery.
