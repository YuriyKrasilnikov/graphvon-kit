# Graphvon direct archive

The tar file contains one wheel, the base method, two skills, documentation
templates, Git and Codex integrations, guides and notices. Use a local Linux
Git checkout without Git directory overrides, Bash, tar, uv and a chosen
Python 3.11 or later. For new files, Python and both destination filesystems
(project and Git directory) must support `O_TMPFILE` and `linkat` through
`/proc/self/fd`. Use the Codex CLI for the client checks. Installation
needs access to a compatible PyYAML distribution (`>=6.0.3,<7`) from your
approved dependency source or cache. No Graphvon checkout is needed for use.

## Check the delivery before installation

Get the expected archive SHA-256, version and full source revision from a trusted
release record. A checksum delivered alongside an unknown archive cannot
establish its origin. In a fresh Bash shell set `archive`, `python_executable`,
`bundle` and `candidate_env` to absolute paths. Use two separate, unused
directories outside the project for the last two. Set `expected_sha256` to
the recorded lowercase hex digest. Stop on any failure.

```bash
set -eu
actual=$("$python_executable" -I -B -c 'import hashlib, sys
with open(sys.argv[1], "rb") as f:
    print(hashlib.file_digest(f, "sha256").hexdigest())' "$archive")
test "$actual" = "$expected_sha256"
mkdir "$bundle"
(
    umask 022
    tar -xf "$archive" -C "$bundle"
)
cat "$bundle/manifest.json"
```

Compare `version` and `revision` with the release record. In format 1 each file
other than the manifest has one path relative to this directory, a SHA-256
and an integer permission mode. The Git hooks have mode 493 (0755) and other
files have mode 420 (0644). Companion files retain their source paths.
`build.inputs` lists the sources of the wheel. Check `components` and read
the applicable files in `notices` before using each component. All seven
companion groups use the root `LICENSE`. The Python package carries the
same MIT terms in `src/graphvon/LICENSE`. Retain the notice with copies or
substantial portions, including adapted templates and embedded hooks.
When supplying files, setup copies the bundle's `LICENSE` to
`.graphvon/GRAPHVON-LICENSE` and preserves your project's own license.
Removal deliberately retains the Graphvon notice even when untracked.
Keep it with any transferred material you retain or distribute.

The builder can include supplemental notices. This setup profile blocks
automatic copying from such an archive even after review. Ask the release
maintainer for a checked bundle whose companions need only the shared MIT
notice. Preserve all required notices in the original archive.

```bash
wheel=$("$python_executable" -I -B - "$bundle" <<'PY'
import hashlib, json, stat, sys
from pathlib import Path

root = Path(sys.argv[1])
manifest = json.loads((root / "manifest.json").read_bytes())
paths = [entry["path"] for entry in manifest["files"]]
actual = sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                if not p.is_dir() and p != root / "manifest.json")
if manifest["format"] != 1 or paths != actual:
    raise SystemExit("Unexpected format or extracted files")
for entry in manifest["files"]:
    path = root / entry["path"]
    if (not path.is_file() or path.is_symlink()
            or stat.S_IMODE(path.stat().st_mode) != entry["mode"]
            or hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]):
        raise SystemExit(f"Check failed for {path}")
if manifest["wheel"] not in paths or Path(manifest["wheel"]).name != manifest["wheel"]:
    raise SystemExit("Missing wheel at bundle root")
print(root / manifest["wheel"])
PY
)
```

## Install and preview

Use the checked wheel from the extracted archive. Keep any working
installation available. Use a fresh environment for each attempt. Add
`--offline` to uv commands when the required inputs are
available locally.

```bash
test ! -e "$candidate_env"
test ! -L "$candidate_env"
uv venv --no-config --no-python-downloads --python "$python_executable" "$candidate_env"
python="$candidate_env/bin/python"
uv pip install --no-config --no-python-downloads --python "$python" "$wheel"
uv pip check --no-config --no-python-downloads --python "$python"
uv pip freeze --no-config --no-python-downloads --python "$python"
"$python" -I -B -c 'import graphvon.adopt, sys
from importlib.metadata import version
print(sys.executable, sys.version, graphvon.adopt.__file__, version("graphvon"))'
```

Each console launcher starts Python again. Its absolute path selects the
executable, but an inherited `PYTHONPATH` can still select a different copy
of Graphvon. Use the following environment for each direct command. It
clears interpreter and import path overrides, excludes the user site and
script directory from imports, and disables bytecode writes for that call.

```bash
for name in graphvon-preflight graphvon-issue graphvon-draft graphvon-evidence graphvon-push
do
    env -u PYTHONHOME -u PYTHONPATH PYTHONNOUSERSITE=1 PYTHONSAFEPATH=1 \
        PYTHONDONTWRITEBYTECODE=1 "$candidate_env/bin/$name" --help
done
```

Keep the interpreter, resolved dependencies, wheel digest and archive digest
with your installation record. Confirm the module loads from the selected
environment and its version agrees with the manifest. Set `project` to the
absolute root of the Git project you want to inspect.

```bash
cd "$project"
"$python" -I -B -m graphvon.adopt plan --bundle "$bundle"
```

Compare the files, caches, index, hooks, settings and trust with their starting state.
Preview should leave them unchanged. This preview omits the Codex inventory,
so check for a blocked registration even if the command succeeds.

### Try the starter in a new project

Use one worktree with ordinary files, free default Git hook slots and no
existing Codex bindings to reconcile. This example assumes only the user
and project hook files apply. For other setups, inspect the installed help
for `--profile` and `--codex-settings` and review local equivalents first.
To defer Codex registration, select `"codex":false` in a version 1 profile
before setup and use that profile throughout.

```bash
"$python" -I -B -m graphvon.adopt --help
```

Confirm the selected Codex home. Set `settings` to an unused absolute file
path in a private directory outside the checkout. The project hook file is
read directly. The inventory names the user hook file even when absent.

```bash
(
    umask 077
    set -C
    "$python" -I -B - > "$settings" <<'PY'
import json, os
from pathlib import Path
home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
if not home.is_absolute():
    raise SystemExit("Check the Codex home")
print(json.dumps({"version": 1, "settings": {"user": str(home / "hooks.json")}, "reviewed": []}))
PY
)
inputs=(--bundle "$bundle" --codex-settings "$settings")
"$python" -I -B -m graphvon.adopt plan "${inputs[@]}"
```

Review the release, method, targets, owners, prerequisites and recovery
records. Resolve blocked or unmapped items before continuing. Only after
approval of the entire selection, enter the latest `plan_id` below. For
partial approval, add `--only` for each approved item and its required
prerequisites, including `--only license` for initial copies that require it.
Keep the supplied Git pair together.

```bash
read -r -p 'Approved plan_id> ' plan_id &&
"$python" -I -B -m graphvon.adopt apply "${inputs[@]}" --plan "$plan_id"
```

Inspect the results and files. After an interruption or incomplete change,
inspect current state and preview again before retrying. Keep the bundle
and inputs for recovery. For an approved removal use the same interpreter
and inputs with `remove` and pass the current `removal_id` to `--plan`.
After a full starter setup, compare the transferred notice with its source.
Verification covers the full selection, including omitted items.

```bash
"$python" -I -B -c 'import sys
from pathlib import Path
if Path(".graphvon/GRAPHVON-LICENSE").read_bytes() != (Path(sys.argv[1]) / "LICENSE").read_bytes():
    raise SystemExit("Graphvon notice mismatch")' "$bundle"
"$python" -I -B -m graphvon.adopt verify "${inputs[@]}"
```

Check for gaps. Inspect the effective Git hooks and their interpreter.
In a fresh Codex session check the skill sources and use `/hooks` to review
the `graphvon.ai_docs` documentation handler for native `apply_patch`.
Decide trust separately. Keep any assignment check such as
`graphvon-preflight` in force and verify its actual decision independently.
Only the authorized issuer can grant an assignment.

Before the first commit, review the index. Include the selected method,
required templates and `.graphvon/GRAPHVON-LICENSE` with the supplied
material. Inspect `.codex/hooks.json` separately for local interpreter paths
and project bindings. Review any shared registration with its owner.

For a first task, use `graphvon-adopt` to select a project rule and
`graphvon-documentation` to describe a change and check the document.
After activation, record which Git hooks and Codex handler actually ran,
their interpreter and module origins, decisions and resulting writes.
In a disposable copy repeat with a required template missing. Confirm the
check identifies it. A missing invocation leaves that check open.

### Change the installed method

Before editing a supplied method, preview removal with the original inputs.
Check that the unchanged method is staged, matches any copy in `HEAD` and
shows `hand off to project`. Review the same conditions for supplied skills
and templates you want to keep. Untracked supplied copies can be removed.
Project files stay in place. Local changes can block removal.

If Git records the supplied Codex registration, reconcile it with the hook
owner before withdrawing prerequisites. A local extension can be restored
when Git still records the original project file. Keep required checks in
force and ask their owners for an approved transition if needed.

After approved removal, confirm the handoff before editing. Select the
revised project method, preview again, then apply with fresh approval.
Verify the setup and repeat the allowed and refused examples.

## Build and check a candidate

Maintainers work from a clean checkout of the selected commit. Check the
intended audience, attribution, terms and redistribution rights of each
component, including the README used in wheel metadata. Resolve missing
rights before assembly. The builder checks presence and bytes. A file name or
command argument cannot decide whether terms apply.

Select `LICENSE` for every companion group. For additional reviewed, tracked
notices, repeat `--notice` with the relevant component and path, for example
`--notice method=docs/method/NOTICE` if that file applies. Use `LICENSE`,
`NOTICE` or `COPYING`, optionally ending in `.md` or `.txt`, at the root, in
`release/` or alongside that component. Both Git hooks must be executable
in the commit.
Set `python_executable` to the chosen absolute interpreter and `artifact_dir`
to a new directory under an existing parent outside the checkout.

```bash
notices=(
    --notice guides=LICENSE --notice method=LICENSE --notice adopt=LICENSE
    --notice documentation=LICENSE --notice templates=LICENSE
    --notice git=LICENSE --notice codex=LICENSE
)
"$python_executable" -I -B release/build.py "${notices[@]}" build --out-dir "$artifact_dir"
```

The builder stages the selected inputs in a temporary directory, runs
`uv build --wheel` with the chosen interpreter and writes `graphvon-<version>.tar` and
its separate `.tar.sha256` file. The version comes from `pyproject.toml`.
Use a setuptools backend that includes the root `LICENSE` as
`licenses/LICENSE` in the wheel's dist-info directory and lists it in
`License-File`. The Python notice remains in `graphvon/LICENSE`. With the backend cached,
add `--offline` after `build`. Retain the exact interpreter, uv, backend and
dependency versions and their sources. To repeat a build, put
`setuptools==<recorded version>` in a constraints file outside the checkout
and pass `--build-constraints "$constraints"` after `build`. Use the version
from `build.backend` in the manifest. Compare both archive digests under
the same conditions. Never reuse a published version for different bytes.

Set `archive` and `expected_sha256` to the selected tar path and recorded
digest. From the same revision with the recorded toolchain and notices run
the source comparison and offline build tests.

```bash
"$python_executable" -I -B release/build.py "${notices[@]}" verify "$archive" --sha256 "$expected_sha256"
"$python_executable" -I -B tests/test_release.py
```

Repeat extraction and isolated installation above. From the selected source
checkout run both suites against that exact environment.

```bash
GRAPHVON_TEST_WHEEL="$wheel" "$python" -I -B tests/test_distribution.py -v
"$python" -I -B tests/test_preflight_contract.py -v
```

The distribution suite checks installed bytes, imports and metadata. It
traces all five launchers with competing packages in a disposable Git
project and on `PYTHONPATH`. It checks that each command and the separate
preview leave the tree unchanged, including bytecode caches.
The preflight suite uses controlled source observations. A skip
leaves verification pending. A source change, including a README edit, needs
a new build and the affected checks again. Have a separate recipient repeat
installation and first use with only the archive, release record and declared
prerequisites. Record the actual platforms and results before claiming support.

## Recover a selection

1. Retain a working environment, its checked archive, dependency versions and
   interpreter. Record the absolute commands and the actual client selections.
2. Rehearse interruption only in a new disposable environment. After a failed
   or uncertain install, wait for the process to settle. Inspect its `bin`
   directory, interpreter and `uv pip freeze` and `uv pip check` results for
   that exact interpreter before retrying. Keep an incomplete environment
   out of use.
3. Reselect the retained environment. If it needs rebuilding, install its
   retained wheel into another new environment with the recorded dependencies.
   Verify the five commands, module origins and affected client and Git
   handlers against that selection.
4. Retry the candidate in a fresh directory and repeat the same checks before
   selecting it. Compare the shell and each client separately. Restoring an
   environment cannot restore project approval, trust or an assignment.
