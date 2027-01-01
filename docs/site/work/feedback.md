# Review and share feedback from two projects

Both Git checks passed, but an analyst found that the export lost the currency. Keep the successful check and the missed outcome together. [Alpha 3](../releases/alpha-0.6.2a3.md) offers optional local feedback. Collection starts disabled on a new installation or upgrade. The [service review](../integrate/service-review.md) has its own requirements.

<a id="useful-note"></a>

## Decide what is worth reporting

Ask what the recipient needed and what actually changed. The coordinator can investigate or assign the case to another person or agent. Give them the original request and the evidence they may use. The coordinator checks the finding against the source and the result at the recipient before anyone records it.

For example, the old report showed EUR in preview. The exported file had no currency. Ask whether the analyst had to check amounts against the original file. A commit check can have passed correctly. Keep its outcome and describe the consequence separately. Check a current-format report too. If the effect on the analyst is unknown, leave that detail out.

With permission and collection enabled, record one useful finding. Choose `helpful` for a demonstrated benefit, `obstructed` for a barrier, `missed` for an overlooked problem or `suggestion` for a proposed improvement. Link only a matching event. A missing event need not prevent a note. Investigate [whether to change a practice](learning.md) independently of any decision to share. No regular quota applies.

## Separate a project decision from optional feedback

A required [local decision](../method/practices.md#review-a-local-practice-decision) stays in the project's decision source. Record the evidence, a credible alternative, the observable reason for the choice and the next check. A person can make that choice and [check a reservation](../integrate/service-review.md#check-a-local-reservation) in Alpha 6 with collection off or the feedback store full. A missing note is no reason to reject the work.

Keep private deliberations, conversation history, decision records, paths and credentials out of feedback. There is no need to write a note for every choice. If you have permission and an observation would help someone make a decision, record the effect once. A successful check can miss the requested result. A refusal can protect it.

Local collection, live review and approval of an individual file are separate decisions. The share procedure below includes linkable observations. Never treat it as permission to send project decisions or as an anonymous count. If a small group, a rare event or differences between copies could identify a person or project, withhold the file. Local evaluation can continue.

### Record a case with no matching event

Use this route only for an actual finding you have verified. At the intended Git root, set `python` to the verified interpreter and `note_id` to a fresh 32-character lowercase hexadecimal ID. Keep the ID for a retry. Check `status` first. Leave recording off if consent is missing.

```bash
"$python" -I -B -m graphvon.feedback status
```

When authorized, put a concise, non-sensitive account in `finding`. A useful note can say what was expected, what the recipient got and how to check it. For a confirmed omission, run

```bash
printf '%s\n' "$finding" |
  "$python" -I -B -m graphvon.feedback note missed --topic scope --id "$note_id" --stdin
"$python" -I -B -m graphvon.feedback report
```

Check that the private report contains one matching note and its `event` is null. On a lost reply, inspect the report before retrying. Reuse the same ID and content. Never repeat the original operation to recreate an observation.

## Rehearse the commands separately

The following Alpha 3 exercise creates local test records. Use only projects authorized for that purpose. Keep this rehearsal out of ordinary project feedback. It illustrates event links and sharing. It cannot establish that a recipient encountered the example defect.

Use a new Bash shell and two authorized checkouts with settled Alpha 3 pins, the supplied local Git checks and no prior feedback. Set `first` and `second` to their absolute roots, `python` to the verified 0.6.2a3 interpreter and `message` to an approved commit message file. Use absolute paths without `..`. Keep roots and report paths free of symbolic links. Use the same local account. Run each step separately and stop on an unexpected result.

<a id="observe"></a>

## Compare a check with what arrived

In the first project, review the index and message. Confirm `enabled` and `review` are false before running the check.

```bash
cd "$first" || exit 1
feedback=("$python" -I -B -m graphvon.feedback)
check=("$python" -I -B -m graphvon.obtain --check-git --preview 0.6.2a3 --message "$message")
"${feedback[@]}" status
"${check[@]}"
```

With the first owner's permission, continue.

```bash
"${feedback[@]}" enable
"${check[@]}"
"${feedback[@]}" report
```

Expect the same decisions. Only the second invocation should have a `check_git` event. Inspect its executing version, outcome and elapsed time. An `ok` result describes the expected Git decisions. Inspect the export separately. Set `event` to that successful event's ID. In this rehearsal only, record the example omission and a separate suggestion without an event.

```bash
printf '%s\n' 'Rehearsal only. The example export omitted EUR.' |
  "${feedback[@]}" note missed --topic scope --event "$event" --stdin
"${feedback[@]}" note suggestion --topic practice
"${feedback[@]}" report
```

Set `note_id` to the returned `id` of the `missed` note. The earlier `event` ID identifies the check. Treat the full report as private. For an unobserved problem, use `note obstructed` without `--event` and describe the gap. For a retryable note, supply `--id` with a fresh 32-character lowercase hexadecimal value. Repeating the identical note with that ID preserves one entry. A conflicting reuse fails.

<a id="review"></a>

## Authorize a fresh local review

Check the whole retained summary before the first owner grants review. Earlier records can survive a change of version.

```bash
"${feedback[@]}" grant
(cd "$second" && "${feedback[@]}" status)
"${feedback[@]}" review "$first"
```

`grant` allows the same account to review the selected root from elsewhere. The second checkout remains off. Requesting both now withholds the combined view. With the second owner's separate consent, add an illustrative positive note and grant review there.

```bash
(cd "$second" && "${feedback[@]}" enable &&
  "${feedback[@]}" note helpful --topic hooks &&
  "${feedback[@]}" grant)
"${feedback[@]}" review "$first" "$second"
```

In a fresh session restore the paths and `feedback` array. Repeat the last command offline. Expect two summaries in `projects`, in request order. A live review excludes private text, individual observation handles and outgoing descriptions. If either root becomes unavailable, request the authorized, reachable root alone.

In the first summary find `operations.check_git`. Read its outcomes, executing versions and measured milliseconds. In `feedback`, find the `missed` entry for topic `scope` linked to `check_git` with outcome `ok`. Compare `version` for the note with `event_version` for the check. The suggestion has no linked operation.

The UTC day range and top-level `versions` include calls and notes. Unknown results and missing calls cannot count as passes. An interrupted write can leave a gap even with `incomplete` false. An empty report cannot establish zero activity. The original check keeps its own decision.

## Interpret what is missing

For a controlled comparison, independently establish the expected calls under the same consent and scope. Suppose both expected checks are observed in one run and only one is recorded in the next. Report **2 of 2** and **1 of 2** separately. The latter has a recording gap. Give a separate reviewer the original requirement and ask what actually reached the recipient. Inspect the other call's result with its owner. Neither exercise estimates loss in normal use.

In [Alpha 5](../releases/alpha-0.6.2a5.md), local `report` and `combine` include `judgments`. A status of `reported` means someone left feedback. `not_reported` leaves its usefulness unknown. For live `review`, read the entries in `judgments` and `recording_coverage` in the same order as `projects`. A count of `mixed_events` points to calls with both helpful and adverse notes. Check those cases before drawing a conclusion. Combined copies cannot establish original coverage.

<a id="coverage"></a>

### Check the recording boundary

With Alpha 5, inspect `capacity.used`, `capacity.remaining`, `capacity.limit` and `capacity.full` in local `status` or `report`. Events and notes share 4,096 slots. A new note at capacity returns `unavailable` with `code=capacity`. At 4,095 entries a linked note can fill the last slot. A further new note cannot displace the original event or its link. With active permission, an exact retry of an existing note under the same ID can confirm its earlier entry, even after an upgrade. Changed text, category, topic or event is a conflict.

If a reply is lost, inspect the saved note and its link before retrying. For `busy`, wait for the active writer or reader to finish. Do not repeat the original Git or client operation to replace a missing observation. Check the active version, checkout and current consent before a retry.

A local `recording_coverage` of `incomplete` reports a known gap. `unknown` leaves completeness open even when `incomplete` is false. A failed first write can leave no durable trace. To check coverage, compare an independent list of expected calls for the same period with the recorded operations. A controlled test establishes only its own conditions.

At capacity, review retention with the project owner. Keep any permitted private history separately before considering `clear`. A private report may contain sensitive text. It is unsuitable for transfer or import. A separately approved [offline summary](#share) leaves out those private details. Clearing ends collection and review. Check the empty state before asking the owner whether to enable collection again. A new history has no link to the old events. Live review needs its own decision.

<a id="share"></a>

## Approve each file separately

Agree on two new absolute paths `out_a` and `out_b` in an existing owner-only directory (mode `0700`) outside Git and feedback storage. While collection is enabled, each project can approve a copy separately from live review.

Preview the first handoff without a description. Cancel by stopping after this command. Verify that no file appeared.

```bash
(cd "$first" && "${feedback[@]}" share --to "$out_a")
```

Inspect the whole `summary`. The file includes all retained observations with UTC days, versions, outcomes, timings, note categories and links. Selecting a note for a description still includes the other observations. Each event and each note has its own opaque handle in the file. Someone comparing copies can recognize the same observation, even after live review was revoked and granted again. Withhold the file if these details could identify protected work.

### Add a description by choice

With separate permission, write one sentence for the recipient about the first project's missed case. Restore `note_id` from its private report. The following text is deliberately different from the stored note. Use [one printable line of up to 500 characters](../reference/index.md#feedback-files). Leave out names, paths, IDs and restricted details.

```bash
description='The preview showed EUR but the exported report omitted the currency.'
printf '%s\n' "$description" |
  (cd "$first" && "${feedback[@]}" share --to "$out_a" --describe "$note_id" --stdin)
```

Review `destination` and the full `summary`, including `descriptions`. Only after explicit approval set `plan_a` to this preview’s `plan_id`. Repeat the same selection and exact input.

```bash
printf '%s\n' "$description" |
  (cd "$first" && "${feedback[@]}" share --to "$out_a" --describe "$note_id" --stdin --approve "$plan_a")
```

Expect `shared`. Preview the second file after writing the first because the directory has changed. This owner chooses to share without a description.

```bash
(cd "$second" && "${feedback[@]}" share --to "$out_b")
```

Review the second preview separately. After approval set `plan_b` to its `plan_id`.

```bash
(cd "$second" && "${feedback[@]}" share --to "$out_b" --approve "$plan_b")
```

A change in consent, observations, selection, wording or destination invalidates the decision. If consent has been withdrawn, stop. For an authorized change, preview again and get approval for the new content and path. Compare each `0600` file's full JSON with the approved `summary`. On a lost reply inspect the destination first. Never overwrite an uncertain result.

## Check what the reader received

Hand over only the approved files through the agreed route. Graphvon makes no network transfer and cannot verify a person's identity. The reader sets `python` to the verified Alpha 3 interpreter and `out_a` and `out_b` to their own regular files with mode `0600` and no extra links.

```bash
"$python" -I -B -m graphvon.feedback combine "$out_a" "$out_b" "$out_a"
```

The repeated first file tests counting. Expect `reports` 2, `duplicates` 1, `repeated_observations` 0, three notes and one event. In `summary.descriptions` find the approved sentence, `missed`, `scope` and the linked `check_git` result. The private note stays local. Check the actual export before adopting any conclusion. The notes-only checkout leaves the combined observation incomplete.

| Other files the reader might receive | Expected result |
| --- | --- |
| Two independent checks, each taking 7 ms, with equal outcomes and one note each | Two events, two notes and 14 measured milliseconds |
| An earlier file plus a later file retaining its event and note and adding another event | Two events and one note. `repeated_observations` is 2 |
| Two notes with separately approved descriptions that happen to read alike | Both descriptions remain distinguishable by their note handles |
| Contradictory facts for the same handle | Combination stops. Check the originals with their owners |

A new explanation of a retained note can add context without adding another incident. These counts cannot establish the number of participating projects.

<a id="stop"></a>

## Withdraw access and stop recording

Back in the original account, withdraw live review for the second project.

```bash
(cd "$second" && "${feedback[@]}" revoke)
"${feedback[@]}" review "$first" "$second"
```

Expect `unavailable` and exit 2. The first project remains available alone. Previously delivered files remain with the recipient. Stop recording for both checkouts and inspect the retained local records.

```bash
(cd "$first" && "${feedback[@]}" disable && "${feedback[@]}" report)
(cd "$second" && "${feedback[@]}" disable && "${feedback[@]}" report)
```

To delete local feedback after separate approval, run `"$python" -I -B -m graphvon.feedback clear` at the approved root. Verify `status` there. The other checkout keeps its own history. After clearing and opting in again, reusing the same note ID starts a new observation.
