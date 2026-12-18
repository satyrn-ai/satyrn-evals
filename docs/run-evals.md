# Operate the eval harness

This guide is for a developer who operates the harness on a host. It is not a
published package and not a supported product workflow. The
[harness design](specs/2026-12-13-eval-harness-design.md) states the contract,
and the [case format](specs/2026-12-13-eval-case-format-design.md) states the
case.

## Prerequisites

1. Install [devenv](https://devenv.sh/getting-started/) and enter the shell.
   The shell supplies Python 3.14, `uv`, and the pinned `llama-server`.

   ```bash
   devenv shell
   ```

2. Synchronize the locked dependencies and install the Git hooks.

   ```bash
   uv sync --frozen
   uv run --frozen prek install
   ```

3. Prepare a host that has Nono, the pinned inference server, Pi, Python, and
   a shell. The pinned revisions are in `src/satyrn_evals/SOURCE.json`.

4. Make a host profile from
   [`docs/host-profile.example.json`](host-profile.example.json). Give each
   entry an absolute path.

   The profile must agree with the pinned model. Write these values:

   - `schema_version`: `2`.
   - `providers.nono.package_revision`: the Nono version.
   - `inference_executable`: the absolute path to `llama-server`.
   - `inference_package_revision`: the pinned revision, for example
     `b9190+b64739ea393b3c9d07cc9907e0a611f707838051`.
   - `model_path`: the absolute path to the weights.
   - `model_sha256`: the digest of the weights. It must equal the digest of the
     file and the digest in `SOURCE.json`.
   - `toolchain_paths`: `pi`, `python`, `llama.cpp`, and `shell`. You can also
     add `node`.

   The harness hashes the model file itself. A profile cannot claim weights
   that it does not hold. The harness reads the pinned model id
   `qwen3.8-27b`, and Pi addresses it as `satyrn-local/qwen3.8-27b`. The
   `metadata.model` value of the case must be that prefixed id.

## Warning

A qualification and a trial use the host and the sandbox. A trial also starts
the inference server, uses the GPU, and starts an agent. The commands below
write data below the run root and can use much of the GPU memory. Do not
operate a qualification or a trial for a documentation task.

## Qualify the case

The fixture proof starts no inference, uses no GPU, and starts no agent. It
applies the known-good and known-broken baselines and operates the grader in
the sandbox. The host profile still names the model file, because the contract
hashes its bytes.

```bash
uv run --frozen satyrn-evals qualify \
  --case agentclinic-01-home-page \
  --host-profile <host-profile.json>
```

The command prints one JSON line and returns one exit code.

| Result | Output | Exit code |
| --- | --- | --- |
| The proof passed | `{"case": "agentclinic-01-home-page", "passed": true}` | 0 |
| A stage failed | `{"case": "...", "passed": false, "fault": {"stage": "...", "message": "..."}}` | 1 |

The `fault.stage` value separates a case fault from a provider fault.

## Operate a trial

```bash
uv run --frozen satyrn-evals run \
  --case agentclinic-01-home-page \
  --provider nono \
  --host-profile <host-profile.json> \
  --run-root <run-root>
```

`--provider` accepts only `nono`. `--run-root` defaults to `runs/`. The command
prints one JSON line that holds the absolute path of the record. Exit code 0
reports a mechanically valid trial. A failed check is a result and not a
mechanical fault, so such a trial also returns 0. Exit code 1 reports a
mechanical fault.

## Outputs

The run id has the form `pydantic-evals-<UTC stamp>-<six hex digits>`. One
trial writes these paths:

| Path | Content |
| --- | --- |
| `<run-root>/runs/<run-id>/result.json` | The public record and the authority on the result |
| `<run-root>/workspaces/<run-id>/` | The workspace copy that the agent used |
| `<run-root>/runs/<run-id>/instruction.md` | The instruction that the agent received |
| `<run-root>/runs/<run-id>/pristine.json` | The hash of each workspace file before the agent ran |
| `<run-root>/runs/<run-id>/agent-config.json` | The frozen agent, its command, and its command hash |
| `<run-root>/runs/<run-id>/agent.trace.jsonl` | The agent trace |
| `<run-root>/runs/<run-id>/agent.stderr.log` | The standard error of the agent |
| `<run-root>/runs/<run-id>/grader.json` | The grader result |
| `<run-root>/runs/<run-id>/grader-<n>.stdout.log` | The standard output of check `n` |
| `<run-root>/runs/<run-id>/grader-<n>.stderr.log` | The standard error of check `n` |

Read `result.json` first. It holds `status`, `mechanical_status`,
`check_status`, the outcome of each check, the error block, the run capture
metrics, the sandbox profile hashes, and the timing. The `metrics.trace` value
is `measured`, `missing`, or `corrupt`. The
[harness design](specs/2026-12-13-eval-harness-design.md#the-public-record)
states each field.

The default run root is not tracked by Git, because `.gitignore` holds `/runs/`.

## Model-free and sandbox tests

The test suite includes the same fixture proof. Set the profile to operate it:

```bash
SATYRN_HOST_PROFILE=<host-profile.json> uv run --frozen pytest \
  tests/cases/test_agentclinic_case.py -v
```

The real Nono rows are opt-in. They need the sandbox and a few minutes:

```bash
SATYRN_HOST_PROFILE=<host-profile.json> SATYRN_REAL_NONO=1 uv run --frozen pytest \
  tests/nono/test_nono_integration.py -v
```

Without `SATYRN_REAL_NONO=1` the rows skip, and a skip is not a pass. The plain
`uv run --frozen pytest` command skips both the rows and the fixture proof when
the profile is not set.

## Current limits

1. Issue [#29](https://github.com/satyrn-ai/satyrn-evals/issues/29): the
   verifier operates agent code in its own process. An agent can read the hidden
   grader and can stop the verifier. Thus a check outcome cannot yet judge model
   quality.
2. Issue [#33](https://github.com/satyrn-ai/satyrn-evals/issues/33) tracks the
   `/proc` isolation for processes with the same user id.
3. Issue [#36](https://github.com/satyrn-ai/satyrn-evals/issues/36) tracks a
   fresh real trial of the fourteen-check case.

The [harness verification note](research/2026-12-13-m3.3-harness-verification.md)
holds the evidence and the security limitation. Read it before you use a check
outcome as a claim about a model.

## Troubleshooting

| Symptom | Cause | Action |
| --- | --- | --- |
| `model_sha256 names weights other than the pinned model` | The profile names other weights | Set `model_path` and `model_sha256` to the pinned weights, or change `SOURCE.json` in a reviewed change |
| `model_sha256 mismatch: expected ..., got ...` | The file does not have the digest that the profile names | Make the profile digest equal the digest of the file |
| `model_id must be the pinned model ...` | The optional `model_id` value differs from the pin | Remove `model_id`, or set the pinned id |
| `The case names the model ..., and Pi runs the pinned model ...` | `metadata.model` differs from the prefixed pinned id | Change the case in a reviewed change |
| `toolchain_paths must contain pi, python, llama.cpp, and shell` | A required toolchain is absent from the profile | Add the toolchain with an absolute path |
| `The host profile names no uv executable` | No entry of `toolchain_paths.python` is named `uv` | Add the absolute path of `uv` |
| A check failed and the cause is not clear | The grader wrote a diagnostic | Read `grader-<n>.stderr.log` and the error block of `result.json` |
| The agent stopped | The agent wrote a diagnostic | Read `agent.stderr.log` and `metrics.trace` in `result.json` |

No tool can guarantee ASD-STE100 compliance.
