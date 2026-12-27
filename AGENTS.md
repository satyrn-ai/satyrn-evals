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
- [Open-weight model policy](docs/adr/0001-use-open-weight-models.md): Model
  limits for eval, development, and review.

Keep each record within its stated purpose. Do not copy project state into
several records. Link the related records instead.

## Operating rules

- Obey the workflow in the [SDD rules](docs/sdd.md) with
  [Superpowers](https://github.com/obra/superpowers). Use the
  [PR review loop](https://github.com/rochecompaan/pi-config/tree/main/skills/pr-review-loop)
  before human review and after changes to a reviewed pull request.
- Use only models permitted by the
  [open-weight model ADR](docs/adr/0001-use-open-weight-models.md) for eval
  inference, development, and review.
- Use the project-local
  [Testing Value Gate](.agents/skills/testing-value-gate/SKILL.md) before you
  add an automated test or choose direct verification.
- Do not create GitHub issues until the user asks. Record proposed cycles,
  findings, and follow-ups in the local report or research record. File them
  later when the user requests it.
- Write or draft user documentation between the spec and the plan for each
  feature cycle. Update it after implementation. When a cycle changes no
  user-facing behavior, record that fact instead of writing a placeholder
  page.

## Development environment

Install [devenv](https://devenv.sh/getting-started/) before you install project
tooling. Enter the shell before you run a project command:

```bash
devenv shell
```

Synchronize the locked dependencies and install the Git hooks one time:

```bash
uv sync --frozen
uv run --frozen prek install
```

`devenv.lock` pins the Nix inputs and the Python 3.14 interpreter. `uv.lock`
pins the Python tools. The shell sets `UV_PYTHON` to the devenv interpreter and
sets `UV_PYTHON_DOWNLOADS=never`, so uv does not download a second interpreter.
Do not install a second hook runner or a second Python environment.

## Documentation site

The public site is built with Zensical from `docs/`. The configuration is
`zensical.toml`. The copied theme is in `docs/stylesheets/`, `docs/assets/`,
and `overrides/`. See
[ADR 0004](docs/adr/0004-publish-project-records.md).

Zensical publishes every Markdown file in `docs/` as a public page. Internal-only
material stays outside `docs/` or in `exclude_docs`. Add each public page to
`nav` in `zensical.toml`. Review every new record for credentials, tokens, host
paths, and personal data before merge.

Build the site inside the devenv shell:

```bash
uv run --frozen zensical build --strict --clean
```

Run the local server:

```bash
uv run --frozen zensical serve
```

## Quality gate

Run the complete gate after a change:

```bash
uv run --frozen prek run --all-files --show-diff-on-failure
```

The gate runs Ruff lint and format, ty, pyproject-fmt, yamllint, the file
hygiene hooks, and the `TypeGuard` ban.

After a change to the site, also run `uv run --frozen zensical build --strict
--clean`.

Run the unit tests:

```bash
uv run --frozen pytest
```

The suite runs the unit tests. It skips the opt-in Nono rows unless
`SATYRN_REAL_NONO=1` is set, and it runs the real-case proof when
`SATYRN_HOST_PROFILE` names a host profile. Add a test only when it obeys the
[Testing Value Gate](.agents/skills/testing-value-gate/SKILL.md).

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
