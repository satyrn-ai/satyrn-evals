# Application sandbox probe and Phase 2 grader correction

- Status: implemented
- Date: 2027-01-02
- Issue: [satyrn-evals#100](https://github.com/satyrn-ai/satyrn-evals/issues/100)
- Related: [verifier isolation design](2026-12-25-verifier-isolation-design.md),
  [eval case format design](2026-12-13-eval-case-format-design.md),
  [satyrn-evals#29](https://github.com/satyrn-ai/satyrn-evals/issues/29),
  [satyrn-evals#33](https://github.com/satyrn-ai/satyrn-evals/issues/33), and
  [satyrn-evals#84](https://github.com/satyrn-ai/satyrn-evals/issues/84)

## Purpose

The AgentClinic Phase 2 grader reads application source as data. Its static
checks reject valid construction forms and accept some invalid behavior. An
earlier correction used runtime checks, but it imported `models.py` into the
trusted pytest process. That import violated the boundary that issue 29
closed.

This design adds an optional application sandbox probe. A case can use the
probe to observe runtime model behavior while the hidden grader stays in the
verifier sandbox. The new Phase 2 case variant uses these observations for the
model and seed checks. It uses HTTP for the board checks.

## Current state

The application and verifier sandboxes are separate on `main`. The hidden
grader can read workspace files as data and send HTTP requests to the
application. It cannot safely import a workspace module.

The original Phase 2 case exists at commit `f566d26` on
`origin/integration/agentclinic-bonsai9b`, with case hash
`1ff76d938010242a52318f477384c1f66b332001b37fe1dcddcdd49290f438ed`.
The integration branch contains later runtime and static repairs. Commit
`168c304` changed the original case and 13 derived cases in place.

The original case cannot load on `main` without the integration branch's
newer provenance and manifest schema. This cycle does not migrate those
schemas. The original case and its hash stay unchanged on the integration
branch. Historical results remain separate because reports group them by case
hash.

Issue 33 remains open. Its same-UID `/proc` exposure is outside this cycle.

## Goals

1. Observe constructor, timestamp, and seed behavior inside the application
   sandbox.
2. Keep the hidden grader and its expected results outside the application
   sandbox.
3. Use the same probe path for a fixture proof and a trial.
4. Preserve existing cases when they declare no probe.
5. Add a distinct Phase 2 case variant and preserve the original case on the
   integration branch.
6. Accept valid runtime forms and reject the known invalid forms in issue 100.
7. Attribute each failed check to one contract rule where possible.
8. Keep the public Phase 2 acceptance suite hidden in this variant.

## Non-goals

1. Fix the same-UID `/proc` exposure in issue 33.
2. Import the 13 derived Localpowers cases or the later workshop phases.
3. Cherry-pick the interim repair in `168c304`.
4. Add public Phase 2 tests to the agent workspace.
5. Add an experimental arm for public tests.
6. Change the public trial record schema.
7. Change the grading behavior of an existing case on `main`.

## Constraints

- The application must not receive a read grant for the hidden grader
  directory.
- The HTTP application must not receive write access to the probe result.
- The verifier must remove an old probe result before each probe starts.
- A probe result contains observations and errors, not pass decisions. Trusted
  pytest code owns each assertion.
- A missing, old, malformed, or incomplete result causes a failed dependent
  check. It must not cause a pass or a pytest collection error.
- A probe process exit without a valid result is a failed check, not a passing
  process exit.
- The application and probe workspaces come from the same submitted snapshot.
- The new case uses the `main` provenance and manifest schema.

## Approaches

### Static case correction

This approach keeps static AST checks in the case grader. It needs no framework
change. It also keeps a large source parser and cannot directly observe
positional construction, `kw_only`, or timestamp behavior.

This approach does not meet the selected runtime direction.

### Runtime import into trusted pytest

Commit `b538f21` used this approach. It provides direct runtime assertions,
but application code can read the hidden grader or stop pytest. Issue 29
forbids this approach.

### Isolated application sandbox probe

This approach adds a generic probe interface to the framework. The probe
operates in the application sandbox and writes observations to a separate
result directory. Trusted pytest code reads the observations and owns the
grading decisions.

This approach meets the runtime direction and preserves the issue 29 boundary.
It requires a small case-schema and lifecycle extension. This is the selected
approach.

## Case import and revision

Create
`cases/agentclinic-workshop-01-complaints-board-behavioral` from the original
case at `f566d26`. Adapt its `case.yaml` and `provenance.json` to the schema on
`main`. Use `rochecompaan` as the approver after qualification. Record the new
content hash in `cases/manifest.json`.

Keep the original case and its original manifest entry on the integration
branch. Do not add that incompatible manifest entry to `main`. The distinct
variant id and content hash keep new results separate from original and
interim results.

Use these sources as references:

- `f566d26`: original case files and known baselines.
- `b538f21`: instruction corrections and the first runtime fixture design.
- `d92eb36`: false-positive and false-negative fixture inputs, including
  `d52c72`.
- `168c304`: retained valid forms and invalid forms, but not its static
  implementation.

Import the AI Dev Workshop permission record from
`docs/research/2026-12-26-ai-dev-workshop-permission.md`. Adapt the case
provenance to cite that record with the string license field on `main`.

## Probe declaration

Add one optional field to `Interface`:

```yaml
interface:
  command:
    - "{python}"
    - "-P"
    - "-m"
    - "uvicorn"
    - "app:app"
    - "--app-dir"
    - "."
    - "--host"
    - "127.0.0.1"
    - "--port"
    - "{port}"
  probe: application_probe.py
```

`probe` names one regular Python file below the case `grader/` directory. The
loader rejects an absolute path, a path escape, a directory, a symbolic link,
and a missing file. A case with no `probe` keeps the current behavior.

Regenerate `src/satyrn_evals/cases/case.schema.json` from the model.

## Probe paths and profiles

The shared verifier tree adds two paths when a case declares a probe:

- `probe/application_probe.py` holds only the copied trusted probe source.
- `probe-results/result.json` holds the result of the latest probe.

The probe request uses the application phase profile with these grants:

- read and write access to the application workspace copy.
- read and write access to `probe-results/`.
- read access to the copied probe file.
- read access to the Python toolchain.
- no read grant for `grader_tests/` or the rest of the verifier root.
- blocked network access, except for the reserved loopback port that the
  application phase already uses.

The HTTP application profile remains separate. It receives no grant for the
probe source or `probe-results/`. The verifier receives read access to the
probe result through its existing verifier-root grant.

A trial writes the optional probe profile as `sandbox-probe.json`. The public
record schema does not change.

## Probe lifecycle

For each expected check, the shared lifecycle performs these steps:

1. Remove `probe-results/result.json` if it exists.
2. Operate the probe with the trusted Python executable, `-P`, and the copied
   probe path. Use the application workspace copy as the working directory.
3. Start the HTTP application with the existing application profile.
4. Operate the one pytest node with the existing verifier profile.
5. Stop the HTTP application with the existing cleanup path.

A case without a probe starts at step 3. A probe sandbox fault uses the same
provider-fault path as an application sandbox fault. A normal nonzero probe
exit leaves grading to pytest. The stale-result rule prevents an old result
from passing after such an exit.

The probe receives the result path through `SATYRN_PROBE_RESULT`. The verifier
receives the same path through its environment. The HTTP application does not
receive this variable.

The probe operates once for each expected check. This preserves the current
per-check lifecycle and prevents one check from using another check's result.
A later cycle can add caching if measurement shows a need.

## Observation contract

The probe imports `models.py` inside the application sandbox and records raw
observations as JSON. It catches import and operation errors and records their
types and messages. It does not write pass decisions.

The result has a `schema_version` of `1` and these groups:

- `positional`: observations from two positional constructions, or the
  construction error.
- `timestamp`: observations from two keyword constructions, including the
  timestamp types, ISO values, and UTC offsets, or the construction error.
- `seeds`: whether `complaints` is a list, the list length, and one record for
  each readable item.
- `import_error`: an optional import error.

Each seed record contains `agent_name`, `text`, and the timestamp observations
that the card checks need. Invalid items produce an item error instead of a
collection error.

The timestamp probe uses keyword construction when positional construction
fails. This separates a `kw_only` error from the timestamp default behavior.
The verifier compares timestamp values, not only object identities, so a
shared fixed timestamp fails.

The hidden grader defines the pass rules. It treats an absent or malformed
observation as a failed check with a specific message.

## Phase 2 grader behavior

Keep the existing nine Phase 2 check ids in the new variant.

The runtime checks enforce these rules:

- `Complaint("agent", "text")` constructs two independent objects with the
  supplied values.
- A keyword-only constructor fails the positional check.
- Each new instance receives a `datetime` timestamp with a non-null UTC
  offset.
- Two default timestamps differ in value. A fixed or shared timestamp fails.
- A timestamp assigned in `__post_init__` can pass.
- A dataclass, a plain class, or a Pydantic model can pass when its runtime
  behavior meets the contract.
- `models.complaints` is a module-level list with three to five readable
  complaint objects.
- Keyword seeds, list appends, module-qualified dataclass decorators, and
  `dataclasses.field` are valid when the resulting objects meet the contract.
- One seed has text exactly `Scope creep never ends.`.

The HTTP checks enforce these rules:

- `GET /complaints` returns `200` without redirect following.
- The board has the required heading and shared layout.
- Each readable seed matches one outermost complaint `.card`. Unrelated cards
  and nested cards do not change the count.
- Each matched card contains the agent name, text, and year, month, and day of
  that seed timestamp.
- ISO timestamps with `T` are valid dates. Two-digit years are not valid.

The grader reports a seed-list size or item error in the seed-list check. It
reports the exact seed-text error in the exact-text check. Board checks use
readable seed records, so those two seed errors do not automatically cause
four failed checks.

Add `.pydantic-ai-harness/**` to `grader/layout.json` ignores.

## Task and public acceptance suite

Use the corrected Phase 2 instruction from `b538f21` as the starting point:

- remove future phases and the test-writer note.
- identify `specs/roadmap.md` and `AGENTS.md` as the layout and project-note
  sources.
- keep Phase 1 and Phase 2 as the only task phases.
- state the positional construction and timezone-aware timestamp contract.

The public `uv run --frozen python -m pytest tests` command remains a Phase 1
acceptance command. This variant adds no public Phase 2 tests. Its hidden
suite is authoritative for Phase 2.

A future public Phase 2 suite requires a separate declared case variant, for
example `agentclinic-workshop-01-complaints-board-public-tests`. This cycle
does not create that variant or an experimental arm for it.

## User-facing behavior

The `interface` case record accepts the optional `probe` field. The JSON case
schema shows that field. The operator guide explains that probe code operates
in the application sandbox and that trusted pytest code owns the assertions.

A trial of a probe case writes `sandbox-probe.json` and probe logs with the
existing sandbox artifacts. A case without a probe has unchanged commands,
artifacts, and grading behavior.

The qualification command is:

```bash
uv run --frozen satyrn-evals qualify \
  --case agentclinic-workshop-01-complaints-board-behavioral \
  --host-profile <host-profile>
```

The known-good baseline passes every expected check. The known-broken baseline
fails only the timezone-awareness check.

## Documentation

Update these records in the implementation cycle:

- the eval case format design with the optional probe declaration.
- the verifier isolation design with the probe trust boundary.
- the operator guide with probe artifacts and error behavior.
- the glossary with `application probe`.
- ADR 0010 for the durable grading-interface decision.
- the site navigation for every new public record.

## Validation

Apply the Testing Value Gate to every new test. Cover behavior that can
regress, not configuration restatement.

Framework tests cover:

- optional probe loading and safe path rejection.
- probe and application profile grants.
- lifecycle order for probe, application, verifier, and cleanup.
- removal of stale results.
- a nonzero probe exit and a malformed result.
- identical proof and trial request construction.
- unchanged behavior for a case without a probe.
- hostile model code that attempts to read the hidden grader or exit early.

Case fixtures cover:

- the real known-good and known-broken baselines.
- `d52c72` with a timezone-aware `__post_init__` timestamp.
- keyword seeds and list appends.
- module-qualified dataclasses and `dataclasses.field`.
- a plain class and a permitted Pydantic model.
- `kw_only` and an extra required positional argument.
- fixed, shared, and naive timestamps.
- source text that only names a timezone.
- ISO dates with `T` and two-digit years.
- extra and nested `.card` elements.
- a redirect from `/complaints`.
- too few seeds and a missing exact seed text.
- `.pydantic-ai-harness` spill files.

Operate the unit suite, the full pre-commit gate, and the strict documentation
build. Operate the real Nono rows on a qualified host. A skipped real Nono row is
not evidence of a pass. Qualify the new case with its real baselines and record
the resulting case hash and command output in the pull request.

## Builder decisions

The builder can choose the internal JSON observation representation, helper
names, and card-matching implementation when they preserve this contract. The
builder can reuse applicable fixture data and HTTP helpers from the cited
integration commits. The builder must not import workspace model code into
trusted pytest.
