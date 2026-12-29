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


def _served_template_names() -> set[str]:
    """Return the templates whose own block text is in the served page."""
    page = " ".join(client.get("/").text.split())
    root = WORKSPACE_PATH / "templates"
    names = set()
    for path in root.rglob("*.html"):
        blocks = jinja2.Environment().parse(path.read_text()).find_all(
            jinja2.nodes.Block
        )
        pieces = [
            " ".join(data.data.split())
            for block in blocks
            for output in block.body
            if isinstance(output, jinja2.nodes.Output)
            for data in output.nodes
            if isinstance(data, jinja2.nodes.TemplateData) and data.data.strip()
        ]
        if pieces and all(piece in page for piece in pieces):
            names.add(path.relative_to(root).as_posix())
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
