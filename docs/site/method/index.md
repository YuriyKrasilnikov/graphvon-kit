# How Graphvon works

An analyst opens a saved cost report. The preview shows EUR. The export shows a number with no currency. How could every planned check pass? A plan covering only newly saved reports would miss the older format.

You can [try the method on one task](../start/index.md#first-task) with an existing work record. Your application opens and exports the report. Graphvon helps you decide what to check and which claims the observations support.

## Ask seven questions

The starter method in Stable 0.6.1, Alpha 0.6.2a2 and Alpha 0.6.2a3 gives each question a name. Its suggested practices start as `proposed`. Your project decides [which practices to use](practices.md).

- **Task.** What must the analyst receive?
- **Continuity.** What must stay true across all parts of the change?
- **Architecture.** Who owns the saved data, and how could we test a different design?
- **Readers.** Whose instructions change?
- **Evidence.** Which observation distinguishes success from a plausible mistake?
- **Delivery.** What reached the analyst, and what remains open?
- **Maintenance.** On which later task will we check whether our new practice helped?

<a id="preserve-intent"></a>

## Preserve the original request

Keep the analyst’s request available alongside the plan. Record the source of each clarification, its scope and who can change it. Keep any required investigation method, limits and priorities visible when assigning a smaller task.

Here the analyst needs both the previous and current formats to retain currency in preview and export. Opening a file must leave its bytes unchanged. Starting with the current format is a scheduling choice. Promising support only for that format changes the request. Ask the records steward about still older files while the two agreed cases proceed.

<a id="independent-obligations"></a>

## Recover obligations independently

Give a reviewer the request before the plan. Ask them to write down the expected results, then [compare the list with the handoff](../work/completion.md).

| Saved field | Preview | Export |
| --- | --- | --- |
| Earlier `subtitle` | EUR | EUR |
| Current `caption` | EUR | EUR |

Compare the original bytes after opening each file. If both plan and report omit the earlier file, comparing just those two records hides the defect. A reviewer must also judge whether the examples cover the promise. Keep acceptance open if even one cell fails.

<a id="shared-conditions"></a>

## Keep shared conditions across a split

The report store could translate both fields on read. A one-time conversion would need a backup and recovery plan. For this task, reading both formats preserves the original files.

Have both consumers ask the store for the caption. Change its answer in a controlled test while keeping the saved bytes fixed. If export still shows the old value, trace the call and any raw file reads. A correct display can hide a second read too.

[Prepare samples and draft instructions in parallel](../work/index.md#priorities). Verify [the instructions](readers.md) against the resulting build. If the writer changes too, [choose a release route](releases.md) that tests older readers.
