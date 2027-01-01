# Try Alpha 0.6.2a2 and return to stable

Alpha 2 lets you try a new installation or switch from a retained Stable 0.6.1 pin. Only the second route provides a stable installation to return to.

## Verify Alpha 2

Download [v0.6.2a2](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v0.6.2a2). Save the full REST release record. Require `tag_name` equal to `v0.6.2a2`, `draft` false and `prerelease` true.

- `graphvon-0.6.2a2.tar`
- `graphvon-0.6.2a2.tar.sha256`
- `graphvon-0.6.2a2-py3-none-any.whl`

Follow the [installation checks](../guide/installation.md) against **Verified inputs**. Stop if the archive digest, manifest revision or wheel differs. The standalone wheel must match the one in the archive byte for byte.

Use Bash in the Linux Git root and a verified Alpha 2 launcher. Set `alpha_record` to the saved JSON file and `alpha_supply` to the directory containing the archive, checksum and compatible dependency wheels. Use absolute paths.

<a id="first-install"></a>

## Preview a new project

Start with one worktree and free default hook slots.

```bash
graphvon-obtain --preview 0.6.2a2 --git \
  --record "$alpha_record" --offline "$alpha_supply"
```

Expect the method and both Git checks. This selection leaves Codex, skills and templates unconfigured. Previewing can create temporary files. If approved, repeat with `--apply` and confirm `apply` for the displayed plan. If the first check reports an unstaged method, review the method and notice, stage only the approved files and [retry both events](../guide/installation.md#first-check).

<a id="return"></a>

## Switch a pinned project and return offline

Begin with a settled version 2 journal, a 0.6.1 pin, one worktree, the supplied local Git pair and an unchanged selection without client registration. Keep both releases' records, supplies and environments. Use the same base Python and pause competing writers and Git events. For shared hooks or clients, [review the affected installations](active-projects.md) first.

```bash
graphvon-obtain --switch --preview 0.6.2a2 \
  --record "$alpha_record" --offline "$alpha_supply"
```

Expect `source.version` to be `0.6.1`, `target.version` to be `0.6.2a2` and `target.preview` to be true. In `plan.migration_path`, `0.6.2` names a data state. It does not indicate a stable release.

Review the effects and executors. After approval, repeat with `--coordinated` and confirm `switch`. After `switched`, check the active pin, `pre-commit` and `commit-msg`. Set `message` to an approved message file's absolute path. Expect `observed` for these inputs and a matching decision for each event. If either fails, investigate the [active provider](../guide/maintenance.md#active-provider).

```bash
graphvon-obtain --check-git --preview 0.6.2a2 --message "$message"
```

Once settled, preview the return with the same launcher.

```bash
graphvon-obtain --switch --stable 0.6.1
```

Confirm the target is the retained stable installation. Review and approve this plan separately, then repeat with `--coordinated` and confirm `switch`. Verify the stable pin and project files. Repeat the Git check with `--stable 0.6.1` in place of `--preview 0.6.2a2`. If interrupted, [reconcile the original operation](../operate/interruption.md) before changing direction.

## Recover a transfer to Alpha 1

See the [Alpha 1 notes](active-projects.md#graphvon-062a1-release-notes) for the previous preview. For an interrupted direct Codex-only transfer from 0.6.0 or 0.6.1 in linked worktrees, check the [recovery conditions](../guide/maintenance.md#recover-a-direct-client-switch-to-062a1). A separate Alpha 2 reader can confirm eligible files already written. Only `confirm` and `reuse` qualify. The destination remains Alpha 1. Upgrading the project to Alpha 2 requires a separate decision.

To evaluate the preview, [choose a release stage by risk](../method/releases.md) or [check how your application reviews a service practice](../integrate/service-review.md).
