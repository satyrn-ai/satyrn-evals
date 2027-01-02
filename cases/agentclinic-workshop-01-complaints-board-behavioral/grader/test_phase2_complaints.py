"""Phase 2 acceptance checks for the complaints board."""

from grader_tests._contract import (
    _constructions,
    _date_matches,
    _has_html5_doctype,
    _normalized_text,
    _observed_datetime,
    _readable_seeds,
    _seed_group,
    _timestamp_value,
    client,
)
from turbohtml import parse


def _document():
    response = client.get("/complaints")
    assert response.status_code == 200
    return parse(response.text)


def _outermost_card_texts(document):
    cards = []
    for card in document.select(".card"):
        if any(
            getattr(ancestor, "tag", None) and ancestor.has_class("card")
            for ancestor in card.ancestors
        ):
            continue
        cards.append(_normalized_text(card))
    return cards


def _unique_card_assignment(cards, seeds):
    matches = [
        [
            index
            for index, card in enumerate(cards)
            if seed["agent_name"] in card and seed["text"] in card
        ]
        for seed in seeds
    ]
    assignment = [-1] * len(seeds)
    solutions = []

    def assign(seed_index, used):
        if len(solutions) > 1:
            return
        if seed_index == len(seeds):
            solutions.append(tuple(assignment))
            return
        for card_index in matches[seed_index]:
            if card_index in used:
                continue
            assignment[seed_index] = card_index
            assign(seed_index + 1, used | {card_index})
            if len(solutions) > 1:
                return

    assign(0, set())
    if len(solutions) == 1:
        return solutions[0]
    return None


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
    seeds = _readable_seeds()
    cards = _outermost_card_texts(_document())
    assert _unique_card_assignment(cards, seeds) is not None, (
        "Each complaint must have one unique assignment to a distinct outermost card"
    )


def test_complaints_board_cards_show_agent_name_text_and_date():
    seeds = _readable_seeds()
    cards = _outermost_card_texts(_document())
    assignment = _unique_card_assignment(cards, seeds)
    assert assignment is not None, (
        "Each complaint must have one unique assignment to a distinct outermost card"
    )
    for seed, card_index in zip(seeds, assignment, strict=True):
        timestamp = _observed_datetime(seed)
        assert _date_matches(cards[card_index], timestamp)


def test_complaint_constructs_positionally():
    observations = _constructions("positional")
    expected = (
        ("probe-first", "First probe complaint."),
        ("probe-second", "Second probe complaint."),
    )
    assert observations[0].get("object_id") != observations[1].get("object_id")
    for observation, (agent_name, text) in zip(observations, expected, strict=True):
        assert observation.get("agent_name_type") == "str"
        assert observation.get("text_type") == "str"
        assert observation.get("agent_name") == agent_name
        assert observation.get("text") == text


def test_complaint_gets_own_timezone_aware_timestamp():
    observations = _constructions("timestamp")
    timestamps = [_timestamp_value(observation) for observation in observations]
    assert timestamps[0] != timestamps[1]


def test_complaints_list_is_module_level_seeded_three_to_five():
    group, items = _seed_group()
    assert group.get("is_list") is True, "models.complaints is not a list"
    length = group.get("length")
    assert isinstance(length, int) and not isinstance(length, bool)
    assert 3 <= length <= 5
    assert len(items) == length
    assert len(_readable_seeds()) == length, (
        "The application probe could not read every seeded complaint"
    )


def test_seeded_complaints_include_scope_creep_never_ends():
    seeds = _readable_seeds()
    assert any(seed["text"] == "Scope creep never ends." for seed in seeds)
