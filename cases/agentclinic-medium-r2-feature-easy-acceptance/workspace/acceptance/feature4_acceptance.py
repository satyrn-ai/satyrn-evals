"""Public Feature 4 acceptance checks for resolving and reopening complaints."""

from __future__ import annotations

import dataclasses
import importlib.util
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

from app import app
from starlette.testclient import TestClient

ACTION_PATTERN = re.compile(r"^/complaints/(\d+)/(resolve|reopen)$")


def _load_models() -> object:
    workspace = Path(__file__).resolve().parents[1]
    source = workspace / "models.py"
    if not source.is_file():
        raise AssertionError("The workspace has no models.py")
    if (workspace / "models").exists():
        raise AssertionError("models must be one models.py file, not a models/ package")
    spec = importlib.util.spec_from_file_location(
        "agentclinic_public_models_feature4", source
    )
    if spec is None or spec.loader is None:
        raise AssertionError("Cannot load models.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


models = _load_models()


def _normalized(text: str) -> str:
    return " ".join(text.split())


class _BoardParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cards: list[dict[str, object]] = []
        self._stack: list[dict[str, object]] = []

    def _active_card(self) -> dict[str, object] | None:
        for entry in reversed(self._stack):
            card = entry.get("card")
            if isinstance(card, int):
                return self.cards[card]
        return None

    def _active_form(self) -> dict[str, object] | None:
        for entry in reversed(self._stack):
            form = entry.get("form")
            if isinstance(form, dict):
                return form
        return None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: value or "" for name, value in attrs}
        entry: dict[str, object] = {"tag": tag}
        if tag == "div" and "card" in values.get("class", "").split():
            entry["card"] = len(self.cards)
            self.cards.append({"text": [], "forms": []})
        if tag == "form":
            card = self._active_card()
            if card is not None:
                form: dict[str, object] = {
                    "action": values.get("action", ""),
                    "method": values.get("method", "").casefold(),
                    "controls": [],
                }
                forms = card["forms"]
                assert isinstance(forms, list)
                forms.append(form)
                entry["form"] = form
        if self._active_form() is not None and tag in {"input", "textarea", "button"}:
            form = self._active_form()
            assert form is not None
            controls = form["controls"]
            assert isinstance(controls, list)
            controls.append(
                {
                    "tag": tag,
                    "name": values.get("name", ""),
                    "type": values.get("type", "").casefold(),
                }
            )
        self._stack.append(entry)

    def handle_data(self, data: str) -> None:
        card = self._active_card()
        if card is not None:
            text = card["text"]
            assert isinstance(text, list)
            text.append(data)

    def handle_endtag(self, tag: str) -> None:
        while self._stack:
            entry = self._stack.pop()
            if entry["tag"] != tag:
                continue
            break


def _page() -> _BoardParser:
    response = TestClient(app).get("/complaints")
    assert response.status_code == 200
    parser = _BoardParser()
    parser.feed(response.text)
    return parser


def _card_text(card: dict[str, object]) -> str:
    text = card["text"]
    assert isinstance(text, list)
    return _normalized("".join(str(item) for item in text))


def _find_card(
    parser: _BoardParser, agent_name: str, text: str
) -> dict[str, object]:
    for card in parser.cards:
        card_text = _card_text(card)
        if agent_name in card_text and text in card_text:
            return card
    raise AssertionError(f"No card for {agent_name!r}")


def _card_action(agent_name: str, text: str) -> tuple[int, str]:
    card = _find_card(_page(), agent_name, text)
    forms = card["forms"]
    assert isinstance(forms, list)
    for form in forms:
        assert isinstance(form, dict)
        match = ACTION_PATTERN.match(str(form["action"]))
        if form["method"] == "post" and match:
            return int(match.group(1)), match.group(2)
    raise AssertionError(f"No action form for {agent_name!r}")


def _card_has_submit_action(card: dict[str, object], action: str) -> bool:
    forms = card["forms"]
    assert isinstance(forms, list)
    for form in forms:
        if not isinstance(form, dict) or form["method"] != "post":
            continue
        if not str(form["action"]).endswith(f"/{action}"):
            continue
        controls = form["controls"]
        assert isinstance(controls, list)
        if any(
            isinstance(control, dict)
            and (
                (control["tag"] == "button" and control["type"] in {"", "submit"})
                or (control["tag"] == "input" and control["type"] == "submit")
            )
            for control in controls
        ):
            return True
    return False


def _board_card_ids() -> tuple[int, ...]:
    parser = _page()
    ids: list[int] = []
    for card in parser.cards:
        assert isinstance(card, dict)
        forms = card["forms"]
        assert isinstance(forms, list)
        for form in forms:
            assert isinstance(form, dict)
            match = ACTION_PATTERN.match(str(form["action"]))
            if (
                form["method"] == "post"
                and match
                and match.group(2) == "resolve"
            ):
                ids.append(int(match.group(1)))
                break
    return tuple(ids)


def _post_new_complaint(agent_name: str, text: str) -> int:
    response = TestClient(app).post(
        "/complaints",
        data={"agent_name": agent_name, "text": text},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/complaints"
    complaint_id, action = _card_action(agent_name, text)
    assert action == "resolve"
    return complaint_id


def test_complaint_has_a_stable_unique_id_and_open_status() -> None:
    assert dataclasses.is_dataclass(models.Complaint)
    names = [field.name for field in dataclasses.fields(models.Complaint)]
    assert names[:3] == ["agent_name", "text", "timestamp"]
    assert "id" in names and "status" in names
    assert names.index("id") > names.index("timestamp")
    first = models.Complaint("first", "First complaint")
    second = models.Complaint("second", "Second complaint")
    assert first.agent_name == "first"
    assert first.text == "First complaint"
    assert second.agent_name == "second"
    assert second.text == "Second complaint"
    assert isinstance(first.id, int) and isinstance(second.id, int)
    assert first.id != second.id
    assert first.status == "open" and second.status == "open"


def test_seed_complaints_have_distinct_ids() -> None:
    seeds = models.complaints
    assert isinstance(seeds, list)
    assert 3 <= len(seeds) <= 5
    ids = _board_card_ids()
    assert len(ids) >= len(seeds)
    assert len(set(ids)) == len(ids)
    fresh = _post_new_complaint("Fresh Check", "Fresh complaint.")
    assert fresh not in set(ids)


def test_board_shows_status_badge_and_action_button() -> None:
    complaint_id = _post_new_complaint("Status Check", "Status text.")
    parser = _page()
    card = _find_card(parser, "Status Check", "Status text.")
    assert "Open" in _card_text(card)
    assert _card_has_submit_action(card, "resolve")
    response = TestClient(app).post(
        f"/complaints/{complaint_id}/resolve", follow_redirects=False
    )
    assert response.status_code == 303
    parser = _page()
    card = _find_card(parser, "Status Check", "Status text.")
    assert "Resolved" in _card_text(card)
    assert _card_has_submit_action(card, "reopen")


def test_resolve_route_marks_complaint_resolved_and_redirects() -> None:
    complaint_id = _post_new_complaint("Resolve Check", "Needs resolving.")
    response = TestClient(app).post(
        f"/complaints/{complaint_id}/resolve", follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/complaints"
    assert _card_action("Resolve Check", "Needs resolving.") == (
        complaint_id,
        "reopen",
    )
    card = _find_card(_page(), "Resolve Check", "Needs resolving.")
    assert "Resolved" in _card_text(card)


def test_reopen_route_marks_complaint_open_and_redirects() -> None:
    complaint_id = _post_new_complaint("Reopen Check", "Needs reopening.")
    client = TestClient(app)
    client.post(f"/complaints/{complaint_id}/resolve", follow_redirects=False)
    response = client.post(
        f"/complaints/{complaint_id}/reopen", follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/complaints"
    assert _card_action("Reopen Check", "Needs reopening.") == (
        complaint_id,
        "resolve",
    )
    card = _find_card(_page(), "Reopen Check", "Needs reopening.")
    assert "Open" in _card_text(card)


def _board_positions(names: tuple[str, str, str]) -> tuple[int, ...]:
    parser = _page()
    cards = [_card_text(card) for card in parser.cards]
    return tuple(
        next(index for index, text in enumerate(cards) if name in text)
        for name in names
    )


def test_resolve_reopen_does_not_reorder_the_board() -> None:
    first_id = _post_new_complaint("Order Check One", "First of the pair.")
    _post_new_complaint("Order Check Two", "Second of the pair.")
    names = ("Order Check One", "Order Check Two")
    before = _board_positions(names)
    assert before[0] < before[1]
    client = TestClient(app)
    client.post(f"/complaints/{first_id}/resolve", follow_redirects=False)
    client.post(f"/complaints/{first_id}/reopen", follow_redirects=False)
    after = _board_positions(names)
    assert after == before
