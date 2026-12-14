# Maintain Graphvon 0.3.0

Use the [preview notes](../releases/installation-preview.md) and the verified release record supplied separately by the maintainer for `v0.3.0`. Match `graphvon-0.3.0.tar`, `graphvon-0.3.0.tar.sha256`, the full revision and `graphvon-0.3.0-py3-none-any.whl` using [installation](installation.md). Stop if any input is missing or differs. Keep paths, records and diagnostics private.

## Return to a known installation

For [0.2.0](../releases/first-release.md) keep the original archive, checkout, environment, selection, settings and version 1 journal together. Use its own guide. It requires `O_TMPFILE` and `linkat` via `/proc/self/fd` on both filesystems. The new installer uses journal version 2 and reads valid earlier records for comparison only. Watch for `legacy_record`, `same_release` and a change blocked under `journal`. There is no automatic migration or transfer of removal rights. Never edit or discard a record to retry, copy it into another checkout or use the old writer on version 2.

Try a new selection in a separate clean checkout and environment. To return, wait for outstanding operations to settle and reselect the original checkout and interpreter in the shell and each client. If needed, reinstall the retained wheel and recorded dependencies in another fresh environment. Compare all five launchers, imports, settings, absolute handler paths, trust and real events with the working installation. Rebuilding the environment cannot restore bindings. Resolve any differences with their owners before resuming.

## Reopen the same setup

Recover the absolute paths `project`, `venv`, `bundle`, `profile` and `codex_settings` in a fresh Bash shell. Use the original selection JSON and check its private settings inventory and reviews against the current client and Codex home. If you omitted the inventory, omit that option and argument throughout. Keep each command's status and report.

```bash
set -euo pipefail
cd "$project"
python="$venv/bin/python"
inputs=(--bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings")
git rev-parse --git-path graphvon/adoption/profile.json
git rev-parse --git-path graphvon/adoption/state.json
verify_rc=0
verify_report=$("$python" -I -B -m graphvon.adopt verify "${inputs[@]}" 2>&1) || verify_rc=$?
printf '%s exit %s\n%s\n' verify "$verify_rc" "$verify_report"
case "$verify_rc" in
    0|1) ;;
    *) exit "$verify_rc" ;;
esac
```

The first path locates the generated Git profile. It can be absent with `"handlers":{}` and `"codex":false`. The second locates the private installation journal. Keep both separate from the input selection. Compare the status to the report. Expect 0 for `prepared` or a completed change (`done`), 1 for `incomplete` with outstanding work. Inspect `gaps`, `setup`, `unmapped` and `execution`. Exit 2 can mean `unavailable` with a JSON `reason` on standard error or an argument usage error. These examples capture both streams. Stop on unexpected output or errors and resolve the cause before continuing.

Resume from the project’s task, decisions and open checks without reinstalling. Recheck the governing sources, selected skills and effective controls. A read-only `plan` or a `prepared` result from `verify` leaves hook execution unconfirmed.

Use local Linux storage for the project and its Git directory (`git rev-parse --git-dir`). Both need ordinary single-link files, reliable identity and change times, permissions, directory locking, file and directory sync, same-directory replacement and exclusive hard links. Setup first tries `O_TMPFILE` and `linkat` via `/proc/self/fd`. When unnamed creation is unavailable it can flush a named staging file beside the target and link it exclusively. The two locations can use different routes. A publication failure stops the attempt. Preview performs no test writes. Qualify both locations in a disposable checkout before relying on them.

Use one operator for the journal and staging names. Pause editors, Git, sync tools and settings writers from final preview through inspection, or have all writers participate in the same exclusive `flock` on the checkout's Git directory throughout their operations. The lock only coordinates participants. An independent writer can intervene after the final comparison. Matching bytes alone cannot establish ownership.

Only after arranging this window use `--coordinated` for settings replacement and withdrawal, including restoration, deletion and directory cleanup. Creation and reuse need no flag.

## Recover a missing check

If a commit succeeds despite a missing template, first find out **which handler ran**. Preserve the index, working files and result of the attempt. Pause work that needs the check and keep read access available.

1. Compare the active Git hook path, executable modes, interpreter and staged files with the generated profile and approved decisions. If `shared_hooks` or `configured_hooks` is true, leave the slots intact and review both events with the hook owner. A warning or an `inactive during an incomplete transition` message can accompany a successful commit. Resolve the transition before relying on the pair.
2. For a Codex patch, compare the actual registration with the loaded, trusted definition and selected environment. Find the `graphvon.ai_docs` response for that event separately from any assignment check. An absent or failed hook may let a write through. Check the actual effect even if the tool reported an error.
3. With the owner’s approval, restore just the missing item or return to the last working setup. Preserve other checks. If a required control cannot admit the repair, ask its owner for a recovery route. Keep unrelated edits out of the repair.
4. Run `verify` again and repeat the [allowed and refused operations](installation.md). Check the intended handler, decision and effect on disk or in Git. Confirm that earlier handlers still run once when expected. Record any gap that remains.

Check both the working tree and index directly with the verified environment, even if Git never dispatched a handler.

```bash
"$python" -I -B - <<'PY'
from pathlib import Path
from graphvon.git_docs import check_setup
for staged in (False, True):
    print("index" if staged else "working tree", check_setup(Path.cwd(), staged=staged))
PY
```

For a selected Git pair with the required files staged, expect two empty lists. A missing hook can leave no handler to report its own absence. An unbound linked checkout can inherit an inactive hook. Verify local ownership and the actual interpreter separately.

For an optional operator report, set `observations` to a private JSON file with `version` 1, the current `binding` from `verify` and an `events` array. For each event give the exact `item` from `execution`, the actual `outcome` (`invoked`, `allowed`, `refused` or `skipped`) and a concrete `example`. Reobserve changed bindings.

```bash
verify_rc=0
verify_report=$("$python" -I -B -m graphvon.adopt verify "${inputs[@]}" --observations "$observations" 2>&1) || verify_rc=$?
printf '%s exit %s\n%s\n' verify "$verify_rc" "$verify_report"
case "$verify_rc" in
    0|1) ;;
    *) exit "$verify_rc" ;;
esac
```

`observed examples` describes the supplied reports. Check trust and each real invocation separately.

## Retry an interrupted change

Wait for the earlier operation to settle. Preserve its output and compare the prior, intended and current files, modes, hook slots and index.

- **First journal write.** Graphvon records intent in `graphvon/adoption/state.json` before writing the project notice. A Git directory failure can leave only parent directories. A project failure can leave pending intent. Inspect both locations even without a journal.
- **Unknown notice result.** For `Outcome unknown` under `blocked.license`, preserve the journal, `.graphvon/GRAPHVON-LICENSE` and the template. The notice can exist before confirmation.
- **Earlier 9p (v9fs) setup.** The public 0.2.0 installer can report this after a successful plan if unnamed creation is unavailable. Keep the old checkout, environment, bundle and inputs together. Check the installed package version and module path, then compare the full source revision and archive and wheel digests with the original release record. Test 0.3.0's named staging separately on matching project and Git directory mounts. Leave the original journal intact.
- **Staging names and extra links.** Inspect hidden names, including `.adopt-…`. A stop can leave a staging file alone, a candidate beside the original or two names for the same file. Preview performs no cleanup. Never remove by pattern. Follow the checked tar's `release/README.md` with the owner. Confirm the exact instance, destination, link count and backup before releasing any known staging name. Keep foreign or uncertain names intact.
- **File identity.** Check device, inode, timestamps, bytes, permissions and `instance_sha256`. The journal can use kernel creation time to identify an interrupted publication or bind the completed readback to the observed instance. A recycled inode or copied timestamp alone proves nothing. Preserve changed files, unreadable state and directories without sufficient identity. Process interruption checks give no guarantee after power loss.

Preview again from the Git root with the original inputs.

```bash
"$python" -I -B -m graphvon.adopt plan "${inputs[@]}"
```

Check `action`, `recovery`, `transition` and `reason`. Match the `owner` value (`project`, `graphvon` or `unresolved`) to the actual file. Matching bytes alone cannot establish ownership. Keep completed work. If the journal is unusable or ownership uncertain, preserve files and hold retry and removal for the owner.

**Settings.** Compare `items.codex.local`, `prior`, `installed` and the journal with the approved operation. Resolve any index or `HEAD` conflict with the owner, including an executable bit change. For every retry use a new preview, approval and coordinated window.

| Interrupted operation | Before replacement | After replacement |
| --- | --- | --- |
| Extend | With the original confirmed, check for `pending installation` and `resume`. Retry apply only after confirming tracking. | An attributable extension can show `installed` and `reconcile`. Apply again to confirm without rewriting. A confirmed setup shows `unchanged`. |
| Restore | With the extension confirmed, `pending removal` can still require `restore`. Check consumers before retrying remove. | Compare restored bytes and mode. For `removed` and `reconcile`, remove again to release the surviving record. Check for `unmanaged`. |

**Git pair.** For `preparing` or `retiring` inspect both slots, the journal and the installed profile instance. A missing or replaced profile can block withdrawal even with identical bytes. Preserve the pair and reconcile with the owner. Use both keys together for an approved retry. A handler reporting inactivity can exit 0 without checking the event.

**Guide transfer.** Inspect `items.license` and `items["template:guide"].requires`. If the notice needs installation, reuse or reconciliation, obtain approval for both items. Then enter the latest `plan_id`.

```bash
read -r -p 'Approved plan_id> ' plan_id
apply_rc=0
apply_report=$("$python" -I -B -m graphvon.adopt apply "${inputs[@]}" --plan "$plan_id" --only license --only template:guide 2>&1) || apply_rc=$?
printf '%s exit %s\n%s\n' apply "$apply_rc" "$apply_report"
case "$apply_rc" in
    0|1) ;;
    *) exit "$apply_rc" ;;
esac
```

If the preview instead shows `license` already installed and `unchanged` and only the template needs work, approval for that item permits `--only template:guide` alone. Check both files and rerun `verify` above. Expect gaps for any remaining items in the selection. A local deletion needs its owner's decision. A same-version retry gives no evidence about upgrades.

Preserve tighter permissions. Setup can reuse byte-identical project copies of a supplied `0644` method, template, skill or notice at `0600` or `0640`. The binding records the exact local mode. Reconcile later changes with the owner instead of widening access.

## Disconnect the setup

Identify every checkout and handler using the environment. Settle dependent operations and keep the checked bundle available. If ownership is uncertain, leave the files in place and defer removal. Obtain a **fresh removal preview**, including after interrupted removal.

```bash
"$python" -I -B -m graphvon.adopt plan "${inputs[@]}"
```

Review each item's `removal`, owner and consumers. Keep project decisions, local edits and shared tools. Check the working files, index and any copy in `HEAD` before approving removal.

- **Project files.** Reused project content stays in place. For a supplied method, template or skill you want to keep, confirm the unchanged file is staged, matches any copy in `HEAD` and shows `hand off to project`. Removal can delete untracked supplied copies. A local change or conflicting index needs the owner's decision.
- **Notice.** Removal retains `.graphvon/GRAPHVON-LICENSE` even when untracked. Keep it with retained or distributed Graphvon material. A missing or changed notice can block handoff.
- **Codex registration.** Inspect the actual `.codex/hooks.json`. Removal can delete an unchanged, newly created untracked registration or restore the prior file after a local extension. For a tracked original, the index and any copy in `HEAD` must still match that original. If Git records the supplied registration or extension, expect `reconcile tracked registration`. Have the hook owner resolve it before withdrawing its prerequisites. Preserve independent checks and any reused equivalent.

Read `removal_order` as an order of attempts. For each item's `withdrawal`, check `consumers`, `together`, `standalone` and `effect`. A null effect gives no current action. An installed `profile` can still require a guide marked `delete`. A request with only `--only template:guide` then returns `incomplete` and names the profile in `blocked`. A proposed profile alone creates no such dependency. Recover the original selection for any `unmapped` consumer.

For `items.codex.registration` compare `prior_owner`, `manager`, `after_apply` and `restore`. A project original extended by Graphvon should return to the recorded SHA-256 and mode, including unrelated settings. A new managed registration can be deleted. Reused equivalents remain project-owned. After a settings change review the full inventory again. A disjoint group elsewhere can change the ID while leaving the chosen registration unchanged. Preserve independent checks and resolve duplicate commands or unknown overlaps with their owners.

For full withdrawal, pause all writers as above through inspection. Only then confirm with `--coordinated`. Obtain approval for all effects, including restoration and cleanup. Supply this preview's **`removal_id`** to `--plan`. The `plan_id` is for apply only.

```bash
read -r -p 'Approved removal_id> ' removal_id
remove_rc=0
remove_report=$("$python" -I -B -m graphvon.adopt remove "${inputs[@]}" --plan "$removal_id" --coordinated 2>&1) || remove_rc=$?
printf '%s exit %s\n%s\n' remove "$remove_rc" "$remove_report"
case "$remove_rc" in
    0|1) ;;
    *) exit "$remove_rc" ;;
esac
```

For partial removal, repeat `--only` for each approved key, detaching consumers before their prerequisites. Remove the supplied Git pair together. Inspect `results`, `blocked` and `unmapped` even after a nonzero exit. Compare the retained files and restored settings with the prior state. Exercise the previous handlers before retiring unused components. A later `verify` against the original selection can report gaps for intentionally removed items. Preview and review a fresh ID between operations. Keep files used by the method as `startup`, `decisions` or `sources` available while it is bound. A retained consumer still holds its prerequisites.

## Revise a bound method

1. Give the method owner and setup maintainer the current and proposed sources, affected operations and checks. Validate the complete proposal separately with `graphvon.method.parse_method(text)`. Record the owner's decision, reason, scope and revision. Leave the bound files and recorded digests intact.
2. Agree on a transition that preserves required controls. Pause dependent work. Using the original inputs and the removal procedure above, obtain approval to withdraw the affected bindings. Detach `codex` first if present, then the Git pair together and their generated `profile`. Release dependent skill bindings before `method`. Preview again between separate operations. If a control or local change blocks withdrawal, preserve it and ask its owner to resolve the conflict.
3. Confirm the handoff or retention of the project file before saving the approved revision. Update the selection's `method` and affected `sources` paths, revisions and SHA-256 values. Preview again and check the owner, decisions and dependencies. Obtain fresh approval and apply with the new `plan_id`.
4. Run `verify`. Check the effective method against the approved bytes and any generated `method_sha256`. Recheck affected practices with current evidence, invoke the selected skills and repeat the allowed and refused events after confirming activation. Resume only the work those results support.

## Correct a misleading instruction

Suppose a guide credits successful help output as a hook invocation. A disconnected hook can pass that test. Save the failing example, the applicable rule and the result that exposed the gap.

1. Trace the claim to the installation guide’s evidence table. The documentation maintainer owns that explanation. The integration maintainer checks what Git or Codex actually ran. If the behavior itself is in dispute, resolve it with the project owner before changing the promise.
2. Compare the same two examples before and after the decision. A check for a filled answer accepts both **Yes** and **No** for help alone. The corrected check must reject **Yes**, accept **No** and still recognize a real event with its handler and decision. Repeat the disconnected case and a working case in the client.
3. Record the owner’s decision, revision, conditions, both observed results, limits and next check in the existing task record. Use `graphvon-documentation` to trace who depends on the changed fact. An internal change to where an event is recorded may need only a maintainer note. A change to what readers can confirm reaches the quick start, guide, commit explanation, release notes and Pages.

## Hand off the change

Compare the staged change and commit explanation with the original plan. In the project's existing record, leave the revision, deviations, observations, limits, acceptance status and the next check with its owner and trigger. For Graphvon contributions, use the same Issue and linked Draft, preserve the early plan and retain the independent assessment, exact source assignment and trusted patch preflight.

Before publication, the release maintainer compares the rebuilt archive, manifest, notices, wheel metadata (including the README), recovery steps and assembled Pages with the same revision. Recheck affected inputs after a correction. Review what may be shared separately. After authorized publication, have an independent recipient obtain those exact bytes, follow the guide and hand off an unfinished check on that installation.
