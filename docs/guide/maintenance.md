# Maintain Graphvon 0.5.2 preview

<a id="maintain-graphvon-051-preview"></a>

<a id="maintain-graphvon-050-preview"></a>

<a id="maintain-graphvon-041-preview"></a>

Open the Graphvon 0.5.2 preview release record. Stop if the preview or its required files are unavailable. For a first installation, use Bash at the root of a Linux Git checkout with one worktree and free default hook slots. Have Python 3.11 or later, uv, sha256sum, Git with `git hook run`, authenticated GitHub CLI read access and an approved PyYAML source ready.

For a new checkout use the starter command in that record. Check that it verifies the wheel against **Wheel SHA-256** before launch and selects `--preview 0.5.2 --starter`. Review the files, method and hooks before typing `apply`. Press Enter to stop. For offline setup save the full response from `gh api repos/YuriyKrasilnikov/graphvon-kit/releases/tags/v0.5.2` at a fresh absolute path, verify the installation tar against **Archive SHA-256** before extracting it and check its full **Source revision** and wheel digest. Stop on any mismatch. GitHub source snapshots omit the built wheel.

Use the [0.5.2 release notes](../releases/active-projects.md) to distinguish intended release behavior from qualified operations. [Install from verified inputs](installation.md#start-the-052-preview-without-a-source-checkout) and keep each older archive's own guide. The original 0.2.0 routes below remain applicable to that installation.

<a id="operate-and-return-from-the-041-preview"></a>

<a id="operate-and-return-from-the-051-preview"></a>

<a id="operate-and-return-from-the-050-preview"></a>

## Operate and return from the 0.5.2 preview

Recover the actual installation handoff before changing anything: entry version, project-selected release, proposed target, archive and wheel identities, original profile, method decisions, dependencies, bindings and unresolved observations. Inspect the current files and surviving journal. A missing pin, matching bytes or an empty directory alone does not establish ownership. Preserve project edits, independently owned checks and every unsettled recovery input.

For the [source-free route](installation.md#short-source-free-starter), retain the trusted launcher wheel and target record independently. Repeat the original exact target and selection: `--starter` includes Git checks, skills and templates, `--git` is minimal, and `--profile` uses project-owned choices. Codex activation remains a separate reviewed action. `--global-tool` changes the user-level command through uv; it is separate from project setup and leaves project pins independently selected. A clean repeat must not be treated as evidence that every global replacement or shared transition is qualified.

The existing private-pair commands below describe their own supported conditions. For manual 0.3.0, 0.4.0 or 0.4.1 installations, shared worktrees and active clients, verify the matching CLI, consumers and effective checks together before switching. A newer global command does not itself migrate those consumers. Keep the original client usable while an affected transition is pending.

The archive guide records the 0.5.2 entry interfaces: manual `--switch` with `--from-bundle`, `--from-python`, `--from-record` and the full profile; group transfer with the profile and applicable `--codex-settings`; initial shared setup with `--shared-python`; and the current separate `--global-tool` operation. The newer direct transition executor retains `preview`, `apply`, `resume` and `--reverse`. A common executor may remain on a different version from a local selection; qualify that combination before relying on the `--shared-python` transfer parameter. Use historical examples only with the versions and recovery inputs they describe.

| Stage | Required observation before continuing |
| --- | --- |
| Preview an update | Exact source and destination records, selected method and profile, owners, current worktrees and clients, and retained return inputs agree with the approved plan. |
| Apply or resume | Writers and dependent events are settled under the selected procedure. Reread surviving state and use the same intended target; reconcile uncertain effects before a retry. |
| Verify | Actual selected handlers run on the correct worktree index and client. Required refusals occur before effect and valid retries succeed. `switched` or `prepared` alone leaves this open. |
| Return | Use the qualified newer executor with the retained previous record, bundle and dependencies. Finish a pending transition first. Verify both Git events and every affected client after return. |
| Clean up | No late, active or independent consumer needs the material, and recovery no longer needs it. Release only positively owned, unchanged temporary material; retain unknown contents and inputs needed for restoration. |

Keep old and new environments available until the checks and owners settle each consumer. The existing `--switch`, `--check-git`, `--withdraw` and `--rebind` examples remain below; their stated prerequisites still apply. For offline return retain the trusted previous record and complete local supply, rather than depending on a future release lookup. After interruption, repeat the same version and channel with a fresh plan and review its effects. Do not repair a binding by changing recorded digests or disabling a required check.

Repeat the relevant failure independently at update, interruption, return and cleanup: a changed requirement, withdrawn authority and a missed invocation must each leave the dependent action or completion unresolved. A report from before a transition cannot establish that the new binding ran. Account for every branch and worktree separately; a live project is not disposable cleanup material.

Before reporting completion and on resumption, the coordinator compares the original outcome and recipient with current obligations recovered independently of the handoff. Check every criterion, actual tracker state and remaining resources, including already closed Issues. Record technical conclusions even while explicitly requested personal acceptance is pending. The companion method guide distinguishes optional `graphvon-evidence completion` reports from required delivery checks; a version 1 report's success cannot replace required version 2 completion.

Before the actual delivery effect, run `require-completion --input …` with version 2 delivery inputs, current independent inventory and its approved digest; any nonzero exit holds that action. Keep requirement sources, policy and coordinator acceptance current through transitions, then rerun the check against the intended project. A prior pass does not survive changed inputs automatically. Verify the caller honors the result. Stop may request continuation after the first message is already visible and cannot retract it. Qualify each actual connection with the matching release.

In an earlier disposable native-client trial, the installed Stop handler requested one continuation and then stopped after a second incomplete response. The first message reached the transport and the task remained unaccepted. This observation does not qualify every client or replace the explicit check before delivery.

<a id="update-a-project-to-051"></a>

<a id="update-a-project-to-050"></a>

## Update a project to 0.5.2

Keep the verified 0.5.1 preview and its recovery inputs. For a pinned 0.5.1 installation, preview `graphvon-obtain --switch --preview 0.5.2`. For a direct 0.5.1 installation, use `graphvon.transition` with both verified installations. The `--from-bundle` option does not accept 0.5.1. For 0.5.0, first complete and verify the move to 0.5.1 using its own guide. Review each switch and its return separately.

Updating the launcher alone leaves project selections unchanged. The separate `--recover` command applies only to direct 0.4.0 and 0.4.1 installations.

Keep the original checkout, release record, interpreter, bundle, profile, decisions and recovery journal. Keep both installations and dependency supplies through the return test. Use the verified 0.5.2 launcher in the original Git root. For a settled 0.3.0, 0.4.0, 0.4.1 or 0.5.1 selection managed by `graphvon-obtain` with one worktree and the supplied Git pair, preview with `graphvon-obtain --switch --preview 0.5.2`.

For a compatible manual 0.4.1, 0.4.0 or 0.3.0 installation with the supplied pair and a settled version 2 journal, add `--from-bundle "$prior_bundle" --from-python "$prior_python" --from-record "$previous_record" --profile "$profile"` with the original absolute paths and full selection. For active clients and shared hooks, review the additional inventory and executor inputs in **Check transfer interfaces together** in the 0.5.2 archive guide. Use the original 0.2.0 guide for 0.2.0.

Check the proposed source, destination and affected consumers. Pause writers and dependent events before repeating the reviewed command with `--coordinated`. After a switch, check the interpreter, index and actual client registrations. With the supplied local pair, run `graphvon-obtain --check-git --preview 0.5.2 --message "$message"` using an approved message file at an absolute path. Inspect both decisions and test a refusal and corrected retry in a disposable checkout.

Finish any pending switch before returning. With the same launcher, preview the saved selection using its exact earlier version and record, for example `graphvon-obtain --switch --preview 0.4.1 --record "$previous_record"`. Review again before adding `--coordinated`, then repeat the checks. The 0.3.0 and 0.4.x releases cannot read new project roles or a partial event selection. Keep the original compatible profile for the round trip.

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

To recheck the installation and both bindings from a fresh shell, use the verified installed 0.5.2 entry and trusted launcher environment from [installation](installation.md). For the retained minimal 0.3.0 `--git` example, repeat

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

Set `target` and `record` to the exact requested stable version and trusted record; use `--preview VERSION` for a preview. Keep other writers and Git events paused through confirmation. Repeat the original request after interruption:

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

This local check keeps the selection, runs only the supplied pair and stages or commits nothing. `observed` means both fresh decisions matched the requested expectations, `passed` by default. For deliberate violations in a disposable copy, add `--expect-pre-commit blocked --expect-commit-msg blocked`; use `warning` for warning rules. A missing subject or required heading in readable input remains a rule outcome. Unreadable messages or selected staged documents leave events unconfirmed even under warning rules. An expected rule rejection is not a failed update. An unexpected decision exits 1 without rollback. A missing or inactive handler, setup or execution error, changed binding or interrupted observation leaves events unconfirmed and exits 2. Correct the cause and repeat both events, including valid and corrected examples.

After a settled switch, request return with the original trusted record and repeat the event check:

```bash
graphvon-obtain --switch --preview 0.3.0 --record "$previous_record" --coordinated
graphvon-obtain --check-git --preview 0.3.0 --message "$message"
```

Both retained installations stay available for another forward switch and need no new download. Compare the global `entry`, receiving `project`, active `release` and `python` separately. Withdrawal concerns only the selected installation; keep every other consumer's recovery inputs.

### Check for a release change on request

From the exact Git root, set `source` to the verified source distribution described in [installation](installation.md). Keep other writers paused. The entry checks the private installation, selection, recovery journal and Git pair before looking up the target and checks them again before reporting a comparison.

```bash
python3 -I -B "$source/src/graphvon/obtain.py" --check-update --stable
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

The published 0.2.0 client omits the removal order and file identities needed by `--withdraw` and `--rebind`. Keep the pin and private installation. Use its own `venv/bin/python -I -B -m graphvon.adopt` with that directory's `bundle` and `selection.json`. Follow “Use the original 0.2.0 client” in the 0.5.2 archive's `release/README.md` for coordinated manual removal or restoration. Preserve required checks and verify the result before resuming work.

For the published 0.3.0 starter, inspect the effects from the original Git root using a trusted launcher outside the selected installation. Keep the original version choice and profile.

```bash
"$venv/bin/python" -I -B "$source/src/graphvon/obtain.py" --preview 0.3.0 --git --withdraw
```

Review the owner, byte counts, interpreter, consumers and full removal order. Check each file's proposed effect. Untracked supplied files can be deleted. For a handoff, check the index and any copy in `HEAD` and look for `hand off to project`. Keep the notice with retained material. Resolve any remaining requirement for the Git checks with its owner first.

The entry locks the private directory against competing entry uses. Direct Git hooks, other tools and older launchers can still use the interpreter. Account for inherited hooks and other projects. If the operator cannot stop all other users and writers and keep them stopped through completion, retain the setup. With approval and exclusive use, repeat the preview command with `--coordinated`. Review the fresh plan before typing `withdraw`.

Check for `retired`, the retained notice and project files, and the absence of the selected hooks, profile, journal and private directory. A new setup uses the [installation procedure](installation.md) with a new preview and approval. Repeat both event checks before relying on the pair.

- **Interrupted withdrawal.** Preserve surviving files and directory attributes. Resolve any active or incomplete adoption with the recorded release first. Review `--withdraw` again even if the directory looks empty. After `retirement.json` is released, a private directory attribute can still identify the last interrupted step. Only after checking the remaining inventory and renewing exclusive use, add `--coordinated` and type `finish`. If storage lacks user extended attributes or ownership is uncertain, retain the installation and consult its owner.
- **Earlier manual removal.** Confirm the recorded release completed full removal and the required notice remains. Check the original release record, selection, free slots and absence of other consumers. For an intact supply, review reuse with the command below. Under the same owner approval and coordination conditions, repeat with `--coordinated` and type `rebind` to apply the new plan and run the staged check. Keep other users paused through verification. Missing records alone establish no permission.

```bash
"$venv/bin/python" -I -B "$source/src/graphvon/obtain.py" --preview 0.3.0 --git --rebind --record "$record"
```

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

**Transition procedure for direct installations.** Pinned entry users can use the procedure above. The published 0.2.0 preview has a different recovery contract. Verify both installations separately and rehearse both directions in a disposable project. Normally both kits must supply matching transition clients. For the verified original 0.3.0, 0.4.0 and 0.4.1 kits, use the 0.5.2 transition client for both directions. For 0.5.0 use the 0.5.1 client to move to 0.5.1 and back. Keep the original paths and use the `--reverse` commands below to return. Ordinary adoption keeps a different release in comparison mode.

Each environment needs exactly one installed Graphvon distribution matching its kit. If a competing version appears, preserve the current selection and recovery journal. Restore the affected environment from its verified kit and obtain a fresh preview before continuing in either direction.

Start with a settled version 2 journal, the original selection and its decisions. Keep the method and notice. Explicitly map any adapted forms and skills. You can switch a partial material selection or a checkout with its own supplied Git pair. Leave shared or configured Git slots, independent handlers and client registrations with their owners. Keep both environments, archives, notices and all other consumers available.

In a fresh Bash shell set `prior_venv` and `prior_bundle` to the current installation and unpacked archive. For this procedure `venv` and `bundle` name the **destination**. Use absolute paths and the same `profile` throughout. Pause writers and Git events, including during recovery.

```bash
cd "$project"
pair=(--from-python "$prior_venv/bin/python" --from-bundle "$prior_bundle" --bundle "$bundle" --profile "$profile")
"$venv/bin/python" -I -B -m graphvon.transition preview "${pair[@]}"
```

Compare the two manifest and executor identities, ordered `effects`, consumers, owners and `held` replacements. Review any transfer to project ownership. Stop on a refusal or an unexpected change. For a new switch with `operation` set to `apply`, obtain approval for this exact plan.

```bash
read -r -p 'Approved switch plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.transition apply "${pair[@]}" --plan "$plan_id" --coordinated
```

**After interruption**, keep the original direction. Wait for the process to settle and inspect the journal, destinations and any staging names with their owners. Restore missing verified inputs, rebuild the same `pair` array and repeat the preview. A pending switch holds ordinary adoption. Check completed publications and any replacement files before approving the fresh `resume` plan.

```bash
read -r -p 'Approved resume plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.transition resume "${pair[@]}" --plan "$plan_id" --coordinated
```

After `done` or `unchanged`, check the destination in a fresh shell.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt verify --bundle "$bundle" --profile "$profile"
```

Compare any gaps with the deliberate omissions. Read the adapted forms and decisions, invoke the selected skills and repeat allowed and refused examples for each active event. Check a neighboring checkout with its own client. With matching transition clients, exchange the two environment and bundle pairs after completion, rebuild the array and repeat preview, approval, application and verification to return. A return preserves files handed to the project. It cannot reinstate a former deletion claim.

**Original 0.3.0 kit.** The exact published kit has a version 2 journal and no transition command. Keep it in `prior_venv` and `prior_bundle`. Use the verified newer client for every transition command, preserving the method, decisions, selection and ownership evidence. Material-only transfer still requires no Git or Codex controls and permits linked worktrees. The retained private-pair example below uses one worktree with the complete supplied private pair and no client registrations. It replaces only those two handlers and their generated profile, validating both providers in their own environments. For shared setups or active clients, use the [coordinated procedure](#operate-and-return-from-the-052-preview) and the archive guide's applicable shared-executor and client-inventory inputs instead. Check every affected consumer afterwards. In the private-pair example, check that project files stay in place, review adapted forms and skills retained as project content, and stop if replacement or a shared claim exceeds that plan.

To return to the original 0.3.0, 0.4.0, 0.4.1 or 0.5.0 kit, keep the same paths and `pair` and preview the opposite direction.

```bash
"$venv/bin/python" -I -B -m graphvon.transition preview "${pair[@]}" --reverse
```

Confirm the earlier manifest is the destination. For an approved `apply` plan run the following command.

```bash
read -r -p 'Approved return plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.transition apply "${pair[@]}" --reverse --plan "$plan_id" --coordinated
```

If interrupted during return, follow the recovery checks above and keep `--reverse` on the fresh preview and approved `resume`. After completion verify with the earlier kit by setting `venv` and `bundle` to its paths in a separate shell for the verification command. Recheck the neighboring worktrees. To upgrade again use the newer client and original paths without `--reverse`.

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

**Check the archive revision first.** The published 0.2.0 preview can leave empty `graphvon/adoption` and `graphvon` directories under the Git directory. Leave them in place until the checkout owner can establish their origin and remaining uses. The following cleanup behavior belongs to the preview; confirm its actual version and digest. Use each installation’s own interpreter, inputs and archive guide.

For 0.5.2, review `retained` in a fresh `plan` alongside each item’s owner, `local_bytes`, `withdrawal.consumers` and the `unmapped` list. Compare the journal’s `recorded_targets` with the current mappings. If a guide still uses the file originally supplied for a task, restore the guide’s mapping and withdraw its binding first. Omitting the guide from the selection leaves its claim in force.

Keep the journal and prior settings while any binding or recovery step remains. Stop competing writers and settle active users of the affected paths before approving `remove --coordinated` with the current `removal_id`. Keep that window through readback.

After the last withdrawal, check `blocked.directories` and `retained`. On supporting storage, Graphvon releases verified empty directories it created in the project and Git directory, including a private default `hooks` directory. Check for earlier ownership, changed permissions, replacements, missing evidence or remaining contents if a directory stays. Shared or configured hook locations require their owner’s review. If cleanup stopped, resolve the cause, preview again and approve a retry even if `state.json` has already gone. Preserve unexplained staging names and extra links for the checkout owner.

Compare `items.license.owner` with the notice owner in `retained`. A newly installed notice shows `graphvon`. After successful withdrawal the file stays with the project and shows `project`, just like a pre-existing project copy. If a replacement or extra link leaves ownership `unresolved`, preserve all names and the journal even when the bytes match. Ask the checkout owner to reconcile the file identity. Keep the notice with retained project material.

Verify restored settings and independent hooks. The report measures individual inputs where possible. A null size means unmeasured. Have the environment owner prevent new use and account for other worktrees, inherited registrations, optional clients and running processes before retiring shared tools or release inputs. The checkout lock covers only participating writers here. A missing checkout can still have a running client.

## Revise a bound method

1. Give the method owner and setup maintainer the current and proposed sources, affected operations and checks. Validate the complete proposal separately with `graphvon.method.parse_method(text)`. Record the owner's decision, reason, scope and revision. Leave the bound files and recorded digests intact.
2. Agree on a transition that preserves required controls. Pause dependent work. Using the original inputs and the removal procedure above, obtain approval to withdraw the affected bindings. Detach `codex` first if present, then the Git pair together and their generated `profile`. Release dependent skill bindings before `method`. Preview again between separate operations. If a control or local change blocks withdrawal, preserve it and ask its owner to resolve the conflict.
3. Confirm the handoff or retention of the project file before saving the approved revision. Update the selection's `method` and affected `sources` paths, revisions and SHA-256 values. Preview again and check the owner, decisions and dependencies. Obtain fresh approval and apply with the new `plan_id`.
4. Run `verify`. Check the effective method against the approved bytes and any generated `method_sha256`. Recheck affected practices with current evidence, invoke the selected skills and repeat the allowed and refused events after confirming activation. Resume only the work those results support.

## Finish shared Git withdrawal

Graphvon 0.5.1 fixed a problem when the last worktree stops using shared Git hooks. If the checkout and the shared interpreter used different Graphvon versions, removal could delete both hooks and then stop with the local profile still installed.

If removal left the profile but both hooks are missing, pause commits across the affected worktrees. A remaining profile cannot enforce those checks. Keep the original checkout, interpreters, profile and journal.

For a 0.4.1 or 0.5.0 checkout using an earlier shared interpreter, use the procedure below for **full removal only**. Do not add `--only`.

- **Both hooks still installed.** Use the verified 0.5.2 client from the start. It checks the recorded executor when retiring the last selection, even when the executor and local versions differ.
- **Removal already interrupted.** If both hooks and the common record are gone but the local profile remains, use the same original inputs to finish the withdrawal. Stop if the plan cannot confirm them.

Keep the verified 0.5.2 maintenance environment separate from both old installations. At the original Git root, set these absolute paths.

| Variable | Original input or tool |
| --- | --- |
| `venv` | The verified 0.5.2 maintenance environment |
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
"$venv/bin/python" -I -B -m graphvon.adopt plan "${original[@]}"
```

Check the planned removals, retained files and client changes. Stop for any conflict, unknown owner, changed input or unexpected deletion. Full removal can delete untracked supplied materials. Agree on a maintenance window with every affected owner. Pause writers, Git events and worktree changes across the group before writing. Repeat the plan, review all effects and approve the fresh `removal_id`.

For approved full removal, repeat that invocation with `remove` in place of `plan` and append `--plan "$removal_id" --coordinated --shared-owner` using the freshly approved ID. See **Finish shared Git withdrawal** in the 0.5.2 archive guide for the full command.

Check the result against the files. For full removal require `done`, no remaining local bindings and no local profile or adoption journal. If another selection remains, confirm both hooks and the common record survive and exercise both events there. After the final selection, verify both slots are free and the common record is gone. Check retained project materials, unrelated hooks and actual client settings.

A direct version switch involving three distinct releases is unsupported. For a new shared setup, activate 0.5.2 separately with an independent common interpreter running the same version. Before resuming work, verify the selected Git and client checks with an allowed case, a refusal and a corrected retry.

## Linked worktrees in the preview

The following setup examples use the 0.5.2 `--shared-python` selection. For interrupted removal with older materials, use **Finish shared Git withdrawal** above. Keep the published 0.2.0 recovery procedure separate. Use the verified 0.5.2 installation, original selection, trusted common interpreter and any required client inventory from [installation](installation.md). Pause other writers, commits and worktree changes across the repository.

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

## Checkout inspection

Graphvon 0.5.2 can inspect a checkout offline from a second, healthy installation. The published 0.2.0 preview lacks this operation. Keep using its own release instructions for changes. In a fresh shell, set `project` to the receiving Git root and `venv` to the healthy 0.5.2 installation's absolute environment path. Keep the original environment path for maintenance.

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

For optional operator evidence, use the event format in “Recover a missing check” with the **inspection** `binding` and repeat the same inspection inputs with `--observations "$observations"`. Inspection also accepts `inactive` and `failed`. To report client state, add a top-level `client` object with the exact `source` and `definition_sha256` from one registration and the boolean `enabled` and `trusted` values you observed. This records an observation only in the output. Unmatched bindings, including those from `verify`, are historical. A current report still covers only the named examples.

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
0.4.0 or 0.4.1 installation with the manual handoff options in the archive guide. Keep both
installations for return.
