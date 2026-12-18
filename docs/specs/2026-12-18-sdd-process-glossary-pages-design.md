# SDD process and glossary pages

- Status: proposed design
- Date: 2026-12-18
- Issue: [satyrn-evals#6](https://github.com/satyrn-ai/satyrn-evals/issues/6)

## Purpose

This design completes the minimal public documentation site. The
[previous cycle](2026-12-18-zensical-docs-site-design.md) added the home page,
the Satyrn theme, and GitHub Actions deployment. This cycle publishes the SDD
process page and the glossary page.

The site is for contributors and readers of the public repository. A later
cycle adds pages for the "Evaluators" audience. The site also keeps the link to
the GitHub Milestones roadmap.

The GitHub Actions deployment item in issue #6 is complete. Update issue #6 to
remove that item and record this scope.

## Goals

- Publish `docs/sdd.md` and `docs/glossary.md` as public pages.
- Add `zensical-glossary==1.2.1` to the `dev` dependency group and link the
  first mention of each glossary term on a page to its glossary entry.
- Add navigation entries for the home page, the development process, the
  glossary, and the GitHub Milestones roadmap.
- Point the home page links to the new local pages and keep the other record
  links on GitHub.
- Update issue #6 and record this cycle in a spec and a plan.

## Non-goals and anti-goals

- Do not publish the ADRs, plans, research notes, specs, `AGENTS.md`, or skill
  files in this cycle.
- Do not copy `docs/sdd.md` or `docs/glossary.md` into new public pages. Each
  record keeps one source.
- Do not add the "Evaluators" role pages, project vision content, prior-art
  content, or eval implementation.
- Do not add a new ADR. [ADR 0003](../adr/0003-zensical-github-pages-docs.md)
  covers the site and theme decision.
- Do not add automated tests for static configuration, styles, or document
  text. Use the direct checks in [Testing](#testing).

## Current state

The site has one published page, `docs/index.md`. The configuration in
`zensical.toml` excludes `adr/`, `glossary.md`, `plans/`, `research/`,
`sdd.md`, and `specs/`.

`docs/sdd.md` is the SDD process record. It has these links to unpublished
files:

| Link in `docs/sdd.md` | New target |
| --- | --- |
| `../AGENTS.md#documentation-language` | `https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#documentation-language` |
| `adr/README.md` | `https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/adr/README.md` |
| `../.agents/skills/testing-value-gate/SKILL.md` | `https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md` |

The two `Testing Value Gate` links use the same GitHub URL. The links to
`glossary.md` stay relative because the glossary becomes a published page.

`docs/glossary.md` defines five terms with `##` headings: Engine adapter,
Exploratory screen, PR review loop, Preregistration, and Public trial record.
It has one local anchor link to `#preregistration`.

## Approaches

### Content source

1. **Publish the existing records (chosen).** Publish `docs/sdd.md` and
   `docs/glossary.md` directly. The records stay single-source, and the site
   shows the same text as the repository.
2. **Write separate public pages.** A new page must duplicate the record or
   become the new source. The two copies can drift. Reject this option.
3. **Publish all records.** This adds ADR, plan, research, and spec pages in
   this cycle. It grows the scope beyond issue #6. Reject this option.

### Glossary links

1. **Use `zensical-glossary` (chosen).** The extension adds underlined terms,
   hover tooltips, and links to the glossary entries. It keeps the term list in
   `docs/glossary.md`.
2. **Use a plain glossary page.** This needs no new dependency. Terms link only
   where the text links them. Reject this option because the glossary should
   teach the shared vocabulary.

### ADR publication

1. **Keep the ADRs out of scope (chosen).** The SDD page links to the ADR
   directory with a GitHub URL. This keeps the cycle small.
2. **Publish the ADR index and ADRs in this cycle.** This adds a publishing
   decision for durable records and a navigation group. Defer this to a later
   cycle if readers need it.

### Roadmap link

1. **Add a navigation link and keep the home page link (chosen).** The
   navigation gives every page a link to the GitHub Milestones roadmap.
2. **Keep the home page link only.** This is smaller, but a reader on the SDD
   page must return to the home page to find the roadmap. Reject this option.

## Decisions this design records

### Published pages and navigation

Remove `glossary.md` and `sdd.md` from `exclude_docs`. The exclusion list is
then `adr/`, `plans/`, `research/`, and `specs/`. Update the comment above
`exclude_docs` to state the public pages.

Set the navigation to:

```toml
nav = [
  { "Home" = "index.md" },
  { "Development process" = "sdd.md" },
  { "Glossary" = "glossary.md" },
  { "Roadmap" = "https://github.com/satyrn-ai/satyrn-evals/milestones" },
]
```

Zensical treats a navigation value that is not a Markdown page as a URL. Keep
the **Roadmap** entry as an external link.

The built site has pages at `index.html`, `sdd/index.html`,
`glossary/index.html`, and `404.html`. It has no pages from `adr/`, `plans/`,
`research/`, or `specs/`.

### Home page links

In `docs/index.md`, the **Development process** link points to `sdd.md`, and
the **Glossary** link points to `glossary.md`. The architecture decision
records, roadmap, and repository links stay as GitHub URLs.

### SDD page links

Rewrite the links listed in [Current state](#current-state) to their GitHub
URLs. Keep the `glossary.md` links in `docs/sdd.md` relative. Do not change the
text or meaning of the SDD record.

### Glossary extension

Add `"zensical-glossary==1.2.1"` to `[dependency-groups].dev` in
`pyproject.toml` and update `uv.lock`.

Add this configuration:

```toml
[project.markdown_extensions.zensical_glossary]
glossary_file = "glossary.md"
heading_level = 2
first_only = true
base_url = "https://satyrn-ai.github.io/satyrn-evals/glossary/"
```

The default term heading level is 2. Write it in the configuration so the
glossary format is clear. The `base_url` writes the deployed path out. A wrong
base path can pass locally and fail under the `/satyrn-evals/` site prefix.

The extension links the first prose occurrence of each term on each page. It
does not add a new link inside an existing Markdown link. On `docs/sdd.md`,
expect links for `exploratory-screen` and `preregistration` at minimum.

### Issue and records

Update the body of issue #6:

- Remove the "GitHub Actions deployment" item because #35 delivered it.
- Keep the SDD process page, the glossary, and the GitHub Milestones links.
- Link this design and the implementation plan.

Write a plan in `docs/plans/`. Add no new ADR. `AGENTS.md` keeps the rule that
internal records stay in `exclude_docs` until a cycle adds a public page. The
plan records the exact `exclude_docs` and `nav` changes.

## Testing

The Testing Value Gate directs us to direct verification for static
configuration, workflow YAML, and document text. This cycle adds no automated
tests.

Use these direct checks:

- `uv run --frozen zensical build --strict --clean` succeeds inside the
  devenv shell.
- `find site -name '*.html' | sort` prints only `site/404.html`,
  `site/glossary/index.html`, `site/index.html`, and `site/sdd/index.html`.
- The built SDD page has links to
  `https://satyrn-ai.github.io/satyrn-evals/glossary/#exploratory-screen` and
  `https://satyrn-ai.github.io/satyrn-evals/glossary/#preregistration`.
- The built SDD page has no relative link to `../AGENTS.md`, `adr/README.md`,
  or `../.agents/`.
- A local browser check shows the four navigation entries, the home page local
  links, the underlined glossary terms, and a hover tooltip. The browser check
  also confirms that the light and dark palettes still work.
- The relative-link check for the modified Markdown files passes.
- `uv run --frozen prek run --all-files --show-diff-on-failure` succeeds.

## Risks

- The extension can change how terms render in headings, code, or the glossary
  page. Check the built pages. Adjust the configuration only; do not change
  record text to fit the extension.
- A wrong `base_url` passes a local build and fails on GitHub Pages. Check the
  full deployed URL in the built HTML.
- Rewriting links in `docs/sdd.md` changes the process record. Change only the
  targets and check that every link resolves.
- Changing `exclude_docs` can publish an unintended page. Check the full list of
  built HTML files.

## Out of scope

- ADR pages and the ADR index.
- Publication of `AGENTS.md`, skill files, plans, research notes, and specs.
- The "Evaluators" audience pages.
- Project vision and prior-art content.
- Theme changes, a custom domain, and preview deployments.

## Consequences

- Readers get the SDD process and glossary on the styled site, and glossary
  terms link to their definitions with tooltips.
- Future pages that use glossary terms get term links automatically.
- `docs/sdd.md` now points to GitHub for its links to unpublished records.
- Every new public page still needs an `exclude_docs` and `nav` change.
