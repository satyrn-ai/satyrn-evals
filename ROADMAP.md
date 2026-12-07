# Satyrn Evals roadmap

Scope: [Issue #1](https://github.com/satyrn-ai/satyrn-evals/issues/1).
Process: [SDD rules](docs/sdd.md). Terms: [Glossary](docs/glossary.md).

Cycle rows are initial outcome proposals. Brainstorm each phase and split or
add bounded cycles before implementation. Each cycle fits one reviewable pull
request. Use GitHub milestones only for user-visible releases or delivery
boundaries.

## Now

In flight: [M1.1](#phase-1-process-and-roadmap) implementation is complete.
Review and merge are pending.

Held: None.

Parked: [AgentClinic migration](https://github.com/satyrn-ai/satyrn-evals/issues/5)
waits for its reopen condition.

Next: [M2.1](#phase-2-documentation-site) starts after M1.1 closes.

## Phase 1: Process and roadmap

| Cycle | Ships | Excludes | Status |
| --- | --- | --- | --- |
| M1.1 | Infrastructure: SDD rules, roadmap, backlog, glossary, ADR guidance, the PR review loop reference and its workflow, the open-weight model decision, contributor instructions, and the ASD-STE100 documentation requirement. | Documentation site, eval implementation, and a vendored language skill. | in flight. Implementation is complete. Review and merge are pending. [Spec](docs/specs/2026-12-06-m1-sdd-process-design.md) and [plan](docs/plans/archive/2026-12-06-m1-sdd-process.md) and [review-loop ADR](docs/adr/0002-reference-pr-review-loop.md) and [open-weight ADR](docs/adr/0001-use-open-weight-models.md) and [ADR workflow ADR](docs/adr/0003-merge-adr-approval.md) and [Testing Value Gate ADR](docs/adr/0004-testing-value-gate.md) and [glossary ADR](docs/adr/0005-place-glossary-in-docs.md) and [work-tracking ADR](docs/adr/0006-track-backlog-in-github-issues.md). |

## Phase 2: Documentation site

| Cycle | Ships | Excludes | Status |
| --- | --- | --- | --- |
| M2.1 | A minimal Zensical website that explains the SDD process, includes the glossary, roadmap, and roadmap archive, links to the GitHub issue backlog, and includes GitHub Actions deployment and the minimum Python project configuration. | Project vision content, prior-art ingestion, and eval implementation. | proposed. Start after M1.1. |

## Phase 3: Vision and eval direction

| Cycle | Ships | Excludes | Status |
| --- | --- | --- | --- |
| M3.1 | The project vision: why, what, how, and who. Publish it through the documentation site. | The eval framework decision and implementation. | proposed. Start after M2.1. |
| M3.2 | A research verdict on Harbor, Pydantic Evals, another option, or no framework. Record the cross-cycle decision in an ADR. | Changing the open-weight model policy. Framework implementation and unsupported comparative claims. | proposed. Start after M3.1. |

## Phase 4: Prior-art research

| Cycle | Ships | Excludes | Status |
| --- | --- | --- | --- |
| M4.1 | An inventory of the mellum-worker to satyrn-pi porting material. Record sources, licenses, provenance, and sensitive-content constraints. | Porting code and copying material with unapproved redistribution rights. | proposed. Start after M3.2. |
| M4.2 | Research documents that synthesize the approved prior art and linked roadmap entries for later work. | Implementation and duplication of source material in the roadmap. | proposed. Start after M4.1. |

## Phase 5: First alpha release

| Cycle | Ships | Excludes | Status |
| --- | --- | --- | --- |
| M5.1 | The smallest useful executable eval change and its behavior evidence. | Release automation and package publication. | proposed. Start after M4.2. |
| M5.2 | PyPI trusted-publishing automation, artifact installation smoke checks, and release instructions. | Publishing a release and adding eval features. | proposed. Start after M5.1. |
| M5.3 | Publication of `0.1a5` to PyPI, its release tag, and installation evidence from the published artifact. This is the normalized form of `0.1alpha5` in issue #1. | New features and claims beyond the release checks. | proposed. Start after M5.2. |

## Phase 6: Ongoing development

| Cycle | Ships | Excludes | Status |
| --- | --- | --- | --- |
| M6.1 | A process retrospective after the first three closed cycles. Record roadmap accuracy, cycle size, document usefulness, evidence links, overhead, and approved process changes. | Starting before three cycles have closed and unrelated product changes. | proposed. Open after three cycles close. |

Add later cycles through the phase brainstorming process. Give each cycle a
named deliverable rather than adding a general implementation row.
