# AgentClinic Bonsai 9B integration branch

This is the long-running integration record for the macOS AgentClinic
workshop work. It combines these repositories on the branch name
`integration/agentclinic-bonsai9b`:

- [satyrn-evals](../README.md): the macOS harness fixes, the explicit model
  profiles from PR #57 (squash-merged to `main` as `51a94d5`) with no default
  model, AgentClinic workshop cases, the imported MIT medium and hard suites,
  and the satyrn-agent support spike.
- satyrn-agent: latest `main`, the Bonsai 2 9B Metal and CUDA stack, and the
  TMPDIR session payload fix. The `ds4py` pin matches the latest `ds4-py`
  commit `fb813a8`.
- ds4-py: the latest `main` commit, also named `fb813a8`.

The exact commits, model digest, and ACP dependency state are in
[`agentclinic-bonsai9b.lock.json`](agentclinic-bonsai9b.lock.json).

## Current verification

- `satyrn-evals` integration branch after the PR #57 merge (`29da70b`) and the
  `origin/main` merge (`1e9b350`, base `51a94d5`): 654
  passed, 21 skipped, 34 subtests passed. The strict site build passed. The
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
- Prompt sequences are supported. A case can name `inputs.prompts`, a
  directory of ordered Markdown prompts. Pi uses one persistent session and
  `satyrn-agent` receives one prompt sequence file. Tests cover the loader,
  both agent commands, trace combination, and the satyrn-agent prompt file.
- `satyrn-agent` integration branch at `def6d35`: the model-free suite
  passed at `c24c392` with 734 passed and 35 skipped. The three later commits
  add the version probe, model usage events, and offload evidence. Their
  tests passed (117 passed). A full model-free run at `def6d35` did not
  complete on this host.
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
