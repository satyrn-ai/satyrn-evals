"""Convert one Pi JSONL session into a sanitized recorded-session input."""

from __future__ import annotations

import ipaddress
import json
import re
from typing import TYPE_CHECKING

from satyrn_evals.cases.model import Provenance
from satyrn_evals.runtime.recorded_session import (
    RecordedSessionError,
    RecordedSessionMetadata,
    write_recorded_session,
)

if TYPE_CHECKING:
    from pathlib import Path

_SCHEMA_VERSION: int = 1
_PLACEHOLDER_HOME: str = "<home-path>"
_PLACEHOLDER_EMAIL: str = "<email>"
_PLACEHOLDER_IP: str = "<ip-address>"
_PLACEHOLDER_CREDENTIAL: str = "<credential>"

_KNOWN_PATTERNS: frozenset[str] = frozenset(
    ("credential", "home-path", "email", "ip-address")
)

_HOME_PATH_RE = re.compile(
    r"(?<![\w.-])(?:"
    r"/Users/[^/\s\"'`<>]+"
    r"|/home/[^/\s\"'`<>]+"
    r"|[A-Za-z]:\\Users\\[^\\\s\"'`<>]+"
    r"|/root(?=$|[/\s\"'`<>])"
    r")"
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_IPV4_OCTET = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
_IPV4_RE = re.compile(
    rf"(?<![\d.])(?:{_IPV4_OCTET})"
    rf"(?:\.{_IPV4_OCTET}){{3}}(?!\d|\.\d)"
)
_IPV6_CANDIDATE_RE = re.compile(
    r"(?<![\w:])(?=[0-9A-Fa-f:]*:)[0-9A-Fa-f:]{2,}(?![\w:])"
)

_CREDENTIAL_KEY = (
    r"api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|"
    r"secret|password|passwd|token"
)

_PEM_PATTERN = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?"
    r"-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.DOTALL,
)
_BEARER_PATTERN = re.compile(r"(?i)\b(Bearer)\s+[A-Za-z0-9._~+/=-]{10,}")
_QUOTED_DOUBLE_PATTERN = re.compile(
    rf'(?i)("(?:{_CREDENTIAL_KEY})"\s*:\s*")(?!{_PLACEHOLDER_CREDENTIAL})'
    r'((?:\\.|[^"\\])*)(")'
)
_QUOTED_SINGLE_PATTERN = re.compile(
    rf"(?i)('(?:{_CREDENTIAL_KEY})'\s*:\s*')(?!{_PLACEHOLDER_CREDENTIAL})"
    r"((?:\\.|[^'\\])*)(')"
)
_QUOTED_KEY_PATTERN = re.compile(rf"(?i)([\"'])(?:{_CREDENTIAL_KEY})\1\s*:\s*([\"']?)")
_ASSIGNMENT_PATTERN = re.compile(
    rf"(?i)\b(?:{_CREDENTIAL_KEY})\b"
    r"(\s*[:=]\s*)(['\"]?)(?!<credential>)([^\s'\",;]+)\3"
)
_ENV_ASSIGNMENT_PATTERN = re.compile(
    r"(?i)\b([A-Z0-9_]*(?:API_KEY|TOKEN|SECRET|PASSWORD|PASSWD)[A-Z0-9_]*)"
    r"\s*=\s*(?!<credential>)[^\s'\"`]+"
)

_CREDENTIAL_REPLACEMENTS: tuple[tuple[re.Pattern[str], str | None], ...] = (
    (_PEM_PATTERN, _PLACEHOLDER_CREDENTIAL),
    (_BEARER_PATTERN, rf"\1 {_PLACEHOLDER_CREDENTIAL}"),
    (_QUOTED_DOUBLE_PATTERN, rf"\1{_PLACEHOLDER_CREDENTIAL}\3"),
    (_QUOTED_SINGLE_PATTERN, rf"\1{_PLACEHOLDER_CREDENTIAL}\3"),
    (_ASSIGNMENT_PATTERN, None),
    (_ENV_ASSIGNMENT_PATTERN, None),
    (re.compile(r"\b(?:sk|rk)-[A-Za-z0-9_-]{16,}\b"), _PLACEHOLDER_CREDENTIAL),
    (
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
        _PLACEHOLDER_CREDENTIAL,
    ),
    (
        re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
        _PLACEHOLDER_CREDENTIAL,
    ),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), _PLACEHOLDER_CREDENTIAL),
    (
        re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
        _PLACEHOLDER_CREDENTIAL,
    ),
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
        _PLACEHOLDER_CREDENTIAL,
    ),
)

ASSIGNMENT_PATTERN: re.Pattern[str] = _ASSIGNMENT_PATTERN
ENV_ASSIGNMENT_PATTERN: re.Pattern[str] = _ENV_ASSIGNMENT_PATTERN


class PiSessionError(ValueError):
    """A Pi session cannot be converted into a sanitized case input."""


def _load_patterns(provenance_path: Path) -> tuple[str, ...]:
    try:
        raw = json.loads(provenance_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PiSessionError(f"Cannot read provenance: {error}") from error
    try:
        provenance = Provenance.model_validate(raw)
    except Exception as error:
        raise PiSessionError(f"Malformed provenance: {error}") from error
    unknown = sorted(set(provenance.redaction.patterns) - _KNOWN_PATTERNS)
    if unknown:
        raise PiSessionError("Unsupported redaction pattern: " + ", ".join(unknown))
    return provenance.redaction.patterns


def _extract_prompts(  # noqa: C901, PLR0912 - one parser over the Pi record shape
    source: Path,
) -> tuple[str, ...]:
    try:
        text = source.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise PiSessionError(f"Cannot read Pi session: {error}") from error
    prompts: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as error:
            raise PiSessionError(
                f"Malformed JSON on Pi session line {number}: {error.msg}"
            ) from error
        if not isinstance(record, dict):
            raise PiSessionError(f"Pi session line {number} is not a JSON object")
        kind = record.get("type")
        if not isinstance(kind, str):
            raise PiSessionError(f"Pi session line {number} has no string type")
        if kind != "message":
            continue
        message = record.get("message")
        if not isinstance(message, dict):
            raise PiSessionError(f"Pi message on line {number} is not a JSON object")
        role = message.get("role")
        if not isinstance(role, str):
            raise PiSessionError(f"Pi message on line {number} has no string role")
        if role != "user":
            continue
        content = message.get("content")
        if isinstance(content, str):
            prompt = content
        elif isinstance(content, list):
            parts: list[str] = []
            for block in content:
                if (
                    not isinstance(block, dict)
                    or block.get("type") != "text"
                    or not isinstance(block.get("text"), str)
                ):
                    raise PiSessionError(
                        f"Unsupported user content block on line {number}"
                    )
                parts.append(block["text"])
            prompt = "\n".join(parts)
        else:
            raise PiSessionError(
                f"Pi user content on line {number} must be a string or list"
            )
        if prompt.strip():
            prompts.append(prompt)
    if not prompts:
        raise PiSessionError("The Pi session contains no user prompts")
    return tuple(prompts)


def _replace_ipv6(match: re.Match[str]) -> str:
    value = match.group(0)
    try:
        ipaddress.IPv6Address(value)
    except ValueError:
        return value
    return _PLACEHOLDER_IP


def _ip_matches(text: str) -> bool:
    if _IPV4_RE.search(text):
        return True
    return any(
        _replace_ipv6(match) != match.group(0)
        for match in _IPV6_CANDIDATE_RE.finditer(text)
    )


def _has_credential(text: str) -> bool:
    if any(pattern.search(text) for pattern, _ in _CREDENTIAL_REPLACEMENTS):
        return True
    return any(
        not text.startswith(_PLACEHOLDER_CREDENTIAL, match.end())
        for match in _QUOTED_KEY_PATTERN.finditer(text)
    )


def _redact_credentials(text: str) -> str:
    result = ENV_ASSIGNMENT_PATTERN.sub(
        lambda match: f"{match.group(1)}=<credential>", text
    )
    result = ASSIGNMENT_PATTERN.sub(
        lambda match: (
            f"{match.group(1)}{match.group(2)}"
            f"{match.group(3)}<credential>{match.group(3)}"
        ),
        result,
    )
    for pattern, replacement in _CREDENTIAL_REPLACEMENTS:
        if replacement is None:
            continue
        result = pattern.sub(replacement, result)
    return result


def _sanitize(text: str, patterns: tuple[str, ...]) -> str:
    result = text
    if "home-path" in patterns:
        result = _HOME_PATH_RE.sub(_PLACEHOLDER_HOME, result)
    if "email" in patterns:
        result = _EMAIL_RE.sub(_PLACEHOLDER_EMAIL, result)
    if "ip-address" in patterns:
        result = _IPV4_RE.sub(_PLACEHOLDER_IP, result)
        result = _IPV6_CANDIDATE_RE.sub(_replace_ipv6, result)
    if "credential" in patterns:
        result = _redact_credentials(result)
    remaining: list[str] = []
    if _has_credential(result):
        remaining.append("credential")
    if _HOME_PATH_RE.search(result):
        remaining.append("home path")
    if _EMAIL_RE.search(result):
        remaining.append("email")
    if _ip_matches(result):
        remaining.append("IP address")
    if remaining:
        raise PiSessionError("The Pi session still contains " + ", ".join(remaining))
    return result


def convert_pi_session(
    source: Path,
    fixture: Path,
    provenance: Path,
    destination: Path,
) -> RecordedSessionMetadata:
    """Convert one Pi JSONL session and copy its fixture into a case input."""
    if fixture.is_symlink():
        raise PiSessionError(f"Fixture path is a symbolic link: {fixture.name}")
    if not fixture.exists():
        raise PiSessionError(f"Fixture does not exist: {fixture.name}")
    patterns = _load_patterns(provenance)
    prompts = tuple(_sanitize(prompt, patterns) for prompt in _extract_prompts(source))
    try:
        return write_recorded_session(
            source,
            fixture,
            prompts,
            destination,
            schema_version=_SCHEMA_VERSION,
            source_name=source.name,
        )
    except RecordedSessionError as error:
        raise PiSessionError(str(error)) from error
