# Resume an interrupted change

Before you retry, find the last effect that reached the checkout. A lost response can leave the new files in place while the journal still lists an unfinished operation.

## The switch is still waiting

A `switch waiting` notice reports the phase, target and process ID after 240 seconds without a final response from the transition process. Progress is unknown. Wait for the result or interrupt once and wait for the writer to exit. Keep Git events and competing writers paused. Never start a second switch while the first is running.

## Compare the pin, preparation and project

Keep both installations, the adoption journal, pins, `.versions` directory, `.switch` receipt and any `.upgrade` receipt. [Inspect the active provider](../guide/maintenance.md#active-provider) at the original root. Compare the recorded target with the actual files and registrations.

For example, a manager may retain a 0.5.1 pin and a preparation for 0.6.0 while the project journal records a direct installation of 0.6.2a1. Following an old retry message could select the wrong destination. Alpha 2 and Alpha 3 keep `--check-update` unavailable on this conflict. When the command can verify both private Git launchers, it reports their configured interpreter. Check execution separately. Preserve the working version and reconcile the discrepancy with the installation owner.

If the operation still matches, [review the original switch](../guide/maintenance.md#resume-an-entry-switch-or-return) with its exact channel, record, selection and participants. For a full upgrade, keep the same ownership inputs. Check what remains before approving any work. Once settled, [verify the selection and return path](switch.md). For an [interrupted withdrawal](withdraw.md), preserve the remaining files.

<a id="managed-cache"></a>

## The installation changed after a Git check

An earlier send hook can create Python bytecode in its own managed installation. The project may have received the expected Git decision and still have an installation that fails its next integrity check. The first step is to preserve the evidence.

1. Stop competing writers. Retain the exact distribution, manifests, existing pins and recovery records. Keep the original selection, approved send policy, installation ID and all consumer registrations.
2. Compare the independently verified release with the actual installation. Identify changes to code, policy, ownership, shared membership or selected interpreter. Treat unexplained differences as unresolved.
3. Avoid running the changed environment or recreating its pin from current files. Removing a cache does not restore earlier directory identity. Work with the installation owner from a separately verified environment.
4. After an authorized repair, verify the [actual send handler](../integrate/git.md#send), inspect the installation again and confirm the selected provider for each participant. A successful new installation elsewhere leaves the original consumer unverified.

### Inspect without running the affected hooks

At the original Git root, set `python` to the absolute `bin/python` path of an independently verified environment and `bundle` to its matching checked kit. Leave the affected environment idle.

```bash
"$python" -I -B -m graphvon.adopt inspect --bundle "$bundle"
```

Compare the selected inputs, journal and effective bindings with the prior records. The report describes files and registrations. An intact installation elsewhere cannot validate the previous pin. If the origin or scope of the change remains uncertain, leave that installation pending. The older `--recover` procedure for direct 0.4 installations does not repair a managed cache discrepancy.

## Alpha 1 already wrote the Codex files

[Direct client recovery](../guide/maintenance.md#recover-a-direct-client-switch-to-062a1) covers a specific unpinned transfer from 0.6.0 or 0.6.1 to 0.6.2a1 in linked worktrees. Require the original Codex-only hook selection, no active Git handlers and publication evidence for every changed file.

Use the verified 0.6.2a2 recovery client to preview the original 0.6.2a1 target. Require a fresh `ready` plan for `resume`, the matching `previous_plan` and `recovery_client`, and only `confirm` or `reuse` effects. Codex must show `confirm`. Stop on any difference. An approved resume uses the new plan ID and `--coordinated`. After `done`, verify with Alpha 1 and observe the actual client call.

<a id="remount"></a>

## Check ownership after a remount

Matching bytes can belong to a replacement file. Keep the original paths and compare the affected instances, modes, links and journal with the storage owner.

For an eligible [direct 0.4.0 or 0.4.1 setup](../guide/maintenance.md#recover-the-original-040-installation-in-place), preview `--recover` with the verified 0.6.1 launcher and original inputs. A [shared pair](../guide/maintenance.md#recover-a-shared-git-pair-after-a-remount) needs the previous device number, original group and common owner. If ownership is uncertain, leave the records intact. Only the owners can accept the reviewed instances as new. Verify both events in every selected worktree and [check the neighbors](withdraw.md#shared-pair) before resuming.

For a new preparation on storage without directory creation times, check the release's specific storage requirements. The original 0.6.1 launcher lacks the Alpha recovery prompt. An empty folder alone gives no permission to reuse it.
