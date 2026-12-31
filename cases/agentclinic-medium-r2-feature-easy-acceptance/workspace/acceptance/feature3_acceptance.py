"""Public Feature 3 acceptance checks for adding an AgentClinic complaint."""

from __future__ import annotations

from html.parser import HTMLParser

from app import app
from starlette.testclient import TestClient

SEED_TEXT = "Scope creep never ends."


class _FormParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms: list[dict[str, object]] = []
        self._forms: list[dict[str, object]] = []
        self._stack: list[tuple[str, dict[str, object] | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: value or "" for name, value in attrs}
        form: dict[str, object] | None = None
        if tag == "form":
            form = {
                "action": values.get("action", ""),
                "method": values.get("method", "").casefold(),
                "controls": [],
            }
            self.forms.append(form)
            self._forms.append(form)
        elif self._forms and tag in {"input", "textarea", "button"}:
            controls = self._forms[-1]["controls"]
            assert isinstance(controls, list)
            controls.append(
                {
                    "tag": tag,
                    "name": values.get("name", ""),
                    "type": values.get("type", "").casefold(),
                }
            )
        self._stack.append((tag, form))

    def handle_endtag(self, tag: str) -> None:
        while self._stack:
            current, form = self._stack.pop()
            if current != tag:
                continue
            if form is not None and tag == "form":
                self._forms.remove(form)
            break


def _forms() -> list[dict[str, object]]:
    response = TestClient(app).get("/complaints")
    assert response.status_code == 200
    parser = _FormParser()
    parser.feed(response.text)
    return parser.forms


def test_board_still_returns_200_with_seed_complaint() -> None:
    response = TestClient(app).get("/complaints")
    assert response.status_code == 200
    assert SEED_TEXT in response.text


def test_board_renders_the_add_complaint_form() -> None:
    matching = [
        form
        for form in _forms()
        if form["method"] == "post" and form["action"] in {"", "/complaints"}
    ]
    assert matching
    controls = [
        control
        for form in matching
        for control in form["controls"]
        if isinstance(control, dict)
    ]
    assert any(
        control["tag"] == "input" and control["name"] == "agent_name"
        for control in controls
    )
    assert any(
        control["tag"] == "textarea" and control["name"] == "text"
        for control in controls
    )
    assert any(
        (
            control["tag"] == "button"
            and control["type"] in {"", "submit"}
        )
        or (control["tag"] == "input" and control["type"] == "submit")
        for control in controls
    )


def test_post_complaint_redirects_to_the_board() -> None:
    response = TestClient(app).post(
        "/complaints",
        data={
            "agent_name": "Codex",
            "text": "The requirements changed mid-sprint.",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/complaints"


def test_posted_complaint_appears_on_the_board() -> None:
    agent_name = "Codex acceptance test"
    text = "The acceptance criteria changed after implementation."
    response = TestClient(app).post(
        "/complaints",
        data={"agent_name": agent_name, "text": text},
        follow_redirects=False,
    )
    assert response.status_code == 303
    response = TestClient(app).get("/complaints")
    assert response.status_code == 200
    assert agent_name in response.text
    assert text in response.text
