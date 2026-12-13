# Three engine design comparison

- Status: descriptive record
- Date: 2026-12-13

## Purpose

This page compares how the custom runner, Pydantic Evals, and Harbor run one
trial. It shows the boundaries where the three designs differ. Every fault
recorded in the spike came from one of these boundaries.

It does not compare scores, speed, or agent quality. It does not select a
provider.

## The five boundaries

| Boundary | Custom | Pydantic Evals | Harbor |
| --- | --- | --- | --- |
| Who owns the trial | shared attempt code | shared attempt code | Harbor |
| Sandboxes per trial | one | one | two, one per phase |
| Workspace for the grader | a copy inside the verifier root | a copy inside the verifier root | a workspace beside the tests root |
| How the workspace reaches the grader | the engine copies it | the engine copies it | Harbor uploads it after the snapshot call |
| Who writes the public trial record | shared attempt code | shared attempt code | a conversion from Harbor `result.json` |

## Structure

The custom runner and Pydantic Evals use one directory tree. Harbor uses two
sandboxes and one artifact round trip.

```text
Custom runner, Pydantic Evals                  Harbor
  runs/<run>/                                    runs/<job>/<trial>/
  +-- workspace/          agent writes here      +-- env/
  +-- artifacts/                                 ¦     +-- workspace/     agent writes here
  ¦     +-- verifier/                            +-- artifacts/
  ¦     ¦     +-- grader_tests/                  ¦     +-- app/          declared output
  ¦     ¦     +-- verifier-workspace/  <--- copy  +-- tests/            grader_tests
  ¦     +-- checks.json                          +-- verifier-workspace/
  +-- result.json  public record                 +-- verifier/checks.json
                                                 +-- result.json   Harbor native
                                                 +-- <provider>-metadata/
```

The arrow shows the difference that caused a fault. In the two engines the
workspace copy sits inside the verifier root, so one read grant covers the code
under test. In Harbor the workspace sits beside the tests root, so the verifier
profile must grant it.

## Lifecycle

The order matters more than the boxes. Harbor adds one step and one order
dependency.

Custom runner, in `agentclinic/custom_engine.py`:

1. Prepare the attempt and the workspace.
2. Start inference.
3. Run the agent in the agent sandbox.
4. Grade in the verifier sandbox.
5. Close the sandbox.
6. Write the public trial record.

Pydantic Evals, in `agentclinic/pydantic_engine.py`:

1. Build a dataset with one case.
2. Run the same attempt code through `dataset.evaluate`.
3. The evaluator reads the graded attempt and returns a boolean.
4. Close the sandbox.
5. Write the public trial record and a report.

The Pydantic step wraps the same attempt code. It does not replace the sandbox
sequence. That is why its behaviour matches the custom runner on every cell.

Harbor, in `satyrn_sandbox/harbor_agent.py` and
`agentclinic/harbor_verifier.py`:

1. Harbor starts the agent environment and its sandbox.
2. The agent runs. Harbor then downloads declared outputs.
3. Harbor starts the verifier environment and its second sandbox.
4. Harbor uploads declared outputs into the verifier workspace.
5. The verifier takes the snapshot, then runs the grader.
6. The record comes from a conversion of Harbor `result.json`.

Step 4 and step 5 must be in that order. An earlier version took the snapshot
before the upload, and the grader read an empty tree.

## The snapshot rule

```text
agent phase                    transfer                 verifier phase
-----------                    --------                 --------------
workspace  ----------------->  declared outputs  ---->  verifier workspace
                                                          |
                                                          | snapshot
                                                          v
                                                    frozen tree
                                                          |
                                                          v
                                                     hidden tests
```

A snapshot freezes the tree for grading. Take it after Harbor fills the
workspace. Take it before the grader reads anything. Both conditions are
necessary, and only one of them was true in the first version.

## How the record carries two claims

```text
            +------------------+     +------------------+
            | sandbox and      |     | graded checks    |
            | engine completed |     | result           |
            +--------+---------+     +--------+---------+
                     |                        |
                     v                        v
             mechanical_status           check_status
              valid | invalid          passed | failed | incomplete
                     |                        |
                     +-----------+------------+
                                 |
                                 v
                              status
```

Report the two fields apart. One field made a failed check read as a failed
provider, and a reader cannot recover the difference afterwards.

## What this page does not draw

- Module import graphs. They restate the file layout.
- Sequence diagrams of SDK internals. They go stale quickly.
- Any diagram that cannot show a fault we measured.

The value of a diagram here is the boundary where a fault appeared, not
complete coverage.
