# Explain a choice that affects other work

Use this when maintainers need to know who owns a decision, why a boundary exists or when to revisit it. Put the answer in the project’s existing decision source. A short reversible choice can stay in its task.

## Decision starter

```markdown
# [Question or choice]

[Proposed, accepted, rejected or superseded] by [responsible role] for [scope].
[Governing requirement and revision, current constraints and related decisions.]
[Where to verify the decision and which earlier choice it replaces, if any.]

[Consumers] need [contract] when [conditions]. [Owner] controls [state].
[Parts] change together because [reason]. [Other parts] may depend on
[interface]. Keep [shared constraint] intact across them.

Choose [option] over [credible alternative] because [observable difference
under these constraints]. Transition by [steps, cost, compatibility and way
back]. Update [affected callers, guidance and checks].

Verify [normal case and a case that exposes a wrong boundary].
[Observation with its revision, conditions and limits. Record the acceptance
owner, actual decision and outstanding work separately.]
Revisit when [trigger]. [Replacement and remaining users if superseded.]
```

**Example.** For version 2 of the viewer and exporter, the maintainer accepted status rule 2 in place of rule 1. Rule 1 inferred a run from a local definition, which survives disconnection. Both readers must ask the run recorder whether the event and handler version match. Compare both readers on a disconnected sample and a confirmed run. Keep the prior interface until the exporter migrates. Revisit matching if several clients can reuse an event number.

A newer report based on rule 1 records an earlier interpretation. A proposal to count an enabled handler also leaves rule 2 in force. If the decision records disagree about which rule applies, ask the maintainer to resolve that scope before interpreting a run.

A project with disconnected readers might instead require a versioned snapshot and an explicit expiry rule. Check that choice against its own freshness requirement. Packaging both readers together settles neither question.
