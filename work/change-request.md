# Prepare and reconcile an Issue

Give the next contributor a task they can check against the original request. If a tracker adds no value and the project allows local work, keep the outcome, responsible people and observations in the [task record](../method/index.md#preserve-intent). The GitHub route below works with Stable 0.6.1, Alpha 0.6.2a2 and Alpha 0.6.2a3.

## Make the missing case visible

The analyst needs EUR in preview and export for files written by the previous and current writers. Opening a report must preserve its saved bytes. Give the reviewer both saved reports. On the build under review, check EUR in preview and export for each, then compare the saved bytes with the originals.

A proposal titled “Keep currencies in reports” can still ask only for a new save. Compare each criterion and shared constraint with the original request. Leave the handling of still older files with the records owner while work on the two supported formats continues.

## Check the candidate before publication

Use the project’s private version 1 request files. The [command reference](../reference/index.md#commands) describes the inputs. For the Issue check, supply absolute file paths in `project_basis` and `proposal`. Set `mode` to `working` for local candidate files or `installed` for files at the observed default branch revision. Both modes need authorized GitHub read access.

```bash
graphvon-issue check < issue-check.json
```

Read `structure`, `source_coverage`, `semantic_assessment` and the exact `public_payload`. This command reads sources and reports findings. Exit 0 can accompany gaps. If a source changed, return to its owner and review the affected text and assessment again.

## Publish once and check the destination

Before using `graphvon-issue create`, obtain separate authorization for this exact subject, destination and payload. Its JSON request on standard input identifies the project basis, proposal, expected record revision and authorization. It checks installed inputs, changes the private record and can create a GitHub Issue. Verify the returned identity, title, body and any parent. Check `status` and `persistence` even on exit 0.

If the response is lost, preserve the record and stop resending. Send a version 1 JSON request on standard input to `graphvon-issue reconcile` with `proposal` and `expected_record_revision`. This reads GitHub for an attributed candidate and can update the private record. It never creates another Issue. Without a recorded candidate, ask the operator to supply `candidate` with `number`, `id`, `node_id` and separate `resolution_evidence`. A matching title alone leaves the outcome unknown. Continue only after confirming the intended Issue and the saved operation.

<a id="draft"></a>

## Compare the Draft with the requirement

For a linked Draft, use a version 1 request with `project_basis`, `issue_contract`, `draft` and `mode`. Keep the paths absolute.

```bash
graphvon-draft check < draft-check.json
```

Read `references`, `composition`, `native` and `next_action`. A plan that tests only the preview loses the export obligation. Resolve any disagreement and refresh the check if the Issue or Draft changes. Check the native observations. A missing PR identity can yield `not_requested`. An `unavailable` result leaves that observation open. Opening a PR and [authorizing an edit](../integrate/index.md#authority) remain separate actions.

After integration compare the original plan with the delivered revision. [Check every criterion](completion.md#verify-evidence), including those on closed Issues, and [preserve the next action](../method/readers.md#handoff).
