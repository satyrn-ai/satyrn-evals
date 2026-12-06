# Use open-weight models

- Status: accepted
- Date: 2026-12-06
- Links: [Research and eval evidence rules](../sdd.md#research-and-eval-evidence), [Current roadmap](../../ROADMAP.md)

## Context

Satyrn Evals evaluates a model harness and fine-tuned models. Restrictions on
output use or competing-model training can conflict with this work. Satyrn
does not accept that terms-of-service risk.

The project owner approved adoption for satyrn-evals in
[PR #4](https://github.com/satyrn-ai/satyrn-evals/pull/4) on 2026-12-06.

This record adapts the accepted decision in satyrn-agent
`docs/adr/0001-use-open-weight-models.md` and PR #47 from 2026-11-30.

## Decision

Eval inference and model-assisted development and review must use open-weight
models whose licenses permit those uses. We do not use frontier-lab models
from OpenAI, Anthropic, or Google Gemini.

## Alternatives

### Frontier-lab models

Reject OpenAI, Anthropic, and Google Gemini models because their output-use or
competing-model training restrictions can conflict with Satyrn's work.

### Open weights without a terms review

Reject model selection based only on open weights. Open weights alone do not
prove that the current license and service terms permit every intended use.

## Consequences

- Self-hosted and hosted inference are both permitted when the model is
  open-weight and its current license and service terms permit Satyrn's
  intended eval, harness development, and fine-tuning uses. Record that review
  with the model choice.
- Eval configuration must not depend on OpenAI, Anthropic, or Gemini models.
  Development and review agents have the same restriction to prevent those
  providers from entering the project's model-training workflow.
- The current review providers are DeepSeek and Kimi. A provider or model
  change requires the same license and terms review. Changing this policy
  requires an ADR that supersedes this one.
