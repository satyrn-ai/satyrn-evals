# Satyrn Evals agent notes

This file is the agent instruction index. Read the
[SDD rules](docs/sdd.md) before you change a roadmap, spec, or plan.

## Project records

- [SDD rules](docs/sdd.md): Phases, feature cycles, evidence, and closure.
- [Roadmap](ROADMAP.md): Scheduled work and current state.
- [Glossary](docs/glossary.md): New or potentially ambiguous project terms.
- [Architecture decision records](docs/adr/README.md): Cross-cycle decisions.
- [Contribution guide](CONTRIBUTING.md): Human contribution and AI-use policy.
- [Open-weight model policy](docs/adr/0001-use-open-weight-models.md): Model
  limits for eval, development, and review.

Keep each record within its stated purpose. Do not copy project state into
several records. Link the related records instead.

## Required agent workflow

Use the workflow described in the [SDD rules](docs/sdd.md).

## Glossary

Use the [project glossary](docs/glossary.md) for new or potentially ambiguous
terms.

## Documentation language

Use ASD-STE100 Simplified Technical English in Strict mode for all project
documentation.

Make sure that the upstream
[`simple-english` skill](https://github.com/AminBlg/SimpleEnglish/tree/main/skills/simple-english)
is installed and available through your agent's normal skill system before
writing any documentation.

## Testing

Use the project-local
[Testing Value Gate](.agents/skills/testing-value-gate/SKILL.md) before adding
a test or choosing direct verification.
