# Satyrn Agent compaction window implementation plan

**Goal:** Let an eval set the Satyrn Agent recent-context compaction window
while all existing arms and the Pi policy stay unchanged.

**Design:** [Satyrn Agent compaction window design](../../specs/2026-12-28-agent-compaction-window-design.md)

- Status: closed
- Date: 2026-12-28
- Cycle: explicit Satyrn Agent compaction window

## Tasks

- [x] Add the Satyrn Agent `--compaction-keep-recent-tokens` option and owner.
- [x] Add `satyrn-evals run --compaction-keep-recent-tokens`, command wiring,
  and Pi refusal.
- [x] Record the value in `agent-config.json`, runtime events, and the public
  record.
- [x] Update the operator guide, glossary, ADR index, and site navigation.
- [x] Add model-free tests and run the quality gate, unit suite, and strict
  site build.

## Result

`satyrn-evals run --compaction-keep-recent-tokens N` passes the explicit value
to Satyrn Agent, refuses the option for Pi, rejects a window that does not fit
the model context, and keeps the default command unchanged. `agent-config.json`,
the `configuration_effective` event, the trace reader, and the public record
runtime block record the value when it is present. Model-free tests cover
parsing, command wiring, digest identity, Pi refusal, runtime events, owner
behavior, and the record schema. The quality gate and unit suite pass.
