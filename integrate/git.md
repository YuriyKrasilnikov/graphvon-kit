# Check the staged change and message

A guide can look correct in your editor while the next commit drops the form used to review saved reports. Check the index and the proposed message separately. Stable 0.6.1, Alpha 0.6.2a2 and Alpha 0.6.2a3 support both Git events.

## Choose the checks to keep

Ask the hook owner to inspect the effective paths, existing commands and worktree users. Try the current checks against the failure first. For an equivalent local handler in a private default slot, record its reviewed `sha256` in the event’s object. Preserve its executable and retest after changes.

For a [direct setup](../guide/installation.md#direct) with free slots, this version 1 selection asks for the supplied pair. Use it in an authorized trial project.

```json
{
  "version": 1,
  "skills": {},
  "templates": {"guide": "forms/guide.md"},
  "handlers": {"pre-commit": null, "commit-msg": null},
  "documents": [{"path": "Guide.md", "headings": ["Recovery"]}],
  "message": {"subject_required": true, "required_sections": ["Verification"]},
  "codex": false
}
```

Direct adoption can select a single event. A [shared pair](../operate/withdraw.md#shared-pair) needs both supplied handlers and coordination across worktrees. Verify selected and unselected neighbors independently.

## Find the exact failure

Stage the selected method, notice, form and a `Guide.md` with a Recovery heading. Set `message` to an approved message file with a subject, blank line and a `Verification:` line describing the actual check.

```bash
git hook run pre-commit
git hook run commit-msg -- "$message"
```

These explicit probes help isolate a rule. Now observe Git invoking the handlers during authorized trial commits.

1. Leave the form on disk but omit it from the index. Expect a required-template refusal at `pre-commit`.
2. Restore the staged form. Omit Verification from the message. Expect `commit-msg` to reject it.

Require the matching diagnostic, failure status and unchanged HEAD each time. With `"action":"warn"`, a document or message rule can warn while Git proceeds. [Retry after correction](../guide/installation.md#first-check) and inspect the resulting tree and message. If an event never ran, restore the approved connection and repeat.

<a id="send"></a>

## Check an outgoing Git update

Since Alpha 5, Graphvon starts new managed send hooks with Python's `-B` option to prevent bytecode writes. The earlier command can still be recognized. Confirm which command is actually installed. Updating a launcher elsewhere leaves existing Git commands in place.

For an older launcher using a managed installation, set `PYTHONDONTWRITEBYTECODE=1` in the process that actually starts Git before an authorized operation. This precaution cannot repair an existing [inventory discrepancy](../operate/interruption.md#managed-cache). Have the owner review any launcher change against the previous binding, installation ID and policy. Preserve the existing permissions.

For an affected managed Alpha 4 pin, [review the replacement with an independent Alpha 6 client](../operate/interruption.md#recover-pin). Keep the original hook idle after a replacement. Confirm a compatible sender, the installation ID, the selected policy and the checkout it serves before resuming Git sends.

The send owner separately selects a private policy and reviews the effective `pre-push` slot. Preserve any working installation, its ID and policy. A commit check supplies no send authority. For an occupied slot, have the owner verify the existing binding before considering a change.

For a managed transfer, have the send owner inspect the proposed launcher even if the interpreter path is unchanged. An approved full upgrade that changes the sender needs the owner's separate `--push-owner` decision. Since Alpha 5, Graphvon checks whether the selected target understands the new launcher. An older kit can refuse that transfer. Do not assume an ordinary switch will preserve an incompatible sender. Review the [return with a retained sender](../releases/alpha-0.6.2a5.md#return-with-a-separately-installed-send-hook) with the owner before making any change.

For a standalone comparison, use an absolute policy path and the exact proposed update lines from Git in `updates`. Supply the remote name and location in the same shell.

```bash
graphvon-push check --policy "$policy" --remote-name "$remote" \
  --remote-location "$location" < "$updates"
```

This reads a supported branch or tag update for declared exact literals. A paraphrase can pass. A standalone result leaves installation unverified.

In the checkout that owns the policy, compare a harmless update with one introducing a designated test literal in the outgoing history. Use an approved trial destination. Require `literal_found` and no destination change for the latter. Check the corrected update and destination ref. On unsupported input, stop with the policy owner. A linked worktree uses its own [send selection](index.md#authority). With no selection, it can report `not_adopted` and exit zero. That result provides no evidence that the literal check ran. After the actual event, recheck the [active provider](../guide/maintenance.md#active-provider) and the integrity of the installation it used. Repeat this check after a switch or a return.
