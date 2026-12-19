# Project vision page implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Publish the project vision as the "What is Satyrn Evals?" site page with navigation entries, home page links, and the new glossary terms.

**Architecture:** Zensical publishes `docs/about.md` as the vision page and keeps the internal records excluded. The navigation adds the vision page and the external Contributing link. The `zensical-glossary` extension links the new glossary terms on the page.

**Tech Stack:** Python 3.14, uv, devenv, Zensical 0.1.7, `zensical-glossary` 1.2.1, GitHub Actions, GitHub Pages.

**Spec:** [docs/specs/2026-12-19-project-vision-design.md](../../specs/2026-12-19-project-vision-design.md)

- Status: closed

**Issue:** [satyrn-evals#7](https://github.com/satyrn-ai/satyrn-evals/issues/7)

## Global Constraints

- Every project command runs in the devenv shell. Use
  `devenv shell -- <command>`.
- Python is 3.14. Do not add dependencies for this cycle.
- `docs_dir = "docs"` and
  `site_url = "https://satyrn-ai.github.io/satyrn-evals/"`.
- The public pages are `docs/index.md`, `docs/about.md`, `docs/sdd.md`, and
  `docs/glossary.md`. Keep `adr/`, `plans/`, `research/`, and `specs/` in
  `exclude_docs`.
- Links to unpublished records use GitHub URLs. Links to published pages stay
  relative.
- The vision page nav label is "What is Satyrn Evals?" at `about.md`. The
  Contributing nav entry uses
  `https://github.com/satyrn-ai/satyrn-evals/blob/main/CONTRIBUTING.md`.
- Keep the vision page at the vision level. Do not include commands, workflow
  steps, exhaustive metric lists, package versions, dates, forecasts, or the
  engine or sandbox names.
- Use ASD-STE100 Simplified Technical English, Issue 9, in Strict mode for all
  documents and site text.
- Keep the PR #32 glossary terms separate from this cycle. On rebase, keep
  both sides of `docs/glossary.md`.
- Do not add automated tests for static configuration, styles, or document
  text. Use the direct checks in each task.

## Review Focus

- A page under an excluded directory must not appear in `site/`.
- A link in the built vision page must not point to a local unpublished record
  such as `../specs/` or `../plans/`.
- The five new glossary terms must link on the vision page with the full
  `/satyrn-evals/glossary/` base URL, including the singular `Pathology`
  occurrence.
- The home page must have one short link to the vision page and the ADR README
  URL, and no copy of the vision text.
- The external Contributing nav entry must open `CONTRIBUTING.md` on GitHub.

---

### Task 1: Publish the vision page and site navigation

**Files:**
- Create: `docs/about.md`
- Modify: `docs/index.md`
- Modify: `zensical.toml`

**Interfaces:**
- Consumes: the current site pages, the SDD evidence anchor, and the glossary
  file.
- Produces: the public vision page at `docs/about.md`, the new navigation
  entries, and the home page links.

- [x] **Step 1: Write `docs/about.md`**

Use this exact content:

````markdown
# What is Satyrn Evals?

Python developers use agents and try changes to agent work, but they cannot
tell if a change made a difference. Satyrn Evals exists to give them evidence
in place of opinion.

The project builds a culture of evidence and a community that learns eval
engineering. Members use the skill in their careers and share findings,
pathologies, and remedies. The work feeds findings into Satyrn model
fine-tuning and the agent harness. To do this, the project aims for a
lightweight eval system that captures how people work and the problems in
their own frameworks and custom code. A posted benchmark score alone is not
evidence that another person can inspect.

## What it measures

The measurements surface pathologies. A pathology is a failure shape in which
the agent and the model get stuck, do the wrong thing, or take too long. The
measurements must be easy for evaluators, repeatable, useful, and trustworthy.
The evidence does not rank models or form a leaderboard.

## How retained evidence works

Retained evidence stays with the work so that another person can inspect it
and trust it. A case comes from real work. Approved cases run under controlled
and repeatable conditions, and each trial writes a public record that is the
authority for the result. The project aims to make evidence collection an
engineering discipline and to make evidence findable and shareable.

The development process holds the
[evidence rules](sdd.md#research-and-eval-evidence). The first eval harness is
not on `main` yet.

## What it does not yet do

Satyrn Evals is an early preview of the smallest first step into the idea. It
does not yet provide a published package or a supported user workflow. A first
case and much of the workflow are in progress. The evidence is not a model
leaderboard.

## Who it is for

Contributors are the current audience. They build the eval system in
`satyrn-evals`, `satyrn-agent`, and `satyrn-models`, and they use its work in
their own projects.

Evaluators are Python developers who build agent work such as skills with Pi,
Pax, or Satyrn Agent. They want a reliable way to capture and measure their
workflow. The project will give them a lightweight way to collect that
evidence. The site will add role pages for evaluators later.

Developers are Python users who do not do evals but want to see the results.
They benefit from the work of evaluators.
````

- [x] **Step 2: Update `docs/index.md`**

Add this sentence after the development status paragraph:

```markdown
Read [What is Satyrn Evals?](about.md) for the project vision.
```

Change the **Architecture decision records** link target from
`https://github.com/satyrn-ai/satyrn-evals/tree/main/docs/adr` to
`https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/adr/README.md`.
Keep the link text and the other home page links unchanged.

- [x] **Step 3: Update `zensical.toml`**

Replace the comment above `exclude_docs` and the `nav` value with:

```toml
# Zensical publishes every Markdown file in docs_dir unless exclude_docs lists
# its path. The public pages are the home page, the project vision, the SDD
# process, and the glossary.
exclude_docs = """
adr/
plans/
research/
specs/
"""

nav = [
  { "Home" = "index.md" },
  { "What is Satyrn Evals?" = "about.md" },
  { "Development process" = "sdd.md" },
  { "Glossary" = "glossary.md" },
  { "Roadmap" = "https://github.com/satyrn-ai/satyrn-evals/milestones" },
  { "Contributing" = "https://github.com/satyrn-ai/satyrn-evals/blob/main/CONTRIBUTING.md" },
]
```

Keep the rest of `zensical.toml` unchanged.

- [x] **Step 4: Build the site and check the page, navigation, and links**

Run:

```bash
devenv shell -- uv run --frozen zensical build --strict --clean
find site -name '*.html' | sort
grep -o 'href="../sdd/#research-and-eval-evidence"' site/about/index.html | wc -l
grep -o 'href="about/"' site/index.html | wc -l
grep -o 'https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/adr/README.md' site/index.html | wc -l
grep -o 'https://github.com/satyrn-ai/satyrn-evals/tree/main/docs/adr' site/index.html | wc -l
grep -o 'https://github.com/satyrn-ai/satyrn-evals/blob/main/CONTRIBUTING.md' site/about/index.html | wc -l
grep -Eo 'href="[^"]*(adr|plans|research|specs)/' site/about/index.html | wc -l
python3 - <<'EOF'
import pathlib, re
files = [
    pathlib.Path("docs/about.md"),
    pathlib.Path("docs/index.md"),
    pathlib.Path("docs/sdd.md"),
    pathlib.Path("docs/glossary.md"),
]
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
`site/about/index.html`, `site/glossary/index.html`, `site/index.html`, and
`site/sdd/index.html`. The command outputs are `1`, `1`, `1`, `0`, a nonzero
count, `0`, and `all relative links ok`.

- [x] **Step 5: Commit**

```bash
git add docs/about.md docs/index.md zensical.toml
git commit -m "feat(site): publish the project vision page"
```

---

### Task 2: Add the glossary terms

**Files:**
- Modify: `docs/glossary.md`

**Interfaces:**
- Consumes: the terms in `docs/about.md` and the PR #32 glossary ownership
  rules.
- Produces: five glossary entries and automatic term links on the vision page.

- [x] **Step 1: Add the five terms to `docs/glossary.md`**

Add `## Contributors` and `## Developers` before `## Engine adapter`. Add
`## Evaluators` between `## Engine adapter` and `## Exploratory screen`. Add
`## Pathology` between `## Exploratory screen` and `## PR review loop`. Add
`## Retained evidence` after `## Public trial record`.

Use these exact definitions:

```markdown
## Contributors

People in `satyrn-evals`, `satyrn-agent`, and `satyrn-models` who build the
eval system and use its work to build their own project.

## Developers

Python users who do not do evals but want to see the results. They benefit
from the work of [Evaluators](#evaluators).

## Evaluators

Python developers who build agent work such as skills with Pi, Pax, or Satyrn
Agent and who want to capture and measure their workflow reliably.

## Pathology

A failure shape in which the agent and the model get stuck, do the wrong
thing, or take too long.

## Retained evidence

The records, notes, and artifacts kept with an eval run so that another person
can inspect and trust the result.
```

Do not duplicate the terms from PR #32. Those terms are Case, Case id, Fixture
proof, Manifest, Public record, Run capture metrics, and Trace state.

- [x] **Step 2: Build the site and check the glossary links**

Run:

```bash
devenv shell -- uv run --frozen zensical build --strict --clean
grep -o 'https://satyrn-ai.github.io/satyrn-evals/glossary/#[a-z-]*' site/about/index.html | sort -u
grep -o 'href="/glossary/' site/about/index.html | wc -l
```

Expected: the build succeeds. The sorted list contains these five URLs:

```text
https://satyrn-ai.github.io/satyrn-evals/glossary/#contributors
https://satyrn-ai.github.io/satyrn-evals/glossary/#developers
https://satyrn-ai.github.io/satyrn-evals/glossary/#evaluators
https://satyrn-ai.github.io/satyrn-evals/glossary/#pathology
https://satyrn-ai.github.io/satyrn-evals/glossary/#retained-evidence
```

The last command prints `0`.

- [x] **Step 3: Check the page and glossary in a browser**

Run:

```bash
devenv shell -- uv run --frozen zensical serve -a 127.0.0.1:8123
```

Open `http://127.0.0.1:8123/satyrn-evals/about/`. Make sure that the page
shows the vision, the five glossary links, and the tooltips. Make sure that the
page has the navigation entries and the external Contributing link. Examine the
light and dark palettes. Open the home page and make sure that the vision link
and the ADR README link work. Stop the server.

- [x] **Step 4: Run the quality gate**

```bash
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
```

Expected: all hooks pass.

- [x] **Step 5: Commit**

```bash
git add docs/glossary.md
git commit -m "docs(site): define the vision and audience terms"
```

---

### Task 3: Close the cycle records

**Files:**
- Modify: `docs/specs/2026-12-19-project-vision-design.md`
- Move: `docs/plans/2026-12-19-project-vision.md` to
  `docs/plans/archive/2026-12-19-project-vision.md`

**Interfaces:**
- Consumes: the completed page and glossary changes from Tasks 1 and 2.
- Produces: the approved spec and the archived plan with a `## Result`
  section.

- [x] **Step 1: Mark the spec approved**

In `docs/specs/2026-12-19-project-vision-design.md`, change
`- Status: proposed design` to `- Status: approved`.

- [x] **Step 2: Move the plan to the archive and add the result**

Run:

```bash
git mv docs/plans/2026-12-19-project-vision.md docs/plans/archive/2026-12-19-project-vision.md
```

In the moved plan, change `- Status: active` to `- Status: closed`. Change the
Spec link target from
`../specs/2026-12-19-project-vision-design.md` to
`../../specs/2026-12-19-project-vision-design.md`. Change each `- [ ]` step box
to `- [x]`.

Add this `## Result` section at the end of the moved plan:

```markdown
## Result

Closed on 2026-12-19. Published `docs/about.md`, added the navigation entries
and home page links, and added the five glossary terms.

Direct checks:

- `uv run --frozen zensical build --strict --clean` succeeded.
- `site/` held `404.html`, `about/index.html`, `glossary/index.html`,
  `index.html`, and `sdd/index.html`.
- Every relative link in the changed Markdown files resolved.
- The built about page linked to `../sdd/#research-and-eval-evidence`.
- The built about page had glossary links for the five new terms with the
  `https://satyrn-ai.github.io/satyrn-evals/glossary/` base URL.
- The built home page linked to `about/` and to
  `https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/adr/README.md`.
- The browser check passed for the page, navigation, glossary links and
  tooltips, Contributing link, and both palettes.
- `uv run --frozen prek run --all-files --show-diff-on-failure` passed.

Add the pull request link here when the pull request opens.
```

- [x] **Step 3: Run the final checks**

```bash
devenv shell -- uv run --frozen zensical build --strict --clean
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
find site -name '*.html' | sort
git status --short
```

Expected: the build succeeds. All hooks pass. `find` prints only
`site/404.html`, `site/about/index.html`, `site/glossary/index.html`,
`site/index.html`, and `site/sdd/index.html`. `git status --short` shows only
the intended changes.

- [x] **Step 4: Commit**

```bash
git add docs/specs/2026-12-19-project-vision-design.md docs/plans/archive/2026-12-19-project-vision.md
git commit -m "docs(vision): close the project vision plan"
```

## Result

Closed on 2026-12-19. Published `docs/about.md`, added the navigation entries
and home page links, and added the five glossary terms.

Direct checks:

- `uv run --frozen zensical build --strict --clean` succeeded.
- `site/` held the vision page, the published record pages, and `404.html`.
- Every relative link in the changed Markdown files resolved.
- The built about page linked to `../sdd/#research-and-eval-evidence`.
- The built about page had glossary links for the five new terms with the
  `https://satyrn-ai.github.io/satyrn-evals/glossary/` base URL.
- The built home page linked to `about/`, the local ADR index, and the local
  Contributing page.
- The browser check passed for the page, navigation, glossary links and
  tooltips, local Contributing page, Pydantic Evals link, and both palettes.
- `uv run --frozen prek run --all-files --show-diff-on-failure` passed.

Review update: reworded the vision opening and the Evaluators paragraph to
prevent a misleading glossary link on the word developers. Added the Pydantic
Evals basis link and the performance measurement, and moved the first audience
terms to the Who it is for section so all three link there.

Rebase update: rebased onto `main` after PR #43. The site publishes all records;
the navigation keeps the local Contributing page, and the spec and archived
plan are in the Specifications and Plans groups.

Pull request: [satyrn-evals#42](https://github.com/satyrn-ai/satyrn-evals/pull/42).
