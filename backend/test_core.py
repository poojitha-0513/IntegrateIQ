from backend.analyzer import parse_spec, analyze_changes
from backend.services import dependency_impact


def spec(required=False, include_get=True):
    paths = {}
    if include_get:
        paths["/users"] = {
            "get": {
                "parameters": [
                    {"name": "tenant", "in": "header", "required": required}
                ],
                "responses": {
                    "200": {
                        "description": "ok",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "id": {"type": "string"},
                                        "name": {"type": "string"},
                                    },
                                }
                            }
                        },
                    }
                },
            }
        }
    return parse_spec({
        "openapi": "3.0.0",
        "info": {"title": "Demo", "version": "1"},
        "paths": paths,
    })


def test_detects_new_required_parameter():
    result = analyze_changes(spec(), spec(required=True))
    assert any(change["kind"] == "required_parameter_added" for change in result["changes"])


def test_detects_removed_operation():
    result = analyze_changes(spec(), spec(include_get=False))
    assert result["summary"]["removed_operations"] == 1


def test_dependency_impact_transitive():
    edges = [
        {"provider": "billing", "consumer": "orders"},
        {"provider": "orders", "consumer": "portal"},
    ]
    assert dependency_impact(edges, "billing") == ["orders", "portal"]
