# Graphvon 0.4.1 release notes

**Preview for active Git projects.**
The installation files are `graphvon-0.4.1.tar` and
`graphvon-0.4.1.tar.sha256`. Obtain them through an approved handoff and compare
the archive, manifest, source revision and wheel with the independently trusted
record. A file name, version label or companion checksum alone does not
establish origin or release acceptance.

## First use and project selection

Follow the [source-free starter](../guide/installation.md#short-source-free-starter).
Standard `uv tool run --from "$wheel"` launches the verified wheel without a
Graphvon checkout or global command installation. Select the exact target with
`--preview 0.4.1` and provide its trusted record and local supply. Preview the
effects before approving `--apply`. The pinned launcher wheel is also available separately when listed in
the release record. It must match the wheel in the archive.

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
notes remain in the source checkout and Pages, outside the installation tar.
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

Use the matching candidate's interpreter and absolute private input paths:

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
The candidate has checks for native documentation patches, the supplied Git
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
incomplete. A native-client trial observed this sequence while the task stayed
unaccepted. Stop cannot retract the first message or replace the explicit
required check before delivery. A skipped or failed handler leaves coverage
unconfirmed even when another check reports success.

## Operation and recovery

The entry provides on-demand switching for pinned and identified manual 0.3.0
installations, with the full project profile and applicable client inventory.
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

The following are release-maintainer qualification scenarios, not setup
requirements for every receiving project. A recipient uses its actual
worktrees and selected clients; it need not create 37 worktrees or activate
a client to adopt Graphvon.

Release maintainers check independent selections
in two projects, the correct indexes across 37 worktrees and a late member,
an active client, changed materials, interrupted update and offline return.
Recheck requirement loss, withdrawn authority and missed execution separately
through update, interruption, return and cleanup. Preserve late or active
consumers, restoration inputs and third-party files; equivalent cycles must
not leave unexplained growth. Reproduce the archive from its exact revision and verify what the
recipient actually obtains.

## Changes in 0.4.1

This preview adds in-place review of direct 0.4.0 installations, a transfer
path from a verified manual 0.4.0 supply, and a configurable time budget for
the preflight command. Existing project registrations keep their own commands
and limits until their owner updates them. Installation alone does not grant
trust, authorize an edit or establish delivery.

For a preflight command that needs more time, its owner can select
`GRAPHVON_READ_BUDGET_SECONDS=30` in the command environment and set the
client timeout to 45 seconds. Without a selection the internal budget is
six seconds. The new supplied documentation check has its own 45-second
client timeout. Verify both handlers in the active client, including an
allowed operation and a refusal before effect. Retain the existing controls
until the change is approved.
