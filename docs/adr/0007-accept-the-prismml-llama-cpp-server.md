# 2026-12-25 - Accept the PrismML llama.cpp server

## Decision

Pin both the upstream llama.cpp server `b9190` and the PrismML llama.cpp fork
`prism-b12335-2a9effa` in `SOURCE.json`. Keep upstream llama.cpp as the default
and let `host-profile --inference-executable <path>` select the PrismML server
for models whose PQ2_0 weights require it.

## Context & Rationale

Ternary Bonsai 2 9B uses PQ2_0 weights. The upstream llama.cpp `b9190` server
rejects those weights at model load. The PrismML fork `prism-b12335-2a9effa`
loads the weights and serves the model on Metal. The Localpowers LP.3 baseline
failed in all six trials because the pinned upstream server cannot load the
model. The detailed design is the
[PrismML inference support design](../specs/2026-12-25-prism-inference-support-design.md)
and issue [#76](https://github.com/satyrn-ai/satyrn-evals/issues/76).

### Options Considered

- Replace upstream llama.cpp with the PrismML fork: rejected because existing
  models, tests, and historical records name the upstream revision.
- Change the model finish or weights: rejected because the selected Localpowers
  model uses PQ2_0 weights.

## Impact & Next Steps

- `SOURCE.json` holds two inference pins.
- Host profile generation accepts an optional executable override and records
  the matching revision and toolchain directory grants.
- Server startup and sandbox preflight accept either pinned revision.
- The default remains the upstream llama.cpp server.
- A later change to the accepted inference servers requires a new ADR that
  supersedes this one.
