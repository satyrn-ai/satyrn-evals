# Grader isolation and contract corrections

- Status: implemented
- Date: 2026-12-29
- Related: [verifier isolation design](2026-12-25-verifier-isolation-design.md),
  [eval case format design](2026-12-13-eval-case-format-design.md), and the
  [operator guide](../run-evals.md).

## Purpose

The complaints-board graders and the Medium r2 grader import `models.py` into
the trusted pytest process. A case-specific module name changes import
resolution only. Evaluated code still runs in the verifier sandbox.

This design removes that execution path. Hidden tests read workspace files as
data and use the HTTP test interface. The application keeps its code in the
application sandbox.

## Current state

The complaints-board case and its derived cases call `load_models()` in
`grader/_contract.py`. The function adds the workspace to `sys.path` and calls
`exec_module`. The Medium r2 grader has the same behavior.

The other AgentClinic cases already read workspace files as data and use HTTP.
Their published hashes stay unchanged.

## Isolation decision

Trusted tests must not import or execute workspace modules. They must not add
the workspace to `sys.path`. They must not execute Jinja2 templates.

The complaints-board and Medium r2 graders read `models.py` with `ast` and
`Path.read_text`. They check source structure and values as data. They use the
HTTP interface for rendered pages, forms, redirects, status changes, and IDs.
The verifier does not start another probe process. The fixture proof and a
trial continue to use the shared application and verifier paths.

A hostile `models.py` file must not stop the trusted pytest process or make a
check pass. The tests prove this behavior with a marker and an early exit that
would run if trusted tests imported the file.

## Contract decisions

### Easy complaints-board cases

The instruction requires `Complaint(agent_name, text)` positional construction
and one timezone-aware timestamp per instance. It does not require dataclass
syntax. The grader accepts a dataclass or a plain class when the source
supports both positional construction and a fresh timezone-aware default
timestamp. A fixed timestamp, a naive timestamp, keyword-only construction, or
a model class without the required behavior fails the matching check.

The module-level `complaints` list can use positional seeds, keyword seeds, and
appended seeds. It must hold three to five complaints and include the exact
text `Scope creep never ends.`.

### Medium r2

Prompt 02 requires a `Complaint` dataclass. Prompt 04 keeps positional
construction and adds the stable integer ID and status fields. The original
prompts stay unchanged for the first comparison.

The grader requires dataclass syntax. It accepts `@dataclass` and
`@dataclasses.dataclass`, and `field` or `dataclasses.field`. It rejects a plain
class and keyword-only dataclass construction.

The timestamp must be fresh and UTC. A `default_factory` that calls
`datetime.now` with a UTC timezone is valid. A `__post_init__` method is valid
when the field defaults to `None` and the method sets `self.timestamp` with a
fresh UTC `datetime.now` call. A fixed value, a naive call, or a non-UTC
timezone fails the model contract check.

The `id` field comes after `agent_name`, `text`, and `timestamp`. It must have
an automatic default factory that allocates unique IDs, for example a counter,
a lambda, or a named factory. A fixed default or a value recomputed from list
position fails. The `status` field defaults to `open`. HTTP checks prove that
seed IDs are distinct, new IDs differ from seed IDs, and resolve and reopen keep
the same ID.

The seed parser accepts positional seeds, keyword seeds, and appended seeds.
The date matcher accepts an ISO date with a time suffix and rejects wrong
dates. The HTTP client does not follow redirects by default, so a test of the
original response status reads the first response.

## Fixture matrix

The known-good and known-broken fixture proof stays separate from the broader
regression matrix. The broader matrix includes accepted and rejected
submissions:

1. Named ID factory.
2. Keyword seeds.
3. Appended seeds.
4. Unique stable IDs, and a rejected duplicate or positional ID.
5. Loss of an earlier route, including the home route and the board route.
6. Later regressions, including wrong status, missing default, non-dataclass
   model, keyword-only dataclass, naive timestamp, fixed non-UTC timestamp, and
   a board that changes order.
7. Correct and incorrect displayed dates, including an ISO timestamp with a
   time suffix.

## User-facing behavior

The command line, public record schema, and case schema do not change. The
operator guide states that hidden tests read workspace files as data and do
not execute application source. The case contract correction changes grading
for the local complaints-board cases and Medium r2.

## Validation

The offline tests cover the contract matrix, hostile model code, early
application exit, and the shared verifier and application tree. The fixture
proof qualifies each affected case with the real provider on a qualified host.
The quality gate and strict site build must pass.
