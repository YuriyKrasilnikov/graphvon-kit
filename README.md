# Graphvon

Graphvon helps a team turn a request into a task, choose checks and leave a result another contributor can verify. A new project can choose or adapt the starter practices. An established project can fill one gap and keep its working checks.

## Installation

To install Graphvon 0.3.0, use only a verified release record for `v0.3.0` supplied separately by the maintainer. Obtain the two assets it identifies, `graphvon-0.3.0.tar` and `graphvon-0.3.0.tar.sha256`. If the record or either asset is unavailable, stop before installing. A source snapshot lacks the built wheel.

Follow the [archive guide](release/README.md) with the record's full source revision and SHA-256 values. Check the companion and tar before extraction, then the manifest, files, notices and `graphvon-0.3.0-py3-none-any.whl` before installing in a fresh environment. Stop on any mismatch or missing input. The tar contains everything specific to Graphvon for this route.

Use a local Linux Git project, Bash, tar, sha256sum, cmp, uv and Python 3.11 or later. Use the Codex CLI for client checks. Both the project and Git directory need reliable file identity, locking, sync, replacement and exclusive hard links. Where unnamed creation is unavailable, setup can stage a named file in the destination directory.

From the Git root, even before the first commit, use the archive guide's absolute paths for `python` and `bundle`.

```bash
"$python" -I -B -m graphvon.adopt plan --bundle "$bundle"
```

Expect no project changes. This read-only preview omits the Codex settings inventory and cannot confirm filesystem support for writes. Leave shared hook slots with their owner. Follow the guide to review the configured plan and prerequisites.

Pause other writers through final preview, change and inspection. Only then confirm settings replacement or withdrawal with `--coordinated`. Use the current `plan_id` for approved items and a fresh `removal_id` for withdrawal. Keep the bundle, inputs and version 2 journal. After interruption, inspect the file instance and recovery record before retrying. Equal bytes alone cannot establish ownership.

**First guide copy.** On a fresh setup, get approval for both the notice and the template before using `--only license --only template:guide`. If only the template is approved, stop. A later copy can omit `--only license` when a fresh preview shows the notice already bound and unchanged.

The Python package and the Graphvon material in all seven companion groups share the MIT terms in `LICENSE`. Keep the copyright and permission notice in `.graphvon/GRAPHVON-LICENSE` with copies or substantial portions, including adaptations. Your project and third-party dependencies keep their own licenses.

**Earlier installation.** The public [Graphvon 0.2.0 installation preview](https://github.com/YuriyKrasilnikov/graphvon-kit/releases/tag/v0.2.0) still requires `O_TMPFILE` and `linkat` via `/proc/self/fd` on both destinations. Use its own **Verified inputs**, tar, checksum and enclosed guide. Keep the original environment and version 1 journal together. The current installer reads that journal for comparison only. Use a separate clean checkout for a new setup.

### Did the check run?

- **Installed.** The wheel supplies `graphvon-preflight`, `graphvon-issue`, `graphvon-draft`, `graphvon-evidence` and `graphvon-push`. Help output shows that a command loads. Installation grants no trust, assignment or permission to edit.
- **Active.** Inspect the effective Git hooks and their interpreter. In a fresh Codex session, use `/hooks` to confirm the enabled, trusted `graphvon.ai_docs` handler for native `apply_patch`. Even a `prepared` result from `verify` leaves execution unconfirmed.
- **Observed.** In a disposable project, try an allowed change and a required refusal. Match the handler, version and decision to each event. Inspect what changed. A different check can refuse the same edit. If the expected handler was skipped, check the connection with its owner and repeat both cases after repair.

Try `$graphvon-adopt Help me tell whether a check ran`. Use `$graphvon-documentation` to trace the answer to the instructions a teammate will follow. Compare working and disconnected checks in a disposable copy.

## Development only

### Build the wheel from a source checkout

The remaining sections concern Graphvon development in a full source checkout. A build from changed sources needs its own checks and digests. The release record identifies one revision and pair of assets.

Use a clean Graphvon checkout at the intended revision. The build definition is `pyproject.toml` and the runtime is under `src/graphvon`. Package metadata declares Python 3.11 or later and PyYAML `>=6.0.3,<7`. Record the interpreter, build backend and resolved dependencies actually used. A successful build on one interpreter does not establish the whole declared version range.

Use absolute paths for the installed interpreter (`python_executable`), an output directory outside the checkout (`artifact_dir`) and a new isolated environment (`candidate_env`). Run from the intended checkout.

```bash
uv build --no-config --no-python-downloads --python "$python_executable" --wheel --out-dir "$artifact_dir"
uv venv --no-config --no-python-downloads --python "$python_executable" "$candidate_env"
```

Set `wheel` to the exact wheel produced by that build, then install it into the isolated environment.

```bash
uv pip install --no-config --no-python-downloads --python "$candidate_env/bin/python" "$wheel"
```

These commands may resolve build and runtime dependencies. Use the applicable dependency source. When the required inputs are available locally, `--offline` disables network access. Retain the source revision, wheel digest, dependency versions and build conditions. The package version alone does not identify those inputs. Do not substitute an editable installation or `PYTHONPATH=src` when checking the installed artifact.

Check all five launchers. Each starts Python again, so isolate its imports even when using an absolute path.

```bash
for name in graphvon-preflight graphvon-issue graphvon-draft graphvon-evidence graphvon-push
do
    env -u PYTHONHOME -u PYTHONPATH PYTHONNOUSERSITE=1 PYTHONSAFEPATH=1 \
        PYTHONDONTWRITEBYTECODE=1 "$candidate_env/bin/$name" --help
done
```

Confirm that imports and command resolution use that environment. Perform the relevant interface and assignment checks. For the native patch route, confirm trust separately and observe a permitted operation, an explicit refusal of an out-of-scope operation and continued read access. A missing or failed hook can let a write proceed.

Keep all five commands together when replacing an installation. Preserve the working installation until the candidate has been qualified for its intended use. Settle affected work and identify the consumers that share the installation. Run the following only for an authorized user-level installation of the qualified wheel.

```bash
uv tool install --no-config --no-python-downloads --python "$python_executable" "$wheel"
```

If replacing an existing Graphvon tool, use `--force` only after that replacement is admitted. Verify all five resolved command targets and the installed package after the operation. The shell and Codex can use different paths. Preserve a known usable wheel and its dependency conditions. Rehearse restoring and reselecting it in an isolated environment. Inspect an uncertain installation result before retrying. A package replacement does not renew an assignment or install a shared skill.

### Contributing to Graphvon

In the development checkout follow the project workflow. Use **Issues → New issue → Change request** to describe an observable outcome. Open a linked Draft pull request with a plan before editing product files. If the branch needs a commit to make the comparison available, a planning-only commit is an option.

### Private context and source observation

For Graphvon development, use the sources matching the installed artifact. Under `src/graphvon/`, `contracts.py` defines the version-1 data contract and validation, `sources.py` loads records and `installation.py` handles checkout registration. A record describes an existing admission. Parsing it cannot grant authority, establish review quality or independence, or lock the checkout.

An authorized coordinator prepares the private context from the actual admitted effect and current evidence. Validate the complete record with the installed `graphvon.sources.load_context` API. Preparation and implementation have different prerequisites in the canonical parser. A product edit requires implementation evidence. Keep actual records, working notes and evidence locators outside project publication, with access appropriate to their contents. The examples below are synthetic.

For registered operation, the private user configuration is `$XDG_CONFIG_HOME/graphvon/config.toml`, or `~/.config/graphvon/config.toml` when `XDG_CONFIG_HOME` is unset or empty. A nonempty `XDG_CONFIG_HOME` must be absolute. This example illustrates the format and grants no assignment or permission.

```toml
version = 1

[projects."/srv/example/checkout"]
context = "/srv/example/private/context.json"
working_record = "/srv/example/private/work-record.md"
```

Use the exact resolved Git checkout root and actual private absolute locators when registering an admitted checkout. Preserve other registrations. Lookup never searches parent directories. Linked worktrees need their own exact registration. A present `GRAPHVON_CONTEXT` is an explicit absolute-path override. An invalid override blocks resolution without falling back to registration. An override does not supply the registered working-record locator. Registration lets the client locate the context. It cannot validate the basis for the work or renew a completed assignment.

To read the current sources, use the checked `candidate_env` above. Set `repository` to the authorized GitHub `owner/name` and `issue_number` and `pull_number` to the intended existing objects.

```bash
env -u PYTHONHOME -u PYTHONPATH PYTHONNOUSERSITE=1 PYTHONSAFEPATH=1 \
    PYTHONDONTWRITEBYTECODE=1 "$candidate_env/bin/graphvon-preflight" snapshot \
    --repository "$repository" --issue "$issue_number" --pull "$pull_number"
```

This command uses authenticated `gh` read access to observe the repository, Issue, pull request and supported discussion collections. Retain a successful complete observation with the actual assessment basis. Failed or incomplete reads leave the current state unknown. The command cannot assess the change or issue an assignment. A description or discussion can change at the same Git commit. Compare current sources and reconcile the affected admission.

For the actual context shape, follow `context_from_dict`, `scope_digest` and the typed records in `contracts.py`. Avoid maintaining a second schema in local examples. To check a private record without importing from the working directory, set `graphvon_python` to the installed interpreter and `context_file` to the private absolute record path.

```bash
"$graphvon_python" -I -B - "$context_file" <<'PY'
from pathlib import Path
import sys
from graphvon.sources import load_context
load_context(Path(sys.argv[1]))
print("Context structure validated. Authority still requires its actual source.")
PY
```

After setup, verify the actual trusted hook and selected assignment in the intended Codex session. The presence of a `session-start` command or a skill file does not register a SessionStart hook, load private working notes or prove automatic skill selection. Use the development checkout’s procedure for assessment, resumption and retirement. Hold the assignment while the required context, source basis or control is unresolved. Authorized reading can continue.
