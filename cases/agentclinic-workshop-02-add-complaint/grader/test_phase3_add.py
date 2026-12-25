"""Phase 3 acceptance checks for adding a complaint."""

import importlib

from grader_tests._contract import _normalized_text, client
from turbohtml import parse


def _models():
    return importlib.import_module("models")


def _board_text():
    response = client.get("/complaints")
    assert response.status_code == 200
    return _normalized_text(parse(response.text))


def _submit(agent_name, text):
    models = _models()
    original = list(models.complaints)
    try:
        return client.post(
            "/complaints",
            data={"agent_name": agent_name, "text": text},
            follow_redirects=False,
        )
    finally:
        models.complaints[:] = original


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
    response = _submit("Redirect Agent", "Please redirect this complaint.")
    assert response.status_code == 303
    assert response.headers["location"] == "/complaints"


def test_posted_complaint_appears_on_board():
    models = _models()
    original = list(models.complaints)
    try:
        client.post(
            "/complaints",
            data={
                "agent_name": "Posted Agent",
                "text": "A newly posted complaint.",
            },
            follow_redirects=False,
        )
        text = _board_text()
    finally:
        models.complaints[:] = original
    assert "Posted Agent" in text
    assert "A newly posted complaint." in text


def test_complaint_constructs_with_automatic_integer_id():
    models = _models()
    complaint = models.Complaint("first", "First complaint")
    assert complaint.agent_name == "first"
    assert complaint.text == "First complaint"
    assert isinstance(complaint.id, int)


def test_complaint_ids_stay_stable_and_increase_after_removal():
    models = _models()
    original = list(models.complaints)
    try:
        first = models.Complaint("a", "A")
        removed = models.Complaint("b", "B")
        third = models.Complaint("c", "C")
        first_id, third_id = first.id, third.id
        models.complaints.extend([first, removed, third])
        models.complaints.remove(removed)
        assert first.id == first_id
        assert third.id == third_id
        later = models.Complaint("d", "D")
        assert later.id > third_id
    finally:
        models.complaints[:] = original


def test_seeded_complaints_have_distinct_ids():
    models = _models()
    complaints = models.complaints
    assert 3 <= len(complaints) <= 5
    ids = [complaint.id for complaint in complaints]
    assert all(isinstance(complaint_id, int) for complaint_id in ids)
    assert len(set(ids)) == len(ids)
