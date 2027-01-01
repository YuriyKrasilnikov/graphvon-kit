# Try Alpha 0.6.2a3 and return to stable

Use this preview to [compare a successful check with a missed result](../work/feedback.md) and review optional feedback across two consenting projects. Collection and sharing start off. You can run ordinary checks without participating. [Stable 0.6.1](index.md#stable-061) remains the regular choice.

## Verify the exact preview

Wait for the published record for `v0.6.2a3` and all three assets. Follow the [installation guide](../guide/installation.md) to save the full REST response and check the publisher, exact tag, `draft: false` and `prerelease: true`.

- `graphvon-0.6.2a3.tar`
- `graphvon-0.6.2a3.tar.sha256`
- `graphvon-0.6.2a3-py3-none-any.whl`

Verify the archive and checksum against **Verified inputs** before extraction. Check the manifest version, source revision and files. Verify each wheel against the release record and compare the two wheels byte for byte. Stop on any missing or different input.

In Bash at the intended Linux Git root set `python` to the verified Alpha 3 environment's `bin/python`. Set `record` to the saved JSON and `supply` to the directory containing the archive, checksum and compatible dependency wheels. Use absolute paths. Choose one route.

<a id="first-install"></a>

## Start a new installation

Use a single worktree with free default Git hook slots.

```bash
"$python" -I -B -m graphvon.obtain --preview 0.6.2a3 --git \
  --record "$record" --offline "$supply"
```

Review the method, notice and supplied Git pair. If approved, repeat with `--apply` and confirm `apply` on the fresh plan. If a required file is missing from the index, review and stage only approved inputs, then [verify both events](../guide/installation.md#first-check). A new installation creates no earlier Stable pin to restore.

<a id="return"></a>

## Switch from a retained pin and return

Start with a settled Stable 0.6.1 pin, version 2 journal, one worktree, supplied local Git pair and unchanged selection without client registration. Retain both installations, verified records and supplies. Use the same base Python. Pause competing writers and Git events while switching. For other selections, [review the current providers](../guide/maintenance.md#active-provider) first.

```bash
"$python" -I -B -m graphvon.obtain --switch --preview 0.6.2a3 \
  --record "$record" --offline "$supply"
```

Expect the exact preview `0.6.2a3`. The `0.6.2` migration step identifies an installation state. Review the executors and effects. After approval repeat with `--coordinated` and confirm `switch`. After `switched`, check the pin and index. Set `message` to an approved message file's absolute path.

```bash
"$python" -I -B -m graphvon.obtain --check-git --preview 0.6.2a3 --message "$message"
"$python" -I -B -m graphvon.feedback status
```

Check both Git decisions and the separate feedback settings. If the trial includes feedback, [review and stop collection](../work/feedback.md#stop) before returning. Use the same verified Alpha 3 interpreter to preview the return offline.

```bash
"$python" -I -B -m graphvon.obtain --switch --stable 0.6.1
```

Review and approve the return separately with `--coordinated` and `switch`. Verify the retained pin, files and Git events again with `--stable 0.6.1`. A version switch does not recall shared files. If interrupted, [reconcile the pending operation](../operate/interruption.md) before changing direction.

Keep the [Alpha 2 instructions](alpha-0.6.2a2.md) for that release. To finish an eligible interrupted direct transfer to [Alpha 1](active-projects.md#graphvon-062a1-release-notes), use the [separate Alpha 2 recovery client](../guide/maintenance.md#recover-a-direct-client-switch-to-062a1). Keep the original target.
