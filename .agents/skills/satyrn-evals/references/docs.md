# satyrn-evals: records, publishing and ADRs

## Keep each record within its purpose

- `docs/sdd.md` — the process rules. Do not restate them elsewhere.
- `docs/adr/README.md` — decision summaries and links to the full records. The
  index is not a second copy of any record, and it carries no glossary terms.
- `docs/glossary.md` — project-specific or ambiguous terms. A term goes there only
  when its meaning matters across records. It has a line budget recorded in the file
  and a test enforces it. ADR index entries are not glossary terms.
- `CONTRIBUTING.md` — skill setup and the human AI-use policy.
- One record for one thing. Link the related records instead of copying project
  state into several of them.

## Publishing, from ADR 0004

Every Markdown file under `docs/`, except `README.md`, is a public page by default.

1. Add the page to `nav` in `zensical.toml`. A published page outside `nav` fails
   the gate.
2. Keep links valid and keep titles short enough for navigation.
3. Internal-only material goes outside `docs/`, or into `exclude_docs` with a stated
   reason. Do not make it public by moving it out of an excluded directory.
4. Review every new record for credentials, tokens, host paths and personal data
   before merge. A local path that names one account does not belong in a published
   record.

The build is strict: `uv run --frozen zensical build --strict --clean`, and any
warning fails it. `docs/README.md` stays out of the site navigation.

## Writing an ADR

Accepted records use this front matter:

```yaml
---
status: Accepted
date: YYYY-MM-DD
deciders: <who decided>
consulted: <optional>
supersedes: <optional, exact title or number>
---
```

Draft records say `status: Draft`. A decision in an open pull request is a proposal;
merging the pull request approves it. When a decision changes, write a new record
that links to the old one and add a `## Superseded by` section to the old record. Do
not erase the earlier decision.

Keep the glossary out of ADR index entries. Glossary terms that matter across
records belong in `docs/glossary.md`.

## Language, from CONTRIBUTING.md

ASD-STE100 Simplified Technical English, Issue 9, Strict mode: active voice, one
idea per sentence, 20 words maximum, approved dictionary forms, "you" for the person
reading. Short documents use numbered steps and no section headings; a document over
150 words uses up to six short sections.

The rule applies to repository documents, GitHub issues and pull requests. It does
not change code, identifiers, commands, file paths, quoted errors or verbatim
evidence. No tool guarantees compliance, and the official standard supplies the
approved dictionary.
