# Vast AI automation design

- Status: approved
- Date: 2026-12-30

## Intent

A coding agent must be able to create and configure a Vast AI virtual machine
(VM) from a fresh clone. The agent must then operate trials and stop the VM
without a sequence of manual console and SSH steps.

## Goals

1. Use the Vast AI CLI for offer search, instance creation, instance status,
   instance start, and instance stop.
2. Use one local command for the VM lifecycle.
3. Install and configure the locked eval environment on the VM.
4. Keep instance state outside the repository.
5. Permit a later trial command to start a stopped VM.
6. Do a live RTX 3090 trial and stop the VM afterwards.
7. Use a dedicated Ed25519 SSH key pair for each VM lifecycle.

## Non-goals

- Support other GPU models, model weights, or Vast AI instance images.
- Select an offer automatically or make a price decision for the operator.
- Destroy a VM or erase its disk.
- Add a Vast AI Python dependency or SDK.
- Replace the general eval operator guide.

## User-facing behavior

The local command uses Python and the Vast AI CLI:

```bash
python3 scripts/vast_ai_evals.py offers
python3 scripts/vast_ai_evals.py up --offer-id <id> --runs 1
python3 scripts/vast_ai_evals.py run --runs 6
python3 scripts/vast_ai_evals.py stop
```

The optional global `--state-file <path>` argument selects another state file.
The default is `$XDG_STATE_HOME/satyrn-evals/vast-ai.json`. If
`XDG_STATE_HOME` is absent, the default is
`~/.local/state/satyrn-evals/vast-ai.json`.

### `offers`

The command lists on-demand offers that meet these fixed requirements:

- One RTX 3090.
- VM support.
- CUDA 13.5 support.
- At least 130 GB of available disk space.
- A direct connection port.
- A rentable offer.

The command passes the Vast AI CLI output to the user. The operator selects an
offer ID and accepts its price and host terms.

### `up`

The command requires `--offer-id`. The `--runs` argument defaults to `1` and
accepts a positive integer.

The command derives a dedicated key pair from the state file name. For the
default state file, the private key is
`~/.local/state/satyrn-evals/vast-ai-id_ed25519`, and the public key has the
same path with `.pub`. If both files are absent, the command generates them
with `ssh-keygen`. If only one file exists, the command returns an error and
does not create a VM. This rule prevents an incomplete key pair from being
replaced silently.

The command registers the public key with `vastai create ssh-key`. The Vast
AI response identifies a registered key by the public-key path that the
operator supplied. Before registration, the command examines `vastai show
ssh-keys --raw` and reuses the entry for the same absolute path. After a
registration call, it reads the account again. If the path is absent, the
command returns an error and does not create a VM. This post-registration
read detects Vast AI API errors that return process exit code 0.

If both local key files are absent but the account already contains their
public-key path, the command returns an error before key generation or VM
creation. The account entry can contain a different public key. The operator
must remove the stale account key or select another state file.

The private key stays local with mode `0600`. Every SSH command selects the
private key and uses `IdentitiesOnly=yes`.

The command creates a VM from the `Ubuntu 22.04 VM` template with hash
`a2635cc5240d14343d426439238a152a`, 130 GB of disk space, and the
`satyrn-evals` label. The template selects the `vastai/kvm:cuda-12.9.1-auto`
image and direct SSH access. The command writes the instance ID to the state
file as soon as creation succeeds.

The command must use `--template_hash`, not only `--image`. Image-only creation
can produce a container on a VM-capable offer. A container can have a read-only
cgroup filesystem that Nono cannot use.

The command waits for SSH access and operates the remote setup script. The
script first requires a writable cgroup v2 filesystem at `/sys/fs/cgroup`.
Vast AI offer metadata does not expose this property. If the preflight fails,
the script ends before package installation. The operator can stop the VM and
select another offer.

After the preflight, the script installs Nix, devenv, Satyrn Evals, and the
documented Qwen model. It adds the CUDA driver link, generates the host and
model profiles, and qualifies the case. The local command then operates the
requested number of trials.

If the state file exists, `up` stops before instance creation. The error tells
the operator to use `run`, `stop`, or another `--state-file`. This rule prevents
an overwritten state file and an untracked VM.

If creation succeeds but a later step fails, the command retains the VM and
state file. The error names the instance ID and the `stop` command. The command
does not stop or destroy the VM automatically.

### `run`

The command reads the state file and starts the VM if it is stopped. It waits
for SSH access and operates the requested number of trials. The `--runs`
argument defaults to `1` and accepts a positive integer.

The remote command adds the CUDA driver link again because a VM restart clears
`/run`. Trial records remain under `/root/satyrn-evals-runs` on the VM.

### `stop`

The command reads the instance ID from the state file and stops the VM through
the Vast AI CLI. It retains the state file so that `run` can start the VM again.

### Errors

A missing local command, invalid response, missing state file, failed CLI
command, failed SSH command, or timeout produces exit code `1` and an error on
standard error. Command-line syntax errors produce exit code `2` through
`argparse`.

## File boundaries

- `scripts/vast_ai_evals.py` is the executable entry point.
- `src/satyrn_evals/vast_ai.py` owns CLI parsing, Vast AI responses, state, and
  lifecycle orchestration.
- `scripts/vast_ai_remote.sh` owns idempotent installation and trial commands
  on the VM.
- `tests/test_vast_ai.py` proves response parsing, state behavior, and command
  orchestration with fake process calls.
- `docs/run-evals-vast-ai.md` documents the short workflow and recovery
  commands.

The local module uses only the Python standard library. The executable adds
the repository `src` directory to `sys.path`, so a fresh clone needs no package
installation before `offers` or `up`.

## Security and external effects

The Vast AI CLI owns API credentials. The scripts neither read nor write those
credentials. The state file contains only the instance ID, public IP address,
SSH port, and status. Atomic state writes use mode `0600`.

SSH uses `BatchMode=yes`, `StrictHostKeyChecking=accept-new`, the dedicated
private key, and `IdentitiesOnly=yes`. The private key has mode `0600` and is
not part of the instance state. The Vast AI CLI owns only the public key
registration. The offer ID is the explicit consent for instance creation and
its charges. The guide states that disk charges continue while a VM is
stopped.

## Verification

Unit tests use fake Vast AI and SSH process calls. Direct checks cover the
shell syntax, executable entry point, repository quality gate, and strict
Zensical build.

A live check selects an RTX 3090 offer and exercises `up`, `run`, and `stop`.
The check requires mechanically valid trial records and qualified GPU evidence.
A failed model check remains a valid model outcome. The final `stop` must leave
the Vast AI instance in `actual_status: exited` and `intended_status: stopped`.
