"""Deterministic OpenAPI parsing and compatibility analysis."""
from typing import Any

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head", "trace"}

def parse_spec(document: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(document, dict):
        raise ValueError("OpenAPI document must be a JSON/YAML object")
    version = str(document.get("openapi") or document.get("swagger") or "")
    if not version.startswith(("3.", "2.")):
        raise ValueError("Only OpenAPI 3.x and Swagger 2.x specifications are supported")
    paths = document.get("paths")
    if not isinstance(paths, dict):
        raise ValueError("Specification must contain a paths object")
    operations = {}
    for path, item in paths.items():
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method.lower() in HTTP_METHODS and isinstance(operation, dict):
                key = f"{method.upper()} {path}"
                operations[key] = {"method": method.upper(), "path": path, "operation": operation}
    return {"title": document.get("info", {}).get("title", "Untitled API"),
            "version": document.get("info", {}).get("version", version), "format_version": version,
            "operations": operations, "raw": document}

def _schema_properties(schema: dict[str, Any]) -> dict[str, Any]:
    return schema.get("properties", {}) if isinstance(schema, dict) else {}

def _response_schema(op: dict[str, Any]) -> dict[str, Any]:
    responses = op.get("responses", {})
    for code in ("200", "201", "default"):
        response = responses.get(code, {})
        content = response.get("content", {})
        if content:
            return next(iter(content.values())).get("schema", {})
        if "schema" in response:  # Swagger 2
            return response["schema"]
    return {}

def _required_params(op: dict[str, Any]) -> set[str]:
    return {f"{p.get('in','query')}:{p.get('name')}" for p in op.get("parameters", []) if p.get("required")}

def analyze_changes(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    before, after = old["operations"], new["operations"]
    changes = []
    for key in sorted(before.keys() - after.keys()):
        changes.append({"severity":"critical","kind":"operation_removed","operation":key,
                        "message":f"Operation {key} was removed."})
    for key in sorted(before.keys() & after.keys()):
        a, b = before[key]["operation"], after[key]["operation"]
        added_required = _required_params(b) - _required_params(a)
        for param in sorted(added_required):
            changes.append({"severity":"high","kind":"required_parameter_added","operation":key,
                            "message":f"New required parameter {param} may break existing clients."})
        old_props, new_props = _schema_properties(_response_schema(a)), _schema_properties(_response_schema(b))
        for prop in sorted(old_props.keys() - new_props.keys()):
            changes.append({"severity":"high","kind":"response_property_removed","operation":key,
                            "message":f"Response property '{prop}' was removed."})
        for prop in sorted(old_props.keys() & new_props.keys()):
            t1, t2 = old_props[prop].get("type"), new_props[prop].get("type")
            if t1 and t2 and t1 != t2:
                changes.append({"severity":"high","kind":"response_type_changed","operation":key,
                                "message":f"Response property '{prop}' changed type from {t1} to {t2}."})
    return {"summary":{"breaking":len(changes),"removed_operations":sum(c["kind"]=="operation_removed" for c in changes),
                       "operations_before":len(before),"operations_after":len(after)},
            "changes":changes,"compatible":len(changes)==0}
