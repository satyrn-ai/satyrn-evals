# M1 SDD Process Implementation Plan

- Status: closed

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create the M1 process records that define how satyrn-evals plans, tracks, documents, and reviews work.

**Architecture:** Use plain Markdown records in the repository. Keep process rules in `docs/sdd.md`, current work in `ROADMAP.md`, deferred work in `BACKLOG.md`, and contributor instructions in `AGENTS.md`. Use separate glossary and ADR records. Reference the installed upstream `simple-english` skill without copying it.

**Tech Stack:** Markdown, Git, GitHub, ASD-STE100 Issue 9, and the upstream `simple-english` agent skill.

**Spec:** [M1 SDD process design](../../specs/2026-12-06-m1-sdd-process-design.md)

## Global Constraints

- Use ASD-STE100 Simplified Technical English, Issue 9, for every project document.
- Use the installed `simple-english` skill in Strict mode before documentation work.
- If the skill is unavailable, ask the user to install it from `https://github.com/AminBlg/SimpleEnglish`.
- Do not vendor the skill, add it as a submodule, or install it without user consent.
- Do not change code, identifiers, commands, paths, quoted errors, or verbatim evidence to satisfy language rules.
- Make every primary record readable as plain Markdown on GitHub.
- Put specs in `docs/specs/` and plans in `docs/plans/`.
- Keep each feature cycle small enough for one reviewable pull request.
- Require proportionate brainstorming, human approval before implementation, and review before close.
- Do not add sprints, estimates, fixed Satyrn Pi owners, or Satyrn Pi commands.
- Do not add automated tests for document text or static configuration. Use direct verification.

## Review Focus

- Missing `simple-english`: Task 2 must make the agent ask the user to install the skill and must not copy it into the repository.
- Small housekeeping work: Task 2 must retain brainstorming and review while making specs and plans conditional.
- Closed cycles and closed phases: Task 2 must keep closed rows and permit only whole-phase roadmap archives.
- Exploratory and decision-making eval runs: Task 2 must require a research note for the first and preregistration for the second.
- ADR replacement: Task 1 must require linked old and new records and a `superseded` status on the old record.
- AgentClinic deferral: Task 3 must keep M99 in the backlog with provenance, sensitive-data, destination, and acceptance conditions.

---

### Task 1: ADR and Glossary Records

**Files:**
- Create: `docs/adr/README.md`
- Create: `docs/adr/template.md`
- Create: `docs/glossary.md`

**Interfaces:**
- Consumes: The ADR policy and glossary requirement in the approved spec.
- Produces: ADR file rules, the ADR template, and canonical terms for Tasks 2 and 3.

- [x] **Step 1: Load the documentation rules**

Read the installed `simple-english` skill in Strict mode. Read the reference files that Strict mode requires. If the skill is unavailable, stop and ask the user to install it.

- [x] **Step 2: Write the ADR guide and template**

Use `docs/adr/NNNN-short-title.md` for real ADRs. Require a status, date, and related links. Include Context, Decision, Alternatives, and Consequences. Permit `proposed`, `accepted`, and `superseded`. Require two-way links when a new ADR replaces an old one. Keep the old ADR as history. Do not create a numbered ADR before a real decision exists.

- [x] **Step 3: Write the glossary**

Define ADR, feature cycle, phase, exploratory screen, preregistration, and reopen condition. Use one meaning for each term. Keep the definitions short and consistent with the approved spec.

- [x] **Step 4: Do a check of the records**

Run:

```bash
grep -F 'superseded' docs/adr/README.md docs/adr/template.md
grep -F 'Context' docs/adr/template.md
grep -F 'Alternatives' docs/adr/template.md
grep -F 'Consequences' docs/adr/template.md
git diff --check
```

Expected: Every command succeeds. The ADR guide also requires two-way links for supersession.

- [x] **Step 5: Commit**

```bash
git add docs/adr/README.md docs/adr/template.md docs/glossary.md
git commit -m "docs(process): add ADR and glossary records"
```

### Task 2: Core Process and Contributor Guidance

**Files:**
- Create: `docs/sdd.md`
- Create: `AGENTS.md`
- Create: `README.md`

**Interfaces:**
- Consumes: `docs/glossary.md` and `docs/adr/README.md` from Task 1.
- Produces: The process, documentation-language, and tracking rules used by the roadmap and backlog.

- [x] **Step 1: Write the SDD rules**

Document the tracking contract from the spec. Give issues, pull requests, milestones, roadmap rows, backlog entries, research, ADRs, and the glossary distinct purposes.

Require proportionate brainstorming and review for every cycle. Require a spec when product behavior or a public contract changes. Require a plan for dependent steps, substantial risk, external effects, or an uncertain implementation path. Do not require these documents for every small change.

Keep closed cycle rows in `ROADMAP.md`. Do not archive rows one at a time. Permit a linked historical roadmap file for a complete closed phase. Archive completed plans in `docs/plans/archive/`. Remove resolved, retired, and superseded backlog entries.

Require a research note for an exploratory screen. Require preregistration before a decision-making run. Record the dataset version and license, model and worker revisions, harness and grader revisions, settings, run count, baseline, metrics, and artifacts. Include cost and latency when they affect the decision.

Link the ADR guide and glossary. Include cycle closure, evidence, and retrospective rules.

- [x] **Step 2: Write `AGENTS.md`**

Link `docs/sdd.md`, `ROADMAP.md`, `BACKLOG.md`, `docs/glossary.md`, and `docs/adr/README.md`. Tell agents to read the SDD rules before they change a roadmap, spec, or plan.

State that all project documentation uses ASD-STE100 Issue 9. Link the upstream `simple-english` skill. Require Strict mode. If the skill is unavailable, tell the agent to ask the user to install it. Do not install or copy it without consent. State that no tool guarantees compliance or certification.

- [x] **Step 3: Write the README**

Give a short repository introduction. Explain that the project is establishing its process and eval direction. Link the SDD rules, roadmap, backlog, glossary, ADR guide, and contributor instructions. Do not claim that an eval framework or package exists.

- [x] **Step 4: Do a check of the process rules**

Run:

```bash
grep -F 'Do not archive rows one at a time' docs/sdd.md
grep -F 'product behavior or a public contract changes' docs/sdd.md
grep -F 'preregistration' docs/sdd.md
grep -F 'ask the user to install' AGENTS.md
grep -F 'https://github.com/AminBlg/SimpleEnglish' AGENTS.md
test ! -e skills/simple-english
test ! -e .agents/skills/simple-english
git diff --check
```

Expected: Every command succeeds. Direct review also confirms that small housekeeping work needs no spec or plan, but still needs proportionate brainstorming and review.

- [x] **Step 5: Commit**

```bash
git add docs/sdd.md AGENTS.md README.md
git commit -m "docs(process): define SDD and contributor rules"
```

### Task 3: Roadmap, Backlog, and Final Verification

**Files:**
- Create: `ROADMAP.md`
- Create: `BACKLOG.md`

**Interfaces:**
- Consumes: The process rules and records from Tasks 1 and 2.
- Produces: The current work index, initial bounded cycles, and deferred M99 entry.

- [x] **Step 1: Write the roadmap**

Start with `Now`. Name M1.1 as in flight and link its spec and plan. Name held, parked, and next work without repeating research or decisions.

Create initial phases for process, the documentation site, project vision and eval direction, prior-art research, the first alpha release, and ongoing development. Give each proposed cycle Cycle, Ships, Excludes, and Status cells. Split the first executable change, release automation, and the `0.1.0a5` publication into separate cycles. Add a process-retrospective cycle after the first three closed cycles. Use GitHub milestones only for user-visible releases or delivery boundaries.

- [x] **Step 2: Write the backlog**

Document the entry format: Area, Deferred, and Reopen. Add M99 for the AgentClinic migration. Reopen it only after the destination, license and provenance, sensitive-data review, and migration acceptance criteria are approved. Do not add a roadmap cycle for M99.

- [x] **Step 3: Check all local links and anchors**

Use a one-off Python standard-library script. Scan `README.md`, `AGENTS.md`, `ROADMAP.md`, `BACKLOG.md`, and all Markdown files under `docs/`. Resolve every relative file link and every local heading anchor. Ignore HTTP links, code spans, and code fences. Print `OK: all local Markdown links and anchors resolve` when all targets exist. Otherwise, print each source file and broken target and exit with status 1.

Expected: `OK: all local Markdown links and anchors resolve`.

- [x] **Step 4: Review against the approved spec**

Make sure that every deliverable exists and every global constraint has a
record. Make sure that M99 has no roadmap cycle. Make sure that every roadmap
cycle has all four required cells. Make sure that the roadmap separates cycle
closure from release publication. Run:

```bash
git diff --check
git status --short
```

Expected: No whitespace errors. Only the intended roadmap and backlog changes remain before commit.

- [x] **Step 5: Commit**

```bash
git add ROADMAP.md BACKLOG.md
git commit -m "docs(process): add roadmap and backlog"
```

## Result

Closed on 2026-12-06. Created the ADR guide and template, glossary, SDD rules,
contributor instructions, README, roadmap, and backlog. Added ten initial
cycles and kept M99 in the backlog with its reopen condition.

Direct checks passed for required records, roadmap shape, local file links,
heading anchors, Strict-mode word rules, em dashes, and Git whitespace. A fresh
reviewer found no Critical issues. Commit `42b5c73` fixed the two Important
findings about archive-link repair and closure-field locations.

The implementation plan is complete. M1.1 remains in flight until its pull
request merges.

Later decision: M5.3 uses `0.1a5`, the normalized form of `0.1alpha5` in issue
#1. This supersedes the version in Task 3 Step 1. See commit `67d1ebf`.

Later decision: `docs/glossary.md` keeps only new or potentially ambiguous
terms. The ADR definition moved to `docs/adr/README.md`. The feature cycle and
phase definitions moved to `docs/sdd.md`. See commit `6024054`.

Later approved additions in PR #4:

- The vendored PR review loop and its workflow in `6024054`.
- The explicit Superpowers requirement in `c417e3e`.
- The open-weight model ADR in `3619e1c`.
- The README and glossary refinements in `0ea25fb` and `6024054`.

The project owner approved these additions in the PR discussion.

Later decision: replace the vendored PR review loop with a direct reference to
the public `rochecompaan/pi-config` source. This supersedes the local-copy
approach in `6024054`.

Later decision: remove Exploratory screen and Preregistration from
`docs/glossary.md` because `docs/sdd.md` already defines them clearly.

Later approved process change: merging an ADR pull request approves the ADR.
The ADR guide and template remove explicit status fields. The new template uses
Decision, Context & Rationale, Options Considered, and Impact & Next Steps.
This supersedes the ADR instructions and checks in Review Focus and Task 1
Steps 2 and 4. See `docs/adr/0003-merge-adr-approval.md`.

Later correction: development process changes require an ADR, not a spec.
This supersedes the spec-trigger change in `16d1a18` and the old spec-trigger
instructions and check in Task 2 Steps 1 and 4. See `docs/sdd.md` and
`docs/adr/README.md`. Do not use the old grep commands as current acceptance
checks.

The process-only designs became ADRs. The PR review loop decision is
`docs/adr/0002-reference-pr-review-loop.md`.

Later approved process change: add the Testing Value Gate from the user's
global `AGENTS.md` to the project instructions. See
`docs/adr/0004-testing-value-gate.md`.

Later correction: place the glossary at `docs/glossary.md` for the Zensical
documentation build. Keep the maintenance rules extracted from Matt Pocock's
domain modeling skill. See `docs/adr/0005-place-glossary-in-docs.md`. This
supersedes the earlier root-glossary decision and path instructions.

Later approved process change: use unscheduled GitHub issues for the backlog.
AgentClinic migration is issue #5. Keep cycle status only in the roadmap and
use `docs/roadmap/archive.md` for closed phases. Research links promising work
to backlog issues. See `docs/adr/0006-track-backlog-in-github-issues.md`.
This supersedes the BACKLOG.md instructions and checks in Tasks 2 and 3.

Later approved process change: keep the Testing Value Gate in a project-local
skill and link it from `AGENTS.md`. Put the human AI-use policy in
`CONTRIBUTING.md`. See `docs/adr/0004-testing-value-gate.md`.
