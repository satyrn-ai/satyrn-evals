# 2027-01-02 - Isolate application runtime probes

## Decision

Satyrn Evals uses an optional application probe to observe runtime behavior in
the application sandbox. The probe writes raw observations, and trusted pytest
code owns every grading decision. The fixture proof and each trial use one probe
lifecycle. A case without a probe keeps its current commands, artifacts, and
grading behavior.

## Context & Rationale

The [application sandbox probe design](../specs/2027-01-02-application-sandbox-probe-design.md)
corrects the AgentClinic Phase 2 grader for
[issue #100](https://github.com/satyrn-ai/satyrn-evals/issues/100). The grader
must observe constructor, timestamp, and seed behavior. Static source checks
cannot observe all of these behaviors.

An import of application model code into trusted pytest gives that code access
to the hidden grader and the pytest process. This access violates the
boundary that [issue #29](https://github.com/satyrn-ai/satyrn-evals/issues/29)
closed. The [verifier isolation design](../specs/2026-12-25-verifier-isolation-design.md)
keeps the application and verifier sandboxes separate.

The application probe receives a copy of the submitted workspace and a separate
result directory. It receives no read grant for the hidden grader. The HTTP
application receives no grant for the probe source or result. Before each
expected check, the verifier removes the old result and operates the probe. A
normal nonzero probe exit leaves the grading decision to trusted pytest code. A
provider fault stops the check as a sandbox fault.

### Options Considered

- Static source checks: These checks need a large source parser and cannot
  observe all runtime forms.
- Runtime imports into trusted pytest: This option violates the verifier trust
  boundary.
- Isolated application probes: This option observes runtime behavior and keeps
  grading decisions in trusted pytest code.
- No change: This option keeps the incorrect grading behavior that the
  correction must remove.

## Impact & Next Steps

A case author can declare one regular Python probe file below `grader/`. The
probe operates once for each expected check in the fixture proof and in a trial.
A probe case writes a separate sandbox profile and probe logs. The repeated
probe adds process startup time to each check.

The verifier must remove a stale regular file or symbolic link without following
the link. It must refuse a directory or special file at the result path. Trusted
pytest code must treat an absent, old, malformed, or incomplete observation as a
failed dependent check.

A later ADR can replace this decision if the probe cannot preserve the verifier
trust boundary or if another interface can observe the required behavior with
less cost and the same isolation.
