"""Observe the complaints model without making grading decisions."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any


def _type_name(value: Any) -> str:
    return type(value).__name__


def _json_value(value: Any) -> Any:
    try:
        json.dumps(value)
    except (TypeError, ValueError):
        return repr(value)
    return value


def _error(error: BaseException, operation: str | None = None) -> dict[str, str]:
    record = {"type": _type_name(error), "message": str(error)}
    if operation is not None:
        record["operation"] = operation
    return record


def _timestamp(value: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "module": type(value).__module__,
        "type": _type_name(value),
        "iso": None,
        "utc_offset_seconds": None,
        "tzinfo_type": _type_name(getattr(value, "tzinfo", None)),
        "errors": [],
    }
    try:
        record["iso"] = value.isoformat()
    except BaseException as error:
        record["errors"].append(_error(error, "isoformat"))
    try:
        offset = value.utcoffset()
        if offset is not None:
            record["utc_offset_seconds"] = offset.total_seconds()
    except BaseException as error:
        record["errors"].append(_error(error, "utcoffset"))
    return record


def _construction(models: Any, *, positional: bool) -> dict[str, Any]:
    try:
        complaint_type = models.Complaint
        if positional:
            first = complaint_type("probe-first", "First probe complaint.")
        else:
            first = complaint_type(
                agent_name="probe-first", text="First probe complaint."
            )
        time.sleep(0.001)
        if positional:
            second = complaint_type("probe-second", "Second probe complaint.")
        else:
            second = complaint_type(
                agent_name="probe-second", text="Second probe complaint."
            )
        complaints = [first, second]
        observations = []
        for complaint in complaints:
            record: dict[str, Any] = {"object_id": id(complaint), "error": None}
            for attribute in ("agent_name", "text"):
                try:
                    value = getattr(complaint, attribute)
                    record[attribute] = _json_value(value)
                    record[f"{attribute}_type"] = _type_name(value)
                except BaseException as error:
                    record["error"] = _error(error, attribute)
                    break
            try:
                timestamp = complaint.timestamp
            except BaseException as error:
                record["timestamp"] = {"errors": [_error(error, "timestamp")]}
            else:
                record["timestamp"] = _timestamp(timestamp)
            observations.append(record)
        return {"observations": observations, "error": None}
    except BaseException as error:
        return {"observations": [], "error": _error(error, "construction")}


def _seed(item: Any) -> dict[str, Any]:
    record: dict[str, Any] = {"error": None}
    for attribute in ("agent_name", "text"):
        try:
            value = getattr(item, attribute)
            record[attribute] = _json_value(value)
            record[f"{attribute}_type"] = _type_name(value)
        except BaseException as error:
            record["error"] = _error(error, attribute)
            return record
    try:
        record["timestamp"] = _timestamp(item.timestamp)
    except BaseException as error:
        record["error"] = _error(error, "timestamp")
    return record


def _seeds(models: Any) -> dict[str, Any]:
    try:
        complaints = models.complaints
    except BaseException as error:
        return {
            "is_list": False,
            "length": None,
            "items": [],
            "error": _error(error, "complaints"),
        }
    record: dict[str, Any] = {
        "is_list": isinstance(complaints, list),
        "length": None,
        "items": [],
        "error": None,
    }
    try:
        record["length"] = len(complaints)
        record["items"] = [_seed(item) for item in complaints]
    except BaseException as error:
        record["error"] = _error(error, "iteration")
    return record


def main() -> None:
    result: dict[str, Any] = {
        "schema_version": 1,
        "positional": {"observations": [], "error": None},
        "timestamp": {"observations": [], "error": None},
        "seeds": {"is_list": False, "length": None, "items": [], "error": None},
    }
    try:
        sys.path.insert(0, str(Path.cwd()))
        import models
    except BaseException as error:
        result["import_error"] = _error(error, "import")
    else:
        result["positional"] = _construction(models, positional=True)
        result["timestamp"] = (
            result["positional"]
            if result["positional"]["error"] is None
            else _construction(models, positional=False)
        )
        result["seeds"] = _seeds(models)
    destination = Path(os.environ["SATYRN_PROBE_RESULT"])
    destination.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
