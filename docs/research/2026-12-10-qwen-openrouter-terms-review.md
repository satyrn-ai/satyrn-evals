# Qwen3.8 27B and OpenRouter terms review

- Review date: 2026-12-10
- Model: `openrouter/qwen/qwen3.8-27b`
- Provider: OpenRouter
- Scope: public-fixture eval inference, harness development, and local
  fine-tuning rights
- Decision: permitted for the recorded public-fixture spikes under the limits
  below

## Sources

- [OpenRouter Terms of Service](https://openrouter.ai/terms), last updated
  2026-08-31
- [OpenRouter Privacy Policy](https://openrouter.ai/privacy), last updated
  2026-12-02
- [OpenRouter Qwen3.8 27B model record](https://openrouter.ai/qwen/qwen3.8-27b)
- [Qwen3.8 27B license](https://huggingface.co/Qwen/Qwen3.8-27B/raw/main/LICENSE),
  Apache License 2.0

## Decision by use

| Use | Evidence | Decision |
| --- | --- | --- |
| Eval inference | OpenRouter accepts Input and returns Output under section 6.1. The prohibited-conduct list contains no eval or benchmark ban. The model record identifies Qwen3.8 27B as open-weight. | Permitted for public-fixture eval inference. |
| Harness development | The reviewed terms prohibit resale of API access and development of a competing service. A coding-agent and eval harness makes ordinary API calls; it does not resell API access or provide a competing model-routing service. | Permitted for harness development and operation. |
| Fine-tuning | Apache-2.0 section 2 grants rights to reproduce the work and prepare derivative works. Section 4 permits modified redistribution under its conditions. | Permitted for local fine-tuning under Apache-2.0. |
| Output use | OpenRouter section 6.1 leaves Output ownership to the Model Terms. The reviewed Model Terms are Apache-2.0, with no output-use or competing-model-training restriction in the license text. | Permitted under Apache-2.0. |

OpenRouter is not the fine-tuning provider in this decision. Its service terms
govern hosted inference. The Apache-2.0 license governs use and modification of
the model weights outside that hosted service.

## Data and operating limits

OpenRouter section 6.1 grants OpenRouter a license to process User Content to
operate the service. It also states that some model providers can store or
train on Inputs. The privacy policy repeats that provider data practices vary.

The two recorded spikes use public synthetic fixtures. They contain no
real-user sessions, personal data, or private client code. This review does not
approve real-user trace collection. Before such collection, record consent,
redaction, provider selection, prompt logging, model-training, and retention
settings for the selected provider route.

Recheck the model page, Model Terms, and provider terms before a model or
provider change. Also recheck them before real-user data enters the service.

## Evidence links

- [Calculator spike manifest](../../spikes/2026-12-09-framework-walkthrough/evidence/manifest.json)
- [AgentClinic spike manifest](../../spikes/2026-12-10-agentclinic-three-engine/evidence/manifest.json)
- [Open-weight model ADR](../adr/0001-use-open-weight-models.md)
