# AgentClinic workshop case options

- Date: 2026-12-23
- Related: [agentclinic workshop case design](../specs/2026-12-23-agentclinic-workshop-case-design.md), [case directory](../../cases/agentclinic-workshop-01-complaints-board/case.yaml)

## Question

This note answers two questions for review by Roche. Is a harness extension
needed to turn the AgentClinic workshop into cases? Which parts of the
workshop can the current harness measure?

## Inputs

| Item | Value |
| --- | --- |
| Source repository | `jetbrains-academy/ai-dev-workshop` |
| Published source commits | `a744bcca582747fc33fc0ad4e13de7d7d5048de1` on `origin/dev`, `47a03385479d026f43aec921f742ce5fd64de9f1` on `origin/phase-4-run` |
| Specs | The mission, roadmap, and tech stack match the MIT AgentClinic starter |
| Telemetry | 17 local Pi session directories with 77 JSONL session files |
| Model trials | 1 exploratory trial with the local model digest |

The telemetry stays local. It contains host paths and private names. The raw
session files are not committed. The case has no session hash.

## Findings

1. The current case format gives one instruction to one Pi run. The case has no
   field for a prompt list or a session.
2. The Pi agent command uses `--print`, `--no-session`, `--no-extensions`,
   `--no-skills`, `--no-prompt-templates`, `--no-approve`, and `--no-mcp`.
   It offers the tools `read`, `bash`, `edit`, and `write` with thinking off.
3. The recorded-session converter joins a prompt list with blank lines into one
   `instruction.md`. It does not run turns or keep state between prompts.
4. Most Phase 2 telemetry sessions use four user prompts: brainstorm, plan,
   execution, and finish. The current harness cannot run that sequence with
   skills or approvals.
5. The published `dev` branch holds the Phase 1 implementation and the Pi
   configuration. The prototype drops that starting code from the workspace.
   The workspace uses a Phase 1 state that the project authored.
6. The workshop repository has no license file. The prototype carries no
   license text, and the provenance records the license as unlicensed. The
   review must get permission before publication.

## Local trial

The prototype ran one exploratory trial with the local Qwen3.8-27B weights and
the local host profile. The trial used a temporary local pin override because
the local weights differ from the official pin. The run restored the official
pin after the trial. The trial was mechanically valid and passed all 13 checks.
It had 12 turns, 16 tool calls, and a duration of 335.9 seconds.

A single trial is an exploratory screen. It shows that the case, the grader,
the sandbox, and the local model path work together. It makes no comparative
claim.

## Recommendation

Use the current harness for ordered single-prompt cases. The first prototype
case runs with no harness change. This option tests the Phase 2 build result
and the Phase 1 regression.

Do not extend the harness in this cycle. A later cycle can add a prompt list to
the case input and a persistent Pi session to the runtime. That cycle must also
decide the skill and approval policy for the SDD workflow. It needs a separate
design and a preregistered comparison before a run makes a comparative claim.

The one-prompt-per-case option needs no runtime change. It needs one frozen
workspace for each prompt and one grader per prompt. It costs more authoring
work, so use it only for the prompts that matter to the question.

## Follow-up issues

- [#60](https://github.com/satyrn-ai/satyrn-evals/issues/60): support prompt
  sequences across turns.
- [#61](https://github.com/satyrn-ai/satyrn-evals/issues/61): convert sanitized
  Pi JSONL sessions to case inputs.
- [#62](https://github.com/satyrn-ai/satyrn-evals/issues/62): state the lazy
  import rule for phase graders.
- [#63](https://github.com/satyrn-ai/satyrn-evals/issues/63): record license
  evidence and permission state.
- [#64](https://github.com/satyrn-ai/satyrn-evals/issues/64): make the quality
  gate pass on Darwin.
- [#65](https://github.com/satyrn-ai/satyrn-evals/issues/65): add suite grouping
  and dependency metadata.

## Run count

One exploratory trial ran with the local model digest. The fixture proof also
passed without a model.
