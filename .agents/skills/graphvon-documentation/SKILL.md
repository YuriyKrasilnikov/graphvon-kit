---
name: graphvon-documentation
description: Trace a substantive project change through its requirements, README, detailed Markdown, commit explanation, release notes and site. Use during development and on resumption to recover the current decision and last verified effect, update affected sources and check what readers will see.
---

# Follow one change from source to reader

For a request like “$graphvon-documentation Update the help for check status”, read the original request, applicable requirements and authorized decisions before consulting the early plan. Identify the recipient, the choices still open and one plausible failure the plan might overlook. Compare that reading with the plan and the proposed or delivered change. For each material fact, write a short comparison of what someone could rely on before and what they can rely on now, including conditions and version. Mark proposed behavior and unverified results clearly. A private implementation change can leave the public promise intact.

## Locate the source and the readers

Read the receiving project’s applicable instructions, specifications, task records, reader entry points and generation rules. Use the project’s chosen locations. For each necessary form or procedure verify its purpose, owner, provider and revision against the accepted project mapping or selected distribution inventory. Follow its dependencies with the recipient’s access.

In a Graphvon version 1 setup, read the project’s retained selection (the `--profile` input and applicable defaults). Compare it with the effective bindings where present. Preparation with `handlers` set to `{}` and `codex` set to `false` can leave the project without a generated hook profile.

- Resolve each role separately from the project root. `skills` maps skill names to their exact files. `templates` maps form roles to their exact files. An omitted map uses defaults. An explicit map selects only the listed entries.
- By default `graphvon-adopt` and `graphvon-documentation` each use `.agents/skills/<name>/SKILL.md`. The default form paths use `.graphvon/templates/` and the starter filenames in the table below. The bundle’s forms are under `templates/`. Its `README.md` contains a first-use starter and selection table.
- Follow `documents` for the project document paths and headings to check, and `message` for the actual commit message requirements. Selecting a `readme` or `commit` form supplies an input. Find the actual reader entry and message independently.

For example, with `task` at `cards/intake.md` and `guide` at `manual/howto.md`, use those exact forms. A neighboring `manual/guide.md` has no role in that choice. Prefer the project’s own forms. For an unselected role, use an adequate project record or seek approval to fill a gap with a starter. If a selected form is lost, hold its use for restoration or a reviewed change of selection.

If a required guide resolves to an unrelated `guide.md`, reject it. If the selected source, permission, version or provider is missing or ambiguous, say which claim or action depends on it and what its owner must supply. Keep independent work moving. The presence of a similar file elsewhere cannot resolve the gap. Confirm which revision the reader actually used. A check on staged documents can pass while the selected skill has changed in the working copy.

If the project uses a Graphvon version 1 method, use its current resolution for the affected scopes. Follow the requirements for the action to their sources, selected practices, views, consumers and checks. In the starter, `readers` depends on `architecture` and shares `continuity`. A practice that omits a shared condition leaves the dependent work unresolved. Follow the reported owner and next step. A proposed practice or an unlisted operation supplies no decision.

Copying the starter leaves its practices proposed. Before binding the method to the project, have the method owner confirm the project’s choice and validate the complete project TOML with `parse_method(text)`. For a rule change after binding, preserve the existing controls. Hand the old and proposed revisions, affected advice and checks to the method owner and setup maintainer. Record the decision, reassess affected evidence and obtain separate admission for the change. Confirm the effective method and rerun the relevant checks before relying on revised advice.

At each level the project distinguishes, from a system boundary to a module, separate the contract offered to consumers from the internal mechanism that upholds it. Trace the state owner, dependencies and constraints shared by more than one part. Identify the audience and disclosure permission for each fact separately. A component contract may be for maintainers only.

For each changed fact find its authoritative source, every place a reader acts on it and the check that would expose stale advice. Include examples, navigation and generated views. Record the affected set and reasons for meaningful omissions in the existing task or plan. One line is enough for a single correction.

## Update the applicable materials

Before editing, check the authority, current revision, local changes and required controls for each action. Follow the project’s delivery order. Change the agreed source first, then update authored explanations and regenerate derived views from their inputs. Preserve historical records and unrelated edits. If agreement or regeneration is pending, keep the dependent result open.

| Reader and purpose | Form role and starter filename | What to change and how to check it |
| --- | --- | --- |
| Requester and implementer | `task` → `task.md`, `issue` → `issue.md`, `draft` → `draft.md` | Use the existing task or its selected form. Where an Issue and linked Draft PR govern, put an agreed requirement change in the Issue and revise the plan and checks in the same Draft. Keep the early plan recoverable. Compare it with actual changes and explain deviations. Follow the project’s own review procedure. Use starters only for missing forms. |
| First user | `readme` → `README.md` | Use the README for the supported entry, prerequisites, first action and observable result. Follow the route from a fresh checkout to the intended guide section. |
| Operator and maintainer | `guide` → `guide.md`, `decision` → `decision.md` | Update the relevant Markdown, using the guide or decision form where useful. Test the promised action, failure and recovery. Check that the description of how it works still matches the responsible component. |
| Future contributor | `commit` → `commit.txt` | Prepare a commit explanation using the project’s format or the selected form. Check the cause, effect and preserved behavior against the actual staged change. Flag anything still outside it. |
| Upgrading user | `release` → `release.md` | When preparing a release, draft notes for the exact candidate, with applicability, compatibility, transition, recovery and limits. Check the artifact and the earlier supported state. |
| Site visitor | `site` → `site.md` | Where a site exists, follow the project’s publishing procedure to the source and navigation for the same version. Rebuild with the project’s process and follow the rendered links. Check published pages separately when available. |

For Graphvon itself, retain its Issue, early Draft, assessment and source assignment procedures. Trace a release through its README, Markdown, GitHub Release and GitHub Pages. A project with no site can finish at its chosen reader entry. A required site with a failed build still needs work.

## Try to catch a believable mistake

Suppose version 2 of a tool distinguishes **Found** (definition present), **Enabled** (selected by this client) and **Observed** (this version ran for the specified event). The old advice treated file presence as proof of execution.

- Put the distinctions in the status specification. Revise the task and plan to check a disconnected handler. In the README show how to confirm the first invocation. In the guide explain the event evidence, when it becomes stale and how to reconnect.
- Explain in the commit why a disconnected check could look successful. In the release tell upgraders how to interpret older results. From the site’s version 2 menu follow the link to the same instructions.
- Try a file with the handler disabled, then an enabled handler before and after its first recorded event. Only the last case supports “Observed”. A page can build and link correctly while still promising execution on discovery. Have a reader predict each result from the rendered text and compare with actual observations.
- If only the internal event store moves, recheck that evidence and behavior survive the move. Update the maintainer source and change explanation where needed. Leave accurate first-use and upgrade advice alone.

## Resume from a user outcome

Start at the entry point a contributor actually uses. Follow the outcome to the project's current requirement and decision before opening a handoff. If that route is missing, propose a link in the existing entry point and verify it with the next role after an authorized update. Keep each fact in the record that governs it.

| Project | Where to look |
| --- | --- |
| First local task | The project introduction can point to a single task. Read the original request, the maintainer's choice and the separate observations in that task. |
| Established team | Follow the handbook to the specification and decision record for this scope. Use the work card for priority and progress. Treat a generated digest as a view of its named inputs. |
| Team using a tracker | Start with the project entry point. Verify the current requirement and its owner’s decisions in the Issue. Compare the original plan in the linked Draft with the integrated revision, current evidence and remaining work. Confirm a new assignment with its coordinator. |

1. Recover the recipient, criteria and shared constraints independently of the plan and report. For each consequential choice identify the source revision, owner, scope, reason, rejected alternative, revisit condition and any explicit replacement. Distinguish a proposal, an observation and a decision. Follow the accepted choice to the component that owns the state, its callers and a check. Record its actual result and limits or leave it open.
2. Compare each view with the inputs that produced it, even if the view is newer. For missing or conflicting sources, name the affected conclusion and who can resolve it. Wait on that conclusion until the owner restores the source or explicitly authorizes a replacement for the scope. Verify the effective revision, revisit dependent work and keep evidence whose basis still applies.
3. Give the next role only the permitted outcome, current basis, priority, last confirmed effect, uncertainty and next check with its owner and trigger. Have the reader explain what their part can establish, who will check the remaining outcome and when. Provide a usable route within that role's access. If a source is restricted, arrange an authorized explanation or verification by its custodian. Keep private details out of the handoff.
4. A handoff grants no permission. On receipt, recheck the sources, destination, priority and authority for each action. Set aside obsolete instructions and retain the original record. Match the attempt to the actual recipient and inspect its effect. Reuse a confirmed result. If a writer is active, delivery may still arrive or the result is unknown, preserve the work and ask its owner to reconcile it. Retry only after confirming absence, excluding late delivery and checking current authority and required controls.

**Status example.** Rule 2 requires the viewer and exporter to use the recorder's matching event and handler version. A digest published today from rule 1 says that a definition proves execution. The maintainer rejected that inference because definitions survive disconnection. Even if both plan and report omit export, the requirement still calls for it. If the recorder confirms sample 17 ran with handler version 4 and the viewer shows Observed, inspect that same sample in the export. Leave export pending until checked.

If clients start reusing event numbers, revisit matching with the maintainer. A change requiring client identity reopens matching, both readers, their instructions and the checks for a run from the wrong client. Keep an unchanged Help destination check on its original basis.

### Retire an obsolete view

Start with the exact copies and their owners. Trace incoming links, selected inputs, active readers, reviews and recovery needs with the people responsible. Keep the selected run evidence and any snapshot still used by an active review. Leave an unrelated local file untouched. Preserve unknowns and record who can resolve them.

For an obsolete digest, verify its origin, unchanged contents, replacement and ability to regenerate. Redirect affected references with permission and check discovery from the ordinary entry point. Remove only an owned, unused derivative with specific permission after confirming that no reader, review or recovery procedure still needs it. After interruption, inspect what remains and recheck ownership, authority and references before continuing. Repeat discovery, verify the remaining references and try recovery in a disposable copy. A second pass should leave current materials intact.

### Exercise the handoff

Compare the original and revised routes in each project above with fresh readers given equivalent tasks and access, without conversation history. Include the newer stale view. Record elapsed time from the request to identifying the governing decision, missed obligations, stale choices and unnecessary details transferred. Use an independent account of the requirements to score each first response. Record an unresolved search as such.

In a disposable example, omit a criterion from both plan and report, interrupt after an effect, then withdraw a source and try an authorized replacement. Repeat across an update and return. Check the project's chosen sources, actual effects, permissions, surviving references and next action each time. Returning to a previous tool version must preserve subsequent project decisions. Keep reading results separate from observed execution and acceptance.

## Verify and hand off

Check the exact materials for each audience, including rendered and source text, references, metadata and attachments. Check what a reader could infer even from a paraphrase. Keep restricted reasoning and local locators out of shared copy. Preserve the permitted result, rationale and limits. Resolve unclear sharing rights or required attribution before using the material. Preparing copy grants no permission to commit, publish or change access.

Read back authorized changes. After an uncertain write compare the prior, intended and actual result before retrying. Reuse completed work and preserve intervening edits. Distinguish a structural check, a reader’s understanding, observed behavior and an acceptance decision. Before claiming completion, check the recipient's actual result against the request as amended. Revisit the failure you identified at the start. Could it still occur under the conditions the request covers?

In the existing task or Draft leave the governing revision, decision and owner, affected materials, actual change, checks with conditions and limits, and remaining criterion with its responsible person and trigger. For example, “Version 2 preview reaches the new guide. After publication the site maintainer must verify the public link and disconnected example. Reader acceptance is pending.”

Before merge recheck the current criteria and any explicit request for personal acceptance. An unanswered message or a proposed handoff cannot add that requirement. After integration the coordinator personally compares each affected Issue with the actual revision and reader observations, resolves feasible gaps and records a technical conclusion for each, including already closed Issues. Keep a requested personal decision separate and local to the affected outcome. Verify the authorized decision and actual tracker state.

Use the project’s selected procedure to account for branches and worktrees independently. Record why each open check or retained resource remains, who acts next and when to retry. Before reporting completion and on resumption, even without a notification, compare the current obligations with fresh observations. The matching bundle’s `docs/method/README.md` shows how to run `graphvon-evidence completion` explicitly and expose an omitted check. Verify that the chosen procedure catches it while preserving working local checks.

On return, recover that record and reread the current sources and outputs. A changed criterion, even without a new commit, reopens its dependent advice and checks. For instance, if the project now requires the handler version in each change description, repeat the same request and check that an older description naming only the event is flagged. Retain unaffected evidence on its original basis. If a check missed a false claim, take the example to the rule owner and retest both the failure and a correct case after the decision.
