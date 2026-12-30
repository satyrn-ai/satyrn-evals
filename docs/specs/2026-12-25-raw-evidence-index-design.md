# Raw evidence index design

- Status: implemented
- Date: 2026-12-25
- Issue: [satyrn-evals#73](https://github.com/satyrn-ai/satyrn-evals/issues/73)
- Related: [ADR 0017](../adr/0017-store-raw-evidence-outside-git.md),
  [ADR 0008](../adr/0008-store-raw-evidence-outside-git-with-a-hash-index.md),
  and [operator guide](../run-evals.md#raw-evidence-retention).

## Purpose

Raw trial evidence stays outside Git under ADR 0017. An operator needs one
read-only command to record the path, byte size, and SHA-256 digest of each
regular file in a raw evidence root. An
[evidence index](../glossary.md#evidence-index) is that local JSON Lines
record. It is not the case [manifest](../glossary.md#manifest) of the eval
suite.

## User-facing behavior

The command takes a required root and an optional output file:

```bash
uv run --frozen satyrn-evals evidence-index --root <dir> [--output <file>]
```

- `--root <dir>` names the root directory to index. The command resolves the
  path of the root before it applies the path rules. A symlink to a directory
  is a permitted root.
- `--output <file>` names the index file to write. When you omit `--output`,
  the command writes the JSON Lines lines to standard output. When you supply
  `--output`, the command writes the lines to that file and prints one JSON
  summary object to standard output.
- The summary object has two keys. `evidence_index` holds the resolved output
  path as a string. `files` holds the count of indexed regular files.
- The command exits 0 after it writes the index.

When `--output` names a file in a directory that is absent, the command
creates the absent parent directories. The command never writes an index file
inside the root.

The command exits 1 in these cases:

- `--root` does not exist or is not a directory after path resolution.
- The resolved `--output` path equals or sits inside the resolved root path.
  This rule rejects an existing file in the root, a symlink that points to a
  file in the root, and a path through a symlinked directory into the root.

On an error, the command writes nothing to standard output and does not
create or change an output file. It writes one line to standard error that
starts with `satyrn-evals:` and prints no traceback.

## Evidence index format

Each line of the index is one JSON object for one regular file:

```json
{"path": "nested/hello.txt", "sha256": "5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03", "size": 6}
```

The example digest is the SHA-256 of the six bytes `hello\n`.

- `path` is the path of the file relative to the resolved root. Separators
  are forward slashes (`/`).
- `size` is the measured size of the file in bytes.
- `sha256` is the lowercase hexadecimal SHA-256 digest of the file content.

The command sorts lines by `path` in ascending string order. The command
lists each regular file once. It skips directories, special files such as
named pipes and sockets, and all symbolic links. The symbolic link rule
applies to file links, directory links, broken links, and links to targets
outside the root.

The index walks subdirectories without following directory links. It tests
whether an entry is a symbolic link before it opens or measures the entry. It
opens only regular files, so pipes and sockets never block a read. It reads
file content in chunks of 8 MiB for the digest instead of loading a whole
file into memory.

## Retention boundary

This design changes no rule in
[ADR 0017](../adr/0017-store-raw-evidence-outside-git.md). Raw trial evidence
and large local evidence directories stay outside Git. Retention of raw
evidence on local machines is best-effort until a shared storage policy
exists. A research record holds the results and sanitized excerpts that
support its conclusion, and the record must not depend on raw evidence
staying available.

An index helps an operator compare two local copies of a root by path, size,
and digest. An index cannot restore a deleted file. Raw roots and local index
files stay outside Git.

Localpowers applies a stricter local rule to its own records in
[Localpowers ADR 0003](https://github.com/satyrn-ai/localpowers/blob/main/docs/adr/0003-raw-evidence-outside-git.md)
and its [evidence page](https://github.com/satyrn-ai/localpowers/blob/main/docs/evidence.md).
Localpowers keeps a raw root while the linked research record is open.
Localpowers permits removal of a raw root only after the record is published
or superseded and states the retention location and index path or digest, and
only when no other record names that root. This local rule is stricter than
the best-effort floor in ADR 0017 and does not conflict with it. Localpowers
links ADR 0008 and this spec from Localpowers ADR 0003.

## Compatibility

The `path`, `size`, and `sha256` fields match the existing local JSON Lines
index format in Localpowers. The command adds no dependency and no schema
change to case files or trial records.
