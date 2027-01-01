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

## Select and verify the project's controls

Keep the original outcome and intended recipient separate from the proposed
steps. Recover requirements from their current authoritative sources, including
conditions shared by several parts, and compare them with the selected method.
The project owner decides which adequate local practice to use. A starter,
template or successful parser run cannot make that decision or authorize work.
The version 1 schema remains unchanged; record local decisions under their own
source and revision rather than rewriting the starter's history.

Before committing substantial effort or ruling out a viable option, read
the original request and the authorized changes that apply. In an independent
review, give the reviewer these sources before the plan. Have the custodian
verify any restricted conditions. First state what the recipient needs,
which choices remain open and a plausible result that would fall short.
Then compare that reading with the actual assignment and its likely effects.
Could all the proposed checks pass despite the shortfall? Trace each new
restriction or substantial extra step to a requirement, a project decision
or a demonstrated need. Would another approach remove that need?

On handoff or return, have the next contributor check the assignment against
current sources and explain what their part can establish. Identify who will
check the remaining outcome and when. If the approach changes, keep valid
observations and revisit affected conclusions. Hold only work that depends
on an unresolved difference. Before claiming completion, compare what the
recipient actually gets with the original request as amended. Even after
independent acceptance, check whether the observations rule out the
shortfall under the required conditions.

For example, two interruptions leave identical lists of completed jobs.
The next operator needs to start at step 2 in one case and step 3 in the
other. A verified list can satisfy a request for a report on finished jobs.
To check that work can resume, have the operator use the handoff to continue
at the correct step in both cases.

For each critical action identify the rule owner, exact subject, current
authority, selected mechanism and invocation point. Verify a valid action,
a refusal before its effect and a corrected retry. Independently exercise
missing or changed requirements, withdrawn authority and missed execution.
An on-demand resolver or comparison is advisory unless the actual action
path requires and observes its result. A disconnected handler cannot refuse
its own omission. Keep dependent work pending when coverage is unknown.

The control integration in Graphvon 0.6.0, 0.6.1 and 0.6.2a1 exposes
`graphvon.git_docs.validate_pre_action(mapping)`, which returns `None` or
raises `Refusal`. The mapping selects concrete `edit`, `pre-commit`,
`commit-msg`, `send` or `integrate` actions. Each binding names its `scope`,
`operation`, absolute `authority` path and `authority_sha256`; integration
can additionally select completion inputs. The separate authority file is a
descriptor of the form
`{"version": 1, "approval": "/absolute/private/current-approval.json"}`.
Keep the descriptor and approval file outside the checkout. The project
owner can refresh the current approval without replacing the selected
profile. Each approval must explicitly admit the current action subject and
carry its method evidence. Missing, withdrawn, mismatched or changed inputs
hold the selected action. Validation checks the selection's structure, not
its authority or execution. Verify the actual client and Git connections
before relying on them. The on-demand `graphvon.git_docs integrate` command
performs no merge; its caller must honor the result before integration.

Before changing installed inputs, account for the selected skills, templates,
Git events and registered clients that consume them. Keep both versions and
recovery inputs until their owners settle the transition. Repeat affected
checks after update, interruption, return and cleanup. A method decision or
binding that survives a change does not prove its mechanism still runs.

### Use a local skill or form

Keep the setup selection at version 1. Supplied roles take a project-relative
destination string. For a new role in `skills` or `templates`, reference an
existing project file instead. For example, in `templates` add
`"comparison":{"path":"forms/earlier.md","sha256":"…"}`, substituting the
full SHA-256 of the reviewed bytes. Retain every other role you need in an
explicit map. Verify nonempty UTF-8 content and the exact provider. Setup
reads project inputs in place. It never executes them or supplies missing
copies. Check the consuming skill or form on an actual task. Recheck loss,
changed bytes and withdrawal without deleting the project's originals.

Choose the project's skill, Git hook or client hook factory according to
what needs changing. For a skill, observe which revision the worker used
and its decision. For a Git handler, observe the selected event on the
actual index or message. For a client handler, verify trusted registration
and the native tool's result. Compare a permitted case, a refused case
and a missed invocation. Claim enforcement only for routes where the real
caller stops the disallowed effect, including when the check is missing.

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

### Check who makes the decision

Trace one example from the user through the selected method to the running
implementation. At the system boundary, identify who owns each changeable
fact and what consumers may ask for. Inside that boundary, follow actual
calls, reads, writes and decisions. Compare the trace and final state with
the contract. A correct display can hide an extra dependency. A version 1
`state_owner` comparison checks declarations. The project still needs an
observation of the implementation.

- **A new report viewer.** The first user needs the currency in both views.
  Use the starter's decision review and case comparison if adopted. The store
  owns format translation. Preview and export ask for a title and caption.
  Try changing the store's answer for a sample while holding the saved bytes
  fixed. Both views must follow the store. Count raw reads too. An exporter
  that consults the file again to verify the currency can print the right
  value while depending on a field the store may remove. Move translation
  into a private decoder and repeat. Both valid implementations should pass.
- **An existing ticket desk.** Buyers need the same price when they repeat a
  request during a session. Keep its local transaction review. The desk
  chooses to record the accepted quote by request ID. The cashier and receipt
  printer use that decision. At a price of 12, repeat request A after changing
  the price to 15. Expect 12 for A and 15 for a new request B. Trace the
  pricing calls. Repricing a retry duplicates a decision even when the desk discards
  that new quote and prints the original. A desk that returns the initial price without recording
  it leaves no owner for retries. An ordered list of accepted quotes also
  works for this small single-writer desk. A keyed lookup reduces repeat
  search cost. Revisit storage and serialization before promising recovery
  across restarts or concurrent sales.

For each test retain the implementation revision, inputs, trace, competing
implementation and observation. Repeat with the defect removed. Feed the
result back to the chosen practice and its decision owner. A passing example
supports only the conditions exercised.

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

The starter gives `delivery` and its proposed `handoff` their own source
at revision 2. The other starter conditions remain at revision 1. When asked
to update a procedure, compare the project’s current choices with the steps
below. For example, keep a working compatibility test and a local acceptance
form that already records its result. If neither identifies who checks the
Issue after merge, propose that one addition. Have the owner review the gap,
decision and affected checks. Follow the project’s change procedure for any
bound inputs. Verify the retained checks still run and try the missed case
again. Reading this guide changes no selections or installations.

## Review a local practice decision

A reader needs the saved currency in every export. Try the existing check
on a preserved earlier report and a valid current one before adding work.
If both pass, change one export to omit its currency in a trial. A check
that accepts the faulty export leaves a gap.

Use the project's decision source. Record the requirement and its revision,
the responsible role, the recipient, the option chosen, the observed
difference from a credible alternative and when to reconsider. A short
entry in the task can suffice. Record a verifiable reason. Keep private
deliberations, conversations and investigation logs out of the record.

| Choice | When it fits this task |
| --- | --- |
| `keep` | The current check detects the faulty export and accepts both valid formats. Retain it while those conditions hold. |
| `reuse` | A different team already runs a suitable comparison. Verify that the recipient can use the same inputs and check. |
| `adapt` | The current skill checks new saves only. Extend it with the earlier sample and retain the current check. |
| `create` | After checking the available skills and equivalent procedures, the gap remains. Try the new skill with a recipient who lacks the author's setup. |
| `replace` | The old reader cannot open a supported file. Verify the replacement on both formats and retain a route back during transfer. |
| `retire` | The owner has withdrawn the requirement or confirmed another check covers it. Verify remaining consumers before removing anything. |

Two projects can meet the same requirement through different choices.
A decision to keep a working check needs no new skill. The procedure
below applies when the project requires a recorded choice. It works
with feedback collection off.

### Identify the decision in Alpha 6

This exercise uses the verified 0.6.2a6 client and private example data.
It makes no reservation and grants no approval. Keep the version 1
method's practice selection separate. For instance, `adapt` describes a
change to evaluate. The current method can still select the previous check.

Save this exercise rule in a private JSON file. Set `rule` to its absolute
path. In a real project take these six values from the requirement owner
independently of the proposed decision.

~~~json
{"project":"reports","action":"export","owner":"maintainer",
 "recipient":"analyst","requirement":"currency","revision":"r2"}
~~~

~~~bash
graphvon-evidence practice --input "$rule" --basis
~~~

The resulting `basis` identifies this scope. Check it against the example
below. A different recipient or revision changes the basis. Resolve any
difference with the owner before using a decision.

~~~json
{
  "practice": "saved report check",
  "version": "2",
  "owner": "maintainer",
  "recipient": "analyst",
  "requirement": "currency",
  "basis": "37abf78f9a1a76003f35e4af10aa0ddf9ac46c7e2c187cbab53a1ba39d534bcc",
  "choice": "adapt",
  "observation": "In the trial the earlier export omitted EUR.",
  "support": "observed",
  "alternatives": [
    {"practice": "current file only", "observation": "The same build passed on a new save."}
  ],
  "reason": "Adding the earlier sample covers both writers with the existing reader.",
  "next_check": "Compare both exports with their saved currency and check unchanged originals.",
  "revisit": "A supported writer or the export format changes."
}
~~~

Save the second example separately. Set `decision` to its absolute path.

~~~bash
graphvon-evidence practice --input "$decision"
~~~

Expect `choice` to be `adapt` and a `receipt` for the exact decision. The
Python function `graphvon.learning.practice_decision(value)` validates the
decision and returns the same two fields. Keep the practice version as text.
Supply distinct alternatives, each with a practice and an observation.
Use nonempty, trimmed, single-line text in Unicode NFC. The starting observation can be
`observed`, `reported` or `unknown`. That classification describes what was
known at the time. The expected benefit still needs a test.

Ask an independent reader to compare the decision with the original
requirement and evidence before the owner accepts it. Changing the stated
reason changes the receipt even if the scope is unchanged. A receipt
identifies the supplied record. Its presence cannot establish who made the
decision, activate a check or prove the recipient obtained the result.

### Check the outcome on the next case

Have the analyst try the earlier export and a current report saved in a
different currency. Compare the value with each original. A constant EUR
label fails the second case. Check that opening alone preserves the bytes.
If a sample is unavailable, report that comparison as open. Keep a valid
neighbor's result. Reassess the affected practice before relying on it.

For the separate reservation check see **Check a project decision before
reserving work** below. Where the project uses a different caller, identify
the actual enforcement point and verify that a missing decision stops the
affected action there. A well-formed record alone changes no caller.

## Prepare one project practice

Start with the project decision and its owner. Ask which action matters,
what evidence the consumer needs and which existing practice already does
the job. Invoke `$graphvon-adopt` with the requirement and ask for a skill,
a client check or a Git check. Each route can be tried alone. These are
examples for separate disposable Git roots using a matching direct
installation. In a working project preserve all selected roles, decisions
and effective checks. An explicit map replaces that map's defaults.

Use the verified archive's `release/README.md` for prerequisites and setup.
For each trial set `python` to the installation's absolute Python executable,
`bundle` to the matching distribution directory and `profile` to a private
file containing the chosen JSON below. In Bash from the receiving root,
preview before making changes. For the client example set `inventory` to
the private settings inventory described below. Leave it unset otherwise.

```bash
inputs=(--bundle "$bundle" --profile "$profile")
if [[ -n ${inventory:-} ]]
then
    inputs+=(--codex-settings "$inventory")
fi
"$python" -I -B -m graphvon.adopt plan "${inputs[@]}"
```

Inspect each target, owner, proposed action, dependency, reason and recovery.
Confirm the selected method and original sources. A supplied starter leaves
its practices proposed. Resolve conflicts with the owners. With all effects
approved, including any notices, and other writers paused, set the Bash variable
`plan_id` to the approved preview's `plan_id`. Run these commands separately.
Even after a partial result inspect `results`, `blocked` and the files.

```bash
"$python" -I -B -m graphvon.adopt apply "${inputs[@]}" --plan "$plan_id" --coordinated
"$python" -I -B -m graphvon.adopt verify "${inputs[@]}"
```

Check `gaps`, `setup` and `execution`. A `prepared` installation can still
show `unobserved`. For each example use the actual caller and compare the
result with a permitted case, an unacceptable case and a missed invocation.
Keep mandatory actions pending until their callers can enforce that decision.

### Review saved reports with a project skill

A new project can start with the manual comparison in the worked task.
When it recurs, check for a suitable review skill. If one checks only new
saves, have its author add the earlier sample. If none fits, prepare the
`check-saved-reports` example in the adoption skill. For this exercise the
owner has chosen `.agents/skills/check-saved-reports/SKILL.md`. After
approval make the skill and its required policy and samples available
to the recipient. Here `reports/policy.md` names the records steward and
lists the original files `reports/current` and `reports/earlier`, the rows
expected in each and which versions the decision covers. Use project paths
and a format the reader supports. Replace `REVIEWED_SHA256` with the full
digest from
`sha256sum .agents/skills/check-saved-reports/SKILL.md` after checking
the contents. Confirm the source loaded in the recipient's session.

~~~json
{"version":1,"skills":{"check-saved-reports":{"path":".agents/skills/check-saved-reports/SKILL.md","sha256":"REVIEWED_SHA256"}},"templates":{},"handlers":{},"codex":false}
~~~

Try `$check-saved-reports Compare both views of the saved costs report`.
Suppose the policy requires rows 2 and 5 in preview and export for both
writers. Have a recipient without the author's settings compare the actual
outputs. An earlier export containing only row 2 must reveal the missing
row. Remove access to just the earlier sample in the trial and expect an
open comparison, even if the current file passes. Restore it and repeat
with both rows. Record the skill version, evidence and decision separately
from setup. Check automatic discovery separately if promised.

### Keep a form available during client edits

Suppose authors must retain a usable guide form through local Codex patches.
The decision must precede the edit, so choose the synchronous `PreToolUse`
event for `^apply_patch$`. Compare active handlers on a valid edit and a
proposal deleting the form. Extend an existing selection when adding a form
is sufficient. Otherwise use the supplied definition for a confirmed gap.

~~~json
{"version":1,"skills":{},"templates":{"guide":"forms/guide.md"},"handlers":{},"codex":true}
~~~

Use `--codex-settings "$inventory"` throughout. With only user and project
settings and no overlaps needing review, the private inventory can be
`{"version":1,"settings":{"user":"/absolute/path/to/hooks.json"},"reviewed":[]}`.
Use the absolute path to the selected Codex home's `hooks.json` even when
absent. List other active files by scope in `settings`. The installer
reads the project file directly. For an overlap have the client owner supply the actual
`source` scope, technical `profile`, exact event group in `definition` and
`role`. Reuse an `equivalent` and retain an `independent` assignment check.
Verify each proposed event, including any separate `Stop` registration.
Leave an unapproved addition pending.

After separate approval of registration and trust, inspect `/hooks` in the
intended fresh client. Match the actual event, command, interpreter and
loaded version. A valid edit to another file should return a neutral
`{}` from `graphvon.ai_docs` and, if otherwise permitted, reach disk.
Deleting `forms/guide.md` must produce an explicit denial from that check
and leave the target unchanged and readable. Compare with a disconnected
trial where the same definition exists. Inspect the actual effect even on
an error. Reconnect and repeat both cases. Handler output alone leaves
the client's behavior unverified.

### Check the staged guide and the message in Git

Suppose the project requires contributors to stage the guide form, keep a
`Recovery` heading in the guide and explain verification in every commit.
The hook owner checks the effective slots, paths and any earlier handlers.
Keep verified equivalents by replacing `null` with an object containing
their exact `sha256`. Extend available rules first. For missing checks in
free default slots use the supplied handlers.

~~~json
{"version":1,"skills":{},"templates":{"guide":"forms/guide.md"},"handlers":{"pre-commit":null,"commit-msg":null},"documents":[{"path":"Guide.md","headings":["Recovery"]}],"message":{"subject_required":true,"required_sections":["Verification"]},"codex":false}
~~~

Create `Guide.md` with `# Recovery` and instructions. Stage that guide,
the form, selected method and applicable notice. With an absolute message
file in `message`, run `git hook run pre-commit` and
`git hook run commit-msg -- "$message"`. Give the message a subject, a
blank line and `Verification: Reopened the earlier report.` on its own
line. Verify a real commit in the trial. Check the resulting tree and
message. Try these changes separately, with valid staged work each time.

1. Remove `forms/guide.md` only from the index. Keep its working copy.
   Expect the template failure at `pre-commit`. Restore the staged form.
2. Stage a guide missing the heading while keeping it in the working copy.
   Expect the heading failure at `pre-commit`. Stage the corrected guide.
3. Omit the verification section from a nonempty message. Expect
   `commit-msg` to reject it. Retry with the complete message.

For each refusal require the selected handler's diagnostic, nonzero status
and unchanged HEAD. Verify retained handlers once when due. Compare with a
disconnected trial and confirm the missing event is visible. A project
requiring only message checks can omit `documents` and use
`"handlers":{"commit-msg":null}` directly. The handler still checks the
staged method and selected forms. Shared installation and automatic obtain
require both supplied handlers. Check other worktrees separately.

### Update, return and retire

For example, if policy 4 adds the previous writer to policy 3, retain the
current-format check. Identify the added sample, the skill and forms that
consume it and the affected advice and tests. Repeat the old request and
verify the additional comparison. A Git heading check cannot establish
compatibility. Keep unchanged checks and decisions on their original basis.

- Before changing a binding, confirm the replacement or accepted end of use
  with every consumer. Preserve both versions, their inputs, ownership,
  notices and recovery records. Pause dependent work. Follow the archive's
  procedure for changing an installed method or switching releases.
- After interruption, let the first operation settle. Compare old, proposed
  and actual files, index, registrations and journal with the owners.
  Preview again with the original inputs. Preserve completed work and local
  edits. Resolve uncertainty before retrying. A return needs its own preview
  and approval. A provider rollback leaves current project decisions in force.
- For withdrawal preview with the original selection. Review each removal
  effect and its owner. With approval and writers paused, set `removal_id`
  from that preview. Use `"$python" -I -B -m graphvon.adopt remove "${inputs[@]}" --plan "$removal_id" --coordinated`
  for an approved full removal in these trials. For a partial removal use
  `--only` for each approved item and preview again between operations.
  Detach consumers before prerequisites. Keep a required pair together and
  shared providers available to remaining users. Confirm any proposed handoff
  before removal. Reused project material stays with the project. Verify
  which skills remain discoverable and which hooks still run or have stopped.
  Recheck the positive, refused and missed cases on every retained route.

Compare the actual project selection with the result. If the selected
Git pair checks only the staged inputs and a subject, it cannot establish
that a Recovery heading or a Verification section is present.
Verify assignment and client checks through their own active routes.

Give the next operator the supported inputs, steps, refusal and recovery,
result and limits. Have a fresh reader follow the delivered instructions.
Keep diagnostic logs and local settings with their operators. For a changed
promise use the project's documentation procedure to reconcile the affected
reader materials, including rendered pages, package contents and notices.
If a delivered instruction fails, give the publication owner the failing
example, affected versions and a corrected or withdrawn route to verify.

## Choose release stages by risk

Start with the original request and the owner's current decisions.
Identify the promised outcome, all intended recipients, supported
starting states, required procedures and acceptance checks. Trace each
obligation to its source and scope independently of the release plan.
For an authorized exception, record the decision, who granted it,
its scope and any limits. Keep the other commitments in force.

Distinguish the operator's choices from project requirements. For
example, if a designated controller must perform a migration, verify
its action and the result for each required recipient. A manual change
could leave the same final state. An operator may defer a permitted
restart to observe a running session. That choice applies to the check
and leaves the project's restart policy unchanged.

Ask who could be affected by a failure, when it would become visible
and how to restore service and data. Compare the consequences of a
faulty release with the cost of waiting.

Use the project's own release procedure. In its decision record, give
each proposed stage an owner, audience and input to examine. Name the
open question, the earliest observation that would change the decision,
the conditions for proceeding or stopping and who can restore the
previous state. Reuse an adequate local check. When combining or omitting
optional stages, show where each obligation will still be checked.
A direct stable release can meet these conditions without a separate
preview or release candidate. Stages can run privately. Choosing a route
grants no permission to publish.

### Try the choice on three changes

To evaluate this guidance, an independent maintainer can choose a route
for each example in a new project and in an established workflow.
Compare their reasons with the project's actual risks and commitments.
For an actual release, choose the checks that apply to that change.
Local names and the number of stages can differ.

- **A corrected help link.** Direct delivery can suffice when only the
  destination changes and the link is easy to restore. Follow it from the
  reader's entry point before and after delivery. A working link to the
  wrong edition fails.
- **An urgent repair.** Reproduce the blocked operation. Verify the fix
  and confirm a disallowed action still stops before any change. Consider
  offering the repair to the affected group first. Stop expansion if a
  required check disappears. Verify the previous controls on return.
  Urgency changes the cost of delay. Review and permissions still apply.
- **A change to shared data.** A new writer can appear healthy while an
  older reader loses information. Before the first live write, verify
  that the agreed stop and recovery procedure covers the affected data
  and readers. Reuse applicable evidence. Test any remaining gaps on
  recoverable data. Here is one possible route.

| Stage | Question and evidence | Decision |
| --- | --- | --- |
| Alpha | Can both readers use a saved report? On recoverable data, expose a case where a save succeeds but the earlier reader loses the currency. | Stop the affected change. Correct it and repeat both the failed case and a valid neighbor. |
| Beta | Can independent recipients use the agreed feature set? A new team and an existing team try the reporting task. Record their feedback and the response to each gap. | Keep a failed upgrade open even if first use succeeds. Recheck the affected cases after a correction. |
| Release candidate (RC) | Which exact build can be offered? Identify the revision, files, digests and configuration. Verify the agreed behavior, stop conditions and recovery with both readers. | Present that combination and its limits to the release owner. Reassess changed inputs before proceeding. |
| Limited rollout | How does an approved release behave in actual use? Agree the group, comparison, observation period and stop signal. Check the recipient and a neighboring consumer. | On missing currency, stop affected writes, account for intervening edits, restore the agreed state and verify both readers. Expand only on sufficient evidence. |

One shared writer can affect people outside the pilot. If the owner
cannot bound the effect, keep the trial on recoverable data. A successful
pilot leaves the rest of the promised rollout open. Compare the actual
coverage with the original scope and authorized changes. Account for
recipients omitted from both the plan and the report.

### Recheck what changed

A new external help destination reopens navigation and reader checks.
A changed reader can also affect compatibility, export and recovery.
Follow the actual dependencies. Preserve still-applicable evidence and
continue independent checks. If the route included an RC, compare the
final files with that candidate. Otherwise, compare the final files with
the reviewed inputs for the chosen route. Recheck affected claims against
the actual delivery. Verify publication and receipt separately.

### Decide whether a stage helped

Before measuring a stage, identify the service, deployment event, data
source, time zone and comparable periods. For example, count a
deployment once when the change becomes active in production, even if
several systems report it. Publishing a package alone cannot establish
when a customer deployed it. Use applicable DORA measures per service.

| Measure | Compare |
| --- | --- |
| Deployment frequency | Production deployments per unit of time. |
| Change lead time | Time from a change's commit to its deployment in production. |
| Change fail rate | Deployments requiring immediate intervention divided by all deployments in the period. |
| Failed deployment recovery time | Time from a failed deployment to verified recovery. Keep unresolved cases visible. |
| Deployment rework rate | Unplanned deployments caused by production incidents divided by all deployments in the period. |

Show counts and denominators. Use the same summary for durations.
Without deployments the two rates are undefined. Without an observed
failure there is no recovery duration. Mark missing observations unknown.
Track time to recipient acceptance, staff effort, CI use, repeated work,
missed defects and false holds separately.

The owner can keep, change or remove the stage. For example,
keep the early compatibility trial if it exposed the currency loss.
If two stages repeated that check under identical conditions, try using
one observation for both decisions. Record the reason and when to undo
the change. Compare costs and coverage against the previous route on a
separate change of similar risk and scope. Restore the earlier check if
coverage suffers.

Before the next actual release, confirm which route the maintainer chose
and why. Record the later measurement separately if its observation period
is still open. A rehearsal alone cannot establish ongoing use.

## Finish each Issue and account for branches

The coordinator follows the whole request through delivery. For a local
task use the same review in its existing record and skip tracker steps that
do not apply. For a combined change keep a result for **each** affected
Issue, even one already closed or delivered across several changes.

1. Recover the original outcome and intended recipient independently of the
   submitted plan and results. Recover the request, current criteria, early
   plan, decisions and remaining work. Check the actual changes and closure
   routes for additional Issues.
   List every criterion and applicable project check before looking at which
   checks passed. Carry forward the branches and worktrees used for the task.
2. Before merge reread the requirements and the requester's latest choices.
   Only an explicit request for personal acceptance adds that step for the
   specified outcome. Silence, a role or a contributor's plan creates no
   such wait. Reassess changed criteria and choices even at the same commit.
   Check the intended tracker effect against links, messages and merge
   settings. Resolve any route that could close an Issue too early.
3. After integration identify what actually landed. The coordinator personally
   checks every criterion against the resulting revision, including work by
   others. Compare observations, conditions and limits with the expected
   behavior. Explain deviations, fix feasible gaps within authority and rerun
   affected checks. Record a technical conclusion for each Issue even during
   personal review. Keep any pending or negative decision local to its Issue.
4. Record the authorized decision and confirm the actual tracker state for
   each Issue. Complete accepted Issues when authorized. Keep partial ones
   open. If one closed early, reopen it when permitted or send the maintainer
   the mismatch and remaining criterion. Missing access holds only the
   affected action. Continue independent checks and decisions.
5. Separately inspect each local and remote branch, its tip, remaining work,
   users and worktrees. Confirm release only after authorized action and
   readback. Preserve occupied or uncertain resources. For every unresolved
   item record the reason, responsible role, next action and retry condition.
   Personal review alone says nothing about whether a branch is in use.

Before reporting completion and whenever work resumes, repeat this comparison
with fresh facts, even if no event arrived. Read back uncertain effects before
retrying. Keep earlier evidence on its original basis. Report partial results
and act on outstanding work until every obligation is resolved.

### Required completion before delivery

Graphvon 0.6.0, 0.6.1 and 0.6.2a1 supply
`graphvon-evidence require-completion` and the equivalent
`completion_decision` API. Use the matching installed version. Existing
`check`, `completion` and `reconcile` commands remain available, but a legacy
report's success does not satisfy this required check. The calling integration
must be verified separately from the command.

Required completion needs a version 2 submission and an independently
selected inventory containing `delivery`, alongside the existing `revision`,
`issues` and `branches`. Preserve the original outcome and recipient; do not
derive this inventory from the submitted plan or observations. The method
TOML schema remains version 1.

| Delivery input | What the project must establish |
| --- | --- |
| `outcome`, `recipient`, `scope_revision`, `project_root` | The original result, its intended recipient, current scope and absolute receiving checkout. |
| `sources` | Independent current requirement files, each identified by absolute `path` and exact `sha256`. |
| `policy` | A separate current file identifying active or withdrawn authority, the scope revision, coordinator, authors and whether bounded continuation is authorized. |
| `acceptance` | A separate coordinator record accepting each criterion on the exact completion subject. Personal review does not replace it. |
| `residuals` | Remaining whole-delivery obligations and their current bases, including any receipt still required. |

The policy and acceptance references also carry absolute `path` and `sha256`.
The version 2 observations include `delivery` results for the revision, scope,
outcome, recipient and residuals. The matching installed
`graphvon.evidence_contracts` provider defines `completion_delivery`,
`completion_policy` and `completion_subject`. Computing a subject or digest
does not create acceptance or authority. The project must establish the
records' ownership, completeness and the coordinator's actual independence.

Before actual delivery, the caller supplies a separately established current
version 2 inventory and its approved digest, then requires a successful check:

```bash
GRAPHVON_COMPLETION_INVENTORY="$inventory" \
GRAPHVON_COMPLETION_INVENTORY_SHA256="$inventory_sha256" \
  "$python" -I -B -m graphvon.evidence_check require-completion \
  --input "$completion_input"
```

Use absolute private file paths and the interpreter of the matching
Graphvon installation. For the Alpha, use the 0.6.2a1 interpreter.
The Python interface is
`completion_decision(submission, inventory, inventory_sha256, *, cwd=None)`;
it rereads and reconciles the files, including the selected requirement,
policy and acceptance sources, and returns `decision: "allow" | "hold"`,
a status and the report. CLI exit 0 means required completion passed; nonzero
holds the dependent action. Passing grants no action authority. The calling
integration must run it before the effect and honor the hold; the command
alone cannot prove that connection or the truth of submitted observations.
It performs no live tracker query, grants no lock and does not authenticate
acceptance. Missing, changed or withdrawn inputs require reconciliation and
a fresh run; a prior report cannot replace it.

In Graphvon 0.6.0, 0.6.1 and 0.6.2a1,
`python -I -B -m graphvon.evidence_check stop` uses
`GRAPHVON_COMPLETION_INPUT` with the same inventory path and SHA settings.
Stop can request continuation, but the first message is already visible to
the transport when it reports `blocked`. A later corrective message does not
retract it. Run `graphvon-evidence require-completion` before final
delivery and verify that the actual caller honors a hold. Check Stop
behavior separately.

An operator can limit Stop to one delivery turn. Set
`GRAPHVON_COMPLETION_TARGET` to the absolute path of an independent
private JSON file for the selected session and turn. Use the actual native
identifiers. For example, the shape is
`{"version":1,"session_id":"session-a","turn_id":"delivery-9"}`.
The host selects and protects this record separately from the submitted
message. Keep the record stable during the check. The other completion
settings remain required.

For a different valid turn, including a question or progress update,
the adapter returns no continuation request. Missing, ambiguous or changed
target data holds the selected check. Without a target, the existing
configuration still applies to each Stop. A host that cannot report the
turn must not claim turn-level selection. Always check required delivery
before its effect. A quiet Stop supplies no evidence of acceptance.

Require the coordinator's technical conclusion for every criterion, including
already closed Issues. Explicit personal acceptance remains separate. Keep
partial progress usable without declaring the whole outcome complete. Verify
that omitted obligations, the wrong recipient, unaccepted work and occupied
branches each prevent the relevant completion. Repeat these checks through
transitions using current requirements and authority, not a stale report.

### Run the read-only assessment

This is an optional report, not the required delivery control above. With the
matching package installed, run `graphvon-evidence completion` to compare
recorded scope and observations. By default it compares the two parts of a submission.
A project can [select a separate inventory for every run](#use-the-project-inventory-on-every-completion-run).
The command never queries a service or Git, performs the checks, grants
acceptance, changes a tracker or removes resources. The existing
`graphvon-evidence check` continues to report committed-change evidence.

Save this example as `completion.json` in a private working directory.
Here one revision covers two Issues. The requester chose personal review
only for preview. The maintainer accepted both results and verified closure.

```json
{
  "version": 1,
  "expected": {
    "revision": "B",
    "issues": {
      "preview": {"criteria": {"currency": "preview-v2"}, "personal": "request-3", "tracker": "p9", "target": "closed"},
      "export": {"criteria": {"header": "header-v1", "older": "compat-v2"}, "personal": null, "tracker": "e7", "target": "closed"}
    },
    "branches": {"reports": "tip-4"}
  },
  "observed": {
    "issues": {
      "preview": {
        "revision": "B",
        "checks": {
          "currency": {"basis": "preview-v2", "result": "pass", "observation": "Both samples show EUR in preview"}
        },
        "technical": "pass",
        "personal": {"basis": "request-3", "result": "accepted", "observation": "Requester accepted both previews on B"},
        "tracker": {"basis": "p9", "result": "closed", "observation": "Preview closed as completed after acceptance"}
      },
      "export": {
        "revision": "B",
        "checks": {
          "older": {"basis": "compat-v2", "result": "pass", "observation": "Previous client opened the export with EUR intact"},
          "header": {"basis": "header-v1", "result": "pass", "observation": "Empty export retained the currency heading"}
        },
        "technical": "pass",
        "tracker": {"basis": "e7", "result": "closed", "observation": "Export closed as completed after acceptance"}
      }
    },
    "branches": {
      "reports": {"basis": "tip-4", "result": "released", "observation": "Confirmed topic branch absent after authorized removal"}
    }
  }
}
```

For the first exercise, run this command in that directory with both
project inventory settings unset.

```bash
graphvon-evidence completion --input "$PWD/completion.json"
```

Expect `complete` and exit 0. **Negative case.** Delete only the line starting
with `"older":` inside `observed.issues.export.checks`, including its trailing
comma. Run the command again. Both Issues still appear closed. Expect exit 1,
`incomplete`, a `missing` older-client check, `unsupported` technical pass and
`premature_closure` for export. Preview and the released branch stay complete.
Restore the line to repeat the positive case.

### Prepare real inputs and act on the report

- Build `expected` independently of the observations. Use the exact integrated
  `revision` and distinct keys for each Issue, its criteria and each resource.
  Include at least one Issue and one criterion per Issue. Use `branches: {}`
  only after accounting for all resources. Keep expected entries after release
  so an interrupted readback remains detectable.
- A `basis` identifies the specific input behind an observation. Use current
  criterion versions that cover the conditions and required checks, the
  explicit personal request and its scope (`null` when none), the tracker
  event to verify and the branch identity and tip to reconcile. Change the
  appropriate identity when its source changes. Use `target: "open"` while
  work or acceptance remains. Set `target` to `closed` only for authorized
  completion. Leave uncertain actions outstanding.
- Supply `observed` from actual results. Each Issue's `revision` applies to
  all its entries. For every check, tracker read, requested personal decision
  and branch give the original `basis`, `result` and a nonempty `observation`
  with evidence or its location and limits. Record any personal handoff under
  `personal` so an unrequested wait is visible. Omit it when none occurred.
  Keep the coordinator's separate `technical` conclusion for the whole Issue.

| Entry | Allowed values |
| --- | --- |
| Check result | `pass`, `fail`, `unsupported`, `unknown` |
| Technical conclusion | `pass`, `partial`, `fail`, `unknown` |
| Personal decision | `accepted`, `pending`, `declined` |
| Tracker readback | `closed`, `open`, `unknown` |
| Branch result | `released`, `retained`, `unknown` |

For an outstanding Issue or branch add a `hold` to that observed entry.
For example, for a `retained` branch add
`"hold": {"reason":"Worktree occupied","owner":"Maintainer","next":"Recheck the tip and users","retry":"Other task ends"}`.
An explained hold reports `held` and keeps exit 1. A missing or invalid hold
needs a usable handoff. Remove the hold only after resolving it and recording
the new observation.

Investigate missing, invalid or unexpected entries against the originals.
For `stale` results check the changed basis and repeat the affected assessment.
For `unrequested` personal review return to the actual decision and continue
the coordinator's work. Verify mismatched closure with the tracker owner.
Rerun after corrections. Exit 2 indicates invalid input such as a duplicate
key or malformed scope. A complete comparison cannot establish the truth of
observations, authority or an obligation omitted from both inventories.

### Reconcile a handoff against the project's inventory

To catch work missing from both `expected` and `observed`, the receiving
project establishes the current scope independently of the handoff.
Recover every page of obligations, including new Issues, which checks belong
to each Issue, explicit personal choices, tracker actions and resources.
Refresh the affected entries even when the integrated revision stays the same.

For an explicit comparison with `graphvon-evidence reconcile`, supply each
option exactly once. Keep the files and report private. The report can
contain Issue and resource keys and the details of outstanding holds.

| Option | Required input |
| --- | --- |
| `--input` | The complete version 1 submission with `version`, `expected` and `observed` as above. |
| `--inventory` | A separate UTF-8 JSON file containing just the project's `expected` object with `revision`, `issues` and `branches`. Use the same fields and keys described above. |
| `--inventory-sha256` | The 64 hexadecimal digits of the SHA-256 of the exact inventory file bytes, including whitespace and line endings. Obtain this value from a separately approved source. |

Use distinct regular files with absolute, canonical paths and no symbolic or
hard links. Keep both files stable until the command finishes. It rereads
them and checks file identity and metadata. These checks provide no lock.
The digest confirms which bytes were read. Computing it from the handoff
or accepting a replacement digest alongside an unverified file would defeat
the independent check. The project must verify the source, its authority,
freshness and completeness, and the truth of the observations. An old file
and its matching old digest can still agree.

**Positive example.** Restore the original `completion.json` above. For this
exercise the project has selected the following inventory. Save it separately
as `inventory.json` with the spacing shown, LF line endings and one final LF.

```json
{
  "revision": "B",
  "issues": {
    "preview": {"criteria": {"currency": "preview-v2"}, "personal": "request-3", "tracker": "p9", "target": "closed"},
    "export": {"criteria": {"header": "header-v1", "older": "compat-v2"}, "personal": null, "tracker": "e7", "target": "closed"}
  },
  "branches": {"reports": "tip-4"}
}
```

Use the sample's approved digest in the same private directory.

```bash
graphvon-evidence reconcile --input "$PWD/completion.json" \
  --inventory "$PWD/inventory.json" \
  --inventory-sha256 4083c7c2d40b21fcb4341e1614bfb47cd5c08997e64da8dbd8eafc071283ab9c
```

Expect exit 0, `complete` and an empty `scope_differences` list. Compare
`submission_sha256` and `inventory_sha256` with the two lines from
`sha256sum completion.json inventory.json`. Both identify the exact bytes
checked, including whitespace and line endings, even on an incomplete report.
Each difference names the path within `expected`
as an array of exact keys. Its status describes the submission relative to
the project inventory as `missing`, `extra` or `changed`. An absent Issue
gets one entry for the whole Issue. The usual `issues` and `branches` results
assess the observations against the project inventory. Even if every
observation passes, a difference in the submitted scope keeps exit 1.

### Use the project inventory on every completion run

The reports project uses `completion` to produce its handoff report. Its
maintainer supplies the inventory path and separately approved digest in
that step's environment. Try the same sample for one invocation.

```bash
GRAPHVON_COMPLETION_INVENTORY="$PWD/inventory.json" \
GRAPHVON_COMPLETION_INVENTORY_SHA256=4083c7c2d40b21fcb4341e1614bfb47cd5c08997e64da8dbd8eafc071283ab9c \
  graphvon-evidence completion --input "$PWD/completion.json"
```

Expect the same complete report and both digests without a separate
`reconcile` step. Each configured run reads both files afresh. Try these
controls with the inventory and approved digest unchanged.

1. In `completion.json` remove `, "older": "compat-v2"` from the export
   criteria and delete the `"older":` line from its observed checks. Run
   configured `completion` alone. Expect exit 1, `incomplete`, a `missing`
   difference at `["issues", "export", "criteria", "older"]` and an
   unsupported technical pass for export. Preview and the branch stay complete.
2. Simulate losing the page containing preview. Remove `preview` from both
   Issue maps and set both `branches` maps to `{}`. Stop before invoking the
   command. The previous report's submission digest no longer matches
   `sha256sum completion.json`. A skipped run produces no fresh evidence.
3. On resumption run configured `completion` again. Expect exit 1 and three
   missing entries for the preview Issue, the older-client criterion and
   the reports branch. The explicit comparison above gives the same result.
   With **both settings absent**, the first exercise's plain command still
   reports `complete` for the reduced scope and supplies neither digest.
4. Restore the original submission and rerun configured `completion`. Expect
   the original pair and exit 0. Change only `EUR intact` to `€ intact` in
   the older-client observation and repeat. Both checks still pass. Only
   `submission_sha256` changes. Restore the original bytes and rerun to
   confirm the original pair.

Either setting requires the pair. A missing partner, blank value, invalid
file or stale digest causes exit 2 without fallback. Explicit `reconcile`
still requires both inventory options and they must agree with any project
selection. Restore valid inputs and retry. The project must verify that its
actual delivery step ran and produced a fresh report with both expected
digests. Graphvon cannot trigger an external caller or detect a skipped run.

## Check priorities and learn from a missed case

When a project selects coordination, record who runs it and which decisions
depend on it. Require a fresh run at each selected point. At intake compare
the owner's ordered goals with the plan before assigning work. Repeat on
reassignment, review, a changed rule or observation, resumption and before
claiming readiness. Use the result for the decision at hand. An incomplete
goal needs work and can have eligible next steps. Keep a readiness claim
pending until the relevant observations and independent review are complete.
Verify that the actual caller catches an omitted run and honors a hold before
the effect. Otherwise describe the check as advisory. The command runs once
on supplied data and leaves files, assignments and permissions unchanged.
Keep the separate completion and acceptance checks above.

### Try one priority and an independent check

Save the owner's order as `order.json` in a private working directory.
The analyst needs the earlier file checked even if the plan drops that step.

```json
{"version":1,"revision":"r1","guards":[],"goals":[
  {"id":"currency","project":"reports","subject":"reader-B","recipient":"analyst",
   "owner":"lead","required":["open"],"accept":"verify","deadline":20}
]}
```

Save the planner's snapshot as `state.json` alongside it. Use nonnegative
integer seconds on the same project clock for snapshot and event `at`,
worker availability (`free`) and each non-null `deadline`. Duration bounds
in `seconds` are positive integers, shortest first. Include a nonnegative
integer `handoff` on each action. It occupies the worker and write targets.

```json
{"version":1,"revision":"r1","at":10,"events":[],"lessons":[],
 "workers":[{"id":"ada","skills":["read"],"free":0},
            {"id":"ben","skills":["inspect"],"free":0}],
 "actions":[
  {"id":"open","after":[],"skill":"read","writes":[],"seconds":[2,4],
   "handoff":1,"review":[],"permission":"granted","source":"card-3",
   "next":"Open the earlier file and compare EUR in both views."},
  {"id":"verify","after":["open"],"skill":"inspect","writes":[],"seconds":[1,2],
   "handoff":0,"review":["open"],"permission":"granted","source":"review-2",
   "next":"Check both views against the original file."}
 ]}
```

Run both commands from that directory with the matching package installed.

```bash
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json" --basis
graphvon-evidence coordinate --order "$PWD/order.json" --state "$PWD/state.json"
```

The first prints an object of the form `{"basis":"…"}`. Record its string
value before work. It identifies the order, action definitions and applicable
accepted rules. Check current permissions separately, including `held` and
`unknown`, before starting or continuing work. A later hold preserves prior
results on the same basis. If the governing rule changes, update the source
and revision. The second reports `incomplete` (exit 1). Expect Ada to start at
10 and Ben at 13 in the short case, with `schedule.eta.currency` of
`[14,17]`. In a trial copy remove the whole `open` action, leaving the order
intact. Rerun the second command. Look for `missing_action` in `signals` and
its investigation in `learning.proposals` before anyone attempts review.
Restore the action. Invalid input such as a cycle needs repair (exit 2).

To exercise the successful path, set `at` to 14 and replace the empty
`events` array with these illustrative observations. Replace both `VALUE`
strings with the original basis value for the intact example.

```json
[
 {"id":"e1","action":"open","at":13,"actor":"ada","kind":"done","source":"run-1",
  "revision":"r1","project":"reports","subject":"reader-B","recipient":"analyst",
  "basis":"VALUE","reason":"Preview and export show EUR."},
 {"id":"e2","action":"verify","at":14,"actor":"ben","kind":"done","source":"check-1",
  "revision":"r1","project":"reports","subject":"reader-B","recipient":"analyst",
  "basis":"VALUE","reason":"Both match the original subtitle."}
]
```

Rerun the second command. Expect `complete` (exit 0) for this snapshot.
Changing the second recipient leaves the goal incomplete. For real events
use the actual actor, source, time, observation and original basis. Record
`start` for active work and `done` for verified results. Investigate
`refused`, `failed` or `uncertain` before a `reset` and fresh attempts.
Recheck downstream results after a reset. A recorded start reserves the
original worker and write targets even after a reset or a result. Version 1
has no release event. Preserve the original records for reconciliation
under version 2 below. Events after the snapshot time are ignored. Every
event still needs a valid timestamp. Verify sources, independence and
authority outside the report.

### Decide what can move

List goals in the owner's priority order, with absolute deadlines or `null`.
Use distinct identifiers within each list and normalized, trimmed text.
For each acceptance action include all required actions in `review` and
make them predecessors through `after`. Share an action only across matching
projects, subjects, recipients and owners. Check reservations and holds
before using any assignment. Keep independent work moving while a blocked
goal awaits its owner. Take conflicts to the owner before changing priorities.

For each goal in order, the planner compares long then short acceptance
times before considering the next goal. Compare `current` (the earlier
greedy policy), `serial` and `proposed` under `schedule.comparisons`. Reject
plans with a nonempty `lost_reviews` list. In the initial example, 3–6
seconds of work plus one second of handoff give 4–7 worker seconds.
A missing estimate leaves timing unknown. Check `schedule.search` for
limits and incomplete comparisons. A better assignment may still exist.

Read `schedule.available` as alternatives and `eligible` as proposed starts
now. Check `deferred`, `idle` and `blockers` for reasons, including preserving
the last independent reviewer. Confirm releases in `conditional` and replan
before relying on a forecast.

- `schedule.missed` flags a long-case delay. A forecast alone supplies no
  observation of failure.
- `schedule.infeasible` means even the lower bound exceeds the deadline
  under the declared assumptions.
- `deadline_missed` records a goal still awaiting acceptance in the first
  second after its deadline. In a separate example run, move both the
  snapshot and the successful review to 21. With the deadline at 20, expect
  a signal at 21 even though the goal is complete.
- `overdue` records an action exceeding its upper duration plus handoff.
  For `open` started at 10, the first second over budget is 16. Later
  completion leaves the timing observation intact.

### Exchange and withdraw a decision

Trace a proposal to the earliest supplied observation. Compare similar
failures under other action names. Test competing explanations. For example,
check whether the earlier file was omitted from planning or unavailable
during the run. Try the failing example and a working control. Compare the
cost and delay of an earlier check with the rework it could prevent.

If the lead adopts a fixture check, use revision `r2` for both inputs.
Start with empty events. Add `fixture` alongside `open` in the goal's
`required` list and in the reviewer's `after` and `review` lists. Add a
`fixture` action like `open` with no predecessors and a `next` instruction
to check that the earlier file is available.

The owner supplies the following array as `order.guards`. Independently
confirm that `state.lessons` includes the exact same full decision. For
this example both arrays have one entry.

```json
[
  {"id":"keep-sample","code":"missing_action","action":"open","revision":"r2",
   "source":"decision-4","owner":"lead","decision":"accepted","guard":"fixture"}
]
```

Confirm that `fixture` precedes `open` and `learning.applied` contains
`keep-sample`. In a trial snapshot swap `action` and `guard` only in
`state.lessons`. The unchanged owner order must cause refusal (exit 2)
even with the same decision ID. Restore the approved direction.

Include exactly the applicable accepted decisions in `order.guards`, or
`[]` when there are none. Keep `proposed` and `rejected` entries in
`state.lessons` only. For withdrawal record the owner's reason and
`retired` decision on a fresh revision, omit the decision from that order's
`guards` and reassess the fixture obligation separately.
Renew observations on the new basis and replay both examples. Preserve the
earlier decision and its evidence for comparison.

Give each affected planner and reviewer the authorized decision, scope,
revision, expected effect and retry condition. Confirm their readback and
ask what happened on the next case. Check the audience of every field,
including identifiers, links and quoted reasons, before sharing. Keep
restricted evidence with its custodian. Share only permitted conclusions
and limits and verify the receiving project's own decision before reuse.

## Investigate a significant outcome before recording feedback

Start when an observation could change the next decision. A user might lose
data after an apparently successful check. A refusal might protect a real
constraint or hold up legitimate work. A useful practice may have caught
a mistake early enough to avoid repeating a costly operation. A project
can act on any of these cases with feedback collection off.

1. **Recover the promise.** Read the original request, the intended recipient,
   approved changes, constraints and required checks. Record which decision
   was at stake. If the plan only covered new reports, look for the promise
   about previous files in the request.
2. **Investigate the consequence.** The coordinator can follow the case or
   ask another contributor or agent to investigate. Give the investigator
   the original question and authorized evidence. Ask for the actual result
   at the recipient, the earliest point where it diverged and a plausible
   alternative explanation. Identify what remains unknown. An independent
   view is particularly useful when the coordinator wrote the plan.
3. **Check the finding.** The coordinator compares the result with the
   original obligation and the actual check's scope. Verify the case,
   version, observation and any event link. Preserve the check's recorded
   decision. Judge the benefit or harm separately. A controlled rehearsal
   should be identified as such. It cannot establish how often a user
   encounters a problem.
4. **Record a useful finding once.** If the project permits local feedback,
   confirm collection in the intended checkout. Choose one note for that
   finding, even when several people contributed. Include the expectation,
   what happened, why it mattered and what to check next. Leave the event
   link out when no matching event is confirmed. With no consent, keep
   working through the project's existing authorized process. There is no
   quota for notes, agents or checks.

For example, the analyst asked for currency in both views. A Git check
accepted the change. The reviewer saw EUR on screen and a blank currency
in the earlier file's export. The coordinator checks the original report,
the delivered build and the exported result. A valid new report narrows
the investigation. If the omission is confirmed, one local note can ask
the maintainer to compare both formats on the next change. The success
of a commit check still describes that check alone.

Compare the next case with the original, including a valid neighbor.
The practice owner can keep, revise or withdraw the practice. Verify
that decision at the next affected action and account for missed cases
and false holds. A note supplies no authority to change policy, share
a report or approve delivery. For the optional commands see **Optional
project feedback** in the matching archive guide.

### Compare independent evidence and the local report

Suppose a reviewer can independently confirm two eligible calls in each
of two controlled exercises. One report contains both matching events.
The other contains one. Record **2 of 2** and **1 of 2** separately.
The second exercise has one missing observation. This says nothing about
the missing call's outcome or the rate of loss in ordinary work. Check
the source, time window, selection and permission at each invocation.
Without an independent list the denominator remains unknown.

Assign a separate check of the actual consequence. Inspect the resulting
file, message or decision in the receiving application. A local event
and a person's account can disagree without either being false. Confirm
which part each one describes. Treat a general suggestion separately from
a judgment about a specific event.

## Run and resume direct assignments in a local client

A running application can call `graphvon.dispatch` when work becomes
available or the session resumes. **After full exit, pause until the
client is restored.** Graphvon starts no background worker. Earlier
sends may still arrive.

**The examples in this section use Graphvon 0.6.2a1 (Alpha).** Graphvon
0.6.0 and stable 0.6.1 use the earlier interface with four read-only
methods. Use the guide that matches your installed version. The Alpha
adds three practice readers. Installing the package alone does not
connect those readers to your application.

### Identify the work

For a fresh rehearsal use the original `order.json` and `state.json` above,
before events or rule changes. The session and decisions are illustrative.

~~~python
import json
from pathlib import Path
from graphvon.claims import Claim, ClaimStore
from graphvon.delivery import basis
from graphvon.dispatch import (Appointment, PracticeRequirement, PracticeReview,
                               PracticeUse, Receipt, Recovery, advance, binding, observe,
                               practice_subject)

order = json.loads(Path("order.json").read_text(encoding="utf-8"))
state = json.loads(Path("state.json").read_text(encoding="utf-8"))
assert state["events"] == []
order["version"] = state["version"] = 2
state["history"] = dict(source="project-log", through=0, gaps=[], legacy=[])
event_basis = basis(order, state)["open"]
claim = Claim("open-1", "reports", "open", "ada", (), "analyst",
              **binding(order, state, "open", "session-a"))
assignment = Appointment(claim, "session-a", "running", "direct",
                         "lead-decision-4", "check-7", permitted=True, stopped=False)
~~~

Version 1 uses one basis for the order, action definitions and approved rules.
Version 2 binds each action to its revision, scope, source, skill, writes,
reviews, requirements, guards and prerequisites. Reordering goals alone
preserves that evidence. Use `event_basis` on Ada's events. For the claim,
`binding` identifies the effect including completed input attempts and binds
it to the original scope and session. Changing sessions alone cannot justify
a resend.

Verify the log source and last visible sequence (`through`) independently.
Number version 2 events from 1 in time order. Record gaps with `action`,
`source`, `actor` and `writes`, using `null` for an unknown actor or write set.
Keep original version 1 pairs as `dict(order=old_order, state=old_state)`
in `history.legacy` with unchanged bases. Use each legacy start's event ID
as its attempt for reconciliation. Legacy evidence alone cannot establish
direct delivery.

### Connect the host

For first use call `ClaimStore.initialize(path)` with a new absolute physical
path in a dedicated 0700 directory on local POSIX storage with reliable
SQLite locking and sync. Retain the returned store's `source` separately.
All cooperating senders must use that same 0600 database and consistent
worker and target identities across projects. Reconcile missing history
with the original participants before replacing anything.

For 0.6.2a1, supply seven read-only methods on `client` and a separate
`submit` callback. A host written for the earlier interface can still
reconcile an actual recipient effect. New direct submissions stay on hold
until the required readers are available. Acceptance also requires the
records from the original sender and recipient.
Retain the original events, claims and receipts. Never replay a known effect
to produce a review.

- `order()` reads the owner's current order. `state()` reads current
  permissions, workers, actions and complete history. Recover every required
  service and recipient from the governing sources before building the plan.
  Check for omissions again at delivery. If the source itself omits a service,
  comparing the plan to that same source cannot reveal it.
- `appointment(project, action)` returns the actual `Appointment` or `None`.
  Verify worker, session, authority, controls and stop state independently.
  Only `direct` submissions in `running` or `recovered` sessions qualify.
  Queued assignments and `unloaded` or `closed` sessions stay on hold.
- `practice_requirement(project, action)` reads a `PracticeRequirement`
  from the owner's current service inventory. It supplies the project, action,
  service, method scope, operation, required review key, applicability
  revision and independent expected method. Confirm this mapping separately
  from the submitted assessment. Include the event, risk, recipient and
  input boundaries that determine when the review must be renewed.
- `practice(project, action, subject)` reads a current
  `PracticeReview(subject, method, facts, assessments)`. Use
  `practice_subject(rule)` for the required review's subject. Reuse an
  authorized assessment while the applicability and its inputs still match.
  A fresh read does not require a new investigation. If applicability changes,
  update the owner's revision and reassess the affected practice. A decision
  to retain it should identify the comparison and when to revisit it.
  Neither the operator's evidence nor its proposed change can authorize
  an exception. Check the assessor's independence from the worker and observer.
- `practice_use(claim)` reads a `PracticeUse` joining the original sender
  and recipient records. Provide this method before reserving work.
  Graphvon reads the records only after an effect is confirmed.
  Return `None` for missing evidence. Keep the exact `claim`, `session`,
  native start `source` and `sent_decision` from the sender. Match these
  to the recipient's `submission`, `effect_at`, `effect_decision` and
  `evidence`. Preserve `release_evidence`, the original reference used to
  release the reservation, even when a new observation has a different
  reference. Never fill historical fields from a later review. A newer
  positive result cannot prove a past one.
- `recipient(claim)` returns the original destination's `Receipt` or `None`.
  Before sending confirm `absent` at `state["at"]`, with no effect,
  submission or acceptance. Confirm `writer_stopped=True` and
  `no_delayed_delivery=True` for earlier work.
  The current sender must own the send (`sender_stopped=False`).
- `submit(assignment)` performs one fixed, authorized operation. Serialize
  changes to the review, controls, stops and permissions with the effect.
  The host leaves `practice_decision` unset when offering the appointment.
  Dispatch includes it on the submitted copy. Confirm the current decision
  before acting. Retain that attempt's decision with the native send and
  independently record the decision observed at the actual destination.
  Preserve the native identifiers. A reservation grants no authority.

With this host and the pinned `path` and `source`, inspect first. Call
`advance` only when authorized to reconcile and submit.

~~~python
store = ClaimStore(path, source)
before = observe(client, store)
after = advance(client, store, submit)
~~~

`observe` reports `ready` without claiming, releasing or sending. Expect
`open` for Ada only with a current review. A pass of `advance` can reconcile
claims even with nothing ready. It tries each original action at most once.
It reserves before sending, rechecks the appointment and service decision,
and rereads after each attempt. New actions and those with a changed basis
wait for another pass. Read `holds` for owner, reason and retry condition.

Rehearse a missing review, withdrawal after reservation and a valid
independent operation. Check that the recipient observes no withheld effect.
Do not delay other operations with independent inputs and available resources.
Reconcile a reservation against the original destination before retrying.
A missing or mismatched historical record leaves acceptance pending even
if delivery is confirmed. The dispatch report's `goals` reflects this
distinction. The embedded `analysis` describes supplied events and scheduling.

The host must establish who controls the records and whether the decision
was actually applied. A digest or different actor labels cannot establish
independence. Confirm these properties separately on every other route.

### Check the effect and recover

For Ada, record `start`, `done` and `release` at 10, 13 and 13. Use the
version 1 event fields with distinct IDs, the action basis, `attempt="open-1"`
and `sequence` 1, 2 and 3. Start adds `writes=[]` and uses submission ID
`send-1` as its source. Release adds `outcome` (`done` here, otherwise
`stopped`) and evidence strings `writer_stopped` and `delivery_drained`.
The database release separately requires a confirmed outcome, permission,
stopped sender and writer, and no delayed delivery. For example, the host
could observe the following at the destination.

~~~python
receipt = Receipt(claim, "session-a", "inspection-8", "present",
                  observed_at=13, effect_at=13, submission="send-1",
                  sender_stopped=True, writer_stopped=True,
                  no_delayed_delivery=True, release_permitted=True)
~~~

Have Ben review that exact attempt in his own session from 13 to 14.
For both attempts check the original sender and recipient records against the
applicable service decisions. With matching events, releases, recorded use
and `accepted=True` on Ben's receipt, expect
`after["goals"]["currency"] == "accepted"`. A negative review leaves it
`pending` even with a `complete` analysis. Required completion and any
personal decision remain separate.

After interruption restore the current order, history, pinned store,
controls and session. Repeat observation and authorized advancement even
without a notification. Compare `active`, `receipts` and `releases`. Neither
`returned` nor `unknown` in `attempts` establishes delivery. Never declare
a sender stopped while it can resume. For removed work pass
`recovery=(Recovery(old_claim, original_reader),)` to `advance` with the
original owner's authorized reader.

- If Ada's effect is **present**, recover missing events and original
  decision evidence before proceeding to Ben without resending.
  Use `supersedes="open-1"` only for a distinct authorized
  replacement.
- If the effect is **absent**, recheck absence and permission after release.
  Retry with a new attempt ID and `retry_of="open-1"`.
- If the effect is **unknown**, keep the reservation and continue independent
  work.

### Compare costs and investigate missed cases

~~~python
from graphvon.priorities import compare
from graphvon.learning import measure, opportunities

first, last = before["analysis"], after["analysis"]
costs = compare(first, last)
trial = measure(last, "currency", started_at=10)
~~~

Expect four worker seconds from matched starts and results and four seconds
to acceptance. Compare consecutive reports on the same basis and history.
For observed handoff and idle time, pass `compare` a `measurements` mapping
with `source`, exact `start` and `end`, and independently measured
`handoff_seconds` or `idle_eligible_seconds`. For
`opportunities(first, last, availability=records)` supply each proposed
pair's `action`, `worker`, report `basis`, interval `start` and `end`, and
`source` confirming continuous availability apart from recorded assignments.
Separate permission waits from idle time and displacement.

`compare` measures the assignments in the earlier proposal. A review
already on hold can be outside that set. Zero repeats in the proposal
cannot establish zero repeat work for the whole goal. Check the actions
covered by `measure` and the evidence behind their counts.

A comparison can match the same basis and history prefix even when a
review is missing from both reports. Check the counts as well as
`comparable`. If a gap may cover an action, its exact attempt count and
the corresponding `repeat_work` are unknown. A missing review can also
make `repeat_checks` unknown. Two older reports may lack enough evidence
to identify which actions were reviews. Reconcile the affected log with
its owner before reporting a saving. An unrelated gap leaves known counts
intact. Elapsed seconds for observed pairs do not cover missing work.

Check `gaps` in both reports. For example, if lower-priority work started
but its release may be missing, keep the observed start. A surviving
reservation alone cannot establish how long the worker stayed busy.
With gaps, `gap_write_actions` identifies actions whose write targets may
overlap a gap. Older reports can lack that field. Treat possible overlap
as unresolved. If `opportunities` omits a `displaced` proposal and reports
unknown time in `limits`, use the reported start ID to reconcile gaps for
the worker, both actions and their write targets. Measure any change in
acceptance time separately.

For each reviewed refusal episode pass `measure` an independent decision
in `reviews` with report `basis`, proposal evidence `receipt`, decision
`source` and boolean `false_hold`. Unreviewed episodes leave the false hold
count unknown. Compare deadline misses, repeated work and acceptance time
on matched cases before adoption, after the owner's change and on withdrawal.

### Manage one cooperating reservation domain

The operator selects a private local directory (0700) on stable storage
supporting SQLite locking. Use an absolute path in that directory for the
store and an absolute path for each private request. Keep all clients on
the same verified database and retain its returned source identity outside
the store. Missing or replaced history requires reconciliation.

For a new domain only, save `{"version":1,"operation":"initialize"}`
as the request. Use this command once.

~~~bash
graphvon-evidence reservations --store "$store" --input "$request" --write initialize
~~~

Retain the returned `source`. To inspect, supply that exact value with
`version` 1 and `operation` set to `inspect`. Omit `--write`.
Treat the result as private data for the domain operator.

A change needs both the matching operation in the input and an explicit
`--write claim` or `--write release`. Use the application's exact claim
record from the approved attempt. For release, supply the same claim and
the separately verified outcome, evidence, stopped writer and exclusion
of delayed delivery. Use the direct assignment API for automatic delivery.
Do not reserve its attempt manually first. A reservation cannot authorize
a command, disprove an outstanding submission or accept a result.

### Check a project decision before reserving work

Use this opt-in Alpha 6 check for a project that reserves work through the
local `reservations` command. Keep the existing direct dispatch procedure
separate. Do not make a second reservation for the same attempt.

Start with **Identify the decision in Alpha 6**. The operator needs the
approved decision file, the original store's `source` and a current inventory
from the requirement owner. Keep decision owner, worker and reviewer
distinct. Verify their actual independence. Store the inventory, decision
and requests in separate private files. The owner supplies a JSON object
with `version` 1, `source` and an `actions` array. For a required decision,
each action has the six rule fields from the example
plus `reviewer`, the absolute `decision` file path and the exact approved
`receipt`. Include each project and action pair exactly once. A null
receipt withdraws the decision. A required reservation needs `observed`
support. A reported or unknown starting condition needs verification
before the owner approves an updated decision. When the owner explicitly
requires no decision, use only `project`, `action`, `owner`, `recipient` and
`requirement` set to null. An omitted action cannot express that choice.

Set `inventory` to the authorized inventory's absolute path and
`approved_digest` to the independently confirmed SHA-256 of its bytes.
Use the same environment throughout the trial, including after restarting.
With neither setting, an unconfigured caller can still use the ordinary
version 1 procedure on the same database. Supplying only one setting holds
the affected request. Configure every participating sender. A direct
`ClaimStore` call does not select this check automatically.

~~~bash
export GRAPHVON_PRACTICE_INVENTORY="$inventory"
export GRAPHVON_PRACTICE_INVENTORY_SHA256="$approved_digest"
~~~

In an authorized disposable trial, set `store` to the initialized database
path and `request` to the absolute path of a version 1 claim request for the
same project, action, recipient and store. Supply `version` 1, `source`,
`operation` set to `claim` and the application's `claim` object. It names
`attempt`, `project`, `action`, `worker`, `targets` as an array, `recipient`,
`intent` and the original `basis`. Use a fresh attempt with a free worker
and targets. Check an omitted or withdrawn decision first.

~~~bash
graphvon-evidence reservations --store "$store" --input "$request" --write claim
~~~

Expect `held` and exit 1. Verify there was no new reservation. Check an independent
eligible action separately. After the owner restores the decision, review
the current inventory and its digest again. Set the two variables to the
approved values for that revision before retrying. A successful claim returns
`claimed`. Retain the exact returned `claim` and `receipt`. Its basis binds the
decision. Do not substitute the request's original claim for release.

Coordinate withdrawal with the actual effect. Check authority again before
sending. Have the independent reviewer observe the result at the recipient.
Keep one private JSON object with `version` 1, the original store `source`,
the returned `claim` and `receipt`, the named `reviewer` and a factual
`observation`. For a confirmed effect use a version 1 request with the
same `source`, `operation` set to `release`, the returned `claim` and a
`release` object. In that object set `outcome` to `present` and `evidence`
to the lowercase SHA-256 of the observation file's exact bytes. Set
`writer_stopped` and `no_delayed_delivery` to true only after verifying
both conditions. An uncertain effect needs reconciliation first.

Set `release_request` and `observation` to the two absolute paths. Release
once after approval. The second command checks the recorded outcome.

~~~bash
graphvon-evidence reservations --store "$store" --input "$release_request" --write release
graphvon-evidence practice --store "$store" --input "$observation"
~~~

Reopen the same store after restart and repeat only the last check. A
`verified` result establishes correspondence with the supplied records.
An altered observation or a withdrawn decision must leave acceptance open.
Preserve the original effect. The analyst separately decides if both exports
are usable. Keep the observation and all local identifiers private.

## Read and resolve a version 1 method

Use Python 3.11 or later with the matching Graphvon package installed.
From the root of the supplied materials containing `docs/method/base.toml`,
run the whole Python block with that interpreter, for example by pasting it
between `python -I -B - <<'PY'` and a final line containing just `PY`.
In another project pass the exact path to the chosen file, for example
`load_method(project_root / DEFAULT_PATH)`. Supply the starter path separately.
There is no search or automatic fallback to a bundled file.

Here the service lead has verified the source revisions, the procedures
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
preview = resolve(starter, "reports", Facts({"starter": "1", "delivery": "2"}, {}, {}, {}))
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
    sources={"starter": "1", "delivery": "2", "handbook": "12"},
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

# Handbook 12 includes delivery revision 2 and a separate layout check.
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
record("delivery", "pass", "Coordinator confirmed both formats on B against the plan. "
       "This local task has no personal request, tracker or branch to reconcile.",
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
