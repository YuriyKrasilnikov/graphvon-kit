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

<a id="recover-pin"></a>

## Review a managed Alpha 4 replacement

Use this route only for an active managed Alpha 4 pin with its original verified inputs. The earlier send hook must belong to that installation. The selection must use the supplied Git pair with Codex disabled. For a shared pair, coordinate all participants and retain their separate verified executor. Finish any outstanding transfer first.

The preview compares a temporary clean installation with the affected files. The original uv layout and the bytecode from the earlier sender must be reproducible. An unexplained change in code, policy, ownership or provider needs separate investigation. For a direct installation or a different release, use the procedure for that setup.

Coordinate a pause with everyone using the installation. Throughout recovery, keep them paused and ensure only the recovery process can write to the release store. Without `RENAME_NOREPLACE`, the process reserves an empty destination and checks its owner and directory identity before the move. Concurrent writes can invalidate that check.

From the original Git root, use the [verified Alpha 6 launcher](../releases/alpha-0.6.2a6.md) in a separate environment on the same base Python. Set `python` to its absolute `bin/python` path. Provide these absolute paths.

- `a4_record` is the trusted full REST record for the published `v0.6.2a4` prerelease.
- `a4_supply` holds the verified Alpha 4 archive, checksum and exactly one trusted compatible PyYAML wheel.
- `selection` is the original project selection JSON retained independently outside the affected installation.

Keep the inputs outside the affected installation and its recovery directory. Use an offline shell with `UV_INDEX`, `UV_DEFAULT_INDEX`, `UV_INDEX_URL`, `UV_EXTRA_INDEX_URL` and `UV_FIND_LINKS` unset.

```bash
"$python" -I -B -m graphvon.obtain --recover-pin \
  --record "$a4_record" --offline "$a4_supply" --profile "$selection"
```

Require `status: review`. Review the proposed replacement with the owners. Preserve the original approval, installation ID, send policy and each worktree's registration. With explicit approval and the same inputs, set `plan_id` to the complete reviewed value and confirm only that plan.

```bash
"$python" -I -B -m graphvon.obtain --recover-pin \
  --record "$a4_record" --offline "$a4_supply" --profile "$selection" \
  --accept-current "$plan_id" --coordinated
```

For `recovered`, preserve the original at `retained` and verify the active Alpha 4 pin from the separate client. Keep the earlier send hook idle. Arrange a separate [full upgrade](switch.md#full-upgrade) with the affected owners, including the send owner's `--push-owner` approval for a compatible sender. Verify the [new launcher and policy](../integrate/git.md#send) before allowing real use.

After an interruption, keep the records and wait for the writer to exit. If ownership of an empty reservation is uncertain, preserve everything and pause only this transfer until the storage owner verifies it. Never replace or delete the directory by hand.

Otherwise repeat the first command with the same inputs. For `recovery pending`, check that the full `plan_id` still matches the approval before repeating the approved command. For `recovered`, verify `replacement_pin` and the retained original. On `recovery unconfirmed` (exit 2), resolve the reported discrepancy with the owners before any retry.

## Alpha 1 already wrote the Codex files

[Direct client recovery](../guide/maintenance.md#recover-a-direct-client-switch-to-062a1) covers a specific unpinned transfer from 0.6.0 or 0.6.1 to 0.6.2a1 in linked worktrees. Require the original Codex-only hook selection, no active Git handlers and publication evidence for every changed file.

Use the verified 0.6.2a2 recovery client to preview the original 0.6.2a1 target. Require a fresh `ready` plan for `resume`, the matching `previous_plan` and `recovery_client`, and only `confirm` or `reuse` effects. Codex must show `confirm`. Stop on any difference. An approved resume uses the new plan ID and `--coordinated`. After `done`, verify with Alpha 1 and observe the actual client call.

<a id="remount"></a>

## Check ownership after a remount

Matching bytes can belong to a replacement file. Keep the original paths and compare the affected instances, modes, links and journal with the storage owner.

For an eligible [direct 0.4.0 or 0.4.1 setup](../guide/maintenance.md#recover-the-original-040-installation-in-place), preview `--recover` with the verified 0.6.1 launcher and original inputs. A [shared pair](../guide/maintenance.md#recover-a-shared-git-pair-after-a-remount) needs the previous device number, original group and common owner. If ownership is uncertain, leave the records intact. Only the owners can accept the reviewed instances as new. Verify both events in every selected worktree and [check the neighbors](withdraw.md#shared-pair) before resuming.

For a new preparation on storage without directory creation times, check the release's specific storage requirements. The original 0.6.1 launcher lacks the Alpha recovery prompt. An empty folder alone gives no permission to reuse it.
