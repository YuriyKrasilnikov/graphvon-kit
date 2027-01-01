# Choose where to start

If you need to agree on what counts as finished, [try one task](#first-task) with a single note. If your team already has checks, [find the gap](#existing-project) before [choosing a setup](#choose-setup).

Already using Graphvon? [Find the active provider](../guide/maintenance.md#active-provider) in the project where you work. If a change stopped halfway, [resolve the interruption](../operate/interruption.md) before trying another version.

<a id="first-task"></a>

## Try the method on one task

An analyst asks, “When I reopen a cost report, I need to see the original currency in the preview and in the exported file. Opening the report must leave the saved file unchanged.”

The team supports two formats. The previous version stored the currency in `subtitle`. The current version uses `caption`. Write down what you would need to see before accepting the result. You can do this on paper without installing Graphvon or opening a ticket.

The developer’s plan covers newly saved reports. Every planned check passes. Now compare both formats.

| Report | Preview | Export |
|---|---|---|
| Newly saved | EUR | EUR |
| Previous format | EUR | Currency missing |

The analyst could still send someone figures with no currency. Suppose the developer fixes the export. All four cells now show EUR. **What remains unverified?**

Opening the report might have rewritten the file. Keep an untouched copy of each sample. In the reporting application, open each report without saving. Compare its bytes with the copy, then export the report and open the exported file. Record what you see in both views.

These observations cover the two files. Try another currency, such as GBP, to catch a fixed EUR label. Ask the reviewer to check that both views match the saved value and opening leaves the file unchanged. Leave still earlier formats for the records steward to decide.

<a id="existing-project"></a>

## Keep what already works

Give a reviewer the [original request](../method/index.md#preserve-intent) before the plan. Ask which failure each existing check would catch. If both the plan and the review form omit older reports, comparing them will miss the same gap.

Keep the new-report check. Add the earlier sample and the file comparison to the existing review. Record who checks the export. On the next reader change, repeat both cases. You can also [practice spotting a missing step](../work/index.md#missing-action).

<a id="choose-setup"></a>

## Choose your setup

A local note may be enough. To [install Stable 0.6.1](../guide/installation.md), use `graphvon-obtain --stable 0.6.1` with one of these options.

- `--git` selects the method, `pre-commit` and `commit-msg`. It leaves out skills, templates and Codex.
- `--starter` adds two skills and all supplied templates. Codex stays off. Your team chooses which practices to adopt.
- `--profile FILE` uses your [reviewed choices](../integrate/index.md#roles). A shared Git installation requires the supplied pair. For Codex, review the `--codex-settings` inventory and confirm trust separately.

For one Git event, a local handler, materials alone or Codex without Git checks, use [direct adoption](../guide/installation.md#direct). [Verify the selected check](../guide/installation.md#first-check) with a valid case, a refusal and a corrected retry.

For an [Alpha 6 trial](../releases/alpha-0.6.2a6.md), select `--preview 0.6.2a6` and verify the prerelease record, archive, checksum, wheel and return inputs first. [Local project management](../operate/manage.md) is also available in [Alpha 5](../releases/alpha-0.6.2a5.md) and [Alpha 4](../releases/alpha-0.6.2a4.md).

[Alpha 0.6.2a3](../releases/alpha-0.6.2a3.md) requires `--preview 0.6.2a3`. Its [local feedback](../work/feedback.md) is optional. Keep the [earlier Alpha 2 instructions](../releases/alpha-0.6.2a2.md) for that edition. A first installation has no earlier version to restore. For a trial on an existing project, keep your stable installation and its recovery files.
