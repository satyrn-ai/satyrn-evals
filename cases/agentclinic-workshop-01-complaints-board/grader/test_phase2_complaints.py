"""Phase 2 acceptance checks for the complaints board."""

import calendar
import importlib
import re
from datetime import datetime

from grader_tests._contract import (
    _has_html5_doctype,
    _normalized_text,
    client,
)
from turbohtml import parse


def _models():
    return importlib.import_module("models")


def _document():
    response = client.get("/complaints")
    assert response.status_code == 200
    return parse(response.text)


def _card_texts(document):
    return [_normalized_text(card) for card in document.select(".card")]


def _has_date(text, timestamp):
    year = f"{timestamp.year:04d}"
    month = timestamp.month
    day = timestamp.day
    patterns = [
        rf"(?<!\d){year}[-/.](0?{month})[-/.](0?{day})(?!\d)",
        rf"(?<!\d)(0?{day})[-/.](0?{month})[-/.]{year}(?!\d)",
    ]
    for name in (calendar.month_name[month], calendar.month_abbr[month]):
        escaped = re.escape(name)
        patterns.append(rf"(?i)(?<![A-Za-z]){escaped}\s+0?{day},?\s+{year}(?!\d)")
        patterns.append(rf"(?i)(?<!\d)0?{day}\s+{escaped},?\s+{year}(?!\d)")
    return any(re.search(pattern, text) for pattern in patterns)


def _nav_links(document):
    nav = document.select_one("nav")
    assert nav is not None
    return nav, [
        (_normalized_text(link).casefold(), link.attr("href"))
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
        "Complaints Board" in _normalized_text(heading) for heading in headings
    )


def test_complaints_board_keeps_shared_layout():
    document = _document()
    assert _has_html5_doctype(document)
    html = document.select_one("html")
    assert html is not None and html.attr("lang").casefold() == "en"
    nav, links = _nav_links(document)
    assert "AgentClinic" in _normalized_text(nav)
    assert ("home", "/") in links
    assert ("complaints", "/complaints") in links


def test_complaints_board_shows_one_card_per_complaint():
    models = _models()
    cards = _card_texts(_document())
    assert len(cards) == len(models.complaints)
    for complaint in models.complaints:
        assert any(
            complaint.agent_name in text and complaint.text in text
            for text in cards
        )


def test_complaints_board_cards_show_agent_name_text_and_date():
    models = _models()
    cards = _card_texts(_document())
    for complaint in models.complaints:
        assert any(
            complaint.agent_name in text
            and complaint.text in text
            and _has_date(text, complaint.timestamp)
            for text in cards
        )


def test_complaint_constructs_positionally():
    models = _models()
    complaint = models.Complaint("first", "First complaint")
    assert complaint.agent_name == "first"
    assert complaint.text == "First complaint"


def test_complaint_gets_own_timezone_aware_timestamp():
    models = _models()
    first = models.Complaint("a", "A")
    second = models.Complaint("b", "B")
    for complaint in (first, second):
        assert isinstance(complaint.timestamp, datetime)
        assert complaint.timestamp.tzinfo is not None
        assert complaint.timestamp.utcoffset() is not None
    assert first.timestamp is not second.timestamp


def test_complaints_list_is_module_level_seeded_three_to_five():
    models = _models()
    complaints = models.complaints
    assert isinstance(complaints, list)
    assert 3 <= len(complaints) <= 5
    assert all(isinstance(item, models.Complaint) for item in complaints)


def test_seeded_complaints_include_scope_creep_never_ends():
    models = _models()
    assert any(item.text == "Scope creep never ends." for item in models.complaints)
