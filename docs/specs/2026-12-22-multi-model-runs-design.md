# Multiple model profiles for one case

- Status: approved
- Issue: [#47](https://github.com/satyrn-ai/satyrn-evals/issues/47)
- Date: 2026-12-22
- Superseded in part: [Explicit model profile generation](2026-12-24-explicit-model-profile-design.md)

The [explicit model profile design](2026-12-24-explicit-model-profile-design.md)
removes the default Qwen model pin from `SOURCE.json` and from the
`model-profile` command. Where this document names a default Qwen pin, a
partial override, or a required `--model-sha256` value, the explicit model
profile design states the current contract.

## Intent

An evaluator must operate one unchanged case with more than one model. The
operator must select the model independently of the host toolchain. Each
trial must retain the selected model configuration as evidence.

The current case contract prevents this separation. `metadata.model` in
`case.yaml` selects the model, and `SOURCE.json` owns one global model pin. A
model change changes the approved case hash.

## Current behavior

The current contracts have these owners:

1. `case.yaml` owns `metadata.model`. The attempt uses this value to configure
   Pi, the sandbox compares it with the global Pi model id, and the public
   record copies it.
2. `SOURCE.json` owns the model id, weights digest, context window, output
   limit, seed, temperature, and top-p value. The inference provider reads
   these values as global settings.
3. The schema version 2 host profile owns the model path and weights digest.
   Its loader also compares these values with the global model pin.
4. The `host-profile` command takes the model weights path and writes one
   combined host and model profile.
5. `qualify` uses only the host profile because the fixture proof does not use
   a model. `run` uses the same host profile for the agent and inference
   server.

A `model_id` field alone cannot solve this problem. The runtime must also
select the weights, context window, output limit, and sampling values.

## Goals

1. Keep one case id and one case hash across model selections.
2. Separate the host toolchain from the model configuration.
3. Add a command that generates a model profile from explicit values and local
   weights.
4. Keep deterministic sampling and pinned weights for every model selection.
5. Record the selected model and retain its profile with each trial.
6. Preserve the model-free `qualify` command.
7. Keep historical cases and public records unchanged.

## Non-goals

1. This cycle does not download model weights or add a model catalog.
2. This cycle does not add a remote inference provider.
3. This cycle does not compare model quality or operate a real second model.
4. This cycle does not change the pinned Pi, Nono, or llama.cpp revisions.
5. This cycle does not change the fixture-proof contract or the fourteen
   AgentClinic checks.
6. This cycle does not migrate historical public records to a new schema.

## Anti-goals

The change fails if it permits an unpinned model, silently mixes values from
two model pins, or requires a case edit for a model change. It also fails if a
public record cannot identify the selected model configuration.

## Terms

A host profile describes the host toolchain, the sandbox provider, and the
inference executable. It contains no model weights or model selection.

A model profile describes one model id, its local weights, their expected
digest, and its inference and sampling settings. A model profile is a run
input, not part of a case.

A model pin is the immutable set of values in a model profile. The model
profile loader must make sure that the local weights match the pinned digest.

The AgentClinic hardware declaration changes from `local-qwen` to `local-gpu`.
This declaration names a hardware class, not a model.

## Approaches

### Approach A: Put the model in the host profile

A schema version 3 host profile would contain the complete model pin. The
existing `run --host-profile` argument would select both the host and model.
An optional model-pin input would let the `host-profile` command generate
profiles for other models.

This approach has the smallest command-line change. It repeats the same host
toolchain settings in every model profile. It also keeps two concerns in one
public document.

### Approach B: Separate host and model profiles

The host profile contains only host and toolchain values. A new model profile
contains the complete model pin. The `run` command takes both profiles.

This approach adds one public schema and one required command-line argument.
It lets an evaluator reuse one host profile with every model on that host. It
also lets the model-free `qualify` command operate without model weights.

### Decision

The author selected approach B for flexibility. The author also required a
`model-profile` generation command with the same safety properties as the
`host-profile` command.

## Public contracts

### Model profile schema version 1

A model profile has this shape:

```json
{
  "schema_version": 1,
  "model": {
    "id": "qwen3.8-27b",
    "path": "/absolute/path/to/qwen.gguf",
    "sha256": "<64-lowercase-hex-digits>",
    "context_window": 32768,
    "max_output_tokens": 4096,
    "seed": 1,
    "temperature": 0,
    "top_p": 1
  }
}
```

The rules are:

1. The profile rejects unknown fields and missing fields.
2. The model id is non-empty and contains no whitespace or control character.
   The inference server uses this id as its alias. Pi adds the
   `satyrn-local/` provider prefix.
3. The weights path is absolute and names a regular file.
4. The digest contains 64 lowercase hexadecimal digits.
5. The context window and output limit are positive integers. The seed is a
   non-negative integer. The temperature is finite and non-negative. The top-p
   value is greater than 0 and less than or equal to 1.
6. The loader computes the weights digest and compares it with the pinned
   digest before inference or an agent starts.
7. The loader owns the model profile path, the parsed model pin, and the
   SHA-256 digest of the profile bytes.

### Host profile schema version 3

The schema version 3 host profile keeps the provider, inference executable,
inference package revision, and toolchain paths from schema version 2. It
removes `model_id`, `model_path`, and `model_sha256`.

The host profile loader no longer reads the global model pin. It rejects a
schema version 2 profile with a message that tells the operator to generate a
schema version 3 host profile and a schema version 1 model profile.

### Case schema

`metadata` retains only `tags` and `source`. It no longer accepts `model`.
The AgentClinic case uses `sandbox.hardware: local-gpu`.

The case content hash changes once when these fields change. The pull request
records the new manifest hash and the author approval. A later model-profile
selection does not change the case files or this hash.

## Commands

### Generate a host profile

```bash
satyrn-evals host-profile --output /absolute/path/to/host.json
```

The command reads the same devenv fragment as the current command. It no
longer takes `--model-path`. It validates the toolchain and writes a schema
version 3 host profile. It does not read model weights.

### Generate a model profile

The [explicit model profile design](2026-12-24-explicit-model-profile-design.md)
supersedes the default Qwen model profile. The command requires `--model-id`,
`--model-path`, `--context-window`, and `--output`. The package supplies no
default model id, weights digest, or context window.

```bash
satyrn-evals model-profile \
  --model-id qwen3.8-27b \
  --model-path /absolute/path/to/qwen.gguf \
  --context-window 32768 \
  --output /absolute/path/to/qwen.json
```

`qwen3.8-27b` is an example model, not a default. The command measures the
weights digest. `--model-sha256` is an optional expected digest. A mismatch
writes no output. The four generic sampling defaults are 4096 output tokens,
seed 1, temperature 0, and top-p 1. The operator can override each one.

The command writes the profile atomically and preserves the mode of an existing
output file. It rejects an output path that aliases the weights, `SOURCE.json`,
or another input. It does not start inference or use a GPU.

### Qualify a case

```bash
satyrn-evals qualify \
  --case agentclinic-01-home-page \
  --host-profile /absolute/path/to/host.json
```

The command remains model-free. It needs no model profile and no weights.

### Operate trials

```bash
satyrn-evals run \
  --case agentclinic-01-home-page \
  --provider nono \
  --host-profile /absolute/path/to/host.json \
  --model-profile /absolute/path/to/qwen.json \
  --runs 6
```

`--model-profile` is required. Another invocation can name a different model
profile with the same case and host profile.

## Runtime design

The profile loaders are the external seam. The command line loads both
profiles and passes typed values to the engine. The engine, attempt, sandbox,
and provider do not read a model selection from the case or from global
settings.

The attempt owns the selected model profile. For Pi, the agent factory uses
`satyrn-local/<model-id>`. The substitute agent keeps its own agent metadata,
but the public record still names the selected model as the trial target.

The sandbox preflight keeps the host toolchain and inference-revision checks.
The model-profile loader owns the model id and weights checks. The provider
uses the selected model pin for server arguments, chat payloads, context
budgets, and sampling.

The runtime removes the preflight comparison between a case model and a global
Pi model. The selected model profile becomes the only model authority for the
trial.

## Public record schema version 5

A new trial uses public record schema version 5. The record keeps the selected
provider-prefixed model id in `model` and adds:

1. `model_sha256`, the expected and measured weights digest.
2. `sandbox.model_profile_sha256`, the SHA-256 digest of the selected model
   profile bytes.
3. `artifacts.model_profile`, the relative path `model-profile.json`.

The attempt copies the selected model profile verbatim to
`model-profile.json` in the trial artifacts. This file retains the context
window, output limit, and sampling values with the record. The existing agent
and inference profile evidence remains unchanged.

The current `record.schema.json` describes version 5. A new archived
`record.v4.schema.json` describes the historical version 4 records. Historical
records keep their original bytes and point to the archived schema in their
verification notes. New records must have a non-empty model profile digest and
weights digest.

## Migration

An operator must generate a schema version 3 host profile and a schema version
1 model profile before a new `run`. The `model-profile` command requires the
model id, weights path, and context window. The operator does not edit the
case.

The command line gives a migration error for a schema version 2 host profile.
It does not infer a model profile from an old host profile because that would
keep the two concerns coupled and would hide the selected model input.

Historical version 4 records remain valid against the archived version 4
schema. No migration rewrites them.

## Module boundaries

The model-profile module owns parsing, generation, digest checks, and atomic
writes for model profiles. The host-profile module retains the same
responsibilities for host profiles. Shared atomic-write and path-safety helpers
have one owner when both modules need them.

The selected `ModelProfile` value crosses the engine and sandbox interfaces.
The provider receives this typed value rather than reading `SOURCE.json`.
`SOURCE.json` keeps its tool revision pins and holds no model block.

The case loader removes the model field without gaining model-selection
logic. The record writer receives the selected model evidence from the
attempt rather than reading the case.

## Tests and direct evidence

Automated tests must prove:

1. Explicit model-profile generation, including a required model id and
   context window, measured digest, optional expected-digest mismatch,
   non-absolute path, output alias, and atomic-write cases.
2. Schema version 1 model-profile and schema version 3 host-profile parsing,
   unknown fields, missing fields, and migration errors.
3. Two model profiles with different ids, weights, and settings produce two
   attempts for one loaded case without a case hash change.
4. Pi commands, inference server arguments, chat payloads, and context budgets
   use the selected model profile rather than a packaged model value.
5. A substitute-agent trial records the selected model target. Two selections
   produce different model evidence and identical case hashes without real
   inference.
6. Each new record validates against schema version 5 and retains an exact
   copy of the selected model profile.
7. Historical version 4 records validate against the archived schema.
8. `qualify` works without model weights, and `run` requires
   `--model-profile`.
9. The AgentClinic fixture proof still passes all fourteen known-good checks
   and fails only the named language check on the known-broken copy.

Direct evidence includes the full CPU suite, collection count, prek,
basedpyright, both lock checks, the strict site build, and the real
model-free AgentClinic fixture proof with generated host and model profiles.
No GPU or real model inference is necessary for this cycle.

## Documentation

Update the operator guide, host-profile example, case-format design, harness
design, record schema references, and historical verification links. Add model
profile and host profile definitions to the glossary. Show one case with two
model profiles in the operator guide.

## Residual risk

The tests prove selection and record behavior without a second real model.
They do not prove model quality, second-model server compatibility, or a real
multi-model research comparison. A later eval cycle must preregister and
operate that comparison if it needs a comparative claim.
