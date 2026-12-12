"""Run the shared AgentClinic attempt as a Pydantic Evals dataset."""

import asyncio
from dataclasses import dataclass

from pydantic_evals.evaluators import Evaluator, EvaluatorContext

from agentclinic.config import EngineConfig, parse_engine_args
from agentclinic.attempt import (
    Attempt,
    close_attempt,
    empty_grade,
    grade_attempt_async,
    prepare_attempt,
    run_agent_async,
    write_public_record,
)
from agentclinic.sandbox import AttemptStageError


def finalize_evaluation(attempt: Attempt, grade: dict) -> bool:
    attempt.grade = grade
    return write_public_record(attempt)["status"] == "passed"


@dataclass
class SandboxOracle(Evaluator):
    async def evaluate(self, ctx: EvaluatorContext) -> bool:
        attempt = ctx.output
        if attempt.grade is None and attempt.error is None:
            try:
                grade = await grade_attempt_async(attempt)
            except AttemptStageError as error:
                attempt.error = {"stage": error.stage, "message": str(error)}
                grade = empty_grade()
        else:
            grade = attempt.grade or empty_grade()
        await close_attempt(attempt)
        return finalize_evaluation(attempt, grade)


async def execute(attempt: Attempt) -> Attempt:
    try:
        await run_agent_async(attempt)
    except asyncio.CancelledError:
        attempt.agent_exit_code = 124
        attempt.error = {"stage": "stopped", "message": "External cancellation"}
        attempt.grade = attempt.grade or empty_grade()
        await close_attempt(attempt)
        write_public_record(attempt)
        raise
    except AttemptStageError as error:
        attempt.error = {"stage": error.stage, "message": str(error)}
        attempt.grade = attempt.grade or empty_grade()
        (attempt.artifacts / "adapter-error.txt").write_text(
            f"{type(error).__name__}: {error}\n"
        )
        await close_attempt(attempt)
        write_public_record(attempt)
    except Exception as error:
        attempt.error = {"stage": "engine", "message": str(error)}
        attempt.grade = attempt.grade or empty_grade()
        (attempt.artifacts / "adapter-error.txt").write_text(
            f"{type(error).__name__}: {error}\n"
        )
        await close_attempt(attempt)
        write_public_record(attempt)
    return attempt


async def main(config: EngineConfig) -> None:
    from pydantic_evals import Case, Dataset
    from rich.console import Console

    attempt = prepare_attempt("pydantic-evals", config)
    dataset = Dataset(
        name="agentclinic-easy-phase1",
        cases=[Case(name="home-page", inputs=attempt)],
        evaluators=[SandboxOracle()],
    )
    report = await dataset.evaluate(execute, task_timeout=660)
    with (attempt.artifacts / "report.txt").open("w") as stream:
        report.print(
            console=Console(file=stream, width=120),
            include_input=False,
            include_output=False,
            include_reasons=True,
        )
    print(f"Artifacts: {attempt.artifacts}")


if __name__ == "__main__":
    asyncio.run(main(parse_engine_args()))
