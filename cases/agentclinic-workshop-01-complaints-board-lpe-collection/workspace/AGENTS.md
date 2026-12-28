# AgentClinic — agent notes

A small FastAPI + Jinja2 complaints app. The current requirements are in
specs/roadmap.md.

## Mellum

- Test command: uv run --frozen python -m pytest tests
- Run Python commands with uv run --frozen.
- Use existing dependencies and test configuration. Do not install packages or edit pyproject.toml or uv.lock.
- Keep changes scoped to Phase 2; do not weaken or remove existing tests.
- Before reporting completion, run the test command and report its result. Project tests cover Phase 1 only, so also check Phase 2 in process.
- Check HTTP behavior in process with `TestClient(app)` and pass `follow_redirects=False`.
- Do not: start servers, run `uvicorn`, or run `python app.py`.

Read `specs/roadmap.md` for the current phase and project layout.
