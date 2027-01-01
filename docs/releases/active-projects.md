# Graphvon 0.6.2a6 release notes

**Alpha 6 is an opt-in preview.** Stable remains 0.6.1. Use the
[Alpha 6 guide](alpha-0.6.2a6.md) to check the release and preview
a switch. Keep the [Alpha 5 kit](alpha-0.6.2a5.md) and its original
installation for a return.

## What to verify in the Alpha 6 trial

- [Review one local practice](../method/practices.md#review-a-local-practice-decision).
  Compare the chosen approach with an alternative. When the project
  requires a review, check the [dependent reservation](../integrate/service-review.md#check-a-local-reservation)
  with a missing decision and an approved one. Keep an unrelated request
  available. Local feedback collection can stay off.
- [Inspect the commands](../guide/maintenance.md#active-provider) used by the
  project. Several launchers can share one interpreter. Check every command
  and repeat the inspection after a change.
- [Review a changed installation](../operate/interruption.md#managed-cache)
  before attempting an upgrade. Keep the original files and policies.
  Verify the send handler and each selected checkout separately.

Check the original pin and actual events after a return. A change of
version leaves collection and live review subject to separate decisions.

## Graphvon 0.6.2a5 release notes

**Alpha 5 is a preview. Stable remains 0.6.1.** Follow the
[trial and return guide](alpha-0.6.2a5.md) with the published prerelease
record and all three verified files. For the previous preview, use the
[Alpha 4 instructions](alpha-0.6.2a4.md).

## What to verify in the Alpha 5 trial

- After a permitted Git operation, check both the actual send policy
  and [the installed environment](../integrate/git.md#send). An earlier
  launcher can leave generated files behind. Preserve a changed installation
  and [review the recovery boundary](../operate/interruption.md#managed-cache).
- Compare the [manager's release evidence](../operate/manage.md) with the
  project journal. Check each provider's actual execution separately.
- If your project opted in, review [feedback capacity and coverage](../work/feedback.md#coverage).
  A missed observation leaves the original operation's decision intact.
  A coordinator can [investigate a material outcome](../work/feedback.md#useful-note)
  even without an event to link.

Keep an earlier kit and its recovery inputs. Review the [selected send handler](alpha-0.6.2a5.md#return-with-a-separately-installed-send-hook)
before any return. A package switch alone cannot confirm either
its next invocation or the availability of earlier feedback. Collection
and review remain separate choices.

## Graphvon 0.6.2a4 release notes

**Alpha 4 is a published preview.** Follow the [Alpha 4 instructions](alpha-0.6.2a4.md) with its own verified files. Keep the previous kit for recovery. For the earlier feedback preview, see [Alpha 3](alpha-0.6.2a3.md).

## Choose which projects to manage

An operator can [register selected local checkouts](../operate/manage.md),
compare their active providers and review a group change. Each project
controls its permissions and channel. Read every result after applying
a plan. A completed switch can leave checks unobserved. On interruption,
reconcile the affected project before resuming. A return to a retained
version needs its own plan. Feedback collection remains off by default.

## Graphvon 0.6.2a3 release notes

**Feedback is off by default. Stable remains 0.6.1.** Select
`--preview 0.6.2a3` explicitly with the verified Alpha 3 files.
Follow the [Alpha 3 installation and return instructions](alpha-0.6.2a3.md).

## Review feedback from participating projects

A project can see which operation took time, link a missed outcome to
a successful check and prepare a separate explanation for the recipient.
For example, an earlier file may lose its currency during export even
when both Git checks pass.

[Try the two-project example](../work/feedback.md). Local collection,
live review and creating a file are separate choices. Preview the entire
file and approve the exact content and destination. There is no automatic
network transfer. Private notes stay local. Only a separately supplied
description is included when you choose to share one.

The recipient can recognize observations that appear in successive
copies without treating two independent calls with the same measurements
as one. Per-observation handles allow that matching. Keep each approved
copy private. You can stop recording, withdraw live review and clear local
data. Copies already delivered remain with the recipient.

Keep each earlier Alpha's original files for return and recovery. An
interrupted direct transfer to Alpha 1 still needs the verified Alpha 2
recovery client. Alpha 3 is a separate choice.

## Graphvon 0.6.2a2 release notes

**0.6.2a2 is an opt-in Alpha. Stable remains 0.6.1.** Choose
`--preview 0.6.2a2` for this preview or `--stable 0.6.1` for the stable
release. Verify the selected release record, archive, checksum and wheel
before use.

## Client-only transfers in linked worktrees

The first Alpha could write the Codex registration and then block its own
final check because the installation journal still showed a pending change.
The second Alpha checks that exact change against the live profile and
registered worktrees before completing the transfer.

For an interrupted **direct** transfer from 0.6.0 or 0.6.1 to 0.6.2a1,
keep the original installations, journal, selection and client settings.
Recovery requires multiple registered worktrees, Codex as the only
selected hook integration, no project pin or active Git handlers, and
publication evidence for every changed file.
Stop competing writers. Use a separately verified 0.6.2a2 interpreter for
`graphvon.transition preview` with the original target bundle, `--to-python`
for the original 0.6.2a1 interpreter and `--recovery-bundle` for 0.6.2a2.
Follow the archive guide. Proceed only with a fresh approved `resume` plan
that confirms the Codex change and lists only `confirm` or `reuse` effects.
Verify the resulting installation with 0.6.2a1. Moving to 0.6.2a2 is a
separate upgrade.

## When the current version is uncertain

An interrupted preparation can leave a saved pin and a project journal
that identify different releases. `--check-update` keeps the comparison
unavailable. When it can verify both private Git launchers, it can report
their configured interpreter. Check actual execution separately. Preserve
the files and resolve any mismatch with the installation owner before retrying.

For a project-owned Git handler, `--full-upgrade` identifies conflicting
hook paths, shared slots or a shared executor. Keep the existing checks
in place and review the intended route with the hook owner.

## Try the Alpha and return to stable

Use the verified **0.6.2a2** `graphvon-obtain` launcher in both directions.
Once the publisher confirms that all three assets for `v0.6.2a2` are available
(archive, checksum and wheel), follow the installation guide to fetch the
full REST release JSON for `v0.6.2a2` and save it as `$record`. Place the
matching archive and checksum in `$supply`.
Verify the tag, prerelease flag, source revision and both SHA-256 digests
against the release record. Keep the launcher and PyYAML available offline.
For a new test project, preview `graphvon-obtain --preview 0.6.2a2 --starter`
with the same `--record` and `--offline` inputs. Add `--apply` only after
reviewing the proposed changes.

For a settled project pinned to 0.6.1 with the supplied local Git pair,
keep the original installation and pin. Review the switch from the project root.

```bash
graphvon-obtain --switch --preview 0.6.2a2 --record "$record" --offline "$supply"
```

After trying the Alpha, review the return to the retained stable version.

```bash
graphvon-obtain --switch --stable 0.6.1
```

Each command first shows a plan. To apply either plan, pause competing
writers, repeat that command with `--coordinated` and confirm `switch`.
Check the active version and both Git events after each change. If a
response is lost, inspect the actual selection and journal before retrying.

## Graphvon 0.6.2a1 release notes

The first Alpha introduced the distinction between package version and
installation state. The `0.6.2` step in `plan.migration_path` can apply
to both Alphas. Each package has its own tag, manifest and wheel.

## What to try in the Alpha

- Choose release stages by risk. A small documentation fix can go directly
  to stable. For a data migration, try an early compatibility check, gather
  feedback from recipients and qualify the exact release candidate. The
  method guide in the archive explains how to measure whether a stage helped.
- If your application uses `graphvon.dispatch`, it now checks the service's
  own practice before reserving work and again before sending it. The host
  must implement `practice_requirement`, `practice` and `practice_use` and
  preserve the original sender and recipient evidence. Without those reads,
  new direct assignments and acceptance remain pending. A known effect can
  still be reconciled without repeating it. Installing the package alone
  does not connect your application.

## Graphvon 0.6.1 release notes

<a id="graphvon-060-release-notes"></a>

Use `--stable 0.6.1` for this exact stable release. The installation
instructions below refer to 0.6.1. Stable 0.6.0 and the previews through
0.5.2 keep their original channels. Keep each installation's recovery
inputs. Stop if the release record or any required asset is unavailable.

- [Start without a source checkout](../guide/installation.md#start-061-without-a-source-checkout) with a verified installation archive.
- [Upgrade from 0.6.0 or a supported preview](../guide/maintenance.md#ordered-migrations-to-061) from the same checkout.
- [Check which handler ran](../guide/maintenance.md#checkout-inspection) before relying on a control.

## First use and project selection

Download `graphvon-0.6.1.tar`, `graphvon-0.6.1.tar.sha256` and the launcher
wheel `graphvon-0.6.1-py3-none-any.whl`. Save the full REST release record
for offline use. Check the tag, publisher and stable channel. Verify the tar
and companion checksum against **Archive SHA-256** before extraction.
Check the manifest, full **Source revision** and every listed file. Verify
the separate wheel and the wheel in the tar against **Wheel SHA-256**.
Use `cmp` to confirm they are identical. Stop on any mismatch.

The [source-free starter](../guide/installation.md#short-source-free-starter)
uses `uv tool run --from "$wheel"` with the trusted launcher,
`--stable 0.6.1`, the saved record and local supply. Preview the effects
before adding `--apply`. Review the notice, method and project inputs before
staging them. The first check can refuse when the method is absent from the
index. Stage the approved files and retry both Git events.

- `--starter` selects the method, both Git checks, the adoption and
  documentation skills and all supplied template roles. Codex stays disabled.
- `--git` selects the method and Git pair without skills or templates.
- `--profile` uses the project's reviewed selection with the supplied pair.
  Add the applicable `--codex-settings` inventory for separately approved
  client integration. Use direct adoption for an individual event, a verified
  local handler or a client alone.

Keep the launcher, the project's selected release and the requested target
distinct. A user-level `--global-tool` change leaves project pins unchanged.
An empty stable channel never selects a preview. On first use, a bare
`--stable` can select a later release. Request previews by their exact
version and confirm the selection before applying.

When replacing the user command, keep both releases’ supplies. For an offline
`--global-tool` change, the optional `--tool-wheel` lets you reuse the verified
wheel at a stable absolute path. Check the storage and ownership
requirements in the archive guide before choosing the path.
The launcher rechecks the selected local wheel and supplied record after
checking the installed commands. If the result is unconfirmed, inspect
`uv tool list` and resolve the commands in a fresh shell. The command may
already have changed. Restore verified inputs before previewing again.

The installation tar retains the seven companion groups and their MIT
notice. The `guides` group contains `README.md` and `release/README.md`.
The method guide belongs to the `method` group. The installation and
maintenance pages, these notes and the [first release notes](first-release.md)
are outside the installation tar. Use the archive guide offline.

## What changed in 0.6.1

### Upgrade across skipped releases

Choose one target. For a project on 0.5.0, the checks in
`plan.migration_path` include 0.5.1, 0.5.2 and 0.6.0. You can reach
0.6.1 without downloading or running any of those intermediate releases.

For a settled version 2 installation with the supplied Git pair, use the
verified 0.6.1 launcher to preview `--switch --stable 0.6.1`. Keep both
supplies available. Review the proposed changes and the checks each
client will use. After an interruption, wait for the writer to stop and
inspect the active selection and journal before retrying. For this
pair, return to an original 0.6.0 selection with the 0.6.1 launcher,
`--switch --stable 0.6.0` and the retained inputs.

For a project-owned local Git handler or a managed transfer of the
project's method alone without a required notice, follow
[Upgrade all selected project providers](../guide/maintenance.md#upgrade-all-selected-project-providers).
Use `--full-upgrade` with `--requirements` in place of `--switch` in
both directions. Keep the original selection. If a required profile
or notice is missing, resolve that with its owner before proceeding.

### Check file access and reader compatibility

Installed `graphvon/*.py` files can have different permitted modes,
such as `0600` and `0644`. Each must be a regular file owned and readable
by the current user, with no execute or special bits and no group or
other write access. On refusal, check the reported file, owner and mode.
Keep the recorded permissions and [check reader compatibility](../guide/maintenance.md#switch-versions-or-return-to-a-previous-selection)
separately. Widening access cannot make incompatible readers agree.

### Recover shared checks in place

After a remount, a direct 0.4.0 or 0.4.1 installation can use the 0.6.1
launcher's [recovery procedure](../guide/maintenance.md#recover-a-shared-git-pair-after-a-remount)
to review the supplied shared Git hooks at their original paths.
Include every selected participant and its own profile. Keep the previous
records. A match on file contents alone cannot identify which installation
owns a file. If membership changes, review a fresh plan.

### Verify the selected providers

For a [full project upgrade](../guide/maintenance.md#upgrade-all-selected-project-providers),
review `--full-upgrade --stable 0.6.1` with the required roles, client
inventory and the target supply. Check the actual launchers, shared
members, independent send policy, client registrations and project-owned
materials with their owners. Inspect each selected participant separately.

After activation, check the expected decisions and actual effects in both
an existing process and a fresh one. A preview can exit successfully
without applying the change. Review `held`, `pending`, `coverage_gaps`
and any approved `exceptions` before relying on the reported result.
Matching examples alone cannot establish a shared attempt. For each
process, verify that the required handlers ran on the same action and
confirm its actual effect at the recipient.

## What changed in 0.6.0

The following examples describe the 0.6.0 target. For 0.6.1, follow the
[ordered migration procedure](../guide/maintenance.md#ordered-migrations-to-061).

### Check the installation and its actual effects

A file on disk can belong to a check that never ran. For example, a
successful manual test of a documentation rule can coexist with an
automatic edit that skipped the rule. Start with the checks the project
requires. Observe an allowed edit, a refusal before any change and a
corrected retry in the actual client.

Graphvon 0.6.0 retains the 0.5.2 preflight behavior. Preflight can retry a GitHub GET once after an unexpected end of the connection (EOF). The retry starts after the failed attempt ends and uses only the remaining time. Both complete observations must still agree.

Use the verified 0.6.0 launcher with `--switch --stable 0.6.0`, the target
`--record` and `--offline` supply to preview the change from 0.5.2 or 0.5.1.
For a pinned project, first compare metadata with `--check-update`. For a
direct installation, provide the original `--from-bundle`, `--from-python`,
`--from-record` and `--profile`. For active clients, include the reviewed
`--codex-settings` inventory.
The 0.6.0 transition client handles both directions. Once the entry records
a pin, omit the manual inputs on return and on the next forward switch.
To keep both installations direct, follow the [version 2 journal procedure](../guide/maintenance.md#switch-versions-or-return-to-a-previous-selection). A third release serving
existing common hooks needs its own `--shared-python` and `--shared-bundle`.
Replacing the common executor requires separate agreement with all consumers.

A preview can create temporary private installation data while leaving the
project and active selection unchanged. Compare the reported releases,
executors, ownership, bindings and proposed effects. Identical reader code
can have different permitted file modes, for example `0600` and `0644`.
The installed Python sources must be regular files owned and readable by
the current user, without execute or special bits or group or other write
access. Resolve access, code and binding problems separately with the owner.
Restore verified inputs and repeat the preview before activation.

Use [checkout inspection](../guide/maintenance.md#checkout-inspection) to compare
local files with operator observations for the current inspection binding.
Versions 2 and 3 distinguish automatic and explicit calls in existing and
fresh processes. Version 3 adds an advance plan of required `PreToolUse`
cases. The `automatic_coverage` result compares the supplied plan with
reported automatic effects. It can flag a case absent from both processes.
Preserve the original plan digest separately. Compare it with `automatic_coverage.plan_sha256`
and examine each gap. After the binding changes, make a new plan and
repeat the affected observations.
Versions 1 and 2 remain readable and leave plan coverage unknown. A complete
comparison alone cannot establish trust, control of a write or permission
to proceed. For each selected handler, check its loaded identity,
applicable trust, invocation, decision, elapsed time and actual effect.
A skipped handler still needs investigation when a neighbor passes. Earlier
observations keep their original scope. The inspector runs no hooks and
cannot establish what another process loaded on its own.

Check `configured_on_failure` for each `PreToolUse` handler. An omitted
setting leaves the applicable failure policy to the client. A configured
policy alone cannot establish what happens when the handler fails or the
client skips it. Check the decision and the resulting files in both cases.

### Priorities and project choices

Before committing time or excluding an option, read the original request
and its approved changes. Identify the recipient, any choices still open
and a case that could fail despite an apparently complete plan.

[Compare the plan with the original order](../guide/installation.md#check-the-plan-before-review)
using `graphvon-evidence coordinate`. Version 2 coordination inputs distinguish
attempts and their original write targets. A change of priority, a reset or a
predicted finish time cannot free an occupied worker. Preserve the original
version 1 inputs when carrying older work forward. Reconcile ambiguous
history before assigning anything that might overlap.

Compare serial and overlapping schedules under both duration estimates.
Check whether a faster start leaves an independent reviewer available and
when each recipient could accept the result. Inspect search limits and
compare forecasts with actual observations. Treat repeated reports of one
incident separately from independent recurrences. The rule owner decides
whether to try, narrow or retire a proposed change. Evaluate an approved change
on an unseen case and an unaffected neighbor before drawing conclusions.

For example, a review already on hold may be outside the assignments in
the earlier proposal. `compare` can show zero repeats for that proposal
while work elsewhere remains unaccounted for. Check the actions covered
by `measure` and inspect both reports for gaps. Even when `comparable` is
true, a missing attempt can leave `repeat_work` unknown. A missing review
can also leave `repeat_checks` unknown. Reconcile affected records with
their owner. Keep counts supported by independent observations.

Try the version 1 example in the archive's `docs/method/README.md`. Remove
the `open` action from the plan and leave the owner's order intact. Look for
`missing_action`. Restore the plan and verify the correct recipient and
independent review.

### Direct assignments and recovery

The comparison runs once on supplied inputs. It cannot submit work. The
separate `graphvon.dispatch` library lets a cooperating application inspect
or attempt direct assignments in a running or recovered session. The
application must supply current authority, stop controls, complete events,
the actual worker and evidence from the intended recipient. It must coordinate
revocation with submission. All cooperating senders must use the same
private local SQLite database with reliable locking and sync. Pin its identity separately
and use consistent worker and target identifiers across projects. A claim
reserves resources within that group only. It confers no permission and
cannot confirm delivery. See **Run and resume direct assignments in a
local client** in the archive's `docs/method/README.md`. Let the application
reserve its own attempts. Do not reserve them manually first.

Queued delivery and unloaded or closed sessions are outside this route. This
library starts no background service. After interruption, inspect the actual
recipient and match the attempt, submission, effect and independent decision.
Keep unknown results pending. Reuse a confirmed effect. Before retrying,
confirm absence, stop prior senders and writers, rule out late delivery and
recheck permission and the reservation.

For the next contributor, follow **Resume from a user outcome** in the
archive's `.agents/skills/graphvon-documentation/SKILL.md`. Start with the
current requirement and decision even when a newer summary looks complete.
Keep the last verified effect, uncertainty, priority and next permitted check
available to the responsible role. An update or return preserves the project's
authority over its own decisions.

Ask the next operator to use the handoff. Two interrupted jobs can have
the same list of completed tasks but require different next steps. Confirm the operator can resume each from the
last verified effect.

### Choose the checks your project uses

In a version 1 selection, new skill and template roles can reference an existing project file by its project-relative `path` and full `sha256`. Keep every other needed role in the map. Graphvon checks the reviewed file in place. It neither supplies nor runs that file. Invoke the selected skill and verify the resulting decision or form on a real task.

With direct `graphvon.adopt`, select either or both Git events in `handlers`. Use `null` for a supplied handler or an object with `sha256` for an existing equivalent. For a client alone, choose `"handlers":{}` and `"codex":true` and review its settings and trust separately. Bind Git action checks only to selected events. Shared Git setup and `graphvon-obtain` require the supplied pair. Verify permitted, refused and skipped cases through the real caller. An omitted event has no coverage from that selection.

<a id="graphvon-052-release-notes"></a>

<a id="graphvon-051-release-notes"></a>

<a id="graphvon-050-release-notes"></a>

<a id="graphvon-041-release-notes"></a>

## Earlier previews and recovery

<a id="what-changed-in-050"></a>

### What changed in 0.5.2

The 0.5.2 preview added one sequential retry for each interrupted GitHub GET when the CLI reports a recognized EOF. It discards partial results and restarts paginated reads at the first page. The original deadline and both complete observations still apply.

### What changed in 0.5.1

The 0.5.1 preview corrected a failure during the last withdrawal of shared
Git hooks. With different checkout and shared interpreter versions,
removal could stop after deleting both hooks and leave the profile in
place. A remaining profile cannot enforce the missing checks. Pause
commits across the affected worktrees. Keep the original interpreters,
profile and journal. The [earlier withdrawal procedure](../guide/maintenance.md#finish-shared-git-withdrawal)
covers only the last original 0.4.1 or 0.5.0 selection with its recorded
0.4.0 shared executor. For other combinations use the matching client and
supplies to reassess the result with the owners.

### Update and return by original version

| Original version | What to retain and check |
| --- | --- |
| 0.5.2 | Keep the published preview’s own archive, manifest, interpreter, profile, journal and trusted supply for `--switch --preview 0.5.2`. Verify both Git events on return and repeat the forward preview. The 0.5.1 record and files cannot substitute for 0.5.2. |
| 0.6.0 | Keep the original stable record, exact archive, interpreter and project selection. Confirm the selected roles before applying or resuming a change. |
| 0.5.1 | Keep the published preview, trusted record, exact archive, profile, interpreter and journal for `--switch --preview 0.5.1`. Keep the verified launcher used for the switch for the return as well. |
| 0.5.0 | For a 0.6.1 target use the ordered migration procedure above. Only for a 0.6.0 target, go through 0.5.1. Use the verified 0.6.0 `graphvon-obtain --switch` entry with PyYAML between 0.5.0 and 0.5.1 in both directions. The original 0.5.1 client requires matching reader modes. Keep all three installations. Verify each step before proceeding and reverse the sequence for return. |
| 0.4.0 and 0.4.1 | Only original direct installations on the same checkout path can use [in-place recovery](../guide/maintenance.md#recover-the-original-040-installation-in-place). Preserve prior evidence. Review `--recover` separately from an approved `--accept-current PLAN --coordinated` request. |
| 0.3.0 | Retain the original archive, selection and recovery inputs. Use a newer verified launcher for `graphvon-obtain`. The original wheel lacks that command. |
| 0.2.0 | Follow the [original manual installation](../guide/installation.md#original-020-manual-installation) and retain its own client for removal or restoration. |

## Required completion and optional reports

Before delivery, run `graphvon-evidence require-completion` with a current
version 2 completion record, an independently selected version 2 delivery
inventory and its approved digest. That inventory preserves the original
outcome, intended recipient, scope revision, project root, requirement sources,
current policy, coordinator acceptance and remaining whole-delivery obligations.
Every criterion needs current coordinator acceptance, including those of
already closed Issues. Explicitly requested personal acceptance is separate.

Set `python` to the verified 0.6.1 interpreter. Set `inventory` and
`completion_input` to the absolute paths of the private records and
`inventory_sha256` to the approved inventory digest.

```bash
GRAPHVON_COMPLETION_INVENTORY="$inventory" \
GRAPHVON_COMPLETION_INVENTORY_SHA256="$inventory_sha256" \
  "$python" -I -B -m graphvon.evidence_check require-completion \
  --input "$completion_input"
```

The check rereads the selected sources, policy and acceptance record. Missing,
changed, withdrawn or mismatched inputs hold completion. Exit 0 means this
required check passed. Any nonzero exit holds the dependent action. The caller
must honor that result before the effect and preserve the checked inputs.
Passing grants no authority and does not authenticate records, prove actual
coordinator independence, lock files or query live tracker state.

`completion` and `reconcile` remain optional read-only reports. A version 1
report can say `complete` for matching submitted lists while omitting the
original outcome or other obligations. Such a pass does not satisfy required
completion. The method mapping itself remains version 1. Its starter practices
remain proposals. The matching bundle's `docs/method/README.md` distinguishes
these formats and the project's responsibility for current independent inputs.

## Controls before action

Select each critical action against the project's own method and authority.
Graphvon 0.6.1 offers checks for native documentation patches, the supplied
Git `pre-commit` and `commit-msg` events, selected Git sends and integration.
Verify invocation and refusal in the intended client or Git path. Installing a definition does not activate it.

The integration command `python -I -B -m graphvon.git_docs integrate` is an
on-demand check. It can require version 2 completion when selected. It does not
perform a merge or configure hosting controls. The native caller must run it
before integration, honor a hold and preserve the checked index and parents.
A Git send check does not cover arbitrary messages or other publication tools.

Stop can request continuation after a message is already visible to the
transport. It cannot retract that message or replace the required check
before delivery. Where the host reports the actual session and turn, an
operator can use `GRAPHVON_COMPLETION_TARGET` to select one delivery turn.
Other valid turns can then pass without a continuation request. A quiet
Stop cannot establish acceptance. See **Required completion before
delivery** in the method guide for the inputs and limits.

<a id="changes-in-041"></a>

<a id="preflight-settings-introduced-in-041"></a>

## Configurable preflight timing

Graphvon 0.4.1 introduced `GRAPHVON_READ_BUDGET_SECONDS`. The default
remains 6 seconds. Select a positive, finite, representable budget.
One deadline covers the entire operation, including both complete source
observations and final assignment checks. Hold the action if the budget
is invalid, the deadline expires or a required check is unavailable.
Verify whether the caller actually blocked the change. Distinguish a
deadline from a failed read, stale assignment, malformed event or an
independent project refusal before changing a timeout.

Check each selected action's outer client timeout separately. The archive guide
shows a 30-second preflight budget with a 45-second outer timeout. The
supplied documentation `PreToolUse` handler also uses 45 seconds. It cannot
select the budget for an independently configured preflight command.
Review existing timing choices and check each handler’s actual invocation.

## Operation and recovery

Before approving `--coordinated`, check the actual worktrees, original
selection, client inventory and every shared consumer. Pause competing
writers and Git events through verification. Keep both installations,
dependency supplies, recovery records and project decisions. After a switch,
check the selected versions and run both Git events on the reviewed index
and message. Recheck client behavior, including a required refusal and a
valid retry. Repeat after return before resuming work.

During `--switch`, a `switch waiting` notice after 240 seconds means the
launcher still lacks a final response. Progress is unknown. Keep both
supplies and wait for the same process, or press Ctrl-C and wait for it
to exit. Do not start another switch while the first writer may be active.
A missing notice gives no assurance about progress.

After interruption, establish the last confirmed effect. Keep partial
preparations and receipts together. Resume the same request with the
original inputs, including direct installation details where applicable.
Complete a pending switch before returning. A matching filename or identical
bytes cannot establish ownership. Preserve unresolved files for their owner.
With a retained common Git pair, the local journal and the shared record
can show different stages of the same switch. Compare `graphvon/adoption`
in this checkout’s Git directory with `graphvon-shared/pair/state.json`
in the common Git directory. Preserve unfamiliar `.adopt-…` files in place
until their owner verifies their identity, use and destination. Confirm
both events’ membership and check the other worktrees. A successful check
in another worktree cannot confirm local recovery. Resolve discrepancies
before previewing the same direction with the original inputs.

[Maintenance](../guide/maintenance.md) covers recovery and withdrawal.

## Release qualification

Verify the installation where your team actually uses it. Check the index
of each selected worktree, including any later addition, and compare active
client registrations in existing and fresh sessions. Rehearse interruption
and offline return before an update. Check that changed requirements,
withdrawn authority and missed invocations each hold the affected action.
Keep recovery supplies, shared files still in use and third-party material
intact.

Leave the recipient the verified versions, observed decisions and effects,
limits, recovery inputs and remaining actions with owners and retry
conditions. Keep local paths and diagnostics private. If instructions and
actual behavior disagree, pause the affected step and report the version,
expected result and observation to the maintainer.
