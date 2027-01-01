# Versions, storage and recovery inputs

When a command reports one release and a Git hook runs another, [check the release channel](../releases/index.md) at the receiving Git root. Preserve the selected files and the inputs for both releases until you know which operation finished.

## Read each identity separately

| Where to look | What it identifies |
| --- | --- |
| `--stable 0.6.1` | That exact stable release. A bare `--stable` can select a later stable release. |
| `--preview 0.6.2a6` | [Alpha 6](../releases/alpha-0.6.2a6.md). Keep the original Alpha 5 or stable pin for an offline return. Confirm each actual provider separately. |
| `--preview 0.6.2a5` | [Alpha 5](../releases/alpha-0.6.2a5.md). Verify the published prerelease record and its three files before a trial. Check the earlier send handler and local feedback reader separately on return. |
| `--preview 0.6.2a4` | [Alpha 4](../releases/alpha-0.6.2a4.md) introduced local management. Keep its input files and inspect its send launcher before a return. |
| `--preview 0.6.2a3` | [Alpha 3](../releases/alpha-0.6.2a3.md) includes optional local feedback. It starts disabled. Use this release's own interpreter, record and supply. |
| `--preview 0.6.2a2` | The opt-in Alpha 2 package. Use a launcher that understands this channel. Keep the [earlier Alpha](../releases/active-projects.md#graphvon-062a1-release-notes) with its own records. |
| `plan.migration_path` | Ordered data states. A switch between these Alphas can show only `["0.6.2"]`. The package changes even with zero data conversions. |
| `pin.json` and the saved choice | The retained installation and the choice of active or pending supply. A surviving pin alone leaves the active result uncertain. |
| Adoption journal | File ownership, recorded publication and pending `release_change`. Checkout pin comparison with a version 1 journal supports only the supplied Git pair. A version 1 selection JSON can legitimately accompany a version 2 journal. |

For example, the direct path from 0.6.0 to 0.6.2a2 checks states `0.6.0`, `0.6.1` and `0.6.2`. Keep the exact two endpoint kits. The intermediate state requires no intermediate download. Check the version, revision, manifest and wheel on each side.

To locate the working records without running a hook, use

```bash
git rev-parse --absolute-git-dir
git rev-parse --git-path graphvon/adoption/state.json
git rev-parse --git-path hooks/pre-commit
```

Check any configured hook path and shared membership. Compare the command's interpreter with the [effective provider](../guide/maintenance.md#active-provider). Confirm execution on the relevant event.

## Environment and storage

These releases require Python 3.11 or later and `PyYAML>=6.0.3,<7`. For a direct transition, use isolated environments with absolute `bin/python` paths pointing to the same Linux interpreter. Supply ordinary owner-readable Python sources without executable bits or group or other write access. Each installation must match its own wheel. The transition also compares required reader bytes across versions.

Check both the checkout and Git directory for reliable file identity, exclusive hard links, directory locking, sync and replacement. A [shared pair](../operate/withdraw.md#shared-pair) can also need a rename between two private directories on one filesystem. A successful read cannot establish that publication will work.

## Preserve a route back

Keep each release record, tar, checksum, wheel, verified bundle and matching environment. Preserve the original selection, client inventory and ownership journal. For a [pinned switch](../operate/switch.md), also keep the release directory, `.versions` and `.switch`. After `switch waiting`, wait for the original writer and [reconcile the result](../operate/interruption.md). On storage without directory birth times, a lost handle and missing target pin can leave an unconfirmed directory. Keep its contents for review.

For a managed Alpha 4 pin that changed after a send hook, keep an independent copy of its original selection and [review the recovery conditions](../operate/interruption.md#recover-pin). A replacement requires the original release inputs. Preserve the original installation, policy and release history.

For a direct Codex-only transfer interrupted after publication to 0.6.2a1 in linked worktrees, follow the [Alpha 2 recovery procedure](../guide/maintenance.md#recover-a-direct-client-switch-to-062a1). The original target stays Alpha 1.

Keep the archive's `LICENSE` and the applicable copyright and permission notices with copied or adapted Graphvon material. Retain `.graphvon/GRAPHVON-LICENSE` where installed. The archive describes its scope separately from project content and dependencies.
