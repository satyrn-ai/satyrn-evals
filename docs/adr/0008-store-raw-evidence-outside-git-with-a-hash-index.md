# 2026-12-25 - Store raw evidence outside Git with a hash index

## Decision

Use `satyrn-evals evidence-index` to write a local JSON Lines index of a raw
evidence root. Each line holds `path`, `size`, and `sha256` for one regular
file below the root. [ADR 0006](0006-store-raw-evidence-outside-git.md) owns
the rule that keeps raw evidence outside Git and owns the retention policy.
This ADR decides only the index format and its command. It does not replace or
change the retention policy in ADR 0006.

## Context & Rationale

Raw trial transcripts, full prompts, and large trial output stay outside Git
under ADR 0006. Operators on separate machines need a common record of the
files in a local raw root. A digest list lets an operator compare two roots
without copying the files. Localpowers already uses a JSON Lines file with
`path`, `size`, and `sha256` for this purpose. One shared command keeps the
same fields in both repositories.

The [raw evidence index design](../specs/2026-12-25-raw-evidence-index-design.md)
and [issue #73](https://github.com/satyrn-ai/satyrn-evals/issues/73) state the
command contract.
[Localpowers ADR 0003](https://github.com/satyrn-ai/localpowers/blob/main/docs/adr/0003-raw-evidence-outside-git.md)
links this ADR and that design.

### Options Considered

- Commit index files to Git: rejected because file names can expose private
  data and an index is useful only with its local raw root.
- Store indexes in a binary database: rejected because JSON Lines uses no new
  library and standard text tools can read it.
- Add timed deletion of raw roots: rejected because ADR 0006 owns retention
  and this command only reads files.

## Impact & Next Steps

- `evidence-index` opens files only for reading and never changes or removes
  raw evidence.
- The command skips symbolic links and special files. Pipes and sockets
  cannot block the reader.
- The command refuses an output file inside the indexed root, so an index
  cannot list itself.
- Hashes read files in chunks of 8 MiB to keep memory use low for large files.
- The [operator guide](../run-evals.md#raw-evidence-retention) documents the
  command, the format, and the retention rule.
- A later ADR can replace this index format and must link this record.
