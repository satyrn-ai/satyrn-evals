"""Phase 1 regression checks for the home page."""

from grader_tests._contract import (
    TAGLINE,
    _has_html5_doctype,
    _normalized_text,
    client,
)
from turbohtml import parse


def _rendered_text(document):
    html = document.select_one("html")
    assert html is not None
    return _normalized_text(html)


def _nav_links(document):
    nav = document.select_one("nav")
    assert nav is not None
    return [
        (_normalized_text(link).casefold(), link.attr("href"))
        for link in nav.select("a")
    ]


def test_home_returns_200_and_tagline():
    response = client.get("/")
    assert response.status_code == 200
    assert TAGLINE in _rendered_text(parse(response.text))


def test_home_has_html5_doctype():
    document = parse(client.get("/").text)
    assert _has_html5_doctype(document)


def test_home_html_element_declares_english_language():
    document = parse(client.get("/").text)
    html = document.select_one("html")
    assert html is not None and html.attr("lang").casefold() == "en"


def test_home_navbar_has_brand_and_links():
    document = parse(client.get("/").text)
    nav = document.select_one("nav")
    assert nav is not None
    assert "AgentClinic" in _normalized_text(nav)
    links = _nav_links(document)
    assert ("home", "/") in links
    assert ("complaints", "/complaints") in links
