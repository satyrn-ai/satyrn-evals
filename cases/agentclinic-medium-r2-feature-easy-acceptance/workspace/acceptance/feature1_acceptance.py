"""Public Feature 1 acceptance checks for the AgentClinic home page."""

from __future__ import annotations

from html.parser import HTMLParser

from app import app
from starlette.testclient import TestClient

TAGLINE = "Come in. Sit down. Tell us about your human."


def _normalized(text: str) -> str:
    return " ".join(text.split())


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.html_lang: str | None = None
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
        self._stack.append(entry)

    def handle_data(self, data: str) -> None:
        for entry in self._stack:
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
    response = TestClient(app).get("/")
    assert response.status_code == 200
    parser = _PageParser()
    parser.feed(response.text)
    return response.text, parser


def test_home_returns_200_with_the_tagline() -> None:
    html, _parser = _page()
    assert TAGLINE in html


def test_home_has_html5_doctype_and_english_language() -> None:
    html, parser = _page()
    assert html.lstrip().casefold().startswith("<!doctype html>")
    assert parser.html_lang == "en"


def test_home_has_shared_navigation_brand_and_links() -> None:
    html, parser = _page()
    assert "AgentClinic" in html
    assert any("AgentClinic" in text for text in parser.nav_texts)
    assert ("home", "/") in parser.nav_links
    assert ("complaints", "/complaints") in parser.nav_links
