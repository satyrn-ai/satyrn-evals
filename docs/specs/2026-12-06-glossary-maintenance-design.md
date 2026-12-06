# Glossary maintenance design

- Status: approved
- Date: 2026-12-06
- Pull request: [satyrn-evals#4](https://github.com/satyrn-ai/satyrn-evals/pull/4)

## Intent

Use the single-context glossary location from Matt Pocock's domain modeling
skill. Extract only the rules needed to maintain this project's
glossary.

## Decisions

Move `docs/GLOSSARY.md` to `GLOSSARY.md` in the repository root. Update all
links and path references.

Add a Glossary maintenance section to `AGENTS.md` with these rules from the
[domain modeling skill](https://github.com/mattpocock/skills/blob/main/skills/engineering/domain-modeling/SKILL.md)
and its [glossary format](https://github.com/mattpocock/skills/blob/main/skills/engineering/domain-modeling/GLOSSARY-FORMAT.md):

- Surface conflicting, vague, and overloaded terms.
- Use concrete cases and current code or records to test meaning.
- Update the glossary when a term is resolved.
- Keep definitions short and free of implementation details.
- List aliases that readers must not use when this prevents confusion.
- Bold related glossary terms.

Keep the existing high bar: only new or potentially ambiguous project terms
belong in the glossary. A clear definition in a primary record is enough.

Do not import the skill's ADR guidance, multi-context map, or full file format.
This repository already has an ADR process and one project context.

## Alternatives

Keeping the glossary under `docs/` conflicts with the single-context convention
in the source skill. Vendoring the complete skill adds unused ADR and
multi-context rules and their maintenance cost.

## Verification

Make sure that `GLOSSARY.md` exists at the root and `docs/GLOSSARY.md` does not.
Make sure that local links resolve and no old path remains. Make sure that
`AGENTS.md` contains the glossary-maintenance rules. Use `git diff --check`.
Do not add automated tests for this static process change.
