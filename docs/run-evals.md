# Run the eval harness

This guide shows a developer how to run the harness on a host. Satyrn Evals is
still under development: there is no published package and no supported product
workflow yet. The [harness design](specs/2026-12-13-eval-harness-design.md)
defines the runtime contract. The
[case format design](specs/2026-12-13-eval-case-format-design.md) defines the
case directory.

## Stack prerequisites

This tree is the top layer of a three-pull-request stack. Pull request #31
supplies the case layer: `cases/agentclinic-01-home-page/`,
`tests/cases/test_agentclinic_case.py`, and the case workspace `uv.lock`. Pull
request #32 supplies the case format design, the host-profile research files,
and the host profile example. Without the pull request #31 case layer, the
shell skips the grader sync. A minimal fake grader environment is not
functional grader evidence.

## Prerequisites

1. Install [devenv](https://devenv.sh/getting-started/) and enter the shell. The
   devenv shell provides Python 3.14, `uv`, the pinned `llama-server`, and Pi
   `1.10.0`. It exports `SATYRN_DEVENV_TOOLCHAIN` as the absolute path of the
   read-only toolchain fragment, and it exports `SATYRN_GRADER_VENV` as the
   absolute path of the grader environment. When the case workspace
   `cases/agentclinic-01-home-page/workspace/uv.lock` exists, the shell
   prepares that environment from the lock with `uv sync --frozen`. When the
   case workspace is absent, the shell prints
   `satyrn-evals: skipped grader sync: the PR #31 case workspace is absent`
   and continues without a raw `cd` failure.

   ```bash
   devenv shell
   ```

2. Install the locked project dependencies and the Git hooks.

   ```bash
   uv sync --frozen
   uv run --frozen prek install
   ```

3. Supply the absolute path of the pinned model weights. The pinned model id is
   `qwen3.8-27b`, and its digest in `SOURCE.json` is
   `f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d`.

4. Generate the host profile from the devenv fragment.

   ```bash
   uv run --frozen satyrn-evals host-profile \
     --model-path <absolute-path> \
     --output <host-profile.json>
   ```

   The command reads `SATYRN_DEVENV_TOOLCHAIN` and `SATYRN_GRADER_VENV`. It
   makes sure that Pi reports `1.10.0`, that the grader environment is
   complete, and that the weights digest matches `SOURCE.json`. The output
   path must not name an input file or a symlink alias of one. The inputs are
   the model, the fragment, the pinned `SOURCE.json`, the grader files, the
   inference executable, and the toolchain files. It writes no profile on a
   fault, prints the error to standard error, and returns exit code 1. On
   success, it prints `{"host_profile": "<absolute-output-path>"}` and returns
   exit code 0. The [host profile example](host-profile.example.json) shows the
   schema of the generated file.

5. Use the generated profile with `qualify` and `run`.

Use a Linux host with cgroup v2 and a writable delegated cgroup directory, or
use a supported macOS host. On Linux, the Nono provider puts each command in
its own cgroup, moves the worker into that cgroup before it starts a child, and
stops the command tree through the kernel cgroup and a pidfd. The preflight
opens and closes a pidfd for its own process. It also creates, kills, and
removes a probe cgroup. On macOS, the Nono provider tracks the worker process
tree with Mach task-name ports and audit tokens. The preflight starts one short
helper process. It makes sure that the host can find, stop, kill, and wait for
the helper process. The preflight fails with
`Safe command cleanup requires ...` when the host lacks that support. It starts
no command after that fault.

New runs use Pi `1.10.0`. Historical public records remain Pi `1.6.1`, so do
not compare new agent results directly with them. The harness hashes the model
file, and Pi runs `qwen3.8-27b` as `satyrn-local/qwen3.8-27b`. The case
`metadata.model` must be that prefixed id.

Case grader dependencies stay owned by the case workspace `uv.lock`. The devenv
shell supplies the grader environment from that lock. The operator supplies no
dependency path. The project environment does not need the grader dependencies.
The fragment does not package them, and this cycle does not move case
dependencies into Nix.

## Warning

The host-profile command reads the model weights. Both commands below use the
host and the sandbox. A trial also starts the inference server and an agent, so
it uses the GPU and can take most of its memory. A trial writes its data under
the run root. Do not run a qualification or a trial for a documentation task.

## Qualify the case

The fixture proof runs the grader against the known-good and known-broken
baselines in the sandbox. It starts no inference server and no agent, and it
does not use the GPU. The host profile must name the model file because the
contract hashes it.

```bash
uv run --frozen satyrn-evals qualify \
  --case agentclinic-01-home-page \
  --host-profile <host-profile.json>
```

The command prints one JSON line. Its exit code reports the result.

| Result | Output | Exit code |
| --- | --- | --- |
| The proof passed | `{"case": "agentclinic-01-home-page", "passed": true}` | 0 |
| A stage failed | `{"case": "...", "passed": false, "fault": {"stage": "...", "message": "..."}}` | 1 |

The `fault.stage` value tells a case fault apart from a provider fault.

## Run a trial

```bash
uv run --frozen satyrn-evals run \
  --case agentclinic-01-home-page \
  --provider nono \
  --host-profile <host-profile.json> \
  --run-root <run-root> \
  --runs <run-count>
```

`--provider` accepts only `nono`, `--run-root` defaults to `runs/`, and `--runs`
defaults to 1. `--runs` gives the number of independent trials for the case.
Each trial has its own run id, workspace, and record. The command line refuses
0 and negative values. The command prints the absolute path of each record as
a JSON string on one line. Exit code 0 means every trial is mechanically
valid. A failed check is a result, not a mechanical fault, so such a trial
also returns 0. Exit code 1 reports a mechanical fault.

## macOS with Metal

The Darwin package uses Metal and Apple SDK 27.0 from the locked nixpkgs. Use an
Apple silicon Mac with a Metal-capable GPU. The shell builds one pinned server.
Do not use a different llama.cpp executable. The `host-profile`, `qualify`, and
`run` commands operate on the Mac when the pinned weights are on the Mac. If
the pinned weights are on a Linux host, use that Linux host with cgroup v2 for
steps 4 to 6 and generate the host profile there.

1. On the Mac, complete prerequisites steps 1 and 2.
2. From the repository root on the Mac, make sure that the server has the pinned
   identity.

   ```bash
   devenv shell -- llama-server --version
   ```

   The first output line must contain this revision:

   ```text
   version: 9190 (b64739ea393b3c9d07cc9907e0a611f707838051)
   ```

3. Make sure that `SATYRN_LLAMA_SERVER` and `which llama-server` name the same
   executable in the Nix store.

   ```bash
   devenv shell -- printenv SATYRN_LLAMA_SERVER
   devenv shell -- which llama-server
   ```

   Both outputs must be the same path.

4. On the Mac, complete [prerequisites](#prerequisites) steps 3 and 4 with the
   pinned weights. The pinned model digest in the prerequisites must equal
   `f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d`. If the
   digest differs, do not use that file.

5. On the Mac, qualify the case with the generated host profile.

   ```bash
   uv run --frozen satyrn-evals qualify \
     --case agentclinic-01-home-page \
     --host-profile <host-profile.json>
   ```

6. If qualification passes, operate a trial on the Mac.

   ```bash
   uv run --frozen satyrn-evals run \
     --case agentclinic-01-home-page \
     --provider nono \
     --host-profile <host-profile.json> \
     --run-root <run-root>
   ```

The [historical Metal record](research/2026-12-13-macos-metal-gate.md) used
weights with digest
`e00082f779fa385cee8c68a3ec8833a75778cc87272240b942f74e0b8243e520`.
The current harness rejects those weights. Read that record for historical
evidence, not for the current operator procedure.

## Outputs

The run id has the form `pydantic-evals-<UTC stamp>-<six hex digits>`. Each
trial writes these files with its own run id:

| Path | Content |
| --- | --- |
| `<run-root>/runs/<run-id>/result.json` | The public record and the result authority |
| `<run-root>/workspaces/<run-id>/` | The workspace copy for the agent |
| `<run-root>/runs/<run-id>/instruction.md` | The instruction to the agent |
| `<run-root>/runs/<run-id>/pristine.json` | The hash of each workspace file before the run |
| `<run-root>/runs/<run-id>/agent-config.json` | The frozen agent, command, and command hash |
| `<run-root>/runs/<run-id>/agent.trace.jsonl` | The agent trace |
| `<run-root>/runs/<run-id>/agent.stderr.log` | The agent standard error |
| `<run-root>/runs/<run-id>/grader.json` | The grader result |
| `<run-root>/runs/<run-id>/grader-<n>.stdout.log` | The standard output of check `n` |
| `<run-root>/runs/<run-id>/grader-<n>.stderr.log` | The standard error of check `n` |

Start with `result.json`. It holds `status`, `mechanical_status`,
`check_status`, the outcome of each check, the error block, the run capture
metrics, the sandbox profile hashes, and the timing. The `metrics.trace` value
is `measured`, `missing`, or `corrupt`. A malformed terminated final line, a
blank non-final line, invalid UTF-8, or a trace read error reports `corrupt`
and missing trace-derived metrics. The record still writes. The
[harness design](specs/2026-12-13-eval-harness-design.md#the-public-record)
describes each field.

Git ignores the default run root, because `.gitignore` lists `/runs/`.

## Model-free and sandbox tests

The fixture proof requires the pull request #31 case layer. On PR30, the case
test is absent. On the stacked case layer, set `SATYRN_HOST_PROFILE` to run it:

```bash
SATYRN_HOST_PROFILE=<host-profile.json> uv run --frozen pytest \
  tests/cases/test_agentclinic_case.py -v
```

The real Nono rows are opt-in. They need the sandbox and take a few minutes:

```bash
SATYRN_HOST_PROFILE=<host-profile.json> SATYRN_REAL_NONO=1 uv run --frozen pytest \
  tests/test_nono_integration.py -v
```

Without `SATYRN_REAL_NONO=1`, the rows are skipped, and a skip is not a pass.
Plain `uv run --frozen pytest` skips the rows and the fixture proof when the
profile is not set.

## Current limits

1. Issue [#29](https://github.com/satyrn-ai/satyrn-evals/issues/29): the
   verifier runs agent code in its own process. An agent can read the hidden
   grader and can stop the verifier. As a result, a check outcome cannot judge
   model quality yet.
2. Issue [#33](https://github.com/satyrn-ai/satyrn-evals/issues/33) tracks
   `/proc` isolation for processes that share a user id.
3. Issue [#36](https://github.com/satyrn-ai/satyrn-evals/issues/36) tracks a
   fresh real trial of the fourteen-check case.
4. On macOS, command cleanup covers descendants that keep a parent link to a
   live tracked process, including `setsid` descendants. A process that
   double-forks and reparents to `launchd` before the tracker finds it can stay
   alive. Linux cgroup cleanup does not have this limit.

The [harness verification note](research/2026-12-13-m3.3-harness-verification.md)
holds the current evidence and the security limitation. Read it before you
treat a check outcome as a claim about a model.

## Troubleshooting

| Symptom | Cause | Action |
| --- | --- | --- |
| `SATYRN_DEVENV_TOOLCHAIN must name the devenv toolchain fragment` | Not in a devenv shell | Enter `devenv shell` |
| `SATYRN_DEVENV_TOOLCHAIN must be an absolute path: ...` | The variable names a relative path | Enter `devenv shell` again |
| `Cannot read the toolchain fragment ...` | The fragment is absent, unreadable, or malformed | Enter `devenv shell` again |
| `Toolchain fragment revisions.pi must be 1.10.0, not ...` | The fragment revision disagrees with the pin | Enter `devenv shell` again, or change the pin in a reviewed change |
| `SATYRN_GRADER_VENV must name the devenv grader environment` | `SATYRN_GRADER_VENV` is absent or empty | Enter `devenv shell` and generate the profile in that shell |
| `SATYRN_GRADER_VENV must be an absolute path: ...` | The variable names a relative path | Enter `devenv shell` again |
| `The grader environment lacks an executable bin/python: ...` | The grader environment is missing or incomplete | Enter `devenv shell` again and prepare it from the case workspace `uv.lock` |
| `The grader environment lacks the pyvenv.cfg file: ...` | The grader environment is missing its config file, or `pyvenv.cfg` is not a regular file | Enter `devenv shell` again and prepare it from the case workspace `uv.lock` |
| `PermissionError: ... pyvenv.cfg` or `Failed to import the site module` in the verifier | The generated profile lacks the `pyvenv.cfg` file entry, or an old profile predates the fix | Generate the profile again and do not grant the `<venv>` directory |
| `The grader environment lacks the Python site-packages directory: ...` | The grader environment is incomplete or names another Python version | Enter `devenv shell` again and check the pinned Python 3.14 interpreter |
| `The host profile runs pi 1.6.1, and the record names pi 1.10.0` | Pi reports another version | Use the Pi executable from the devenv fragment |
| `model_path must be absolute: ...` | The weights path is relative | Supply an absolute path |
| `model_path must be a regular file: ...` | The weights path is absent or not a file | Supply the absolute path of the pinned weights |
| `output must not replace the <input> file: ...` | The output path names an input file or a symlink alias of one | Choose a separate output path. All input files, including the pinned `SOURCE.json`, and any existing output stay unchanged |
| `Safe command cleanup requires a writable cgroup v2 delegation: ...` | The host cannot create a cgroup in its current cgroup directory | Enable cgroup v2 delegation for the user session, or use a host with writable delegation. The preflight fails before it starts a command |
| `Safe command cleanup requires cgroup v2 and /proc/self/cgroup: ...` | The host does not expose cgroup v2 | Use a Linux host with cgroup v2 |
| `Safe command cleanup requires Linux cgroup v2 or macOS process cleanup; unsupported platform: ...` | The host is not Linux or macOS | Use a Linux host with cgroup v2 or a supported macOS host for `qualify` and `run` |
| `Safe command cleanup requires Linux pidfd support for the worker: ...` | The host cannot open or close a pidfd | Use a Linux host with pidfd support. The preflight fails before it starts a command |
| `Safe command cleanup requires macOS process cleanup: ...` | The Mac lacks a required process cleanup interface or the preflight helper faulted | Use a supported macOS host. The preflight fails before it starts a command |
| `satyrn-evals: skipped grader sync: the PR #31 case workspace is absent` | The PR #31 case workspace is not in this worktree | Use the PR #31 case layer for the real grader environment. Do not use a minimal fake grader environment as evidence |
| `Model digest ... does not match the pinned model digest ... for qwen3.8-27b` | The weights differ from the pin | Use the pinned weights. Do not change the pin in this cycle |
| `model_sha256 names weights other than the pinned model ...` | The profile digest disagrees with the weights or the pin | Use the pinned weights and generate the profile again |
| `model_sha256 mismatch: expected ..., got ...` | The profile digest differs from the weights file digest | Generate the profile again from the pinned weights, or set `model_sha256` to the file digest |
| `model_id must be the pinned model ...` | The optional `model_id` value differs from the pin | Remove `model_id`, or set the pinned id |
| `toolchain_paths must contain pi, python, llama.cpp, and shell` | The profile lacks a required toolchain | Generate the profile again, or add the toolchain with an absolute path |
| `The case names the model ..., and Pi runs the pinned model ...` | `metadata.model` differs from the prefixed pinned id | Change the case in a reviewed change |
| `The host profile names no uv executable` | No `toolchain_paths.python` entry names `uv` | Enter `devenv shell` and generate the profile again |
| A check failed and the cause is unclear | The grader logs the cause | Read `grader-<n>.stderr.log` and the error block of `result.json` |
| The agent stopped | The agent logs the cause | Read `agent.stderr.log` and `metrics.trace` in `result.json` |
