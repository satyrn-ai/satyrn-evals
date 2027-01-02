# AI Dev Workshop permission record

Date: 2026-12-26

This record documents the permission for the AgentClinic workshop cases that
come from `https://github.com/jetbrains-academy/ai-dev-workshop`.

## Source

- Repository: `https://github.com/jetbrains-academy/ai-dev-workshop`
- Source commit: `a744bcca582747fc33fc0ad4e13de7d7d5048de1`
- Cases: `agentclinic-workshop-01-complaints-board`,
  `agentclinic-workshop-02-add-complaint`, and
  `agentclinic-workshop-03-resolve-complaint`

## Permission

Paul Everitt stated in the Localpowers kickoff conversation on 2026-12-25 that
the AI Dev Workshop code is his work and that he is with JetBrains.

The permission covers the use of the AI Dev Workshop source in the Satyrn Evals
AgentClinic workshop cases, including the derived workspace, prompts, and
graders.

## Evidence

The conversation is the source of the statement. No separate permission letter
or public issue comment exists at the time of this record. The provenance files
for the three cases reference this record with `status: permission-granted`.

## Qualification

On 2026-12-26, the original six AgentClinic cases passed the model-free
`qualify` proof with the local LP.3 PrismML host profile. This proof did not
include `agentclinic-workshop-01-complaints-board-behavioral`.

On 2027-01-02, the behavioral variant passed the model-free `qualify` proof
with a schema version 3 host profile. The known-good baseline passed all 13
checks. The known-broken baseline failed only
`test_complaint_gets_own_timezone_aware_timestamp`. The final case content hash
is
`bb3874c2aaa20546800c23a2c04c00e8a304fb8e55f4be60a85132d5edacc5f4`.

The three original workshop cases remain `local-only` in the integration-branch
manifest until a later publication decision.
