"""Run AgentClinic through custom asynchronous Python orchestration."""

import asyncio
import json

from agentclinic.config import EngineConfig, parse_engine_args
from agentclinic.attempt import (
    close_attempt,
    empty_grade,
    grade_attempt_async,
    prepare_attempt,
    run_agent_async,
    write_public_record,
)
from agentclinic.sandbox import AttemptStageError


async def run(config: EngineConfig) -> None:
    attempt = prepare_attempt("custom", config)
    try:
        await run_agent_async(attempt)
        await grade_attempt_async(attempt)
    except asyncio.CancelledError:
        attempt.agent_exit_code = 124
        attempt.error = {"stage": "stopped", "message": "External cancellation"}
        attempt.grade = attempt.grade or empty_grade()
        await close_attempt(attempt)
        print(json.dumps(write_public_record(attempt), indent=2))
        raise
    except AttemptStageError as error:
        attempt.error = {"stage": error.stage, "message": str(error)}
        attempt.grade = attempt.grade or empty_grade()
        (attempt.artifacts / "adapter-error.txt").write_text(
            f"{type(error).__name__}: {error}\n"
        )
    except Exception as error:
        attempt.error = {"stage": "engine", "message": str(error)}
        attempt.grade = attempt.grade or empty_grade()
        (attempt.artifacts / "adapter-error.txt").write_text(
            f"{type(error).__name__}: {error}\n"
        )
    await close_attempt(attempt)
    print(json.dumps(write_public_record(attempt), indent=2))


def main() -> None:
    asyncio.run(run(parse_engine_args()))


if __name__ == "__main__":
    main()
