# Graphvon 0.6.2a6 Alpha

<a id="graphvon"></a>

Graphvon helps a team turn a request into a task, choose checks and leave a result another contributor can verify. A new project can try the starter practices. An established project can fill one gap and keep its working checks.

Graphvon 0.6.1 is the stable release. Choose `--stable 0.6.1` to install that exact version. A bare `--stable` can select a later stable release.

Alpha 6 is an opt-in preview. [Try Alpha 6](#try-the-alpha-preview) with `--preview 0.6.2a6` and its verified release files. For Alpha 5, use `--preview 0.6.2a5` with its own kit.

Version 0.6.0 remains an earlier stable release. All seven previews through 0.5.2 retain their original tags and channels. Installing a new launcher leaves each project's release selection in place.

**Manage local projects.** Since Alpha 4, `graphvon-obtain manage` lets you inspect a group and review one plan before changing any selection. Each checkout grants its own permissions. Keep pending effects visible per project. See [Manage selected projects locally](release/README.md#manage-selected-projects-locally).

**Feedback is off by default.** Since Alpha 3, a team can keep observations for one checkout outside its working tree, see which operation took time and explain a missed outcome to a reviewer offline. Each handoff requires a preview and approval. A shared description is written separately from the private note. Read [Optional project feedback](release/README.md#optional-project-feedback) before enabling it. A normal install, update or check needs no participation.

**Investigate a significant outcome.** Ask the coordinator or another investigator to compare the actual result with the original request. The coordinator verifies the finding. If local feedback is enabled and authorized, record a useful note even if no matching event was retained. Identify rehearsals separately. The [method guide](docs/method/README.md#investigate-a-significant-outcome-before-recording-feedback) explains when to revisit a practice.

**Review a project practice.** If your project requires a review, [record the decision](docs/method/README.md#review-a-local-practice-decision) with its owner, an alternative and a reason to keep or change the practice. Check the next comparable case and a valid case that should still pass. Feedback collection can stay off.

- **New project** — [Preview the installation](#installation) and see a Git check refuse an incomplete change.
- **Existing installation** — [Switch a pinned checkout](#switch-a-pinned-checkout) or [review all selected providers](release/README.md#upgrade-the-selected-project).
- **Returning contributor** — [Resume from a user outcome](.agents/skills/graphvon-documentation/SKILL.md#resume-from-a-user-outcome) to find the current decision, last confirmed effect and next permitted step.

## Installation

Start in a local Linux Git project with one worktree and free default hook slots. Use Bash, Git with `git hook run`, tar, sha256sum, cmp, Python 3.11 or later and uv. Have authenticated GitHub CLI read access for downloads and a trusted source of compatible PyYAML wheels. Check the [storage and coordination requirements](release/README.md#check-storage-and-coordinate-writers). No Graphvon source checkout or global installation is required.

1. Open the release record for `v0.6.1` in `YuriyKrasilnikov/graphvon-kit`. Stop if the record or required files are unavailable. Follow [Bootstrap an exact stable release with standard tools](release/README.md#bootstrap-an-exact-stable-release-with-standard-tools). GitHub source snapshots omit the built wheel.
2. [Save the REST release record](release/README.md#save-the-rest-release-record) at a fresh absolute path in the initial download directory. Keep the full `gh api` response. The `gh release view --json` display cannot supply `--record`. Check the publisher, `tag_name`, assets and **Verified inputs**. Both `draft` and `prerelease` must be false.
3. Download `graphvon-0.6.1.tar`, `graphvon-0.6.1.tar.sha256` and `graphvon-0.6.1-py3-none-any.whl`. Compare the checksum and tar with **Archive SHA-256** before extraction. Check the manifest version, full **Source revision** and every listed file. Verify the separate launcher wheel and the wheel in the archive against **Wheel SHA-256**. Use `cmp` to confirm the two wheels match byte for byte. Stop on any mismatch.
4. Set `python_executable` to the chosen Python, `wheel` to the verified launcher wheel and `record` to the saved REST file. Set `supply` to the directory with the tar, checksum and compatible dependency wheels. Use absolute paths.

From the receiving Git root, [launch the trusted wheel](release/README.md#launch-the-trusted-wheel-without-a-global-installation) to preview the starter.

```bash
UV_FIND_LINKS="$supply" UV_NO_INDEX=1 \
  uv tool run --offline --no-config --no-python-downloads \
    --python "$python_executable" --from "$wheel" \
    graphvon-obtain --stable 0.6.1 --starter \
    --record "$record" --offline "$supply"
```

Review the receiving project, notice, method, files, hooks, interpreter and recovery plan. Preview can prepare private installation files. The project and its active selection should stay unchanged. Choose one selection before applying.

| Option | What the project gets |
| --- | --- |
| `--starter` | Method, both Git checks, two skills and all template roles. Codex stays disabled. |
| `--git` | Method and both Git checks, without skills or templates. |
| `--profile "$profile"` | The project's reviewed selection with the supplied Git pair. Include the applicable `--codex-settings` inventory for separately approved client integration. |

For a single event, a reviewed local handler or a client alone, use [direct adoption](release/README.md#install-and-preview). The Python package and Graphvon material in all seven companion groups share the MIT terms in `LICENSE`. Keep the copyright and permission notice in `.graphvon/GRAPHVON-LICENSE` with copies or substantial portions, including adaptations. Your project and third-party dependencies keep their own licenses.

### Did the check run?

Coordinate with the other writers, repeat the chosen command with `--apply` and type `apply` only after approval of the displayed plan. Press Enter to cancel. [Run the first check](release/README.md#review-and-run-the-first-check). The entry stages nothing. If `pre-commit` refuses because required files are missing from the index, inspect the installed pair and stage only approved inputs, including the method and notice. Retry with `git hook run pre-commit` and look for `graphvon pre-commit: passed`. Set `message` to an approved message file’s absolute path. Run `git hook run commit-msg -- "$message"` and confirm the selected handler’s decision.

Help confirms the command loads. A `prepared` result describes setup. To check execution, start with the event the project requires. Match each event to the selected handler, loaded version, interpreter, decision and actual effect. In a disposable copy, try an allowed change, a refusal before the change and a corrected retry. A successful manual run can coexist with a missed automatic invocation.

For Codex, check `/hooks` in the existing and a fresh session. Confirm trust and activation for the selected handlers. Check `graphvon.ai_docs` separately from any `graphvon-preflight` assignment check. If a handler was skipped, use [checkout inspection](release/README.md#checkout-inspection) with its owner and repeat the cases after repair. For automatic `PreToolUse` checks, record the required cases before testing. Version 3 of the inspection report compares that plan with reported effects. Verify actual enforcement in the client separately. Keep local paths and diagnostics private.

Use the project's requirements, decisions and working checks. The [method starter](docs/method/README.md) offers proposals. A first local task needs no remote or Issue unless the project requires one. Resolve the chosen skills and forms by role and path. Try `$graphvon-adopt Help me tell whether a check ran`. Invoke `$graphvon-documentation` to trace the answer to the instructions a teammate will follow. Verify the result against a disconnected handler.

## Try the alpha preview

Keep each release's inputs separate. If a managed installation changed after a Git operation, [inspect the send hook](release/README.md#protect-the-installation-used-for-git-checks) first. For an affected Alpha 4 pin, [review the recovery conditions](release/README.md#review-an-affected-alpha-4-pin-with-alpha-6) before considering a switch.

For a new project, [preview the Alpha 6 starter](release/README.md#verify-the-062a6-alpha). A first installation has no earlier pin to restore. If you already have a settled Alpha 5 pin, [review the Alpha 5 return procedure](release/README.md#verify-the-062a5-alpha) and keep the verified Alpha 6 client for both directions.

The Alpha supports a verified upgrade from 0.6.1 on supported Linux storage that lacks directory creation times. This example tests the switch and an offline return. Start with one worktree, a settled 0.6.1 pin and the supplied private Git pair. Keep the same project selection and base Python. For a shared executor or additional providers, first [review all selected providers](release/README.md#upgrade-the-selected-project).

1. [Bootstrap an exact preview with standard tools](release/README.md#bootstrap-an-exact-preview-with-standard-tools). Require the published `v0.6.2a6` record with `draft: false` and `prerelease: true`. Verify `graphvon-0.6.2a6.tar`, `graphvon-0.6.2a6.tar.sha256` and `graphvon-0.6.2a6-py3-none-any.whl` against that release. Compare the two copies of the wheel byte for byte. Stop on any missing input or mismatch.
2. Set `alpha_python` to the absolute path of the Python interpreter in the verified 0.6.2a6 environment. Use this client in both directions. Keep separate absolute paths to each full REST record (`alpha_record`, `stable_record`) and each directory containing its archive, checksum and dependency wheels (`alpha_supply`, `stable_supply`). The `v0.6.1` record must have both `draft` and `prerelease` set to false.
3. [Check storage and coordinate writers](release/README.md#check-storage-and-coordinate-writers). From the original Git root, preview the switch.

```bash
"$alpha_python" -I -B -m graphvon.obtain --switch --preview 0.6.2a6 \
  --record "$alpha_record" --offline "$alpha_supply"
```

Review the source, target, interpreters and proposed file changes. To proceed with approval, repeat with `--coordinated` and type `switch` only for the reviewed plan. Keep both installations. Verify the active release and both Git decisions. If interrupted, [resolve the pending change](#resume-an-interrupted-change) before switching direction.

After the alpha switch has finished, preview the return to the retained stable installation.

```bash
"$alpha_python" -I -B -m graphvon.obtain --switch --stable 0.6.1 \
  --record "$stable_record" --offline "$stable_supply"
```

Review and approve the return separately. Confirm the active version is 0.6.1, both Git checks run and the project's own files and settings are intact.

## Try the priority check

An analyst needs an older report to show the same currency in preview and export. A plan that tests only newly saved files could pass every check and still lose the currency on the older report. Before reviewing the plan, use the original request and any approved changes to identify the result the analyst needs.

1. Open the [saved-report example](docs/method/README.md#check-priorities-and-learn-from-a-missed-case) in the extracted archive. Save the version 1 examples as `order.json` and `state.json` in a private directory. Keep the owner's order separate from the plan.
2. Use `graphvon-evidence` from a verified 0.6.1 installation. The starter leaves global commands unchanged. For a separate environment follow **Install and preview** in the archive guide, then use the absolute path to its `bin/graphvon-evidence`.
3. Run both commands separately from the example directory.

```bash
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json" --basis
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json"
```

Save the first command's `basis` value. The second should report `incomplete` with exit 1. In a trial copy, remove the `open` action from the plan alone. Repeat the second command. Look for `missing_action` and an investigation in `learning.proposals`. Restore the plan and add both example observations with the original basis. Expect `complete` with exit 0. Changing the review recipient should give `incomplete` again. Invalid input gives exit 2.

Compare the proposed work with the owner's priorities, occupied workers, original write targets and independent review needs. Changing the priority or reaching an estimated finish time cannot release an active writer. Check any proposed improvement with the rule owner. The command analyzes supplied data on demand. It cannot reserve a worker, send an assignment or accept a result. Repeat the comparison after changes and at each decision the project selects.

When comparing costs, check which assignments the earlier proposal included. A review already on hold can be outside that set. A zero count for the proposal leaves repeats of that review unknown. Check both reports for gaps before claiming a saving. The method guide explains how to compare the counts with the observed work.

For direct assignments, see **Run and resume direct assignments in a local client** in `docs/method/README.md`. The separate `graphvon.dispatch` library needs a running or recovered application to supply current permissions, stop controls and recipient observations. It starts no background worker. Reservations cover only cooperating senders using the same independently verified local database and consistent worker and target identifiers. They grant no authority. After a lost reply, inspect the actual recipient's state. Retry only after confirming the effect is absent, prior senders and writers have stopped, late delivery is ruled out and the new attempt is authorized.

## Choose the project's practice and retain the handoff

Start with the current requirement and decision. A recent summary may describe an older rule. Before committing effort or ruling out an option, check which choices the requester left open. Ask what could still go wrong for the recipient if every planned check passed. Record who chose the rule, why it applies, what could change it and where the next person can check the result. Share only what that role may use. Recheck priority and permission on return. Reuse confirmed results and keep unresolved actions with their owner and retry condition.

Before delivery, [check the original outcome and recipient](docs/method/README.md#finish-each-issue-and-account-for-branches) against independently recovered obligations. The coordinator checks every criterion, including already closed Issues. Verify the result where the recipient uses it, especially the case the plan could have missed. Personal acceptance applies only when requested and remains separate.

The caller must run [required completion](docs/method/README.md#required-completion-before-delivery) with version 2 inputs, current sources and policy, a separate delivery inventory and its approved digest. Set `GRAPHVON_COMPLETION_INVENTORY` and `GRAPHVON_COMPLETION_INVENTORY_SHA256` to that inventory’s absolute path and approved digest. Set `completion_input` to the absolute path of the submission. Run `graphvon-evidence require-completion --input "$completion_input"` with the two inventory variables in its environment. Verify the caller honors a hold before acting. A successful legacy `completion` comparison is insufficient. Stop can request continuation after a message is visible. It cannot retract that message.

## Obtain a release for Git checks

Keep the launcher (`entry`), the receiving `project`, its selected `release` and `python`, and the requested target distinct. A user-level `--global-tool` change leaves project pins unchanged. Compare the resolved commands in existing and fresh shells. An empty stable channel never selects a preview. Use an [exact preview](release/README.md#bootstrap-an-exact-preview-with-standard-tools) only when that is the intended release.

When changing the user command, keep the trusted release record available through the final checks. For an offline `--global-tool` change with `--tool-wheel`, keep the verified wheel at the same absolute path as well. If selection is unconfirmed, the previous command may already have been replaced. Check `uv tool list` and the commands a fresh shell resolves. Restore verified inputs and preview again before retrying.

Choose `--switch` to move a checkout to one target. For a project-wide review, start with [Upgrade the selected project](release/README.md#upgrade-the-selected-project) and preview `--full-upgrade` with the project's requirements and client inventory. A checkout can use the target while a shared Git hook still uses an earlier interpreter. Review `pending`, `coverage_gaps` and any approved exceptions. Confirm the required actions in the current and fresh clients. In each client match the handlers’ decisions to the same attempt and its actual effect. Matching example names alone cannot establish this.

For the examples below, use a verified 0.6.1 `graphvon-obtain` from a trusted environment or prefix each invocation with the same offline uv launcher shown above. Use the original Git root. Keep the cache outside the project, Git directory and private installation. A repeat must match the original checkout and selection. A different repository at the same path gets its own environment. Confirm the actual launcher and interpreter in a fresh shell.

### Switch a pinned checkout

This example moves a pinned 0.5.2 project to 0.6.1 and back. It assumes a settled version 2 adoption, one worktree, the supplied private Git pair, compatible materials, the same base Python and an unchanged selection. Use `record` and `supply` for the verified 0.6.1 target. Set `previous_record` and `previous_supply` to the trusted 0.5.2 record and supply directory. Retain its archive, manifest, interpreter, profile, dependency supply and recovery evidence.

For a **direct 0.5.2 installation without a pin**, skip the metadata command. To bring it under `graphvon-obtain` management, add the original `--from-bundle`, `--from-python`, `--from-record` and `--profile` inputs to the switch. Follow [Preview an ordered switch to 0.6.1](release/README.md#preview-an-ordered-switch-to-061) for that route, active clients and shared worktrees. Include `--codex-settings` for active clients. For an existing common pair, keep its own `--shared-python` and `--shared-bundle` in both directions, including when a third release supplies the checks. Replacing it requires separate coordination with all consumers.

Pause other writers, Git events, client activity and worktree changes through verification. For the pinned example, run the commands separately. Stop on a refusal or unexpected identity.

```bash
graphvon-obtain --check-update --stable 0.6.1 --record "$record" --offline "$supply"
graphvon-obtain --switch --stable 0.6.1 --record "$record" --offline "$supply"
```

The first command compares metadata. For the 0.5.2 preview expect `channel change`. From a verified 0.6.0 stable pin the same request reports `newer`. The second command previews the switch.

Review the source, target, `plan.migration_path`, file changes and each interpreter in `executors`. The 0.6.1 client checks the intervening states without installing the skipped releases. Keep that client for both directions. Each original release needs its own verified archive and manifest. If access, reader content or a binding fails verification, keep the working selection. Restore the affected verified input with its owner and preview again. Do not loosen permissions to make two installations look alike.

Repeat the approved switch with `--coordinated` and type `switch` only for the reviewed plan. A `switched` report with `events: not observed` leaves both checks outstanding. In a fresh shell, use a reviewed index and set `message` to an approved message file's absolute path.

```bash
graphvon-obtain --check-git --stable 0.6.1 --message "$message"
```

This runs both supplied hooks through Git without staging or committing. Look for `observed` and both decisions. In a disposable copy, check each selected rule. With the default subject rule and no document rules, keep a valid index and use a readable message with no subject. Expect `--expect-pre-commit passed --expect-commit-msg blocked`. Expect both decisions to be `blocked` only if a readable staged document also violates a selected blocking rule. Correct the inputs and retry. Use `warning` when the rule calls for it. Unreadable input, wrong bindings, missed handlers and execution failures leave the affected check unconfirmed. Repeat both events after interruption.

To return offline, keep the verified 0.6.1 launcher and preview the original pin. If you started with 0.5.1 or 0.6.0, use that release's own record and supply and replace `--preview 0.5.2` in both commands below with `--preview 0.5.1` or `--stable 0.6.0` respectively.

```bash
graphvon-obtain --switch --preview 0.5.2 --record "$previous_record" --offline "$previous_supply"
```

After reviewing the plan and pausing consumers again, repeat that switch with `--coordinated`. Check both events after the return succeeds.

```bash
graphvon-obtain --check-git --preview 0.5.2 --message "$message"
```

Keep both installations for another forward switch. Once the entry has recorded a pin, omit the manual installation inputs on the next switch. Recheck the selected clients, neighboring worktrees and project decisions in each direction before resuming. Keep later project decisions in force even when returning to an earlier tool.

### Resume an interrupted change

If the project's selection is uncertain, leave it unchanged. For an interrupted direct Codex-only switch from 0.6.0 or 0.6.1 to `0.6.2a1` in linked worktrees, [review recovery with the separate 0.6.2a2 client](release/README.md#recover-a-direct-client-switch-to-062a1). The original target remains `0.6.2a1`.

If `--switch` reports `switch waiting` after 240 seconds, the launcher is still waiting for a final response. Keep both supplies available. Wait for that process or press Ctrl-C to interrupt it. Do not start a second switch.

Pause competing activity and wait for the writer to stop. Check the actual selection and files against the journal, `.switch` receipt and `.versions` directory. A change may already have taken effect. A pin alone cannot establish the active choice. [Resume the same request](release/README.md#resume-interrupted-preparation-or-switching) with its original target, trusted record and applicable direct inputs. Finish any pending switch before requesting a return.

With an existing shared Git pair, compare this checkout’s journal under `graphvon/adoption` in its Git directory with `graphvon-shared/pair/state.json` in the common Git directory. Preserve unfamiliar `.adopt-…` files in place for their owner. The common record may already show the new selection while the local journal still shows a pending switch. Resolve differences before retrying. Verify both Git events in each affected worktree. A passing neighbor cannot confirm this checkout’s recovery.

Keep unknown preparations, changed files and replacement directories with their owners. Matching bytes alone do not establish ownership. Before [withdrawal](release/README.md#withdraw-the-entrys-selection), account for every active user and recovery need. For an interrupted `--withdraw`, use the original release, channel and selection to inspect the surviving receipt. A missing directory alone cannot confirm removal. Preserve any replacement directory. Review `--rebind` with the original trusted record only after confirming full manual removal.

If the last shared withdrawal left a local profile after both hooks disappeared, pause commits and identify the original installation with its owners. Missing hooks cannot enforce a check. The [earlier withdrawal procedure](release/README.md#finish-shared-git-withdrawal) applies only to the last original 0.4.1 or 0.5.0 selection with its recorded 0.4.0 shared executor. For a different selection, including 0.5.1 or 0.5.2, preserve the profile and journal and use the matching client and original supplies to reassess the state before changing it.

<a id="update-a-project-to-050"></a>

<a id="update-a-project-to-052"></a>

<a id="update-a-project-to-051"></a>

## Earlier previews

- **0.5.0** — For a 0.6.1 target, select it directly. For [a 0.6.0 target](release/README.md#switch-to-060-and-return-offline), first switch to `--preview 0.5.1` with its trusted record and supply. Use the verified 0.6.0 `graphvon-obtain --switch` entry with PyYAML between 0.5.0 and 0.5.1 in both directions. The original 0.5.1 client requires matching reader modes. Check each step before proceeding. Keep all three installations for that route and reverse the sequence for return.
- **0.4.0 and 0.4.1** — For an original direct installation on the same path, first distinguish [a shared Git pair after a remount](release/README.md#recover-a-shared-git-pair-after-a-remount) from [a single profile](release/README.md#recover-the-original-040-installation-in-place). The shared procedure needs the 0.6.1 launcher, the original shared interpreter and every selected root. For a single profile use `--recover` with the original `--from-bundle`, `--from-python`, `--profile` and applicable `--codex-settings`. A separate approved `--accept-current PLAN --coordinated` request accepts reviewed current instances as new and retains earlier evidence.
- **0.3.0** — Its wheel lacks `graphvon-obtain`. A newer verified command can select that published preview for a new checkout with `graphvon-obtain --preview 0.3.0 --git`. Use its verified record and supply offline or authenticated GitHub CLI read access online. Review before adding `--apply`. Follow the [pinned pair example](release/README.md#switch-the-pinned-git-pair-and-return) for its update and return.

For compatible direct 0.3.0, 0.4.0 or 0.4.1 installations, preserve the original selection and inputs for return. Those versions cannot read additional project roles or a partial Git event selection. Keep `--recover` separate from a version switch.

## Historical 0.2.0 manual installation

The public [Graphvon 0.2.0 installation preview](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v0.2.0) has its own procedure. Download `graphvon-0.2.0.tar` and `graphvon-0.2.0.tar.sha256` for that version. The tar contains the wheel and companion files. GitHub's source snapshots lack the built wheel.

Use **Verified inputs** on that release and follow its archive guide (`release/README.md` in the tar). Check the archive SHA-256 before unpacking, then the manifest version, source revision and wheel SHA-256 before installing. Stop on any mismatch. Install the named wheel in a fresh environment. No Graphvon checkout or contributor setup is needed.

Use a local Linux Git project, Bash, tar, sha256sum, uv and Python 3.11 or later. Use the Codex CLI for the client checks. The original 0.2.0 route requires `O_TMPFILE` and `linkat` through `/proc/self/fd` on both the project and Git directory filesystems. Check each release's archive guide for its storage requirements.

Preview the setup from your Git root, even before the first commit. Use the archive guide's absolute paths for `python` and `bundle`.

```bash
"$python" -I -B -m graphvon.adopt plan --bundle "$bundle"
```

Expect no project changes. This read-only preview omits the Codex settings inventory and cannot confirm filesystem support for writes. Leave shared hook slots with their owner. Follow the guide to review the configured plan and prerequisites.

Before setup, coordinate with other editors so their writes cannot overlap yours. Matching bytes alone do not prove ownership. Hold removal if ownership is uncertain. Apply only approved items with the current `plan_id`. Keep the bundle and inputs for recovery.

**First guide copy.** On a fresh setup, get approval for both the notice and the template before using `--only license --only template:guide`. If only the template is approved, stop. A later copy can omit `--only license` when a fresh preview shows the notice already bound and unchanged.

For removal or restoration, keep the private installation and follow [Use the original 0.2.0 client](release/README.md#use-the-original-020-client).

## Checkout inspection

Graphvon 0.6.1 retains the per-handler diagnostics introduced in 0.6.0 for `inspect`. The published 0.2.0 preview uses the earlier `plan` and `verify` commands. Check each interpreter and its installed version before inspection.

From the receiving Git root, set `venv` to the absolute path of a healthy 0.6.1 environment. The original bundle and interpreter can be missing.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt inspect
```

Keep this local report private. Compare `inspector.python` with the `provider.python` for each recognized Git hook. An inactive checkout can still depend on a shared interpreter to report inactivity. Check `profile.inputs` for missing or changed method inputs. A stable reading can show missing dependencies or unknown ownership. Use `inspect --observations FILE` with [version 2 process observations](release/README.md#checkout-inspection) for the current binding or version 3 to compare required automatic cases. Check each process separately. A manual invocation leaves the automatic case open. After a binding change, save a new plan and repeat the affected cases.

<a id="changes-in-041"></a>

## Preflight settings introduced in 0.4.1

The 0.5.2 preflight fix is included. A recognized GitHub GET interruption (EOF) allows one retry within the time remaining. Both complete observations must agree.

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

<a id="verify-the-published-wheel"></a>

## Build the wheel from a source checkout

For a local source build, keep the output separate from the published installation. Check the source revision, Python interpreter, dependencies and build backend. A local wheel can have the same version as the published wheel and different contents. For the installation procedure above, use the release wheel and verify it against **Wheel SHA-256**.
