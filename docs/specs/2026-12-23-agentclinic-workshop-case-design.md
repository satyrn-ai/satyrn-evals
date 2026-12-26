# AgentClinic workshop case prototype

- Status: approved
- Date: 2026-12-23
- Related: [eval case format](2026-12-13-eval-case-format-design.md), [case directory](../../cases/agentclinic-workshop-01-complaints-board/case.yaml)

## Purpose

This design adds one prototype case from the `jetbrains-academy/ai-dev-workshop`
repository. The case tests Phase 2, Complaints Board, of the workshop. The case
runs on the current harness. The design does not change the harness.

## Source and license

The source repository is `jetbrains-academy/ai-dev-workshop` at published
commit `a744bcca582747fc33fc0ad4e13de7d7d5048de1`. Local branches that are ahead
of the published commit are not part of the case.

The workshop repository has no license file. The case carries no license text.
The provenance records `license.status: permission-pending` with a permission
reference, and the manifest records `publication: local-only`. The author and
the reviewer must get permission before publication. The case stays a local
prototype until that permission exists.

## Goals

1. Add one approved prototype case for Phase 2 of the workshop.
2. Start from a Phase 1 state that the project authored.
3. Prove the grader with a known-good baseline and a known-broken baseline.
4. Record the harness limits and the next options for Roche in a research note.

## Non-goals and anti-goals

- Do not change the harness to support multiple prompts or sessions.
- Do not run model trials in this cycle.
- Do not commit raw Pi session files or telemetry.
- Do not add the Phase 3 and Phase 4 cases in this cycle.
- Do not copy the workshop starter code into the workspace.

## Approaches

1. Single-prompt ordered cases on the current harness. This option is chosen.
   Each case asks for one phase. The workspace holds a clean baseline for the
   phase before it. The current harness can run the case without a change.
2. Prompt-sequence support first. This option needs a case schema change and a
   persistent Pi session in the runtime. It is larger and is out of scope for
   this cycle.
3. One-prompt-per-case snapshots. This option multiplies cases and baselines.
   It needs frozen intermediate workspaces for each prompt.

## Decisions this design records

### Case identity

The case id is `agentclinic-workshop-01-complaints-board`. It is the first case
of the ordered workshop suite. It names the source workspace, the sequence
position, and the task. A review may correct the id before publication.

### Workspace

The workspace holds the mission, roadmap, and tech stack of the workshop. It
also holds a Phase 1 application that the project authored: `app.py`, the
shared layout, the home page template, one home page test, `pyproject.toml`,
and `uv.lock`. The workspace does not copy the Phase 1 implementation from the
workshop or its Pi configuration.

### Instruction

The instruction contains the mission, the roadmap, the tech stack, and one
request: implement Phase 2, Complaints Board. The workspace starts with Phase 1
implemented. The instruction requires work inside the project directory.

### Grader and baselines

The hidden grader has two modules. `grader/test_phase1_home.py` checks the
Phase 1 regression items. `grader/test_phase2_complaints.py` checks the Phase 2
acceptance items in the roadmap. Each check imports `models` inside the test
so a missing models module fails the check and does not stop collection.

The known-good baseline adds `models.py`, the `/complaints` route, and
`templates/complaints.html`. The known-broken baseline is the same overlay with
a naive timestamp in `models.py`. That change fails only the timezone check.

### Provenance and approval

`provenance.json` cites the published workshop commit, the pending permission
state and its reference, the author, the reviewer, and the redaction record.
The manifest approves the case as `local-only` with a pending permission. A
reviewer must approve the case again and change the license record to
`licensed` or `permission-granted` before publication.
