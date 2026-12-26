"""Phase 2 acceptance checks for the complaints board."""

from grader_tests._contract import (
    DATE_PATTERN,
    _complaint_node,
    _dataclass_fields,
    _factory_is_timezone_aware,
    _field_factory_source,
    _has_html5_doctype,
    _models_tree,
    _module_list,
    _normalized_text,
    _seed_complaints,
    client,
)
from turbohtml import parse


def _document():
    response = client.get("/complaints")
    assert response.status_code == 200
    return parse(response.text)


def _card_texts(document):
    return [_normalized_text(card) for card in document.select(".card")]


def _nav_links(document):
    nav = document.select_one("nav")
    assert nav is not None
    return nav, [
        (_normalized_text(link).casefold(), link.attr("href"))
        for link in nav.select("a")
    ]


def _complaint_model():
    tree = _models_tree()
    assert tree is not None, "The workspace has no models.py"
    node = _complaint_node(tree)
    assert node is not None, "models.py has no Complaint class"
    return tree, node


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
    tree = _models_tree()
    assert tree is not None
    seeds = _seed_complaints(tree)
    assert seeds is not None
    cards = _card_texts(_document())
    assert len(cards) == len(seeds)
    for agent_name, text in seeds:
        assert any(agent_name in card and text in card for card in cards)


def test_complaints_board_cards_show_agent_name_text_and_date():
    tree = _models_tree()
    assert tree is not None
    seeds = _seed_complaints(tree)
    assert seeds is not None
    cards = _card_texts(_document())
    for agent_name, text in seeds:
        assert any(
            agent_name in card and text in card and DATE_PATTERN.search(card)
            for card in cards
        )


def test_complaint_constructs_positionally():
    _, node = _complaint_model()
    assert _dataclass_fields(node)[:2] == ["agent_name", "text"]


def test_complaint_gets_own_timezone_aware_timestamp():
    _, node = _complaint_model()
    factory = _field_factory_source(node, "timestamp")
    assert factory is not None
    assert _factory_is_timezone_aware(factory)


def test_complaints_list_is_module_level_seeded_three_to_five():
    tree, _ = _complaint_model()
    seeds = _seed_complaints(tree)
    assert seeds is not None
    assert 3 <= len(seeds) <= 5
    assert _module_list(tree, "complaints") is not None


def test_seeded_complaints_include_scope_creep_never_ends():
    tree, _ = _complaint_model()
    seeds = _seed_complaints(tree)
    assert seeds is not None
    assert any(text == "Scope creep never ends." for _, text in seeds)
