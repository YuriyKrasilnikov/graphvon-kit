# Find a command, field or symptom

To identify the interpreter a check uses, [inspect its binding](../guide/maintenance.md#active-provider). If a check never ran, [trace the event](../operate/troubleshoot.md). If a command lost its reply, [establish the last effect](../operate/interruption.md) before repeating it.

<a id="commands"></a>

## Six console commands

Stable 0.6.1 and Alpha 0.6.2a2 supply these commands. Run the entry from the verified environment for the selected release. Use absolute paths for private input files. Keep reports containing project details with their authorized readers.

| Command | Inputs and useful output | Possible effects |
| --- | --- | --- |
| `graphvon-obtain` | Select `--stable 0.6.1` or `--preview 0.6.2a2`. Supply the trusted release JSON with `--record` and an asset directory with `--offline`. Inspect the release, interpreter and plan. | An [installation preview](../guide/installation.md) can prepare a private environment. `--apply` can install files and register checks. See the other modes below. |
| `graphvon-issue` | `check` reads a version 1 JSON request on stdin naming `project_basis`, `proposal` and `mode`. Inspect structure and source coverage even at exit zero. | `check` reads sources. An authorized `create` can record an attempt and publish an Issue. `reconcile` can update that record from a native observation. [Resolve an uncertain result](../work/change-request.md) before another submission. |
| `graphvon-draft` | `check` reads version 1 JSON on stdin with `project_basis`, `issue_contract`, `draft` and `mode`. Examine `composition` and `next_action`. | Can read remote sources. Leaves the [Draft](../work/change-request.md#draft), assignments and files unchanged. |
| `graphvon-preflight` | Read a native patch event on stdin. Inspect the JSON decision. `snapshot` reads the basis for `--repository`, `--issue` and `--pull`. `session-start` reads a startup event. | Reads assignments and sources. No subcommand grants edit authority or applies a patch. |
| `graphvon-push` | `check` reads Git update lines on stdin with `--policy`, `--remote-name` and `--remote-location`. Inspect `checked`, `literal_found` or the reported failure. | Checks declared literals without sending. `install` and `uninstall` take JSON on stdin and can change the [pre-push registration](../integrate/git.md#send). |
| `graphvon-evidence` | Use `check`, `coordinate`, `completion`, `reconcile` and `require-completion` for [reports and decisions](evidence.md). `stop` reads a client event. | Reports leave delivery to the caller. `reservations` can [change the local store](clients.md) only with matching `--write`. |

For a pinned checkout, `--check-update` compares releases. If the comparison is unavailable, inspect the pin and journal. `--check-git` exercises a selection with only supplied Git handlers. Observe project handlers with their owner. `--switch` can change the selected release with `--coordinated` and explicit approval. `--full-upgrade` also covers selected providers. `--global-tool` changes user tools separately. `--withdraw` can remove a confirmed installation. Review [ownership](compatibility.md) before `--rebind` after complete manual withdrawal. Reserve `--recover` for the documented direct 0.4.0 and 0.4.1 cases.

## Modules run through Python

At the Git root, set `python` to the absolute path of the selected environment's `bin/python`. To inspect without firing events, run

```bash
"$python" -I -B -m graphvon.adopt inspect
```

`graphvon.adopt` also offers `plan` and `verify`. Approved `apply` and `remove` change selected files and bindings. For direct installations, `graphvon.transition compare` and `preview` report differences and planned effects. `apply` and `resume` can publish files and journal entries. [Choose the correct route](../operate/switch.md).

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
- **Run and verify.** [Priorities](../work/index.md#priorities) · [Missing action](../work/index.md#missing-action) · [Lessons and cost](../work/learning.md) · [Completion](../work/completion.md) · [Issue and Draft](../work/change-request.md)
- **Connect.** [Skills and forms](../integrate/index.md#roles) · [Git](../integrate/git.md) · [Codex](../integrate/codex.md) · [Reservations](../integrate/dispatch.md) · [Service review](../integrate/service-review.md)
- **Maintain.** [Active provider](../guide/maintenance.md#active-provider) · [Missing event](../operate/troubleshoot.md) · [Switch or return](../operate/switch.md) · [Interrupted transfer](../operate/interruption.md) · [Withdrawal](../operate/withdraw.md)
- **Look up a format.** [Commands](#commands) · [Method](method.md) · [Evidence](evidence.md) · [Client interfaces](clients.md) · [Version compatibility](compatibility.md)
- **Find a release.** [Stable and archive](../releases/index.md) · [Alpha 2](../releases/alpha-0.6.2a2.md) · [Release notes](../releases/active-projects.md) · [0.3.0](../releases/installation-preview.md) · [0.2.0](../releases/first-release.md)
