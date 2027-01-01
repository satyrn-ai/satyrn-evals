# Contributing

Read the [development process](https://satyrn-ai.github.io/satyrn-evals/sdd/) and all
[architecture decision records](https://satyrn-ai.github.io/satyrn-evals/adr/) before you start work.
Coding agents must also read the [agent instructions](https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md).

## Why devenv

Satyrn Evals needs several pinned tools, including Python 3.14, uv, prek, Ruff,
ty, and Zensical. A manual install for these tools is complex and can differ
between machines. [devenv](https://devenv.sh/) declares the whole development
environment in versioned files, so every contributor gets the same reproducible
setup.

## Human setup

Install [Nix](https://nixos.org/download/) and
[devenv](https://devenv.sh/getting-started/). The devenv getting started guide
gives the install steps for both tools. Windows users must use WSL2 and run the
development commands in the WSL2 environment.

### Project binary cache

The `devenv.nix` file sets `cachix.pull = [ "satyrn-evals" ];`. Devenv
supplies the cache URL and public key from `cachix.pull` at runtime. With the
default multi-user Nix configuration, the Nix daemon ignores the cache URL and
public key that a user without the required privileges passes.

Ask an administrator to add these lines to `/etc/nix/nix.conf`:

```text
extra-substituters = https://satyrn-evals.cachix.org
extra-trusted-public-keys = satyrn-evals.cachix.org-1:tc2chIjDTYEItkmdEfTC6uEpj5sZ7K2aVH11qRtcQ4s=
```

After you change `/etc/nix/nix.conf`, restart the Nix daemon. On a Linux
system that uses systemd, run:

```bash
sudo systemctl restart nix-daemon
```

If your system does not use systemd, use the restart procedure for your
platform.

Do not add your user to `trusted-users`. Users in `trusted-users` have privileges
comparable to root access. See the
[Nix manual](https://nix.dev/manual/nix/stable/command-ref/conf-file.html#conf-trusted-users).

### Install the remaining tools

Install [Git](https://git-scm.com/downloads/) and the
[GitHub CLI](https://cli.github.com/). Run `gh auth login` to authenticate. The
PR review loop uses the GitHub CLI.

Enter the devenv shell, synchronize the locked dependencies, and install the
Git hooks:

```bash
devenv shell
uv sync --frozen
uv run --frozen prek install
```

Read [the development environment rules](https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#development-environment)
for the pinned interpreter and lock files. Read
[the quality gate](https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#quality-gate)
for the gate commands. Read
[the documentation site rules](https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#documentation-site)
for the site build commands.

## Coding-agent setup

Install [Pi](https://github.com/earendil-works/pi) with the installer:

```bash
curl -fsSL https://pi.dev/install.sh | sh
```

Read the [Pi quickstart](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/quickstart.md)
for the Windows installer, the npm installation, and the Nix installation. The
npm installation of Pi needs Node.js 22.19 or newer. The `npx skills` commands
need Node.js and npm.

In Pi, run `/login` to select a model provider. Use only models permitted by the
[open-weight model policy](https://satyrn-ai.github.io/satyrn-evals/adr/0009-frontier-model-consultation/).

Install Superpowers and `pi-subagents`:

```bash
pi install git:github.com/obra/superpowers
pi install npm:pi-subagents
```

Superpowers supplies the brainstorm, spec, plan, and implement workflow.
`pi-subagents` supplies the Pi `subagent` tool. The PR review loop needs the
`subagent` tool.

Install the upstream skills in your user skill directory:

```bash
npx skills add AminBlg/SimpleEnglish --global --agent pi --skill simple-english --yes
npx skills add rochecompaan/patchmill --global --agent pi --skill pr-review-loop --yes
```

`simple-english` supplies the documentation language skill. `pr-review-loop`
supplies fresh review before human review and after changes to a reviewed pull
request. The skill is published in the
[Patchmill repository](https://github.com/rochecompaan/patchmill/tree/main/skills/pr-review-loop).
Patchmill is not required.

Pi discovers the skills in `~/.agents/skills/`. Do not add the skills to this
repository.

The project-local
[Testing Value Gate](https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md)
needs no install. Pi loads project skills after you accept the project trust
prompt when Pi starts in the repository.

## Contributor workflow

Follow the [feature-cycle workflow](https://satyrn-ai.github.io/satyrn-evals/sdd/#feature-cycle-workflow)
for brainstorming, specs and plans, implementation, checks, and the PR review
loop. Use one GitHub issue and one branch or Git worktree for each cycle. Link
the pull request to the issue with `Closes #N`.

If you change the Python dependencies in `pyproject.toml`, run
`devenv shell -- uv lock`.

### Grader authoring

A hidden test module must not import a workspace module at module scope. Import
a workspace module inside the test, or inside a helper that the test calls. A
later-phase case starts without the module that the phase adds. A module-scope
import makes pytest exit with collection code 2, which reports a case fault. A
lazy import makes the check fail with code 1, which reports the missing
requirement. The
[case format design](https://github.com/satyrn-ai/satyrn-evals/blob/main/docs/specs/2026-12-13-eval-case-format-design.md#hidden-grader-imports)
states the rule.

## Policies

### AI-assisted contributions

AI use is permitted. Review all generated changes. You must understand them and
take responsibility for their correctness and maintenance. Do not submit work
that you cannot explain.

This policy applies to code, documentation, tests, and review responses. Use
only models permitted by the
[open-weight model policy](https://satyrn-ai.github.io/satyrn-evals/adr/0009-frontier-model-consultation/)
for eval inference, development, and review.

### Documentation language

Use ASD-STE100 Simplified Technical English, Issue 9, in Strict mode for
repository documents, GitHub issues, and pull requests. See the
[documentation language rules](https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#documentation-language).
