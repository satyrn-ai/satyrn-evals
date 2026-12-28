# Satyrn Agent completion follow-up implementation plan

**Goal:** Let an eval enable the fixed completion follow-up rule for Satyrn
Agent and record its caps, while existing arms and Pi stay unchanged.

**Design:** [Satyrn Agent completion follow-up design](../../specs/2026-12-28-agent-completion-followups-design.md)

- Status: closed
- Date: 2026-12-28
- Cycle: explicit Satyrn Agent completion follow-up rule

## Tasks

- [x] Add the capped follow-up loop and events to Satyrn Agent.
- [x] Add `satyrn-evals run --completion-followups`, command wiring, and Pi
  refusal.
- [x] Record the caps in the configuration, trace, record, and metrics.
- [x] Update the operator guide, glossary, ADR index, and site navigation.
- [x] Add model-free tests and run the quality gate, unit suite, and strict
  site build.

## Result

`satyrn-evals run --completion-followups` passes `--completion-followups` to
Satyrn Agent, and `agent-config.json` records the caps and prompt texts.
Satyrn Agent sends the capped prompts in the same session and reports the caps
and follow-up events. The harness maps them into
`configuration.runtime.completion_followups`, the trace, and the record
metrics. Existing commands and identity stay unchanged when the option is
absent. Model-free tests cover classification, caps, command wiring, digests,
Pi refusal, runtime events, trace mapping, metrics, and the record schema. The
quality gate and unit suite pass.
