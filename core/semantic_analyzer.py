"""
core/semantic_analyzer.py
Ontology-based semantic validation:
- Entity must be known
- Fields must belong to entity
- Type compatibility checks
- Reports unknowns to self-healing engine
"""
import json, os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

_ONTOLOGY_PATH = os.path.join(os.path.dirname(__file__), "..", "knowledge", "ontology.json")

def _load_ontology() -> dict:
    with open(_ONTOLOGY_PATH, encoding="utf-8") as f:
        return json.load(f)


def _infer_value_type(value) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        s = value.strip().lower()
        if s in ("true", "false"):
            return "boolean"
        if s == "null":
            return "null"
        try:
            int(value)
            return "integer"
        except ValueError:
            pass
        try:
            float(value)
            return "float"
        except ValueError:
            pass
        return "string"
    return "unknown"


def analyze_semantics(parsed_json: dict, self_healer=None) -> dict:
    """
    Validates the parsed JSON against the ontology.

    Returns:
    {
      "valid": bool,
      "entity_valid": bool,
      "field_results": [{field, valid, expected_type, actual_type, pii, error}],
      "warnings": [str],
      "errors": [str],
      "audit": [str],
      "unknown_entities": [str],
      "unknown_fields": [str]
    }
    """
    ontology = _load_ontology()
    entities = ontology.get("entities", {})
    valid_intents = ontology.get("valid_intents", [])
    valid_actions = ontology.get("valid_actions", [])
    type_compat   = ontology.get("type_compatibility", {})

    result = {
        "valid": True,
        "entity_valid": False,
        "field_results": [],
        "warnings": [],
        "errors": [],
        "audit": [],
        "unknown_entities": [],
        "unknown_fields": []
    }

    entity  = parsed_json.get("entity", "").lower().strip()
    intent  = parsed_json.get("intent", "").lower().strip()
    action  = parsed_json.get("action", "").lower().strip()
    constraints = parsed_json.get("constraint_set", [])

    # --- Validate intent ---
    if intent not in valid_intents:
        result["warnings"].append(f"Intent '{intent}' not in known intents {valid_intents}.")
        result["audit"].append(f"Semantic: WARN — unknown intent '{intent}'.")
        if self_healer:
            self_healer.log_unknown("intent", intent)
    else:
        result["audit"].append(f"Semantic: intent '{intent}' — OK.")

    # --- Validate action ---
    if action not in valid_actions:
        result["warnings"].append(f"Action '{action}' not in known actions.")
        result["audit"].append(f"Semantic: WARN — unknown action '{action}'.")
        if self_healer:
            self_healer.log_unknown("action", action)
    else:
        result["audit"].append(f"Semantic: action '{action}' — OK.")

    # --- Validate entity ---
    if entity not in entities:
        result["valid"] = False
        result["entity_valid"] = False
        result["errors"].append(f"Unknown entity '{entity}'. Not found in ontology.")
        result["unknown_entities"].append(entity)
        result["audit"].append(f"Semantic: FAILED — entity '{entity}' not in ontology.")
        if self_healer:
            self_healer.log_unknown("entity", entity)
        return result

    result["entity_valid"] = True
    entity_def = entities[entity]
    known_fields = entity_def.get("fields", {})
    result["audit"].append(f"Semantic: entity '{entity}' — OK ({len(known_fields)} fields defined).")

    # --- Validate constraints / fields ---
    for i, cs in enumerate(constraints):
        op = str(cs.get("operator", "")).upper()
        if op in ("AND", "OR"):
            result["audit"].append(f"Semantic[{i}]: Logical op {op} — skipped field check.")
            continue

        left  = str(cs.get("left", "")).strip()
        right = cs.get("right")

        # Extract field name (handle dotted refs like users.age → age)
        field = left.split(".")[-1] if "." in left else left

        if field in known_fields:
            field_def = known_fields[field]
            declared_type = field_def["type"]
            inferred_type = _infer_value_type(right)
            is_pii        = field_def.get("pii", False)

            compat = type_compat.get(declared_type, [declared_type])
            type_ok = (inferred_type in compat or inferred_type in ("string", "null", "unknown"))

            entry = {
                "field": field,
                "valid": type_ok,
                "declared_type": declared_type,
                "inferred_type": inferred_type,
                "pii": is_pii,
                "error": None if type_ok else f"Type mismatch: declared {declared_type}, got {inferred_type}"
            }
            result["field_results"].append(entry)

            if is_pii:
                result["warnings"].append(f"Field '{field}' contains PII data. Ensure privacy compliance.")
                result["audit"].append(f"Semantic[{i}]: Field '{field}' — PII field accessed.")

            if not type_ok:
                result["valid"] = False
                result["errors"].append(entry["error"])
                result["audit"].append(f"Semantic[{i}]: FAILED — {entry['error']}")
            else:
                result["audit"].append(f"Semantic[{i}]: Field '{field}' ({declared_type}) — OK.")

        else:
            # Unknown field
            result["valid"] = False
            result["unknown_fields"].append(field)
            err = f"Unknown field '{field}' for entity '{entity}'."
            result["errors"].append(err)
            result["field_results"].append({
                "field": field, "valid": False,
                "declared_type": "unknown", "inferred_type": "unknown",
                "pii": False, "error": err
            })
            result["audit"].append(f"Semantic[{i}]: FAILED — {err}")
            if self_healer:
                self_healer.log_unknown_field(entity, field)

    return result
