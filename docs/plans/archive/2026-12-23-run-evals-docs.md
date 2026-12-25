# Run-evals site and documentation cleanup plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development or superpowers:executing-plans to
> implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for
> tracking.

**Goal:** Publish `run-evals.md` in the site navigation and close the remaining
open run-evals documentation work in one superseding pull request.

**Architecture:** Start from the PR #51 documentation commit, reconcile it with
the merged harness, and add the operator-guide updates and the small #52
message cleanup. The Darwin cleanup code, its implementation plan, and its
guide changes split into PR #70 after review. This docs PR carries the
remaining documentation work.

**Tech Stack:** Markdown, Zensical, devenv, pytest, Ruff, ty, prek, GitHub CLI.

**Spec:** No new product contract; this implements issues #50, #52, and #55.
The Darwin cleanup cycle for #49 is in PR #70.

- Status: closed
- Date: 2026-12-23
- Issues: #50, #52, #55; related #49

## Global Constraints

- Keep the model pin, host-profile schema, public record schema, and existing
  case files unchanged.
- Do not implement the code changes in the #55 report comment that were
  recorded only for Roche: `--provider` default, startup progress logs, result
  summary output, `analyze` command, digest-error wording change, and timeout
  status change. Document current behavior and keep those notes as follow-up.
- Use simple-english Strict for all documentation.
- Use the Testing Value Gate. Use direct checks for documentation and update
  existing tests that quote the changed shell message.
- Do not edit historical records except the active specification that quotes
  the outdated shell message.

## Review Focus

- A reader can distinguish `qualify`, `run`, and result analysis.
- The guide explains why a trial uses private workspace/scratch/verifier
  directories and how to choose an external run root.
- The guide states that host-profile contents exclude context and sampling; the
  pinned values live in `SOURCE.json`.
- The guide explains the pinned-weights requirement and the digest mismatch
  case without promising an unknown download source.
- The shell skip message no longer contains `PR #31` in code or docs.
- The site nav includes `run-evals.md` and all new records.

## Tasks

- [x] **Task 1: Create the superseding branch.** Create
  `.worktrees/run-evals-docs` from PR #53 and cherry-pick PR #51's docs commit.
  Resolve the `docs/run-evals.md` and `zensical.toml` conflicts.
- [x] **Task 2: Complete the operator guide.** Add trial isolation and run-root
  guidance, host-profile contents, pinned-weight requirements, `qualify` versus
  `run` and analysis guidance, timeout/status explanations, and troubleshooting
  rows.
- [x] **Task 3: Clean the stale message (#52).** Update `devenv.nix`,
  `docs/run-evals.md`, and the active host-profile spec.
- [x] **Task 4: Verify.** Run the strict Zensical build and the relevant test
  and quality checks.
- [x] **Task 5: Publish and close.** Commit, push, open the superseding PR,
  close PRs #51 and #53 and issues #49, #50, #52, and #55 with a comment to
  Roche that the new PR contains the work.

## Result

- `uv run --frozen pytest -q`: 463 passed, 18 skipped, 26 subtests passed.
- `uv run --frozen zensical build --strict --clean`: passed.
- The stale grader-sync message no longer contains `PR #31` in `devenv.nix`,
  `docs/run-evals.md`, or the active host-profile specification.
- The guide now explains private trial isolation, external run roots,
  host-profile contents, `qualify` versus `run` and analysis, startup delay,
  timeout/status reporting, and the virtual-environment warning.
- Task 5 opened PR #56, closed PRs #51 and #53, and closed issues #50, #52,
  and #55 with a comment to Roche. The Darwin cleanup work moved to PR #70,
  and issue #49 stays open for that PR.
