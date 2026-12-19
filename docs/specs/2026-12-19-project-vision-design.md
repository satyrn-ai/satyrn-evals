# Project vision page

- Status: approved
- Date: 2026-12-19
- Issue: [satyrn-evals#7](https://github.com/satyrn-ai/satyrn-evals/issues/7)

## Purpose

This design publishes the project vision on the public documentation site as
the "What is Satyrn Evals?" page. The page replaces private explanations in
conversations and chat with one maintained record. Readers can find the reason
for the project, the problems it measures, the idea of retained evidence, the
current limits, and the audiences.

The page is a vision statement, not workflow documentation. It gives a
developer the first level of understanding and links to the records for
current detail. This division keeps the vision page correct when the project
changes quickly.

## Goals

- Publish `docs/about.md` with the nav label "What is Satyrn Evals?".
- Explain why Satyrn Evals exists and what it measures. Describe how retained
  evidence works as an idea, what the project does not yet do, and who it is
  for.
- Add one short link from `docs/index.md`, and point the home page link for the
  architecture decision records at `docs/adr/README.md`.
- Add the page and an external Contributing link to the navigation in
  `zensical.toml`, and update the public-pages comment.
- Add the audience and vision terms from this cycle to `docs/glossary.md`.
- Record the cycle in a spec and a plan. Archive the plan with a `## Result`
  section at cycle close.

## Non-goals and anti-goals

- Do not make the page a procedure. Do not include command lines, workflow
  steps, exhaustive metric lists, package versions, dates, or forecasts.
- Do not restate the sandbox decision from
  [ADR 0002](../adr/0002-pydantic-evals-engine-nono-sandbox.md). The page
  names Pydantic Evals as the basis only.
- Do not copy the evidence rules from `docs/sdd.md`. Link to
  `sdd.md#research-and-eval-evidence`.
- Do not duplicate the text of `docs/about.md` in `docs/index.md`.
- Do not change `README.md`. PR #32 changes it.
- Do not change `CONTRIBUTING.md`, `docs/sdd.md`, `AGENTS.md`, or files under
  `docs/adr/`.
- Do not publish ADR pages, plans, research notes, or specs.
- Do not add "Evaluators" role pages.
- Do not implement the eval framework or the harness.
- Do not add automated tests for static configuration, styles, or document
  text. Use the direct checks in [Testing](#testing).

## Current state

The site publishes three pages: `docs/index.md`, `docs/sdd.md`, and
`docs/glossary.md`. The `exclude_docs` list is `adr/`, `plans/`, `research/`,
and `specs/`. The navigation has Home, Development process, Glossary, and
Roadmap.

`docs/index.md` holds the short project summary, the development status, and
the project records list. Its architecture decision records link points to
`https://github.com/satyrn-ai/satyrn-evals/tree/main/docs/adr`.

`docs/sdd.md` is a public page and has the `#research-and-eval-evidence`
anchor. The page can link to that anchor.

`docs/glossary.md` defines five terms: Engine adapter, Exploratory screen, PR
review loop, Preregistration, and Public trial record. PR #32 is open and
changes `docs/glossary.md`. It adds Case, Case id, Fixture proof, Manifest,
Public record, Run capture metrics, and Trace state, and it renames Public
trial record to Public record. PR #32 also changes `README.md`.

The first eval harness is not on `main` yet. The repository holds the design
and the records of direct checks under review.

`zensical-glossary` 1.2.1 links the first prose occurrence of each glossary
term on each public page. The match uses the term or a declared alias and
ignores case. The glossary page does not annotate its own terms.

## Approaches

### Page location

1. Add `docs/about.md` with the nav label "What is Satyrn Evals?" (chosen). The
   home page stays short, the vision gets a dedicated page and navigation
   target, and the home page adds one link. This option matches the preference
   in issue #7.
2. Put the vision on `docs/index.md`. This option adds no page, but the home
   page must hold both the welcome and the full vision. It also has no separate
   navigation target. Reject this option.

### Level of detail

1. State the purpose and the first-level concepts, and link to the records for
   current detail (chosen). The page answers the first questions of the three
   audiences and stays correct as workflow details change.
2. Document the workflow and the current measurements on the page. This option
   turns the vision into documentation and becomes out of date when the
   workflow changes. Reject this option.

## Decisions this design records

### Published page and navigation

Add `docs/about.md`. The site build writes it to `site/about/index.html`.

Replace the comment above `exclude_docs` and update `nav` in `zensical.toml`
to this value:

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

The `exclude_docs` value does not change. The Contributing entry is an
external navigation link to `CONTRIBUTING.md` on GitHub.

### Home page changes

In `docs/index.md`, add one short sentence after the development status
paragraph:

```markdown
Read [What is Satyrn Evals?](about.md) for the project vision.
```

Change the target of the **Architecture decision records** link to
`https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/adr/README.md`.
Keep the link text and the other home page links unchanged.

### Vision page content

The page title is `# What is Satyrn Evals?`. The page has these sections:

1. Why Satyrn Evals exists. People use agents for their work and try changes
   to the agents or their skills. They cannot tell if a change made a
   difference. The project gives them evidence in place of opinion. The page
   states that Satyrn Evals is based on
   [Pydantic Evals](https://pydantic.dev/docs/ai/evals/evals/). It builds a
   culture of evidence and a community that learns eval engineering. The
   community collects evidence with engineering discipline, finds where
   evidence lives, and shares findings, pathologies, and remedies. The work
   also feeds findings into Satyrn model fine-tuning and the agent harness.
2. What it measures. The measurements surface pathologies. A pathology is a
   failure shape in which the agent and the model get stuck, do the wrong
   thing, or take too long. The measurements must be easy to collect,
   repeatable, useful, and trustworthy. The page names these concepts without
   an exhaustive metric list. It states that the evidence does not rank models
   and is not a leaderboard. The page states that performance is the second
   measurement. Satyrn Evals can be a reliable "shootout" for model and
   hardware combinations.
3. How retained evidence works. The page introduces the idea. Evidence stays
   with the work so that another person can inspect it and trust it. The
   project aims to make evidence collection an engineering discipline and to
   make evidence findable and shareable. The page links to
   `sdd.md#research-and-eval-evidence` for the evidence rules. It states that
   the first eval harness is not on `main` yet.
4. What it does not yet do. Satyrn Evals is an early preview of the smallest
   first step into the idea. It does not yet provide a published package or a
   supported user workflow. A first case and much of the workflow are in
   progress. The evidence is not a model leaderboard.
5. Who it is for. The page names Contributors, Evaluators, and Developers, and
   it states what the project does for each one. Contributors are the current
   audience. Evaluators are the audience for later role pages, and those role
   pages are not in this cycle. Developers are the readers of the results. The
   page must set the first mention of Contributors, Evaluators, and Developers
   in this section, so the glossary extension links all three terms here. It
   must not use the word developers before this section.

The page can name the first-level concepts from the specs. It can name a case
from real work, controlled and repeatable runs, approved cases, and a public
record as the authority for a trial result. The page must not give the steps
to collect evidence, the case directory format, the record fields, or the
workflow stages. The records hold those details.

The page must use ASD-STE100 Simplified Technical English, Issue 9, in Strict
mode. The page must name Pydantic Evals as the basis and link to
`https://pydantic.dev/docs/ai/evals/evals/`. It must not name the sandbox or
restate the ADR 0002 decision.

### Glossary terms

Add these terms to `docs/glossary.md` in alphabetical order:

| Term | Definition |
| --- | --- |
| Contributors | People in `satyrn-evals`, `satyrn-agent`, and `satyrn-models` who build the eval system and use its work to build their own project. |
| Developers | Python users who do not do evals but want to see the results. They benefit from the work of [Evaluators](#evaluators). |
| Evaluators | Python developers who build agent work such as skills with Pi, Pax, or Satyrn Agent and who want to capture and measure their workflow reliably. |
| Pathology | A failure shape in which the agent and the model get stuck, do the wrong thing, or take too long. |
| Retained evidence | The records, notes, and artifacts kept with an eval run so that another person can inspect and trust the result. |

The page uses these terms as prose. The `zensical-glossary` extension links
their first occurrence on the page to the glossary entries. Do not add manual
glossary links for these terms on the page or in `docs/sdd.md`.

The terms Case, Case id, Fixture proof, Manifest, Public record, Run capture
metrics, and Trace state stay with PR #32. Do not duplicate them in this
cycle.

On rebase against PR #32, keep the PR #32 glossary changes and the five terms
from this cycle.

## Testing

The [Testing Value Gate](../../.agents/skills/testing-value-gate/SKILL.md)
uses direct checks for static configuration and document text. This cycle
adds no automated tests.

Use these direct checks:

- `uv run --frozen zensical build --strict --clean` succeeds inside the devenv
  shell.
- `find site -name '*.html' | sort` prints only `site/404.html`,
  `site/about/index.html`, `site/glossary/index.html`, `site/index.html`, and
  `site/sdd/index.html`.
- Every relative link in the changed Markdown files resolves.
- The built `docs/about.md` page has a link to
  `../sdd/#research-and-eval-evidence`.
- The built `docs/about.md` page has a link to
  `https://pydantic.dev/docs/ai/evals/evals/`.
- The built page has glossary links for the five new terms with the
  `https://satyrn-ai.github.io/satyrn-evals/glossary/` base URL.
- The built `docs/index.md` page has a link to `about/` and a link to the
  architecture decision records at
  `https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/adr/README.md`.
- A local browser check shows the new page, the navigation entries, the
  glossary links and tooltips, and the external Contributing link. It also
  shows the light and dark palettes.
- `uv run --frozen prek run --all-files --show-diff-on-failure` succeeds.

## Risks

- PR #32 changes `docs/glossary.md` and `README.md`. Rebase the branch on the
  PR #32 content or on `main` after merge. Resolve the glossary conflict with
  both sides intact.
- A vision page with workflow detail can become incorrect when the workflow
  changes. Keep commands, steps, metric lists, versions, and dates out of the
  page.
- The `zensical-glossary` extension matches the exact heading or an alias.
  Contributors, Evaluators, and Developers are plural on the page and in the
  glossary. The page must include the singular term `Pathology` in prose. Make
  sure that the page uses the glossary forms.
- A wrong external navigation link can pass a local build and fail on GitHub
  Pages. Open the Contributing link in the browser check.
- A new Markdown file under `docs/` becomes public when `exclude_docs` does
  not exclude its directory. `docs/about.md` is intentional. Examine the full
  list of built pages.

## Out of scope

- The eval framework, the harness, and the first case.
- Publication of ADRs, plans, research notes, and specs.
- "Evaluators" role pages.
- Prior-art content.
- A change to `README.md`, `CONTRIBUTING.md`, `docs/sdd.md`, `AGENTS.md`, and
  `docs/adr/`.

## Consequences

- The site has a maintained public statement of the project vision.
- The home page points to the vision and the ADR index.
- The navigation includes Contributing and the vision page.
- The glossary defines the three audience terms, Pathology, and Retained
  evidence.
- The project closes issue #7 with a spec and an archived plan.
