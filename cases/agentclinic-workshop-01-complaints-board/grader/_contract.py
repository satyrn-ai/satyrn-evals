"""Shared trusted fixtures for the complaints-board acceptance checks."""

import importlib.util
import os
import re
import sys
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
            base_url=base_url, timeout=10.0, follow_redirects=False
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
DATE_PATTERN = re.compile(
    r"\b(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2}(?!\d)"
    r"|\b\d{1,2}[-/.]\d{1,2}[-/.](?:19|20)\d{2}(?!\d)"
    r"|\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?"
    r"|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?"
    r"|Dec(?:ember)?)\.?\s+\d{1,2},?\s+(?:19|20)\d{2}(?!\d)"
    r"|\b\d{1,2}\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May"
    r"|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?"
    r"|Nov(?:ember)?|Dec(?:ember)?)\.?\s+(?:19|20)\d{2}(?!\d)",
    re.IGNORECASE,
)
_MONTH_NAMES = (
    "jan",
    "feb",
    "mar",
    "apr",
    "may",
    "jun",
    "jul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
)


def _normalized_text(element):
    return " ".join(element.text.split())


def _has_html5_doctype(document):
    return any(
        isinstance(node, Doctype) and node.name.casefold() == "html"
        for node in document.children
    )


def load_models():
    """Import the workspace models.py in an isolated module name."""
    source = WORKSPACE_PATH / "models.py"
    if not source.is_file():
        raise AssertionError("The workspace has no models.py")
    workspace = str(WORKSPACE_PATH)
    if workspace not in sys.path:
        sys.path.insert(0, workspace)
    spec = importlib.util.spec_from_file_location("agentclinic_models", source)
    if spec is None or spec.loader is None:
        raise AssertionError("Cannot load models.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["agentclinic_models"] = module
    spec.loader.exec_module(module)
    return module


def complaint_class(module):
    """Return the Complaint class from models.py."""
    complaint = getattr(module, "Complaint", None)
    if not isinstance(complaint, type):
        raise AssertionError("models.py has no Complaint class")
    return complaint


def complaint_seeds(module):
    """Return the runtime modules complaints list."""
    complaints = getattr(module, "complaints", None)
    if not isinstance(complaints, list):
        raise AssertionError("models.complaints must be a module-level list")
    return complaints


def complaint_values(complaint):
    """Return one complaint agent name, text, and timestamp."""
    agent_name = getattr(complaint, "agent_name", None)
    text = getattr(complaint, "text", None)
    timestamp = getattr(complaint, "timestamp", None)
    if not isinstance(agent_name, str) or not isinstance(text, str):
        raise AssertionError("Each complaint needs string agent_name and text")
    if timestamp is None:
        raise AssertionError("Each complaint needs a timestamp")
    return agent_name, text, timestamp


def date_matches(card_text, timestamp):
    """Return whether a card shows the year, month, and day of its timestamp."""
    year = str(timestamp.year)
    month = int(timestamp.month)
    day = int(timestamp.day)
    month_name = _MONTH_NAMES[month - 1]
    for match in DATE_PATTERN.finditer(card_text):
        raw = match.group(0)
        if year not in raw:
            continue
        if re.search(
            rf"(?<!\d)0?{month}[-/.]0?{day}(?!\d)|(?<!\d)0?{day}[-/.]0?{month}(?!\d)",
            raw,
        ):
            return True
        if month_name in raw.lower() and re.search(rf"(?<!\d)0?{day}(?!\d)", raw):
            return True
    return False
