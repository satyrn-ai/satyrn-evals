from __future__ import annotations

import json
import unittest
from pathlib import Path

from jsonschema import ValidationError

from tests.schema_helpers import validate_record


class RetainedPublicSchemaTests(unittest.TestCase):
    def test_schema_two_rejects_retained_version_one_records(self) -> None:
        evidence = Path(__file__).parents[1] / "evidence"
        for name in ("custom-result.json", "pydantic-result.json", "harbor-result.json"):
            with self.subTest(record=name):
                with self.assertRaises(ValidationError):
                    validate_record(json.loads((evidence / name).read_text()))


if __name__ == "__main__":
    unittest.main()
