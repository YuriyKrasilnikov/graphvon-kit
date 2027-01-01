# Maintain Graphvon 0.6.2a6 (Alpha)

<a id="maintain-graphvon-062a5-alpha"></a>

<a id="maintain-graphvon-062a4-alpha-candidate"></a>

<a id="maintain-graphvon-062a3"></a>

<a id="maintain-graphvon-062a2"></a>

<a id="maintain-graphvon-062a1"></a>

<a id="maintain-graphvon-061"></a>

<a id="maintain-graphvon-060"></a>

<a id="maintain-graphvon-052-preview"></a>

<a id="maintain-graphvon-051-preview"></a>

<a id="maintain-graphvon-050-preview"></a>

<a id="maintain-graphvon-041-preview"></a>

Read the [release notes](../releases/active-projects.md) for the preview
and its limits. Keep each installation's original record, archive, wheel,
guide and dependencies. Preserve the original 0.4.0 and 0.4.1 inputs
for recovery.

To inspect local installations together, [manage selected projects](../operate/manage.md). Each checkout decides which operations to permit. Review an interrupted change before starting another.

<a id="active-provider"></a>

## Find the active provider

Start in the working directory where the next action will run. A shell command, a project pin, a Git hook and a running client can each select a different installation.

1. Identify the original selection and release record. For a direct setup, keep the original Python interpreter, bundle and profile. For a managed installation, check the retained pin and the active choice.
2. Inspect the actual path and interpreter selected for each Git event. For a linked worktree, include the common hook owner. For a client event, check the definition that the running session loaded.
3. Compare the selected files with the verified supply and observe a real event. Record which handler ran, the action it permitted or refused and the effect on the recipient.

If a provider differs, [diagnose the missing or unexpected check](../operate/troubleshoot.md) before changing a selection. To [switch or return](../operate/switch.md), keep the working installation and its recovery inputs. After a lost reply, [resume from the last observed effect](../operate/interruption.md). For removal, [account for every consumer](../operate/withdraw.md).

Alpha 6 checks each command launcher on `PATH` separately. Within one
command inspection, launchers with the same absolute interpreter path
share one package check. The second snapshot repeats that check. Virtual
environments that share a base Python keep separate paths. After a
change, inspect the commands again and compare the interpreter and entry
point for each one.

## Try Alpha and return to stable

For [Alpha 6](../releases/alpha-0.6.2a6.md), verify the published prerelease record and all three files before proceeding. For [Alpha 5](../releases/alpha-0.6.2a5.md), [Alpha 4](../releases/alpha-0.6.2a4.md) or [Alpha 3](../releases/alpha-0.6.2a3.md), use the corresponding guide and files.

The stable release remains 0.6.1. This example starts with an existing
0.6.1 stable pin, a settled version 2 journal, one worktree, the supplied
local Git pair and an unchanged selection without a client registration
or a separate send hook. A fresh Alpha installation has no earlier
stable pin by default. Keep any independent handlers, project materials
and recovery records with their owners. Do not change a selection to
fit this example.

Use the [verified Alpha wheel and record](installation.md#try-graphvon-062a6)
after the preview is available. Retain `alpha_wheel`, `alpha_record` and
`alpha_supply` from that procedure. Use the same Linux base Python as
the stable installation for `python_executable`. Keep both releases'
trusted records, supplies, interpreters and the existing pin. Work
from the original Git root in Bash. Pause conflicting writers, Git
events and worktree changes. Use the Alpha launcher for both directions.
An older command may not recognize the new release. Use a fresh shell
for this example and keep the same shell for the return.

```bash
alpha=(uv tool run --offline --no-config --no-python-downloads
       --python "$python_executable" --from "$alpha_wheel")
UV_FIND_LINKS="$alpha_supply" UV_NO_INDEX=1 "${alpha[@]}" \
  graphvon-obtain --switch --preview 0.6.2a6 \
  --record "$alpha_record" --offline "$alpha_supply"
```

This previews the change. Compare `source`, `target`, `executors` and
`plan.effects` with the approved inputs. Check that `source.version` is
`0.6.1`, `target.version` is `0.6.2a6` and `target.preview` is `true`.
The `0.6.2` entry in `plan.migration_path` identifies the installation
state. The package version remains `0.6.2a6`. Stop on any incompatible
input or unexpected change.
After approval repeat the command with `--coordinated` and type `switch`
for the displayed plan. After `switched`, review the index and set
`message` to an approved message file's absolute path. Check the
selected interpreter and both decisions.

```bash
UV_FIND_LINKS="$alpha_supply" UV_NO_INDEX=1 "${alpha[@]}" \
  graphvon-obtain --check-git --preview 0.6.2a6 --message "$message"
```

After switching, run `"$alpha_python" -I -B -m graphvon.feedback status` using the absolute path of the verified 0.6.2a6 interpreter as `alpha_python`. See [the first observation](../work/feedback.md#observe). Review the selected checkout separately. Keep existing recovery files for each earlier edition.

To preview a return without a download, retain both installations and
use the same Alpha launcher. Only use this command for the original
stable pin. Omit the Alpha release record from the return request.

```bash
UV_FIND_LINKS="$alpha_supply" UV_NO_INDEX=1 "${alpha[@]}" \
  graphvon-obtain --switch --stable 0.6.1
```

Check the original stable identity and the proposed reverse effects.
Approve that return separately with `--coordinated` and `switch`. After
the return succeeds, check the original stable selection.

```bash
UV_FIND_LINKS="$alpha_supply" UV_NO_INDEX=1 "${alpha[@]}" \
  graphvon-obtain --check-git --stable 0.6.1 --message "$message"
```

In each direction verify the version, channel, active interpreter and
project decisions. Exercise both Git events with approved inputs, a
refusal and a corrected retry. A switch alone cannot prove that the
handlers ran.

After an interruption or a lost reply, wait for the writer to stop.
Keep both supplies, the preparation, pins, journal, `.versions` and
`.switch` receipt. Reconcile the observed selection and effects before
repeating the same request. Do not switch direction while an operation
is pending. Preserve an unconfirmed directory and consult its owner.
For storage without directory creation time, keep the trusted target
record available for a forward preparation from the original stable
installation.

## A managed Alpha 4 installation changed after a Git check

First [preserve the original state](../operate/interruption.md#managed-cache). With an independently verified Alpha 6 client, [review the replacement procedure](../operate/interruption.md#recover-pin) for a supported active Alpha 4 pin. Keep the original permissions, policies and journal. Replacing the installation at the same version and upgrading it later require separate decisions. Leave the older send hook idle until a verified provider with the fix can handle it.

## Return from an Alpha 6 trial to Alpha 5

For an intact Alpha 5 pin with just the supplied Git pair, follow the [Alpha 6 trial procedure](../releases/alpha-0.6.2a6.md#return). Use the verified Alpha 6 launcher in both directions. Confirm the exact package versions even when both releases use the `0.6.2` installation state. Review the original installation, policies and grants for feedback or review before returning.

To preview this return in the same Bash shell, keep the Alpha 6 `alpha` command array and `alpha_supply` from the [switch procedure](#try-alpha-and-return-to-stable). Use the original project root and retain both installations.

```bash
UV_FIND_LINKS="$alpha_supply" UV_NO_INDEX=1 "${alpha[@]}" \
  graphvon-obtain --switch --preview 0.6.2a5
```

Check that the target is the retained Alpha 5 installation. Review and approve the reverse effects separately with `--coordinated` and `switch`. Verify the selected interpreter, both Git events and the earlier records. If the project uses a send hook, a client or a shared executor, [review all providers](../operate/switch.md#full-upgrade) before changing the selection.

## Return from an Alpha 5 trial to Alpha 4

Start with the intact Alpha 4 pin, its original installation and its recovery records. If the project uses only the supplied Git pair, follow the [return procedure with the Alpha 5 interpreter](../releases/alpha-0.6.2a5.md#return). Confirm the selected providers and how each will operate after the return.

For an active Alpha 5 `pre-push` handler, [review the separate send hook route](../releases/alpha-0.6.2a5.md#return-with-a-separately-installed-send-hook) with its owner before switching. Keep the verified sender and policy in place only with that owner's approval. Stop if the plan would change an unapproved provider. A return can leave the pin on Alpha 4 and the sender on Alpha 5. Keep the pending role visible and check permitted and refused sends.

An [earlier launcher](../integrate/git.md#send) can change its own installation. Verify the installations again, confirm the older reader's access to retained feedback and check the linked notes and current permissions. If an input is missing or changed, preserve the histories and [inspect the interruption](../operate/interruption.md#managed-cache) before retrying.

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

## Recover a direct client switch to 0.6.2a1

Use this procedure only for an interrupted, unpinned switch from 0.6.0
or 0.6.1 to 0.6.2a1 in the original linked worktrees. It requires the
original Codex-only selection and no active Git hooks. All target files
must already be in place with their original publication evidence. Pause
writers and Git events. Keep both original environments, the profile,
settings and journal.

Follow **Recover a direct client switch to 0.6.2a1** in the 0.6.2a2
archive's `release/README.md`. Run `python -I -B -m graphvon.transition preview`
with a separately installed, verified 0.6.2a2 interpreter and its
`--recovery-bundle`. Keep `--to-python` and `--bundle` on 0.6.2a1.
Require a `ready` plan for `resume` with the original `previous_plan`,
the verified `recovery_client` and only `confirm` or `reuse` actions,
including `confirm` for Codex. Stop on any discrepancy. After approval,
use `resume` with the fresh plan ID and `--coordinated`. Do not repeat
`apply` or change the target. Verify with the original 0.6.2a1
installation and check the actual client registration.

## Stable 0.6.1

For first use of the stable release, follow the
[0.6.1 installation guide](installation.md#start-061-without-a-source-checkout).

For a first installation, check `v0.6.1` in `YuriyKrasilnikov/graphvon-kit`. Require `graphvon-0.6.1.tar`, `graphvon-0.6.1.tar.sha256` and `graphvon-0.6.1-py3-none-any.whl`. Check the archive before extraction. Verify the full manifest revision and both wheel digests against **Verified inputs**, then compare the downloaded wheel byte for byte with the one in the tar. Stop on any mismatch. The [short starter](installation.md#short-source-free-starter) uses the exact `--stable 0.6.1 --starter` target.

## Ordered migrations to 0.6.1

Start from a settled version 2 installation with the supplied Git pair.
Use the verified 0.6.1 launcher for a move to 0.6.1 and for the return.
Supported origins for this path are stable 0.6.0 and previews 0.5.2,
0.5.1, 0.5.0, 0.4.1, 0.4.0 and 0.3.0. Keep the original bundle, release
record, interpreter, journal, notices and complete project selection.
Check the archive, manifest and wheel against the release record.

From the original Git root, pause writers, dependent clients, Git events
and changes to worktree membership. Keep separate environments with the
same Linux base Python. Use absolute paths. Set `record` to the verified
0.6.1 REST record and `supply` to the directory containing the matching
tar, checksum and compatible dependency wheels. In Bash start with
`original=()` and `consumers=()`.

- For a pin, keep `original` empty. For an unpinned direct installation
  set `original=(--from-record "$previous_record" --from-bundle "$prior_bundle" --from-python "$prior_python" --profile "$profile")`
  using the original trusted record, unpacked kit, isolated `bin/python`
  and exact selection.
- For an existing client add `consumers+=(--codex-settings "$codex_settings")`
  with the reviewed settings inventory.
- For an existing shared pair add `consumers+=(--shared-python "$shared_python" --shared-bundle "$shared_bundle")`
  with the independent executor and its own verified kit. Keep all
  participants available and repeat the consumer options on return.

```bash
graphvon-obtain --switch --stable 0.6.1 "${original[@]}" "${consumers[@]}" \
  --record "$record" --offline "$supply"
```

Check both endpoints, `executors`, `plan.migration_path`, `plan.effects`
and any `plan.shared_pair`. From 0.5.0 the 0.6.1 client checks the
0.5.1, 0.5.2 and 0.6.0 state boundaries in order without obtaining
or running those releases. Only the target needs a new installation.
A missing step, changed reader or unexplained effect needs review before
activation. With approval repeat the preview command with `--coordinated`
and confirm `switch`. For an interrupted attempt preserve both supplies,
the preparation, journals, pins, `.versions` and `.switch` receipt. Verify
the surviving state before resuming in the same direction.

After `switched`, keep the 0.6.1 launcher and preview the retained
selection offline. For an original stable 0.6.0 installation use
`graphvon-obtain --switch --stable 0.6.0 "${consumers[@]}"`.
For a preview origin use the exact selector, such as `--preview 0.5.0`.
Review the reverse plan separately. Once a pin exists clear `original=()`
for the next forward switch. Verify the active interpreter, retained
project choices, automatic Git and client events and neighboring worktrees.
Include a permitted case, a refusal and a corrected retry. Repeating the
active request should report `current` without new writes. A returned
0.3.0 client may still depend on the newer installation.

### Extend and qualify the installation contracts

For maintainers of the updater, record the previous stable supply and one
adjacent transition to the next supported state. Keep the verified earlier
steps. State the conditions at each boundary, what changes and how to
return. A new release can accept an unchanged state when its readers and
the actual selection remain compatible. Check both installations against
their own manifests. The destination must be able to save and read the
converted bindings before a change is approved.

Compare a direct upgrade over skipped versions with a separate sequence of
the individual steps from the same state. Confirm the intended outcome at
the recipient as well as the final selection. Include a changed binding
that must survive conversion, a missing step and an incompatible reader.
Exercise interruption and return with both direct and pinned inputs.
Compare new transitions, checks repeated, packages requested and programs
started. Keep earlier recovery inputs until their last consumer is settled.

## Operate and return from 0.6.1

Choose [an ordered switch](#ordered-migrations-to-061) to move the
recorded project selection. A separate user command, common executor or
client can remain on its earlier version. For those checks use
[the project upgrade](#upgrade-all-selected-project-providers).
For a retained 0.6.0 target, follow [the 0.6.0 procedure](#operate-and-return-from-060).

### Upgrade all selected project providers

Use `graphvon-obtain --full-upgrade` with the verified 0.6.1 entry.
Read **Upgrade the selected project** in the archive's `release/README.md`
for role names, examples and shared participants. Start from the original
checkout. For a settled pin with the supplied Git pair and no shared
executor, use the target inputs above. Set `requirements` to a private
version 1 JSON file with the independently selected roles and examples.
Set `codex_settings` to the reviewed inventory covering all applicable
client scopes, including an empty selection. Store both outside the project.

```bash
upgrade=(--full-upgrade --stable 0.6.1 --record "$record" --offline "$supply"
         --requirements "$requirements" --codex-settings "$codex_settings")
graphvon-obtain "${upgrade[@]}"
```

For a direct or shared installation add the applicable inputs before
previewing. Reconcile missing roles, configured slots and unconfirmed
owners before a change. Preserve the original choice even if the example
uses more handlers. Keep local adaptations with their owners. Confirm
each approved alternative against the actual binding and observed behavior.

For a project-owned method alone, see **A project-owned method without
a generated profile** in the 0.6.1 archive guide. Confirm the original
selection first. Verify successful method use in both processes. A
refusal in each process and a working launcher cannot establish that
a valid case succeeded.

For a group transfer review the current `--shared-python` and its verified
`--shared-bundle`, the durable `--target-shared-python` and any unpinned
neighbors supplied through `--direct-participant`. Review `pre-push` and
its policy separately. Only after approval and pausing all affected
consumers repeat the reviewed request with `--coordinated` and the
applicable `--shared-owner`, `--push-owner` or `--tool-owner` options.
Use a separate launcher for a global replacement. Confirm `upgrade` for
the displayed plan and `tool` for any approved uv replacement.

On the settled selection, check the actual loaded roles in an existing
process and a fresh one. Verify each required handler's decision and effect
on the same action. Include a missed call, a refusal before effect, a
permitted retry and any required startup or Stop behavior. A matching
command name or a successful manual test leaves automatic behavior open.
A version 2 report can match examples from separate attempts. In each
process independently match the actual handler calls and decisions to
the same attempt and its effect at the recipient. Keep joint verification
open if that match is missing.
For the pinned example repeat the request with version 2 observations for
the current upgrade `binding`.

```bash
graphvon-obtain "${upgrade[@]}" --observations "$observations"
```

Check the final `complete` value and review `roles`, `pending`, `held`,
`coverage_gaps` and `exceptions`. A preview may exit successfully without
an upgrade. A completed report covers the supplied examples. Investigate
any missing role or discrepancy at the affected caller before resuming.
After a lost reply check for an active writer and inspect the project,
memberships, registrations and send policy. Preserve journals, the
`.upgrade` receipt if present and both supplies. Reconcile the actual
effects before retrying with the same inputs. Finish outstanding transfers
before returning and verify each affected provider again.

<a id="operate-and-return-from-the-041-preview"></a>

<a id="operate-and-return-from-the-050-preview"></a>

<a id="operate-and-return-from-the-052-preview"></a>

<a id="operate-and-return-from-the-051-preview"></a>

## Operate and return from 0.6.0

This section keeps the 0.6.0 target and its matching entry. For 0.6.1
follow [Ordered migrations to 0.6.1](#ordered-migrations-to-061),
including when the project starts on 0.5.0.

For the published 0.5.2 or 0.5.1 preview, choose [the entry procedure](#switch-from-a-051-or-052-preview) for a pin or to bring a manual Git selection under the entry's management. To keep two direct installations independent of that entry, use [the version 2 journal procedure](#switch-versions-or-return-to-a-previous-selection). The original 0.2.0 routes below apply only to that release.

Recover the actual installation handoff before changing anything: entry version, project-selected release, proposed target, archive and wheel identities, original profile, method decisions, dependencies, bindings and unresolved observations. Inspect the current files and surviving journal. A missing pin, matching bytes or an empty directory alone does not establish ownership. Preserve project edits, independently owned checks and every unsettled recovery input.

For the [source-free route](installation.md#short-source-free-starter), retain the trusted launcher wheel and target record independently. Repeat the original exact target and selection: `--starter` includes Git checks, skills and templates, `--git` is minimal, and `--profile` uses project-owned choices. Codex activation remains a separate reviewed action. `--global-tool` changes the user-level command through uv; it is separate from project setup and leaves project pins independently selected. A clean repeat must not be treated as evidence that every global replacement or shared transition is qualified.

For repeated offline changes of the user command, follow **Select a new shared pair or user command** in the 0.6.0 archive guide. Its optional `--tool-wheel` selects the retained target wheel for uv. Keep the separate launcher and both supplies available.

Identify the launcher (`entry`), the checkout's active release and its requested target separately. Use the installed 0.6.0 transition client for the move from either 0.5.1 or 0.5.2 to 0.6.0 and for the return. A shared interpreter can supply Git checks at a different version. A client may still have loaded an older definition. Verify each one before resuming work.

| Stage | Required observation before continuing |
| --- | --- |
| Preview an update | Exact source and destination records, selected method and profile, owners, current worktrees and clients, and retained return inputs agree with the approved plan. |
| Apply or resume | Writers and dependent events are settled under the selected procedure. Reread surviving state and use the same intended target; reconcile uncertain effects before a retry. |
| Verify | Actual selected handlers run on the correct worktree index and client. Required refusals occur before effect and valid retries succeed. `switched` or `prepared` alone leaves this open. |
| Return | Use the qualified newer executor with the retained previous record, bundle and dependencies. Finish a pending transition first. Verify both Git events and every affected client after return. |
| Clean up | No late, active or independent consumer needs the material, and recovery no longer needs it. Release only positively owned, unchanged temporary material; retain unknown contents and inputs needed for restoration. |

Keep old and new environments available until the checks and owners settle each consumer. The existing `--switch`, `--check-git`, `--withdraw` and `--rebind` examples remain below; their stated prerequisites still apply. For offline return retain the trusted previous record and complete local supply, rather than depending on a future release lookup. If `--switch` reports `switch waiting`, wait for the same process or interrupt it with Ctrl-C. Before retrying, confirm the writer has stopped and check for an already published result. Preview the same version and channel with the original inputs and review the remaining effects. Do not repair a binding by changing recorded digests or disabling a required check.

Repeat the relevant failure independently at update, interruption, return and cleanup: a changed requirement, withdrawn authority and a missed invocation must each leave the dependent action or completion unresolved. A report from before a transition cannot establish that the new binding ran. Account for every branch and worktree separately; a live project is not disposable cleanup material.

For projects using the [priority check](installation.md#check-the-plan-before-review), retain the owner's order, decision revisions and observations on their original basis. On resumption and before accepting a change or return, run `graphvon-evidence coordinate` with current inputs through the selected caller. Recheck any change of recipient or reviewer. When the owner withdraws a lesson, reconcile the accepted rules on the new revision, repeat the failing and valid cases and confirm the result with affected users. A missing mandatory run holds the dependent decision. Keep the original inputs when carrying active version 1 attempts into version 2. A reset, a new priority or a predicted finish cannot free an occupied worker.

Before reporting completion and on resumption, the coordinator compares the original outcome and recipient with current obligations recovered independently of the handoff. Check every criterion, actual tracker state and remaining resources, including already closed Issues. Record technical conclusions even while explicitly requested personal acceptance is pending. The companion method guide distinguishes optional `graphvon-evidence completion` reports from required delivery checks; a version 1 report's success cannot replace required version 2 completion.

Before the actual delivery effect, set `completion_input` to the absolute path of the version 2 submission. Supply the independent inventory path and approved digest in `GRAPHVON_COMPLETION_INVENTORY` and `GRAPHVON_COMPLETION_INVENTORY_SHA256`. Run `graphvon-evidence require-completion --input "$completion_input"` with those environment variables. Any nonzero exit holds that action. Keep requirement sources, policy and coordinator acceptance current through transitions, then rerun the check against the intended project. A prior pass does not survive changed inputs automatically. Verify the caller honors the result. Stop may request continuation after the first message is already visible and cannot retract it. Qualify each actual connection with the matching release.

In an earlier disposable native-client trial, the installed Stop handler requested one continuation and then stopped after a second incomplete response. The first message reached the transport and the task remained unaccepted. This observation does not qualify every client or replace the explicit check before delivery.

<a id="switch-from-the-051-preview"></a>

### Switch from a 0.5.1 or 0.5.2 preview

The example starts from 0.5.2. If the project uses 0.5.1, use its own inputs throughout and select `--preview 0.5.1` on return and when checking Git. Neither preview requires a move to the other before switching to 0.6.0.

Use the verified 0.6.0 `graphvon-obtain` in the original Git root. Set `previous_record` and `previous_supply` to the original preview’s trusted REST record and local supply, `record` and `supply` to their 0.6.0 counterparts. Each supply directory holds the installation tar, checksum and approved dependency wheels. Use absolute paths and distinct isolated environments with the same Linux base Python. Keep both environments available. Pause competing writers, events and worktree changes through verification.

Require a settled version 2 adoption journal, the supplied Git pair and the complete original selection. Verify the original preview’s published archive, full manifest, wheel, installation and project bindings. Each preview has a distinct archive digest and manifest digest. Stop if either differs from the published inputs for that version. Keep project roles, source revisions, method decisions, notices and local edits. Resolve missing items or incompatible readers before switching.

**With a pin**, check the target and review the change from preview to stable. This comparison checks metadata only.

```bash
graphvon-obtain --check-update --stable 0.6.0 --record "$record" --offline "$supply"
```

**With or without a pin**, begin with empty Bash arrays. Add the indicated options only for the applicable cases.

```bash
original=()
consumers=()
```

- **Manual selection without a pin.** Set `prior_bundle` to the original unpacked kit, `prior_python` to its absolute `bin/python` and `profile` to its original selection. Set `original=(--from-bundle "$prior_bundle" --from-python "$prior_python" --from-record "$previous_record" --profile "$profile")`. The entry records a reference. Ownership of the original installation stays with its owner.
- **Active client.** Add `consumers+=(--codex-settings "$codex_settings")` for the reviewed inventory. Check independent and equivalent registrations in every active scope.
- **Existing common Git pair.** Add `consumers+=(--shared-python "$shared_python" --shared-bundle "$shared_bundle")` for the verified interpreter and unpacked release that actually supply the pair. The interpreter must remain outside both local installations and all worktrees. Verify both hooks, the common record, membership, selected neighbors' profiles and methods and the ability of unselected worktrees to report inactivity. A third release needs its own kit. Use these options in both directions. Initial setup and replacement require separate [shared owner decisions](#linked-worktrees-and-the-supplied-git-pair).

Preview the exact stable target.

```bash
graphvon-obtain --switch --stable 0.6.0 "${original[@]}" "${consumers[@]}" \
  --record "$record" --offline "$supply"
```

Review each `preparation` directory, owner and lifetime. Check `source`, `target`, `executors`, `plan.effects` and any `plan.shared_pair` against the approved installations, worktrees and owners. A preview can create private files. With approval, repeat the same command with `--coordinated` and type `switch` after reviewing the fresh plan. On interruption retain the complete preparation, both pins where present, adoption journal, `.versions` and `.switch` receipt. Inspect the actual effects, then repeat the same request and inputs. Resolve unknown or replaced files with the owner before retrying.

**Switching with an existing common Git pair.** To update this checkout’s membership, the switch stages a file in `graphvon/adoption` under its Git directory and renames it to `graphvon-shared/pair/state.json` under the common Git directory. The current user must own both private directories and have write and search access to them. Verify that they are distinct, on the same filesystem and support the rename and directory sync in both locations.

Before the rename, a local `.adopt-…` file can block a fresh preview while the common record still shows the old membership. Preserve uncertain files in place. Have the owner establish the exact file’s identity, use and publication state before setting aside an unpublished file. After the rename, the common record can already show the new membership while the local journal still shows a pending switch. Compare both events’ entries with the original and approved selections. Check the shared handlers and other members for unexpected changes. Resolve discrepancies before previewing the same direction again. Verify both events in every affected worktree after recovery. A neighbor’s success alone cannot establish local completion.

After `switched`, review the staged inputs and set `message` to an approved absolute message path. Check the selected Git interpreter and both decisions.

```bash
graphvon-obtain --check-git --stable 0.6.0 --message "$message"
```

To return offline after the switch settles, keep the 0.6.0 command and any `consumers` options. The entry now has a pin in either case. Preview the original release.

```bash
graphvon-obtain --switch --preview 0.5.2 "${consumers[@]}" \
  --record "$previous_record" --offline "$previous_supply"
```

Repeat with `--coordinated` and confirm the approved return. Run `graphvon-obtain --check-git --preview 0.5.2 --message "$message"`. After each direction, verify automatic Git and client events, selected and inactive neighbors, retained project decisions and recovery inputs. Explicit invocation alone leaves automatic dispatch unconfirmed. For another forward switch after return, clear `original=()` because the pin now exists. Keep the applicable `consumers` options, preview the same stable target again and verify the new plan before approval.

<a id="update-a-project-to-050"></a>

<a id="update-a-project-to-052"></a>

<a id="update-a-project-to-051"></a>

**Earlier releases targeting 0.6.0.** For 0.5.0, switch to the published 0.5.1 preview first. Use the verified 0.6.0 `graphvon-obtain --switch` entry with PyYAML for that step in both directions. It verifies both original supplies. The original 0.5.1 transition client still requires matching reader modes. Keep an independent shared provider’s original bundle and supply `--shared-python` and `--shared-bundle` on repeat as well. Check and settle each step before the next and reverse the same sequence for return. The in-place recovery below applies only to direct 0.4.0 and 0.4.1 installations.

The 0.3.0 and 0.4.x kits cannot read project-defined skill or template roles or a partial Git event selection. Keep a compatible profile in both directions. For 0.2.0 use the original kit and recovery instructions.

<a id="review-a-direct-040-installation-in-place"></a>

<a id="review-a-direct-040-or-041-installation-in-place"></a>

### Recover the original 0.4.0 installation in place

Use this single-checkout `--recover` procedure on the original path for a settled direct installation with a version 2 journal and the supplied local Git pair. For an eligible shared installation see [group recovery](#recover-a-shared-git-pair-after-a-remount). For a pending operation preserve the surviving state and reconcile it with its owners. The same procedure applies to a verified direct 0.4.1 installation.
Use its original bundle, interpreter, selection and journal throughout recovery.
The example below uses the 0.4.0 inputs for a 0.4.0 installation.

Run the verified 0.6.1 entry from the original Git root at the same path. Set `prior_bundle` and `prior_python` to the original verified 0.4.0 bundle and interpreter, and `profile` to its original selection. Keep the original archive, manifest, journal and project decisions. Preview without writing:

```bash
graphvon-obtain --recover \
  --from-bundle "$prior_bundle" --from-python "$prior_python" \
  --profile "$profile"
```

Add `--codex-settings "$codex_settings"` when that selection requires the inventory, using the same input on acceptance. Review the returned `plan_id` and exact affected set with the checkout owner. Matching contents after a storage change cannot prove instance continuity. Independently check the current instances and obtain the owner's decision to accept them as new; changed contents, modes, extra links, plan inputs or partial operations require reconciliation. Do not move the checkout or substitute the 0.6.1 bundle for the original inputs.

Pause competing writers and dependent events, set `plan_id` to the exact approved preview, then make the separate acceptance request:

```bash
graphvon-obtain --recover \
  --from-bundle "$prior_bundle" --from-python "$prior_python" \
  --profile "$profile" --accept-current "$plan_id" --coordinated
```

Acceptance preserves earlier journal evidence and preparation information on the same path. It leaves event execution and client trust unobserved. After a lost response, inspect the surviving journal and acceptance evidence and preview again before retrying. Preserve completed evidence on an unchanged repeat. Verify both Git events and any selected client after recovery.

To select 0.6.1 after recovery use [the ordered switch](#ordered-migrations-to-061).
For the following historical switch, select the verified 0.6.0 launcher
and its corresponding target files.

A settled direct 0.4.0 or 0.4.1 installation without a pin can preview a 0.6.0 target. Confirm the published installation archive and manifest, original interpreter, unchanged full selection and supplied Git pair against the settled version 2 adoption journal and trusted record. Keep `previous_record` as the original release record. Set `record` and `supply` to the verified 0.6.0 target record and local supply.

```bash
graphvon-obtain --switch --stable 0.6.0 \
  --from-bundle "$prior_bundle" --from-python "$prior_python" \
  --from-record "$previous_record" --profile "$profile" \
  --record "$record" --offline "$supply"
```

Include the same applicable client inventory and any retained shared executor inputs as described [above](#switch-from-a-051-or-052-preview). Review both release identities, original archive and full manifest before repeating with `--coordinated` and approving `switch`. Keep both supplies for offline return and another forward switch; recheck selected events after each direction. Recovery itself takes no release choice and leaves the selected release unchanged. The original 0.3.0 and 0.2.0 procedures remain separate below.

### Recover a shared Git pair after a remount

For an original direct 0.4.0 or 0.4.1 group with a changed Git volume
device number, use the verified 0.6.1 entry. Keep all worktrees available
at the same paths. This procedure requires one verified original release,
a separate shared executor, both supplied default Git handlers and
settled profiles with `"codex": false`. Keep all evidence, including each
original selection and journal.

Follow **Recover a shared Git pair after a remount** in the 0.6.1 archive.
Use `--recover` with the original `--from-bundle`, the shared interpreter
as `--from-python`, the prior decimal `--old-device` from the storage
owner and one `--shared-profile ROOT SELECTION` per selected worktree.
Review all affected owners, both hooks, each proposed file, retained
project skills and every inactive neighbor. When the prior identity or
membership is uncertain, stop and preserve the installation.

For an approved group, pause all writers and dependent events before
repeating the request with `--accept-current "$plan_id" --coordinated --shared-owner`.
This accepts the reviewed instances as new. If interrupted, preserve and
inspect the acceptance evidence and local and common journals before
retrying the same approved request. On completion verify both Git events
for every participant and inactivity in the others. Check the send
policy separately. The selected version remains unchanged.

<a id="changes-in-041"></a>

<a id="preflight-settings-introduced-in-041"></a>

### Maintain selected timeouts

Graphvon 0.4.1 introduced a configurable preflight budget. Existing registrations keep their commands and limits until their owners change them.

`GRAPHVON_READ_BUDGET_SECONDS` defaults to 6 seconds and accepts a positive, finite, representable budget for the complete preflight operation, including both complete source observations and final assignment checks. Invalid values, expired deadlines or unavailable required checks hold the action. A 30-second budget needs a separately reviewed outer client timeout, such as 45 seconds. The archive guide provides that command entry. The supplied documentation `PreToolUse` handler also uses 45 seconds; it does not set the separate preflight budget. Preserve reviewed project timing choices and inspect each action's effective registration in a fresh client. A changed definition alone establishes no live activation. On a deadline, measure the complete handler and outer timeout. For a read failure restore access in the hook environment. For a stale assignment ask the coordinator to reassess it. Resolve invalid native events and separate project check failures with their respective owners.

## Original 0.2.0 installation identity

Use the [Graphvon 0.2.0 installation preview](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v0.2.0) to identify the original installation tar, SHA-256 values, source revision and archive guide. A source snapshot or development build with the same version cannot substitute for the checked bundle. See the [release notes](../releases/first-release.md) for support limits. Keep local records, paths and diagnostics private.

## Reopen the same setup

In a fresh Bash shell, recover the absolute paths `project`, `venv`, `bundle`, `profile` and `codex_settings` from the [original 0.2.0 manual installation](installation.md#original-020-manual-installation). Use the original unpacked bundle and selected environment. The `--profile` input is the project's selection JSON. The private `--codex-settings` input inventories the active scopes and reviewed definitions. Check these against the current client and its Codex home. For a selection without Codex, omit that option if no inventory was used.

```bash
cd "$project" || exit 1
git rev-parse --git-path graphvon/adoption/profile.json
git rev-parse --git-path graphvon/adoption/state.json
"$venv/bin/python" -I -B -m graphvon.adopt verify --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings"
```

The first path locates the technical profile generated for Git checks. With `"handlers":{}` and `"codex":false` it may be absent. The second locates the private recovery record. Keep both separate from the input selection. Inspect `gaps`, `setup`, `unmapped` and `execution`. An `incomplete` result exits with 1. An `unavailable` result exits with 2 and gives a reason on standard error. Resolve that cause before relying on the setup.

Resume from the project’s task, decisions and open checks without reinstalling. Recheck the governing sources, selected skills and effective controls. A read-only `plan` or a `prepared` result from `verify` leaves hook execution unconfirmed.

Before changing anything, coordinate with other editors to prevent overlapping writes. Check Linux support for `O_TMPFILE` and `linkat` through `/proc/self/fd` on both the project and Git directory filesystems. If support is missing, continue read-only inspection and defer setup changes. A successful preview does not exercise file creation.

<a id="reuse-a-release-selected-with-the-development-entry"></a>

## Reuse a release selected with graphvon-obtain

For a checkout set up with `graphvon.obtain`, return to the same Git root. If the verified pair blocked only because required files were missing from the index, review and stage just the approved paths. Run `git hook run pre-commit` directly. Check the exit status and the selected handler's decision. A warning needs review. An inactive or silent handler leaves the check unconfirmed even on exit zero.

To recheck the installation and both bindings from a fresh shell, use the verified installed 0.6.1 entry and trusted launcher environment from [installation](installation.md). For the retained minimal 0.3.0 `--git` example, repeat

```bash
graphvon-obtain --preview 0.3.0 --git --apply
```

For a previous 0.2.0 selection keep `--preview 0.2.0` and the original profile. Always repeat the original channel and version. Omit the supply and record for a local repeat. The entry checks the retained installation before starting it, reports the interpreter, loaded module and release, verifies the bindings and runs `pre-commit`. A healthy repeat needs no uv cache, release request, installation, registration or approval prompt. A check can still refuse staged work. Investigate unexpected prompts or changed paths before approving any further action.

Keep the private checkout directory reported during setup, including `pin.json`, `bundle`, `selection.json` and `venv`. The directory under `~/.local/share/graphvon/releases` belongs to the exact checkout and Git directory. Its environment supplies both hooks. Keep the base interpreter and original release evidence. Local consistency checks assume trusted private storage and coordinated writers.

The entry checks directory identities as well as paths. A new repository at the former path of a moved checkout gets its own installation. The original environment stays in place. Moving a checkout can invalidate absolute paths in its profile. Restore the original checkout and Git directory at their recorded locations or reconcile the move with the owners before relying on those hooks.

Cancelling a first preview removes the unchanged preparation. If the private directory disappears, changes or is replaced during review, preserve the surviving names and contents. A matching copy alone cannot prove ownership. An interrupted apply can leave active hooks. Keep the environment, journal and current files until the outcome is known. A missing pin, changed installation or incomplete adoption needs the owner's recovery procedure. Repeating `--apply` cannot take over these bindings.

For manual recovery of a verified installed supply, use its retained `venv` as the selected environment, `bundle` as the original release inputs and `selection.json` as the profile. Do not execute an unconfirmed preparation's environment; follow the recovery procedure below. Omit the Codex option for this Git-only integration. Follow the selected release's recovery guide. A different pin or profile requires a separately reviewed transition. Check every consumer before withdrawing the original pair or retiring its environment.

### Resume an entry switch or return

This retained example uses an original published 0.3.0 pin and the verified newer `graphvon-obtain` in one worktree. Keep the project selection, both supplied private handlers, compatible materials and the same base Python. A manual installation, shared pair or active client needs the coordinated profile, executor and inventory inputs described above, with the group's own checks. Preserve foreign or configured hooks for their owners. Installing a global command leaves project pins unchanged.

Set `target` and `record` to the exact requested stable version and trusted record; use `--preview VERSION` for a preview. Keep other writers and Git events paused through confirmation. After interruption, follow the recovery checks above. Preview without `--coordinated` first, then repeat the approved request:

```bash
graphvon-obtain --switch --stable "$target" --record "$record" --coordinated
```

Keep both pinned supplies, the adoption journal, `.versions/choice.json` and the checkout's `.switch` receipt. The receipt and choice identify successive publications; a stale or missing one needs reconciliation, even after return to the initial release. A conflicting target cannot replace a pending choice. Review the fresh plan before approving `switch`. The newer interpreter handles forward, resumed and reverse operations without asking the original interpreter to read an unfinished release transition.

Before the first receipt, the existing preparation record binds directory creation identity. Storage needs directory birth identity and user extended attributes. Retry checks an unsealed bundle's full contents against the trusted archive. A successfully completed installation records its verified seal before returning, so an interruption immediately afterwards can resume automatically. Every reuse checks that seal again. A handled dependency failure removes its unused preparation only when the surviving contents are proven unchanged.

A rejected release, including a conflicting wheel checksum, also releases precisely the unchanged unused preparation. The prior pin remains usable. Pin records are fully written and checked before their final names appear. After an interrupted anonymous staging write, retry the approved target without moving the completed installation. A published pin is verified and reused. On storage using named staging, an abrupt stop can leave a staging remnant for owner reconciliation. Preserve unknown partial pins and staging names; they are never overwritten or adopted by name.

Partial, additional or changed nested files are preserved on retry, error and cancellation. If an environment has no completion evidence, do not execute or delete it. After checking consumers, its owner can preserve the affected `venv` or `bundle` outside the preparation, then repeat with the trusted archive and dependency supply. Keep the outer preparation directory and its evidence in place. Unknown directories without creation evidence need owner reconciliation. For a first setup without any pin or switch record, preserve the entire unconfirmed directory before an authorized fresh setup. Do not manufacture a seal from unknown contents or infer ownership from filenames.

After `switched`, a fresh shell should still verify actual execution. Set `message` to an approved message file and review the index, then run:

```bash
graphvon-obtain --check-git --stable "$target" --message "$message"
```

This local check keeps the selection, runs only the supplied pair and stages or commits nothing. `observed` means both fresh decisions matched the requested expectations, `passed` by default. Try deliberate violations in a disposable copy. With the default subject rule and no document rules, keep a valid index and use a readable message with no subject. Expect `--expect-pre-commit passed --expect-commit-msg blocked`. Expect both decisions to be `blocked` only if a readable staged document also violates a selected blocking rule. Use `warning` for warning rules. A missing subject or required heading in readable input remains a rule outcome. Unreadable messages or selected staged documents leave events unconfirmed even under warning rules. An expected rule rejection is not a failed update. An unexpected decision exits 1 without rollback. A missing or inactive handler, setup or execution error, changed binding or interrupted observation leaves events unconfirmed and exits 2. Correct the cause and repeat both events, including valid and corrected examples.

After a settled switch, request return with the original trusted record and repeat the event check:

```bash
graphvon-obtain --switch --preview 0.3.0 --record "$previous_record" --coordinated
graphvon-obtain --check-git --preview 0.3.0 --message "$message"
```

Both retained installations stay available for another forward switch and need no new download. Compare the global `entry`, receiving `project`, active `release` and `python` separately. Withdrawal concerns only the selected installation; keep every other consumer's recovery inputs.

### Check for a release change on request

From the exact Git root, use the verified 0.6.1 command from [installation](installation.md). Keep other writers paused. The entry checks the private installation, selection, recovery journal and Git pair before looking up the target and checks them again before reporting a comparison.

```bash
graphvon-obtain --check-update --stable
```

Choose `--stable VERSION` or `--preview VERSION` for an exact tag. Adding `--record "$record"` confines the comparison to that independently trusted release, even with bare `--stable`. A single record cannot establish the highest published version. With `--offline "$supply"`, the record is required and the supply directory is unused. Ordinary repeats never look for updates.

Read the version, `preview` flag, source revision, archive SHA-256 and wheel SHA-256 on both sides. The report gives the target's `direction` relative to the pin and flags a `channel_change` separately.

| Result | Next step |
| --- | --- |
| `current` | The full identities match for this request. Keep the pin and verify active checks separately. |
| `newer` or `older` | Review the version direction with the project owner. Keep working checks and local choices through any separately approved transition. |
| `channel change` | Review the proposed change between stable and preview even if the target version is higher. |
| `identity conflict` | One version has different channel, revision or digest evidence. Preserve both records and reconcile them with the release owner. |
| `no stable release` | The listing contained no published stable version. Wait or request an exact preview explicitly. |
| `unavailable` | Inspect the reported input. Resolve an unreadable or ambiguous release source before retrying. If an input changed, compare again after the writers have stopped. |

Successful comparisons exit 0. An empty stable channel exits 1. A conflict or unavailable comparison exits 2. Read diagnostics on standard error. No result verifies the target downloads, compatibility, hook execution or permission to switch.

If the checkout has no pin, check the Git root and inspect any earlier adoption with its original environment. For a missing or changed installation, profile, handler or journal, preserve the remaining files and follow the recorded release's recovery procedure. For interrupted retirement, inspect `--withdraw` below. Comparison never initializes, repairs or retires an installation.

### Withdraw the entry's selection

The published 0.2.0 client omits the removal order and file identities needed by `--withdraw` and `--rebind`. Keep the pin and private installation. Use its own `venv/bin/python -I -B -m graphvon.adopt` with that directory's `bundle` and `selection.json`. Follow “Use the original 0.2.0 client” in the 0.6.1 archive's `release/README.md` for coordinated manual removal or restoration. Preserve required checks and verify the result before resuming work.

For the published 0.3.0 starter, inspect the effects from the original Git root using the verified 0.6.1 launcher outside the selected installation. Keep the original version choice and profile.

```bash
graphvon-obtain --preview 0.3.0 --git --withdraw
```

Review the owner, byte counts, interpreter, consumers and full removal order. Check each file's proposed effect. Untracked supplied files can be deleted. For a handoff, check the index and any copy in `HEAD` and look for `hand off to project`. Keep the notice with retained material. Resolve any remaining requirement for the Git checks with its owner first.

The entry locks the private directory against competing entry uses. Direct Git hooks, other tools and older launchers can still use the interpreter. Account for inherited hooks and other projects. If the operator cannot stop all other users and writers and keep them stopped through completion, retain the setup. With approval and exclusive use, repeat the preview command with `--coordinated`. Review the fresh plan before typing `withdraw`.

Check for `retired`, the retained notice and project files, and the absence of the selected hooks, profile, journal and private directory. A new setup uses the [installation procedure](installation.md) with a new preview and approval. Repeat both event checks before relying on the pair.

- **Interrupted withdrawal.** Preserve surviving files and directory attributes. Resolve any active or incomplete adoption with the recorded release first. Review `--withdraw` again even if the directory looks empty. After `retirement.json` is released, a private directory attribute can still identify the last interrupted step. Only after checking the remaining inventory and renewing exclusive use, add `--coordinated` and type `finish`. If storage lacks user extended attributes or ownership is uncertain, retain the installation and consult its owner.
- **Earlier manual removal.** Confirm the recorded release completed full removal and the required notice remains. Check the original release record, selection, free slots and absence of other consumers. For an intact supply, review reuse with the command below. Under the same owner approval and coordination conditions, repeat with `--coordinated` and type `rebind` to apply the new plan and run the staged check. Keep other users paused through verification. Missing records alone establish no permission.

```bash
graphvon-obtain --preview 0.3.0 --git --rebind --record "$record"
```

**Local 0.6.1 only.** For the first `--stable 0.6.1 --git` setup in a single checkout with its own supplied hooks, follow **Interrupted withdrawal of a local 0.6.1 installation** in the archive guide. After a lost reply, confirm the writer stopped and preserve all remaining files and attributes. For this selection, a `--withdraw` preview reporting `confirmed local withdrawal` can lead to approved cleanup with `finish`. If confirmation is missing or disputed, keep the remaining installation for its owner. Missing hooks or a missing directory alone cannot confirm retirement.

## Recover a missing check

If a commit succeeds despite a missing template, first find out **which handler ran**. Preserve the index, working files and result of the attempt. Pause work that needs the check and keep read access available.

1. Compare the active Git hook path, executable modes, interpreter and staged files with the generated profile and approved decisions. If `shared_hooks` or `configured_hooks` is true, leave the slots intact and review both events with the hook owner. A warning or an `inactive during an incomplete transition` message can accompany a successful commit. Resolve the transition before relying on the pair.
2. For a Codex patch, compare the actual registration with the loaded, trusted definition and selected environment. Find the `graphvon.ai_docs` response for that event separately from any assignment check. An absent or failed hook may let a write through. Check the actual effect even if the tool reported an error.
3. With the owner’s approval, restore just the missing item or return to the last working setup. Preserve other checks. If a required control cannot admit the repair, ask its owner for a recovery route. Keep unrelated edits out of the repair.
4. Run `verify` again and repeat the [allowed and refused operations](installation.md). Check the intended handler, decision and effect on disk or in Git. Confirm that earlier handlers still run once when expected. Record any gap that remains.

For an optional operator report, set `observations` to a private JSON file with `version` 1, the current `binding` from `verify` and an `events` array. For each event give the exact `item` from `execution`, the actual `outcome` (`invoked`, `allowed`, `refused` or `skipped`) and a concrete `example`. Reobserve changed bindings.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt verify --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings" --observations "$observations"
```

`observed examples` describes the supplied reports. Check trust and each real invocation separately.

## Retry an interrupted change

Wait for the earlier operation to settle. Preserve its output and compare the prior, intended and current files, modes, hook slots and index.

- **First journal write.** On a fresh setup with the notice and guide template approved, Graphvon first records its intent in `graphvon/adoption/state.json` in the Git directory. Creating this journal requires `O_TMPFILE` and `linkat` there before Graphvon can write the project notice. If creation fails, parent directories may exist without a journal. Check the Git directory separately from the project destination.
- **Unknown notice result.** An `Outcome unknown` message in `blocked.license` leaves open whether the notice was written. Inspect the journal, `.graphvon/GRAPHVON-LICENSE` and the selected template independently. A journal entry can precede the write. The notice can also exist before confirmation. Preserve all three and resolve any uncertainty with their owners.

Preview again from the Git root with the original inputs.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt plan --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings"
```

Inspect each item's `action`, `recovery`, `transition` and `reason`. Keep completed work. Matching bytes do not prove ownership. If another editor could have supplied the file, or installation traces remain without a usable journal, hold retry and removal until ownership is resolved. Keep both supplied Git handlers together through an interrupted transition.

For a first transfer, inspect `items.license` and `items.template:guide.requires`. If the notice still needs to be installed, reused or reconciled, obtain approval for **both** items. With the new `plan_id`, run the following command.

```bash
read -r -p 'Approved plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.adopt apply --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings" --plan "$plan_id" --only license --only template:guide
```

If the preview instead shows `license` already installed and `unchanged` and only the template needs work, approval for that item permits `--only template:guide` alone. Check both files and rerun `verify` above. Expect gaps for any remaining items in the selection. A local deletion needs its owner's decision. A same-version retry gives no evidence about upgrades.

Preserve tighter permissions. Setup can reuse byte-identical project copies of a supplied `0644` method, template, skill or notice at `0600` or `0640`. The binding records the exact local mode. Reconcile later changes with the owner instead of widening access.

## Switch versions or return to a previous selection

**Direct installations only.** For a pin use [the 0.6.1 entry](#ordered-migrations-to-061) or [the 0.6.0 entry](#switch-from-a-051-or-052-preview) for that target. The published 0.2.0 kit has a separate recovery contract. Keep both environments intact and rehearse both directions on the same storage. Use isolated Linux environments with the same base interpreter. Ordinary adoption leaves a different release in comparison mode.

**Direct transition to 0.6.1.** Keep the original inputs and a compatible
selection. Use the verified 0.6.1 `graphvon.transition` client for preview,
application and return. Check each state in the ordered path. Keep the same
paths on return and add `--reverse`. From 0.5.0 you can select 0.6.1 directly.
The separate 0.5.1 step in the next paragraph applies to the 0.6.0 target.

**From 0.5.2 or 0.5.1 to 0.6.0.** Verify that both manifests are distinct and each matches its own kit. Use the verified 0.6.0 interpreter for every `graphvon.transition` operation, including return. Keep the original paths and add `--reverse` to the preview and approved apply or resume for return, as shown in the return commands below. The same direction convention applies to the reviewed earlier 0.3.0, 0.4.0 and 0.4.1 kits. For 0.5.0 complete the separate [0.5.1 step](#update-a-project-to-051) first. If reader permissions differ, use the 0.6.0 `graphvon-obtain --switch` entry with PyYAML. That choice creates a pin, so continue with the entry procedure.

Each environment needs exactly one installed Graphvon distribution matching its kit. If a competing version appears, preserve the current selection and recovery journal. Restore the affected environment from its verified kit and obtain a fresh preview before continuing in either direction.

Check access separately from compatibility. Each installed `graphvon/*.py` source must be a regular file owned and readable by the effective user. No execute, special, group-write or other-write bits are allowed. Modes such as `0600`, `0640` and `0644` can differ between installations. Keep the recorded permissions and file identities in each. An access refusal identifies the version, file, owner and mode. For missing or altered code restore the corresponding verified wheel. For different reader contents use compatible kits. Never widen access or change a recorded digest to force a match.

Start with a settled version 2 journal, the original selection and its decisions. Keep the method and notice. Explicitly map adapted forms and skills. The example uses a partial material selection or the supplied private Git pair. For an existing shared pair or active client, add the applicable [consumer options](#ordered-migrations-to-061) to `pair` before any transition command, including on return. Leave configured slots and independent handlers with their owners. Keep both environments, archives, notices and all other consumers available.

In a fresh Bash shell set `prior_venv` and `prior_bundle` to the current installation and unpacked archive. For this procedure `venv` and `bundle` name the **destination**. Use absolute paths and the same `profile` throughout. Pause writers and Git events, including during recovery.

```bash
cd "$project"
pair=(--from-python "$prior_venv/bin/python" --from-bundle "$prior_bundle" --bundle "$bundle" --profile "$profile")
```

Review any additional consumer options, then compare and preview separately.

```bash
"$venv/bin/python" -I -B -m graphvon.transition compare "${pair[@]}"
"$venv/bin/python" -I -B -m graphvon.transition preview "${pair[@]}"
```

Compare the two manifest and executor identities, ordered `effects`, consumers, owners and `held` replacements. Review any transfer to project ownership. Stop on a refusal or an unexpected change. For a new switch with `operation` set to `apply`, obtain approval for this exact plan.

```bash
read -r -p 'Approved switch plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.transition apply "${pair[@]}" --plan "$plan_id" --coordinated
```

**After interruption**, keep the original direction. Wait for the process to settle and inspect the journal, destinations and any staging names with their owners. For a retained common Git pair, check the local and common records as described under **Switching with an existing common Git pair**. Restore missing verified inputs, rebuild the same `pair` array and repeat the preview. A pending switch holds ordinary adoption. Check completed publications and any replacement files before approving the fresh `resume` plan.

```bash
read -r -p 'Approved resume plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.transition resume "${pair[@]}" --plan "$plan_id" --coordinated
```

After `done` or `unchanged`, preview the same request again and confirm `unchanged`. In a fresh shell verify the destination with the applicable `--shared-python` and `--codex-settings` inputs. `--shared-bundle` belongs to transition and entry switching only.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt verify --bundle "$bundle" --profile "$profile"
```

Compare any gaps with the deliberate omissions. Read the adapted forms and decisions, invoke the selected skills and repeat allowed and refused examples for each active event. Check a neighboring checkout with its own client. Only for ordinary releases with matching transition clients, exchange the two environment and bundle pairs after completion, rebuild the array and repeat preview, approval, application and verification to return. A return preserves files handed to the project. It cannot reinstate a former deletion claim.

**Original 0.3.0 kit.** The exact published kit has a version 2 journal and no transition command. Keep it in `prior_venv` and `prior_bundle`. Use the verified newer client for every transition command, preserving the method, decisions, selection and ownership evidence. Material-only transfer still requires no Git or Codex controls and permits linked worktrees. The retained private-pair example below uses one worktree with the complete supplied private pair and no client registrations. It replaces only those two handlers and their generated profile, validating both providers in their own environments. For shared setups or active clients, use the [coordinated procedure](#operate-and-return-from-060) and the archive guide's applicable shared-executor and client-inventory inputs instead. Check every affected consumer afterwards. In the private-pair example, check that project files stay in place, review adapted forms and skills retained as project content, and stop if replacement or a shared claim exceeds that plan.

**Return with the newer client.** For the published 0.5.2 or 0.5.1 kit or another earlier kit requiring `--reverse`, keep the same paths and `pair` and preview the opposite direction.

```bash
"$venv/bin/python" -I -B -m graphvon.transition preview "${pair[@]}" --reverse
```

Confirm the earlier manifest is the destination. For an approved `apply` plan run the following command.

```bash
read -r -p 'Approved return plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.transition apply "${pair[@]}" --reverse --plan "$plan_id" --coordinated
```

If interrupted during return, follow the recovery checks above and keep `--reverse` on the fresh preview and approved `resume`. After completion, if the returned 0.3.0 selection retains a newer client, keep the newer interpreter, original paths and client inventory for a fresh `graphvon.transition preview` with `--reverse`. Require `unchanged`, the original material release and the retained newer `verification.client_release` before checking actual client events. For a matching return without a newer client, set `venv` and `bundle` to the earlier kit in a separate shell for verification. For 0.5.1 and 0.5.2, include the original `--shared-python` for a common Git pair and `--codex-settings` for an active client as applicable. Omit `--shared-bundle` from `verify`. Recheck the neighboring worktrees. To upgrade again use the newer client and original paths without `--reverse`.

**Assisted transfer for version 1.** Keep the original checkout, journal and client intact. Verify the original behavior with that client. If the environment is missing, recover it from the verified original inputs before relying on it. In a separate clean checkout, transfer reviewed project materials and notices, then adopt and verify with the replacement client. Keep the original available until the owners confirm both outcomes and settle each dependent registration.

## Disconnect the setup

Identify every checkout and handler using the environment. Settle dependent operations and keep the checked bundle available. If ownership is uncertain, leave the files in place and defer removal. Obtain a **fresh removal preview**, including after interrupted removal.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt plan --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings"
```

Review each item's `removal`, owner and consumers. Keep project decisions, local edits and shared tools. Check the working files, index and any copy in `HEAD` before approving removal.

- **Project files.** Reused project content stays in place. For a supplied method, template or skill you want to keep, confirm the unchanged file is staged, matches any copy in `HEAD` and shows `hand off to project`. Removal can delete untracked supplied copies. A local change or conflicting index needs the owner's decision.
- **Notice.** Removal retains `.graphvon/GRAPHVON-LICENSE` even when untracked. Keep it with retained or distributed Graphvon material. A missing or changed notice can block handoff.
- **Codex registration.** Inspect the actual `.codex/hooks.json`. Removal can delete an unchanged, newly created untracked registration or restore the prior file after a local extension. For a tracked original, the index and any copy in `HEAD` must still match that original. If Git records the supplied registration or extension, expect `reconcile tracked registration`. Have the hook owner resolve it before withdrawing its prerequisites. Preserve independent checks and any reused equivalent.

For full removal, obtain approval for the entire set, including any restoration. Supply this preview's **`removal_id`** to `--plan`. The `plan_id` is for apply only.

```bash
read -r -p 'Approved removal_id> ' removal_id &&
"$venv/bin/python" -I -B -m graphvon.adopt remove --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings" --plan "$removal_id"
```

For partial removal, repeat `--only` for each approved key, detaching consumers before their prerequisites. Remove the supplied Git pair together. Inspect `results`, `blocked` and `unmapped` even after a nonzero exit. Compare the retained files and restored settings with the prior state. Exercise the previous handlers before retiring unused components. A later `verify` against the original selection can report gaps for intentionally removed items.

## Retiring installation data

**Check the archive revision first.** The published 0.2.0 preview can leave empty `graphvon/adoption` and `graphvon` directories under the Git directory. Leave them in place until the checkout owner can establish their origin and remaining uses. For the cleanup behavior below, confirm the 0.6.1 version and digest. Use each installation’s own interpreter, inputs and archive guide.

For 0.6.1, review `retained` in a fresh `plan` alongside each item’s owner, `local_bytes`, `withdrawal.consumers` and the `unmapped` list. Compare the journal’s `recorded_targets` with the current mappings. If a guide still uses the file originally supplied for a task, restore the guide’s mapping and withdraw its binding first. Omitting the guide from the selection leaves its claim in force.

Keep the journal and prior settings while any binding or recovery step remains. Stop competing writers and settle active users of the affected paths before approving `remove --coordinated` with the current `removal_id`. Keep that window through readback.

After the last withdrawal, check `blocked.directories` and `retained`. On supporting storage, Graphvon releases verified empty directories it created in the project and Git directory, including a private default `hooks` directory. Check for earlier ownership, changed permissions, replacements, missing evidence or remaining contents if a directory stays. Shared or configured hook locations require their owner’s review. If cleanup stopped, resolve the cause, preview again and approve a retry even if `state.json` has already gone. Preserve unexplained staging names and extra links for the checkout owner.

Compare `items.license.owner` with the notice owner in `retained`. A newly installed notice shows `graphvon`. After successful withdrawal the file stays with the project and shows `project`, just like a pre-existing project copy. If a replacement or extra link leaves ownership `unresolved`, preserve all names and the journal even when the bytes match. Ask the checkout owner to reconcile the file identity. Keep the notice with retained project material.

Verify restored settings and independent hooks. The report measures individual inputs where possible. A null size means unmeasured. Have the environment owner prevent new use and account for other worktrees, inherited registrations, optional clients and running processes before retiring shared tools or release inputs. The checkout lock covers only participating writers here. A missing checkout can still have a running client.

## Revise a bound method

1. Give the method owner and setup maintainer the current and proposed sources, affected operations and checks. Validate the complete proposal separately with `graphvon.method.parse_method(text)`. Record the owner's decision, reason, scope and revision. Leave the bound files and recorded digests intact.
2. Agree on a transition that preserves required controls. Pause dependent work. Using the original inputs and the removal procedure above, obtain approval to withdraw the affected bindings. Detach `codex` first if present, then the Git pair together and their generated `profile`. Release dependent skill bindings before `method`. Preview again between separate operations. If a control or local change blocks withdrawal, preserve it and ask its owner to resolve the conflict.
3. Confirm the handoff or retention of the project file before saving the approved revision. Update the selection's `method` and affected `sources` paths, revisions and SHA-256 values. Preview again and check the owner, decisions and dependencies. Obtain fresh approval and apply with the new `plan_id`.
4. Run `verify`. Check the effective method against the approved bytes and any generated `method_sha256`. Recheck affected practices with current evidence, invoke the selected skills and repeat the allowed and refused events after confirming activation. Resume only the work those results support.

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
| `venv` | The verified 0.6.1 maintenance environment |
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
"$venv/bin/python" -I -B -m graphvon.adopt plan "${original[@]}"
```

For an absent pair and a verified residual profile, look for `shared_pair.withdrawal_only` set to `true`. This route supports only `plan` and full `remove`. Check the proposed effects, retained files and client changes with both owners. A full withdrawal can delete untracked supplied materials. Confirm handoff of project files before approval. Stop for unknown ownership, changed inputs or unexpected effects. Review a new plan after any change and use only the approved fresh `removal_id`.

For approved full removal, repeat that invocation with `remove` in place of `plan` and append `--plan "$removal_id" --coordinated --shared-owner` using the freshly approved ID. See **Finish shared Git withdrawal** in the 0.6.1 archive guide for the full command.

Require `done`. Confirm `worktree_exit.local_record` is false, `remaining_bindings` is empty, the local profile and adoption journal are gone, both slots are free and the common record is absent. Verify project files, decisions, unrelated hooks and client settings.

For a new shared pair, use separate local and common environments with the same verified 0.6.1 release. Exercise both Git events and each selected client check with a permitted operation, a refusal and a corrected retry before resuming work.

<a id="linked-worktrees-in-the-preview"></a>

## Linked worktrees and the supplied Git pair

The following setup examples use the 0.6.1 `--shared-python` selection. For interrupted last removal of a 0.4.1 or 0.5.0 selection with its recorded 0.4.0 executor, see **Finish shared Git withdrawal** above. Keep the published 0.2.0 recovery procedure separate. Use the verified 0.6.1 installation, original selection, trusted common interpreter and any required client inventory from [installation](installation.md). Pause other writers, commits and worktree changes across the repository.

From each affected root inspect `git rev-parse --git-common-dir`, the two effective hook paths and the checkout's private profile and journal. The common directory holds `graphvon-shared/pair/state.json` while the pair is managed. Preserve both private parent directories, their permissions and any other contents. The main checkout's `graphvon/adoption` records can be retired while a linked checkout still needs the common record. For a selection with the client deferred, preview as follows.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt plan --bundle "$bundle" --profile "$profile" --shared-python "$shared_python"
```

Check `shared_pair.phase`, `selected_here`, `selections`, the executor digest and any conflicts. Another verified installation of the same release can perform Git maintenance after loss of a local installer. Keep the common environment available. Losing even `yaml/loader.py` there can prevent either event from starting in selected and inactive worktrees alike.

Check the original launcher path and any uv-managed directory aliases. Redirecting an alias can change the recorded route even if it reaches the same binary. Restore the approved route and complete PyYAML installation before retrying. From a working local environment repeat the setup checks against working and staged files and check the patch client's response. Those checks inspect the recorded files without starting the shared interpreter. Verify the shared imports and exercise both real events in selected and inactive worktrees before resuming commits.

Earlier single-checkout installations can include one supplied handler beside a project equivalent. Adding a neighbor can make the supplied event depend on the original local Python in both checkouts. Keep that interpreter and both files. Have the owners restore the original single-checkout layout safely before using the original withdrawal procedure. Preserve other worktrees and their material until their owners approve a transition. Shared selection grants no migration authority.

- **Retry in the original checkout.** If interrupted during `preparing` or `retiring`, preserve both slots and inspect their actual identities. A surviving handler can block the selected checkout. A missing handler cannot report its own loss. After resolving any uncertainty, preview again and repeat the authorized operation with its fresh ID, original inputs, `--shared-owner` and `--coordinated`. Check the local records even when membership has already changed.
- **Withdraw only the Git selection.** Release any dependent client binding first. With both owners' approval, use `remove` with the preview inputs, `--plan` followed by the fresh `removal_id`, and `--shared-owner --coordinated --only profile --only pre-commit --only commit-msg`. Read `worktree_exit`. A successful partial withdrawal can leave a local record. Keep the worktree at the same path until the full exit below.
- **Verify the result.** While another selection remains, expect both common files unchanged. Test the remaining rules and confirm inactivity in the withdrawn checkout. After the last selection, confirm that both default slots are free and the common record is gone. Exercise unrelated events before releasing the shared environment. Reapply from the new location with a fresh plan if needed.
- **Inspect common directories.** Check `retained` after withdrawal. The last authorized removal can release `hooks`, `graphvon-shared/pair` and `graphvon-shared` only when the installation can verify their creation, unchanged identity and emptiness. Preserve preexisting directories, other contents and anything without proof. If cleanup stops, inspect the remaining names with the common owner and preview again. For `shared_pair.cleanup_pending`, retry the approved Git withdrawal with a fresh removal ID and both confirmations, even if the files are already gone.
- **Resolve unexpected changes.** A missing registration, replacement, conflicting path or damaged record can hold changes for the group. Restore a moved checkout to its original registration when possible. If identity cannot be established, preserve the files and records for the common owner to reconcile. Never copy a profile into a replacement checkout or discard the recovery record to force removal.

### Complete the exit before a move

1. Stay at the original root. Check `worktree_exit.remaining_bindings`, including the method, templates, skills and notice. Preserve local decisions and edits. If the checkout already moved with a live record, restore the original worktree and path first. A replacement at the same path cannot establish ownership.
2. Keep the original profile input, bundle and interpreter options. Preview again. For example, to keep a supplied method and skill, review and stage their unchanged project copies with approval. Check that any copies in `HEAD` agree. Expect `hand off to project` for each, `retain project content` for a reused form and retention of the notice. Stop for any unintended deletion, changed file, blocked dependency or unmapped entry.
3. With approval for every remaining effect, repeat the shared removal with the **new** `removal_id`, `--shared-owner --coordinated` and **no** `--only` options. This releases all mapped claims, including material bindings. Require `done`, `worktree_exit.local_record` false and an empty `remaining_bindings` list. Confirm the checkout's `graphvon/adoption/state.json` and `graphvon/adoption/profile.json` are absent under its own Git directory. Keep the common record while other selections remain.
4. Verify the retained files, index and decisions. After an authorized move, check inactivity there if the shared pair remains. Exercise both rules in each surviving selection and confirm a fresh withdrawal preview works there. Use a new plan to select the moved worktree again.

## Correct a misleading instruction

Suppose a guide credits successful help output as a hook invocation. A disconnected hook can pass that test. Save the failing example, the applicable rule and the result that exposed the gap.

1. Trace the claim to the installation guide’s evidence table. The documentation maintainer owns that explanation. The integration maintainer checks what Git or Codex actually ran. If the behavior itself is in dispute, resolve it with the project owner before changing the promise.
2. Compare the same two examples before and after the decision. A check for a filled answer accepts both **Yes** and **No** for help alone. The corrected check must reject **Yes**, accept **No** and still recognize a real event with its handler and decision. Repeat the disconnected case and a working case in the client.
3. Record the owner’s decision, revision, conditions, both observed results, limits and next check in the existing task record. Use `graphvon-documentation` to trace who depends on the changed fact. An internal change to where an event is recorded may need only a maintainer note. A change to what readers can confirm reaches the quick start, guide, commit explanation, release notes and Pages.

## Hand off the change

Compare the staged change and commit explanation with the original plan. In the project's existing record, leave the revision, deviations, observations, limits, acceptance status and the next check with its owner and trigger.

For a change of operator, have a fresh reader find the approved source, scope, owner and current decision, then identify the next allowed step and its evidence. Check this against the source after a revision or interruption. Preserve earlier decisions, pending work, ownership and unresolved effects. A summary cannot replace a missing source or release an occupied assignment. Where the project uses a cooperating delivery client, confirm the current session and actual recipient before another submission. Queued delivery and closed or unloaded sessions are unsupported. Resume only after the client is restored. Reconcile uncertain results with the original recipient before retrying.

## Checkout inspection

Graphvon 0.6.1 can inspect a checkout offline from a second, healthy installation. The published 0.2.0 preview lacks this operation. Keep using its own release instructions for changes. In a fresh shell, set `project` to the receiving Git root and `venv` to the healthy 0.6.1 installation's absolute environment path. Keep the original environment path for maintenance.

```bash
cd "$project" || exit 1
"$venv/bin/python" -I -B -m graphvon.adopt inspect
```

Keep local paths and diagnostics private. Exit 0 means two readings agreed, including any gaps. On `unsettled` (exit 1), treat `diagnostic` as provisional, wait for writers to finish and inspect again. For exit 2, check the inspector installation and Git root. No inspection result authorizes changes.

| What to compare | Safe next step |
| --- | --- |
| `request`, `materials` and `profile` | Supply the original `--profile` to compare requested items with present files. A missing Git selection can coexist with installed materials. Preserve an unknown or damaged profile for its owner. |
| `profile.inputs` and `request.inputs` | Compare startup and decisions records and declared sources. Look for missing paths or changed digests in `profile.working_setup_gaps`. Resolve differences with the source owner before relying on the setup. |
| `records`, `recovery` and `bundle` | Recover the bundle by revision and manifest digest. Supply it with `--bundle` to compare the wheel. Check ownership before touching files if the journal is missing. Preserve a legacy or unrecognized record for a compatible reader. Keep both slots together through an interruption. |
| `git` and `inspector` | Check the path, execute permission, Python and required modules, including the PyYAML loader. A copy in a different Git hook directory can match the recorded bytes without confirming current ownership. A second environment can still produce the same plan after the first interpreter disappears. Ask the environment owner to check the original installation, including consumers in neighboring worktrees. |
| `codex` | Add `--codex-settings` with the private inventory to include other scopes. Match the exact group to the enabled, trusted registration in the client. Ask its owner about opaque commands. |
| `execution` | Repeat the allowed and refused examples for each changed binding. Treat skipped, failed and inactive events as gaps in coverage. |

For version 1 operator evidence, use the event format in “Recover a missing check” with the **inspection** `binding` and repeat the same inspection inputs with `--observations "$observations"`. Inspection also accepts `inactive` and `failed`. To report client state, add a top-level `client` object with the exact `source` and `definition_sha256` from one registration and the boolean `enabled` and `trusted` values you observed. This records an observation only in the output. Unmatched bindings, including those from `verify`, are historical. A current report still covers only the named examples.

### Check automatic execution

Read `diagnosis` separately for `pre-commit`, `commit-msg`, `preflight`, the documentation check (`codex`), `Stop` and any other registrations. Compare `requested`, `installed`, `selected`, `enabled`, `trusted`, `loaded`, `invoked` and `effective`. A null result leaves that fact unconfirmed. Follow each item's `next` and check `examples`. An old process may still use a previous definition when a fresh one succeeds. A local preflight binding alone cannot confirm the live assignment or source revisions.

For process observations, version 2 uses a private JSON file with `version` 2, the current inspection `binding` and an `events` array. Version 3 keeps those event fields and adds `plan` and `plan_sha256` to the report. Follow **Checkout inspection** in the 0.6.1 archive guide for the event fields. Repeat the same inspection with `--observations "$observations"`. Preserve previous observations when bindings change. Version 1 reports can still describe examples but cannot establish automatic execution.

Before testing, list each required `PreToolUse` case from `diagnosis` separately for `existing` and `fresh`. Follow the plan example in **Checkout inspection** in the archive guide. Save the original plan and its `graphvon.contracts.content_digest(plan)` independently. Check the returned `plan_sha256` against that saved digest. Use `automatic_coverage.gaps` to find missing or ineffective automatic cases, including a case absent in both processes. An explicit run cannot fill an automatic gap. Versions 1 and 2, historical reports and invalid evidence leave `automatic_coverage.complete` unknown. A true value covers only the listed cases. Check the plan against project requirements and observe whether a required refusal actually prevented the operation.

For each required `PreToolUse` check, compare `configured_on_failure` with the policy loaded in each client. Verify the actual effect of a handler failure separately. Repeat the same automatic cases with identical descriptions in both processes. If only the fresh client ran a case automatically, expect its ID in `processes.existing.missing_example_ids` even if a manual run succeeded. Check cases missing from both against the project requirements. For each ID in `differing_decision_example_ids`, compare loaded settings, permissions and inputs. An effective allow and an effective refusal can reflect different conditions. An empty list alone cannot confirm agreement. Hold dependent work on an unverified route. Inspection cannot prevent a write when a hook is skipped.

Observe both an existing process and a fresh one. In an authorized trial, try an allowed operation, a required refusal and a corrected retry. Disconnect one handler while leaving its files in place. Compare the actual decision and effect, including whether a refusal preceded the change. Keep missed, late or failed calls visible after a successful retry. Resolve mismatched definitions, ambiguous paths, missing permissions and timing with the responsible owner. Test the real client again before relying on it. Stop can request continuation only after a visible response.
