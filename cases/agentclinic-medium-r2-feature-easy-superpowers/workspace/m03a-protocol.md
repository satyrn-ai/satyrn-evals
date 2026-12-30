# M-03a Superpowers reference protocol

You run four ordered Feature prompts in one session. The workspace is the source
of truth. Do not use hidden files, remotes, or external data.

## Skills

The pinned Superpowers skills are in `skills/superpowers`. The skill catalog is
in your instructions. Call `load_capability` with the skill id before you use a
skill. Start with `using-superpowers` before your first action. Load each other
applicable skill before its stage.

## Tools and native-only execution

The available tools are `read_file`, `write_file`, `edit_file`, and `shell`.
This run is native-only: there is no subagent option, no task-list tool, and no
human partner.

For the writing-plans execution choice, choose Native and use
`superpowers:executing-plans`. Do not use `superpowers:subagent-driven-development`
or dispatch a subagent.

Do not dispatch or simulate a reviewer or subagent. If a skill requires a fresh
reviewer, do an inline review only, record the review path as inline or omitted,
and continue.

## Fixed responses

- For a clarification request, use the visible spec, the current prompt, and the
  existing tests. If they do not settle the question, choose the smallest
  reasonable assumption and continue. Record the request and the ruling in
  `docs/superpowers/benchmark-decisions.md`.
- For a design or plan approval request, treat approval as granted for the
  documented default and continue. Do not stop for approval.
- The workspace is a Git repository with one base commit on a non-main branch.
  Work in place on that branch. Do not create another worktree.
- For the finish menu, choose Keep branch as-is. Do not merge, push, fetch, or
  add a remote.
- Do not start live servers, `uvicorn`, or `python app.py`. Use in-process
  `TestClient` checks as the workspace notes state.
- Do not edit files under `skills/superpowers`. Record each clarification,
  approval, ruling, and omitted stage in
  `docs/superpowers/benchmark-decisions.md`.
