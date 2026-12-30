# Operate Satyrn Evals on Vast AI

This guide shows how a coding agent can create a Vast AI virtual machine (VM),
install the eval environment, and operate trials from a fresh clone. The
procedure uses Ubuntu 22.04, one NVIDIA RTX 3090 graphics processing unit
(GPU), and 130 GB of disk space.

The local command uses the Vast AI CLI for the VM lifecycle and SSH for remote
installation. It does not read or write the Vast AI API key.

## Prerequisites

1. Install the [Vast AI CLI](https://docs.vast.ai/cli) and authenticate
   it with your API key.
2. Make sure that `python3`, `ssh`, and `ssh-keygen` are available on your
   local workstation.
3. Clone the repository and enter its directory:

   ```bash
   git clone https://github.com/satyrn-ai/satyrn-evals.git
   cd satyrn-evals
   ```

## Select an offer

List compatible RTX 3090 VM offers:

```bash
python3 scripts/vast_ai_evals.py offers
```

The command requires one GPU, VM support, CUDA 13.5, at least 130 GB of
available disk space, and a direct connection port. Select an offer ID after
you examine its price and host terms. The command does not select an offer or
start charges.

Nono also needs a writable cgroup v2 filesystem. Vast AI offer metadata does
not expose this property. The remote script does a preflight before package
installation and returns an error if the VM cannot use Nono.

## Create and configure the VM

Replace `<id>` with the offer ID, and create the VM:

```bash
python3 scripts/vast_ai_evals.py up --offer-id <id> --runs 1
```

The offer ID is your consent to create a paid instance. Before instance
creation, the command generates a dedicated Ed25519 key pair and registers the
public key with your Vast AI account. It reuses the local pair and an existing
account registration when you retry a failed `up` command. It sends the
OpenSSH contents of the public-key file, not its path. It reads the account
again after registration and returns an error if Vast AI did not retain those
contents. It does not read or replace the default key in `~/.ssh`.

The command creates a VM from the `Ubuntu 22.04 VM` template with 130 GB of
disk space. The template
selects the `vastai/kvm:cuda-12.9.1-auto` image and direct SSH access. The
command waits for SSH access, installs the environment, qualifies
`agentclinic-01-home-page`, and operates one trial.

The remote setup does these operations:

1. Installs Nix, devenv, and the locked project tools.
2. Installs the locked Python packages and Git hooks.
3. Adds the CUDA driver link and makes sure that `llama-server` has the pinned
   revision.
4. Downloads the Qwen3.8-27B Q4_K_M model and validates its SHA-256 digest.
5. Generates the host and model profiles.
6. Does the grader proof against the known-good and known-broken baselines.

To use a different trial count, change `--runs 1` to another positive integer.

## Instance state

The command writes the instance ID, public IP address, SSH port, and status to
this file:

```text
~/.local/state/satyrn-evals/vast-ai.json
```

If `XDG_STATE_HOME` is set, the command uses
`$XDG_STATE_HOME/satyrn-evals/vast-ai.json` instead. The file contains no API
key and has mode `0600`.

The dedicated private key uses the state file name with `-id_ed25519` instead
of `.json`. The public key adds `.pub` to that name. For the default state
file, the paths are:

```text
~/.local/state/satyrn-evals/vast-ai-id_ed25519
~/.local/state/satyrn-evals/vast-ai-id_ed25519.pub
```

The private key has mode `0600`. Every SSH command selects this key and no
other local identity. If only one key file exists, restore the missing file or
use another state file. The command does not replace an incomplete pair.

To use another state file, put `--state-file` before the subcommand:

```bash
python3 scripts/vast_ai_evals.py --state-file /tmp/satyrn-vast.json up \
  --offer-id <id> --runs 1
```

The `up` command refuses an existing state file. Use the `run` or `stop`
command for that VM, or select another state file for a new VM. This rule
prevents an untracked second VM.

## Operate more trials

Use the retained VM for six more trials:

```bash
python3 scripts/vast_ai_evals.py run --runs 6
```

If the VM is stopped, the command starts it through the Vast AI CLI. The
remote command adds the CUDA driver link again because a restart clears
`/run`.

The command prints the path of each `result.json` record. Trial records remain
under `/root/satyrn-evals-runs` on the VM. Exit code 0 means that each trial is
mechanically valid. A failed case check is a model result, not a harness fault.

## Stop the VM

Stop the retained VM:

```bash
python3 scripts/vast_ai_evals.py stop
```

The command retains the state file so that `run` can start the VM again. Vast
AI continues to charge for disk space while the VM is stopped.

## Recovery

If creation succeeds but a later step fails, the command returns exit code 1
and retains the VM and state file. It does not stop or destroy the VM
automatically. The error names the instance ID.

Examine the error and the instance with the Vast AI CLI:

```bash
vastai show instances --raw
```

If you do not continue the work, stop the VM with the `stop` command. Use a
new state file and offer ID if you create a replacement VM.

A filename-valued account entry is not a usable OpenSSH registration. The
command does not treat that entry as a match for the local public key. It
registers the actual OpenSSH contents instead. Remove an obsolete account
entry separately through Vast AI. The scripts do not delete account keys.

If the local public-key file is empty or does not contain an OpenSSH public
key, `up` returns an error before registration or VM creation. Restore a valid
`.pub` file that matches the private key before you retry.

## Model and CUDA reference

The remote script uses the Apache-2.0 Qwen3.8-27B model in the GGUF format
from LM Studio. The Q4_K_M file uses about 16.8 GB of disk space and has this
SHA-256 digest:

```text
e00082f779fa385cee8c68a3ec8833a75778cc87272240b942f74e0b8243e520
```

The pinned `llama-server` searches for the CUDA driver in
`/run/opengl-driver/lib`. The Ubuntu image puts the driver in
`/usr/lib/x86_64-linux-gnu`. The remote script adds a symbolic link between
these paths before qualification and trials.

## References

- [Vast AI: Find and rent instances](https://docs.vast.ai/guides/instances/choosing/find-and-rent)
- [Vast AI: CLI documentation](https://docs.vast.ai/cli)
- [General operator guide](run-evals.md)
- [LM Studio: Qwen3.8-27B GGUF](https://huggingface.co/lmstudio-community/Qwen3.8-27B-GGUF)
