"""Shared fixtures for the phased acceptance checks.

Extracted from agentclinic-repair-depth-3/overlay/test_acceptance.py so
that phase 1 is independently collectable: that module imports `models`
at load, and collection imports before selection, so a phase-1 workspace
with no models.py fails at import for every selector.

Nothing here touches models. Assertion bodies in the sibling test modules
are copied verbatim from the source; only the module structure differs.
"""

import os
import re
import sys
from pathlib import Path

# Import order is part of the contract. The harness runs this module with a
# safe path, so the workspace is not an import root, and every trusted module
# loads before the workspace path is added.
import pytest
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
SEED_COMPLAINT = "Scope creep never ends."
FAVICON_URL = "https://www.python.org/static/favicon.ico"
WELCOME_MINIMUM_WORDS = 5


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


def _class_tokens(element) -> set[str]:
    return set((element.attr("class") or "").split())


def _bootstrap_asset_major(href) -> int | None:
    """Return the Bootstrap major version of one CDN asset URL, or None."""
    if not href or not href.startswith("https://"):
        return None
    if "bootstrap" not in href.casefold():
        return None
    match = re.search(r"bootstrap(?:@|/v?|%40)(\d+)", href, re.IGNORECASE)
    return int(match.group(1)) if match else None
