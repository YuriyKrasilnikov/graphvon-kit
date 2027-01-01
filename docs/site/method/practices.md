# Adapt a practice to your project

Keep a useful check and find out where it stops working. A team already checks that newly saved reports export EUR. Its first change can be as small as retaining one original file from the previous writer.

## Decide what applies

Ask the requirement owner which readers and formats are covered. Compare both outputs by hand and check that opening the report preserves its bytes. A screenshot of the preview leaves the export unverified.

In the version 1 method used by Stable 0.6.1, Alpha 0.6.2a2 and Alpha 0.6.2a3, record two decisions separately.

- A requirement can be `required`, `excluded`, `unknown` or in `conflict`. Record the source and reason for an exclusion. If two sources disagree, take the affected decision to their owner. Continue independent work.
- A practice can be `proposed`, `selected` or an `alternative`. Select exactly one practice per required condition. If two checks are independently necessary, give each its own condition.

In the starter, the `requires` list makes `architecture` a prerequisite of `readers`. The `shared` list names `continuity` as a condition that must survive the split. The chosen practice lists that condition in `preserves`. Check it across both consumers.

## Compare the working method with the original

Ask the owner for an independent description of the applicable requirements. The [method reference](../reference/method.md) explains how to represent it. In the starter, delivery source revision `"2"` still uses method format `version = 1`.

Call `resolve(method, scope, facts, expected=expected, assessments=assessments)` with the observed source and mechanism versions, subjects, evidence and independent reviews. Dropping one of two required operations can now produce `missing-operation`. If the same operation was already missing from both descriptions, recover the original requirement first.

Invalid TOML raises `MethodError` during parsing. A valid method with insufficient evidence holds the affected operation. Follow its owner and next step. Check for positive membership in `available`. The file runs no commands. To act on the decision, [connect the project’s chosen providers](../integrate/index.md#roles).

<a id="improve"></a>

## Improve one project practice

Before changing a practice, check what actually happened to the recipient. The coordinator can request a separate investigation and must verify its conclusion. If local feedback is permitted, [record the useful finding once](../work/feedback.md#useful-note), including a missing observation when relevant. A test run cannot establish the frequency or impact of failures in everyday work.

In the [missing step exercise](../work/index.md#missing-action), removing `open` from the plan produces `missing_action`. [Investigate the signal](../work/learning.md). Check whether the contributor omitted the earlier sample or could not access it. Try the failing case and a valid current report.

If the owner adopts a sample check, add `fixture` to the goal and review, and make it a prerequisite of `open`. Match the accepted decision in `order.guards` and `state.lessons`. Reversing the direction in the lessons alone should fail with exit code 2. To withdraw it, keep the reason in the project decision record. On the new revision set `decision` to `retired` in `state.lessons`, omit the rule from `order.guards` and reassess the obligation.

[Measure the next comparable task](../work/learning.md#cost). Keep or revise the practice based on coverage, delays and repeated work. Changing policy requires a project decision. This process involves no model training.
