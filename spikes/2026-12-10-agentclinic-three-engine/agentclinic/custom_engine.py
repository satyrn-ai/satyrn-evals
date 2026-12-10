"""Run AgentClinic through custom Python orchestration."""

import json

from agentclinic.attempt import grade_attempt, prepare_attempt, run_pi, write_public_record


def main() -> None:
    attempt = prepare_attempt("custom")
    run_pi(attempt)
    grade_attempt(attempt)
    print(json.dumps(write_public_record(attempt), indent=2))


if __name__ == "__main__":
    main()
