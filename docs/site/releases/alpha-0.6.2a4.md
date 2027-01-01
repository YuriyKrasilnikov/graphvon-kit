# Evaluate Graphvon 0.6.2a4 and return

Alpha 4 is a published preview for managing local projects under one account. [Stable 0.6.1](index.md#stable-061) remains the regular choice. For the earlier feedback trial, follow the [Alpha 3 instructions](alpha-0.6.2a3.md).

## Establish availability first

Use the published `v0.6.2a4` release record and all three matching files. Stop if the record is a draft or any file is missing.

- `graphvon-0.6.2a4.tar`
- `graphvon-0.6.2a4.tar.sha256`
- `graphvon-0.6.2a4-py3-none-any.whl`

Follow the [installation guide](../guide/installation.md) to confirm the publisher, full REST response, exact tag, `draft: false` and `prerelease: true`. Verify the archive digest before extraction. Match the manifest, source revision, files and both copies of the wheel to that record.

Use Bash at the intended Linux Git root. Set `python` to the absolute path of the verified Alpha 4 environment's `bin/python`, `record` to the release JSON and `supply` to the offline directory containing the archive, checksum and compatible dependencies.

**Before using an older send hook**, [check how it starts Python](../integrate/git.md#send). If its managed environment has already changed, [inspect the installation](../operate/interruption.md#managed-cache) before switching.

<a id="first-install"></a>

## Preview a new installation

For a single worktree with free default Git slots, preview the method and supplied Git pair.

```bash
"$python" -I -B -m graphvon.obtain --preview 0.6.2a4 --git \
  --record "$record" --offline "$supply"
```

Review the project, files and interpreters. After approval, repeat with `--apply` and confirm the reviewed plan. [Observe the selected checks](../guide/installation.md#first-check). A new installation has no earlier pin for a return.

<a id="return"></a>

## Try a switch from a stable pin

Keep the settled 0.6.1 pin and environment. For a trial from a settled Alpha 3 pin, retain the original 0.6.2a3 installation and use `--preview 0.6.2a3` as the return target. Use the Alpha 4 interpreter and Alpha 4 supply for the forward switch in both cases. This example assumes the supplied Git pair, one worktree and the same Linux base Python. Pause competing changes.

```bash
"$python" -I -B -m graphvon.obtain --switch --preview 0.6.2a4 \
  --record "$record" --offline "$supply"
```

Verify the exact preview target. The migration state `0.6.2` identifies a data format. Review the effects and repeat with `--coordinated` only after approval. Confirm `switch` for that plan. Verify the actual checks. Try [one local registration](../operate/manage.md) and inspect the active providers. You can leave feedback collection off.

For an offline return when you started from Stable 0.6.1, preview the retained selection with the Alpha 4 interpreter.

```bash
"$python" -I -B -m graphvon.obtain --switch --stable 0.6.1
```

Confirm the return separately and check the original files, selected interpreters and actual events again. If the first change is unresolved, [inspect the interrupted operation](../operate/interruption.md) before changing direction.
