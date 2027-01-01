# Disconnect and retire a setup

Before disconnecting Graphvon, decide which checks must keep working, which files the project will retain and who still needs each interpreter. Stable 0.6.1, Alpha 1, Alpha 2 and Alpha 3 can have separate project, shared and user installations. Keep each release's original inputs and guide.

If you enabled [Alpha 3 feedback](../work/feedback.md#stop), decide whether to disable it or clear the local records before retiring the interpreter. A copy already handed to a reader stays with that reader.

## Review the proposed effects

From the original Git root, [identify the active provider](../guide/maintenance.md#active-provider). Preserve the journal, settings, index and original selection. Check working files against the index and any copy in `HEAD`. A supplied, untracked file may be deleted. Look for an explicit handoff for material the project needs. Keep the license notice with retained material.

For a **direct installation**, use the original verified interpreter and inputs for [a fresh removal plan](../guide/maintenance.md#disconnect-the-setup). Review owners, consumers, restoration, blocked entries and unmapped files. After approval, `graphvon.adopt remove` takes the current `removal_id` through `--plan`. The `plan_id` belongs to installation. Detach dependent client registrations before their prerequisites. Keep a supplied Git pair together. Check `results`, `blocked` and `unmapped` even on a nonzero exit.

For an eligible **managed pin**, preview [withdrawal](../guide/maintenance.md#withdraw-the-entrys-selection) with `--withdraw` from an independent verified launcher using the original channel and selection. Coordinate all affected users before confirmation. Check for `retired`. Verify retained project files and restored settings. Confirm that the selected registrations and private supply are gone. The original 0.2.0 preview requires its own manual procedure.

<a id="shared-pair"></a>

## Account for shared Git checks

Pause commits, competing writers and changes to worktree membership. List the registered worktrees. From each root inspect the effective paths.

```bash
git worktree list --porcelain
git rev-parse --git-common-dir
git rev-parse --git-path hooks/pre-commit
git rev-parse --git-path hooks/commit-msg
```

Match each local profile and journal against the common `graphvon-shared/pair/state.json` and the [shared executor](../guide/maintenance.md#linked-worktrees-and-the-supplied-git-pair). If the main checkout leaves first, a linked checkout can still need both hooks. With the checkout and common owners' approval, use the reviewed shared removal procedure. Check both events in remaining participants and inactivity in the withdrawn checkout. After the last selection, confirm both slots are free and the common record is absent.

If both hooks disappeared but the last profile remains, keep commits paused. The [special last-member procedure](../guide/maintenance.md#finish-shared-git-withdrawal) covers an original 0.4.1 or 0.5.0 selection with its recorded 0.4.0 shared executor. For other combinations preserve the records and resolve the gap with the common owner.

## Check what remains

After a lost reply, [inspect the interruption](interruption.md). Missing files alone cannot establish withdrawal. Before moving a worktree, [confirm a complete exit](../guide/maintenance.md#complete-the-exit-before-a-move). A partial removal can leave local bindings. Use `--rebind` only after independently confirmed full manual removal, with an eligible intact supply, trusted record, retained notice and free slots. Preview and approve reuse separately.

Before [retiring an environment](../guide/maintenance.md#retiring-installation-data), account for running clients, inherited hooks and other projects. If you only need to replace one check, [keep the existing practice](../start/index.md#existing-project) and review the affected binding.
