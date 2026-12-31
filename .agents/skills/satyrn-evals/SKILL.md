---
name: satyrn-evals
description: "Required for any work in the satyrn-evals repository. Covers the seven accepted architecture decision records, the devenv plus uv workflow, the prek quality gate, the strict Zensical documentation build, ASD-STE100 Strict mode for documentation, and the raw evidence rules. Use whenever the task changes eval cases, harness code, tests, docs or ADRs here."
---

# 🪐 satyrn-evals: how work happens here

Load this skill before you change anything in the repository. `AGENTS.md` is the
index and it wins when this skill and it differ. Read `docs/sdd.md` at the
repository root before you change a milestone, spec or plan.

## The decisions that bind this repository

Read `docs/adr/README.md` for the index, then the record your change touches. A
decision in an open pull request is a proposal; merging it approves it. Replace a
decision with a new ADR that links to the old one and adds a `## Superseded by`
section there. Do not erase an old decision.

| ADR | What it requires of you |
|---|---|
| 0001 Open-weight models | Eval inference, development and review use open-weight models whose current license and service terms permit those uses. No OpenAI, Anthropic or Google Gemini models in eval configuration, development agents or review agents. Record the license review with the model choice. |
| 0002 Pydantic Evals and Nono | Pydantic Evals is the engine and Nono the default sandbox. The public trial record is the authority and the engine report is derived from it. Author cases against the case format, with no engine detail in it. |
| 0004 Publish project records | Every Markdown file under `docs/` is a public page by default. A new public page needs a `nav` entry in `zensical.toml` and valid links. Internal-only material stays outside `docs/` or in `exclude_docs`. Review every new record for credentials, tokens, host paths and personal data before merge. |
| 0005 Extension-free sequence runs | Sandboxed trials run with skills, extensions, prompt templates, context files, themes, approvals and MCP disabled, and a case cannot enable them. Pi uses only `read`, `bash`, `edit` and `write` with thinking off. Timeouts stay in `AgentSpec` at 600 seconds per prompt command; a case cannot declare one. |
| 0006 Raw evidence outside Git | Do not commit raw trial evidence or large local evidence directories. Put the results and sanitized excerpts that support a conclusion in the research record itself, and do not make a record depend on raw files staying available. |
| 0007 PrismML llama.cpp server | `SOURCE.json` holds two inference pins. Upstream llama.cpp stays the default; `host-profile --inference-executable <path>` selects the PrismML server for PQ2_0 weights. A new accepted server needs a new ADR. |

ADR 0003 is superseded by 0004 for the publication policy and keeps its platform
decisions.

## Set up and run the gate

```bash
devenv shell
uv sync --frozen
uv run --frozen prek install
```

Then, after a change:

```bash
uv run --frozen prek run --all-files --show-diff-on-failure
uv run --frozen pytest
```

The gate runs Ruff lint and format, ty, pyproject-fmt, yamllint, the file hygiene
hooks and the `TypeGuard` ban. The suite skips the opt-in Nono rows unless
`SATYRN_REAL_NONO=1` is set, and runs the real-case proof when `SATYRN_HOST_PROFILE`
names a host profile.

Add a test only when it passes the project-local Testing Value Gate at
`.agents/skills/testing-value-gate/SKILL.md`. When you skip a new test, state the
direct check you used instead.

## Documentation language

Use ASD-STE100 Simplified Technical English, Issue 9, in Strict mode for repository
documents, GitHub issues and pull requests. That rule wins over any personal style
here. Do not change code, identifiers, commands, file paths, quoted errors or
verbatim evidence to satisfy language rules. If the upstream `simple-english` skill
is unavailable, ask before installing anything.

Build the site strictly, because a warning is a failure:

```bash
uv run --frozen zensical build --strict --clean
```

## Never publish private data

Do not put personal information, network detail or credential material in a repository,
a pull request, an issue, a commit message or a comment. That covers account names and home
paths, hostnames, private addresses, ports, keys and tokens. Report a finding by its effect,
not by the value that exposes it: say "the endpoint answered on a private port", not the
address. Redact before you commit, not after a reviewer asks.

Your agent may print your home path, hostname, model route or a key while answering an unrelated question. Read every output before you paste or commit it.
## Read next

| Task | File |
|---|---|
| Where a change goes, the case/runtime/sandbox split, which module owns what | [references/architecture.md](references/architecture.md) |
| Before touching the sandbox, a layout check or an inference preflight | [references/gotchas.md](references/gotchas.md) |
| Writing or reviewing an eval case, sandbox flags, evidence handling | [references/evals.md](references/evals.md) |
| Documentation records, publishing a new page, ADR procedure | [references/docs.md](references/docs.md) |
| Choosing a model or agent, adding a commit trailer | [references/model-policy.md](references/model-policy.md) |

## The gate that already lives here

[`testing-value-gate`](../testing-value-gate/SKILL.md) — sibling skill in this repository
decides whether a test is worth adding or whether direct verification is the right tool.
Run it before you add an automated test. It stays a separate skill: this one does not
absorb it.
