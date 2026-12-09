# M1 SDD Process Implementation Plan

- Status: closed

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create the M1 process records that define how Satyrn Evals plans, tracks, documents, and reviews work.

**Architecture:** Use plain Markdown records in the repository for durable process rules, specs, plans, research, glossary, and ADRs. Keep process rules in `docs/sdd.md`, human onboarding in `CONTRIBUTING.md`, and agent instructions in `AGENTS.md`. Use GitHub Milestones and GitHub Issues as the live roadmap without duplicating status in repository files. Reference the installed upstream `simple-english` skill without copying it.

**Tech Stack:** Markdown, Git, GitHub, ASD-STE100 Issue 9, and the upstream `simple-english` agent skill.

**Spec:** [M1 SDD process design](../../specs/2026-12-06-m1-sdd-process-design.md)

## Global Constraints

- Use ASD-STE100 Simplified Technical English, Issue 9, in Strict mode for every project document.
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
- Roadmap tracking: Task 2 and Task 3 must use undated GitHub Milestones and native GitHub issue/PR state without a repository roadmap file.
- Exploratory and decision-making eval runs: Task 2 must require a research note for the first and preregistration for the second.
- ADR replacement: Task 1 must require linked old and new records and a `## Superseded by` section on the old record.

---

### Task 1: ADR and Glossary Records

**Files:**
- Create: `docs/adr/README.md`
- Create: `docs/adr/template.md`
- Create: `docs/adr/0001-use-open-weight-models.md`
- Create: `docs/glossary.md`

**Interfaces:**
- Consumes: The ADR policy and glossary requirement in the approved spec.
- Produces: ADR file rules, the ADR template, ADR 0001, and reader-facing project terms for Tasks 2 and 3.

- [x] **Step 1: Load the documentation rules**

Read the installed `simple-english` skill in Strict mode. Read the reference files that Strict mode requires. If the skill is unavailable, stop and ask the user to install it.

- [x] **Step 2: Write the ADR guide, template, and ADR 0001**

Use `docs/adr/NNNN-short-title.md` for real ADRs. Put the proposal date in the title and include Decision, Context & Rationale, Options Considered (Optional), and Impact & Next Steps. Make merging the pull request into `main` the approval event, with no status field. Require two-way links and a `## Superseded by` section when a new ADR replaces an old one. Keep the old ADR as history. Record the open-weight model policy in `docs/adr/0001-use-open-weight-models.md`.

- [x] **Step 3: Write the glossary**

Define exploratory screen, PR review loop, and preregistration. Use one meaning for each term. Keep the definitions short, reader-facing, and consistent with the approved spec.

- [x] **Step 4: Do a check of the records**

Run:

```bash
git diff --check
```

Expected: No whitespace errors. Direct review shows that the ADR guide defines merge approval and two-way links for supersession. The template includes the required sections, ADR 0001 records the open-weight model policy, and the glossary stays reader-facing.

- [x] **Step 5: Commit**

```bash
git add docs/adr/README.md docs/adr/template.md docs/adr/0001-use-open-weight-models.md docs/glossary.md
git commit -m "docs(process): add ADR and glossary records"
```

### Task 2: Core Process, Testing Gate, and Entry-Point Guidance

**Files:**
- Create: `docs/sdd.md`
- Create: `AGENTS.md`
- Create: `CONTRIBUTING.md`
- Create: `README.md`
- Create: `.agents/skills/testing-value-gate/SKILL.md`

**Interfaces:**
- Consumes: `docs/glossary.md` and `docs/adr/README.md` from Task 1.
- Produces: The process, documentation-language, testing, and tracking rules used across the repository and GitHub Milestones.

- [x] **Step 1: Write the SDD rules**

Document the tracking contract from the spec. Give GitHub Milestones, GitHub Issues, pull requests, specs, plans, research, ADRs, and the glossary distinct purposes.

Require proportionate brainstorming and review for every cycle. Require a spec when product behavior or a public contract changes. Require a plan for dependent steps, substantial risk, external effects, or an uncertain implementation path. Do not require these documents for every small change.

Define GitHub Milestones as undated groups of related feature cycles that form the roadmap, and permit standalone issues for unscheduled ideas or one-off work. Use native GitHub state instead of custom status labels. Close cycles automatically through `Closes #N` in the pull request description. Archive completed plans in `docs/plans/archive/`.

Require a research note for an exploratory screen. Require preregistration before a decision-making run. Record the dataset version and license, model and worker revisions, harness and grader revisions, configuration, run count, baseline, metrics, and artifacts. Include cost and latency when they affect the decision.

Link the ADR guide, glossary, external PR review loop skill, and project-local Testing Value Gate. Include glossary maintenance, cycle closure, evidence, and retrospective rules.

- [x] **Step 2: Write `AGENTS.md` and `CONTRIBUTING.md`**

In `AGENTS.md`, link `docs/sdd.md`, GitHub Milestones, `docs/glossary.md`, `docs/adr/README.md`, `CONTRIBUTING.md`, and `docs/adr/0001-use-open-weight-models.md`. State the operating rules for Superpowers, PR review loop, open-weight models, and Testing Value Gate.

State that all project documentation uses ASD-STE100 Issue 9 in Strict mode, including repository documents, GitHub issues, and pull requests. Link the upstream `simple-english` skill. If the skill is unavailable, tell the agent to ask the user to install it. Do not install, copy, or vendor it without consent. State that language rules must not change code, identifiers, commands, paths, quoted errors, or verbatim evidence, and that no tool guarantees compliance or certification.

In `CONTRIBUTING.md`, document skill setup, the human AI-use accountability policy, and the open-weight model requirement.

- [x] **Step 3: Write the README**

Give a short repository introduction and current development status. Link the SDD rules, GitHub Milestones roadmap, glossary, ADR guide, contribution guide, and agent instructions. Do not claim that an eval framework or package exists.

- [x] **Step 4: Do a check of the process rules**

Run:

```bash
test ! -e skills/simple-english
test ! -e .agents/skills/simple-english
git diff --check
```

Expected: Every command succeeds. Direct review shows that `docs/sdd.md` defines tracking, archive, conditional spec and plan, and eval evidence rules. Direct review also shows that `AGENTS.md` states the ASD-STE100 and upstream `simple-english` rules without vendoring the skill.

- [x] **Step 5: Commit**

```bash
git add docs/sdd.md AGENTS.md CONTRIBUTING.md README.md .agents/skills/testing-value-gate/SKILL.md
git commit -m "docs(process): define SDD, testing gate, and contributor rules"
```

### Task 3: GitHub Milestones, Cycle Issues, and Final Verification

**Targets:**
- GitHub Milestones and Issues on `satyrn-ai/satyrn-evals`

**Interfaces:**
- Consumes: The process rules and records from Tasks 1 and 2.
- Produces: Initial GitHub milestones and bounded feature-cycle issues.

- [x] **Step 1: Create initial GitHub milestones and feature-cycle issues**

Create undated milestones for M1 (process and roadmap), M2 (documentation site), M3 (vision and eval direction), M4 (prior-art research), and M5 (first alpha release). Assign Issue #1 to M1. Create bounded feature-cycle issues under M2 through M5, splitting the first executable change, release automation, and the `0.1a5` publication into separate cycles. Create a standalone issue for the process retrospective after the first three closed cycles.

- [x] **Step 2: Do a check of all local links and anchors**

Use a one-off Python standard-library script. Scan `README.md`, `AGENTS.md`, `CONTRIBUTING.md`, `.agents/`, and all Markdown files under `docs/`. Resolve every relative file link and every local heading anchor. Ignore HTTP links, code spans, and code fences. Print `OK: all local Markdown links and anchors resolve` when all targets exist. Otherwise, print each source file and broken target and exit with status 1.

Expected: `OK: all local Markdown links and anchors resolve`.

- [x] **Step 3: Review against the approved spec**

Make sure that every deliverable exists and every global constraint has a record. Make sure that no repository roadmap file duplicates GitHub state. Make sure that the release cycles separate cycle closure from release publication. Run:

```bash
git diff --check
git status --short
```

Expected: No whitespace errors. Only the intended documentation changes remain before commit.

- [x] **Step 4: Commit**

```bash
git commit -m "docs(process): move roadmap tracking to GitHub Milestones"
```

## Result

Closed on 2026-12-06 and updated during [PR #4](https://github.com/satyrn-ai/satyrn-evals/pull/4) review. Created the shipped M1 process records: `README.md`, `CONTRIBUTING.md`, `AGENTS.md`, `docs/sdd.md`, `docs/glossary.md`, `docs/adr/README.md`, `docs/adr/template.md`, `docs/adr/0001-use-open-weight-models.md`, and `.agents/skills/testing-value-gate/SKILL.md`. Migrated roadmap tracking to undated GitHub Milestones and feature-cycle issues on `satyrn-ai/satyrn-evals`.

Direct checks passed for required records, local file links, heading anchors, and `git diff --check`. We reviewed all documentation against the `simple-english` skill in Strict mode.
