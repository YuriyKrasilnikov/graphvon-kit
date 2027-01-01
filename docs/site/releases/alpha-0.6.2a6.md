# Evaluate Graphvon 0.6.2a6 and return

Alpha 6 is an opt-in preview. [Stable 0.6.1](index.md#stable-061) remains the regular release. Use [Alpha 5](alpha-0.6.2a5.md) with its own kit if you want the earlier preview.

## Choose a trial

- [Review a project practice](../method/practices.md#review-a-local-practice-decision). Test a required [reservation decision](../integrate/service-review.md#check-a-local-reservation) with the review missing, then with the correct decision. Check a valid independent request too. Feedback collection can stay off.
- [Compare the active providers](../guide/maintenance.md#active-provider). Confirm each command points to the intended installation and repeat after changing the command path. A release number alone cannot tell you which handler ran.
- [Switch and return](#return) from a retained Alpha 5 or Stable 0.6.1 pin. Keep both kits, separate offline supplies and the original environment. Check the actual Git decisions in both directions.

If an older send hook changed a managed Alpha 4 installation, [review the recovery conditions](../operate/interruption.md#managed-cache) before considering any switch. Running a different launcher leaves the affected installation unchanged.

## Verify the release

For Alpha 6 use the full published `v0.6.2a6` REST release record with `draft: false`, `prerelease: true` and the exact files below.

- `graphvon-0.6.2a6.tar`
- `graphvon-0.6.2a6.tar.sha256`
- `graphvon-0.6.2a6-py3-none-any.whl`

[Verify the release](../guide/installation.md) before installation. Match the archive digest, source revision, manifest and both copies of the wheel.

## Install the verified preview launcher

Use a new Bash shell on Linux. Set `supply` to the absolute directory holding all verified release files and approved compatible dependency wheels, including PyYAML `>=6.0.3,<7`. Set `record` to the full release JSON. Follow **Check the delivery before installation** in the verified archive guide to check every listed file and mode. Set `bundle` to that checked extracted directory. Use a trusted Python 3.11 or later and uv. Choose the same base interpreter as the project for a switch.

Set `python_executable` to the base interpreter and `env_dir` to a fresh absolute location outside the checkout and its installations. Confirm the standalone wheel is identical to the verified copy in the bundle.

```bash
set -eu
wheel="$supply/graphvon-0.6.2a6-py3-none-any.whl"
cmp "$wheel" "$bundle/graphvon-0.6.2a6-py3-none-any.whl"
test ! -e "$env_dir"
test ! -L "$env_dir"
uv venv --offline --no-config --no-python-downloads --python "$python_executable" "$env_dir"
python="$env_dir/bin/python"
uv pip install --offline --no-config --no-python-downloads --no-index \
  --find-links "$supply" --python "$python" "$wheel"
uv pip check --offline --no-config --python "$python"
"$python" -I -B -c 'from importlib.metadata import version
print(version("graphvon"))'
```

Require `0.6.2a6` before continuing. The launcher is now available in this environment. The project selection has not changed. Go to the exact receiving Git root for the applicable procedure below.

<a id="first-install"></a>

## Preview a first installation

Use a single Linux worktree with free default Git slots.

```bash
"$python" -I -B -m graphvon.obtain --preview 0.6.2a6 --git \
  --record "$record" --offline "$supply"
```

Check the inputs. After approval, repeat with `--apply`, review the effects and confirm `apply`. [Verify the selected Git events](../guide/installation.md#first-check). A new installation has no earlier pin for a return.

<a id="return"></a>

## Switch from a retained pin

Use a settled Alpha 5 or Stable 0.6.1 pin with the supplied private Git pair, one worktree and the same base Python. Keep the original installation, release files, journal and selection. For a separate send hook, client registration or shared executor, [review all selected providers](../operate/switch.md#full-upgrade) with their owners first. The commands below cover the Git pair alone.

At the original Git root, set `python`, `record` and `supply` to the verified Alpha 6 inputs above. Preview the change.

```bash
"$python" -I -B -m graphvon.obtain --switch --preview 0.6.2a6 \
  --record "$record" --offline "$supply"
```

Check the exact source and target versions, proposed changes and both interpreters. The target must be `0.6.2a6` with `preview: true`. From Alpha 5, the installation state can stay at `["0.6.2"]` even though the package changes. From an intact Alpha 4 pin, the same route can skip the intermediate Alpha 5 package. Verify the original release independently.

Pause competing writers and consumers. After approval, repeat the command with `--coordinated` and enter `switch` only for the reviewed plan. Verify the active pin and [both Git events](../guide/installation.md#first-check). After a lost reply, [reconcile the original switch](../operate/interruption.md) before changing direction.

### Return offline to Alpha 5

Keep the Alpha 6 launcher for the reverse operation. Confirm the original Alpha 5 pin and files are intact. Preview the return without downloading the earlier release.

```bash
"$python" -I -B -m graphvon.obtain --switch --preview 0.6.2a5
```

For an original Stable 0.6.1 pin use `--stable 0.6.1` instead. For an intact Alpha 4 pin use `--preview 0.6.2a4` and check the [older send launcher](../integrate/git.md#send) before any Git operation. Stop if the original selection cannot be verified or the target cannot preserve a required provider.

Review the reverse plan separately. With competing use paused, repeat the chosen return command with `--coordinated` and confirm `switch`. Check the restored version, both Git decisions, the selected files and any separate policies. With optional feedback, [verify the current permissions](../work/feedback.md#stop) for collection and review. Keep earlier observations private.
