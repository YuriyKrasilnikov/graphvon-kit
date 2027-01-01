# Choose a release

Choose Stable 0.6.1 for a regular installation or Alpha 0.6.2a6 for an explicit trial. For an existing project, first [identify the active installation](../guide/maintenance.md#active-provider). The launcher on your command path can be newer than the release selected for this checkout. The saved release selection is called a *pin*. For older installations, [find the matching guide](#archive).

<a id="stable-061"></a>

## Use Stable 0.6.1

Download [v0.6.1](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v0.6.1). Check that the release record has `draft` and `prerelease` both set to `false`. Get these three files from its assets.

- `graphvon-0.6.1.tar`
- `graphvon-0.6.1.tar.sha256`
- `graphvon-0.6.1-py3-none-any.whl`

Compare the archive and wheel digests with **Verified inputs** in the trusted record. Verify the archive before extraction. Follow the [installation guide](../guide/installation.md) to check the full manifest and compare the two copies of the wheel. Stop on a mismatch. A source snapshot omits the built wheel.

Use `--stable 0.6.1` for this exact target. Bare `--stable` can select a later stable release. Neither selects an Alpha.

For a settled version 2 journal with the supplied Git pair, 0.6.1 supports an [ordered switch](../operate/switch.md) from stable 0.6.0 and the six previews from 0.3.0 through 0.5.2. For example, starting from 0.5.0, the plan checks the intervening states in order. Intermediate kits need no download. Keep both endpoint installations for a return. Check [all selected providers](../operate/switch.md#full-upgrade) if other commands, client registrations or shared Git checks also serve the project.

## What to evaluate in Alpha 6

[Try Alpha 0.6.2a6](alpha-0.6.2a6.md) with `--preview 0.6.2a6`. Check whether a required review holds only the affected work, compare the commands a project uses and rehearse the [return to a retained pin](alpha-0.6.2a6.md#return). If the installed files changed after a Git check, [inspect the earlier installation](../operate/interruption.md#managed-cache) first.

## What to evaluate in Alpha 5

[Evaluate Alpha 0.6.2a5](alpha-0.6.2a5.md) with its published prerelease record and all three verified files. Select `--preview 0.6.2a5` explicitly. Check a send hook's effect on the installation, distinguish the kit version from active checks, and inspect the limits of voluntary feedback. Review the return route before changing a pinned version.

<a id="what-the-alpha-4-candidate-adds"></a>

## What Alpha 4 adds

The earlier [Alpha 0.6.2a4](alpha-0.6.2a4.md) describes how to [inspect and update selected local projects](../operate/manage.md). Use the matching published files to select `--preview 0.6.2a4`. You can also [verify Issue Form labels](../work/change-request.md#labels).

## When to try Alpha 3

[Try Alpha 0.6.2a3](alpha-0.6.2a3.md) to compare a check's decision with what the recipient found. Collection is off by default. Each project can [review local feedback](../work/feedback.md) offline. Before approving a [file for a reader](../work/feedback.md#share), check its individual observations, links and any separately written description. Repeated observations can be recognized across files. Choose `--preview 0.6.2a3` only with the matching published inputs. Keep a settled Stable pin for an [offline return](alpha-0.6.2a3.md#return).

## When to try Alpha 2

[Try Alpha 0.6.2a2](alpha-0.6.2a2.md) if you need to evaluate a client-only transfer across registered worktrees or diagnose a disagreement between a pin and the project journal. Read [what changed for existing projects](active-projects.md) before changing the selection.

Try the method on a familiar task. Suppose an analyst needs EUR in the preview and export of a saved report. Your application can display EUR from an old `subtitle` and still lose it when exporting. Try the old file and a new one using `caption`. Check both outputs. Verify that opening the old file leaves its bytes unchanged. The receiving team verifies these results in its application.

<a id="archive"></a>

## Find an earlier edition

Match the exact tag to the release record you kept. Open `release/README.md` in that tag's verified installation archive. Use the original interpreter and selection for inspection.

| Tag | Channel and starting point |
| --- | --- |
| `v0.6.2a5` | [Alpha 5](alpha-0.6.2a5.md). Keep the verified kit, earlier sender and local feedback permissions under review. |
| `v0.6.2a4` | [Alpha 4](alpha-0.6.2a4.md). Retain its original environment, policy and verified release files. |
| `v0.6.2a3` | [Alpha 3](alpha-0.6.2a3.md). Use its verified interpreter and keep its offline supply for return. |
| `v0.6.2a2` | [Alpha 2](alpha-0.6.2a2.md). Keep its interpreter for an eligible interrupted direct transfer to Alpha 1. |
| `v0.6.2a1` | [Alpha 1 notes](active-projects.md#graphvon-062a1-release-notes). Preserve its inputs for an interrupted transfer. |
| `v0.6.0` | Earlier stable. Keep its pin for an offline return. |
| `v0.5.2` | Preview. Select `--preview 0.5.2` when returning to this pin. |
| `v0.5.1` | Preview. Keep the original reader and its file permissions. |
| `v0.5.0` | Preview. Check the ordered route for the intended target. |
| `v0.4.1` | Preview. Preserve any configured preflight budget. |
| `v0.4.0` | Preview. Check [recovery after a remount](../operate/interruption.md#remount) before switching. |
| `v0.3.0` | [Installation preview](installation-preview.md). Keep any newer interpreter still serving the client. |
| `v0.2.0` | Preview. [First release notes](first-release.md) cover the original manual procedure. |

If the recorded version and the files disagree, [reconcile the interrupted change](../operate/interruption.md) before trying another target.
