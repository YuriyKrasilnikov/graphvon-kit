# Find a failed or missing check

If a change went through despite a required check, find out which handler ran and what happened to the change. Start in the affected checkout. These steps apply to Stable 0.6.1 and the first three 0.6.2 Alphas.

## Prepared, but no event

Preserve the staged files, working files, current settings and result of the attempt. Pause work that relies on the missing decision. From the Git root, use a healthy, verified 0.6.1 environment for offline [checkout inspection](../guide/maintenance.md#checkout-inspection). Set `venv` to that environment's absolute path.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt inspect
git rev-parse --git-path hooks/pre-commit
git rev-parse --git-path hooks/commit-msg
git rev-parse --git-path graphvon/adoption/profile.json
```

Inspection reads the setup without calling the handlers. Exit 0 means two readings agreed, including any gaps. Keep the report private. If the report says `unsettled`, wait for writers to finish and inspect again. An installation marked `prepared` still needs evidence of execution.

## Git accepted a change you expected it to refuse

Compare the selected events with the effective paths, executable bits, generated profile, Python environment and staged inputs. For example, the working guide might mention EUR while the index holds an earlier draft. Check which revision and heading the project actually requires. A warning can accompany a successful commit. Even a passing heading check leaves the currency in the exported report untested.

Follow [the missing check procedure](../guide/maintenance.md#recover-a-missing-check) with the hook owner for any shared or configured slot. Preserve independent checks. Follow [the Git event checks](../integrate/git.md) to confirm which decision affected the attempt.

## A patch check was skipped or timed out

Check the [loaded Codex registration](../integrate/codex.md) in the existing client and a fresh one. Review an `untrusted` definition with its owner. Match the event, command, interpreter and response for each selected `PreToolUse` handler on the same `apply_patch`. The documentation check and the assignment check make separate decisions.

Before restarting, look for the actual invocation and its effect. Compare elapsed time with the command budget and the client's outer timeout. Check source access on a read failure. Inspect the file even after an error. Missing or failed calls can leave a write in place. Recheck a stale assignment with [the person responsible for the action](../integrate/index.md#authority).

## Stop reported a hold after a reply

Find the result and decision that Stop evaluated. Stop can request continuation after a visible reply. It cannot retract the reply or block an earlier effect. Confirm whether the check covers this response or a pending delivery. Keep the held result open and review [completion before delivery](../work/completion.md#before-delivery) with its owner.

After an approved repair, [repeat an allowed case, a refusal and a corrected retry](../guide/installation.md#first-check). Confirm the intended handler ran automatically and the refusal preceded any effect. If clients still disagree, [compare the active providers](../guide/maintenance.md#active-provider).
