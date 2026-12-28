# Satyrn Agent completion follow-up design

- Status: implemented
- Date: 2026-12-28
- Cycle: explicit Satyrn Agent completion follow-up rule

## Purpose

Let an eval enable the fixed completion follow-up rule for Satyrn Agent and
record its caps. Existing arms keep their command and effective configuration
identity. Pi keeps its fixed behavior.

## Rule

The rule applies only to non-interactive Satyrn Agent runs. It sends these
bounded prompts for each base prompt:

- `Continue.` up to three times after an empty reply. An empty reply is an
  empty or whitespace reply, a printed tool call that starts with `{"name"`, or
  a printed `<tool_call>` block.
- `Continue.` once after a `finish_refused` session event.
- One skip-questions prompt when the reply ends with `?`. The prompt is
  `Skip the questions; the task requirements have the decisions. Continue and
  complete the task.`

The caps count each reason separately and reset for each base prompt. The
follow-up runs in the same session. The rule loads no extension, guard,
acceptance gate, or workflow hook.

## Command line

`satyrn-evals run` accepts `--completion-followups` for
`--agent satyrn-agent`. The default is off. Pi rejects the option. When the
option is present, the Satyrn Agent command receives `--completion-followups`.
The command digest covers the flag.

## Evidence

`agent-config.json` records the `completion_followups` object when the option
is present. It omits the field otherwise. The object holds the caps and both
prompt texts:

```json
{
  "empty_reply_continues": 3,
  "refused_finish_continues": 1,
  "question_skips": 1,
  "continue_prompt": "Continue.",
  "skip_questions_prompt": "Skip the questions; the task requirements have the decisions. Continue and complete the task."
}
```

Satyrn Agent adds the same object to its `configuration_effective` event when
the flag is present. The harness maps it into
`configuration.runtime.completion_followups`. The effective configuration
identity covers the object. Existing arms keep their identity because the
object stays absent.

Satyrn Agent emits one `completion_check` event for each reply and one
`completion_followup` event for each sent follow-up prompt. The harness maps
them into the trace and records `metrics.followups`, `metrics.empty_turns`,
`metrics.refused_finishes`, and `metrics.question_turns`. A measured trace
with no matching event reports `0`.

## Trust boundary

The rule changes only the reply loop of Satyrn Agent. It does not change the
case, sandbox, workspace, discovery policy, network policy, model settings, or
capability set. A finish refusal comes from a future finish check or test
event. The plain agent has no finish check.

## Non-goals

- Completion follow-ups for Pi.
- New extensions, guards, acceptance gates, or workflow hooks.
- A change to the Satyrn Agent default reply behavior.
