"""Shared fixtures for the phased acceptance checks.

Extracted from agentclinic-repair-depth-3/overlay/test_acceptance.py so
that phase 1 is independently collectable: that module imports `models`
at load, and collection imports before selection, so a phase-1 workspace
with no models.py fails at import for every selector.

Nothing here touches models. Four checks in the sibling test modules are
copied from the source, with the rendered-tagline difference; the remaining
checks are authored for instruction.md.
"""

import ast
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import jinja2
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

    def __init__(self, base_url: str) -> None:
        self._client = httpx.Client(
            base_url=base_url, timeout=10.0, follow_redirects=True
        )

    def get(self, path: str, **kwargs):
        """Send one GET request and retry connection failures until the limit."""
        deadline = time.monotonic() + APPLICATION_READY_TIMEOUT_SECONDS
        while True:
            try:
                return self._client.get(path, **kwargs)
            except httpx.ConnectError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.05)


client = _HttpClient(APPLICATION_URL)

WORKSPACE_PATH = Path(WORKSPACE)
TAGLINE = "Come in. Sit down. Tell us about your human."
FAVICON_URL = "https://www.python.org/static/favicon.ico"
LAYOUT_TEMPLATE = "base.html"
STARTUP_TARGET = "app:app"
"""The import target that a reloading uvicorn must start."""


def _normalized_text(element) -> str:
    return " ".join(element.text.split())


def _has_html5_doctype(document) -> bool:
    return any(
        isinstance(node, Doctype) and node.name.casefold() == "html"
        for node in document.children
    )


def _head(document):
    """Return the head element, because every Phase 1 asset sits in it."""
    head = document.select_one("head")
    assert head is not None
    return head


def _body(document):
    body = document.select_one("body")
    assert body is not None
    return body


def _rel_tokens(element) -> set[str]:
    return set((element.attr("rel") or "").casefold().split())


LAYOUT_DEPTH_LIMIT = 10
"""The deepest inheritance chain that the layout trace follows."""


def _template_chain(name):
    """Return the templates that one template extends, nearest ancestor first.

    Jinja2 parses the source, so a commented `extends` is not a node, and an
    included or imported template is not an ancestor.
    """
    environment = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(WORKSPACE_PATH / "templates"))
    )
    chain = []
    current = name
    while current not in chain and len(chain) < LAYOUT_DEPTH_LIMIT:
        source = WORKSPACE_PATH / "templates" / current
        if not source.is_file():
            break
        extends = [
            node.template.value
            for node in environment.parse(source.read_text()).body
            if isinstance(node, jinja2.nodes.Extends)
            and isinstance(node.template, jinja2.nodes.Const)
        ]
        if not extends:
            break
        current = str(extends[0])
        chain.append(current)
    return chain


def _is_root_route(decorator: ast.expr) -> bool:
    """Return whether one function decorator declares the GET / route."""
    if not isinstance(decorator, ast.Call):
        return False
    function = decorator.func
    if not isinstance(function, ast.Attribute) or function.attr != "get":
        return False
    for value in (
        *decorator.args,
        *(keyword.value for keyword in decorator.keywords),
    ):
        if isinstance(value, ast.Constant) and value.value == "/":
            return True
    return False


def _called_names(statements) -> set[str]:
    """Return the plain function names called in one statement list."""
    names: set[str] = set()
    pending = list(statements)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            names.add(node.func.id)
        pending.extend(ast.iter_child_nodes(node))
    return names


def _add_api_route_endpoints(module: ast.Module) -> set[str]:
    """Return the function names passed as handlers to add_api_route for /."""
    names: set[str] = set()
    for node in ast.walk(module):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = (
            func.id
            if isinstance(func, ast.Name)
            else (func.attr if isinstance(func, ast.Attribute) else None)
        )
        if name != "add_api_route":
            continue
        values = list(node.args) + [
            keyword.value for keyword in node.keywords if keyword.arg == "path"
        ]
        if not any(
            isinstance(value, ast.Constant) and value.value == "/"
            for value in values
        ):
            continue
        endpoints = (
            ([node.args[1]] if len(node.args) > 1 else [])
            + [
                keyword.value
                for keyword in node.keywords
                if keyword.arg == "endpoint"
            ]
        )
        for endpoint in endpoints:
            if isinstance(endpoint, ast.Name):
                names.add(endpoint.id)
    return names


def _served_template_names() -> set[str]:
    """Return the templates reachable from the GET / route handlers."""
    names: set[str] = set()
    for source in sorted(WORKSPACE_PATH.rglob("*.py")):
        relative = source.relative_to(WORKSPACE_PATH)
        if any(part.startswith(".") for part in relative.parts):
            continue
        module = ast.parse(source.read_text())
        functions = {
            node.name: node
            for node in module.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        strings = {
            node.targets[0].id: node.value.value
            for node in module.body
            if isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        }
        roots = {
            name
            for name, function in functions.items()
            if any(_is_root_route(item) for item in function.decorator_list)
        } | _add_api_route_endpoints(module)
        pending = [name for name in roots if name in functions]
        reached: set[str] = set()
        while pending:
            name = pending.pop()
            if name in reached:
                continue
            reached.add(name)
            pending.extend(
                child
                for child in _called_names(functions[name].body)
                if child in functions and child not in reached
            )
        for name in reached:
            for node in ast.walk(functions[name]):
                if not isinstance(node, ast.Call):
                    continue
                callee = node.func
                if isinstance(callee, ast.Attribute):
                    call_name = callee.attr
                elif isinstance(callee, ast.Name):
                    call_name = callee.id
                else:
                    continue
                if call_name != "TemplateResponse":
                    continue
                for value in (
                    *node.args,
                    *(keyword.value for keyword in node.keywords),
                ):
                    text = None
                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                        text = value.value
                    elif isinstance(value, ast.Name):
                        text = strings.get(value.id)
                    if text is not None and text.endswith(".html"):
                        names.add(text)
    return names


def _title_default_text(nodes) -> str | None:
    """Return static text from title AST nodes without rendering the template."""
    parts: list[str] = []
    for item in nodes:
        if isinstance(item, jinja2.nodes.Block):
            inner = _title_default_text(item.body)
        elif isinstance(item, jinja2.nodes.Output):
            inner = _title_default_text(item.nodes)
        elif isinstance(item, jinja2.nodes.TemplateData):
            inner = item.data if isinstance(item.data, str) else None
        elif isinstance(item, jinja2.nodes.Const) and isinstance(item.value, str):
            inner = item.value
        elif (
            isinstance(item, jinja2.nodes.Filter)
            and item.name == "default"
            and len(item.args) == 1
            and not item.kwargs
            and isinstance(item.args[0], jinja2.nodes.Const)
            and isinstance(item.args[0].value, str)
        ):
            inner = item.args[0].value
        else:
            return None
        if inner is None:
            return None
        parts.append(inner)
    return "".join(parts)


def _layout_title_default() -> str | None:
    """Return the static default title in the layout, without rendering it."""
    source = WORKSPACE_PATH / "templates" / LAYOUT_TEMPLATE
    if not source.is_file():
        return None
    match = re.search(r"<title[^>]*>(.*?)</title>", source.read_text(), re.DOTALL)
    if match is None:
        return None
    try:
        parsed = jinja2.Environment().parse(match.group(1))
    except jinja2.TemplateSyntaxError:
        return None
    default = _title_default_text(parsed.body)
    return None if default is None else " ".join(default.split())


def _openapi_document() -> dict:
    """Return the FastAPI OpenAPI document from the HTTP application."""
    response = client.get("/openapi.json")
    assert response.status_code == 200
    document = json.loads(response.text)
    assert isinstance(document, dict)
    return document


BOOTSTRAP_ASSET_FILES = {
    "css": re.compile(r"^bootstrap(?:\.min)?\.css$"),
    "js": re.compile(r"^bootstrap(?:\.bundle)?(?:\.min)?\.js$"),
}
"""The file names that the Bootstrap distribution ships, per asset kind."""

BOOTSTRAP_RELEASE_VERSION = r"(?P<major>5)\.\d+\.\d+(?:-(?:alpha|beta)\d+)?"
"""One pinned Bootstrap 5 release version in a CDN distribution path."""

BOOTSTRAP_RANGE_VERSION = (
    r"(?P<major>5)(?:\.\d+(?:\.\d+(?:-(?:alpha|beta)\d+)?)?)?"
)
"""One Bootstrap 5 version form that jsDelivr resolves to a release."""

BOOTSTRAP_CDN_PATHS = {
    "cdn.jsdelivr.net": re.compile(
        r"^/npm/bootstrap(?:@|/)"
        + BOOTSTRAP_RANGE_VERSION
        + r"/(?:dist/)?(?P<kind>css|js)/(?P<file>[^/]+)$"
    ),
    "cdnjs.cloudflare.com": re.compile(
        r"^/ajax/libs/bootstrap/"
        + BOOTSTRAP_RELEASE_VERSION
        + r"/(?P<kind>css|js)/(?P<file>[^/]+)$"
    ),
    "stackpath.bootstrapcdn.com": re.compile(
        r"^/bootstrap/"
        + BOOTSTRAP_RELEASE_VERSION
        + r"/(?P<kind>css|js)/(?P<file>[^/]+)$"
    ),
    "maxcdn.bootstrapcdn.com": re.compile(
        r"^/bootstrap/"
        + BOOTSTRAP_RELEASE_VERSION
        + r"/(?P<kind>css|js)/(?P<file>[^/]+)$"
    ),
}
"""The official CDN hosts and the path that holds one Bootstrap distribution."""


def _bootstrap_asset_major(href, kind) -> int | None:
    """Return the Bootstrap major version of one official CDN asset, or None.

    The host, the distribution path, the version, and the file name must all
    name a file that the Bootstrap distribution ships, so a made-up host, path,
    or file cannot stand in for the Bootstrap 5 assets.
    """
    if not href:
        return None
    parts = urlsplit(href)
    pattern = BOOTSTRAP_CDN_PATHS.get((parts.hostname or "").casefold())
    if parts.scheme != "https" or pattern is None:
        return None
    match = pattern.match(parts.path)
    if match is None or match.group("kind") != kind:
        return None
    if BOOTSTRAP_ASSET_FILES[kind].match(match.group("file")) is None:
        return None
    return int(match.group("major"))
