# Graphvon 0.2.0 release notes

The public [Graphvon 0.2.0 installation preview](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v0.2.0) provides `graphvon-0.2.0.tar` and `graphvon-0.2.0.tar.sha256` under `v0.2.0`. Use the `release/README.md` and `graphvon-0.2.0-py3-none-any.whl` inside that exact tar. GitHub's source snapshots omit the built wheel.

The release record's **Verified inputs** identify the source revision, archive and wheel digests and test environment. Wording about a candidate in the tagged files reflects their status at build time. Later development builds can carry the same version number with different contents and require separate verification.

## What changes

Graphvon 0.2.0 pairs a Python wheel with a starter method, templates and the `graphvon-adopt` and `graphvon-documentation` skills. The target is a local Linux Git project, including one before its first commit, with Python 3.11 or later, uv and the Codex CLI. Creating files requires `O_TMPFILE` and `linkat` via `/proc/self/fd` where the project and Git directory reside. POSIX compatibility alone is insufficient.

Check the tar and its companion against that release's **Verified inputs** before unpacking. Follow its enclosed guide and check the manifest and wheel. Stop on a digest or revision mismatch. Install the named wheel in a separate environment and run a read-only preview from your Git root. Review the selected profile and private Codex inputs. Leave shared hooks in place and apply only approved items with the current `plan_id`. The starter proposes practices. Established projects can keep their decisions and fill a specific gap.

The Python package and Graphvon portions of the seven companion groups share the MIT terms scoped in `LICENSE`. For a first guide copy, use `--only license --only template:guide` after approval for both items. Keep `.graphvon/GRAPHVON-LICENSE` with copies and substantial portions, including adaptations. Your project's own license stays unchanged.

## What to check

The Git checks cover staged documentation and the commit message. The Codex documentation check covers supported native `apply_patch` calls. Confirm the effective Git handlers and trusted Codex registration. Installed files, successful help output and a `prepared` verification result leave execution unconfirmed. Observe an allowed event and a required refusal for each check. Match the handler and decision to the event and inspect the actual effect. A skipped or failed check can leave a change in place.

Keep `graphvon-preflight`, `graphvon-issue`, `graphvon-draft`, `graphvon-evidence` and `graphvon-push` together. Existing assignment and pre-push controls remain separate. Installation grants neither trust nor permission to edit.

## Revise or remove the setup

Use that archive's recovery instructions with the original inputs, environment and version 1 installation journal. The named creation fallback and version 2 journal belong to a later installer. Removal can delete an untracked starter method supplied by setup. Reused project files stay in place. If Git records the supplied registration in `.codex/hooks.json`, consult the hook owner before removal. Preserve local edits, tighter modes and working controls.

To revise a bound method, obtain approval to withdraw its dependents and the old binding. Use the current `removal_id` and confirm the handoff before editing. Preview the revised choice, apply the newly approved binding and repeat the affected checks. Removal retains the Graphvon notice even when untracked. Automatic upgrades and other clients are outside this preview.

See the [original installation instructions](../guide/installation.md#original-020-manual-installation) and [recovery guide](../guide/maintenance.md#original-020-installation-identity) for this preview.
