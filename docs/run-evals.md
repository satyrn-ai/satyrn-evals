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

3. Generate the host profile from the devenv fragment.

   ```bash
   uv run --frozen satyrn-evals host-profile \
     --output <host-profile.json>
   ```

   The command reads `SATYRN_DEVENV_TOOLCHAIN` and `SATYRN_GRADER_VENV`. It
   makes sure that Pi reports `1.10.0` and that the grader environment is
   complete. It writes schema version 3 and it does not read the model weights.
   The output path must not name an input file or a symlink alias of one. The
   inputs are the fragment, the pinned `SOURCE.json`, the grader files, the
   inference executable, and the toolchain files. It writes no profile on a
   fault, prints the error to standard error, and returns exit code 1. On
   success, it prints `{"host_profile": "<absolute-output-path>"}` and returns
   exit code 0. The [host profile example](host-profile.example.json) shows the
   schema of the generated file.

4. Supply the absolute weights path, the model id, and the context window.
   Generate one model profile for each model.

   ```bash
   uv run --frozen satyrn-evals model-profile \
     --model-id qwen3.8-27b \
     --model-path /absolute/path/to/qwen.gguf \
     --context-window 32768 \
     --output /absolute/path/to/qwen.json
   ```

   The command requires `--model-id`, `--model-path`, `--context-window`, and
   `--output`. It measures the SHA-256 digest of the supplied weights file and
   writes that digest in the profile. Qwen is one example model. The package
   supplies no default model id, weights digest, or context window.

   The command has four generic sampling defaults. The operator can override
   each one with its option.

   | Setting | Option | Default |
   | --- | --- | --- |
   | Maximum output tokens | `--max-output-tokens` | 4096 |
   | Seed | `--seed` | 1 |
   | Temperature | `--temperature` | 0 |
   | Top-p | `--top-p` | 1 |

   `--model-sha256` is an optional expected digest. Use it to make sure that
   the weights file is the intended one. When the measured digest differs from
   the expected digest, the command stops and writes no output. The error
   names both digests.

   ```bash
   uv run --frozen satyrn-evals model-profile \
     --model-id qwen3.8-27b \
     --model-path /absolute/path/to/qwen.gguf \
     --model-sha256 <expected-digest> \
     --context-window 32768 \
     --output /absolute/path/to/qwen.json
   ```

   The command writes one schema version 1 model profile. It starts no
   inference and uses no GPU. The
   [model profile example](model-profile.example.json) shows the schema of the
   generated file. To generate a profile for another model, supply that model
   id, weights path, and context window.

5. Use the generated host and model profiles with `qualify` and `run`. The
   `qualify` command needs only the host profile. The `run` command needs both
   profiles.

Use a Linux host with cgroup v2 and a writable delegated cgroup directory. The
Nono provider puts each command in its own cgroup, moves the worker into that
cgroup before it starts a child, and stops the command tree through the kernel
cgroup and a pidfd. The preflight opens and closes a pidfd for its own process.
It also creates, kills, and removes a probe cgroup. The preflight fails with
`Safe command cleanup requires ...` when the host lacks that support. It starts
no command after that fault. Darwin support is deferred to issue #38.

New runs use Pi `1.10.0`. Historical public records remain Pi `1.6.1`, so do
not compare new agent results directly with them. The model profile loader
hashes the model file. Pi runs the selected model id with the `satyrn-local/`
provider prefix, so the default `qwen3.8-27b` runs as
`satyrn-local/qwen3.8-27b`. The case holds no model field. The selected model
profile is the one model authority for a trial.

Case grader dependencies stay owned by the case workspace `uv.lock`. The devenv
shell supplies the grader environment from that lock. The operator supplies no
dependency path. The project environment does not need the grader dependencies.
The fragment does not package them, and this cycle does not move case
dependencies into Nix.

## macOS

Darwin support is deferred to issue #38. On Linux, the devenv shell selects the
CUDA `llama-server`. This branch makes no Darwin build, shell, or Metal claim.

## Warning

The `model-profile` command reads the model weights. Both commands below use
the host and the sandbox. A trial also starts the inference server and an
agent, so it uses the GPU and can take most of its memory. A trial writes its
data under the run root. Do not run a qualification or a trial for a
documentation task.

## Qualify the case

The fixture proof runs the grader against the known-good and known-broken
baselines in the sandbox. It starts no inference server and no agent, and it
does not use the GPU. It needs no model profile and no model weights. The host
profile holds the host toolchain and no model field.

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
  --model-profile <model-profile.json> \
  --run-root <run-root> \
  --runs <run-count>
```

`--host-profile` and `--model-profile` are both required. `--provider` accepts
only `nono`, `--run-root` defaults to `runs/`, and `--runs` defaults to 1.
`--runs` gives the number of independent trials for the case. Each trial has
its own run id, workspace, and record. The command line refuses 0 and negative
values. The command prints the absolute path of each record as a JSON string
on one line. Exit code 0 means every trial is mechanically valid. A failed
check is a result, not a mechanical fault, so such a trial also returns 0. Exit
code 1 reports a mechanical fault.

## One case with two model profiles

One host profile works with each model that the host holds. The case files do
not change, and the case id and case hash stay the same. Select each model
with its own model profile:

```bash
uv run --frozen satyrn-evals model-profile \
  --model-id qwen3.8-27b \
  --model-path /absolute/path/to/qwen.gguf \
  --context-window 32768 \
  --output /absolute/path/to/qwen.json

uv run --frozen satyrn-evals model-profile \
  --model-id other-model \
  --model-path /absolute/path/to/other.gguf \
  --context-window 32768 \
  --output /absolute/path/to/other.json

uv run --frozen satyrn-evals run \
  --case agentclinic-01-home-page \
  --provider nono \
  --host-profile <host-profile.json> \
  --model-profile /absolute/path/to/qwen.json \
  --runs 6

uv run --frozen satyrn-evals run \
  --case agentclinic-01-home-page \
  --provider nono \
  --host-profile <host-profile.json> \
  --model-profile /absolute/path/to/other.json \
  --runs 6
```

Each record names the selected model in `model`, the weights digest in
`model_sha256`, the model profile digest in `sandbox.model_profile_sha256`, and
the retained profile at `artifacts.model_profile`. The attempt copies the
selected model profile to `model-profile.json` in the trial artifacts. Both
record sets hold the same `case_sha256`. The
[harness design](specs/2026-12-13-eval-harness-design.md#the-public-record)
describes each field.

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
| `<run-root>/runs/<run-id>/model-profile.json` | The selected model profile, copied without change |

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
test is absent. The offline case tests live in
`tests/cases/test_agentclinic_case.py`. The real sandbox proof lives in
`tests/cases/test_agentclinic_sandbox.py`. Generate the schema version 3 host
profile from the devenv fragment with the `host-profile` command. The
`host-profile` command takes no model weights input. Generate the schema
version 1 model profile with the `model-profile` command. Supply the model
id, the weights path, and the context window. The command measures the weights
digest:

```bash
uv run --frozen satyrn-evals host-profile \
  --output <host-profile.json>

uv run --frozen satyrn-evals model-profile \
  --model-id qwen3.8-27b \
  --model-path <absolute-path> \
  --context-window 32768 \
  --output <model-profile.json>
```

Set both `SATYRN_HOST_PROFILE` and `SATYRN_MODEL_PROFILE` to run the real
sandbox proof:

```bash
SATYRN_HOST_PROFILE=<host-profile.json> \
SATYRN_MODEL_PROFILE=<model-profile.json> \
uv run --frozen pytest tests/cases/test_agentclinic_sandbox.py -v
```

The real Nono rows are opt-in. They need the sandbox and take a few minutes:

```bash
SATYRN_HOST_PROFILE=<host-profile.json> SATYRN_REAL_NONO=1 uv run --frozen pytest \
  tests/test_nono_integration.py -v
```

The fixture proof needs no inference server, no agent, and no GPU. It does not
operate a model. Without `SATYRN_REAL_NONO=1`, the Nono rows are skipped, and a
skip is not a pass. Plain `uv run --frozen pytest` skips the rows and the
fixture proof when the profiles are not set.

## Current limits

1. Issue [#29](https://github.com/satyrn-ai/satyrn-evals/issues/29): the
   verifier runs agent code in its own process. An agent can read the hidden
   grader and can stop the verifier. As a result, a check outcome cannot judge
   model quality yet.
2. Issue [#33](https://github.com/satyrn-ai/satyrn-evals/issues/33) tracks
   `/proc` isolation for processes that share a user id.
3. Issue [#36](https://github.com/satyrn-ai/satyrn-evals/issues/36) tracks a
   fresh real trial of the fourteen-check case.
4. Issue [#38](https://github.com/satyrn-ai/satyrn-evals/issues/38) tracks
   Darwin build and Metal host support.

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
| `model.path must be absolute: ...` | The weights path in the model profile is relative | Generate the model profile again with an absolute weights path |
| `model.path must be a regular file: ...` | The weights path is absent or not a file | Supply the absolute path of the selected weights |
| `model.id must contain no whitespace or control characters` | The model id contains whitespace or a control character | Choose a model id with no whitespace or control character |
| `model.sha256 must contain 64 lowercase hexadecimal digits` | The profile digest has another form | Set the digest to the 64 lowercase hexadecimal digits of the weights file |
| `schema_version must be 1 for a model profile` | The file is not a schema version 1 model profile | Generate the model profile again with `satyrn-evals model-profile` |
| `output must not replace the <input> file: ...` | The output path names an input file, a symlink alias, or the weights file | Choose a separate output path. All input files and any existing output stay unchanged |
| `Safe command cleanup requires a writable cgroup v2 delegation: ...` | The host cannot create a cgroup in its current cgroup directory | Enable cgroup v2 delegation for the user session, or use a host with writable delegation. The preflight fails before it starts a command |
| `Safe command cleanup requires cgroup v2 and /proc/self/cgroup: ...` | The host does not expose cgroup v2 | Use a Linux host with cgroup v2 |
| `Safe command cleanup requires Linux pidfd support for the worker: ...` | The host cannot open or close a pidfd | Use a Linux host with pidfd support. The preflight fails before it starts a command |
| `satyrn-evals: skipped grader sync: the PR #31 case workspace is absent` | The PR #31 case workspace is not in this worktree | Use the PR #31 case layer for the real grader environment. Do not use a minimal fake grader environment as evidence |
| `model.sha256 mismatch: expected ..., got ...` | The `--model-sha256` expected digest or the `model.sha256` value differs from the measured weights file digest | Supply the digest of the selected weights file, or generate the profile again without `--model-sha256` |
| `the following arguments are required: ...` | A required command option is absent, for example `--model-id` or `--context-window` | Supply the named option with the selected value |
| `schema_version 2 is no longer supported; generate a schema version 3 host profile and a schema version 1 model profile` | The host profile uses the older schema version 2 | Generate a schema version 3 host profile and a schema version 1 model profile. The harness does not infer a model profile from an old host profile |
| `schema_version must be 3 for a host profile` | The host profile uses a schema version other than 3 | Generate the host profile again with `satyrn-evals host-profile` |
| `A schema version 3 host profile holds no model fields: ...` | The host profile holds a `model_` field | Remove the model field. It belongs in the model profile |
| `toolchain_paths must contain pi, python, llama.cpp, and shell` | The profile lacks a required toolchain | Generate the profile again, or add the toolchain with an absolute path |
| `The host profile names no uv executable` | No `toolchain_paths.python` entry names `uv` | Enter `devenv shell` and generate the profile again |
| A check failed and the cause is unclear | The grader logs the cause | Read `grader-<n>.stderr.log` and the error block of `result.json` |
| The agent stopped | The agent logs the cause | Read `agent.stderr.log` and `metrics.trace` in `result.json` |
