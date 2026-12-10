"""Run the shared AgentClinic attempt as a Pydantic Evals dataset."""

import asyncio
from dataclasses import dataclass

from agentclinic.attempt import (
    Attempt,
    grade_attempt,
    prepare_attempt,
    run_pi,
    write_public_record,
)


def finalize_evaluation(attempt: Attempt, grade: dict) -> bool:
    attempt.grade = grade
    return write_public_record(attempt)["status"] == "passed"


async def main() -> None:
    from pydantic_evals import Case, Dataset
    from pydantic_evals.evaluators import Evaluator, EvaluatorContext
    from rich.console import Console

    @dataclass
    class DockerOracle(Evaluator):
        def evaluate(self, ctx: EvaluatorContext) -> bool:
            return finalize_evaluation(ctx.output, grade_attempt(ctx.output))

    attempt = prepare_attempt("pydantic-evals")
    dataset = Dataset(
        name="agentclinic-easy-phase1",
        cases=[Case(name="home-page", inputs=attempt)],
        evaluators=[DockerOracle()],
    )

    def execute(attempt: Attempt) -> Attempt:
        try:
            run_pi(attempt)
        except Exception as error:
            attempt.agent_exit_code = 1
            (attempt.artifacts / "adapter-error.txt").write_text(
                f"{type(error).__name__}: {error}\n"
            )
        return attempt

    report = await dataset.evaluate(execute, task_timeout=600)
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
