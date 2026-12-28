# 2026-12-28 - Allow an explicit Satyrn Agent model profile

## Decision

An eval command may apply the selected model profile to Satyrn Agent with
`satyrn-evals run --apply-model-profile`. The default is off. Pi rejects the
option and keeps its fixed settings.

The model profile adds optional `top_k` and `thinking` fields. Existing schema
version 1 profiles without them load as `top_k: 0` and `thinking: "off"`. The
harness passes the profile output limit, seed, sampling values, and thinking
level to Satyrn Agent. Satyrn Agent records the effective model settings when
the explicit `--record-model-profile` flag is present.

The applied profile is part of the command and effective configuration
identity. Content discovery, skill discovery, extensions, approvals, prompt
templates, themes, and MCP stay disabled.

## Context and rationale

The Model and sampling profile lesson needs a matched comparison of declared
model profiles on one case. The Satyrn Agent eval command previously used its
default output limit, random seed, and model-card sampling. It also fixed
thinking off. A declared profile could not control or record those settings.

An explicit, default-off option applies one declared profile and leaves every
existing arm unchanged. The agent reports the effective values, so the trial
can check that the declared values reached the runtime.

## Options considered

- Change the Satyrn Agent defaults: rejected because it changes every existing
  arm and breaks their configuration identity.
- Apply the profile for every agent: rejected because Pi has its own fixed
  settings and this comparison uses Satyrn Agent.
- Add an explicit, default-off Satyrn Agent application path: chosen because it
  tests one bounded model-profile change and records its identity.

## Impact and next steps

- Satyrn Evals accepts `--apply-model-profile` for Satyrn Agent and rejects it
  for Pi.
- Satyrn Evals generates and loads optional model profile `top_k` and
  `thinking` fields.
- Satyrn Agent accepts `--record-model-profile` and reports the effective
  model settings in `configuration_effective`.
- The public record runtime block records `model_profile` when the agent
  reports it. Existing records and arms keep their schema and identity.
