# Graphvon 0.6.2a6 preview

<a id="graphvon-062a5-preview"></a>

<a id="graphvon-062a4-preview-candidate"></a>

<a id="graphvon-062a3-preview"></a>

<a id="graphvon-062a2-preview"></a>

<a id="graphvon-062a1-preview"></a>

## What is Graphvon?

Graphvon is a working method and a toolkit for teams. It helps you turn a request into a result someone can check, even when the plan changes or another person takes over.

[Try one task without installing anything](#try-one-task) · [Choose a check](#choose-a-check) · [Install stable 0.6.1](#start-a-new-project) · [Update a project](#update-an-existing-project) · [Read the Alpha 6 notes](../releases/active-projects.md)

## Explore the guide

- [Start with a task](start/index.md) and choose what to install, if anything.
- [Learn the method](method/index.md) for preserving the original request when you split work.
- [Run and verify work](work/index.md). See what a missing step looks like and how to check a handoff.
- [Connect project checks](integrate/index.md) to Git, Codex or the service that sends work.
- [Operate an existing project](../guide/maintenance.md) and [diagnose a missing check](operate/troubleshoot.md).
- [Find a command or symptom](reference/index.md) and see what it can change.
- [Choose a release](releases/index.md) and check the return path before switching.

## Try one task

An analyst asks you to keep the original currency visible when someone reopens a cost report or exports it. Opening a report must leave the saved file unchanged. The team supports both the current and the previous file format.

A developer saves a new report in euros, reopens it and exports it. Both views show EUR. Every check in the plan passes. **Would you accept the change?**

Take a note and list what the analyst still needs. Then compare it with these example observations.

| Saved report | On screen | In the export |
| --- | --- | --- |
| Current format | EUR | EUR |
| Previous format | EUR | Missing |

The earlier export has lost its currency. Keep the successful checks. Add the earlier report to the export test. Even after all four cells show EUR, one promise remains open.

**Check the files.** Keep a copy of each original. Open each report in the reporting application without saving. Compare it byte for byte with its copy. Record both comparisons alongside the four observations. These results cover the two files you checked. Now try a report saved in GBP. If the screen or export still says EUR, the application may be showing a fixed label instead of reading the saved currency.

This is the first Graphvon practice you can use today. Recover the obligations from the request before reviewing the plan. Comparing a plan with a report will miss a case that both omit.

## Choose a check

- **Plan and delegate.** Separate independent tasks and tell the reviewer which result each should prove. [Try removing a planned action](../guide/installation.md#check-the-plan-before-review) to see how a missing step is reported.
- **Hand work over.** Give the next person the request, the last verified result and the open questions. [Resume an existing task](#continue-someone-elses-task) without replaying an action whose outcome is still unknown.
- **Check evidence.** A command can compare supplied records with a separate list of obligations. A reviewer still needs to decide whether each observation proves its claim. [Explore the checks before delivery](../releases/active-projects.md#required-completion-and-optional-reports).
- **Connect a project.** Choose the methods, skills, templates and Git or Codex checks your team needs. [Observe a real event](../guide/installation.md#did-the-hook-run) before relying on automatic enforcement.
- **Improve a practice.** Keep the earlier report as a regression case. On the next change, record what the extra check catches, how much time it costs and whether it holds up unrelated work. [Review the project's choices](../releases/active-projects.md#priorities-and-project-choices).

## What to check in Alpha 6

When a team chooses to keep or change a check, [record the reason](method/practices.md#review-a-local-practice-decision). Verify that a required review affects the right [reservation](integrate/service-review.md#check-a-local-reservation). Compare the outcome and cost on the next similar task. Feedback collection can stay off.

Before changing a working installation, [check each provider](../guide/maintenance.md#active-provider). If a Git event changed the installation, [inspect it before switching](operate/interruption.md#managed-cache).

## What to check in Alpha 5

After a Git push, does the installation still verify? Do the [recorded version and active providers](operate/manage.md) agree? If a check missed a problem, [confirm the effect on the recipient](work/feedback.md#useful-note) before leaving a note. Local collection remains optional.

<a id="changes-in-the-alpha-4-candidate"></a>

## Changes in Alpha 4

[Manage local projects together](operate/manage.md) while keeping permission and recovery decisions with each project. If one checkout still has unobserved checks, keep that result open.

## Optional project feedback

In [Alpha 3](releases/alpha-0.6.2a3.md), a project can [review slow checks and report missed problems](work/feedback.md). Collection is off by default. Each project decides separately whether to record local events or make a summary available for review.

## Choose a release

**Stable installation.** Choose `--stable 0.6.1` to stay on Graphvon 0.6.1. A bare `--stable` can select a later stable release. The seven versions through 0.5.2 remain previews.

**Alpha trial.** For [Alpha 6](releases/alpha-0.6.2a6.md), verify the `v0.6.2a6` release record, archive, checksum and wheel. Check for `draft: false` and `prerelease: true`. Read the [release notes](../releases/active-projects.md) before testing. From a settled 0.6.1 pin with only the supplied Git pair, use the verified 0.6.2a6 client to preview `--switch --preview 0.6.2a6`. Keep both installations and each release's verified files. After the trial, use the same client to preview `--switch --stable 0.6.1`. Review each plan separately and verify the selected checks after each change.

Keep the [Alpha 5](releases/alpha-0.6.2a5.md), [Alpha 4](releases/alpha-0.6.2a4.md) and [Alpha 3](releases/alpha-0.6.2a3.md) guides with their own files. If you started with an Alpha 5 pin, [review the return to Alpha 5](../guide/maintenance.md#return-from-an-alpha-6-trial-to-alpha-5). For a return from Alpha 5 to an intact Alpha 4 pin with a separate send hook, [check which provider will handle the next push](../guide/maintenance.md#return-from-an-alpha-5-trial-to-alpha-4).

<a id="graphvon-061"></a>

<a id="obtain-a-release-for-git-checks"></a>

## Start a new project

Follow [installation without a source checkout](../guide/installation.md#start-061-without-a-source-checkout) for a local Linux Git project with one worktree and free default hook slots. Use Bash, Git with `git hook run`, tar, sha256sum, cmp, uv, Python 3.11 or later and a trusted PyYAML source. Online downloads need authenticated GitHub CLI read access.

Check the `v0.6.1` record and its three assets, `graphvon-0.6.1.tar`, `graphvon-0.6.1.tar.sha256` and `graphvon-0.6.1-py3-none-any.whl`. Keep the full `gh api` response for offline use. Verify the archive against **Archive SHA-256** before extraction. Check the manifest and full **Source revision**. Compare both wheels with **Wheel SHA-256** under **Verified inputs**. Use `cmp` to confirm the downloaded wheel matches the one in the tar. Stop if an input is missing or differs.

The [short starter](../guide/installation.md#short-source-free-starter) uses `uv tool run` with a verified wheel, `--stable 0.6.1 --starter` and the local record and supply. Preview before adding `--apply`. The starter includes the method, Git pair, skills and templates. Use `--git` for just the method and Git pair or `--profile` for the project's own selection with that pair. Codex requires separate review and activation. To retain local forms or skills, [choose the checks your project uses](../guide/installation.md#choose-the-checks-your-project-uses).

## How do I know a check ran?

If the first Git check blocks because the method is missing from the index, review and stage only approved inputs, including the notice. Retry with `git hook run pre-commit`. Check the loaded handler and both Git events. An explicit run leaves automatic invocation unconfirmed. [Check what actually ran](../guide/installation.md#did-the-hook-run) with an allowed case, a refusal before effect and a corrected retry.

## Update an existing project

[Preview an ordered migration to 0.6.1](../guide/maintenance.md#ordered-migrations-to-061) from a settled version 2 installation with the supplied Git pair. Keep the original release record, project choices, interpreters and recovery supplies. For a pin, compare metadata with `--check-update`. A direct installation needs its original bundle, Python, trusted record and profile.

For example, from 0.5.0 select 0.6.1 once. Check the intermediate states in `plan.migration_path`. You do not need to install the intervening releases.

Preview `--switch --stable 0.6.1` and review the plan before adding `--coordinated`. Keep both installations. Check each selected worktree and client after switching and again after any return. For offline return, keep the 0.6.1 launcher and select the original channel and version, for example `--stable 0.6.0`, `--preview 0.5.2` or `--preview 0.5.1`. Preview another forward switch with the retained pin. A shared Git executor may have a third version. Supply its own `--shared-python` and `--shared-bundle` in both directions and check neighboring worktrees.

To [review all selected providers](../guide/maintenance.md#upgrade-all-selected-project-providers), use `--full-upgrade` with the project's requirements and client inventory. Check the actual commands, Git hooks, client actions, method and local materials. A new project pin can coexist with an older provider. Check pending actions and approved exceptions with their owners. Verify that all required handlers acted on the same attempt and check the effect at the recipient independently of the report. Changing the user command with `--global-tool` leaves each project's pin unchanged.

If `--switch` reports `switch waiting`, wait for the same process or press Ctrl-C and wait for it to exit. Keep both installations and recovery records. A change may already have taken effect. With shared hooks, compare the local and common records before retrying. A passing neighbor cannot confirm this checkout’s recovery.

## Checkout inspection

After interruption, inspect the actual effect and finish a pending switch before returning. [Checkout inspection](../guide/maintenance.md#checkout-inspection) can help separate a missing definition, a stale process and a missed event. Compare existing and fresh sessions. Version 3 of the inspection report can flag missing automatic checks even when both sessions omit the same planned case. Confirm the effect in each actual client. Follow [timeout guidance](../guide/maintenance.md#maintain-selected-timeouts) for the default 6-second preflight budget and each handler's separate client timeout.

## Continue someone else's task

Begin with the project's current requirement and decision. From the installation archive, open **Resume from a user outcome** in `.agents/skills/graphvon-documentation/SKILL.md`. Verify who needs the result and where they can see it. A recent handoff may rely on a superseded decision. Check what the recipient still needs, even when the plan and report agree. If a reply was lost, inspect the recipient's state before repeating work. Check current priority and permission separately.

## Try the priority check

[Try the priority check](../guide/installation.md#check-the-plan-before-review) with an omitted action and a review addressed to the wrong recipient. Keep the owner's order intact while removing the action that opens the earlier report. Look for `missing_action`, restore the plan and check the independent review against the original request. The comparison uses supplied data and cannot assign work.

When comparing costs, check the scope and gaps in both reports. A review can be missing from both, leaving its repeat count unknown.

The separate `graphvon.dispatch` library needs a running or recovered application. Reservations apply only to cooperating senders sharing the same verified local database and consistent worker and target identifiers. A reservation grants no authority. After interruption, inspect the recipient's actual result. Keep uncertain attempts reserved until reconciled. After a full exit, restore the client before continuing.

Before delivery, the coordinator checks every current criterion independently of the plan and report. The caller must run `graphvon-evidence require-completion` with the [current delivery inputs](../guide/installation.md#start-061-without-a-source-checkout) and honor any hold before acting. A legacy `completion` report and a Stop continuation after a visible message cannot establish that control.

## Graphvon 0.6.0

For the [earlier stable installation](../guide/installation.md#start-060-without-a-source-checkout), keep its original files and [0.6.0 update procedure](../guide/maintenance.md#operate-and-return-from-060). For a 0.6.0 target from 0.5.0, go through the published 0.5.1 preview. Use the verified 0.6.0 `graphvon-obtain --switch` entry with PyYAML in both directions. The original 0.5.1 client requires matching reader modes. Verify each step before the next.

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
