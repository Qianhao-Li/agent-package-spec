"""JSON Schema loading and validation."""

from __future__ import annotations

import json
from functools import lru_cache
from importlib.resources import files
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from agentpkg.errors import SchemaValidationError


@lru_cache(maxsize=4)
def _validator(schema_name: str) -> Draft202012Validator:
    schema_path = files("agentpkg").joinpath("schemas", schema_name)
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


def _validate(value: Any, schema_name: str, label: str) -> None:
    errors = sorted(_validator(schema_name).iter_errors(value), key=lambda item: list(item.path))
    if not errors:
        return
    first = errors[0]
    location = ".".join(str(part) for part in first.absolute_path) or "<root>"
    raise SchemaValidationError(f"{label} schema error at {location}: {first.message}")


def validate_manifest_schema(manifest: Any) -> None:
    _validate(manifest, "package.schema.json", "agent-package.json")


def validate_event_schema(event: Any, *, line_number: int) -> None:
    _validate(event, "event.schema.json", f"event line {line_number}")


def validate_named_schema(value: Any, schema_name: str, *, label: str) -> None:
    _validate(value, schema_name, label)
