# Raw evidence index and retention policy

- Status: implemented
- Date: 2026-12-25
- Issue: [satyrn-evals#73](https://github.com/satyrn-ai/satyrn-evals/issues/73)
- Related: [ADR 0008](../adr/0008-store-raw-evidence-outside-git-with-a-hash-index.md),
  [operator guide](../run-evals.md), and the Localpowers raw evidence policy.

## Purpose

Raw trial artifacts stay outside Git. An operator needs a common hash manifest
for a local raw evidence root and one retention rule that Localpowers and
Satyrn Evals share.

## Index command

`satyrn-evals evidence-index --root <dir> [--output <file>]` walks one local
root and writes one JSON Lines manifest. Each line is one regular file below
the root:

```json
{"path": "nested/file.txt", "sha256": "<64 lowercase hex digits>", "size": 12}
```

The manifest is sorted by relative POSIX path. Symbolic links and directories
are skipped. The command refuses an absent or non-directory root. It refuses an
output path inside the indexed root, so a new manifest cannot index itself. The
output parent directory is created when it is absent. Without `--output`, the
manifest lines go to stdout. With `--output`, the command prints a JSON summary
with the output path and file count.

## Retention policy

1. Keep raw run roots outside the repository in a local evidence location that
   the related research record names. Never commit raw traces, full prompts,
   session files, or large trial output.
2. Write a hash manifest for the raw root with `evidence-index`. Keep the
   manifest beside the raw evidence or record its path and SHA-256 in the
   research record. The manifest is local evidence, not a Git file.
3. Keep the raw root while its research record is open and can still need the
   evidence. When the record is published or superseded, keep the research
   record and its selected sanitized, hashed excerpts. Remove any raw root that
   no other record names.
4. The research record states the retention location, the manifest hash or
   path, and the decision date. Manual deletion is a deliberate operator step;
   the harness does not delete evidence automatically.
5. A record that needs an excerpt commits only the sanitized excerpt and its
   hash and source note. The raw source remains outside Git.

## Compatibility

The manifest line shape matches the existing Localpowers manifest at
`raw-evidence/ai-dev-workshop-evidence-jsonl-manifest.jsonl`: `path` is
relative to the indexed root, and `sha256` and `size` describe the file bytes.
The rule adds the common retention wording and command to both projects.
