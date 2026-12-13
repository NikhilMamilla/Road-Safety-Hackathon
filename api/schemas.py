"""JSON Schemas for responses: the engine's frozen contract (docs/schema) plus the API's envelopes.

The contract stays single-sourced: OpenAPI response schemas are the docs/schema files themselves,
and the API's own envelopes (pagination, combined robustness view, jobs) are defined here around
them. The envelopes are proposed for docs/schema in docs/CHANGE_REQUESTS.md.
"""

from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path

import jsonschema

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "docs" / "schema"


@lru_cache
def contract(name: str) -> dict:
    return json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))


def openapi_schema(schema: dict) -> dict:
    """Copy without $schema/$id, which some OpenAPI tools reject inside components."""
    s = copy.deepcopy(schema)
    s.pop("$schema", None)
    s.pop("$id", None)
    return s


def conflict_item() -> dict:
    return contract("conflicts")["properties"]["conflicts"]["items"]


@lru_cache
def conflicts_page() -> dict:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "conflicts_page",
        "description": "Filtered, paginated conflicts. Items follow conflicts.schema.json.",
        "type": "object",
        "properties": {
            "schema_version": {"enum": ["1.0.0", "1.1.0"]},  # echoes the cut document; 1.1.0 is additive
            "site": {"type": "string"},
            "n_total": {"type": "integer", "description": "conflicts matching the filters"},
            "offset": {"type": "integer"},
            "limit": {"type": "integer"},
            "sort": {"type": "string"},
            "filters": {"type": "object"},
            "conflicts": {"type": "array", "items": conflict_item()},
        },
        "required": ["schema_version", "site", "n_total", "offset", "limit", "sort", "filters", "conflicts"],
        "additionalProperties": False,
    }


@lru_cache
def robustness() -> dict:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "robustness",
        "type": "object",
        "properties": {
            "site": {"type": "string"},
            "sensitivity": openapi_schema(contract("sensitivity")),
            "reliability": openapi_schema(contract("reliability")),
        },
        "required": ["site", "sensitivity", "reliability"],
        "additionalProperties": False,
    }


JOB = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "job",
    "type": "object",
    "properties": {
        "job_id": {"type": "string", "pattern": "^[0-9a-f]{32}$"},
        "status": {"enum": ["queued", "running", "done", "failed"]},
        "created_at": {"type": "string"},
        "finished_at": {"type": ["string", "null"]},
        "site": {"type": "string"},
        "input": {"type": "object"},
        "error": {"type": ["string", "null"]},
        "runtime_s": {"type": ["number", "null"]},
        "result": {"type": ["object", "null"], "description": "JSON bundle: one key per contract file"},
    },
    "required": ["job_id", "status", "created_at", "site", "input", "error"],
    "additionalProperties": False,
}


def validate(schema: dict, obj) -> None:
    jsonschema.validate(obj, schema, cls=jsonschema.Draft202012Validator)
