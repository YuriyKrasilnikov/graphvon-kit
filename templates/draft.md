# Plan and report a change in one Draft

Use this for contributors and reviewers where a linked Draft pull request carries the plan. Keep the current project template, including any required evidence marker. Use this starter only where a form is missing. Preserve the early plan so later readers can tell what changed.

## Draft starter

```markdown
# [Change and intended effect]

## Issue and scope
[Issue reference, criteria covered and remaining, intended state at merge
and what has been verified about closure for each affected Issue.]

## Implementation plan
1. [Component, change, reason, dependencies and what unblocks this step.]
2. [Where relevant, compatibility, order of transition and recovery.]

## Planned verification
[Criterion and step] — under [version and conditions], try [case].
Expect [observable difference from a plausible failure].

## Actual changes and results
[What is pending. Later, actual changes, deviations and their reasons.]
[Reviewed revision, check conditions, observations and limits.]
[Who can accept, decision or pending status, next check, owner and trigger.]
```

**Example.** “Covers disconnected checks only. Change the viewer to use the selected handler’s event record because a definition survives disconnection. Disable the handler on a sample, retain its definition and expect Found. The matching event check remains for the client maintainer after the next build. Leave the Issue open.”

Before relying on that outcome, verify actual links, messages and merge settings. A passing disconnected case leaves successful invocation untested. Update the same Draft with results, keeping remaining criteria visible until the responsible person accepts them.
