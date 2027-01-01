# Graphvon 0.6.2a6 installation archive

<a id="graphvon-062a5-installation-archive"></a>

<a id="graphvon-062a4-installation-archive"></a>

<a id="graphvon-062a3-installation-archive"></a>

<a id="graphvon-062a2-installation-archive"></a>

<a id="graphvon-062a1-installation-archive"></a>

<a id="graphvon-061-installation-archive"></a>

<a id="graphvon-060-installation-archive"></a>

<a id="graphvon-052-preview-archive"></a>

<a id="graphvon-051-preview-archive"></a>

<a id="graphvon-050-preview-archive"></a>

<a id="graphvon-041-preview-archive"></a>

**Alpha 6 is a preview.** Use the published prerelease record and
verify all three files before installation. If the release or a file is
unavailable, keep the current selection. Retain the earlier Alpha 5 kit
and recovery inputs.

Keep `--stable 0.6.1` for the stable release. To try the Alpha, follow
[the explicit preview procedure](#bootstrap-an-exact-preview-with-standard-tools).
Use a separate verified release record and a 0.6.2a6 launcher for
`--preview 0.6.2a6`. Keep the current selection if the project has not
chosen a change.

`v0.6.1` is stable. The older `v0.5.1` and `v0.5.2` remain previews. Confirm the
channel, full source revision, archive and wheel digests against the
trusted release record. Stop if the record or any required file is missing.
Keep each earlier kit with its own guide. The original 0.2.0 files require
`O_TMPFILE` and `linkat` via `/proc/self/fd` on both destinations.

The tar file contains one wheel, the base method, two skills, documentation
templates, Git and Codex integrations, guides and notices. Use a local Linux
Git checkout without Git directory overrides, Git supporting `git hook run`,
Bash, tar, sha256sum, cmp, uv and a chosen Python 3.11 or later.
Use the Codex CLI for the client checks. Installation
needs access to a compatible PyYAML distribution (`>=6.0.3,<7`) from your
approved dependency source or cache. No Graphvon checkout is needed for use.
For stable, download `graphvon-0.6.1.tar`, `graphvon-0.6.1.tar.sha256` and
`graphvon-0.6.1-py3-none-any.whl` from the same release. The separately
downloaded wheel must match the wheel in the tar byte for byte.
The `guides` companion group contains `README.md` and `release/README.md`.
The method guide is shipped in the `method` group. The separate installation,
maintenance and release-note pages are outside the tar. The seven
companion groups retain their existing notice.

For an installed project, start with [the 0.6.1 switch](#preview-an-ordered-switch-to-061)
or [the project upgrade](#upgrade-the-selected-project). For a change of
device number with shared hooks, first [review the original group](#recover-a-shared-git-pair-after-a-remount).
Keep the [0.6.0 procedure](#switch-to-060-and-return-offline) for that exact target.

## Bootstrap an exact stable release with standard tools

This route needs no installed Graphvon command or source checkout.
Read **Verified inputs** on release `v0.6.1` for the full source revision
and archive and wheel digests. Keep the download separate from working
installations. A GitHub source snapshot omits the wheel.

Start in an empty download directory with authenticated GitHub CLI read
access. Inspect the exact release before downloading.

```bash
version=0.6.1
gh release view "v$version" --repo YuriyKrasilnikov/graphvon-kit \
    --json tagName,isDraft,isPrerelease,body,assets
```

Use this display only for inspection. Its `tagName`,
`isDraft` and `isPrerelease` names differ from the REST fields the entry
accepts. Save the full REST response below before the first offline use.

### Save the REST release record

Stay in the same Bash shell and download directory. Keep `version=0.6.1`
for stable or the exact value from the preview procedure for Alpha. Save
the complete response at a fresh absolute path without filtering fields.

```bash
download_dir=$(pwd -P)
record="$download_dir/graphvon-$version.release.json"
(
    set -eu
    umask 077
    set -C
    gh api --hostname github.com \
        "repos/YuriyKrasilnikov/graphvon-kit/releases/tags/v$version" > "$record"
)
```

The no-clobber setting refuses an existing file. Stop on any failure. A
failed request can leave an incomplete new file; it is not a usable record.
Resolve the failed request and choose a fresh path before retrying. Keep the
successful record outside the unpacked bundle and private installation so
it remains available for offline checks and return. Keep its absolute path
when changing to the receiving Git root.

Compare the saved JSON with the trusted publisher's record.

| REST field | Required value for stable 0.6.1 or the selected Alpha |
| --- | --- |
| `tag_name` | Exactly `v0.6.1` for stable, `v0.6.2a6` for Alpha 6, or the original `v0.6.2a5`, `v0.6.2a4`, `v0.6.2a3`, `v0.6.2a2` or `v0.6.2a1` for an earlier preview. |
| `draft`, `prerelease` | Boolean `false`, `false` for stable or `false`, `true` for Alpha. |
| `html_url` | The approved `YuriyKrasilnikov/graphvon-kit` repository and this exact release tag. |
| `body` | One **Verified inputs** section with the full **Source revision**, **Archive SHA-256** and **Wheel SHA-256** for this release. |
| `assets` | Exactly one tar, its checksum and the standalone wheel with the full version in each name, as listed for the selected release. |

Use the archive digest to check the tar and its companion checksum. After
extraction, compare the manifest's version and full revision and the named
wheel's SHA-256 with those saved inputs, then verify every manifest file as
described below. Matching checksums alone do not establish the record's
origin. Do not substitute `gh release view --json` output or a reconstructed
subset for the saved REST object.

Stop if the record or required assets are missing or inconsistent.
After verifying the public record, download all three files in the same
initial directory.

```bash
gh release download "v$version" --repo YuriyKrasilnikov/graphvon-kit \
    --pattern "graphvon-$version.tar" --pattern "graphvon-$version.tar.sha256" \
    --pattern "graphvon-$version-py3-none-any.whl"
archive="$download_dir/graphvon-$version.tar"
standalone_wheel="$download_dir/graphvon-$version-py3-none-any.whl"
```

Set `expected_sha256` and `expected_wheel_sha256` to the trusted record's
archive and wheel digests. Set `python_executable` to the chosen Python.
Choose unused absolute `bundle` and `candidate_env` paths outside the project.
Follow **Check the delivery before installation** below. Verify the archive
and its checksum before extraction, then the manifest and every listed file.
Compare the two wheels before launching either one. For offline use keep
the record, three release files and approved dependency wheels locally.
Add `--offline` to uv commands and supply the local dependency source.
Stop if a dependency is missing.

### Launch the trusted wheel without a global installation

After checking the archive and extracted files, set `wheel` to the absolute
path of the trusted launcher wheel, retain `record` from **Save the REST
release record** above, and set `supply` to the directory holding the target tar,
checksum and compatible dependency wheels. Keep the uv cache and private installation storage on
approved Linux storage outside the project and Git directory. From the
receiving Git root launch the verified wheel for the exact target.

```bash
UV_FIND_LINKS="$supply" UV_NO_INDEX=1 \
  uv tool run --offline --no-config --no-python-downloads \
    --python "$python_executable" --from "$wheel" \
    graphvon-obtain --stable 0.6.1 --starter \
    --record "$record" --offline "$supply"
```

Review the preview, then repeat with `--apply` only after approval.
Inspect the fresh plan before typing `apply`. Press Enter to stop.
This source-free launch uses standard uv tooling and needs neither a global
Graphvon installation nor a source checkout. Verify the launcher wheel
independently of the target record; the two need not be the same version.

`--starter` selects the method, both Git checks, the adoption/documentation
skills and all supplied templates. Codex is a separate reviewed activation.
`--git` selects the minimal method and Git pair. Use `--profile "$profile"`
for the project's own reviewed inputs. Select one option and keep the original choice
on repeat. The entry stages nothing. Review the notice and all
selected material before staging its approved paths and retrying Git checks.

Before 0.5.0, a disposable installed trial used this source-free launch with a full
`--profile`, a v9fs worktree and separate Linux installation storage. Git
first refused unstaged inputs; both Git events passed after the approved
materials were staged, and a repeat left the worktree clean. That storage
trial used `--profile`. A separate first launch from a trusted wheel with
`--starter` was also tested. These trials do not establish general storage
support or faster setup than a manual baseline.

Alternatively, after **Install and preview**, use the verified environment
as a launcher for the minimal pinned selection.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --stable 0.6.1 --git \
  --record "$record" --offline "$supply"
```

This preview can prepare private installation data. Follow **Review and run
the first check** before adding `--apply`. For direct adoption without a pin
use the `graphvon.adopt` commands in **Install and preview** instead.

### Installation handoff

Retain the verified archive and record, manifest and wheel identity, interpreter
and dependencies, bundle path, original profile and any client inventory,
selected method and source revisions, actual bindings and recovery records.
Keep local paths and diagnostics private. Record which version the entry loads,
which release the project selects and the exact proposed target separately.
For each required check retain its event, version, decision, actual effect,
limitations and next responsible person. Confirm that the recipient can locate
and use these inputs without the Graphvon source tree. Help or `prepared`
alone leaves execution pending.

Preserve both installations for return. Have a fresh operator recover the
governing source, version, decision, owner and next permitted action without
relying on a summary alone. After a source change or interruption, keep
earlier decisions and unresolved effects while checking the affected advice
against current project records. Retire temporary material only when its
owner can account for the last consumer and all recovery needs.

<a id="try-the-priority-check"></a>

### Compare the plan with the order

An analyst needs an older report to show the same currency in preview and export. If a planner drops the step that opens the old file, the team could finish every listed task and still miss the request.

1. Open [Check priorities and learn from a missed case](../docs/method/README.md#check-priorities-and-learn-from-a-missed-case) in the extracted archive. Copy the two version 1 examples into a private directory as `order.json` and `state.json`. Keep the owner's order separate from the plan.
2. Use `graphvon-evidence` from a verified 0.6.1 environment. The starter leaves global commands unchanged. For a separate installation, use **Install and preview** in the archive guide and run its `bin/graphvon-evidence` by absolute path. From the example directory run the two commands below.
3. Save the first command's `basis` value. Expect the second to report `incomplete` with exit 1. Read the proposed work and independent review in `schedule`. In a trial copy, remove the `open` action from the plan alone. Repeat the second command and look for `missing_action` and an investigation in `learning.proposals`.
4. Restore the plan and follow the guide's example with the original basis and both observations. Expect `complete` with exit 0. Change only the review recipient and expect exit 1 again. Invalid input gives exit 2. For real work, keep actual evidence and check the reviewer and recipient independently.

```bash
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json" --basis
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json"
```

Repeat the second command after a change, a handoff or a refusal. Keep the original basis on old observations. The report uses supplied facts and estimates. It cannot monitor work, assign people, grant permission or establish delivery. An owner can accept a proposed check on a new revision, then verify it against the missed case and a working example. Keep the separate completion check.

With active work, preserve the original order, observations and evidence.
Version 2 keeps attempts, workers and write targets distinct. Neither a
reset nor a new priority releases an existing reservation. Compare serial
and overlapping schedules under both duration estimates, including review
availability. The estimates depend on the supplied observations. Ask the
rule owner before adopting a proposed change. Check the result on an unseen
example and an unaffected case.

For direct assignments see **Run and resume direct assignments in a local
client** in `docs/method/README.md`. The `graphvon.dispatch` library needs a
running or recovered application. All cooperating senders must share the
same private local SQLite database with reliable locking and sync, retain
its identity independently and use consistent worker and target identifiers.
The application checks current permission, worker, stop state and recipient.
It must prevent competing submissions and coordinate revocation with the
send. Queued work and closed or unloaded sessions are unsupported. No
background worker starts. After interruption reconcile the original attempt,
submission, effect and independent decision with the recipient. Before a
retry, confirm absence, stopped prior senders and writers, and no delayed
delivery. Preserve uncertain outcomes and occupied resources.

### Completion and controls across a change

Use the project's chosen method, templates and explicitly invoked skills;
the starter proposes practices and does not choose them for the project.
The companion `docs/method/README.md` distinguishes optional completion reports
from required version 2 completion. Supply independently established current
obligations, original outcome and recipient, and coordinator acceptance for
every criterion. Keep partial work and branch obligations visible, including
already closed Issues. Personal acceptance is separate and applies only when
requested. Method mappings remain version 1.

A comparison command or installed definition does not enforce an action.
Before relying on a mandatory control, observe its refusal before the affected
edit, commit, send or integration, and observe a valid retry. A skipped or
failed handler leaves that operation unresolved. Repeat affected checks after
update, interruption, return and cleanup, separately testing changed
requirements, withdrawn authority and missed execution. Verify that the
actual caller honors a hold before each affected operation.

Run the explicit delivery check with the selected environment.

```bash
GRAPHVON_COMPLETION_INVENTORY="$inventory" \
GRAPHVON_COMPLETION_INVENTORY_SHA256="$inventory_sha256" \
  "$python" -I -B -m graphvon.evidence_check require-completion \
  --input "$completion_input"
```

Use a version 2 submission and an independently selected inventory containing
the `delivery` object alongside `revision`, `issues` and `branches`. Delivery
preserves the original `outcome`, `recipient`, `scope_revision` and absolute
`project_root`, independent requirement `sources`, current `policy`,
coordinator `acceptance` and remaining `residuals`. Source, policy and
acceptance references identify separate absolute files by `path` and `sha256`.
Supply matching observations and current coordinator acceptance of each
criterion. Use the approved inventory digest and the matching installation's
interpreter. The legacy example cannot supply a required delivery input.

The check rereads these inputs. Missing, changed, withdrawn or mismatched
state holds delivery. Exit 0 passes required completion, while nonzero holds
the action; neither grants authority. An optional `completion` or `reconcile`
report can accept a version 1 comparison without satisfying this control.
The caller must invoke the required check before the effect and honor its
result. The check does not authenticate records, prove their completeness or
actual coordinator independence, lock files or query live tracker state.
The `stop` subcommand uses `GRAPHVON_COMPLETION_INPUT`
and the same inventory settings. Stop can request continuation after the
first message is already emitted to the transport. It cannot retract that
message or substitute for the explicit check before delivery.

An earlier disposable native-client trial observed the installed Stop handler
request one continuation and stop after a second incomplete response. The
first message reached the transport and the task remained unaccepted.
That observation does not qualify every client or the caller's explicit
check before delivery.

The project can select checks for native documentation patches, supplied
Git `pre-commit` and `commit-msg` events, Git sends and integration. Verify
the intended handler's refusal and a valid retry in each actual path. A send
check covers its selected Git operation, not arbitrary publication tools.
For integration, `python -I -B -m graphvon.git_docs integrate` checks current
action inputs and, when selected, required completion. It performs no merge
and configures no hosting control. Its native caller must honor the result
before integration and preserve the checked index and parents.

### Choose the checks your project uses

In a version 1 selection, new skill and template roles can reference an existing project file by its project-relative `path` and full `sha256`. Keep every other needed role in the map. Graphvon checks the reviewed file in place. It neither supplies nor runs that file. Invoke the selected skill and verify the resulting decision or form on a real task.

With direct `graphvon.adopt`, select either or both Git events in `handlers`. Use `null` for a supplied handler or an object with `sha256` for an existing equivalent. For a client alone, choose `"handlers":{}` and `"codex":true` and review its settings and trust separately. Bind Git action checks only to selected events. Shared Git setup and `graphvon-obtain` require the supplied pair. Verify permitted, refused and skipped cases through the real caller. An omitted event has no coverage from that selection.

<a id="review-a-direct-040-installation-in-place"></a>

<a id="review-a-direct-040-or-041-installation-in-place"></a>

### Recover the original 0.4.0 installation in place

Use this single-checkout `--recover` procedure for a settled direct installation at its original path
with a version 2 journal and the supplied local Git pair. For a
pending installation, preserve the evidence and reconcile it with the owners.
For a shared pair, see [group recovery](#recover-a-shared-git-pair-after-a-remount).
The same procedure applies to a verified direct 0.4.1 installation.
Use its original bundle, interpreter, selection and journal throughout recovery.
The example below uses the 0.4.0 inputs for a 0.4.0 installation.

Use a separately verified 0.6.1 entry from the original receiving Git root.
Keep that checkout at the same path, with its original journal, project
materials and ownership decisions. Set `prior_bundle` to the verified original
0.4.0 bundle, `prior_python` to its original interpreter and `profile` to the
original selection. Retain the original archive, manifest and evidence; the
0.6.1 bundle cannot replace these recovery inputs.

Preview the current instances without writing:

```bash
graphvon-obtain --recover \
  --from-bundle "$prior_bundle" --from-python "$prior_python" \
  --profile "$profile"
```

Include `--codex-settings "$codex_settings"` when the original selection needs
that inventory, and keep it on the later acceptance request. Review `plan_id`,
the exact affected set and the retained source evidence. A storage change can
make instance continuity uncertain even when contents and modes match; those
matches alone do not prove ownership. The checkout owner must independently
check the proposed set and authorize accepting its current instances as new.
Changed content, modes, additional links, plan inputs or incomplete operations
require reconciliation before acceptance.

With competing writers and dependent events paused, set `plan_id` to the exact
approved preview and make the separate acceptance request with the same inputs:

```bash
graphvon-obtain --recover \
  --from-bundle "$prior_bundle" --from-python "$prior_python" \
  --profile "$profile" --accept-current "$plan_id" --coordinated
```

This retains the earlier journal evidence and preparation information while
recording the new acceptance on the same path. It does not establish that the
old and current instances are identical or that a handler ran. After a lost
response or interruption, inspect the surviving journal and evidence, preview
again and reconcile the outcome before retrying. Preserve evidence from a
completed acceptance on an unchanged repeat. Recheck both Git events and any
selected client before relying on the recovered setup. Recovery does not take
a target version. Use `--stable 0.6.1` only for a subsequent release selection.

### Recover a shared Git pair after a remount

Use the verified 0.6.1 launcher when a remount changes the device number
of the common Git volume. This procedure covers direct 0.4.0 or 0.4.1
installations on one verified release, with a separate shared interpreter
and both supplied handlers in the default slots. Each selected worktree
needs its original path, registration, journal and selection with
`"codex": false`. Leave both handlers, the common record and all local
profiles in place. If an installation is pending or its origin is
uncertain, preserve the records and consult the owners.

From a selected Git root, set `prior_bundle` to the verified original
bundle and `shared_python` to the shared executor's original `bin/python`.
Ask the storage owner for `old_device`, the decimal device number of the
common Git volume before the remount. Use one `--shared-profile` followed
by the absolute root and original selection file of each selected worktree.
Leave unselected worktrees accessible for inspection and omit them from
the arguments. For two selected worktrees, preview the group in Bash.

```bash
group=(--recover --from-bundle "$prior_bundle" --from-python "$shared_python"
       --old-device "$old_device"
       --shared-profile "$first_root" "$first_selection"
       --shared-profile "$second_root" "$second_selection")
graphvon-obtain "${group[@]}"
```

Check the manifest, executor, active and inactive roots and the recorded
participants of **both** hooks. A linked root on another volume keeps its
own device identity. Review each proposed file with its owner. Tracked
local skills listed in `preserved_project_skills` retain their contents
and earlier journal basis. Matching bytes alone cannot prove that a file
is the original. Resolve any unexplained membership or prerequisite change
before proceeding.

For `decision required`, obtain the affected owners' decisions to accept
the listed instances as new. Pause Git events, other writers and worktree
changes throughout the group. With the common owner's approval, set
`plan_id` to the exact reviewed ID and repeat the inputs.

```bash
graphvon-obtain "${group[@]}" --accept-current "$plan_id" --coordinated --shared-owner
```

Keep the private evidence and journals. The recovery records the acceptance
first, updates the affected local journals and then publishes the common
record. The profiles and handlers stay in place. If interrupted, check
which records survived. With the same inputs and coordination still in
force, retry the approved operation. A settled repeat reports `unchanged`.
Stop if evidence is missing or inconsistent. Verify both Git events in
each selected worktree and inactivity in the others. Recovery leaves the
selected release unchanged.

<a id="changes-in-041"></a>

<a id="preflight-settings-introduced-in-041"></a>

### Configure the preflight read budget

Graphvon 0.4.1 introduced a configurable preflight budget. Existing project
registrations retain their commands and limits until their owners change them.

Preflight can retry a GitHub GET once after an unexpected end of the connection (EOF). The retry starts after the failed attempt ends and uses only the remaining time. Both complete observations must still agree.

`GRAPHVON_READ_BUDGET_SECONDS` defaults to 6 seconds. A project can select a
positive, finite, representable value in the preflight hook environment. One
deadline covers the full operation, including both complete source observations
and the final assignment recheck. An invalid budget, expired deadline or
unavailable required check cannot permit an action. Deadline expiry is reported
separately from an invalid event.

Review the outer client timeout for each selected action. For a 30-second
preflight budget, a command entry can use a 45-second outer timeout:

```json
{
  "type": "command",
  "command": "env GRAPHVON_READ_BUDGET_SECONDS=30 graphvon-preflight",
  "timeout": 45
}
```

The supplied documentation `PreToolUse` definition also sets `timeout`
to 45 seconds. That `graphvon.ai_docs` handler is separate from an independently
configured `graphvon-preflight`; its timeout does not set the preflight budget.
Retain reviewed project timing choices and inspect the effective registration
in both existing and fresh clients. On deadline expiry measure the whole
operation and outer timeout. On read failure restore access in the hook
environment. Ask the coordinator to reassess a stale assignment. Check the
native event and independent project check separately with their owners.

### Preview an ordered switch to 0.6.1

Start from the original Git root with a settled version 2 journal and
the supplied Git pair. Use a verified 0.6.1 launcher for the switch and
return. Supported origins for this route are stable 0.6.0 and previews
0.5.2, 0.5.1, 0.5.0, 0.4.1, 0.4.0 and 0.3.0. Keep the complete original
selection, its notices, bundle, trusted release JSON, interpreter and
dependencies. Use separate isolated environments with the same Linux
base Python. Check the original journal and selected inputs before
starting. Retain the original 0.2.0 route for that older journal.

Set `record` to the trusted 0.6.1 REST record and `supply` to the local
directory with the target tar, checksum and compatible dependency wheels.
Use absolute paths. In Bash start with `original=()` and `consumers=()`.

- Leave `original` empty for a pin. For a supported direct installation
  without a pin, set `original=(--from-bundle "$prior_bundle" --from-python "$prior_python" --from-record "$previous_record" --profile "$profile")`.
  Use its original unpacked kit, isolated `bin/python`, trusted REST
  record and exact selection file.
- For an active client add `consumers+=(--codex-settings "$codex_settings")`
  using the reviewed inventory. Reconcile changed registrations first.
- For a shared pair add `consumers+=(--shared-python "$shared_python" --shared-bundle "$shared_bundle")`
  for the current independent executor and its own verified kit. This
  switch retains the executor. Keep the affected worktrees available.

Pause competing writers, dependent events, clients and changes to
worktree membership. Preview the requested target.

```bash
graphvon-obtain --switch --stable 0.6.1 "${original[@]}" "${consumers[@]}" \
  --record "$record" --offline "$supply"
```

Inspect both release identities, `executors`, `plan.migration_path`,
`plan.effects` and any `plan.shared_pair`. Starting from 0.5.0, the path
checks the 0.5.1, 0.5.2 and 0.6.0 installation states on the way to
0.6.1. You do not have to download, install or launch those intermediate
releases. Review the actual changes to files and bindings at the target.
Keep the original state if a step is missing, a reader is incompatible
or an effect is unexpected.

After approval repeat the command with `--coordinated` and confirm
`switch` for the reviewed plan. On interruption preserve the preparation,
pins, journal, `.versions` and `.switch` receipt. Check the writer has
stopped, inspect the files and shared membership, then preview the same
request again. Finish the pending operation before changing direction.

After `switched`, keep both installations and the verified 0.6.1 launcher.
For an offline return to an original stable 0.6.0 installation, omit the
manual takeover options and preview the retained selection.

```bash
graphvon-obtain --switch --stable 0.6.0 "${consumers[@]}"
```

For an original preview, substitute its exact selector, for example
`--preview 0.5.0`. Review and approve the return separately. Retain any
newer installation still used by a returned 0.3.0 client. Repeat the
active request and check for `current` without new writes. Clear
`original=()` before another forward switch once a pin exists. After
each direction confirm the project choices, selected interpreter, both
Git events, refusal and corrected retry, client behavior and neighboring
worktrees. For a broader check see [Upgrade the selected project](#upgrade-the-selected-project).

<a id="check-transfer-interfaces-together"></a>

### Switch to 0.6.0 and return offline

The following procedure targets 0.6.0. In particular, the separate
0.5.1 step for a 0.5.0 origin belongs to this older route.
For 0.6.1 use [the ordered switch](#preview-an-ordered-switch-to-061).

Use the verified 0.6.0 entry in the original Git root. Changing the user
command with `--global-tool` leaves the project selection unchanged. Keep both isolated
installations, their exact release records, unpacked bundles, compatible
dependencies and the same Linux base interpreter. Pause writers, events,
clients and worktree changes across the group until verification. Keep
project roles, method decisions, source revisions, notices, local edits,
independent controls and the complete original selection.

The example starts with **0.5.2**. For **0.5.1**, follow the same steps
using its original files and `--preview 0.5.1` for return and Git checks.
A version label alone cannot identify the original kit. Compare the archive
and manifest SHA-256 values separately with the verified inputs for that
preview. The two previews have distinct archives and distinct manifests.

For either preview, require its original archive, manifest,
wheel and verified installation with a settled version 2 adoption journal
and Graphvon's supplied Git pair. Use absolute paths. Set `previous_record`
and `previous_supply` to that release's saved REST record and supply directory,
and `record` and `supply` to the exact 0.6.0 inputs. Each supply contains
the matching tar, checksum and approved dependency wheels.

**With an existing pin**, compare metadata first. Expect `channel change`
with direction `newer`. Check the files and compatibility separately.
Leave `original` empty for this route.

```bash
original=()
graphvon-obtain --check-update --stable 0.6.0 --record "$record" --offline "$supply"
```

**Without a pin**, to bring a manual adoption under the entry's management,
set `prior_bundle` to the verified original unpacked kit, `prior_python` to
its absolute `bin/python` and `profile` to the original selection JSON.
The entry records a reference and leaves the original installation with
its owner. To keep direct installations without a pin instead, follow
**Switch versions with a version 2 journal** below.

```bash
original=(--from-bundle "$prior_bundle" --from-python "$prior_python"
          --from-record "$previous_record" --profile "$profile")
```

**For either route**, start with `consumers=()` in the same Bash shell.
Add the applicable options before preview. Use them again on confirmation,
recovery and return.

- For an active client add `consumers+=(--codex-settings "$codex_settings")`
  with the reviewed inventory. Verify equivalent and independent registrations
  in every active scope.
- For an existing common pair add
  `consumers+=(--shared-python "$shared_python" --shared-bundle "$shared_bundle")`.
  Use the common owner's verified interpreter and matching unpacked kit.
  Keep the interpreter outside both local installations and all worktrees.
  A pair on a third release requires its own kit. Verify both hooks, the
  common record, every registered neighbor, each selected profile and method,
  and inactive worktrees. A missing or incompatible reader needs its owner's
  resolution. This route retains the executor. Replacement needs separate
  coordination. Initial shared setup uses `--shared-python` without
  `--shared-bundle` as described below.

Preview the switch. Stop on any refusal or unexpected identity.

```bash
graphvon-obtain --switch --stable 0.6.0 "${original[@]}" "${consumers[@]}" \
  --record "$record" --offline "$supply"
```

Review the private `preparation` directory, `owner_uid` and `lifetime` for
each new reference or installation. Compare `entry`, `source`, `target` and
`executors` with the launcher, current and destination interpreters, the
0.6.0 transition client and any shared interpreter. Check `plan.effects`,
owners and retained files. For a common pair verify `plan.shared_pair`
shows `retain`, the approved version, revision, manifest and executor digest,
worktree count and selections. Resolve changed membership before proceeding.

With approval, repeat the command with `--coordinated` and type `switch`
only for the fresh reviewed plan. Press Enter to cancel. For interruption
see **Resume interrupted preparation or switching**. Repeat the same target
and inputs, including the original options for a pending manual reference.
Never switch direction while preparation or publication is unresolved.

After `switched`, check the actual index and set `message` to an approved
message file's absolute path. Check the active release, `python`, `git_python`
and both Git decisions.

```bash
graphvon-obtain --check-git --stable 0.6.0 --message "$message"
```

For **offline return**, keep the 0.6.0 launcher. Both routes now have a
pin. Omit the manual reference options. Preview the return to the original
0.5.2 installation with its own record and supply.

```bash
graphvon-obtain --switch --preview 0.5.2 "${consumers[@]}" \
  --record "$previous_record" --offline "$previous_supply"
```

After approval, repeat with `--coordinated`, confirm `switch` and run
`graphvon-obtain --check-git --preview 0.5.2 --message "$message"`.
After each direction, test real automatic Git and client events, including
refusal before effect and a corrected retry. Verify retained project files
and decisions, neighboring selections and inactivity in unselected trees.
Explicit checks cannot establish automatic invocation. Rehearse another
forward switch using the retained pin and local supplies. Clear `original=()`
for that new switch. Keep the applicable `consumers` options and review the
fresh plan before confirming.

<a id="update-a-project-to-050"></a>

<a id="update-a-project-to-052"></a>

<a id="update-a-project-to-051"></a>

**Earlier inputs for the 0.6.0 target.** From 0.5.0 first switch to `--preview 0.5.1`
with its exact record and supply. Use the verified 0.6.0
`graphvon-obtain --switch` entry with PyYAML for that step in both directions.
It verifies the original 0.5.0 and 0.5.1 providers without changing their
permissions. The original 0.5.1 client requires matching reader modes.
For existing shared hooks keep the original executor and kit. Include `--shared-python`
and `--shared-bundle` on repeat as well. Settle each step before the
next and reverse the sequence for return. The manual reference options
also accept the reviewed 0.3.0, 0.4.0 and 0.4.1 kits with compatible
selections. Keep their own records for return. In-place `--recover` is
limited to direct 0.4.0 and 0.4.1 installations.

The 0.3.0 and 0.4.x kits cannot read project-defined skill or template roles or a partial Git event selection. Keep a compatible profile in both directions. For 0.2.0 use the original kit and recovery instructions.

### Upgrade the selected project

Use the 0.6.1 command at the original Git root to review the requested
release and the providers the project relies on. An updated pin can still
leave an old command, a shared interpreter or a client in use.
`--full-upgrade` includes the project switch. Choose it separately from
`--switch`, `--check-git`, `--global-tool` and `--apply`.

The following example starts from a settled pin with the supplied Git
pair and no shared executor. Set `record` and `supply` as in
[the ordered switch](#preview-an-ordered-switch-to-061). Use absolute
paths for the project's `requirements` and the reviewed `codex_settings`
inventory, even when no client integration is selected. Keep those files
and the observations private, outside the checkout. Fill in the relevant
inputs below before running the preview.

```bash
upgrade=(--full-upgrade --stable 0.6.1 --record "$record" --offline "$supply"
         --requirements "$requirements" --codex-settings "$codex_settings")
```

- For a supported direct installation without a pin add
  `upgrade+=("${original[@]}")` using the original inputs defined above.
- For an existing shared pair supply `--shared-python` and the corresponding
  `--shared-bundle`. To preview a group transfer include
  `--target-shared-python "$target_shared_python"` for the verified durable
  target interpreter outside the project environments. For each selected
  neighbor without a pin add `--direct-participant FILE`. Use a version 1
  JSON object with absolute paths for `root`, `record`, `bundle`, `python`
  and `profile`. Confirm every member's own selection and send policy.
- Confirm the owner and policy of `pre-push` separately from the commit
  checks. Have the operator reconcile independent client definitions and
  verify the loaded commands and trust. The upgrade grants no trust.
- To include an authorized replacement of the global uv commands, use a
  separate launcher and include `--tool-owner` with the same trusted record.
  Coordinate with the other users of those commands.

```bash
graphvon-obtain "${upgrade[@]}"
```

Compare the proposed effects with the active providers and the independent
requirements. Stop if a selected role is missing from the plan, an unselected
role would be activated, or an owner cannot account for an installation.
Do not expand a one-event or client-only selection to make the example fit.
Keep the existing configuration until a compatible route is confirmed.

Pause competing users, writers, events and worktree changes. For an
approved operation repeat the command with `--coordinated`. Include
`--shared-owner` only with the approved target shared interpreter and
`--push-owner` only for a separately approved transfer of the owned
`pre-push` launcher. Confirm `upgrade` for the plan displayed. A global
replacement also requires confirmation of `tool`. Check every affected
worktree and the retained send policy afterwards.

#### A project-owned method without a generated profile

Consider a single checkout whose settled version 2 journal records
only the project-owned method. Neither installation requires a local
notice for this selection. Check the original selection file, for example
`{"version":1,"method":"practice.toml","templates":{},"skills":{},"handlers":{},"codex":false}`.
Keep the empty maps explicit. Confirm that no Git or client hooks are
selected. Stop if a required profile, notice or handler is missing.

To stay unpinned, follow [Switch versions with a version 2 journal](#switch-versions-with-a-version-2-journal).
To review a managed upgrade from a direct 0.6.0 installation, use the
verified 0.6.1 launcher and the `--full-upgrade` request above. Supply
the original `--from-record`, `--from-bundle`, `--from-python` and
`--profile` inputs. Here `--profile` names the selection file. With a
settled pin, omit those four options and verify the active selection.
Supply the reviewed `--codex-settings` inventory even when there are no
client hook files. If the preview cannot confirm the original selection,
preserve the installation and reconcile it with its owner.

Include `method` in `roles` in the `--requirements` file. If the selected
method differs from the offer, review the owner's decision for the current
`roles.method.binding`. Reinspect with that alternative before collecting
observations for the new overall `binding`.

For example, include this case alongside the separate command checks.

```json
{"item":"method","example":"Use the selected review rule","outcome":"invoked","effect":"visible"}
```

In both `existing` and `fresh` processes, observe the automatic use of the
selected method and its visible result. An `allowed` action with an
`applied` effect can also demonstrate use. Verify every declared refusal
as well. Two refusals, one in each process, leave successful use unverified
even if `cli` passes.

#### Declare and verify full coverage

In the version 1 requirements JSON list the required roles independently
of the current installation. For example, this excerpt describes only
the client preflight and one form. Complete the list for your project.

```json
{
  "version": 1,
  "roles": ["preflight", "template:guide"],
  "owners": {"preflight": "Client operator"},
  "cases": [
    {"item": "preflight", "example": "Permitted edit", "outcome": "allowed", "effect": "applied"},
    {"item": "preflight", "example": "Out-of-scope edit", "outcome": "refused", "effect": "prevented"},
    {"item": "template:guide", "example": "Read the selected guide", "outcome": "invoked", "effect": "visible"}
  ],
  "alternatives": []
}
```

Use the role names in the report, including applicable `cli`,
`cli:<command>`, `profile`, `method`, `template:<role>`, `skill:<role>`,
`pre-commit`, `commit-msg`, `pre-push`, `SessionStart`, `preflight`,
`ai_docs` and `Stop`. Match `worktree:<identity>:<event>` to its reported
root. Include required roles missing from the installed selection.
Supply the owners of independent registrations. Preserve local edits.
For a reviewed local alternative record the exact `item` and role
`binding`, `owner` and applicable `decision` in `alternatives`. Confirm
the original decision. A stale Graphvon executable cannot qualify as a
project alternative.

Reinspect with the final requirements. Use version 2 observations as
described under **Checkout inspection**, with the full upgrade's top-level
`binding`, matching role keys and exact example text. Verify the loaded
provider before recording `loaded_sha256`. For non-client roles set
`enabled`, `trusted` and `timeout_ms` to JSON null. Check the required
examples in an existing and a fresh process. For each decision handler
observe a successful action and a refusal before effect. Check startup
and Stop through their visible results. A manual run cannot establish
automatic invocation. The version 2 report matches entries by role,
process and example. Even a complete report cannot establish that two
handlers ran on the same attempt. For each process, compare the actual
invocation records and both decisions with the effect at the recipient
for that exact attempt. Leave joint verification open if the association
is uncertain.

Once the project is on the target and all transfers have settled, repeat
the full request with the current inputs and observations. Omit the
initial manual takeover inputs after the pin has been established.
For the pinned example above, run the following check.

```bash
graphvon-obtain "${upgrade[@]}" --observations "$observations"
```

Read the final report. A successful preview alone can exit 0. Check
`roles`, `pending`, `held` and `coverage_gaps`. A final `complete: true`
concerns the reported examples. Review `exceptions` separately when the
status is `verified with exceptions`. Verify the required selection,
actual providers and effects independently before relying on them.
Exit 1 can mean pending checks or a declined confirmation. Exit 2 means
the operation is unconfirmed.

After interruption or a lost reply, determine whether the writer stopped
and inspect the actual changes. Keep both supplies, journals, settings,
policy and any `.upgrade` receipt. Resume with the same target, original
inputs and scope of approval. Reconcile uncertain effects with their
owners before retrying. Finish pending transfers before returning to a
retained version, then repeat the provider checks and observations.

### Select a new shared pair or user command

For initial shared setup confirm the common owner's authorization and
the full profile. Use the independently verified shared interpreter.
For an active client include `--codex-settings "$codex_settings"`.

```bash
graphvon-obtain --stable 0.6.1 --profile "$profile" \
  --record "$record" --offline "$supply" --apply \
  --shared-python "$shared_python" --shared-owner --coordinated
```

To change only the user-level command, coordinate its users and run a
separate verified 0.6.1 launcher. Keep each release's trusted record, tar,
checksum, wheel and approved dependencies for offline return. Preview first.

```bash
graphvon-obtain --global-tool --stable 0.6.1 --record "$record" --offline "$supply"
```

By default, `uv tool install` gets a new temporary wheel path on each
replacement, which can grow the cache. To reuse a stable path, add
`--tool-wheel "$target_wheel"` to the preview above. This option requires
`--offline` and either `--global-tool` or `--tool-owner` with
`--full-upgrade`. Set `target_wheel` to the absolute path of
the target archive's verified wheel with its original name. Keep it in a
private directory outside uv tool and cache storage, without links or
other writers. The file must belong to you and deny group and other writes.
Each parent must belong to you or root. Group or other write access on a
parent requires the sticky bit. Keep the file in place through installation
and reuse that path on return. Keep the same approved local or cached
dependency sources. Cache size still depends on uv and those inputs.

Check the release and `tool_wheel` in the replacement plan. Repeat the same
options with `--coordinated` and confirm `tool` only if the fresh plan agrees.
With an explicit wheel, the entry checks its name and digest against the
release and compares installed Graphvon files with the wheel, excluding
the generated `RECORD`. A replacement also checks the wheel against the
archive. After checking the installed commands, the launcher rechecks
any supplied release record and retained wheel before reporting
`global tool selected`. A `global tool current` result leaves the command
unchanged and does not test the return supply.

If the retained wheel or release record disappears or changes, restore
the verified inputs before previewing again. If installation is unconfirmed,
the previous command may already have changed. Check `uv tool list` and
resolve the commands in a fresh shell before any retry. Preserve both
supplies and reconcile unexpected paths with the tool owner. To return,
preview and confirm the previous channel and version with its own inputs
and wheel path. After either change, resolve the command in a fresh shell
and check each project's independent pin, interpreter and active events.

### Protect the installation used for Git checks

An earlier `pre-push` launcher can write Python bytecode to its own
managed installation. The next integrity check can then refuse even
if the Git operation was permitted. Before a permitted push with a
potentially affected launcher, make sure the actual process starting Git
has `PYTHONDONTWRITEBYTECODE=1`. An environment setting in another
terminal does not affect a running editor.

If inspection already reports a changed installation, preserve the
original release files, pins, registration, journal, policies and
selected handlers. Removing a cache cannot recreate the original
directory identity. Reconcile the affected installation before changing
its selection. A successful pre-commit check does not establish that
pre-push ran or left the installation usable.

The message `The retained installation changed.` leaves the cause
unconfirmed. Use **Checkout inspection** from a separate verified
environment. Preserve the original consumer bindings. A fresh environment
cannot validate an existing pin. A switch and an installation repair
require separate evidence.

After an authorized change or return, identify the exact interpreter
and existing policy of the send hook. Verify a permitted operation and
a required refusal in an authorized trial, then check the installation
again. For a return to an earlier launcher, retain the corresponding
protection before using Git. Full upgrade can refuse to transfer a send
hook to a release without the required launcher protocol. Check the
actual binding before choosing a return, even with the same Python path.
If the send handler stays on another version, record it separately and
verify it with its owner.

### Review an affected Alpha 4 pin with Alpha 6

A retained Alpha 4 installation can fail verification after its own
send hook created bytecode. Start at the exact Git root. Keep the
original installation idle. Stop other writers and preserve the pin,
choice, journal, send policy, installation ID and all registrations.
This procedure replaces the affected installation with verified Alpha 4
files. It does not change the selected release to Alpha 6.

Pause all users of the release storage until recovery and verification
finish. On a volume without `RENAME_NOREPLACE`, recovery may replace an
empty directory only in the coordinator's private storage, with all writers
paused, and only if this operation created and verified that reservation.
If another process writes during the pause, protection against replacement
is no longer guaranteed. If an interruption leaves an unconfirmed empty
directory, preserve all files and directories in place. Reconcile ownership
with the storage owner before continuing. Never remove it automatically.

Check that the active pin is an original managed Alpha 4 installation,
either the initial choice or a retained version. Require the supplied
Git pair in the default slots, the pin's own earlier `pre-push` binding,
an unchanged policy and a selection with Codex disabled. For a shared pair, coordinate all members
and keep their separate verified executor. Resolve an unfinished transfer
first. Only a reproducible bytecode change from the earlier sender is
eligible. Stop on any other difference.

Use a separate verified Alpha 6 environment with the same base Python.
Set `alpha_python` to its absolute `bin/python` path. Set `a4_record` to
the original published `v0.6.2a4` REST release record and `a4_supply` to
the directory holding its verified archive, checksum and exactly one
trusted compatible PyYAML wheel. Set `selection` to the independently
retained original selection JSON. Its bytes must match the saved selection. Keep all inputs outside the affected
installation and its recovery directory. Use absolute paths.

Use an offline shell with `UV_INDEX`, `UV_DEFAULT_INDEX`, `UV_INDEX_URL`,
`UV_EXTRA_INDEX_URL` and `UV_FIND_LINKS` unset. The preview prepares a
temporary clean installation to compare with the original. Use a compatible
uv and stop if the original installer layout cannot be reproduced.

```bash
"$alpha_python" -I -B -m graphvon.obtain --recover-pin \
  --record "$a4_record" --offline "$a4_supply" --profile "$selection"
```

For a new recovery require `status: review`. Check the release,
`original_pin`, `selection`, `policy_sha256`, shared participants and
identified bytecode with their owners. Check the proposed replacement
and `retained`, the proposed location for the original. Keep this report private.
Keep all participants idle. Only after explicit approval, set `plan_id`
to the complete reviewed `plan_id` and repeat with the same inputs.

```bash
"$alpha_python" -I -B -m graphvon.obtain --recover-pin \
  --record "$a4_record" --offline "$a4_supply" --profile "$selection" \
  --accept-current "$plan_id" --coordinated
```

After `status: recovered`, preserve the original at `retained`. Check
the active Alpha 4 pin, selection and policy from the independent client.
Keep the old send hook idle. Review **Upgrade the selected project**
with its owners for a separate transfer to a verified release with
the corrected sender. Include the current requirements, affected shared
members and the send owner's explicit `--push-owner` approval for that
transfer. Verify the actual Git decisions and inspect the pin again.

After a lost reply, wait for the writer to exit and repeat the first
command with the original inputs. For `recovery pending`, match the
original approval and complete plan ID before repeating the approved
command. For `recovered`, verify `replacement_pin` and the retained
original. On `recovery unconfirmed` (exit 2), preserve both installations
and reconcile the reported discrepancy first. Never delete the cache,
change the recorded digest or use another installation as proof of repair.

## Manage selected projects locally

Since Alpha 4, Graphvon can coordinate several explicit Git roots under
one local account. Each owner chooses what the operator can inspect or
update. Registration leaves project checks and feedback collection alone.
Protect the account's plans and local paths.

For this example use the verified Alpha 6 kit. Set `alpha_python` to the
absolute path of that environment's `bin/python`. From a settled checkout
with its owner's approval, choose a name and register for inspection only.

```bash
manage=("$alpha_python" -I -B -m graphvon.manage)
"${manage[@]}" register first --group trial --allow status
"${manage[@]}" list
"${manage[@]}" status --here
```

The same subcommands are available under `graphvon-obtain manage`.
For read-only authority, use the permitted inspection commands and stop.
The management plan itself needs the project's update grant and can write
private preparation files. A status or feedback grant alone is insufficient.
At the second root register a different name in the same group with
its own approved options.
Choose a group with no other members for this example. Inspect it with
`status --group trial`. Check which interpreter
the Git hooks and the active client actually use. A summary needs both
`--allow feedback` and a separate active review grant. An unavailable
summary leaves the installation decision independent. To read a permitted
Alpha 3, 4 or 5 summary, register with `--feedback-python` pointing
to the selected environment's absolute `bin/python` path. Keep its matching
`bundle` next to that environment outside Git. Use the same base Python
executable as the manager. Check `feedback --group trial` for each
authorized result and any unavailable readers. A previous reader can
report the number of linked notes while the number of distinct calls
with notes remains unknown. Recheck permissions and the reader selection
after a switch and again after a return.

For a change, re-register each intended target with its approved groups,
channel and grants, including `--allow update`. Re-registration replaces
earlier decisions and invalidates existing plans. An approved
`--requirements` inventory requests a full upgrade. Without one, verify the narrower selection switch
separately from additional providers. Check shared Git membership and
each owner's authority before a shared change.

Set `alpha_record` and `alpha_supply` to absolute paths for the verified
full REST record and offline supply. Start with two independent settled
0.6.1 pins and retain both original environments. A preview can prepare
private inputs. Inspect the membership and exact target.

```bash
"${manage[@]}" plan --group trial --preview 0.6.2a6 \
  --record "$alpha_record" --offline "$alpha_supply" --strict
```

Strict mode requires the whole selection to be ready before starting.
Independent ready projects can proceed without strict mode. A failure
cannot undo completed effects across roots. After separate approval
and coordination with other writers, set `plan_id` to that plan's ID.

```bash
"${manage[@]}" apply "$plan_id" --coordinated
"${manage[@]}" show "$plan_id"
```

Check each project's result against the actual installation and its
required events. Missing observations can leave a completed switch
pending. Preserve the plan, supplies and installation journals.
Review partial results individually. Use `pause "$plan_id"` to request a
stop at a safe boundary. After loss of a reply, inspect the native state
and confirm the prior writer stopped. Resolve uncertain effects before
`resume "$plan_id" --coordinated`. Changed inputs may require a new plan.
For a return, review a separate plan for the affected roots. For example,
if only the first project changed, preview its retained stable pin.

```bash
"${manage[@]}" plan --name first --stable 0.6.1
```

Confirm the original target before using the newly approved plan ID
with `apply` and `show`. Verify the restored selection and events. Use
`detach` at a registered root to leave management. End live feedback
access separately with `revoke` in that checkout.

## Switch from a retained Alpha 2 pin and return

For a settled 0.6.2a2 pin with the supplied Git pair, one worktree and
an unchanged selection, retain the original Alpha 2 installation. Pause
writers and use the verified 0.6.2a3 interpreter for both directions.
Set `alpha_python` to its absolute path, `alpha_record` to the verified
Alpha 3 REST record, `alpha_supply` to its offline supply directory and
`message` to a reviewed message file. Use absolute paths at the Git root.

```bash
"$alpha_python" -I -B -m graphvon.obtain --switch --preview 0.6.2a3 \
  --record "$alpha_record" --offline "$alpha_supply"
```

Check the original and proposed versions, both executors and the retained
selection. The two packages can share the 0.6.2 installation state.
After approval repeat with `--coordinated` and confirm `switch`. Verify
the selected version and both Git decisions before trying the return.

```bash
"$alpha_python" -I -B -m graphvon.obtain --check-git --preview 0.6.2a3 --message "$message"
"$alpha_python" -I -B -m graphvon.obtain --switch --preview 0.6.2a2
```

The second command previews a return to the retained Alpha 2 pin offline.
Review this plan separately. After approval repeat the switch command with
`--coordinated` and confirm `switch`. Verify the original pin and events.

```bash
"$alpha_python" -I -B -m graphvon.obtain --check-git --preview 0.6.2a2 --message "$message"
```

If either change is interrupted, keep both supplies and reconcile the
existing selection before changing direction. A direct installation
without a retained pin has a separate procedure.

## Optional project feedback

Collection and local review start off. Installing the preview and enabling
its project checks leave feedback off. Ordinary work and project practice
reviews can continue without it. Run these commands at the intended Git
root. First set `alpha_python` to the absolute path of the verified
0.6.2a6 environment’s `bin/python`. Only this local account should have
access to the feedback directory under `~/.local/state/graphvon/feedback`.
Keep the checkout available until you have cleared any unwanted records.

```bash
"$alpha_python" -I -B -m graphvon.feedback status
```

If the project chooses to participate, run `enable` in that checkout.
After a normal supported call, inspect `report` locally. The report can
contain private notes. A call records the executing version when known,
the operation, its outcome and elapsed time. A neutral handler reply
leaves the actual edit unconfirmed. Missing observations stay unknown.

```bash
"$alpha_python" -I -B -m graphvon.feedback enable
"$alpha_python" -I -B -m graphvon.feedback report
```

For a verified omission without a recorded event, follow **Decide which
case matters** below. With permission, put the finding in `finding` and
set `note_id` to a fresh 32-character lowercase hexadecimal value. Keep
that ID available to check a lost reply before any exact retry.

```bash
printf '%s\n' "$finding" |
  "$alpha_python" -I -B -m graphvon.feedback note missed --topic scope --id "$note_id" --stdin
"$alpha_python" -I -B -m graphvon.feedback report
```

Use `--event` with an ID from the local report to link a note to one
observed call. Keep an unobserved problem separate. Each checkout must
explicitly `grant` live review before this account can use
`review ROOT_A ROOT_B` to see its summaries. Use `revoke` to end live
review. These controls assume a trusted local account. Anyone with full
access to the same account can read its private files directly.

Check `summary.operations` in the local report for each operation's
timing and decisions. Follow the note's event to see which check it
describes. A handler duration measures one invocation. Concurrent
handlers can overlap, so adding durations cannot measure wall time.

Use a verified finding for an authorized handoff. Set `out` to a new absolute filename in a directory
owned by your account with mode 0700 outside Git and the feedback store.
The file includes observation handles, UTC days, versions, operations,
decisions, durations and feedback categories. Handles let a recipient
recognize the same observation in later copies. A report contains no
automatic copy of your private comment or of a local event ID.

Preview with `share --to FILE`. To explain one problem, set `note_id` to
its local note ID and supply a separate, reviewed line of text. Omit
names, paths, commands, secrets and any other private details. The text
you type will be visible to the reader. Review it before approving.

```bash
feedback=("$alpha_python" -I -B -m graphvon.feedback)
description='The previous report format lost its currency during export.'
printf '%s\n' "$description" |
  "${feedback[@]}" share --to "$out" --describe "$note_id" --stdin
```

Check the whole proposed summary, explanation and destination. Stop
here to cancel. Only after approval, set `plan` to that preview's
`plan_id` and repeat with the same text and destination.

```bash
printf '%s\n' "$description" |
  "${feedback[@]}" share --to "$out" --describe "$note_id" --stdin --approve "$plan"
```

A changed decision, explanation, directory or report can require a new
preview. When writing two files to one folder, create the first before
previewing the second. Transfer each file through an approved channel.
Graphvon sends nothing over the network. Copies remain with their readers.

Use `combine FILE_A FILE_B` on regular files owned by the reading account
with mode 0600 and no additional hard links. An updated snapshot can add
a note to a call already included in the earlier copy. The call counts
once. Equal timings on independent calls still count separately. Keep
conflicting copies for investigation. Re-export older aggregate-only
reports from the local records before combining. The result cannot tell
you how many projects never opted in, or which calls were unobserved.

Use `disable` to stop recording and end live review. Use `clear` to
remove the local observations and notes and turn collection off. Copies
already delivered remain with the recipient. Recheck `status` after
a version or installation change. Retain this client to manage local
feedback if returning to an earlier release. Confirm the earlier reader can open the retained history with the expected links. Recheck collection and review permissions separately after changing versions.

### Decide which case matters

A coordinator or another investigator can follow a significant result
back to the original request and verify its effect at the recipient.
The coordinator checks the conclusion. For example, an accepted commit can
still leave an old export without its currency. Verify the missing field
before describing the impact. Keep controlled tests separate from reports
of ordinary use. There is no minimum number of reports.

With permission and local collection enabled, write one useful note about
the finding. Include what was expected, the observed consequence and the
next check. Link a verified event when it exists. With no matching event,
omit `--event`. Record the result of the check and the assessment of its
value separately. Sharing is a separate decision.

Since Alpha 5, read `judgments` alongside the observations in a `report`.
`not_reported` leaves the outcome's value to the recipient unknown.
`reported` means a note exists. The coordinator must still verify the
consequence and distinguish a controlled exercise from everyday work.

### Check capacity before a retry

Since Alpha 5, local `status` and `report` include `capacity`.
Events and notes share a limit of 4,096 entries. Check `used`, `remaining`
and `full`. A new note that cannot fit returns `unavailable` with
`code=capacity`. Check any earlier attempt using its original ID. A
matching retry can confirm the saved note without using another slot.

Check `recording_coverage`. A known gap is `incomplete`. The value
`unknown` allows for missing attempts even when no gap flag was recorded.
Use an independent count to check coverage. Never rerun the underlying
action to reproduce a missing observation. A private report can include
sensitive text. It cannot serve as an imported history or an approved
summary. Keep records unless their owner separately chooses deletion.

## Bootstrap an exact preview with standard tools

For Alpha 6 use the published prerelease record and all three matching
files. Stop if the record, archive, checksum or wheel is unavailable.

<a id="try-alpha-062a6"></a>

### Verify the 0.6.2a6 Alpha

Use a separate empty download directory. Keep stable files, settings and
pins intact. If you need an offline return, start with the verified
0.6.1 pin described below. A first installation of Alpha has no previous
stable pin to restore.

```bash
version=0.6.2a6
```

Follow [Save the REST release record](#save-the-rest-release-record)
through the download step with this value. Require `tag_name` equal to
`v0.6.2a6`, `draft` false and `prerelease` true. Read **Verified inputs**
for this exact tag. Stop if the record or any asset is unavailable.
Check `graphvon-0.6.2a6.tar`, `graphvon-0.6.2a6.tar.sha256` and
`graphvon-0.6.2a6-py3-none-any.whl` using
[the delivery checks](#check-the-delivery-before-installation). Follow
[Install and preview](#install-and-preview) through the module and version
check in a separate `candidate_env`. Require version `0.6.2a6`.

Set `supply` to the absolute directory with the checked Alpha downloads
and approved dependency wheels. Keep `record` and `candidate_env` as
absolute paths for this Alpha. Choose one procedure at the receiving Git root.

**New project.** Preview the starter plan in a checkout with free default
Git slots and no other worktree.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --preview 0.6.2a6 --starter \
  --record "$record" --offline "$supply"
```

After approval, run the next command and type `apply` to confirm the
fresh plan. Follow [the first check](#review-and-run-the-first-check)
for the selected files and Git index.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --preview 0.6.2a6 --starter \
  --record "$record" --offline "$supply" --apply
```

**Switch from a stable pin and return.** This example uses a settled
0.6.1 pin and the supplied private Git pair in a single checkout. Use the
same base Python for both releases. Retain the stable record, supply,
environment and project selection. Pause competing writers and Git events.
This example excludes a separate pre-push hook. For installations
with a separate sender, review [the send hook](#protect-the-installation-used-for-git-checks)
and the [project upgrade](#upgrade-the-selected-project) with its owner.
For shared or client registrations, review all consumers before any change. See [interrupted preparation](#resume-interrupted-preparation-or-switching)
if the version store lacks directory creation times.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --preview 0.6.2a6 \
  --record "$record" --offline "$supply"
```

Review the exact source and target, interpreters, selection and effects.
The installation state may be labelled `0.6.2`. The target package must
still be `0.6.2a6` on the preview channel. After approval, run the next
command and type `switch` for the reviewed plan.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --preview 0.6.2a6 \
  --record "$record" --offline "$supply" --coordinated
```

After `switched`, review the actual index and set `message` to the absolute
path of an approved commit message. Check both Git events. Resolve any
pending operation before changing direction.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --check-git --preview 0.6.2a6 --message "$message"
```

To return offline, keep using the verified Alpha launcher. Preview the
retained stable pin. Run the second command and confirm `switch` only
after reviewing and approving the return plan.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --stable 0.6.1
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --stable 0.6.1 --coordinated
```

Check the active version and both events again after the return.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --check-git --stable 0.6.1 --message "$message"
```


<a id="switch-from-a-retained-alpha-5-pin-and-return"></a>

### Verify the 0.6.2a5 Alpha

**Try Alpha 6 from Alpha 5 and return.** Start with a settled Alpha 5
pin and one worktree using the supplied local Git pair. Keep the verified
`v0.6.2a5` record, archive, checksum, matching wheel, original environment
and project selection. Require the same base Python. For any additional
providers, review [the selected project](#upgrade-the-selected-project)
with their owners before proceeding.

Use the [Alpha 6 procedure](#verify-the-062a6-alpha) with its verified
`candidate_env`, `record` and `supply`. Pause competing use and preview the
forward switch from the Git root. Require source `0.6.2a5`, target
`0.6.2a6` and `preview: true` for both. The single state `["0.6.2"]` in
`plan.migration_path` still requires verification of both packages.
After approval follow the Alpha 6 activation and Git checks above.
Stop before the stable return commands.

With the same Alpha 6 client, preview the offline return to Alpha 5.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --preview 0.6.2a5
```

Inspect the original target and all effects. After separate approval,
repeat that command with `--coordinated` and confirm `switch` only for the
reviewed plan. Verify the restored selection and policy. Keep `message`
set to the absolute path of the approved message.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --check-git --preview 0.6.2a5 --message "$message"
```

Verify feedback collection and live review separately on each side.
A change of version grants neither permission.

**Skip Alpha 5 from an intact Alpha 4 pin.** The same single-worktree
route can use source `0.6.2a4` and target `0.6.2a6` without installing
Alpha 5. Use the verified Alpha 6 launcher in both directions. Select
`--preview 0.6.2a4` for the return and its Git check. If the inventory
has changed, preserve the installation and [review recovery eligibility](#review-an-affected-alpha-4-pin-with-alpha-6)
before considering a switch.

### Try Alpha 0.6.2a5

These earlier steps use the Alpha 5 kit and its own verified inputs.

Use a separate empty download directory. Keep stable files, settings and
pins intact. If you need an offline return, start with the verified
0.6.1 pin described below. A first installation of Alpha has no previous
stable pin to restore.

```bash
version=0.6.2a5
```

Follow [Save the REST release record](#save-the-rest-release-record)
through the download step with this value. Require `tag_name` equal to
`v0.6.2a5`, `draft` false and `prerelease` true. Read **Verified inputs**
for this exact tag. Stop if the record or any asset is unavailable.
Check `graphvon-0.6.2a5.tar`, `graphvon-0.6.2a5.tar.sha256` and
`graphvon-0.6.2a5-py3-none-any.whl` using
[the delivery checks](#check-the-delivery-before-installation). Follow
[Install and preview](#install-and-preview) through the module and version
check in a separate `candidate_env`. Require version `0.6.2a5`.

Set `supply` to the absolute directory with the checked Alpha downloads
and approved dependency wheels. Keep `record` and `candidate_env` as
absolute paths for this Alpha. Choose one procedure at the receiving Git root.

**New project.** Preview the starter plan.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --preview 0.6.2a5 --starter \
  --record "$record" --offline "$supply"
```

After approval, run the next command and type `apply` to confirm the
fresh plan. Follow [the first check](#review-and-run-the-first-check)
for the selected files and Git index.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --preview 0.6.2a5 --starter \
  --record "$record" --offline "$supply" --apply
```

**Switch from a stable pin and return.** This example uses a settled
0.6.1 pin and the supplied private Git pair in a single checkout. Use the
same base Python for both releases. Retain the stable record, supply,
environment and project selection. Pause competing writers and Git events.
This example excludes a separate pre-push hook. Before a switch or
return with that hook, read [the send hook procedure](#return-with-a-separately-installed-send-hook).
For shared or client registrations, review all consumers before any change. See [interrupted preparation](#resume-interrupted-preparation-or-switching)
if the version store lacks directory creation times.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --preview 0.6.2a5 \
  --record "$record" --offline "$supply"
```

Review the exact source and target, interpreters, selection and effects.
The installation state may be labelled `0.6.2`. The target package must
still be `0.6.2a5` on the preview channel. After approval, run the next
command and type `switch` for the reviewed plan.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --preview 0.6.2a5 \
  --record "$record" --offline "$supply" --coordinated
```

After `switched`, review the actual index and set `message` to the absolute
path of an approved commit message. Check both Git events. Resolve any
pending operation before changing direction.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --check-git --preview 0.6.2a5 --message "$message"
```

To return offline, keep using the verified Alpha launcher. Preview the
retained stable pin. Run the second command and confirm `switch` only
after reviewing and approving the return plan.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --stable 0.6.1
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --stable 0.6.1 --coordinated
```

Check the active version and both events again after the return.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --check-git --stable 0.6.1 --message "$message"
```

### Switch from a retained Alpha 4 pin and return

Keep the original Alpha 4 record, archive, checksum, matching wheel and
original environment. For a trial from a settled 0.6.2a4 pin, follow the
forward switch above with the verified Alpha 5 inputs. Use the same Alpha 5
interpreter with `--preview 0.6.2a4` for the return instead of the stable
selector. Review the project selection, actual interpreter for each event,
send policy and earlier feedback reader before proceeding.

An earlier send hook can still write bytecode inside its installation.
Follow **Protect the installation used for Git checks**. If the earlier
environment cannot retain the agreed policy and controls, stop and review
the sender separately with its owner. Verify the selected installation
again after the actual authorized operation.

### Return with a separately installed send hook

The simple return assumes an intact earlier pin and the supplied Git
pair. If an Alpha 5 pre-push handler must stay active, keep the newer
installation and review its send policy with the owner. A plain switch
can refuse this configuration. The older release cannot take over the
new launcher. Do not authorize that transfer.

For this Alpha 5 to Alpha 4 return, use the separate verified Alpha 5
`candidate_env` at the original Git root.
Set `a4_record` and `a4_supply` to the trusted Alpha 4 record and supply.
Set `requirements` to the reviewed inventory including pre-push and all
required cases. Use absolute paths. Preview the change.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --full-upgrade --preview 0.6.2a4 \
  --record "$a4_record" --offline "$a4_supply" --requirements "$requirements"
```

Proceed only for a reviewed plan that keeps the Alpha 5 sender and
an owner decision permitting that split. Pause competing use, repeat
with `--coordinated` and confirm `upgrade`. Omit `--push-owner`. Expect
`upgrade pending` and exit 1 if the restored Alpha 4 pin still has
the Alpha 5 sender with `matches_target: false`. Verify the actual pin,
both Git decisions, the send policy and the integrity of both installations.
Keep the pending role open. This route cannot repair a damaged pin.



### Try Alpha 0.6.2a4

For this earlier trial use the Alpha 4 kit and its own verified inputs.
Check [the send hook](#protect-the-installation-used-for-git-checks)
before a Git operation. The examples below use just the private Git pair.

Use a separate empty download directory. Keep stable files, settings and
pins intact. If you need an offline return, start with the verified
0.6.1 pin described below. A first installation of Alpha has no previous
stable pin to restore.

```bash
version=0.6.2a4
```

Follow [Save the REST release record](#save-the-rest-release-record)
through the download step with this value. Require `tag_name` equal to
`v0.6.2a4`, `draft` false and `prerelease` true. Read **Verified inputs**
for this exact tag. Stop if the record or any asset is unavailable.
Check `graphvon-0.6.2a4.tar`, `graphvon-0.6.2a4.tar.sha256` and
`graphvon-0.6.2a4-py3-none-any.whl` using
[the delivery checks](#check-the-delivery-before-installation). Follow
[Install and preview](#install-and-preview) through the module and version
check in a separate `candidate_env`. Require version `0.6.2a4`.

Set `supply` to the absolute directory with the checked Alpha downloads
and approved dependency wheels. Keep `record` and `candidate_env` as
absolute paths for this Alpha. Choose one procedure at the receiving Git root.

**New project.** Preview the starter plan.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --preview 0.6.2a4 --starter \
  --record "$record" --offline "$supply"
```

After approval, run the next command and type `apply` to confirm the
fresh plan. Follow [the first check](#review-and-run-the-first-check)
for the selected files and Git index.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --preview 0.6.2a4 --starter \
  --record "$record" --offline "$supply" --apply
```

**Switch from a stable pin and return.** This example uses a settled
0.6.1 pin and the supplied private Git pair in a single checkout. Use the
same base Python for both releases. Retain the stable record, supply,
environment and project selection. Pause competing writers and Git events.
For shared or client registrations, review all consumers separately before
any change. See [interrupted preparation](#resume-interrupted-preparation-or-switching)
if the version store lacks directory creation times.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --preview 0.6.2a4 \
  --record "$record" --offline "$supply"
```

Review the exact source and target, interpreters, selection and effects.
The installation state may be labelled `0.6.2`. The target package must
still be `0.6.2a4` on the preview channel. After approval, run the next
command and type `switch` for the reviewed plan.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --preview 0.6.2a4 \
  --record "$record" --offline "$supply" --coordinated
```

After `switched`, review the actual index and set `message` to the absolute
path of an approved commit message. Check both Git events. Resolve any
pending operation before changing direction.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --check-git --preview 0.6.2a4 --message "$message"
```

To return offline, keep using the verified Alpha launcher. Preview the
retained stable pin. Run the second command and confirm `switch` only
after reviewing and approving the return plan.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --stable 0.6.1
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --stable 0.6.1 --coordinated
```

Check the active version and both events again after the return.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --check-git --stable 0.6.1 --message "$message"
```

### Try Alpha 0.6.2a3

For the published Alpha 3, use its own `v0.6.2a3` record, verified
archive, checksum, wheel and guide. Select `--preview 0.6.2a3` with that
kit. To try Alpha 4 from an existing Alpha 3 pin, follow the procedure
below with the verified Alpha 4 files.

### Switch from a retained Alpha 3 pin and return

Use a settled 0.6.2a3 pin with the
supplied local Git pair, one worktree, the same base Python and an
unchanged selection without client registration. Keep the original
installation, release record and supply. Pause other writers and Git
events. At the original Git root use the verified Alpha 4
`candidate_env`, `record` and `supply` from the procedure above.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --preview 0.6.2a4 \
  --record "$record" --offline "$supply"
```

Check both versions, interpreters, manifests and proposed effects. A
migration path containing only `0.6.2` still changes the selected package.
After approval repeat with `--coordinated` and confirm `switch`. Check
the active pin and review the index. Set `message` to the absolute path
of an approved message file.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --check-git --preview 0.6.2a4 --message "$message"
```

Confirm both decisions before changing direction. For an offline return
use the same Alpha 4 launcher and select the retained Alpha 3 pin.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --switch --preview 0.6.2a3
```

Verify the proposed return. After separate approval repeat that command
with `--coordinated` and confirm `switch`. Check the original selection
and both events again.

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --check-git --preview 0.6.2a3 --message "$message"
```

Keep both installations after an interruption and reconcile any pending
effect before retrying. Recheck feedback participation and management
access independently.

### Try Alpha 0.6.2a2

Keep the original `v0.6.2a2` release record, archive, checksum, wheel and guide.
Use its own `--preview 0.6.2a2` instructions with those files. Preserve the
Alpha 2 environment for recovery of an earlier direct transfer to Alpha 1.
Use the verified Alpha 2 client for that recovery even if a later package is installed.

### Try Alpha 0.6.2a1

For the earlier preview keep its own `v0.6.2a1` record, archive, checksum,
wheel and guide. Use that guide's `--preview 0.6.2a1` commands with those
files. Keep the selection unchanged unless the project chooses a change.

### Recover a direct client switch to 0.6.2a1

Use this only when a direct switch from 0.6.0 or 0.6.1 to 0.6.2a1
published the selected files but left the version 2 journal pending.
The separate 0.6.2a2 client can finish that original switch. The target
remains 0.6.2a1.

Require the original linked checkout with multiple registered worktrees,
Codex selected and `handlers` set to `{}`. Stop for a pinned installation,
a shared Git pair, active commit hooks, a configured hook path or hook
commands. Keep the original journal, files and both installations intact.
Wait for the previous writer to stop and pause other writers and consumers.

Use absolute paths and the same base Python. Set `from_python` and
`from_bundle` for the original stable installation, `a1_python` and
`a1_bundle` for the original 0.6.2a1 target, and `a2_python` and
`a2_bundle` for the separately verified 0.6.2a2 environment and extracted
bundle. Each interpreter path ends in `bin/python`. Use the original
`profile` and `codex_settings` inventory. At the original Git root run

```bash
recovery=(--from-python "$from_python" --from-bundle "$from_bundle"
          --to-python "$a1_python" --bundle "$a1_bundle"
          --recovery-bundle "$a2_bundle" --profile "$profile"
          --codex-settings "$codex_settings")
"$a2_python" -I -B -m graphvon.transition preview "${recovery[@]}"
```

Require `ready`, operation `resume`, the original `previous_plan` and a
matching `recovery_client`. Check both endpoints and every effect. Only
`confirm` and `reuse` qualify, including `confirm` for `codex`. If any
evidence differs or a file still needs publication, stop and review the
original operation with its owner. After approval enter the fresh
preview's `plan_id` in the same shell.

```bash
read -r -p 'Approved recovery plan_id> ' plan_id &&
"$a2_python" -I -B -m graphvon.transition resume "${recovery[@]}" \
  --plan "$plan_id" --coordinated
```

After `done`, verify the original target.

```bash
"$a1_python" -I -B -m graphvon.adopt verify --bundle "$a1_bundle" \
  --profile "$profile" --codex-settings "$codex_settings"
```

Expect `prepared`. Check actual client behavior separately. If the reply
was lost, reconcile the journal and target before attempting recovery
again. Keep the original selection on any uncertainty.

### Earlier previews

For the 0.5.2 preview, set `version=0.5.2` and use its own empty download
directory. Follow the REST request and asset patterns above. Require
`tag_name` equal to `v0.5.2`, `draft` false and `prerelease` true. Check
`graphvon-0.5.2.tar`, `graphvon-0.5.2.tar.sha256` and
`graphvon-0.5.2-py3-none-any.whl` against the trusted
release record, source revision and archive and wheel digests. Preserve
the original manifest and these inputs for `--preview 0.5.2`.

For the original 0.5.1 preview, use its own guide and a separate empty
download directory. Set `version=0.5.1` and use the REST request and asset
patterns above for that version. Require `tag_name` equal to `v0.5.1`,
`draft` false and `prerelease` true. Check `graphvon-0.5.1.tar`,
`graphvon-0.5.1.tar.sha256`, `graphvon-0.5.1-py3-none-any.whl`, the full
source revision, archive and wheel digests. Compare both copies of the wheel.
Keep these inputs separate for `--preview 0.5.1`. Earlier previews retain
their original commands. The 0.3.0 wheel has no `graphvon-obtain` entry.

## Obtain a verified release

The 0.6.1 entry selects a direct archive for one checkout. The
published 0.2.0 preview has its own adoption code and storage requirements.
It does not include `graphvon.obtain`. Use the manual route below when the
only trusted inputs are that preview and its release record.

### Use the installed command

The verified 0.6.1 wheel includes `graphvon-obtain` and the five other
commands. Follow the verification and isolated installation
steps below for that wheel. To make the qualified command available in a
fresh shell, an authorized user-level installation can use the already
verified `wheel` and chosen `python_executable`:

```bash
uv tool install --no-config --no-python-downloads --python "$python_executable" "$wheel"
```

Resolve an existing installation with its owner before replacing it. Use
a trusted shell without Python import-path overrides, as in the launcher
check below. This retained example selects the 0.3.0 preview from the
receiving Git root.

```bash
command -v graphvon-obtain
graphvon-obtain --help
graphvon-obtain --preview 0.3.0 --git --apply
```

The console entry re-enters its own environment with `-I -B` for operational
work. No source checkout or manual interpreter selection is required.
`entry` identifies the global command's version, interpreter and module;
`project` identifies the receiving checkout. The selected `release` and
`python` belong to that project's pin. Installing a new global command
does not switch any project. Confirm the launcher and selected release
against their respective manifests.

### Start without installing Graphvon

Use **Launch the trusted wheel without a global installation** with the
verified 0.6.1 wheel. For a new checkout selecting the earlier 0.3.0
preview, keep the launcher inputs separate from the target inputs.
Use `--preview 0.3.0 --git` in place of `--stable 0.6.1 --starter`.
Verify the original 0.3.0 release record, tar, checksum and dependencies
for the target. Retain compatible launcher dependencies for uv. Repeat
an existing selection with its original version, channel and profile.
Confirm the cache, scratch locations and allowed sources before starting
uv. Git can run the installed checks without the entry or uv.

### Select the supply

The online entry reads the public Graphvon kit release record through
`gh api`. It checks the repository, tag and published channel. It reads
**Source revision**, **Archive SHA-256** and **Wheel SHA-256** from the
record's **Verified inputs** before using the paired assets. Trust in the
release publisher is a prerequisite. The companion checksum cannot
establish that trust.

For offline use, obtain the release record independently on a trusted
connected machine. For the preview, save the complete JSON output of

```bash
gh api --hostname github.com repos/YuriyKrasilnikov/graphvon-kit/releases/tags/v0.3.0
```

Transfer that record as `record`. In a separate trusted directory `supply`
place `graphvon-0.3.0.tar`, `graphvon-0.3.0.tar.sha256` and a compatible
approved PyYAML wheel. Dependency trust is separate from Graphvon's
release digests. Use the verified 0.6.1 launcher on the receiving machine.

```bash
UV_NO_INDEX=1 graphvon-obtain --preview 0.3.0 --git --apply \
    --record "$record" --offline "$supply"
```

The entry passes `--no-index` to uv for this example. A populated index
cache cannot supply a missing dependency in this mode. Use absolute local
paths. An explicit `UV_FIND_LINKS` selects wheel locations in place of the
supply directory. With no explicit index, that selection also excludes
the default registry.

When index use is permitted, omit `UV_NO_INDEX=1`. Offline mode can use
cached dependencies from the allowed index. Set `UV_DEFAULT_INDEX` and
`UV_INDEX` for specific registries. An explicit index list without a
default uses its last entry as the fallback. With explicit indexes, add
`UV_FIND_LINKS` if local wheels should also participate. The entry disables
configuration discovery and refuses an explicit `UV_CONFIG_FILE`. Use the
manual route if the required settings cannot be expressed this way.

Use an absolute `UV_CACHE_DIR` outside the checkout, Git directory and
private release storage. Otherwise the entry uses `uv` under
`XDG_CACHE_HOME` or `~/.cache`. Keep the locations free of links and
separate from each other. The entry confines uv scratch files to the
new private directory. Keep other writers away throughout the operation.

Use exactly one version choice. `--preview VERSION` requires an exact
preview. `--stable VERSION` selects an exact stable release. With
`--stable` alone, first discovery selects the highest stable three-part
version in the public listing. An explicit record confines selection to
that release. An empty stable channel reports `no stable release`. Failed
reads and incompatible inputs report `unavailable`. Neither changes a
selection. Resolve unknown inputs with the release owner before retrying.

### Review and run the first check

Use free default hook slots in a single worktree. Choose `--starter` for
the method, Git pair, skills and templates with Codex deferred. Choose
`--git` for the minimal method path and Git pair with a required commit
subject, or `--profile FILE` for the project's reviewed version 1 selection.
Codex activation needs its own reviewed inventory and actual client check.
Use the matching maintenance route for existing manual bindings, shared
consumers, equivalent handlers or partial approval.

The entry checks the checksum, archive, manifest, inventory, modes,
notices, wheel and declared requirements. It prepares a private bundle,
selection and uv environment at the final path outside the project. It
checks dependencies, compares installed sources with the wheel and reports
the actual interpreter, module, release and PyYAML version. Review the
plan from that interpreter. Inspect the notice, method decisions, project
and Git paths, generated profile and recovery records. Omit `--apply` to
stop after inspection. A temporary preview's ID never authorizes a change.

Type `apply` only with approval for the entire displayed plan. One invocation
of the selected Python reports the loaded package, previews the plan,
rebuilds it after approval and applies only a matching plan. It then
inspects the resulting setup again. The entry checks both hook paths and
their contents independently before Git runs `pre-commit` on the real index.

The entry stages nothing. On a new project, expect the prepared pair to
block because the starter method is missing from the index. Review the
files against the bundle. For the minimal `--git` selection, once approved,
stage only `.graphvon/method.toml` and `.graphvon/GRAPHVON-LICENSE`. The full
starter also needs its selected skills and templates reviewed and staged.
For a custom selection, review its actual required paths. With the same
healthy pair, retry the
check directly from the Git root.

```bash
git hook run pre-commit
```

Look for `graphvon pre-commit: passed` and a zero exit status. Review any
`warning` against the chosen rules. An inactive handler can exit zero
without checking the index. If the decision is missing or unexpected,
inspect the binding before relying on it. Exercise both events as described
in “Check for a lost handler and recover” below.

To recheck the retained installation as well, repeat the installed command
with the same choice. Omit `--record` and `--offline`. A healthy
repeat verifies the binding and runs the hook without a release request,
uv cache, installation or registration. Keep the printed checkout directory,
base Python, release evidence and original profile. Protect the private
files from other writers.
The local pin detects drift and depends on trusted storage. Each checkout
has its own environment. A different selection needs a separate transition.

`--apply` can install only a fresh adoption. The entry checks the checkout
root and Git directory by path, device, inode and creation time where
available. Use storage with reliable file identity. A different checkout
at the same path gets a separate environment. Keep earlier consumers and
their recorded interpreters intact. If the original checkout moves or
its storage identity changes, reconcile the paths before using it again.

The entry holds the private directory open through the decision. It
checks that directory and the prepared files before cleanup or binding.
Declining an unchanged first plan discards its preparation. If the
directory or its contents change, inspect the surviving names with their
owners. Matching bytes in a replacement directory cannot authorize cleanup.
These comparisons require coordinated writers.

After an interruption,
preserve any surviving directory, hooks and journal. An apply can have
installed consumers before returning a result. Reconcile their state with
the owners. For manual inspection of a verified installed supply, use its
retained `venv/bin/python`, `bundle` and `selection.json` with the selected
release's adoption commands. Do not execute an unconfirmed preparation's
environment; follow the preparation recovery procedure below. Keep uncertain
files in place until their ownership and use are known.

### Compare the checkout pin with a release

Use the verified installed command from the exact Git root. Pause other
writers. Choose one of these examples for the
highest published stable version or an exact preview from a separately
trusted local record.

```bash
graphvon-obtain --check-update --stable
graphvon-obtain --check-update --preview 0.2.0 --record "$record" --offline "$supply"
```

Use `--stable VERSION` for an exact stable tag. Only an explicit comparison
looks for another release on a pinned checkout. A supplied `--record`
limits the target to that record and avoids network access. Offline
comparison requires the record and reads no assets from the supply
directory. Omit `--git` and `--profile` to use the verified private selection.
If supplied, the choice must match the retained selection exactly.

Read `retained` and `target` for the two versions, preview flags, source
revisions and archive and wheel digests. Exit 0 reports `current` only
for identical metadata. Otherwise inspect `newer`, `older` or `channel change`
and the version direction. An empty stable listing gives `no stable release`
(exit 1). A different identity for the same version gives `identity conflict`
(exit 2). Reconcile the records with the release owner. Missing, ambiguous
or changing inputs give `unavailable` (exit 2). Inspect an unpinned or
incomplete adoption with its original environment. For interrupted
retirement, review the withdrawal procedure below.

Comparison creates no installation or cache entries, changes no bindings
and runs neither the selected environment nor the project hooks. Keep the
working setup. Verify downloaded files, compatibility and real events
separately and obtain approval before any migration.

### Switch the pinned Git pair and return

This retained private-pair example uses the original published 0.3.0 kit
with its version 2 journal and supplied Git pair. Use the same
single worktree, unchanged project selection, compatible materials and
base Python. It checks both providers and uses the newer transition
client in both directions without modifying the original kit. Ordinary
switches between matching transition implementations remain supported.
For manual adoption, shared pairs or active clients, use the coordinated
interfaces above and qualify their actual consumers. The published 0.2.0
journal, configured slots and foreign handlers retain their own maintenance
constraints.

For this historical 0.3.0 to 0.6.0 example, set `target=0.6.0` and use
the verified 0.6.0 launcher. For 0.6.1 follow
[the ordered switch](#preview-an-ordered-switch-to-061).
Keep its trusted API record in `record` and local assets in `supply`.
Pause writers, Git events and all users of the affected installations.

```bash
graphvon-obtain --check-update --stable "$target" --record "$record" --offline "$supply"
graphvon-obtain --switch --stable "$target" --record "$record" --offline "$supply"
graphvon-obtain --switch --stable "$target" --record "$record" --offline "$supply" --coordinated
```

Run these separately. Review the proposed releases, interpreters and
effects, then type `switch` only for the approved plan. Press Enter to
cancel; omit `--coordinated` for preview only. Use `--preview VERSION`
for an explicit preview. A missing stable release never selects a preview.
Omit `--git` and `--profile` to retain the project's exact selection.
A new preview can prepare a private installation; cancellation removes
only an unchanged sealed preparation without consumers, or an empty one.

`switched` confirms the release choice and bindings. Its `events: not
observed` is separate from execution. In a fresh shell, review the real
index and an approved message file at the absolute path `message`, then run:

```bash
graphvon-obtain --check-git --stable "$target" --message "$message"
```

This local command runs only `pre-commit` and `commit-msg` through Git;
it does not stage files or create a commit. It validates setup and reports
each event's fresh decision, active release, interpreter and input binding.
The expected decision defaults to `passed`. In a disposable copy, check
valid, violating and corrected examples for both events. For the minimal
`--git` profile and the default `--starter` profile, keep a valid index
and set `message` to a readable UTF-8 message file with no subject.

```bash
graphvon-obtain --check-git --stable "$target" --message "$message" \
    --expect-pre-commit passed --expect-commit-msg blocked
```

Expect both decisions to be `blocked` only if the project also selects
a blocking document rule and a readable staged document violates it.
A missing setup file cannot stand in for that rule violation.
Use `warning` for an approved warning rule. `observed` and exit 0 mean
both fresh decisions matched the requested expectations. `unexpected
decision` exits 1 and keeps the selected release. A missing subject or
required heading in readable input remains an expected rule outcome.
Unreadable messages or selected staged documents leave events unconfirmed
and exit 2, including under warning rules. Setup or execution failures,
missing, inactive or wrong handlers, and interrupted observations also
leave events unconfirmed. An expected rule refusal never rolls back a switch.
Repeat both checks after correcting inputs or restoring a connection;
there is no saved observation registry to substitute for execution.

Keep the newer installed command to return to the original preview.
Set `previous_record` to that preview's trusted record:

```bash
graphvon-obtain --switch --preview 0.3.0 --record "$previous_record" --coordinated
graphvon-obtain --check-git --preview 0.3.0 --message "$message"
```

The retained bundle and environment need no new download. A later forward
switch can reuse the retained target too. Installing the global entry,
selecting the project release and observing events remain separate actions.

### Resume interrupted preparation or switching

After 240 seconds without a final response from a transition process,
`--switch` tries to send a `switch waiting` notice to standard error with
the phase, target and process ID. If standard error is unavailable, the
command keeps waiting for the same process. Keep both supplies in place.
Progress is unknown. Wait for the final result or press Ctrl-C
to interrupt and wait for the command to exit. Do not start a second
switch. If the transition is unconfirmed or the reply is lost, check the
actual pin, receipt and journal with their owner. A change may already
have been published.

Keep Git events paused until the writer stops and the operation is
reconciled. Retain both installations, their pins, the adoption journal,
the checkout's `.versions` directory and its `.switch` receipt. Repeat
the same `--switch`, exact version, channel and trusted record. A conflicting
target is refused while an operation is pending. Review the new plan before
confirming preparation, remaining publications or an already published
destination. The newer executor handles resumed returns as well.

**Retained common Git pair.** The switch stages this checkout's membership
update in `graphvon/adoption` under its Git directory, then renames the file
to `graphvon-shared/pair/state.json` under the common Git directory.
Before the rename, the common record can still show the old membership
while a local `.adopt-…` file can block a fresh preview. Preserve unknown
files in place. Only the owner can set aside an independently identified
unpublished file after checking its users and the intended destination.

After the rename, both events in the common record may already show the
new membership while the local journal still shows a pending switch.
Compare both records with the old and approved new selections. Confirm
the shared handlers and other members are unchanged. Resolve discrepancies
with their owners before resuming in the same direction with a fresh
preview. A passing neighbor cannot confirm this checkout's recovery.
Verify both events in each affected worktree before resuming commits.

**Version storage without directory creation time.** Check the version
store separately from the checkout, especially on 9p. The published 0.6.1
launcher lacks this recovery path. Keep the original verified Alpha launcher for
`--switch` or `--full-upgrade` with a trusted target `--record`. For Alpha,
start the forward switch from the verified 0.6.1 installation.
To finish a pending switch to stable 0.6.1, keep its original target and
inputs, including any pending manual reference options. Pause competing
users throughout.

An interrupted first switch can leave an empty target under `.versions`
without a recorded directory identity or seal. Only if the initial
records match and the installer offers a review, inspect the project,
target, owner, path, device, inode, change time and contents. The directory
must have mode `0700` and no extended attributes. Type `use empty preparation`
only with the owner's approval for this open directory and this attempt.
Press Enter to decline. Cancellation preserves the original directory.
Repeat the review on each new attempt. Installation still requires
`--coordinated` and separate confirmation of `switch` or `upgrade`.

If the writer stopped before publishing the target pin, preserve all
contents. A `preparing` receipt without its pin, unexpected files or a
changed directory require owner reconciliation. Do not run an unconfirmed
environment. If a pin was published, verify the choice, receipt, journal
and active providers before resuming the same request.

**Storage with directory creation time.** Before the first receipt,
preparation uses the directory's creation identity and a private extended
attribute. Keep both intact. An unsealed directory is not safe to clear
simply because its name is expected. Retry compares every
bundle file, mode and directory with the trusted archive. Missing, changed
or additional contents are retained. It never repairs such a tree in place.

Successful installation records its verified seal in the existing
preparation authority before returning. A retry immediately after that
completion checks the seal and needs no owner move or new download.
A handled dependency-resolution failure removes the unused preparation
when its surviving contents are proven unchanged. Unknown or changed
contents cannot qualify for that cleanup.

Release validation failures, including a wheel checksum that conflicts with
the trusted record, release precisely the unchanged unused preparation.
The prior pin remains usable. Additional or changed contents still require
owner reconciliation.

Pin publication uses a fully written and verified record. An interrupted
anonymous staging write leaves the final name absent, so the same approved
target can retry without an owner move. A published pin is verified and
reused. Storage without anonymous files retains the existing named staging
route; an abrupt stop can leave a staging name that needs owner reconciliation.
Unknown partial pins and staging remnants are never overwritten or claimed
from their filenames.

If installation stopped before completion was recorded, keep `venv` intact
and do not run it. After checking for consumers, its owner can preserve
that directory outside the preparation, then repeat the original request
with the trusted archive and dependency supply to build a fresh environment.
For a changed or partial bundle, preserve `bundle` the same way before
retrying. Keep the outer preparation directory and its creation evidence
in place. The entry does not make these owner preservation decisions or
delete the retained copies. A completed, sealed preparation can resume
without another download while its complete contents remain unchanged.

If a first setup failed without a pin or switch record, preserve its entire
unconfirmed directory and reconcile consumers before moving it aside and
starting again. Never infer ownership or absence of consumers from a name.
For a missing or stale `choice.json`, receipt or creation identity, restore
the matching evidence with its owner. Two pins alone cannot establish the
active release, even after a return to the original version.

### Withdraw the entry's selection

Use the same Git root, original channel and selection. Start with an
independently verified 0.6.1 launcher outside the private installation.
Keep the original release record and selection separately. This example
previews full withdrawal of the published 0.3.0 starter. For the published
0.2.0 client, follow “Use the original 0.2.0 client”. Stop if the removal
report is incomplete.

```bash
graphvon-obtain --preview 0.3.0 --git --withdraw
```

Check the reported directory, owner, file byte counts, release, interpreter
and consumers. Review the recorded release's removal order and each item's
effect. Check the index and any copy in `HEAD` before handing tracked
material to the project. Untracked supplied copies can be deleted. Keep
the project notice with all retained material. For partial removal or an
unresolved adoption, follow the recorded release's recovery instructions.

The project owner must resolve continuing check requirements before
withdrawal. Identify all users of the environment, including running
processes, inherited hooks, other projects and external registrations.
Stop them and pause writers through removal and inspection of the result.
The directory lock coordinates calls through this entry. Direct Git
events, older launchers and other tools can run outside it. If exclusive
use is uncertain, keep the installation.

With that authority and coordination, repeat the command with
`--coordinated`. Inspect the fresh preview before typing `withdraw`.
The recorded interpreter runs the release's coordinated removal with
the reviewed `removal_id`. Only after confirming the result, retained
notice and absence of the pair, profile and journal can the entry retire
its verified `venv`, `bundle`, `selection.json`, pin and private directory.
The base interpreter, uv cache, separate supplies, storage parents and
other pins stay in place. Check for `retired` and verify the project
handoff. To reinstall, start again with verified inputs, review the new
plan and exercise both Git events.

If removal stops, keep all survivors and check the journal and effective
hooks. Resolve any outstanding adoption with its owner. A private
`retirement.json` records the approved inventory after verified removal.
Retirement needs user extended attributes on private storage. The entry
uses them to identify directories without creation times as their contents
change and to keep evidence on the final directory until removal succeeds.
Preserve these attributes. If storage lacks support, retain the installation
and review continued use with its owner.

Preview `--withdraw` again even if the directory looks empty and the record
file has gone. To release the confirmed remainder, renew
coordination, add `--coordinated` and type `finish`. An unexpected name,
changed instance, unreadable record or uncertain ownership needs owner
reconciliation. Never remove a directory just because its name matches.

If the recorded release already completed manual removal, confirm that
outcome independently. A missing journal alone proves nothing. For an
intact installation with free slots and the required notice, preview reuse
with the independently trusted original release record.

```bash
graphvon-obtain --preview 0.3.0 --git --rebind --record "$record"
```

With owner approval and the same exclusive use, repeat with
`--coordinated` and type `rebind` after reviewing the new plan. Keep
other users paused through verification and check the actual Git result.
This reuses the verified supply in place. An earlier pin without instance
evidence remains ineligible for automatic retirement.

**Interrupted withdrawal of a local 0.6.1 installation**

This case covers the first `--stable 0.6.1 --git` setup made by the entry
in one checkout with its own two supplied hooks. It excludes a previous
switch, manual takeover, shared hooks, Codex and external inventories.

After checking that the project bindings were removed, the entry records
that result in `withdrawal.json` before retiring the private files.
If the reply is lost, confirm that the writer stopped. Preserve the
original inputs, remaining files and directory attributes. If the private
directory remains, preview `graphvon-obtain --stable 0.6.1 --git --withdraw`
from the original root with the independent launcher.

- For `confirmed local withdrawal`, check the handoff, remaining inventory
  and consumers. With explicit approval and exclusive use, repeat the
  preview command with `--coordinated` and enter `finish` to complete
  cleanup only. Do not repeat removal. For a recognized `retirement.json`
  or final directory marker, follow the retirement procedure above.
- If the process stopped before recording the removal, keep the outcome
  unconfirmed. On refusal, missing or changed evidence, or a new consumer,
  stop and reconcile the surviving files with their owner. Do not repeat
  removal or force cleanup. `--rebind` is a separate decision about reuse.
- After `retired`, verify the handoff and leave completed work alone.
  If the directory disappeared without confirmation, check the original
  plan, retained materials and neighboring selections with their owners.
  Absence alone leaves the result unknown.

### Use the original 0.2.0 client

The published 0.2.0 preview supports initial setup and repeat checks.
Its plan lacks `removal_order` and file instance evidence. The entry
therefore refuses `--withdraw` and `--rebind`. Keep the private directory,
including its pin. A missing journal cannot authorize removal or reuse.

For an installation created by the entry, verify the reported directory
against the original selection and release evidence. Set `installation`
to its absolute path. From the original Git root, inspect the plan with
that installation's own client.

```bash
client=("$installation/venv/bin/python" -I -B -m graphvon.adopt)
inputs=(--bundle "$installation/bundle" --profile "$installation/selection.json")
"${client[@]}" plan "${inputs[@]}"
```

Resolve required checks with their owners. Pause all users and writers
through verification. Review the plan, including local edits, tracked
files and the required notice. For approved removal, set `removal_id`
from that fresh plan. The 0.2.0 client requires manual coordination and
does not accept the entry's `--coordinated` flag.

```bash
"${client[@]}" remove "${inputs[@]}" --plan "$removal_id"
```

Confirm completed removal, free slots and retained project material
and notice. Keep the private installation intact. To restore the same
selection after confirmed removal, run the plan command again and review
the proposed changes. Only with approval, set `plan_id` from this new
plan and run

```bash
"${client[@]}" apply "${inputs[@]}" --plan "$plan_id" &&
"${client[@]}" verify "${inputs[@]}"
```

Check for `prepared` and exercise both Git events before resuming work.
If the original inputs or ownership are uncertain, preserve the files
and reconcile them with the installation owner.

## Check storage and coordinate writers

Check both the project and the directory reported by `git rev-parse --git-dir`.
Use local storage with reliable file identity and change times, ordinary
single-link files, permissions, directory locking, file and directory sync,
and same-directory replacement. New names need exclusive hard linking.
Graphvon 0.6.1 first tries `O_TMPFILE` and links the open descriptor through
`/proc/self/fd`. Where unnamed creation is unavailable it prepares an
exclusive random file beside the destination, flushes the complete bytes
and mode, links it to the free name and releases its own staging name.
Some filesystems finalize the change time or expose a replacement only
after the last staging descriptor closes. Setup then syncs the directory
and checks the destination against the prepared file before recording
the resulting change time.
A publication error stops the attempt. The two locations can use different
routes. Preview makes no test writes and cannot establish mount support.

When a release switch retains an installed common Git pair, updating this
checkout's membership also requires a rename between directories. The
current user must own both private journal directories and have write and
search access to them. Verify that they are distinct, on the same filesystem
and support renaming between them and syncing both directories.

Use one operator for the private journal and staging names. Pause editors,
sync tools, Git changes and other writers of the affected files, directories
and settings from the final preview through readback, or have every writer
take the same exclusive `flock` on the checkout's Git directory for its
whole operation. Keep unrelated work intact. Wait for a running change to
settle before interpreting a preview. The lock only coordinates participants.
A final comparison cannot prevent an independent writer changing a name
between the comparison and replacement or deletion.

Pass `--coordinated` only after arranging that window. It confirms the
operator's decision for extending an existing settings file, deletion,
restoration and directory cleanup. It cannot lock arbitrary editors.
Fresh creation, reuse and preview need no new option. Without coordination,
leave destructive changes on hold and arrange the transition with the
owners. Use a separate disposable checkout on the same storage to qualify
the release before selecting it for a working project.

### Retiring installation data

Use the same selection and release for withdrawal. Read `retained` in
`plan` for private directories, the journal’s byte count and remaining
bindings. Check each selected file’s `local_bytes`, owner, `removal` and
`withdrawal.consumers`. A null size means no file was measured. Review
`unmapped` with the original selection. Preserve the journal until all
transitions, including any restoration of prior settings, are settled.

Compare `items.license` with `Project .graphvon/GRAPHVON-LICENSE` in
`retained`. The owner identifies who manages the installation copy.
A newly supplied notice shows `graphvon` until successful withdrawal
releases the binding. The file stays in place and then shows `project`
with a null `recovery`. A pre-existing project copy stays project-owned.
If an identical copy replaces a managed notice, expect `unresolved` and
`unconfirmed ownership`. Extra links can leave `recovery` at `unknown`
even when a byte count is available. Keep all names and the journal
together and have the checkout owner reconcile them before retrying.

Compare the journal’s `recorded_targets` with the selected destinations.
For example, a task template can supply `docs/shared.md` and a later
selection can reuse that file for a guide. Moving or omitting the guide
in a new selection leaves its recorded use intact. Expect the task’s
withdrawal preview to name the guide as a consumer. To release the file,
obtain approval to withdraw the guide with its original mapping first.
Then preview the task again. Reusing the file gives the guide no right
to delete it.

When setup creates `graphvon`, `graphvon/adoption` or `hooks` in this checkout’s
Git directory, it records creation on that directory where Linux supports
birth times and user extended attributes. The `user.graphvon.adoption.v1`
attribute binds the checkout, directory and parent identities, ownership
and mode. It survives the removal of `state.json`. Keep it private and
intact. Like the journal, it assumes trusted local storage. A copied
attribute on a replacement cannot establish ownership. Only the default
private hook directory is eligible. Check `shared_hooks` and
`configured_hooks` before changing any effective hook location.

For new project directories the version 2 journal binds the owner and
mode to the directory identity. An earlier birth-only record cannot
confirm those permissions. A change of ownership or permissions leaves
the directory in place. Keep unverified directories for their owner.

Keep the coordinated writer window open. After the final binding is
withdrawn, `remove --coordinated` checks the checkout and recovery state
under the Git directory lock and releases identified empty directories
from the inside out. Check the returned `retained` entries for owners,
reasons and next steps. Another record or a local file keeps its directory.
Check `blocked.directories` on an incomplete withdrawal. After an error
or interruption, inspect the remaining names and resolve access problems
with the checkout owner. Obtain a fresh preview and approval, then retry
with the current `removal_id`, even if only the outer directory remains.
Another successful removal should leave the same objects and byte counts.

Before publication, a cancelled or failed write can release the staging
file still held open by the writer after checking its name, identity,
length, contents and mode. Check free space after a partial write.
Preserve changed staging files. After a process exit, follow “Recover an
interrupted change” below. Staging sizes count each name, so two
links may represent one file. Keep the project notice with retained
material and check the restored settings and independent handlers.

Use `retained` to identify the owner, reason and next action for the
selection, applicable client inventory, release inputs and selected
environment. The manifest and wheel sizes measure individual files.
The command does not scan the whole bundle, environment or caches.

The lock covers cooperating writers in one checkout. Leave the bundle,
archive, selected environment, external registrations and third-party
caches with their owners. Before retiring shared inputs, the operator
must account for sibling worktrees, optional clients, inherited hook
commands and running sessions, prevent new use and verify the last user
has finished. A missing checkout cannot establish this. Keep uncertain
dependencies available for recovery.

## Check the delivery before installation

In a fresh Bash shell restore `version` from the trusted tag without its
leading `v`, including any preview suffix. Set `archive`, `standalone_wheel`,
`python_executable`, `bundle` and `candidate_env` to absolute paths. Use
separate, unused directories outside the project for the last two. Set
`expected_sha256` and `expected_wheel_sha256` to **Archive SHA-256** and
**Wheel SHA-256** from the trusted release record. Check that the companion checksum lists
the exact tar name and digest. It cannot establish origin on its own.
Stop on any failure.

```bash
set -eu
actual=$("$python_executable" -I -B -c 'import hashlib, sys
with open(sys.argv[1], "rb") as f:
    print(hashlib.file_digest(f, "sha256").hexdigest())' "$archive")
test "$actual" = "$expected_sha256"
mkdir "$bundle"
(
    umask 022
    tar -xf "$archive" -C "$bundle"
)
cat "$bundle/manifest.json"
```

Compare `version` and `revision` with the release record. In format 1 each file
other than the manifest has one path relative to this directory, a SHA-256
and an integer permission mode. The Git hooks have mode 493 (0755) and other
files have mode 420 (0644). Companion files retain their source paths.
`build.inputs` lists the sources of the wheel. Check `components` and read
the applicable files in `notices` before using each component. All seven
companion groups use the root `LICENSE`. The Python package carries the
same MIT terms in `src/graphvon/LICENSE`. Retain the notice with copies or
substantial portions, including adapted templates and embedded hooks.
When supplying files, setup copies the bundle's `LICENSE` to
`.graphvon/GRAPHVON-LICENSE` and preserves your project's own license.
Removal deliberately retains the Graphvon notice even when untracked.
Keep it with any transferred material you retain or distribute.

The builder can include supplemental notices. This setup profile blocks
automatic copying from such an archive even after review. Ask the release
maintainer for a checked bundle whose companions need only the shared MIT
notice. Preserve all required notices in the original archive.

```bash
wheel=$("$python_executable" -I -B - "$bundle" <<'PY'
import hashlib, json, stat, sys
from pathlib import Path

root = Path(sys.argv[1])
manifest = json.loads((root / "manifest.json").read_bytes())
paths = [entry["path"] for entry in manifest["files"]]
actual = sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                if not p.is_dir() and p != root / "manifest.json")
if manifest["format"] != 1 or paths != actual:
    raise SystemExit("Unexpected format or extracted files")
for entry in manifest["files"]:
    path = root / entry["path"]
    if (not path.is_file() or path.is_symlink()
            or stat.S_IMODE(path.stat().st_mode) != entry["mode"]
            or hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]):
        raise SystemExit(f"Check failed for {path}")
if manifest["wheel"] not in paths or Path(manifest["wheel"]).name != manifest["wheel"]:
    raise SystemExit("Missing wheel at bundle root")
print(root / manifest["wheel"])
PY
)
```

Require the exact selected wheel filename at the bundle root.
Use the full path printed by the inventory check as `wheel`. Compare both
copies against the trusted record and each other before launching either
one. The entry verifies its own archive inputs. This separate check covers
the standalone download.

```bash
set -eu
test "$wheel" = "$bundle/graphvon-$version-py3-none-any.whl"
for file in "$wheel" "$standalone_wheel"
do
    actual=$(sha256sum < "$file")
    test "${actual%% *}" = "$expected_wheel_sha256"
done
cmp "$standalone_wheel" "$wheel"
```

## Install and preview

Use the checked wheel from the extracted archive. Keep any working
installation available. Use a fresh environment for each attempt. Add
`--offline` to uv commands when the required inputs are
available locally.

```bash
test ! -e "$candidate_env"
test ! -L "$candidate_env"
uv venv --no-config --no-python-downloads --python "$python_executable" "$candidate_env"
python="$candidate_env/bin/python"
uv pip install --no-config --no-python-downloads --python "$python" "$wheel"
uv pip check --no-config --no-python-downloads --python "$python"
uv pip freeze --no-config --no-python-downloads --python "$python"
"$python" -I -B -c 'import graphvon.adopt, sys
from importlib.metadata import version
print(sys.executable, sys.version, graphvon.adopt.__file__, version("graphvon"))'
```

Each console launcher starts Python again. Its absolute path selects the
executable, but an inherited `PYTHONPATH` can still select a different copy
of Graphvon. Use the following environment for each direct command. It
clears interpreter and import path overrides, excludes the user site and
script directory from imports, and disables bytecode writes for that call.
Graphvon 0.6.1 supplies all six commands below. The original 0.2.0
preview supplied the first five.

```bash
for name in graphvon-preflight graphvon-issue graphvon-draft graphvon-evidence graphvon-push graphvon-obtain
do
    env -u PYTHONHOME -u PYTHONPATH PYTHONNOUSERSITE=1 PYTHONSAFEPATH=1 \
        PYTHONDONTWRITEBYTECODE=1 "$candidate_env/bin/$name" --help
done
```

Keep the interpreter, resolved dependencies, wheel digest and archive digest
with your installation record. Confirm the module loads from the selected
environment and its version agrees with the manifest. Set `project` to the
absolute root of the Git project you want to inspect.

```bash
cd "$project"
"$python" -I -B -m graphvon.adopt plan --bundle "$bundle"
```

Compare the files, caches, index, hooks, settings and trust with their starting state.
Preview should leave them unchanged. This preview omits the Codex inventory,
so check for a blocked registration even if the command succeeds.

### Resolve a blocked Git setup

Graphvon 0.6.1 checks the generated Git profile and required
imports before the first write of a request that includes Git setup. Use
the published 0.2.0 preview's own instructions for that archive. Inspect
the checkout after an interruption or a later failure. Earlier writes
can remain in place.

Read `items.profile.reason` and both handler entries in the plan. For
`documents[0].headings[0]`, check the first heading of the first document
in your selection. Use plain, single-line text such as `Installation`.
The underscore in `API_KEY` is unsupported. Update the selection with the
document owner and preview again.

If `yaml` or its `SafeLoader` is unavailable, have the environment maintainer
restore PyYAML in the selected environment. Package metadata alone cannot
confirm the import. Check with `"$python" -I -B -c 'import yaml, graphvon.git_docs'`.
Leave occupied slots with their hook owners. After repair, review a fresh
plan, apply with the new ID and run `verify`.

For an independently approved first guide copy, keep the same selection
and pass `--only license --only template:guide` to `apply`. Verification
still covers the full selection and reports outstanding Git work.

### Try the starter in a new project

Use one worktree with ordinary files, free default Git hook slots and no
existing Codex bindings to reconcile. This example assumes only the user
and project hook files apply. For other setups, inspect the installed help
for `--profile` and `--codex-settings` and review local equivalents first.
To defer Codex registration, select `"codex":false` in a version 1 profile
before setup and use that profile throughout.

If the method uses `.codex/hooks.json` for `startup`, `decisions` or a source,
setup holds a registration that would change that file. A reviewed equivalent
can still be reused unchanged. Choose a separate method input or defer
registration and preview again. If other approved items were installed,
check their bindings before changing the method.

```bash
"$python" -I -B -m graphvon.adopt --help
```

Confirm the selected Codex home. Set `settings` to an unused absolute file
path in a private directory outside the checkout. The project hook file is
read directly. The inventory names the user hook file even when absent.

```bash
(
    umask 077
    set -C
    "$python" -I -B - > "$settings" <<'PY'
import json, os
from pathlib import Path
home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
if not home.is_absolute():
    raise SystemExit("Check the Codex home")
print(json.dumps({"version": 1, "settings": {"user": str(home / "hooks.json")}, "reviewed": []}))
PY
)
inputs=(--bundle "$bundle" --codex-settings "$settings")
"$python" -I -B -m graphvon.adopt plan "${inputs[@]}"
```

Review the release, method, targets, owners, prerequisites and recovery
records. Resolve blocked or unmapped items before continuing. Only after
approval of the entire selection, enter the latest `plan_id` below. For
partial approval, add `--only` for each approved item and its required
prerequisites, including `--only license` for initial copies that require it.
Keep the supplied Git pair together.

```bash
read -r -p 'Approved plan_id> ' plan_id &&
"$python" -I -B -m graphvon.adopt apply "${inputs[@]}" --plan "$plan_id" --coordinated
```

Inspect the results and files. After an interruption or incomplete change,
inspect current state and preview again before retrying. Keep the bundle
and inputs for recovery. For an approved removal use the same interpreter
and inputs with `remove --coordinated` and pass the current `removal_id` to
`--plan` after reviewing the removal effects and coordinating the writers.

Compare the notice with its source after a full starter setup or whenever
the approved items supplied or reused the notice. Skip only this comparison
if no notice was due. Stop if an expected notice is missing or differs.

```bash
"$python" -I -B -c 'import sys
from pathlib import Path
if Path(".graphvon/GRAPHVON-LICENSE").read_bytes() != (Path(sys.argv[1]) / "LICENSE").read_bytes():
    raise SystemExit("Graphvon notice mismatch")' "$bundle" || exit "$?"
```

Verification covers the full selection, including omitted items. Keep
`inputs` unchanged and use `--only` only on `apply` here. Choose one path.

**Full starter setup.** Require exit 0 with `status` set to `prepared` and
empty `gaps`. Stop on any failure.

```bash
"$python" -I -B -m graphvon.adopt verify "${inputs[@]}"
```

**Partial approval example.** After a first copy with `--only license
--only template:guide`, expect exit 1 with `status` set to `incomplete`
and the omitted method in `gaps`. If everything is already prepared,
expect exit 0. In the same Bash shell with `set -eu`, check the report
before taking a fresh read-only preview. Exit 2 means verification was
unavailable. Stop on any other error or unexpected report.

```bash
verify_rc=0
report=$("$python" -I -B -m graphvon.adopt verify "${inputs[@]}") || verify_rc=$?
printf 'verify exit %s\n%s\n' "$verify_rc" "$report"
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
    raise SystemExit("Unexpected verification result")' "$verify_rc" <<<"$report"
"$python" -I -B -m graphvon.adopt plan "${inputs[@]}"
```

Review `gaps`, `unmapped` and `setup` against the approved scope. A preview
grants no further approval. Once prepared, inspect the effective Git hooks and their interpreter.
In a fresh Codex session check the skill sources and use `/hooks` to review
the `graphvon.ai_docs` documentation handler for native `apply_patch`.
Decide trust separately. Keep any assignment check such as
`graphvon-preflight` in force and verify its actual decision independently.
Only the authorized issuer can grant an assignment.

Before the first commit, review the index. Include the selected method,
required templates and `.graphvon/GRAPHVON-LICENSE` with the supplied
material. Inspect `.codex/hooks.json` separately for local interpreter paths
and project bindings. Review any shared registration with its owner.

For a first task, use `graphvon-adopt` to select a project rule and
`graphvon-documentation` to describe a change and check the document.
After activation, record which Git hooks and Codex handler actually ran,
their interpreter and module origins, decisions and resulting writes.
In a disposable copy repeat with a required template missing. Confirm the
check identifies it. A missing invocation leaves that check open.

### Check the effective registration again

Compare the inventory with every active scope, including user settings
and any additional settings files. Keep the project file in place. A
distinct anchored matcher such as `^other_tool$` can coexist with the
patch check. For another `^apply_patch$` group, have its owner review
the exact source, group and technical profile. An `independent` check
can run alongside the documentation check. An `equivalent` check covers
it and stays under its existing owner's control. Compare the commands
after substituting the selected interpreter. Two matching groups would
run the same command twice even if one explicitly sets `"async": false`
or adds a label. Compare the selected timeout as part of the exact group;
the supplied documentation handler uses `"timeout": 45`. Existing
project timing choices need their own review. Leave unknown overlap with
the hook owner.

After a settings or review change, inspect a fresh `plan` before approving
either operation. Check `client`, `items.codex` and its prerequisites.
An added disjoint group in another file can leave the selected registration
`unchanged` with a new plan ID. Confirm one copy and verify that the other
handlers still run as expected. An edit to the managed file itself stays
with its owner. Keep the journal and prior settings on refusal. Earlier
records that bind the entire inventory require an exact match. Resolve
any discrepancy with the owners before retrying with the current ID.

### Checkout inspection

Graphvon 0.6.1 can inspect a checkout offline. The 0.2.0 wheel lacks
this command. From the receiving Git root use a healthy installation's
absolute Python path, even if the original installation has disappeared.

```bash
"$python" -I -B -m graphvon.adopt inspect
```

Keep the JSON private. Supply any available original inputs separately.
`--profile` compares the requested items, `--bundle` checks the inventoried
wheel and `--codex-settings` adds the other hook sources. Without an input
profile, the report leaves the request unspecified. Compare the technical
profile and actual files with the journal entries and their release
digests. Recover missing inputs from the original release. Preserve
unknown records and ask the owner to resolve any uncertain ownership.

Compare the inspector with the executor in each recognized launcher.
The reader checks static files in a conventional Linux virtual environment,
including the PyYAML loader used by Git and the documentation handler.
It leaves unfamiliar commands unknown. Even matching wheel sources cannot
establish import success, staged checks, client trust or execution.
An unselected neighbor needs the shared interpreter to report inactivity.

Compare `profile.inputs` with `request.inputs` for startup, decisions and
source paths. Review missing files and digest changes in
`profile.working_setup_gaps`. If a project hook moved to a different
effective slot, confirm its binding with the owner. An identical copy
can leave `recorded_owner` intact while current ownership is unknown.

In the disposable trial below, inspect from a second environment before
and after withdrawing the first interpreter. Expect both Git events to
lose their Python dependency even when the second environment's plan ID
stays unchanged. Repeat with a missing provider module and with execute
permission removed from just one hook. Preserve earlier examples as
historical evidence. Check that inspection leaves the checkout, index,
registrations and trust untouched.

Exit 0 reports stable observations, including any gaps. Exit 1 means the
snapshot changed. Wait and repeat without relying on provisional results.
For exit 2 check the inspecting environment and checkout access.
No report authorizes a write.

**Check automatic execution.** Read `diagnosis` by item. Check both Git
events, `preflight`, the documentation check (`codex`), `Stop` and any
additional registrations separately. Compare `requested`, `installed`,
`selected`, `enabled`, `trusted`, `loaded`, `invoked` and `effective`. Null
means unconfirmed. Follow each `next` step. The inspector can resolve simple
commands in its own environment. Verify indirect launchers, effective PATH,
the session, exact loaded definition and trust in the actual client. A
locally bound preflight assignment leaves current remote sources unchecked.

For version 2 use a private JSON object containing only `version` set
to 2, the current inspection `binding` and an `events` array. Version 3
adds an advance plan and its digest as described below. Include
all fields below for each observed case. Repeat the identical inspection
with `--observations "$observations"` pointing to that file.

| Event fields | What to record |
| --- | --- |
| `item`, `example` | Exact key from `diagnosis` and a nonempty case description. Reuse identical text for the same case across processes. Give each retry its own description. |
| `process`, `invocation` | `existing` or `fresh` and `automatic` or `explicit`. |
| `loaded_sha256` | The inspection identity of the observed loaded binding, or null if unknown. Verify the actual loaded command, provider and applicable assignment independently before recording a match to `expected_sha256`. |
| `enabled`, `trusted` | Observed client Booleans or null when unknown. Use null for Git. |
| `outcome` | `invoked`, `allowed`, `refused`, `skipped`, `inactive` or `failed`. |
| `effect` | `applied`, `prevented`, `visible` or `unknown`. |
| `elapsed_ms`, `total_ms` | Handler and total operation durations in nonnegative integer milliseconds. The total includes the handler. |
| `timeout_ms` | Loaded positive integer client timeout in milliseconds, or null for Git or an unknown value. |

**Plan the automatic cases before testing.** Use a stable inspection’s
`binding` and the exact `PreToolUse` item keys from its `diagnosis`.
Keep the plan separate from the event log. The following plan covers one
case for the documentation handler in two processes. Replace the binding
with the actual inspection digest. Include each required handler, process
and attempt as a distinct triple in the nonempty `required` array.

```json
{
  "version": 1,
  "binding": "<current inspection binding>",
  "required": [
    {"item": "codex", "process": "existing", "example": "Reject missing approval"},
    {"item": "codex", "process": "fresh", "example": "Reject missing approval"}
  ]
}
```

Save the original plan and compute `graphvon.contracts.content_digest(plan)`
on the parsed object before testing. Retain that digest independently.
Set the report’s `version` to 3. Include the same inspection `binding`,
the observed `events` in the format above, the unchanged object as `plan`
and its digest as `plan_sha256`. Repeat the same `inspect` command with
`--observations "$observations"`. Compare the returned digest with the
one saved before the trial. Replan and repeat after a binding change.

When `automatic_coverage.state` is `compared`, check `plan_sha256`, the
`required` count and each entry in `gaps`. Each gap names `item`, `process`,
`example_id` and a `reason` of `unreported`, `ineffective` or `unconfirmed`.
For this plan, if only the fresh process ran the case automatically and
prevented the change, a manual invocation in the existing process leaves
its automatic case unreported. If neither process reports the automatic
case, both planned entries are missing even when their observations agree.

`complete` is true only when every listed automatic case has `effective`
true. Versions 1 and 2, historical observations and invalid evidence leave
coverage unknown (`complete` is null). Compare the plan with the actual
requirements and verify its origin separately. A matching digest alone
cannot establish who chose the plan or when. Even a complete comparison
cannot establish agreement between decisions, enforce a policy or grant
permission. Verify the actual decision and effect in each running client.

For each `PreToolUse` path, check `configured_on_failure` against the
project's requirement. A configured `block` or `continue` describes the
definition only. For `omitted`, `invalid` or null, resolve the policy with
the client owner. Verify what the running client does on failure separately.

Compare `processes.existing` and `processes.fresh`. Each
`missing_example_ids` list identifies automatic cases reported only in
the other process for this path. A gap leaves a positive path result for
`invoked` or `effective` unconfirmed. A known negative remains visible.
Check the project's required cases independently. A case absent from both
processes cannot appear in either list.

On each `PreToolUse` path, `differing_decision_example_ids` lists automatic
cases allowed in one process and refused in the other under this binding.
Both decisions can be `effective` if each had its reported effect. Compare
the loaded settings, selected permissions and case inputs before judging
consistency. Changed conditions can explain a difference. An empty list
alone establishes neither agreement nor coverage.

Check `execution.state` and each path's `examples`. A changed binding makes
earlier observations historical. Version 1 examples cannot establish
automatic dispatch. An effective example needs a matching automatic call
and a decision consistent with the actual effect, such as a refusal before
the change. Check client trust, activation and timeout too. Test existing
and fresh processes separately. A valid retry cannot erase a missed event.
Stop can request continuation after a visible response. The inspector
neither runs the handlers nor authenticates operator reports.

### Check for a lost handler and recover

Use a disposable checkout with the reviewed Git pair, its selected
interpreter and a known good index. Preserve the original launchers,
permissions, profile and recovery record. Stage the selected method,
templates and required documents. Coordinate writers throughout each
trial. From the Git root, inspect the effective paths and check both
sets of inputs independently of hook dispatch.

```bash
git rev-parse --git-path hooks/pre-commit
git rev-parse --git-path hooks/commit-msg
git rev-parse --git-path graphvon/adoption/profile.json
"$python" -I -B - <<'PY'
from pathlib import Path
from graphvon.git_docs import check_setup
root = Path.cwd()
print("Working files", check_setup(root, staged=False))
print("Staged files", check_setup(root, staged=True))
PY
```

Expect two empty lists on the prepared fixture. Inspect every reported
gap. The generated profile can be absent in a checkout with no selected
hooks. An inherited registration alone cannot establish local adoption.
Check whether the client loaded it here. An inactive handler provides no
coverage. If the pair is required, a missing, unreadable, invalid or
wrong-checkout profile is a setup failure. Preserve it and ask the owner
to reconcile the local binding. A loaded patch check can deny a patch
when it cannot read a valid profile.

Before dispatch, have the owner confirm each effective hook's contents,
mode and interpreter against the trusted originals. Never run an unknown
occupant of either slot. Use a controlled message file named by
`message` with a subject and all required sections. Run each example
separately and record the diagnostic and exit status even on failure.

```bash
pre_status=0
git hook run pre-commit || pre_status=$?
msg_status=0
git hook run commit-msg -- "$message" || msg_status=$?
printf 'pre-commit %s, commit-msg %s\n' "$pre_status" "$msg_status"
```

Confirm a pass for each event. With blocking rules selected, repeat
with a required heading missing from the staged document and then with
a blank message where a subject is required. Restore the good input
between trials. Expect the corresponding event to report the violation
and exit 1. A warning or an `inactive during an incomplete transition`
response can exit 0. Resolve the transition before relying on the pair.
Record the actual invocation, interpreter, response and effect for each
trial. Compare the index, message and working files before and after.
`git hook run` exercises dispatch without creating a commit.

- **One or both hooks missing.** Have the fixture owner set aside one
  original, then both. Repeat the two setup checks after each loss.
  Expect a gap for each missing event. An active surviving handler can
  report its missing peer. With both gone, neither can signal the loss.
  Run the independent checks again before relying on the pair. There is
  no continuous monitoring.
- **Interpreter unavailable.** With the launchers intact, a file check
  can still look healthy. If the selected interpreter cannot start,
  record the launch failure. A nonzero exit alone cannot establish a
  validation refusal. Use a separately verified environment with the
  same release for the two setup checks if available. Its results leave
  execution by the selected interpreter unconfirmed.
- **Template missing on one side.** Both Git events inspect the staged
  tree. The patch check inspects the working files. Try a missing working
  template with a good index, then the reverse, restoring the fixture
  between trials. Check the template text for usability as well as file
  presence. Observe the loaded documentation handler's own response and
  the actual patch effect separately from other controls. For a single
  missing working template, an owner-approved patch can add just that file
  with its exact nonblank, NUL-free contents from an ordinary mode 100644
  index entry when staged setup passes. A neutral response grants no
  permission. Have the owner repair other gaps separately.

Have the owners restore the trusted original handlers and interpreter,
preserving unrelated settings and checks. Reconcile any changed file
identity with the recovery record before withdrawal. Repeat both setup
checks, `verify`, both Git events and the applicable allowed and refused
patch examples. Keep dependent work on hold if a required observation
is unavailable. These checks grant no new trust.

### Qualify a material-only setup

In a disposable Git root, set `profile` to a new private path outside the
checkout. This selection leaves Git handlers and Codex registration alone.

```bash
(
    umask 077
    set -C
    printf '%s\n' \
        '{"version":1,"templates":{"guide":"forms/guide.md"},"skills":{},"handlers":{},"codex":false}' > "$profile"
)
materials=(--bundle "$bundle" --profile "$profile")
"$python" -I -B -m graphvon.adopt plan "${materials[@]}"
```

Expect a method, a guide and the notice in a fresh project. After approval
of the whole selection in the coordinated window, run the following.

```bash
read -r -p 'Approved plan_id> ' plan_id &&
"$python" -I -B -m graphvon.adopt apply "${materials[@]}" --plan "$plan_id"
"$python" -I -B -m graphvon.adopt verify "${materials[@]}"
"$python" -I -B -m graphvon.adopt plan "${materials[@]}"
```

Compare `forms/guide.md`, `.graphvon/method.toml` and the retained notice with
their sources and check modes. Expect `prepared` with no gaps. Approve and
repeat with the fresh ID. Expect `unchanged` and no duplicates. Also try a
project with an existing mapped guide and unrelated edits. Verify reuse
and preservation through removal. Repeat on each receiving combination
of project and Git storage. Record the observed routes and results separately
from any release decision.

### Read the withdrawal preview

Run `plan` with the same bundle, selection and settings inventory. In
`items.codex`, `owner` describes the current binding or initial destination.
Read `registration` to distinguish the prior file's owner from the manager
of the proposed or recorded registration. For example, a project file
containing exactly `{"hooks": {}}` without a final newline, mode 0640, gives
this `registration` object for an approved extension.

```json
{
  "prior_owner": "project",
  "manager": "graphvon",
  "after_apply": "restore",
  "restore": {
    "mode": 416,
    "sha256": "0cbcae5314557c56e57b28e180f747b18ed858897d7489bcfc7e7ab3c58c6ac6"
  }
}
```

Before the first write, `action` is `extend registration` and `removal` is
`unmanaged`. `after_apply` predicts withdrawal after successful setup.
Graphvon manages the added check. The original settings belong to the
project. Once installed, expect `owner` to be `graphvon` and `removal` to be
`restore`. Withdrawal replaces the unchanged extension with the original
bytes and permissions, including unrelated settings and formatting. Compare
the digest and integer mode with `registration.restore` after withdrawal.
The preview takes these from the inspected original and later from the
private record. It omits the saved contents.

With no prior file, expect `prior_owner` and `restore` to be null and
`after_apply` to be `delete`. For a reviewed equivalent, `manager` is
`project` and `after_apply` is `retain project content`. Removal releases
the binding and leaves the settings alone. A blocked proposal can have no
manager. A null `after_apply` gives no prediction. Check `reason`, `recovery`
and `removal`. An occupied slot, local edit, unconfirmed instance or Git
conflict needs its owner's attention. For a tracked extension, check that
the index and any version in `HEAD` still record the original file.

Each item's `withdrawal` describes its current binding. For example,
`items["template:guide"].removal` can say `delete` with this condition.

```json
{"consumers":["profile"],"together":[],"standalone":false,"effect":"delete"}
```

Release the listed consumers first. A proposed profile alone leaves an
installed guide free, with `consumers` empty and `standalone` true. A null
`effect` gives no current withdrawal action. Check `together` for keys that
need joint approval. Even a standalone action requires fresh approval and
the applicable coordination, ownership and notice checks.

- **Partial withdrawal.** With the installed profile above, `remove
  --coordinated --only template:guide` with the current inputs and
  `--plan` set to `removal_id` reports `incomplete`. The guide's entry in
  `blocked` names `profile`. Keep the guide while the profile is needed.
  If a consumer appears in `unmapped`, recover its original selection and
  preview again. Obtain approval before releasing any additional binding.
  Pass `--only` for each approved key, including both supplied Git handlers
  together. Check the results and review a fresh ID between steps.
- **Full withdrawal.** Review `removal_order` for the recorded items in the
  selection. Follow the consumers back from the guide through `profile` to
  the Git pair and `codex`. After approval of the whole operation, use
  `remove --coordinated` with the same inputs and fresh `removal_id` in
  `--plan`, omitting `--only`. The starter releases `codex`, the Git pair
  and the profile before the guide. The notice stays. Inspect `results`,
  `blocked` and `unmapped` even after a partial failure. The order shows
  attempts. A retained consumer continues to hold its prerequisites.

If a changed selection makes the registration a method input while its
profile still needs the method, preserve both. Review the original inputs
with the method owner and resolve the conflicting selection before retry.
After any change or stale ID, preview again and review the affected actions.
Neither a consumer name nor a matching digest grants approval.

### Recover an interrupted change

Keep the original inputs, interpreter, private state and command output.
Stop other writers. Locate the private journal with
`git rev-parse --git-path graphvon/adoption/state.json`. Inspect the named
destination and its directory, including hidden names, even when the first
journal is absent. Keep prior settings in the journal private. Compare
names, file types, device and inode, link counts, bytes, modes, Git index,
active consumers and the last approved operation. Keep both Git slots
together. A missing or replaced Git profile holds withdrawal of the pair
even if the replacement has identical contents. Check the profile and
both handlers with their owner before retrying an interrupted transition.
Preserve a private backup before any owner-approved repair.

- **Unsupported** identifies the operation and Git or project location.
  Check capabilities on that mount with the operator. A Git journal failure
  can precede any project copy. A project failure can leave a pending intent.
- **Conflict** means the expected name or file changed. Keep the other
  owner's file. Resolve the mapping or have its owner move the conflicting
  copy to a safe location after review. Preview again before retry.
- **Unknown outcome, staging name or extra links** requires inspection.
  A named publication can stop with just a `.adopt-…` name or with both
  names linked to one file. The ordinary reader requires one link. A
  replacement can leave a staged replacement beside the original. A switch
  updating membership in a retained common Git pair stages that change in
  the checkout's local journal directory. Preview reports staging names
  without cleanup, including before reading `state.json`.
  A prefix or equal bytes cannot establish ownership. Never remove files
  by pattern. If the owner independently establishes an unpublished
  staging file, preserve it separately outside the directory. If the owner
  confirms a completed link, verify the intended destination and exact
  staging name refer to the same file with exactly two links. After backing
  it up, the owner can release just that confirmed staging name and verify
  one link remains. Moving a hard link within a mount keeps the link count.
  Leave foreign or uncertain names in place and hold the affected operation.
- **Unconfirmed ownership** means keep the file and its record, including
  identical copies and prior settings. The journal binds the prepared file
  to the observed result. On Linux with creation time available, device,
  inode and kernel creation time can identify an interrupted publication.
  Where creation time is unavailable a completed readback records the
  instance and change times. An earlier stop can require manual resolution,
  and empty directories without sufficient evidence stay in place.
  Recycled inode numbers, copied modification times or identical data alone
  cannot authorize deletion. On storage that cannot distinguish successive
  instances reliably, keep the materials and involve the checkout owner.

**Interrupted settings replacement.** After checking any staging names,
run `plan` with the original inputs. Compare `items.codex.local`, `prior`,
`installed` and `recovery` with the last approved operation.

| Operation | Before replacement | After replacement |
| --- | --- | --- |
| Extend | With the confirmed original still present, expect `pending installation`. If Git tracks the file, resolve any index or `HEAD` conflict with its owner first, including an executable bit change. Preview again and retry the approved `apply` only when `action` is `resume`. | An attributable extension can show `installed` with `action` set to `reconcile`. Repeat the approved `apply` to confirm it without replacing the file. An already confirmed setup shows `unchanged`. |
| Restore | With the confirmed extension still present, `pending removal` can still require `restore`. Review the consumers and retry the approved `remove`. | Check the restored bytes and mode. With a surviving removal record, expect `removed` and `removal` set to `reconcile`. Repeat the approved `remove` to release the record. Once released, expect `unmanaged`. |

If a read is denied, preserve the settings, record and staging names.
Have the owner resolve access and inspect again. An unreadable file cannot
establish a free name. If another file now uses the same name, keep it even
if its digest and mode match. Stop on uncertain ownership and have the
owner establish which replacement took place before any further write.

Review prerequisites and approve a fresh `plan_id` for `apply` or
`removal_id` for `remove`. Keep the same approved scope, use
`--coordinated` for replacement and withdrawal, then check the result.
If attribution is lost, keep the files as project material with their notice.
Have the owners review any active consumers and arrange their transition
before retiring the old setup. A clean separate checkout permits a fresh
selection without disturbing unresolved files. Process interruption checks
do not establish survival of power loss or storage failure.

**Journal compatibility.** Graphvon 0.6.1 creates version 2 recovery
records. Version 1 remains readable for comparison only. There is no
automatic migration or upgrade of deletion rights. Keep the old archive,
environment and journal together. Resolve prior ownership, settings and
active bindings with their owners, then start a fresh selection in a clean
checkout with any retained project materials. Never edit a version number,
discard the journal to retry, or run the old writer over a new record.

### Switch versions with a version 2 journal

Use two verified direct kits when the project has no entry pin. For a
pin see [the 0.6.1 switch](#preview-an-ordered-switch-to-061) or
[the 0.6.0 switch](#switch-to-060-and-return-offline) for the intended target. The public 0.2.0
archive has a different journal. Keep the archives, verified wheels,
dependencies and both installations available for return.

- For a supported earlier kit and a 0.6.1 destination, use the verified
  0.6.1 `graphvon.transition` client in both directions. Keep the paths
  in the same order and add `--reverse` on return. A 0.5.0 origin uses
  the ordered state path without installing intermediate kits. The
  separate 0.5.1 step below applies to the older 0.6.0 destination.
- Use distinct manifests and separate isolated Linux environments with the
  same layout and `bin/python` pointing to the same base interpreter. For
  ordinary switches both wheels must provide matching adoption, journal,
  contracts, method and transition modules. For a switch between either
  published preview (0.5.1 or 0.5.2) and 0.6.0, use `graphvon.transition` from 0.6.0 in both directions.
  For 0.5.0 targeting 0.6.0 first transfer to 0.5.1. Use the verified 0.6.0 entry with
  PyYAML and `--switch` for that step if installed reader modes differ.
  Switching through the entry creates a pin for a manual selection. For
  a direct transition with the original 0.5.1 client keep the matching
  reader modes. For direct earlier-kit transitions use `--reverse` for return.
  Keep the original 0.3.0 procedure below.
- Separate access from compatibility. Installed `graphvon/*.py` files
  must be regular files owned and readable by the effective user with
  no executable, special, group-write or other-write bits. Modes such as
  `0600`, `0640` and `0644` may differ across environments. Each environment
  retains its own mode and instance checks. An access refusal names the
  version, module, owner and mode. For changed provider bytes restore the
  matching verified wheel. For incompatible readers select compatible kits.
  Keep archive modes exact and preserve existing permissions and evidence.
- Each environment must contain exactly one Graphvon distribution matching
  its wheel. A second `.dist-info` or `.egg-info` entry for Graphvon can
  change which version a client finds. If either environment is ambiguous,
  keep the active selection and journal intact. Restore the affected
  environment from its verified kit and repeat the preview, including
  before a return or resume.
- Start with a settled version 2 selection and its original method.
  Keep every required notice and its journal binding. Map every
  recorded item. Explicitly select the paths of adapted templates
  and skills. Only recorded bindings switch. An omitted optional component
  stays absent. Reconcile a changed method, different notice or missing
  material with its owner first.
- The example uses `"codex":false` and either `"handlers":{}` or the
  complete supplied private Git pair. Git needs a working PyYAML installation
  in each environment with the wheel's file hashes in `RECORD`. For active
  clients or an existing common pair see the consumer inputs below.
  Leave configured slots and foreign handlers with their owners. Inventory
  other users of both environments. The journal cannot enumerate independent
  registrations or authorize their removal.

Rehearse in a disposable checkout on the same storage. Set `prior_venv`
and `prior_bundle` to the installed environment and original unpacked kit.
Set `venv` and `bundle` to the destination. Use absolute paths, the original
selection JSON in `profile` and a coordinated window with Git events paused.

```bash
cd "$project"
pair=(--from-python "$prior_venv/bin/python" --from-bundle "$prior_bundle" --bundle "$bundle" --profile "$profile")
```

For an active client add `pair+=(--codex-settings "$codex_settings")`.
For a retained common pair add
`pair+=(--shared-python "$shared_python" --shared-bundle "$shared_bundle")`
with the independently checked executor and its own kit as described in
[the ordered switch](#preview-an-ordered-switch-to-061) or the retained
[0.6.0 route](#switch-to-060-and-return-offline). Use those same inputs on each
comparison, preview, application and resume in either direction. Check
`shared_pair` against the approved pair and consumers before proceeding.

```bash
"$venv/bin/python" -I -B -m graphvon.transition compare "${pair[@]}"
```

**Compare before deciding on a switch.** Run `compare` with the release
recorded in this checkout as the source. The command checks the two
installations and their unpacked inventories, the settled version 2 journal
and the selected inputs. It can explain a changed method or material even
when `preview` cannot offer a transfer. It runs no project handler, writes
no journal or registration and takes neither `--plan` nor `--coordinated`.
Keep the JSON private. It includes project identifiers, relative paths,
file digests and source revisions.

Keep Git configuration stable throughout the comparison. Even a read of
the index can invoke a file system monitor. Before reading the index,
`compare` asks Git for the effective `core.fsmonitor` setting, including
inherited values. Use Git with Boolean monitor settings and support for
`git config --type=bool-or-str`. Comparison proceeds only when the setting
is absent or disabled. If a command or the built-in monitor is enabled,
or Git cannot establish the setting, ask the checkout owner for a stable
environment without a monitor. The same check applies when switching
a project method without a notice binding. It leaves Git configuration
unchanged and cannot protect against configuration changes between the
check and the index read.

Exit 0 with `status` equal to `compared` means the repeated observations
agreed. Check `from` and `to` against the intended manifests. The report
contains no approval ID and grants no rights to adopt, replace or remove
anything. Keep other writers paused because the reads are separate.

1. Read `method.requirements` and `method.practices`. Each changed key
   shows its `original`, `current` and `offered` source and revision. A
   missing declaration appears as `null`. Both `supplier_changes` and
   `project_changes` use the original supply as their baseline. Read the
   named fields in each kit's `docs/method/base.toml` and in the selected
   project method. The report omits the text of the rules and checks.
2. Check `method.sources` and `method.decisions` for the current scope.
   An unchanged starter keeps its original source evidence. For a custom
   method, check the project's declared source paths, digests and revisions.
   An unobserved source needs confirmation. A selected practice still needs
   its own checks and the project's acceptance.
3. For example, if only `delivery` and its proposed `handoff` move from
   `starter` revision 1 to `delivery` revision 2, review those entries.
   If the project already selects its own review, ask whether that review
   covers the revised condition. Keep the project choice and unrelated
   evidence while the maintainer decides.
4. For each role in `items`, compare the original supply with the recorded
   `installed` copy, the current file and the offer. Check the destination
   in `target`, the recorded and current owners, `consumers`, `method_inputs`
   and `next`. Leave an independent project copy with its owner. Preserve
   a `local change`. Even identical bytes can yield `unconfirmed ownership`
   after replacement. Reconcile that instance before considering a switch.
   A role marked `not recorded` has no established binding to transfer.

A project method used entirely with project materials can have
`no recorded notice dependency`. It remains comparable without adding a
notice binding. A missing required notice or record holds the comparison.
On exit 2 with `status` equal to `held`, preserve the current selection
and recovery data. For a source role such as `sources.team.path`, check
the file at the selected path against the reviewed digest and the revision
in the current method. Recover missing sources or notices with their owners
and retry once inputs are stable.
For an interrupted switch, use the recovery procedure below. Arrange an
assisted migration for unsupported changes.

**Switching just the project's method.** A journal that records only
the project-owned method can switch without a notice if neither release
requires one for that selection. Check the original profile for
`"templates":{}`, `"skills":{}`, `"handlers":{}` and `"codex":false`.
Keep the declared sources, decisions and startup record unchanged.
Resolve any Git or Codex controls with their owners first. Keep the same
user home throughout.

Preview and the writer both check this checkout's private installation,
alternate release directory (`.versions`) and switch receipt (`.switch`).
Either companion alone blocks transfer even if the original installation
is gone. Preserve empty or unreadable entries too. Reconcile the pin and
release selection with the owner, then preview again. Another checkout's
release selection does not block this transfer.

Check the original ownership record even if the bytes match a supplied
file. Stop if the offer would change which sources count as observed.
If a required notice or its binding is missing, recover the original
`.graphvon/GRAPHVON-LICENSE` and its journal entry with the owner.
Never remove a binding or narrow the profile to qualify for this switch.

**Preview the switch separately.** After resolving the review, use the
same paths and direction.

```bash
"$venv/bin/python" -I -B -m graphvon.transition preview "${pair[@]}"
```

For the project method alone, expect one `retain project` effect for
`method`, with `owner` and `next_owner` both set to `project`. Expect no
copy and no Graphvon notice in `retained`. Only the journal changes.
After switching or returning, verify the same decisions, file identity,
contents and permissions. The method's `removal` stays `retain project content`.

Review `from`, `to`, the recovery binding, local edits and ordered
`effects`. Check each consumer and `next_owner`. Supplied untracked files
can be replaced. A mapped edited, tracked or unconfirmed form or skill
can stay with the project, including a different instance with identical
bytes. Review `held` for supplier changes excluded by that decision.
An uncertain handler or profile blocks the switch. A `held` status exits
with 2. Resolve its reason and preview again. An ID identifies the exact
inputs and effects for approval. For a ready `apply` plan, run only after
approval of the whole selection.

```bash
read -r -p 'Approved switch plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.transition apply "${pair[@]}" --plan "$plan_id" --coordinated
```

The writer records intent before replacing any destination. It checks
both installations and publishes the Git profile after the two slots.
An interruption can leave a mixed pair that blocks commits. Keep events
paused. Wait for the process to settle and inspect the recovery record,
staging names and destinations as described above. For a retained common
Git pair, check both journals as described in **Resume interrupted
preparation or switching**. Ordinary adoption refuses while the journal
contains a pending release change.

In a fresh shell restore the same paths and direction, rebuild `pair` and
repeat the preview. Restore damaged inputs from verified sources. An
equivalent selection restored at the same path and mode needs fresh
approval. Check `confirm` against completed publications and review
remaining replacements. For `operation` equal to `resume`, use that new ID.

```bash
read -r -p 'Approved resume plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.transition resume "${pair[@]}" --plan "$plan_id" --coordinated
```

After completion, verify the destination and preview the same request.
Include applicable `--codex-settings` and `--shared-python` inputs on
`verify`. Reserve `--shared-bundle` for transition and entry switching.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt verify --bundle "$bundle" --profile "$profile"
"$venv/bin/python" -I -B -m graphvon.transition preview "${pair[@]}"
```

Expect only deliberate omissions in `gaps` and an `unchanged` preview.
If verification exits with 1, inspect those gaps before continuing.
Fresh provider checks validate setup. Observe actual execution separately.
Exercise the selected skills, permitted and refused Git events, retained
project controls and a neighboring checkout still using the earlier kit.
Only for ordinary kits with matching transition clients, exchange the source and
destination paths after the switch settles. Rebuild `pair`, preview and
approve the return with its destination interpreter. Repeat the checks, then
rehearse the upgrade again. Preserve all transferred project files and
notices. No step changes global commands, trust or other registrations.

**Original version 2 kit.** The published `0.3.0` kit lacks a
transition command. The newer client recognizes the reviewed material
contract by the exact SHA-256 of the earlier `manifest.json`,
`1603f618d10feb2c1c87d7faaa4627d2696489dde8cc00d628bccf8c9169f73f`.
Verify the archive independently. The client checks both inventories,
installed providers, notices, method readers and recorded choices.
It reads the earlier wheel as data. Keep the original method, decisions,
paths and ownership evidence. Explicitly map adapted forms and skills
and review any transfer to project ownership. Project materials remain
in place. A required material replacement or uncertain publication blocks
this route. A single checkout's supplied private Git pair can also transfer;
only its two handlers and generated profile are replaced. Both original
and newer Git readers validate the projected inputs in their own environments.

For material-only transfer, use `"handlers":{}` and `"codex":false` with
no active Git or Codex controls. Registered worktrees can remain on that
material-only path. The following private-pair example uses one worktree
with private default slots and no client registrations. Shared and registered
client cases instead need the coordinated executor and inventory inputs
described above. Resolve foreign handlers and configured slots with their
owners before proceeding. Check every affected consumer afterwards.

**Return with the newer transition client.** For the published 0.5.2 or
0.5.1 kit or another earlier kit requiring `--reverse`, keep the earlier paths in
`prior_venv` and `prior_bundle` and the newer paths in `venv` and `bundle`
for both directions. After the forward switch settles, keep `pair` unchanged
and inspect a fresh comparison and preview.

```bash
"$venv/bin/python" -I -B -m graphvon.transition compare "${pair[@]}" --reverse
"$venv/bin/python" -I -B -m graphvon.transition preview "${pair[@]}" --reverse
```

Check that `to` names the earlier manifest. For an approved `apply` plan
use that preview's ID.

```bash
read -r -p 'Approved return plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.transition apply "${pair[@]}" --reverse --plan "$plan_id" --coordinated
```

If the return stops, follow the recovery checks above, repeat the return
preview and obtain fresh approval for its `resume` operation.

```bash
read -r -p 'Approved return resume plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.transition resume "${pair[@]}" --reverse --plan "$plan_id" --coordinated
```

After return, require an `unchanged` return preview. For a registered 0.3.0
selection that retains a newer client, repeat the reverse preview with
the newer interpreter, the original material inputs, the same client
inventory and any applicable shared interpreter. Verify the destination
and the retained newer `verification.client_release`, then exercise the
actual client checks. Use the earlier-only verification below for the
matching return without a newer client. In that case, set `venv` and
`bundle` to the earlier installation in a separate shell.

For a matching return to 0.5.1 or 0.5.2, include the original selection's
applicable options in the verification below. For a common pair, add
`--shared-python "$shared_python"`. For an active client, add
`--codex-settings "$codex_settings"`. Omit `--shared-bundle` from `verify`.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt verify --bundle "$bundle" --profile "$profile"
```

Repeat the forward checks with the newer client to rehearse another upgrade.

For an assisted transfer, check the earlier working copy with its own
verified client. If that environment is lost, restore and verify it before
relying on the earlier behavior. Use the replacement client on a separate
clean copy with reviewed project decisions and notices. Compare both sets
of examples. Retire resources only after their owners confirm no consumer
or recovery operation still needs them.

### Change the installed method

Check each item's `removal` before withdrawing a file. A template or a
registration can also supply `startup`, `decisions` or a `sources` path.
While the method binding remains, setup holds deletion or restoration of
its inputs, even if the selection has changed. An unchanged handoff or
reuse leaves the file available.

For a staged withdrawal, use the original selection and approved `--only`
keys. Release the Codex registration, the Git pair together, their profile
and dependent skills where present. Retire `method` before deleting its
input template. Review a fresh `removal_id` between operations and use
`remove --coordinated` for each. If retirement stops, preserve the inputs
and resolve the remaining binding with its owner.

Before editing a supplied method, preview removal with the original inputs.
Check that the unchanged method is staged, matches any copy in `HEAD` and
shows `hand off to project`. Review the same conditions for supplied skills
and templates you want to keep. Untracked supplied copies can be removed.
Project files stay in place. Local changes can block removal.

If Git records the supplied Codex registration, reconcile it with the hook
owner before withdrawing prerequisites. A local extension can be restored
when Git still records the original project file. Keep required checks in
force and ask their owners for an approved transition if needed.

After approved removal, confirm the handoff before editing. Select the
revised project method, preview again, then apply with fresh approval.
Verify the setup and repeat the allowed and refused examples.

<a id="build-and-check-a-candidate"></a>

## Check a published build

Compare the archive and both wheels with the digests in **Verified inputs**.
Check the full source revision in the manifest. A local build from changed
sources can have the same version and different contents. Stop on a mismatch.
Keep the verified files and their release record together for recovery.

## Recover a selection

1. Retain a working environment, its checked archive, dependency versions and
   interpreter. Record the absolute commands and the actual client selections.
2. Rehearse interruption only in a new disposable environment. After a failed
   or uncertain install, wait for the process to settle. Inspect its `bin`
   directory, interpreter and `uv pip freeze` and `uv pip check` results for
   that exact interpreter before retrying. Keep an incomplete environment
   out of use.
3. Reselect the retained environment. If it needs rebuilding, install its
   retained wheel into another new environment with the recorded dependencies.
   Verify the selected release's commands (six in 0.6.1), module origins and affected client and Git
   handlers against that selection.
4. Retry the installation in a fresh directory and repeat the same checks before
   selecting it. Compare the shell and each client separately. Restoring an
   environment cannot restore project approval, trust or an assignment.

## Linked worktrees and the supplied Git pair

Graphvon 0.6.1 keeps shared installation off by default. The
published 0.2.0 preview lacks this option. For a new shared installation,
use the same verified 0.6.1 archive and wheel for both environments.
Keep an independent virtual environment for
the common hook owner outside all worktrees and local installations.
Repeat the installation checks above for it. Set `shared_python` to its
trusted absolute `bin/python` path. Preview starts this interpreter with
`-I -B` to check the provider. Never take this command from a project file.

For an existing uv-managed base Python, set `python_executable` to that
installed interpreter's absolute path. Choose a fresh absolute `shared_env`
with ordinary parent directories. Keep `python` and `candidate_env` for
the local installer. Use the same checked wheel and dependency versions.

```bash
test ! -e "$shared_env"
test ! -L "$shared_env"
uv venv --no-config --no-python-downloads --python "$python_executable" "$shared_env"
shared_python="$shared_env/bin/python"
uv pip install --no-config --no-python-downloads --python "$shared_python" "$wheel"
uv pip check --no-config --no-python-downloads --python "$shared_python"
uv pip freeze --no-config --no-python-downloads --python "$shared_python"
"$shared_python" -I -B -c 'import yaml, graphvon.git_docs, sys
print(sys.executable, yaml.__file__, graphvon.git_docs.__file__)'
```

Confirm both packages load from this environment. A launcher can pass
through a managed directory alias to a common base interpreter. Every
hop must be independent of the local installer and all registered
worktrees. Retain the entire route, even when another alias reaches
the same binary. Keep the shared environment and managed base stable
through withdrawal. The executor digest includes the files of the flat
PyYAML package, including native extensions and excluding bytecode caches.

Use a main checkout with a normal `.git` directory. Inspect every registered
worktree with its owner. Both events must use the default common directory.
First installation requires two free slots. A configured path, a mixed
pair or an occupied slot needs the hook owner's decision. Keep unrelated
events in place. For two reviewed equivalents, use their individual
digests without the shared option. No shared setting needs to change.

An earlier installation may already combine a supplied event with a
project handler. After linking, even an inactive neighbor can need that
first local interpreter. Retain it and test each event in each checkout.
Have the owners coordinate a return to the original single-checkout
layout before retiring the old binding with its original installation.
Preserve every worktree and project handler until its owner has approved
the transition. The shared option cannot migrate that pair.

Pause Git operations and other writers across the group through readback.
The installer locks the common directory before the selected Git directory
when these differ. Locks coordinate participating writers only. Check the
storage requirements above in all affected locations.

From the main or linked root, retain the approved local selection in
`profile`. Preserve existing method, template and skill choices. Select
both supplied handlers and set `"codex":false` for the following example.
Keep `python` as the local 0.6.1 interpreter.

```bash
selection=(--bundle "$bundle" --profile "$profile" --shared-python "$shared_python")
"$python" -I -B -m graphvon.adopt plan "${selection[@]}"
```

Review the item effects and `shared_pair`. Check the executor digest,
membership and phase. Only the common owner or an authorized maintainer
can confirm `--shared-owner` for the pair and common recovery record.
For a fully approved selection use the current ID.

```bash
read -r -p 'Approved plan_id> ' plan_id &&
"$python" -I -B -m graphvon.adopt apply "${selection[@]}" --plan "$plan_id" --shared-owner --coordinated
"$python" -I -B -m graphvon.adopt verify "${selection[@]}"
```

For partial activation approve the profile and both events together,
including all missing prerequisites such as the notice. Each selected
root uses its own rules. Repeat the two dispatch checks above with valid
and independently invalid input in each root. In a disposable group, add
a worktree and check both existing and new unselected neighbors for
`inactive` and a successful commit. Repeat after setting aside the first
local installation. Keep the common interpreter available even for
inactive neighbors. If it fails, restore it before resuming Git work.
In the disposable shared environment, set aside only `yaml/loader.py`.
Confirm the isolated import above fails and both Git events fail even
in an unselected neighbor. From the working local installation verify
that working and staged setup checks report the gap and the patch client
denies the change. Restore the original module, repeat the import and
setup checks and exercise both events again in each checkout.

Before moving or deleting a selected checkout, release any dependent
client registration and preview again. For an approved Git withdrawal
only, use the same inputs from that root.

```bash
"$python" -I -B -m graphvon.adopt plan "${selection[@]}"
read -r -p 'Approved removal_id> ' removal_id &&
"$python" -I -B -m graphvon.adopt remove "${selection[@]}" --plan "$removal_id" --shared-owner --coordinated --only profile --only pre-commit --only commit-msg
```

**Complete the exit before a move.** Git withdrawal alone can leave
material bindings at the original path. Stay there and inspect
`worktree_exit.remaining_bindings`. For a supplied method and skill you
intend to keep, review and stage their unchanged copies with approval.
Check agreement with any copies in `HEAD`. Preserve local decisions,
forms and the notice. Use the same selection to preview the remaining
effects.

```bash
"$python" -I -B -m graphvon.adopt plan "${selection[@]}"
```

Require `hand off to project` for those supplied files, retention of
reused project content and no unresolved entries. Untracked supplied
files can be deleted. Only after approval of every remaining effect,
including any directory cleanup, use this new removal ID.

```bash
read -r -p 'Approved removal_id> ' removal_id &&
"$python" -I -B -m graphvon.adopt remove "${selection[@]}" --plan "$removal_id" --shared-owner --coordinated
git rev-parse --git-path graphvon/adoption/profile.json --git-path graphvon/adoption/state.json
```

Require `done`, `worktree_exit.local_record` false, no remaining bindings
and both reported local paths absent. Verify the retained files and
decisions. After an authorized move check inactivity there while other
selections remain. Recheck their rules and removal previews. Use a fresh
plan to activate the moved worktree.

Inspect `graphvon-shared/pair/state.json` under the common Git directory
and the separate checkout-local `graphvon/adoption` records after
interruption. Keep both common parent directories private to their
owner. Preserve the records, their parents and any sibling files.
Resolve changed files and any missing or replaced registrations with
their owners. Restore a moved worktree before retrying. With confirmed
ownership, repeat the original operation there using a fresh preview and
approval. An incomplete pair gives no assurance of coverage.

In a fresh disposable repository with neither recovery tree present,
select the main checkout, then a linked checkout. Withdraw the main
checkout first. Check that the common record survives, the linked
selection still passes and refuses its own
examples and the main checkout reports inactivity. Repeat in the opposite
withdrawal order. After the last removal verify both slots are free,
the common record is absent and other events still work.

Repeat with an initially absent default `hooks` directory. A fresh
preview is required if a directory appears or is replaced before
approval. On last withdrawal, check `retained` against the actual
`hooks`, `graphvon-shared/pair` and `graphvon-shared` directories. A
build with directory ownership support can remove only unchanged,
empty directories with verified creation evidence. With a file-only
journal or missing evidence, keep the directories for the common owner.
Check that preexisting directories and unrelated events survive.
If cleanup fails, inspect remaining names and obtain a fresh preview.
For `shared_pair.cleanup_pending`, repeat the approved Git withdrawal
with the new removal ID, `--shared-owner` and `--coordinated`. Approve
the profile and both events together even after their files are gone.

Retire the common environment only after checking all remaining
uses. Withdraw the old pair before selecting a different shared executor
or release. Keep the original inputs until the transition is verified.

<a id="finish-a-shared-withdrawal"></a>

## Finish shared Git withdrawal

Use this procedure only for the last selection of an original 0.4.1 or 0.5.0 checkout with its recorded 0.4.0 shared executor. Use **full removal only**. Omit `--only`. An update can keep a verified existing pair on a third release. Choose withdrawal when the owners intend to retire the selection.

If both hooks disappeared but the local profile remains, pause commits across the affected worktrees. A remaining profile cannot enforce those checks. Keep the original checkout, interpreters, profile and journal. For a different combination, including a 0.5.1 or 0.5.2 selection, reconcile the operation with the owners using the matching release and original inputs.

Confirm the operating user, checkout owner and common hook owner. Pause competing writers, commits and worktree changes until verification. Inventory every registered worktree and confirm that no other selection still needs the pair. Compare the checkout's `graphvon/adoption/state.json` and `profile.json` in its Git directory with the common `graphvon-shared/pair/state.json` and both effective slots.

- **Both hooks installed.** Require the common record and both hooks to match the last selection.
- **Interrupted removal.** If the profile remains after both hooks and the common record disappeared, confirm both default slots are free. Preserve the remaining records and use the same original inputs. Stop if any slot, owner or consumer is uncertain.

Keep the verified 0.6.1 maintenance environment separate from both old installations. At the original Git root, set these absolute paths.

| Variable | Original input or tool |
| --- | --- |
| `maintenance_python` | The verified 0.6.1 environment’s `bin/python` |
| `old_bundle` | The original checkout’s unpacked 0.4.1 or 0.5.0 bundle, verified against its own release record |
| `old_python` | That local installation’s original `bin/python`, compatible with the maintenance operation |
| `shared_python` | The recorded common 0.4.0 `bin/python` |
| `profile` | The original full selection file |
| `codex_settings` | The original settings inventory when the selection includes Codex |

Confirm the same recorded interpreter route. Preview starts that interpreter. Omit the `--codex-settings` line if the selection excludes Codex. Leave out `--client-bundle`. Keep all original flags for both the plan and the full removal.

```bash
original=(
  --bundle "$old_bundle"
  --material-python "$old_python"
  --shared-python "$shared_python"
  --profile "$profile"
  --codex-settings "$codex_settings"
)
"$maintenance_python" -I -B -m graphvon.adopt plan "${original[@]}"
```

For an absent pair and a verified residual profile, look for `shared_pair.withdrawal_only` set to `true`. This route supports only `plan` and full `remove`. Check the proposed effects, retained files and client changes with both owners. A full withdrawal can delete untracked supplied materials. Confirm handoff of project files before approval. Stop for unknown ownership, changed inputs or unexpected effects. Review a new plan after any change and use only the approved fresh `removal_id`.

For an approved full withdrawal in the same Bash shell, enter the reviewed removal ID.

```bash
read -r -p 'Approved removal_id> ' removal_id &&
"$maintenance_python" -I -B -m graphvon.adopt remove "${original[@]}" --plan "$removal_id" --coordinated --shared-owner
```

Require `done`. Confirm `worktree_exit.local_record` is false, `remaining_bindings` is empty, the local profile and adoption journal are gone, both slots are free and the common record is absent. Verify project files, decisions, unrelated hooks and client settings.

For a new shared pair, use separate local and common environments with the same verified 0.6.1 release. Exercise both Git events and each selected client check with a permitted operation, a refusal and a corrected retry before resuming work.
