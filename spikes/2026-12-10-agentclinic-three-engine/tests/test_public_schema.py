from __future__ import annotations

import json
import unittest
from pathlib import Path

from tests.schema_helpers import validate_record


class RetainedPublicSchemaTests(unittest.TestCase):
    def test_all_retained_records_validate(self) -> None:
        evidence = Path(__file__).parents[1] / "evidence"
        for name in ("custom-result.json", "pydantic-result.json", "harbor-result.json"):
            with self.subTest(record=name):
                validate_record(json.loads((evidence / name).read_text()))


if __name__ == "__main__":
    unittest.main()
