# Graphvon 0.5.2 preview

Graphvon 0.5.2 can retry a GitHub GET once if the connection ends unexpectedly (EOF). The retry runs only after the failed attempt ends and uses the time left in the original budget. Preflight still requires two complete observations and refuses the action if they disagree or time runs out.

<a id="graphvon-051-preview"></a>

<a id="graphvon-050-preview"></a>

<a id="graphvon-041-preview"></a>

Graphvon 0.5.1 fixed a problem when the last worktree stops using shared Git hooks. If the checkout and the shared interpreter used different Graphvon versions, removal could delete both hooks and then stop with the local profile still installed. If removal left the profile but both hooks are missing, pause commits across the affected worktrees. A remaining profile cannot enforce those checks. Keep the original checkout, interpreters, profile and journal. See [Finish shared Git withdrawal](../guide/maintenance.md#finish-shared-git-withdrawal).

Open the Graphvon 0.5.2 preview release record. Stop if the preview or its required files are unavailable. For a first installation, use Bash at the root of a Linux Git checkout with one worktree and free default hook slots. Have Python 3.11 or later, uv, sha256sum, Git with `git hook run`, authenticated GitHub CLI read access and an approved PyYAML source ready.

For a new checkout use the starter command in that record. Check that it verifies the wheel against **Wheel SHA-256** before launch and selects `--preview 0.5.2 --starter`. Review the files, method and hooks before typing `apply`. Press Enter to stop. For offline setup save the full response from `gh api repos/YuriyKrasilnikov/graphvon-kit/releases/tags/v0.5.2` at a fresh absolute path, verify the installation tar against **Archive SHA-256** before extracting it and check its full **Source revision** and wheel digest. Stop on any mismatch. GitHub source snapshots omit the built wheel.

Graphvon helps a team turn a request into a task, choose project checks and leave a result another contributor can verify.

Start with the [0.5.2 release notes](../releases/active-projects.md) and [source-free installation](../guide/installation.md#start-the-052-preview-without-a-source-checkout). Verify the selected inputs and the checks in your own installation. For offline setup, use the verified archive and its guide.

For 0.5.2, look for `graphvon-0.5.2.tar` and `graphvon-0.5.2.tar.sha256`. After verifying the archive and launcher wheel, use the [short starter route](../guide/installation.md#short-source-free-starter): `uv tool run --from "$wheel"` launches the trusted command with the exact `--preview 0.5.2` target, local record and supply. `--starter` selects the Git checks, skills and templates; Codex needs separate reviewed activation. `--git` remains minimal, `--profile` keeps project choices, and `--global-tool` changes only the user-level command selection.

The installed command, each project's selected release and the requested target are separate. A new command does not update existing projects. Choose an exact preview explicitly. Use the project's own method decisions and working checks; the starter offers missing practices. Invoke the selected skills and verify their results on the actual task.

Keep both installations and recovery inputs through update and return. Account for shared worktrees and active clients before cleanup. Follow [maintenance](../guide/maintenance.md#operate-and-return-from-the-052-preview) for the handoff and the limits of the currently documented private-pair route. Before completion the coordinator checks the original outcome, intended recipient and every current criterion independently of the submitted work list. A closed Issue or a successful comparison alone cannot establish delivery.

Before delivery, `require-completion` needs independent version 2 delivery inputs, current requirement sources and policy, and coordinator acceptance for every criterion. A legacy optional report's success is insufficient. Verify that the actual caller honors a hold before effect. Stop can request continuation after a first message is already visible; it cannot retract that message. Follow [installation](../guide/installation.md) for the required check and the limits of observed controls.

## Try the priority check

Graphvon 0.5.2 can compare an owner's priorities with a separate plan. It suggests eligible work, estimates completion and flags missing steps for investigation. Estimates depend on the supplied durations, workers and handoffs. A predicted delay can change with a different schedule.

To try it, open **Check priorities and learn from a missed case** in `docs/method/README.md` inside the verified installation tar. Use the verified 0.5.2 environment's `graphvon-evidence coordinate` command. Remove the step that opens the earlier report from the example plan. Leave the order intact. Look for `missing_action`, restore the step and check the independent review. The command runs once on supplied data. It cannot dispatch work, approve a proposal or replace the required delivery check.

To keep a project skill or form, [choose the checks your project uses](../guide/installation.md#choose-the-checks-your-project-uses). For existing projects, [preview an update and return](../guide/maintenance.md#update-a-project-to-052).

## Original 0.2.0 preview and commands

Start at the public [Graphvon 0.2.0 installation preview](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v0.2.0). Choose the release assets `graphvon-0.2.0.tar` and `graphvon-0.2.0.tar.sha256`. The installation tar includes the wheel and companion files. GitHub's source snapshots omit the built wheel. Use the release's **Verified inputs** and archive guide. Stop if the digest or source revision differs.

Use a local Linux Git project and Python 3.11 or later. Creating files in the project and its Git directory requires `O_TMPFILE` and `linkat` via `/proc/self/fd`.

1. Read the [release notes](../releases/first-release.md) for the published bundle and support limits. Development builds can differ even at the same version.
2. Follow the [original 0.2.0 manual installation](../guide/installation.md#original-020-manual-installation) for a read-only preview from your Git root. To fill one gap, try the first guide copy with approval for both the template and the shared MIT notice.
3. [Recover a missing check, revise a method or resume a task](../guide/maintenance.md). Review what Git tracks before removing the setup so you keep project decisions and working checks.

## Obtain a release for Git checks

The [installation guide](../guide/installation.md) also describes `graphvon-obtain` from a verified 0.5.2 wheel. This installed command selects an exact preview or a stable release from a fresh shell without a source checkout or manual interpreter selection. It preserves the five existing commands. The public 0.2.0 preview remains available through the manual route above with its original commands.

Review the selected release's plan before connecting the Git pair. The first check can block because the new method is missing from the index. With the pair verified, stage only the reviewed and approved files and retry with `git hook run pre-commit`. Look for the selected handler's decision.

Each checkout keeps its own interpreter, even if a new repository later uses the same path. For the minimal 0.3.0 `--git` selection, use `--withdraw` to preview removal and handoff. For the published 0.2.0 preview, keep the private installation and use its own client for removal or restoration. Keep the installation while another consumer needs it. [Review withdrawal, recovery or reuse after manual removal](../guide/maintenance.md) with the owners before changing a binding.

An original 0.3.0 pin with the supplied private Git pair can request a compatible update and return using the verified newer command. Keep one worktree, the same project selection and both recovery supplies. Compare the global `entry`, receiving `project`, and active release and interpreter separately. Installing the command alone never updates project pins, and an empty stable channel never selects a preview.

Use `--switch` to preview and add `--coordinated` to review approval. After `switched`, use `--check-git` with an approved message file to observe both events on the real index. The command stages or commits nothing. Check valid, deliberately refused and corrected examples in a disposable copy; expected rule refusals do not roll back the release. Unreadable messages or selected staged documents, including under warning rules, leave events unconfirmed. Missing, inactive or wrong handlers and setup or execution failures also cannot establish success.

After interruption, repeat the same target with its trusted record. An unchanged verified preparation resumes; incomplete or changed nested contents are retained for their owner. Follow the [maintenance recovery steps](../guide/maintenance.md) before changing or removing any surviving directory. Shared hooks, additional worktrees and client registrations need their own maintenance route.

## How do I know a check ran?

Installing the wheel makes commands available. Check the active Git hooks and the enabled, trusted Codex registration separately. Help output and a `prepared` result from `verify` leave execution unconfirmed.

Try an allowed change and a required refusal. Match each event to the expected handler and its decision, then check what changed. A different check can refuse the same action. If the intended handler was skipped, inspect the result and recover the connection before relying on it.

## Checkout inspection

Graphvon 0.5.2 provides offline `graphvon.adopt inspect`. The published 0.2.0 preview lacks this command. From a healthy 0.5.2 installation, compare the current checkout's Git hooks, bound interpreters and recovery record even if the original bundle is gone. Keep the reported paths private. A stable reading can still show a broken check. Follow [maintenance](../guide/maintenance.md) to interpret the result.
