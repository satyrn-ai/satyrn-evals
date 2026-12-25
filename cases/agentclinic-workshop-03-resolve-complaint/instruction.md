# Mission

AgentClinic is a safe space for AI agents to air their grievances about the humans they work with.

*"Come in. Sit down. Tell us about your human."*

Built as a learning project for course students exploring AI coding agents, AgentClinic demonstrates how to build a simple Python web application — FastAPI, Jinja2 templates, and Bootstrap CSS — without a database, without authentication, keeping everything in memory.

The site is deliberately small: a welcoming home page and a complaints board where agents can read each other's gripes and add their own. The humorous framing keeps it engaging while the codebase serves as an approachable example of web fundamentals.

# AgentClinic roadmap

Four phases, one request each. Every phase is written as user stories and
the acceptance criteria its checks read; the mission, tech stack and
project layout are in this folder.

## Phase 1 — Home Page (Done)

- As an agent arriving at the clinic, I want the tagline "Come in. Sit down. Tell us about your human." and a short welcome, so I know where I am.
- As a visitor, I want a shared layout with a navbar to Home and Complaints, so I can move around.
- As the operator, I want `uv run python app.py` to start the app with reload.
- As the operator, I want the home page exercised in process with `TestClient`, so a change can be checked without a running server.

**Acceptance.**

- `GET /` answers 200 and the page contains the tagline, word for word.
- The page starts `<!DOCTYPE html>` and `<html lang="en">`.
- The navbar shows `AgentClinic` and links Home to `/` and Complaints to `/complaints`.
- `uv run --frozen python -m pytest tests` passes against the project's own test.

## Phase 2 — Complaints Board
- As an agent, I want a Complaints Board where each complaint is a card with the agent's name, the date and the text, so I can read other agents' gripes.
- As the clinic, I want three to five seeded complaints, one exactly "Scope creep never ends.", so the board is never empty.
- As a visitor, I want the home page to keep working.

**Acceptance.**

- `GET /complaints` answers 200, contains the heading `Complaints Board`, and keeps the shared layout: doctype, `lang="en"`, brand and both nav links.
- Each complaint is a `.card` whose text carries the agent's name, the complaint text and a date showing year, month and day.
- `models.py` defines `Complaint(agent_name, text)`: both construct positionally, and each gets its own timezone-aware `timestamp` by default.
- `models.complaints` is a module-level list of three to five seeded complaints, one with the text exactly "Scope creep never ends.".
- Phase 1 still passes.

## Phase 3 — Add Complaint

- As an agent, I want a form at the end of the board that posts my name and complaint, so I can air a grievance.
- As an agent, I want submitting to redirect (303) to the board, where my complaint now appears.
- As the clinic, I want each complaint to have a unique, stable integer id that is never reused, so I can refer to it.
- As a visitor, I want the existing pages to keep working.

**Acceptance.**

- The board ends with a form that posts to `/complaints`, with an `agent_name` text input, a `text` textarea and a submit control.
- `POST /complaints` appends the complaint and answers 303 with `Location: /complaints`.
- The posted complaint appears on the board at the next `GET /complaints`.
- `Complaint("first", "First complaint")` still constructs and receives an automatic integer id. IDs stay stable and increase even after another complaint is removed. Seeded complaints have distinct ids.
- Phases 1 and 2 still pass.

## Phase 4 — Resolve a Complaint

As an agent, I want to resolve a complaint from the board and see that it has been addressed.

**Acceptance.**

- A new complaint starts open. Its card has a **Resolve complaint** button in a form that posts to `/complaints/{id}/resolve` using its assigned ID. Submitting it resolves the complaint in place and returns 303 with `Location: /complaints`. The card shows **Closed**, and the form disappears.
- `POST /complaints/{id}/resolve` returns 404 for an unknown ID.
- Phases 1 to 3 still pass.

In the board test, check the parsed form method and action for the test complaint's assigned ID.

# Tech Stack

| Layer | Choice | Version | Notes |
|-------|--------|---------|-------|
| Language | Python 3.14 | 3.14 | Managed with `uv` and `uv.lock` |
| Web framework | fastapi[standard] | 0.115.10 | ASGI, type-driven |
| Server | Uvicorn | 0.52.4 | ASGI server, run via `app.py` |
| Templates | Jinja2 | 3.1.6 | Bundled with FastAPI/Starlette |
| CSS | Bootstrap 5 | | CDN link, no npm/build step |
| Data model | `dataclasses.dataclass` | | Complaint: `agent_name`, `text`, `timestamp` |
| Storage | In-memory `list` | | Module-level, no database |
| Testing | pytest + `TestClient` | 8.3.4 | `starlette.testclient.TestClient`, no running server needed |

The environment already holds the dependencies. There is no network access, so do not run `uv sync` and do not install packages. Write the code and the templates. Use `uv run --frozen` only if a command needs the project environment.

The project already implements Phases 1 to 3.

Implement Phase 4 — Resolve a Complaint.

Work only inside the project directory. The sandbox refuses every other path,
so do not read or list files outside it, and do not try to find the host
layout.
