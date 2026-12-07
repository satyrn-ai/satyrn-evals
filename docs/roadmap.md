# Satyrn Evals roadmap

Scope: [Issue #1](https://github.com/satyrn-ai/satyrn-evals/issues/1).
Process: [SDD rules](sdd.md). Terms: [Glossary](glossary.md).

Cycle rows are initial outcome proposals. Brainstorm each phase and split or
add bounded cycles before implementation. Each cycle fits one reviewable pull
request.

## Now

- In flight: [M1.1](#phase-1-process-and-roadmap) ([PR #4](https://github.com/satyrn-ai/satyrn-evals/pull/4) review pending).
- Held: None.
- Next: [M2.1](#phase-2-documentation-site).

## Phase 1: Process and roadmap

| Cycle | Ships | Excludes | Status | Records |
| --- | --- | --- | --- | --- |
| M1.1 | SDD rules, roadmap, glossary, ADR guide and template, the open-weight model ADR, agent instructions, contribution guide, Testing Value Gate, PR review loop workflow reference, and the ASD-STE100 documentation rule. | Documentation site, eval implementation, and a vendored language skill. | in flight | [PR #4](https://github.com/satyrn-ai/satyrn-evals/pull/4), [Spec](specs/2026-12-06-m1-sdd-process-design.md), [plan](plans/archive/2026-12-06-m1-sdd-process.md), [ADR 0001](adr/0001-use-open-weight-models.md) |

## Phase 2: Documentation site

| Cycle | Ships | Excludes | Status | Records |
| --- | --- | --- | --- | --- |
| M2.1 | A minimal Zensical website that explains the SDD process and includes the glossary, roadmap, GitHub Actions deployment, and the minimum Python project configuration. | Project vision content, prior-art ingestion, and eval implementation. | proposed | None |

## Phase 3: Vision and eval direction

| Cycle | Ships | Excludes | Status | Records |
| --- | --- | --- | --- | --- |
| M3.1 | The project vision: why, what, how, and who. Publish it through the documentation site. | The eval framework decision and implementation. | proposed | None |
| M3.2 | A research verdict on Harbor, Pydantic Evals, another option, or no framework. Record the cross-cycle decision in an ADR. | Changing the open-weight model policy. Framework implementation and unsupported comparative claims. | proposed | None |

## Phase 4: Prior-art research

| Cycle | Ships | Excludes | Status | Records |
| --- | --- | --- | --- | --- |
| M4.1 | An inventory of the mellum-worker to satyrn-pi porting material. Record sources, licenses, provenance, and sensitive-content constraints. | Porting code and copying material with unapproved redistribution rights. | proposed | None |
| M4.2 | Research documents that synthesize the approved prior art and linked roadmap entries for later work. | Implementation and duplication of source material in the roadmap. | proposed | None |

## Phase 5: First alpha release

| Cycle | Ships | Excludes | Status | Records |
| --- | --- | --- | --- | --- |
| M5.1 | The smallest useful executable eval change and its behavior evidence. | Release automation and package publication. | proposed | None |
| M5.2 | PyPI trusted-publishing automation, artifact installation smoke checks, and release instructions. | Publishing a release and adding eval features. | proposed | None |
| M5.3 | Publication of `0.1a5` to PyPI, its release tag, and installation evidence from the published artifact. This is the normalized form of `0.1alpha5` in issue #1. | New features and claims beyond the release checks. | proposed | None |

## Phase 6: Ongoing development

| Cycle | Ships | Excludes | Status | Records |
| --- | --- | --- | --- | --- |
| M6.1 | A process retrospective after the first three closed cycles. Record roadmap accuracy, cycle size, document usefulness, evidence links, overhead, and approved process changes. | Starting before three cycles close and unrelated product changes. | proposed | None |

Add later cycles through the phase brainstorming process. Give each cycle a
named deliverable rather than adding a general implementation row.
