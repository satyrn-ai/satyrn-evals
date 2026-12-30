"""Public Feature 2 acceptance checks for the AgentClinic complaints board."""

from __future__ import annotations

import dataclasses
import importlib.util
import re
import sys
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

from app import app
from starlette.testclient import TestClient

SEED_TEXT = "Scope creep never ends."
TAGLINE = "Come in. Sit down. Tell us about your human."


def _load_models() -> object:
    workspace = Path(__file__).resolve().parents[1]
    source = workspace / "models.py"
    if not source.is_file():
        raise AssertionError("The workspace has no models.py")
    if (workspace / "models").exists():
        raise AssertionError("models must be one models.py file, not a models/ package")
    spec = importlib.util.spec_from_file_location(
        "agentclinic_public_models_feature2", source
    )
    if spec is None or spec.loader is None:
        raise AssertionError("Cannot load models.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


models = _load_models()
_MONTH_NAMES = (
    "jan",
    "feb",
    "mar",
    "apr",
    "may",
    "jun",
    "jul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
)


def _normalized(text: str) -> str:
    return " ".join(text.split())


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.html_lang: str | None = None
        self.cards: list[list[str]] = []
        self.headings: list[list[str]] = []
        self.nav_texts: list[str] = []
        self.nav_links: list[tuple[str, str]] = []
        self._stack: list[dict[str, object]] = []
        self._nav_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: value or "" for name, value in attrs}
        entry: dict[str, object] = {
            "tag": tag,
            "text": [],
            "href": values.get("href", ""),
        }
        if tag == "html":
            self.html_lang = values.get("lang", "").casefold()
        if tag == "nav":
            self._nav_depth += 1
        classes = values.get("class", "").split()
        if "card" in classes:
            entry["card"] = len(self.cards)
            self.cards.append([])
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            entry["heading"] = len(self.headings)
            self.headings.append([])
        self._stack.append(entry)

    def handle_data(self, data: str) -> None:
        for entry in self._stack:
            if "card" in entry:
                card = entry["card"]
                assert isinstance(card, int)
                self.cards[card].append(data)
            if "heading" in entry:
                heading = entry["heading"]
                assert isinstance(heading, int)
                self.headings[heading].append(data)
            text = entry["text"]
            assert isinstance(text, list)
            text.append(data)

    def handle_endtag(self, tag: str) -> None:
        while self._stack:
            entry = self._stack.pop()
            if entry["tag"] != tag:
                continue
            if tag == "a" and self._nav_depth > 0:
                text = entry["text"]
                assert isinstance(text, list)
                self.nav_links.append(
                    (
                        _normalized("".join(str(item) for item in text)).casefold(),
                        str(entry["href"]),
                    )
                )
            if tag == "nav":
                text = entry["text"]
                assert isinstance(text, list)
                self.nav_texts.append(_normalized("".join(str(item) for item in text)))
                self._nav_depth = max(0, self._nav_depth - 1)
            break


def _page() -> tuple[str, _PageParser]:
    response = TestClient(app).get("/complaints")
    assert response.status_code == 200
    parser = _PageParser()
    parser.feed(response.text)
    return response.text, parser


def _has_date(card_text: str, timestamp: datetime) -> bool:
    year = str(timestamp.year)
    month = timestamp.month
    day = timestamp.day
    if year not in card_text:
        return False
    for separator in ("-", "/", "."):
        candidates = (
            f"{year}{separator}{month:02d}{separator}{day:02d}",
            f"{year}{separator}{month}{separator}{day}",
            f"{day:02d}{separator}{month:02d}{separator}{year}",
            f"{month:02d}{separator}{day:02d}{separator}{year}",
            f"{month}{separator}{day}{separator}{year}",
            f"{day}{separator}{month}{separator}{year}",
        )
        if any(candidate in card_text for candidate in candidates):
            return True
    month_name = _MONTH_NAMES[month - 1]
    return bool(
        month_name in card_text.casefold()
        and re.search(rf"(?<!\d)0?{day}(?!\d)", card_text)
    )


def test_home_still_returns_200_with_the_tagline() -> None:
    response = TestClient(app).get("/")
    assert response.status_code == 200
    assert TAGLINE in response.text


def test_complaints_board_returns_200_with_heading_and_shared_layout() -> None:
    html, parser = _page()
    assert html.lstrip().casefold().startswith("<!doctype html>")
    assert parser.html_lang == "en"
    assert any(
        "Complaints Board" in _normalized("".join(heading))
        for heading in parser.headings
    )
    assert any("AgentClinic" in text for text in parser.nav_texts)
    assert ("home", "/") in parser.nav_links
    assert ("complaints", "/complaints") in parser.nav_links


def test_complaints_board_shows_one_card_per_seeded_complaint() -> None:
    seeds = models.complaints
    assert isinstance(seeds, list)
    _html, parser = _page()
    cards = [_normalized("".join(card)) for card in parser.cards]
    assert len(cards) >= len(seeds)
    for complaint in seeds:
        assert any(
            complaint.agent_name in card
            and complaint.text in card
            and _has_date(card, complaint.timestamp)
            for card in cards
        )


def test_complaint_model_is_a_dataclass_with_positional_utc_timestamps() -> None:
    assert dataclasses.is_dataclass(models.Complaint)
    names = [field.name for field in dataclasses.fields(models.Complaint)]
    assert names[:3] == ["agent_name", "text", "timestamp"]
    first = models.Complaint("first", "First complaint")
    second = models.Complaint("second", "Second complaint")
    assert first.agent_name == "first"
    assert first.text == "First complaint"
    assert second.agent_name == "second"
    assert second.text == "Second complaint"
    assert first.timestamp is not second.timestamp
    for value in (first.timestamp, second.timestamp):
        assert isinstance(value, datetime)
        assert value.tzinfo is not None
        assert value.utcoffset() == timedelta(0)


def test_complaints_list_is_module_level_seeded_three_to_five() -> None:
    seeds = models.complaints
    assert isinstance(seeds, list)
    assert 3 <= len(seeds) <= 5


def test_seeded_complaints_include_exact_scope_creep_text() -> None:
    assert any(complaint.text == SEED_TEXT for complaint in models.complaints)
