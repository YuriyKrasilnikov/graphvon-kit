# Switch a project or return

Choose the release that should run in this checkout. Stable is 0.6.1. For the optional feedback trial choose `--preview 0.6.2a3` explicitly. Keep the original installation available until every consumer has a verified route back.

For several explicit roots, see [local management](manage.md). Keep the observations for each project separate.

## Identify the starting point

[Find the active provider](../guide/maintenance.md#active-provider) and compare the project journal with the selected release. A pin records a release managed by `graphvon-obtain`. A direct installation uses its own interpreter, bundle and selection. If a pin conflicts with the journal, [resolve the interruption](interruption.md) first.

For a supported direct installation moving under management, supply the original `--from-record`, `--from-bundle`, `--from-python` and `--profile` inputs. A settled pin already supplies its selection. For a direct transfer that stays unpinned, use the [two-installation procedure](../guide/maintenance.md#switch-versions-or-return-to-a-previous-selection).

## Preview a stable target

This example starts at the original Git root with a settled 0.6.0 pin, version 2 journal, supplied local Git pair and no client registration. Pause writers and Git events. Use the verified 0.6.1 launcher and the same base Python. Set `record` to the trusted 0.6.1 release record and `supply` to the directory containing the matching archive, checksum and dependency wheels.

```bash
graphvon-obtain --switch --stable 0.6.1 --record "$record" --offline "$supply"
```

A preview can prepare private files. Check both endpoints, executors, `plan.effects` and `plan.migration_path`. A supported [ordered migration](../guide/maintenance.md#ordered-migrations-to-061) from 0.5.0 checks the intervening states without downloading each package. Stop on a missing step or unexpected change.

After approval repeat the request with `--coordinated` and confirm `switch`. After `switched`, verify the active release and [exercise both Git events](../guide/installation.md#first-check). To preview a return to the retained pin, use the same launcher with `graphvon-obtain --switch --stable 0.6.0`. Review and approve the reverse plan separately, then repeat both checks.

A first Alpha installation has no automatic Stable fallback. For an [Alpha 3 trial](../releases/alpha-0.6.2a3.md#return) or the [earlier Alpha 2 trial](../releases/alpha-0.6.2a2.md#return), start with a retained Stable 0.6.1 pin. Use the verified launcher for the chosen preview in both directions. Several different Alpha packages can report installation state `0.6.2`. The [earlier Alpha 1](../releases/active-projects.md#graphvon-062a1-release-notes) has its own wheel and record.

For an [Alpha 6 trial](../releases/alpha-0.6.2a6.md#return), use its verified launcher with `--preview 0.6.2a6`. From Alpha 5, a one-element migration path can accompany a real package change. Keep the earlier pin for a separate return with `--preview 0.6.2a5`. If an Alpha 4 installation fails verification, [review recovery first](interruption.md#recover-pin).

For an [Alpha 5 trial](../releases/alpha-0.6.2a5.md#return), keep a verified original kit, the send policy and access to earlier feedback. Check whether the previous installer recognizes the proposed send hook. A [return with an Alpha 5 sender](../releases/alpha-0.6.2a5.md#return-with-a-separately-installed-send-hook) can leave that role pending. If a provider has to remain on a different release, agree that exception with its owner and verify it separately. Stop before a change that cannot preserve the required controls. Verify the [send hook and installation](../integrate/git.md#send) again after a return.

<a id="full-upgrade"></a>

## Upgrade every selected provider

Changing the user command with `--global-tool` leaves the project pin alone. For the [full 0.6.1 upgrade](../guide/maintenance.md#upgrade-all-selected-project-providers), supply `--full-upgrade`, `--requirements` with the project's independent role list and `--codex-settings` with the reviewed client inventory. Account for the CLI, method, skills, templates, [shared Git pair](withdraw.md#shared-pair), `pre-push`, both `PreToolUse` handlers, SessionStart and Stop as selected. Check each local alternative against its current binding and the owner's decision.

A successful preview can still leave roles pending. On Alpha 2 and Alpha 3 a project-owned Git hook can conflict with `core.hooksPath` or a shared executor. Preserve the hooks and have their owner resolve the conflict. After activation match each required example to the actual decision and effect in both existing and fresh processes. For decision handlers require both a permitted effect and a refusal before any change. Check `complete` with current `--observations` and review exceptions. An old Graphvon provider cannot qualify as a project-owned substitute. If a required call is missing, [trace that event](troubleshoot.md).
