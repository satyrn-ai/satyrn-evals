---
status: accepted
date: 2026-11-30
deciders: Project owner, with production and development/review scope approved in satyrn-agent PR #47
links:
  - ../sdd.md
  - ../../ROADMAP.md
---

# Use open-weight models

Satyrn Evals evaluates a model harness and fine-tuned models. Eval inference
and model-assisted development and review must use open-weight models whose
licenses permit those uses. We do not use frontier-lab models from OpenAI,
Anthropic, or Google Gemini because restrictions on output use or
competing-model training can conflict with this work. Satyrn does not accept
that terms-of-service risk.

This record adapts the accepted decision in satyrn-agent
`docs/adr/0001-use-open-weight-models.md` and PR #47.

## Consequences

- Self-hosted and hosted inference are both permitted when the model is
  open-weight and its current license and service terms permit Satyrn's
  intended eval, harness development, and fine-tuning uses. Record that review
  with the model choice. Open weights alone do not prove that every use is
  permitted.
- Eval configuration must not depend on OpenAI, Anthropic, or Gemini models.
  Development and review agents have the same restriction to prevent those
  providers from entering the project's model-training workflow.
- The current review providers are DeepSeek and Kimi. A provider or model
  change requires the same license and terms review. Changing this policy
  requires an ADR that supersedes this one.

## Related records

- [Research and eval evidence rules](../sdd.md#research-and-eval-evidence)
- [Current roadmap](../../ROADMAP.md)
