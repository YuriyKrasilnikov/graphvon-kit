# Evaluate Graphvon 0.6.2a5 and return

Alpha 5 is a preview. [Stable 0.6.1](index.md#stable-061) remains the regular release. For the previous preview, use [Alpha 4](alpha-0.6.2a4.md) with its own instructions.

For a trial of [Alpha 6](alpha-0.6.2a6.md#return) from a retained Alpha 5 pin, use the verified Alpha 6 launcher for both directions. Keep the Alpha 5 record, package and original environment for the return. The commands below target Alpha 5.

## Check the starting installation

Before a trial, identify the [active providers](../guide/maintenance.md#active-provider), the operating system account and the retained release. A previous `pre-push` hook can write bytecode inside a managed environment. If its integrity check already fails, [preserve the installation and recovery records](../operate/interruption.md#managed-cache). Deleting a cache cannot reproduce an earlier directory identity.

For Alpha 5 use the full published `v0.6.2a5` REST release record with `draft: false`, `prerelease: true` and the exact files below.

- `graphvon-0.6.2a5.tar`
- `graphvon-0.6.2a5.tar.sha256`
- `graphvon-0.6.2a5-py3-none-any.whl`

[Verify the release](../guide/installation.md) before installation. Match the archive digest, source revision, manifest and both copies of the wheel.

## Install the verified preview launcher

Use a new Bash shell on Linux. Set `supply` to the absolute directory holding all verified release files and approved compatible dependency wheels, including PyYAML `>=6.0.3,<7`. Set `record` to the full release JSON. Follow **Check the delivery before installation** in the verified archive guide to check every listed file and mode. Set `bundle` to that checked extracted directory. Use a trusted Python 3.11 or later and uv. Choose the same base interpreter as the project for a switch.

Set `python_executable` to the base interpreter and `env_dir` to a fresh absolute location outside the checkout and its installations. Confirm the standalone wheel is identical to the verified copy in the bundle.

```bash
set -eu
wheel="$supply/graphvon-0.6.2a5-py3-none-any.whl"
cmp "$wheel" "$bundle/graphvon-0.6.2a5-py3-none-any.whl"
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

Require `0.6.2a5` before continuing. The launcher is now available in this environment. The project selection has not changed. Go to the exact receiving Git root for the applicable procedure below.

<a id="first-install"></a>

## Preview a first installation

Use a single Linux worktree with free default Git slots.

```bash
"$python" -I -B -m graphvon.obtain --preview 0.6.2a5 --git \
  --record "$record" --offline "$supply"
```

Check the inputs. After approval, repeat with `--apply`, review the effects and confirm `apply`. [Verify the selected Git events](../guide/installation.md#first-check). A new installation has no earlier pin for a return.

<a id="return"></a>

## Switch from a retained pin

For a settled Stable 0.6.1 or Alpha 4 pin with just the supplied private Git pair, keep the original installation, record, journal, selection and base Python. This example excludes a separately installed pre-push handler. Review other providers with their owners first. A switch or a full upgrade can refuse an incompatible return. Pause conflicting writers and events.

```bash
"$python" -I -B -m graphvon.obtain --switch --preview 0.6.2a5 \
  --record "$record" --offline "$supply"
```

Check the exact target, channel and planned effects. After approval repeat with `--coordinated` and confirm `switch`. Verify each selected role. Observe the actual event, record the decision and check the installation again. Compare [the installed version and actual observations](../operate/manage.md) separately.

Before returning, inspect the retained supply and [review feedback and consent](../work/feedback.md#stop) if used. For an original Alpha 4 pin, preview the return with the Alpha 5 interpreter.

```bash
"$python" -I -B -m graphvon.obtain --switch --preview 0.6.2a4
```

For an original Stable 0.6.1 pin, use `--stable 0.6.1` instead. Approve a return separately. Confirm the restored selection, send policy, actual Git decisions and installation integrity. An older launcher can reintroduce the [bytecode issue](../integrate/git.md#send). Stop if a required provider cannot work with the retained release.

## Return with a separately installed send hook

The simple return above assumes only the supplied Git pair. For a healthy retained Alpha 4 pin with an active Alpha 5 `pre-push` hook, check with the send owner whether the newer sender may remain. The earlier release cannot take over the new launcher safely. An ordinary switch can also refuse a separate send hook.

Use the independently verified Alpha 5 interpreter. Set `a4_record` and `a4_supply` to the original verified Alpha 4 record and supply. Set `requirements` to the project's independent inventory, including the send role and all required cases. Keep both installations and use absolute paths. Preview at the original Git root.

```bash
"$python" -I -B -m graphvon.obtain --full-upgrade --preview 0.6.2a4 \
  --record "$a4_record" --offline "$a4_supply" --requirements "$requirements"
```

Proceed only if the owner accepts the split and the plan preserves the sender. Pause competing use, repeat with `--coordinated` and confirm `upgrade`. Leave out `--push-owner`. This route can return exit 1 and `upgrade pending`. Check the actual selection. The pin may be on Alpha 4 while `pre-push` stays on Alpha 5 with `matches_target: false`. Keep the outstanding role visible.

Verify the permitted and refused operations under the retained policy, then check both installations again. Preserve both until the remaining consumers have an approved route. This return requires an intact earlier pin. It cannot restore a damaged installation.
