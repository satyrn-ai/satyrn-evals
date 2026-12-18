# SDD process and glossary pages implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publish the SDD process page and the glossary page with automatic glossary term links and a GitHub Milestones roadmap link.

**Architecture:** Zensical publishes `docs/sdd.md` and `docs/glossary.md` as site pages and keeps the other records excluded. The `zensical-glossary` extension links the first mention of each glossary term on a page. The home page and navigation point readers to the new pages.

**Tech Stack:** Python 3.14, uv, devenv, Zensical 0.1.7, `zensical-glossary` 1.2.1, GitHub Actions, GitHub Pages.

**Spec:** [docs/specs/2026-12-18-sdd-process-glossary-pages-design.md](../../specs/2026-12-18-sdd-process-glossary-pages-design.md)

- Status: closed

**Issue:** [satyrn-evals#6](https://github.com/satyrn-ai/satyrn-evals/issues/6)

## Global Constraints

- Every project command runs in the devenv shell. Use
  `devenv shell -- <command>`.
- Python is 3.14. Add `zensical-glossary==1.2.1` to the `dev` dependency
  group. Keep `zensical==0.1.7`.
- `docs_dir = "docs"` and
  `site_url = "https://satyrn-ai.github.io/satyrn-evals/"`.
- Publish only `docs/index.md`, `docs/sdd.md`, and `docs/glossary.md`. Keep
  `adr/`, `plans/`, `research/`, and `specs/` in `exclude_docs`.
- Links to unpublished records use GitHub URLs. Links to published pages stay
  relative.
- Glossary configuration uses `glossary_file = "glossary.md"`,
  `heading_level = 2`, `first_only = true`, and
  `base_url = "https://satyrn-ai.github.io/satyrn-evals/glossary/"`.
- Use ASD-STE100 Simplified Technical English in Strict mode for all documents
  and site text.
- Do not add automated tests for static configuration, styles, or document
  text. Use the direct checks in each task.

## Review Focus

- A new Markdown file under `adr/`, `plans/`, `research/`, or `specs/` must
  not appear in `site/` when `exclude_docs` covers that directory.
- A link in the built SDD page must not point to a relative unpublished record
  path such as `../AGENTS.md`, `adr/README.md`, or `../.agents/`.
- A glossary term link in the built SDD page must use the deployed
  `/satyrn-evals/glossary/` path, not `/glossary/`.
- Auto-linking must not add a second link inside the existing PR review loop
  link or inside code blocks.
- The home page and navigation must reach the new pages, and the roadmap link
  must go to the GitHub Milestones page.

---

### Task 1: Publish the SDD process and glossary pages

**Files:**
- Modify: `zensical.toml`
- Modify: `docs/index.md`
- Modify: `docs/sdd.md`

**Interfaces:**
- Consumes: the current site configuration and the records on `main`.
- Produces: published `sdd.md` and `glossary.md` pages, four navigation
  entries, local home page links, and GitHub URLs for unpublished SDD links.

- [x] **Step 1: Update the Zensical configuration**

In `zensical.toml`, replace the comment above `exclude_docs` and the
`exclude_docs` value with:

```toml
# Zensical publishes every Markdown file in docs_dir unless exclude_docs lists
# its path. The public pages are the home page, the SDD process, and the
# glossary.
exclude_docs = """
adr/
plans/
research/
specs/
"""
```

Replace `nav` with:

```toml
nav = [
  { "Home" = "index.md" },
  { "Development process" = "sdd.md" },
  { "Glossary" = "glossary.md" },
  { "Roadmap" = "https://github.com/satyrn-ai/satyrn-evals/milestones" },
]
```

- [x] **Step 2: Point the home page links at the local pages**

In `docs/index.md`, change the **Development process** link target from
`https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/sdd.md` to `sdd.md`.
Change the **Glossary** link target from
`https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/glossary.md` to
`glossary.md`. Keep the architecture decision records, roadmap, and repository
links unchanged.

- [x] **Step 3: Change the SDD page links to GitHub URLs**

In `docs/sdd.md`, make these target changes:

- `../AGENTS.md#documentation-language` becomes
  `https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#documentation-language`.
- `adr/README.md` becomes
  `https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/adr/README.md`.
- Both `../.agents/skills/testing-value-gate/SKILL.md` targets become
  `https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md`.

Keep the `glossary.md` link targets unchanged.

- [x] **Step 4: Build the site and check the pages and links**

Run:

```bash
devenv shell -- uv run --frozen zensical build --strict --clean
find site -name '*.html' | sort
grep -o 'https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#documentation-language' site/sdd/index.html | wc -l
grep -o 'https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/adr/README.md' site/sdd/index.html | wc -l
grep -o 'https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md' site/sdd/index.html | wc -l
grep -Eo 'href="(\.\./AGENTS\.md|adr/README\.md|\.\./\.agents/)' site/sdd/index.html | wc -l
python3 - <<'EOF'
import pathlib, re
files = [pathlib.Path("docs/index.md"), pathlib.Path("docs/sdd.md"), pathlib.Path("docs/glossary.md")]
bad = []
for f in files:
    text = re.sub(r"```.*?```", "", f.read_text(), flags=re.S)
    for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", text):
        if target.startswith(("http://", "https://", "#", "mailto:")):
            continue
        if not (f.parent / target.split("#")[0]).resolve().exists():
            bad.append(f"{f} -> {target}")
print("\n".join(bad) if bad else "all relative links ok")
EOF
```

Expected: the build succeeds. `find` prints only `site/404.html`,
`site/glossary/index.html`, `site/index.html`, and `site/sdd/index.html`. The
three `grep -o ... | wc -l` commands print `1`, `1`, and `2`. The next one
prints `0`. The Python check prints `all relative links ok`.

- [x] **Step 5: Check the pages in a browser**

Run:

```bash
devenv shell -- uv run --frozen zensical serve -a 127.0.0.1:8123
```

Open `http://127.0.0.1:8123/satyrn-evals/`. Check that the navigation has
Home, Development process, Glossary, and Roadmap. Check that the home page
Development process and Glossary links open the local pages. Check that the
SDD page loads with the GitHub links, and the glossary page shows the five
terms. Check the light and dark palettes. Stop the server.

- [x] **Step 6: Run the quality gate**

```bash
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
```

Expected: all hooks pass.

- [x] **Step 7: Commit**

```bash
git add zensical.toml docs/index.md docs/sdd.md
git commit -m "feat(site): publish the SDD process and glossary pages"
```

---

### Task 2: Add automatic glossary term links

**Files:**
- Modify: `pyproject.toml`
- Generate: `uv.lock`
- Modify: `zensical.toml`

**Interfaces:**
- Consumes: the published glossary page from Task 1.
- Produces: `zensical-glossary` term links and tooltips on site pages.

- [x] **Step 1: Add `zensical-glossary` to the dev dependency group**

Add `"zensical-glossary==1.2.1",` to `[dependency-groups].dev` in
`pyproject.toml`, after `"zensical==0.1.7",`.

- [x] **Step 2: Update the lock file**

Run:

```bash
devenv shell -- uv lock
```

Expected: `uv.lock` changes and contains a `zensical-glossary` package at
version `1.2.1`.

- [x] **Step 3: Enable the glossary extension**

In `zensical.toml`, add this table before `[project.validation]`:

```toml
[project.markdown_extensions.zensical_glossary]
glossary_file = "glossary.md"
heading_level = 2
first_only = true
base_url = "https://satyrn-ai.github.io/satyrn-evals/glossary/"
```

- [x] **Step 4: Build and check the term links**

Run:

```bash
devenv shell -- uv run --frozen zensical build --strict --clean
grep -o 'https://satyrn-ai.github.io/satyrn-evals/glossary/#[a-z-]*' site/sdd/index.html | sort -u
grep -o 'https://github.com/rochecompaan/pi-config/tree/main/skills/pr-review-loop' site/sdd/index.html | wc -l
grep -o 'glossary/#pr-review-loop' site/sdd/index.html | wc -l
grep -o 'href="/glossary/' site/sdd/index.html | wc -l
```

Expected: the build succeeds. The first `grep` prints at least:

```text
https://satyrn-ai.github.io/satyrn-evals/glossary/#exploratory-screen
https://satyrn-ai.github.io/satyrn-evals/glossary/#preregistration
```

The next three commands print `1`, `0`, and `0`. No term link uses a bare
`/glossary/` path.

- [x] **Step 5: Check the term links and tooltip in a browser**

Run:

```bash
devenv shell -- uv run --frozen zensical serve -a 127.0.0.1:8123
```

Open `http://127.0.0.1:8123/satyrn-evals/sdd/`. Check that "exploratory
screen" is underlined, shows a tooltip on hover, and links to the glossary
entry. Check that the "PR review loop" link still opens the pi-config skill.
Check the glossary page and the light and dark palettes. Stop the server.

- [x] **Step 6: Run the quality gate**

```bash
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
```

Expected: all hooks pass.

- [x] **Step 7: Commit**

```bash
git add pyproject.toml uv.lock zensical.toml
git commit -m "feat(site): link glossary terms on the site"
```

---

### Task 3: Update issue #6 and close the cycle records

**Files:**
- Modify: `docs/specs/2026-12-18-sdd-process-glossary-pages-design.md`
- Move: `docs/plans/2026-12-18-sdd-process-glossary-pages.md` to
  `docs/plans/archive/2026-12-18-sdd-process-glossary-pages.md`

**Interfaces:**
- Consumes: the results from Tasks 1 and 2.
- Produces: the updated issue #6, the approved spec, and the archived plan.

- [x] **Step 1: Update issue #6**

Run:

```bash
cat > /tmp/issue-6.md <<'EOF'
Minimal public documentation site for Satyrn Evals.

## Ships

- Publish the SDD process page from `docs/sdd.md`.
- Publish the glossary from `docs/glossary.md`.
- Link glossary terms on the site.
- Add navigation and links to the GitHub Milestones roadmap.

## Excludes

- ADR page publication.
- Publication of plans, research notes, specs, `AGENTS.md`, and skill files.
- Project vision content.
- Prior-art ingestion.
- Eval implementation.
- The "Evaluators" audience pages.

## Delivered by earlier cycles

- GitHub Actions deployment: #35.
- Home page, Satyrn theme, and site rules: #35.

Spec: [docs/specs/2026-12-18-sdd-process-glossary-pages-design.md](https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/specs/2026-12-18-sdd-process-glossary-pages-design.md)
Plan: [docs/plans/archive/2026-12-18-sdd-process-glossary-pages.md](https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/plans/archive/2026-12-18-sdd-process-glossary-pages.md)
EOF
gh issue edit 6 --body-file /tmp/issue-6.md
```

Expected: the command prints the issue URL and no error.

- [x] **Step 2: Mark the spec approved**

Change `- Status: proposed design` in
`docs/specs/2026-12-18-sdd-process-glossary-pages-design.md` to
`- Status: approved`.

- [x] **Step 3: Move the plan to the archive and add the result**

Run:

```bash
git mv docs/plans/2026-12-18-sdd-process-glossary-pages.md docs/plans/archive/2026-12-18-sdd-process-glossary-pages.md
```

In the moved plan, change `- Status: active` to `- Status: closed`. Change the
Spec link target from `../specs/2026-12-18-sdd-process-glossary-pages-design.md`
to `../../specs/2026-12-18-sdd-process-glossary-pages-design.md`. Change each
`- [ ]` step box to `- [x]`.

Add this `## Result` section at the end of the moved plan:

```markdown
## Result

Closed on 2026-12-18. Published `docs/sdd.md` and `docs/glossary.md`, added the
navigation and roadmap link, pointed the home page links at the local pages,
and enabled `zensical-glossary` term links and tooltips. Updated issue #6.

Direct checks:

- `uv run --frozen zensical build --strict --clean` succeeded.
- `site/` held only `index.html`, `sdd/index.html`, `glossary/index.html`, and
  `404.html`.
- The built SDD page used GitHub URLs for unpublished records and no relative
  paths to `AGENTS.md`, `adr/README.md`, or `.agents/`.
- The built SDD page had glossary links with the
  `https://satyrn-ai.github.io/satyrn-evals/glossary/` base URL.
- The browser check passed for the navigation, local links, glossary term
  links, tooltip, and both palettes.
- `uv run --frozen prek run --all-files --show-diff-on-failure` passed.

Add the pull request link here when the pull request opens.
```

- [x] **Step 4: Run the final checks**

Run:

```bash
devenv shell -- uv run --frozen zensical build --strict --clean
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
find site -name '*.html' | sort
git status --short
```

Expected: the build succeeds. All hooks pass. `find` prints only
`site/404.html`, `site/glossary/index.html`, `site/index.html`, and
`site/sdd/index.html`. `git status --short` shows only the intended changes.

- [x] **Step 5: Commit**

```bash
git add docs/specs/2026-12-18-sdd-process-glossary-pages-design.md docs/plans/archive/2026-12-18-sdd-process-glossary-pages.md
git commit -m "docs(site): close the SDD process and glossary pages plan"
```

## Result

Closed on 2026-12-18 and updated during [PR #37](https://github.com/satyrn-ai/satyrn-evals/pull/37). Published `docs/sdd.md` and `docs/glossary.md`, added the
navigation and roadmap link, pointed the home page links at the local pages,
and enabled `zensical-glossary` term links and tooltips. Updated issue #6.

Direct checks:

- `uv run --frozen zensical build --strict --clean` succeeded.
- `site/` held only `index.html`, `sdd/index.html`, `glossary/index.html`, and
  `404.html`.
- The built SDD page used GitHub URLs for unpublished records and no relative
  paths to `AGENTS.md`, `adr/README.md`, or `.agents/`.
- The built SDD page had glossary links with the
  `https://satyrn-ai.github.io/satyrn-evals/glossary/` base URL.
- The browser check passed for the navigation, local links, glossary term
  links, tooltip, and both palettes.
- `uv run --frozen prek run --all-files --show-diff-on-failure` passed.

Pull request: [satyrn-evals#37](https://github.com/satyrn-ai/satyrn-evals/pull/37).
