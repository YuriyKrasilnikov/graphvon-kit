# Graphvon 0.5.2 preview archive

Graphvon 0.5.2 can retry a GitHub GET once if the connection ends unexpectedly (EOF). The retry runs only after the failed attempt ends and uses the time left in the original budget. Preflight still requires two complete observations and refuses the action if they disagree or time runs out.

<a id="graphvon-051-preview-archive"></a>

<a id="graphvon-050-preview-archive"></a>

<a id="graphvon-041-preview-archive"></a>

**Verify the selected preview before use.** Use only
a separately verified build whose manifest, wheel metadata and release record
agree on `0.5.2`, full source revision and digests. A documentation version
does not establish an artifact's identity or public availability.
The creation and recovery instructions here apply to 0.5.2. The original
0.2.0 files require `O_TMPFILE` and `linkat` via `/proc/self/fd` on both
destinations. Keep each release's archive and installation separate.

The tar file contains one wheel, the base method, two skills, documentation
templates, Git and Codex integrations, guides and notices. Use a local Linux
Git checkout without Git directory overrides, Bash, tar, uv and a chosen
Python 3.11 or later. Use the Codex CLI for the client checks. Installation
needs access to a compatible PyYAML distribution (`>=6.0.3,<7`) from your
approved dependency source or cache. No Graphvon checkout is needed for use.
Download `graphvon-0.5.2.tar` and `graphvon-0.5.2.tar.sha256` from the
published v0.5.2 release. Its separate wheel matches the wheel in the tar.
The `guides` companion group contains `README.md` and `release/README.md`.
The method guide is shipped in the `method` group. The separate installation,
maintenance and release-note pages remain in the source documentation,
outside this tar. Graphvon 0.5.2 retains the seven companion groups and their
existing notice; historical archives keep their original contents.

## Bootstrap an exact preview with standard tools

This route needs no installed Graphvon command or source checkout. Read
**Verified inputs** on the v0.5.2 release for the full source revision and
archive and wheel digests. Keep the download separate from working
installations. A GitHub source snapshot omits the wheel.

Use authenticated GitHub CLI read access from an empty
download directory. Select the preview explicitly and inspect its record
before downloading. For a previous release choose its exact version and use
its own archive instructions; the 0.3.0 wheel cannot bootstrap the newer
`graphvon-obtain` command.

```bash
version=0.5.2
gh release view "v$version" --repo YuriyKrasilnikov/graphvon-kit \
    --json tagName,isDraft,isPrerelease,body,assets
```

This is an optional display, not input for `--record`. Its `tagName`,
`isDraft` and `isPrerelease` names differ from the REST fields the entry
accepts. Save the full REST response below before the first offline use.

### Save the REST release record

Stay in the initial empty download directory, in the same Bash shell with
`version=0.5.2`. The following selects a fresh absolute path there and saves
the complete response without renaming or filtering fields:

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

Inspect the saved JSON and confirm these identities against the trusted
publisher before using it:

| REST field | Required value or comparison for this preview |
| --- | --- |
| `tag_name` | Exactly `v0.5.2`, matching the requested target. |
| `draft`, `prerelease` | Boolean `false` and `true`, respectively. |
| `html_url` | The approved `YuriyKrasilnikov/graphvon-kit` repository and this exact release tag. |
| `body` | One **Verified inputs** section with the full **Source revision**, **Archive SHA-256** and **Wheel SHA-256** for this preview. |
| `assets` | The exact `graphvon-0.5.2.tar` and `graphvon-0.5.2.tar.sha256` assets from that release. |

Use the archive digest to check the tar and its companion checksum. After
extraction, compare the manifest's version and full revision and the named
wheel's SHA-256 with those saved inputs, then verify every manifest file as
described below. Matching checksums alone do not establish the record's
origin. Do not substitute `gh release view --json` output or a reconstructed
subset for the saved REST object.

If the published record or required assets are missing or inconsistent,
stop before installing.

Once the record is available and verified, download the matching assets from
the same initial directory:

```bash
gh release download "v$version" --repo YuriyKrasilnikov/graphvon-kit \
    --pattern "graphvon-$version.tar" --pattern "graphvon-$version.tar.sha256"
```

Set `archive` to the downloaded tar's absolute path, `expected_sha256` to the
trusted record's archive digest and `python_executable` to the chosen Python.
Choose unused absolute `bundle` and `candidate_env` paths outside the project.
Follow **Check the delivery before installation** below: compare the companion
checksum, archive, manifest, every listed file and the wheel with the trusted
record. Then follow **Install and preview** using uv and the checked wheel.
Those steps are also the offline bootstrap when the approved archive and
dependencies are supplied locally. Add `--offline` and use the approved local
dependency source; a missing dependency is unresolved, not a reason to change
the supply silently.

### Launch the trusted wheel without a global installation

After checking the archive and extracted files, set `wheel` to the absolute
path of the trusted launcher wheel, retain `record` from **Save the REST
release record** above, and set `supply` to the local target archive, checksum and compatible
dependency wheels. Keep the uv cache and private installation storage on
approved Linux storage outside the project and Git directory. From the
receiving Git root use the exact target and a verified 0.5.2 launcher:

```bash
UV_FIND_LINKS="$supply" UV_NO_INDEX=1 \
  uv tool run --offline --no-config --no-python-downloads \
    --python "$python_executable" --from "$wheel" \
    graphvon-obtain --preview 0.5.2 --starter \
    --record "$record" --offline "$supply" --apply
```

Omit `--apply` for a preview. Inspect the full plan before typing `apply`.
This source-free launch uses standard uv tooling and needs neither a global
Graphvon installation nor a source checkout. Verify the launcher wheel
independently of the target record; the two need not be the same version.

`--starter` selects the method, both Git checks, the adoption/documentation
skills and all supplied templates. Codex is a separate reviewed activation.
`--git` selects only the
minimal method and Git pair; `--profile "$profile"` selects the project's
own reviewed inputs. Select one of these alternatives and preserve its
decisions on repeat. The entry stages nothing: review the notice and all
selected material before staging its approved paths and retrying Git checks.

Before 0.5.0, a disposable installed trial used this source-free launch with a full
`--profile`, a v9fs worktree and separate Linux installation storage. Git
first refused unstaged inputs; both Git events passed after the approved
materials were staged, and a repeat left the worktree clean. That storage
trial used `--profile`. A separate first launch from a trusted wheel with
`--starter` was also tested. These trials do not establish general storage
support or faster setup than a manual baseline.

The direct manually installed route remains available. After **Install and
preview**, use that verified environment for a minimal selection:

```bash
"$candidate_env/bin/python" -I -B -m graphvon.obtain --preview 0.5.2 --git
```

Run from the receiving Git root. This is a preview, conditional on a qualified
0.5.2 record and supply; it can prepare private installation data. Follow
**Review and run the first check** before adding `--apply`. The original
0.3.0 selection examples below remain available. A user-level command
installation is optional and needs its own authority.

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

Preserve both installations for return. An original manual 0.3.0 adoption,
shared Git pair or active client is not qualified by the private pinned-pair
examples. Use the coordinated CLI inputs below for those consumers and retain
their original client while combined checks remain outstanding. Retire
temporary material only after its last consumer and
recovery use are settled; uncertain ownership keeps the material in place.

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
requirements, withdrawn authority and missed execution. Combined coverage and
public receipt remain release acceptance conditions until actually observed.

The 0.5.2 delivery check is:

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
criterion. Use the approved inventory digest and the 0.5.2 installation's
interpreter; do not reuse the legacy example as a required delivery input.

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

### Check transfer interfaces together

These are the 0.5.2 interfaces. They do not establish that the
combined cases have passed. Confirm the installed version and its observations
before use. Preserve the complete project profile, source choices and client
inventory. Keep the group paused through verification and both installations
available for return. Use absolute paths for all inputs below.

For a manual 0.3.0, 0.4.0 or 0.4.1 installation without an entry pin, the entry
accepts its verified original bundle, interpreter and trusted release record.
Preview each change below without `--coordinated` or `--apply` first.
Use the complete command only after review and coordination.

```bash
graphvon-obtain --switch --preview 0.5.2 \
  --from-bundle "$prior_bundle" --from-python "$prior_python" \
  --from-record "$previous_record" --profile "$profile" --coordinated
```

Include `--codex-settings "$codex_settings"` when active clients apply. For
an existing selected group the handoff retains the complete profile
and inventory:

```bash
graphvon-obtain --switch --preview 0.5.2 --profile "$profile" \
  --codex-settings "$codex_settings" --coordinated
```

Initial shared setup is a distinct operation using adoption's shared-pair
selection. `shared_python` identifies the verified common executor:

```bash
graphvon-obtain --preview 0.5.2 --profile "$profile" \
  --codex-settings "$codex_settings" --apply \
  --shared-python "$shared_python" --shared-owner --coordinated
```

The direct transfer remains the newer environment's
`python -I -B -m graphvon.transition preview`, `apply` or `resume`, with
`--from-python`, `--from-bundle`, `--bundle` and `--profile` and the applicable
`--codex-settings`. Graphvon 0.5.2 provides `--shared-python` for the common
executor when the local and retained executor releases differ. The same
original paths with `--reverse` request return to 0.3.0, 0.4.0 or 0.4.1. Qualify this differing
version combination and recovery before relying on it; a shared executor's
version alone does not identify the release selected by each checkout.
The existing direct preview, approved plan and recovery examples below remain
the baseline. These interface additions do not authorize a transition.

The current CLI's global command selection is separate from selecting any
project's release:

```bash
graphvon-obtain --global-tool --preview 0.5.2 --record "$record" \
  --offline "$supply" --coordinated
```

This route uses standard `uv tool install`. Account for its consumers
and retain the previous verified wheel and dependencies for restoration.
Project pins remain independently selected. Qualification must check that
changing the global command preserves both projects and their active checks.

## Try the priority check

An analyst needs an older report to show the same currency in preview and export. If a planner drops the step that opens the old file, the team could finish every listed task and still miss the request.

1. Open [Check priorities and learn from a missed case](../docs/method/README.md#check-priorities-and-learn-from-a-missed-case) in the extracted archive. Copy the two examples into a private directory as `order.json` and `state.json`. Keep the owner's order separate from the plan.
2. Use `graphvon-evidence` from a verified 0.5.2 environment. The starter leaves global commands unchanged. For a separate installation, use **Install and preview** in the archive guide and run its `bin/graphvon-evidence` by absolute path. From the example directory run the two commands below.
3. Save the first command's `basis` value. Expect the second to report `incomplete` with exit 1. Read the proposed work and independent review in `schedule`. In a trial copy, remove the `open` action from the plan alone. Repeat the second command and look for `missing_action` and an investigation in `learning.proposals`.
4. Restore the plan and follow the guide's example with the original basis and both observations. Expect `complete` with exit 0. Invalid input gives exit 2. For real work, keep actual evidence and check the reviewer and recipient independently.

```bash
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json" --basis
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json"
```

Repeat the second command after a change, a handoff or a refusal. Keep the original basis on old observations. The report uses supplied facts and estimates. It cannot monitor work, assign people, grant permission or establish delivery. An owner can accept a proposed check on a new revision, then verify it against the missed case and a working example. Keep the separate completion check.

<a id="update-a-project-to-051"></a>

<a id="update-a-project-to-050"></a>

## Update a project to 0.5.2

Keep the verified 0.5.1 preview and its recovery inputs. For a pinned 0.5.1 installation, preview `graphvon-obtain --switch --preview 0.5.2`. For a direct 0.5.1 installation, use `graphvon.transition` with both verified installations. The `--from-bundle` option does not accept 0.5.1. For 0.5.0, first complete and verify the move to 0.5.1 using its own guide. Review each switch and its return separately.

Updating the launcher alone leaves project selections unchanged. The separate `--recover` command applies only to direct 0.4.0 and 0.4.1 installations.

Keep the original checkout, release record, interpreter, bundle, profile, decisions and recovery journal. Keep both installations and dependency supplies through the return test. Use the verified 0.5.2 launcher in the original Git root. For a settled 0.3.0, 0.4.0, 0.4.1 or 0.5.1 selection managed by `graphvon-obtain` with one worktree and the supplied Git pair, preview with `graphvon-obtain --switch --preview 0.5.2`.

For a compatible manual 0.4.1, 0.4.0 or 0.3.0 installation with the supplied pair and a settled version 2 journal, add `--from-bundle "$prior_bundle" --from-python "$prior_python" --from-record "$previous_record" --profile "$profile"` with the original absolute paths and full selection. For active clients and shared hooks, review the additional inventory and executor inputs in **Check transfer interfaces together** in the 0.5.2 archive guide. Use the original 0.2.0 guide for 0.2.0.

Check the proposed source, destination and affected consumers. Pause writers and dependent events before repeating the reviewed command with `--coordinated`. After a switch, check the interpreter, index and actual client registrations. With the supplied local pair, run `graphvon-obtain --check-git --preview 0.5.2 --message "$message"` using an approved message file at an absolute path. Inspect both decisions and test a refusal and corrected retry in a disposable checkout.

Finish any pending switch before returning. With the same launcher, preview the saved selection using its exact earlier version and record, for example `graphvon-obtain --switch --preview 0.4.1 --record "$previous_record"`. Review again before adding `--coordinated`, then repeat the checks. The 0.3.0 and 0.4.x releases cannot read new project roles or a partial event selection. Keep the original compatible profile for the round trip.

## Obtain a verified release

The 0.5.2 entry selects a direct archive for one checkout. The
published 0.2.0 preview has its own adoption code and storage requirements.
It does not include `graphvon.obtain`. Use the manual route below when the
only trusted inputs are that preview and its release record.

### Use the installed command

The verified 0.5.2 wheel supplies `graphvon-obtain` and preserves the
five existing commands. Follow the verification and isolated installation
steps below for that wheel. To make the qualified command available in a
fresh shell, an authorized user-level installation can use the already
verified `wheel` and chosen `python_executable`:

```bash
uv tool install --no-config --no-python-downloads --python "$python_executable" "$wheel"
```

Resolve an existing installation with its owner before replacing it. Use
a trusted shell without Python import-path overrides, as in the launcher
check below. The example uses the 0.5.2 launcher to select the historical
0.3.0 preview. Use it only for that target. From the receiving Git root run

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
does not switch any project. Confirm the launcher version against its own
manifest and the selected project version against its own release record.
The source procedures below remain available with the same options.

### Start without installing Graphvon

Trust the entry source separately from the release it will obtain. Use an
independently verified source distribution containing this entry, outside
the receiving project. Set `source` to the extracted root. With a trusted
Python 3.11 or later, uv, Git supporting `git hook run`, authenticated
GitHub CLI read access and the storage and coordination checks below,
run from the receiving Git root. The examples select the published 0.3.0
preview for a new checkout. Repeat an existing selection with its original
version and profile.

```bash
python3 -I -B "$source/src/graphvon/obtain.py" --preview 0.3.0 --git --apply
```

For a one-time launch directly from Git, first confirm a trusted public
source revision contains this module. Set `entry_remote` to that project's
HTTPS Git clone address and `entry_revision` to its independently approved
full commit ID. Use this alternative only with approval to build and run
that exact source and its dependencies. A branch name or the target
preview's tag cannot identify the entry.

```bash
[[ "$entry_revision" =~ ^[0-9a-f]{40}$ ]] &&
uv run --no-project --no-config --isolated --no-python-downloads --python python3 \
    --with "graphvon @ git+${entry_remote}@${entry_revision}" \
    python -I -B -m graphvon.obtain --preview 0.3.0 --git --apply
```

This launch can contact the source and package services. The outer uv
command runs before the entry can check storage or dependency sources.
Confirm its cache, scratch directories and allowed sources separately.
For local-only dependencies or a fully local repeat, retain the verified
source and use the first command. Git can run the installed checks without
the entry or uv.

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
release digests. Use the verified source entry on the receiving machine.

```bash
UV_NO_INDEX=1 python3 -I -B "$source/src/graphvon/obtain.py" --preview 0.3.0 --git --apply \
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
or its source alternative with the same choice and omit `--record` and `--offline`. A healthy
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

Set `target` to the exact compatible stable version being requested;
this example does not claim that such a stable release is published.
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
valid, violating and corrected examples for both events. For deliberate
blocking violations use:

```bash
graphvon-obtain --check-git --stable "$target" --message "$message" \
    --expect-pre-commit blocked --expect-commit-msg blocked
```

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

Keep Git events paused until the writer stops and the operation is
reconciled. Retain both installations, their pins, the adoption journal,
the checkout's `.versions` directory and its `.switch` receipt. Repeat
the same `--switch`, exact version, channel and trusted record. A conflicting
target is refused while an operation is pending. Review the new plan before
confirming preparation, remaining publications or an already published
destination. The newer executor handles resumed returns as well.

Before the first receipt, preparation uses the existing directory's creation
identity and a private extended attribute. Storage must support directory
birth identity and user extended attributes. An unsealed directory is not
safe to clear simply because its name is expected. Retry compares every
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
independent trusted Python and source outside the private installation.
Keep the original release record and selection separately. This example
previews full withdrawal of the published 0.3.0 starter. For the published
0.2.0 client, follow “Use the original 0.2.0 client”. Stop if the removal
report is incomplete.

```bash
python3 -I -B "$source/src/graphvon/obtain.py" --preview 0.3.0 --git --withdraw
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
python3 -I -B "$source/src/graphvon/obtain.py" --preview 0.3.0 --git --rebind --record "$record"
```

With owner approval and the same exclusive use, repeat with
`--coordinated` and type `rebind` after reviewing the new plan. Keep
other users paused through verification and check the actual Git result.
This reuses the verified supply in place. An earlier pin without instance
evidence remains ineligible for automatic retirement.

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
Graphvon 0.5.2 first tries `O_TMPFILE` and links the open descriptor through
`/proc/self/fd`. Where unnamed creation is unavailable it prepares an
exclusive random file beside the destination, flushes the complete bytes
and mode, links it to the free name and releases its own staging name.
Some filesystems finalize the change time or expose a replacement only
after the last staging descriptor closes. Setup then syncs the directory
and checks the destination against the prepared file before recording
the resulting change time.
A publication error stops the attempt. The two locations can use different
routes. Preview makes no test writes and cannot establish mount support.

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

Get the expected archive SHA-256, version and full source revision from a trusted
release record. A checksum delivered alongside an unknown archive cannot
establish its origin. In a fresh Bash shell set `archive`, `python_executable`,
`bundle` and `candidate_env` to absolute paths. Use two separate, unused
directories outside the project for the last two. Set `expected_sha256` to
the recorded lowercase hex digest. Stop on any failure.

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
Graphvon 0.5.2 supplies all six commands below; the historical
preview supplied the original five.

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

Graphvon 0.5.2 checks the generated Git profile and required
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
run the same command twice even if one spells out the defaults
`"async": false` and `"timeout": 10` or adds a label. Reviews still
apply to the exact group. Leave unknown overlap with the hook owner.

After a settings or review change, inspect a fresh `plan` before approving
either operation. Check `client`, `items.codex` and its prerequisites.
An added disjoint group in another file can leave the selected registration
`unchanged` with a new plan ID. Confirm one copy and verify that the other
handlers still run as expected. An edit to the managed file itself stays
with its owner. Keep the journal and prior settings on refusal. Earlier
records that bind the entire inventory require an exact match. Resolve
any discrepancy with the owners before retrying with the current ID.

### Checkout inspection

Graphvon 0.5.2 provides offline inspection. The published 0.2.0 wheel lacks
this command. From the receiving Git root use a healthy 0.5.2 installation's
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
Use the inspection binding only for operator examples as described in
the installed help. No report authorizes a write.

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
  replacement can leave a staged replacement beside the original. Preview
  reports these states without cleanup, including before reading `state.json`.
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

**Journal compatibility.** Graphvon 0.5.2 creates version 2 recovery
records. Version 1 remains readable for comparison only. There is no
automatic migration or upgrade of deletion rights. Keep the old archive,
environment and journal together. Resolve prior ownership, settings and
active bindings with their owners, then start a fresh selection in a clean
checkout with any retained project materials. Never edit a version number,
discard the journal to retry, or run the old writer over a new record.

### Switch versions with a version 2 journal

This procedure requires two checked direct kits. It does
not apply to the public 0.2.0 archive. No published pair is qualified by
the presence of this command. Check the archive, wheel and dependencies
of each installation as described above. Keep both available for return.

- Use distinct manifests and separate isolated Linux environments with the
  same layout and `bin/python` pointing to the same base interpreter. For
  ordinary switches both wheels must provide matching adoption, journal,
  contracts, method and transition modules. For the exact original 0.3.0, 0.4.0, 0.4.1 and 0.5.0 kits,
  use 0.5.1 for the 0.5.0 kit and 0.5.2 for the earlier kits in both directions and use `--reverse` for return.
  The route for 0.4.0 and 0.4.1 checks the journal, contracts and method readers. Check each full revision and digest even
  if the three-part version numbers match.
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
- Use `"codex":false` and either `"handlers":{}` or the complete supplied
  Git pair owned by this checkout. For Git, both environments need a
  working PyYAML installation with the wheel's file hashes in `RECORD`.
  Leave shared and configured Git slots, foreign handlers, existing
  client bindings and mixed releases for separate coordination. Inventory
  other users of both environments. The checkout journal cannot enumerate
  independent registrations or authorize their removal.

Rehearse in a disposable checkout on the same storage. Set `prior_venv`
and `prior_bundle` to the installed environment and original unpacked kit.
Set `venv` and `bundle` to the destination. Use absolute paths, the original
selection JSON in `profile` and a coordinated window with Git events paused.

```bash
cd "$project"
pair=(--from-python "$prior_venv/bin/python" --from-bundle "$prior_bundle" --bundle "$bundle" --profile "$profile")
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
staging names and destinations as described above. Ordinary adoption
refuses while the journal contains a pending release change.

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

```bash
"$venv/bin/python" -I -B -m graphvon.adopt verify --bundle "$bundle" --profile "$profile"
"$venv/bin/python" -I -B -m graphvon.transition preview "${pair[@]}"
```

Expect only deliberate omissions in `gaps` and an `unchanged` preview.
If verification exits with 1, inspect those gaps before continuing.
Fresh provider checks validate setup. Observe actual execution separately.
Exercise the selected skills, permitted and refused Git events, retained
project controls and a neighboring checkout still using the earlier kit.
With matching transition clients, return by exchanging the source and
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
Keep the earlier paths in `prior_venv` and `prior_bundle` and the newer
paths in `venv` and `bundle` for both directions. Use the forward
commands above to upgrade. To return after completion keep `pair`
unchanged and inspect a fresh preview.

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

After return, expect an `unchanged` return preview. In a separate shell
set `venv` and `bundle` to the earlier installation and run its verification.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt verify --bundle "$bundle" --profile "$profile"
```

Repeat the forward checks with the newer client to rehearse another
upgrade. For the offline transition tests, set `GRAPHVON_TEST_030_ARCHIVE`
to the verified original release tar. These tests check its digest before
installing the earlier kit in a disposable environment.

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

Compare the archive and wheel with the digests in **Verified inputs**.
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
   Verify the selected release's commands (six in 0.5.2), module origins and affected client and Git
   handlers against that selection.
4. Retry the installation in a fresh directory and repeat the same checks before
   selecting it. Compare the shell and each client separately. Restoring an
   environment cannot restore project approval, trust or an assignment.

## Finish shared Git withdrawal

Graphvon 0.5.1 fixed a problem when the last worktree stops using shared Git hooks. If the checkout and the shared interpreter used different Graphvon versions, removal could delete both hooks and then stop with the local profile still installed.

If removal left the profile but both hooks are missing, pause commits across the affected worktrees. A remaining profile cannot enforce those checks. Keep the original checkout, interpreters, profile and journal.

For a 0.4.1 or 0.5.0 checkout using an earlier shared interpreter, use the procedure below for **full removal only**. Do not add `--only`.

- **Both hooks still installed.** Use the verified 0.5.2 client from the start. It checks the recorded executor when retiring the last selection, even when the executor and local versions differ.
- **Removal already interrupted.** If both hooks and the common record are gone but the local profile remains, use the same original inputs to finish the withdrawal. Stop if the plan cannot confirm them.

Keep the verified 0.5.2 maintenance environment separate from both old installations. At the original Git root, set these absolute paths.

| Variable | Original input or tool |
| --- | --- |
| `maintenance_python` | The verified 0.5.2 environment’s `bin/python` |
| `old_bundle` | The original checkout’s unpacked 0.4.1 or 0.5.0 bundle, verified against its own release record |
| `old_python` | That local installation’s original `bin/python`, compatible with the maintenance operation |
| `shared_python` | The recorded common interpreter, for example the original 0.4.0 `bin/python` |
| `profile` | The original full selection file |
| `codex_settings` | The original settings inventory when the selection includes Codex |

Confirm the operating user and both owners. Inventory the registered worktrees, their active consumers and the effective Git hook paths. Compare the checkout’s `graphvon/adoption/state.json` and `profile.json` under its Git directory with the common `graphvon-shared/pair/state.json` and both hook slots. In the interrupted last removal, the common record and both hooks may already be absent. Preserve the surviving evidence. Do not edit the journal, replace an interpreter or recreate missing hooks by hand.

Use the original inputs with 0.5.2. Omit the `--codex-settings` line if the selection excludes Codex. Leave out `--client-bundle`. Keep all original flags for both the plan and the full removal.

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

Check the planned removals, retained files and client changes. Stop for any conflict, unknown owner, changed input or unexpected deletion. Full removal can delete untracked supplied materials. Agree on a maintenance window with every affected owner. Pause writers, Git events and worktree changes across the group before writing. Repeat the plan, review all effects and approve the fresh `removal_id`.

For an approved full withdrawal in the same Bash shell, enter the reviewed removal ID.

```bash
read -r -p 'Approved removal_id> ' removal_id &&
"$maintenance_python" -I -B -m graphvon.adopt remove "${original[@]}" --plan "$removal_id" --coordinated --shared-owner
```

Check the result against the files. For full removal require `done`, no remaining local bindings and no local profile or adoption journal. If another selection remains, confirm both hooks and the common record survive and exercise both events there. After the final selection, verify both slots are free and the common record is gone. Check retained project materials, unrelated hooks and actual client settings.

A direct version switch involving three distinct releases is unsupported. For a new shared setup, activate 0.5.2 separately with an independent common interpreter running the same version. Before resuming work, verify the selected Git and client checks with an allowed case, a refusal and a corrected retry.

## Linked worktrees and the supplied Git pair

Graphvon 0.5.2 keeps shared installation off by default. The
published 0.2.0 preview lacks this option. For a new shared installation, use the same verified 0.5.2
archive and wheel throughout. Keep an independent virtual environment for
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
Keep `python` as the local 0.5.2 interpreter.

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

<a id="changes-in-041"></a>

## Preflight settings introduced in 0.4.1

Graphvon 0.4.1 introduced a configurable time budget for preflight. Existing project registrations keep their own commands
and limits until their owner updates them. Installation alone does not grant
trust, authorize an edit or establish delivery.

For a preflight command that needs more time, its owner can select
`GRAPHVON_READ_BUDGET_SECONDS=30` in the command environment and set the
client timeout to 45 seconds. Without a selection the internal budget is
six seconds. The supplied documentation check has its own 45-second
client timeout. Verify both handlers in the active client, including an
allowed operation and a refusal before effect. Retain the existing controls
until the change is approved.

<a id="review-a-direct-040-installation-in-place"></a>

## Review a direct 0.4.0 or 0.4.1 installation in place

Keep the original checkout, version 2 recovery record, distribution and
environment. Use an independently verified 0.5.2 entry with a compatible
Python interpreter. For a settled, single-checkout installation with the
supplied local Git pair, run `graphvon-obtain --recover --from-bundle "$prior_bundle" --from-python "$prior_python" --profile "$profile"` at the original Git root. Include
`--codex-settings "$settings"` for a selected client. Review the proposed
files, owners and original evidence. Share the private report only with the
installation owner.

If the owner accepts the listed current instances as new, pause writers and
repeat the same invocation with `--accept-current "$plan_id" --coordinated`.
A changed input requires another review. The previous journal is retained
privately. Do not infer continuity from matching bytes or edit the journal
by hand. For shared or pending installations keep the current records and
resolve the reported condition with the owner.

Verify the original setup and retry the actual project action. For a
compatible direct update, use the verified release record for the original
0.4.0 or 0.4.1 installation with the manual handoff options in this guide. Keep both
installations for return.
