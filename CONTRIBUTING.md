# Contributing

Read the [development process](docs/sdd.md) and all
[architecture decision records](docs/adr/README.md) before you start work.
Coding agents must also read the [agent instructions](AGENTS.md).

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

Read [the agent instructions](AGENTS.md#quality-gate) for the quality gate
commands.

## AI-assisted contributions

AI use is permitted. Review all generated changes. You must understand them and
take responsibility for their correctness and maintenance. Do not submit work
that you cannot explain.

This policy applies to code, documentation, tests, and review responses. Use
only models permitted by the
[open-weight model ADR](docs/adr/0001-use-open-weight-models.md) for
development and review.
