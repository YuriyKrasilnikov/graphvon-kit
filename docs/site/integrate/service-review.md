# Check a service practice before sending

An export service checks only newly saved reports. A review can be accurate for that service’s former duties and miss the old report that now loses EUR. Before sending work, establish which review applies today. After delivery, verify which decision the worker actually used.

[Optional feedback](../work/feedback.md) in Alpha 3 is separate. Enabling it cannot satisfy this review. Leaving it off keeps the service requirements in force.

## Connect the three Alpha readers

Alpha 0.6.2a2 and 0.6.2a3 add three read-only methods to the [four client methods in Stable 0.6.1](../reference/clients.md). This example concerns direct assignments through `graphvon.dispatch`. Your application supplies the readers and connects its own authorized operation.

1. `practice_requirement(project, action)` reads the service owner’s current inventory. Return a `PracticeRequirement` naming the service, scope, operation, required review, applicability revision and independently selected expected method. Check the inventory against the original request. If both the inventory and plan omit the old format, their agreement can hide the gap.
2. `practice(project, action, subject)` returns a current `PracticeReview`. Use `practice_subject(rule)` with the owner’s requirement. Check the working method, facts and independent assessments. Confirm who assessed the evidence and who supplied it. Reuse an adequate review while its scope and inputs still apply.
3. `practice_use(claim)` joins the original sender and recipient records into a `PracticeUse`. Return `None` for missing evidence. Keep the exact attempt, session, original submission, effect time and both decisions. Retain the original release evidence even if a later observation has a different reference.

## Check both sides of the send

Leave `practice_decision` unset on the offered appointment. Dispatch checks the review before reserving resources and again before calling `submit`. The submitted copy carries the decision for this attempt.

Have the host coordinate withdrawals and stops with the operation itself. Check the decision immediately before acting. Save it with the native submission. Have the recipient independently record the decision observed when the effect occurred. Match both records to the same submission and the receipt’s evidence.

## Try a withdrawal

In an authorized trial, extend the export requirement to cover both writers. Keep the working new-format check. Withdraw the earlier review after reservation. Expect the dependent send to stay on hold. Check the destination for absence and confirm an unrelated assignment with available resources can proceed. [Reconcile the reservation](dispatch.md#lost-reply) before retrying.

Obtain a review covering both samples and compare preview and export for each. If delivery is confirmed but the original decision record is missing, preserve the effect. A later approval cannot establish which review applied then. Acceptance stays pending.

A host missing the Alpha readers can still reconcile a known effect. New direct submissions and acceptance require the additional evidence. [Review the practice again](../method/practices.md#improve) when the recipient, risk or supported inputs change.

## Check a local reservation

Alpha 6 (`0.6.2a6`) also supports a project decision at the local `reservations` command. Configure every participating sender. With neither inventory setting, the ordinary version 1 procedure can still reserve work in the same database. A direct `ClaimStore` call does not automatically enforce this rule. Use one route per attempt. Reserving twice can block the work.

Start with the [local decision](../method/practices.md#review-a-local-practice-decision) and the example in **Check a project decision before reserving work** in the archive's `docs/method/README.md`. The owner supplies an independent inventory tied to the original database source. Keep the owner, worker and reviewer distinct.

In an authorized disposable trial, start with the required decision withdrawn. The owner sets its receipt to null. Set `inventory` to the private absolute path of that inventory and `approved_digest` to the approved SHA-256 of its bytes. Set `store` to the initialized database path and `request` to the authorized claim request. The final command below can reserve a worker and targets.

```bash
export GRAPHVON_PRACTICE_INVENTORY="$inventory"
export GRAPHVON_PRACTICE_INVENTORY_SHA256="$approved_digest"
graphvon-evidence reservations --store "$store" --input "$request" --write claim
```

Expect `held` and exit 1. Verify there is no new reservation. Restore the owner's approved selection with `observed` support and set both variables for the new inventory revision before retrying. On `claimed`, preserve the returned `claim` and `receipt`. The operator must check current permission at the actual send.

Have the named reviewer inspect the export independently and record its effect. After the authorized release of the reservation, restore the same inputs on restart. Set `observation` to the absolute path of the reviewer's original record and check it without repeating the operation.

```bash
graphvon-evidence practice --store "$store" --input "$observation"
```

A `verified` match covers these records. To accept the practice, [test a later case and a valid neighbor](../work/learning.md#cost). On a mismatch preserve the original observations and investigate with their owners.
