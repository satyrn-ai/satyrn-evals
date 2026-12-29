"""Phase 2 acceptance checks for the complaints board."""

from datetime import datetime, timezone

from grader_tests._contract import (
    _complaint_constructs_positionally,
    _complaint_has_own_timezone_aware_timestamp,
    _has_html5_doctype,
    _models_tree,
    _seed_complaints,
    _seed_entries,
    client,
    date_matches,
)
from turbohtml import parse


def _document():
    response = client.get("/complaints")
    assert response.status_code == 200
    return parse(response.text)


def _card_texts(document):
    return [" ".join(card.text.split()) for card in document.select(".card")]


def _nav_links(document):
    nav = document.select_one("nav")
    assert nav is not None
    return nav, [
        (" ".join(link.text.split()).casefold(), link.attr("href"))
        for link in nav.select("a")
    ]


def test_complaints_board_returns_200():
    response = client.get("/complaints")
    assert response.status_code == 200


def test_complaints_board_has_heading():
    document = _document()
    headings = [
        heading
        for tag in ("h1", "h2", "h3", "h4", "h5", "h6")
        for heading in document.select(tag)
    ]
    assert any(
        "Complaints Board" in " ".join(heading.text.split()) for heading in headings
    )


def test_complaints_board_keeps_shared_layout():
    document = _document()
    assert _has_html5_doctype(document)
    html = document.select_one("html")
    assert html is not None and html.attr("lang").casefold() == "en"
    nav, links = _nav_links(document)
    assert "AgentClinic" in " ".join(nav.text.split())
    assert ("home", "/") in links
    assert ("complaints", "/complaints") in links


def test_complaints_board_shows_one_card_per_complaint():
    tree = _models_tree()
    assert tree is not None
    seeds = _seed_complaints(tree)
    assert seeds
    cards = _card_texts(_document())
    for agent_name, text in seeds:
        assert any(agent_name in card and text in card for card in cards)


def test_complaints_board_cards_show_agent_name_text_and_date():
    tree = _models_tree()
    assert tree is not None
    entries = _seed_entries(tree)
    assert entries
    cards = _card_texts(_document())
    possible_now = {
        datetime.now(timezone.utc).date(),
        datetime.now().astimezone().date(),
    }
    for agent_name, text, literal_date in entries:
        matching_cards = [
            card for card in cards if agent_name in card and text in card
        ]
        assert matching_cards, f"Complaint details not rendered for {agent_name!r}"
        expected_dates = {literal_date} if literal_date is not None else possible_now
        assert any(
            date_matches(card, expected)
            for card in matching_cards
            for expected in expected_dates
        ), f"Formatted timestamp not rendered for {agent_name!r}"


def test_complaint_constructs_positionally():
    tree = _models_tree()
    assert tree is not None
    assert _complaint_constructs_positionally(tree)


def test_complaint_gets_own_timezone_aware_timestamp():
    tree = _models_tree()
    assert tree is not None
    assert _complaint_has_own_timezone_aware_timestamp(tree)


def test_complaints_list_is_module_level_seeded_three_to_five():
    tree = _models_tree()
    assert tree is not None
    seeds = _seed_complaints(tree)
    assert seeds is not None
    assert 3 <= len(seeds) <= 5


def test_seeded_complaints_include_scope_creep_never_ends():
    tree = _models_tree()
    assert tree is not None
    seeds = _seed_complaints(tree)
    assert seeds is not None
    assert any(text == "Scope creep never ends." for _, text in seeds)
