# Publish project records on the documentation site

- Status: proposed design
- Date: 2026-12-19
- Issue: [satyrn-evals#41](https://github.com/satyrn-ai/satyrn-evals/issues/41)

## Purpose

This design expands issue #41 from an ADR index task into a public site change.
The site publishes every project record under `docs/`. It links every published
page from the site navigation. It also publishes the contribution guide from
its root source.

The site currently publishes only the home page, the SDD process page, and the
glossary page. A reader must use GitHub for the other records. The new design
keeps one source for each record and makes the record set visible on the site.

## Goals

- Publish every Markdown file under `docs/`, including the ADR index, ADRs,
  ADR template, specs, plans, archived plans, research notes, SDD page,
  glossary, home page, and future Markdown records.
- Render `CONTRIBUTING.md` as a site page at `/contributing/` from its root
  source.
- Add navigation sections and local links so every published page is reachable.
- Add the ADR index from issue #41 and the missing record links in ADR 0001,
  ADR 0002, and ADR 0003.
- Record the publication policy in ADR 0004 and supersede ADR 0003.
- Make the strict Zensical build and the relative-link checks pass.

## Non-goals and anti-goals

- Do not publish `README.md`, `AGENTS.md`, or `.agents/skills/` as site pages.
  Published pages link to `AGENTS.md` and the skill files on GitHub.
- Do not change the theme, the custom domain, the GitHub Pages workflow, or the
  deployment model.
- Do not add automated tests for static configuration or document text. The
  Testing Value Gate supports direct checks for this work.
- Do not link to a target that does not exist on `main` at implementation time.
- Do not change the meaning of a decision record. Replace only link targets and
  add the supersession record that the ADR rules require.

## Current state

`zensical.toml` sets `docs_dir = "docs"` and lists `adr/`, `plans/`,
`research/`, and `specs/` in `exclude_docs`. The site has four HTML files:
`index.html`, `sdd/index.html`, `glossary/index.html`, and `404.html`.

Zensical 0.1.7 follows these rules:

- A Markdown file under `docs/` becomes a page when no exclude rule matches it.
- A page that is not in `nav` still builds, but it has no navigation link.
- Zensical does not let `docs_dir` be `"."`. Root files are outside `docs_dir`.
- Zensical follows a symbolic link into `docs/`, but a relative link in the
  linked file uses the path of the link, not the root source path.
- The `include-markdown` compatibility plugin includes a file from outside
  `docs_dir`. Relative links in the included content keep their source paths.
- The strict build aborts on a warning. When all records are published today,
  it aborts on links to the missing case-format design, links from specs to
  `AGENTS.md` and the Testing Value Gate skill, and links in the contribution
  guide.

`docs/specs/2026-12-13-eval-case-format-design.md` does not exist on `main`.
PR #32 adds that file and moves the eval harness plan to the archive. PR #32
is stacked on PR #31, which is stacked on PR #30. This cycle does not wait for
those stacked pull requests. It publishes the records that exist on `main` and
keeps the pinned case-format links in place. A later cycle updates the new
pages in navigation and replaces the pinned links when the stacked pull
requests merge.

`docs/plans/2026-12-18-sdd-process-glossary-pages.md` is a stale active copy of
the closed plan in `docs/plans/archive/2026-12-18-sdd-process-glossary-pages.md`.

## Approaches

### Record publication

1. **Publish all records under `docs/` (chosen).** Remove `exclude_docs`. Each
   record stays in one place and the site shows the same text as the repository.
   The cost is that a new file under `docs/` is public by default.
2. **Keep the exclude list and add selected pages.** This publishes only pages
   that each cycle selects. It rejects plans, specs, and research notes unless
   each cycle repeats the work. Reject this option.
3. **Send readers to GitHub for each record.** This keeps the site small, but
   readers leave the styled site and cross-record links point to another host.
   Reject this option.

### Contribution guide

1. **Use an `include-markdown` wrapper (chosen).** Keep `CONTRIBUTING.md` as the
   single source and add `docs/contributing.md` as the site page. Change the
   links in `CONTRIBUTING.md` to deployed site URLs for published pages and
   GitHub URLs for `AGENTS.md`.
2. **Use a symbolic link in `docs/`.** Zensical includes the text, but the
   relative links resolve to the wrong site path. Reject this option.
3. **Move `CONTRIBUTING.md` into `docs/`.** This breaks the GitHub convention
   and the existing repository links. Reject this option.
4. **Add only a navigation link to GitHub.** This does not render the guide on
   the site. Reject this option.

### Navigation

1. **Use explicit navigation sections (chosen).** List every published page
   under sections such as Architecture decisions, Specifications, Plans, and
   Research. Keep the custom labels and the Roadmap external link.
2. **Use automatic navigation.** Removing `nav` links every page and needs less
   maintenance. It removes the custom labels and the Roadmap external link.
   Reject this option.

### Publication policy

1. **Add a short ADR 0004 that supersedes ADR 0003 (chosen).** ADR 0003 records a
   temporary exclusion rule with its platform decision. ADR 0004 carries
   forward the platform decisions and records the durable publication rule. ADR
   0003 stays as history.
2. **Keep the policy in the spec only.** This is smaller, but ADR 0003 keeps an
   impact rule that says new record directories must stay in `exclude_docs`.
   Reject this option.

## Decisions this design records

### Publication review

Before the implementation removes `exclude_docs`, review every record under
`docs/` for credentials, tokens, host-specific paths, and personal data. The
pull request author does the first review. The fresh reviewer and the human
reviewer confirm it during pull request review.

If a record fails the review, keep it internal. Add its path to `exclude_docs`
and state the reason in the pull request. ADR 0004 and the comment in
`zensical.toml` permit a named exclusion for internal-only material.

The repository is public. A record that sits in `docs/` is already in Git. The
site review still checks for content that must not get a wider reach.

### Site configuration

In `zensical.toml`:

- Remove the `exclude_docs` entries so every Markdown file under `docs/`
  publishes.
- Update the comment above `exclude_docs` to state that every Markdown file
  under `docs/` is public and that internal-only files stay outside `docs/`.
- Add `watch = ["CONTRIBUTING.md"]` so the preview rebuilds when the
  contribution guide changes.
- Enable the include plugin with `[project.plugins.include-markdown]` and
  `enabled = true`.
- Replace `nav` with sections for Home, Development process, Glossary,
  Contributing, Architecture decisions, Specifications, Plans, Research, and
  Roadmap. Each published Markdown page appears in its section. A Markdown page
  outside the record directories gets a top-level navigation entry with its
  page title. The Roadmap entry stays an external GitHub Milestones URL.
- A later cycle adds the pages from the stacked PR #30, #31, and #32 branches
  to the matching navigation section after they merge.

### Contribution guide page

Create `docs/contributing.md` with a front matter title and this include
directive:

<pre><code>&#123;% include-markdown "../CONTRIBUTING.md" %}</code></pre>

Do not add a second `# Contributing` heading. Zensical uses the included
heading for the page.

In `CONTRIBUTING.md`, keep the text unchanged and change these link targets:

- `docs/sdd.md` becomes `https://satyrn-ai.github.io/satyrn-evals/sdd/`.
- `docs/adr/README.md` becomes
  `https://satyrn-ai.github.io/satyrn-evals/adr/`.
- `docs/adr/0001-use-open-weight-models.md` becomes
  `https://satyrn-ai.github.io/satyrn-evals/adr/0001-use-open-weight-models/`.
- `AGENTS.md` and `AGENTS.md#quality-gate` become GitHub URLs under
  `https://github.com/satyrn-ai/satyrn-evals/blob/main/`.

The deployed site URLs work on the site page and on GitHub. The GitHub URLs
work on both locations for the unpublished agent instructions.

### Agent instructions and site rules

Update the `Documentation site` section in `AGENTS.md`. Replace the rule that
keeps internal records in `exclude_docs` with the new publication rule. The
section must state that every Markdown file under `docs/` is public, that
internal-only material stays outside `docs/` or in `exclude_docs`, and that
every public page needs a navigation entry. Point the ADR 0003 link in this
section to ADR 0004.

### Root files outside `docs/`

- `README.md` stays the repository landing page. The home page already covers
  its content, so the site does not render it as a second page.
- `AGENTS.md` and `.agents/skills/testing-value-gate/SKILL.md` remain internal
  repository files. Published pages link to them with GitHub URLs.
- `CONTRIBUTING.md` stays at the repository root and renders on the site through
  the wrapper page.

### Glossary behavior

Keep the `zensical-glossary` configuration unchanged. The extension adds term
links on every published page, including historical records and the ADR
template. The source text stays unchanged. Make sure that the generated links
use the glossary base URL and that they resolve.

### Page links and cross-links

- In `docs/index.md`, point Development process, Glossary, and Contributing to
  local pages. Point Architecture decision records to `adr/README.md`. Keep the
  Roadmap and Repository links on GitHub.
- In `docs/sdd.md`, point the ADR guide link to `adr/README.md`. Keep the links
  to `AGENTS.md` and the Testing Value Gate skill as GitHub URLs.
- In `docs/specs/2026-12-06-m1-sdd-process-design.md`, replace the relative
  links to `../../AGENTS.md#documentation-language` and the two links to
  `../../.agents/skills/testing-value-gate/SKILL.md` with GitHub URLs.
- In `docs/specs/2026-12-13-eval-harness-design.md`, replace the relative link
  to the Testing Value Gate skill with a GitHub URL. Change the case-format
  link target to the pinned URL
  `https://github.com/satyrn-ai/satyrn-evals/blob/83c0468/docs/specs/2026-12-13-eval-case-format-design.md`.
- In `docs/plans/2026-12-13-eval-harness.md`, change the case-format link target
  to the same pinned URL.
- Remove the stale active copy
  `docs/plans/2026-12-18-sdd-process-glossary-pages.md`. The archived plan holds
  the closed record and its result.
- Do not change links that sit inside fenced code blocks. They are quoted
  content, not live links.

### ADR records

- `docs/adr/README.md` gains an `## Index` table with columns ADR, Date, and
  Decision scope. It lists ADR 0001 through ADR 0004. Keep the existing rules for
  proposing, approving, and replacing decisions.
- ADR 0001 adds links to the M1 spec and the archived M1 plan. Keep its existing
  links.
- ADR 0002 adds links to Issue #8, PR #21, and the eval harness spec. Keep its
  existing links and keep the pinned case-format link because the target does
  not exist on `main`. A later cycle adds the archived eval harness plan link
  after PR #32 merges.
- ADR 0003 adds links to the archived docs-site plan and PR #35. It also gets a
  `## Superseded by` section with a link to ADR 0004. Keep its existing links.
- ADR 0004 records this durable policy: every Markdown file under `docs/` is a
  public page, internal-only material stays outside `docs/` or in
  `exclude_docs`, and every public page has a navigation entry. ADR 0004
  carries forward these decisions from ADR 0003: build from `docs/` with
  Zensical, use the copied Satyrn brand theme with its font licence notice, and
  build on pull requests and deploy `main` to GitHub Pages. ADR 0004 leaves the
  exact Zensical version, the theme source commit, the exclusion patterns, and
  the navigation file list to the configuration, spec, plan, and ADR 0003
  history.

### Issue record

Update issue #41 before implementation. Replace the small housekeeping scope
with the expanded site-publication scope. Link this design, the implementation
plan, and the new ADR from the issue.

## Testing

This cycle adds no automated tests. Use these direct checks inside the devenv
shell:

- `uv run --frozen zensical build --strict --clean` succeeds.
- Every Markdown file under `docs/` has a built HTML page. Check the page list
  against the Markdown list.
- Every built page appears in the site navigation. Check the navigation links
  against the page list.
- `docs/contributing.md` renders the content of `CONTRIBUTING.md` once. Check
  the built `site/contributing/index.html` file for the headings, the site
  URLs, and the GitHub URLs.
- The ADR index table lists ADR 0001 through ADR 0004 with dates and scopes.
- The `Documentation site` section in `AGENTS.md` states the new publication
  rule and links ADR 0004.
- Every relative link in the published Markdown files resolves. Ignore links
  inside fenced code blocks. Check every local `href` and heading anchor in the
  built HTML.
- The built HTML for a historical record shows glossary term links that point to
  the glossary base URL and resolve.
- No page appears for the stale active copy of the glossary-pages plan.
- `uv run --frozen prek run --all-files --show-diff-on-failure` succeeds.

## Stacked pull requests

PR #30 is based on `main`. PR #31 is based on PR #30. PR #32 is based on PR #31.
PR #32 adds the case-format design, moves the eval harness plan, and adds more
records and `docs/run-evals.md`. Its branch does not have the site files from
`main`.

This cycle does not stack on those branches. It publishes the records that
exist on `main`. It changes the two existing links to the case-format design to
the pinned commit URL and keeps the ADR 0002 pinned link. A later cycle adds
the stacked pull request pages to navigation and replaces the pinned links
with relative links after those pull requests merge.

## Risks

- Removing `exclude_docs` publishes every future file under `docs/`. Review new
  records for sensitive content before merge.
- The contribution guide uses the deployed site URL. If the site URL changes,
  update those links with the site configuration.
- Explicit navigation needs a new entry for each new page. A new page without
  an entry is still built and requires a review check.
- The stale active plan must be removed before publication. A copy in both
  places gives two pages with the same title.
- Link rewrites in historical records change only the target. Do not change the
  text, the meaning, or the evidence.

## Out of scope

- New ADRs other than ADR 0004.
- Publication of `README.md`, `AGENTS.md`, or skill files as site pages. The
  `AGENTS.md` update is a repository rule update, not a public page.
- Theme changes, a custom domain, preview deployments, analytics, or workflow
  changes.
- Spec, plan, or research content changes beyond link fixes required for the
  site build.

## Consequences

- Readers can find and open every project record on the styled site. Links
  between ADRs, specs, plans, and research notes stay on the site.
- Future Markdown files under `docs/` become public pages by default. Material
  that must stay internal must stay outside `docs/` or be added to
  `exclude_docs`.
- The site navigation and the ADR index need an entry for each new record.
- The contribution guide keeps one source and works on GitHub and the site.
- When PR #30, #31, and #32 merge, a follow-up cycle adds their new records to
  navigation and replaces the pinned case-format links with relative links.
