# Graphvon 0.3.0 direct archive

Use this guide with the [overview](../README.md) and the verified record for this exact installation tar. It contains one wheel, the base method, two skills, documentation templates, Git and Codex integrations, guides and notices. Use a local Linux Git checkout without Git directory overrides, Bash, tar, sha256sum, cmp, uv and Python 3.11 or later. Use the Codex CLI for client checks. No Graphvon checkout is needed.

For the public 0.2.0 release use its own verified inputs, tar and enclosed guide. It requires `O_TMPFILE` and `linkat` via `/proc/self/fd` on both destinations. Keep its environment, checkout and version 1 journal intact while trying a new setup elsewhere.

## Check storage and coordinate writers

Check both the project and the directory reported by `git rev-parse --git-dir`.
Use local storage with reliable file identity and change times, ordinary
single-link files, permissions, directory locking, file and directory sync,
and same-directory replacement. New names need exclusive hard linking.
Graphvon first tries `O_TMPFILE` and uses `linkat` on the open descriptor through
`/proc/self/fd`. Where unnamed creation is unavailable it prepares an
exclusive random file beside the destination, flushes the complete bytes
and mode, links it to the free name and releases its own staging name.
Some filesystems finalize the change time or expose a replacement only
after the last staging descriptor closes. Setup then syncs the directory
and checks the destination against the prepared file before recording
the resulting change time.
A publication error stops the attempt. The two locations can use different
routes. Preview makes no test writes and cannot establish mount support.

On 9p (v9fs), the public 0.2.0 installer can complete `plan` yet report
`Outcome unknown` for the first notice when unnamed creation is unavailable.
Preserve the checkout, any journal and notice, and the matching environment,
bundle and inputs. Check the installed version and module path in that
environment and match the full source revision and archive and wheel
SHA-256 values to its release record. An unknown result alone cannot
identify the cause.

Use one operator for the private journal and staging names. Pause editors,
sync tools, Git changes and other writers of the affected files, directories
and settings from the final preview through readback, or have every writer
take the same exclusive `flock` on the checkout's Git directory for its
whole operation. Keep unrelated work intact. Wait for a running change to
settle before interpreting a preview. The lock only coordinates participants.
A final comparison cannot prevent an independent writer changing a name
between the comparison and replacement or deletion.

Pass `--coordinated` only after arranging that window. It confirms the
operator's decision for extending an existing settings file, deletion,
restoration and directory cleanup. It cannot lock arbitrary editors.
Fresh creation, reuse and preview need no new option. Without coordination,
leave destructive changes on hold and arrange the transition with the
owners. To try 0.3.0's named staging, follow “Qualify a material-only setup”
in a separate disposable checkout with the same project and Git directory
mounts. Check the journal, notice and guide after apply and verify. The
other storage requirements still apply. Results cover only the tested mounts.

## Check the delivery before installation

Use only a verified release record supplied separately by the maintainer for `v0.3.0`. Obtain `graphvon-0.3.0.tar` and its adjacent `graphvon-0.3.0.tar.sha256`. Stop if the record or either asset is unavailable. A source snapshot lacks `graphvon-0.3.0-py3-none-any.whl`. A companion alone cannot establish origin.

In a fresh Bash shell set these variables. Use absolute paths, keep the inputs stable and stop on any failure.

| Variables | Values |
| --- | --- |
| `expected_version`, `expected_tag`, `expected_revision` | Version, tag and full source commit from the verified record |
| `expected_sha256`, `expected_wheel_sha256` | Archive and wheel SHA-256 from that record, in lowercase hex |
| `archive`, `python_executable`, `project` | Installation tar, installed Python and receiving Git root |
| `work` | Empty private directory outside the checkout, separate from any working installation |

Check the exact checksum line and the archive independently before extraction.

```bash
set -euo pipefail
test "$expected_version" = 0.3.0
test "$expected_tag" = v0.3.0
test "${archive##*/}" = graphvon-0.3.0.tar
test -f "$archive" && test ! -L "$archive" || exit 1
test -f "$archive.sha256" && test ! -L "$archive.sha256" || exit 1
printf '%s  graphvon-0.3.0.tar\n' "$expected_sha256" | cmp - "$archive.sha256"
actual=$(sha256sum < "$archive")
test "${actual%% *}" = "$expected_sha256"
bundle="$work/bundle"
venv="$work/venv"
wheel="$bundle/graphvon-0.3.0-py3-none-any.whl"
mkdir "$bundle"
(
    umask 022
    tar -xf "$archive" -C "$bundle"
)
```

Check format 1, the revision, every component and notice, the extracted inventory and the wheel against the independent digest. The manifest lists the build sources under `build.inputs`. Only the Git launchers use mode 0755 (493). Other files use 0644 (420).

```bash
"$python_executable" -I -B - "$bundle" "$expected_revision" "$expected_wheel_sha256" <<'PY'
import hashlib, json, re, stat, sys
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZipFile

root, revision, wheel_sha = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
wheel = "graphvon-0.3.0-py3-none-any.whl"
roles = {
    "python": [wheel],
    "guides": ["README.md", "release/README.md"],
    "method": ["docs/method/README.md", "docs/method/base.toml"],
    "adopt": [".agents/skills/graphvon-adopt/SKILL.md"],
    "documentation": [".agents/skills/graphvon-documentation/SKILL.md"],
    "templates": ["templates/" + name for name in
                  "README.md task.md decision.md guide.md commit.txt release.md site.md issue.md draft.md".split()],
    "git": ["integrations/git/pre-commit", "integrations/git/commit-msg"],
    "codex": ["integrations/codex/hooks.json"],
}
notices = {key: ["LICENSE"] for key in roles}
notices["python"] = ["src/graphvon/LICENSE"]
names = {name for group in (*roles.values(), *notices.values()) for name in group}
files = {}
for path in root.rglob("*"):
    mode = path.lstat().st_mode
    if stat.S_ISDIR(mode):
        continue
    name = path.relative_to(root).as_posix()
    if (not stat.S_ISREG(mode) or path.stat().st_nlink != 1
            or stat.S_IMODE(mode) != (0o755 if name in roles["git"] else 0o644)):
        raise SystemExit(f"Unexpected file type or mode at {name}")
    files[name] = path.read_bytes()
if files.keys() != names | {"manifest.json"}:
    raise SystemExit("Unexpected bundle inventory")
manifest = json.loads(files["manifest.json"])
if (type(manifest["format"]) is not int or manifest["format"] != 1
        or manifest["version"] != "0.3.0" or manifest["wheel"] != wheel
        or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", revision)
        or manifest["revision"] != revision or manifest["components"] != roles
        or manifest["notices"] != notices):
    raise SystemExit("Check release identity, component roles and notices")
inventory = [{"path": name, "mode": 493 if name in roles["git"] else 420,
              "sha256": hashlib.sha256(files[name]).hexdigest()} for name in sorted(names)]
if manifest["files"] != inventory or hashlib.sha256(files[wheel]).hexdigest() != wheel_sha:
    raise SystemExit("File or wheel mismatch")
terms = files["src/graphvon/LICENSE"]
prefix = "graphvon-0.3.0.dist-info/"
with ZipFile(root / wheel) as package:
    metadata = BytesParser().parsebytes(package.read(prefix + "METADATA"))
    if (metadata.get_all("Name") != ["graphvon"] or metadata.get_all("Version") != ["0.3.0"]
            or not terms.startswith(b"MIT License\n") or not files["LICENSE"].endswith(b"\n\n" + terms)
            or package.read("graphvon/LICENSE") != terms
            or package.read(prefix + "licenses/LICENSE") != files["LICENSE"]):
        raise SystemExit("Check wheel identity and MIT notices")
print(files["LICENSE"].decode())
PY
```

Read the scope and terms before proceeding. The root `LICENSE` covers the Python package and the Graphvon material in all seven companion groups under the same MIT terms as `src/graphvon/LICENSE`. Keep the copyright and permission notice in `.graphvon/GRAPHVON-LICENSE` with copies or substantial portions, including adaptations and embedded hooks. Removal retains that notice. Project content and third-party dependencies keep their own licenses. Preserve any supplemental notices and ask the maintainer for a checked bundle if notices differ. Automatic copying requires this exact notice selection.

## Install and preview

Use a fresh environment. uv needs a compatible PyYAML distribution (`>=6.0.3,<7`). Add `--offline` with a complete local supply. Keep the absolute interpreter path through `bin/python`, even for a symlink. `-I` excludes the checkout and `PYTHONPATH` from imports. `-B` suppresses bytecode writes.

```bash
test ! -e "$venv"
test ! -L "$venv"
uv venv --no-config --no-python-downloads --python "$python_executable" "$venv"
python="$venv/bin/python"
uv pip install --no-config --no-python-downloads --python "$python" "$wheel"
uv pip check --no-config --no-python-downloads --python "$python"
uv pip freeze --no-config --no-python-downloads --python "$python"
"$python" -I -B - "$venv" <<'PY'
from importlib.metadata import version
from pathlib import Path
import graphvon.adopt, sys
origin = Path(graphvon.adopt.__file__).resolve()
if version("graphvon") != "0.3.0" or not origin.is_relative_to(Path(sys.argv[1]).resolve()):
    raise SystemExit("Wrong Graphvon version or environment")
print(sys.executable, sys.version, origin, version("graphvon"))
PY
```

Use the same environment for the five launchers.

```bash
candidate_env="$venv"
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

### Resolve a blocked Git setup

Graphvon checks the generated Git profile and required imports before the first write of a request that includes Git setup. Inspect the checkout after an interruption or later failure. Earlier writes can remain in place.

Check `configured_hooks` and `shared_hooks`. Supplied launchers require free default slots in a single worktree. Leave configured or shared slots with their owners. A reviewed executable equivalent needs the exact handler digest. A new linked worktree can inherit an inactive handler from the primary checkout without adopting its checks. A damaged local binding needs repair.

Compare the `owner` label (`project`, `graphvon` or `unresolved`) with the journal and `instance_sha256`. The release tag identifies the selected distribution. It grants no authority over an existing file.

Read `items.profile.reason` and both handler entries in the plan. For
`documents[0].headings[0]`, check the first heading of the first document
in your selection. Use plain, single-line text such as `Installation`.
The underscore in `API_KEY` is unsupported. Update the selection with the
document owner and preview again.

If `yaml` or its `SafeLoader` is unavailable, have the environment maintainer
restore PyYAML in the selected environment. Package metadata alone cannot
confirm the import. Check with `"$python" -I -B -c 'import yaml, graphvon.git_docs'`.
Leave occupied slots with their hook owners. After repair, review a fresh
plan, apply with the new ID and run `verify`.

For an independently approved first guide copy, keep the same selection
and pass `--only license --only template:guide` to `apply`. Verification
still covers the full selection and reports outstanding Git work.

### Try the starter in a new project

Use one worktree with ordinary files, free default Git hook slots and no
existing Codex bindings to reconcile. This example assumes only the user
and project hook files apply. For other setups, inspect the installed help
for `--profile` and `--codex-settings` and review local equivalents first.
To defer Codex registration, select `"codex":false` in a version 1 profile
before setup and use that profile throughout.

If the method uses `.codex/hooks.json` for `startup`, `decisions` or a source,
setup holds a registration that would change that file. A reviewed equivalent
can still be reused unchanged. Choose a separate method input or defer
registration and preview again. If other approved items were installed,
check their bindings before changing the method.

```bash
"$python" -I -B -m graphvon.adopt --help
```

Read the [method guide](../docs/method/README.md) and its starter. The version 1 method proposes practices for the project to choose. The version 1 selection below requests the default method, templates, both skills, Git pair and Codex registration. For an existing project, match its accepted inputs by role. The `documents` and `message` settings select the rules to check.

Confirm the selected Codex home. The inventory names the user hook file even when absent. Graphvon reads the project hook file directly. For other active scopes list every source by scope and distinct absolute path in `settings`, omitting the reserved `project` key. Each `reviewed` entry requires its `source`, exact technical `profile`, `definition` (the PreToolUse group) and `role` (`independent` or `equivalent`). Resolve overlaps with the owner before setup.

```bash
profile="$work/selection.json"
codex_settings="$work/codex-input.json"
(
    umask 077
    set -C
    printf '%s\n' '{"version":1}' > "$profile"
    "$python" -I -B - > "$codex_settings" <<'PY'
import json, os
from pathlib import Path
home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
if not home.is_absolute():
    raise SystemExit("Check the selected Codex home.")
print(json.dumps({"version": 1, "settings": {"user": str(home / "hooks.json")}, "reviewed": []}))
PY
)
```

Coordinate writers before the final preview. Keep the bundle, selection, inventory and interpreter for verification and recovery.

```bash
inputs=(--bundle "$bundle" --profile "$profile" --codex-settings "$codex_settings")
"$python" -I -B -m graphvon.adopt plan "${inputs[@]}"
```

Review `matching_installation`, `same_release`, version, revision, method decisions, `unmapped` and each item's owner, action, reason, `requires`, directories and recovery effects. Stop on a mismatch or a legacy record. Resolve holds with their owners. An unrelated hold can leave an independent selection available.

Pause other writers from the final plan through inspection. Keep existing controls in force. Use `--coordinated` only after establishing this window for settings replacement, deletion, restoration or cleanup. The flag cannot stop another writer. Choose **one** example and enter the current `plan_id` only after approval. A changed input or retry needs a fresh preview and decision.

**First partial copy.** On a fresh starter selection obtain approval for both `license` and `template:guide`. If only the template is approved, stop. Omitting the required notice leaves the template blocked.

```bash
read -r -p 'Approved plan_id> ' plan_id
apply_rc=0
apply_report=$("$python" -I -B -m graphvon.adopt apply "${inputs[@]}" --plan "$plan_id" --only license --only template:guide 2>&1) || apply_rc=$?
printf '%s exit %s\n%s\n' apply "$apply_rc" "$apply_report"
case "$apply_rc" in
    0|1) ;;
    *) exit "$apply_rc" ;;
esac
```

Expect both keys in `results`. Compare `.graphvon/templates/guide.md` with `templates/guide.md` in the bundle. A later copy can use `--only template:guide` alone when a fresh plan shows the notice already bound and `unchanged`.

**Full setup.** With approval for the entire selection and the coordinated window in effect, keep the supplied Git pair together. This example also covers an approved extension of existing project settings.

```bash
read -r -p 'Approved plan_id> ' plan_id
apply_rc=0
apply_report=$("$python" -I -B -m graphvon.adopt apply "${inputs[@]}" --plan "$plan_id" --coordinated 2>&1) || apply_rc=$?
printf '%s exit %s\n%s\n' apply "$apply_rc" "$apply_report"
case "$apply_rc" in
    0|1) ;;
    *) exit "$apply_rc" ;;
esac
```

Keep the report and exit status together. Exit 0 with `done` covers the requested items. Exit 1 with `incomplete` can leave changes in place. Inspect `results`, `blocked`, `unmapped`, files and journal before any retry. On exit 2 look for `unavailable` and `reason` on standard error or a usage diagnostic for invalid arguments. The examples capture both streams for inspection. Stop on an unexpected status, missing report or error. A successful `plan` returns the preview and can still list blocked items.

Check the notice after either successful starter example. The project's own license stays in place.

```bash
cmp "$bundle/LICENSE" .graphvon/GRAPHVON-LICENSE
```

**Verify the entire selection.** Keep the original inputs. After the first partial copy expect exit 1 with `incomplete` and the omitted method in `gaps`, even when apply returned 0. For the full starter require exit 0 with `prepared` and empty `gaps`, `unmapped` and `setup`. This block preserves the shell for inspection on either result under `set -e`.

```bash
verify_rc=0
verify_report=$("$python" -I -B -m graphvon.adopt verify "${inputs[@]}" 2>&1) || verify_rc=$?
printf '%s exit %s\n%s\n' verify "$verify_rc" "$verify_report"
case "$verify_rc" in
    0|1) ;;
    *) exit "$verify_rc" ;;
esac
"$python" -I -B -c 'import json, sys
result = json.load(sys.stdin)
gaps, unmapped, setup = result["gaps"], result["unmapped"], result["setup"]
if not (isinstance(gaps, dict) and isinstance(unmapped, list) and isinstance(setup, list)):
    raise SystemExit("Invalid verification report")
expected = ("1", "incomplete") if gaps or unmapped or setup else ("0", "prepared")
if (sys.argv[1], result["status"]) != expected:
    raise SystemExit("Unexpected verification result")' "$verify_rc" <<<"$verify_report"
```

Inspect `execution`. A prepared setup can still be `unobserved`. With `verify --observations`, `observed examples` covers only the supplied events for that binding. Trust and actual handler decisions need independent checks. Preview again before any further change.

Inspect the effective Git hooks and their interpreter.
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

### Check the effective registration again

Compare the inventory with every active scope, including user settings
and any additional settings files. Keep the project file in place. A
distinct anchored matcher such as `^other_tool$` can coexist with the
patch check. For another `^apply_patch$` group, have its owner review
the exact source, group and technical profile. An `independent` check
can run alongside the documentation check. An `equivalent` check covers
it and stays under its existing owner's control. Compare the commands
after substituting the selected interpreter. Two matching groups would
run the same command twice even if one spells out the defaults
`"async": false` and `"timeout": 10` or adds a label. Reviews still
apply to the exact group. Leave unknown overlap with the hook owner.

After a settings or review change, inspect a fresh `plan` before approving
either operation. Check `client`, `items.codex` and its prerequisites.
An added disjoint group in another file can leave the selected registration
`unchanged` with a new plan ID. Confirm one copy and verify that the other
handlers still run as expected. An edit to the managed file itself stays
with its owner. Keep the journal and prior settings on refusal. Earlier
records that bind the entire inventory require an exact match. Resolve
any discrepancy with the owners before retrying with the current ID.

### Check for a lost handler and recover

Use a disposable checkout with the reviewed Git pair, its selected
interpreter and a known good index. Preserve the original launchers,
permissions, profile and recovery record. Stage the selected method,
templates and required documents. Coordinate writers throughout each
trial. From the Git root, inspect the effective paths and check both
sets of inputs independently of hook dispatch.

```bash
git rev-parse --git-path hooks/pre-commit
git rev-parse --git-path hooks/commit-msg
git rev-parse --git-path graphvon/adoption/profile.json
"$python" -I -B - <<'PY'
from pathlib import Path
from graphvon.git_docs import check_setup
root = Path.cwd()
print("Working files", check_setup(root, staged=False))
print("Staged files", check_setup(root, staged=True))
PY
```

Expect two empty lists on the prepared fixture. Inspect every reported
gap. The generated profile can be absent in a checkout with no selected
hooks. An inherited registration alone cannot establish local adoption.
Check whether the client loaded it here. An inactive handler provides no
coverage. If the pair is required, a missing, unreadable, invalid or
wrong-checkout profile is a setup failure. Preserve it and ask the owner
to reconcile the local binding. A loaded patch check can deny a patch
when it cannot read a valid profile.

Before dispatch, have the owner confirm each effective hook's contents,
mode and interpreter against the trusted originals. Never run an unknown
occupant of either slot. Use a controlled message file named by
`message` with a subject and all required sections. Run each example
separately and record the diagnostic and exit status even on failure.

```bash
pre_status=0
git hook run pre-commit || pre_status=$?
msg_status=0
git hook run commit-msg -- "$message" || msg_status=$?
printf 'pre-commit %s, commit-msg %s\n' "$pre_status" "$msg_status"
```

Confirm a pass for each event. The default starter has no document heading
rules. In the disposable checkout, confirm the staged guide matches the
working copy. Run `git rm --cached -- .graphvon/templates/guide.md` and
leave the working file intact. Repeat the two pre-commit lines above,
starting with `pre_status=0`. Expect exit 1 and a missing staged guide
diagnostic. Restore the entry with `git add -- .graphvon/templates/guide.md`
and repeat pre-commit. Expect a pass with exit 0.

With an explicitly selected blocking heading rule, repeat pre-commit
with that heading missing from the staged document. Test commit-msg with
a blank message where a subject is required. Restore the good input
between trials. Expect the corresponding event to report the violation
and exit 1. A warning or an `inactive during an incomplete transition`
response can exit 0. Resolve the transition before relying on the pair.
Record the actual invocation, interpreter, response and effect for each
trial. Compare the index, message and working files before and after.
`git hook run` exercises dispatch without creating a commit.

- **One or both hooks missing.** Have the fixture owner set aside one
  original, then both. Repeat the two setup checks after each loss.
  Expect a gap for each missing event. An active surviving handler can
  report its missing peer. With both gone, neither can signal the loss.
  Run the independent checks again before relying on the pair. There is
  no continuous monitoring.
- **Interpreter unavailable.** With the launchers intact, a file check
  can still look healthy. If the selected interpreter cannot start,
  record the launch failure. A nonzero exit alone cannot establish a
  validation refusal. Use a separately verified environment with the
  same release for the two setup checks if available. Its results leave
  execution by the selected interpreter unconfirmed.
- **Template missing on one side.** Both Git events inspect the staged
  tree. The patch check inspects the working files. Try a missing working
  template with a good index, then the reverse, restoring the fixture
  between trials. Check the template text for usability as well as file
  presence. Observe the loaded documentation handler's own response and
  the actual patch effect separately from other controls. For a single
  missing working template, an owner-approved patch can add just that file
  with its exact nonblank, NUL-free contents from an ordinary mode 100644
  index entry when staged setup passes. A neutral response grants no
  permission. Have the owner repair other gaps separately.

For a nested Git checkout, try a mixed patch in an authorized disposable fixture. Include a new file under the nested root or move across the boundary. Expect refusal and check every endpoint for changes. The checks compare worktree and Git directory ownership along the paths, including both ends of moves, and reject Git metadata changes. Split work by owning checkout and verify each binding separately. Coverage is limited to supported native patches on ordinary local paths. Other writers, skipped hooks and timeouts can leave changes unchecked.

Have the owners restore the trusted original handlers and interpreter,
preserving unrelated settings and checks. Reconcile any changed file
identity with the recovery record before withdrawal. Repeat both setup
checks, `verify`, both Git events and the applicable allowed and refused
patch examples. Keep dependent work on hold if a required observation
is unavailable. These checks grant no new trust.

### Qualify a material-only setup

In a separate disposable Git root, set `material_profile` to a new private path outside the checkout. This selection leaves Git handlers and Codex registration alone.

```bash
(
    umask 077
    set -C
    printf '%s\n' \
        '{"version":1,"templates":{"guide":"forms/guide.md"},"skills":{},"handlers":{},"codex":false}' > "$material_profile"
)
materials=(--bundle "$bundle" --profile "$material_profile")
"$python" -I -B -m graphvon.adopt plan "${materials[@]}"
```

Expect a method, a guide and the notice in a fresh project. After approval
of the whole selection in the coordinated window, run the following.

```bash
read -r -p 'Approved plan_id> ' plan_id
apply_rc=0
apply_report=$("$python" -I -B -m graphvon.adopt apply "${materials[@]}" --plan "$plan_id" 2>&1) || apply_rc=$?
printf '%s exit %s\n%s\n' apply "$apply_rc" "$apply_report"
case "$apply_rc" in
    0|1) ;;
    *) exit "$apply_rc" ;;
esac
```

Inspect the results, then check the full selection.

```bash
verify_rc=0
verify_report=$("$python" -I -B -m graphvon.adopt verify "${materials[@]}" 2>&1) || verify_rc=$?
printf '%s exit %s\n%s\n' verify "$verify_rc" "$verify_report"
case "$verify_rc" in
    0|1) ;;
    *) exit "$verify_rc" ;;
esac
"$python" -I -B -m graphvon.adopt plan "${materials[@]}"
```

Compare `forms/guide.md`, `.graphvon/method.toml` and the retained notice with
their sources and check modes. Expect `prepared` with no gaps. Approve and
repeat with the fresh ID. Expect `unchanged` and no duplicates. Also try a
project with an existing mapped guide and unrelated edits. Verify reuse
and preservation through removal. Repeat on each receiving combination
of project and Git storage. Record the observed routes and results separately
from any release decision.

### Read the withdrawal preview

Run `plan` with the same bundle, selection and settings inventory. In
`items.codex`, `owner` describes the current binding or initial destination.
Read `registration` to distinguish the prior file's owner from the manager
of the proposed or recorded registration. For example, a project file
containing exactly `{"hooks": {}}` without a final newline, mode 0640, gives
this `registration` object for an approved extension.

```json
{
  "prior_owner": "project",
  "manager": "graphvon",
  "after_apply": "restore",
  "restore": {
    "mode": 416,
    "sha256": "0cbcae5314557c56e57b28e180f747b18ed858897d7489bcfc7e7ab3c58c6ac6"
  }
}
```

Before the first write, `action` is `extend registration` and `removal` is
`unmanaged`. `after_apply` predicts withdrawal after successful setup.
Graphvon manages the added check. The original settings belong to the
project. Once installed, expect `owner` to be `graphvon` and `removal` to be
`restore`. Withdrawal replaces the unchanged extension with the original
bytes and permissions, including unrelated settings and formatting. Compare
the digest and integer mode with `registration.restore` after withdrawal.
The preview takes these from the inspected original and later from the
private record. It omits the saved contents.

With no prior file, expect `prior_owner` and `restore` to be null and
`after_apply` to be `delete`. For a reviewed equivalent, `manager` is
`project` and `after_apply` is `retain project content`. Removal releases
the binding and leaves the settings alone. A blocked proposal can have no
manager. A null `after_apply` gives no prediction. Check `reason`, `recovery`
and `removal`. An occupied slot, local edit, unconfirmed instance or Git
conflict needs its owner's attention. For a tracked extension, check that
the index and any version in `HEAD` still record the original file.

Each item's `withdrawal` describes its current binding. For example,
`items["template:guide"].removal` can say `delete` with this condition.

```json
{"consumers":["profile"],"together":[],"standalone":false,"effect":"delete"}
```

Release the listed consumers first. A proposed profile alone leaves an
installed guide free, with `consumers` empty and `standalone` true. A null
`effect` gives no current withdrawal action. Check `together` for keys that
need joint approval. Even a standalone action requires fresh approval and
the applicable coordination, ownership and notice checks.

- **Partial withdrawal.** With the installed profile above, `remove
  --coordinated --only template:guide` with the current inputs and
  `--plan` set to `removal_id` reports `incomplete`. The guide's entry in
  `blocked` names `profile`. Keep the guide while the profile is needed.
  If a consumer appears in `unmapped`, recover its original selection and
  preview again. Obtain approval before releasing any additional binding.
  Pass `--only` for each approved key, including both supplied Git handlers
  together. Check the results and review a fresh ID between steps.
- **Full withdrawal.** Review `removal_order` for the recorded items in the
  selection. Follow the consumers back from the guide through `profile` to
  the Git pair and `codex`. After approval of the whole operation, use
  `remove --coordinated` with the same inputs and fresh `removal_id` in
  `--plan`, omitting `--only`. The starter releases `codex`, the Git pair
  and the profile before the guide. The notice stays. Inspect `results`,
  `blocked` and `unmapped` even after a partial failure. The order shows
  attempts. A retained consumer continues to hold its prerequisites.

Run the following for a **full withdrawal** after checking the selected installation. First coordinate all writers as above and keep them paused. Use the same root, environment, bundle, selection and current inventory. For a materials-only installation use `"${materials[@]}"` in place of `"${inputs[@]}"` in both commands.

```bash
"$python" -I -B -m graphvon.adopt plan "${inputs[@]}"
```

Review the current effects described above. Only after approval of the full operation, supply this preview's `removal_id`. A `plan_id` belongs to apply.

```bash
read -r -p 'Approved removal_id> ' removal_id
remove_rc=0
remove_report=$("$python" -I -B -m graphvon.adopt remove "${inputs[@]}" --plan "$removal_id" --coordinated 2>&1) || remove_rc=$?
printf '%s exit %s\n%s\n' remove "$remove_rc" "$remove_report"
case "$remove_rc" in
    0|1) ;;
    *) exit "$remove_rc" ;;
esac
```

Compare the actual files and settings with the reviewed effects. Inspect the report even on exit 1. Check the notice, retained bindings and previous handlers. Preview again before retry. Verification against the former selection can show gaps for withdrawn items.

If a changed selection makes the registration a method input while its
profile still needs the method, preserve both. Review the original inputs
with the method owner and resolve the conflicting selection before retry.
After any change or stale ID, preview again and review the affected actions.
Neither a consumer name nor a matching digest grants approval.

### Recover an interrupted change

Keep the original inputs, interpreter, private state and command output.
Stop other writers. Locate the private journal with
`git rev-parse --git-path graphvon/adoption/state.json`. Inspect the named
destination and its directory, including hidden names, even when the first
journal is absent. Keep prior settings in the journal private. Compare
names, file types, device and inode, link counts, bytes, modes, Git index,
active consumers and the last approved operation. Keep both Git slots
together. A missing or replaced Git profile holds withdrawal of the pair
even if the replacement has identical contents. Check the profile and
both handlers with their owner before retrying an interrupted transition.
Read `transition` on both events. For `preparing` or `retiring`, inspect
each slot and the recorded profile before resuming with both keys.
An inactive result during the transition leaves validation unconfirmed.
Preserve a private backup before any owner-approved repair.

- **Unsupported** identifies the operation and Git or project location.
  Check capabilities on that mount with the operator. A Git journal failure
  can precede any project copy. A project failure can leave a pending intent.
- **Conflict** means the expected name or file changed. Keep the other
  owner's file. Resolve the mapping or have its owner move the conflicting
  copy to a safe location after review. Preview again before retry.
- **Unknown outcome, staging name or extra links** requires inspection.
  A named publication can stop with just a `.adopt-…` name or with both
  names linked to one file. The ordinary reader requires one link. A
  replacement can leave a staged candidate beside the original. Preview
  reports these states without cleanup, including before reading `state.json`.
  A prefix or equal bytes cannot establish ownership. Never remove files
  by pattern. If the owner independently establishes an unpublished
  staging file, preserve it separately outside the directory. If the owner
  confirms a completed link, verify the intended destination and exact
  staging name refer to the same file with exactly two links. After backing
  it up, the owner can release just that confirmed staging name and verify
  one link remains. Moving a hard link within a mount keeps the link count.
  Leave foreign or uncertain names in place and hold the affected operation.
- **Unconfirmed ownership** means keep the file and its record, including
  identical copies and prior settings. The journal binds the prepared file
  to the observed result. On Linux with creation time available, device,
  inode and kernel creation time can identify an interrupted publication.
  Where creation time is unavailable a completed readback records the
  instance and change times. An earlier stop can require manual resolution,
  and empty directories without sufficient evidence stay in place.
  Recycled inode numbers, copied modification times or identical data alone
  cannot authorize deletion. On storage that cannot distinguish successive
  instances reliably, keep the materials and involve the checkout owner.

**Interrupted settings replacement.** After checking any staging names,
run `plan` with the original inputs. Compare `items.codex.local`, `prior`,
`installed` and `recovery` with the last approved operation.

| Operation | Before replacement | After replacement |
| --- | --- | --- |
| Extend | With the confirmed original still present, expect `pending installation`. If Git tracks the file, resolve any index or `HEAD` conflict with its owner first, including an executable bit change. Preview again and retry the approved `apply` only when `action` is `resume`. | An attributable extension can show `installed` with `action` set to `reconcile`. Repeat the approved `apply` to confirm it without replacing the file. An already confirmed setup shows `unchanged`. |
| Restore | With the confirmed extension still present, `pending removal` can still require `restore`. Review the consumers and retry the approved `remove`. | Check the restored bytes and mode. With a surviving removal record, expect `removed` and `removal` set to `reconcile`. Repeat the approved `remove` to release the record. Once released, expect `unmanaged`. |

If a read is denied, preserve the settings, record and staging names.
Have the owner resolve access and inspect again. An unreadable file cannot
establish a free name. If another file now uses the same name, keep it even
if its digest and mode match. Stop on uncertain ownership and have the
owner establish which replacement took place before any further write.

Review prerequisites and approve a fresh `plan_id` for `apply` or
`removal_id` for `remove`. Keep the same approved scope, use
`--coordinated` for replacement and withdrawal, then check the result.
If attribution is lost, keep the files as project material with their notice.
Have the owners review any active consumers and arrange their transition
before retiring the old setup. A clean separate checkout permits a fresh
selection without disturbing unresolved files. Process interruption checks
do not establish survival of power loss or storage failure.

**Journal compatibility.** Graphvon 0.3.0 creates version 2 recovery records. A valid version 1 journal from 0.2.0 remains readable for comparison only. Check `legacy_record` and `same_release`. A requested change with the current matching installation and ID can report `incomplete` with `blocked.journal`. There is no
automatic migration or upgrade of deletion rights. Keep the old archive,
environment and journal together. Resolve prior ownership, settings and
active bindings with their owners, then start a fresh selection in a clean
checkout with any retained project materials. Never edit a version number,
discard the journal to retry, or run the old writer over a new record.

### Change the installed method

Check each item's `removal` before withdrawing a file. A template or a
registration can also supply `startup`, `decisions` or a `sources` path.
While the method binding remains, setup holds deletion or restoration of
its inputs, even if the selection has changed. An unchanged handoff or
reuse leaves the file available.

For a staged withdrawal, use the original selection and approved `--only`
keys. Release the Codex registration, the Git pair together, their profile
and dependent skills where present. Retire `method` before deleting its
input template. Review a fresh `removal_id` between operations and use
`remove --coordinated` for each. If retirement stops, preserve the inputs
and resolve the remaining binding with its owner.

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

## Recover a selection

1. Retain a working environment, its checked archive, dependency versions and
   interpreter. Record the absolute commands and the actual client selections.
2. Rehearse interruption only in a new disposable environment. After a failed
   or uncertain install, wait for the process to settle. Inspect its `bin`
   directory, interpreter and `uv pip freeze` and `uv pip check` results for
   that exact interpreter before retrying. Keep an incomplete environment
   out of use.
3. Return to the original checkout and reselect the retained environment. If it needs rebuilding, install its
   retained wheel into another new environment with the recorded dependencies.
   Verify the five commands, module origins and affected client and Git
   handlers against that selection. Check the original settings and journal with the matching guide. Never point older tools at a version 2 record.
4. Retry the candidate in a fresh directory and repeat the same checks before
   selecting it. Compare the shell and each client separately. Restoring an
   environment cannot restore project approval, trust or an assignment.

## Development only — build and check a candidate

This section requires a full source checkout. Archive recipients can finish without it.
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
`uv build --wheel` with the chosen interpreter and writes `graphvon-0.3.0.tar` and
its separate `graphvon-0.3.0.tar.sha256` file. The version comes from `pyproject.toml`.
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
"$python_executable" -I -B release/build.py "${notices[@]}" verify "$archive" --sha256 "$expected_sha256" --require-pair
"$python_executable" -I -B tests/test_release.py
```

Complete delivery requires `--require-pair`. Without it an archive-only check can succeed with a missing companion. Preserve interrupted outputs and rebuild in a fresh directory. Match version, tag, full revision and both digests to the selected record. Review tests and any additional material separately for terms and distribution rights.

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
