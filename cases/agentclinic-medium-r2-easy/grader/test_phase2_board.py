"""Phase 2 -- the complaints board."""

from datetime import datetime, timezone

from turbohtml import parse

from grader_tests._contract import (
    SEED_COMPLAINT,
    _complaint_node,
    _dataclass_accepts_positional,
    _dataclass_fields,
    _has_html5_doctype,
    _models_tree,
    _normalized_text,
    _seed_complaints,
    _seed_entries,
    _timestamp_is_fresh_utc,
    client,
    date_matches,
)


def test_complaints_board_still_lists_seed_complaint():
    response = client.get("/complaints")
    assert response.status_code == 200
    assert SEED_COMPLAINT in response.text


def test_complaints_board_preserves_the_shared_layout():
    response = client.get("/complaints")
    document = parse(response.text)
    html = document.select_one("html")
    assert _has_html5_doctype(document)
    assert html is not None and html.attr("lang").casefold() == "en"
    assert "AgentClinic" in response.text
    assert any(
        link.attr("href") == "/" and _normalized_text(link).casefold() == "home"
        for link in document.select("a")
    )
    assert any(
        link.attr("href") == "/complaints"
        and _normalized_text(link).casefold() == "complaints"
        for link in document.select("a")
    )


def test_complaints_board_still_has_its_heading():
    assert "Complaints Board" in client.get("/complaints").text


def test_complaints_board_still_renders_seed_complaint_details():
    tree = _models_tree()
    assert tree is not None
    entries = _seed_entries(tree)
    assert entries
    document = parse(client.get("/complaints").text)
    cards = [_normalized_text(card) for card in document.select(".card")]
    assert len(cards) >= len(entries)
    possible_now = {
        datetime.now(timezone.utc).date(),
        datetime.now().astimezone().date(),
    }
    for agent_name, text, literal_date in entries:
        matching_cards = [
            card_text
            for card_text in cards
            if agent_name in card_text and text in card_text
        ]
        assert matching_cards, f"Complaint details not rendered for {agent_name!r}"
        expected_dates = {literal_date} if literal_date is not None else possible_now
        assert any(
            date_matches(card_text, expected)
            for card_text in matching_cards
            for expected in expected_dates
        ), f"Formatted timestamp not rendered for {agent_name!r}"


def test_complaint_model_contract_is_preserved():
    tree = _models_tree()
    assert tree is not None
    node = _complaint_node(tree)
    assert node is not None, "Complaint must be a dataclass"
    fields = _dataclass_fields(node)
    assert fields[:3] == ["agent_name", "text", "timestamp"]
    assert _dataclass_accepts_positional(node)
    assert _timestamp_is_fresh_utc(tree, node)


def test_seed_complaint_count_is_preserved():
    tree = _models_tree()
    assert tree is not None
    seeds = _seed_complaints(tree)
    assert seeds is not None
    assert 3 <= len(seeds) <= 5
    assert any(text == SEED_COMPLAINT for _, text in seeds)
