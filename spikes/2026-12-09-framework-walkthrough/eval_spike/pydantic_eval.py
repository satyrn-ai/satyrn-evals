"""Run the calculator task as a Pydantic Evals dataset."""

import asyncio
from dataclasses import dataclass

from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext
from rich.console import Console

from eval_spike.attempt import Attempt, grade_attempt, prepare_attempt, run_pi


@dataclass
class DockerOracle(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        result = grade_attempt(ctx.output)
        return result["passed"]


async def main() -> None:
    attempt = prepare_attempt("pydantic-evals")
    dataset = Dataset(
        name="calculator-spike",
        cases=[Case(name="calculator", inputs=attempt)],
        evaluators=[DockerOracle()],
    )

    def execute(attempt: Attempt) -> Attempt:
        run_pi(attempt)
        return attempt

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
