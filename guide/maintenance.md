# Maintain Graphvon 0.2.0

Use this guide with the [proposed release](../releases/first-release.md). Keep local records, paths and diagnostics within the project’s authorized audience. For changes, use the same local Linux setup with `O_TMPFILE`, `linkat` and accessible `/proc/self/fd` on the host. Check support on the filesystems holding the checkout and Git directory.

## Reopen the same setup

In a fresh Bash shell, recover the absolute paths `project`, `venv`, `bundle`, `profile` and `codex_settings` from [installation](installation.md). Use the original unpacked candidate and selected environment. The `--profile` input is the project's selection JSON. The private `--codex-settings` input inventories the active scopes and reviewed definitions. Check these against the current client and its Codex home. For a selection without Codex, omit that option if no inventory was used.

```bash
cd "$project" || exit 1
git rev-parse --git-path graphvon/adoption/profile.json
git rev-parse --git-path graphvon/adoption/state.json
"$venv/bin/python" -I -B -m graphvon.adopt verify --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings"
```

The first path locates the technical profile generated for Git checks. With `"handlers":{}` and `"codex":false` it may be absent. The second locates the private recovery record. Keep both separate from the input selection. Inspect `gaps`, `setup`, `unmapped` and `execution`. An `incomplete` result exits with 1. An `unavailable` result exits with 2 and gives a reason on standard error. Resolve that cause before relying on the setup.

Resume from the project’s task, decisions and open checks without reinstalling. Recheck the governing sources, selected skills and effective controls. Keep results whose conditions still apply. A `prepared` result leaves it unknown whether a hook ran.

## Recover a missing check

If a commit succeeds despite a missing template, first find out **which handler ran**. Preserve the index, working files and result of the attempt. Pause work that needs the check and keep read access available.

1. Compare the active Git hook path, executable modes, interpreter and staged files with the generated profile and approved decisions. A warning or an `inactive during an incomplete transition` message can accompany a successful commit. Resolve the transition before relying on the pair.
2. For a Codex patch, compare the actual registration with the loaded, trusted definition and selected environment. Find the `graphvon.ai_docs` response for that event separately from any assignment check. An absent or failed hook may let a write through. Check the actual effect even if the tool reported an error.
3. With the owner’s approval, restore just the missing item or return to the last working setup. Preserve other checks. If a required control cannot admit the repair, ask its owner for a recovery route. Keep unrelated edits out of the repair.
4. Run `verify` again and repeat the [allowed and refused operations](installation.md). Check the intended handler, decision and effect on disk or in Git. Confirm that earlier handlers still run once when expected. Record any gap that remains.

For an optional operator report, set `observations` to a private JSON file with `version` 1, the current `binding` from `verify` and an `events` array. For each event give the exact `item` from `execution`, the actual `outcome` (`invoked`, `allowed`, `refused` or `skipped`) and a concrete `example`. Reobserve changed bindings.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt verify --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings" --observations "$observations"
```

`observed examples` describes the supplied reports. Check trust and each real invocation separately.

## Retry an interrupted change

Wait for the earlier operation to settle. Preserve its output and compare the prior, intended and current files, modes, hook slots and index. Preview again from the Git root.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt plan --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings"
```

Inspect each item's `action`, `recovery`, `transition` and `reason`. Keep completed work. A matching write may need only reconciliation. Preserve unexpected edits and deletions for their owner. If installation traces remain but the recovery record is missing or damaged, resolve ownership before any retry. Keep both supplied Git handlers together through an interrupted transition.

For a first transfer, inspect `items.license` and `items.template:guide.requires`. If the notice still needs to be installed, reused or reconciled, obtain approval for **both** items. With the new `plan_id`, run the following command.

```bash
read -r -p 'Approved plan_id> ' plan_id &&
"$venv/bin/python" -I -B -m graphvon.adopt apply --bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings" --plan "$plan_id" --only license --only template:guide
```

If the preview instead shows `license` already installed and `unchanged` and only the template needs work, approval for that item permits `--only template:guide` alone. Check both files and rerun `verify` above. Expect gaps for any remaining items in the selection. A local deletion needs its owner's decision. A same-version retry gives no evidence about upgrades.

Preserve tighter permissions. Setup can reuse byte-identical project copies of a supplied `0644` method, template, skill or notice at `0600` or `0640`. The binding records the exact local mode. Reconcile later changes with the owner instead of widening access.

## Disconnect the setup

Identify every checkout and handler using the environment. Settle dependent operations and keep the candidate available. Obtain a **fresh removal preview**, including after interrupted removal.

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
