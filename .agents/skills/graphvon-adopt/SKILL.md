---
name: graphvon-adopt
description: Use when adopting Graphvon for a first task or revising a project’s engineering practice. Find the current decision, start missing work and choose, adapt or create the skills and checks the project needs.
---

# Start with the work

For a request like “$graphvon-adopt Help analysts open reports saved before the upgrade without losing filters”, return a usable task, the decisions you can reuse, work started for each gap and the next observable check.

## Find the project’s answers

Start read-only in the intended project. A preview leaves it unchanged. A Git repository with no commits is enough. If Git has yet to be initialized, explain that prerequisite for connecting the project. A local task can be prepared without a remote, credentials, an Issue or a running hook. Follow the project’s existing authoring, review and assignment procedures wherever they apply.

1. Read the request, applicable instructions and specifications, current decisions, task and review records, and the actual work in progress. Include inherited and shared constraints, pending proposals, local changes and existing checks. Determine who can change each rule, who implements it and who accepts the result.
2. Use the project’s declared sources and locations. Read the project’s accepted selection and decision records. In Graphvon version 1, `method` names the project TOML file, by default `.graphvon/method.toml`. Treat a profile as data. Check format support, scope, precedence and references against the originals. A narrower decision needs authority to change a broader obligation.
3. For each needed input, follow the project’s binding or the selected distribution’s inventory to its provider, role, exact revision and location. Check the contents, dependencies and right to use them as the recipient. Match the intended skill to the actual source loaded in the session. Resolve competing copies with the owner if the choice is unclear. A nearby file with the same name, even a readable `README.md`, cannot establish that identity.
4. For each action match its requirements, conditions and joint constraints to current evidence. Keep equivalent local solutions, including differently named ones. Explain justified omissions. Distinguish a confirmed gap from a conflict, inaccessible source, unsupported version or unknown result. In the latter cases name the affected action, owner and evidence or decision needed to resume. Continue independent work.

### Find each input by role

For Graphvon version 1, use the project’s retained setup selection (the `--profile` input and applicable defaults). With `handlers` set to `{}` and `codex` set to `false`, preparation can proceed without a generated hook profile. Check any active bindings against the selection.

- Look up each skill in `skills` and each form in `templates` by its own key. Each value gives the exact path from the project root. An omitted map uses its defaults. An explicit map selects only its entries, even when empty.
- Keep path strings for supplied roles. For a new project role in either map use an object such as `"check-saved-reports":{"path":"skills/reports/SKILL.md","sha256":"…"}`. Replace the ellipsis with the reviewed file's full SHA-256. Confirm the existing nonempty UTF-8 file in place. Setup reads it without copying, restoring, executing or deleting it. If it changes, hold affected use, reconcile consumers and retire the old binding with the original selection before previewing the new one.
- The default skills are `graphvon-adopt` and `graphvon-documentation`, each at `.agents/skills/<name>/SKILL.md`. The default forms under `.graphvon/templates/` are `README.md` for `readme`, `commit.txt` for `commit` and the matching `.md` file for each of `task`, `decision`, `guide`, `release`, `site`, `issue` and `draft`. The bundle supplies the starter forms under `templates/`.
- The forms are inputs. `documents` identifies project files and headings to check. `message` sets requirements for the actual commit message. Selecting a form alone decides neither the output nor the check. Even when the default forms include `site`, a project without a site checks its own reader entry and skips site publication.

For example, if `templates` maps `task` to `cards/intake.md` and `guide` to `manual/howto.md`, read those two paths independently. Reject a neighboring `manual/guide.md`. For an unselected role, keep an adequate local procedure or propose a starter for an actual gap. If a selected input disappears, hold its dependent action and ask its owner to restore it or review a replacement. Verify the effective selection again before resuming.

### When the project uses a Graphvon version 1 method

Use the matching `graphvon.method` provider. Read the exact selected file with `load_method(path)` or validate proposed text with `parse_method(text)`. A `MethodError` holds use of that mapping. Report its kind to the maintainer. Never fall back silently to the starter.

- Trace each requirement to its source and revision. Check prerequisites, shared conditions and state ownership. For each required condition the project selects one adequate practice. The starter’s manual practices begin as proposals. Record local choices under their own source and revision, preserving the original starter.
- Run `resolve(method, scope, facts)` for each concrete scope. Supply `Facts` with observed source revisions, verified mechanism versions in the intended mode, the subject and conditions for each check, and evidence on its original basis. A declaration cannot prove availability.
- That call checks the working file alone. For comparison, obtain the rule owners’ independent v1 requirements for the scope, including operations, prerequisites, shared rules and authorized exclusions. Use `resolve(method, scope, facts, expected=expected, assessments=assessments)`. The project decides what evidence suffices and who can assess it. Obtain independent assessments of the exact subject and observation, then recheck affected dependents in order.
- Use the selected practice and its check. Follow each hold to its reference, owner and next step. For covered operations require positive membership in `available` before relying on that result. An unlisted operation has no decision. Assessment, authority and acceptance still belong to the project.

Follow the saved-report example in the matching distribution’s `docs/method/README.md` with `docs/method/base.toml`. Check both preview and export, retain the failed run and the independent formatting result, then give the maintainer the corrected observations for a new decision.

**Before the first binding**, prepare the project’s TOML in memory. Copying `docs/method/base.toml` selects no practice. For example, if the maintainer chooses a local intake review for `task`, add these tables to a working copy of the starter. Leave the starter’s `brief` proposal intact.

```toml
[sources.handbook]
revision = "12"
owner = "Reports team"

[practices.intake]
requirement = "task"
source = "handbook"
decision = "selected"
view = "Intake card"
consumer = "Report developer"
owner = "Reports lead"
mechanism = "card-review"
version = "2"
mode = "manual"
check = "Compare the card with the request. Ask the analyst which saved rows must appear in both views."
```

Use the project’s actual values and keep exactly one selected practice for each condition the project adopts. Validate the complete proposal with `parse_method(text)` and check the resolution for the task. Confirm the decision, scope and revision with the owner. Obtain separate authority to save the project file at the chosen `method` path before setup. In the setup selection’s `sources` map, supply each referenced project source’s reviewed path from the project root, revision and SHA-256. Check the preview against that decision. Verify the selected review on a real card before relying on it.

**After binding**, a change to the method file or a referenced source can block dependent operations. Preserve the bound state and local edits. Give the method owner and setup maintainer the current and proposed inputs, affected operations, observed holds and checks to repeat. Validate the complete proposal separately with `parse_method(text)`, record the project’s decision and reassess affected evidence. Keep unrelated results. Obtain fresh admission for the affected change. Resume dependent work only after the maintainer confirms a supported transition, verifies the effective binding and repeats the affected checks. Parsing the proposal leaves the existing binding unchanged. Never edit recorded digests or disable a control to clear a hold.

## Follow the ordered work

If the project chooses `graphvon-evidence coordinate`, bind it to the selected workflow steps. Identify each caller and decision. Follow “Check priorities and learn from a missed case” in the matching method guide. Recover the owner's order independently of the current plan. Use absolute paths in `graphvon-evidence coordinate --order "$order" --state "$state"`. Run with `--basis` before a new attempt. For version 1, use the string in `basis`. For version 2, select the string for the action ID from the `basis` map. Preserve the original value for that attempt across retries and reconciliation. Run the full comparison with current evidence at intake, before assigning or changing work, at review, on return and before reporting readiness. A missed required run holds its decision. Check the caller actually honors the hold.

Investigate missing obligations as soon as they appear. Confirm skills, competing writes, permission, active work and independent review. Distinguish forecast delays, deadlines beyond reach under the stated assumptions and observed overruns, even after completion. Give the owner options for conflicts and continue eligible work in priority order. Verify delivered behavior and the intended recipient directly before claiming success. A complete snapshot grants no authority and leaves separate delivery checks in force.

Trace each learning proposal to an observation. Compare rival causes against the failed and valid cases. Give the decision owner the scope, alternatives, cost, risk and way to undo the change. Return the decision to affected workers, verify their interpretation and collect feedback after use. For adoption or withdrawal obtain a fresh order revision. Match each full decision in `order.guards` against the applicable accepted entries in `state.lessons`. A matching ID alone cannot establish the approved prerequisite. Repeat affected checks on the new basis. Preserve prior evidence. Confirm the audience and permission for the exact text and references before sharing. Keep restricted details and links within their allowed audience.

## Check an existing handoff on request

Compare the selected procedure with “Finish each Issue and account for branches” in the matching bundle’s `docs/method/README.md`. The starter gives `delivery` its own source revision 2 and leaves `handoff` proposed. Identify who coordinates the work, which checks run, who can accept it and how the next contributor finds unfinished actions. Keep the project’s chosen records, equivalent procedures and working checks. Propose only the missing obligations through the existing decision route.

Try a change covering two Issues. The requester wants personal acceptance only for the first. The second closed without its older-client test. Have the coordinator personally verify every criterion, resolve feasible gaps and record both technical conclusions. A missing reply or a plan cannot add a personal wait. Recheck changes to criteria and choices before merge. After integration and on resumption inspect the actual revision, tracker outcomes and each branch, including any still in use. Give every outstanding action its own reason, owner and retry condition.

Where selected, run `graphvon-evidence completion` explicitly with the guide’s example, then omit the older-client observation. Confirm the gap appears while the first result stands. Repeat with the project’s current obligations and actual observations kept separate. Verify the retained project checks still work after any approved update. The comparison runs on demand and gives no authority to change a tracker, remove a branch or replace installed inputs.

## Start or join the decision

Look up the same question, scope, source revisions and intended effect in the project’s working records. Apply a decision or independent assessment that still covers them. Join a matching active effort through its existing request. Keep its owner and way to retrieve the result. After a timeout, check the original request, actual work and surviving result before retrying. An empty summary leaves the outcome unknown.

For a genuine gap, **begin the permitted preparation now**. Draft a concrete proposal from the task, including any alternative that would change the result. The request can authorize preparation while the rule is still undecided. If an independent assessment is required and missing, start it through the authorized project route with the original requirement, candidate, exact effect and a case that could expose a wrong result. Retain the reviewer’s identity, basis, conclusion and limits. An author cannot supply an independent verdict on their own work. If a step needs someone else, give that person the specific question, material and condition for continuing.

After confirming there is no existing practice, offer the selected starter version for this task. In an established project fill only the uncovered part. Follow the selected path for each form below. An equivalent project record works directly.

- **Task.** In the existing record or a short `task` form, give the user, problem, desired result, scope, constraints, priority if known, open choice and observable example. Connect each step to a check. Keep joint obligations across a split.
- **Architecture.** For a material choice use the existing decision record or the `decision` form. Identify the owner of state, its contract, consumers, allowed dependencies, what changes together and why, a viable alternative, transition cost and when to revisit. Let the project define component boundaries. At a system boundary identify the state owner, users and allowed dependencies. Within that boundary trace the components that read, write and decide. Change one rule at its owner and look for consumers that still apply an earlier decision. In a disposable example, try a disallowed dependency that produces the expected output and a valid internal refactor. See “Check who makes the decision” in the method guide.
- **Trial.** Here, propose that the report reader interpret saved filters once for both preview and export. Compare an older filtered report in both views with the original selected rows. A new report opening successfully misses data loss on upgrade. Keep the old-format check open until observed and accepted.
- **Choice.** Obtain the responsible person’s choice, reason, scope, source revision and review trigger. Record it once in the chosen source when authorized. If deciding the rule was the whole request, finish there. Otherwise carry its implications into the plan and checks. For each substantive change, use the project’s documentation procedure or select and invoke `$graphvon-documentation` to follow the change through its reader materials.

## Make the choice usable

Use any of the three procedures below directly. Here a factory is a procedure a maintainer can follow to prepare a skill or hook. Start with the accepted requirement, source revision, responsible person, affected action, intended result and a case that must fail. If the choice is still open, prepare the alternatives and identify who can decide. Return the candidate, what already works, the observed gap, affected consumers, test cases and way back. A proposal has no effect on adoption, trust or permission.

For each route, try the current practice and a suitable supplied alternative against those cases. Preserve an adequate equivalent. Extend the smallest uncovered part with its owner. Create the missing practice only for a demonstrated gap. Use the matching distribution's `docs/method/README.md` under “Prepare one project practice” for independent setup examples. Follow “Apply and resume safely” below before writing.

### Skill factory

1. Ask which recurring decision the worker needs to make. Inspect the selected skills, their resources and the actual sources visible to that worker. Try an explicit invocation on the task. For instance, a review of new reports can work for new saves and miss compatibility with the previous writer. Keep the new-save check and extend the review if its maintainer can cover the missing case.
2. When a new skill is warranted, have the authorized author prepare a distinct directory in the project's chosen skill location. Give `SKILL.md` a matching name, precise trigger, source lookup, procedure, expected result and recovery for missing input. Include only required resources with permission to distribute them. For a project that adopted a saved report policy, adapt this example.

```markdown
---
name: check-saved-reports
description: Check compatibility when a change affects stored reports or how they are read.
---

Read `reports/policy.md` and name the accepted revision. For each supported
format, open the listed sample and compare preview and export with the
expected rows. Report each mismatch or missing sample by format. If the
policy is unavailable, ask the records steward for it. Keep affected claims
open until the policy is clear and the missing comparison passes.
```

3. Have a recipient with only the selected project materials check the package and invoke `$check-saved-reports Compare preview and export for the proposed reader`. Observe the source and version used, samples actually read and decision per format. Try one omitted sample and one export that drops a row. Expect an open comparison and a mismatch respectively. Replay both good cases after repair. Check implicit discovery separately if promised.
4. When policy 4 adds an earlier writer to policy 3, repeat the request. A current-only pass is now incomplete. Update the selected resources, bindings and reader guidance. Before merging skills or retiring the old one, exercise every retained trigger from the recipient's location and verify which version still answers each request.

### Client hook factory

1. Derive the tool, event and decision time from the operation. To keep an agreed form available through native Codex edits, check the proposed result at synchronous `PreToolUse` for `^apply_patch$`. Ask the client owner to inspect all active settings and the loaded handlers. Verify any local equivalent on that operation. Preserve separate assignment checks. Resolve unknown overlaps before registration.
2. Extend the selected forms through the project profile when that closes the gap. For a missing check, prepare a direct `graphvon.adopt` selection with `"handlers":{}` and `"codex":true` for client-only use. Supply the reviewed `--codex-settings` inventory. Inspect the proposed `graphvon.ai_docs` registration, interpreter, timeout and any additional event such as `Stop`. Get approval for the actual changes. For an unsupported tool or decision, identify the unmet condition for the client owner.
3. Have that owner verify consent and the effective definition in `/hooks` in a fresh session. In an authorized disposable trial, observe the actual event, handler revision and response. Check a permitted edit on disk. Try removing the required form, require this handler's explicit denial, compare all targets with their original bytes and confirm reads still work. Repeat with the call absent and inspect the effect independently. A skipped or timed-out handler can leave an edit in place.
4. Recheck the rule, bindings, overlap and trust on change. Repeat the three trials after reconnecting or returning to the previous registration. Verify restored settings and other handlers before retiring the old environment. `Stop` can request continuation after a message is visible. It cannot establish refusal before delivery.

### Git hook factory

1. Ask the Git hook owner which forms and artifacts must remain valid, when to block or warn and which slots each worktree actually uses. Inspect the effective path, executables, consumers and existing checks. Test equivalence against the actual index and message before recording a digest. Keep working neighbors, including separate send checks.
2. Map required forms to `templates`, staged headings to `documents` at `pre-commit` and message requirements to `message` at `commit-msg`. Extend the selected rules if adequate. For a missing handler, prepare a direct selection with that event set to `null` in `handlers` and `codex` set to `false` for Git alone. A reviewed equivalent uses `{"sha256":"…"}` with its full digest. Direct setup supports one event in its own slot. Shared installation and automatic obtain require both supplied events. Leave occupied slots and unsupported combinations with their owner.
3. After approved activation, exercise a real commit in a disposable checkout. Try a required template missing only from the index and an invalid message separately, restoring a valid index between attempts. For each selected blocking rule require the right event and reason, failure and unchanged HEAD. For a warning verify the diagnostic and check whether Git proceeded. Correct the change, retry and inspect the resulting tree and message. Observe retained handlers once when due and test a missing invocation independently.
4. After rule or provider changes repeat the staged, message and missing-call cases across affected checkouts. Before withdrawal check the selected dependencies and shared users. Keep the supplied pair together where required. Verify retained handlers and unselected neighbors after restoration.

An omitted event supplies no coverage. Bind Git action checks only to their selected events. Verify send and integration checks separately for the agreed destination. A missed required check or incomplete independent review holds its dependent action. Verify the real caller honors that hold before effect.

## Apply and resume safely

Before **any** write, including the first decision, check authority and existing controls for the exact change. Preview the target, owner, required inputs, current and expected state and recovery. Preparation, adoption, activation, product edits and publication each need their own basis.

Keep preparation private until its intended use is authorized. A preview leaves the project unchanged. Recheck inputs before acting. Apply only the approved part with ready dependencies. Read back the effect. After interruption compare prior, intended and actual state. Reuse a completed result, retry an unchanged step only while still authorized, and preserve any intervening edit for its owner to reconcile. Never replace local work on a guess.

Leave the requirement, selected source and provider revisions, decision, actual change, checks and limits, acceptance status and next check with its owner and trigger in the existing records. Keep restricted details with their audience. On return, reread those records and current sources without reinstalling. Reopen only conclusions affected by changed rules, providers or evidence, even at the same commit.

For the next operator give the supported version, prerequisites, first action, expected result, symptom of a missed check, recovery and a way to confirm it. Test those instructions as the recipient. Verify the exact text, examples, links, rendered and distributed copies, attachments and notices against the approved audience. Keep local diagnostics separate. Record acceptance and any later verification of published materials separately from local execution.

When practice fails, distinguish a wrong rule, selection, invocation, implementation or inadequate check. Record the observation and owner’s decision to keep, change or retire the procedure. Repeat the failing case and a valid neighboring case. Before combining or withdrawing skills, account for all consumers, preserve unique decisions and recovery, verify the replacement or agreed end of use, and confirm work can continue. Removal needs its own authority.
