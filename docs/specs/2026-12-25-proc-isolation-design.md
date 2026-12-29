# Same-UID proc isolation

- Status: proposed design
- Date: 2026-12-25
- Issue: [satyrn-evals#33](https://github.com/satyrn-ai/satyrn-evals/issues/33)
- Related: [eval harness design](2026-12-13-eval-harness-design.md),
  [verifier isolation](2026-12-25-verifier-isolation-design.md), and
  [operator guide](../run-evals.md).

## Purpose

The Nono base profile grants read access to the whole `/proc` directory. A
sandboxed process with the same user id can read another process environment
through `/proc/<pid>/environ`. The constructed child environment excludes
ambient credentials, but the `/proc` grant still exposes the harness
environment.

## Decision

Replace the broad `/proc` read grant with the Linux runtime entries that Nono
itself uses in its `system_read_linux` policy:

- `/proc/self`
- `/proc/cpuinfo`
- `/proc/filesystems`
- `/proc/loadavg`
- `/proc/meminfo`
- `/proc/stat`
- `/proc/version`

The profile grants each entry only when the path exists. The Linux hardware
grant uses `/proc/driver` read and write, not the whole `/proc` directory. The
base profile no longer grants the `/proc` directory. On 2026-12-29, the CUDA
pilot showed that the CUDA driver also needs write access to `/proc/self` and
read access to `/proc/devices` and `/proc/sys/vm/mmap_min_addr`. The launcher
now builds and applies the declaration in the process that execs the command,
so the `/proc/self` grant names that command.

The cycle adds two regressions. A unit test proves that the agent profile lists
only the named runtime proc entries. A real Nono behavior row reads
`/proc/<harness-pid>/environ` from the agent sandbox and expects a nonzero exit
and no secret in its output. The real row runs only on Linux with
`SATYRN_REAL_NONO=1` and a host profile. A skip is not a pass.

If the narrowed grants fail to preserve the runtime or process operations on a
Linux host, this decision is replaced by a separate-user-id design.
