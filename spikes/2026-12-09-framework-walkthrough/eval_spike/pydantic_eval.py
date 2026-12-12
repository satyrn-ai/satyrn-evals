"""Run the calculator task as a Pydantic Evals dataset."""

import asyncio
from dataclasses import dataclass

from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext
from rich.console import Console

from eval_spike.attempt import prepare_attempt, run_attempt
from eval_spike.config import parse_calculator_args


@dataclass
class SandboxOracle(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return bool(ctx.output["passed"])


async def main() -> None:
    attempt = prepare_attempt("pydantic-evals", parse_calculator_args())
    dataset = Dataset(
        name="calculator-spike",
        cases=[Case(name="calculator", inputs=None)],
        evaluators=[SandboxOracle()],
    )

    async def execute(_: None) -> dict:
        return await run_attempt(attempt)

    report = await dataset.evaluate(execute)
    with (attempt.artifacts / "report.txt").open("w") as stream:
        report.print(
            console=Console(file=stream, width=120),
            include_input=False,
            include_output=False,
            include_reasons=True,
        )
    print(f"Artifacts: {attempt.artifacts}")


if __name__ == "__main__":
    asyncio.run(main())
