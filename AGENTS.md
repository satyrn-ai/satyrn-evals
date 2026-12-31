# Satyrn Evals agent notes

This file is the agent instruction index. Read the [SDD rules](docs/sdd.md)
before you change a milestone, spec, or plan.

## Project records

- [SDD rules](docs/sdd.md): Feature cycles, milestones, evidence, glossary
  rules, and closure.
- [Roadmap (GitHub Milestones)](https://github.com/satyrn-ai/satyrn-evals/milestones):
  Undated groups of related feature cycles.
- [Glossary](docs/glossary.md): Project-specific or potentially ambiguous terms.
- [Architecture decision records](docs/adr/README.md): Durable cross-cycle
  decisions.
- [Contribution guide](CONTRIBUTING.md): Skill setup and human AI-use policy.
- [Open-weight model policy](docs/adr/0009-frontier-model-consultation.md):
  Model limits for eval, development, and review.
- [Satyrn Evals skill](.agents/skills/satyrn-evals/SKILL.md): The loadable form of the rules
  below — workflow, gate, documentation build, evidence rules.

Keep each record within its stated purpose. Do not copy project state into
several records. Link the related records instead.

## Operating rules

- Load [Satyrn Evals](.agents/skills/satyrn-evals/SKILL.md) before you change anything in
  this repository, including a one-line fix. Its
  [model policy](.agents/skills/satyrn-evals/references/model-policy.md) states which model may
  write here and what never goes into a record.
- Obey the workflow in the [SDD rules](docs/sdd.md) with
  [Superpowers](https://github.com/obra/superpowers). Use the
  [PR review loop](https://github.com/rochecompaan/pi-config/tree/main/skills/pr-review-loop)
  before human review and after changes to a reviewed pull request.
- Use only models permitted by the
  [open-weight model ADR](docs/adr/0009-frontier-model-consultation.md) for
  eval inference, development, and review.
- Use the project-local
  [Testing Value Gate](.agents/skills/testing-value-gate/SKILL.md) before you
  add an automated test or choose direct verification.
- Agents do not create GitHub issues unless asked. List proposed issues in
  the pull request description.

The 🪐 marker in your harness means the project skill loaded and your agent is working with
this repository as intended. No marker means it did not load: check before you trust the work.
The [Testing Value Gate](.agents/skills/testing-value-gate/SKILL.md) carries no marker; it is a
separate gate, not the project skill.

## Development environment

Install [devenv](https://devenv.sh/getting-started/) before you install project tooling,
enter the shell before you run a project command, and synchronize the locked dependencies.

```bash
devenv shell
uv sync --frozen
uv run --frozen prek install   # once
```

`devenv.lock` pins the Nix inputs and the Python 3.14 interpreter; `uv.lock` pins the Python
tools, and `UV_PYTHON_DOWNLOADS=never` stops uv downloading another interpreter. Do not
install a second hook runner or a second Python environment.

## Documentation site

The public site is built with Zensical from `docs/`, configured in `zensical.toml`, with the
copied theme in `docs/stylesheets/`, `docs/assets/` and `overrides/`. See
[ADR 0004](docs/adr/0004-publish-project-records.md).

Zensical publishes every Markdown file in `docs/` as a public page. Internal-only material
stays outside `docs/` or in `exclude_docs`. A page joins `nav` in `zensical.toml` only when a
reviewer has read it for credentials, tokens, host paths and personal data: a published page
cannot be unsent. Review a record before it joins the navigation, not after it merges.

[Documentation](.agents/skills/satyrn-evals/references/docs.md) gives the build and serve
commands and how a page joins the navigation.

## Quality gate

Run the complete gate after a change and the unit tests after a Python change:

```bash
uv run --frozen prek run --all-files --show-diff-on-failure
uv run --frozen pytest
```

The gate runs Ruff lint and format, ty, pyproject-fmt, yamllint, the file hygiene hooks and
the `TypeGuard` ban. The suite skips the opt-in Nono rows unless `SATYRN_REAL_NONO=1` is set,
and runs the real-case proof when `SATYRN_HOST_PROFILE` names a host profile. After a change
to `docs/`, also run `uv run --frozen zensical build --strict --clean`. Add a test only when
it obeys the [Testing Value Gate](.agents/skills/testing-value-gate/SKILL.md).

## Documentation language

Use ASD-STE100 Simplified Technical English, Issue 9, in Strict mode for all
project documentation. This rule applies to repository documents, GitHub
issues, and pull requests.

Before you write or edit documentation, make sure that the upstream
[`simple-english` skill](https://github.com/AminBlg/SimpleEnglish/tree/main/skills/simple-english)
is installed and available through your agent skill system. If the skill is
unavailable, ask the user to install it from that repository. Do not install,
copy, or vendor the skill without user consent.

Do not change code, identifiers, commands, file paths, quoted errors, or
verbatim evidence to satisfy language rules. No tool guarantees compliance or
certification. The [official ASD-STE100 standard](https://www.asd-ste100.org/)
supplies the approved dictionary.
