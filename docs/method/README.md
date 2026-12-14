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
| Scope and outcome | Open an earlier report and a newly saved report. Preview and export must both show the original currency. Opening alone leaves the saved bytes untouched. |
| Unresolved choice | The records steward must decide how to handle files older than the previous format. Hold any promise about those files. Continue with the two known versions. |
| Early plan | Keep an original earlier file, exercise the new writer, change the reader and compare preview and export for both files. Check the user instructions on the same build. |
| Shared condition | Splitting writer and reader work must preserve the currency across the transition. Both migration and advice to readers depend on the earlier-file check. |
| Decision owner | The project maintainer decides acceptance against both examples after a reviewer checks the observations. |

### Decide where the rule lives

The report store owns the saved representation. In this design it reads both
formats and presents one caption to the editor's preview and the exporter.
Both consumers call the store. Moving the conversion into a helper inside the store is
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
keep the other proposals open. The `intake` table below demonstrates that
mapping alongside the starter's original `brief` proposal.

If the existing checks cover new saves but omit earlier reports, keep the
working check. Give the earlier-file condition its own key, source, owner and
operations. Leave it uncovered until an adequate practice is chosen. Where
both cases are required, make the release depend on both. For an ambiguous
choice, keep both alternatives visible and ask the responsible maintainer to
resolve it. Never treat lost access as confirmation that a project has no rules.

## Read and resolve a version 1 method

Use Python 3.11 or later with the matching Graphvon package installed.
From the root of the supplied materials containing `docs/method/base.toml`,
run the whole Python block with that interpreter, for example by pasting it
between `python -I -B - <<'PY'` and a final line containing just `PY`.
In another project pass the exact path to the chosen file, for example
`load_method(project_root / DEFAULT_PATH)`. Supply the starter path separately.
There is no search or automatic fallback to a bundled file.

Here the service lead has verified the two source revisions, the procedures
and the card. Those inputs, the manual reviews and the maintainer's decisions
are **illustrative**. The code actually runs preview and export on two
in-memory samples. In the earlier table the reader loses the old caption
when opening the file. In version A below, preview already reads it correctly.
Only export bypasses the store and loses the currency. The exercise leaves
project files and records untouched and grants no permission to change them.

```python
from dataclasses import replace
import json
from pathlib import Path
from graphvon.method import (
    DEFAULT_PATH, Assessment, Evidence, Facts, load_method, parse_method, resolve,
)

path = Path("docs/method/base.toml")
starter = load_method(path)
preview = resolve(starter, "reports", Facts({"starter": "1"}, {}, {}, {}))
assert "plan" in preview.held
assert preview.results["task"].holds[0].code == "proposed"

text = path.read_text(encoding="utf-8")
local_tables = """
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
"""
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

# Handbook 12 requires the revision 1 conditions plus a separate layout check.
# Keep the approved requirements apart from the working selection.
order = text + local_tables + """
[requirements.layout]
source = "handbook"
condition = "Keep the heading style on the blank report form."
scopes = ["reports"]
operations = ["format"]
applies = "required"
reason = "The form is also printed separately."
acceptor = "Service lead"
revisit = "The form changes."
"""
expected = parse_method(order)
working = parse_method(order + """
[practices.heading]
requirement = "layout"
source = "handbook"
decision = "selected"
view = "Blank form"
consumer = "Analyst"
owner = "Form editor"
mechanism = "record-review"
version = "1"
mode = "manual"
check = "Compare the heading with the approved form."
""")
# The maintainer chose these practices for this card. Keep intake for task.
practices = dict(working.practices)
for name, key in [("boundaries", "continuity"), ("decision", "architecture"),
                  ("walkthrough", "readers"), ("comparison", "evidence"),
                  ("handoff", "delivery"), ("followup", "maintenance")]:
    practice = practices[name]
    assert practice.requirement == key and practice.decision == "proposed"
    practices[name] = replace(practice, source="handbook", decision="selected")
method = replace(working, practices=practices)
assert method.practices["brief"].decision == "proposed"

subjects = dict(facts.subjects, continuity="Card 3, both versions and both consumers",
                architecture="Store design 2", layout="Blank form 7",
                evidence="Reader A, both EUR files in preview and export",
                readers="Guide 2 on A", delivery="Card 3 against A",
                maintenance="Compatibility check 2")
observations, assessments = {}, {}
inputs = Facts(facts.sources, {"walk-through": "4", "record-review": "1",
                              "case-comparison": "1"}, subjects, observations)

def current():
    return resolve(method, "reports", inputs, expected=expected, assessments=assessments)

def record(key, outcome, observed, judgment, reason):
    row = current().results[key]
    assert row.basis is not None
    entry = Evidence(row.basis, outcome, "Contributor", observed, "This card and its samples only")
    observations[key] = entry
    # Illustrative independent assessment supplied by the project.
    assessments[key] = Assessment(subjects[key], entry, judgment, "Project reviewer", reason)

# Repeat intake on the comparison basis. These are example manual observations.
record("task", "pass", "Analyst confirmed both formats and assigned the older-file question.",
       "pass", "Card 3 gives examples and limits for both consumers.")
record("continuity", "pass", "Traced EUR from both fields through preview and export in the plan.",
       "pass", "The split retains the original files and checks both outputs.")
record("architecture", "pass", "The design puts translation in the store and rules out raw reads.",
       "pass", "A helper can move inside the store. A second translation could diverge.")
record("layout", "pass", "Blank heading matches the approved form.",
       "pass", "Style review suffices for the blank form.")
record("evidence", "pass", "The guide names both versions.",
       "insufficient", "Exercise both consumers on the actual reader.")
assert "verify" in current().held

files = [b'{"title":"Costs","subtitle":"EUR"}',
         json.dumps({"title": "Costs", "caption": "EUR"}).encode()]
originals = files.copy()

def store(raw):
    data = json.loads(raw)
    return data["title"], data.get("caption", data.get("subtitle", ""))

def show(raw):
    return " ".join(store(raw))

def export_a(raw):
    data = json.loads(raw)  # Bypasses the store and loses the earlier currency.
    return data["title"] + "," + data.get("caption", "")

def export_b(raw):
    return ",".join(store(raw))

def exercise(export):
    actual = [(show(raw), export(raw)) for raw in files]
    matches = actual == [("Costs EUR", "Costs,EUR")] * 2 and files == originals
    return ("pass" if matches else "fail"), repr(actual)

bad = exercise(export_a)
assert bad[0] == "fail" and show(files[0]) == "Costs EUR"
assert export_a(files[0]) == "Costs," and export_a(files[1]) == "Costs,EUR"
record("evidence", *bad, "fail", "Route export through the store and repeat both cases.")
blocked = current()
assert {"verify", "accept"} <= set(blocked.held)
assert "format" in blocked.available
hold = blocked.results["evidence"].holds[0]
print("A held", blocked.held)
print(hold.owner, hold.next_step, blocked.results["evidence"].assessment.reason)

# Resume on B with the same design and a corrected exporter.
subjects.update(evidence="Reader B, both EUR files in preview and export",
                readers="Guide 2 on B", delivery="Card 3 against B")
assert current().results["evidence"].holds[0].code == "stale"
good = exercise(export_b)
assert good[0] == "pass"
record("evidence", *good, "pass", "Both versions give EUR in both outputs and retain their bytes.")
assert "accept" in current().held
record("readers", "pass", "Analyst followed Guide 2 on B. Maintainer located the store fixtures.",
       "pass", "Instructions cover both versions and identify the repair.")
record("maintenance", "pass", "Replayed A and B. New files alone missed the defect.",
       "pass", "Keep the earlier fixture and both consumers for the next reader change.")
assert "accept" in current().held
record("delivery", "pass", "B follows the plan. Export now calls the store. No conversion needed.",
       "pass", "Both supported cases meet card 3. Earlier formats remain undecided.")
accepted = current()
assert "accept" in accepted.available and not accepted.held
assert accepted.results["layout"] == blocked.results["layout"]
assert blocked.results["evidence"].evidence.outcome == "fail"
print("B available", accepted.available)
```

The first assertions check that the starter holds planning and that intake
alone makes only `plan` available. The guide review leaves `verify` held.
Expect three lines of output.

1. `A held ('accept', 'document', 'review-method', 'verify')` follows the
   failed export of the earlier report (`Costs,`). Formatting remains available.
2. `Project maintainer` introduces the check to repeat and the instruction
   to route export through the store.
3. `B available ('accept', 'design', 'document', 'format', 'plan', 'review-method', 'split', 'verify')`
   appears after both exports return `Costs,EUR` and the remaining reviews
   pass. Moving to B makes A's observation stale. The corrected export alone
   still leaves acceptance held until the delivery review.

The example maintainer accepts B for the two supported versions after
comparing the card, plan, reader walkthrough and both runs. For real work,
use the project's own observations and record the authorized decision
separately from `available`. Keep the failed observation on A, the
correction and the new assessment on B in the same task record. The next
contributor can find the records steward's open question there and replay
the two fixtures when either consumer changes.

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
one concrete scope and four mappings in `Facts`. This call checks the supplied
projection alone. It cannot reveal a condition missing from that projection.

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
  The three-argument call lets checks be prepared while prerequisite evidence
  is pending. Operations stay held until the required results pass. Each row
  retains the supplied `evidence` and `assessment` even when unusable.

### Compare with the project's requirements

Use `resolve(method, scope, facts, expected=expected, assessments=assessments)`.
Have the rule owners supply `expected` independently from the governing
requirements for this scope. Read it with the same version 1 parser. Only
its sources and requirements matter. In the example the project starts
with its approved order and builds a working selection from it. Deriving the
order from the surviving selections would hide omissions.

Match requirement keys, source and revision, condition, applicability,
acceptor and state owner. Check each expected operation, prerequisite and
shared condition, including those reached through another rule. Local rules
can add obligations. A missing rule leaves a `missing-requirement` hold
with its expected source and operations, even if an entire action vanished.
Follow `scope`, `expectation`, `missing-operation`, `omitted-requires` or
`omitted-shared` to the owner. Restore a missing shared condition in both the
rule and the selected practice. For a deliberate exclusion record the
authorized `excluded` decision in the requirements and the working method.
An exclusion still cannot satisfy a prerequisite.

For each required check the project supplies an independent
`Assessment(subject, evidence, outcome, assessor, reason)` keyed by requirement.
Obtain it from the project's qualified reviewer. Compare the observation and
its limits with the actual claim. A spelling check can pass on text alone.
For the report task a correct guide leaves behavior `insufficient` until
both consumers have been exercised. Give the reason and the next check.
The resolver checks the exact subject and complete evidence record. Missing
or self-attributed reviews leave an `assessment` hold. Different names cannot
establish independence, competence or authority. The project verifies those
facts and decides acceptance.

**Evidence compatibility.** The three-argument call retains the original v1
digest, including array order. No migration is needed for unchanged inputs.
Comparison uses a separate basis. Reassess on entry, starting with prerequisites.
Only in this mode do `scopes`, `operations`, `requires`, `shared` and `preserves`
ignore order. The basis includes the expected rule and each prerequisite's
assessment with its observation. A dependent basis becomes available once
the prerequisites pass. A changed observation or judgment can therefore
require a fresh dependent check even after the prerequisite passes again.
Keep earlier results on their original bases and reuse unaffected ones.

Reobserve inputs before relying on an earlier conclusion. A known change can
make that conclusion and dependent advice `stale`. Reconcile the source and
repeat affected checks. Never copy a fresh basis onto an old observation.
The assessor records `pass`, `fail` or `insufficient` against the actual claim.
A digest identifies inputs. It cannot judge the assessor, verify an omitted
rule, prove the test ran or grant acceptance. Keep the authorized decision,
remaining work and next check in the project record. Callers remain responsible
for access, activation, enforcement and any changes to files.
