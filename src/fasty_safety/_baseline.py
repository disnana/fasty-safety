"""Compare the effective endpoint declarations in a reviewed JSON export."""

import json
from pathlib import Path
from typing import Literal, NotRequired, TypedDict

from fastapi import FastAPI

from .inspection import observed_models
from ._design_document import EndpointDeclaration, endpoint_document
from .design import Design, endpoint_specs


_ACCESS_FIELDS = {
    "auth", "auth_conflict", "dependencies", "checks", "authorization",
    "unmapped_authorization", "required_authorization_cases",
}


class AccessChange(TypedDict):
    before: object
    after: object


class TestTask(TypedDict):
    condition: str | None
    case_name: str | None
    reason: str


class DesignChange(TypedDict):
    next_tests: NotRequired[list[TestTask]]
    method: str
    path: str
    kind: Literal["added", "removed", "changed"]
    fields: list[str]
    model_changes: NotRequired[AccessChange]
    access_changes: NotRequired[dict[str, AccessChange]]


def _load_baseline(path: Path) -> dict[tuple[str, str], dict[str, object]]:
    document = json.loads(path.read_text(encoding="utf-8-sig"))
    if (not isinstance(document, dict) or type(document.get("schema_version")) is not int
            or document["schema_version"] != 1 or not isinstance(document.get("endpoints"), list)):
        raise ValueError("Expected a fasty-safety JSON design with schema_version 1")
    entries = {}
    for row in document["endpoints"]:
        if not isinstance(row, dict) or row.keys() - {"suggested_cases", "observed_models"} != EndpointDeclaration.__required_keys__:
            raise ValueError("Invalid endpoint fields in design baseline")
        method, route = row["method"], row["path"]
        if not isinstance(method, str) or not method or not isinstance(route, str) or not route.startswith("/"):
            raise ValueError("Invalid method or path in design baseline")
        if (method, route) in entries:
            raise ValueError(f"Duplicate endpoint in design baseline: {method} {route}")
        entries[method, route] = row
    return entries


def compare_design(app: FastAPI, design: Design, baseline: Path) -> list[DesignChange]:
    previous = _load_baseline(baseline)
    current = endpoint_specs(design)
    models = observed_models(app) if any("observed_models" in row for row in previous.values()) else {}
    changes: list[DesignChange] = []
    for method, path in sorted(previous.keys() | current.keys()):
        key = method, path
        if key not in previous:
            changes.append({"method": method, "path": path, "kind": "added", "fields": []})
        elif key not in current:
            changes.append({"method": method, "path": path, "kind": "removed", "fields": []})
        else:
            # JSON treats tuples as arrays. Preserve dependency order and distinguish bool from int.
            before = previous[key]
            after = dict(endpoint_document(current[key]))
            after.pop("suggested_cases", None)
            if "observed_models" in before:
                after["observed_models"] = models.get(key, [])
            # Equal routes dominate large comparisons. Normalize tuples once per route.
            if json.dumps({key: before[key] for key in after}, sort_keys=True) == json.dumps(after, sort_keys=True):
                continue
            fields = sorted(
                name for name, value in after.items()
                if json.dumps(before[name], sort_keys=True) != json.dumps(value, sort_keys=True)
            )
            if fields:
                change: DesignChange = {"method": method, "path": path, "kind": "changed", "fields": fields}
                access: dict[str, AccessChange] = {
                    field: {"before": before[field], "after": after[field]}
                    for field in fields if field in _ACCESS_FIELDS
                }
                if "observed_models" in fields:
                    change["model_changes"] = {"before": before["observed_models"], "after": after["observed_models"]}
                if access:
                    change["access_changes"] = access
                changes.append(change)
    return changes
