"""Phase 4 acceptance checks for resolving a complaint."""

import re

from grader_tests._contract import _normalized_text, client
from turbohtml import parse

RESOLVE_ACTION = re.compile(r"^/complaints/(\d+)/resolve$")


def _cards(document):
    return [(_normalized_text(card), card) for card in document.select(".card")]


def _create_complaint(agent_name, text):
    response = client.post(
        "/complaints",
        data={"agent_name": agent_name, "text": text},
        follow_redirects=False,
    )
    assert response.status_code == 303
    document = parse(client.get("/complaints").text)
    matches = [
        card
        for text_value, card in _cards(document)
        if agent_name in text_value and text in text_value
    ]
    assert len(matches) == 1
    for form in matches[0].select("form"):
        match = RESOLVE_ACTION.match(form.attr("action") or "")
        if (form.attr("method") or "").casefold() == "post" and match:
            return int(match.group(1))
    raise AssertionError("The new card has no resolve form")


def test_new_complaint_card_has_resolve_form_for_assigned_id():
    complaint_id = _create_complaint(
        "Resolve Agent", "A complaint ready to resolve."
    )
    response = client.get("/complaints")
    assert response.status_code == 200
    document = parse(response.text)
    cards = _cards(document)
    matches = [
        (text, card)
        for text, card in cards
        if "Resolve Agent" in text and "A complaint ready to resolve." in text
    ]
    assert len(matches) == 1
    text, card = matches[0]
    assert "Closed" not in text
    action = f"/complaints/{complaint_id}/resolve"
    forms = [
        form
        for form in card.select("form")
        if (form.attr("method") or "").casefold() == "post"
        and form.attr("action") == action
    ]
    assert forms, f"The card has no form that posts to {action}."
    assert any(
        "Resolve complaint" in _normalized_text(button)
        for button in forms[0].select("button")
    )


def test_resolve_redirects_303_to_board_and_card_shows_closed():
    complaint_id = _create_complaint("Close Agent", "A complaint to close.")
    action = f"/complaints/{complaint_id}/resolve"
    response = client.post(action, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/complaints"
    document = parse(client.get("/complaints").text)
    matches = [
        (text, card)
        for text, card in _cards(document)
        if "Close Agent" in text and "A complaint to close." in text
    ]
    assert len(matches) == 1
    text, card = matches[0]
    assert "Closed" in text
    assert "Resolve complaint" not in text
    assert not any(
        (form.attr("action") or "") == action for form in card.select("form")
    )


def test_resolve_unknown_id_returns_404():
    response = client.post("/complaints/999999/resolve", follow_redirects=False)
    assert response.status_code == 404
