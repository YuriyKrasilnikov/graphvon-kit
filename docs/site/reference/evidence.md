# Orders, reports and holds

A schedule can show when someone can test an older export. For delivery, check the analyst’s result against the original order. Stable 0.6.1, Alpha 0.6.2a2 and Alpha 0.6.2a3 use the same interfaces here.

## Orders and history

`graphvon-evidence coordinate` reads an order and a state snapshot. Both JSON files must have the same integer `version` and the same `revision`. Set `order` and `state` to their absolute paths. These commands read the files without assigning workers.

```bash
graphvon-evidence coordinate --order "$order" --state "$state" --basis
graphvon-evidence coordinate --order "$order" --state "$state"
```

Each goal names its subject, owner, recipient, `required` actions and separate `accept` action. In the state, name workers and actions with dependencies, reviews, write targets, a positive range of seconds, handoff cost and permission. Inspect `goals`, `signals`, `outstanding` and `gaps` before using the [schedule](../work/index.md#priorities).

- Version 1 returns a single `basis` identifying the inputs to which observations apply.
- Version 2 returns a basis per action. Preserve `history.source`, the last sequence in `through`, known `gaps` and original version 1 order/state pairs in `legacy`. A new session alone cannot establish that an earlier attempt had no effect.

If the order requires `older` and the action is missing, expect `incomplete` and `missing_action`. Removing it from both inputs can hide the loss. [Compare the scope independently](../method/index.md#independent-obligations).

## Evidence and completion

| Operation | What to read |
| --- | --- |
| `check --input` | For a version 1 evidence record, compare historical sources, current applicability, Git changes, observations, correspondence and the stated decision. A report can contain an inconsistent claim even at exit zero. |
| `completion --input` | Compare `expected` with `observed`. Check each criterion, technical and requested personal reviews, tracker state and branch disposition. A closed Issue can still show `premature_closure`. |
| `reconcile --input` | Supply `--inventory` and `--inventory-sha256` independently. Inspect `scope_differences` for omitted or changed obligations. An inventory selected through the environment also applies to `completion`. |
| `require-completion` | Requires the version 2 delivery inventory, current sources, policy, coordinator acceptance and observations for the outcome, recipient and residual obligations. |

A completion submission carries `version`, `expected` and `observed`. Version 1 covers issues and branches. Version 2 adds `delivery`. Check remaining obligations such as the recipient’s receipt under `residuals`. Even a completed action can leave that receipt missing.

Use the receiving Git root, absolute private file paths and a separately approved digest. The following check reads existing inputs.

```bash
GRAPHVON_COMPLETION_INVENTORY="$inventory" \
GRAPHVON_COMPLETION_INVENTORY_SHA256="$approved_sha256" \
  graphvon-evidence require-completion --input "$submission"
```

For `require-completion`, exit 0 with `allow` passes this check. Exit 1 holds delivery, 2 indicates invalid input and 3 an internal failure. On missing or unusable output keep delivery held. For `coordinate` without `--basis`, `completion` and `reconcile`, exit 0 means complete within the compared scope and 1 means incomplete.

## A hold after an answer

`stop` uses `GRAPHVON_COMPLETION_INPUT` and both inventory settings. Without `GRAPHVON_COMPLETION_TARGET` the configured check applies at every Stop. To select a turn, point it to a private version 1 JSON file with `session_id` and `turn_id`.

Run `require-completion` privately and inspect `report.continuation` before resuming. An authorized continuation can follow a visible answer. It cannot retract it. Have the [delivery caller](../work/completion.md#before-delivery) enforce the result before acting and verify its separate authority.
