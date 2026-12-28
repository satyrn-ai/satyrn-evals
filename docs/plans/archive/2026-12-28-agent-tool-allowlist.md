# Satyrn Agent tool allowlist implementation plan

**Goal:** Let an eval choose an explicit Satyrn Agent tool allowlist while all
existing arms and the Pi tool policy stay unchanged.

**Design:** [Satyrn Agent tool allowlist design](../../specs/2026-12-28-agent-tool-allowlist-design.md)

- Status: closed
- Date: 2026-12-28
- Cycle: explicit Satyrn Agent tool allowlist

## Tasks

- [x] Add the Satyrn Agent `--tool-allowlist` option and filtering capability.
- [x] Add `satyrn-evals run --tool-allowlist`, command wiring, and Pi refusal.
- [x] Record the list in `agent-config.json`, runtime events, and the public
  record.
- [x] Update the operator guide, glossary, ADR index, and site navigation.
- [x] Add model-free tests and run the quality gate, unit suite, and strict
  site build.


## Result

`satyrn-evals run --tool-allowlist NAMES` passes the explicit list to Satyrn
Agent, refuses the option for Pi, and keeps the default command unchanged.
`agent-config.json`, the `configuration_effective` event, the trace reader,
and the public record runtime block record the list when it is present.
Model-free tests cover parsing, command wiring, digest identity, Pi refusal,
runtime events, and the record schema. The quality gate and unit suite pass.
