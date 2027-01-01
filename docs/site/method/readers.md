# Keep instructions in sync

An analyst follows advice to save an old report before exporting it. The new reader already understands the old format. A needless save can overwrite the very file the analyst wanted to preserve. Fix the advice everywhere readers encounter it.

## Find who owns the fact

Start with the project’s accepted decision about saved formats. In this example, the store reads either `subtitle` or `caption` and supplies one caption to preview and export. Opening alone must preserve the original file. Record which application release implements this behavior and who decides when older formats leave support.

Trace that fact to each reader. Use the project’s existing documents and [selected forms](../integrate/index.md#roles) in Stable 0.6.1, Alpha 0.6.2a2 or Alpha 0.6.2a3. A form supplies a starting point. Check which instructions people actually use.

- **Analyst.** In the guide, ask the reader to open an earlier cost report, check EUR in preview and export it without saving. Show where to report a blank currency. Ask them to retain the original file.
- **Maintainer.** Identify the store’s reading contract, both consumers and the samples that expose a lost caption. Explain when to reconsider the translation rule.
- **Upgrading team.** In the release notes, name the supported starting formats and recovery steps. Link the matching edition from the README and site.

## Follow the published route

Correct the governing source and regenerate any derived pages. Start at the same entry a new reader uses. Check the version selector, links and examples. A working link to the prior edition can still recommend the unnecessary save.

Have someone follow the instructions on the intended build. Compare both outputs and the original bytes. A [staged document check](../guide/installation.md#first-check) can catch a missing required heading. It cannot observe the analyst’s export. After authorized publication, repeat the journey with the reader’s access. Leave publication unconfirmed until then.

<a id="handoff"></a>

## Resume from the last verified effect

Two handoffs both say “Guide updated.” They require different next steps.

- The preview contains the correction. The published link still opens the old guide. Give the site maintainer the affected link, edition and expected destination.
- The published page is correct. The analyst saw EUR in preview, but nobody checked the earlier export. Keep the page and ask the reviewer to check that output.

Recover the current request, decisions, constraints, priority and last observation before resuming. Name the next owner and the condition for proceeding. If a reply was lost, [check what reached the recipient](../integrate/dispatch.md#lost-reply) before repeating anything. Reopen checks affected by a changed source, [review priorities](../work/index.md#priorities) and [reconcile the remaining obligations](../work/completion.md).
