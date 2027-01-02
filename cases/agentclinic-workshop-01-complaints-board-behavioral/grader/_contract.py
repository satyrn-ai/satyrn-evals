"""Shared trusted observations and fixtures for the acceptance checks."""

import json
import math
import os
import re
import time
from datetime import datetime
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

TAGLINE = "Come in. Sit down. Tell us about your human."
DATE_PATTERN = re.compile(
    r"\b\d{4}[-/.]\d{1,2}[-/.]\d{1,2}(?!\d)"
    r"|\b\d{1,2}[-/.]\d{1,2}[-/.]\d{4}(?!\d)"
    r"|\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?"
    r"|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?"
    r"|Dec(?:ember)?)\.?\s+\d{1,2},?\s+\d{4}(?!\d)"
    r"|\b\d{1,2}\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May"
    r"|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?"
    r"|Nov(?:ember)?|Dec(?:ember)?)\.?\s+\d{4}(?!\d)",
    re.IGNORECASE,
)
_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y.%m.%d",
    "%m-%d-%Y",
    "%d-%m-%Y",
    "%m/%d/%Y",
    "%d/%m/%Y",
    "%m.%d.%Y",
    "%d.%m.%Y",
    "%b %d %Y",
    "%B %d %Y",
    "%d %b %Y",
    "%d %B %Y",
)


def _normalized_text(element):
    return " ".join(element.text.split())


def _date_matches(card_text, timestamp):
    """Return whether card text shows the full date of the seed timestamp."""
    expected = (timestamp.year, timestamp.month, timestamp.day)
    for match in DATE_PATTERN.finditer(card_text):
        raw = re.sub(r"(?<=[A-Za-z])\.(?=\s)", "", match.group(0)).replace(",", "")
        for date_format in _DATE_FORMATS:
            try:
                value = datetime.strptime(raw, date_format)
            except ValueError:
                continue
            if (value.year, value.month, value.day) == expected:
                return True
    return False


def _has_html5_doctype(document):
    return any(
        isinstance(node, Doctype) and node.name.casefold() == "html"
        for node in document.children
    )


def _error_text(error):
    if isinstance(error, dict):
        return f"{error.get('type', 'Error')}: {error.get('message', error)}"
    return str(error)


def _validate_seed_group(result):
    group = result.get("seeds")
    assert isinstance(group, dict), "The application probe has no seed observations"
    if group.get("error") is not None:
        return
    assert isinstance(group.get("is_list"), bool), (
        "The application probe supplied an invalid seed is_list observation"
    )
    length = group.get("length")
    assert (
        isinstance(length, int) and not isinstance(length, bool) and length >= 0
    ), "The application probe supplied an invalid seed length observation"
    items = group.get("items")
    assert isinstance(items, list), "The application probe supplied invalid seed items"
    assert len(items) == length, (
        "The application probe seed length does not match its items"
    )


def _probe_observations():
    result_path = os.environ.get("SATYRN_PROBE_RESULT")
    assert result_path, "The application probe result path is absent"
    path = Path(result_path)
    assert path.is_file(), "The application probe result is absent"
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise AssertionError(
            f"The application probe result is not readable: {error}"
        ) from error
    assert isinstance(result, dict), "The application probe result is not an object"
    assert result.get("schema_version") == 1, (
        "The application probe result has an unsupported schema version"
    )
    assert result.get("import_error") is None, (
        "The application probe could not import models.py: "
        + _error_text(result.get("import_error"))
    )
    _validate_seed_group(result)
    return result


def _probe_group(name):
    result = _probe_observations()
    group = result.get(name)
    assert isinstance(group, dict), f"The application probe has no {name} observations"
    assert group.get("error") is None, (
        f"The application probe {name} operation failed: "
        + _error_text(group.get("error"))
    )
    return group


def _constructions(name):
    group = _probe_group(name)
    observations = group.get("observations")
    assert isinstance(observations, list) and len(observations) == 2, (
        f"The application probe supplied {name} observations other than two objects"
    )
    for observation in observations:
        assert isinstance(observation, dict), (
            f"The application probe supplied an invalid {name} observation"
        )
        assert observation.get("error") is None, (
            f"The application probe could not read a {name} object: "
            + _error_text(observation.get("error"))
        )
    return observations


def _observed_datetime(observation):
    timestamp = observation.get("timestamp")
    assert isinstance(timestamp, dict), (
        "The application probe supplied no timestamp observation"
    )
    iso = timestamp.get("iso")
    assert isinstance(iso, str), "The application probe supplied no timestamp ISO value"
    try:
        return datetime.fromisoformat(iso)
    except ValueError as error:
        raise AssertionError(
            f"The application probe supplied an invalid timestamp ISO value: {iso}"
        ) from error


def _timestamp_value(observation):
    timestamp = observation.get("timestamp")
    assert isinstance(timestamp, dict), (
        "The application probe supplied no timestamp observation"
    )
    assert timestamp.get("errors") == [], (
        "The application probe timestamp operation failed: "
        + _error_text(timestamp.get("errors"))
    )
    assert timestamp.get("module") == "datetime" and timestamp.get("type") == (
        "datetime"
    ), "A complaint timestamp is not a datetime"
    offset = timestamp.get("utc_offset_seconds")
    assert (
        isinstance(offset, (int, float))
        and not isinstance(offset, bool)
        and math.isfinite(offset)
    ), "A complaint timestamp has no non-null UTC offset"
    value = _observed_datetime(observation)
    assert value.utcoffset() is not None, "A complaint timestamp is timezone-naive"
    return value


def _seed_group():
    group = _probe_group("seeds")
    items = group.get("items")
    assert isinstance(items, list), "The application probe supplied invalid seed items"
    return group, items


def _readable_seeds():
    _, items = _seed_group()
    return [
        item
        for item in items
        if isinstance(item, dict)
        and item.get("error") is None
        and item.get("agent_name_type") == "str"
        and item.get("text_type") == "str"
        and isinstance(item.get("agent_name"), str)
        and isinstance(item.get("text"), str)
    ]
