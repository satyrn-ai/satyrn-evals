# Eval harness

- Status: implemented
- Date: 2026-12-13

## Purpose

This design states how the repository ships its first eval harness. The
harness holds one engine (Pydantic Evals), one sandbox (Nono), one case (the
AgentClinic home page), the public trial record, and the run capture metrics.

The design implements [issue #20](https://github.com/satyrn-ai/satyrn-evals/issues/20).
It follows [ADR 0002](../adr/0002-pydantic-evals-engine-nono-sandbox.md) and
[the case format design](2026-12-13-eval-case-format-design.md).

It closes the two gaps that the three-engine comparison did not close:

1. A case loader and a registry.
2. A fixture proof that needs no model.

It also states the type rules for the package. Every module obeys these rules.
The rules are part of the design because the public record is a contract that
must not drift from its schema.

## Current state

The code that this design keeps lives in `spikes/` on the comparison branch.
That branch does not merge.

| Piece | Where it lives | Lines |
| --- | --- | --- |
| Nine runtime modules, from `attempt.py` to `recorded_session.py` | `spikes/2026-12-10-agentclinic-three-engine/agentclinic/` | 1,034 |
| Pydantic entry point | same directory, `pydantic_engine.py` | 93 |
| AgentClinic task and baselines | same directory, `suite/` | 1,695 |
| Sandbox core | `spikes/shared/satyrn_sandbox/`, without `qualify.py`, `harbor_agent.py`, `harbor_environment.py`, and `harbor_paths.py`, but with `task.schema.json` | 1,391 |
| Nono provider | `spikes/shared/satyrn_nono/`, without `harbor_environment.py` | 705 |
| Tests for the kept modules | both test directories | 3,004 across 18 files, with the behaviour matrix |

The counts come from `wc -l` on `origin/m3-eval-framework`. Measure them again
before you cite them in a later record.

The code has no distribution. There is no `pyproject.toml` at the repository
root, no package name, no entry point, and no static type check.

Two kept modules are replaced rather than moved. `agentclinic/task.py` loads
`task.json` and prepares the workspace, and `agentclinic/qualify.py` qualifies a
grader. `cases/loader.py` and `cases/fixture.py` do those jobs against a case
directory. The behaviour that their tests prove moves with them.

Three parts of the kept code do not fit the case layer yet:

1. `attempt.py` holds `TASK_ID` and `MODEL` as module constants, and it reads
   `task.json` at import time. It is not a case consumer.
2. The public record holds no metrics block. The metrics extractor writes a
   separate dictionary.
3. `suite/grader/canary` holds a marker string that no code reads.

## Decisions this design records

The issue leaves five questions open. This design answers them.

| Question | Decision | Reason |
| --- | --- | --- |
| Package layout | One distribution, `satyrn_evals`, with a `src/` tree | 0.1a5 publishes once. The sandbox and the agent stay internal. |
| Case location | `cases/` at the repository root | The case is the artifact that a contributor authors. It does not belong below a package directory. |
| Schema version | Bump `schema_version` from 3 to 4 | The case id replaces `task`. The record gains `case_sha256` and `metrics`. Both provider enums narrow to the engine and the sandbox that ship. |
| `recorded_session.py` | It ships | It holds the session-to-case converter, and the case format names conversion as a scripted step. The pull request must state that no real session exercised it. |
| Python and tooling | Python 3.14 with `uv`, `basedpyright` in strict mode, and `ruff` with the annotation rules | The spike ran on 3.14. `basedpyright` installs from PyPI with `uv`, so the check needs no Node runtime. |

The type checker choice is the call of this design. The alternative is `mypy`
in strict mode with the Pydantic plugin. A later change of checker is a
configuration change, because the rules below do not name a checker.

## Package layout

```text
pyproject.toml
src/satyrn_evals/
├── __init__.py
├── SOURCE.json  pi-models.template.json
├── cli.py
├── runtime/
│   ├── attempt.py  engine.py  sandbox.py  grade.py  verifier.py
│   ├── record.py   record.schema.json
│   ├── metrics.py  trajectory.py  config.py  json.py
│   ├── recorded_session.py
├── cases/
│   ├── model.py  registry.py  loader.py  fixture.py
│   └── case.schema.json
├── sandbox/
│   ├── contract.py  provider.py  process.py   profile.py
│   ├── agent.py     pi_config.py  inference.py hardware.py
│   ├── evidence.py  transfer.py  pinned.py
│   ├── fields.py    loopback.py  toolchain.py
└── nono/
    ├── provider.py  launcher.py  process.py
    ├── cgroup.py  profile.py  worker.py
cases/
├── manifest.json
└── agentclinic-01-home-page/
    ├── case.yaml  instruction.md  provenance.json
    ├── workspace/  grader/  baseline/known-good/  baseline/known-broken/
tests/
├── conftest.py  test_cli.py
└── cases/
```

Fence, Harbor, the custom runner, and the comparison harness do not move. They
stay in the comparison branch.

## Type rules

The package uses types to make the public contract explicit and to move faults
from the run to the type check. These rules apply to every module.

1. Annotate every function, method, and module constant. Do not rely on
   inferred return types in the public surface.
2. Do not use `Any` in a signature. The data boundary has one alias for
   untyped data. That alias is `JsonValue`. One function per authored file
   reads the file and returns `JsonValue`, whether the file holds JSON or
   YAML. A Pydantic model then owns the data.
3. Use a Pydantic model for every file that a contributor authors or the
   package writes: `CaseSpec`, `Provenance`, `Manifest`, `ManifestEntry`, and
   `PublicRecord`. The model is the schema source, and it validates at the
   boundary.
4. Use a frozen dataclass for a runtime value that no file holds:
   `LoadedCase`, `ProofResult`, `CheckResult`. `Attempt` is the one mutable
   value, because the stages write to it and this cycle does not make them
   pure. Its untyped fields become models: `GradeBlock`, `SandboxMetadata`,
   and `ErrorBlock`.
5. Use a union with `Literal["missing"]` for a value that a source can omit.
   `0` is a measurement, and `None` says nothing. The alias is
   `Measured[T]`. The union makes the rule visible in the type.
6. Use an `Annotated` type for a value that carries a rule. `CaseId` carries
   the directory name pattern, and `Sha256Hex` carries a content hash.
   `RelativePosixPath` carries a path inside a case.
7. Use a `Protocol` for a provider interface. Do not use inheritance for the
   interface.
8. Parse a trace event into a discriminated union on the `type` field. The
   parser returns `TraceEvent`. It does not return `dict[str, Any]`.
9. Run the type check in strict mode with `reportAny` and
   `reportExplicitAny` enabled. Run `ruff` with the `ANN` rule set. A module
   that must read untyped data can turn off one rule for one function, and the
   comment states why.
10. Generate a committed schema from its model. A test compares the committed
    file with the model output, so the file cannot drift. The file exists for
    editors and for review, and no command reads it.

The rule for a value that a source can omit applies to every field that a
source can omit, not only to a whole block:

```python
type Measured[T] = T | Literal["missing"]

class TokenCounts(BaseModel):
    input: int
    output: int
    total: int

class TokenRate(BaseModel):
    requests: int
    output_median: Measured[float]
    prompt_median: Measured[float]

class BudgetPeak(BaseModel):
    peak_prompt_tokens: int
    window: int
    fraction: float

class Compactions(BaseModel):
    count: Measured[int]
    exercised: Measured[bool]

type TraceState = Literal["measured", "missing", "corrupt"]

class RunMetrics(BaseModel):
    trace: TraceState = "missing"
    turns: Measured[int]
    tool_calls: Measured[int]
    failed_tool_calls: Measured[int]
    tokens: Measured[TokenCounts]
    tokens_per_second: Measured[TokenRate]
    budget: Measured[BudgetPeak]
    compactions: Compactions
```

The trace is the source that can go absent as a whole. When the trial holds no
trace, `turns`, `tool_calls`, `failed_tool_calls`, and `tokens` report
`missing`, and both `compactions` fields report `missing`. The record still
writes. The spike writes `false` for `exercised` in that case, and this design
does not, because nothing is known about a trace that does not exist.
The inference log can hold one rate form and not the other, so each rate field
carries its own `Measured` union.

`trace` names the state of the trace source. `measured` names a trace that the
harness read. `missing` names a trace that does not exist, or that the harness
does not trust. `corrupt` names a trace that exists and cannot be read, because
it holds a malformed line before its partial final line. A reader of the record
can then tell an absent trace from an unreadable one. The field has a default,
so a record that a v4 harness wrote before the field existed still reads. Such
a record reports `missing`, which claims neither a measurement nor a corruption.

## The case layer

The case format design states the directory and the files. This design adds
the code that reads them, and it adds the `known_broken_check` field to
`expected_output`.

### The case record

`task.json` does not move. `case.yaml` replaces it.

```yaml
id: agentclinic-01-home-page
title: The home page renders with an HTML5 document
inputs:
  instruction: instruction.md
  workspace: workspace
sandbox:
  hardware: local-gpu
  network: loopback-only
  artifacts: [workspace]
  toolchains: [pi, python, llama.cpp]
expected_output:
  checks:
    - grader_tests/test_phase1_home.py::test_home_has_html5_doctype
    - grader_tests/test_phase1_home.py::test_home_html_element_declares_english_language
  known_broken_check: grader_tests/test_phase1_home.py::test_home_html_element_declares_english_language
metadata:
  tags: [web, templating]
  source: provenance.json
```

The example holds two of the fourteen checks of the current case. The
[case format design](2026-12-13-eval-case-format-design.md#the-current-case)
states the full check list and the grading behavior, and it is the
documentation authority for the case. `case.yaml` and `cases/manifest.json`
stay the authority for the values that a trial reads.

Rules:

1. The case id is the directory name. It uses lower case, digits, and hyphens.
   The spike id `satyrn/mellum-agentclinic-easy-phase1` does not fit that
   pattern, and the directory name replaces it.
2. `expected_output.checks` holds pytest node ids. The grader reports node ids
   and `build_check_results` looks them up by node id, so a bare function name
   does not match. The case record is the loader and proof authority.
   `grader/expected.json` is the copied review and reference input, and the
   real-case test checks that it equals the case record.
   `expected_output.known_broken_check` names the one check that the
   known-broken baseline must fail. It must be a member of
   `expected_output.checks`.
3. `sandbox` holds the declaration that `task.json` held. The host profile
   says which toolchains the host has, and the trial compares the case list
   with it before the agent starts. A case that needs a toolchain that the host
   profile lacks stops at the `preflight` stage. The case states what it needs,
   and the host profile states what exists. The `network` value records the
   policy that the case needs, and it is `Literal["loopback-only", "open"]`. The
   phase fixes the policy that the provider builds. The preflight compares the
   declared policy with the phase policy, and a mismatch stops the trial. A case
   cannot widen its own sandbox.
4. The case sets no time limit. The agent timeout is a field of `AgentSpec`,
   and the grader timeout is a module constant. A case that could set either
   one would need a reader, and this slice has none.
5. The other files below the case directory have fixed paths, so the record
   names none of them: `grader/expected.json`, `grader/layout.json`,
   `grader/test_<name>.py`, `grader/_contract.py`, `grader/__init__.py`,
   `grader/canary`, `baseline/known-good/`, and `baseline/known-broken/`. The
   layout rule keeps its fixed path because every case needs one. A field that
   always holds the same value adds no information. The grader test modules sit
   in `grader/` itself. The grader copies them into `grader_tests/`, one level
   below, so the node ids in `expected.json` keep their form.
6. `metadata` holds only `tags` and `source`. It does not accept a `model`
   field. The selected [model profile](../run-evals.md#one-case-with-two-model-profiles)
   is the one model authority for a trial. Pi addresses a model as
   `provider/model`. The local provider serves the selected model. For
   example, `qwen3.8-27b` runs as `satyrn-local/qwen3.8-27b`. A model change
   selects another model profile and does not edit the case or change the
   content hash.
7. The schema version 3 host profile holds no model field. The model profile
   names the weights, the expected weights digest, the context window, the
   output limit, and the sampling values. The model profile loader computes the
   weights digest itself and compares it with the expected digest before an
   agent or an inference server starts. A profile cannot claim weights that it
   does not hold. The
   [multi-model design](2026-12-22-multi-model-runs-design.md) states the
   model profile contract.

### The registry

The registry is the only source of the cases that a command can operate.

```python
class Registry:
    @classmethod
    def load(cls, root: Path) -> Registry: ...
    def approved(self) -> tuple[CaseId, ...]: ...
    def entry(self, case_id: CaseId) -> ManifestEntry: ...
```

`Registry.load` reads `cases/manifest.json` and makes sure that each content
hash matches the files in the case directory. A case directory that is not in
the manifest does not load, and the command stops with
`UnapprovedCaseError`. A case directory whose hash differs from the manifest
stops with `CaseDriftError`.

The hash feeds the relative posix path, one null byte, and the file bytes into
one `sha256`, file by file in sorted order. `content_hash` is the single owner
of this recipe, and `recorded_session.py` imports it instead of holding a
second copy. The digest is one value per case, so an edit to one file returns
the case to review.

### The loader

The loader turns a case directory into a Pydantic Evals `Case`. It does not
know about AgentClinic.

```python
def load_case(entry: ManifestEntry, root: Path) -> LoadedCase: ...
def build_dataset(cases: Sequence[LoadedCase]) -> Dataset[CaseInput, CaseOutput, CaseMetadata]: ...
```

`LoadedCase` holds the parsed `CaseSpec`, the resolved paths, the instruction
text, the expected check ids, and the content hash. The attempt code reads a
`LoadedCase` and no path constant.

### The fixture proof

The proof applies each baseline to a copy of the workspace. It does the grader
in the selected sandbox. It compares the result with the expected check ids. It
needs no model, no network, and no GPU.

```python
def prove(case: LoadedCase, provider: SandboxProvider) -> ProofResult: ...
```

`ProofResult` holds one `CheckResult` per expected check for each baseline, and
a `passed` value. The proof passes when all three conditions hold:

1. Every expected check passes on the known-good copy.
2. The check named by `expected_output.known_broken_check` fails on the
   known-broken copy.
3. No other check fails on the known-broken copy.

`expected_output.known_broken_check` names the one check that the known-broken
copy must fail. It must be a member of `expected_output.checks`. The real
baseline-mutation test shows that the baselines differ only in the language
attribute, and the proof test supplies the named-check evidence.

The proof also makes the canary load-bearing. The grader holds a marker
string, and the proof makes sure that the marker appears in no workspace
snapshot that the agent can read. If the case does not need that check, remove
the canary file instead of leaving it unread.

The proof and a trial build the verifier tree with the same code.
`runtime/verifier.py` owns the verifier directories, the workspace snapshot
name, the grader copy, the environment, the target resolution, and the request.
`runtime/grade.py` owns the trusted pytest config and the grader command. The
proof supplies the temporary verifier root and its log directory. A trial
supplies the trial artifacts directory. Neither caller holds a second copy of
the layout, so a proof cannot pass on a tree that a trial never builds.

## The public record

The record is the authority. The Pydantic Evals report is derived from it.

`runtime/record.py` holds the `PublicRecord` model, and it owns
`record.schema.json`. The writer moves out of `attempt.py`. The schema is
generated from the model, and a test compares the committed file with the
generated value.

The current schema version is 5. A new trial holds the selected provider
prefixed model id in `model` and adds three fields:

1. `model_sha256` holds the expected and measured weights digest.
2. `sandbox.model_profile_sha256` holds the SHA-256 digest of the selected
   model profile bytes.
3. `artifacts.model_profile` holds the relative path `model-profile.json`.

The attempt copies the selected model profile without change to
`model-profile.json` in the trial artifacts. The file retains the context
window, the output limit, and the sampling values with the record. A new record
must hold a non-empty model profile digest and a non-empty weights digest. The
[multi-model design](2026-12-22-multi-model-runs-design.md#public-record-schema-version-5)
states the change. Historical version 4 records keep their bytes. A complete
version 4 record validates against
[`record.v4.schema.json`](https://github.com/satyrn-ai/satyrn-evals/blob/main/src/satyrn_evals/runtime/record.v4.schema.json).
A reduced excerpt that omits a required field does not validate.

Version 4 differs from version 3 in three ways:

| Change | Before | After |
| --- | --- | --- |
| Case identity | `task` holds the constant `TASK_ID` | `case` holds the manifest case id |
| Case revision | absent | `case_sha256` holds the approved content hash |
| Run capture | absent | `metrics` holds the run capture block |

The metrics block holds the values in acceptance criterion 4 of the issue, and
the state of the trace that gave them:

| Field | Type | Source |
| --- | --- | --- |
| `trace` | `TraceState` | Agent trace |
| `turns` | `Measured[int]` | Agent trace |
| `tool_calls` | `Measured[int]` | Agent trace |
| `failed_tool_calls` | `Measured[int]` | Agent trace |
| `tokens` | `Measured[TokenCounts]` | Agent trace |
| `tokens_per_second` | `Measured[TokenRate]` | Inference log, else agent trace |
| `budget` | `Measured[BudgetPeak]` | Inference log, else agent trace |
| `compactions` | `Compactions` | Agent trace |

A source that does not hold a value reports `missing`. No field reports `0`
for a value that no source holds.

The agent trace may hold `token_rate` (`requests`, `output_median`,
`prompt_median`) and `budget_peak` (`peak_prompt_tokens`, `window`) JSON Lines
events. If the trace holds more than one `token_rate` event, the first one
defines the run rate. If the trace holds more than one `budget_peak` event, the
largest `peak_prompt_tokens` wins. `window` must be positive. An inference log
takes precedence over trace events. A `token_rate` or `budget_peak` event with a
missing or invalid field is ignored and does not make the trace corrupt.

The record holds `metrics.trace` as `measured`, `missing`, or `corrupt`. A
blank or partial final trace line is allowed. A malformed terminated final
line, a blank non-final line, an undecodable trace, and a read fault make the
trace `corrupt` and every trace-derived metric `missing`. The record still
writes, and an independent inference-log reader is not hidden.

For a budget that comes from an inference log, `budget.window` is the context
window of the selected model. The selected model profile owns it, and the
example Qwen profile uses 32768. The code holds no second copy of the window,
so the fraction names the real headroom. For a budget that comes from the
agent trace, `budget.window` is the positive `window` value of the
`budget_peak` event. A historical record holds the 32000 value that a
constant named at that time. Such a record stays as the run wrote it.

The version 4 note above and these five items are the full list of the version
4 public changes:

1. `checks` stays an object keyed by the check node id, and each value holds a
   `status` and an `exit_code`. The internal `CheckResult` tuple serializes to
   that object.
2. `error` stays an optional block with a `stage` and a `message`, and it
   becomes the `ErrorBlock` model. The stage set holds `preflight`, `hardware`,
   `proxy`, `agent`, `verifier`, `cleanup`, `stopped`, and `engine`. `proxy`
   names the process that the agent phase serves through, so an operator does
   not read a proxy fault as a host or a GPU fault.
3. `engine` narrows from the three comparison engines to
   `Literal["pydantic-evals"]`, because one engine ships.
4. `sandbox.provider` narrows from `fence` and `nono` to `Literal["nono"]`.
5. The kept `test_public_schema.py` moves to the top-level `tests/`, and it changes
   for the version, the case identity, and the one provider that it accepts.

### Outcome reasons and command diagnostics

`outcome_reason` is an optional field of schema version 5. Its value is
`timeout`, `parser_error`, `request_limit`, or `null`. A record from an older
version 5 writer has no `outcome_reason` key and reads as `null`.

When the command deadline expires, the Nono command runner keeps exit code
`124` even if command cleanup records a fault. It sets
`CommandResult.timed_out` to `True` for that timeout and keeps the cleanup
diagnostic in `CommandResult.cleanup_error`. Sequence merges keep
`timed_out` from every command in the sequence.

The trial maps the agent command result to these outcomes:

- Agent deadline timeout: The record has `status: stopped`,
  `outcome_reason: timeout`, and `mechanical_status: invalid`. The `error`
  block has `stage: stopped` and the timeout diagnostic. If command cleanup
  also recorded a fault, `error.message` also holds the cleanup diagnostic.
  A later sandbox close fault does not replace this timeout `error` block.
- Model parser error: The agent exits 1 with no command cleanup fault and
  writes `model response ended with parser_error` to `agent.stderr.log`.
  The record then has `status: agent_failed`, `outcome_reason: parser_error`,
  and `mechanical_status: valid`. The `error` block has `stage: agent` and
  the stderr line. A parser error is a model outcome and not a harness fault.
- Request budget exhaustion: The agent exits 1 with no command cleanup fault
  and writes `exceed the request_limit of` to `agent.stderr.log`. The record
  then has `status: agent_failed`, `outcome_reason: request_limit`, and
  `mechanical_status: valid`. The `error` block has `stage: agent` and the
  stderr line.
- Non-timeout command cleanup fault: The agent command result carries
  `cleanup_error` with no `error_stage`, and the command did not time out.
  The record has `status: sandbox_failed`, `mechanical_status: invalid`, and
  `outcome_reason: null`. The `error` block has `stage: cleanup` and the
  cleanup diagnostic.

Mechanical validity for a parser error or request-limit exit still requires
every expected grader check, a non-infrastructure check exit, and complete
sandbox cleanup. If one of these conditions fails, the record reports
`mechanical_status: invalid`. An exit 1 without either stderr marker keeps
`outcome_reason: null` and `mechanical_status: invalid`.

## Runtime changes

`runtime/attempt.py` becomes a case consumer:

1. `TASK_ID` and `MODEL` are removed. The case id comes from the registry, and
   the model comes from the selected model profile.
2. `prepare_attempt` takes a `LoadedCase`.
3. The record writer moves to `runtime/record.py`.
4. The workspace and the artifacts go below one run root. The caller supplies
   the run root as an argument, and the command line gives it a default of
   `runs/`. The package holds no module constant for it.

Command cleanup uses one platform backend. Linux owns the cgroup v2 and pidfd
path. macOS owns the Darwin process cleanup path, which tracks the worker
process tree with Mach task-name ports and audit tokens. The
[Darwin command cleanup design](2026-12-23-darwin-command-cleanup-design.md)
defines the macOS backend, its preflight, and its `launchd` reparent limit.

The selected `ModelProfile` crosses the engine and sandbox interfaces. The
engine, the attempt, the sandbox, and the provider hold no second read of the
model selection from the case or from global settings.

`runtime/config.py` holds `EngineConfig` and reads no host profile. The host
profile and the model profile arrive as arguments to `evaluate`, and the
command line requires them through `--host-profile` and `--model-profile`. The
[host profile example](../host-profile.example.json) and the
[model profile example](../model-profile.example.json) show the fields that
each profile holds. The default path that pointed at `spikes/shared` is gone.
`load_model_profile` computes the weights digest and compares it with the
digest in the model profile. `load_host_profile` reads no model field and
refuses a schema version 2 host profile. The rules are in the case layer
section above.

The agent phase copies one prepared Python environment into the trial when the
workspace holds a `uv.lock`. The sandbox has no package index, so the host
builds the environment and the trial copies it. The cache key holds the lock
file digest, the Python interpreter, and the approved case hash. The case hash
is part of the key because two cases can name the same lock and interpreter. A
repeated attempt of one case reuses the entry. The build goes to a unique
sibling directory, and `os.replace` publishes it in one step after the copy is
complete. A failed or interrupted copy therefore leaves no partial entry that a
later trial would trust.

The provider set narrows. `ProviderName` becomes `Literal["nono"]`, and
`create_provider` loses the Fence branch. The `SandboxProvider` protocol stays,
so a second provider is an addition and not a change.

The command cleanup backend selects the platform. On Linux, each Nono command
has one host-owned cgroup v2 directory below the runner's current cgroup
directory. The worker joins that cgroup before it starts a child. On normal
completion, timeout, and cancellation, the runner stops the command tree with
the kernel cgroup `cgroup.kill` file, waits until the cgroup is empty, and
removes the directory. A descendant that calls `setsid` stays in the cgroup and
receives the kill. The runner signals the worker through a pidfd that it opened
for that worker. If a start fails before the pidfd is open, cleanup signals the
live subprocess handle before the kernel can reuse its numeric process ID. It
does not scan `/proc` and it does not signal a recorded numeric process group or
session. Cleanup runs through one shielded finalizer, so a cancellation during
cleanup does not skip the kill, wait, or removal. A failed start removes the
partial cgroup and stops any worker that started.

On macOS, the runner tracks the worker process tree with Mach task-name ports
and audit tokens. It stops the worker and its descendants through the token
signal, waits until every tracked task-name port is dead, and releases the
ports. The macOS tracker finds a `setsid` descendant that keeps a parent link
to a live tracked process. It cannot find a process that double-forks and
reparents to `launchd` before the tracker finds it. The Linux cgroup path does
not have this limit because the kernel keeps the process in the cgroup. The
[Darwin command cleanup design](2026-12-23-darwin-command-cleanup-design.md)
states the macOS stop sequence and the limit.

The preflight selects the same platform split. The Linux preflight requires
cgroup v2 with `cgroup.kill`, a writable delegated cgroup directory, and pidfd
support. It opens and closes a pidfd for its own process. It creates a probe
cgroup, kills it, and removes it. It removes the probe cgroup even when the kill
fails. The macOS preflight starts one short helper process and makes sure that
the host can find it, stop it, kill it, wait for its task-name port, and release
the port. If a requirement is absent, the preflight fails with `Safe command
cleanup requires ...` before it starts a command. The runner also fails with
the same error when it cannot create or own the command cleanup backend.

## Command line

One entry point, `satyrn-evals`, with four subcommands:

| Command | Effect | Exit code |
| --- | --- | --- |
| `satyrn-evals host-profile --output <path>` | Writes a schema version 3 host profile from the devenv toolchain fragment. It does not read model weights | 0 on success, 1 on a fault |
| `satyrn-evals model-profile --model-id <id> --model-path <path> --context-window <n> --output <path> [sampling options] [--model-sha256 <digest>]` | Measures the local weights and writes a schema version 1 model profile | 0 on success, 1 on a fault |
| `satyrn-evals qualify --case agentclinic-01-home-page --host-profile <path>` | Does the fixture proof and the grader check in the sandbox | 0 on pass, 1 on a fault |
| `satyrn-evals run --case agentclinic-01-home-page --provider nono --host-profile <path> --model-profile <path> [--runs N]` | Builds the dataset and calls `Dataset.evaluate` for each trial | 0 only when every trial is mechanically valid, 1 on a mechanical fault |

`qualify` requires `--host-profile` and stays model-free. `run` requires both
`--host-profile` and `--model-profile`. The `model-profile` command requires
`--model-id`, `--model-path`, `--context-window`, and `--output`.
`--model-sha256` is an optional expected digest. The four generic sampling
defaults are 4096 output tokens, seed 1, temperature 0, and top-p 1. The
[multi-model design](2026-12-22-multi-model-runs-design.md#commands) and the
[explicit model profile design](2026-12-24-explicit-model-profile-design.md)
state each command form.

The `run` subcommand writes one or more public records, one for each trial,
below the run root. It prints the path of each record as one JSON line on
standard output. `--runs` gives the number of independent trials for the case.
The default is 1. The command line refuses 0 and negative values. The engine
passes the run count to `Dataset.evaluate` through `repeat`, with
`max_concurrency=1` and `progress=False`. The exit code is 0 only when every
trial is mechanically valid.

## Testing

The [Testing Value Gate](https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md)
decides each test. The kept tests prove behaviour that this work does not
change. They move with the code, and four kinds of edit are allowed, and the
plan lists every instance of each:

1. The import paths.
2. The reads and the narrowed helpers that the new runtime types need.
3. The deletion of a case that names a provider other than Nono, and the
   rewrite of a helper that named one.
4. The deletion of a case whose subject does not ship. The plan names every
   one: the v3 evidence records, the trajectory verdict, `test_profile.py`,
   `test_qualify.py`, `test_pydantic_engine.py`, `test_async_pydantic.py`, the
   module `test_config.py`, and
   `test_expected_ids_are_the_four_phase_one_checks`.

| New test | The test proves |
| --- | --- |
| Loader builds a case from a directory | The manifest, the case record, and the paths agree |
| Registry refuses an unapproved case | An edited case does not run on old evidence |
| Registry refuses a case whose hash drifted | The content hash is load-bearing |
| Fixture proof passes on known-good and fails one check on known-broken | The grader is honest before a model runs |
| Committed schema equals the generated schema | The record model and the schema cannot drift |
| Missing metric source reports `missing` (kept tests) | `test_an_absent_inference_log_is_missing_not_zero` and `test_reports_missing_when_the_trial_holds_no_trace` keep `0` and `missing` different, including both `compactions` fields, which this design changes from `false` to `missing` |
| A mechanical fault stops the command with exit code 1 | A fault does not pass as a valid trial |

The plan also names unit tests inside each task. They pass the same gate, and
this table records the tests that prove behaviour. A unit test that only
restates a model is not written.

These items need direct verification, and they get no new test:

1. The command line help. Operate `satyrn-evals --help` and the help of each
   subcommand.
2. The Nono behaviour rows. Run the command in Task 11 Step 3, with
   `SATYRN_HOST_PROFILE` and `SATYRN_REAL_NONO=1`. Without those two variables
   the rows skip, and a skip is not a pass.
3. The type check and the lint. `uv run basedpyright` and `uv run ruff check .`
   report them.
4. The absence of Fence and Harbor code. `git grep` reports it.

## Risks

1. The strict type check reports many faults in 3,500 lines of moved code.
   Task 2 carries a step that does that work, and Task 7 finishes the runtime
   side. Each exception is one rule turned off for one function at the data
   boundary, with a comment that states why.
2. The record rename breaks the records in the spike evidence. The version bump
   states the break, and the spike records stay in the comparison branch.
3. The case hash makes every case edit a review step. That is the intent. A
   contributor must regenerate the manifest entry after a review.
4. The fixture proof operates the grader in the sandbox provider. A provider
   fault stops the proof. This is a fault in the provider and not in the case,
   and the fault text states which one.

## Out of scope

1. Fence. It is not the decision, and it fails the macOS network row.
2. Harbor, the record conversion, and the custom runner.
3. A second coding agent. Pi is the only agent in this slice.
4. macOS host qualification evidence. The records
   `docs/research/2026-12-13-macos-metal-gate.md` and
   `docs/research/2026-12-11-nono-sandbox-qualification.md` move into this
   repository in Task 11, and they hold that evidence. The macOS provider
   constraints that ship are not out of scope: the
   [Darwin command cleanup design](2026-12-23-darwin-command-cleanup-design.md)
   and the
   [operator guide](../run-evals.md#prerequisites) state the macOS cleanup
   path, its `launchd` reparent limit, and the Linux and macOS platform split.
5. A report over several cases. One case ships.

## Consequences

1. A contributor can add a case with a directory and a manifest entry, and no
   engine code.
2. The record has one definition. The code and the schema cannot disagree
   without a failing test.
3. The engine is a wrapper. The attempt code stays the contract, and a second
   engine is an addition.
4. The package publishes as one distribution in 0.1a5.
