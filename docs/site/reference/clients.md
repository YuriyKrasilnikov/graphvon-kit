# Client and reservation APIs

A client can lose a reply after the exporter has already written a file. Use the recipient's observation to decide whether another attempt would duplicate work. Choose the interface your host actually loads.

[Stable 0.6.1](#stable-client) · [Alpha 0.6.2a2 and 0.6.2a3](#alpha-client)

<a id="stable-client"></a>

## Stable 0.6.1 reads four inputs

Implement these methods on the object passed to `graphvon.dispatch`. The host supplies the current facts.

| Read | Return |
| --- | --- |
| `order()` | The owner's version 2 goals, revision and guards. |
| `state()` | The matching version 2 workers, permissions, actions, events and history. |
| `appointment(project, action)` | An `Appointment` for the exact claim and session, or `None`. Include route, mode, authority, controls, permission and stop state. |
| `recipient(claim)` | A `Receipt` from the original destination, or `None` when no receipt is available. |

Use [the direct assignment procedure](../integrate/dispatch.md) with `binding(order, state, action, session)` for the claim's `intent` and `basis`. Keep the project, action, attempt, worker, write targets and recipient distinct. A direct submission needs a `running` or `recovered` session and current permission. A queued assignment or a closed client cannot start a direct submission. After exit, restore the client and reconcile earlier attempts before sending.

<a id="alpha-client"></a>

<a id="alpha-062a2-adds-three-reads"></a>

## Three more reads on Alpha 2 and Alpha 3

Keep the four methods above and add the [service review](../integrate/service-review.md) contract.

- `practice_requirement(project, action)` returns a `PracticeRequirement` from the service inventory, including the independent expected method.
- `practice(project, action, subject)` returns a current `PracticeReview`. Derive the subject with `practice_subject(rule)`. The client checks the decision before reserving and again before submission.
- `practice_use(claim)` returns a `PracticeUse` linking the sender's decision and the recipient's record for that attempt. Preserve both original decisions and the release evidence.

Return `None` for missing records. With only the Stable readers, known effects can still be reconciled. New direct submissions stay held. A favorable review today cannot establish which decision the exporter used yesterday.

## Inspect before advancing

Use an absolute database path inside a dedicated owner-only `0700` directory on local storage with reliable SQLite locking and sync. `ClaimStore.initialize(path)` creates a new `0600` database. Retain its `source` separately. All cooperating senders must share that database and worker and target identities.

With the host's client, database path and retained source, inspect the next step.

```python
from graphvon.claims import ClaimStore
from graphvon.dispatch import observe

store = ClaimStore(path, source)
report = observe(client, store)
print(report["ready"], report["holds"])
```

`observe` can take database locks. It never claims, releases or sends. `advance(client, store, submit)` can release reservations, make new claims and call the host's authorized `submit(appointment)`. Keep authority changes and stops synchronized with that effect. Avoid manually reserving the same attempt first.

For CLI inspection, use `graphvon-evidence reservations --store "$store" --input "$request"` with a version 1 `inspect` request and retained `source`. Writing requires a matching operation and explicit `--write initialize`, `--write claim` or `--write release`.

## If the reply is lost

Check `receipts`, `active` and `releases`. For `present`, recover the evidence without resending. For `unknown`, keep the reservation. For `absent`, verify stopped senders and writers, exclude late delivery and confirm permission to release. Only then consider an authorized [retry](../integrate/dispatch.md#lost-reply). The recipient still decides acceptance. Inspect `goals` separately from the scheduling `analysis`.
