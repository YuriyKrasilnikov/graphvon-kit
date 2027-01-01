# Learn from a missed case

Decide whether a missing check calls for a change in practice. Follow the earlier report from the [planning exercise](index.md#missing-action). Stable 0.6.1, Alpha 0.6.2a2 and Alpha 0.6.2a3 use the same coordination and measurement interfaces here.

When an observation could change a decision, first ask what the recipient needed. The coordinator can investigate or ask another contributor or agent to compare the request with what actually happened. Verify the conclusion, alternative explanation and scope. Keep a test case labelled as a test. If the project permits recording, [write one useful note](feedback.md#useful-note) for the finding. There is no quota. A check's return code alone cannot tell you whether it helped.

## Find the first avoidable failure

Open the report from the trial that omitted `open`. Read the source and time of `missing_action` and the proposal under `learning.proposals`. Compare the original order with the plan that reached the worker. If `open` disappeared before assignment, a faster file reader would leave the same omission.

Now restore `open`. Was the previous writer’s sample available at the decision point? Try the older file and its new counterpart. If the sample was available but the export lost EUR, investigate the exporter before adding a preparation step. Have the practice owner compare the cost of checking the sample early with the rework it might prevent.

## Try a decision and its withdrawal

Suppose the lead requires an earlier-file check before opening reports. Work on copies of the intact exercise files. Set both revisions to `r2`, keep `events` empty and add `fixture` to the goal’s `required` list and to both `after` and `review` on `verify`. Append this object to `state.actions`.

```json
{"id":"fixture","after":[],"review":[],"skill":"read",
 "writes":[],"seconds":[1,2],"handoff":0,
 "permission":"granted","source":"sample-list",
 "next":"Check the previous report against the approved sample."}
```

In this exercise, save the array in both `order.guards` and `state.lessons`. The two copies must match. Check the recorded lesson against the owner’s decision.

```json
[{"id":"keep-sample","code":"missing_action","action":"open",
  "revision":"r2","owner":"lead","source":"decision-4",
  "decision":"accepted","guard":"fixture"}]
```

```bash
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json"
```

Expect `fixture` first and `keep-sample` in `learning.applied`. Work remains incomplete. Swap `action` and `guard` only in the lesson. The same ID with the wrong direction fails validation with exit 2. Restore the approved direction.

Keep proposed and rejected decisions in lessons only. To withdraw this rule, keep the owner’s reason in the project decision record. On a fresh revision set `decision` to `retired` in `state.lessons` and omit the rule from `order.guards`. Decide separately whether the sample itself remains required. Preserve the old evidence and repeat both cases on the new basis.

## Test the decision on a different case

For an [Alpha 6 practice decision](../method/practices.md#review-a-local-practice-decision), give the reviewer the original requirement and the two saved files before the author's conclusion. Ask for a failure that the proposed change might still miss.

Suppose one service adds an earlier export to its checks. The next earlier file stores GBP. A constant EUR label would pass both original EUR examples. Check the actual GBP export, a valid current EUR report and the unchanged original bytes. If only the export fails, preserve the successful preview and hold the affected delivery. A second service that already checks both formats can retain its decision while the evidence remains applicable.

Have the reviewer record what happened at the recipient. Keep an unobserved result open. A [verified reservation record](../integrate/service-review.md#check-a-local-reservation) still needs this evaluation. Compare repeat work, missed cases, incorrect holds and time to acceptance with a similar task. If the change adds delay without detecting a gap, consider reverting it with its owner.

<a id="cost"></a>

## Check whether the change saved work

For two successive coordination reports on the same basis, clock and history prefix, use these Python APIs.

- `priorities.compare(before, after)` measures the earlier proposal. An omitted review can hide a repeat. Inspect the covered actions and gaps even when `comparable` is true.
- `learning.opportunities(before, after, availability=records)` needs independently confirmed availability throughout each interval. Separate waiting for permission from displacement, occupied time and usable idle time.
- `learning.measure(after, "currency", started_at=10)` uses the goal’s history. Use 10 only for this example. Include matched starts and outcomes. A gap can leave repeats unknown. Worker time includes handoff. If a worker spent three seconds on the task including one on handoff, count three in total. Supply the measured handoff separately to `compare` with its source and interval.

Import `learning` and `priorities` from `graphvon`. [Replan from current evidence](index.md#priorities). Across different rules, [compare equivalent cases](../method/practices.md#improve) separately and [measure time to acceptance](../method/releases.md#measure). Have the owner revisit the rule if coverage drops or the saving disappears.
