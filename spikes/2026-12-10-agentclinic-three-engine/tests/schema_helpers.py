import json
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA_PATH = (
    Path(__file__).parents[1] / "agentclinic/public-record.schema.json"
)
SCHEMA = json.loads(SCHEMA_PATH.read_text())
Draft202012Validator.check_schema(SCHEMA)


def validate_record(record: dict) -> None:
    Draft202012Validator(SCHEMA).validate(record)
