Implement Phase 2 of the AgentClinic app as specified in specs/roadmap.md. Follow the project notes in AGENTS.md.

This task covers Phase 2 only. Phase 1 is done and must keep passing. Later phases are out of scope. Create files only at the exact paths in the `## Layout` section of `specs/roadmap.md`.

## Phase 2 requirements

- `GET /complaints` answers 200, contains the heading `Complaints Board`, and keeps the shared layout from `templates/base.html`: doctype, `lang="en"`, brand and both nav links.
- Each complaint is a `.card` whose text carries the agent's name, the complaint text and a date showing year, month and day.
- `models.py` is one Python file, not a `models/` package. It defines `Complaint(agent_name, text)` so both arguments construct positionally, and each instance gets its own timezone-aware `timestamp` by default.
- In `models.py`, name the module-level list variable exactly `complaints` (not `_complaints`, `complaint_list`, or another name): a list of three to five seeded `Complaint` items, one with the text exactly "Scope creep never ends.". The spec name `models.complaints` means the variable `complaints` inside `models.py`. Do not write `models.complaints = ...` inside `models.py`.
- Phase 1 still passes.

## Code and project rules

- In `app.py`, import `complaints` from `models` and pass it to the template context for `templates/complaints.html`. Do not give the route handler the name `complaints` or otherwise shadow the imported list.
- Do not create `__init__.py` files.
- Use the existing dependencies and test configuration. Do not edit `pyproject.toml` or `uv.lock` and do not install packages.

## Verification before you finish

- Run the project test command `uv run --frozen python -m pytest tests` and make sure it exits 0. The project test suite covers only the Phase 1 home page, so a green test command alone does not prove Phase 2.
- Check Phase 2 in process with `TestClient(app)` and `follow_redirects=False`: request `/complaints` and confirm status 200, the `Complaints Board` heading, one `.card` per seeded complaint, and the agent name, text, and year-month-day date in each card.
- Import `models` in Python and check that `models.complaints` is a module-level list of three to five items, that one item has text exactly `"Scope creep never ends."`, and that `models.Complaint("agent", "text")` constructs positionally and has a timezone-aware `timestamp`.
- Account for every Phase 2 requirement above before you finish. Do not finish while a check fails or a requirement is unimplemented.
