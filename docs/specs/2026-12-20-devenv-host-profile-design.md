# Devenv-generated host profiles

- Status: proposed design
- Date: 2026-12-20
- Issue: [satyrn-evals#46](https://github.com/satyrn-ai/satyrn-evals/issues/46)
- Related: [eval harness design](2026-12-13-eval-harness-design.md),
  the case format design (pull request #31),
  the pinned llama.cpp Nix design (pull request #32),
  [llm-agents.nix](https://github.com/numtide/llm-agents.nix),
  [ADR 0002](../adr/0002-pydantic-evals-engine-nono-sandbox.md),
  the host profile example (pull request #32),
  [operator guide](../run-evals.md), and
  [Darwin Metal path issue #38](https://github.com/satyrn-ai/satyrn-evals/issues/38).

## Purpose

This design makes devenv supply the pinned Pi and inference toolchain. Devenv
generates a read-only toolchain fragment. Devenv also materializes the case
grader environment from the case workspace `uv.lock`. A small command completes
the fragment and the grader environment and writes a host profile.

The operator does not write paths by hand when the environment knows them. This
design first wrote a schema version 2 host profile that held the model weights
path and digest. The
[multi-model design](2026-12-22-multi-model-runs-design.md) now moves the model
selection to a schema version 1 model profile. The host profile is schema
version 3 and holds no model field. The command reads no model weights. It adds
a Linux CUDA path and a Darwin Apple Silicon Metal path.

## User workflow

1. The operator enters `devenv shell`. Devenv supplies the pinned toolchain,
   sets `SATYRN_DEVENV_TOOLCHAIN`, materializes the case grader environment from
   the case workspace `uv.lock`, and sets `SATYRN_GRADER_VENV`.
2. The operator synchronizes the locked project dependencies with
   `uv sync --frozen` and installs the Git hooks with
   `uv run --frozen prek install`.
3. The operator operates
   `uv run --frozen satyrn-evals host-profile --output <path>`. The command takes
   no model weights path.
4. The command writes the schema version 3 host profile. It reads no model
   weights.
5. The operator generates a schema version 1 model profile with
   `uv run --frozen satyrn-evals model-profile --model-id <id> --model-path <absolute-path> --context-window <n> --output <path>`.
   The [operator guide](../run-evals.md) states the generation steps and the
   generic sampling defaults.
6. The operator uses the host profile with `satyrn-evals qualify` and uses both
   profiles with `satyrn-evals run`.

The real qualification and trial runs wait for the controller approval stated
in the non-goals.

## Current state

`devenv.nix` supplies Python 3.14, `uv`, and the pinned `llama-server`. It
always evaluates `nix/llama-cpp-b9190.nix` with CUDA packages. On macOS the
evaluation fails before the shell supplies `llama-server`.

`devenv.nix` does not supply Pi. `src/satyrn_evals/sandbox/agent.py` records
the Pi version `1.6.1` in `PI_AGENT.version`. Historical public records use Pi
`1.6.1`. The trial preflight operates `pi --version` and compares the result
with `PI_AGENT.version` before it starts inference. The operator still writes
the host profile by hand from the host profile example in pull request #32.
The [operator guide](../run-evals.md) lists each field and each manual path.

The verifier starts `python -m pytest` with the interpreter and `PYTHONPATH`
from the host profile `python` paths. It does not read the case `uv.lock`.
The historical manual profile adds
`/home/roche/projects/satyrn/evals-grader-deps` to supply the grader
dependencies.

This design moves the pinned agent version to Pi `1.10.0` for new runs. The
guide does not describe macOS setup.

## Goals

1. Devenv supplies Pi `1.10.0` from the pinned `llm-agents` input, the pinned
   `llama-server`, Python, `uv`, a shell, and Node on Linux and macOS.
2. Devenv writes a read-only toolchain fragment and exports
   `SATYRN_DEVENV_TOOLCHAIN` as its absolute path.
3. Devenv materializes the case grader environment from the case workspace
   `uv.lock` below the worktree `.devenv/state` and exports
   `SATYRN_GRADER_VENV` as its absolute path.
4. `satyrn-evals host-profile --output <path>` writes a schema version 3
   profile from the fragment and the grader environment. The profile holds no
   model field.
5. The generator and the trial preflight make sure that the Pi executable
   reports `1.10.0`.
6. The command reads no model weights. A schema version 1 model profile owns
   the model weights path and digest.
7. Linux builds use CUDA and Darwin builds use Metal.
8. The operator guide is short, includes macOS instructions, and does not ask
   the operator for a grader dependency path.

## Non-goals

1. This design does not add the model weights path or digest to the host
   profile. The host profile is schema version 3, and it holds no model field.
   The [multi-model design](2026-12-22-multi-model-runs-design.md) states the
   model profile contract.
2. This design does not change the model profile contract, the case, or the
   inference revision.
3. This design does not change historical public records. They remain Pi
   `1.6.1`. New runs use Pi `1.10.0` and are not directly comparable with
   historical agent results.
4. This design does not install Pi with npm or Git at runtime and does not
   create a custom Pi Nix package.
5. This design does not move the Python dependencies of a case grader into Nix.
   Case grader dependencies stay owned by the case workspace `uv.lock`. Devenv
   supplies the pinned Python interpreter and `uv`, and the devenv shell
   materializes the grader environment from the case lock. The verifier does
   not read the case `uv.lock` itself and does not change.
6. This design does not run a qualification, a trial, or a real Nono row. Real
   GPU runs wait until `ds4-py` finishes and the controller approves. Issue
   [#36](https://github.com/satyrn-ai/satyrn-evals/issues/36) will exercise the
   new stack after the GPU clearance.
7. This design does not produce Darwin hardware evidence. Issue
   [#38](https://github.com/satyrn-ai/satyrn-evals/issues/38) owns the Darwin
   build acceptance record.
8. This design does not update the `nixpkgs` or `devenv` input pins.
9. This design does not archive a plan or change another document.

## Pi package

The pinned Pi package is the `pi` package from
[llm-agents.nix](https://github.com/numtide/llm-agents.nix). At commit
`413e23fe4d8be2d4316dfb80a2049beefc77c26a`, `packages/pi/hashes.json` names
version `1.10.0`. That revision builds `@earendil-works/pi-coding-agent`
version `1.10.0` with `buildNpmPackage`, the committed `package-lock.json`,
and the pinned source and npm dependency hashes. The package supports
`x86_64-linux`, `aarch64-linux`, and `aarch64-darwin`.

Devenv passes a flake input as its flake outputs. `devenv.yaml` gains this
input:

```yaml
inputs:
  nixpkgs:
    url: github:cachix/devenv-nixpkgs/rolling
  llm-agents:
    url: github:numtide/llm-agents.nix/413e23fe4d8be2d4316dfb80a2049beefc77c26a
```

`devenv.lock` records the locked revision and hash for the input through
`devenv update llm-agents`. The design does not use a moving branch. It does
not update the `nixpkgs` or `devenv` input pins.

`devenv.nix` consumes
`inputs.llm-agents.packages.${pkgs.stdenv.hostPlatform.system}.pi` and adds it
to `packages`. The package provides `$out/bin/pi`. Its wrapper sets
`PI_PACKAGE_DIR`, `PI_SKIP_VERSION_CHECK=1`, and `PI_TELEMETRY=0` and prepends
`fd` and `ripgrep` to `PATH`. This cycle does not create a custom Pi package and
does not install Pi with npm or Git at runtime.

The harness passes `--no-extensions`, `--no-skills`, `--no-prompt-templates`,
`--no-themes`, `--no-context-files`, and `--no-mcp`. The trial also starts
with an empty Pi state directory. The package's install check operates
`pi --version` and requires `1.10.0`. The trial and the generator operate
`pi --version` directly. If the pinned package cannot build or reports another
version, stop and report the blocker. Do not change the pinned revision or the
version.

Add a `pi` block to `src/satyrn_evals/SOURCE.json` with these keys: `version`,
`package`, `llm_agents_package`, `llm_agents_repository`, and
`llm_agents_commit`. These values are the single pin for the Pi package and the
recorded agent version.

`src/satyrn_evals/sandbox/agent.py` reads `PI_AGENT.version` from the `pi`
block in `SOURCE.json`. One pin thus owns the recorded agent version.

## Agent version compatibility

Historical public records remain Pi `1.6.1` and do not change. New runs use Pi
`1.10.0`. Because the agent version differs, new runs are not directly
comparable with historical agent results. Issue
[#36](https://github.com/satyrn-ai/satyrn-evals/issues/36) will exercise the
new stack after the GPU clearance.

## Toolchain fragment

`devenv.nix` creates a JSON file in the Nix store with `pkgs.writeText`. The
store file is read-only. Devenv exports `SATYRN_DEVENV_TOOLCHAIN` as the
absolute path of this file. The shell keeps `SATYRN_LLAMA_SERVER` as its
absolute path to `llama-server`. Devenv also adds the `pi` package from the
`llm-agents` input to `packages` so the shell `PATH` supplies `pi`.

The fragment schema version is 1. The fragment holds these exact fields:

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

The store hashes in this example depend on the locked inputs. The generated
values are:

| Field | Generated value |
| --- | --- |
| `schema_version` | `1` |
| `platform` | The Nix system string, for example `x86_64-linux` or `aarch64-darwin` |
| `revisions.pi` | `SOURCE.json` `pi.version` |
| `revisions.nono` | `SOURCE.json` `nono-py.version` |
| `revisions.inference` | `SOURCE.json` `llama_cpp.version` and `source_commit`, as `<version>+<commit>` |
| `inference_executable` | The `llama-server` executable path from the Nix derivation |
| `toolchain_paths.pi` | The `llm-agents` Pi package `bin/pi` path |
| `toolchain_paths.python` | The devenv Python interpreter and `uv` executable |
| `toolchain_paths.llama.cpp` | The `llama-server` executable, the derivation output root, and `/run/opengl-driver` on Linux only |
| `toolchain_paths.shell` | The `bashInteractive` `bin/bash` path |
| `toolchain_paths.node` | The Node 22 `bin/node` path from locked nixpkgs |

The fragment does not hold the model path or the model digest. The operator
supplies the model id, weights path, and context window through the
`model-profile` command, which measures the digest and writes a schema version
1 model profile. The `host-profile` command does not accept these inputs.

The fragment names the pinned devenv Python interpreter and `uv`. It does not
hold the grader environment path, because that path is below the worktree
`.devenv/state`, not in the Nix store. The next section defines the grader
environment. Case grader dependencies stay owned by the case workspace
`uv.lock`. This cycle does not move case dependencies into Nix.

## Grader environment

The fragment holds Nix store paths and pins. A path below the worktree
`.devenv/state` cannot come from that immutable store file. Devenv therefore
exports a second dynamic input, `SATYRN_GRADER_VENV`, and prepares the
environment that it names.

`devenv.nix` uses the devenv root and state mechanism:

- `config.devenv.root` is the worktree root.
- `config.devenv.state` is the devenv state directory, which defaults to
  `${config.devenv.root}/.devenv/state`.
- `graderVenv = "${config.devenv.state}/grader-venv"`.
- `env.SATYRN_GRADER_VENV = graderVenv`.

`enterShell` runs this command in a subshell. The subshell keeps the shell
working directory:

```bash
if [ -f <devenv root>/cases/agentclinic-01-home-page/workspace/uv.lock ]; then
  (
    cd <devenv root>/cases/agentclinic-01-home-page/workspace || exit 1
    UV_PROJECT_ENVIRONMENT=<devenv state>/grader-venv \
      <pinned uv>/bin/uv sync --frozen
  )
else
  echo "satyrn-evals: skipped grader sync: the case workspace is absent: <workspace>" >&2
fi
```

The implementation uses `config.devenv.root`, `config.devenv.state`, and
`config.languages.python.uv.package` with `lib.escapeShellArg`. It checks for
the case workspace `uv.lock` first. When the case layer is absent, it prints
the skip message and exits 0, so a PR30 shell entry does not fail on `cd`.
Pull request #31 supplies the case layer. A minimal fake grader environment is
not functional grader evidence. The shell keeps `env.UV_PYTHON` as the pinned
Python 3.14 interpreter and `env.UV_PYTHON_DOWNLOADS = "never"`. It sets
`UV_PROJECT_ENVIRONMENT` only for the `uv sync` command, so `uv run` for this
project keeps the project environment.

`uv sync --frozen` uses the case workspace `uv.lock`. It installs the case
dependencies and the dev group that holds `pytest`. It is idempotent on each
shell entry. Case grader dependencies stay owned by the case lock. This cycle
does not move them into Nix.

The resulting environment has these exact paths:

- `<venv>/bin/python` is the executable interpreter.
- `<venv>/pyvenv.cfg` is the virtual environment configuration regular file.
- `<venv>/lib/python3.14/site-packages` is the Python site-packages directory.
- `<venv>` is the absolute path in `SATYRN_GRADER_VENV`.

Python reads `<venv>/pyvenv.cfg` when it starts from the virtual environment
interpreter. The generated profile grants this file. It does not grant `<venv>`
or `<venv>/bin` as a directory. This keeps least privilege.

The fragment still holds the Pi and `llama-server` paths. The grader
environment path is not in the fragment.

## Host profile command

One new subcommand has these exact flags:

```text
satyrn-evals host-profile --output <path>
```

The command reads the fragment from `SATYRN_DEVENV_TOOLCHAIN` and the grader
environment from `SATYRN_GRADER_VENV`. Both variables must hold absolute paths.
It takes no `--model-path` flag and reads no model weights. The command must:

1. Refuse an absent, empty, relative, unreadable, or malformed fragment.
2. Refuse a fragment with a wrong `schema_version`, an unknown field, or a
   wrong field type.
3. Make sure that `revisions.pi` equals `PI_AGENT.version`. Make sure that
   `revisions.nono` equals the `nono-py` pin in `SOURCE.json`. Make sure that
   `revisions.inference` equals the `llama_cpp` revision from `SOURCE.json`.
4. Refuse a non-absolute toolchain path. Make sure that the Pi executable and
   `inference_executable` exist and are executable files.
5. Operate the shared Pi version probe on the Pi executable. Refuse a Pi
   executable that reports another version.
6. Refuse an absent or empty `SATYRN_GRADER_VENV` with the error
   `SATYRN_GRADER_VENV must name the devenv grader environment`. Refuse a
   relative path with
   `SATYRN_GRADER_VENV must be an absolute path: <path>`. Require
   `<venv>/bin/python` to be an executable file, `<venv>/pyvenv.cfg` to be a
   regular file, and `<venv>/lib/python3.14/site-packages` to be a directory.
   Name the missing path in the error. For an absent or non-regular
   `pyvenv.cfg`, use
   `The grader environment lacks the pyvenv.cfg file: <path>`.
7. Refuse an output that resolves to an input file. Compare the resolved
   output path with the fragment, the pinned `SOURCE.json`
   (`sandbox/pinned.py` `SOURCE_PATH`), the grader Python executable, the
   grader `pyvenv.cfg` file, `inference_executable`, and each file entry in
   `toolchain_paths`. Use `output must not replace the <input> file: <path>`.
   The check runs before writing. It preserves every input file, including
   `SOURCE.json`, and an existing output file.
8. Build `toolchain_paths.python` in this exact order:
   1. `<venv>/bin/python`
   2. `<venv>/pyvenv.cfg`
   3. `<venv>/lib/python3.14/site-packages`
   4. The fragment `toolchain_paths.python` entries in their existing order:
      the pinned base interpreter, then `uv`.
9. Write one canonical schema version 3 profile. The profile holds
   `schema_version`: `3`, `providers.nono.package_revision` from
   `revisions.nono`, `inference_executable`, `inference_package_revision`
   from `revisions.inference`, and `toolchain_paths` from the fragment with
   the ordered `python` paths from step 8. The profile holds no `model_` field.
10. Print one JSON line `{"host_profile": "<absolute-output-path>"}` and
    return exit code 0.
11. On a fault, write the error to standard error, create or change no output
    file, and return exit code 1.

The generated `toolchain_paths.python` makes `toolchain_executable(host,
"python")` return `<venv>/bin/python`, because that path is the first
executable entry. It also makes `verifier_environment` add
`<venv>/lib/python3.14/site-packages` to `PYTHONPATH`, because that path is a
directory entry. It does not add `<venv>/pyvenv.cfg` to `PYTHONPATH`, because
that path is a file. The Nono verifier profile grants the config as a file and
does not grant the `<venv>` directory. The verifier code does not change.

The command uses the existing canonical profile writer. A test makes sure that
`load_host_profile` accepts the generated file. The command reads no model
weights. The
[multi-model design](2026-12-22-multi-model-runs-design.md) states the model
profile contract and the `run --model-profile` argument.

## Pi version preflight

One shared function in `src/satyrn_evals/sandbox/agent.py` owns the
`--version` probe. The probe has a 60 second time limit. It refuses a non-zero
exit code, text on standard error, and a report that is not one full
`major.minor.patch` version. The shared check compares the report with
`PI_AGENT.version` (`1.10.0`) and names both values in the error.

The host-profile command calls the shared check before it writes a profile. The
normal trial preflight calls the same check in
`AttemptSandbox._check_agent_version` before provider preflight, inference
start, and agent start. The preflight wraps the shared error in
`AttemptStageError` with stage `preflight`. The existing error messages stay
unchanged. The trial preflight already checks the Pi version in the current
code. This design moves the probe for reuse by the generator. It adds no new
trial safety check.

A Pi executable with another version stops the generator and stops the trial
before inference. The generator writes no profile, and the trial starts no
inference server and no agent.

## Linux and Darwin Nix behavior

`nix/llama-cpp-b9190.nix` selects one branch with
`stdenv.hostPlatform.isDarwin`.

The Linux branch keeps the approved CUDA build:

1. Use `cudaPackages.backendStdenv`.
2. Use `cmake`, `ninja`, `cudaPackages.cuda_nvcc`, and
   `autoAddDriverRunpath` as build tools.
3. Use `cudaPackages.cccl`, `cudaPackages.cuda_cudart`, and
   `cudaPackages.libcublas` as build inputs.
4. Set the `build_flags.linux` values from `SOURCE.json`, including
   `GGML_CUDA=ON`, `GGML_NATIVE=OFF`, and
   `CMAKE_CUDA_ARCHITECTURES=80-virtual;80-real;86-real;89-real;90-real;120a-real`.
5. Keep the `top-k.cu` include patch for CCCL 3.5.0.
6. Set the build number and source commit from `SOURCE.json`.
7. Disable the UI, web UI, curl, OpenSSL, tests, and examples.

The Darwin branch uses plain `stdenv` with `cmake` and `ninja`. It uses
`pkgs.apple-sdk_27` from the locked nixpkgs input and sets the
`build_flags.macos` values from `SOURCE.json`, including `GGML_METAL=ON`. It
sets the same build number, source commit, and disabled options. The Darwin branch does not evaluate
`cudaPackages`, `autoAddDriverRunpath`, or the CUDA include patch.

`devenv.nix` adds `/run/opengl-driver` to the fragment `llama.cpp` paths on
Linux only. It keeps `allow_unfree: true` in `devenv.yaml` for the Linux CUDA
packages. Darwin evaluation does not evaluate those packages.

The Pi package comes from the pinned `llm-agents` input. Devenv passes a flake
input as its flake outputs, so `devenv.nix` uses
`inputs.llm-agents.packages.${pkgs.stdenv.hostPlatform.system}.pi`. The
llm-agents package supports `x86_64-linux`, `aarch64-linux`, and
`aarch64-darwin`. This cycle does not create a custom Pi package. The input's
locked revision and hash are in `devenv.lock`; the code uses no moving branch.

Issue #38 owns the Darwin build acceptance record. This design supplies the
conditional `llama.cpp` branch and the Nix evaluation checks for `llama.cpp`
and the Pi package.

## Security and model invariants

1. The host profile holds no model field. It reads no model weights. A schema
   version 1 model profile owns the weights path, the expected digest, the
   context window, the output limit, and the sampling values. The
   [multi-model design](2026-12-22-multi-model-runs-design.md) states the
   digest rule for the model profile loader.
2. The host-profile command has no digest flag and no weights flag. An operator
   cannot supply a host profile that claims model weights.
3. The host-profile schema is version 3. The required toolchains stay `pi`,
   `python`, `llama.cpp`, and `shell`. The optional toolchain stays `node`.
4. The fragment is a read-only Nix store file. The command reads the absolute
   path in `SATYRN_DEVENV_TOOLCHAIN` and the absolute grader environment path
   in `SATYRN_GRADER_VENV`. The command validates the fragment schema, the
   revisions, the absolute paths, and the grader environment before it writes
   output.
5. The grader environment comes from `uv sync --frozen` with the case
   workspace `uv.lock` and the pinned `UV_PYTHON`. The generator requires an
   executable `<venv>/bin/python`, a regular `<venv>/pyvenv.cfg` file, and a
   `<venv>/lib/python3.14/site-packages` directory. The profile grants the
   config as a file and keeps the least-privilege file and directory grants.
   The operator supplies no dependency path. Case grader dependencies do not
   enter Nix.
6. The Pi version check compares the actual executable with the recorded agent
   version (`1.10.0`). The command and the trial preflight use one probe.
7. Pi and `llama-server` come from Nix store paths. Pi comes from the
   `llm-agents` input pinned to commit
   `413e23fe4d8be2d4316dfb80a2049beefc77c26a`. The harness does not fetch or
   build them at runtime.
8. The `llm-agents` Pi wrapper disables telemetry and the version check. The
   harness disables extensions, skills, templates, themes, context files, and
   MCP.
9. A fault writes no output file. A failed generation cannot leave a profile
   that names partial or stale values. An output that aliases an input file is
   a fault before writing, so the pinned `SOURCE.json` and other inputs stay
   whole.
10. The `llm-agents` input uses an exact commit in `devenv.yaml`, and
    `devenv.lock` records its locked revision and hash. No moving branch is
    used.

## Failure modes

| Symptom | Cause | Action |
| --- | --- | --- |
| `SATYRN_DEVENV_TOOLCHAIN must name the devenv toolchain fragment` | The shell is not a devenv shell | Enter `devenv shell` |
| `SATYRN_DEVENV_TOOLCHAIN must be an absolute path: ...` | The variable names a relative path | Re-enter `devenv shell` |
| `SATYRN_GRADER_VENV must name the devenv grader environment` | `SATYRN_GRADER_VENV` is absent or empty | Enter `devenv shell` and generate the profile in that shell |
| `SATYRN_GRADER_VENV must be an absolute path: ...` | The variable names a relative path | Re-enter `devenv shell` |
| `The grader environment lacks an executable bin/python: ...` | The grader environment is missing or incomplete | Re-enter `devenv shell` to sync the grader environment from the case workspace `uv.lock` |
| `The grader environment lacks the pyvenv.cfg file: ...` | The grader environment is incomplete, or `pyvenv.cfg` is not a regular file | Re-enter `devenv shell` to sync the grader environment from the case workspace `uv.lock` |
| `The grader environment lacks the Python site-packages directory: ...` | The grader environment is incomplete or names another Python version | Re-enter `devenv shell` and check the pinned Python 3.14 interpreter |
| `PermissionError: ... pyvenv.cfg` or `Failed to import the site module` in the verifier | The generated profile lacks the `pyvenv.cfg` file entry, or an old profile predates the fix | Generate the profile again and do not grant the `<venv>` directory |
| `Cannot read the toolchain fragment ...` | The store file is absent, unreadable, or malformed | Re-enter `devenv shell` |
| `Toolchain fragment revisions.pi must be 1.10.0, not ...` | The fragment and the pin disagree | Re-enter `devenv shell` or change the pin in a reviewed change |
| `The host profile runs pi 1.6.1, and the record names pi 1.10.0` | The Pi executable reports another version | Use the Pi executable from the devenv fragment |
| `A schema version 3 host profile holds no model fields: ...` | The host profile holds a `model_` field | Remove the model field. It belongs in the model profile |
| `schema_version 2 is no longer supported; generate a schema version 3 host profile and a schema version 1 model profile` | The host profile uses the older schema version 2 | Generate a schema version 3 host profile and a schema version 1 model profile |
| `output must not replace the <input> file: ...` | The output path names an input file or a symlink alias of one | Choose a separate output path. All input files and any existing output stay unchanged |
| The Pi Nix build fails | The pinned `llm-agents` package cannot build with the locked inputs | Stop and report the blocker. Do not change `1.10.0` or the pinned `llm-agents` revision |
| The `llm-agents` input has no locked revision or uses a branch | The input is not pinned to a commit | Pin the exact commit in `devenv.yaml` and operate `devenv update llm-agents` |
| The Darwin shell evaluation touches `cudaPackages` | The platform branch is wrong | Fix the branch. Do not add CUDA packages to Darwin |
| The fixture proof fails with `No module named pytest` | The profile lacks the grader environment paths, or the grader environment was not built from the case lock | Re-enter `devenv shell`, check that `$SATYRN_GRADER_VENV/bin/python -c 'import pytest'` succeeds, and generate the profile again. Case grader dependencies stay owned by the case lock |

## Test evidence

The [Testing Value Gate](https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md)
decides each test. The new Python behavior needs CPU tests:

| New test | The test proves |
| --- | --- |
| The command writes a schema version 3 profile from a valid fragment and grader environment | The inputs map to the existing contract, and `load_host_profile` accepts the result |
| The command orders the grader interpreter, `pyvenv.cfg`, site-packages, and fragment Python paths | `toolchain_executable` selects `<venv>/bin/python`, `verifier_environment` puts site-packages in `PYTHONPATH`, and `pyvenv.cfg` adds no `PYTHONPATH` entry |
| The command refuses a Pi binary with another version | The generator stops before output, and the error names both versions |
| The command refuses an absent or relative fragment variable | The command needs the devenv environment |
| The command refuses an absent or relative grader environment variable | The command needs the devenv shell and writes no output |
| The command refuses a grader environment without executable `bin/python`, regular `pyvenv.cfg`, or `site-packages` | An incomplete environment writes no output |
| The command refuses a fragment revision that differs from the pin | A stale or edited fragment cannot write a profile |
| The command refuses an output that aliases an input | An identical path or a symlink alias cannot overwrite the fragment, grader files, or toolchain files |

Existing tests continue to prove the schema version 3 contract, the Pi `1.10.0`
metadata expectation, the Pi version report rules, the preflight mismatch
fault, the `qualify` and `run` exit codes, and the atomic writer and permission
rules. The model profile rules and the schema version 2 migration error live in the
[multi-model runs](2026-12-22-multi-model-runs-design.md) cycle.

Static Nix configuration and documentation need direct evidence and no new
automated test:

1. Check that `devenv.lock` holds the `llm-agents` input at commit
   `413e23fe4d8be2d4316dfb80a2049beefc77c26a` with a locked hash, and that the
   `nixpkgs` and `devenv` input pins do not change.
2. Operate `devenv shell -- pi --version` and require `1.10.0`.
3. Operate `devenv shell -- llama-server --version` on Linux and require
   `9190` and `b64739e`.
4. Read the fragment at `SATYRN_DEVENV_TOOLCHAIN` and make sure that its
   schema, paths, and revisions match this design. Make sure that the store
   file is read-only.
5. Enter `devenv shell` twice and make sure that both entries succeed. Make
   sure that `SATYRN_GRADER_VENV` is an absolute path below the worktree
   `.devenv/state`. Make sure that `$SATYRN_GRADER_VENV/pyvenv.cfg` is a regular
   file. Operate
   `"$SATYRN_GRADER_VENV/bin/python" -c 'import pytest, fastapi, turbohtml, httpx'`
   and require exit code 0.
6. Evaluate `nix/llama-cpp-b9190.nix` for `x86_64-linux` and `aarch64-darwin`
   with the locked nixpkgs revision, and evaluate the `llm-agents` Pi package
   for `aarch64-darwin` (and `x86_64-linux`) from the pinned revision without
   building it. Darwin evaluation must succeed without a CUDA package error.
7. Do the local Markdown link and anchor check for the operator guide.
8. Operate the quality gate with
   `uv run --frozen prek run --all-files --show-diff-on-failure`.
9. Operate the unit suite with `uv run --frozen pytest`. The real Nono rows
   skip without `SATYRN_REAL_NONO=1`.
10. On the pull request #31 case layer, generate a temporary schema version 3
    host profile from the fragment and the grader environment with the
    `host-profile` command. The `host-profile` command takes no model weights
    input. Then generate a schema version 1 model profile from the local model
    weights with the `model-profile` command. Operate
    `SATYRN_HOST_PROFILE=<temporary-host-profile.json> SATYRN_MODEL_PROFILE=<temporary-model-profile.json> uv run --frozen pytest tests/cases/test_agentclinic_sandbox.py -q`.
    This end-to-end CPU proof needs pull request #31 and its case workspace
    `uv.lock`. Do not run it on PR30 alone, and do not treat a minimal fake
    grader environment as functional grader evidence. It starts no inference
    server, no agent, and no GPU. It must pass the known-good 14-check proof
    and the language-only known-broken proof.

A qualification, a trial, and the real Nono rows do not operate in this cycle.
They wait until `ds4-py` finishes and the controller approves. Issue #36 will
exercise the new stack after the GPU clearance.
