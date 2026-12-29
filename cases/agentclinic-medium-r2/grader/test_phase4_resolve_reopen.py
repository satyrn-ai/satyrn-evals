"""Phase 4 -- resolve and reopen."""

import re

from turbohtml import parse

from grader_tests._contract import (
    _complaint_node,
    _dataclass_accepts_positional,
    _dataclass_fields,
    _field_default_constant_string,
    _id_factory_allocates_unique_ids,
    _models_tree,
    _normalized_text,
    _seed_complaints,
    client,
)

ACTION_PATTERN = re.compile(r"^/complaints/(\d+)/(resolve|reopen)$")


def _card_action(agent_name, text):
    document = parse(client.get("/complaints").text)
    for card in document.select(".card"):
        card_text = _normalized_text(card)
        if agent_name not in card_text or text not in card_text:
            continue
        for form in card.select("form"):
            match = ACTION_PATTERN.match(form.attr("action") or "")
            if (form.attr("method") or "").casefold() == "post" and match:
                return int(match.group(1)), match.group(2)
    raise AssertionError(f"No action form for {agent_name!r}")


def _complaint_id(agent_name, text):
    return _card_action(agent_name, text)[0]


def _board_card_ids():
    document = parse(client.get("/complaints").text)
    ids = []
    for card in document.select(".card"):
        for form in card.select("form"):
            match = ACTION_PATTERN.match(form.attr("action") or "")
            if (
                (form.attr("method") or "").casefold() == "post"
                and match
                and match.group(2) == "resolve"
            ):
                ids.append(int(match.group(1)))
                break
    return tuple(ids)


def _post_new_complaint(agent_name, text):
    response = client.post(
        "/complaints",
        data={"agent_name": agent_name, "text": text},
    )
    assert response.status_code == 303
    return _complaint_id(agent_name, text)


def test_complaint_identity_is_stable_and_keyword_only():
    tree = _models_tree()
    assert tree is not None
    node = _complaint_node(tree)
    assert node is not None
    fields = _dataclass_fields(node)
    assert fields[:3] == ["agent_name", "text", "timestamp"]
    assert "id" in fields and "status" in fields
    assert fields.index("id") > fields.index("timestamp")
    assert _dataclass_accepts_positional(node)
    assert _id_factory_allocates_unique_ids(tree, node)
    assert _field_default_constant_string(node, "status") == "open"

    seed_ids = set(_board_card_ids())
    complaint_id = _post_new_complaint("Stable Check", "Stable identity.")
    assert complaint_id not in seed_ids
    response = client.post(
        f"/complaints/{complaint_id}/resolve", follow_redirects=False
    )
    assert response.status_code == 303
    assert _card_action("Stable Check", "Stable identity.") == (
        complaint_id,
        "reopen",
    )
    response = client.post(
        f"/complaints/{complaint_id}/reopen", follow_redirects=False
    )
    assert response.status_code == 303
    assert _card_action("Stable Check", "Stable identity.") == (
        complaint_id,
        "resolve",
    )


def test_seed_complaints_have_distinct_ids():
    tree = _models_tree()
    assert tree is not None
    seeds = _seed_complaints(tree)
    assert seeds is not None
    assert 3 <= len(seeds) <= 5
    ids = _board_card_ids()
    assert len(ids) >= len(seeds)
    assert all(isinstance(value, int) for value in ids)
    assert len(set(ids)) == len(ids)
    fresh = _post_new_complaint("Fresh Check", "Fresh complaint.")
    assert fresh not in set(ids)


def test_resolve_route_marks_complaint_resolved_and_redirects():
    complaint_id = _post_new_complaint("Resolve Check", "Needs resolving.")
    response = client.post(
        f"/complaints/{complaint_id}/resolve", follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/complaints"
    document = parse(client.get("/complaints").text)
    cards = [_normalized_text(card) for card in document.select(".card")]
    matching = [text for text in cards if "Resolve Check" in text]
    assert matching, "posted complaint not found on the board"
    assert any("Resolved" in text for text in matching)


def test_reopen_route_marks_complaint_open_and_redirects():
    complaint_id = _post_new_complaint("Reopen Check", "Needs reopening.")
    client.post(f"/complaints/{complaint_id}/resolve", follow_redirects=False)
    response = client.post(
        f"/complaints/{complaint_id}/reopen", follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/complaints"
    document = parse(client.get("/complaints").text)
    cards = [_normalized_text(card) for card in document.select(".card")]
    matching = [text for text in cards if "Reopen Check" in text]
    assert matching, "posted complaint not found on the board"
    assert any("Open" in text for text in matching)


def _board_positions(names):
    document = parse(client.get("/complaints").text)
    cards = [_normalized_text(card) for card in document.select(".card")]
    return tuple(
        next(index for index, text in enumerate(cards) if name in text)
        for name in names
    )


def test_resolve_reopen_does_not_reorder_the_board():
    first_id = _post_new_complaint("Order Check One", "First of the pair.")
    _post_new_complaint("Order Check Two", "Second of the pair.")
    names = ("Order Check One", "Order Check Two")
    before = _board_positions(names)
    assert before[0] < before[1]
    client.post(f"/complaints/{first_id}/resolve", follow_redirects=False)
    client.post(f"/complaints/{first_id}/reopen", follow_redirects=False)
    after = _board_positions(names)
    assert after == before
