# Explicit model profile generation

- Status: approved
- Issue: [#47](https://github.com/satyrn-ai/satyrn-evals/issues/47)
- Date: 2026-12-24
- Related design: [Multiple model profiles for one case](2026-12-22-multi-model-runs-design.md)

## Intent

An operator must supply every model-specific choice. The package must not
prefer Qwen or any other model through a default model pin. The operator must
be able to understand the `model-profile` command without first understanding
a second configuration source.

The first multi-model design removed the runtime model authority from
`SOURCE.json`. It kept a model block there as the default for profile
generation. That default still makes the command harder to explain and gives
one model a special status that the feature does not need.

## Goals

1. Remove the default model block and every default-model fallback.
2. Require the model id, weights path, and context window during generation.
3. Measure the weights digest from the supplied file.
4. Let the operator supply an expected digest as an optional safety check.
5. Keep generic sampling defaults explicit in the command documentation.
6. Keep model profile schema 1 and public record schema 5 unchanged.
7. Remove the internal `ModelPin` name and its `pin` fields.

## Non-goals

- Do not change how existing model profiles load or run.
- Do not change case ids, case hashes, sandbox grants, or public records.
- Do not add a model registry, remote download, or model discovery.
- Do not add a second real-model inference run.

## Approaches

### A. Explicit inputs and a measured digest — selected

Require the model id, weights path, and context window. Compute the digest
from the weights file. Keep `--model-sha256` as an optional expected value.
Use documented generic defaults for the remaining sampling settings.

This approach needs few command arguments. It also records the digest of the
bytes that are actually present.

### B. Fully explicit inputs

Require every model and sampling field, including the expected digest. This
approach removes every default, but it makes the command long and duplicates
digest work that the tool can perform reliably.

## Public contract

The command has this required form:

```bash
satyrn-evals model-profile \
  --model-id qwen3.8-27b \
  --model-path /models/Qwen3.8-27B-Q4_K_M.gguf \
  --context-window 32768 \
  --output model-profile.json
```

The command computes the weights digest. When the operator also supplies
`--model-sha256`, generation stops before it writes an output if the measured
digest differs. The error names the expected and measured digests.

The generic sampling defaults are:

| Setting | Default |
| --- | --- |
| Maximum output tokens | 4096 |
| Seed | 1 |
| Temperature | 0 |
| Top-p | 1 |

The operator can override each default with its existing command option. These
are generic generation defaults, not settings inherited from a model pin.

The generated schema 1 model profile still contains every model field. A run
still reads only the selected model profile. Existing profile files keep their
meaning and need no migration.

## Internal ownership

- Remove `SOURCE.json.model` and `model_pin()`.
- Make the model settings argument mandatory in the profile writer. No writer
  or loader may replace missing settings with package values.
- Replace `ModelPin` with `ModelSettings` and `ModelProfile.pin` with
  `ModelProfile.settings`. Move the settings type to the model-profile module.
- Keep tool revision pins in `SOURCE.json` and `pinned.py`.
- Keep per-attempt weights checks and exact profile-byte retention unchanged.

## Documentation

Use one named model as an example, not as a default. Explain that the command
measures the digest and can check an expected value. List the generic sampling
defaults beside the command. Remove the default-pin explanation from the
operator guide, current specifications, examples, and troubleshooting text.
Keep historical research records unchanged.

## Verification

- Prove that generation requires the model id, weights path, and context
  window.
- Prove that the generated profile contains the measured digest and generic
  defaults.
- Prove that an optional expected-digest mismatch writes no output.
- Prove that custom sampling overrides still reach the profile and runtime.
- Prove that the package has no default-model fallback or `ModelPin` symbol.
- Load and run an existing schema 1 profile to prove compatibility.
- Regenerate the local model profile with the explicit command and rerun the
  real model-free AgentClinic proof without GPU or inference.
- Run the complete local gate and the strict documentation build.
