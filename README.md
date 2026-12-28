# Graphvon

Graphvon 0.5.2 can retry a GitHub GET once if the connection ends unexpectedly (EOF). The retry runs only after the failed attempt ends and uses the time left in the original budget. Preflight still requires two complete observations and refuses the action if they disagree or time runs out.

Graphvon helps a team turn a request into a task, choose checks and leave a result another contributor can verify. A new project can choose or adapt the starter practices. An established project can fill one gap and keep its working checks.

Graphvon 0.5.1 fixed a problem when the last worktree stops using shared Git hooks. If the checkout and the shared interpreter used different Graphvon versions, removal could delete both hooks and then stop with the local profile still installed. If removal left the profile but both hooks are missing, pause commits across the affected worktrees. A remaining profile cannot enforce those checks. Keep the original checkout, interpreters, profile and journal. See [Finish shared Git withdrawal](release/README.md#finish-shared-git-withdrawal) before retrying.

## Installation

Open the Graphvon 0.5.2 preview release record. Stop if the preview or its required files are unavailable. For a first installation, use Bash at the root of a Linux Git checkout with one worktree and free default hook slots. Have Python 3.11 or later, uv, sha256sum, Git with `git hook run`, authenticated GitHub CLI read access and an approved PyYAML source ready.

For a new checkout use the starter command in that record. Check that it verifies the wheel against **Wheel SHA-256** before launch and selects `--preview 0.5.2 --starter`. Review the files, method and hooks before typing `apply`. Press Enter to stop. For offline setup save the full response from `gh api repos/YuriyKrasilnikov/graphvon-kit/releases/tags/v0.5.2` at a fresh absolute path, verify the installation tar against **Archive SHA-256** before extracting it and check its full **Source revision** and wheel digest. Stop on any mismatch. GitHub source snapshots omit the built wheel.

**Graphvon 0.5.2 preview.** Download `graphvon-0.5.2.tar` and `graphvon-0.5.2.tar.sha256` from that release and [verify its inputs](release/README.md#bootstrap-an-exact-preview-with-standard-tools). The shipped guide describes [transfer interfaces](release/README.md#check-transfer-interfaces-together) and their limits.

Before the first offline use, follow [Save the REST release record](release/README.md#save-the-rest-release-record): save the full `gh api` response at a fresh absolute path in the initial download directory. `gh release view --json` is display-only and cannot supply `--record`. Check the exact tag, draft/preview flags, release identity and **Verified inputs** there.

After verification, set `wheel` to the trusted launcher's absolute wheel path, keep `record` as that saved REST file, set `supply` to its local archive and dependency supply, and `python_executable` to the chosen Python. From the receiving Git root, the short route is:

```bash
UV_FIND_LINKS="$supply" UV_NO_INDEX=1 \
  uv tool run --offline --no-config --no-python-downloads \
    --python "$python_executable" --from "$wheel" \
    graphvon-obtain --preview 0.5.2 --starter \
    --record "$record" --offline "$supply" --apply
```

Omit `--apply` to preview; approve the complete plan before applying. No Graphvon checkout or global command installation is needed. In 0.5.2, `--starter` selects the method, Git pair, skills and templates. Codex remains a separate reviewed activation. `--git` is minimal and omits skills and templates; `--profile` preserves the project's own selection. The first Git check can ask you to review and stage the selected materials. Repeat the check on your actual index. Follow the shipped guide to [launch the trusted wheel](release/README.md#launch-the-trusted-wheel-without-a-global-installation) and [review and run the first check](release/README.md#review-and-run-the-first-check), including a refused Git check and valid retry.

Keep three identities separate: the installed command (`entry`), the project's selected release and interpreter, and the requested target. Installing a newer command leaves project selections unchanged. Request a preview by exact version; an empty stable channel never selects one. Do not use the old 0.3.0 wheel to run a command it does not contain.

## Try the priority check

An analyst needs an older report to show the same currency in preview and export. If a planner drops the step that opens the old file, the team could finish every listed task and still miss the request.

1. Open [Check priorities and learn from a missed case](docs/method/README.md#check-priorities-and-learn-from-a-missed-case) in the extracted archive. Copy the two examples into a private directory as `order.json` and `state.json`. Keep the owner's order separate from the plan.
2. Use `graphvon-evidence` from a verified 0.5.2 environment. The starter leaves global commands unchanged. For a separate installation, use **Install and preview** in the archive guide and run its `bin/graphvon-evidence` by absolute path. From the example directory run the two commands below.
3. Save the first command's `basis` value. Expect the second to report `incomplete` with exit 1. Read the proposed work and independent review in `schedule`. In a trial copy, remove the `open` action from the plan alone. Repeat the second command and look for `missing_action` and an investigation in `learning.proposals`.
4. Restore the plan and follow the guide's example with the original basis and both observations. Expect `complete` with exit 0. Invalid input gives exit 2. For real work, keep actual evidence and check the reviewer and recipient independently.

```bash
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json" --basis
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json"
```

Repeat the second command after a change, a handoff or a refusal. Keep the original basis on old observations. The report uses supplied facts and estimates. It cannot monitor work, assign people, grant permission or establish delivery. An owner can accept a proposed check on a new revision, then verify it against the missed case and a working example. Keep the separate completion check.

<a id="update-a-project-to-051"></a>

<a id="update-a-project-to-050"></a>

## Update a project to 0.5.2

Keep the verified 0.5.1 preview and its recovery inputs. For a pinned 0.5.1 installation, preview `graphvon-obtain --switch --preview 0.5.2`. For a direct 0.5.1 installation, use `graphvon.transition` with both verified installations. The `--from-bundle` option does not accept 0.5.1. For 0.5.0, first complete and verify the move to 0.5.1 using its own guide. Review each switch and its return separately.

Updating the launcher alone leaves project selections unchanged. The separate `--recover` command applies only to direct 0.4.0 and 0.4.1 installations.

Keep the original checkout, release record, interpreter, bundle, profile, decisions and recovery journal. Keep both installations and dependency supplies through the return test. Use the verified 0.5.2 launcher in the original Git root. For a settled 0.3.0, 0.4.0, 0.4.1 or 0.5.1 selection managed by `graphvon-obtain` with one worktree and the supplied Git pair, preview with `graphvon-obtain --switch --preview 0.5.2`.

For a compatible manual 0.4.1, 0.4.0 or 0.3.0 installation with the supplied pair and a settled version 2 journal, add `--from-bundle "$prior_bundle" --from-python "$prior_python" --from-record "$previous_record" --profile "$profile"` with the original absolute paths and full selection. For active clients and shared hooks, review the additional inventory and executor inputs in **Check transfer interfaces together** in the 0.5.2 archive guide. Use the original 0.2.0 guide for 0.2.0.

Check the proposed source, destination and affected consumers. Pause writers and dependent events before repeating the reviewed command with `--coordinated`. After a switch, check the interpreter, index and actual client registrations. With the supplied local pair, run `graphvon-obtain --check-git --preview 0.5.2 --message "$message"` using an approved message file at an absolute path. Inspect both decisions and test a refusal and corrected retry in a disposable checkout.

Finish any pending switch before returning. With the same launcher, preview the saved selection using its exact earlier version and record, for example `graphvon-obtain --switch --preview 0.4.1 --record "$previous_record"`. Review again before adding `--coordinated`, then repeat the checks. The 0.3.0 and 0.4.x releases cannot read new project roles or a partial event selection. Keep the original compatible profile for the round trip.

## Historical 0.2.0 manual installation

The public [Graphvon 0.2.0 installation preview](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v0.2.0) remains historical. Download `graphvon-0.2.0.tar` and `graphvon-0.2.0.tar.sha256` for that version. The tar contains the wheel and companion files. GitHub's source snapshots lack the built wheel.

Use **Verified inputs** on that release and follow its archive guide (`release/README.md` in the tar). Check the archive SHA-256 before unpacking, then the manifest version, source revision and wheel SHA-256 before installing. Stop on any mismatch. Install the named wheel in a fresh environment. No Graphvon checkout or contributor setup is needed.

Use a local Linux Git project, Bash, tar, sha256sum, uv and Python 3.11 or later. Use the Codex CLI for the client checks. The original 0.2.0 route requires `O_TMPFILE` and `linkat` through `/proc/self/fd` on both the project and Git directory filesystems. Check each release's archive guide for its storage requirements.

Preview the setup from your Git root, even before the first commit. Use the archive guide's absolute paths for `python` and `bundle`.

```bash
"$python" -I -B -m graphvon.adopt plan --bundle "$bundle"
```

Expect no project changes. This read-only preview omits the Codex settings inventory and cannot confirm filesystem support for writes. Leave shared hook slots with their owner. Follow the guide to review the configured plan and prerequisites.

Before setup, coordinate with other editors so their writes cannot overlap yours. Matching bytes alone do not prove ownership. Hold removal if ownership is uncertain. Apply only approved items with the current `plan_id`. Keep the bundle and inputs for recovery.

**First guide copy.** On a fresh setup, get approval for both the notice and the template before using `--only license --only template:guide`. If only the template is approved, stop. A later copy can omit `--only license` when a fresh preview shows the notice already bound and unchanged.

The Python package and the Graphvon material in all seven companion groups share the MIT terms in `LICENSE`. Keep the copyright and permission notice in `.graphvon/GRAPHVON-LICENSE` with copies or substantial portions, including adaptations. Your project and third-party dependencies keep their own licenses.

### Did the check run?

- **Installed.** The 0.2.0 wheel supplies `graphvon-preflight`, `graphvon-issue`, `graphvon-draft`, `graphvon-evidence` and `graphvon-push`. Help output shows that a command loads. Installation grants no trust, assignment or permission to edit.
- **Active.** Inspect the effective Git hooks and their interpreter. In a fresh Codex session, use `/hooks` to confirm the enabled, trusted `graphvon.ai_docs` handler for native `apply_patch`. Even a `prepared` result from `verify` leaves execution unconfirmed.
- **Observed.** In a disposable project, try an allowed change and a required refusal. Match the handler, version and decision to each event. Inspect what changed. A different check can refuse the same edit. If the expected handler was skipped, check the connection with its owner and repeat both cases after repair.

Try `$graphvon-adopt Help me tell whether a check ran`. Use `$graphvon-documentation` to trace the answer to the instructions a teammate will follow. Compare working and disconnected checks in a disposable copy.

## Choose the project's practice and retain the handoff

Use the project's current requirements, decisions and working checks. The [method starter](docs/method/README.md) offers proposals; copying it selects no practice. Resolve the selected skill and each form by their actual role and path, invoke the skill explicitly and check its result on the task. A first local task needs no remote or Issue unless the project requires one.

Keep the verified archive, manifest, dependency supply, original selection, method decisions and recovery records available to their consumers. Follow the shipped guide to [resume an interruption](release/README.md#resume-interrupted-preparation-or-switching), [switch and return](release/README.md#switch-the-pinned-git-pair-and-return) or [withdraw a selection](release/README.md#withdraw-the-entrys-selection). Shared or active consumers need the applicable [coordinated transfer procedure](release/README.md#check-transfer-interfaces-together) and their own checks; a private-pair example does not qualify them. A missing record is a recovery problem, never permission to adopt unknown files.

Before claiming completion, compare the original outcome and intended recipient with independently recovered current obligations. The coordinator checks every criterion, including already closed Issues; personal acceptance applies only when requested and does not replace that check. Use the [completion procedure](docs/method/README.md#finish-each-issue-and-account-for-branches), retain each open action and distinguish a comparison report from an enforced refusal before action.

Before actual delivery, call `require-completion --input …` with version 2 delivery inputs, an independent current inventory and its approved digest. It requires current requirement sources, policy and coordinator acceptance for every criterion. A legacy `completion` report's success is insufficient. Verify that the calling path honors a hold before effect. Stop can request continuation after a first message is already visible; it cannot retract that message. The archive guide covers manual adoption, group transfer and the current `--global-tool` CLI. Their presence does not qualify combined support; global-tool selection remains separate from each project's pin.

## Obtain a release for Git checks

Graphvon 0.5.2 supplies the installed `graphvon-obtain` command alongside the five existing commands. Install a separately verified wheel using the archive guide, then open a fresh shell and check which `graphvon-obtain` it resolves. Its operational work uses its own interpreter with `-I -B`. Use a trusted Python startup environment, as in the launcher checks in the archive guide. No source checkout or manual interpreter selection is needed for the installed command.

The example selects the published 0.3.0 preview for a new checkout. From the receiving Git root, with the prerequisites above, Git supporting `git hook run`, authenticated GitHub CLI read access and free default hook slots, run

```bash
graphvon-obtain --preview 0.3.0 --git --apply
```

The entry reads the release's **Verified inputs**, checks the downloads and prepares a private uv environment for this checkout. Keep the uv cache outside the project, its Git directory and the installation. Inspect the loaded version, method, notice, Git pair, profile and recovery effects. Type `apply` only after approval of the full plan. Omit `--apply` for a preview without project changes.

The report distinguishes `entry` (the launcher installation), `project`, and the selected `release` and `python`. A newer global command leaves each project's pin unchanged. The source entry remains available: set `source` to a separately verified extracted distribution outside the project and substitute `python3 -I -B "$source/src/graphvon/obtain.py"` for `graphvon-obtain`. See “Start without installing Graphvon” in this revision's `release/README.md` for the existing source route. If you already selected 0.2.0, keep that choice for repeat checks.

`--apply` installs the pair only on first setup. An existing setup must match its original checkout, Git directory and verified installation. Preserve an incomplete setup for recovery. A new repository at a reused path gets a separate environment.

The first `pre-commit` checks the real index. The entry stages nothing. If the prepared pair blocks because the new method is missing from the index, review and stage only the approved method and notice. Run `git hook run pre-commit` from the same Git root and look for `graphvon pre-commit: passed`.

To recheck the installation and run the hook from a fresh shell, repeat the installed command above. An unchanged installation needs no release lookup or uv cache. See “Obtain a verified release” in this revision's `release/README.md` for trusted entry selection, offline use and recovery.

The published 0.2.0 client supports setup and repeat checks. For removal or restoration, keep its private installation and follow “Use the original 0.2.0 client” in this revision's `release/README.md`.

For the 0.3.0 example, replace `--apply` with `--withdraw`. Review project handoffs, deletions and the size and owner of this checkout's private installation. Keep required checks working and stop other users and writers before any coordinated removal. After confirmed manual removal, review `--rebind` with the original release record to reuse an intact installation. Follow “Withdraw the entry's selection” in `release/README.md` before approving either operation.

### Switch a pinned checkout

Use the verified newer `graphvon-obtain` from the same Git root. This retained example covers an original published 0.3.0 pin with a settled version 2 adoption, one worktree, the supplied pair in private default hook slots and the unchanged project selection. Both installations need compatible materials and the same base Python. The newer transition client runs both directions and validates both Git providers; the original wheel stays intact. For manual 0.3.0, shared-pair or active-client cases, use the current coordinated interfaces in the archive guide and qualify the actual combination. The published 0.2.0 journal, configured slots and foreign handlers retain their own maintenance constraints.

For a compatible stable target, set `target` to its exact version. Compare metadata first if needed. For the switch, pause other writers, Git events and users of both installations through verification. Run the commands separately.

```bash
graphvon-obtain --check-update --stable "$target"
graphvon-obtain --switch --stable "$target" --coordinated
```

Use `--preview VERSION` for an exact preview. To work offline, add `--record "$record" --offline "$supply"` with the trusted target record and local assets described in “Obtain a verified release” in `release/README.md`. The switch uses the saved selection. Review both release identities, the interpreter paths, retained files and proposed effects. Type `switch` to approve that plan or press Enter to cancel. Omitting `--coordinated` gives a preview only. A preview or cancellation discards a new, unchanged preparation if no consumer has claimed it.

`switched` records the selected release and bindings; `events: not observed` leaves execution outstanding. In a fresh shell, use a reviewed index and an approved message file at the absolute path `message`. The following keeps the saved project selection and runs only the supplied pair through Git.

```bash
graphvon-obtain --check-git --stable "$target" --message "$message"
```

The check stays local and stages or commits nothing. It reports each event's fresh decision and compares it with `passed` by default. In a disposable copy, exercise a valid example, a rule violation and a corrected example for both events. For deliberate violations, add `--expect-pre-commit blocked --expect-commit-msg blocked`; use `warning` when the project rule calls for it. A missing subject or required heading in readable input can establish an expected rule outcome. Unreadable messages or selected staged documents leave events unconfirmed, even under warning rules. Missing or inactive handlers, wrong bindings, setup errors and execution failures also cannot establish an observation. An expected rule refusal leaves the release selected. An interrupted check must repeat both events.

To return to the original preview, use its trusted record. After completion, check both events again.

```bash
graphvon-obtain --switch --preview 0.3.0 --record "$previous_record" --coordinated
graphvon-obtain --check-git --preview 0.3.0 --message "$message"
```

Each retained version reuses its own bundle, pin and environment without a new download. The newer executor also handles return and a later forward switch. Withdrawal covers only the selected installation. Preserve other consumers and their inputs.

If interrupted, keep events paused and wait for the writer to stop. Keep the journal, both installations, the checkout's `.switch` receipt and its `.versions` directory together. Retry `--switch` with the same exact target and record. Review the fresh plan before approving completion of preparation, remaining effects or confirmation of an already published release. Finish a pending switch before requesting a return.

The receipt identifies the exact `choice.json` in `.versions`. A newly published choice also identifies its preceding receipt so an interruption between writes can be recognized. If the choice is stale or missing after activation, even after returning to the initial release, restore the matching evidence with its owner. Preserve changed files and unresolved staging names for reconciliation. Never infer the active release from the two pins alone.

Preparation before the first receipt uses creation identity and a private directory attribute; this needs filesystem support for directory birth identity and user extended attributes. A retry reuses an unsealed bundle only after comparing its entire tree with the trusted archive. Successful installation records its verified seal before returning, allowing automatic retry immediately afterwards if unchanged. A handled dependency failure removes an unused preparation only when its contents are proven unchanged. Unknown, additional or changed contents are retained. If a `venv` lacks completion evidence, its owner can preserve it outside the preparation after checking consumers, then retry with a fresh environment. Keep the outer preparation directory and its evidence in place. Unknown directories without creation evidence require owner reconciliation. Cancellation and error cleanup never delete unconfirmed nested content.

Rejected release contents, including a conflicting wheel checksum, also release an unchanged unused preparation so the prior pin remains usable. Pin records are fully written and verified before publication. Retry the same approved target after interruption; preserve any unknown partial record or named staging remnant for owner reconciliation.

For an interrupted withdrawal, repeat `--withdraw` with the same release, channel and selection. The receipt can identify the last step even after the verified empty installation directory has been removed. Check the displayed directory and removal plan, then repeat with `--coordinated` and type `finish` only after confirming that other users and writers have stopped. A missing directory alone cannot authorize removal. Leave any replacement directory intact for its owner.

## Checkout inspection

Graphvon 0.5.2 includes `inspect`. The published 0.2.0 preview uses the earlier `plan` and `verify` commands. Check each interpreter and its installed version before inspection.

From the receiving Git root, set `venv` to the absolute path of a healthy 0.5.2 environment. The original bundle and interpreter can be missing.

```bash
"$venv/bin/python" -I -B -m graphvon.adopt inspect
```

Keep this local report private. Compare `inspector.python` with the `provider.python` for each recognized Git hook. An inactive checkout can still depend on a shared interpreter to report inactivity. Check `profile.inputs` for missing or changed method inputs. A stable reading can show missing dependencies or unknown ownership. Check actual invocation separately.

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


<a id="verify-the-published-wheel"></a>

## Build the wheel from a source checkout

For a local source build, keep the output separate from the published installation. Check the source revision, Python interpreter, dependencies and build backend. A local wheel can have the same version as the published wheel and different contents. For the installation procedure above, use the release wheel and verify it against **Wheel SHA-256**.
