# Run the eval harness

This guide shows a developer how to run the harness on a host. Satyrn Evals is
still under development: there is no published package and no supported product
workflow yet. The [harness design](specs/2026-12-13-eval-harness-design.md)
defines the runtime contract. The
[case format design](specs/2026-12-13-eval-case-format-design.md) defines the
case directory.

## Repository prerequisites

The repository contains the case files at
`cases/agentclinic-01-home-page/`, the case workspace `uv.lock`, and the host
profile example. The shell skips the grader sync when the case workspace is
absent. Do not use a minimal fake grader environment as evidence.

## Prerequisites

1. Install [devenv](https://devenv.sh/getting-started/) and enter the shell. The
   devenv shell provides Python 3.14, `uv`, the pinned `llama-server`, and Pi
   `1.10.0`. It exports `SATYRN_DEVENV_TOOLCHAIN` as the absolute path of the
   read-only toolchain fragment, and it exports `SATYRN_GRADER_VENV` as the
   absolute path of the grader environment. When the case workspace
   `cases/agentclinic-01-home-page/workspace/uv.lock` exists, the shell
   prepares that environment from the lock with `uv sync --frozen`. When the
   case workspace is absent, the shell prints
   `satyrn-evals: skipped grader sync: the case workspace is absent`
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

   The Nono declaration pins `nono-py==0.16.0+satyrn.1`. The host profile
   records that package revision. Preflight compares the pinned revision, the
   host profile revision, and the installed version as exact text. If the host
   profile names another revision, generate the host profile again.

   To use a model whose PQ2_0 weights need the PrismML llama.cpp fork, pass
   `--inference-executable <path>` with the PrismML `llama-server`. The
   server must report build `12335` and commit `2a9effa08`. The profile
   records revision `prism-b12335-2a9effa+2a9effa08` and grants the executable
   and its directory. The upstream llama.cpp server remains the default.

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

   The command has six generic model defaults. The operator can override each
   one with its option.

   | Setting | Option | Default |
   | --- | --- | --- |
   | Maximum output tokens | `--max-output-tokens` | 4096 |
   | Seed | `--seed` | 1 |
   | Temperature | `--temperature` | 0 |
   | Top-p | `--top-p` | 1 |
   | Top-k | `--top-k` | 0 |
   | Thinking level | `--thinking` | `off` |

   The thinking level is one of `off`, `low`, `medium`, `high`, or `max`. Older
   schema version 1 profiles without `top_k` or `thinking` still load. They use
   `top_k: 0` and `thinking: off`.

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
   profiles. Before a long batch, use `check-inference` with both profiles to
   prove that the selected server loads the selected weights.

Use a Linux host with cgroup v2 and a writable delegated cgroup directory, or
use a supported macOS host. A Linux container host must also meet the
[container host requirements](#linux-container-hosts). On Linux, the Nono provider puts each command in
its own cgroup, moves the worker into that cgroup before it starts a child, and
stops the command tree through the kernel cgroup and a pidfd. The preflight
opens and closes a pidfd for its own process. It also creates, kills, and
removes a probe cgroup. On macOS, the Nono provider uses the pinned `nono-py==0.16.0+satyrn.1` fork.
Satyrn kills only the Python worker. The Nono supervisor stops the command
tree and publishes the cleanup result in `status.json`. Satyrn puts the control
directory and its `lifecycle` directory beside the trusted sandbox profile,
with mode `0700`. The sandbox profile gives the command no write grant for the
control directory or its parents. The macOS preflight operates `/usr/bin/true`
with the base read-only grants, blocked network, no inherited environment, and
a five-second command timeout. The probe uses a new private lifecycle directory.
It passes only when the command returns exit code 0 and the status ends in
`succeeded`. The preflight fails with `Safe command cleanup requires ...` when
the host lacks that support. It starts no command after that fault.

The macOS supervisor creates `status.json` exclusively and publishes updates
with atomic replacement. The document has version 1 and a `state` value of
`starting`, `running`, `cleaning`, `succeeded`, or `failed`. Satyrn treats only
`succeeded` as successful cleanup. Satyrn waits up to six seconds for a final
state. If the same supervisor process is not alive while the state is not
final, Satyrn reads `status.json` again. Satyrn records a cleanup error when
the fresh document is not final, is absent, or is malformed. The supervisor
can make two cleanup attempts of two seconds each. The other two seconds cover
process scheduling and file publication. Linux keeps its two-second cgroup
deadline.

New runs use Pi `1.10.0`. Historical public records remain Pi `1.6.1`, so do
not compare new agent results directly with them. The model profile loader
hashes the model file. Pi runs the selected model id with the `satyrn-local/`
provider prefix. For example, `qwen3.8-27b` runs as
`satyrn-local/qwen3.8-27b`. The case holds no model field. The selected model
profile is the one model authority for a trial.

Case grader dependencies stay owned by the case workspace `uv.lock`. The devenv
shell supplies the grader environment from that lock. The operator supplies no
dependency path. The project environment does not need the grader dependencies.
The fragment does not package them, and this cycle does not move case
dependencies into Nix.

## Linux container hosts

The requirements in this section apply to any suitable GPU on a Linux
container host. The [RunPod operator note](research/2026-12-23-runpod-operator-note.md)
records one container host that needed local workarounds.

### Linux container host requirements

1. The host kernel must use cgroup v2. The host must delegate a writable cgroup
directory to the user session. The Nono provider creates one cgroup for each
command. The host must not block cgroup creation or removal.
2. The GPU must have at least 24 GB of VRAM. On Linux, the pinned
   `llama-server` in `nix/llama-cpp-b9190.nix` sets
   `CMAKE_CUDA_ARCHITECTURES=80-virtual;80-real;86-real;89-real;90-real;120a-real`.
   The build includes device code and PTX for these targets:

   - `80-real`: A100.
   - `86-real`: RTX 3090, RTX A5000, A40.
   - `89-real`: RTX 4090, L4, L40S, RTX 6000 Ada.
   - `90-real`: H100, H200.
   - `120a-real`: RTX 5090, RTX PRO 6000 Blackwell.
   - `80-virtual`: PTX for GPUs newer than target 80.

   Trial-verified GPUs:

   - No trial-verified GPU.

   Add a GPU model to this list only after a real trial on that GPU completes.
   The [build record](research/2026-12-29-nvidia-gpu-architectures-build.md)
   records the build measurements.
3. The pinned `llama-server` resolves the CUDA driver library from
`/run/opengl-driver/lib`. Expose the host driver library on that path in the
container.
4. The harness selects one Linux NVIDIA GPU device node that matches
`/dev/nvidia[0-9]+`. With one device node, it selects that node automatically.
With several nodes, pass `--gpu-device <index>` to `run`. If stdin is a
terminal, the command prompts once on stderr. Without a terminal and without
`--gpu-device`, the command fails and lists the available indices. With no
device node, the command fails before inference starts. `qualify` needs no
GPU. The inference and hardware-enabled agent sandboxes grant the selected
device node, `/dev/nvidiactl`, `/dev/nvidia-uvm`, `/dev/nvidia-uvm-tools`,
and `/dev/nvidia-caps`. Expose these nodes in the container. The trial record
names the selected device path.
5. A container without user namespaces needs a `nixbld` group and Nix build
users. Create them as root before you enter the development shell. The command
syntax depends on the distribution. For a Debian-based container:

   ```bash
   groupadd --system nixbld
   for index in $(seq 1 32); do
     useradd --system --gid nixbld --home-dir /var/empty \
       --shell /usr/sbin/nologin "nixbld${index}"
   done
   ```

6. A container volume can lack permission bits. If the image points its caches
at such a volume, set writable local cache paths before you run `uv`, `pip`,
Hugging Face, or virtual environment commands:

   ```bash
   export UV_CACHE_DIR=/root/.cache/uv
   export PIP_CACHE_DIR=/root/.cache/pip
   export HF_HOME=/root/.cache/huggingface
   export VIRTUALENV_OVERRIDE_APP_DATA=/root/.cache/virtualenv
   ```

7. Use [prerequisites](#prerequisites) step 4 to generate the model profile for
   the weights file in the container. The `model-profile` command measures the
   digest of the supplied weights file.

   The default model profile uses the model digest in
   `src/satyrn_evals/SOURCE.json`. If the digest of the model weights file in the
   container differs, read the digest of that file. To make a local pin for that
   weights file, change `model.sha256` in `src/satyrn_evals/SOURCE.json` to the
   digest of that weights file, then generate the model profile again with
   `satyrn-evals model-profile`. The profile and the public record carry the
   changed digest. Do not compare records from a local pin with records from the
   pinned digest, and do not use a changed pin for an evidence run. A separate
   model keeps the pinned `SOURCE.json` unchanged and uses the model profile
   overrides in [prerequisites](#prerequisites) step 4.
8. The host NVIDIA driver must be branch R580 or later (version 580 or later)
   for CUDA 13 minor version compatibility. The pinned CUDA 13.5 toolkit
   matches branch R620, and the new features in CUDA 13.5 need R620 or later.

## Warning

The `model-profile` command reads the model weights. Both commands below use
the host and the sandbox. A trial also starts the inference server and an
agent, so it uses the GPU and can take most of its memory. A trial writes its
data under the run root. Do not run a qualification or a trial for a
documentation task.

## Trial isolation and the run root

A trial does not write in the approved case directory. The harness copies the
case workspace to `<run-root>/workspaces/<run-id>/` and writes the record and
logs to `<run-root>/runs/<run-id>/`. Each trial also gets a separate scratch
directory, home directory, Pi state, and verifier directory. The Nono sandbox
gives the agent its workspace, scratch, Pi state, and declared tool paths, plus
the read-only runtime and system paths that the sandbox requires (for example
`/usr`, `/etc`, `/nix/store`, `/System/Library`, `/dev`, and `/sys`). On Linux
the harness grants only the named runtime proc entries (`/proc/self`,
`/proc/cpuinfo`, `/proc/filesystems`, `/proc/loadavg`, `/proc/meminfo`,
`/proc/stat`, and `/proc/version`), not the whole `/proc` directory. For
Linux hardware phases, `/proc/self` has read and write access for the CUDA
driver, and `/proc/devices` and `/proc/sys/vm/mmap_min_addr` have read access.
The worker starts the launcher through the Nono supervisor, which applies the
declaration in the launcher process. The launcher then execs the command in
place, so `/proc/self` names the sandboxed command. It denies
other host paths and external network access, and it allows only the local
inference server on loopback. The grader runs in a separate verifier sandbox.
The agent application runs in a third application sandbox. That
sandbox gets a copy of the workspace, a temporary directory, the Python
toolchain, and one loopback HTTP port. The verifier sandbox connects to that
port and runs the hidden tests over HTTP. It does not import application code
and does not render agent templates. Hidden tests can read workspace files as
data. For model contract checks, they parse source files without importing or
executing them. This
private environment keeps the approved case input unchanged, keeps trials
independent, and keeps the hidden grader, credentials, and unlisted host files
out of the agent sandbox. The agent cannot read the harness environment through
`/proc/<pid>/environ`.

Choose a writable directory with space for the workspace copies and records.
Use an absolute path outside the repository, for example
`/tmp/satyrn-evals-runs`. The harness creates the `runs/` and `workspaces/`
subdirectories under the root. You do not need to create them. The default
`runs/` is inside the repository, and `.gitignore` ignores it. A run root
inside the repository places the workspace copy below the repository. A
sandboxed `uv run` in the workspace can then try to read the parent repository
`pyproject.toml` and fail with `Operation not permitted`. An external run root
prevents this fault and keeps trial data out of the source tree. Keep the root
for as long as you need the records.

## Prompt sequence cases

A case can use one `inputs.instruction` file or an ordered `inputs.prompts`
directory of Markdown files. To author a sequence case, put the prompts in a
directory such as `cases/<case-id>/prompts/` and name the files with
zero-padded numeric prefixes, for example `01.md`, `02.md`, and `03.md`. Set
exactly one of the two prompt inputs. For a sequence, set `inputs.prompts`:

```yaml
inputs:
  prompts: prompts
  workspace: workspace
```

The loader sorts the prompt files by file name and joins their text for
`instruction.md` in that order. The sort compares names as text, so zero-pad
the numeric prefixes. For example, `10.md` sorts before `2.md`, and `02.md`
sorts before `10.md`. The grader and the workspace do not change. Run `qualify`
and `run` with the same host profile, model profile, and commands as a
single-prompt case.

A sequence trial keeps one agent session across the prompts. Pi runs one
command for each prompt with a 600-second timeout and stops at the first failed
or timed-out prompt. `satyrn-agent` runs the whole sequence in one command with
a 1200-second timeout and a request limit of 200. The trial records each prompt
at `prompts/NN.md`, each Pi response trace at `agent.trace.NN.jsonl`, and the
combined trace at `agent.trace.jsonl`. The sandbox keeps skills, extensions,
prompt templates, context files, themes, approvals, and MCP disabled for every
trial. Pi uses only `read`, `bash`, `edit`, and `write` with thinking off. A
case cannot add another tool. The
[prompt sequence policy](specs/2026-12-25-prompt-sequence-policy-design.md)
states the full rule.

## List the cases in a suite

The manifest records an optional suite name and prerequisite case id for each
approved case. List the approved cases, or one suite, with this command:

```bash
uv run --frozen satyrn-evals list-cases --suite agentclinic-workshop
```

The command prints one JSON object with the suite name and its case ids in
manifest order. It lists `{"cases": [...]}` when you omit `--suite`. The
prerequisite metadata records task order. It does not start the prerequisite,
and the single-case commands still run one case alone.

## Qualify the case

The fixture proof runs the grader against the known-good and known-broken
baselines in the sandbox. It starts no inference server and no agent, and it
does not use the GPU. It needs no model profile and no model weights. The host
profile holds the host toolchain and no model field.

Run `qualify` before `run` to prove the grader and the case wiring. `run` does
not call `qualify` and does not require a saved qualification result.

```bash
uv run --frozen satyrn-evals qualify \
  --case agentclinic-01-home-page \
  --host-profile <host-profile.json>
```

The command prints one JSON line. Its exit code reports the result.

| Result | Output | Exit code |
| --- | --- | --- |
| The proof passed | `{"case": "agentclinic-01-home-page", "passed": true}` | 0 |
| The proof completed but did not qualify | `{"case": "...", "passed": false}` | 1 |
| A stage failed | `{"case": "...", "passed": false, "fault": {"stage": "...", "message": "..."}}` | 1 |

The `fault.stage` value tells a case fault apart from a provider fault. A
`passed: false` result with no `fault` means the proof completed, but a baseline
check did not qualify.

## Check the inference server

`qualify` does not load model weights. Use `check-inference` before a long
batch to prove that the selected server loads the selected model in the
inference sandbox:

```bash
uv run --frozen satyrn-evals check-inference \
  --host-profile <host-profile.json> \
  --model-profile <model-profile.json>
```

The command loads and checks the profiles, runs provider preflight, starts the
selected server with the selected weights, waits for the health endpoint and
the expected accelerator offload evidence, then stops the server. It starts no
agent and grades no case. It prints one JSON line on success:

```json
{"model": "<model-id>", "passed": true}
```

Exit code 0 means the server loaded the model. Exit code 1 reports a load
fault and prints the runtime diagnostic on stderr. If the server exits before
it is ready, startup fails immediately with the exit code and the last runtime
errors. It does not wait for the full readiness timeout.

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

`--host-profile` and `--model-profile` are both required. `--provider` is
required and accepts only `nono`. `--run-root` defaults to `runs/`. Use an
absolute path outside the repository for the run root. `--runs` defaults to
1.
`--runs` gives the number of independent trials for the case. Each trial has
its own run id, workspace, and record. The command line refuses 0 and negative
values. The command prints the absolute path of each record as a JSON string
on one line. Exit code 0 means every trial is mechanically valid. A failed
check is a result, not a mechanical fault, so such a trial also returns 0. A
model parser error or a request-limit exit is a model outcome, so a trial
with only that fault also returns 0. Exit code 1 reports a mechanical fault.

## Preflight identity

Use `preflight-identity` before the first counted slot to generate the
expected configuration identity from the qualified case manifest, loaded case
data, model profile, agent command, and explicit policy flags:

```bash
uv run --frozen satyrn-evals preflight-identity \
  --case agentclinic-workshop-01-complaints-board \
  --model-profile <model-profile.json> \
  --agent satyrn-agent \
  --arm <arm-label> \
  --tool-allowlist read_file,write_file,edit_file,run_command
```

The command prints one JSON object with the case and instruction digests,
declared input digests, model identity, agent metadata, and command digest.
It does not start a sandbox or a model. Compare its fields with the first
trial record before counting the sample. The command accepts the same agent
policy flags as `run`. It validates the same agent restrictions.

## Use the satyrn-agent agent

`run` selects Pi by default. Add `--agent satyrn-agent` to run the
`satyrn-agent` command instead. Add `--agent satyrn-agent-pax` to run the
headless Satyrn Agent frontend through Pax. The Pax frontend supports one
prompt or an ordered prompt sequence in one saved conversation. It still
rejects completion follow-ups until that path exists.

The stock and Pax frontends expose different tool names. The stock Satyrn
Agent shell tool is `run_command`. The Pax coding profile exposes `shell`
instead. Declare the frontend-specific allowlist in each arm and record the
mapping in the preregistration. A headless Pax run sets `run.permissions` to
`full` and trusts only its isolated workspace. It stores native session events
below `DS4PY_HOME` when that variable is set, and merges all trusted session
logs into `agent.trace.jsonl`:

```bash
uv run --frozen satyrn-evals run \
  --case agentclinic-01-home-page \
  --provider nono \
  --agent satyrn-agent \
  --host-profile <host-profile.json> \
  --model-profile <model-profile.json> \
  --run-root <run-root>
```

The host profile must include a `toolchain_paths.satyrn-agent` list. Put the
`satyrn-agent` executable first and its `libds4` library after it. The
`SOURCE.json` version pin is `0.1.0`. Preflight runs `satyrn-agent --version`
and requires that version. The agent phase grants the selected model weights,
its toolchain paths, and the GPU; the harness starts no inference server and
the verifier gets no model or GPU grant.

`satyrn-agent` records session events below `$DS4PY_HOME/sessions/`. The
harness writes the output of the agent command to `agent.stdout.log` in the
trial artifacts, and it writes `agent.trace.jsonl` from those events. `satyrn-agent` emits
`model_usage` events with integer `input`, `output`, and `totalTokens` usage.
An `offload_evidence` event carries `backend`, `gpu`, `model`, and
`offload_state`; a complete event supplies the trial hardware offload
evidence. The version probe, usage events, and accelerator offload evidence
event come from Satyrn Agent pull request 110, so this harness needs that
release. A live Linux CUDA trial is still pending.

`satyrn-agent` also emits `configuration_effective` and
`capability_registered` events. The harness reads them into the public record.
`configuration_effective` names the remediation mode, the context-file and
skill policy, the explicit relative skill and extension paths, the
`tool_allowlist` list when one is selected, the
`compaction_keep_recent_tokens` integer when a compaction window is selected,
and the `completion_followups` object when completion follow-ups are selected.
`capability_registered` names each capability in the final runtime
composition, its class name, and whether the Pax frontend receives it. The
harness maps `guardrail_block` and `guardrail_replace` events into the trace
metrics. A `guardrail_replace` event with `intervention: timeout_replace`
increases `metrics.timeout_replacements`.

Add `--tool-allowlist <names>` to expose only the comma-separated Satyrn Agent
tools. The option is valid only with `--agent satyrn-agent`. When it is absent,
the default keeps every tool that the selected tool profile exposes. The list
stays fixed for the trial and changes the command digest and effective
configuration identity. For example:

```bash
uv run --frozen satyrn-evals run \
  --case agentclinic-01-home-page \
  --provider nono \
  --agent satyrn-agent \
  --tool-allowlist read_file,write_file,edit_file,run_command \
  --host-profile <host-profile.json> \
  --model-profile <model-profile.json> \
  --run-root <run-root>
```

Add `--prompt-limit <n>`, `--request-limit <n>`, and `--timeout-seconds <n>` to
bound one run. Use these options for a short validation smoke, not for a
counted trial. `--prompt-limit` runs only the first `n` prompts of an ordered
case and writes only those prompts to the trial artifact. `--request-limit`
overrides the Satyrn Agent request limit and is valid only with
`--agent satyrn-agent`. `--timeout-seconds` overrides the agent command
timeout for one run. The request limit changes the command digest. The
runtime configuration block records the effective prompt, request, and timeout
overrides. For example, a one-prompt skill validation
smoke can use:

```bash
uv run --frozen satyrn-evals run \
  --case agentclinic-medium-r2-feature-easy-superpowers \
  --provider nono \
  --agent satyrn-agent-pax \
  --tool-allowlist read_file,write_file,edit_file,shell \
  --prompt-limit 1 \
  --request-limit 40 \
  --timeout-seconds 300 \
  --host-profile <host-profile.json> \
  --model-profile <model-profile.json> \
  --run-root <run-root>
```

Add `--compaction-keep-recent-tokens <n>` to set the recent-context tail that
Satyrn Agent automatic compaction retains. The value is a positive integer
smaller than the model context window. The option is valid only with
`--agent satyrn-agent`. When it is absent, the default keeps the ds4-py tail
budget of `min(ctx // 10, 50000)` tokens. The value stays fixed for the trial
and changes the command digest and effective configuration identity. For
example:

```bash
uv run --frozen satyrn-evals run \
  --case agentclinic-01-home-page \
  --provider nono \
  --agent satyrn-agent \
  --compaction-keep-recent-tokens 8000 \
  --host-profile <host-profile.json> \
  --model-profile <model-profile.json> \
  --run-root <run-root>
```

Add `--completion-followups` to enable the fixed completion follow-up rule for
Satyrn Agent. The option is valid only with `--agent satyrn-agent`, and the
default is off. The rule sends `Continue.` up to three times after an empty
reply, `Continue.` once after a `finish_refused` event, and one skip-questions
prompt when a reply ends with `?`. The caps are part of the command digest and
the effective configuration identity. The agent runs the follow-ups in the
same session. The trial records the caps in
`configuration.runtime.completion_followups` and counts follow-up checks and
prompts in the trace metrics. It loads no extension, guard, acceptance gate,
or workflow hook. For example:

```bash
uv run --frozen satyrn-evals run \
  --case agentclinic-01-home-page \
  --provider nono \
  --agent satyrn-agent \
  --completion-followups \
  --host-profile <host-profile.json> \
  --model-profile <model-profile.json> \
  --run-root <run-root>
```

Add `--arm <label>` to name the experiment arm on the record. The arm stays
separate from the agent name and the model id:

```bash
uv run --frozen satyrn-evals run \
  --case agentclinic-01-home-page \
  --provider nono \
  --agent satyrn-agent \
  --arm "A1 v2" \
  --host-profile <host-profile.json> \
  --model-profile <model-profile.json> \
  --run-root <run-root>
```

## One case with two model profiles

One host profile works with each model that the host holds. The case files do
not change, and the case id and case hash stay the same. Select each model with
its own model profile:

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

`run` copies the case workspace, starts the inference server, runs the agent,
and then runs every case check in the verifier sandbox. It does not call
`qualify` or `check-inference` automatically. The command prints no progress
messages until it
finishes. Startup can take time while preflight, model hashing, inference
startup, model load, agent work, and grading run.

## macOS with Metal

The Darwin package uses Metal and Apple SDK 27.0 from the locked nixpkgs. Use an
Apple silicon Mac with a Metal-capable GPU. The shell builds one pinned server.
Do not use a different llama.cpp executable. The `host-profile`,
`check-inference`, `qualify`, and `run` commands operate on the Mac when the
selected weights are on the Mac. If the selected weights are on a Linux host,
use that Linux host with cgroup v2 for steps 4 to 6 and generate the profiles
there.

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
   selected weights. Generate the model profile with the model id, the weights
   path, and the context window of the selected model. The model profile loader
   compares the measured weights digest with the digest in the model profile.
   If the digest differs, do not use that file.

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
     --model-profile <model-profile.json> \
     --run-root <run-root>
   ```

The [historical Metal record](research/2026-12-13-macos-metal-gate.md) used
weights with digest
`e00082f779fa385cee8c68a3ec8833a75778cc87272240b942f74e0b8243e520`.
The package holds no rejecting model pin. `model-profile` measures the actual
weights digest and writes it in the model profile. The optional
`--model-sha256 f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d`
checks the intended example Qwen bytes. When the measured digest differs from
that expected digest, generation stops and writes no profile. Read that record
for historical evidence, not for the current operator procedure.

## Outputs

The run id has the form `pydantic-evals-<UTC stamp>-<six hex digits>`. Each
trial writes these files with its own run id:

| Path | Content |
| --- | --- |
| `<run-root>/runs/<run-id>/result.json` | The public record and the result authority |
| `<run-root>/workspaces/<run-id>/` | The workspace copy for the agent |
| `<run-root>/runs/<run-id>/instruction.md` | The instruction to the agent |
| `<run-root>/runs/<run-id>/pristine.json` | The hash of each workspace file before the run |
| `<run-root>/runs/<run-id>/agent-config.json` | The frozen agent, command hash, input content hashes, and input content digest |
| `<run-root>/runs/<run-id>/agent.trace.jsonl` | The agent trace |
| `<run-root>/runs/<run-id>/agent.trace.<n>.jsonl` | The Pi response trace for prompt `n` of a sequence |
| `<run-root>/runs/<run-id>/prompts/<n>.md` | Prompt `n` of a sequence |
| `<run-root>/runs/<run-id>/agent.stderr.log` | The agent standard error |
| `<run-root>/runs/<run-id>/inference.stdout.log` | The inference server standard output |
| `<run-root>/runs/<run-id>/inference.stderr.log` | The inference server standard error |
| `<run-root>/runs/<run-id>/application-<n>.stdout.log` | The application standard output for check `n` |
| `<run-root>/runs/<run-id>/application-<n>.stderr.log` | The application standard error for check `n` |
| `<run-root>/runs/<run-id>/grader.json` | The grader result |
| `<run-root>/runs/<run-id>/grader-<n>.stdout.log` | The standard output of check `n` |
| `<run-root>/runs/<run-id>/grader-<n>.stderr.log` | The standard error of check `n` |
| `<run-root>/runs/<run-id>/model-profile.json` | The selected model profile, copied without change |

Start with `result.json`. It holds `status`, `mechanical_status`,
`check_status`, the outcome of each check, `outcome_reason`, the error block,
the run capture metrics, the configuration block, the sandbox profile hashes,
and the timing. The `metrics.trace` value is `measured`, `missing`, or
`corrupt`. A malformed terminated final line, a blank non-final line, invalid
UTF-8, or a trace read error reports `corrupt` and missing trace-derived
metrics. The record still writes. The
[harness design](specs/2026-12-13-eval-harness-design.md#the-public-record)
describes each field.

The `configuration` block records `arm`, `command_sha256`, `inputs_sha256`,
`runtime`, and `effective_sha256`. `command_sha256` covers the effective agent
command, the declared input paths and their content hashes, and the model
arguments that the harness adds for Satyrn Agent. `inputs_sha256` covers the
declared extension and skill paths and their content hashes. `runtime` holds
the settings that the agent reported, or `null` when it reported none.
`runtime.model_profile` holds the effective model settings when Satyrn Agent
reports them. `runtime.completion_followups` holds the completion follow-up
caps and prompts when Satyrn Agent reports them.
`effective_sha256` is the digest of the arm, agent and model settings, command
and input digests, runtime settings, and registered capabilities. It does not
include host paths or the host profile hash. Old records without the block
still load with null values.

The metrics also hold `timeout_replacements`, `capability_registrations`,
`capability_ids`, `followups`, `empty_turns`, `refused_finishes`, and
`question_turns`. A measured trace with no matching event reports `0` or an
empty list. An absent or corrupt trace reports `missing`.

Git ignores the default run root, because `.gitignore` lists `/runs/`.

## Read the results

Use `result.json` as the authority for one trial. It holds `status`,
`mechanical_status`, `check_status`, the check outcomes, `outcome_reason`,
`error`, `metrics`, and `timing`.

- `mechanical_status: valid` means the engine and sandbox completed. It does
  not mean the agent passed.
- A valid trial with a failed check has `status: failed` and
  `check_status: failed`. Both a passed and a failed valid trial return exit
  code 0 from `run`.
- `mechanical_status: invalid` reports a trial that is not a usable mechanical
  result. This includes a non-zero agent exit without a listed model outcome,
  an agent timeout, a sandbox or cleanup fault, a grader infrastructure exit,
  or missing checks. `run` returns exit code 1 in that case.
- An agent deadline timeout reports `status: stopped`,
  `outcome_reason: timeout`, `agent_exit_code: 124`, and
  `mechanical_status: invalid`. `run` returns exit code 1. The trial reports
  `stopped` even when command cleanup records a fault. The `error` block has
  `stage: stopped` and names the timeout and any cleanup diagnostic.
- `outcome_reason` names an explicit cause: `timeout`, `parser_error`,
  `request_limit`, or `null`.
- A model parser error reports `status: agent_failed`,
  `outcome_reason: parser_error`, `agent_exit_code: 1`, and `error.stage: agent`.
  This rule applies when `agent.stderr.log` holds the line
  `satyrn-agent: model response ended with parser_error` and the agent command
  had no cleanup fault. If every check ran and sandbox cleanup completed,
  `mechanical_status` is `valid` and `run` returns 0.
- A request-limit exit follows the same rule with
  `outcome_reason: request_limit` and `exceed the request_limit of` in
  `agent.stderr.log`.
- A non-timeout command cleanup fault reports `error.stage: cleanup` with
  the cleanup diagnostic. It keeps `status: sandbox_failed` and
  `mechanical_status: invalid`.

Read `grader-<n>.stdout.log` and `grader-<n>.stderr.log` for a failed check.
Read `agent.trace.jsonl`, `agent.stderr.log`, and `inference.stderr.log` for an
agent or inference fault. There is no separate `analyze` command: read the
statistics from `result.json` and the trace.

## Raw evidence index and retention

Raw trial artifacts stay outside Git. Write a local manifest for a raw evidence
root with this command:

```bash
uv run --frozen satyrn-evals evidence-index \
  --root <raw-evidence-root> \
  --output <manifest.jsonl>
```

Each JSON Lines entry holds `path`, `size`, and the SHA-256 `sha256` of one
regular file. The manifest is sorted by relative POSIX path. Symbolic links are
skipped. The output must stay outside the indexed root. Without `--output`, the
manifest lines print to stdout.

Keep the raw run root while its research record is open. Record its retention
location and the manifest path or hash in the research record. When the record
is published or superseded, keep the record and selected sanitized hashed
excerpts, and remove a raw root that no other record names. The harness does
not delete raw evidence automatically. Never put raw traces, full prompts, or
large trial output in Git. The Localpowers raw evidence policy states the same
rule.

## Compare arms and repeats

Use the `report` command to compare the trial records below a run root:

```bash
uv run --frozen satyrn-evals report --run-root <run-root>
```

The command reads only `<run-root>/runs/*/result.json` and writes one JSON arm
comparison report to stdout. It groups records by arm (model, model digest,
model profile digest, host profile digest, and agent metadata), case id, and
`case_sha256`. Each case entry reports repeat counts, valid and invalid trials,
pass and fail counts, pass rates, mean valid duration, per-check pass rates, a
ranking, and `best_observed`. Each arm reports `pass_rate` as the pass rate
among valid trials. Each arm also reports `fixed_sample_pass_rate` over all
trials in the arm and `outcome_reasons` counts for each non-null outcome
reason. `best_observed` holds the ids of the arms with the
highest pass rate among valid trials. It is an empty list when no arm has a
valid trial, and it uses no lower ranking key. Arms rank by pass rate, then
fewer invalid trials, then mean duration. The report is descriptive and makes
no comparative claim without a preregistered decision rule. A missing or
invalid record exits 1.

Use one GPU model for a comparison. Different GPU architectures can give
different output and different times, also at temperature 0.

## Raw evidence retention

Do not commit raw trial evidence or large local evidence directories to Git.

There is no permanent retention strategy yet. Until there is one, operators
keep raw evidence on a best-effort basis, and a research record must not
depend on raw evidence staying available. Put the results and sanitized
excerpts that support a conclusion in the record itself.

The [raw evidence ADR](adr/0017-store-raw-evidence-outside-git.md) states this
rule.

The [index ADR](adr/0008-store-raw-evidence-outside-git-with-a-hash-index.md)
and the [index design](specs/2026-12-25-raw-evidence-index-design.md) define
the `evidence-index` command and its JSON Lines format. Localpowers links both
records from
[Localpowers ADR 0003](https://github.com/satyrn-ai/localpowers/blob/main/docs/adr/0003-raw-evidence-outside-git.md).
Localpowers applies a stricter local retention practice to its own records:
it keeps a raw root while the linked research record is open. That practice
adds to the best-effort rule and does not replace it.

### Index local raw evidence

An evidence index is a local JSON Lines file with one line per regular file.
Keep index files outside Git, in the same way as raw roots. The command reads
only regular files. It never changes or removes raw files.

To write the index to standard output, omit `--output` and enter this
command:

```bash
uv run --frozen satyrn-evals evidence-index --root <dir>
```

To write the index to a file, supply `--output` with a path outside `<dir>`:

```bash
uv run --frozen satyrn-evals evidence-index \
  --root <dir> \
  --output <output-file>
```

Each line is one JSON object with three keys:

- `path`: The path relative to the resolved `<dir>` with forward slashes.
- `size`: The measured size of the file in bytes.
- `sha256`: The lowercase hexadecimal SHA-256 digest of the file content.

A six-byte file that holds `hello\n` gives this line:

```json
{"path": "nested/hello.txt", "sha256": "5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03", "size": 6}
```

The command sorts lines by `path` in ascending string order and lists each
regular file once. It skips symbolic links, directories, and special files
such as named pipes and sockets. The skip rule covers links to files outside
`<dir>`, links to directories, and broken links. Reads for hashing use chunks
of 8 MiB, so large files do not fill memory at one time.

If you omit `--output`, the command prints only the JSON Lines lines to
standard output and exits 0. If you supply `--output`, the command creates
absent parent directories, writes the lines to that file, and exits 0. It
also prints one JSON summary line to standard output. The summary holds
`evidence_index` with the resolved output path and `files` with the file
count. Two reads of unchanged files give byte-identical index lines.

The command exits 1 when `<dir>` is absent or is not a directory. It also
exits 1 when the resolved output path is inside the resolved `<dir>`, even
through an output symlink or a symlinked parent directory. If the command
exits 1, it prints one `satyrn-evals:` line to standard error, prints nothing
to standard output, and does not create or change an output file.

In the Localpowers retention practice, an operator writes an index after a
trial batch. The operator records the index path, the SHA-256 digest of the
index file, and the retention location in the research record. Remove raw
evidence only as a deliberate operator action after the research record is
published or superseded and names the retention location and index digest.
Keep supporting results and sanitized excerpts in the research record itself.

## Model-free and sandbox tests

The fixture proof uses the case in the repository. The offline case tests live
in `tests/cases/test_agentclinic_case.py`. The real sandbox proof lives in
`tests/cases/test_agentclinic_sandbox.py`. Generate the schema version 3 host
profile from the devenv fragment with the `host-profile` command. The
`host-profile` command takes no model weights input. Generate the schema
version 1 model profile with the `model-profile` command. Supply the model id,
the weights path, and the context window. The command measures the weights
digest. Set `SATYRN_HOST_PROFILE` and `SATYRN_MODEL_PROFILE` and run the proof:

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

1. Issue [#36](https://github.com/satyrn-ai/satyrn-evals/issues/36) tracks a
   fresh real trial of the fourteen-check case.
2. On macOS, command cleanup covers descendants that keep a parent link to a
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
| `model.path must be absolute: ...` | The weights path in the model profile is relative | Generate the model profile again with an absolute weights path |
| `model.path must be a regular file: ...` | The weights path is absent or not a file | Supply the absolute path of the selected weights |
| `model.id must contain no whitespace or control characters` | The model id contains whitespace or a control character | Choose a model id with no whitespace or control character |
| `model.sha256 must contain 64 lowercase hexadecimal digits` | The profile digest has another form | Set the digest to the 64 lowercase hexadecimal digits of the weights file |
| `schema_version must be 1 for a model profile` | The file is not a schema version 1 model profile | Generate the model profile again with `satyrn-evals model-profile` |
| `output must not replace the <input> file: ...` | The output path names an input file, a symlink alias, or the weights file | Choose a separate output path. All input files and any existing output stay unchanged |
| `Safe command cleanup requires a writable cgroup v2 delegation: ...` | The host cannot create a cgroup in its current cgroup directory | Enable cgroup v2 delegation for the user session, or use a host with writable delegation. The preflight fails before it starts a command |
| `Safe command cleanup requires cgroup v2 and /proc/self/cgroup: ...` | The host does not expose cgroup v2 | Use a Linux host with cgroup v2 |
| `Safe command cleanup requires Linux cgroup v2 or macOS process cleanup; unsupported platform: ...` | The host is not Linux or macOS | Use a Linux host with cgroup v2 or a supported macOS host for `check-inference`, `qualify`, and `run` |
| `Safe command cleanup requires Linux pidfd support for the worker: ...` | The host cannot open or close a pidfd | Use a Linux host with pidfd support. The preflight fails before it starts a command |
| `Safe command cleanup requires macOS process cleanup: ...` | The Mac lacks a required process cleanup interface or the preflight helper faulted | Use a supported macOS host. The preflight fails before it starts a command |
| `satyrn-evals: skipped grader sync: the case workspace is absent` | The case workspace is absent from the repository copy | Use a repository copy that contains `cases/agentclinic-01-home-page/workspace/uv.lock` for the real grader environment. Do not use a minimal fake grader environment as evidence |
| `VIRTUAL_ENV=... does not match the project environment path` | An active virtual environment belongs to another checkout | Run `deactivate` or `unset VIRTUAL_ENV` before `devenv shell` or `uv run`. The command still works, but it ignores the active environment |
| `model.sha256 mismatch: expected ..., got ...` | The `--model-sha256` expected digest or the `model.sha256` value differs from the measured weights file digest | Supply the digest of the selected weights file, or generate the profile again without `--model-sha256` |
| `the following arguments are required: ...` | A required command option is absent, for example `--model-id` or `--context-window` | Supply the named option with the selected value |
| `schema_version 2 is no longer supported; generate a schema version 3 host profile and a schema version 1 model profile` | The host profile uses the older schema version 2 | Generate a schema version 3 host profile and a schema version 1 model profile. The harness does not infer a model profile from an old host profile |
| `schema_version must be 3 for a host profile` | The host profile uses a schema version other than 3 | Generate the host profile again with `satyrn-evals host-profile` |
| `A schema version 3 host profile holds no model fields: ...` | The host profile holds a `model_` field | Remove the model field. It belongs in the model profile |
| `The command prints no output for a long time` | `run` has no progress output and model load can take time | Wait for the record path. Inspect `agent.trace.jsonl`, `inference.stderr.log`, and the other logs below the run root if you need progress |
| `status: stopped` and `outcome_reason: timeout` | The agent reached its deadline | Read `error.message` for the timeout and cleanup diagnostics. A cleanup fault during the timeout keeps `status: stopped` |
| `status: sandbox_failed` and `agent_exit_code: 125` after an agent run | The agent command or its cleanup recorded a fault | Read `error.message` in `result.json` when present, then `agent.trace.jsonl`, `agent.stderr.log`, and `inference.stderr.log` |
| `inference server exited before it was ready: exit ..., runtime log: ...` | The selected server exited during model load or startup | Read the runtime log error. Use a server that supports the model format, or check the model file and hardware grants. Run `check-inference` before a long batch |
| `toolchain_paths must contain pi, python, llama.cpp, and shell` | The profile lacks a required toolchain | Generate the profile again, or add the toolchain with an absolute path |
| `The host profile names no uv executable` | No `toolchain_paths.python` entry names `uv` | Enter `devenv shell` and generate the profile again |
| `status: sandbox_failed`, `mechanical_status: invalid`, `error.stage: cleanup`, and `Cannot remove the command cgroup ... Device or resource busy` | The Linux cgroup teardown race. Cgroup removal can fail when the cgroup is briefly still populated after it stops the command tree. | Treat the trial as invalid. Do not use its check result as evidence |
| A check failed and the cause is unclear | The grader logs the cause | Read `grader-<n>.stderr.log` and the error block of `result.json` |
| The agent stopped | The agent logs the cause | Read `agent.stderr.log` and `metrics.trace` in `result.json` |

## Case agent inputs

A case can declare explicit extensions and skills under `inputs`. The paths
are relative to the case workspace:

```yaml
inputs:
  instruction: instruction.md
  workspace: workspace
  extensions: [extensions/guard.py]
  skills: [skills/alpha]
```

An extension path must be a file inside the workspace. A skill path must be a
directory inside the workspace. Missing paths and paths that leave the
workspace fail case loading. The case content hash covers the declared files.

Pi keeps extension and skill discovery disabled and adds the declared paths
with `--extension PATH` and `--skill PATH`. Satyrn Agent receives
`--no-context-files` and `--no-skills` for every trial and loads only the
declared `--skill` and `--extension` paths.

An explicit `satyrn-evals run --tool-allowlist NAMES` option limits the
Satyrn Agent tools to the named comma-separated list. Empty and repeated names
are errors. Pi keeps its fixed `read`, `bash`, `edit`, and `write` tool list
and rejects the option. When the option is present, `agent-config.json` and
`configuration.runtime.tool_allowlist` record the list. The default keeps all
tools and leaves the existing command and identity unchanged.

An explicit `satyrn-evals run --compaction-keep-recent-tokens N` option sets
the Satyrn Agent recent-context compaction window. The value is a positive
integer smaller than the model context window. Pi keeps its fixed settings and
rejects the option. When the option is present, `agent-config.json` and
`configuration.runtime.compaction_keep_recent_tokens` record the value. The
default keeps the ds4-py tail budget and leaves the existing command and
identity unchanged.

An explicit `satyrn-evals run --apply-model-profile` option applies the
selected model profile output limit, seed, sampling values, and thinking level
to Satyrn Agent. The default is off. Pi rejects the option. When the option is
present, `agent-config.json` records `apply_model_profile: true`, and Satyrn
Agent reports the effective model settings in
`configuration.runtime.model_profile`. The default leaves the existing command
and identity unchanged.

An explicit `satyrn-evals run --completion-followups` option enables the fixed
completion follow-up rule for Satyrn Agent. The default is off. Pi rejects the
option. When the option is present, `agent-config.json` records the
`completion_followups` caps and prompt texts, and Satyrn Agent reports the
same object in `configuration.runtime.completion_followups`. The default
leaves the existing command and identity unchanged.

The record writes the selected input paths and their SHA-256 digests into
`agent-config.json`. The command digest changes when the inputs, the tool
allowlist, the compaction window, the model profile application, or completion
follow-ups change.

Review extension code before case approval. Extension code runs inside the
sandbox with the agent's permissions. There is no approval channel, host
discovery, prompt-template loading, MCP server, or theme loading.

## Case format
