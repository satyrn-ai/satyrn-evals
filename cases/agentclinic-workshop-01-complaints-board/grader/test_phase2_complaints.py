"""Phase 2 acceptance checks for the complaints board."""

from datetime import datetime

from grader_tests._contract import (
    _has_html5_doctype,
    client,
    complaint_class,
    complaint_seeds,
    complaint_values,
    date_matches,
    load_models,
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
    module = load_models()
    seeds = complaint_seeds(module)
    assert seeds
    cards = _card_texts(_document())
    for complaint in seeds:
        agent_name, text, _ = complaint_values(complaint)
        assert any(agent_name in card and text in card for card in cards)


def test_complaints_board_cards_show_agent_name_text_and_date():
    module = load_models()
    seeds = complaint_seeds(module)
    assert seeds
    cards = _card_texts(_document())
    for complaint in seeds:
        agent_name, text, timestamp = complaint_values(complaint)
        assert any(
            agent_name in card
            and text in card
            and date_matches(card, timestamp)
            for card in cards
        )


def test_complaint_constructs_positionally():
    complaint = complaint_class(load_models())
    first = complaint("first", "First complaint")
    second = complaint("second", "Second complaint")
    assert first.agent_name == "first"
    assert first.text == "First complaint"
    assert second.agent_name == "second"
    assert second.text == "Second complaint"
    assert first.timestamp is not second.timestamp


def test_complaint_gets_own_timezone_aware_timestamp():
    complaint = complaint_class(load_models())
    for _ in range(2):
        value = complaint("agent", "text").timestamp
        assert isinstance(value, datetime)
        assert value.tzinfo is not None
        assert value.utcoffset() is not None


def test_complaints_list_is_module_level_seeded_three_to_five():
    seeds = complaint_seeds(load_models())
    assert 3 <= len(seeds) <= 5


def test_seeded_complaints_include_scope_creep_never_ends():
    seeds = complaint_seeds(load_models())
    assert any(complaint_values(item)[1] == "Scope creep never ends." for item in seeds)
