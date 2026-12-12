# Start with one real task

A project method connects a promise to the people, decisions and checks that
keep it true. [The starter](base.toml) offers a procedure for writing down a
task, splitting it, designing a change, informing readers, testing it, deciding
acceptance and improving the procedure. The project chooses which practices
to use and which product behavior to support.

## Before the first commit

1. Start in a local Git repository. For an empty directory, run `git init` if
   you intend to make it a repository. A first commit, remote, account, issue
   tracker and existing assignment are all optional for this exercise.
2. Ask the maintainer where the current requirements and decisions live. If
   they confirm there is no existing practice, review the starter together.
   Its mappings are proposals. The maintainer can adopt them, adapt them or
   name an equivalent local practice. Record who decided, the revision used,
   the scope and the reason. Keep unresolved product choices open.
3. Use a single local task record for the example below. The starter's
   `record-review` means comparing that record with the request and checking
   the indicated facts with the responsible people. `case-comparison` means
   trying a valid case and a plausible wrong result and recording the
   difference. Both are manual procedures in revision 1. They need no service.
4. If you want a machine-readable mapping, keep the selected entries in a new
   project file such as `.graphvon/method.toml` or use an agreed existing
   location. Keep the original starter intact. Record the project's own
   decisions under their own source and revision. Verify each procedure is
   actually available. Choosing a method grants no permission to edit products.

## Worked task — keep captions when opening saved reports

This example assumes the project has promised to open reports from the
previous writer. A different project might promise an explicit conversion step.
Its maintainer would decide the supported formats and check that different
promise. Neither choice is built into the resolver.

| Task record | Example entry |
| --- | --- |
| Request | Analysts reopening a cost report need to see the currency. The earlier writer stored it in `subtitle`. The new writer uses `caption`. |
| Scope and outcome | Open an earlier report and a newly saved report. Both show the original currency. Opening alone leaves the saved bytes untouched. |
| Unresolved choice | The records steward must decide how to handle files older than the previous format. Hold any promise about those files. Continue with the two known versions. |
| Early plan | Keep an original earlier file, exercise the new writer, change the reader and compare both displays. Check the user instructions on the same build. |
| Shared condition | Splitting writer and reader work must preserve the currency across the transition. Both migration and advice to readers depend on the earlier-file check. |
| Decision owner | The project maintainer decides acceptance against both examples after a reviewer checks the observations. |

### Decide where the rule lives

The report store owns the saved representation. In this design it reads both
formats and presents one caption to the editor and exporter. Both consumers
call the store. Moving the conversion into a helper inside the store is
acceptable if the observed behavior holds. Having the editor read and rewrite
raw files would bypass the owner and leave the exporter with a second rule.

An alternative is a one-time conversion before opening. It would require a
backup, interruption recovery and a decision on what older readers can still
open. The maintainer chooses read-time translation here to avoid rewriting
existing files. Revisit that choice if the store gains a second writer or the
supported versions change. Identify the actual state boundary independently
of how the code happens to be packaged.

### Run a check that can fail for the right reason

Keep the earlier input independent of the new writer. Record the build or
working copy revision, reader, input, expected display, actual display and
limits. These are illustrative observations for a reader that looks only for
`caption`.

| Input | Expected | Observed |
| --- | --- | --- |
| Save and reopen `{"title":"Costs","caption":"EUR"}` | Costs, EUR | Costs, EUR |
| Open original `{"title":"Costs","subtitle":"EUR"}` | Costs, EUR | Costs, blank caption |

The round trip passes even with the faulty reader. Using it alone to assess
earlier files gives **insufficient** evidence. The second observation is a
**failure**. The maintainer keeps the new-write result and withholds migration,
compatibility advice and release. The store maintainer needs to translate the
old field, then repeat both examples and compare the original bytes. Record
what actually changed, any departure from the plan and the remaining limits.

For **analysts**, verify that opening an earlier report shows the currency and
explain the supported formats and any recovery step. For **maintainers**, show
where the store translates fields and which fixtures detect loss. A helper
refactor can change the maintenance note while leaving user instructions
accurate. A changed promise needs a fresh check for each affected reader.
Keep sensitive design details with authorized readers. A shareable statement
of behavior can depend on a restricted source without reproducing it.

To resume, recover the task, plan, actual change, observations, decision and
open item from the same record. A maintainer can accept the two supported
cases once the observations establish them and keep the older-format question
open. If a new-only check missed this defect, record that gap, decide whether
to retain the earlier fixture and replay both cases on the next reader change.

## Keep an established practice

Inventory the governing sources with their owners, including stronger
obligations shared by several areas. Map each independently checkable
condition to the project practice that actually covers it. Keep the full
rule in its authoritative location. A projection records where to find it,
the condition being checked and its consumers. A path or familiar name alone
does not establish equivalence.

For example, a project already reviews a work card with the consumer, outcome,
constraints, examples and unknowns. It can select that review for `task` and
keep the other proposals open. These extra tables demonstrate the mapping
when combined with the starter for this example.

```toml
[sources.handbook]
revision = "12"
owner = "Service team"

[practices.intake]
requirement = "task"
source = "handbook"
decision = "selected"
view = "Work card"
consumer = "Engineer on duty"
owner = "Service lead"
mechanism = "walk-through"
version = "4"
mode = "manual"
check = "Compare the card with the request and ask the recipient to distinguish a good outcome from a bad one."
```

If the existing checks cover new saves but omit earlier reports, keep the
working check. Give the earlier-file condition its own key, source, owner and
operations. Leave it uncovered until an adequate practice is chosen. Where
both cases are required, make the release depend on both. For an ambiguous
choice, keep both alternatives visible and ask the responsible maintainer to
resolve it. Never treat lost access as confirmation that a project has no rules.


## Read and resolve a version 1 method

Use Python 3.11 or later with `graphvon.method` available. The following
example runs from the Graphvon source root with `src` on the import path.
In another project pass the exact path to the chosen file. For the example
location use `load_method(project_root / DEFAULT_PATH)`. Supply the starter
path separately when evaluating a starter. There is no search or automatic
fallback to a bundled file.

```python
from graphvon.method import DEFAULT_PATH, Evidence, Facts, load_method, parse_method, resolve

starter = load_method("docs/method/base.toml")
preview = resolve(starter, "reports", Facts({"starter": "1"}, {}, {}, {}))
assert "plan" in preview.held
assert preview.results["task"].holds[0].code == "proposed"
```

To try the local practice, put the extra tables above in the string
`local_tables` and continue in the same interpreter. Here the service lead
has verified the two source revisions, the procedure and the exact card.
The observations are examples. Use your own check results for real work.

```python
from dataclasses import replace
from pathlib import Path

text = Path("docs/method/base.toml").read_text(encoding="utf-8")
method = parse_method(text + "\n" + local_tables)
facts = Facts(
    sources={"starter": "1", "handbook": "12"},
    mechanisms={"walk-through": "4"},
    subjects={"task": "Cost report card, revision 3, both writers"},
    evidence={},
)
task = resolve(method, "reports", facts).results["task"]
assert task.selected == "intake" and task.basis is not None
entry = Evidence(task.basis, "pass", "Service lead",
                 "The card covers both versions and assigns the older-file question.",
                 "Intake only. Reader behavior remains untested.")
review = resolve(method, "reports", replace(facts, evidence={"task": entry}))
assert review.available == ("plan",)
assert "accept" in review.held
```

### File contract

`load_method(path)` reads one UTF-8 TOML file. `parse_method(text)` validates
the same data in memory using `tomllib`. The root has integer `version = 1`,
`sources`, `requirements` and optional `practices` tables. Keys are project
identities. Values are nonempty single-line strings except the version number
and the arrays below. Use distinct, exact names and omit surrounding whitespace.
The file contains data only. A mechanism name never runs a command.

| Table | Fields and meaning |
| --- | --- |
| `sources.<key>` | `revision` identifies the exact source content. `owner` can resolve or change it. Use distinct keys for independently governed or versioned sections. |
| `requirements.<key>` | `source` names a source key. Give one `condition`, nonempty arrays of `scopes` and `operations`, an `applies` decision, its `reason`, the `acceptor` of the result and a `revisit` trigger. Optional `state_owner` identifies the component responsible for state. |
| Requirement dependencies | Optional `requires` and `shared` arrays name other requirement keys. The first names prerequisites. The second names constraints the selected practice must also explicitly preserve. Give the shared condition its own check across the parts. |
| `practices.<key>` | Identify the `requirement`, practice `source`, `decision`, `view`, `consumer`, practice `owner`, `mechanism`, string `version`, `mode` and `check`. Match any required `state_owner` and list the shared keys in `preserves`. Both fields can be omitted when unconstrained. |

- A scope is an exact project term. `["*"]` includes all scopes. Evaluate
  each affected scope using the governing method. Every applicable requirement
  on an operation counts. Narrower entries add conditions. Changing an existing
  obligation requires a decision by its authority. Check any proposed removal
  against the current source before adopting a revised mapping.
- `applies` is `required`, `excluded`, `unknown` or `conflict`. An exclusion
  needs a reason and a current source. It cannot satisfy another requirement's
  prerequisite. An out-of-scope dependency likewise needs resolution.
- A practice decision is `proposed`, `selected` or `alternative`. Exactly one
  selected mapping is needed per required condition. Use separate conditions
  for complementary obligations. Order gives no preference. Check adequacy
  against the source before selecting a practice or adopting a starter rule.
- Read errors, unsupported formats and invalid structures raise `MethodError`
  with `kind` equal to `missing`, `inaccessible`, `unsupported` or `invalid`.
  Unknown fields, duplicates, broken references and cycles invalidate a
  projection. Hold use of that projection and ask its maintainer to reconcile
  it. Keep independent project records and valid projections intact.

### Contract for callers

`resolve(method, scope, facts)` is a pure calculation over a parsed method,
one concrete scope and four mappings in `Facts`.

| Mapping | What the caller supplies |
| --- | --- |
| `sources` | Source key to independently observed revision. Use a revision that changes with the governing content, even for changes within the same commit. |
| `mechanisms` | Mechanism key to verified version in the intended mode and scope. Identify different providers or modes separately. A declaration alone cannot demonstrate availability. |
| `subjects` | Requirement key to identity of the work, revision and relevant conditions under test. Change it when those inputs change. |
| `evidence` | Requirement key to the applicable `Evidence` record with the original `basis`, `outcome`, `assessor`, `observation` and `limits`. Keep older records separately for comparison. |

For either version mapping, an omitted entry means unknown. Report a specific
problem with `Unavailable.MISSING`, `INACCESSIBLE`, `CONFLICT`, `UNSUPPORTED` or
`UNKNOWN` from `graphvon.method`. A broken source inside a valid projection
holds only its consumers. Resolve competing sources with the decision owner.
Keep uncertain entries open even when a proposed replacement looks adequate.

The returned `Resolution` lists `available` and `held` operations. Look for
positive membership in `available`. An unmentioned operation has no decision.
Each entry in `results` is keyed by requirement and supplies the following.

- `requirement` and `source` give the condition, identity, revision and owners.
  Look up `choices` and `selected` in `method.practices` for the mapped check
  and its own source. `operations` includes indirect consumers.
- `status` is `satisfied`, `excluded` or `held`. Each entry in `holds` gives a
  `code`, responsible `owner`, `reference` and `next_step`. Follow `requires`
  and `shared` references to the original unresolved condition.
  `uncovered` identifies a gap and `proposed` awaits selection. Resolve
  `conflict`, `scope`, `unknown`, `state-owner` and `omitted-shared` with the
  named owner. Codes beginning with `source-` or `mechanism-` identify a
  version problem. `subject` requests the test inputs and `evidence` requests
  the check. `stale`, `fail` and `insufficient` describe unusable evidence.
- `basis` identifies the inputs of a check when known. It includes scope,
  subject, rule, selected mapping, source revisions and prerequisite bases.
  Checks can be prepared while prerequisite evidence is pending. Operations
  stay held until the required results pass. `evidence` retains the supplied
  record even when unusable.

Reobserve inputs before relying on an earlier conclusion. A known change can
make that conclusion and dependent advice `stale`. Reconcile the source and
repeat affected checks. Never copy a fresh basis onto an old observation.
The assessor records `pass`, `fail` or `insufficient` against the actual claim.
A digest identifies inputs. It cannot judge the assessor, verify an omitted
rule, prove the test ran or grant acceptance. Keep the authorized decision,
remaining work and next check in the project record. Callers remain responsible
for access, activation, enforcement and any changes to files.
