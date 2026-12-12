# Graphvon 0.2.0

**Proposed release.** Graphvon helps a team turn a request into a task, choose project checks and leave a result another contributor can verify.

Use a matching candidate for local evaluation on Linux. Creating files in the project and its Git directory requires `O_TMPFILE` and `linkat` via `/proc/self/fd`. Public release verification is pending.

1. Read the [release notes](../releases/first-release.md) for the proposed bundle and support limits.
2. Follow the [installation guide](../guide/installation.md) to preview changes in a local Git project. The starter offers practices for your project to choose. To fill just one gap, try the first guide copy with approval for both the template and the shared MIT notice.
3. [Recover a missing check, revise a method or resume a task](../guide/maintenance.md). Review what Git tracks before removing the setup so you keep project decisions and working checks.

## How do I know a check ran?

Installing the wheel makes commands available. Check the active Git hooks and the enabled, trusted Codex registration separately. Help output and a `prepared` result from `verify` leave execution unconfirmed.

Try an allowed change and a required refusal. Match each event to the expected handler and its decision, then check what changed. A different check can refuse the same action. If the intended handler was skipped, inspect the result and recover the connection before relying on it.
