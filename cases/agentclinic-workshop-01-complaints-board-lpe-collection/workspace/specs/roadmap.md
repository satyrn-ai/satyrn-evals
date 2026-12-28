# AgentClinic roadmap

This case covers Phase 2 only. Phase 1 is done and must keep passing. Later
phases are out of scope. The project layout and the project notes are in this
file and AGENTS.md.

## Phase 2 — Complaints Board
- As an agent, I want a Complaints Board where each complaint is a card with the agent's name, the date and the text, so I can read other agents' gripes.
- As the clinic, I want three to five seeded complaints, one exactly "Scope creep never ends.", so the board is never empty.
- As a visitor, I want the home page to keep working.

**Acceptance.**

- `GET /complaints` answers 200, contains the heading `Complaints Board`, and keeps the shared layout: doctype, `lang="en"`, brand and both nav links.
- Each complaint is a `.card` whose text carries the agent's name, the complaint text and a date showing year, month and day.
- `models.py` defines `Complaint(agent_name, text)`: both construct positionally, and each gets its own timezone-aware `timestamp` by default.
- `models.py` has a module-level list variable named exactly `complaints` (called `models.complaints` when imported from outside) of three to five seeded complaints, one with the text exactly "Scope creep never ends.". Name the variable `complaints`, not `_complaints` or `complaint_list`.
- Phase 1 still passes.

The existing test command runs the Phase 1 home-page test only. Do not treat
its pass as Phase 2 verification. Dates may use a common format; include the
year, month, and day, such as `2026-12-27` or `Dec 27, 2026`.

## Layout

- `app.py`: FastAPI application and routes.
- `models.py`: `Complaint` model and module-level `complaints` seeds.
- `templates/base.html`: shared layout.
- `templates/home.html`: Phase 1 page.
- `templates/complaints.html`: Phase 2 board.
- `tests/`: project tests.
- `specs/`: mission, roadmap, and tech stack.
