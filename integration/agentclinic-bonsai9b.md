# AgentClinic Bonsai 9B integration branch

This is the long-running integration record for the macOS AgentClinic
workshop work. It combines these repositories on the branch name
`integration/agentclinic-bonsai9b`:

- [satyrn-evals](../README.md): the macOS harness fixes, the explicit model
  profiles from PR #57 (squash-merged to `main` as `51a94d5`) with no default
  model, the prompt sequences from PR #78 (merged to `main` as `e2b7eb7`) with
  the local satyrn-agent sequence contract, AgentClinic workshop cases, the
  imported MIT medium and hard suites, and the satyrn-agent support spike.
- satyrn-evals has upstream `main` at `4b4e9bd` merged at `a760b0c`, local
  docs fix `45b601b`, and optional `/dev/nvidia-caps` fix `7e2f888`.
- satyrn-agent: upstream `main` at `300f782` merged at `3350f15`, with the
  Bonsai 2 9B Metal and CUDA stack, the TMPDIR patch `0075`, local Pax sequence
  support, local Pax in-process sequence fix `faf06ea`, and the local
  acceptance/telemetry work. Local Darwin test portability is `caaaadd`. The
  lock pins ds4-py `8b382dc`; the local overlay is ds4-py `65584c7`.
- ds4-py: upstream `main` at `8b382dc` merged at `05137c3`, plus the local
  capability composition and in-process Pax sequence commits through `65584c7`.

The exact commits, model digest, and ACP dependency state are in
[`agentclinic-bonsai9b.lock.json`](agentclinic-bonsai9b.lock.json).

## Current verification

- Satyrn Evals integration branch at `7e2f888` (origin/main `4b4e9bd` merged at
  `a760b0c`, local docs fix `45b601b`, optional `/dev/nvidia-caps` fix
  `7e2f888`): full suite 900 passed, 28 skipped, 98 subtests; `prek run
  --all-files` and `zensical build --strict --clean` passed. The branch retains
  the Easy and Medium contract repairs, all workshop and local cases, the Goal
  attribution tests, local configuration and workspace records, and the merged
  Nono supervisor and timeout contract work. The fresh-worker M-01 smoke on this
  Evals commit, Agent `caaaadd`, and ds4-py `65584c7` passed qualification and
  validation after the optional `/dev/nvidia-caps` fix. Both stock and Pax
  four-prompt smoke trials were mechanically valid; Pax completed four prompts
  in one conversation. The two pods were terminated after evidence retrieval.
- Satyrn Agent integration branch at `caaaadd` (origin/main `300f782` merged at
  `3350f15`, local Pax fix `faf06ea`): model-free and abnormal suites 837
  passed; `prek run --all-files` passed. Stock sequences route through upstream
  `ds4py.agent_cli`; Pax sequences run all prompts in the sandboxed launcher
  process with one saved conversation. The canonical qwen35 series is upstream
  `0001`-`0075` followed by local `0076`-`0122`; duplicate TMPDIR `0122` is
  gone. The materialized tree hash
  `9d1a345bdbcb2691bb3bcbb0ebe800025a445c8e` matches the pre-reorder tree.
- ds4-py integration branch at `65584c7` (origin/main `8b382dc` merged at
  `05137c3`): full suite 3,356 passed, 23 skipped with a clean temporary HOME;
  `prek run --all-files` passed. The upstream parser owns stock prompt-sequence
  validation, and the local Pax launcher runs prompt sequences in the current
  process through one saved conversation.
- The Localpowers installer `scripts/install-local-ds4py.sh` expects ds4-py
  `65584c7`, verifies the installed source files, and runs a model-free
  four-prompt Pax check. The Agent lock files record the public upstream pin
  `8b382dc`; local runs overlay the reviewed worktree.
- Earlier pre-merge verification facts stay in the history below. The old
  local `fb813a8` pin, `03849bb` overlay, and `0122` patch number are
  superseded.

## Merged upstream changes

- satyrn-evals PR #112 (`fix/timeout-cleanup-cause`, closes #101) merged on
  `main` as `4b4e9bd6006378df4655bb5998abb3112805d710` from head
  `4297b6bac588aeea943edd8c8db2d09088fb8d87`. It preserves exit 124 on deadline
  timeout with `CommandResult.timed_out`, writes `outcome_reason: timeout` and
  `error.stage: stopped` with combined timeout and cleanup diagnostics, marks
  `parser_error` and `request_limit` as valid model outcomes, and adds
  `fixed_sample_pass_rate` and `outcome_reasons` to arm reports. The local
  branch merged it at `a760b0c` and reconciled its earlier cleanup mapping to
  this single timeout contract. Case files, graders, and manifest hashes stayed
  unchanged.
- satyrn-evals PR #110 (`build(gpu): add common NVIDIA CUDA targets`) merged on
  `main` at `a3db69b`, before `4b4e9bd`, and is included in the same sync. It
  widens `CMAKE_CUDA_ARCHITECTURES` to
  `80-virtual;80-real;86-real;89-real;90-real;120a-real` and adds the GPU
  architecture build records. Local ADR numbering was kept by linking the new
  pages to local ADR 0008 at `45b601b`.
- satyrn-agent PR #111 (`fix/pax-child-group-close`, test-only) merged on `main`
  as `4986c2afa96295070d0db1fa4460e965032bbce4` from approved head
  `c4457c8a39904533777a1dd3b13e20508d892a98`. It kills the Pax test child group
  when the test terminal closes. The local branch merged it at `3350f15` and
  kept the test-only fix.
- satyrn-agent PR #120 (`fix(agent): repair child-shell TMPDIR and workspace
  path handling`, closes #118) merged on `main` as
  `300f7829189154b4d0f920485a7c8aa568571f9d` from head
  `9127853c6a57f313ee408f7a6a7bc3aa6c437173`. It passes `TMPDIR` to local
  workspace child shells, normalizes leading-slash tool paths and spill
  handles, and adds workspace tests. The local branch merged it at `3350f15`,
  kept both `install_runtime_inputs_hook` and `install_workspace_runtime` in
  `cli.py`, and added the Darwin `mktemp` template in test code at `caaaadd`.
  No native patches changed.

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

No upstream submission from the 2026-12-29 sync remains pending. The three
newly merged PRs number 111, 112, and 120, and they are in the integration
branches. Evals issue #33 stays open for its narrowed test-only row, and issue
#100 stays open.

- The local ds4-py overlay commits `fda1c82`, `03849bb`, and `65584c7` and the
  Agent Pax sequence fix remain local until published. Do not rewrite the Agent
  lock to an unpublished commit; the installer records the overlay.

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
