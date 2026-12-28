# Graphvon 0.5.2 release notes

<a id="graphvon-051-release-notes"></a>

<a id="graphvon-050-release-notes"></a>

<a id="graphvon-041-release-notes"></a>

**Preview for active Git projects.**
If the v0.5.2 record or required assets are unavailable, stop. For a first installation, use the command under **First installation** in the v0.5.2 release record. For offline use, save its full REST record and follow the archive guide with those published inputs.
The installation files are `graphvon-0.5.2.tar` and
`graphvon-0.5.2.tar.sha256`. Obtain them from the v0.5.2 release when available and compare
the archive, manifest, source revision and wheel with the independently trusted
record. A file name, version label or companion checksum alone does not
establish origin or release acceptance.

<a id="what-changed-in-051"></a>

<a id="what-changed-in-050"></a>

## What changed in 0.5.2

Graphvon 0.5.2 can retry a GitHub GET once if the connection ends unexpectedly (EOF). The retry runs only after the failed attempt ends and uses the time left in the original budget. Preflight still requires two complete observations and refuses the action if they disagree or time runs out.

Keep the verified 0.5.1 preview and its recovery inputs. For a pinned 0.5.1 installation, preview `graphvon-obtain --switch --preview 0.5.2`. For a direct 0.5.1 installation, use `graphvon.transition` with both verified installations. The `--from-bundle` option does not accept 0.5.1. For 0.5.0, first complete and verify the move to 0.5.1 using its own guide. Review each switch and its return separately.

## Shared Git withdrawal in 0.5.1

Graphvon 0.5.1 fixed a problem when the last worktree stops using shared Git hooks. If the checkout and the shared interpreter used different Graphvon versions, removal could delete both hooks and then stop with the local profile still installed. If removal left the profile but both hooks are missing, pause commits across the affected worktrees. A remaining profile cannot enforce those checks. Keep the original checkout, interpreters, profile and journal. Follow [Finish shared Git withdrawal](../guide/maintenance.md#finish-shared-git-withdrawal) before retrying.

### Priorities and project choices

Graphvon 0.5.2 can compare an owner's priorities with a separate plan. It suggests eligible work, estimates completion and flags missing steps for investigation. Estimates depend on the supplied durations, workers and handoffs. A predicted delay can change with a different schedule.

To try it, open **Check priorities and learn from a missed case** in `docs/method/README.md` inside the verified installation tar. Use the verified 0.5.2 environment's `graphvon-evidence coordinate` command. Remove the step that opens the earlier report from the example plan. Leave the order intact. Look for `missing_action`, restore the step and check the independent review. The command runs once on supplied data. It cannot dispatch work, approve a proposal or replace the required delivery check.

### Choose the checks your project uses

In a version 1 selection, new skill and template roles can reference an existing project file by its project-relative `path` and full `sha256`. Keep every other needed role in the map. Graphvon checks the reviewed file in place. It neither supplies nor runs that file. Invoke the selected skill and verify the resulting decision or form on a real task.

With direct `graphvon.adopt`, select either or both Git events in `handlers`. Use `null` for a supplied handler or an object with `sha256` for an existing equivalent. For a client alone, choose `"handlers":{}` and `"codex":true` and review its settings and trust separately. Bind Git action checks only to selected events. Shared Git setup and `graphvon-obtain` require the supplied pair. Verify permitted, refused and skipped cases through the real caller. An omitted event has no coverage from that selection.

## First use and project selection

Follow the [source-free starter](../guide/installation.md#short-source-free-starter).
Standard `uv tool run --from "$wheel"` launches the verified wheel without a
Graphvon checkout or global command installation. Select the exact target with
`--preview 0.5.2` and provide its trusted record and local supply. Preview the
effects before approving `--apply`. Look for the separate launcher wheel
`graphvon-0.5.2-py3-none-any.whl`. It must match the wheel in the archive.

- `--starter` selects the method, both Git checks, the adoption/documentation
  skills and all supplied template roles. Codex stays disabled pending its
  separate reviewed activation.
- `--git` is minimal: method and Git pair, without skills or templates.
- `--profile` keeps the project's reviewed selection. Use it with the applicable
  `--codex-settings` inventory when choosing client integration; do not combine
  that inventory with `--starter`.
- `--global-tool` selects the user-level command through uv. Each project's
  selected release remains independent of that command installation.

Keep the entry version, project-selected release and requested target distinct.
An empty stable channel does not select a preview. The archive's self-contained
`release/README.md` includes bootstrap, verification and recovery, with seven
companion groups. The `guides` group contains only `README.md` and
`release/README.md`; the method guide is in the `method` group. The separate
installation and maintenance pages, these notes and the historical first-release
notes remain in the source documentation, outside the installation tar.
The companion inventory and notice remain unchanged.
The [original 0.2.0 procedure](../guide/installation.md#original-020-manual-installation)
and [first release notes](first-release.md) retain their historical identity.
Existing 0.3.0 archives retain their original commands and recovery inputs.

## Required completion and optional reports

Before actual delivery, the caller must run `require-completion` with a current
version 2 completion record, an independently selected version 2 delivery
inventory and its approved digest. That inventory preserves the original
outcome, intended recipient, scope revision, project root, requirement sources,
current policy, coordinator acceptance and remaining whole-delivery obligations.
Every criterion needs current coordinator acceptance, including already closed
Issues. Explicitly requested personal acceptance is separate.

Use the interpreter from the verified 0.5.2 installation and absolute private input paths:

```bash
GRAPHVON_COMPLETION_INVENTORY="$inventory" \
GRAPHVON_COMPLETION_INVENTORY_SHA256="$inventory_sha256" \
  "$python" -I -B -m graphvon.evidence_check require-completion \
  --input "$completion_input"
```

The check rereads the selected sources, policy and acceptance record. Missing,
changed, withdrawn or mismatched inputs hold completion. Exit 0 means this
required check passed; any nonzero exit holds the dependent action. The caller
must honor that result before the effect and preserve the checked inputs.
Passing grants no authority and does not authenticate records, prove actual
coordinator independence, lock files or query live tracker state.

`completion` and `reconcile` remain optional read-only reports. A version 1
report can say `complete` for matching submitted lists while omitting the
original outcome or other obligations. Such a pass does not satisfy required
completion. The method mapping itself remains version 1; its starter practices
remain proposals. The matching bundle's `docs/method/README.md` distinguishes
these formats and the project's responsibility for current independent inputs.

## Controls before action

Select each critical action against the project's own method and authority.
Graphvon 0.5.2 has checks for native documentation patches, the supplied Git
`pre-commit` and `commit-msg` events, selected Git sends and an explicit
integration check. Their actual invocation and refusal need verification in
the intended client or Git path; installing a definition does not activate it.

The integration command `python -I -B -m graphvon.git_docs integrate` is an
on-demand check. It can require version 2 completion when selected. It does not
perform a merge or configure hosting controls: the native caller must run it
before integration, honor a hold and preserve the checked index and parents.
A Git send check does not cover arbitrary messages or other publication tools.

Stop runs after an assistant message is visible to the transport. With current
authority it can request one continuation, then report a hold if work remains
incomplete. An earlier native-client trial observed this sequence while the task stayed
unaccepted. Stop cannot retract the first message or replace the explicit
required check before delivery. A skipped or failed handler leaves coverage
unconfirmed even when another check reports success.

## Operation and recovery

The entry provides on-demand switching for pinned and identified manual
0.3.0, 0.4.0 or 0.4.1 installations, with the full project profile and applicable client inventory.
Shared setup and transfer identify their common executor separately from each
local release. Use only a freshly reviewed plan for the actual consumers;
available CLI parameters do not establish qualification of every combination.

Follow [maintenance](../guide/maintenance.md) to retain both installations,
trusted records, dependency supply, selected method, profile and recovery
evidence. After interruption, reconcile the surviving effect before retrying
the same request. Complete a pending transition before returning. Recheck
actual events after either direction. Preserve uncertain or still-used
material until its owner can reconcile it.

A recipient handoff includes verified input identities, selected versions and
bindings, observed checks and limits, retained recovery inputs and each
remaining action with its owner and retry condition. Keep private paths and
diagnostics outside shared instructions. Release acceptance remains pending
until that recipient can obtain the authorized bytes and repeat the required
checks.

## Release qualification

Check the installation in the worktrees and clients your project actually uses. Verify each project's selection and index, including any worktree added after setup. Before an update, rehearse interruption and offline return. Check that changed requirements, withdrawn authority and missing checks hold the affected operation. Keep recovery inputs, shared resources still in use and third-party files intact. These scenarios describe what to verify in your environment. The release does not establish coverage of every combination.

<a id="changes-in-041"></a>

## Preflight settings introduced in 0.4.1

Graphvon 0.4.1 introduced a configurable time budget for preflight. Existing project registrations keep their own commands
and limits until their owner updates them. Installation alone does not grant
trust, authorize an edit or establish delivery.

For a preflight command that needs more time, its owner can select
`GRAPHVON_READ_BUDGET_SECONDS=30` in the command environment and set the
client timeout to 45 seconds. Without a selection the internal budget is
six seconds. The supplied documentation check has its own 45-second
client timeout. Verify both handlers in the active client, including an
allowed operation and a refusal before effect. Retain the existing controls
until the change is approved.
