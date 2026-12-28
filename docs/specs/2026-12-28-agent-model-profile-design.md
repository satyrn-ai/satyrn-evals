# Satyrn Agent model-profile application design

- Status: implemented
- Date: 2026-12-28
- Cycle: explicit Satyrn Agent model-profile application

## Purpose

Let an eval apply the declared model profile to Satyrn Agent and record the
effective model settings. Existing arms keep their command and effective
configuration identity. Pi keeps its fixed model settings.

## Model profile

The schema version 1 model profile keeps its required fields and adds two
optional fields:

- `top_k`: a non-negative integer. Existing profiles without it load as `0`.
- `thinking`: one of `off`, `low`, `medium`, `high`, or `max`. Existing
  profiles without it load as `off`.

`satyrn-evals model-profile` writes both fields. It adds `--top-k` with default
`0` and `--thinking` with default `off`. The loader still rejects unknown
fields and missing required fields.

## Command line

`satyrn-evals run` accepts `--apply-model-profile` for `--agent satyrn-agent`.
The default is off. Pi rejects the option.

When the option is present, the Satyrn Agent command also receives:

- `--record-model-profile`;
- `--tokens` with the model output limit;
- `--seed` with the model seed;
- `--temp`, `--top-p`, and `--top-k` with the model sampling values;
- `--think LEVEL`, or `--nothink` when the profile thinking level is `off`.

The command keeps the selected model path and context window. The command
digest covers the new flags and values.

## Evidence

`agent-config.json` records `apply_model_profile: true` when the option is
present. It omits the field otherwise.

When `--record-model-profile` is present, Satyrn Agent adds `model_profile` to
its `configuration_effective` event. The object holds the effective context
window, output limit, seed, temperature, top-p, top-k, min-p, presence penalty,
and thinking level. When the flag is absent, the payload is unchanged.

The harness maps this object into `configuration.runtime.model_profile` and
keeps the public record schema version at 5. The effective configuration
identity covers the object. Existing arms keep their identity because the
object stays absent.

## Trust boundary

The model profile remains the model authority. The harness checks the weights
digest before the trial, and the record keeps the profile digest and copied
profile. The new flags change only the declared model settings for Satyrn
Agent. They do not change the case, sandbox, workspace, discovery policy, or
network policy.

## Non-goals

- Model-profile application for Pi. Pi uses its own fixed agent settings.
- Automatic retries, guards, acceptance gates, or workflow hooks.
- A change to the Satyrn Agent default sampling profile.
