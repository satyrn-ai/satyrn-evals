# Eval harness implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the first eval harness. It holds one Pydantic Evals dataset over
the AgentClinic case. It also holds the typed public record with run capture
metrics, the Nono sandbox, and a model-free fixture proof.

The slice is small on purpose. It proves one path end to end.

**Architecture:** The code in `spikes/` on the comparison branch moves into one `satyrn_evals` distribution. The runtime owns the attempt and never names a case. The case layer owns the manifest, the case record, and the loader. Pydantic Evals wraps the runtime, and the public record stays the authority.

**Tech Stack:** Python 3.14, `uv`, Pydantic 2, Pydantic Evals, `nono-py`, `basedpyright` strict, `ruff`, `pytest`.

**Spec:** [docs/specs/2026-12-13-eval-harness-design.md](../../specs/2026-12-13-eval-harness-design.md)

- Status: closed

**Spec dependency:** The spec cites [ADR 0002](../../adr/0002-pydantic-evals-engine-nono-sandbox.md), which is in pull request #21. Merge #21 before the harness pull request, or rebase the branch on it. The pull request #31 case layer supplies the case record, and the [case format design](../../specs/2026-12-13-eval-case-format-design.md) is in pull request #32.

## Global Constraints

- Python `>=3.14`. Every module starts with `from __future__ import annotations` or a bare import block in 3.14 style. Annotate every function and method.
- `Any` does not appear in a signature. The only untyped data alias is `JsonValue` in `satyrn_evals/runtime/json.py`.
- A value that a source can omit is `Measured[T] = T | Literal["missing"]`. Never `None`. Never `0`.
- Pydantic model for authored or written files. Frozen dataclass for a runtime value. `Protocol` for a provider interface.
- `basedpyright` runs in strict mode with `reportAny` and `reportExplicitAny`. `ruff` runs with the `ANN` rule set.
- A committed schema is generated from its model. A test compares the two.
- `ProviderName` is `Literal["nono"]`. No Fence code. No Harbor code.
- `satyrn-evals` is the only entry point. Cases live in `cases/` at the repository root.
- Documentation uses ASD-STE100 Simplified Technical English, Strict mode.

## Review Focus

- A case that is edited after approval must not operate on its old evidence. The registry refuses it, and the message names the case and the two hashes.
- A trial whose trace lacks the inference log must report `tokens_per_second: "missing"`. It must not report `0`, and it must not fail the record.
- A known-broken baseline that fails two checks must fail the fixture proof. It must not pass because the named check failed.
- The grader must not be reachable from the agent workspace. The canary check states this.
- A record whose case id is absent from the manifest must not be written.

---

### Task 1: Scaffold the distribution and the check suite

**Files:**
- Create: `pyproject.toml`, `src/satyrn_evals/__init__.py`, `src/satyrn_evals/runtime/__init__.py`, `src/satyrn_evals/cases/__init__.py`, `src/satyrn_evals/sandbox/__init__.py`, `src/satyrn_evals/nono/__init__.py`, `src/satyrn_evals/runtime/json.py`, `tests/__init__.py`, `tests/conftest.py`
- Create: `uv.lock` (generated)

**Interfaces:**
- Produces: `satyrn_evals.runtime.json.JsonValue`, and the import roots that every later task uses.

- [ ] **Step 1: Write `pyproject.toml`**

```toml
[project]
name = "satyrn_evals"
version = "0.1.0a5"
requires-python = ">=3.14"
dependencies = ["pydantic>=2.14", "pydantic-evals>=2.81", "nono-py>=0.16", "pyyaml>=6.0"]

[project.scripts]
satyrn-evals = "satyrn_evals.cli:main"

[dependency-groups]
dev = ["pytest>=8.4", "basedpyright>=1.31", "ruff>=0.13", "jsonschema>=4.26"]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/satyrn_evals"]

[tool.basedpyright]
typeCheckingMode = "strict"
reportAny = "error"
reportExplicitAny = "error"
include = ["src", "tests"]

[tool.ruff]
line-length = 88
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "ANN", "RUF"]
```

- [ ] **Step 2: Read one JSON file by hand**

The Testing Value Gate rejects a test for a one-line wrapper, so this step uses
a direct check instead of a test.

Write the probe file first, in a command that imports nothing from the package:

```bash
python3 -c "from pathlib import Path; Path('/tmp/probe.json').write_text('{\"a\": [1, \"b\", null]}')"
uv run python -c "from pathlib import Path; from satyrn_evals.runtime.json import read_json; print(read_json(Path('/tmp/probe.json')))"
```

Expected: `{'a': [1, 'b', None]}`. Before Step 3 the second command fails with
`ModuleNotFoundError: No module named 'satyrn_evals'`.

- [ ] **Step 3: Write `json.py` and the host-profile fixture**

`tests/conftest.py` holds one fixture. It writes a host profile with absolute
paths and a model hash. The command-line tests pass `--host-profile` with it,
so they need no real host.

```python
"""The one alias for untyped JSON data, and the one function that reads it."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

type JsonValue = (
    None | bool | int | float | str | list["JsonValue"] | dict[str, "JsonValue"]
)


def read_json(path: Path) -> JsonValue:
    """Read one JSON file without a schema. A model owns the data after this call."""
    # json.loads returns Any. This cast is the one place where untyped data
    # enters the package, and this comment is the exception that rule 2 allows.
    return cast("JsonValue", json.loads(path.read_text()))
```

- [ ] **Step 4: Run the direct check, the type check, and the lint**

Run: `uv sync`
Run: `uv run python -c "from pathlib import Path; from satyrn_evals.runtime.json import read_json; print(read_json(Path('/tmp/probe.json')))"`. Expected PASS, with `{'a': [1, 'b', None]}`
Run: `uv run basedpyright`. Expected `0 errors`
Run: `uv run ruff check .`. Expected `All checks passed!`

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml uv.lock src tests
git commit -m "build: scaffold the satyrn_evals distribution"
```

---

### Task 2: Move the sandbox core and the Nono provider

**Files:**
- Create: `src/satyrn_evals/sandbox/{contract,provider,process,profile,agent,pi_config,inference,hardware,evidence,transfer}.py`, `src/satyrn_evals/nono/{provider,launcher,process,cgroup,profile,worker}.py`
- Create: `tests/{behavior_matrix,test_contract,test_provider,test_process,test_agent,test_inference,test_transfer,test_pi_config,test_nono_cgroup,test_nono_process,test_nono_profile,test_nono_integration}.py`
- Modify: every import of `satyrn_sandbox` and `satyrn_nono`
- Do not copy: `harbor_agent.py`, `harbor_environment.py`, `harbor_paths.py`, `nono/harbor_environment.py`, `test_fence_provider.py`, `test_fence_integration.py`, `test_harbor_agent.py`, `test_harbor_environment.py`

**Interfaces:**
- Consumes: the import roots from Task 1.
- Produces: `satyrn_evals.sandbox.contract.ProviderName == Literal["nono"]`, `HostProfile`, `SandboxProvider`, `create_provider(name: ProviderName, host: HostProfile) -> SandboxProvider`.

- [ ] **Step 1: Copy the modules and change the imports**

```bash
for name in contract provider process profile agent pi_config inference hardware evidence transfer; do
  git show "origin/m3-eval-framework:spikes/shared/satyrn_sandbox/$name.py" > "src/satyrn_evals/sandbox/$name.py"
done
for name in provider launcher process profile worker; do
  git show "origin/m3-eval-framework:spikes/shared/satyrn_nono/$name.py" > "src/satyrn_evals/nono/$name.py"
done
```

The review fix replaces the spike process-group helper with `nono/cgroup.py`.
The runner creates one host-owned cgroup v2 directory for each command and does
not read a process-group file.

Replace `satyrn_sandbox` with `satyrn_evals.sandbox` and `satyrn_nono` with
`satyrn_evals.nono` in each import.

Three modules read a data file one level above their own directory, so copy both
files to the package root and keep the `parents[1]` reads:

```bash
git show "origin/m3-eval-framework:spikes/shared/SOURCE.json" > src/satyrn_evals/SOURCE.json
git show "origin/m3-eval-framework:spikes/shared/pi-models.template.json" > src/satyrn_evals/pi-models.template.json
git show "origin/m3-eval-framework:spikes/shared/host-profile.example.json" > docs/host-profile.example.json
```

`SOURCE.json` holds a `fence` block. Delete that block and keep the `nono`
block, because Fence does not ship and the absent-code search must stay empty
under `src`.

The file also holds an absolute model path from the host that made the spike.
Replace it with `null`, because the host profile supplies the model path. Two modules read this file with the same code, so give them one
helper in `satyrn_evals/sandbox/pinned.py`.

Three sites are not imports, and a blanket string replacement breaks them:

1. `nono/process.py` sets `PYTHONPATH` to the parent of the package and runs
   `-m satyrn_nono.worker`. Set `PYTHONPATH` to the parent of `satyrn_evals`
   (`parents[2]` after the move) and run `-m satyrn_evals.nono.worker`.
2. `nono/worker.py` builds a scratch package directory named `satyrn_nono`,
   because a module name cannot contain a dot. Build
   `runtime/satyrn_evals/nono/` with an `__init__.py` at each level, copy
   `launcher.py` into it, and set `PYTHONPATH=runtime`.
3. `nono/worker.py` runs `-m satyrn_nono.launcher`. Run
   `-m satyrn_evals.nono.launcher` instead.

`task.schema.json` does not move, and `load_sandbox_declaration` does not
either. `case.yaml` replaces `task.json`, and `CaseSpec.sandbox` validates the
block, so the second schema reader goes away. Delete `load_sandbox_declaration`
and the schema read from the copy. Keep `jsonschema` as a dev dependency,
because the record schema tests use it. Delete the `SandboxDeclarationTests`
cases.

`qualify.py` does not move. It is the spike qualification CLI with its own
`argparse` `main`, and nothing tests it. The behaviour matrix and the fixture
proof cover what it did, so the package keeps one entry point.

Annotate `SandboxIntegrationMixin.provider_name` as `ProviderName` in
`tests/behavior_matrix.py`, because `create_provider` takes that type.

- [ ] **Step 2: Narrow the provider set**

`contract.py`: `ProviderName = Literal["nono"]`. Move `FenceProviderConfig` out. `HostProfile.providers` becomes `dict[str, NonoProviderConfig]`, and `provider_config` returns `NonoProviderConfig`.

`provider.py`: remove the `if name == "fence"` branch. Keep the `SandboxProvider` protocol.

`contract.py`: `_load_providers` loses its `if name == "fence"` branch, its
`FenceProviderConfig` call, and its `set(raw) <= {"fence", "nono"}` guard.
The message names one provider.

- [ ] **Step 3: Copy the tests, including the behaviour matrix**

Copy the seven sandbox test modules and the three Nono test modules to the
top-level `tests/` directory. Change `from satyrn_sandbox` to
`from satyrn_evals.sandbox`, and
`from satyrn_nono` to `from satyrn_evals.nono`. The Nono tests also patch
module paths by string: `test_nono_process.py` asserts `"satyrn_nono.launcher"`
and patches `satyrn_nono.worker.*`, and `test_nono_profile.py` patches
`satyrn_nono.profile.*`. Change each of those strings too, or the patch
silently misses.

Copy `sandbox_integration.py` to `tests/behavior_matrix.py`. It is
provider neutral: it imports `satyrn_sandbox` only, and its one Fence mention
is a comment. It holds the behaviour rows in `SandboxIntegrationMixin`, and
`tests/test_nono_integration.py` subclasses it.

The comparison branch has three Nono test modules, not four, and no module
named `test_nono_behavior.py`. The new path is the mixin, not a new test
module.

Rewrite the subclass import to `from tests.behavior_matrix import`, so the
rows import after the move.

Six of the copied test modules import the excluded `satyrn_fence` package, so
the move is not a copy alone. Work this table one row at a time:

| Module | What it uses | What this task does |
| --- | --- | --- |
| `test_contract.py` | `FenceProviderConfig`, a host profile with a `fence` provider | Delete the `SandboxDeclarationTests` cases and the Fence provider-config cases |
| `test_provider.py` | `satyrn_fence.provider`, `FenceProviderConfig` | Replace with a factory test for Nono only |
| `test_process.py` | `satyrn_fence.process.CommandRequest`, `FenceProcessRunner` | Rewrite against `satyrn_evals.sandbox.process.CommandRequest` and `satyrn_evals.nono.process.NonoProcessRunner` |
| `test_profile.py` | `satyrn_fence.profile` builders and `patch("satyrn_fence.profile...")` | Do not copy. `test_nono_profile.py` covers the provider profile |
| `test_inference.py` | `FenceProviderConfig`, `FenceProcessRunner` | Rewrite against `NonoProviderConfig` and `NonoProcessRunner` |
| `test_pi_config.py`, `test_transfer.py` | `satyrn_fence` re-export shims | Change the import to `satyrn_evals.sandbox` |

Change the comment on line 247 of the copied matrix. The old text is
`# A Fence /tmp write is private; host-side trial contents must not change.` The
new text is `# A private /tmp write. Host-side trial contents must not change.`
The Fence and Harbor search has to come out empty, and a comment is not code.

`spikes/shared/tests` holds three `test_nono_*` modules, and it holds no
`test_nono_behavior.py`. An older spike at
`spikes/2026-12-11-nono-sandbox/tests/` holds a module of that name, and it
imports Fence, so it does not move either.

The mixin does not skip. It raises `RuntimeError` when `SATYRN_HOST_PROFILE` is
absent. Only the subclass skips, through `SATYRN_REAL_NONO=1`. Set both
variables before you run the rows.

Do not copy `test_fence_provider.py`, `test_fence_integration.py`,
`test_harbor_agent.py`, or `test_harbor_environment.py`.

- [ ] **Step 4: Type the boundary of the moved code**

Work through the files one at a time and fix every site. Do not trust a count
in this step, because the numbers below are a guide and not a proof.

These functions take or return a bare `dict`, or they carry an `Any`
annotation:

1. `contract.py`: `_read_object`, `_absolute_path`, `_non_empty_string`, and
   `_load_providers`.
2. `profile.py`: `write_profile`.
3. `nono/process.py`: `_worker_result`.
4. `nono/worker.py`: the returns.
5. `nono/profile.py`: the returns.
6. `inference.py`: the `payload` parameter.
7. `agent.py`: `metadata()`.
8. `pi_config.py`: the return.

Rule 1 and rule 2 ban all of them.

`json.loads` returns `Any`, and `reportAny` rejects it in a body as well as in
an annotation. The sites are in `contract.py`, `inference.py`, `pi_config.py`,
`nono/launcher.py`, `nono/process.py`, `nono/profile.py`, and
`nono/worker.py`. Send each result through `read_json`, a
`cast("JsonValue", ...)`, or a model.

Convert each `Any` and each bare `dict` to `JsonValue` or to a model from
`contract.py`. Where a boundary function needs an exception, turn off one rule
for that function and state the reason in the comment, as rule 9 allows.

- [ ] **Step 5: Run the tests and the type check**

Run: `uv run pytest tests -v`. Expected PASS, except the behaviour rows, which skip with a stated reason: they need `SATYRN_HOST_PROFILE` and `SATYRN_REAL_NONO=1`
Run: `uv run basedpyright`. Expected `0 errors`
Run: `uv run ruff check .`. Expected pass

- [ ] **Step 6: Commit**

```bash
git add src/satyrn_evals/sandbox src/satyrn_evals/nono tests
git commit -m "refactor: move the sandbox core and the Nono provider into satyrn_evals"
```

---

### Task 3: The case models, the registry, and the generated case schema

**Files:**
- Create: `src/satyrn_evals/cases/model.py`, `src/satyrn_evals/cases/registry.py`, `src/satyrn_evals/cases/case.schema.json`
- Test: `tests/cases/test_model.py`, `tests/cases/test_registry.py`

**Interfaces:**
- Consumes: `read_json` from Task 1, `SandboxProvider` from Task 2.
- Produces:
  - `CaseId = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]`, `Sha256Hex = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]`, `RelativePosixPath`
  - `CaseSpec`, `Provenance`, `Manifest`, `ManifestEntry`, `Sandbox`, `ExpectedOutput`
  - `CheckId`, `CaseInput`, `CaseMetadata`
  - `EngineName = Literal["pydantic-evals"]`
  - `Registry.load(root: Path) -> Registry`, `Registry.approved() -> tuple[CaseId, ...]`, `Registry.entry(case_id: CaseId) -> ManifestEntry`
  - `content_hash(case_dir: Path) -> Sha256Hex`, `UnapprovedCaseError`, `CaseDriftError`

- [ ] **Step 1: Write the failing tests**

```python
# tests/cases/test_registry.py
def test_registry_refuses_a_case_that_is_not_in_the_manifest(tmp_path): ...
def test_registry_refuses_a_case_whose_content_hash_drifted(tmp_path): ...
def test_registry_accepts_an_approved_case(tmp_path): ...
```

```python
# tests/cases/test_model.py
def test_generated_schema_matches_the_committed_case_schema(): ...
```

The schema-drift test already fails when a model field or a config line
changes, so a separate test for `extra="forbid"` would only restate the model.

- [ ] **Step 2: Run the tests to make sure that they fail**

Run: `uv run pytest tests/cases -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'satyrn_evals.cases.model'`

- [ ] **Step 3: Write the models**

`CaseSpec` holds `id`, `title`, `inputs`, `sandbox`, `expected_output`, and `metadata`. Set `model_config = ConfigDict(frozen=True, extra="forbid")` on each model. `Manifest` holds `cases: tuple[ManifestEntry, ...]`. `ManifestEntry` holds `id`, `sha256`, and `approved_by`.

`Inputs` holds `instruction` and `workspace`. `Metadata` holds `tags`,
`source`, and `model`, and `case.spec.metadata.model` is an attribute read.
The dependency points one way. `runtime/record.py` imports `CaseId`,
`Sha256Hex`, and `CheckId` from `cases/model.py`. `CaseOutput` is `PublicRecord`,
which Task 6 defines. `cases/loader.py` imports it under `TYPE_CHECKING`, so the
type appears only in an annotation. No cycle exists at runtime.

`Provenance` holds `source`, `commit`, and `license`, and `load_case` parses
`provenance.json` with a second reader call. A case with no provenance file
fails to load, because every case records where it came from. `Sandbox` holds
`hardware`, `network`, `artifacts`, and `toolchains`. `ExpectedOutput` holds
`checks: tuple[CheckId, ...]`.

`read_case_file(path: Path) -> JsonValue` reads `case.yaml` with
`yaml.safe_load`, and it casts once with the same comment as `read_json`. It is
the one reader of an authored YAML file, and rule 2 covers it the same way.

`content_hash` sorts the relative posix paths, and for each file it feeds the path, a null byte, and the file bytes into one `sha256`. This is the single recipe in the repository. `recorded_session.py` imports `content_hash` and keeps no copy.

- [ ] **Step 4: Write the registry**

`Registry.load` reads `manifest.json` with `read_json`, parses `Manifest`, and for each entry computes `content_hash` and raises `CaseDriftError(f"{case_id}: {approved} != {actual}")` on a mismatch. `entry` raises `UnapprovedCaseError` for an absent id.

- [ ] **Step 5: Generate the committed schema**

Add `tests/cases/test_model.py::test_generated_schema_matches_the_committed_case_schema` that compares `CaseSpec.model_json_schema()` with the committed file. Both sides return `Any`, so cast each to `dict[str, JsonValue]` and state the reason in a comment. Write the file with:

```bash
uv run python -c "import json,pathlib; from satyrn_evals.cases.model import CaseSpec; pathlib.Path('src/satyrn_evals/cases/case.schema.json').write_text(json.dumps(CaseSpec.model_json_schema(), indent=2, sort_keys=True) + '\n')"
```

- [ ] **Step 6: Run the tests, the type check, and the lint**

Run: `uv run pytest tests/cases -v`. Expected PASS
Run: `uv run basedpyright` and `uv run ruff check .`. Expected pass

- [ ] **Step 7: Commit**

```bash
git add src/satyrn_evals/cases tests/cases
git commit -m "feat(cases): define the case model and the registry"
```

---

### Task 4: The case loader and the dataset

**Files:**
- Create: `src/satyrn_evals/cases/loader.py`, `tests/cases/conftest.py`
- Test: `tests/cases/test_loader.py`

**Interfaces:**
- Consumes: `CaseSpec`, `Registry`, `ManifestEntry`.
- Produces: `LoadedCase`, `load_case(entry: ManifestEntry, root: Path) -> LoadedCase`, `build_dataset(cases: Sequence[LoadedCase]) -> Dataset[CaseInput, CaseOutput, CaseMetadata]`, `CaseInput`, `CaseMetadata`. `CaseOutput` is `PublicRecord` from Task 6, imported under `TYPE_CHECKING`.

- [ ] **Step 1: Write the failing test**

```python
def test_loader_builds_a_case_from_a_case_directory(tmp_path): ...
def test_loader_rejects_a_missing_baseline(tmp_path): ...
def test_loader_reads_the_provenance_file(tmp_path): ...
```

- [ ] **Step 2: Run the test to make sure that it fails**

Run: `uv run pytest tests/cases/test_loader.py -v`

- [ ] **Step 3: Write the loader**

```python
@dataclass(frozen=True)
class LoadedCase:
    spec: CaseSpec
    root: Path
    instruction: str
    workspace: Path
    grader: Path
    layout: Path
    known_good: Path
    known_broken: Path
    expected_checks: tuple[CheckId, ...]
    known_broken_check: CheckId
    provenance: Provenance
    sha256: Sha256Hex
```

`load_case` reads `case.yaml`, parses `CaseSpec`, reads `provenance.json` into
`Provenance`, resolves each path, makes sure that both baselines and the grader
exist, and returns `LoadedCase`. Parse `grader/layout.json` into `Layout` and
hold it on `LoadedCase`.

`task.py` does not move. Its three jobs become the loader: the instruction
join, the workspace copy, and the workspace checks. `test_task.py` holds seven
cases. Move two into `tests/cases/test_loader.py`:
`test_instruction_joins_project_context_in_order` and
`test_workspace_contains_no_hidden_grader`. Move two into
`tests/cases/test_fixture.py` in Task 8:
`test_known_broken_differs_only_by_missing_language`, which guards the baseline
pair, and `test_qualification_fixture_is_an_overlay_on_the_base_project`, which
guards the copy that the proof repeats. Delete
`test_expected_ids_are_the_four_phase_one_checks`, because the four ids live in
`expected_output.checks` now. `expected_output.known_broken_check` names the one
check that the known-broken baseline must fail, and it must be a member of
`expected_output.checks`. The pull request #31 case record must add this field
when the stack rebases.

- [ ] **Step 4: Write `build_dataset`**

Build one `pydantic_evals.Case` per `LoadedCase` with `name=case.spec.id`, `inputs=CaseInput(instruction=..., workspace=...)`, and `metadata=CaseMetadata(...)`. The evaluator runs in Task 9.

- [ ] **Step 5: Run the test, the type check, and the lint, then commit**

Run: `uv run pytest tests/cases -v`. Expected PASS
Run: `uv run basedpyright && uv run ruff check .`. Expected pass

```bash
git add src/satyrn_evals/cases/loader.py tests/cases/test_loader.py tests/cases/conftest.py
git commit -m "feat(cases): load a case directory into a Pydantic Evals case"
```

---

### Task 5: Metrics, trajectory, and grading, with types

**Files:**
- Create: `src/satyrn_evals/runtime/{metrics,trajectory,grade}.py`
- Test: `tests/{test_metrics,test_grade}.py`

**Interfaces:**
- Consumes: `JsonValue`.
- Produces:
  - `Measured[T]`, `TokenCounts`, `TokenRate`, `BudgetPeak`, `Compactions`, `RunMetrics`
  - `run_metrics(trial: Path) -> RunMetrics`
  - `TraceEvent` as a discriminated union on `type`, and `parse_trace(path: Path) -> tuple[TraceEvent, ...]`
  - `CheckResult`, `build_check_results(expected: tuple[CheckId, ...], exit_codes: dict[CheckId, int | None]) -> tuple[CheckResult, ...]`
  - `Layout`, `LayoutReport`, `pristine_map(workspace: Path) -> dict[str, Sha256Hex]`, and `layout_report(workspace: Path, pristine: dict[str, Sha256Hex], layout: Layout) -> LayoutReport`
- [ ] **Step 1: Copy the tests and run them**

`test_qualify.py` and `agentclinic/qualify.py` do not move. `cases/fixture.py`
in Task 8 replaces that module, and its own tests cover the proof.

`test_trajectory.py` does not move either, and `evaluate_trajectory` does not
ship. Only `trajectory.py` and `test_trajectory.py` use that function, and the
record takes its checks from `expected_output.checks`, so the unapproved-write
verdict would be code with no reader. The trace parser below replaces the
module's second job.

Rename `class HarborLayoutTests` in the copied `test_metrics.py` to
`TrialLayoutTests`. The class tests trace and log discovery under a trial
layout, and the Fence and Harbor search has to come out empty.

Copy `test_metrics.py`. The spike has no `test_grade.py`. Take the two grading cases from `tests/test_task.py`
(`test_missing_expected_id_is_a_failed_check` and
`test_layout_report_separates_path_violations_from_test_results`) into
`tests/test_grade.py`.

Run: `uv run pytest tests -v`
Expected: FAIL, because the modules do not exist yet

- [ ] **Step 2: Move `metrics.py` and give the return a model**

Replace the `dict` return with `RunMetrics`. A source that holds no value sets `"missing"`. Each field that a source can omit carries `Measured[...]`, as the specification's model does: `turns`, `tool_calls`, `failed_tool_calls`, `tokens`, both `compactions` fields, `tokens_per_second`, and `budget`. The rate fields `output_median` and `prompt_median` each carry their own union, because one inference form can be present without the other. Keep the regexes and the window constant. Delete `main` and its `sys.argv` block, because `satyrn-evals` is the only entry point.

- [ ] **Step 3: Move `trajectory.py` and parse the events into a union**

```python
@dataclass(frozen=True)
class ToolMessage:
    isError: bool = False

@dataclass(frozen=True)
class TurnEnd:
    type: Literal["turn_end"]

@dataclass(frozen=True)
class ToolExecutionEnd:
    type: Literal["tool_execution_end"]
    isError: bool = False
    message: ToolMessage | None = None

@dataclass(frozen=True)
class CompactionEnd:
    type: Literal["compaction_end"]

@dataclass(frozen=True)
class OtherEvent:
    type: str

type TraceEvent = TurnEnd | ToolExecutionEnd | CompactionEnd | OtherEvent
```

The failure flag is read from `isError` on the event or on `message`, because
the Pi trace writes both forms. `parse_trace` returns
`tuple[TraceEvent, ...]`. It does not return `dict[str, Any]`.

`grade.py` drops the `SUITE/layout.json` read, because `LoadedCase` holds the
parsed `Layout` now.

`run_metrics` then consumes `parse_trace`. Remove its own `json.loads` loop, so
the package holds one trace reader and the type check sees one parser.

- [ ] **Step 4: Move `verifier_common.py` and `grading.py` into `grade.py`**

Fold the 64 lines into one module. `build_check_results` returns
`tuple[CheckResult, ...]`, not a `dict`. Add `GRADER_TIMEOUT_SECONDS = 60` and
pass it to the grader call, because the spike passes the bare literal. Change
the `verifier_common.py` docstring, which names Harbor.

- [ ] **Step 5: Update the tests to the new return types**

All 21 assertion lines change, because `run_metrics` returns a model now.
Every `metrics["field"]` becomes `metrics.field`, and every nested read needs a
narrowed helper, because a subscript on a `Measured[...]` union is a type
error. Add three helpers to the test module:

```python
def tokens(metrics: RunMetrics) -> TokenCounts:
    value = metrics.tokens
    assert value != "missing"
    return value

def rate(metrics: RunMetrics) -> TokenRate:
    value = metrics.tokens_per_second
    assert value != "missing"
    return value

def budget(metrics: RunMetrics) -> BudgetPeak:
    value = metrics.budget
    assert value != "missing"
    return value
```

Then `metrics["tokens"]["total"]` reads `tokens(metrics).total`, and the same
holds for `input` and `output`. `metrics["tokens_per_second"]["requests"]` reads
`rate(metrics).requests`, and the same holds for `output_median` and
`prompt_median`. `metrics["budget"]["peak_prompt_tokens"]`, `["window"]`, and
`["fraction"]` read through `budget(metrics)`. `metrics["compactions"] ==
{"count": 1, "exercised": True}` reads
`metrics.compactions == Compactions(count=1, exercised=True)`, and the twin
assertion with `count: 0` does the same. Every `== "missing"` assertion stays
legal, because the union holds that value.

The copied tests already prove the `missing` rule, so add no duplicate. Update
`test_an_absent_inference_log_is_missing_not_zero` and
`test_reports_missing_when_the_trial_holds_no_trace` to the new reads instead.
Add two assertions to the trace-less test, because this design changes that
value from `false` to `missing`:

```python
assert metrics.compactions.count == "missing"
assert metrics.compactions.exercised == "missing"
```

- [ ] **Step 6: Run the tests, the type check, and the lint, then commit**

```bash
git add src/satyrn_evals/runtime tests
git commit -m "refactor(runtime): type the metrics, the trajectory, and the grading rules"
```

---

### Task 6: The record model and the generated record schema

**Files:**
- Create: `src/satyrn_evals/runtime/record.py`, `src/satyrn_evals/runtime/record.schema.json`
- Test: `tests/test_record.py`

**Interfaces:**
- Consumes: `RunMetrics`, `CheckResult`, `LayoutReport`, `CaseId`, `Sha256Hex`.
- Produces: `PublicRecord` with `schema_version: Literal[4]`, `case: CaseId`, `case_sha256: Sha256Hex`, `checks: dict[CheckId, CheckOutcome]`, `error: ErrorBlock | None`, `engine: EngineName`, and `metrics: RunMetrics`. Also `CheckOutcome`, `ErrorBlock`, `write_record(record: PublicRecord, path: Path) -> None`, and `record_json_schema() -> dict[str, JsonValue]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_run_metrics_flows_from_the_trial_into_the_record(): ...
def test_committed_record_schema_matches_the_model(): ...
def test_public_schema_accepts_a_version_four_record(): ...
```

- [ ] **Step 2: Run the tests to make sure that they fail**

Run: `uv run pytest tests/test_record.py -v`

- [ ] **Step 3: Write `PublicRecord`**

Move the field set from `write_public_record` in the spike `attempt.py`. Rename `task` to `case`. Add `case_sha256` and `metrics`. Set `model_config = ConfigDict(frozen=True, extra="forbid")`. Keep the status fields: `status`, `mechanical_status`, `check_status`.

Keep the v3 shape of `checks`. It is an object keyed by check node id, and each value holds `status` and `exit_code`, so the `CheckResult` tuple serializes into it. Keep `error` as an optional block with `stage` and `message`. Narrow `engine` to `Literal["pydantic-evals"]`.

- [ ] **Step 4: Move the surviving schema test and delete the second schema**

Move `tests/test_public_schema.py` and `tests/schema_helpers.py` to the
top-level `tests/` directory. Point `schema_helpers.py` at
`runtime/record.schema.json`, because that file is the single owner now, and
set the helper's `sandbox.provider` to `nono`.

Rewrite the provider case for one provider, so no case names `fence` or a
`fence_package_revision`. Delete the case that reads the three v3 records from
`evidence/`, because a v3 record does not validate against version 4.

Do not copy `agentclinic/public-record.schema.json`. No task creates
`agentclinic/`, so there is nothing to delete.

- [ ] **Step 5: Generate the schema and run the tests**

```bash
uv run python -c "import json,pathlib; from satyrn_evals.runtime.record import record_json_schema; pathlib.Path('src/satyrn_evals/runtime/record.schema.json').write_text(json.dumps(record_json_schema(), indent=2, sort_keys=True) + '\n')"
```

Run: `uv run pytest tests -v`. Expected PASS

- [ ] **Step 6: Type check, lint, and commit**

```bash
git add src/satyrn_evals/runtime/record.py src/satyrn_evals/runtime/record.schema.json tests/test_record.py tests/test_public_schema.py tests/schema_helpers.py
git commit -m "feat(record): define schema version 4 from one Pydantic model"
```

---

### Task 7: The attempt becomes a case consumer

**Files:**
- Create: `src/satyrn_evals/runtime/{attempt,sandbox,config,recorded_session}.py`
- Test: `tests/{test_attempt,test_config,test_sandbox,test_recorded_session}.py`

**Interfaces:**
- Consumes: `LoadedCase`, `RunMetrics`, `PublicRecord`, `SandboxProvider`.
- Produces: `Attempt`, `GradeBlock`, `SandboxMetadata`, `prepare_attempt(engine: EngineName, config: EngineConfig, case: LoadedCase, agent: AgentSpec = PI_AGENT) -> Attempt`, `run_agent_async(attempt: Attempt) -> None`, `grade_attempt_async(attempt: Attempt) -> None`, `close_attempt(attempt: Attempt) -> None`, `EngineConfig` with an explicit `run_root: Path`.

- [ ] **Step 1: Write the failing tests**

```python
def test_attempt_uses_the_case_id_and_hash(): ...
def test_attempt_writes_artifacts_below_the_run_root(): ...
```

- [ ] **Step 2: Run the tests to make sure that they fail**

Run: `uv run pytest tests/test_attempt.py -v`

- [ ] **Step 3: Move the three modules and remove the constants**

Delete `parse_engine_args` and `DEFAULT_HOST_PROFILE` in `config.py`. Task 9's
command line replaces the first, and the host profile arrives as an argument
now. Every case in `tests/test_config.py` calls the parser, or it tests the
default path that this task deletes. Delete the whole module. Remove
`tests/test_config.py` from the file list.

Five sites name Fence in the two moved test modules, and each needs its own
edit:

1. `test_attempt.py:31`: a positional `EngineConfig("fence", ...)` call.
   Replace the argument with `"nono"`, and pass the new `run_root`.
2. `test_sandbox.py:66`: the toolchain executables tuple names a Fence
   executable. Remove that entry, because Fence does not ship.
3. `test_sandbox.py:77-78`: the host profile holds a `fence` provider block.
   Replace it with a `nono` provider config.
4. `test_sandbox.py:94`: `make_attempt("fence")` becomes
   `make_attempt("nono")`.
5. `test_sandbox.py:134`: the assertion that reads `"fence"` from the factory
   call argument becomes `"nono"`.

Remove `TASK_ID` and `MODEL`. Read the model from `case.spec.metadata.model`. Take the workspace, the instruction, and the expected checks from `LoadedCase`. Replace the workspace and artifact path constants with paths below `config.run_root`.

`Attempt` stays a mutable dataclass. The spike writes to it from `sandbox.py`,
`attempt.py`, and the grade step, and this cycle does not make the stages pure.
Rule 4's frozen rule covers the other runtime values.

The bare `dict` and `Any` fields become models: `GradeBlock` for the grade
result, `SandboxMetadata` for the sandbox block, and `ErrorBlock` for the
fault. `engine` becomes `EngineName`.

- [ ] **Step 4: Call the record writer**

`write_public_record` becomes a call to `PublicRecord(...)` and `write_record`.
Set `case` and `case_sha256` from the `LoadedCase`, and set
`metrics=run_metrics(attempt.artifacts)`. Without that call, the record holds
no metrics block and acceptance criterion 4 has no evidence.

- [ ] **Step 5: Move `recorded_session.py` and type it**

The issue decides that this module ships. Move it and its 108-line test. It
returns `dict` today, so give it the `JsonValue` treatment: read with
`read_json`, and parse with a model.

Keep the two digest forms. `content_hash` from `cases/registry.py` covers the
directory form. The single-file form stays the plain `sha256` of the bytes. The
kept test asserts that value, and an existing session file declares it. State
why in a comment on the file branch.

Before the first output write or removal, resolve the source, fixture,
destination, and all output paths. Refuse every source/output alias and every
ancestor/descendant overlap between the fixture and the destination or the
output fixture tree. A refused call preserves every input byte.

- [ ] **Step 6: Make sure that the host profile serves the case**

Read `case.spec.sandbox.toolchains` and compare it with
`host.toolchain_paths` before the agent starts. A profile that lacks a name
stops the trial with `status="sandbox_failed"` and an
`ErrorBlock(stage="preflight", ...)`, and the trial writes a record. Do not
start the agent.

The `network` value does not go through the host profile, because `HostProfile`
holds no network field. It records the policy that the case needs, and the
phase fixes the policy that the provider builds. Compare the two here, and stop
a case whose declared policy the phase does not serve. A case cannot widen its
own sandbox.

```python
def test_a_case_that_needs_a_missing_toolchain_stops_at_preflight(): ...
```

- [ ] **Step 7: Update the moved tests to construct a `LoadedCase` from a temporary case directory**

Use the fixture in `tests/cases/conftest.py` from Task 4.

- [ ] **Step 8: Run the tests, the type check, and the lint, then commit**

```bash
git add src/satyrn_evals/runtime tests
git commit -m "refactor(runtime): make the attempt a case consumer"
```

---

### Task 8: The fixture proof

**Files:**
- Create: `src/satyrn_evals/cases/fixture.py`
- Test: `tests/cases/test_fixture.py`

**Interfaces:**
- Consumes: `LoadedCase`, `grade`, `SandboxProvider`, `Registry`.
- Produces: `ProofResult`, `prove(case: LoadedCase, provider: SandboxProvider) -> ProofResult`, `ProofFault`.

- [ ] **Step 1: Write the failing tests**

```python
def test_known_good_passes_every_check(tmp_path): ...
def test_known_broken_fails_only_the_named_check(tmp_path): ...
def test_known_broken_that_fails_only_another_check_fails_the_proof(tmp_path): ...
def test_known_broken_that_fails_two_checks_fails_the_proof(tmp_path): ...
def test_canary_is_absent_from_every_workspace_snapshot(tmp_path): ...
```

The named check is `case.known_broken_check`. These tests use a runner double
for the sandbox. They prove the comparison logic. A different failed check or
more than one failed check fails the proof, and a leaked canary fails it. They
cannot prove that the real grader is honest. Task 10's
`test_the_agentclinic_case_proves_in_the_sandbox` does that, with Nono and a
host profile.

- [ ] **Step 2: Run the tests to make sure that they fail**

Run: `uv run pytest tests/cases/test_fixture.py -v`

- [ ] **Step 3: Write the proof**

Copy the workspace into a temporary directory. Apply one baseline with
`git apply --binary` or a file copy. Do the grader in the provider sandbox, and
compare the `CheckResult` values with `case.expected_checks`. Build
`ProofResult(passed=...)` from the three conditions in the spec. The
known-broken failure tuple must equal `(case.known_broken_check,)`.

Raise `ProofFault(stage=...)` where the stage separates a provider fault from a
case fault, and make the fault text state which one.

- [ ] **Step 4: Make the canary load-bearing**

Read `case.grader / "canary"`. Make sure that its text appears in no snapshot that the proof takes from the workspace. Raise `ProofFault` with the token when it appears. Do not print the token.

- [ ] **Step 5: Run the tests, the type check, and the lint, then commit**

```bash
git add src/satyrn_evals/cases/fixture.py tests/cases/test_fixture.py
git commit -m "feat(cases): prove a case without a model"
```

---

### Task 9: The engine and the command line

**Files:**
- Create: `src/satyrn_evals/runtime/engine.py`, `src/satyrn_evals/cli.py`
- Test: `tests/test_engine.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `build_dataset`, `Attempt` functions, `Registry`, `prove`.
- Produces: `TrialEvaluator(Evaluator[CaseInput, CaseOutput, CaseMetadata])`, `evaluate(case_ids: Sequence[CaseId], run_root: Path, host: HostProfile, provider: ProviderName) -> tuple[PublicRecord, ...]`, `main(argv: Sequence[str] | None = None) -> int`.

`test_pydantic_engine.py` and `test_async_pydantic.py` do not move. They test
the spike entry point that this task replaces, and `test_engine.py` replaces
them.

- [ ] **Step 1: Write the failing tests**

```python
def test_engine_builds_one_trial_per_case(tmp_path): ...
def test_cli_exit_code_is_one_on_a_mechanical_fault(tmp_path): ...
def test_cli_qualify_does_the_fixture_proof(tmp_path): ...
```

`run_agent_async` and `grade_attempt_async` take the `SandboxProvider` as an
argument, so the engine builds it once with `create_provider` and the tests pass
a double. `create_provider` returns a `SandboxProvider`, not a runner, so the
double implements that protocol and its runner exits non-zero.

The two command-line tests patch
`satyrn_evals.runtime.engine.create_provider` for `run`, and
`satyrn_evals.cli.create_provider` for `qualify`. `prove` takes the provider as
an argument, so the command line builds it and the test patches the builder
there. Both still need a host-profile fixture, since both
subcommands require `--host-profile` and `load_host_profile` checks hashes and
absolute paths. Add that fixture to `tests/conftest.py` in Task 1.

- [ ] **Step 2: Run the tests to make sure that they fail**

Run: `uv run pytest tests/test_engine.py tests/test_cli.py -v`

- [ ] **Step 3: Rewrite the Pydantic entry point**

Replace the spike `pydantic_engine.py`. The evaluator calls `prepare_attempt`, `run_agent_async`, `grade_attempt_async`, and `close_attempt`, and it returns the `PublicRecord` as the evaluation output. The engine report is derived from the record.

- [ ] **Step 4: Write the command line**

`qualify --case <id>` calls `prove` and prints one JSON line. `run --case <id>
--provider nono` calls `evaluate` and prints the record path as one JSON line on
standard output. `run` takes `--run-root`, which defaults to `runs/`. The proof
works in a temporary directory, so `qualify` takes no run root. Both take
`--host-profile`, which is required.

- [ ] **Step 5: Run the tests, the type check, and the lint, then commit**

```bash
git add src/satyrn_evals/runtime/engine.py src/satyrn_evals/cli.py tests/test_engine.py tests/test_cli.py
git commit -m "feat: add the Pydantic Evals entry point and the command line"
```

---

### Task 10: Author the case directory and the manifest

**Files:**
- Create: `cases/m3-home-page/{case.yaml,instruction.md,provenance.json}`, `cases/m3-home-page/workspace/`, `cases/m3-home-page/grader/`, `cases/m3-home-page/baseline/known-good/`, `cases/m3-home-page/baseline/known-broken/`, `cases/manifest.json`
- Test: `tests/cases/test_m3_home_page.py`

**Interfaces:**
- Consumes: `CaseSpec`, `Registry`, `prove`.
- Produces: one approved case, `m3-home-page`.

- [ ] **Step 1: Move the case files**

Each source below is on branch `m3-eval-framework` below
`spikes/2026-12-10-agentclinic-three-engine/`. The destination is below
`cases/m3-home-page/`.

| Source | Destination |
| --- | --- |
| `suite/base/` | `workspace/` |
| `suite/grader/` | `grader/` |
| `suite/expected.json` | `grader/expected.json` |
| `suite/layout.json` | `grader/layout.json` |
| `suite/fixtures/known-good/` | `baseline/known-good/` |
| `suite/fixtures/known-broken/` | `baseline/known-broken/` |
| `suite/prompts/01.md` and `suite/base/specs/{mission,roadmap,tech-stack}.md` | `instruction.md` |

`expected.json` and `layout.json` sit at `suite/` level in the spike, not
inside `suite/grader/`. The spike joins the three `specs/*.md` files first and
`prompts/01.md` last, and the new `instruction.md` keeps that order.

- [ ] **Step 2: Write `case.yaml` and `provenance.json`**

`task.json` gives the `sandbox` block: hardware, network, artifacts, and
toolchains. It gives no check list. The checks are the node ids in
`grader/expected.json`, and `expected_output.checks` copies them unchanged. The
case id is the directory name `m3-home-page`, not `task.json`'s
`satyrn/mellum-agentclinic-easy-phase1`, which fails the `CaseId` pattern.

`SOURCE.json` and `SUITE-LICENSE` give the source url, the revision, and the
license of the suite. `provenance.json` holds those values, the author, the
reviewer, and the redaction record.

- [ ] **Step 3: Write the failing test**

```python
def test_the_agentclinic_case_loads_without_a_model(): ...
def test_the_agentclinic_case_proves_in_the_sandbox(): ...
```

The second test needs Nono and a host profile. It skips with a stated reason
when `SATYRN_HOST_PROFILE` is absent, so a host without Nono still passes the
suite.

- [ ] **Step 4: Generate the manifest entry**

```bash
uv run python -c "from pathlib import Path; from satyrn_evals.cases.registry import content_hash; print(content_hash(Path('cases/m3-home-page')))"
```

Put the value in `cases/manifest.json` with `"approved_by": "<the approver name>"`.

- [ ] **Step 5: Run the test, the type check, and the lint, then commit**

```bash
git add cases tests/cases/test_m3_home_page.py
git commit -m "feat(cases): add the AgentClinic home page case"
```

---

### Task 11: Documentation and the harness evidence

**Files:**
- Create: `docs/specs/2026-12-13-eval-case-format-design.md` (copied from the comparison branch), `docs/research/2026-12-11-nono-sandbox-qualification.md` (copied), `docs/research/2026-12-13-macos-metal-gate.md` (copied), `docs/research/2026-12-13-m3.3-harness-verification.md`
- Modify: `docs/glossary.md`, `README.md`, `docs/plans/2026-12-13-eval-harness.md` (the `## Result` section)
- Test: none. This task uses direct verification.

**Interfaces:**
- Consumes: everything above.
- Produces: the evidence record that the pull request cites.

- [ ] **Step 1: Copy the records and add the glossary terms**

Copy `docs/specs/2026-12-13-eval-case-format-design.md` and the two research
records from branch `m3-eval-framework`. Issue #20 names both research records
on the `Docs` row.

Then amend the copied case format design in eight places, so it agrees with
this harness:

1. The case record gains the `sandbox` key.
2. `expected_output.checks` holds pytest node ids, not bare function names.
3. The provenance section covers a suite source and a session source. This case
   is a copy of a published MIT suite, so it has no session file to hash.
4. The grader test modules sit in `grader/`, one level above `grader_tests/`.
   The spike copies `suite/grader` to `grader_tests` in the verifier workspace,
   so a `grader/tests/` path puts the node ids out of reach.
5. Remove `inputs.limits` and the rule that the limits are fixed in `case.yaml`.
   The case sets no time limit, so `CaseSpec` rejects the key.
6. Remove the rule that a case forbids network access. The case declares
   `network: loopback-only` or `open`. The phase fixes the policy, and the
   preflight compares the two.
7. Replace the `workspace.json {repo, commit}` form. The workspace is a
   directory, and `load_case` reads no manifest for it.
8. Add `grader/layout.json` to the tree, because the loader requires it.
9. Replace the "on every pull request" row of the review table. This repository
   has no workflow. The schema check, the redaction scan, and the hash check
   are reviewer steps in this cycle, and the text says so.

Add glossary terms: case, case id, manifest, fixture proof, public record, run
capture metrics. Keep each definition to two sentences and link the related
terms.

- [ ] **Step 2: Operate the fixture proof and one trial under Nono on this host**

Criterion 2 names the proof command, so run it and record the output:

```bash
uv run satyrn-evals qualify --case m3-home-page --host-profile docs/research/2026-12-13-nono-host-profile.json
```

Expected: one JSON line with `passed: true`, and exit code 0.


```bash
uv run satyrn-evals run --case m3-home-page --provider nono --host-profile docs/research/2026-12-13-nono-host-profile.json --run-root runs/2026-12-13-nono
```

Make sure that the trial passes the mechanical trial rule. Copy the record to
`docs/research/` as a reduced excerpt. State the run count, the host, the model,
the sandbox revision, and the retention path of the raw artifacts.

- [ ] **Step 3: Operate the Nono behaviour rows**

```bash
SATYRN_HOST_PROFILE=<path> SATYRN_REAL_NONO=1 uv run pytest tests/test_nono_integration.py -v
```

Expected: all 13 rows pass. The module id is
`tests/test_nono_integration.py`. No test id contains `behavior`, so a
`-k behavior` filter selects nothing and pytest exits 5. Record the command and
the result in the research note.

- [ ] **Step 4: Run every check and record the output**

```bash
uv run pytest -q
uv run basedpyright
uv run ruff check .
git grep -niE 'fence|harbor' -- src tests || echo "absent"
```

- [ ] **Step 5: Write the `## Result` section, set the status, and archive the plan**

State the evidence, the limits, and the one item that this cycle does not prove: `recorded_session.py` has no real session input. Set the status line to `closed`, move the file to `docs/plans/archive/`, and update every link that points at it, as `docs/sdd.md` requires.

- [ ] **Step 6: Commit**

```bash
git add docs README.md
git commit -m "docs: record the harness evidence and the case format"
```

## Result

Closed on 2026-12-15. The harness, the case, and the Nono sandbox shipped in the
commits before this plan closed. The evidence is in the
[harness verification note](../../research/2026-12-13-m3.3-harness-verification.md).

**Security limitation.** The verifier imports the agent application in its own
Python process. Agent-controlled code can read the hidden grader tests and can
stop the verifier before a check runs, and the harness trusts the pytest exit
code. The check outcomes in this record are historical evidence, not a
check-quality claim. Do not judge models with this harness until a separately
approved design isolates the verifier from agent code.

The run count of mechanically valid trials is one. Trial
`pydantic-evals-20261215T101101Z-3aa0dc` ran on the pinned `b9190` inference
server and reported `mechanical_status: valid`. The 12 Nono behaviour rows
passed in 132.57s. The fixture proof passed.

These limits stay open:

1. The four grader checks of the valid trial failed on a verifier sandbox read
   of the repository `pyproject.toml`. The check outcome does not measure the
   agent output.
2. `recorded_session.py` has no real session input.
3. The two failed closure attempts and their causes stay in the verification
   note.

Direct checks passed: pytest 210 passed and 12 skipped, basedpyright with 0
errors, `ty check` clean, the bare `ruff check .` clean, and
`prek run --all-files` with 17 of 17 hooks. The root `/runs/` entry in
`.gitignore` is ignored by Git, so the raw trial evidence stays out of the Ruff
scan and out of the default commit.

One earlier run of the suite failed once in
`tests.nono.test_nono_process.ProcessGroupTests.test_recorded_group_includes_child_and_grandchild`,
a process-cleanup timing test. An immediate rerun of the same command passed
with 210 passed.
