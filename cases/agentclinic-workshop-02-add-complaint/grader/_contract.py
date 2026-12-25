"""Shared trusted fixtures for the complaints-board acceptance checks."""

import os
import sys
from pathlib import Path

from starlette.testclient import TestClient
from turbohtml import Doctype

WORKSPACE = os.environ.get("SATYRN_VERIFIER_WORKSPACE")
if not WORKSPACE:
    raise RuntimeError("The harness sets no SATYRN_VERIFIER_WORKSPACE")
sys.path.insert(0, WORKSPACE)

from app import app

client = TestClient(app)
client.__enter__()

WORKSPACE_PATH = Path(WORKSPACE)
TAGLINE = "Come in. Sit down. Tell us about your human."


def _normalized_text(element) -> str:
    return " ".join(
        part.strip() for part in element.strings if part.strip()
    )


def _has_html5_doctype(document) -> bool:
    return any(
        isinstance(node, Doctype) and node.name.casefold() == "html"
        for node in document.children
    )
