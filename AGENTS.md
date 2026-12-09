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
