# AgentClinic three-engine spike

This directory runs the mellum-worker AgentClinic Easy phase 1 task with Pi
through three engine adapters. It is an exploratory screen. It does not select
an eval framework.

Read the [full walkthrough](../../docs/research/2026-12-10-agentclinic-three-engine-walkthrough.md)
and the [comparison protocol](../../docs/research/2026-12-10-objective-eval-framework-comparison.md).

## Fixed inputs

| Input | Value |
| --- | --- |
| Upstream source | `andrevanzuydam/mellum-worker` |
| Upstream revision | `f6e5f48a706b8e98e74d82e526c1934f022e169a` |
| Suite | `learn/code/suites/easy` |
| Agent | Pi 1.6.1 |
| Model | `openrouter/qwen/qwen3.8-27b` |
| Reasoning | Off |
| Pydantic Evals | 2.80.0 |
| Harbor | 0.28.0 |
| Samples per engine | 1 |

`SOURCE.json` records the source. `SUITE-LICENSE` contains the MIT license.
`task.json` defines the shared task inputs.

## Bootstrap

Install Docker and uv. Set `OPENROUTER_API_KEY` in the shell environment.
Then run:

```bash
cd spikes/2026-12-10-agentclinic-three-engine
docker build -t satyrn-agentclinic-spike:latest .
uv run --no-project --with jsonschema==4.25.1 \
  python -m unittest discover -s tests -v
python3 -m agentclinic.qualify
```

The qualification command runs all four hidden checks against the known-good
and known-broken fixtures. The known-good fixture passes all four. The
known-broken fixture fails only
`test_home_html_element_declares_english_language`.

## Run the engines

Custom Python orchestration:

```bash
python3 -m agentclinic.custom_engine
```

Pydantic Evals:

```bash
uv run --no-project --with pydantic-evals==2.80.0 \
  python -m agentclinic.pydantic_engine
```

Harbor:

```bash
uv run --no-project --with harbor==0.28.0 harbor run \
  --path harbor/agentclinic \
  --agent pi \
  --model openrouter/qwen/qwen3.8-27b \
  --agent-kwarg version=1.6.1 \
  --agent-kwarg skip_install=true \
  --agent-kwarg reasoning_effort=off \
  --job-name agentclinic-harbor \
  --jobs-dir runs/harbor-jobs \
  --n-samples 1 \
  --n-concurrent 1
```

After the Harbor run, replace `<trial-dir>` and convert the native result:

```bash
python3 -m agentclinic.harbor_record \
  "runs/harbor-jobs/agentclinic-harbor/<trial-dir>" \
  harbor-agentclinic
```

## Directory map

- `agentclinic/task.py`: instruction, expected IDs, and workspace fixtures.
- `agentclinic/grading.py`: hidden checks and layout reports.
- `agentclinic/attempt.py`: shared Pi execution and public trial records.
- `agentclinic/custom_engine.py`: custom orchestration.
- `agentclinic/pydantic_engine.py`: Pydantic `Case` and evaluator adapter.
- `agentclinic/harbor_record.py`: native Harbor result conversion.
- `agentclinic/harbor_task.py`: Harbor input generator and canonical parity source.
- `agentclinic/verifier_common.py`: pure grading rules shared by all engines.
- `agentclinic/public-record.schema.json`: complete public record schema.
- `harbor/agentclinic/`: generated Harbor inputs and hidden verifier.
- `evidence/`: sanitized records and raw-artifact hashes.
- `runs/`: ignored local raw artifacts.
- `workspaces/`: ignored local agent workspaces.

The public records use the same top-level schema. Native Pydantic reports and
Harbor job records stay outside that schema.

## Limits

This spike uses one sample per engine. It does not measure variance or compare
agent performance. It does not use Fence or host-native execution. The Harbor
security profile and grader network isolation differ from the custom and
Pydantic adapters. The protocol needs a separate sandbox-alignment gate before
scored runs.
