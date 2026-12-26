"""Phase 3 acceptance checks for adding a complaint."""

from grader_tests._contract import (
    _complaint_node,
    _dataclass_fields,
    _factory_allocates_id,
    _field_factory_source,
    _models_tree,
    _module_counter_source,
    _normalized_text,
    _seed_complaints,
    client,
)
from turbohtml import parse


def _board_text():
    response = client.get("/complaints")
    assert response.status_code == 200
    return _normalized_text(parse(response.text))


def test_board_ends_with_add_complaint_form():
    document = parse(client.get("/complaints").text)
    forms = document.select("form")
    assert forms
    form = forms[-1]
    assert (form.attr("method") or "").casefold() == "post"
    assert form.attr("action") == "/complaints"
    inputs = form.select("input")
    assert any(
        input_.attr("name") == "agent_name"
        and (input_.attr("type") or "text").casefold() == "text"
        for input_ in inputs
    )
    assert any(
        textarea.attr("name") == "text" for textarea in form.select("textarea")
    )
    submits = [
        element
        for element in (*form.select("button"), *inputs)
        if (
            (element.attr("type") or "submit").casefold() == "submit"
            or (
                element.tag.casefold() == "button"
                and (element.attr("type") or "submit").casefold() == "submit"
            )
        )
    ]
    assert submits


def test_post_complaint_redirects_303_to_board():
    response = client.post(
        "/complaints",
        data={"agent_name": "Redirect Agent", "text": "Please redirect this complaint."},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/complaints"


def test_posted_complaint_appears_on_board():
    client.post(
        "/complaints",
        data={
            "agent_name": "Posted Agent",
            "text": "A newly posted complaint.",
        },
        follow_redirects=False,
    )
    text = _board_text()
    assert "Posted Agent" in text
    assert "A newly posted complaint." in text


def test_complaint_constructs_with_automatic_integer_id():
    tree = _models_tree()
    assert tree is not None
    node = _complaint_node(tree)
    assert node is not None
    fields = _dataclass_fields(node)
    assert fields[:2] == ["agent_name", "text"]
    assert "id" in fields
    assert _factory_allocates_id(_field_factory_source(node, "id"))


def test_complaint_ids_stay_stable_and_increase_after_removal():
    tree = _models_tree()
    assert tree is not None
    node = _complaint_node(tree)
    assert node is not None
    assert _module_counter_source(tree) is not None
    factory = _field_factory_source(node, "id")
    assert _factory_allocates_id(factory)
    assert "len(" not in (factory or "")


def test_seeded_complaints_have_distinct_ids():
    tree = _models_tree()
    assert tree is not None
    node = _complaint_node(tree)
    assert node is not None
    seeds = _seed_complaints(tree)
    assert seeds is not None
    assert 3 <= len(seeds) <= 5
    assert _factory_allocates_id(_field_factory_source(node, "id"))
