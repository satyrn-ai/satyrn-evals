# 2026-12-06 - Use open-weight models

## Decision

Eval inference and model-assisted development and review must use open-weight
models whose licenses permit those uses. We do not use frontier-lab models
from OpenAI, Anthropic, or Google Gemini.

## Context & Rationale

Satyrn Evals evaluates a model harness and fine-tuned models. Restrictions on
output use or competing-model training can conflict with this work. Satyrn
does not accept that terms-of-service risk.

This record adapts the accepted decision in satyrn-agent
`docs/adr/0001-use-open-weight-models.md` and PR #47 from 2026-11-30.
[PR #4](https://github.com/satyrn-ai/satyrn-evals/pull/4) contains the
satyrn-evals proposal and review.

Related records: [M1.1 roadmap](../../ROADMAP.md#phase-1-process-and-roadmap)
and [research and eval evidence rules](../sdd.md#research-and-eval-evidence).

### Options Considered

#### Frontier-lab models

Reject OpenAI, Anthropic, and Google Gemini models because their output-use or
competing-model training restrictions can conflict with Satyrn's work.

#### Open weights without a terms review

Reject model selection based only on open weights. Open weights alone do not
prove that the current license and service terms permit every intended use.

## Impact & Next Steps

- Use self-hosted or hosted inference when the model is open-weight and its
  current license and service terms permit Satyrn's intended eval, harness
  development, and fine-tuning uses. Record that review with the model choice.
- Do not use OpenAI, Anthropic, or Gemini models in eval configuration,
  development agents, or review agents.
- Use DeepSeek and Kimi as the current review providers. Give every provider
  or model change the same license and terms review.
- Replace this policy through a new ADR that supersedes this one.
