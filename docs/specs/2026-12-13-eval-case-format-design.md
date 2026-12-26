# Eval case format

- Status: implemented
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

The spike has no case type, no dataset, no registry, no per-case workspace,
no provenance, no manifest, and no report over several cases.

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
├── manifest.json                 approved ids, hashes, approver, publication, suite, requires
└── agentclinic-01-home-page/
    ├── case.yaml                 the case record
    ├── instruction.md            what the agent is told
    ├── SUITE-LICENSE             the license text of the source suite
    ├── workspace/                the starting state, as a directory
    ├── grader/
    │   ├── __init__.py           the package marker of the copied grader
    │   ├── _contract.py          the shared trusted fixtures
    │   ├── canary                the marker that must not reach the agent
    │   ├── expected.json         the check identifiers that must appear
    │   ├── layout.json           the allowed and ignored workspace paths
    │   └── test_phase1_home.py   the hidden test module
    ├── baseline/
    │   ├── known-good/           patch that passes every check
    │   └── known-broken/         patch that fails exactly one check
    └── provenance.json           source reference and redaction record
```

A case id is the directory name. The [case naming](#case-naming) section
states the form of an id.

The loader requires `grader/layout.json`. The grader test modules sit in
`grader/`, not in `grader/tests/`. The verifier copies `grader/` to
`grader_tests/` in its workspace, one level below. A test module in
`grader/tests/` would put its node ids out of reach. A case can add trusted
helper modules beside its test modules. `grader/_contract.py` holds the shared
fixtures of the current case, and `grader/__init__.py` makes the copied
directory a package, so its modules import as `grader_tests.<module>`.

### Hidden grader imports

A hidden test module must not import a workspace module at module scope. Import
the workspace module inside the test, or inside a helper that the test calls. A
later-phase case starts without the module that the phase adds, such as
`models.py`. A module-scope import fails during pytest collection with exit
code 2, which reports a case fault. A lazy import fails the check with exit
code 1, which reports the missing requirement. The Phase 1 shared contract
keeps workspace imports out of module scope.

### The current case

The `agentclinic-01-home-page` case holds these current values:

| Item | Value |
| --- | --- |
| Checks | Fourteen node ids of `grader_tests/test_phase1_home.py` |
| Server stack | Python 3.14, `fastapi[standard]` 0.115.10, Uvicorn 0.52.4, Jinja2 3.1.6, and Bootstrap 5 from a CDN |
| License | `SUITE-LICENSE` holds the MIT text of the source suite |
| Content hash | The hash is in [`cases/manifest.json`](../../cases/manifest.json) |

The check count is not fixed. `case.yaml` and `cases/manifest.json` are the
authority for the current count and the current hash. A change to any case file
changes the hash and returns the case to review.

The fourteen checks enforce the Phase 1 requirement of `instruction.md`. Four
checks are copied from the source suite: the HTML5 doctype, the `lang` value,
the 200 response with the tagline, and the navigation links. The other ten
checks name the rest of the requirement, one requirement each:

1. `app.py` exposes the FastAPI application as `app`.
2. `uvicorn.run` runs only under a main guard, with `reload=True` and the
   `app:app` startup target.
3. The page declares a responsive viewport.
4. The page declares the Python favicon.
5. The head loads Bootstrap 5 CSS.
6. The body loads the Bootstrap 5 bundle after the page content, and only
   inline scripts follow it.
7. The hero holds the tagline and a welcome paragraph beyond the tagline.
8. The navbar holds the AgentClinic brand and the Home and Complaints links.
9. The served page template extends the shared layout.
10. The layout defaults the page title to AgentClinic, and a page may override
    it with a nonempty title.

The Bootstrap checks accept only an official CDN host and a file name that the
Bootstrap distribution ships. A made-up host, path, or file does not pass. The
tagline check reads the rendered text, so markup inside the tagline does not
fail it.

## Case naming

A case id uses lower case, digits, and hyphens. It follows one of two forms.

| Form | Pattern | Use when |
| --- | --- | --- |
| Ordered | `<project>-<sequence>-<task>[-<variant>]` | A later task depends on an earlier task |
| Independent | `<project>-<task>[-<variant>]` | The task stands alone |

`<project>` names the product or the workspace of the case. `<task>` names the
task in one to four words. `<variant>` separates two cases of the same task.
`<sequence>` is two digits.

A variant comes after the complete `<task>` name. It is the last part of the
id, and the task keeps every one of its words before it. The case text names
the task, so a reader can tell where the task name ends. An example is
`agentclinic-01-home-page-compact`: the task is `home-page` and the variant is
`compact`.

Publication is the merge of a case to `main`. Before publication, the approver
can approve a corrected id. After publication, the id does not change.

Rules:

1. Add `<sequence>` only when a later task depends on an earlier task. The
   sequence states a task dependency. It does not state the order of eval
   runs.
2. Use two digits for `<sequence>`, and start at `01`.
3. Do not renumber a published case. A gap in the sequence is permitted when a
   planned task never becomes a case.
4. Keep an id stable after publication. An id holds no model, engine,
   milestone, author, date, or relative difficulty.
5. Add `<variant>` only when a task already has a case.

These examples show the two forms:

| Id | Form | Case |
| --- | --- | --- |
| `agentclinic-01-home-page` | Ordered | The home page of the first AgentClinic task |
| `agentclinic-01-home-page-compact` | Ordered | The compact variant of the first AgentClinic task |
| `agentclinic-02-complaints-board` | Ordered | The complaints board, which needs the home page |
| `agentclinic-03-add-complaint` | Ordered | The add action, which needs the complaints board |
| `agentclinic-04-resolve-reopen` | Ordered | The resolve and reopen actions, which need a complaint |
| `agentclinic-report-filter` | Independent | A report filter with no task dependency |
| `agentclinic-report-filter-csv` | Independent | The CSV variant of the report filter |

The first case of this repository was `cases/m3-home-page`. The name held the
milestone token `m3`, and rule 4 forbids it. The case files and the
provenance did not change, except for the `id` value in `case.yaml`. The
directory is now
[`cases/agentclinic-01-home-page`](../../cases/agentclinic-01-home-page/). The
rename changed the id and the content hash. The approver approved the new id
and the new hash. This rename was a correction before publication, because the
case had not merged to `main` at that time. Rule 4 permits a correction before
publication. A published id stays immutable, and the committed public trial
records keep the old id and the old hash as historical evidence.

## The case record

```yaml
id: agentclinic-01-home-page
title: The home page renders with an HTML5 document
inputs:
  instruction: instruction.md
  workspace: workspace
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
sandbox:
  hardware: local-gpu
  network: loopback-only
  artifacts: [workspace]
  toolchains: [pi, python, llama.cpp]
expected_output:
  checks:
    - grader_tests/test_phase1_home.py::test_app_module_exposes_the_fastapi_application
    - grader_tests/test_phase1_home.py::test_app_runs_uvicorn_with_reload_only_under_a_main_guard
    - grader_tests/test_phase1_home.py::test_home_declares_a_responsive_viewport
    - grader_tests/test_phase1_home.py::test_home_declares_the_python_favicon
    - grader_tests/test_phase1_home.py::test_home_has_html5_doctype
    - grader_tests/test_phase1_home.py::test_home_html_element_declares_english_language
    - grader_tests/test_phase1_home.py::test_home_loads_bootstrap_css_in_the_head
    - grader_tests/test_phase1_home.py::test_home_loads_the_bootstrap_bundle_after_the_page_content
    - grader_tests/test_phase1_home.py::test_home_renders_a_hero_with_tagline_and_welcome_paragraph
    - grader_tests/test_phase1_home.py::test_home_renders_a_navbar_with_brand_and_links
    - grader_tests/test_phase1_home.py::test_home_renders_the_shared_layout
    - grader_tests/test_phase1_home.py::test_home_still_has_navigation_links
    - grader_tests/test_phase1_home.py::test_home_still_returns_200_and_tagline
    - grader_tests/test_phase1_home.py::test_home_titles_the_page_agentclinic
  known_broken_check: grader_tests/test_phase1_home.py::test_home_html_element_declares_english_language
metadata:
  tags: [web, templating]
  source: provenance.json
```

Rules:

1. `instruction.md` must work without the transcript. A reader who has not seen
   the session must know what to build.
2. `workspace` is a directory. The loader reads no manifest for it, so the old
   `workspace.json {repo, commit}` form is gone. The directory holds the
   starting state.
3. `expected_output.checks` holds pytest node ids. The grader reports node ids,
   and the harness looks up each check by its node id. A bare function name
   does not match. The count is not fixed. The case record is the loader and
   proof authority. `grader/expected.json` is the copied review and reference
   input, and the real-case test checks that it equals the case record.
   `expected_output.known_broken_check` names the one check that the
   known-broken baseline must fail. It must be a member of
   `expected_output.checks`.
4. `sandbox` declares what the case needs: the hardware class, the network
   policy, the artifact paths, and the toolchains. The `hardware` value is a
   hardware class such as `local-gpu`, not a model name. The preflight compares
   the network policy with the agent phase policy. It also compares each
   toolchain name with `host.toolchain_paths`, and a missing name stops the
   trial. The `hardware` and `artifacts` fields are declarations. The host
   profile holds no hardware field, and the preflight does not read these two
   fields. A case cannot widen its own sandbox.
5. `interface` declares the HTTP test interface. `interface.command` is a
   nonempty argv list. It must contain the `{port}` placeholder. The harness
   replaces `{python}` with the Python executable from the verifier toolchain
   and `{port}` with a reserved loopback port. The application sandbox runs the
   command in the workspace copy. Hidden tests connect through
   `SATYRN_APPLICATION_URL` and do not import application code.
6. `metadata.source` points at `provenance.json`. Do not copy session content
   into `case.yaml`. `metadata` holds only `tags` and `source`. It does not
   accept a `model` field. A [model profile](../run-evals.md#one-case-with-two-model-profiles)
   selects the model for a trial, so a model change does not edit the case and
   does not change the content hash.
7. The case record holds no time limit. `CaseSpec` rejects `inputs.limits`. The
   agent timeout is part of `AgentSpec`, and the grader timeout is a module
   constant.

### Prompt sequences

`inputs` names exactly one of `instruction` or `prompts`. An `instruction`
case runs one prompt. A `prompts` case names a directory of Markdown files.
The loader sorts the files by name and keeps their text in order. The loader
refuses a prompts directory that holds no Markdown file, and it refuses an
empty prompt file.

A trial with a prompt sequence runs every prompt in order in one agent
session. The trial writes the joined text to `instruction.md` and keeps each
prompt at `prompts/NN.md`. Pi uses one session directory and the session id
`eval` for the sequence, and it writes one response trace at
`agent.trace.NN.jsonl` for each prompt. The trial combines those files into
`agent.trace.jsonl`. `satyrn-agent` receives the sequence through its prompt
sequence file and keeps its session events in the trial artifacts. The first
prompt that fails stops the trial.

Every sandboxed trial disables skills, extensions, prompt templates, context
files, themes, approvals, and MCP. Pi uses the tool list `read`, `bash`,
`edit`, and `write`. The timeout stays in `AgentSpec`: each Pi prompt command
has 600 seconds, and the single `satyrn-agent` sequence command has 1200
seconds. The
[prompt sequence policy](2026-12-25-prompt-sequence-policy-design.md) states
the full rule.

## Trial artifacts

The run root is an argument, and the command line defaults it to `runs/`. One
trial writes its workspace below `<run-root>/workspaces/<run-id>/` and its
record below `<run-root>/runs/<run-id>/`. The record names the artifact root as
`runs/<run-id>`, one level below the run root. Thus the default record path is
`runs/runs/<run-id>/result.json`. The attempt copies the selected model profile
to `model-profile.json` in the trial artifacts. The
[harness design](2026-12-13-eval-harness-design.md#the-public-record) states
the record fields.

## Baselines

A case carries two patches:

| Patch | Requirement |
| --- | --- |
| `known-good` | Every expected check passes. |
| `known-broken` | Exactly one check fails, and no other check fails. |

The check that proves the case needs no model, no network, and no GPU. It
applies each patch to a copy of the workspace, runs the grader in the selected
sandbox, and compares the result with the check list in the case record.

`expected_output.known_broken_check` names the one check that the known-broken
copy must fail. It must be a member of `expected_output.checks`. The proof
requires exactly one known-broken failure, and it must be the named check. The
real baseline-mutation test,
`test_known_broken_differs_only_by_missing_language`, shows that the two
baselines differ only in the language attribute.
`test_known_broken_fails_only_the_named_check` supplies the named-check
evidence: the proof reports the language check as the one failure.

A case without both patches is not a case. Remove it or finish it.

## Provenance and redaction

`provenance.json` holds the source of the case:

1. For a copy of a published suite, the suite URL, the commit, and the license
   record. The `agentclinic-01-home-page` case is a copy of a published MIT
   suite. Its license record has `status: licensed`, `identifier: MIT`, and
   `text: SUITE-LICENSE`. The case holds the license text in `SUITE-LICENSE`,
   at the case root, so a reader of the case can check the redistribution term.
2. The author and the reviewer.
3. The redaction record: the pattern names applied and the time.

The `license` record is an object with a `status` and the evidence for that
status. These are the allowed statuses:

| Status | Evidence | Publication |
| --- | --- | --- |
| `licensed` | A nonempty `identifier` and a `text` path to a license file below the case | Allowed |
| `unlicensed` | No `identifier` and no `text` | Refused |
| `permission-pending` | A nonempty `reference` to the permission request or its record | Refused |
| `permission-granted` | A nonempty `reference` to the permission record | Allowed |
| `permission-denied` | A nonempty `reference` to the permission record | Refused |

The `reference` is a link or a file reference that a reviewer can examine. The
loader checks that any named `text` file exists below the case directory. A
local prototype can use `permission-pending` with a manifest `local-only`
entry.

A case that comes from a recorded session also keeps the sanitized session
metadata in `recorded-session.json`. That file holds the source name and the
SHA-256 of the session file and the fixture. The `agentclinic-01-home-page`
case has no session file, so it has no session hash.

Rules:

1. Never commit a session file, a diff of a private repository, or a
   credential.
2. Replace private names with neutral names in the workspace and the
   instruction.
3. A case that cannot be reduced to a reproduction is not added.
4. A case holds a reduced reproduction, not the original repository. The
   `Provenance` model has no field for this statement, so the pull request that
   adds the case states it and `provenance.json` stays valid.

### Pi session conversion

A contributor converts one Pi JSONL session with this command:

```bash
uv run --frozen satyrn-evals pi-session \
  --session SESSION.jsonl \
  --fixture FIXTURE \
  --provenance provenance.json \
  --output OUTPUT_DIR
```

The supported Pi JSONL shape is one JSON object per non-empty line. Each
record has a string `type`. Records whose `type` is not `message` are ignored.
A `message` record has a `message` object with a string `role`. The converter
reads the `role: "user"` records in file order. Their `content` is a string or
a list of text blocks with `type: "text"` and a string `text`. The converter
joins the text blocks of one message with a newline. It skips a user message
with no text. A malformed line, an unsupported content block, or a session
with no user prompts is rejected.

The converter reads the redaction pattern names from `provenance.json`. It
replaces each declared pattern in the extracted prompts. It rejects the
session if a credential, home path, email address, or IP address remains. The
fixture is an explicit input path. The command writes `instruction.md`, a copy
of the fixture below `fixture/`, and `recorded-session.json` in the output
directory. The metadata holds the source name, the SHA-256 of the Pi session
file, the prompt count, the prompt-order SHA-256, and the fixture SHA-256.

The IP address redaction replaces any four-part dotted number that passes the
octet validation. A version string such as `1.2.3.4` therefore also becomes
`<ip-address>`. A prompt with such a version needs a manual review or a
narrower future pattern. A dotted form with a leading zero in an octet, such
as `001.2.3.4`, does not match.

The output is a sanitized input only. The converter does not add the case to
the manifest or approve it. A reviewer adds the case record and approval in
the normal review path. The existing `convert_recorded_session` converter
still rejects a recorded-session source whose declared hash does not match its
content.

## Manifest and approval

`manifest.json` is the only list of cases that a suite may run:

```json
{
  "cases": [
    {
      "id": "agentclinic-01-home-page",
      "sha256": "<content hash>",
      "approved_by": "name",
      "publication": "published"
    },
    {
      "id": "agentclinic-workshop-01-complaints-board",
      "sha256": "<content hash>",
      "approved_by": "name",
      "publication": "local-only",
      "suite": "agentclinic-workshop"
    },
    {
      "id": "agentclinic-workshop-02-add-complaint",
      "sha256": "<content hash>",
      "approved_by": "name",
      "publication": "local-only",
      "suite": "agentclinic-workshop",
      "requires": "agentclinic-workshop-01-complaints-board"
    }
  ]
}
```

The manifest owns the suite and prerequisite metadata. A case record does not
hold these fields, so adding or changing suite metadata does not change a case
content hash. `suite` is an optional suite name with lower case, digits, and
hyphens. `requires` is an optional prerequisite case id. The prerequisite must
be an approved case in the manifest and cannot be the case itself. The loader
refuses a manifest that names a self dependency or an unapproved prerequisite.

`requires` records task order only. The single-case commands still run one case
alone and do not start the prerequisite. The `list-cases --suite NAME` command
lists the cases of one suite in manifest order.

The `publication` field is `published` or `local-only`. It defaults to
`published` when it is omitted. A `published` case must have a `licensed` or
`permission-granted` license record. A `local-only` case can run on a local
host for prototype work, but it is not approved for publication. A
`permission-pending`, `permission-denied`, or `unlicensed` case cannot be
`published`. The loader enforces this rule and the rule that any named license
text file exists. The `suite` and `requires` fields are optional and their
rules are in [manifest and approval](#manifest-and-approval).

A change to any file in a case directory changes its hash and returns the case
to review. A case that is not in the manifest does not run.

## Review path

### Reviewer steps in this cycle

This repository has no workflow. A reviewer does these steps in the cycle pull
request, before approval:

| Step | Rule |
| --- | --- |
| Shape | The directory holds every required file |
| Schema | `case.yaml` and `provenance.json` parse and hold the required fields, and `CaseSpec` equals the generated `case.schema.json` |
| Redaction scan | No credential pattern, home path, email, or IP address |
| License and permission | The reviewer examined `provenance.license`: for `licensed`, the `identifier` and the `text` license file; for a permission state, the `reference`. The reviewer checked the manifest `publication` state. A published case is `licensed` or `permission-granted` |
| Fixture proof | `known-good` passes and `known-broken` fails only the named check |
| Hash | An edited case is absent from the manifest until approval again |

The fixture proof needs a qualified host profile and the sandbox. A reviewer
does the proof on such a host.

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

1. A case declares its network policy in `sandbox.network`. The value is
   `loopback-only` or `open`. The trial phase fixes the policy, and the
   preflight compares the declared value with the phase policy.
2. The case record holds no time limit. The agent timeout is part of
   `AgentSpec`, and the grader timeout is a module constant.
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

This design does not measure how closely a converted case matches the original
session. The converter produces a sanitized input and a reviewer approves the
resulting case. The design states the format only.

## Consequences

1. A contributor can author a case without reading engine code.
2. The engine choice affects the loader, not the case.
3. The case layer is work we own in every engine. Pydantic Evals supplies the
   case and report objects; the custom runner supplies neither.
