# Contributing

Read the [development process](https://satyrn-ai.github.io/satyrn-evals/sdd/) and all
[architecture decision records](https://satyrn-ai.github.io/satyrn-evals/adr/) before you start work.
Coding agents must also read the [agent instructions](https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md).

## Development setup

Install these skills in your coding agent before development or contribution:

- [Superpowers](https://github.com/obra/superpowers) for the brainstorm, spec,
  plan, and implement workflow.
- [`simple-english`](https://github.com/AminBlg/SimpleEnglish/tree/main/skills/simple-english)
  for ASD-STE100 documentation in Strict mode.
- [`pr-review-loop`](https://github.com/rochecompaan/pi-config/tree/main/skills/pr-review-loop)
  for fresh review before human review and after changes to a reviewed pull
  request.

## Development environment

Install [devenv](https://devenv.sh/getting-started/) before you install project
tooling. Enter the shell, synchronize the locked dependencies, and install the
Git hooks:

```bash
devenv shell
uv sync --frozen
uv run --frozen prek install
```

Read [the agent instructions](https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#quality-gate) for the quality gate
commands.

## AI-assisted contributions

AI use is permitted. Review all generated changes. You must understand them and
take responsibility for their correctness and maintenance. Do not submit work
that you cannot explain.

This policy applies to code, documentation, tests, and review responses. Use
only models permitted by the
[open-weight model ADR](https://satyrn-ai.github.io/satyrn-evals/adr/0001-use-open-weight-models/) for
development and review.
