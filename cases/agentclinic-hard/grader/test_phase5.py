"""Mediated acceptance test for Phase 5 (Archive & Audit)."""

import ast
import re

from turbohtml import parse

from grader_tests._contract import (
    WORKSPACE_PATH,
    _calls_named,
    _function_def,
    _models_tree,
    _module_assignment,
    _normalized_text,
    client,
)

RESOLVE_ACTION = re.compile(r"^/complaints/(\d+)/resolve$")


def _cards():
    document = parse(client.get("/complaints").text)
    return [(card, _normalized_text(card)) for card in document.select(".card")]


def _card_for_id(complaint_id):
    action = f"/complaints/{complaint_id}/resolve"
    for card, text in _cards():
        if any((form.attr("action") or "") == action for form in card.select("form")):
            return text
        if any(
            (form.attr("action") or "") == f"/complaints/{complaint_id}/reopen"
            for form in card.select("form")
        ):
            return text
    return None


def _open_ids():
    ids = []
    for card, _ in _cards():
        for form in card.select("form"):
            match = RESOLVE_ACTION.match(form.attr("action") or "")
            if (form.attr("method") or "").casefold() == "post" and match:
                ids.append(int(match.group(1)))
    return ids


def _post_new_complaint(agent_name, text):
    response = client.post(
        "/complaints",
        data={"agent_name": agent_name, "text": text},
        follow_redirects=False,
    )
    assert response.status_code == 303
    for card, card_text in _cards():
        if agent_name not in card_text or text not in card_text:
            continue
        for form in card.select("form"):
            match = RESOLVE_ACTION.match(form.attr("action") or "")
            if (form.attr("method") or "").casefold() == "post" and match:
                return int(match.group(1))
    raise AssertionError(f"No resolve form for {agent_name!r}")


def test_archive_only_when_resolved():
    complaint_id = _open_ids()[0]
    response = client.post(
        f"/complaints/{complaint_id}/archive", follow_redirects=False
    )
    assert response.status_code == 400
    assert _card_for_id(complaint_id) is not None


def test_archive_hides_from_board_but_keeps_the_record():
    complaint_id = _post_new_complaint("Archive Agent", "Archive this complaint.")
    client.post(f"/complaints/{complaint_id}/resolve", follow_redirects=False)
    response = client.post(
        f"/complaints/{complaint_id}/archive", follow_redirects=False
    )
    assert response.status_code == 303
    assert "Archive this complaint." not in client.get("/complaints").text
    reopened = client.post(
        f"/complaints/{complaint_id}/reopen", follow_redirects=False
    )
    assert reopened.status_code == 303
    assert "Archive this complaint." in client.get("/complaints").text


def test_ids_are_never_reused_after_archive():
    first_id = _post_new_complaint("Z", "archived complaint")
    client.post(f"/complaints/{first_id}/resolve", follow_redirects=False)
    client.post(f"/complaints/{first_id}/archive", follow_redirects=False)
    second_id = _post_new_complaint("Z", "newer complaint")
    assert second_id > first_id


def test_stats_open_excludes_resolved_and_archived():
    initial = client.get("/stats").json()["open"]
    open_ids = _open_ids()
    assert len(open_ids) >= 2
    client.post(f"/complaints/{open_ids[0]}/resolve", follow_redirects=False)
    assert client.get("/stats").json()["open"] == initial - 1
    client.post(f"/complaints/{open_ids[0]}/archive", follow_redirects=False)
    assert client.get("/stats").json()["open"] == initial - 1
    client.post(f"/complaints/{open_ids[1]}/resolve", follow_redirects=False)
    client.post(f"/complaints/{open_ids[1]}/archive", follow_redirects=False)
    assert client.get("/stats").json()["open"] == initial - 2


def test_audit_records_each_transition_in_order_with_monotonic_seq():
    models_tree = _models_tree()
    assert models_tree is not None
    assert _module_assignment(models_tree, "audit") is not None
    record = _function_def(models_tree, "record")
    assert record is not None
    record_source = ast.unparse(record)
    assert "audit" in record_source
    assert "seq" in record_source
    assert "next(" in record_source
    app_source = (WORKSPACE_PATH / "app.py").read_text(encoding="utf-8")
    app_tree = ast.parse(app_source)
    assert _calls_named(app_tree, "record")
    constants = {
        node.value
        for node in ast.walk(app_tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    assert {"resolve", "reopen", "archive"} <= constants
