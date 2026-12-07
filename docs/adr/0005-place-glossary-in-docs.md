# 2026-12-06 - Place the glossary in the documentation tree

## Decision

Keep the single project glossary at `docs/glossary.md`. Maintain it through
the rules in
[contributor instructions](../../AGENTS.md#glossary-maintenance). Add only new
or potentially ambiguous project terms. A clear definition in a primary record
is enough.

## Context & Rationale

Matt Pocock's
[domain modeling skill](https://github.com/mattpocock/skills/blob/main/skills/engineering/domain-modeling/SKILL.md)
uses a root glossary for a single-context repository. The planned Zensical
site instead needs glossary content in the documentation tree. Paul Everitt
identified this requirement during the review of
[PR #4](https://github.com/satyrn-ai/satyrn-evals/pull/4).

This project extracts only the maintenance rules from that skill and its
[glossary format](https://github.com/mattpocock/skills/blob/main/skills/engineering/domain-modeling/GLOSSARY-FORMAT.md):

- Surface conflicting, vague, and overloaded terms.
- Use concrete cases and current code or records to test meaning.
- Update the glossary when a term is resolved.
- Keep definitions short and free of implementation details.
- List aliases that readers must not use when this prevents confusion.
- Bold related glossary terms.

Do not import the skill's ADR guidance, multi-context map, or full file format.
This repository already has an ADR process and one project context.

### Options Considered

A root glossary with a documentation-site shell adds another path without
adding content. Keeping the canonical file at `docs/glossary.md` lets the
Zensical site include it directly. Vendoring the complete skill adds unused ADR
and multi-context rules and their maintenance cost.

## Impact & Next Steps

The glossary moved to `docs/glossary.md`, and all live paths were updated. The
M2.1 documentation site includes it directly. Make sure that
`docs/glossary.md` exists. Make sure that local links resolve and `AGENTS.md`
contains the glossary-maintenance rules. Use `git diff --check`. Do not add
automated tests for this static process change.
