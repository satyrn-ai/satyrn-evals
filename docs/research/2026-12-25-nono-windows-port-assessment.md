# Nono on Windows: fork assessment

- Status: exploratory screen
- Date: 2026-12-25
- Host: Windows 11, standard user account, no elevation used

## Purpose

We want a sandbox for eval runs on this Windows host. Upstream nono has no
Windows backend. This note records what the community fork ships today, what we
ran, and what blocks its use here. It supports no product decision.

## Inputs

- Fork `andrevanzuydam/nono`, branch `main` at `14999e7`. Upstream is
  `nolabs-ai/nono` (org rename; `always-further/nono` redirects) at
  `d51bd46`, v0.84.0, 2026-12-21.
- Local clone: `D:\projects\satyrn\nono-win-ref`. Built with MSVC and Rust
  1.92; all binaries in `D:\t\debug`.
- The fork's Windows backend is `crates/nono/src/sandbox/windows.rs` (about
  3,600 lines). Upstream has no `windows.rs`.
- Upstream `nono-py` 0.16.0 ships no Windows wheel (PyPI assets are macOS and
  Linux only), so the Python SDK path is not available here either.

## What the fork claims

- A Windows preview backend: AppContainer plus a WFP network broker, Low-IL
  token paths, and an audit CLI (`nono windows doctor`, `audit-session`,
  `verify-chain`).
- Alpha status. The README states plainly that it is not audited for production
  use and may break.

## What we ran

1. `cargo build -p nono-cli` — succeeds on MSVC. One warning: `nono-shell-broker`
   has no lib target.
2. `nono windows doctor` — runs. Verdict `preview-advisory`, with four
   `requires-enforcement` reasons (see below).
3. `cargo test -p nono` — 802 pass, 1 fail:
   `supervisor::aipc_sdk::tests::windows_loopback_tests::helper_stamps_session_token_from_env`
   asserts a session token of `testtoken12345678` and gets
   `testtoken12345678abc` (`crates/nono/src/supervisor/aipc_sdk.rs:829`). The
   failure is in the fork's own Windows test.
4. `cargo test -p nono-cli --bins` — build exceeded a 10-minute budget; no
   result recorded.
5. `nono run --dry-run ...` — succeeds and prints the capability table. Dry
   runs work.
6. Live confined runs (`python` with `-a`/`-r` grants, then with cwd inside the
   documented Low-IL prefixes `%LOCALAPPDATA%\Temp\Low`, then with the fork's
   `claude-code-tools-windows-runner` profile) — each stopped after
   "Applying sandbox..." and its label-guard warnings. None finished within
   3–10 minutes. Each hung run left no file, and the repository stayed clean.
7. `nono health` — verdict `broken`: the WFP service is not installed, HKLM
   policy is absent, and the POC root certificate is not in the machine store.

## Findings

- Dry-run validation works on Windows. Live confined launch does not run to
  completion on this host. We recorded three hangs with different grant shapes.
  We did not find the cause.
- The fork gates live runs on a directory allowlist. A run fails closed when
  user file rules do not cover the execution directory
  (`windows.rs:168`, `windows.rs:2308`). Our eval layout, where the run root is
  under the repository and the interpreter lives in `C:\Program Files\Python314`,
  needs explicit `-a`/`-r` coverage plus `--allow-cwd`. That gate is correct
  behaviour; it is not a bug.
- The fork's own doctor reports advisory-only enforcement today for: no WFP
  filter installed, no HKLM policy deployed, the machine certificate store not
  provisioned for TLS interception, and no supervised agent launch path.
- Network blocking needs `network.block` in a profile plus the WFP service or
  broker. A plain `-a`/`-r` run leaves outbound traffic allowed. This does not
  meet the eval rule that a confined run has no network.
- The label guards report pre-existing mandatory-label ACEs on our project
  paths and skip applying their own labels. Enforcement may then have no
  observable effect, which the fork states in its warning text.

## Security issues and how to fix them

Ordered by what we would do first. Each line names the evidence above.

1. Do not treat this fork as a security control today. Its README says "not yet
   audited", and `nono health` returns `broken`. No eval claim may rest on it
   until items 2–5 close.
2. Fix the live-launch hang before anything else. Without a confined run that
   finishes, no other fix is testable. Reproduce with `--dry-run` first, then a
   minimal `-a <dir> --allow-cwd -- cmd.exe /c echo hi` in a fresh directory,
   with `NONO_LOG=debug`. Report the result upstream against v0.84.0, which is
   22 versions ahead of this fork; the hang may already be fixed there.
3. Rebase the fork onto upstream v0.84.0. The fork base predates many releases,
   including `fix(proxy): deny-by-default when network.block is set` (bd4c469).
   Our pin must then move to a dated commit with its own review.
4. Fix or disable the failing Windows unit test. A red suite in the sandbox
   crate blocks any claim of correctness for the Windows path.
5. Install the machine-side pieces the doctor names: the WFP service, HKLM
   policy, and the POC root certificate. Each needs an elevated install and a
   decision about who owns them on this host. Until then, network blocking is
   not enforced, so runs must be treated as unconfined for network claims.
6. Treat advisory-only states as blocking. The doctor's `preview-advisory`
   verdict must become an enforced verdict before the harness accepts a run as
   sandboxed. Our host profiles should record the doctor output with each run.
7. Keep the allowlist discipline in the harness: pass explicit coverage for the
   run root, the workspace copy, and the interpreter directory; keep the run
   root inside a directory the profile owns; never rely on inherited grants.
8. Do not build our own Windows sandbox backend. The fork is a research
   reference, not a base to extend. If it cannot reach an enforced verdict,
   record that in BACKLOG.md with its reopen condition and keep eval runs on the
   Linux/macOS hosts that already qualify.
9. Judge a Windows path by what it enforces, not by its name. A Job Object limits
   memory and process handles and enforces no file or network rule; the fork's own
   test calls it advisory. Any such runner must carry that label in its contract,
   and a labelled non-enforcing runner is not a sandbox.

## Run count

One build, one doctor run, one core test suite, one CLI test attempt (no
result), five dry-run invocations, three live confined attempts (all hung), one
health report. No retries replaced a failed result.

## Limits of this screen

- One host, no elevation, no WFP service installed, one fork revision. We did
  not test the AppContainer broker arm with a real console, which the fork's
  own cookbook says `CreateProcessAsUserW` needs (GLE=87 otherwise). That is a
  likely cause of our hangs and we did not confirm it.
- This note records observations only. It does not measure confinement strength
  and supports no comparative claim against Fence or any other sandbox.
