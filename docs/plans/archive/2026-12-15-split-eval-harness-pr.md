# Split the Eval Harness Pull Request Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace pull request #27 with three stacked pull requests for the eval framework, the AgentClinic case, and the documentation and research.

**Architecture:** Preserve `eval-harness` as the source branch. Build three branches from `origin/main` with clean snapshots of the reviewed source. Merge each lower branch into the next branch before adding its own files. Open stacked pull requests and run the review loop on each one.

**Tech Stack:** Git worktrees, Python 3.14, uv, pytest, GitHub CLI, and the project PR review loop.

**Spec:** `docs/specs/2026-12-13-eval-harness-design.md` on the `eval-harness` source branch

- Status: closed

## Global Constraints

- Preserve source branch `eval-harness` at commit `7c21ca5f7db70f6f439202a54df12c17e82c11a2`.
- Do not amend, rebase, squash, or force-push a reviewed pull request branch.
- Use one writer in each worktree at a time.
- Keep case-owned instructions, provenance, baselines, workspace, and grader files with the case.
- Keep historical public records and their case ids unchanged.
- Use `Part of #20` for the two lower pull requests. Use `Closes #20` for the top pull request.
- Run the PR review loop on every new pull request.
- Do not run a real model trial or the 12 real Nono rows for this file-only split.

## Review Focus

- A framework test can depend on the absent case or host profile. Run the framework suite without `cases/` or the evidence profile.
- A case test can depend on documentation files outside its branch. Run the case suite before adding the docs branch files.
- A snapshot can omit a root configuration file. Compare each branch tree with its assigned paths from the source tree.
- A lower pull request can close issue #20 too early. Check each pull request body before creation.
- A moved plan can break relative links. Run the tracked Markdown link check before closure.

---

### Task 1: Build the framework branch

**Files:**
- Copy from `eval-harness`: `src/`, `tests/`, `nix/`, `pyproject.toml`, `uv.lock`, `devenv.nix`, `devenv.yaml`, `devenv.lock`, `.gitignore`, `.pre-commit-config.yaml`, and `AGENTS.md`.
- Exclude: `cases/`, `docs/`, `README.md`, and `tests/cases/test_agentclinic_case.py`.

**Interfaces:**
- Consumes: Source branch `eval-harness` and base branch `origin/main`.
- Produces: Branch `eval-framework` with the package, generic tests, build files, and sandbox runtime.

- [ ] **Step 1: Copy the assigned paths**

Work in `.worktrees/eval-framework`. Copy only the assigned paths from `eval-harness`. Do not copy the real-case test or case fixture data.

- [ ] **Step 2: Remove real-case dependencies from generic tests**

Move case-specific fixtures or skip guards into the case branch if the generic suite needs them. Do not weaken generic loader, registry, record, or runtime assertions.

- [ ] **Step 3: Compare the framework tree with the source**

Run a path-by-path comparison for every assigned file. Make sure that `cases/` is absent and `docs/` has no changes from `origin/main`.

- [ ] **Step 4: Run the framework gate**

Run `uv run --frozen pytest`, basedpyright, ty, bare Ruff, and prek without a host profile. Expected: all applicable checks pass and no test needs the real case.

- [ ] **Step 5: Commit**

```bash
git commit -m "feat: add the Pydantic Evals harness"
```

### Task 2: Build the case branch

**Files:**
- Merge: Branch `eval-framework`.
- Copy from `eval-harness`: `cases/` and `tests/cases/test_agentclinic_case.py`.
- Modify only when needed: case-specific test fixtures.

**Interfaces:**
- Consumes: The complete framework branch.
- Produces: Branch `agentclinic-case` with the approved `agentclinic-01-home-page` case and its real-case proof.

- [ ] **Step 1: Advance the case branch to the framework head**

Merge `eval-framework` with a fast-forward merge before adding case files.

- [ ] **Step 2: Copy the case and real-case test**

Copy `cases/` and `tests/cases/test_agentclinic_case.py` from `eval-harness`. Keep the manifest id and hash unchanged from the reviewed source.

- [ ] **Step 3: Check case independence**

Compare every copied case file with the source. Make sure that the case test does not read project docs or research records.

- [ ] **Step 4: Run the case gate**

Run the full gate. Run the real fixture proof with the host profile by absolute path from the preserved `eval-harness` worktree. Expected: the registry loads the case and the fixture proof passes.

- [ ] **Step 5: Commit**

```bash
git commit -m "feat(cases): add the AgentClinic phase one case"
```

### Task 3: Build the docs and research branch

**Files:**
- Merge: Branch `agentclinic-case`.
- Copy from `eval-harness`: `docs/` and `README.md`.
- Preserve: This split plan until its closure step.

**Interfaces:**
- Consumes: The framework and case branches.
- Produces: Branch `eval-harness-docs` with the complete reviewed documentation and evidence.

- [ ] **Step 1: Advance the docs branch to the case head**

Merge `agentclinic-case` with a fast-forward merge before adding documentation files.

- [ ] **Step 2: Copy the documentation and research**

Copy `docs/` and `README.md` from `eval-harness`. Restore this split plan afterward if the copy removes it.

- [ ] **Step 3: Check records and links**

Compare every copied documentation file with the source. Check that public record JSON files retain their original case ids and hashes. Run tracked Markdown link checks.

- [ ] **Step 4: Run the docs branch gate**

Run the full gate with the real fixture proof. Expected: the same behavior as the source branch, with no missing linked file.

- [ ] **Step 5: Commit**

```bash
git commit -m "docs: record the eval harness design and evidence"
```

### Task 4: Open and review the stacked pull requests

**Files:**
- Modify: Pull request descriptions and review evidence on GitHub.
- Modify: this plan for closure, then move it to `docs/plans/archive/`.

**Interfaces:**
- Consumes: Three validated local branches and preserved PR #27.
- Produces: Three stacked pull requests and PR #27 marked as replaced.

- [ ] **Step 1: Push the branches**

Push `eval-framework`, `agentclinic-case`, and `eval-harness-docs` without force-push.

- [ ] **Step 2: Create the stack**

Create the framework pull request against `main`, the case pull request against `eval-framework`, and the docs pull request against `agentclinic-case`. Link PR #27 in every description.

- [ ] **Step 3: Run each review loop**

Run the PR review loop on the framework, case, and docs pull requests in that order. Continue the reviewer alternation with Kimi for the first new review. Apply approved fixes on the affected branch and merge lower-branch updates into dependent branches with normal commits.

- [ ] **Step 4: Replace PR #27**

Comment on PR #27 with all three replacement links. Close PR #27 as replaced by the stack. Keep its branch, worktree, and review evidence.

- [ ] **Step 5: Close this plan**

Record the three pull request links and review outcomes in `## Result`. Change the status to `closed`, move this plan to `docs/plans/archive/`, update affected links, and commit the result on the docs branch.

## Result

Closed on 2026-12-15. Three stacked pull requests replaced
[PR #27](https://github.com/satyrn-ai/satyrn-evals/pull/27), and PR #27 closed
unmerged as replaced. The source branch `eval-harness` stays at
`7c21ca5f7db70f6f439202a54df12c17e82c11a2`, and its worktree and review
evidence stay.

| Pull request | Scope | Head | Review result |
| --- | --- | --- | --- |
| [PR #30](https://github.com/satyrn-ai/satyrn-evals/pull/30) | The framework | `7e1e83e` | Cap after 3 rounds. 27 findings: 23 fixed, 3 declined, 1 deferred to [#33](https://github.com/satyrn-ai/satyrn-evals/issues/33) |
| [PR #31](https://github.com/satyrn-ai/satyrn-evals/pull/31) | The AgentClinic case | `02bfdca` | Cap after 3 rounds. 24 findings: 21 fixed, 3 declined |
| [PR #32](https://github.com/satyrn-ai/satyrn-evals/pull/32) | The documentation and research | `fc87d31` | Clean after 1 round. 10 findings: 6 fixed, 3 declined, 1 deferred to [#36](https://github.com/satyrn-ai/satyrn-evals/issues/36) |

The fixture proof passes on this host. A fresh real model trial is
[#36](https://github.com/satyrn-ai/satyrn-evals/issues/36). The
[harness verification note](../../research/2026-12-13-m3.3-harness-verification.md)
holds the evidence and the security limitation. The check outcome of a recorded
trial does not measure the agent, so do not read these results as a
model-quality claim.
