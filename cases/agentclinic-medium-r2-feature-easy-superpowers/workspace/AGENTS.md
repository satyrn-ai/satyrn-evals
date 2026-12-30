# AgentClinic — agent notes

A small FastAPI + Jinja2 complaints app. The feature requirements are in
specs/roadmap.md.

## Mellum

- Test command: uv run --frozen python -m pytest tests
- Run Python commands with uv run --frozen.
- Use existing dependencies and test configuration. Do not install packages or edit pyproject.toml or uv.lock.
- Keep changes scoped to the current feature; do not weaken or remove existing tests.
- Before reporting completion, run the test command and report its result. Project tests cover earlier features only, so also check the current feature in process.
- Check HTTP behavior in process with `TestClient(app)` and pass `follow_redirects=False`.
- Do not: start servers, run `uvicorn`, or run `python app.py`.

Read `specs/roadmap.md` for the current feature and project layout.
