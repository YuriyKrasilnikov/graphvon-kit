# Run and verify work

Decide which work can start now and what a reviewer still needs to see. Try the exercise on Stable 0.6.1, Alpha 0.6.2a2 or Alpha 0.6.2a3 with `graphvon-evidence` installed. The example uses a local task. A team using a tracker can also [prepare an Issue and check a Draft](change-request.md).

On Alpha 3 you can also [record a missed result and compare feedback from two projects](feedback.md). The exercise below works with collection off.

## Recover the analyst’s request

The previous writer saved EUR in `subtitle`. The new writer uses `caption`. Open one report from each writer in your application. Compare the preview and export with each original, then check that opening the earlier file left its bytes unchanged. A new report can look right while the older export loses EUR.

Keep the analyst’s request and the lead’s decision in the [original task](../method/index.md#preserve-intent). Someone can prepare both samples while another person drafts instructions. The final instructions depend on the actual result.

<a id="priorities"></a>

## Plan the work and reserve a reviewer

The **order** lists the owner's outcomes in priority order. The **state** describes workers, planned actions and observed events. The **report** compares those inputs and proposes a schedule. The coordinator still has to confirm the assignment and authority.

For `open → verify`, put the predecessor in `after` and the work to check in `review`. List shared write targets in `writes`. Check skills, availability, permission and handoff time. An idle worker may be the last independent reviewer.

Compare `current`, `serial` and `proposed` under `schedule.comparisons`. Reject a plan with a nonempty `lost_reviews` list. Check `schedule.search` for unexplored options. Read `available` for alternatives, `eligible` for proposed starts now and `blockers` for reasons. Confirm releases in `conditional` before relying on them. [Measure actual delays](learning.md#cost) separately.

`missed` forecasts a delay in the long case. `infeasible` means even the lower bound exceeds the deadline. `deadline_missed` records a goal still awaiting acceptance in the first second past its deadline.

<a id="missing-action"></a>

## Catch a lost step before review

In a private exercise directory save the following as `order.json`.

```json
{"version":1,"revision":"r1","guards":[],"goals":[
  {"id":"currency","project":"local","subject":"reader-B",
   "recipient":"analyst","owner":"lead","required":["open"],
   "accept":"verify","deadline":20}
]}
```

Save this as `state.json`. All times use seconds on the same example clock. Permissions here are fictional.

```json
{"version":1,"revision":"r1","at":10,"events":[],"lessons":[],
 "workers":[{"id":"reader","skills":["read"],"free":0},
            {"id":"reviewer","skills":["inspect"],"free":0}],
 "actions":[
  {"id":"open","after":[],"review":[],"skill":"read",
   "writes":[],"seconds":[2,4],"handoff":1,
   "permission":"granted","source":"task-r1",
   "next":"Open both reports and export each one."},
  {"id":"verify","after":["open"],"review":["open"],
   "skill":"inspect","writes":[],"seconds":[1,2],"handoff":0,
   "permission":"granted","source":"review-r1",
   "next":"Compare EUR and the original bytes."}
 ]}
```

```bash
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json" --basis
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json"
```

The first prints `basis`, identifying this order, action definitions and approved rules. Check permissions separately. The second runs once. Expect `incomplete` and exit 1 with no events. At time 10 only `open` can start. Its handoff takes one second. The short case starts review at 13. Expect `schedule.eta.currency` of `[14,17]`.

Remove the entire `open` object and its trailing comma from the trial state. Keep the order intact. Rerun the second command. Find `missing_action` in `signals` and inspect `learning.proposals`. Restore the action. Exit 2 calls for input repair, such as removing a dependency cycle.

Exit 0 from the second command means the supplied goals are complete. If both inputs omitted export, return to the request. [Compare independent evidence](completion.md#verify-evidence), [investigate the omission](learning.md) or [check a live assignment](../integrate/dispatch.md).
