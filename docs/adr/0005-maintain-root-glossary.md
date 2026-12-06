# 2026-12-06 - Maintain a root glossary

## Decision

Keep the single project glossary at `GLOSSARY.md` in the repository root.
Maintain it through the rules in
[contributor instructions](../../AGENTS.md#glossary-maintenance). Add only new
or potentially ambiguous project terms. A clear definition in a primary record
is enough.

## Context & Rationale

Matt Pocock's
[domain modeling skill](https://github.com/mattpocock/skills/blob/main/skills/engineering/domain-modeling/SKILL.md)
uses a root glossary for a single-context repository. This project extracts
only the maintenance rules from that skill and its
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

Keeping the glossary under `docs/` conflicts with the single-context convention
in the source skill. Vendoring the complete skill adds unused ADR and
multi-context rules and their maintenance cost.

## Impact & Next Steps

The glossary moved from `docs/GLOSSARY.md` to `GLOSSARY.md`, and all live paths
were updated. Make sure that `GLOSSARY.md` exists at the root and
`docs/GLOSSARY.md` does not. Make sure that local links resolve and no old path
remains. Make sure that `AGENTS.md` contains the glossary-maintenance rules.
Use `git diff --check`. Do not add automated tests for this static process
change.
