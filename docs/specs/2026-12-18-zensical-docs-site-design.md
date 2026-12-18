# Zensical docs home page and GitHub Pages deployment

- Status: proposed design
- Date: 2026-12-18
- Issue: [satyrn-evals#34](https://github.com/satyrn-ai/satyrn-evals/issues/34)

## Purpose

This design starts the public documentation site for Satyrn Evals. The first
cycle ships one home page. The site uses Zensical 0.1.7, the Satyrn brand
theme, and GitHub Pages.

[Issue #6](https://github.com/satyrn-ai/satyrn-evals/issues/6) follows this
work. Issue #6 adds the SDD process page and the glossary page.

## Goals

- Add `zensical==0.1.7` to the `dev` dependency group and lock it in
  `uv.lock`.
- Publish one home page at `docs/index.md` with the Satyrn brand styles.
- Build the site on pull requests and deploy `main` commits to GitHub Pages.
- Record the durable decision in ADR 0003 and the site rules in `AGENTS.md`.

## Non-goals and anti-goals

- Do not publish the internal records: `docs/sdd.md`, `docs/glossary.md`,
  `docs/adr/`, `docs/plans/`, `docs/research/`, and `docs/specs/`.
- Do not add the SDD process page or the glossary page in this cycle.
- Do not add a custom domain, pull request preview deployments, or a blog.
- Do not add automated tests for site configuration, styles, or document text.
  Use the direct checks in [Testing](#testing).

## Constraints

- The site source is `docs/`. The other Satyrn repositories use `docs/`.
  Zensical excludes the internal records with `exclude_docs`.
- The site URL is `https://satyrn-ai.github.io/satyrn-evals/`. The trailing
  slash is necessary for absolute links.
- The build output goes to `site/`. Add `site/` to `.gitignore`.
- The site makes no external font request. Zensical loads no Google Fonts
  (`font = false`). The site serves only the self-hosted Triple Charm Sans
  font.
- The font licence caps the face at 10,000 page views each month across all
  sites that serve it. Copy `NOTICE.txt` with the font file. Do not change the
  font file.
- Project commands run in the devenv shell with Python 3.14 and uv. The GitHub
  Actions workflow installs devenv as the existing CI check does.
- Pin each GitHub Action to a commit SHA with its release tag in a comment.
- All site text and records use ASD-STE100 Simplified Technical English in
  Strict mode.

## Approaches

### Site source

1. **Use a new source directory such as `www/`.** This keeps the public pages
   apart from the records. It also disagrees with the other Satyrn
   repositories. Reject this option.
2. **Use `docs/` and exclude the internal records (chosen).** This matches
   `satyrn-pi`, `satyrn-zen`, and `team-compass`. Each public page is an
   explicit change to `exclude_docs` and `nav`.
3. **Use `docs/` and publish all records.** This publishes specs, plans, and
   research before their audience and wording are ready. Reject this option
   for this cycle.

### Home page look

1. **Satyrn brand styles on a standard Zensical page (chosen).** Copy the
   brand layer, fonts, favicon, and inline logo partial. Keep the Zensical
   page layout. This matches `satyrn-pi` and scales to more pages.
2. **Copy the `satyrn.ai` landing template.** This copies the hero, the
   `home.html` override, and `space.js`. It adds template code that one page
   does not need. Reject this option.
3. **Share the theme from `satyrn-website` at build time.** No Satyrn
   repository does this, and it couples the builds across repositories.
   Reject this option.

### Deployment

1. **Use the GitHub Pages artifact workflow with the official actions
   (chosen).** Use `actions/configure-pages`, `actions/upload-pages-artifact`,
   and `actions/deploy-pages` at pinned versions. The build reads Zensical
   from `uv.lock`.
2. **Use the third-party `cssnr/zensical-action`.** This action installs
   Zensical outside the lock file and adds a third-party action to review.
   Reject this option.
3. **Push the build to a `gh-pages` branch.** This is the older GitHub Pages
   model. It needs branch write access and does not use the Pages
   environment. Reject this option.

## Decisions this design records

### Published pages

The Zensical configuration sets `docs_dir = "docs"` and `site_dir = "site"`.
`exclude_docs` lists `adr/`, `glossary.md`, `plans/`, `research/`, `sdd.md`,
and `specs/`. The navigation has one entry: `Home` to `index.md`.

`docs/index.md` states what Satyrn Evals is, its development status, and links
to the repository, the GitHub Milestones roadmap, and the development process
record. Links to internal records use their GitHub URLs because the site does
not publish those records. The page is the only published page.

### Zensical configuration

`zensical.toml` holds the site name, description, author, copyright, site URL,
source and output directories, favicon, stylesheet, template override
directory, and the single-page navigation. It disables the Google Fonts
loader. It uses the light and dark palettes from `satyrn-website`, with
`primary = "custom"` and `accent = "custom"`. It enables the content and
navigation features that the home page uses. It enables the Markdown
extensions from `satyrn-website` that the site needs.

### Theme provenance

Copy these files from `satyrn-pi`:

- `docs/stylesheets/satyrn.css`
- `docs/assets/fonts/triplecharm-sans-webfont.woff2`
- `docs/assets/fonts/NOTICE.txt`

Copy these files from `satyrn-website`:

- `docs/assets/favicon.svg`
- `overrides/partials/logo.html`

The `satyrn-pi` stylesheet is `satyrn-website` at commit `7508bd7` with the
Outline and Script font faces removed. Update the provenance comment to name
both repositories and this repository's copy date. Adjust the stylesheet,
config, and logo partial for Zensical 0.1.7 where the theme changed. Keep the
light and dark colour contrast.

### GitHub Actions workflow

Add `.github/workflows/site.yml`. The workflow runs on `pull_request` and on
`push` to `main`. The top-level permission is `contents: read`. The
concurrency group is `pages` with `cancel-in-progress: false`.

The `build` job configures Pages with `actions/configure-pages`, checks out
the repository with `actions/checkout`, installs Nix and devenv, and runs
`devenv shell -- uv run --frozen zensical build --strict --clean`. Use the
same Nix and devenv action revisions as `.github/workflows/ci.yml` on branch
`m2.3-ci`. Then upload `site/` with `actions/upload-pages-artifact`.

The `deploy` job needs the `build` job. It runs only for a push to `main`. It
uses the `github-pages` environment and the page URL from the deploy step. It
grants `pages: write` and `id-token: write` to the job. It runs
`actions/deploy-pages`.

Use these pinned action revisions:

- `actions/configure-pages@45bfe0192ca1faeb007ade9deae92b16b8254a0d`
  (v6.0.0)
- `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` (v7.0.1)
- `actions/upload-pages-artifact@184611a949513b20f61dfa428290541c8711cfdf`
  (v5.0.1)
- `actions/deploy-pages@368f82528645a54fb793d4d04e342629a3f51346`
  (v5.0.1)
- `cachix/install-nix-action@d9186cbdca7adedf113a159fa91f725a27866771`
  (v31)
- devenv from the Nixpkgs revision
  `8edc0c72e3a38faf5434e40d1f19431125fe4b30`

Set the repository Pages source to "GitHub Actions" one time. No workflow
deploys until this setting exists. The plan records the API call or the
manual setting.

### Records

Add ADR 0003 for the decisions to use Zensical, GitHub Pages, and a copied
theme with recorded provenance. Update `AGENTS.md` with the site commands,
the file locations, the publish rule, and the link to ADR 0003. Write a plan
in `docs/plans/` before implementation. Move the plan to
`docs/plans/archive/` with a `## Result` section at cycle close.

## Testing

The Testing Value Gate directs us to direct verification for static
configuration, workflow YAML, and document text. This cycle adds no automated
tests.

Use these direct checks:

- `uv run --frozen zensical build --strict --clean` succeeds inside the
  devenv shell.
- The build output contains `index.html` and no page from an internal record.
- `uv run --frozen prek run --all-files --show-diff-on-failure` succeeds.
- A local browser check shows the logo, favicon, headings, links, and the
  light and dark palettes.
- After merge, the workflow succeeds and
  `https://satyrn-ai.github.io/satyrn-evals/` serves the home page.

## Risks

- Zensical 0.1.7 can change template names or CSS class names from 0.0.51. Fix
  the stylesheet and template override during implementation.
- `main` has no workflow yet. Pull request #26 merged the CI workflow into
  `m2.2-dev-environment`. Keep `site.yml` separate so the two workflows do not
  conflict.
- `docs/` holds both records and site pages. A new Markdown file in `docs/`
  becomes public if `exclude_docs` does not list its directory. Check the
  build output for every new record directory.
- The font licence page-view limit applies across all sites that serve the
  face. The `NOTICE.txt` file records the limit.

## Out of scope

- The SDD process page and the glossary page. Issue #6 covers them.
- Publication of the specs, plans, ADRs, and research notes.
- A custom domain, analytics, search tuning, and pull request previews.
- Publication or release automation for the Python package.

## Consequences

- The repository gains a public home page, a Zensical dependency, and its
  first workflow on `main`.
- The theme is a copy. When `satyrn-website` changes its brand layer, this
  repository needs a separate update.
- Every future public page needs `exclude_docs` and `nav` changes. This keeps
  the public surface explicit.
