# Graphvon 0.6.0

Graphvon helps a team turn a request into a task, choose project checks and leave a result another contributor can verify.

Once the publisher confirms `v0.6.0` and all three assets are available, choose `--stable 0.6.0` for the exact version in these [release notes](../releases/active-projects.md). An unversioned `--stable` request can select a later release. The seven versions through 0.5.2 remain previews.

<a id="obtain-a-release-for-git-checks"></a>

## Start a new project

Follow [installation without a source checkout](../guide/installation.md#start-060-without-a-source-checkout) for a local Linux Git project with one worktree and free default hook slots. Use Bash, Git with `git hook run`, tar, sha256sum, cmp, uv, Python 3.11 or later and a trusted PyYAML source. Online downloads need authenticated GitHub CLI read access.

Check the `v0.6.0` record and its three assets, `graphvon-0.6.0.tar`, `graphvon-0.6.0.tar.sha256` and `graphvon-0.6.0-py3-none-any.whl`. Keep the full `gh api` response for offline use. Verify the archive against **Archive SHA-256** before extraction. Check the manifest and full **Source revision**. Compare both wheels with **Wheel SHA-256** under **Verified inputs**. Use `cmp` to confirm the downloaded wheel matches the one in the tar. Stop if an input is missing or differs.

The [short starter](../guide/installation.md#short-source-free-starter) uses `uv tool run` with a verified wheel, `--stable 0.6.0 --starter` and the local record and supply. Preview before adding `--apply`. The starter includes the method, Git pair, skills and templates. Use `--git` for just the method and Git pair or `--profile` for the project's own selection with that pair. Codex requires separate review and activation. To retain local forms or skills, [choose the checks your project uses](../guide/installation.md#choose-the-checks-your-project-uses).

## How do I know a check ran?

If the first Git check blocks because the method is missing from the index, review and stage only approved inputs, including the notice. Retry with `git hook run pre-commit`. Check the loaded handler and both Git events. An explicit run leaves automatic invocation unconfirmed. [Check what actually ran](../guide/installation.md#did-the-hook-run) with an allowed case, a refusal before effect and a corrected retry.

## Update an existing project

[Preview the switch from 0.5.2 or 0.5.1 and plan the offline return](../guide/maintenance.md#operate-and-return-from-060). Keep the original preview’s release record with its original installation. Verify the original installation, project choices, interpreters and recovery supplies. A pinned checkout can compare release metadata with `--check-update`. A direct installation needs its original bundle, Python, trusted record and profile.

For 0.5.0, go through the published 0.5.1 preview. Use the verified 0.6.0 `graphvon-obtain --switch` entry with PyYAML in both directions. The original 0.5.1 client requires matching reader modes. Verify each step before the next.

Preview `--switch --stable 0.6.0` and review the plan before adding `--coordinated`. Keep both installations. Check every selected worktree and client after switching and again after returning to the original preview with `--preview 0.5.2` or `--preview 0.5.1`. Preview another forward switch with the retained pin. A shared Git executor may have a third version. Supply its own `--shared-python` and `--shared-bundle` in both directions and check neighboring worktrees. Changing the user-level command with `--global-tool` leaves each project's pin unchanged.

If `--switch` reports `switch waiting`, wait for the same process or press Ctrl-C and wait for it to exit. Keep both installations and recovery records. A change may already have taken effect. With shared hooks, compare the local and common records before retrying. A passing neighbor cannot confirm this checkout’s recovery.

## Checkout inspection

After interruption, inspect the actual effect and finish a pending switch before returning. [Checkout inspection](../guide/maintenance.md#checkout-inspection) can help separate a missing definition, a stale process and a missed event. Compare existing and fresh sessions. Version 3 of the inspection report can flag missing automatic checks even when both sessions omit the same planned case. Confirm the effect in each actual client. Follow [timeout guidance](../guide/maintenance.md#maintain-selected-timeouts) for the default 6-second preflight budget and each handler's separate client timeout.

## Continue someone else's task

Begin with the project's current requirement and decision. From the installation archive, open **Resume from a user outcome** in `.agents/skills/graphvon-documentation/SKILL.md`. Verify who needs the result and where they can see it. A recent handoff may rely on a superseded decision. Check what the recipient still needs, even when the plan and report agree. If a reply was lost, inspect the recipient's state before repeating work. Check current priority and permission separately.

## Try the priority check

[Try the priority check](../guide/installation.md#check-the-plan-before-review) with an omitted action and a review addressed to the wrong recipient. Keep the owner's order intact while removing the action that opens the earlier report. Look for `missing_action`, restore the plan and check the independent review against the original request. The comparison uses supplied data and cannot assign work.

When comparing costs, check the scope and gaps in both reports. A review can be missing from both, leaving its repeat count unknown.

The separate `graphvon.dispatch` library needs a running or recovered application. Reservations apply only to cooperating senders sharing the same verified local database and consistent worker and target identifiers. A reservation grants no authority. After interruption, inspect the recipient's actual result. Keep uncertain attempts reserved until reconciled. After a full exit, restore the client before continuing.

Before delivery, the coordinator checks every current criterion independently of the plan and report. The caller must run `require-completion` with current version 2 delivery inputs and honor any hold before acting. A legacy `completion` report and a Stop continuation after a visible message cannot establish that control.

<a id="graphvon-052-preview"></a>

<a id="graphvon-051-preview"></a>

<a id="graphvon-050-preview"></a>

<a id="graphvon-041-preview"></a>

## Earlier previews

If the last shared withdrawal left a local profile after both hooks disappeared, pause commits across the worktrees. Keep the original interpreters, profile and journal. The [earlier withdrawal procedure](../guide/maintenance.md#finish-shared-git-withdrawal) covers only an original 0.4.1 or 0.5.0 selection with its recorded 0.4.0 shared executor. For other cases, review the state with the owners using the matching client and supplies.

- For a direct 0.4.0 or 0.4.1 installation, [preview recovery on its original checkout path](../guide/maintenance.md#recover-the-original-040-installation-in-place). Keep the original evidence and review a separate acceptance request before binding current files.
- For a 0.3.0 installation, [review withdrawal or reuse](../guide/maintenance.md#withdraw-the-entrys-selection) with the owners. Retain the installation while any consumer depends on it.

## Original 0.2.0 preview and commands

For the public [Graphvon 0.2.0 installation preview](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v0.2.0), use `graphvon-0.2.0.tar` and `graphvon-0.2.0.tar.sha256`. The [first release notes](../releases/first-release.md) and [original manual installation](../guide/installation.md#original-020-manual-installation) describe that bundle's wheel, notice, storage requirements and limits. Use the original client for recovery.
