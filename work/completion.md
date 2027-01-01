# Reconcile every obligation

A closed Issue can still lack an export check. Compare the handoff with the analyst’s request, then verify the effect at the recipient. The commands below apply to Stable 0.6.1, Alpha 0.6.2a2 and Alpha 0.6.2a3.

<a id="verify-evidence"></a>

## Identify what the observation covers

For a committed change, use `graphvon-evidence check --input "$PWD/evidence.json"` with the project’s [evidence record](../reference/evidence.md). Check the historical and current inputs, selected revisions, Git changes, observations, findings and limits. Exit 0 means the checker produced a report. A person still needs to verify provenance, competence and meaning. Seeing EUR in preview leaves the older export untested.

## Find a criterion missing from both sides

Use a private exercise directory. These two fictional records illustrate an omission. The owner’s separate inventory requires `older`. Save `inventory.json` exactly as shown, with LF endings and one final newline.

```json
{
  "revision": "B",
  "issues": {
    "preview": {"criteria":{"currency":"p1"},
                "personal":null,"tracker":"p2","target":"closed"},
    "export": {"criteria":{"header":"e1","older":"e2"},
               "personal":null,"tracker":"e3","target":"closed"}
  },
  "branches": {"topic":"tip-4"}
}
```

Save this narrower submission as `completion.json`. Both Issues appear closed.

```json
{"version":1,
 "expected":{
  "revision":"B",
  "issues":{
   "preview":{"criteria":{"currency":"p1"},"personal":null,
              "tracker":"p2","target":"closed"},
   "export":{"criteria":{"header":"e1"},"personal":null,
             "tracker":"e3","target":"closed"}},
  "branches":{"topic":"tip-4"}},
 "observed":{
  "issues":{
   "preview":{"revision":"B","technical":"pass",
     "checks":{"currency":{"basis":"p1","result":"pass",
       "observation":"Both previews show EUR"}},
     "tracker":{"basis":"p2","result":"closed",
       "observation":"Preview closed on B"}},
   "export":{"revision":"B","technical":"pass",
     "checks":{"header":{"basis":"e1","result":"pass",
       "observation":"New export shows EUR"}},
     "tracker":{"basis":"e3","result":"closed",
       "observation":"Export closed on B"}}},
  "branches":{"topic":{"basis":"tip-4","result":"released",
    "observation":"Branch removal confirmed"}}}}
```

Run the first comparison in an exercise environment with no configured completion inventory. Keep real project controls intact.

```bash
graphvon-evidence completion --input "$PWD/completion.json"
graphvon-evidence reconcile --input "$PWD/completion.json" \
  --inventory "$PWD/inventory.json" \
  --inventory-sha256 facbfb696caab125f6e3866448dc383c3ef527fb62edf87a2385e7fd8cc9ef35
```

Plain `completion` should return `complete` and exit 0 for the shortened scope. Configured completion also checks the selected inventory. Explicit `reconcile` should exit 1. Find `older` in `scope_differences`. Expect a missing export check, an unsupported technical pass and `premature_closure`. The preview and branch remain complete.

For real work use the independently approved digest and check both reported file digests. These comparisons leave the tracker and branches untouched. Verify the actual branch tip, users and disposition separately. Restore the omitted criterion, ask the recipient to check the older export and record the actual observation on the right revision. Include personal acceptance only where explicitly requested. [Hand off unresolved work](../method/readers.md#handoff).

<a id="before-delivery"></a>

## Check the decision before sending

For a required gate the caller needs a current version 2 submission and independently selected inventory. Set `submission` and `inventory` to their distinct absolute file paths and `inventory_sha256` to the approved digest. Run at the receiving Git root.

```bash
GRAPHVON_COMPLETION_INVENTORY="$inventory" \
GRAPHVON_COMPLETION_INVENTORY_SHA256="$inventory_sha256" \
  graphvon-evidence require-completion --input "$submission"
```

Verify the current sources, policy, coordinator’s technical acceptance, recipient, outcome and remaining obligations. The exercise files are version 1 and cannot pass this gate.

Require a fresh `allow` and exit 0 before delivery. On a hold, error or missed check, withhold the effect and resolve the affected input with its owner. Confirm [actual authority](../integrate/index.md#authority) separately. Test the caller with a missing approval and check that nothing arrived. [Investigate a skipped check](../operate/troubleshoot.md). A later Stop message cannot retract delivery.
