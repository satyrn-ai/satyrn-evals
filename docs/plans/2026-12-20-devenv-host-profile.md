# Devenv-generated host profiles implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make devenv supply the pinned Pi, inference toolchain, and case
grader environment, generate a read-only toolchain fragment, and add a command
that writes a schema version 2 host profile.

**Architecture:** Devenv supplies Pi `1.10.0` from the pinned `llm-agents`
input and selects the CUDA or Metal `llama-server` build by platform. A
read-only Nix store JSON file holds the paths and revisions. Devenv also
materializes the case grader environment below `.devenv/state` from the case
workspace `uv.lock` and exports `SATYRN_GRADER_VENV`. The new `host-profile`
command reads the fragment and the grader environment, makes sure that the
paths, revisions, Pi version, and model digest agree with the pins, and writes
the existing schema version 2 profile. One shared Pi version probe serves the
command and the trial preflight.

**Tech Stack:** Nix, devenv, llm-agents.nix, Python 3.14, Pydantic, Nono,
pytest, Ruff, ty, prek.

**Spec:** [Devenv-generated host profiles](../specs/2026-12-20-devenv-host-profile-design.md)

- Status: active
- Date: 2026-12-20
- Issue: [satyrn-evals#46](https://github.com/satyrn-ai/satyrn-evals/issues/46)

## Global Constraints

- Keep the host-profile schema at version 2. Do not add or remove a profile
  field unless the approved design needs it.
- Keep the `model.sha256` pin in `SOURCE.json`. Do not add a command flag that
  accepts another digest. Do not change the model, case, or inference pin. The
  model weights path is the only operator input.
- Keep case grader dependencies owned by the case workspace `uv.lock`. Devenv
  supplies Python and `uv`, and the devenv shell materializes the grader
  environment from the case lock. Do not move case dependencies into Nix. The
  verifier and the host-profile schema do not change.
- Pi `1.10.0` must come from the `llm-agents` devenv input pinned to commit
  `413e23fe4d8be2d4316dfb80a2049beefc77c26a`. Do not use a moving branch. Do not
  install Pi with npm or Git at runtime. Do not create a custom Pi package. If
  the package cannot build cleanly, stop and report the blocker. Do not change
  the version or the pinned revision.
- Add the `llm-agents` input to `devenv.yaml` and record its locked revision and
  hash with `devenv update llm-agents`. Do not update `nixpkgs` or other inputs.
- Keep the `llama_cpp` source hash handling in `SOURCE.json`. Do not commit
  `lib.fakeHash`. If a `llama.cpp` hash update is necessary, set `lib.fakeHash`,
  operate the Nix build, copy the reported hash to `SOURCE.json`, and operate
  the build again. Stage Nix file changes before a devenv source check.
- Do not edit historical public records. They remain Pi `1.6.1`. New runs use Pi
  `1.10.0` and are not directly comparable with historical agent results. Issue
  #36 will exercise the new stack after GPU clearance.
- Read the [Testing Value Gate](https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md)
  before a new test. Add CPU tests for Python behavior. Use direct commands for
  static Nix configuration and documentation.
- Use simple-english Strict for documentation. Read the
  [documentation language rules](https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#documentation-language).
- Change only `docs/run-evals.md` outside this plan and its spec. Do not archive
  a plan.
- Do not operate a qualification, a trial, or a real Nono row. Real GPU runs are
  blocked until `ds4-py` finishes and the controller approves.

## Review Focus

- A generated profile passes `load_host_profile` for the pinned weights.
- The command writes no output on a digest fault, a Pi version fault, a fragment
  fault, a grader environment fault, or a path fault. The output stays atomic
  and keeps its permissions.
- Devenv exports `SATYRN_GRADER_VENV` as an absolute path below
  `.devenv/state`, and `enterShell` syncs the case workspace from `uv.lock`
  with the pinned `UV_PYTHON`. The shell setup is idempotent.
- The generated `toolchain_paths.python` puts the grader interpreter,
  `pyvenv.cfg`, and site-packages before the fragment Python paths.
  `toolchain_executable` selects the grader interpreter, and
  `verifier_environment` puts site-packages in `PYTHONPATH`. The config stays
  a file grant, and the `<venv>` directory is not granted.
- The Pi version check uses one probe for the generator and the trial preflight.
  The probe is a refactor for generator reuse, not a new trial safety check.
- The `llm-agents` input is pinned to the exact commit, and `devenv.lock`
  records its locked revision and hash. No custom Pi package exists.
- The Linux CUDA build keeps its approved flags, inputs, patch, and driver path.
- Darwin evaluation does not evaluate CUDA packages or the Linux driver path,
  and evaluates the pinned `llm-agents` Pi package without building it on
  Linux.
- The fragment is a read-only Nix store file. Its schema and revisions match the
  approved design, and its Pi path comes from the `llm-agents` package.
- Historical public records stay Pi `1.6.1`, and no claim compares new agent
  results with them.
- The operator guide uses the new command, Pi `1.10.0`, the current case id
  `agentclinic-01-home-page`, and macOS instructions.
- No real GPU evidence claims appear in this cycle.

---

### Task 1: Consume the pinned llm-agents Pi package

**Files:**
- Modify: `src/satyrn_evals/SOURCE.json`
- Modify: `devenv.yaml`
- Modify: `devenv.lock`
- Modify: `devenv.nix`

**Interfaces:**
- Consumes: the `llm-agents` devenv input at commit
  `413e23fe4d8be2d4316dfb80a2049beefc77c26a`.
- Produces: a `pi` package from
  `inputs.llm-agents.packages.${pkgs.stdenv.hostPlatform.system}.pi` with
  `$out/bin/pi`, and the `pi` block in `SOURCE.json`. The executable reports
  `1.10.0`.

- [ ] **Step 1: Add the Pi pin**

Add a `pi` block to `src/satyrn_evals/SOURCE.json` with these exact values:

- `version`: `1.10.0`
- `package`: `@earendil-works/pi-coding-agent`
- `llm_agents_package`: `pi`
- `llm_agents_repository`: `https://github.com/numtide/llm-agents.nix`
- `llm_agents_commit`: `413e23fe4d8be2d4316dfb80a2049beefc77c26a`

Make sure that the pinned revision still names version `1.10.0`. Operate:

```bash
curl -sSfL https://raw.githubusercontent.com/numtide/llm-agents.nix/413e23fe4d8be2d4316dfb80a2049beefc77c26a/packages/pi/hashes.json
```

Expected: the output holds `"version": "1.10.0"`. If it differs, stop and
report the blocker. Do not change the revision or the version.

- [ ] **Step 2: Add and lock the llm-agents input**

Add the input to `devenv.yaml`:

```yaml
inputs:
  nixpkgs:
    url: github:cachix/devenv-nixpkgs/rolling
  llm-agents:
    url: github:numtide/llm-agents.nix/413e23fe4d8be2d4316dfb80a2049beefc77c26a
```

Record its locked revision and hash with the named input command:

```bash
devenv update llm-agents
```

Expected: `devenv.lock` gains the `llm-agents` locked node with revision
`413e23fe4d8be2d4316dfb80a2049beefc77c26a` and a `narHash`, and records the
input's nested locked nodes. The `nixpkgs` and `devenv` nodes do not change.
Check this with `git diff -- devenv.lock`. If another input changes, revert that
change and operate only `devenv update llm-agents`. Do not operate a bare
`devenv update`.

- [ ] **Step 3: Consume Pi in devenv.nix**

Change the `devenv.nix` arguments to `{ config, pkgs, inputs, ... }`. Define
`pi` with `inputs.llm-agents.packages.${pkgs.stdenv.hostPlatform.system}.pi`
and add it to `packages`. Devenv passes a flake input as its flake outputs, so
this attribute path is correct. Keep `llama-cpp-b9190` and the existing env
values. Do not create a custom Pi package.

- [ ] **Step 4: Build and make sure that the version is correct**

Stage the changed files so the devenv source includes them:

```bash
git add -- src/satyrn_evals/SOURCE.json devenv.yaml devenv.lock devenv.nix
```

Operate:

```bash
devenv shell -- pi --version
devenv shell -- sh -c 'readlink -f "$(command -v pi)"'
```

Expected: the first command prints `1.10.0`. The second command prints one
absolute `/nix/store/...-pi-1.10.0/bin/pi` path. If the build fails, stop and
report the blocker. Do not change the version or the pinned revision.

- [ ] **Step 5: Commit**

```bash
git add -- src/satyrn_evals/SOURCE.json devenv.yaml devenv.lock devenv.nix
git commit -m "build(devenv): use the pinned llm-agents Pi package"
```

Do not add an automated test for this static Nix input. The direct version
check is the evidence.

---

### Task 2: Generate the read-only toolchain fragment

**Files:**
- Modify: `devenv.nix`

**Interfaces:**
- Consumes: the `llm-agents` Pi package, the `llama-cpp-b9190` derivation,
  `config.languages.python.package`, `config.languages.python.uv.package`,
  `pkgs.bashInteractive`, `pkgs.nodejs_22`, and the pins in `SOURCE.json`.
- Produces: a read-only JSON fragment in the Nix store with schema version 1
  from the spec. Produces `SATYRN_DEVENV_TOOLCHAIN` as its absolute path. Keeps
  `SATYRN_LLAMA_SERVER`.

- [ ] **Step 1: Add the fragment file**

In `devenv.nix`, create one store file with `pkgs.writeText` and
`builtins.toJSON`. Give the file a name that ends in
`satyrn-devenv-toolchain.json`. The fragment has this exact schema version 1
shape:

```json
{
  "schema_version": 1,
  "platform": "x86_64-linux",
  "revisions": {
    "pi": "1.10.0",
    "nono": "0.16.0",
    "inference": "b9190+b64739ea393b3c9d07cc9907e0a611f707838051"
  },
  "inference_executable": "/nix/store/...-llama-cpp-b9190/bin/llama-server",
  "toolchain_paths": {
    "pi": ["/nix/store/...-pi-1.10.0/bin/pi"],
    "python": [
      "/nix/store/...-python3-3.14.10-env/bin/python3.14",
      "/nix/store/...-uv-0.13.7/bin/uv"
    ],
    "llama.cpp": [
      "/nix/store/...-llama-cpp-b9190/bin/llama-server",
      "/nix/store/...-llama-cpp-b9190",
      "/run/opengl-driver"
    ],
    "shell": ["/nix/store/...-bash-interactive-5.3p20/bin/bash"],
    "node": ["/nix/store/...-nodejs-22.23.5/bin/node"]
  }
}
```

The object holds only the schema version 1 fields in the spec:

- `schema_version`: `1`.
- `platform`: `pkgs.stdenv.hostPlatform.system`.
- `revisions`: `pi` from `SOURCE.json`, `nono` from `SOURCE.json`, and
  `inference` as `<version>+<source_commit>` from `SOURCE.json`.
- `inference_executable`: the `llama-cpp-b9190` `bin/llama-server` path.
- `toolchain_paths`:
  - `pi`: the `llm-agents` Pi package `bin/pi` path.
  - `python`: the `config.languages.python.package` `bin/python3.14` path and
    the `config.languages.python.uv.package` `bin/uv` path.
  - `llama.cpp`: the `llama-cpp-b9190` `bin/llama-server` path, the derivation
    output root, and `/run/opengl-driver` on Linux only.
  - `shell`: the `pkgs.bashInteractive` `bin/bash` path.
  - `node`: the `pkgs.nodejs_22` `bin/node` path from locked nixpkgs.

Set `env.SATYRN_DEVENV_TOOLCHAIN` to the fragment store path. Keep
`env.SATYRN_LLAMA_SERVER`.

- [ ] **Step 2: Inspect the generated fragment**

Stage `devenv.nix`, then operate:

```bash
git add -- devenv.nix
devenv shell -- sh -c 'echo "$SATYRN_DEVENV_TOOLCHAIN"; cat "$SATYRN_DEVENV_TOOLCHAIN"'
devenv shell -- sh -c 'stat -c "%A" "$SATYRN_DEVENV_TOOLCHAIN"'
devenv shell -- llama-server --version
```

Expected: one absolute `/nix/store/...-satyrn-devenv-toolchain.json` path. The
JSON matches the approved schema and the `SOURCE.json` pins. The file mode is
read-only (`r--r--r--`). `llama-server --version` includes `9190` and
`b64739e`.

- [ ] **Step 3: Commit**

```bash
git add -- devenv.nix
git commit -m "build(devenv): export the host profile toolchain fragment"
```

Do not add an automated test for the static fragment. Task 4 proves the
fragment contract with the Python command.

---

### Task 3: Share the Pi version probe

**Files:**
- Modify: `src/satyrn_evals/sandbox/agent.py`
- Modify: `src/satyrn_evals/runtime/sandbox.py`
- Modify: `tests/test_agent.py`
- Modify: `tests/test_attempt_record.py`
- Modify: `tests/test_sandbox.py`

**Interfaces:**
- Produces in `satyrn_evals.sandbox.agent`:
  - `PI_VERSION_ARGUMENT`
  - `AGENT_VERSION_TIMEOUT_SECONDS`
  - `AgentVersionError(ValueError)`
  - `reported_pi_version(executable: Path) -> str`
  - `require_pi_version(executable: Path) -> str`
- `require_pi_version` operates the probe and requires the report to equal
  `PI_AGENT.version`. The error messages keep the current text about a
  non-zero exit, standard error output, a non-semantic report, and both version
  values on a mismatch.
- `AttemptSandbox._check_agent_version` calls `require_pi_version` and wraps
  `AgentVersionError` in `AttemptStageError("preflight", message)`.
- The trial preflight already checks `pi --version` against `PI_AGENT.version`.
  This task moves the probe so that the generator can use it. It adds no new
  trial safety check.

- [ ] **Step 1: Move the probe and keep the messages**

Move the version probe code and its constants from
`src/satyrn_evals/runtime/sandbox.py` to `src/satyrn_evals/sandbox/agent.py`.
Keep the existing error text. Change `PI_AGENT.version` to read the `pi`
version from `SOURCE.json`.

Replace the body of `AttemptSandbox._check_agent_version` with a call to
`require_pi_version`. Keep the early return for an agent that does not use the
Pi toolchain.

Update the existing test expectations for the new pinned Pi version:

- `tests/test_agent.py`: expect metadata version `1.10.0`, and use
  `1.10.0` in the digest fixture.
- `tests/test_attempt_record.py`: expect agent version `1.10.0`.
- `tests/test_sandbox.py`: use `1.10.0-beta`, `1.10.0.1`, and
  `1.10.0 extra` for the refused reports. Split the stream fixture as `1.10`
  and `.0`, and expect `.0` in the error. Keep the mismatch fixture for Task 4
  at `1.6.1`.

- [ ] **Step 2: Operate the focused tests**

```bash
uv run --frozen pytest tests/test_agent.py tests/test_sandbox.py tests/test_attempt_run.py tests/test_attempt_record.py -q
```

Expected: all tests pass. These existing tests prove the probe formats, the
standard error split, the mismatch fault, the `1.10.0` metadata expectation,
and the absence of inference and agent start after a fault. This task is a
refactor and adds no new test.

- [ ] **Step 3: Commit**

```bash
git add -- src/satyrn_evals/sandbox/agent.py src/satyrn_evals/runtime/sandbox.py tests/test_agent.py tests/test_attempt_record.py tests/test_sandbox.py
git commit -m "refactor(agent): share the Pi version probe"
```

---

### Task 4: Add the host-profile command

**Files:**
- Create: `src/satyrn_evals/sandbox/host_profile.py`
- Modify: `src/satyrn_evals/cli.py`
- Modify: `tests/test_host_profile_cli.py`

**Interfaces:**
- `src/satyrn_evals/sandbox/host_profile.py` provides:
  - `FRAGMENT_ENV: str = "SATYRN_DEVENV_TOOLCHAIN"`
  - `ToolchainFragment` as a frozen data class with the platform, revisions,
    inference executable, and toolchain paths.
  - `load_toolchain_fragment(path: Path) -> ToolchainFragment`
  - `write_generated_host_profile(fragment_path: Path, model_path: Path, output: Path) -> Path`
- The command flags are exactly
  `satyrn-evals host-profile --model-path <absolute-path> --output <path>`.
- The command prints one JSON line `{"host_profile": "<absolute-output-path>"}`
  and returns exit code 0. On a fault, it writes the error to standard error,
  creates or changes no output file, and returns exit code 1.

- [ ] **Step 1: Write the failing command tests**

Add tests to `tests/test_host_profile_cli.py`. Use a temporary fragment file, a stub Pi
executable that reports `1.10.0`, temporary toolchain path files and
directories, and the existing fixture model pin patch. Make sure that the
fixture patch applies to the pin function that the generator calls. Write
these tests first:

1. `test_host_profile_command_writes_a_schema_two_profile_from_the_fragment`.
   Set `SATYRN_DEVENV_TOOLCHAIN`, call `main` with `host-profile`,
   `--model-path`, and `--output`. Expect exit code 0, one JSON line with the
   absolute output path, and a profile that `load_host_profile` accepts. Make
   sure that the profile fields match the fragment and model.
2. `test_host_profile_command_refuses_weights_other_than_the_pin`. Use model
   bytes that differ from the pin. Expect exit code 1, no output file, and an
   error that names the pinned model digest.
3. `test_host_profile_command_refuses_a_pi_binary_with_another_version`. Make
   the stub report `1.6.1`. Expect exit code 1, no output file, and an error
   that names both `1.6.1` and `1.10.0`.
4. `test_host_profile_command_requires_the_devenv_fragment_variable`. Remove
   `SATYRN_DEVENV_TOOLCHAIN`. Expect exit code 1, no output file, and an error
   that names the variable.
5. `test_host_profile_command_refuses_a_fragment_revision_that_differs_from_the_pin`.
   Use one parameter for each revision: `pi`, `nono`, and `inference`. Expect
   exit code 1, no output file, and an error that names the field.
6. `test_host_profile_command_refuses_a_relative_model_path`. Pass a relative
   path. Expect exit code 1 and no output file.

Operate:

```bash
uv run --frozen pytest tests/test_host_profile_cli.py -k host_profile -v
```

Expected: RED, because the `host-profile` subcommand does not exist. Record the
RED output.

- [ ] **Step 2: Implement the fragment loader and profile writer**

Create `src/satyrn_evals/sandbox/host_profile.py`. Read the JSON file with the
project JSON helper. Refuse a missing file, an unreadable file, a non-object
value, a wrong `schema_version`, an unknown key, and a wrong field type.

Make sure that the fragment holds the exact schema version 1 fields. Make sure
that `revisions.pi` equals `PI_AGENT.version`, `revisions.nono` equals the
`nono-py` pin, and `revisions.inference` equals the `llama_cpp` revision from
`SOURCE.json`. Refuse a non-absolute path. Require the Pi executable and
`inference_executable` to be executable files.

Call `require_pi_version` from `satyrn_evals.sandbox.agent` on the Pi
executable.

Require the model path to be absolute and a regular file. Compute its SHA-256
digest in chunks. Compare the digest with `model_pin().sha256` from
`satyrn_evals.sandbox.pinned`. Refuse a mismatch. Build the schema version 2
profile with:

- `schema_version`: `2`
- `providers`: `{"nono": {"package_revision": <revisions.nono>}}`
- `inference_executable`: the fragment value
- `inference_package_revision`: `<revisions.inference>`
- `model_path`: the absolute model path
- `model_sha256`: the computed digest
- `toolchain_paths`: the fragment mapping

Omit `model_id`. Write the profile with the existing canonical profile writer.
Create no output file before all checks pass.

- [ ] **Step 3: Add the CLI subcommand**

Add the `host-profile` subcommand to `src/satyrn_evals/cli.py`. Add the two
required options `--model-path` and `--output` with `Path` values. Read
`SATYRN_DEVENV_TOOLCHAIN` from the environment. Refuse an absent, empty, or
relative variable value.

Call `write_generated_host_profile`. Print the one-line JSON object with the
absolute output path. Catch the fragment, version, model, and path errors and
write one error line to standard error with exit code 1. Keep the existing
`qualify` and `run` behavior.

- [ ] **Step 4: Operate the focused tests**

```bash
uv run --frozen pytest tests/test_host_profile_cli.py -k host_profile -v
```

Expected: GREEN.

Operate the related suites:

```bash
uv run --frozen pytest tests/test_host_profile_cli.py tests/test_cli.py tests/test_contract.py tests/test_sandbox.py tests/test_attempt_run.py -q
```

Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add -- src/satyrn_evals/sandbox/host_profile.py src/satyrn_evals/cli.py tests/test_host_profile_cli.py
git commit -m "feat(cli): generate a host profile from the devenv fragment"
```

---

### Task 5: Make the Linux CUDA and Darwin Metal builds conditional

**Files:**
- Modify: `nix/llama-cpp-b9190.nix`
- Modify: `devenv.nix`

**Interfaces:**
- Linux keeps the approved CUDA derivation and its output. Darwin builds with
  Metal and does not evaluate CUDA packages. The Linux fragment keeps
  `/run/opengl-driver`. The Darwin fragment does not hold that path.

- [ ] **Step 1: Split the llama.cpp derivation by platform**

Refactor `nix/llama-cpp-b9190.nix` to select a branch with
`stdenv.hostPlatform.isDarwin`. Read the `llama_cpp` block from `SOURCE.json`.
Use the common build number, source commit, disabled options, and source
tarball in both branches.

The Linux branch keeps `cudaPackages.backendStdenv`, the CUDA build tools and
inputs, `autoAddDriverRunpath`, the CUDA flags, the architecture `86`, and the
`top-k.cu` include patch. Read the Linux flags from `build_flags.linux`.

The Darwin branch uses plain `stdenv` with `cmake` and `ninja`,
`pkgs.apple-sdk_27`, and the `build_flags.macos` values. It must not evaluate
`cudaPackages`, `autoAddDriverRunpath`, or the CUDA include patch.

Do not create a custom Pi package. Make sure `devenv.nix` consumes `pi` from
`inputs.llm-agents.packages.${pkgs.stdenv.hostPlatform.system}.pi` on Linux
and Darwin. In `devenv.nix`, add `/run/opengl-driver` to the fragment
`llama.cpp` paths on Linux only.

- [ ] **Step 2: Stage and operate the Linux checks**

```bash
git add -- nix/llama-cpp-b9190.nix devenv.nix
devenv shell -- pi --version
devenv shell -- llama-server --version
devenv shell -- sh -c 'cat "$SATYRN_DEVENV_TOOLCHAIN"'
```

Expected: Pi prints `1.10.0`. `llama-server --version` includes `9190` and
`b64739e`. The Linux fragment includes `/run/opengl-driver`.

- [ ] **Step 3: Evaluate the derivations for Linux and Darwin**

Use the locked NixOS nixpkgs revision from `devenv.lock`. Operate this
evaluation for `aarch64-darwin`:

```bash
nix eval --impure --raw --expr '
  let
    pkgs = import (builtins.getFlake "github:NixOS/nixpkgs/5d2b81a7a3be3e2f832879028e4d60abbf58e9a0") {
      system = "aarch64-darwin";
    };
  in
  (pkgs.callPackage ./nix/llama-cpp-b9190.nix {}).drvPath'
```

Repeat the same evaluation with `x86_64-linux`. Expected: each command prints
one derivation path and no CUDA package error occurs in the Darwin evaluation.

Evaluate the `llm-agents` Pi package from the pinned revision for
`aarch64-darwin`:

```bash
nix eval --impure --raw --expr '
  let
    llm = builtins.getFlake "github:numtide/llm-agents.nix/413e23fe4d8be2d4316dfb80a2049beefc77c26a";
  in
  llm.packages.aarch64-darwin.pi.drvPath'
```

Repeat the same evaluation with `x86_64-linux`. Expected: each command prints
one derivation path and evaluates without a CUDA package error. If a platform
branch blocks the Darwin evaluation, fix the branch. If a locked input or
upstream package blocks it, stop and report the blocker. Do not build the
Darwin derivations on this Linux host. Do not operate them on a GPU.

- [ ] **Step 4: Commit**

```bash
git add -- nix/llama-cpp-b9190.nix devenv.nix
git commit -m "build(nix): select CUDA or Metal by platform"
```

Do not add an automated test for this static Nix selection. The direct
evaluation and build checks are the evidence.

---

### Task 6: Update the operator guide

**Files:**
- Modify: `docs/run-evals.md`

**Interfaces:**
- The guide uses `satyrn-evals host-profile --model-path <absolute-path> --output <path>`.
- The guide names the current case id `agentclinic-01-home-page` and the pinned
  model digest.
- The guide includes macOS steps and the Metal path.
- The guide does not tell the operator to write the profile fields by hand.

- [ ] **Step 1: Rewrite the setup steps**

Shorten the guide. Keep the purpose, warning, qualify, trial, outputs, and
troubleshooting sections. Replace the manual host profile steps with:

1. Install devenv and enter `devenv shell`.
2. Operate `uv sync --frozen` and `uv run --frozen prek install`.
3. Supply the absolute path of the pinned model weights.
4. Operate
   `uv run --frozen satyrn-evals host-profile --model-path <absolute-path> --output <host-profile.json>`.
5. Use the generated profile with `qualify` and `run`.

State that `SATYRN_DEVENV_TOOLCHAIN` comes from the devenv shell. State that
the command makes sure that the Pi executable reports `1.10.0` and that the
weights digest matches `SOURCE.json`. State that new runs use Pi `1.10.0`, and
historical records remain Pi `1.6.1`. State that the command writes no profile
on a fault.

Add a short macOS section. State that the devenv shell selects the Apple
Silicon Metal `llama-server` on `aarch64-darwin` and the CUDA `llama-server` on
Linux. State that an Intel Mac is not a supported target of this cycle.

Keep the note that case grader dependencies stay owned by the case workspace
`uv.lock`. Task 7 corrects the guide wording that the existing proof builds
the case environment: the verifier reads the host profile Python paths and
never reads the case `uv.lock`. State that the devenv shell prepares the grader
environment from that lock and exports `SATYRN_GRADER_VENV`. Do not claim that
the fragment packages the grader dependencies. This cycle does not move case
dependencies into Nix.

Update the troubleshooting table for the new command errors from the spec.
Remove the manual profile field instructions.

- [ ] **Step 2: Make sure that the local Markdown links resolve**

Use a one-off Python standard-library script. Scan `README.md`, `AGENTS.md`,
`CONTRIBUTING.md`, `.agents/`, and all Markdown files under `docs/`. Resolve
each relative file link and each local heading anchor. Ignore HTTP links, code
spans, and code fences. Require the output
`OK: all local Markdown links and anchors resolve`.

- [ ] **Step 3: Operate the quality gate**

```bash
uv run --frozen prek run --all-files --show-diff-on-failure
```

Expected: all hooks pass. Fix a documentation language or formatting fault.

- [ ] **Step 4: Commit**

```bash
git add -- docs/run-evals.md
git commit -m "docs(harness): use the generated host profile"
```

---

### Task 7: Materialize and consume the grader environment

**Files:**
- Modify: `devenv.nix`
- Modify: `src/satyrn_evals/sandbox/host_profile.py`
- Modify: `tests/test_host_profile_cli.py`
- Modify: `docs/run-evals.md`

**Interfaces:**
- `devenv.nix` defines `graderVenv = "${config.devenv.state}/grader-venv"`
  and sets `env.SATYRN_GRADER_VENV = graderVenv`. `enterShell` enters
  `<config.devenv.root>/cases/agentclinic-01-home-page/workspace` in a
  subshell and operates `<config.languages.python.uv.package>/bin/uv sync --frozen`
  with `UV_PROJECT_ENVIRONMENT` set to `graderVenv`. Keep `env.UV_PYTHON` and
  `env.UV_PYTHON_DOWNLOADS = "never"`. Use `lib.escapeShellArg` for the
  paths. Do not set `env.UV_PROJECT_ENVIRONMENT` to `graderVenv`.
- `src/satyrn_evals/sandbox/host_profile.py` adds
  `GRADER_VENV_ENV: str = "SATYRN_GRADER_VENV"`. The signature of
  `write_generated_host_profile(fragment_path, model_path, output)` does not
  change. The function reads `SATYRN_GRADER_VENV` and writes
  `toolchain_paths.python` in this exact order:
  1. `<venv>/bin/python`
  2. `<venv>/pyvenv.cfg`
  3. `<venv>/lib/python3.14/site-packages`
  4. Each fragment `toolchain_paths.python` path in fragment order.
- Refusal messages are exact:
  - Absent or empty: `SATYRN_GRADER_VENV must name the devenv grader environment`
  - Relative path: `SATYRN_GRADER_VENV must be an absolute path: <path>`
  - Missing or non-executable `bin/python`:
    `The grader environment lacks an executable bin/python: <path>`
  - Missing or non-regular `pyvenv.cfg`:
    `The grader environment lacks the pyvenv.cfg file: <path>`
  - Missing site-packages directory:
    `The grader environment lacks the Python site-packages directory: <path>`
- `tests/test_host_profile_cli.py` creates a fake grader venv and sets `SATYRN_GRADER_VENV`
  in `_prepare_host_profile_command`. The tests prove generated profile
  acceptance, path ordering and selection, refusal of missing or invalid
  environments with no output, and preservation of atomicity and permissions.
- `docs/run-evals.md` says that the devenv shell prepares the grader
  environment from the case workspace `uv.lock`. The operator has no manual
  dependency path.

- [ ] **Step 1: Write the failing generator tests**

In `tests/test_host_profile_cli.py`, extend `HostProfileCommand` and
`_prepare_host_profile_command` with a fake grader venv:

1. Create `<work>/grader-venv/bin/python` as an executable stub.
2. Create `<work>/grader-venv/pyvenv.cfg` as a regular file.
3. Create `<work>/grader-venv/lib/python3.14/site-packages` as a directory.
4. Set `SATYRN_GRADER_VENV` to the absolute venv path. Return the venv
   interpreter, config file, and site-packages path in the test fixture object.
5. Update the existing success assertion so `toolchain_paths.python` is the
   exact ordered list. The existing permission and writer-fault tests keep the
   valid fake venv.

Import `toolchain_executable` from `satyrn_evals.sandbox.toolchain` and
`verifier_environment` from `satyrn_evals.runtime.verifier` in
`tests/test_host_profile_cli.py`.

Add these tests before the implementation:

1. `test_host_profile_command_orders_the_grader_python_paths` checks the exact
   `toolchain_paths.python` order, with `pyvenv.cfg` between the interpreter
   and site-packages. It calls `load_host_profile`, then asserts
   `toolchain_executable(loaded, "python") == setup.grader_python`. It calls
   `verifier_environment` and asserts that `setup.grader_site_packages` is in
   the `PYTHONPATH` entries and that `setup.grader_pyvenv_cfg` is not.
2. `test_host_profile_command_requires_the_grader_venv_variable` removes
   `SATYRN_GRADER_VENV` and expects exit code 1, empty standard output, the
   exact missing-variable error on standard error, and no output file. Also
   cover an empty value.
3. `test_host_profile_command_refuses_a_relative_grader_venv` sets a relative
   path and expects exit code 1, empty standard output, the exact relative-path
   error, and no output file.
4. `test_host_profile_command_refuses_an_incomplete_grader_venv`
   parameterizes these cases: absent `bin/python`, non-executable `bin/python`,
   absent `pyvenv.cfg`, directory `pyvenv.cfg`, and absent
   `lib/python3.14/site-packages`. Each case expects exit code 1, empty standard
   output, the matching error text, and no output file.

```bash
uv run --frozen pytest tests/test_host_profile_cli.py -k host_profile -v
```

Expected: RED. The ordering test sees the fragment Python paths without the
venv paths. The missing and invalid environment tests see exit code 0 and a
written profile. The `pyvenv.cfg` cases fail because the generator does not
check the config file. Record the failed test names and assertion messages.

- [ ] **Step 2: Materialize the environment in `devenv.nix`**

Add `lib` to the module arguments if it is not present. In the `let` block add:

```nix
  graderVenv = "${config.devenv.state}/grader-venv";
  caseWorkspace = "${config.devenv.root}/cases/agentclinic-01-home-page/workspace";
```

In the configuration set add:

```nix
  env.SATYRN_GRADER_VENV = graderVenv;

  enterShell = ''
    (
      cd ${lib.escapeShellArg caseWorkspace} || exit 1
      UV_PROJECT_ENVIRONMENT=${lib.escapeShellArg graderVenv} \
        ${config.languages.python.uv.package}/bin/uv sync --frozen
    )
  '';
```

Keep the toolchain fragment read-only at schema version 1 and keep its fields
unchanged. Keep `env.UV_PYTHON`, `env.UV_PYTHON_DOWNLOADS`,
`env.SATYRN_LLAMA_SERVER`, and `env.SATYRN_DEVENV_TOOLCHAIN`. Keep the existing
`env.UV_PYTHON` value as the pinned Python 3.14 interpreter. Do not set
`env.UV_PROJECT_ENVIRONMENT` to `graderVenv`. Do not add a manual
dependency path.

- [ ] **Step 3: Validate the grader environment in the generator**

In `src/satyrn_evals/sandbox/host_profile.py`:

1. Define `GRADER_VENV_ENV: str = "SATYRN_GRADER_VENV"`.
2. Read `os.environ.get(GRADER_VENV_ENV)`. Refuse an absent or empty value,
   then refuse a relative path with the exact messages in Interfaces.
3. Build `venv / "bin" / "python"` and require an executable file. Build
   `venv / "pyvenv.cfg"` and require a regular file. Build
   `venv / "lib" / "python3.14" / "site-packages"` and require a directory.
   Name the path in the error, and use the exact `pyvenv.cfg` error from
   Interfaces for an absent or non-regular config.
4. Build the profile `toolchain_paths` from the fragment, then replace `python`
   with
   `(venv_python, pyvenv_cfg, site_packages, *fragment.toolchain_paths["python"])`.
5. Validate the grader environment before the model digest and before
   `_write_profile_atomically`. Keep the schema, model digest check, Pi probe,
   atomic writer, and permission handling unchanged.

```bash
uv run --frozen pytest tests/test_host_profile_cli.py -k host_profile -v
```

Expected: GREEN. All host-profile command tests pass, including the existing
permission and writer-fault tests.

- [ ] **Step 4: Update the operator guide**

In `docs/run-evals.md`, state that the devenv shell prepares the grader
environment from `cases/agentclinic-01-home-page/workspace/uv.lock` with
`uv sync --frozen` when the PR #31 case workspace exists. State that the shell
skips the sync with a clear message when that workspace is absent, and that the
real case environment and proof require the PR #31 case layer. State that the
host-profile command reads `SATYRN_DEVENV_TOOLCHAIN` and `SATYRN_GRADER_VENV`,
and that its output must not alias any input file. Remove the incorrect claim
that the existing proof builds the case environment from the lock. Replace it
with the rule that case grader dependencies stay owned by the case lock, the
devenv shell supplies the environment, and the operator supplies no dependency
path. Add troubleshooting rows for the grader environment errors from the spec,
including `The grader environment lacks the pyvenv.cfg file`. State that a
minimal fake grader environment is not functional grader evidence. Keep the
wording natural and short.

Operate the local Markdown link and anchor check from Task 6 Step 2. Require
`OK: all local Markdown links and anchors resolve`.

- [ ] **Step 5: Verify the real shell environment**

On the PR #31 case layer, operate this CPU-only check twice. The second entry
proves that the shell setup is idempotent. On PR30 without the case workspace,
operate both entries and require exit code 0 and the skip message. Do not
create a minimal fake grader environment as evidence:

```bash
devenv shell -- sh -c 'test "$SATYRN_GRADER_VENV" = "$DEVENV_ROOT/.devenv/state/grader-venv"; test -f "$SATYRN_GRADER_VENV/pyvenv.cfg"; printf "%s\n" "$SATYRN_GRADER_VENV"; "$SATYRN_GRADER_VENV/bin/python" -c "import pytest, fastapi, turbohtml, httpx"'
devenv shell -- sh -c 'test "$SATYRN_GRADER_VENV" = "$DEVENV_ROOT/.devenv/state/grader-venv"; test -f "$SATYRN_GRADER_VENV/pyvenv.cfg"; printf "%s\n" "$SATYRN_GRADER_VENV"; "$SATYRN_GRADER_VENV/bin/python" -c "import pytest, fastapi, turbohtml, httpx"'
```

Expected: both commands exit 0 and print the absolute grader venv path below
the worktree `.devenv/state`. The Python import check exits 0. Also operate:

```bash
devenv shell -- sh -c 'printf "%s\n" "${UV_PROJECT_ENVIRONMENT-}"; test "${UV_PROJECT_ENVIRONMENT-}" != "$SATYRN_GRADER_VENV"'
```

Expected: exit code 0. Devenv already exports its project environment (usually
`$DEVENV_ROOT/.devenv/state/venv`) in `UV_PROJECT_ENVIRONMENT`. The shell entry
must not replace that value with the grader venv. The grader override applies
only to the `uv sync` command in its subshell. This step starts no inference
server, agent, or GPU work.

- [ ] **Step 6: Run focused tests and the quality gate**

```bash
uv run --frozen pytest tests/test_host_profile_cli.py tests/test_cli.py tests/test_toolchain.py -q
uv run --frozen prek run --all-files --show-diff-on-failure
```

Expected: all focused tests pass and all hooks pass. Fix a fault before you
continue.

- [ ] **Step 7: Commit**

```bash
git add -- devenv.nix src/satyrn_evals/sandbox/host_profile.py tests/test_host_profile_cli.py docs/run-evals.md
git commit -m "fix(devenv): supply the grader environment"
```

---

### Task 8: Final validation and blocked real runs

**Files:**
- None.

**Interfaces:**
- Consumes: the completed Tasks 1 to 7.
- Produces: the final CPU, fixture proof, and Nix evidence. Leaves the real GPU
  runs blocked.

- [ ] **Step 1: Operate the unit suite**

```bash
uv run --frozen pytest
```

Expected: all unit tests pass. The real Nono rows skip because
`SATYRN_REAL_NONO` is unset. A skip is not a pass for those rows.

- [ ] **Step 2: Operate the CPU-only fixture proof with a generated profile**

On the Linux controller, in `devenv shell` and on the PR #31 case layer,
generate a temporary profile with the new command and the absolute path of the
pinned model weights:

```bash
uv run --frozen satyrn-evals host-profile --model-path <model-path> --output /tmp/satyrn-host-profile.json
SATYRN_HOST_PROFILE=/tmp/satyrn-host-profile.json uv run --frozen pytest tests/cases/test_agentclinic_case.py -q
```

Expected: the command prints one JSON line with the absolute output path. The
devenv shell supplies `SATYRN_GRADER_VENV`, so the temporary profile names the
grader interpreter, `pyvenv.cfg`, and site-packages before the fragment Python
paths. This proof requires the PR #31 case layer. Do not run it on PR30 alone,
and do not treat a minimal fake grader environment as functional grader
evidence. This is the real fixture proof rerun after the Task 7 config fix. The
pytest run passes. The real proof passes the 14-check known-good proof and the
language-only known-broken proof. This proof starts no inference server and no
agent, and it uses no GPU. If the proof fails, fix the fault and operate the
commands again. Do not operate a real Nono row instead.

- [ ] **Step 3: Operate the quality gate again**

```bash
uv run --frozen prek run --all-files --show-diff-on-failure
```

Expected: all hooks pass.

- [ ] **Step 4: Keep the real GPU runs blocked**

Do not operate `satyrn-evals qualify`, `satyrn-evals run`, or a GPU row with
`SATYRN_REAL_NONO=1`. A targeted CPU-only real Nono tamper regression for the
process-cleanup trust boundary is permitted. Real GPU runs and the real Nono
qualification rows wait until `ds4-py` finishes and the controller approves.
Issue #36 will exercise
the new stack after the GPU clearance. Record this block in the pull request.
Do not claim a qualification or trial result.

- [ ] **Step 5: Keep the plan active**

Keep this plan in `docs/plans/` with status `active`. Do not archive it before
the cycle closes. Do not mark the spec as implemented without the cycle review.
