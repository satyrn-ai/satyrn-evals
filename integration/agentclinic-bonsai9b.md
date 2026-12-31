# AgentClinic Bonsai 9B integration branch

This is the long-running integration record for the macOS AgentClinic
workshop work. It combines these repositories on the branch name
`integration/agentclinic-bonsai9b`:

- [satyrn-evals](../README.md): the macOS harness fixes, the explicit model
  profiles from PR #57 (squash-merged to `main` as `51a94d5`) with no default
  model, the prompt sequences from PR #78 (merged to `main` as `e2b7eb7`) with
  the local satyrn-agent sequence contract, AgentClinic workshop cases, the
  imported MIT medium and hard suites, and the satyrn-agent support spike.
- satyrn-evals has upstream `main` at `06d9e92` merged at `c9ae111`, after
  `4b4e9bd` at `a760b0c`, local docs fix `45b601b`, optional
  `/dev/nvidia-caps` fix `7e2f888`, and PR #113. The M-02 exploratory smoke ran
  on `3f59e78` (code `7e2f888`).
- satyrn-agent: upstream `main` at `300f782` merged at `3350f15`, with the
  Bonsai 2 9B Metal and CUDA stack, the TMPDIR patch `0075`, local Pax sequence
  support, local Pax in-process sequence fix `faf06ea`, and the local
  acceptance/telemetry work. Local Darwin test portability is `caaaadd`. The
  lock pins ds4-py `8b382dc`; the local overlay is ds4-py `65584c7`.
- ds4-py: upstream `main` at `b3a7dcc` merged at `93e3a8b`, after `8b382dc` at
  `05137c3`, plus the local capability composition and in-process Pax sequence
  commits through `65584c7`.

The exact commits, model digest, and ACP dependency state are in
[`agentclinic-bonsai9b.lock.json`](agentclinic-bonsai9b.lock.json).

## Current verification

- Satyrn Evals integration branch at `c9ae111` (origin/main `06d9e92` merged
  at `c9ae111`, after `4b4e9bd` at `a760b0c`): full suite 903 passed, 28
  skipped, 98 subtests; `prek run --all-files` and
  `zensical build --strict --clean` passed. The branch retains the Easy and
  Medium contract repairs, all workshop and local cases, the Goal attribution
  tests, local configuration and workspace records, and the merged Nono
  supervisor, timeout contract, and PR #113 work. The exploratory M-02 baseline
  ran on `3f59e78` (code `7e2f888`) with Agent `caaaadd` and ds4-py `65584c7`.
  It completed 8 valid trials with 0/8 passes, 23/144 checks, and 7/8 false
  completions. See the Localpowers M-02 results record. The local adapted case
  `agentclinic-medium-r2-easy` is added at `00fc1ef` with hash
  `a6846d538e378e400787c6fc15d6df1d276185208fe865ff031c2ab6caba9f43` for the
  Easy-to-Medium transfer comparison; `qualify` passed.
- Satyrn Agent integration branch at `caaaadd` (origin/main `300f782` merged at
  `3350f15`, local Pax fix `faf06ea`): model-free and abnormal suites 837
  passed with the ds4-py `93e3a8b` overlay; `prek run --all-files` passed.
  Stock sequences route through upstream `ds4py.agent_cli`; Pax sequences run
  all prompts in the sandboxed launcher process with one saved conversation.
  The canonical qwen35 series is upstream `0001`-`0075` followed by local
  `0076`-`0122`; duplicate TMPDIR `0122` is gone. The materialized tree hash
  `9d1a345bdbcb2691bb3bcbb0ebe800025a445c8e` matches the pre-reorder tree.
- ds4-py integration branch at `93e3a8b` (origin/main `b3a7dcc` merged at
  `93e3a8b`, after `8b382dc` at `05137c3`): full suite 3,357 passed, 23 skipped
  with a clean temporary HOME; `prek run --all-files` passed. The upstream
  parser owns stock prompt-sequence validation, and the local Pax launcher
  runs prompt sequences in the current process through one saved conversation.
- The Localpowers installer `scripts/install-local-ds4py.sh` expects ds4-py
  `93e3a8b`, verifies the installed source files, and runs a model-free
  four-prompt Pax check. The Agent lock files record the public upstream pin
  `8b382dc`; local runs overlay the reviewed worktree.
- Earlier pre-merge verification facts stay in the history below. The old
  local `fb813a8` pin, `03849bb` overlay, and `0122` patch number are
  superseded.

## Merged upstream changes

- satyrn-evals PR #113 (`test/timeout-outcome-minors`, Refs #112) merged on
  `main` as `06d9e9255acf4a65be3a104a1d1b337a9c94451c` from head
  `3ca1d682e7cd8f71c09d0a41738c48010833d91e`. It changes the `ArmSummary`
  `outcome_reasons` annotation to `OutcomeReason` keys, adds `outcome_reason`
  to one `docs/run-evals.md` field list, and adds three `timed_out` sequence
  merge tests. Production trial behavior and case hashes are unchanged. The
  local branch merged it at `c9ae111` and kept its configuration-block docs.
- ds4-py PR #98 (`fix/prompt-sequence-minors`, Refs #97) merged on `main` as
  `b3a7dcca32410bb74e6cacb50d084450fd3cf250` from head
  `319b901cc644983473b285b9b0701ed6c3c62d7f`. It catches `RecursionError` in
  `_read_prompt_sequence` and raises `Ds4pyError` with the path, plus README
  and agent-guide fixes. The local branch merged it at `93e3a8b` and kept its
  in-process Pax sequence launcher.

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

- The local ds4-py overlay commits `fda1c82`, `03849bb`, `65584c7`, and
  `93e3a8b` and the Agent Pax sequence fix remain local until published. Do not
  rewrite the Agent lock to an unpublished commit; the installer records the
  overlay.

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

## Upstream sync 2026-12-30 (#114 and #73)

Satyrn Evals `origin/main` `4ce4474` (PR #114, `Refs #73`) merged into the
local integration branch at `ede74b9`. The upstream hardened `evidence.py` and
`test_evidence.py` replace the parallel local versions. The local ADR
numbering is preserved: local ADR 0017 holds the upstream ADR 0006 raw
evidence retention decision, and local ADR 0008 holds the index command.
`docs/run-evals.md` keeps the `#raw-evidence-retention` anchor and the local
retention practice paragraph. Local manifest fields, suite metadata, and both
Medium r2 case hashes are unchanged. Quality gate, strict site build, and the
full test suite are recorded with the Localpowers sync commit.

## M-03 Feature edition case (f7124bd)

Local case `agentclinic-medium-r2-feature-easy` was added at `f7124bd` with
hash `d2db34d56d090b404887876dc6182856ad356a2348c166333e66293146a6ddd8`.
It copies `agentclinic-medium-r2-easy` and changes only the visible Phase
wording to Feature in the four prompts, `AGENTS.md`, workspace roadmap,
tech-stack, and home smoke docstring. Grader files, baselines, expected checks,
provenance, license, and `uv.lock` stay byte-identical. Local `qualify` passed.

## Compaction tail repair (2026-12-30)

Satyrn Agent and ds4-py compaction binding was repaired after M-03 F2 and F3
failed with `compaction history does not cover the bound transcript`. The
ds4-py integration is at `0f17468`; Pydantic AI request-scoped tail lowering
and request merging are reconciled with canonical history during binder
adoption. The regression test covers a scripted multi-prompt Agent run with
`WrapUpAtLimits`, compaction, and a following prompt. Full ds4-py suite:
3,358 passed, 23 skipped; `prek` and `ty` passed. The original M-03 records
stay invalid; a fresh Feature-edition control on this repaired stack is
required.


## Bonsai 2 9B presence-window repair (2026-12-30)

Upstream review of satyrn-agent #106 found that local qwen35 patch `0117`
seeded the Bonsai 2 9B 64-token presence window inside
`ds4_session_note_output`. The decode loop samples a token, evals it into the
checkpoint, and then calls `note_output`, so the first token after
`ds4_session_begin_sampling` had an empty presence bias and the seed then read
a checkpoint that already contained the sampled token. That double-counted the
sampled token and evicted one prompt token. The effect applies when
`presence_penalty` is non-zero; Satyrn Agent's Bonsai 2 9B non-thinking profile
uses `presence_penalty = 1.5` and thinking profile `1.0`, and the config has no
presence-penalty override. Stock and Pax arms on the pre-fix stack both have
the deviation.

Patch `0123` at Agent commit `3a7a775` moves the prompt-checkpoint seed into
`ds4_session_begin_sampling`, immediately after clearing the presence bias, and
leaves `note_output` to record only generated tokens. The host regression
covers the real order: 64 prompt tokens in the checkpoint, `begin_sampling`
makes the first sample penalize all 64, then a checkpoint push and
`note_output` leave prompt tokens 1..63 plus the sampled token in the window
without duplication. The test failed on the old code at the first-sample
assertion and passed after the fix. Full reconstruction: `ds4-check --model
qwen35`; tree hash `e9704d1ec3c76f383533d1b73f179a543406e5d8`.

`libds4.so` rebuilt on a fresh Secure RTX 4090 Python image in EUR-IS-2:
SHA-256 `6451555ddf64adf1aa9ba38ee310d4e6bb6026a929bc37e78484b192176c972d`;
ABI manifest SHA-256
`d9af52db69a15712231d1fce8fbb6c622196f5934718ecccbcf048d5f25b79ce`;
`ds4py check` passed with 80 bindings including Satyrn extension bindings, 58 required bindings ok, and layouts ok. The first build with only core bindings omitted the Satyrn extension probes; it was rebuilt in the Satyrn Agent environment and is the identity above. Historical blocks
on the pre-fix native library keep their recorded identities and must not be
pooled silently with fresh runs on this library.


## F4 compaction-vision fix (4f89b08)

The post-fix M-03 control F4 failed with `agent_failed` and session error
`image input requires M5 vision support` immediately after a
`clear_tool_results` compaction during Feature 3. Pydantic AI renders the
request-side `CompactionPart` as a text-only `UserPromptPart` content sequence
(`_RenderedCapabilityBody` with `TextContent` items) plus an application note.
ds4py treated any non-string `UserPromptPart.content` as image input and did
not allow canonical `CompactionPart` request parts.

ds4-py `4f89b08` adds `user_prompt_text` to flatten text-only user content and
refuses non-text media, applies it in binding validation, rendering, and save
validation, and accepts `CompactionPart` in canonical request validation.
Regression tests cover a prepared compaction request binding, adoption, and
save, and assert that images in content sequences still raise
`VisionUnsupported`. Full ds4-py suite: 3,361 passed, 23 skipped; `prek
run --all-files` passed. The F4 record stays invalid; no rerun is claimed.


## Compaction binder fixes for Superpowers skill instructions (4ee357e, 45e4cc2)

The M-03a validation smoke exposed two ds4-py binder gaps when a loaded skill
enters history:

- ds4-py `4ee357e` projects a loaded capability's `InstructionDeltaPart` as the
  rendered system prompt that Pydantic AI sends, so canonical history and the
  processed request recover the same bound key during compaction.
- ds4-py `45e4cc2` renders raw request-side `CompactionPart` summaries and
  truncations with the same framed user body and attribution note that Pydantic
  AI prepares. Without this branch, `MessageRenderer.request_segments` looped
  on the part during `after_tool_execute`.

Regression tests cover `InstructionDeltaPart` key recovery and raw
`CompactionPart` projection/rendering. Full ds4-py suite: 3,362 passed, 23
skipped; `prek run --all-files` passed. The M-03a reference archive was built
with the actual ds4-py source at `45e4cc2`; its Evals lock metadata was not
updated before the run and still named `4f89b08`. Record that distinction in
the M-03a results; do not treat the archived lock text as the installed source
identity.

## Validation-only run overrides (prompt, request, timeout)

The M-03a validation smoke ran the full four-prompt Feature case and hit the
agent 1,200-second timeout during prompt 3. Satyrn Evals `run` now accepts
three optional validation overrides: `--prompt-limit N` slices an ordered
case to its first N prompts, `--request-limit N` overrides the Satyrn Agent
request limit (default 200), and `--timeout-seconds N` overrides the agent
command timeout. The defaults are unchanged for counted runs. The request
limit changes the command digest; all three overrides are recorded in
`agent-config.json` and `configuration.runtime` on the public record.
Worker validation uses one prompt, request limit 40, and a 300-second agent
timeout. Regression tests cover the command flags, prompt slicing, override
recording, and CLI rejection of `--request-limit` for Pi.


## Goal retry-feedback projection fix (bae2371)

The M-04 MR-1 gate screen G1 failed with the compaction history bind fault after
a Goal rejection. Pydantic AI converts a `RetryFeedbackPart` with cause
`model_retry` into a `UserPromptPart` carrying the framed `<pyai:retry_feedback>`
text before a model request. ds4py projected the canonical part as
`retry-feedback`, so compaction could not recover its bound key. ds4-py
`bae2371` projects and renders canonical retry feedback as the prepared wire
prompt. Regression test covers prepared Goal retry feedback key recovery. Full
ds4-py suite: 3,364 passed, 23 skipped; `prek run --all-files` passed.


## Transient framework framing notes (c22e0a4)

The Goal retry-feedback projection fix needed one more correction. Pydantic AI
inserts a transient `_FrameworkNote` announcement before the first request
whose translated retry feedback carries a `<pyai:retry_feedback>` frame. The
canonical history keeps only the `RetryFeedbackPart`, so its projection must
ignore `_FrameworkAdded` parts and match the prepared prompt. ds4-py `c22e0a4`
adds that projection rule with a regression test using a model that announces
framing notes. Full ds4-py suite: 3,364 passed, 23 skipped; `prek
run --all-files` passed.


## Cleared tool-results note recovery (a3bc941)

The fixed-stack control slot C1 failed at compaction after Pydantic AI Harness
`ClearToolResults` rewrote its truncation `CompactionPart` with a changed
cleared-result count. That in-place rewrite drops the request metadata key;
the binder could not recover the previous bound key, so `plan_tail` reported
a missing bound record. ds4-py `a3bc941` normalizes the cleared-results note
when matching unkeyed candidates and keeps the bound key; regression test
covers `plan_tail` after the count changes. Full ds4-py suite: 3,365 passed,
23 skipped; `prek run --all-files` passed.


## Acceptance project Python and host retry budget (25b9154)

The cleared-note screen 2 gate slot exposed two acceptance-gate runtime faults:

- Acceptance commands resolved `{python}` to the agent interpreter, which has no
  `pytest` because the worker uses `uv sync --no-dev`. The seeded project
  environment in `UV_PROJECT_ENVIRONMENT` owns the case test dependencies; the
  gate now runs acceptance checks with that interpreter when available.
- Pax runs the host agent with one output retry, while the stock agent allowed
  two. Goal exhaustion now checks the actual error retry budget and still
  requires every retry cause to be a Goal rejection, so a bounded Pax rejection
  records `goal_exhausted` instead of an invalid `agent_failed`.

Regression tests cover project Python selection and one-retry Goal exhaustion.
Agent suite: 915 passed, 35 skipped; `prek run --all-files` passed.


## Bound merged request recovery (1d17b2b)

The cleared-note screen 2 control exposed another compaction-binder interaction
with `ClearToolResults`. Pydantic AI can bind a processed merged request while
a later canonical history keeps the source requests separate; the missing bound
key then failed `plan_tail`. ds4-py `1d17b2b` rejoins that exact separated run
to the bound request by part projection, and applies cleared-note recovery
when keying normal requests too. Regression tests cover separate-history
recovery and repeated cleared-note count changes. Full ds4-py suite: 3,366
passed, 23 skipped; `prek run --all-files` passed.


## MR-2 loop detector enablement (e895aa9)

The minimal Pax launcher loaded only `ds4`, so the built-in Harness
`DetectLoops` nudge plugin and the `ClearToolResults`-equipped Coder agent ran
without the call-based loop checks. ds4-py `e895aa9` adds `-x detect_loops` to
the minimal Pax arguments. The capability keeps its default nudge action and
call thresholds (`repeated_result=3`, `repeated_call=5`, `alternating_calls=3`,
`window=10`) and its existing thinking-only stream channels. Launcher test
updated; ds4-py suite 3,366 passed, 23 skipped; `prek run --all-files` passed.


## Omit workspace symlinks from verifier snapshots

The M-04 confirmation gate slot G3 created a full Python virtual environment
in the workspace, which includes a `venv/bin/python` symbolic link. The
verifier workspace copy rejected the link, turning a trial with a hidden-grade
submission into `grader_failed`. The trusted copy now omits symlinks without
following them; hidden grader data remains outside the workspace and layout
reporting still records agent-created links. Regression tests cover parent and
file links, the verifier snapshot, and the AgentClinic verifier tree. Full
Evals suite: 942 passed, 28 skipped, 98 subtests passed; `prek run --all-files`
passed.


## MR-2 loop detector toggle (2fcaff0)

The MR-2 screen needs a matched control and treatment from one archive. ds4-py
`2fcaff0` keeps `-x detect_loops` enabled by default in the minimal Pax
launcher and omits it when `DS4_PAX_DETECT_LOOPS` is `0`, `false`, `no`, or
`off`. Launcher tests cover both settings. Full ds4-py suite: 3,366 passed,
23 skipped; `prek run --all-files` passed.


## Bound merge recovery with stale keys (f1e3bc9)

A control slot in MR-2 screen 3 failed compaction after 172 turns with a missing
bound key. The bound-merge recovery now accepts a separated run whose opening
request carries a stale non-record key, while still excluding active bound
keys. Regression test covers stale keys; full ds4-py suite: 3,367 passed, 23
skipped; `prek run --all-files` passed.


## Instruction capability nudge projection (4fd49a8)

The MR-2 screen 4 failures were caused by the `detect_loops.nudge` loop
capability part. Pydantic renders a conversation-scoped instruction capability
part as a `SystemPromptPart` and merges the request carrying it into the
previous tool-return request. The canonical history keeps the nudge request
separate. ds4-py `4fd49a8` projects instruction-voice capability parts as
`system-prompt`, so the binder rejoins the separate requests and keeps the
bound key. Regression test runs a repeating tool call through `DetectLoops`,
checks the `LoopNudgePart`, and compacts. Full ds4-py suite: 3,368 passed, 23
skipped; `prek run --all-files` passed. Evals now forwards
`DS4_PAX_DETECT_LOOPS` into the agent sandbox so the MR-2 control toggle works.
