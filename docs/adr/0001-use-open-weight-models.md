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
Satyrn Evals proposal and review.

Related records: [Issue #1](https://github.com/satyrn-ai/satyrn-evals/issues/1),
[the M1 design](../specs/2026-12-06-m1-sdd-process-design.md),
[the M1 plan](../plans/archive/2026-12-06-m1-sdd-process.md), and
[research and eval evidence rules](../sdd.md#research-and-eval-evidence).

### Options Considered

- Frontier-lab models from OpenAI, Anthropic, or Google Gemini: rejected
  because output-use and competing-model terms conflict with Satyrn work.
- Open weights without a terms review: rejected because open weights alone do
  not prove that current license and service terms permit every intended use.

## Impact & Next Steps

- Use self-hosted or hosted inference only when the model is open-weight.
  Its current license and service terms must permit eval, harness, and
  fine-tuning uses. Record that review with the model choice.
- Do not use OpenAI, Anthropic, or Gemini models in eval configuration,
  development agents, or review agents.
- Review the current license and service terms before every model or provider
  change. Specific review providers, such as DeepSeek or Kimi, are operational
  choices and can change without a new ADR when the replacement obeys this
  policy.
- Replace this policy through a new ADR that supersedes this one.

## Superseded by

[ADR 0008](0008-frontier-model-consultation.md) permits disclosed human
consultation of frontier-lab models as a last resort. It carries forward the
open-weight requirement for eval inference and model-assisted development and
review.
