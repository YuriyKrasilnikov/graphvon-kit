# Graphvon 0.2.0 release notes

**Proposed release.** A matching candidate is for local evaluation. Public artifacts, checksums, verified tool versions and independent installation from the public release remain pending.

## What changes

Graphvon 0.2.0 pairs a Python wheel with a starter method, templates and the `graphvon-adopt` and `graphvon-documentation` skills. The target is a local Linux Git project, including one before its first commit, with Python 3.11 or later, uv and the Codex CLI. Creating files requires `O_TMPFILE` and `linkat` via `/proc/self/fd` where the project and Git directory reside. POSIX compatibility alone is insufficient.

Use the [installation guide](../guide/installation.md) or the bundle's `release/README.md` to match the archive to its revision and install the named wheel in a separate environment. Preview the selected profile and private Codex inputs. Apply only approved items with the current `plan_id`. The starter proposes practices. Established projects can keep their decisions and fill a specific gap.

The Python package and Graphvon portions of the seven companion groups share the MIT terms scoped in `LICENSE`. For a first guide copy, use `--only license --only template:guide` after approval for both items. Keep `.graphvon/GRAPHVON-LICENSE` with copies and substantial portions, including adaptations. Your project's own license stays unchanged.

## What to check

The Git checks cover staged documentation and the commit message. The Codex documentation check covers supported native `apply_patch` calls. Confirm the effective Git handlers and trusted Codex registration. Installed files, successful help output and a `prepared` verification result leave execution unconfirmed. Observe an allowed event and a required refusal for each check. Match the handler and decision to the event and inspect the actual effect. A skipped or failed check can leave a change in place.

Keep `graphvon-preflight`, `graphvon-issue`, `graphvon-draft`, `graphvon-evidence` and `graphvon-push` together. Existing assignment and pre-push controls remain separate. Installation grants neither trust nor permission to edit.

## Revise or remove the setup

Follow [maintenance and recovery](../guide/maintenance.md) with the original inputs. Removal can delete an untracked starter method supplied by setup. Reused project files stay in place. If Git records the supplied registration in `.codex/hooks.json`, consult the hook owner before removal. Preserve local edits, tighter modes and working controls.

To revise a bound method, obtain approval to withdraw its dependents and the old binding. Use the current `removal_id` and confirm the handoff before editing. Preview the revised choice, apply the newly approved binding and repeat the affected checks. Removal retains the Graphvon notice even when untracked. Automatic upgrades and other clients are outside this proposal.
