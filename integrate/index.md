# Connect project checks

An analyst needs EUR in the preview and export of an old report. A commit check can keep the test instructions in place. Only an application trial can show what the analyst receives. Start by deciding where each check can still prevent the wrong outcome.

Stable 0.6.1, Alpha 0.6.2a2 and Alpha 0.6.2a3 support the selections below. The project chooses which events to connect.

<a id="roles"></a>

## Select skills, forms and providers

Read the maintainer’s version 1 `--profile` selection. Resolve paths from the project root. An omitted `skills` or `templates` map uses defaults. An explicit map selects only its listed roles, so retain every role still needed.

Match each form to the person who uses it.

| Reader | Roles to locate |
| --- | --- |
| Task author | `task`, `decision`, `issue`, `draft` |
| Contributor | `commit` |
| Operator or user | `readme`, `guide`, `release`, `site` |

A supplied role takes a relative destination. For example, `"guide":"forms/guide.md"` selects that file even if another `guide.md` exists. A new local role uses `path` and the full `sha256` of an existing reviewed file. Setup reads it in place. Check its actual use after [upgrading providers](../operate/switch.md#full-upgrade).

A `readme` form alone sets no rule on the staged README. Select document checks separately. Use `graphvon-documentation` to [follow an accepted change to the reader](../method/readers.md) and [resume from the last verified effect](../method/readers.md#handoff).

<a id="skill-factory"></a>

## Build or adapt a project skill

Use the skill factory in `graphvon-adopt` to cover one recurring decision. Keep the existing new-save check. Ask its author to add the earlier format first.

If a separate skill is warranted, give `check-saved-reports` a matching `SKILL.md`, a trigger and a route to `reports/policy.md` and both samples. Check EUR in the earlier `subtitle` and current `caption` formats. Have a recipient invoke it explicitly, identify the loaded revision and open each sample. Compare rows 2 and 5 and their currency in both views. Opening alone must preserve the saved bytes.

An earlier export missing row 5 fails. A missing sample leaves that comparison open with the records steward. Restore it and repeat. Test discovery again without naming the skill. If a replacement loses the trigger, return to the reviewed revision and [recheck the practice](../method/practices.md#improve).

<a id="authority"></a>

## Check authority at the point of action

For each selected `pre_action`, bind `scope` and `operation` to an external descriptor with `authority` and `authority_sha256`. The owner keeps that file and its referenced approval outside the checkout. Require current approval and method evidence for the exact action.

| Decision | Caller | Check the effect |
| --- | --- | --- |
| `edit` | [Native patch handler](codex.md) | Read back files |
| `pre-commit`, `commit-msg` | [Git](git.md) | Inspect tree and message |
| `send` | [Pre-push handler](git.md#send) | Compare destination refs |
| `integrate` | Integration caller | Compare checked parents and resulting revision |

Have the caller hold dependent work on missing checks or withdrawn approval. A verified interpreter can run `python -I -B -m graphvon.git_docs integrate` on demand. The check performs no merge. [Require completion before delivery](../work/completion.md#before-delivery) and [check each worker appointment](dispatch.md).
