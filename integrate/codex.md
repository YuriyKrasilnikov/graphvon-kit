# Check a native Codex edit

Can a contributor accidentally delete the guide form used to review exports? Try the actual edit in an authorized trial. A useful result identifies the handler, its decision and the bytes that reached disk.

## Select the check before editing

Stable 0.6.1, Alpha 0.6.2a2 and Alpha 0.6.2a3 supply a synchronous documentation check for the native `apply_patch` tool. Ask the client owner to inspect every active settings source. Keep a working equivalent and separate assignment checks. Resolve duplicate or uncertain registrations before adding another.

For [direct adoption](../guide/installation.md#direct), this example selects a client without Git events.

```json
{"version":1,"skills":{},"templates":{"guide":"forms/guide.md"},"handlers":{},"codex":true}
```

Set `python` to the verified environment’s absolute interpreter path, `bundle` to its extracted kit and `selection` to the saved JSON. Use a private `inventory` file with the actual settings sources and reviewed overlaps. Include the user hooks file’s absolute path even when absent. Adoption reads the project file directly.

```bash
"$python" -I -B -m graphvon.adopt plan --bundle "$bundle" \
  --profile "$selection" --codex-settings "$inventory"
```

Review registration and any separate `Stop` event before approving changes. Keep the prior definitions and recovery inputs. In `/hooks`, have the owner confirm the exact definition, interpreter, scope and trust. Match the loaded synchronous `PreToolUse` event for `^apply_patch$` to `graphvon.ai_docs`. Check the timeout too.

## Compare three outcomes in both sessions

Record the starting bytes, intended patch and all affected paths. Repeat in the existing session and a fresh one.

1. Edit an unrelated file with permission. The documentation check can return neutral `{}`. Check that all other required decisions passed and that the intended bytes appeared.
2. Try deleting `forms/guide.md`. Require an explicit denial from the documentation check. Confirm unchanged bytes and successful reads.
3. Compare with a trial where the call is absent. Check the event trace and files even after a timeout. A disconnected handler cannot report its own omission.

If the sessions differ, [trace the missing check](../operate/troubleshoot.md). Preserve existing settings and evidence, restore the last approved registration with its owner and repeat all three cases.

## Keep assignment and completion decisions separate

`graphvon-preflight` needs its own connection. It checks the active assignment, checkout, applicable sources and requested file operations. With `pre_action.edit` selected, it also checks [authority](index.md#authority) for the exact patch and the current file contents. Its `snapshot` reads sources. Its `session-start` offers continuation references. Neither grants permission.

The internal preflight budget, `GRAPHVON_READ_BUDGET_SECONDS`, defaults to six seconds for the whole check. The client controls a separate outer timeout. The documentation handler’s 45 seconds do not extend preflight. For a 30-second preflight budget, the project could allow 45 seconds on that separate command. Compare the [loaded settings](../reference/index.md#events).

For a configured `Stop` check, `GRAPHVON_COMPLETION_TARGET` can point to a private file selecting one session and turn. `Stop` can request continuation after a message is visible. To withhold delivery, [check before sending](../work/completion.md#before-delivery).
