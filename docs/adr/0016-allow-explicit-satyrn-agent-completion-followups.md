# 2026-12-28 - Allow explicit Satyrn Agent completion follow-ups

## Decision

An eval command may enable the fixed completion follow-up rule for Satyrn
Agent with `satyrn-evals run --completion-followups`. The default is off. Pi
rejects the option and keeps its fixed behavior.

The rule sends `Continue.` up to three times after an empty reply, `Continue.`
once after a `finish_refused` event, and one skip-questions prompt when a reply
ends with `?`. The caps and prompt texts are part of the command and effective
configuration identity. The rule adds no extension, guard, acceptance gate, or
workflow hook.

## Context and rationale

The Completion follow-up prompts lesson needs a matched comparison of the
plain agent and a capped follow-up rule. AgentClinic used this rule to recover
from empty replies and finish refusals. Satyrn Evals previously sent only the
case prompts and could not continue an incomplete reply.

An explicit, default-off option enables the rule and leaves every existing arm
unchanged. The agent records its follow-up events, so the trial can check that
the rule fired and count its prompts.

## Options considered

- Add the follow-ups to the case prompt sequence: rejected because a fixed
  sequence cannot react to an empty reply or a refusal.
- Change the Satyrn Agent default: rejected because it changes every existing
  arm and breaks their configuration identity.
- Add an explicit, default-off Satyrn Agent reply rule: chosen because it
  tests one bounded change and records its identity.

## Impact and next steps

- Satyrn Evals accepts `--completion-followups` for Satyrn Agent and rejects it
  for Pi.
- Satyrn Agent accepts `--completion-followups` and records the caps and
  follow-up events.
- The public record runtime block records `completion_followups` when the agent
  reports it, and the metrics count follow-up checks and prompts. Existing
  records and arms keep their schema and identity.
