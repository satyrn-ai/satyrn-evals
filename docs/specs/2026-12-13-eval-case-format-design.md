# Eval case format

- Status: proposed design
- Date: 2026-12-13

## Purpose

This design states how a contributor turns a real session into a case that any
of the three engines can run. It keeps the authored artifact free of engine
detail, so the engine choice stays cheap to reverse.

A case proves itself before a model runs: a known-good patch passes every
check, and a known-broken patch fails only the named check.

## Current state

The spike holds one task with fixed paths. It has no case layer.

| Piece | Where it lives | Scope |
| --- | --- | --- |
| Task identity | `TASK_ID` in `attempt.py` | one, hardcoded |
| Instruction | `suite/prompts/01.md` and three spec files | one, concatenated |
| Grader | `suite/grader/` | one |
| Baselines | `suite/fixtures/known-good`, `known-broken` | qualify the grader only |
| Record | `write_public_record` | one trial |

The spike has no case type, no dataset, no registry, no per-case workspace, no
per-case limits, no provenance, no manifest, and no report over several cases.

## Goals

1. One case is one directory a person can read and review.
2. The case states its source, its task, its starting state, and its expected
   result.
3. The case proves its grader before any model runs.
4. Every engine runs the same case without a change to the case.
5. A reviewer can answer two questions: is the task real, and is the grader
   honest.

## Non-goals

1. A case authoring tool with a user interface.
2. Training data generation.
3. Automatic conversion from a session. Conversion stays a scripted step with
   human editing.
4. Scoring cases on model quality.

## Case directory

```text
cases/
├── manifest.json                 approved ids, content hashes, approver
└── m3-home-page/
    ├── case.yaml                 the case record
    ├── instruction.md            what the agent is told
    ├── workspace/                seed state, or workspace.json {repo, commit}
    ├── grader/
    │   ├── expected.json         the check identifiers that must appear
    │   └── tests/                hidden test modules
    ├── baseline/
    │   ├── known-good/           patch that passes every check
    │   └── known-broken/         patch that fails only the expected check
    └── provenance.json           source session reference and redaction record
```

A case id is the directory name. It uses lower case, digits, and hyphens.

## The case record

```yaml
id: m3-home-page
title: The home page renders with an HTML5 document
inputs:
  instruction: instruction.md
  workspace: workspace
  limits:
    agent_timeout_seconds: 600
    grader_timeout_seconds: 60
expected_output:
  checks:
    - test_home_has_html5_doctype
    - test_home_still_has_navigation_links
metadata:
  tags: [web, templating]
  source: provenance.json
  model: satyrn-local/qwen3.8-27b
```

Rules:

1. `instruction.md` must work without the transcript. A reader who has not seen
   the session must know what to build.
2. `workspace` is a directory or a file. The file form is
   `{"repo": "<url>", "commit": "<sha>"}` and pins the starting state.
3. `expected_output.checks` names the check identifiers that the grader must
   report. The count is not fixed.
4. `metadata.source` points at `provenance.json`. Do not copy session content
   into `case.yaml`.

## Baselines

A case carries two patches:

| Patch | Requirement |
| --- | --- |
| `known-good` | Every expected check passes. |
| `known-broken` | The named check fails, and no other check fails. |

The check that proves the case needs no model, no network, and no GPU. It
applies each patch to a copy of the workspace, runs the grader in the selected
sandbox, and compares the result with `expected.json`.

A case without both patches is not a case. Remove it or finish it.

## Provenance and redaction

`provenance.json` holds:

1. A hash of the source session file.
2. The date and the model that produced the session.
3. The author and the reviewer.
4. The redaction record: the patterns applied and the time.
5. A statement that the case contains a reduced reproduction, not the original
   repository.

Rules:

1. Never commit a session file, a diff of a private repository, or a
   credential.
2. Replace private names with neutral names in the workspace and the
   instruction.
3. A case that cannot be reduced to a reproduction is not added.

## Manifest and approval

`manifest.json` is the only list of cases that a suite may run:

```json
{
  "cases": [
    {"id": "m3-home-page", "sha256": "<content hash>", "approved_by": "name"}
  ]
}
```

A change to any file in a case directory changes its hash and returns the case
to review. A case that is not in the manifest does not run.

## Review path

### Automated, on every pull request

| Check | Rule |
| --- | --- |
| Shape | The directory holds every required file |
| Schema | `case.yaml` and `provenance.json` parse and hold the required fields |
| Redaction scan | No credential pattern, home path, email, or IP address |
| Fixture proof | `known-good` passes and `known-broken` fails only the named check |
| Hash | An edited case is absent from the manifest until approved again |

### Human, two reviewers

| Reviewer | Question |
| --- | --- |
| Domain | Does the instruction state the real goal, and does the grader test that goal rather than the patch that was seen? |
| Harness | Is the grader hidden from the agent, is the case deterministic, and does it avoid network and timing dependencies? |

Approval adds the id, the hash, and the reviewer name to the manifest.

## Engine mapping

The case directory does not change between engines. Only the loader changes.

| Engine | Loader action |
| --- | --- |
| Pydantic Evals | Build `Case(name, inputs, expected_output, metadata)` and a `Dataset` from the directories |
| Custom runner | Read the directory into an attempt; add a case type and a report |
| Harbor | Generate a task directory from the case; the grader becomes the verifier |

The record stays the authority in every engine. A framework report is derived
from it.

## Determinism rules

1. A case forbids network access for the agent and the grader.
2. Limits are fixed in `case.yaml`, not by the environment.
3. A case does not depend on the wall clock or on a random seed it does not
   set.
4. A case does not assert on model wording. It asserts on file content,
   response structure, and exit codes.

## Risks

1. **Workspace provenance.** A session on a private repository cannot be
   published. The reduced reproduction is the only acceptable answer.
2. **Tests written against the patch.** The domain review exists for this, and
   the known-broken patch makes it visible.
3. **Flaky cases.** A timing or network dependency will fail intermittently.
   The determinism rules and the fixture proof catch most of these.
4. **Case drift.** A case that is edited without review runs on old evidence.
   The manifest hash prevents it.

## Out of scope

This design does not measure session-to-eval. No real user session exists from
a small local model driving Satyrn's agent, so the conversion cost stays
untested. The design states the format only.

## Consequences

1. A contributor can author a case without reading engine code.
2. The engine choice affects the loader, not the case.
3. The case layer is work we own in every engine. Pydantic Evals supplies the
   case and report objects; the custom runner supplies neither.
