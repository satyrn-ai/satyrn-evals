# AgentClinic Bonsai 9B integration branch

This is the long-running integration record for the macOS AgentClinic
workshop work. It combines these repositories on the branch name
`integration/agentclinic-bonsai9b`:

- [satyrn-evals](../README.md): the macOS harness fixes, the explicit model
  profiles from PR #57 (squash-merged to `main` as `51a94d5`) with no default
  model, the prompt sequences from PR #78 (merged to `main` as `e2b7eb7`) with
  the local satyrn-agent sequence contract, AgentClinic workshop cases, the
  imported MIT medium and hard suites, and the satyrn-agent support spike.
- satyrn-agent: latest `main`, the Bonsai 2 9B Metal and CUDA stack, and the
  TMPDIR session payload fix. The `ds4py` pin matches the latest `ds4-py`
  commit `fb813a8`.
- ds4-py: the latest `main` commit, also named `fb813a8`.

The exact commits, model digest, and ACP dependency state are in
[`agentclinic-bonsai9b.lock.json`](agentclinic-bonsai9b.lock.json).

## Current verification

- `satyrn-evals` integration branch after the PR #57 merge (`29da70b`), the
  `origin/main` merge (`1e9b350`, base `51a94d5`), and the PR #78 merge into
  `origin/main` (`e2b7eb7`) merged here in `3dd53c5`: 662 passed, 21 skipped, 34
  subtests passed. The branch now has 670 passing tests, after the home-page
  grader accepts Jinja2 Environment templates and the Phase 1 instruction
  states the `uvicorn.run("app:app", reload=True)` target. The duplicate
  satyrn-agent section is removed from the operator guide. The strict site build
  passed and `prek run --all-files` passed every hook, including `ty check`. The
  three ordered workshop cases are on the branch: Phase 2, Phase 3 Add
  Complaint, and Phase 4 Resolve a Complaint. `qualify` passes for all three
  workshop cases. New records use schema 5. Trial records from earlier runs
  keep schema 4 and stay valid against the archived version 4 schema.
- The MIT AgentClinic medium and hard suites are on the branch. They use
  `inputs.prompts`: four prompts for medium and eleven prompts for hard.
  MIT provenance is recorded in each case. `qualify` passes for both cases.
  The hard migration idempotence check uses an offline `Migrations` shim over
  a temporary copy of `data.db`, because the verifier workspace is read-only
  and offline.
- Prompt sequences are supported from `main` after the PR #78 merge, with the
  local satyrn-agent delta on top. A case can name `inputs.prompts`, a
  directory of ordered Markdown prompts. Pi uses one persistent session and
  `satyrn-agent` receives one prompt sequence file. Tests cover the loader, the
  Pi commands, the satyrn-agent commands, the trace combination, and the
  satyrn-agent prompt file.
- `satyrn-agent` integration branch at `2cf74a3` (one local test-driver commit
  above `def6d35`): the model-free suite
  passed at `c24c392` with 734 passed and 35 skipped. The three later commits
  add the version probe, model usage events, and offload evidence.
  A full model-free run at `def6d35` stopped in
  `tests/e2e/model_free/test_harness_pax.py::test_real_pax_child_interactive_shows_satyrn_banner`.
  `PaxTerminal.close()` blocked in `os.waitpid` after it killed only the pty
  child, and the pax child it started kept writing to the pty. With the
  process-group kill and the bounded wait in
  `tests/e2e/model_free/_pax_terminal.py`, the run completes on this host:
  646 passed in 25 seconds. The coverage gate still fails at 98.09 percent.
  `src/satyrn_agent/cli.py` lines 180 to 195 hold the `--prompt-sequence-file`
  runner, and no model-free test calls it. `src/satyrn_agent/eval_events.py`
  lines 56 to 68 hold the CUDA GPU name read from `/proc/driver/nvidia/gpus`,
  and no macOS test can enter it. Upstream PR #110 makes the CUDA path
  injectable, so that gap closes when #110 merges. The `_pax_terminal.py`
  change is local to this branch and is not on upstream `main`.
- `ds4-py`: the integration branch is at `fb813a8`, which matches
  `origin/main`.
- First AgentClinic workshop trial with `satyrn-agent` and Ternary Bonsai 2 9B
  ran through the macOS Nono sandbox, loaded the model on Metal, produced an
  agent trace, and ran all 13 grader checks. The trial stopped at the
  `satyrn-agent` default request limit of 100. Seven checks passed and six
  failed.
- The eval command now passes `--request-limit 200` and uses a 1200 second
  timeout. The second trial reached 116 turns and then stopped with a model
  parser error. Nine checks passed and four failed because the model named the
  seeded list `models_complaints` instead of `complaints`.
- Phase 2 workshop case trial with `satyrn-agent` and Ternary Bonsai 2 9B:
  `agent_failed` at the 200-request limit after 200 turns and 6 compactions.
  17 of 19 checks passed. The two failed checks call `POST /complaints`, and
  `app.py` raises `AttributeError` because it reads `request.form.get(...)`
  without calling `request.form()`.
- Phase 3 workshop case trial with `satyrn-agent` and Ternary Bonsai 2 9B:
  `agent_failed` with `parser_error` after 128 turns and 8 compactions.
  8 of 22 checks passed. `templates/base.html` has no closing `{% endblock %}`,
  so page rendering fails, and the resolve-unknown-id check gets 422 instead
  of 404.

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

Ten upstream pull requests are still open. They touch files in this branch or
hold local work. Merge `origin/main` into the matching integration branch when
each one merges. Do not rebase the integration branches.

- PR #68 `feat/trace-throughput-budget-metrics`: open. This branch holds that
  branch through `4a07649`. The five later commits (`11eba62`, `00508f8`,
  `3b21623`, `5d12d07`, `1d9e5e4`) are not in this branch. They harden trace
  metric events and correct two documentation sentences. No workshop case
  depends on them.
- PR #67 `fix/agent-shell-seed-env`: open at `9147dc9`. This branch holds the
  seeded agent environment through local merge `4bcb9e3` (`ece72aa` and
  follow-ups). The pull request has four commits. Take the upstream version
  when #67 merges.
- PR #81 `upstream/proc-isolation`: open at `33fb0c8`. This branch holds the
  local commit `ddb6b9d`. Take the upstream version when #81 merges.
- PR #85 `upstream/verifier-isolation`: open at `8f16827`, with merge state
  `CLEAN`. This branch holds the original commit `da2a443`. The pull request
  has two commits. Take the upstream version when #85 merges.
- PR #89 `upstream/arm-comparison-report`: open at `9b9745f`. This branch
  holds the local report commit `5beb545`. The pull request has three commits.
  Take the upstream version when #89 merges.
- PR #90 `upstream/evidence-retention-policy`: open at `a75bda3`, with merge
  state `UNSTABLE`. This branch holds the local evidence commit `37771f8`. The
  pull request has five commits. Take the upstream version when #90 merges.
- PR #91 `upstream/inference-failfast`: open at `9367a63`. This branch holds
  the local inference commit `200aa0d`. The pull request has two commits.
  Take the upstream version when #91 merges.
- satyrn-agent PR #111 `fix/pax-child-group-close`: open at `9304338`. The
  satyrn-agent integration branch holds the local commit `2cf74a3`. The pull
  request has two commits. Take the upstream version when #111 merges.
- satyrn-agent PR #112 `upstream/prompt-sequences`: open at `b812d83`. The
  satyrn-agent integration branch holds `c24c392`, which carries the local
  sequence support of `2b8228c` and `2d9b156`. The pull request has 13
  commits. Take the upstream version when #112 merges.
- rochecompaan/ds4-py PR #94 `fix/restore-repeated-message`: open at `daa712d`.
  The pinned `ds4-py` commit `fb813a8` does not contain it.

After each merge, update this record and
[`agentclinic-bonsai9b.lock.json`](agentclinic-bonsai9b.lock.json). Run the unit
tests and the strict site build after each merge. Run the six AgentClinic
`qualify` proofs when the local LP.3 host profile is at hand.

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
