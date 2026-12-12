"""Run the calculator task without an eval framework."""

import asyncio
import json

from eval_spike.attempt import prepare_attempt, run_attempt
from eval_spike.config import parse_calculator_args


def main() -> None:
    attempt = prepare_attempt("custom", parse_calculator_args())
    result = asyncio.run(run_attempt(attempt))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
