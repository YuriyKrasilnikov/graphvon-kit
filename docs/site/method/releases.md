# Choose release stages by risk

A corrected help link and a change to a shared file format need different evidence. Choose each stage for a question whose answer could change your release decision. This guidance comes with Alphas 0.6.2a2 and 0.6.2a3. Your project decides which stages to use and who may publish.

## Start with the cost of a mistake

List the promised outcomes, recipients, supported starting states and required checks from the original request. Identify who can stop the change and restore service and data. Compare the impact of a failure with the cost of waiting.

- **Corrected link.** A direct stable release may suffice. Follow the link from the reader’s entry before and after delivery. Stop if it reaches the wrong edition.
- **Urgent repair.** Reproduce the refusal. Check that the permitted action now works and a prohibited action still stops before any change. If a required check disappears, pause expansion and restore it.

## Test a shared writer in stages

Before the first live write, agree how to recover existing reports and preserve later edits. If a shared writer can affect people outside the trial, use recoverable test data until you can bound that effect.

1. **Alpha.** Can both readers use the saved report? If a save succeeds but the earlier reader loses EUR, stop. Correct the change and repeat the failing case and a valid neighbor.
2. **Beta.** Can independent teams complete the task? Ask one new and one existing team to try. Keep any failed upgrade open even if first use succeeds.
3. **Release candidate (RC).** Which exact build is ready? Verify the revision, files, digests, configuration and recovery with both readers. Recheck affected claims if the final files change.
4. **Limited rollout.** Agree the group, observation period and stop signal. Check a recipient and a neighboring consumer. On missing currency, halt affected writes and verify recovery with both readers.

[Check every promised recipient](../work/completion.md#before-delivery) before declaring delivery complete. For the kit itself, [compare the available releases](../releases/index.md).

<a id="measure"></a>

## Decide whether a stage helped

Define a production deployment for one service. Count it once, using the same sources, time zone and comparable periods. A download leaves deployment unknown.

Track the DORA measures that apply to this service.

- **Deployment frequency** counts deployments per period.
- **Change lead time** runs from commit to production deployment.
- **Change fail rate** divides deployments requiring immediate intervention by all deployments.
- **Failed deployment recovery time** runs from failure to verified recovery. Keep unresolved cases visible.
- **Deployment rework rate** divides unplanned deployments caused by production incidents by all deployments.

Show counts and denominators. With no deployments, both rates are undefined. Without an observed failure, there is no recovery duration. Keep missing data unknown.

Record which stage caught the currency loss. [Measure effort and time to acceptance separately](../work/learning.md#cost). If two stages repeated the same check under identical conditions, [try reusing its evidence](practices.md#improve) on a comparable change. Restore the check if coverage falls.
