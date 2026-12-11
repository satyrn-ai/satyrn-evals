"""Run the calculator task without an eval framework."""

import json

from eval_spike.attempt import grade_attempt, prepare_attempt, run_pi


def main() -> None:
    attempt = prepare_attempt("custom")
    run_pi(attempt)
    result = grade_attempt(attempt)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
