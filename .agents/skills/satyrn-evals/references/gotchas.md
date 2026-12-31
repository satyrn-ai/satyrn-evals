# satyrn-evals: what actually breaks here

Each line comes from a fix commit in this repository or a rule written after a review
found the problem. Read this when you touch the sandbox, a case layout check, or an
inference preflight.

## Sandbox lifecycle and teardown

- **A cgroup may not be populated yet.** Wait for an unpopulated cgroup before removal;
  removing too early loses the process tree. A fix commit exists for it.
- **Report remaining process ids on a timeout.** When a cleanup times out, name the
  process ids still present before the state is populated. Without that, a stuck trial is
  unexplainable after the fact.
- **Keep the missing-result fault when a worker exits early.** If a worker exits before
  stop, the record must still carry the missing-result fault (R4-1). Do not let an early
  exit read as a clean finish.
- **Verifier profiles need an application port.** A fix commit (R5-2) requires one. A
  verifier that cannot bind fails in a way that looks like a case failure.

## Inference preflight

- **Reject an inference revision mismatch before the trial runs.** Preflight exists for
  this; a mismatch discovered mid-trial wastes a full run.
- **Limit the revision preflight to inference agents** — it does not apply to every agent
  path, and applying it broadly breaks non-inference trials.
- **Fail fast when the inference server exits early.** Do not let a trial proceed against
  a dead server and report a model problem.

## Case layout checks

These three fix commits share one lesson: check the *rendered* thing, not the source text
you expect.

- **Read the layout default title from its Jinja AST** (R6-1), not by string search.
- **Follow home render helpers in the layout check** (R5-1) — a title produced through a
  helper is invisible to a check that reads only the template file.
- **Accept whitespace control in the layout title block** (R4-2). `{%- ... %}` is valid
  Jinja and a text match treats it as a mismatch.

## Harness behaviour after a merge

- A main merge can leave protocol stubs incomplete: `RunningCommand` protocol stubs had
  to be completed after one. After merging, run the suite rather than assuming stubs are
  current.
- Match served layout by block text and share the application lifecycle — two trials that
  build their own copies of an app diverge from each other and from the fixture proof.

## Records and evidence

- The public trial record is authoritative (ADR 0002). Raw evidence stays outside Git
  (ADR 0006): do not commit run output, traces or model artifacts.
- `runs/` is local state. It is not a deliverable and never enters a commit.
- Every Markdown record under `docs/` must be reachable from site navigation (ADR 0004).
  A new document without a navigation entry fails the docs gate.

## Tests

Run the Testing Value Gate before adding an automated test
([`testing-value-gate`](../../testing-value-gate/SKILL.md), a sibling skill in this repository).
Static records and documents use direct verification instead: link checks, word counts and
review.
