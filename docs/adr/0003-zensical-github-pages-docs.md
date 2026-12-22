# 2026-12-18 - Use Zensical and GitHub Pages for the docs site

## Decision

Build the Satyrn Evals public documentation site with Zensical 0.1.7 from
`docs/`. Use a copied Satyrn theme. Publish `main` to
`https://satyrn-ai.github.io/satyrn-evals/` with GitHub Actions and GitHub
Pages.

## Context & Rationale

[satyrn-evals#34](https://github.com/satyrn-ai/satyrn-evals/issues/34) adds
one public home page. [Issue #6](https://github.com/satyrn-ai/satyrn-evals/issues/6)
adds the SDD process page and the glossary page after this cycle.

The other Satyrn repositories use Zensical with `docs_dir = "docs"`. This
repository follows that layout. Zensical publishes every Markdown file in
`docs/` unless `exclude_docs` lists it, so the internal SDD records stay out
of the public site until a cycle publishes them.

The theme is a copy of the brand layer from `satyrn-pi`, which adopted it from
`satyrn-website` at commit `7508bd7`. The font files carry their licence
notice and page-view limit in `docs/assets/fonts/NOTICE.txt`.

The workflow uses the GitHub Pages artifact flow with pinned official actions
and the repository's devenv setup. Pull requests run a strict build and do not
deploy. A push to `main` deploys through the `github-pages` environment.

### Options Considered

- Use a separate `www/` source directory or publish all records. Both
  disagree with the other Satyrn repositories or publish internal records.
- Copy the `satyrn.ai` landing template or share the theme at build time. The
  first adds template code that one page does not need; the second couples the
  builds across repositories.
- Use `cssnr/zensical-action` or a `gh-pages` branch. The first installs
  Zensical outside `uv.lock`; the second uses the older branch deployment
  model without the Pages environment.

The design records the full comparison in
[the docs site design](../specs/2026-12-18-zensical-docs-site-design.md).
The archived plan records the delivery in
[the docs-site plan](../plans/archive/2026-12-18-zensical-docs-site.md), and
[PR #35](https://github.com/satyrn-ai/satyrn-evals/pull/35) contains the
implementation and review.

## Impact & Next Steps

- The repository gains a public site, a `dev` dependency on Zensical, and its
  first workflow on `main`.
- The theme is a copy. Brand changes in `satyrn-website` need a separate update
  here.
- Every new public page needs an `exclude_docs` and `nav` change. A new
  internal record directory must be added to `exclude_docs`.
- A custom domain, preview deployments, or analytics need a new decision.

## Superseded by

[ADR 0004](0004-publish-project-records.md) replaces the publication policy in
this record and carries forward its platform decisions.
