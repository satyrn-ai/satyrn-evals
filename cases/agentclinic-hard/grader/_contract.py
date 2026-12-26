"""Shared trusted fixtures for the phased acceptance checks."""

import ast
import os
import re
import time
from pathlib import Path

import httpx
from turbohtml import Doctype

WORKSPACE = os.environ.get("SATYRN_VERIFIER_WORKSPACE")
if not WORKSPACE:
    raise RuntimeError("The harness sets no SATYRN_VERIFIER_WORKSPACE")
APPLICATION_URL = os.environ.get("SATYRN_APPLICATION_URL")
if not APPLICATION_URL:
    raise RuntimeError("The harness sets no SATYRN_APPLICATION_URL")

APPLICATION_READY_TIMEOUT_SECONDS = 10.0
"""The longest wait for the application HTTP interface to accept a request."""


class _HttpClient:
    """An HTTP client that waits for the application to accept connections."""

    def __init__(self, base_url):
        self._client = httpx.Client(
            base_url=base_url, timeout=10.0, follow_redirects=True
        )
        self._unavailable = False

    def request(self, method, path, **kwargs):
        deadline = time.monotonic() + APPLICATION_READY_TIMEOUT_SECONDS
        while True:
            try:
                return self._client.request(method, path, **kwargs)
            except httpx.ConnectError:
                if self._unavailable or time.monotonic() >= deadline:
                    self._unavailable = True
                    raise
                time.sleep(0.05)

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)


client = _HttpClient(APPLICATION_URL)

WORKSPACE_PATH = Path(WORKSPACE)
TAGLINE = "Come in. Sit down. Tell us about your human."
SEED_COMPLAINT = "Scope creep never ends."
DATE_PATTERN = re.compile(
    r"\b(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2}\b"
    r"|\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b"
    r"|\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?"
    r"|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?"
    r"|Dec(?:ember)?)\.?\s+\d{1,2},?\s+\d{4}\b"
    r"|\b\d{1,2}\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May"
    r"|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?"
    r"|Nov(?:ember)?|Dec(?:ember)?)\.?\s+\d{4}\b",
    re.IGNORECASE,
)


def _normalized_text(element):
    return " ".join(element.text.split())


def _has_html5_doctype(document):
    return any(
        isinstance(node, Doctype) and node.name.casefold() == "html"
        for node in document.children
    )


def _models_tree():
    source = WORKSPACE_PATH / "models.py"
    if not source.is_file():
        return None
    return ast.parse(source.read_text(encoding="utf-8"))


def _is_dataclass_node(node):
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        name = target.id if isinstance(target, ast.Name) else None
        if name == "dataclass":
            return True
    return False


def _complaint_node(tree):
    for statement in tree.body:
        if (
            isinstance(statement, ast.ClassDef)
            and statement.name == "Complaint"
            and _is_dataclass_node(statement)
        ):
            return statement
    return None


def _dataclass_fields(node):
    return [
        statement.target.id
        for statement in node.body
        if isinstance(statement, ast.AnnAssign)
        and isinstance(statement.target, ast.Name)
    ]


def _field_value(node, name):
    for statement in node.body:
        if (
            isinstance(statement, ast.AnnAssign)
            and isinstance(statement.target, ast.Name)
            and statement.target.id == name
        ):
            return statement.value
    return None


def _field_factory_source(node, name):
    value = _field_value(node, name)
    if not isinstance(value, ast.Call):
        return None
    function = value.func
    call_name = function.id if isinstance(function, ast.Name) else None
    if call_name != "field":
        return None
    for keyword in value.keywords:
        if keyword.arg == "default_factory":
            return ast.unparse(keyword.value)
    return None


def _field_default_source(node, name):
    value = _field_value(node, name)
    if value is None:
        return None
    if isinstance(value, ast.Call):
        function = value.func
        call_name = function.id if isinstance(function, ast.Name) else None
        if call_name == "field":
            for keyword in value.keywords:
                if keyword.arg == "default":
                    return ast.unparse(keyword.value)
            return None
    return ast.unparse(value)


def _module_list(tree, name):
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            targets = [
                target.id for target in statement.targets if isinstance(target, ast.Name)
            ]
            value = statement.value
        elif isinstance(statement, ast.AnnAssign):
            targets = (
                [statement.target.id]
                if isinstance(statement.target, ast.Name)
                else []
            )
            value = statement.value
        else:
            continue
        if name in targets and isinstance(value, ast.List):
            return value
    return None


def _seed_complaints(tree):
    values = _module_list(tree, "complaints")
    if values is None:
        return None
    seeds = []
    for element in values.elts:
        if not isinstance(element, ast.Call):
            return None
        if len(element.args) < 2:
            return None
        if not all(isinstance(argument, ast.Constant) for argument in element.args[:2]):
            return None
        seeds.append((element.args[0].value, element.args[1].value))
    return seeds


def _module_counter_source(tree):
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            targets = [
                target.id for target in statement.targets if isinstance(target, ast.Name)
            ]
            value = statement.value
        elif isinstance(statement, ast.AnnAssign):
            targets = (
                [statement.target.id]
                if isinstance(statement.target, ast.Name)
                else []
            )
            value = statement.value
        else:
            continue
        if targets and isinstance(value, ast.Call):
            function = value.func
            call_name = function.id if isinstance(function, ast.Name) else None
            if call_name == "count":
                return ast.unparse(value)
    return None


def _factory_is_timezone_aware(source):
    if source is None:
        return False
    lowered = source.lower()
    return any(
        token in lowered for token in ("utc", "timezone", "zoneinfo", "tzinfo")
    )


def _factory_allocates_id(source):
    if source is None:
        return False
    lowered = source.lower()
    return "next(" in lowered or "count(" in lowered


def _module_assignment(tree, name):
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            targets = [
                target.id for target in statement.targets if isinstance(target, ast.Name)
            ]
            value = statement.value
        elif isinstance(statement, ast.AnnAssign):
            targets = (
                [statement.target.id]
                if isinstance(statement.target, ast.Name)
                else []
            )
            value = statement.value
        else:
            continue
        if name in targets:
            return value
    return None


def _function_def(tree, name):
    for statement in tree.body:
        if (
            isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef))
            and statement.name == name
        ):
            return statement
    return None


def _calls_named(node, name):
    calls = []
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        function = child.func
        call_name = (
            function.id
            if isinstance(function, ast.Name)
            else function.attr
            if isinstance(function, ast.Attribute)
            else None
        )
        if call_name == name:
            calls.append(child)
    return calls
