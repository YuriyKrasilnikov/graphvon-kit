# Find a command, field or symptom

To identify the interpreter a check uses, [inspect its binding](../guide/maintenance.md#active-provider). If a check never ran, [trace the event](../operate/troubleshoot.md). If a command lost its reply, [establish the last effect](../operate/interruption.md) before repeating it.

<a id="commands"></a>

## Six console commands

Stable 0.6.1 and Alpha releases 2 through 6 supply these commands. Run the entry from the verified environment for the selected release. Use absolute paths for private input files. Keep reports containing project details with their authorized readers.

| Command | Inputs and useful output | Possible effects |
| --- | --- | --- |
| `graphvon-obtain` | Select `--stable 0.6.1` or `--preview 0.6.2a6`. Supply the trusted release JSON with `--record` and an asset directory with `--offline`. Inspect the release, interpreter and plan. | An [installation preview](../guide/installation.md) can prepare a private environment. `--apply` can install files and register checks. See the other modes below. |
| `graphvon-issue` | `check` reads a version 1 JSON request on stdin naming `project_basis`, `proposal` and `mode`. Inspect structure and source coverage even at exit zero. | `check` reads sources. An authorized `create` can record an attempt and publish an Issue. `reconcile` can update that record from a native observation. [Resolve an uncertain result](../work/change-request.md) before another submission. |
| `graphvon-draft` | `check` reads version 1 JSON on stdin with `project_basis`, `issue_contract`, `draft` and `mode`. Examine `composition` and `next_action`. | Can read remote sources. Leaves the [Draft](../work/change-request.md#draft), assignments and files unchanged. |
| `graphvon-preflight` | Read a native patch event on stdin. Inspect the JSON decision. `snapshot` reads the basis for `--repository`, `--issue` and `--pull`. `session-start` reads a startup event. | Reads assignments and sources. No subcommand grants edit authority or applies a patch. |
| `graphvon-push` | `check` reads Git update lines on stdin with `--policy`, `--remote-name` and `--remote-location`. Inspect `checked`, `literal_found` or the reported failure. | Checks declared literals without sending. `install` and `uninstall` take JSON on stdin and can change the [pre-push registration](../integrate/git.md#send). |
| `graphvon-evidence` | Use `check`, `coordinate`, `completion`, `reconcile` and `require-completion` for [reports and decisions](evidence.md). Alpha 6 adds `practice` for a [local review](#project-practice). `stop` reads a client event. | Reports leave delivery to the caller. `reservations` can [change the local store](clients.md) only with matching `--write`. |

For a pinned checkout, `--check-update` compares releases. If the comparison is unavailable, inspect the pin and journal. `--check-git` exercises a selection with only supplied Git handlers. Observe project handlers with their owner. `--switch` can change the selected release with `--coordinated` and explicit approval. `--full-upgrade` also covers selected providers. `--global-tool` changes user tools separately. `--withdraw` can remove a confirmed installation. Review [ownership](compatibility.md) before `--rebind` after complete manual withdrawal. Reserve `--recover` for the documented direct 0.4.0 and 0.4.1 cases.

Alpha 6 has a separate [managed Alpha 4 recovery](../operate/interruption.md#recover-pin). Use the verified independent Alpha 6 interpreter with `-I -B -m graphvon.obtain --recover-pin`, the original Alpha 4 record and supply, and an independently retained selection. Inspect the plan before authorizing any replacement. An ordinary switch cannot certify a changed installation.

<a id="project-practice"></a>

## Check a practice in Alpha 6

Use the project's [practice decision](../method/practices.md#review-a-local-practice-decision) and [local reservation](../integrate/service-review.md#check-a-local-reservation) instructions. Run the verified Alpha 6 entry. Keep project files and the private store local.

- `graphvon-evidence practice --input RULE --basis` identifies the project, action, owner, recipient and requirement revision under review.
- `graphvon-evidence practice --input DECISION` checks the choice and returns its receipt. A receipt alone gives no authority to change a practice.
- At a [configured reservation](../integrate/service-review.md#check-a-local-reservation), compare the result for the required action with a valid independent request. A hold leaves the affected claim open.
- After an observed outcome, `graphvon-evidence practice --store DB --input OBSERVATION` checks the submitted evidence against the recorded decision. Compare the result with the actual recipient's experience separately.

Feedback collection can remain disabled. A project can keep a working practice and record what would justify reconsidering it.

<a id="local-management-in-the-alpha-4-candidate"></a>

<a id="local-management-in-alpha-4"></a>

## Local management since Alpha 4

[Choose the roots and grants](../operate/manage.md) with each project owner. Use `graphvon-obtain manage` or `python -I -B -m graphvon.manage` with a verified Alpha 6 interpreter. Both reach the same subcommands.

| Task | Command and effect |
| --- | --- |
| Join or leave | `register` sets local choices and replaces an earlier registration. `detach` leaves the installation in place. |
| Inspect | `list` shows registered entries. `status` checks selected projects. `feedback` reads permitted summaries separately. |
| Change | `plan` can prepare inputs. `apply` acts on the reviewed selection with `--coordinated`. |
| Recover | `show` checks the plan. `pause` requests a stop. `resume` requires coordination and reconciliation of earlier effects. |

Check the JSON results per root. Exit 0 reports a successful request. Exit 1 leaves unresolved results. Exit 2 indicates a refused or invalid request.

A project with a missing installation or pending observations can leave the group at `partial` and exit 1. Read `pending`, `components` and `coverage_gaps` for each inspected checkout. `list` describes registration, while `status` checks the installed state.

Since [Alpha 5](../releases/alpha-0.6.2a5.md) examine the [direct installation's evidence](../operate/manage.md#verify-a-direct-installation). A journal can supply `recorded_version` while `version` is unknown. A verified kit and `publication` still leave the automatic observations to check.

## Modules run through Python

At the Git root, set `python` to the absolute path of the selected environment's `bin/python`. To inspect without firing events, run

```bash
"$python" -I -B -m graphvon.adopt inspect
```

`graphvon.adopt` also offers `plan` and `verify`. Approved `apply` and `remove` change selected files and bindings. For direct installations, `graphvon.transition compare` and `preview` report differences and planned effects. `apply` and `resume` can publish files and journal entries. [Choose the correct route](../operate/switch.md).

<a id="feedback-files"></a>

### Feedback and offline copies

Alpha 3 provides [optional feedback](../work/feedback.md) through the verified interpreter. Run checkout commands at the exact Git root. Use explicit paths for review and combination.

```bash
"$python" -I -B -m graphvon.feedback status
```

| Operation | What the selected account can do |
| --- | --- |
| `status`, `report` | Use `status` for the current consent and recording flags. Use `report` for the private events, notes, text and summary. Keep raw output local. |
| `enable`, `disable`, `clear` | Start or stop collection for this checkout. Clearing deletes its saved feedback and ends collection and review. |
| `note` | Record `helpful`, `obstructed`, `missed` or `suggestion`. Supply an existing event ID only when the note belongs to that event. |
| `grant`, `revoke`, `review ROOT_A ROOT_B` | Permit or withdraw live review by the same account. Each selected root must allow review now. Live summaries omit observation handles, stored text and outgoing descriptions. |
| `share --to FILE` | Preview a file for one enabled checkout. Each file needs its own decision. Only `--approve PLAN_ID` on the matching request can write that new file. |
| `combine FILE_A FILE_B` | Combine explicitly supplied copies offline. Verify each source and its approval separately. |

**Operation results.** In a summary, `operations` groups calls by operation. Each entry has `events`, `by_outcome`, `versions` and `timing`. For a mean duration divide `timing.total_ms` by `timing.measured` when the measured count is positive. Keep `timing.missing` visible. Two checkouts can each report 100 ms while one spent 90 ms in `preflight` and the other spent 90 ms in `ai_docs`. The `feedback` rows group notes by kind, topic and recording version, with the linked operation, event version and outcome where available. One call can have several notes.

**What a file reveals.** The preview’s `summary` is the exact JSON for the recipient. The file contains `format` 2, the `observations` list, counts, coverage limits and any separately approved `descriptions`. It includes individual observations and their links by opaque handle. A reader can associate the same retained entry across files. Automatic fields exclude source IDs, paths, exact timestamps, user and project names and stored note text. Inspect even a small group for identifying details.

**Optional words for the reader.** To describe one existing note, add `--describe NOTE_ID --stdin` on both preview and approval. Supply the same newly written line of 1–500 printable characters, with no leading or trailing spaces. An optional final line ending is removed. The stored note text stays private. Review the description itself for sensitive details. Changed consent, wording, selection or destination requires a fresh preview and approval. Follow the [two-file example](../work/feedback.md#share).

**Reading totals.** `reports` counts distinct reports. `duplicates` counts repeat copies. Across distinct reports `repeated_observations` counts repeated entries already included. Independent entries with equal values still count separately. The reader sees approved descriptions in `summary.descriptions`. A repeated description of the same note appears once. Different descriptions can refer to one observation. Conflicting observations under one handle stop combination. For `legacy_summary`, request a newly authorized export with distinguishable observations. Adding anonymous totals could count the same work twice.

**Coverage in Alpha 3.** The supported callers can record selected native patch checks, release comparisons, Git checks, installation previews, changes, recovery and transitions. Each event describes one observed call, including the running version and outcome. The elapsed time may be missing. Other commands, missed calls and recipient behavior lie outside that count.

**Storage and limits.** The local store is under `~/.local/state/graphvon/feedback`, outside the checkout, with separate records per checkout and local account. After a change to the running version, adoption journal or profile, check `status` again. If collection is off, review retained records before choosing whether to enable it and grant review again.

Keep note text within 1,000 characters. Storage holds up to 4,096 events and notes together. A full or busy store can leave observations missing. Review up to 64 distinct roots or combine up to 64 private reports per call. On `unavailable` (exit 2), read `next` and confirm the previous effect before retrying.

**Since Alpha 5.** Local `status` and `report` show `capacity` and `recording_coverage`. A detected gap is `incomplete`. Otherwise coverage remains `unknown`. If `capacity.full` is true, a new note returns `unavailable` with `code=capacity`. [Inspect the retained history](../work/feedback.md#coverage) before choosing whether to keep or clear it.

Callers of `feedback_store.observe` can inspect the recording outcome separately. `accepted` confirms the retained observation. `off` means recording was disabled. `busy`, `full` and `conflict` identify a blocked recording. `None` leaves it unconfirmed. None of these results grants or refuses the underlying project action. Compare calls with the report on the next read if an event arrived after the snapshot.

The `judgments` section of `report` and `combine` distinguishes `reported` feedback from `not_reported`. Look at `notes`, `unlinked_notes`, `events_with_notes`, `events_without_notes` and `mixed_events`. A helpful and an adverse note can refer to the same invocation. Review the [actual effect](../work/feedback.md#useful-note) independently. On live `review`, match the `judgments` and `recording_coverage` arrays to `projects` by position. A combined offline report leaves recording coverage unknown.

Use [method formats](method.md) for project selections and [client APIs](clients.md) for reserving and sending work.

<a id="events"></a>

## Which check ran?

| Before or after | Reader and decision | What to observe |
| --- | --- | --- |
| Commit | `graphvon.git_docs pre-commit` checks selected staged inputs. `commit-msg` checks the message file. | [Run both events](../integrate/git.md) and compare warning, refusal and actual commit outcome. |
| Client edit | `PreToolUse` for native `apply_patch` can call `graphvon.ai_docs` for documentation and a separately registered preflight for the exact assignment. | Match each invocation to the same patch. Exit zero can carry a `permissionDecision` of `deny`. Check the decision and file bytes in [both sessions](../integrate/codex.md). |
| Push or integration | The owning checkout checks the declared literals. A linked checkout uses its own send selection and can report `not_adopted` with exit zero. `graphvon.git_docs integrate` checks the proposed integration on demand. | Verify that the caller stopped on refusal and kept the checked inputs. The check cannot merge. |
| Session start or after a reply | `SessionStart` can return continuation references. `Stop` can request continuation after a response. Without a target filter, the connected check applies at each Stop. | Match the session and turn. A quiet response gives no evidence of delivery. |

A [pre-action selection](../integrate/index.md#authority) can bind `edit`, `pre-commit`, `commit-msg`, `send` and `integrate` to a scope, operation, authority file and digest. Verify the caller for each action.

For preflight, check the exact checkout registration or explicit `GRAPHVON_CONTEXT` and the loaded commands in `/hooks`. A trusted command can still go uncalled. Preflight defaults to **6 seconds** internally. `GRAPHVON_READ_BUDGET_SECONDS` covers both source observations and the final recheck. A positive finite value such as `30` needs room inside the client's separate timeout. The supplied documentation hook sets 45 seconds and Stop sets 10. For a Stop after an ordinary answer, inspect [completion settings](evidence.md) before restarting.


## All topics

Find a task by the question you need to answer.

- **Start here.** [What Graphvon does](../index.md#what-is-graphvon) · [First exercise](../start/index.md#first-task) · [Installation](../guide/installation.md)
- **Plan and decide.** [Original request](../method/index.md#preserve-intent) · [Project practices](../method/practices.md) · [Handoff](../method/readers.md#handoff) · [Release risk](../method/releases.md)
- **Run and verify.** [Priorities](../work/index.md#priorities) · [Missing action](../work/index.md#missing-action) · [Lessons and cost](../work/learning.md) · [Project feedback](../work/feedback.md) · [Completion](../work/completion.md) · [Issue and Draft](../work/change-request.md)
- **Connect.** [Skills and forms](../integrate/index.md#roles) · [Git](../integrate/git.md) · [Codex](../integrate/codex.md) · [Reservations](../integrate/dispatch.md) · [Service review](../integrate/service-review.md)
- **Maintain.** [Local projects](../operate/manage.md) · [Active provider](../guide/maintenance.md#active-provider) · [Missing event](../operate/troubleshoot.md) · [Switch or return](../operate/switch.md) · [Interrupted transfer](../operate/interruption.md) · [Withdrawal](../operate/withdraw.md)
- **Look up a format.** [Commands](#commands) · [Method](method.md) · [Evidence](evidence.md) · [Client interfaces](clients.md) · [Version compatibility](compatibility.md)
- **Find a release.** [Stable and archive](../releases/index.md) · [Alpha 6](../releases/alpha-0.6.2a6.md) · [Alpha 5](../releases/alpha-0.6.2a5.md) · [Alpha 4](../releases/alpha-0.6.2a4.md) · [Alpha 3](../releases/alpha-0.6.2a3.md) · [Alpha 2](../releases/alpha-0.6.2a2.md) · [Release notes](../releases/active-projects.md) · [0.3.0](../releases/installation-preview.md) · [0.2.0](../releases/first-release.md)
