# Satyrn Evals agent notes

This file is the contributor instruction index. Read the
[SDD rules](docs/sdd.md) before you change a roadmap, spec, or plan.

## Project records

- [SDD rules](docs/sdd.md): Phases, feature cycles, evidence, and closure.
- [Roadmap](ROADMAP.md): Scheduled work and current state.
- [Backlog](https://github.com/satyrn-ai/satyrn-evals/issues): Unscheduled
  issues and reopen conditions.
- [Glossary](docs/glossary.md): New or potentially ambiguous project terms.
- [Architecture decision records](docs/adr/README.md): Cross-cycle decisions.
- [Contribution guide](CONTRIBUTING.md): Human contribution and AI-use policy.
- [Open-weight model policy](docs/adr/0001-use-open-weight-models.md): Model
  limits for eval, development, and review.

Keep each record within its stated purpose. Do not copy project state into
several records. Link the related records instead.

## Required agent workflow

Before you start work, state whether
[Superpowers](https://github.com/obra/superpowers) is installed and available
in your coding agent. If it is unavailable, stop and ask the user to install
it from that repository. Do not continue until it is available.

Use the Superpowers brainstorm, spec, plan, and implement workflow described
in the [SDD rules](docs/sdd.md).

## Branch completion

At branch completion, use the Superpowers `finishing-a-development-branch`
skill and use the [SDD closure checklist](docs/sdd.md#close-a-feature-cycle).
Before human review, use the
[PR review loop](https://github.com/rochecompaan/pi-config/tree/main/skills/pr-review-loop).
Use it again after pushing changes to a reviewed pull request.

## Glossary maintenance

Keep the single project glossary at `docs/glossary.md` in the documentation
tree.
Surface conflicts with existing definitions and propose precise terms for vague
or overloaded words. Use concrete cases to test boundaries. Compare terms with
current code and records, and surface contradictions. Update the glossary as
soon as a term is resolved.

Keep definitions to one or two sentences. Add only new or potentially ambiguous
project terms. Do not duplicate a term that its primary record already defines
clearly. List aliases that readers must not use when this prevents confusion.
Bold other glossary terms in a definition.

Do not add implementation details, specs, plans, or implementation decisions to
the glossary. Keep those in their primary records.

## Documentation language

Use ASD-STE100 Simplified Technical English, Issue 9, for all project
documentation. This includes the README, roadmap, GitHub issues, pull requests,
specs, plans, research, ADRs, glossary, and contributor guides.

Before you write or edit documentation, make sure that the upstream
[`simple-english` skill](https://github.com/AminBlg/SimpleEnglish/tree/main/skills/simple-english)
is installed and available through your agent's normal skill system. If the
skill is unavailable, ask the user to install it from that repository. Do not
install or copy the skill without the user's consent. Do not add the skill to
this repository.

After the skill becomes available, read and obey it in Strict mode. Read the
reference files that Strict mode requires. The
[official ASD-STE100 standard](https://www.asd-ste100.org/) supplies the
approved dictionary. No tool can guarantee compliance or certification.

Do not change code, identifiers, commands, file paths, quoted errors, or
verbatim evidence to satisfy the language rules.

## Testing

Use the project-local
[Testing Value Gate](.agents/skills/testing-value-gate/SKILL.md) before adding
a test or choosing direct verification.

## Verification

The repository has no project test or build configuration yet. Use direct
document review, local link checks, and `git diff --check` for documentation
changes. Do not add automated tests for document text or static configuration.

When later work adds project checks, record the commands in this file and use
the checks that apply to each change.
