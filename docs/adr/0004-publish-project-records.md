# 2026-12-19 - Publish project records

## Decision

Build the Satyrn Evals documentation site from `docs/` with Zensical. Use the
copied Satyrn brand theme and keep its font licence notice. Publish every
Markdown record under `docs/` as a public page, including ADRs, specs, plans,
research notes, the SDD process page, the glossary, and the contribution
guide. Keep internal-only material outside `docs/` or in `exclude_docs`. Link
every public page from the site navigation. Build pull requests strictly and
deploy `main` to `https://satyrn-ai.github.io/satyrn-evals/` with GitHub
Actions and GitHub Pages.

## Context & Rationale

This record supersedes [ADR 0003](0003-zensical-github-pages-docs.md) for the
publication policy and carries forward its platform decisions.
[This design](../specs/2026-12-19-publish-project-records-design.md) and
[issue #41](https://github.com/satyrn-ai/satyrn-evals/issues/41) record this
cycle.

Readers need one place to find every project record and the links between the
records. The repository keeps one source for each record. The site shows that
record directly, so the site and the repository do not drift.

### Options Considered

- Keep internal records in `exclude_docs` and add selected pages each cycle:
  rejected because plans, specs, and research notes need repeated publication
  work.
- Link readers to GitHub for each record: rejected because readers leave the
  styled site and cross-record links change host.

## Impact & Next Steps

- A new Markdown file under `docs/` is a public page by default.
- A new public page needs a navigation entry and valid links.
- A record with content that must stay internal stays outside `docs/` or in
  `exclude_docs`.
- Review every new record for credentials, tokens, host paths, and personal
  data before merge.
- A later change to this policy needs a new ADR that supersedes this one.
