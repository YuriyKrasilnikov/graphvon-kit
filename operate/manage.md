# Manage selected projects from one account

You need to change two checkouts, leave a third untouched and find out which checks still need attention. [Alpha 4](../releases/alpha-0.6.2a4.md) introduced a local catalogue for this task. The catalogue records the choices each checkout makes. Confirm installed versions and active providers in the checkouts themselves.

Use a verified [Alpha 6](../releases/alpha-0.6.2a6.md) environment for this group trial. In Bash, set `python` to its absolute `bin/python` path. The examples use one local OS account. Keep its plans, paths and results private. No server or network discovery is required.

```bash
manage=("$python" -I -B -m graphvon.manage)
"${manage[@]}" --help
```

You can also use `graphvon-obtain manage` from the same verified environment.

## Choose what each checkout permits

For this example use two independent, settled Stable 0.6.1 pins with the supplied local Git pair. Set `first` and `second` to their absolute Git roots. Check the [effective providers](../guide/maintenance.md#active-provider) and retain the recovery inputs. Start with the approval of each project owner. Choose unique names for this account and a group with no other members.

```bash
(cd "$first" && "${manage[@]}" register first --group trial --allow status --allow update)
(cd "$second" && "${manage[@]}" register second --group trial --allow status --allow update)
"${manage[@]}" list
"${manage[@]}" status --group trial
```

Start with `projects` in the status response. Compare `version` with `recorded_version` and the entries under `components`. A missing installation and an unobserved check need different follow-up. For `partial`, review `pending` and `coverage_gaps` before drawing conclusions. A changed selection can leave an existing client on its older version.

Registering without grants gives no permissions. Use only `--allow status` for a read-only neighbor. Use `--channel stable` to restrict a checkout to stable targets. Repeating registration replaces the choices and invalidates earlier plans. Repeat the channel, groups, grants and optional file paths you intend to keep. A replaced checkout needs a fresh review at the original location.

The example grants an update of the selected release. For a [full upgrade](switch.md#full-upgrade), supply the reviewed inventory with `--requirements` at registration. Use `--observations` for evidence on the same inputs and `--codex-settings` where the client inventory applies. Use absolute paths. Coordinate shared Git resources with their owners. Review the exact affected membership and authority for `shared` or `push` before granting either. Resolve a conflict in a shared component before changing it.

### Inspect without granting an update

For an existing registration, check `list` and the project's decision first. Retain its grant choices. To inspect a registered checkout named `first` with status access, run

```bash
"${manage[@]}" status --name first
```

Use `feedback --name first` only with the [separate permissions](#read-only-authorized-feedback). These commands leave the selected release in place. Neither grant authorizes an update. The `plan` command also requires `update` and can prepare inputs and save a plan. There is no separate `plan` or `change` grant. If permission covers inspection only, stop after the inventory and leave the next action with the owner.

If the owner authorizes management of updates, repeat registration from the target root with the complete approved settings and `--allow update`. Review the replacement before using it. Keep grants for shared changes and pre-push separate. Even with update access, a plan alone authorizes no application.

### Verify a direct installation

For a direct setup the project can register its original absolute `--from-bundle`, `--from-record`, `--from-python` and `--profile` inputs with `--allow status`. Include applicable client settings and shared Git inputs. A pinned checkout uses its current pin and retained selection. A request for status alone requires no new permission to update or read feedback.

Since Alpha 5, `installation` identifies the verified `direct` or `pinned` setup. The fields `version` and `preview` describe the release the manager could verify. `recorded_version` is what the journal says. On Alpha 4, a direct installation can have `version: null` even when the journal names its release. A missing or conflicting input needs investigation. Compare the bundle with the independent release record and the installed interpreter before concluding that either is correct.

`publication` gives a separate result. `reviewed` means the local kit agrees with the release identity known to this manager. A locally checked kit without that reference can show `unconfirmed` with `pending.publication`. If the journal differs, inspect `pending.journal` before relying on the version. If the source cannot be verified, keep the active version unknown.

When checking commands on `PATH`, compare each launcher with its selected interpreter. Alpha 6 can reuse a provider reading within one snapshot for the same absolute interpreter path. It still checks each launcher. Inspect again after changing the path or provider.

A confirmed kit can still lack evidence of automatic execution. Missing requirements can yield `partial`. When only execution evidence is missing, the project can be `unobserved`. For `degraded`, resolve the missing or conflicting inputs first. Inspect `components`, `pending` and `coverage_gaps`. For each role distinguish `matches_target` from `observed`. Check the relevant events in both existing and fresh client sessions. A trusted definition or a successful manual invocation cannot fill those gaps. An available feedback summary tells you only that the summary was readable.

## Inspect the plan before acting

Once you have the verified Alpha 6 supply, set `record` to its full REST release JSON and `supply` to its offline directory. Use absolute paths. Preview may prepare private files.

```bash
"${manage[@]}" plan --group trial --preview 0.6.2a6 \
  --record "$record" --offline "$supply" --strict
```

Without a selector, `plan` uses the registered current root. The `status` and `feedback` commands default to all registrations. Select one scope with `--here`, repeated `--name` options, `--group` or `--all`.

Review the target release, membership and each row in `projects`. For example, if `second` permits only stable targets, leave its selection intact. With `--strict`, a held member prevents the group from starting. Without it, ready independent members can proceed. If a later operation fails, earlier effects may remain in place.

After approval set `plan_id` to the exact returned value. Pause competing writers and dependent events.

```bash
"${manage[@]}" apply "$plan_id" --coordinated
"${manage[@]}" show "$plan_id"
```

## Handle an interruption or return

Keep the original plan ID, pins, installation journals and group records. If a reply is lost, request `pause "$plan_id"` to stop new work at a safe boundary. Inspect `show "$plan_id"` and the [actual installation](interruption.md). A write may already have taken effect. Confirm that the previous writer stopped before authorizing continuation.

### Resume a change to a shared Git pair

A transfer can stop while a member is temporarily out of the pair. The pair can also finish switching before the manager records the result. In either case, keep both installations in place. Use the original plan only if the same checkouts, participants, grants, target release and approved transfer still apply.

```bash
"${manage[@]}" resume "$plan_id" --coordinated
"${manage[@]}" show "$plan_id"
```

The manager checks the original writer's transfer first. It can finish the interrupted step or recognize a completed handoff and continue the remaining local changes. A matching interpreter path alone cannot identify the original operation. If an older journal lacks the necessary link or belongs to another plan, leave it intact. Have the installation owner reconcile the records and current membership before reviewing a new plan.

Check every selected pin, the common pair's membership and both Git handlers. Verify that unselected neighbors retain their earlier behavior. Read each row in `projects` even when another member succeeded. For `unknown`, establish the effect before any repeat. A `pending` result can mean that activation succeeded but required observations are missing. In that case, [observe the selected roles](switch.md#full-upgrade) in the relevant sessions. Repeating the update cannot supply those observations.

### Return to a retained version

For a return, select just the checkouts that switched. If only the first changed and still has its 0.6.1 pin, preview the return with the same Alpha 6 manager.

```bash
"${manage[@]}" plan --name first --stable 0.6.1
```

Confirm the retained target and review the reverse change separately. Use the new plan ID for `apply` and `show`. Verify each restored role. Run `detach` from a registered root to end its participation. Installation removal has a [separate procedure](withdraw.md).

## Read only authorized feedback

Collection stays off by default. Confirm both the [project's live review grant](../work/feedback.md) and its separate `--allow feedback` choice. The original feedback `review` command still needs permission from every selected project. Detaching a registration leaves that separate grant in place. Use `revoke` there to end live feedback review.

For a checkout using [Alpha 3](../releases/alpha-0.6.2a3.md), [Alpha 4](../releases/alpha-0.6.2a4.md) or [Alpha 5](../releases/alpha-0.6.2a5.md), set `--feedback-python` at registration to the absolute path of that environment's `bin/python`. Keep the isolated environment outside Git. Its executable and the running Alpha 6 manager must use the same underlying Linux Python executable. Matching version numbers alone are insufficient.

Keep the verified `bundle` directory for that release beside its virtual environment, outside the checkout. If that directory is absent, the manager looks for the matching bundle in the direct installation's registration. Supply `--from-bundle` together with its `--from-record` and `--profile` for that route.

Since Alpha 5, an available project row includes `capacity`, `recording_coverage` and `judgments` alongside its summary. For each version, `incomplete` in `recording_coverage` marks a gap in the same local snapshot. Otherwise coverage remains `unknown`. The separate `summary.incomplete` flag can also reflect missing timings or an empty history.

With an Alpha 5 reader, the Alpha 6 manager can report `events_with_notes`, `events_without_notes` and `mixed_events` for the observed records. With linked notes from an Alpha 3 or 4 reader, these counts can be null. Keep missing values unknown. If a review loses consent, discard its summary and related counts.

After a change of interpreter, profile or journal, check the local feedback status again. Keep earlier observations private. To end permission explicitly, use `revoke` for live review or `disable` for both collection and review. Resume only on the project's current decision. Review retained records before `enable`, and use `grant` only for a separately approved review. Confirm both choices again on return. Registration grants and the project's own feedback choices remain independent.

<a id="if-an-alpha-3-reader-stops-responding"></a>

### If an Alpha 3, 4 or 5 reader stops responding

Verify the registration's feedback permission, enabled collection and a current review grant for each source. If one source changes or withdraws permission, keep its summary unavailable and check the other authorized results separately.

The manager allows 15 seconds for the first response, for each confirmation and for normal exit, separately. This limit applies only to waits for the earlier client. It leaves local readers and installation changes unaffected. The entire group request can take longer.

The earlier reader must exit successfully before the group displays its result. If a reply or shutdown times out, the reader exits with a nonzero code, or the wait setting is invalid, expect `unavailable` without a summary for that project. Other authorized results remain available in the `partial` response with exit code 1. Missing observations stay unknown. Access is checked again before output. Do not reuse an earlier response after withdrawal.

Verify the original interpreter, bundle and current grants before retrying. To allow a slower reader more time for just one request, set `GRAPHVON_FEEDBACK_WAIT_SECONDS` to a finite value from `0.001` through `2147483.647` seconds. For example, use 30 seconds per wait.

```bash
GRAPHVON_FEEDBACK_WAIT_SECONDS=30 "${manage[@]}" feedback --group trial
```
