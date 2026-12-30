# Vast AI Automation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

- Status: closed

**Goal:** Give a coding agent one command that provisions, configures, operates, and stops a Vast AI RTX 3090 eval VM.

**Architecture:** A thin Python executable calls a typed standard-library module for local Vast AI and SSH lifecycle work. A separate Bash script owns the idempotent remote environment. A state file outside the repository links later commands to the same VM.

**Tech Stack:** Python 3.14 standard library, Bash, Vast AI CLI 1.9.1, OpenSSH, pytest

**Spec:** `docs/specs/2026-12-30-vast-ai-automation-design.md`

## Global Constraints

- Require an explicit offer ID before instance creation.
- Use only the Python standard library in the local command.
- Keep credentials out of the scripts and state file.
- Keep the default state file outside the repository.
- Do not destroy a VM or stop it automatically after a setup error.
- Use ASD-STE100 Issue 9 Strict mode for documentation.
- Apply the Testing Value Gate to every proposed test.

## Review Focus

- Vast AI may return a list or an `instances` wrapper. `test_parse_instances_accepts_list_and_wrapper` pins both forms in Task 1.
- Creation may succeed without a usable ID. `test_parse_created_instance_rejects_missing_id` pins the error in Task 1.
- An existing state file can prevent an untracked second VM. `test_up_refuses_existing_state` pins this rule in Task 2.
- A stopped VM can lack a usable SSH endpoint until it starts. `test_run_starts_stopped_instance_before_remote_trial` pins the order in Task 2.
- A setup error can strand a paid VM. `test_up_preserves_state_when_remote_setup_fails` pins retention and recovery output in Task 2.

---

### Task 1: Parse Vast AI responses and retain instance state

**Files:**
- Create: `src/satyrn_evals/vast_ai.py`
- Create: `tests/test_vast_ai.py`

**Interfaces:**
- Produces: `InstanceState(instance_id: int, status: str = "", public_ip: str | None = None, ssh_port: int | None = None)`.
- Produces: `parse_created_instance(payload: str) -> int`.
- Produces: `parse_instances(payload: str) -> list[InstanceState]`.
- Produces: `default_state_file(environ: Mapping[str, str]) -> Path`.
- Produces: `read_state(path: Path) -> InstanceState`.
- Produces: `write_state(path: Path, state: InstanceState) -> None`.

- [ ] **Step 1: Write failing response and state tests**

Write `test_parse_created_instance_accepts_new_contract`,
`test_parse_created_instance_rejects_missing_id`,
`test_parse_instances_accepts_list_and_wrapper`,
`test_parse_instances_reads_direct_ssh_port`,
`test_state_round_trip_uses_private_permissions`, and
`test_default_state_file_obeys_xdg_state_home`. Use a create payload with
`new_contract: 42` and an RTX 3090 instance at `203.0.113.10:41234`.

- [ ] **Step 2: Run the tests and confirm the failure**

Run: `devenv shell -- uv run --frozen pytest tests/test_vast_ai.py -v`
Expected: collection fails because `satyrn_evals.vast_ai` does not exist.

- [ ] **Step 3: Implement response parsing and atomic state writes**

Implement the interfaces with `dataclass`, `json`, and `pathlib`. Accept both
Vast AI list and wrapper responses. Read the first `22/tcp` host port. Reject
missing or invalid IDs and state fields with `ValueError`. Write a temporary
file with mode `0600`, then replace the destination.

- [ ] **Step 4: Run the focused tests**

Run: `devenv shell -- uv run --frozen pytest tests/test_vast_ai.py -v`
Expected: all Task 1 tests pass.

- [ ] **Step 5: Commit the parsing and state unit**

```bash
git add src/satyrn_evals/vast_ai.py tests/test_vast_ai.py
git commit -m "feat(vast-ai): parse responses and retain instance state"
```

### Task 2: Add the local lifecycle command

**Files:**
- Modify: `src/satyrn_evals/vast_ai.py`
- Create: `scripts/vast_ai_evals.py`
- Modify: `tests/test_vast_ai.py`

**Interfaces:**
- Consumes: all Task 1 interfaces.
- Produces: `main(argv: Sequence[str] | None = None) -> int`.
- Produces: executable `python3 scripts/vast_ai_evals.py` with `offers`, `up`,
  `run`, and `stop` subcommands.

- [ ] **Step 1: Write failing lifecycle tests**

Write `test_up_refuses_existing_state`,
`test_up_creates_configures_and_operates_trial`,
`test_up_preserves_state_when_remote_setup_fails`,
`test_run_starts_stopped_instance_before_remote_trial`,
`test_stop_uses_retained_instance`, and
`test_runs_rejects_zero`. Fake `_capture`, `_run`, `_probe_ssh`, and `_sleep`.
Assert command order, exact create arguments, uploaded remote script modes,
retained state, and recovery output.

- [ ] **Step 2: Run the tests and confirm the failures**

Run: `devenv shell -- uv run --frozen pytest tests/test_vast_ai.py -v`
Expected: the new tests fail because the subcommands do not exist.

- [ ] **Step 3: Implement CLI parsing and lifecycle orchestration**

Implement `main` and private process adapters. Use the fixed offer query,
image, label, and 130 GB disk size from the spec. Save state immediately after
creation. Poll `vastai show instances --raw` and SSH for at most 20 minutes.
Use `BatchMode=yes`, `StrictHostKeyChecking=accept-new`, and SSH keepalives.
Upload the remote script through standard input. Catch process, state, and
timeout errors and return `1` with a concise error.

- [ ] **Step 4: Add the thin executable**

Add `scripts/vast_ai_evals.py`, which inserts the repository `src` directory in
`sys.path` and exits through `main()`. Mark it executable.

- [ ] **Step 5: Run the focused tests and command help**

Run: `devenv shell -- uv run --frozen pytest tests/test_vast_ai.py -v`
Run: `python3 scripts/vast_ai_evals.py --help`
Expected: all tests pass and help lists all four subcommands.

- [ ] **Step 6: Commit the lifecycle command**

```bash
git add src/satyrn_evals/vast_ai.py scripts/vast_ai_evals.py tests/test_vast_ai.py
git commit -m "feat(vast-ai): automate the VM lifecycle"
```

### Task 3: Add remote setup and rewrite the operator guide

**Files:**
- Create: `scripts/vast_ai_remote.sh`
- Modify: `docs/run-evals-vast-ai.md`
- Modify: `docs/run-evals.md`
- Modify: `docs/specs/2026-12-30-vast-ai-automation-design.md`
- Modify: `docs/plans/2026-12-30-vast-ai-automation.md`
- Modify: `zensical.toml`

**Interfaces:**
- Consumes: local `ssh ... bash -s -- <mode>` calls from Task 2.
- Produces: remote `setup` and `run --runs <positive-int>` modes.

- [ ] **Step 1: Implement the idempotent remote script**

Use `set -euo pipefail`. The `setup` mode installs the basic packages, Nix,
devenv, the repository, Python dependencies, Git hooks, CUDA link, model,
profiles, and qualification. The `run` mode requires existing profiles, adds
the CUDA link again, and operates the requested trials. Keep the pinned server
revision and model digest from the guide.

- [ ] **Step 2: Do direct script checks**

Run: `bash -n scripts/vast_ai_remote.sh`
Run: `python3 scripts/vast_ai_evals.py offers`
Expected: shell syntax succeeds and the CLI lists compatible offers. Do not
write an automated test that only repeats the script structure.

- [ ] **Step 3: Rewrite the guide around the four commands**

Document prerequisites, explicit offer selection, state behavior, recovery,
trial records, and stopped-instance billing. Retain the manual CUDA and model
explanations as short reference material. Link the spec and active plan in the
site navigation.

- [ ] **Step 4: Build the documentation**

Run: `devenv shell -- uv run --frozen zensical build --strict --clean`
Expected: `No issues found` and a generated `run-evals-vast-ai` page.

- [ ] **Step 5: Commit the remote procedure and guide**

```bash
git add scripts/vast_ai_remote.sh docs/run-evals-vast-ai.md docs/run-evals.md docs/specs/2026-12-30-vast-ai-automation-design.md docs/plans/2026-12-30-vast-ai-automation.md zensical.toml
git commit -m "feat(vast-ai): script remote eval setup"
```

### Task 4: Verify the branch on Vast AI and close the plan

**Files:**
- Modify: `docs/plans/2026-12-30-vast-ai-automation.md`
- Move: `docs/plans/2026-12-30-vast-ai-automation.md` to `docs/plans/archive/2026-12-30-vast-ai-automation.md`
- Modify: `docs/run-evals-vast-ai.md` only if live evidence requires a correction
- Modify: `zensical.toml`

**Interfaces:**
- Consumes: all earlier commands.

- [ ] **Step 1: Run the full local gate**

Run: `devenv shell -- uv run --frozen pytest`
Run: `devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure`
Run: `devenv shell -- uv run --frozen zensical build --strict --clean`
Expected: all tests and hooks pass with no documentation issues.

- [ ] **Step 2: Exercise the live lifecycle**

Select an offer from `offers`. Use a temporary state file outside the
repository. Run `up --offer-id <id> --runs 1`, then `stop`, then
`run --runs 1`, then `stop`. Confirm two mechanically valid records with
qualified GPU evidence. If a script step fails, diagnose the cause before a
change.

- [ ] **Step 3: Confirm the final instance state**

Run: `vastai show instances --raw` and select the test instance.
Expected: `actual_status: exited` and `intended_status: stopped`.

- [ ] **Step 4: Record the result and archive the plan**

Set the plan status to `closed`. Record the commands, instance configuration,
two result paths, mechanical status, and final stopped state in `## Result`.
Do not record credentials or API keys. Update the navigation link to the
archive path.

- [ ] **Step 5: Run final verification and commit closure**

Run the commands in Step 1 again. Commit the evidence and plan closure with
`docs(vast-ai): record automation verification`.

- [ ] **Step 6: Review the complete branch**

Inspect `git diff main...HEAD` and `git status`. Make sure that the docs match
the commands and that the worktree contains no generated state or trial
artifacts. Use the PR review loop before human review if a pull request is
requested.

### Task 7: Use a dedicated SSH key for each VM lifecycle

**Files:**
- Modify: `src/satyrn_evals/vast_ai.py`
- Modify: `tests/test_vast_ai.py`
- Modify: `docs/specs/2026-12-30-vast-ai-automation-design.md`
- Modify: `docs/run-evals-vast-ai.md`

**Interfaces:**
- Produces: a private Ed25519 key path derived from the selected state file.
- Consumes: `vastai show ssh-keys --raw` and `vastai create ssh-key` for public
  key registration.

- [x] **Step 1: Write failing key lifecycle tests**

Add `test_up_generates_registers_and_uses_dedicated_ssh_key`. Prove that `up`
generates the key pair beside the state file, gives the private key mode
`0600`, registers the public key before instance creation, and selects only
that private key for SSH. Add coverage for reuse of an existing account
registration and rejection of an incomplete local pair.

- [x] **Step 2: Run the key lifecycle tests before implementation**

Run the new tests with `uv run --frozen pytest`. Expect failures because the
current command neither creates a dedicated key nor selects one for SSH.

- [x] **Step 3: Implement the dedicated key lifecycle**

Derive `<state-stem>-id_ed25519` and its `.pub` file from the state path. Use
`ssh-keygen` with no passphrase, compare OpenSSH public-key contents from the
Vast AI response, and add only an unregistered public key. Pass the private
key to each SSH probe
and remote command with `IdentitiesOnly=yes`.

- [x] **Step 4: Run focused and complete validation**

Run `tests/test_vast_ai.py`, all pre-commit hooks, the unit suite with CI
coverage arguments, Bash syntax validation, and the strict Zensical build.
Update the design and operator guide to match the implemented paths and error
behavior.

- [x] **Step 5: Commit and push the review-cycle change**

```bash
git add src/satyrn_evals/vast_ai.py tests/test_vast_ai.py \
  docs/specs/2026-12-30-vast-ai-automation-design.md \
  docs/run-evals-vast-ai.md docs/plans/archive/2026-12-30-vast-ai-automation.md
git commit -m "feat(vast-ai): dedicate SSH keys to each VM"
git push origin feat/vast-ai-automation
```

## Result

The branch provides the four documented commands. The local command uses the
Vast AI CLI and retains instance state outside the repository. Each VM
lifecycle uses a dedicated Ed25519 key pair beside the state file. The command
registers only the public key and selects the private key for every SSH
connection. The remote script installs the environment, validates the model,
qualifies the case, and operates trials.

Live verification exposed two defects before the successful cycle. The server
version check needed to read standard error. Image-only creation produced a
container with a read-only cgroup filesystem, so creation now uses the
`Ubuntu 22.04 VM` template with hash
`a2635cc5240d14343d426439238a152a`. The remote script also rejects a
non-writable cgroup filesystem before package installation.

The successful lifecycle used one RTX 3090 with 24 GB of VRAM and 130 GB of
disk space:

```bash
python3 scripts/vast_ai_evals.py --state-file /tmp/satyrn-vast-ai-automation-live-vm.json up --offer-id <offer-id> --runs 1
python3 scripts/vast_ai_evals.py --state-file /tmp/satyrn-vast-ai-automation-live-vm.json stop
python3 scripts/vast_ai_evals.py --state-file /tmp/satyrn-vast-ai-automation-live-vm.json run --runs 1
python3 scripts/vast_ai_evals.py --state-file /tmp/satyrn-vast-ai-automation-live-vm.json stop
```

Qualification passed. Both trials had `mechanical_status: valid`, agent exit
code `0`, 13 of 14 passed checks, and `sandbox.hardware.qualified: true`. Each
trial offloaded 66 of 66 model layers to the RTX 3090. The failed check was the
known Uvicorn import-string model outcome.

The raw records remain on the stopped VM:

- `/root/satyrn-evals-runs/runs/pydantic-evals-20261230T101848Z-1db001/result.json`,
  duration 143.918955 seconds.
- `/root/satyrn-evals-runs/runs/pydantic-evals-20261230T102517Z-9dd530/result.json`,
  duration 150.720509 seconds.

All three instances created during verification ended with
`actual_status: exited` and `intended_status: stopped`. The first two instances
record the image-only failure mode. The third instance holds the successful
trial records.

The final local gate passed 711 tests with 23 skips. All pre-commit hooks and
the strict Zensical build passed.

## Review follow-up

An independent review found four gaps after the live cycle. The follow-up
changes give a direct stop command after a state-write error, prevent
concurrent `up` commands from replacing the same state file, limit SSH
readiness to 20 minutes with a monotonic deadline, and isolate incomplete
model downloads in a partial file. The remote script removes an invalid
completed model before it downloads a replacement.

Regression tests cover the first three changes. A temporary shell harness with
a fake downloader completed the corrupt-target and truncated-download recovery
cases. Bash syntax validation passed.

After these changes, all pre-commit hooks passed. The unit suite passed 714
tests with 23 skips and 94 subtests. The strict Zensical build passed.

The dedicated-key task added eight regression tests. A live account check
generated the default key pair with private-key mode `0600` and registered its
public key without creating a VM. Two consecutive reuse checks kept the
account at six keys. The second check made no registration call and returned
no duplicate-key error. The account entry contains the same OpenSSH contents
as the local `.pub` file.
