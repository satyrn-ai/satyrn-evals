# AgentClinic Bonsai 9B integration branch

This is the long-running integration record for the macOS AgentClinic
workshop work. It combines these repositories on the branch name
`integration/agentclinic-bonsai9b`:

- [satyrn-evals](../README.md): the macOS harness fixes, the explicit model
  profiles from PR #57 (squash-merged to `main` as `51a94d5`) with no default
  model, the prompt sequences from PR #78 (merged to `main` as `e2b7eb7`) with
  the local satyrn-agent sequence contract, AgentClinic workshop cases, the
  imported MIT medium and hard suites, and the satyrn-agent support spike.
- satyrn-agent: upstream `main` at `526070f` merged into the integration branch
  at `040b65a`, with the Bonsai 2 9B Metal and CUDA stack, the TMPDIR patch
  `0075`, local Pax sequence support, and the local acceptance/telemetry work.
  The lock pins ds4-py `8b382dc`; the local overlay is ds4-py `03849bb`.
- ds4-py: upstream `main` at `8b382dc` merged at `05137c3`, plus the local
  capability composition and Pax sequence commits through `03849bb`.

The exact commits, model digest, and ACP dependency state are in
[`agentclinic-bonsai9b.lock.json`](agentclinic-bonsai9b.lock.json).

## Current verification

- Satyrn Evals integration branch at `411220b` (origin/main `d41d763` merged):
  full suite 887 passed, 28 skipped, 95 subtests; `prek run --all-files` and
  `zensical build --strict --clean` passed. The branch retains the Easy and
  Medium contract repairs, all workshop and local cases, the Goal attribution
  tests, and the merged Nono supervisor work.
- Satyrn Agent integration branch at `f6edbd6` (origin/main `526070f` merged):
  model-free and abnormal suites 813 passed; `prek run --all-files` passed.
  The prompt sequence route now delegates stock sequences to upstream
  `ds4py.agent_cli` and keeps local Pax sequence support. The canonical qwen35
  series is upstream `0001`-`0075` followed by local `0076`-`0122`; duplicate
  TMPDIR `0122` is gone. `tools/ds4-check.sh --model qwen35` reconstructed the
  tree, a CPU native build smoke passed, and the materialized tree hash
  `9d1a345bdbcb2691bb3bcbb0ebe800025a445c8e` matches the pre-reorder tree.
- ds4-py integration branch at `03849bb` (origin/main `8b382dc` merged):
  full non-live suite 3,353 passed, 4 skipped, 19 deselected with a clean
  temporary HOME; `prek run --all-files` passed. The upstream parser owns
  stock prompt-sequence validation, and the local Pax launcher keeps its
  sequence support.
- The Localpowers installer `scripts/install-local-ds4py.sh` expects ds4-py
  `03849bb` and verifies the installed source files. The Agent lock files record
  the public upstream pin `8b382dc`; local runs overlay the reviewed worktree.
- Earlier pre-merge verification facts stay in the history below. The old
  local `fb813a8` pin and the `0122` patch number are superseded.

## Merged upstream changes

- PR #78 `feat/prompt-sequences`, closing #60, merged to `main` as the merge
  commit `e2b7eb7` (base `51a94d5`, head `55494c6`). This branch merged that
  `main` in `3dd53c5` and took the upstream version for the shared parts: the
  `InstructionInputs` and `PromptsInputs` union, the regenerated
  `case.schema.json`, the loader variant match, the trace combination in
  `finally`, `_pi_arguments(model, state_dir=None)`, and the spec, ADR,
  glossary, guide, and case-format text.
  The merge re-applied only the local satyrn-agent delta: the `SATYRN_AGENT`
  and `PAX_AGENT` specs with `--prompt-sequence-file`, the `agent_hardware`
  field, the satyrn-agent timeout and adapter sentences in the records, and
  two satyrn-agent tests in `tests/test_prompt_sequence.py`.
  The sequence ADR keeps the local number `0007`, because ADR `0005` in this
  branch is the license and permission record. The ADR `0005` file from `main`
  was deleted, and the policy spec and plan link to ADR `0007`.

- PR #88 `feat(harness): support satyrn-agent as the coding agent` merged to
  `main` as merge commit `598c1b0` on 2026-12-26. This branch merged that `main`
  in `dae2fd7` and took the upstream version for the shared satyrn-agent
  contract, trace reader, and tests. The local spike and the local
  `model_usage`, telemetry, and offload commits are superseded. The merge
  re-applied the local delta: `--request-limit 200`, the 1200 second timeout,
  `--prompt-sequence-file` commands, the optional `satyrn-agent` revision
  check, PrismML inference support, and verifier isolation.
- satyrn-agent PR #110 `feat(agent): expose eval metadata for headless runs`
  merged to `main` as merge commit `1d0a0c6` on 2026-12-26. The satyrn-agent
  integration branch merged that `main` in `584a722` and took the upstream
  version for the version probe, `model_usage`, and offload evidence. That
  version defers offload evidence to the first `run_start` event and makes
  the NVIDIA path injectable. The merge kept the ACP entrypoint, the local
  `--prompt-sequence-file` support, and the local `_pax_terminal.py` fix.

## Pending upstream merges

The 2026-12-29 integration sync merged the local submission set that upstream
had accepted. No local integration submission remains pending for Satyrn Evals
or ds4-py. The Satyrn Evals open PRs #109 and #110 are unrelated to this local
stack. The Evals issue #33 remains open for the narrowed test-only row.

- satyrn-agent PR #111 `fix/pax-child-group-close` is open. Its local behavior
  is already carried by the integration branch. Merge `origin/main` into the
  Agent integration branch when it merges.
- The local ds4-py overlay commits `fda1c82` and `03849bb` and Agent Pax sequence
  support remain local until published. Do not rewrite the Agent lock to an
  unpublished commit; the installer records the overlay.

After each upstream merge, update this record and
[`agentclinic-bonsai9b.lock.json`](agentclinic-bonsai9b.lock.json). Run the unit
tests and the strict site build after each merge.

## Case series permission and qualification

- The three agentclinic workshop cases now record
  `license.status: permission-granted` with reference
  `docs/research/2026-12-26-ai-dev-workshop-permission.md`. They stay
  `local-only` in the manifest until the publication decision.
- All six agentclinic cases passed the model-free `qualify` proof on
  2026-12-26 with the local LP.3 PrismML host profile:
  `agentclinic-01-home-page`, `agentclinic-workshop-01-complaints-board`,
  `agentclinic-workshop-02-add-complaint`,
  `agentclinic-workshop-03-resolve-complaint`, `agentclinic-medium`, and
  `agentclinic-hard`.
- The same six proofs passed again after the PR #78 merge in `3dd53c5`.

## Pydantic ACP

The pinned pydantic-ai fork includes `pydantic_ai_harness.experimental.acp` and
`pax acp`. The satyrn-agent integration branch adds the `satyrn-agent acp`
entrypoint. It strips the `acp` token, launches Pax in ACP mode with the
Satyrn extension, and removes the incompatible `--minimal` flag from the ACP
child command.

The entrypoint passes its unit tests and a smoke launch with empty stdin exits
0. A full editor ACP handshake is the next test. Use:

```bash
satyrn-agent acp --model <weights> --lib <libds4.dylib>
```

## Operator notes

- Use the generated schema version 3 host profile plus a schema version 1
  model profile. The host profile holds no model fields.
- Generate the host profile in the devenv shell with
  `uv run --frozen satyrn-evals host-profile --output <host-profile.json>`.
- Generate the model profile with
  `uv run --frozen satyrn-evals model-profile --model-id ternary-bonsai-2-9b
  --model-path <absolute-weights-path> --model-sha256
  7a89ab48f5038c704480f60781f9b8d4035351f5f6beb7d11fad80001fde23f9
  --context-window 20480 --output <model-profile.json>`. The command measures
  the weights digest, and the expected digest stops a mismatch before it
  writes the profile.
- The local operator supplies the host profile and model profile paths. Do
  not commit host paths.
- The model profile uses the local PQ2_0 artifact digest
  `7a89ab48f5038c704480f60781f9b8d4035351f5f6beb7d11fad80001fde23f9` at
  context 20480.
- The `satyrn-agent` toolchain grant must include the executable, its
  `libds4.dylib`, the virtual environment, the source tree, and the uv Python
  runtime that the shebang resolves through.
