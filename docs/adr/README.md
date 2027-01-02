# Architecture decision records

An architecture decision record (ADR) records a durable decision that affects
several feature cycles. Use an ADR for a decision such as the eval framework,
the run-record schema, or the grading contract. Keep a feature-local decision
in its research document or spec. Do not create an ADR for a correction to a
proposal that is under review. Update the existing record instead.

## Index

| ADR | Date | Decision scope |
| --- | --- | --- |
| [0001 - Use open-weight models](0001-use-open-weight-models.md) | 2026-12-06 | Eval inference, model-assisted development, and review use open-weight models. Superseded by ADR 0009. |
| [0002 - Use Pydantic Evals as the eval engine and Nono as the sandbox](0002-pydantic-evals-engine-nono-sandbox.md) | 2026-12-13 | The eval engine, the default sandbox, and the authority of the public trial record. |
| [0003 - Use Zensical and GitHub Pages for the docs site](0003-zensical-github-pages-docs.md) | 2026-12-18 | The site generator, copied theme, and GitHub Pages deployment. Superseded by ADR 0004 for the publication policy. |
| [0004 - Publish project records](0004-publish-project-records.md) | 2026-12-19 | Every Markdown record under `docs/` is a public page with a site navigation link. |
| [0005 - Keep sequence runs extension-free and non-interactive](0005-keep-sequence-runs-extension-free-and-non-interactive.md) | 2026-12-25 | All sandboxed trials disable skills, extensions, and approvals, and keep timeouts in AgentSpec. |
| [0006 - Store raw evidence outside Git](0006-store-raw-evidence-outside-git.md) | 2026-12-25 | Raw evidence stays outside Git, with best-effort local retention until a permanent strategy exists. |
| [0007 - Accept the PrismML llama.cpp server](0007-accept-the-prismml-llama-cpp-server.md) | 2026-12-25 | Pin the PrismML llama.cpp server as an alternative inference engine for PQ2_0 weights. |
| [0008 - Store raw evidence outside Git with a hash index](0008-store-raw-evidence-outside-git-with-a-hash-index.md) | 2026-12-25 | The `evidence-index` command writes a sorted JSON Lines index of regular files with size and SHA-256 under the ADR 0006 retention policy. |
| [0009 - Allow frontier-model consultation](0009-frontier-model-consultation.md) | 2026-12-29 | Eval inference, development, and review use open-weight models, with a disclosed last-resort exception for human consultation. |
| [0010 - Isolate application runtime probes](0010-isolate-application-runtime-probes.md) | 2027-01-02 | Optional application probes write raw observations in the application sandbox, and trusted pytest code owns grading decisions. |

## File rules

Store each ADR as `docs/adr/NNNN-short-title.md`. Use four sequential digits
and a short lowercase title with hyphens. Copy [the template](template.md) to
start a new ADR.

Put the proposal date in the document title. Link related research, GitHub
issues, pull requests, and ADRs when they exist. Keep the ADR short and put
detailed eval evidence in the linked research document. Do not create a
numbered ADR before a real decision exists.

## Propose and approve

An ADR in an open pull request is a proposal. Review the decision and its
evidence in that pull request. Merging the pull request into `main` approves
the ADR. Do not add a status field or a separate acceptance step.

A closed, unmerged pull request is not an approved ADR. Keep rejected proposals
in the pull request history.

## Replace a decision

1. Open a pull request with a new ADR that links to the old ADR.
2. In the same pull request, add a `## Superseded by` section to the old ADR
   with a link to the new ADR.
3. Merge the pull request to approve the replacement. Keep both ADRs as
   historical records.

Do not erase the old decision or its consequences.
