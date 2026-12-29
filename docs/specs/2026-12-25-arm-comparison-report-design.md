# Arm comparison report

- Status: implemented
- Date: 2026-12-25
- Issue: [satyrn-evals#72](https://github.com/satyrn-ai/satyrn-evals/issues/72)
- Related: [harness design](2026-12-13-eval-harness-design.md) and
  [operator guide](../run-evals.md).

## Purpose

An operator needs one read-only report over trial records. The report groups
records into arms and cases, compares repeated trials within an arm, shows the
per-check results, and ranks the arms for each case. The report is descriptive.
It makes no comparative product claim without a preregistered decision rule.

## Inputs

The report reads only `<run-root>/runs/*/result.json`. Each file must be a
current schema version 5 public trial record. A missing run directory, an
empty record set, or an invalid record fails with exit code 1 and no report.

The report groups records by case id and `case_sha256`. Each group gets one
entry in `cases`, sorted by case id and then by `case_sha256`. One entry never
compares records with different `case_sha256` values.

## Arm identity

An [arm](../glossary.md#arm) is the exact model, model weights digest, model
profile digest, host profile digest, and agent metadata (`name`, `version`,
`model`, `reasoning`). The report derives one stable `arm_id` from those fields.

## Report shape

`satyrn-evals report --run-root <run-root>` prints one JSON object:

- `schema_version`: `1`
- `run_root`: the input path text
- `record_count`: the number of records read
- `cases`: an array sorted by case id and `case_sha256`, each with:
  - `case`, `case_sha256`
  - `arms`: summaries sorted by `arm_id`, each with the arm identity, trial
    counts, valid and invalid trial counts, passed and failed valid trials,
    pass rate, fixed-sample pass rate, outcome reason counts, mean duration
    of valid trials, and per-check pass rates
  - `ranking`: arm ids in rank order
  - `best_observed`: the ids of the arms with the highest pass rate among
    valid trials, or an empty list when no arm has a valid trial

The check summary counts only mechanically valid trials. A missing check
outcome in a valid trial counts as failed. The pass rate is `null` when an arm
has no valid trial.

`pass_rate` is the valid-only pass rate, `passed_trials` divided by
`valid_trials`, or `null` when `valid_trials` is 0.
`fixed_sample_pass_rate` is the number of records with `status: passed`
divided by all `trials` in the arm, or `null` when `trials` is 0. The two
rates are equal when every trial in the arm is mechanically valid.

`outcome_reasons` maps each non-null `outcome_reason` value that occurs in
the arm records to its count over all trials of the arm. It omits reasons
whose count is 0. A model parser error or request-limit exit is a model
outcome, so it has `mechanical_status: valid` and counts in `valid_trials`.
When its `status` is `agent_failed`, it counts in `failed_trials` and lowers
both pass rates.

## Ranking rule

For each case, rank arms by:

1. Higher pass rate of mechanically valid trials.
2. Fewer mechanically invalid trials.
3. Lower mean duration of valid trials.
4. Lower `arm_id` as a stable final tie-break.

`best_observed` names the arms with the highest pass rate among valid trials.
It uses no lower ranking key. The trial counts in `arms` sit next to
`best_observed`, so readers can judge how much a rate means. A later
preregistered comparison can use this report as input, but the report does not
turn a descriptive rank into a quality claim.
