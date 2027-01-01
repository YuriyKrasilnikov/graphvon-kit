# Install Graphvon 0.6.2a6 (Alpha)

<a id="install-graphvon-062a5-alpha"></a>

<a id="install-graphvon-062a4-alpha-candidate"></a>

<a id="install-graphvon-062a3"></a>

<a id="install-graphvon-062a2"></a>

<a id="install-graphvon-062a1"></a>

<a id="install-graphvon-061"></a>

<a id="install-graphvon-052-preview"></a>

<a id="install-graphvon-051-preview"></a>

<a id="install-graphvon-050-preview"></a>

<a id="install-graphvon-041-preview"></a>

Graphvon 0.6.2a6 is an opt-in preview. The stable release remains
0.6.1. For normal use, follow the [stable starter](#short-source-free-starter)
with `--stable 0.6.1`. For an existing stable installation, choose
[an ordered migration to 0.6.1](maintenance.md#ordered-migrations-to-061)
or [a review of all selected providers](maintenance.md#upgrade-all-selected-project-providers).
Read the [release notes](../releases/active-projects.md) for scope and limits.

<a id="try-graphvon-062a1"></a>

For a completed 0.6.2a1 installation, keep its original guide and files.
If a direct Codex-only switch to 0.6.2a1 was interrupted,
[review recovery for the original target](maintenance.md#recover-a-direct-client-switch-to-062a1)
before any new installation.

<a id="try-graphvon-062a2"></a>

For the earlier edition, keep the [original Alpha 2 instructions](../releases/alpha-0.6.2a2.md) and its exact files.

<a id="try-graphvon-062a3"></a>

Keep the [Alpha 3 guide](../releases/alpha-0.6.2a3.md) with its original release record and files.

<a id="try-graphvon-062a4"></a>

For [Alpha 4](../releases/alpha-0.6.2a4.md), use that release's own wheel and instructions.

<a id="try-graphvon-062a5"></a>

For [Alpha 5](../releases/alpha-0.6.2a5.md), keep the original record, wheel and instructions. Before trying [Alpha 6](../releases/alpha-0.6.2a6.md), check the current installation and keep its recovery records.

## Try Graphvon 0.6.2a6

Use these steps only after the publisher confirms `v0.6.2a6` and all
three release files. Keep the original stable supplies and recovery
records separate. An older launcher may reject a new tag or lack the
transition for it. Use the verified **Alpha wheel** for the Alpha
commands, even if a stable command is already on your path.

1. Obtain the full REST release record for `v0.6.2a6` from
   `YuriyKrasilnikov/graphvon-kit`. Check the repository and exact tag,
   `draft: false` and `prerelease: true`. Save the unmodified response
   as `alpha_record` outside the checkout. Stop on any mismatch or
   missing input.
2. Obtain `graphvon-0.6.2a6.tar`, `graphvon-0.6.2a6.tar.sha256` and
   `graphvon-0.6.2a6-py3-none-any.whl` from that release. Verify the tar
   and companion checksum against **Archive SHA-256** in the trusted
   record before extracting into a new private directory. Check the
   manifest's exact version `0.6.2a6` and full **Source revision**.
   Follow **Check the delivery before installation** in the extracted
   `release/README.md` to verify every file and mode. Compare both
   wheels against **Wheel SHA-256** and each other byte for byte.
3. Set `alpha_wheel` to the verified Alpha wheel, `alpha_supply` to
   the directory holding its tar, checksum and compatible dependency wheels,
   and `python_executable` to the chosen Python 3.11 or later. Use
   absolute paths for these inputs and `alpha_record`. Keep the uv
   cache and installation storage on suitable Linux storage outside the
   project and Git directory. Retain the original notices.

To try Alpha on a project already pinned to stable 0.6.1, go directly
to [Try Alpha and return to stable](maintenance.md#try-alpha-and-return-to-stable).
The following first-install example creates no earlier stable pin to
return to. Use Bash at the root of a new local Linux Git project with
one worktree, free default hook slots, Git with `git hook run` and uv.

```bash
UV_FIND_LINKS="$alpha_supply" UV_NO_INDEX=1 \
  uv tool run --offline --no-config --no-python-downloads \
    --python "$python_executable" --from "$alpha_wheel" \
    graphvon-obtain --preview 0.6.2a6 --git \
    --record "$alpha_record" --offline "$alpha_supply"
```

Review the preview and the minimal `--git` selection. It includes the
method and supplied Git pair without skills, templates or Codex setup.
The `--starter` example in the archive guide also selects skills and
templates. Keep the `--git` selection for this minimal trial.
If approved, repeat with `--apply` and type `apply` only for the reviewed
plan. Check the selected release, revision and digests against the Alpha
record. Expect version `0.6.2a6` with `preview` true. If the first Git
check refuses unstaged inputs, inspect the staged and working copies.
Stage only the approved method and notice, then repeat the checks.
Follow the Git steps in [Check activation](#check-activation) and verify
both events. An installed command alone cannot confirm either event.

### Before the first push with an older launcher

An earlier `pre-push` hook can write bytecode into the managed environment it uses. [Protect that installation](../integrate/git.md#send) before a permitted push. Observe the actual event and verify the installation again. If the inventory already differs, [inspect the changed files](../operate/interruption.md#managed-cache) before switching releases.

The next procedures cover stable and historical releases. Use each
release's own guide, record, wheel and supply.

<a id="start-the-041-preview-without-a-source-checkout"></a>

<a id="start-the-050-preview-without-a-source-checkout"></a>

<a id="start-the-052-preview-without-a-source-checkout"></a>

<a id="start-the-051-preview-without-a-source-checkout"></a>

Installation leaves [project feedback](../work/feedback.md) off. The project can choose collection and review separately after setup.

## Start 0.6.1 without a source checkout

Use `--stable 0.6.1` for the exact target once the publisher confirms `v0.6.1` and all three assets. Bare `--stable` can select a later release. The published `v0.5.1` and `v0.5.2` releases remain previews. Installing a launcher leaves the project's existing release selection (its pin) in place.

No previous Graphvon installation is required. Open release `v0.6.1` in `YuriyKrasilnikov/graphvon-kit`. Stop if the record or any required file is missing. Use the installation tar. GitHub's source snapshot omits the wheel. The archive's `release/README.md` has **Bootstrap an exact stable release with standard tools** for GitHub CLI retrieval and **Install and preview** for direct adoption.

Before setup review the method, notice, selection, owners and dependencies. Preview at the intended Git root before adding `--apply`. The preview can prepare private installation files without activating or testing a handler.

For a new project, ask `$graphvon-adopt` to turn the actual request into a task and identify missing practice. Before choosing a check, identify a failure the recipient could encounter even if every proposed step succeeded. Keep adequate project alternatives. Confirm the method owner's decisions, load the selected templates by role and invoke `$graphvon-documentation` for the affected reader instructions. Copying the starter leaves its practices proposed. The version 1 mapping and decision route remain unchanged.

Before enabling controls, identify the project's required actions and checks, their owners and actual invocation points. Observe a permitted case, the required refusal before effect and a corrected retry. Check source and authority changes and a disconnected handler independently. Treat installed, active and observed as different states. Check each client separately for edits, commits, sends and integration.

For an independently configured preflight hook, `GRAPHVON_READ_BUDGET_SECONDS` defaults to 6 and can select a positive, finite, representable budget for the whole operation, including both complete source observations. Check its outer client timeout separately. The archive guide shows a 30-second budget with a 45-second outer timeout. The supplied documentation `PreToolUse` handler uses 45 seconds and does not configure the separate preflight budget. Review each selected action and existing registration before activation.

Before delivery, run `graphvon-evidence require-completion --input "$completion_input"` with the absolute path of the version 2 submission. Supply the absolute path of the independent current inventory and its approved digest in `GRAPHVON_COMPLETION_INVENTORY` and `GRAPHVON_COMPLETION_INVENTORY_SHA256`. Required sources, policy and coordinator acceptance are reread. A legacy `completion` report's success is insufficient. Check the matching archive guide for the invocation and verify that the actual caller honors a hold before effect. Stop can request continuation only after a first message is already visible. It cannot establish a refusal before delivery.

Retain the verified inputs and dependencies, selection, interpreter paths, project decisions, bindings and observations. Have the next operator locate the governing sources, confirm their revisions and identify the next permitted action and who owns it. If the saved summary disagrees with current sources, reconcile the difference before continuing affected work. Keep private paths and diagnostics with their intended audience.

For a direct 0.4.0 or 0.4.1 installation that needs [recovery on its original path](maintenance.md#recover-the-original-040-installation-in-place), retain the original inputs. For a shared Git pair after a remount, use the 0.6.1 archive guide's **Recover a shared Git pair after a remount** procedure before switching. A settled version 2 installation with the supplied Git pair can select 0.6.1 directly, including from 0.5.0. Review the planned states in `plan.migration_path`.

## Check the plan before review

An analyst needs an older report to show the same currency in preview and export. Check the request and approved changes before the plan. A test that opens only new files could miss a currency label lost from the older report. Start with **Check priorities and learn from a missed case** in the archive's `docs/method/README.md`. Save the example order and snapshot as `order.json` and `state.json` in a private directory. From there run the following commands separately with the verified 0.6.1 installation. The starter leaves global commands unchanged. Use the absolute path to that environment's `bin/graphvon-evidence` if needed.

```bash
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json" --basis
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json"
```

For this version 1 example, keep the first command's `basis` string for new observations. Expect the second command to return `incomplete` (exit 1) before work. Remove the `open` action from a trial snapshot. Check for `missing_action` and a proposal to investigate. Restore the original plan and follow the guide to add the two example observations. Expect `complete` (exit 0). Change the review recipient and expect `incomplete` again. Exit 2 indicates an input error.

This exercises the read-only comparison. Verify the actual caller separately at each selected step, including acceptance. Test that an omitted required check holds the decision. The report itself neither changes project rules nor enforces delivery.

For cost comparisons, see **Compare costs and investigate missed cases** in the method guide. Check which actions the earlier proposal included and which the activity record covers. A gap can leave the number of repeated checks unknown even when two reports are comparable. Resolve the missing evidence with its owner before claiming a saving.

For work in progress, preserve the original version 1 records and consult **Run and resume direct assignments in a local client** in the method guide. Version 2 uses separate attempts and records the original workers and write targets. A reset or a new priority leaves an existing reservation in force.

<a id="choose-the-exact-candidate"></a>

## Choose the exact release

Download `graphvon-0.6.1.tar`, `graphvon-0.6.1.tar.sha256` and `graphvon-0.6.1-py3-none-any.whl` from that release. Read **Source revision**, **Archive SHA-256** and **Wheel SHA-256** under **Verified inputs** in the trusted release record. Keep the files and record together for offline use. The historical [Graphvon 0.2.0 installation preview](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v0.2.0) and [release notes](../releases/first-release.md) retain their original identity and instructions. You need no Graphvon source checkout.

## Get the right package

Use a local **Linux** Git checkout, Bash, tar, sha256sum, cmp, Git supporting `git hook run`, Python 3.11 or later, uv and an approved PyYAML source. To download with GitHub CLI, use authenticated read access. Use the Codex CLI for separately reviewed client checks. Check the 0.6.1 archive guide's storage requirements for the project, Git directory and installation storage. The original 0.2.0 archive requires `O_TMPFILE` and `linkat` via `/proc/self/fd`. Do not transfer that requirement to a different archive without checking its implementation.

The starter example assumes one worktree, ordinary files without links, no Git directory overrides and free default hook slots. A repository without a first commit is fine. Outside Git, decide whether to run `git init` first. Local documentation work needs no remote, token or GitHub Issue unless your project requires one.

In a fresh Bash shell set `expected_sha256` to **Archive SHA-256** from the trusted release record. Confirm the checksum file lists that digest for the tar. A checksum supplied with a download alone cannot establish its origin.

Set `expected_wheel_sha256` to the release record's **Wheel SHA-256**. Supply five absolute paths and keep any working installation available.

| Variable | Select |
| --- | --- |
| `archive` | The downloaded installation tar |
| `standalone_wheel` | The separately downloaded wheel |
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

Check `manifest.json` for format 1, version `0.6.1` and a `revision` matching the trusted record's full **Source revision**. In **Check the delivery before installation** in `release/README.md` use the file inventory check on this extracted bundle. Verify every SHA-256 and mode. The manifest's `wheel` must name `graphvon-0.6.1-py3-none-any.whl` at the bundle root. Check both wheel digests against the trusted record and compare the files byte for byte before launching either one. Stop on any mismatch.

```bash
set -eu
wheel="$bundle/graphvon-0.6.1-py3-none-any.whl"
for file in "$wheel" "$standalone_wheel"
do
    actual=$(sha256sum < "$file")
    test "${actual%% *}" = "$expected_wheel_sha256"
done
cmp "$standalone_wheel" "$wheel"
```

Read `components` and `notices`. The root `LICENSE` covers the Python package and Graphvon material in the seven listed companion groups under the same MIT terms as `src/graphvon/LICENSE`. This includes adapted Graphvon portions. Your own content and third-party dependencies keep their own terms. Missing or additional notices block automatic copying. Ask the release maintainer for a checked bundle and retain all notices.

## Short source-free starter

Follow **Save the REST release record** in the archive guide. Save the complete `gh api` response at a fresh absolute path outside the bundle before changing directories. Check that `tag_name` is `v0.6.1`, both `draft` and `prerelease` are Boolean `false`, and the repository, assets and **Verified inputs** agree. `gh release view --json` uses different fields and cannot supply `--record`.

Set `wheel` to the absolute path of the verified wheel, retain `record` as that saved REST file, and set `supply` to the directory containing its tar, checksum and compatible dependency wheels. Keep the uv cache and private installation storage on approved Linux storage outside the checkout and Git directory. From the receiving Git root, launch the verified wheel with the following command.

```bash
cd "$project" || exit 1
UV_FIND_LINKS="$supply" UV_NO_INDEX=1 \
  uv tool run --offline --no-config --no-python-downloads \
    --python "$python_executable" --from "$wheel" \
    graphvon-obtain --stable 0.6.1 --starter \
    --record "$record" --offline "$supply"
```

Inspect the complete plan. After approval, repeat the command with `--apply` and type `apply` only for the reviewed effects. Press Enter to stop. This launches the trusted wheel without installing a global command or obtaining a Graphvon source checkout. The launcher wheel and the requested project release have separate identities. Check for `0.6.1` and `preview` set to `false` in the selected release and compare its revision and digests with the record.

Changing the user command with `--global-tool` is separate from the starter. Keep the trusted record and any explicitly selected tool wheel available through final verification. If selection is unconfirmed, inspect `uv tool list` and resolve the commands in a fresh shell before retrying. The command may have changed even though the project pin stayed the same.

`--starter` selects the method, both Git checks, the two adoption/documentation skills and all supplied template roles. Codex stays disabled until its separate review and activation. Use a reviewed `--profile` with `--codex-settings` for that choice. Do not combine `--starter` with a Codex inventory. `--git` is the minimal method and Git-pair selection. It omits skills and templates. Use `--profile "$profile"` for the project's own selection and preserve its decisions. These selection flags are alternatives. Help output alone does not qualify the resulting setup.

Before 0.5.0, one first-launch trial used a trusted wheel with `--starter`. A separate full-profile trial used a v9fs worktree and Linux installation storage. Its first Git check refused unstaged inputs; after the approved materials were staged, both Git events passed and a repeat left a clean worktree. That storage trial used `--profile`. These trials do not establish faster installation or coverage of every storage, client or transition combination.

The entry stages nothing. Review the notice, method, selected skills and templates against the bundle, then stage only their approved project paths. Repeat `git hook run pre-commit` on the real index and check `commit-msg` with a reviewed message. A `prepared` report alone leaves execution unconfirmed. Keep the verified inputs for [recovery](maintenance.md).

<a id="direct"></a>

### Choose the checks your project uses

In a version 1 selection, new skill and template roles can reference an existing project file by its project-relative `path` and full `sha256`. Keep every other needed role in the map. Graphvon checks the reviewed file in place. It neither supplies nor runs that file. After a change, compare the file with the original selection using `verify` or `inspect` with the original `--profile`. A passing Git check on the staged tree can coexist with a changed skill in the working copy. Invoke the selected skill and verify the revision used and the resulting decision or form on a real task.

With direct `graphvon.adopt`, select either or both Git events in `handlers`. Use `null` for a supplied handler or an object with `sha256` for an existing equivalent. For a client alone, choose `"handlers":{}` and `"codex":true` and review its settings and trust separately. Bind Git action checks only to selected events. A shared Git installation requires the supplied pair. For a local profile, check the events and providers selected in the preview. Verify permitted, refused and skipped cases through the real caller. An omitted event has no coverage from that selection.

For a worked example, open **Use a local skill or form** in the extracted archive's `docs/method/README.md`. For project-wide changes, [review the selected providers](maintenance.md#upgrade-all-selected-project-providers) with their owners. A switch of the checkout alone leaves the other roles unverified. Observe the selected checks in both the active and a fresh client.

<a id="install-graphvon-060"></a>

## Start 0.6.0 without a source checkout

For an earlier stable installation, use `--stable 0.6.0` and the record for `v0.6.0`. Verify `graphvon-0.6.0.tar`, `graphvon-0.6.0.tar.sha256` and `graphvon-0.6.0-py3-none-any.whl` against that record. Follow the guide inside that archive. For [an update to 0.6.0](maintenance.md#operate-and-return-from-060), the 0.5.0 route uses 0.5.1 as an intermediate step. For 0.5.1 and 0.5.2 see [switching from those previews](maintenance.md#switch-from-a-051-or-052-preview).

## Original 0.2.0 manual installation

Use this procedure only with the original [Graphvon 0.2.0 installation preview](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v0.2.0) and its [release notes](../releases/first-release.md). Obtain `graphvon-0.2.0.tar` and `graphvon-0.2.0.tar.sha256` and retain that release's trusted **Verified inputs**. Its project and Git directory filesystems require `O_TMPFILE` and `linkat` via `/proc/self/fd`.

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

**Shared hook slots.** Check `shared_hooks` and `configured_hooks`. Multiple worktrees can share hooks even in the main checkout. The original 0.2.0 client does not support the supplied pair in shared slots or a configured `core.hooksPath`. Its dependent profile and Codex setup cannot proceed there. Preserve existing hooks and continue independent items such as a guide template and its notice. Shared setup in 0.6.1 has its own reviewed [maintenance procedure](maintenance.md).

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

<a id="linked-worktrees-in-the-preview"></a>

## Linked worktrees and the supplied Git pair

The published 0.2.0 preview still refuses to supply shared hooks. For a new shared pair use a verified 0.6.1 archive with `--shared-python`. Check its revision and digests. Follow that archive's **Install and preview** and storage instructions for both environments. Do not use the historical 0.2.0 wheel above.

If both Git hooks disappeared but a local profile remains, pause commits across all affected worktrees. Preserve the original checkout, interpreters, profile and journal. [Finish shared Git withdrawal](maintenance.md#finish-shared-git-withdrawal) applies only to the original 0.4.1 or 0.5.0 selection with its recorded 0.4.0 executor. For another version reconcile the surviving state with its owners and matching release before setting up a new pair.

Inspect `git worktree list --porcelain`. Use a main checkout with a normal `.git` directory and accessible registered neighbors. Check both effective paths in every checkout. First installation requires both default slots free in the common hooks directory. Leave configured paths, mixed ownership and occupied slots with their owners. For two reviewed equivalents, use their individual digests without the shared option.

If the project already supplied one event and an earlier local installation supplied the other, keep the original interpreter. Adding a worktree can expose that existing pair to every neighbor. Have the owners test both events in each checkout and resolve the earlier installation before requesting a new pair. Shared setup cannot take it over.

Have the common hook owner maintain a separate virtual environment outside every worktree and local installation. Choose a fresh absolute `shared_env` with ordinary parent directories. Use the 0.6.1 archive's installation procedure for its verified wheel in that environment. Set `shared_python` to `"$shared_env/bin/python"`. Even preview runs this command. All worktrees need it while either hook exists, including those without a selection.

An existing uv-managed Python can supply the base interpreter. Give `uv venv` its absolute path as `python_executable`. Keep the virtual environment's launcher path for `--shared-python`. A directory alias on the way to the managed binary is supported if every hop stays outside the local installer and all worktrees. Keep that route stable, including the managed version. Verify the shared environment imports `yaml` and `graphvon.git_docs` in isolated mode. Preserve the full PyYAML package, including any native extension.

Review the separate common record at `graphvon-shared/pair/state.json` under the common Git directory. Its two parent directories must be private to the common owner. Leave the checkout's own `graphvon/adoption` records in its Git directory. If the default `hooks` directory is missing, include its creation in the common owner's review. Replacing that directory requires a fresh preview even when both slots are still free.

For a later switch with an existing shared pair, check both directories before starting. The checkout’s `graphvon/adoption` and the common `graphvon-shared/pair` must be distinct private directories on the same filesystem. The user making the switch must own both and have write and search access. The storage must support renaming a file between them and syncing both directories. Keep unfamiliar staging files in place for the owner to reconcile.

Set `venv` and `bundle` to the local 0.6.1 environment and extracted 0.6.1 bundle. Retain a separate `profile` input for each selected checkout. Keep any existing method, template and skill mappings. Select both supplied events by omitting `handlers` or setting both entries to `null`. This example defers the client check and requires an installation heading and a reason for the commit.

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
2. **Codex.** In both the current session and a fresh one in this checkout, inspect the actual skill sources and use `/hooks` to check the enabled, trusted `PreToolUse` definition for native `apply_patch`. The documentation check uses `graphvon.ai_docs`. Trust requires a separate decision. Retain any assignment check such as `graphvon-preflight` and verify it independently.

<a id="first-check"></a>

## Did the hook run?

| Evidence available | Hook invocation confirmed? |
| --- | --- |
| Only `graphvon-preflight --help` succeeds | No |
| The intended hook is installed, enabled and trusted | No |
| The client shows the expected handler and decision for this event | Yes, for this event |

In an authorized test project, record the client, event, handler version, interpreter, module origin, decision and actual effect each time. Before testing automatic checks, list every required handler, process and example. Give a corrected retry its own entry so a successful retry cannot hide an earlier missed call.

- **Git.** Use the following two checks with the supplied pair in a disposable project. With a single event, run only its case and confirm only that event. Follow the owner's own rules for a project handler. First make a valid commit with the required files staged.
  - **Selected pre-commit.** If your selection includes a required template, omit that template from the index. If no template is required, as with `--git`, omit the selected method from the index instead. Keep the working file. Try another commit. Expect `pre-commit` to identify the gap and block it despite the working copy. Restore the valid index before any further attempt.
  - **Selected commit-msg.** Stage a separate valid change so the index differs from `HEAD`. Record `git rev-parse HEAD` and try `git commit -m ''`. With a required subject, look for `Missing commit subject.` and either `graphvon commit-msg: blocked` (default `block` rule) or `graphvon commit-msg: warning` (`warn`). With `warn`, Git itself rejects the empty message. Git’s rejection alone does not confirm that `commit-msg` ran. Check that `HEAD` is unchanged, then retry with a proper subject and any required sections. Confirm that `HEAD` now points to the new commit and that each retained handler ran once when due.
- **Codex.** If the documentation handler is selected and connected, try an allowed documentation patch. Check for a neutral response from `graphvon.ai_docs` and the intended change on disk. Separately try deleting a required template. Look for an explicit refusal from that handler, an unchanged template and continued read access. Check any assignment decision independently.

Repeat the failing case in a disposable setup where the handler is disconnected but its files remain. A skipped call, timeout or missing decision leaves enforcement unconfirmed. Even a refusal by a different check tells you nothing about this handler. Inspect the actual files, follow [maintenance and recovery](maintenance.md) and repeat both cases after repair.

## Obtain a verified release for Git checks

This retained example selects the published 0.3.0 preview with the minimal `--git` selection. The short starter above uses verified 0.6.1 inputs. The separately labelled manual environment belongs to 0.2.0. For an existing installation keep its original version, selection and storage requirements and use its own archive guide.

The verified 0.6.1 wheel supplies `graphvon-obtain` in addition to the five existing commands. Follow **Check the delivery before installation** and **Use the installed command** in the 0.6.1 archive guide, then resolve the command in a fresh shell. Use a trusted Python startup environment without import-path overrides. The installed command performs operational work with its own interpreter and `-I -B`. It needs no source checkout or manual interpreter selection. The published previews retain their original commands and version metadata.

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

After setup with the 0.6.1 entry, you can ask which release a checkout could move to. From its Git root, use the verified installed command. This example looks up the highest published stable version.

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

Set `target` to the exact compatible stable version requested by the project. For this release set `target=0.6.1`. Pause all affected writers and Git events, then preview. For offline use add the trusted target `--record "$record" --offline "$supply"` to both commands.

```bash
graphvon-obtain --switch --stable "$target"
graphvon-obtain --switch --stable "$target" --coordinated
```

Run these separately. Review the identities, interpreter paths, retained inputs and effects. Type `switch` to approve or press Enter to cancel. Use `--preview VERSION` for an explicit preview. The saved selection remains in force; supplying `--git` or `--profile` must match it. `switched` confirms bindings, while `events: not observed` leaves event execution outstanding.

In a fresh shell, use the reviewed index and an approved message file at absolute path `message`. The following runs only the supplied pair through Git and stages or commits nothing.

```bash
graphvon-obtain --check-git --stable "$target" --message "$message"
```

Expect `observed` with both decisions `passed`. In a disposable copy, exercise valid, violating and corrected examples for each selected rule. With the default subject rule and no document rules, keep a valid index and use a readable message with no subject. Expect `--expect-pre-commit passed --expect-commit-msg blocked`. Expect both decisions to be `blocked` only if a readable staged document also violates a selected blocking rule. Use `warning` for warning rules. Readable inputs missing a subject or required heading can establish an expected rule outcome. An unreadable message or selected staged document cannot, even under warning rules. Expected rule refusals do not roll back the release. Missing or inactive handlers, changed bindings, setup or execution failures and interrupted observations cannot establish success. Repeat both events after repair; the command keeps no observation registry.

To return, use the original preview's trusted `previous_record`, then observe both events again:

```bash
graphvon-obtain --switch --preview 0.3.0 --record "$previous_record" --coordinated
graphvon-obtain --check-git --preview 0.3.0 --message "$message"
```

Retained installations allow local repeats, return and another forward switch without new downloads. If interrupted, keep the same target and recovery records and follow [maintenance](maintenance.md). A completed verified preparation resumes automatically if unchanged. Incomplete or changed contents remain for their owner; their names alone never authorize deletion.

## Start a task

With the starter skills, try `$graphvon-adopt Help a maintainer tell whether a check ran`. Record the project decision and the disconnected case in the task. Invoke `$graphvon-documentation` to trace the claim and have a reader try both cases. Note which skill revisions ran, the result, limits and who will check what next. Setup alone grants no permission to edit the product.

Use [the priority check](#check-the-plan-before-review) to look for missing steps and verify the independent review. It runs once on supplied data. Compare forecasts with actual results. The comparison cannot submit work or authorize a change.

## Checkout inspection

Graphvon 0.6.1 provides `inspect`. For the published 0.2.0 wheel, use preview and verification from its own archive guide. For inspection, open a fresh shell, set `venv` to the absolute path of a separately checked 0.6.1 environment and run from the receiving Git root.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt inspect
```

An empty checkout should show `request.state` as `unspecified` and `profile.selection` as `none`. Add `--profile "$profile"` to compare the intended selection, including items still missing after a partial copy. Add `--bundle "$bundle"` for comparison with the selected wheel and `--codex-settings "$codex_settings"` for the other inventoried hook sources. Omit unavailable inputs. The report includes private paths.

Compare the inspector with each event's executor. Check the method, templates and recorded startup, decisions and source files. Read `profile.working_setup_gaps`, then check the staged tree and actual events separately. Read `diagnosis` for each Git event, client registration and preflight check. A registration alone leaves client activation and trust unknown. Use [checkout inspection](maintenance.md#checkout-inspection) to compare automatic invocation, the decision and its actual effect in both an existing and a fresh process. Before running the cases, list the required `PreToolUse` handlers and examples for each process. Follow **Check automatic execution** in the maintenance guide to preserve the plan and report missing cases with version 3. A complete comparison covers only the submitted plan. Verify the plan against the project's own requirements and check actual enforcement in the running client.
