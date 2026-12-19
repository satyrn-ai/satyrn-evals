# Publish project records on the documentation site implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Publish every Markdown record under `docs/` on the Zensical site, render `CONTRIBUTING.md` at `/contributing/`, link every page in navigation, add ADR 0004, and add the ADR index and record cross-links.

**Architecture:** Zensical builds every Markdown file under `docs/` once `exclude_docs` is empty. A small wrapper page renders `CONTRIBUTING.md` with the `include-markdown` plugin. Explicit navigation sections list every public page and keep the Roadmap external link. ADR 0004 records the durable publication rule and supersedes ADR 0003.

**Tech Stack:** Python 3.14, uv, devenv, Zensical 0.1.7, Zensical `include-markdown`, `zensical-glossary` 1.2.1, GitHub Actions, GitHub Pages.

**Spec:** [docs/specs/2026-12-19-publish-project-records-design.md](../../specs/2026-12-19-publish-project-records-design.md)

- Status: closed

**Issue:** [satyrn-evals#41](https://github.com/satyrn-ai/satyrn-evals/issues/41)

## Global Constraints

- Work on current `main` with the records that exist there. PR #30, #31, and
  #32 are stacked on other branches and do not exist on `main`. Do not stack
  this branch on them.
- Operate every project command inside the devenv shell: `devenv shell -- <command>`.
- Use ASD-STE100 Simplified Technical English, Issue 9, in Strict mode for every document change. Change only link targets, records required by the design, and the stated rule sections. Do not change the meaning or evidence in an existing record.
- Add no automated tests. The Testing Value Gate requires direct checks for static configuration and document text.
- Do not publish `README.md`, `AGENTS.md`, or skill files as site pages. Update only the `Documentation site` rule section in `AGENTS.md`.
- Use the deployed site URL `https://satyrn-ai.github.io/satyrn-evals/` for links from `CONTRIBUTING.md` to public pages. Use `https://github.com/satyrn-ai/satyrn-evals/blob/main/` for links from published pages to files outside `docs/`.
- List every public Markdown page in `nav`. A page outside the record directories gets its own top-level entry.
- Keep the glossary extension configuration unchanged. Make sure that generated glossary links use `https://satyrn-ai.github.io/satyrn-evals/glossary/`.
- If the publication review finds credentials, secrets, tokens, or private personal data in a record, add that path to `exclude_docs` and state the reason in the pull request. The repository is public. A record in `docs/` is already in Git, but the review must catch content that must not get wider reach.
- Commit messages on this branch use Conventional Commits.

## Review Focus

- A published Markdown page is missing from `nav`: a reader cannot reach it from the site. The final page-to-nav check must catch this.
- A link inside a fenced code block is treated as a live link: the check must ignore fenced blocks and inline code spans.
- A historical record gets glossary term links with a wrong base URL or a missing anchor: the built HTML check must catch this.
- `CONTRIBUTING.md` links lose their site prefix or GitHub target when rendered through the wrapper: the built `/contributing/` page check must catch this.
- The stale active glossary-pages plan remains published, or a new Markdown page from another merged pull request has no navigation entry: the page list and navigation check must catch this.
- A new record under `docs/` does not appear in `docs/adr/README.md` or in its navigation section: the ADR index and nav checks must catch this.

## Direct Check Helpers

Use these one-off Python standard-library checks during the tasks. Do not commit
them.

1. `/tmp/check_md_links.py`: accepts one or more file or directory paths. It scans Markdown
   outside fenced code blocks and inline code spans. It resolves each relative
   link target and each local heading anchor. It skips `http://`, `https://`,
   `mailto:`, and `#` links. It prints
   `OK: all local Markdown links and anchors resolve`, or each failure with
   `file:line` and target, and exits 1 on a failure.
2. `/tmp/check_site_links.py`: scans every `site/**/*.html` file. It records
   element `id` and `name` anchors and checks each local `href`. It skips
   `http://`, `https://`, `mailto:`, and `#` links. It resolves a path to a file
   or `index.html` and checks a fragment against the anchors. It prints
   `OK: all local HTML links and anchors resolve` or each failure, and exits 1
   on a failure.
3. `/tmp/check_nav.py`: reads `zensical.toml` and finds every Markdown file under
   `docs/`. It skips paths matched by `exclude_docs`. It compares the remaining
   page paths with the local entries in `nav`. It prints
   `OK: every Markdown page has a nav entry`, or each missing or extra entry,
   and exits 1 on a failure.

---

### Task 1: Record the expanded scope and add the publication ADR

**Files:**
- Create: `docs/adr/0004-publish-project-records.md`
- Modify: `docs/adr/README.md`
- Modify: `docs/adr/0001-use-open-weight-models.md`
- Modify: `docs/adr/0002-pydantic-evals-engine-nono-sandbox.md`
- Modify: `docs/adr/0003-zensical-github-pages-docs.md`
- GitHub issue: `#41`

**Interfaces:**
- Consumes: the approved design in `docs/specs/2026-12-19-publish-project-records-design.md` and the current ADR files.
- Produces: ADR 0004, the ADR index table, related-record links in ADR 0001 to ADR 0004, and the expanded issue #41 scope.

- [x] **Step 1: Update issue #41 to the expanded scope**

Set the title to `M2.5: Publish project records and cross-links`.

Replace the body with the approved scope. State these sections:

- `Ships`: publish every Markdown record under `docs/`, render `CONTRIBUTING.md` at `/contributing/`, add the ADR index and record cross-links, add ADR 0004, update `AGENTS.md` site rules, and make the strict build and link checks pass.
- `Excludes`: no `README.md`, `AGENTS.md`, or skill pages on the site; no theme, custom domain, workflow, or deployment changes; no new ADR other than ADR 0004; no automated tests.
- `Files`: link the design, this plan, and the modified and created files.
- `Direct checks`: link the design's testing section and name `uv run --frozen zensical build --strict --clean` and `uv run --frozen prek run --all-files --show-diff-on-failure`.

Verify with `gh issue view 41 --repo satyrn-ai/satyrn-evals`. Expected: the title and sections match this step.

- [x] **Step 2: Create ADR 0004**

Create `docs/adr/0004-publish-project-records.md` with the required ADR sections. Use this decision text:

> Build the Satyrn Evals documentation site from `docs/` with Zensical. Use the
> copied Satyrn brand theme and keep its font licence notice. Publish every
> Markdown record under `docs/` as a public page, including ADRs, specs, plans,
> research notes, the SDD process page, the glossary, and the contribution
> guide. Keep internal-only material outside `docs/` or in `exclude_docs`. Link
> every public page from the site navigation. Build pull requests strictly and
> deploy `main` to `https://satyrn-ai.github.io/satyrn-evals/` with GitHub
> Actions and GitHub Pages.

In `## Context & Rationale`, link ADR 0003 with the target
`0003-zensical-github-pages-docs.md` and state that ADR 0004 supersedes ADR 0003 for the publication policy and
carries forward the platform decisions. Link
[this design](../../specs/2026-12-19-publish-project-records-design.md) and
[issue #41](https://github.com/satyrn-ai/satyrn-evals/issues/41).

In `### Options Considered`, state the two rejected options from the design:
keep records excluded, or send readers to GitHub for each record.

In `## Impact & Next Steps`, state that a new Markdown file under `docs/` is
public by default, a new public page needs a navigation entry and valid links,
and a publication review is required before merge. Do not include the Zensical
version pin, the theme source commit, exclusion patterns, or navigation file
lists in ADR 0004.

- [x] **Step 3: Add the ADR index table**

In `docs/adr/README.md`, add an `## Index` section after the opening paragraph
and before `## File rules`. Use this table:

```markdown
| ADR | Date | Decision scope |
| --- | --- | --- |
| [0001 - Use open-weight models](0001-use-open-weight-models.md) | 2026-12-06 | Eval inference, model-assisted development, and review use open-weight models. |
| [0002 - Use Pydantic Evals as the eval engine and Nono as the sandbox](0002-pydantic-evals-engine-nono-sandbox.md) | 2026-12-13 | The eval engine, the default sandbox, and the authority of the public trial record. |
| [0003 - Use Zensical and GitHub Pages for the docs site](0003-zensical-github-pages-docs.md) | 2026-12-18 | The site generator, copied theme, and GitHub Pages deployment. Superseded by ADR 0004 for the publication policy. |
| [0004 - Publish project records](0004-publish-project-records.md) | 2026-12-19 | Every Markdown record under `docs/` is a public page with a site navigation link. |
```

Keep the existing `## File rules`, `## Propose and approve`, and
`## Replace a decision` sections unchanged.

- [x] **Step 4: Add the related record links**

In `docs/adr/0001-use-open-weight-models.md`, add links to the M1 spec
`../specs/2026-12-06-m1-sdd-process-design.md` and the M1 plan
`../plans/archive/2026-12-06-m1-sdd-process.md`. Keep the existing links.

In `docs/adr/0002-pydantic-evals-engine-nono-sandbox.md`, add links to
[Issue #8](https://github.com/satyrn-ai/satyrn-evals/issues/8),
[PR #21](https://github.com/satyrn-ai/satyrn-evals/pull/21), and the harness spec
`../specs/2026-12-13-eval-harness-design.md`. Keep the existing Issue #20,
verdict, PR #18, ADR 0001, and glossary links. Keep the pinned case-format
link because its target does not exist on `main`. Do not add an archived
harness plan link until PR #32 merges.

In `docs/adr/0003-zensical-github-pages-docs.md`, add links to the archived
docs-site plan `../plans/archive/2026-12-18-zensical-docs-site.md` and
[PR #35](https://github.com/satyrn-ai/satyrn-evals/pull/35). Keep the existing
Issue #34, Issue #6, and design links. Add this section at the end:

```markdown
## Superseded by

[ADR 0004](0004-publish-project-records.md) replaces the publication policy in
this record and carries forward its platform decisions.
```

- [x] **Step 5: Check the ADR links and commit**

Run:

```bash
python3 /tmp/check_md_links.py docs/adr
devenv shell -- uv run --frozen prek run --files docs/adr/README.md docs/adr/0001-use-open-weight-models.md docs/adr/0002-pydantic-evals-engine-nono-sandbox.md docs/adr/0003-zensical-github-pages-docs.md docs/adr/0004-publish-project-records.md --show-diff-on-failure
git add docs/adr
git commit -m "docs(adr): add the publication decision and ADR index"
```

Expected: the link script prints `OK: all local Markdown links and anchors resolve`. All hooks pass.

---

### Task 2: Fix record links and remove the stale active plan

**Files:**
- Modify: `docs/specs/2026-12-06-m1-sdd-process-design.md`
- Modify: `docs/specs/2026-12-13-eval-harness-design.md`
- Modify: `docs/plans/2026-12-13-eval-harness.md`
- Delete: `docs/plans/2026-12-18-sdd-process-glossary-pages.md`

**Interfaces:**
- Consumes: the `main` record set and the link rules in the design.
- Produces: a record set under `docs/` with only links that resolve on `main`, and one archived glossary-pages plan.

- [x] **Step 1: Point outside-docs links in the M1 spec to GitHub**

In `docs/specs/2026-12-06-m1-sdd-process-design.md`, replace the targets of the
two links to `../../.agents/skills/testing-value-gate/SKILL.md` with
`https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md`.
Replace the target of the link to `../../AGENTS.md#documentation-language` with
`https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#documentation-language`.
Keep the link text and the record text unchanged.

- [x] **Step 2: Fix the harness spec links**

In `docs/specs/2026-12-13-eval-harness-design.md`, replace the target of the
link to `../../.agents/skills/testing-value-gate/SKILL.md` with
`https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md`.
Change the case-format link target from
`2026-12-13-eval-case-format-design.md` to
`https://github.com/satyrn-ai/satyrn-evals/blob/83c0468/docs/specs/2026-12-13-eval-case-format-design.md`.
Keep the link text unchanged.

- [x] **Step 3: Fix the harness plan case-format link**

In `docs/plans/2026-12-13-eval-harness.md`, change the case-format link target
from `../specs/2026-12-13-eval-case-format-design.md` to
`https://github.com/satyrn-ai/satyrn-evals/blob/83c0468/docs/specs/2026-12-13-eval-case-format-design.md`.
Keep the link text unchanged.

- [x] **Step 4: Remove the stale active glossary-pages plan**

Run:

```bash
git rm docs/plans/2026-12-18-sdd-process-glossary-pages.md
```

Expected: Git stages the deletion of the active plan. The archived plan in
`docs/plans/archive/2026-12-18-sdd-process-glossary-pages.md` stays.

- [x] **Step 5: Check the record links and commit**

Run:

```bash
python3 /tmp/check_md_links.py docs
devenv shell -- uv run --frozen prek run --files docs/specs/2026-12-06-m1-sdd-process-design.md docs/specs/2026-12-13-eval-harness-design.md docs/plans/2026-12-13-eval-harness.md --show-diff-on-failure
git add docs/specs/2026-12-06-m1-sdd-process-design.md docs/specs/2026-12-13-eval-harness-design.md docs/plans/2026-12-13-eval-harness.md
git commit -m "docs: fix record links for site publication"
```

Expected: the link script prints `OK: all local Markdown links and anchors resolve`. All hooks pass.

---

### Task 3: Publish records and the contribution guide on the site

**Files:**
- Create: `docs/contributing.md`
- Modify: `zensical.toml`
- Modify: `CONTRIBUTING.md`
- Modify: `docs/index.md`
- Modify: `docs/sdd.md`
- Modify: `AGENTS.md`

**Interfaces:**
- Consumes: the ADR 0004 policy, the fixed record links, and the current `main` pages.
- Produces: strict site configuration, navigation entries for every page, a rendered `/contributing/` page, and updated site rules.

- [x] **Step 1: Review the publication content**

Inspect every record under `docs/` for credentials, secrets, tokens, or private
personal data. Run:

```bash
grep -rnE "/Users/|/home/|BEGIN [A-Z ]*PRIVATE KEY|api[_-]?key|password|secret|Bearer " docs
```

Inspect each match. Record the result in the pull request description. If the
inspection finds a credential or private personal data, add the path to
`exclude_docs` in Step 5 and state the reason in the pull request. Otherwise,
continue with no exclusion.

- [x] **Step 2: Add the contribution guide wrapper page**

Create `docs/contributing.md` with the front matter `title: Contributing` and
this include directive:

<pre><code>&#123;% include-markdown "../CONTRIBUTING.md" %}</code></pre>

Do not add a `# Contributing` heading in the wrapper.

- [x] **Step 3: Update the contribution guide links**

In `CONTRIBUTING.md`, keep the text and change these link targets:

- `docs/sdd.md` to `https://satyrn-ai.github.io/satyrn-evals/sdd/`.
- `docs/adr/README.md` to `https://satyrn-ai.github.io/satyrn-evals/adr/`.
- `docs/adr/0001-use-open-weight-models.md` to
  `https://satyrn-ai.github.io/satyrn-evals/adr/0001-use-open-weight-models/`.
- Both `AGENTS.md` and `AGENTS.md#quality-gate` to
  `https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md` and
  `https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#quality-gate`.

- [x] **Step 4: Update the home, SDD, and agent rules**

In `docs/index.md`, set the Project records list to:

```markdown
- [Development process](sdd.md)
- [Glossary](glossary.md)
- [Contributing](contributing.md)
- [Architecture decision records](adr/README.md)
- [Roadmap (GitHub Milestones)](https://github.com/satyrn-ai/satyrn-evals/milestones)
- [Repository](https://github.com/satyrn-ai/satyrn-evals)
```

In `docs/sdd.md`, change only the Architecture decision records link target in
the records table to `adr/README.md`. Keep the GitHub URLs for `AGENTS.md` and
the Testing Value Gate skill.

In `AGENTS.md`, replace the `## Documentation site` section body before the
build command with:

```markdown
The public site is built with Zensical from `docs/`. The configuration is
`zensical.toml`. The copied theme is in `docs/stylesheets/`, `docs/assets/`,
and `overrides/`. See
[ADR 0004](docs/adr/0004-publish-project-records.md).

Zensical publishes every Markdown file in `docs/` as a public page. Internal-only
material stays outside `docs/` or in `exclude_docs`. Add each public page to
`nav` in `zensical.toml`. Review every new record for credentials, tokens, host
paths, and personal data before merge.
```

Keep the build and local server commands and the remaining section content.

- [x] **Step 5: Update the Zensical configuration and navigation**

In `zensical.toml`:

1. Replace the comment above `exclude_docs` and remove `exclude_docs`. Use this comment:

```toml
# Zensical publishes every Markdown file in docs_dir as a public page.
# Internal-only material stays outside docs_dir or in exclude_docs.
```

2. Add `watch = ["CONTRIBUTING.md"]` after `docs_dir = "docs"`.
3. Replace `nav` with:

```toml
nav = [
  { "Home" = "index.md" },
  { "Development process" = "sdd.md" },
  { "Glossary" = "glossary.md" },
  { "Contributing" = "contributing.md" },
  { "Architecture decisions" = [
    "adr/README.md",
    "adr/0001-use-open-weight-models.md",
    "adr/0002-pydantic-evals-engine-nono-sandbox.md",
    "adr/0003-zensical-github-pages-docs.md",
    "adr/0004-publish-project-records.md",
    "adr/template.md",
  ] },
  { "Specifications" = [
    "specs/2026-12-06-m1-sdd-process-design.md",
    "specs/2026-12-13-eval-harness-design.md",
    "specs/2026-12-18-sdd-process-glossary-pages-design.md",
    "specs/2026-12-18-zensical-docs-site-design.md",
    "specs/2026-12-19-publish-project-records-design.md",
  ] },
  { "Plans" = [
    "plans/2026-12-13-eval-harness.md",
    "plans/2026-12-19-publish-project-records.md",
    "plans/archive/2026-12-06-m1-sdd-process.md",
    "plans/archive/2026-12-18-sdd-process-glossary-pages.md",
    "plans/archive/2026-12-18-zensical-docs-site.md",
  ] },
  { "Research" = [
    "research/2026-12-13-eval-framework-verdict.md",
  ] },
  { "Roadmap" = "https://github.com/satyrn-ai/satyrn-evals/milestones" },
]
```

If another pull request merged a Markdown page under `docs/` before this task,
add that page to the matching section. Keep the Roadmap entry as an external
URL.

4. Add this table at the end of `zensical.toml`:

```toml
[project.plugins.include-markdown]
enabled = true
```

- [x] **Step 6: Build and check the site**

Run:

```bash
devenv shell -- uv run --frozen zensical build --strict --clean
python3 /tmp/check_md_links.py docs
python3 /tmp/check_site_links.py site
python3 /tmp/check_nav.py
test -f site/contributing/index.html
test ! -f site/plans/2026-12-18-sdd-process-glossary-pages/index.html
```

Expected: the build succeeds. Each check prints its `OK` line. Both `test`
commands exit 0. Inspect `site/contributing/index.html` and confirm that the
contribution guide content appears once, the three site page links use the
`https://satyrn-ai.github.io/satyrn-evals/` prefix, and the two `AGENTS.md`
links use the GitHub URL. Inspect a built historical record, such as
`site/specs/2026-12-06-m1-sdd-process-design/index.html`, and confirm that
glossary term links use the glossary base URL and resolve.

- [x] **Step 7: Run hooks and commit**

Run:

```bash
devenv shell -- uv run --frozen prek run --files zensical.toml CONTRIBUTING.md AGENTS.md docs/contributing.md docs/index.md docs/sdd.md --show-diff-on-failure
git add zensical.toml CONTRIBUTING.md AGENTS.md docs/contributing.md docs/index.md docs/sdd.md
git commit -m "feat(site): publish project records and the contribution guide"
```

Expected: all hooks pass.

---

### Task 4: Check the complete branch, close the plan, and open the pull request

**Files:**
- Move: `docs/plans/2026-12-19-publish-project-records.md` to `docs/plans/archive/2026-12-19-publish-project-records.md`
- Modify: `docs/plans/archive/2026-12-19-publish-project-records.md`
- Modify: `zensical.toml`
- GitHub issue: `#41`

**Interfaces:**
- Consumes: all site, record, and navigation changes from Tasks 1 to 3.
- Produces: a closed archived plan with a result, a final passing direct-check run, and the cycle pull request.

- [x] **Step 1: Archive the plan and update its navigation path**

Run `git mv docs/plans/2026-12-19-publish-project-records.md docs/plans/archive/2026-12-19-publish-project-records.md`.
In the moved plan, change the Spec link target to
`../../specs/2026-12-19-publish-project-records-design.md` and change the plan
status line to `- Status: closed`. Add a `## Result` section
that states the published record set, the contribution guide page, ADR 0004,
the updated navigation, the direct checks, and the pull request link.

In `zensical.toml`, replace the Plans entry
`"plans/2026-12-19-publish-project-records.md"` with
`"plans/archive/2026-12-19-publish-project-records.md"`.

- [x] **Step 2: Run the complete direct checks**

Run:

```bash
devenv shell -- uv run --frozen zensical build --strict --clean
python3 /tmp/check_md_links.py docs README.md AGENTS.md CONTRIBUTING.md
python3 /tmp/check_site_links.py site
python3 /tmp/check_nav.py
test -f site/contributing/index.html
test -f site/adr/0004-publish-project-records/index.html
test ! -f site/plans/2026-12-18-sdd-process-glossary-pages/index.html
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
```

Expected: the strict build succeeds. Each check prints its `OK` line. The
three `test` commands exit 0. Every hook passes.

- [x] **Step 3: Commit the closed plan**

Run:

```bash
git add docs/plans/2026-12-19-publish-project-records.md docs/plans/archive/2026-12-19-publish-project-records.md zensical.toml
git commit -m "docs(site): close the publish project records plan"
```

Expected: Git records the rename and the configuration update.

- [x] **Step 4: Update issue #41 and open the pull request**

Update the issue #41 link to the archived plan and add the design and ADR 0004
links. Open the pull request with `Closes #41` and a description that lists:

- The direct checks from Step 2 with their results.
- The publication-content review result for the `docs/` records.
- Links to the design, the archived plan, and ADR 0004.
- The follow-up for the stacked PR #30, #31, and #32 pages in navigation and
  the pinned case-format links after those pull requests merge.
- Every review finding and its outcome after the PR review loop.

Before human review, use the PR review loop skill. Use it again after each push
to a reviewed pull request.

Expected: the pull request links issue #41 and contains the evidence.

## Result

Closed on 2026-12-19. The site now publishes every Markdown record under
`docs/`, including the ADR index, ADRs, ADR template, specs, plans, archived
plans, research notes, the SDD process page, the glossary, and the contribution
guide. The site renders `CONTRIBUTING.md` at `/contributing/` from its root
source. ADR 0004 records the publication policy and supersedes ADR 0003. The
navigation links every published page, and the ADR index lists ADR 0001 through
ADR 0004.

Direct checks:

- `uv run --frozen zensical build --strict --clean` passed.
- Markdown link checks passed for `docs/`, `README.md`, `AGENTS.md`, and
  `CONTRIBUTING.md`.
- Built HTML local link and anchor checks passed.
- The navigation check passed.
- `uv run --frozen prek run --all-files --show-diff-on-failure` passed.

The publication review found no credentials or private personal data in the
records. The stacked PR #30, #31, and #32 branches are not part of this cycle.
A follow-up adds their new records to navigation and replaces the pinned
case-format links with relative links after they merge.

Pull request: [satyrn-evals#43](https://github.com/satyrn-ai/satyrn-evals/pull/43).
