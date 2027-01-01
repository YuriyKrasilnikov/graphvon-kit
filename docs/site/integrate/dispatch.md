# Delegate without double-booking

An urgent export fix moves ahead of an older report task. Both would write the same reader. Keep that reader reserved until the first attempt is settled. A reviewer with independent inputs and a different worker can still proceed.

## Turn a proposal into an appointment

In Stable 0.6.1, Alpha 0.6.2a2 and Alpha 0.6.2a3, `graphvon-evidence coordinate` proposes a schedule from the supplied order and observations. Your application must check the original request, current permissions and actual appointment.

For direct dispatch, use version 2 order and state records with a verified history source, event sequence and known gaps. Bind the worker, write targets, recipient and attempt to the exact action and session. Use `graphvon.delivery.basis` for event records and `graphvon.dispatch.binding` for the claim’s intent and basis. Changing sessions alone cannot justify sending the same work again.

The host supplies four read-only methods in Stable. `order()` and `state()` read the current request and execution history. `appointment(project, action)` identifies the assignment. `recipient(claim)` reads evidence from the original destination. Alpha adds [three service review methods](service-review.md). The host also supplies a separate authorized `submit` callback in each version. Only a direct appointment in a running or recovered session qualifies. A queued item waits for an eligible route.

## Share one reservation store

Have the operator initialize `ClaimStore` once at a new absolute path in a dedicated directory with mode `0700`. Use local POSIX storage with reliable SQLite locking and sync. Retain the returned source identity separately. All cooperating senders need the same database and consistent worker and target names.

With the client, path and source established, inspect eligibility first.

```python
from graphvon.claims import ClaimStore
from graphvon.dispatch import advance, observe

store = ClaimStore(path, source)
report = observe(client, store)
print(report["ready"], report["holds"])
```

Keep the output private. Observation makes no reservation or submission. In an authorized pass, `advance(client, store, submit)` can release settled claims, reserve a worker and targets, recheck the appointment and submit. One pass tries each original action at most once. Let dispatch claim its own attempt. See the [client and reservation APIs](../reference/clients.md).

<a id="lost-reply"></a>

## Recover a lost reply

Graphvon starts no background worker. After full exit, new work waits for the client to return. Earlier sends may still arrive. [Restore the original inputs](../method/readers.md#handoff) and inspect the destination for the exact attempt.

- **Present.** Recover the receipt, original start and missing review evidence. Keep the delivered effect and avoid resending.
- **Absent.** Confirm the original sender and writer have stopped, exclude delayed delivery and obtain release permission. After release, recheck absence and authority. Give a retry a new attempt ID and set `retry_of` to the previous one.
- **Unknown.** Keep the reservation. Continue unrelated work with available resources.

Compare `active`, `receipts` and `releases` after reconciliation. A returned callback can still leave delivery uncertain. Verify the recipient’s actual result and [check the whole delivery](../work/completion.md#before-delivery) separately.
