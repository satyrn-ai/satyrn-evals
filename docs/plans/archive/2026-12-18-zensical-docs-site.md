# Zensical docs site implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Publish one public Satyrn Evals home page with Zensical 0.1.7 and the Satyrn theme, deployed to GitHub Pages from GitHub Actions.

**Architecture:** Zensical builds from `docs/` and excludes the internal SDD records. The Satyrn theme is a copy of the brand layer and assets from the other Satyrn repositories. One workflow builds strict on pull requests and deploys `main` through the GitHub Pages artifact flow.

**Tech Stack:** Python 3.14, uv, devenv, Zensical 0.1.7, GitHub Actions, GitHub Pages.

**Spec:** [docs/specs/2026-12-18-zensical-docs-site-design.md](../../specs/2026-12-18-zensical-docs-site-design.md)

- Status: closed

**Issue:** [satyrn-evals#34](https://github.com/satyrn-ai/satyrn-evals/issues/34)

## Global Constraints

- Every project command runs in the devenv shell. Use
  `devenv shell -- <command>`.
- Python is 3.14. The Zensical dependency is `zensical==0.1.7` in the `dev`
  dependency group.
- `docs_dir = "docs"`, `site_dir = "site"`, and
  `site_url = "https://satyrn-ai.github.io/satyrn-evals/"`.
- Publish only `docs/index.md`. Exclude `adr/`, `glossary.md`, `plans/`,
  `research/`, `sdd.md`, and `specs/` with `exclude_docs`.
- The site makes no external font request. Use `font = false` and only the
  self-hosted `triplecharm-sans-webfont.woff2`.
- Copy the font `NOTICE.txt` with the font file. Do not change the font file.
- Pin each GitHub Action to a commit SHA with its release tag in a comment.
- Add `site/` to `.gitignore`.
- Use ASD-STE100 Simplified Technical English in Strict mode for all documents
  and site text.
- Do not add automated tests for static configuration, workflow YAML, styles,
  or document text. Use the direct checks in each task.

## Review Focus

- A new Markdown file under an internal record directory must not appear in
  `site/` when `exclude_docs` covers that directory.
- A link in `docs/index.md` must not point to a relative internal record path
  that is excluded from the build. Use GitHub URLs.
- The built site must not load Google Fonts or any external font URL.
- A pull request run must not deploy to GitHub Pages. Only a push to `main`
  deploys.
- The copied theme must still show the logo, favicon, light palette, and dark
  palette under Zensical 0.1.7.

---

### Task 1: Add the Zensical dependency and the base site

**Files:**
- Modify: `pyproject.toml`
- Generate: `uv.lock`
- Modify: `.gitignore`
- Create: `zensical.toml`
- Create: `docs/index.md`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces: `docs/index.md`, `zensical.toml`, and the locked `zensical`
  dependency that later tasks build and modify.

- [x] **Step 1: Add Zensical to the dev dependency group**

Add `"zensical==0.1.7",` to `[dependency-groups].dev` in `pyproject.toml`,
after `"ty==0.0.95",`.

- [x] **Step 2: Update the lock file**

Run:

```bash
devenv shell -- uv lock
```

Expected: `uv.lock` changes and contains a `zensical` package at version
`0.1.7`.

- [x] **Step 3: Ignore the build output**

Add this block to `.gitignore`:

```gitignore
# Zensical
site/
```

- [x] **Step 4: Create the home page**

Create `docs/index.md` with this content:

```markdown
---
title: Home
---

# Satyrn Evals

Satyrn Evals measures whether the Satyrn engine keeps a small local model on
track better than bare Pi. It uses retained evidence for those comparisons.

This project is under development. It does not yet provide an eval framework,
package, or supported user workflow.

## Project records

- [Development process](https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/sdd.md)
- [Glossary](https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/glossary.md)
- [Architecture decision records](https://github.com/satyrn-ai/satyrn-evals/tree/main/docs/adr)
- [Roadmap (GitHub Milestones)](https://github.com/satyrn-ai/satyrn-evals/milestones)
- [Repository](https://github.com/satyrn-ai/satyrn-evals)
```

- [x] **Step 5: Create the base Zensical configuration**

Create `zensical.toml` with this content:

```toml
[project]
site_name = "Satyrn Evals"
site_url = "https://satyrn-ai.github.io/satyrn-evals/"
site_description = "Evidence-driven eval harnesses for Satyrn agent work."
site_author = "Satyrn AI Contributors"
copyright = "&copy; 2026 Satyrn AI"

docs_dir = "docs"
site_dir = "site"
strict = true

# Zensical publishes every Markdown file in docs_dir unless exclude_docs lists
# its path. Only the home page is public in this cycle.
exclude_docs = """
adr/
glossary.md
plans/
research/
sdd.md
specs/
"""

nav = [
  { "Home" = "index.md" },
]

[project.theme]
language = "en"
# No Google Fonts request. Headings use the self-hosted Triple Charm Sans face
# from stylesheets/satyrn.css.
font = false
features = [
  "content.code.copy",
  "content.tooltips",
  "navigation.footer",
  "navigation.instant",
  "navigation.path",
  "navigation.sections",
  "navigation.top",
  "navigation.tracking",
  "search.highlight",
]

[[project.theme.palette]]
media = "(prefers-color-scheme: light)"
scheme = "default"
primary = "custom"
accent = "custom"
toggle.icon = "lucide/sun"
toggle.name = "Switch to dark mode"

[[project.theme.palette]]
media = "(prefers-color-scheme: dark)"
scheme = "slate"
primary = "custom"
accent = "custom"
toggle.icon = "lucide/moon"
toggle.name = "Switch to light mode"

[project.markdown_extensions.abbr]
[project.markdown_extensions.admonition]
[project.markdown_extensions.attr_list]
[project.markdown_extensions.def_list]
[project.markdown_extensions.footnotes]
[project.markdown_extensions.md_in_html]
[project.markdown_extensions.toc]
permalink = true
[project.markdown_extensions.pymdownx.highlight]
anchor_linenums = true
line_spans = "__span"
pygments_lang_class = true
[project.markdown_extensions.pymdownx.inlinehilite]
[project.markdown_extensions.pymdownx.superfences]
[project.markdown_extensions.pymdownx.details]
[project.markdown_extensions.pymdownx.tabbed]
alternate_style = true
combine_header_slug = true
[project.markdown_extensions.pymdownx.tasklist]
custom_checkbox = true

[project.validation]
shadowed_definitions = true
shadowed_footnotes = true
unresolved_footnotes = true
unresolved_references = true
```

- [x] **Step 6: Build the site and check the public pages**

Run:

```bash
devenv shell -- uv run --frozen zensical build --strict --clean
find site -name '*.html' | sort
```

Expected: the build succeeds. `find` prints only `site/404.html` and
`site/index.html`. No internal record page exists in `site/`.

- [x] **Step 7: Commit**

```bash
git add pyproject.toml uv.lock .gitignore zensical.toml docs/index.md
git commit -m "feat(site): add Zensical and the docs home page"
```

---

### Task 2: Add the Satyrn theme and wire it into the configuration

**Files:**
- Create: `docs/stylesheets/satyrn.css`
- Create: `docs/assets/fonts/triplecharm-sans-webfont.woff2`
- Create: `docs/assets/fonts/NOTICE.txt`
- Create: `docs/assets/favicon.svg`
- Create: `overrides/partials/logo.html`
- Modify: `zensical.toml`

**Interfaces:**
- Consumes: `zensical.toml` from Task 1.
- Produces: the theme assets that the workflow build in Task 3 includes.

- [x] **Step 1: Copy the theme files**

Run:

```bash
mkdir -p docs/stylesheets docs/assets/fonts overrides/partials
cp ~/projects/satyrn/satyrn-pi/docs/stylesheets/satyrn.css docs/stylesheets/satyrn.css
cp ~/projects/satyrn/satyrn-pi/docs/assets/fonts/triplecharm-sans-webfont.woff2 docs/assets/fonts/
cp ~/projects/satyrn/satyrn-pi/docs/assets/fonts/NOTICE.txt docs/assets/fonts/
cp ~/projects/satyrn/satyrn-website/src/assets/favicon.svg docs/assets/favicon.svg
cp ~/projects/satyrn/satyrn-website/overrides/partials/logo.html overrides/partials/logo.html
```

- [x] **Step 2: Update the provenance comment**

In `docs/stylesheets/satyrn.css`, replace the last sentence of the font
comment:

```text
Satyrn Pi adopts this stylesheet from satyrn-website at 7508bd7; this
   comment and those two blocks are the whole difference.
```

with:

```text
Satyrn Evals copies this stylesheet from satyrn-pi on 2026-12-18.
   Satyrn Pi adopted it from satyrn-website at 7508bd7; this comment and the
   omitted Outline and Script faces are the difference.
```

- [x] **Step 3: Wire the theme into `zensical.toml`**

In `[project]`, after `site_dir = "site"`, add:

```toml
extra_css = ["stylesheets/satyrn.css"]
```

In `[project.theme]`, after `language = "en"`, add:

```toml
custom_dir = "overrides"
favicon = "assets/favicon.svg"
```

- [x] **Step 4: Build and check the assets**

Run:

```bash
devenv shell -- uv run --frozen zensical build --strict --clean
grep -o 'stylesheets/satyrn.css\|assets/favicon.svg\|satyrn-mark' site/index.html | sort -u
test -f site/assets/fonts/triplecharm-sans-webfont.woff2 && echo "font copied"
! grep -R -n 'fonts.googleapis.com\|fonts.gstatic.com' site
find site -name '*.html' | sort
```

Expected: the build succeeds. `grep` prints the stylesheet, favicon, and
`satyrn-mark` matches. `test` prints `font copied`. The external font `grep`
prints nothing. `find` prints only `site/404.html` and `site/index.html`.

If the build fails or warns on a template path or configuration key, change
that value to match the installed Zensical 0.1.7 template or config schema,
then rerun the build.

- [x] **Step 5: Check the page in a browser**

Run:

```bash
devenv shell -- uv run --frozen zensical serve
```

Open `http://localhost:8000/`. Check the header logo mark, favicon, Triple
Charm headings, greige light page, charcoal dark page, and underlined links.
Switch the palette with the header toggle. Stop the server.

- [x] **Step 6: Run the quality gate**

```bash
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
```

Expected: all hooks pass.

- [x] **Step 7: Commit**

```bash
git add docs/stylesheets docs/assets overrides/partials/logo.html zensical.toml
git commit -m "feat(site): add the Satyrn theme"
```

---

### Task 3: Add the GitHub Actions Pages workflow

**Files:**
- Create: `.github/workflows/site.yml`

**Interfaces:**
- Consumes: the build command and `site/` output from Task 1 and Task 2.
- Produces: `.github/workflows/site.yml`, the Page deployment artifact flow.

- [x] **Step 1: Create the workflow**

Create `.github/workflows/site.yml` with this content:

```yaml
name: Site

# Builds the documentation site on pull requests and publishes `main` to
# GitHub Pages. Pull requests never deploy.
on:
  pull_request:
  push:
    branches:
      - main

permissions:
  contents: read

concurrency:
  group: pages
  cancel-in-progress: false

jobs:
  build:
    name: Strict site build
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - name: Configure Pages
        uses: actions/configure-pages@45bfe0192ca1faeb007ade9deae92b16b8254a0d # v6.0.0

      - name: Check out satyrn-evals
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false

      - name: Install Nix
        uses: cachix/install-nix-action@d9186cbdca7adedf113a159fa91f725a27866771 # v31
        with:
          extra_nix_config: |
            experimental-features = nix-command flakes
            accept-flake-config = true

      - name: Install devenv
        run: >-
          nix profile add --accept-flake-config
          "github:NixOS/nixpkgs/8edc0c72e3a38faf5434e40d1f19431125fe4b30#devenv"

      - name: Strict site build
        run: >-
          devenv shell -- uv run --frozen zensical build --strict --clean

      - name: Upload Pages artifact
        uses: actions/upload-pages-artifact@184611a949513b20f61dfa428290541c8711cfdf # v5.0.1
        with:
          path: site

  deploy:
    name: Publish to Pages
    needs: build
    if: github.event_name == 'push' && github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    permissions:
      pages: write
      id-token: write
    steps:
      - name: Deploy
        id: deployment
        uses: actions/deploy-pages@368f82528645a54fb793d4d04e342629a3f51346 # v5.0.1
```

- [x] **Step 2: Check the workflow configuration**

Run:

```bash
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
grep -n "if: github.event_name == 'push'" .github/workflows/site.yml
```

Expected: all hooks pass. `grep` prints the `if:` line in the `deploy` job.
The `deploy` job also has `needs: build`.

- [x] **Step 3: Enable GitHub Actions as the Pages source**

Run:

```bash
gh api --method POST repos/satyrn-ai/satyrn-evals/pages -f build_type=workflow
gh api repos/satyrn-ai/satyrn-evals/pages --jq .build_type
```

Expected: the second command prints `workflow`. If the Pages site exists,
use `--method PUT` for the first command. If the token lacks admin access,
record the manual setting in the PR description: Settings > Pages > Build and
deployment > Source = GitHub Actions.

- [x] **Step 4: Commit**

```bash
git add .github/workflows/site.yml
git commit -m "ci(site): deploy the docs site to GitHub Pages"
```

---

### Task 4: Record the decision and the agent rules

**Files:**
- Create: `docs/adr/0003-zensical-github-pages-docs.md`
- Modify: `AGENTS.md`

**Interfaces:**
- Consumes: the decisions in the approved spec.
- Produces: the ADR and the site rules in `AGENTS.md`.

- [x] **Step 1: Write ADR 0003**

Create `docs/adr/0003-zensical-github-pages-docs.md` with this content:

```markdown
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

## Impact & Next Steps

- The repository gains a public site, a `dev` dependency on Zensical, and its
  first workflow on `main`.
- The theme is a copy. Brand changes in `satyrn-website` need a separate update
  here.
- Every new public page needs an `exclude_docs` and `nav` change. A new
  internal record directory must be added to `exclude_docs`.
- A custom domain, preview deployments, or analytics need a new decision.
```

- [x] **Step 2: Update `AGENTS.md`**

Add a `## Documentation site` section between `## Development environment`
and `## Quality gate`:

```markdown
## Documentation site

The public site is built with Zensical from `docs/`. The configuration is
`zensical.toml`. The copied theme is in `docs/stylesheets/`, `docs/assets/`,
and `overrides/`. See
[ADR 0003](docs/adr/0003-zensical-github-pages-docs.md).

Zensical publishes every Markdown file in `docs/` unless `exclude_docs` lists
it. Keep the internal records in `exclude_docs` until a cycle adds a public
page.

Build the site inside the devenv shell:

```bash
uv run --frozen zensical build --strict --clean
```

Run the local server:

```bash
uv run --frozen zensical serve
```
```

In `## Quality gate`, add this paragraph after the `prek` command paragraph:

```markdown
After a change to the site, also run `uv run --frozen zensical build --strict
--clean`.
```

- [x] **Step 3: Check the links and the quality gate**

Run:

```bash
test -f docs/specs/2026-12-18-zensical-docs-site-design.md && echo "spec link ok"
test -f docs/adr/0003-zensical-github-pages-docs.md && echo "adr link ok"
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
```

Expected: both `test` commands print their `ok` line. All hooks pass.

- [x] **Step 4: Commit**

```bash
git add docs/adr/0003-zensical-github-pages-docs.md AGENTS.md
git commit -m "docs(site): record the Zensical and GitHub Pages decision"
```

---

### Task 5: Close the cycle records and run the final checks

**Files:**
- Modify: `docs/specs/2026-12-18-zensical-docs-site-design.md`
- Move: `docs/plans/2026-12-18-zensical-docs-site.md` to
  `docs/plans/archive/2026-12-18-zensical-docs-site.md`

**Interfaces:**
- Consumes: the files and results from Tasks 1 to 4.
- Produces: the approved spec, the archived plan, and the final check output.

- [x] **Step 1: Mark the spec approved**

Change `- Status: proposed design` in
`docs/specs/2026-12-18-zensical-docs-site-design.md` to `- Status: approved`.

- [x] **Step 2: Move the plan to the archive and add the result**

Run:

```bash
git mv docs/plans/2026-12-18-zensical-docs-site.md docs/plans/archive/2026-12-18-zensical-docs-site.md
```

Change `- Status: active` to `- Status: closed` in the moved plan.

Add a `## Result` section at the end of the moved plan with this content:

```markdown
## Result

Closed on 2026-12-18. Added `zensical==0.1.7`, `zensical.toml`,
`docs/index.md`, the Satyrn theme files, `.github/workflows/site.yml`,
ADR 0003, and the documentation site rules in `AGENTS.md`.

Direct checks:

- `uv run --frozen zensical build --strict --clean` succeeded.
- `site/` held only `index.html` and `404.html`.
- The built HTML referenced `stylesheets/satyrn.css`, the favicon, and the
  logo mark. It contained no Google Fonts URL.
- `site/assets/fonts/triplecharm-sans-webfont.woff2` existed.
- The browser check passed for the logo, favicon, headings, links, and both
  palettes.
- `uv run --frozen prek run --all-files --show-diff-on-failure` passed.

Add the pull request link here when the pull request opens.
```

- [x] **Step 3: Run the final checks**

Run:

```bash
devenv shell -- uv run --frozen zensical build --strict --clean
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
find site -name '*.html' | sort
git status --short
```

Expected: the build succeeds. All hooks pass. `find` prints only
`site/404.html` and `site/index.html`. `git status --short` shows only the
intended changes.

- [x] **Step 4: Commit**

```bash
git add docs/specs/2026-12-18-zensical-docs-site-design.md docs/plans/archive/2026-12-18-zensical-docs-site.md
git commit -m "docs(site): close the Zensical docs site plan"
```

## Result

Closed on 2026-12-18 and updated during [PR #35](https://github.com/satyrn-ai/satyrn-evals/pull/35). Added `zensical==0.1.7`, `zensical.toml`,
`docs/index.md`, the Satyrn theme files, `.github/workflows/site.yml`,
ADR 0003, and the documentation site rules in `AGENTS.md`.

Direct checks:

- `uv run --frozen zensical build --strict --clean` succeeded.
- `site/` held only `index.html` and `404.html`.
- The built HTML referenced `stylesheets/satyrn.css`, the favicon, and the
  logo mark. It contained no Google Fonts URL.
- `site/assets/fonts/triplecharm-sans-webfont.woff2` existed.
- The browser check passed for the logo, favicon, headings, links, and both
  palettes.
- `uv run --frozen prek run --all-files --show-diff-on-failure` passed.

Pull request: [satyrn-evals#35](https://github.com/satyrn-ai/satyrn-evals/pull/35).
