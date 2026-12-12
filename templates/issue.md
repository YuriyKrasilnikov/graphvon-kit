# Describe a result someone can accept

Use this when the project tracks requirements in Issues. Start with its current form and place the answers there. Use the starter below only for a missing form. A project with local task records can keep using them.

## Issue starter

```markdown
# [Outcome and affected workflow]

## Current problem and impact
[Who encounters what, under which conditions, and why does it matter?]

## Expected behavior
[What should they be able to do or tell?]

## Scope and constraints
[Supported cases, existing behavior to preserve and material boundaries.]

## Acceptance criteria
- [ ] Given [condition], [action] produces [observable result].
- [ ] Under [confusable failure or edge condition], [distinguishing result].

## Examples, relationships and open questions
[What is agreed, what depends on another decision, who can make it and
what would let the affected work proceed? What can continue now?]
```

**Example.** A maintainer sees a definition after disconnecting a check and assumes it ran. With the definition present and the handler disabled, the viewer should report **Found**. With a matching event from the current version, it should report **Observed**. A check for the presence of a status label would pass both cases with the wrong result.

Keep an agreed clarification in the same Issue. Use the linked Draft for the approach and its checks. Include only information that Issue readers may receive.
