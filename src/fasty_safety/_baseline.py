"""Compare the effective endpoint declarations in a reviewed JSON export."""

import json
from pathlib import Path
from typing import Literal, NotRequired, TypedDict

from fastapi import FastAPI

from .inspection import observed_models
from ._design_document import EndpointDeclaration, endpoint_document
from .design import Design, EndpointSpecs, endpoint_specs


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


class ModelDelta(AccessChange):
    field: str
    fields_equal: NotRequired[bool]


def model_delta(before: object, after: object) -> list[ModelDelta]:
    """Describe a single registered contract without repeating unchanged models."""
    if not isinstance(before, list) or not isinstance(after, list):
        raise ValueError("Expected observed_models arrays")
    if len(before) != 1 or len(after) != 1:
        return [{"field": "route_count", "before": len(before), "after": len(after)}] if len(before) != len(after) else []
    old, new = before[0], after[0]
    if not isinstance(old, dict) or not isinstance(new, dict):
        raise ValueError("Expected registered model objects")
    changes: list[ModelDelta] = []
    for kind, index in (("request_models", "request_fields"), ("response_model", "response_fields")):
        left, right = old.get(kind), new.get(kind)
        a, b = old.get(index, {}), new.get(index, {})
        if not isinstance(a, dict) or not isinstance(b, dict):
            raise ValueError("Expected model field maps")
        if left != right:
            delta: ModelDelta = {"field": kind, "before": left, "after": right}
            # Pair only a unique root model. Never equate two absent field inventories.
            source = left[0] if isinstance(left, list) and len(left) == 1 else left
            target = right[0] if isinstance(right, list) and len(right) == 1 else right
            if (isinstance(source, str) and isinstance(target, str) and source in a and target in b
                    and target not in a and source not in b):
                a = dict(a)
                a[target] = a.pop(source)
                delta["fields_equal"] = a == b
            changes.append(delta)
        for model in sorted(a.keys() | b.keys()):
            if model not in a or model not in b:
                changes.append({"field": index, "before": model if model in a else None,
                                "after": model if model in b else None})
                continue
            if a[model] == b[model]:
                continue
            if not all(isinstance(items, list) and all(isinstance(f, dict) and isinstance(f.get("name"), str)
                                                        for f in items) for items in (a[model], b[model])):
                raise ValueError("Invalid model field list")
            previous = {f["name"]: f for f in a[model]}
            current = {f["name"]: f for f in b[model]}
            prefix = f"{index}.{model}"
            if list(previous) != list(current) and previous.keys() == current.keys():
                changes.append({"field": f"{prefix}.order", "before": list(previous), "after": list(current)})
            for name in sorted(previous.keys() | current.keys()):
                if name not in previous or name not in current:
                    changes.append({"field": f"{prefix}.{name}", "before": previous.get(name),
                                    "after": current.get(name)})
                    continue
                for attr in sorted(previous[name].keys() | current[name].keys()):
                    start, end = previous[name].get(attr), current[name].get(attr)
                    if start != end:
                        changes.append({"field": f"{prefix}.{name}.{attr}", "before": start, "after": end})
    return changes


class DesignChange(TypedDict):
    model_delta: NotRequired[list[ModelDelta]]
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
    return _compare_specs(app, endpoint_specs(design), baseline)


def _compare_specs(app: FastAPI, current: EndpointSpecs, baseline: Path) -> list[DesignChange]:
    previous = _load_baseline(baseline)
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
                    change["model_delta"] = model_delta(before["observed_models"], after["observed_models"])
                    change["model_changes"] = {"before": before["observed_models"], "after": after["observed_models"]}
                if access:
                    change["access_changes"] = access
                changes.append(change)
    return changes
