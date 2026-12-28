# Satyrn Agent model-profile application implementation plan

**Goal:** Let an eval apply a declared model profile to Satyrn Agent and record
the effective model settings, while existing arms and Pi stay unchanged.

**Design:** [Satyrn Agent model-profile application design](../../specs/2026-12-28-agent-model-profile-design.md)

- Status: closed
- Date: 2026-12-28
- Cycle: explicit Satyrn Agent model-profile application

## Tasks

- [x] Add optional model profile `top_k` and `thinking` fields and generation
  options.
- [x] Add `satyrn-evals run --apply-model-profile`, command wiring, and Pi
  refusal.
- [x] Add Satyrn Agent `--record-model-profile` and effective model settings.
- [x] Record the effective model profile in the trace, public record, and
  runtime identity.
- [x] Update the operator guide, glossary, ADR index, and site navigation.
- [x] Add model-free tests and run the quality gate, unit suite, and strict
  site build.

## Result

`satyrn-evals run --apply-model-profile` applies the selected output limit,
seed, sampling values, and thinking level to Satyrn Agent, and `agent-config.json`
records the option. Satyrn Agent reports the effective settings when
`--record-model-profile` is present, and the harness maps them into
`configuration.runtime.model_profile`. Existing commands and identity stay
unchanged when the option is absent. Model-free tests cover profile parsing,
generation, command wiring, digests, Pi refusal, runtime events, trace mapping,
and the record schema. The quality gate and unit suite pass.
