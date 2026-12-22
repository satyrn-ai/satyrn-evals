"""Shared fixtures for the phased acceptance checks.

Extracted from agentclinic-repair-depth-3/overlay/test_acceptance.py so
that phase 1 is independently collectable: that module imports `models`
at load, and collection imports before selection, so a phase-1 workspace
with no models.py fails at import for every selector.

Nothing here touches models. Four checks in the sibling test modules are
copied from the source, with the rendered-tagline difference; the remaining
checks are authored for instruction.md.
"""

import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import jinja2

# Import order is part of the contract. The harness runs this module with a
# safe path, so the workspace is not an import root, and every trusted module
# loads before the workspace path is added.
from starlette.testclient import TestClient
from turbohtml import Doctype

WORKSPACE = os.environ.get("SATYRN_VERIFIER_WORKSPACE")
if not WORKSPACE:
    raise RuntimeError("The harness sets no SATYRN_VERIFIER_WORKSPACE")
sys.path.insert(0, WORKSPACE)

from app import app

client = TestClient(app)
client.__enter__()  # run FastAPI lifespan/startup before any snapshot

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


def _render_template(name):
    """Return one template rendered with no context, so its defaults show."""
    environment = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(WORKSPACE_PATH / "templates"))
    )
    return environment.get_template(name).render()


def _served_templates(path):
    """Return one served response and the templates that rendering it evaluated.

    The hook records template rendering, not template lookup. A page that only
    loads a template and returns inline HTML records nothing. A page that
    Jinja2 renders names its entry template, and the layout check traces that
    template's inheritance chain.
    """
    recorded = []
    original_render = jinja2.Template.render

    def recording_render(self, *args, **kwargs):
        if self.name is not None:
            recorded.append(self.name)
        return original_render(self, *args, **kwargs)

    jinja2.Template.render = recording_render
    try:
        response = client.get(path)
    finally:
        jinja2.Template.render = original_render
    return response.text, recorded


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
