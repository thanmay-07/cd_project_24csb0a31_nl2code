"""
core/ast_builder.py
Builds an Abstract Syntax Tree (AST) from the Intermediate Representation.
The AST is a structured, language-agnostic representation of the operation,
ready for language-specific code generation.
"""


def _build_condition_node(cs: dict, field_types: dict) -> dict:
    op = str(cs.get("operator", "")).upper()
    if op in ("AND", "OR"):
        return {"node": "LOGICAL_OP", "operator": op}

    left  = cs.get("left", "")
    right = cs.get("right", "")
    op_raw = cs.get("operator", "==")

    # Determine if right side is a literal or field reference
    right_type = "LITERAL"
    if isinstance(right, str) and "." in right:
        right_type = "FIELD_REF"

    field = left.split(".")[-1] if "." in left else left
    field_type = field_types.get(field, "string")

    return {
        "node": "CONDITION",
        "left": {
            "node": "FIELD_REF",
            "entity": left.split(".")[0] if "." in left else None,
            "field": field,
            "dtype": field_type
        },
        "operator": op_raw,
        "right": {
            "node": right_type,
            "value": right,
            "dtype": _infer_dtype(right)
        }
    }


def _infer_dtype(value) -> str:
    if isinstance(value, bool): return "boolean"
    if isinstance(value, int):  return "integer"
    if isinstance(value, float): return "float"
    if isinstance(value, str):
        if value.lower() in ("true", "false"): return "boolean"
        if value.lower() == "null": return "null"
        try: int(value); return "integer"
        except ValueError: pass
        try: float(value); return "float"
        except ValueError: pass
    return "string"


def _build_constraint_list(constraints: list, field_types: dict) -> list:
    return [_build_condition_node(cs, field_types) for cs in constraints]


def build_ast(ir: dict) -> dict:
    """
    Convert IR to an AST dict.

    AST structure:
    {
      "program": {
        "node": "PROGRAM",
        "body": {
          "node": <node_type>,
          "entity": ...,
          "action": ...,
          "conditions": [...],
          "security_annotations": [...],
          "pii_annotations": [...]
        }
      }
    }
    """
    action      = ir.get("action")
    entity      = ir.get("entity")
    node_type   = ir.get("node_type")
    constraints = ir.get("constraint_set", [])
    field_types = ir.get("field_types", {})
    pii_fields  = ir.get("pii_fields", [])
    sec_flags   = ir.get("security_flags", {})

    conditions = _build_constraint_list(constraints, field_types)

    # Security annotations (comments to embed in generated code)
    security_annotations = []
    if sec_flags.get("risk_score", 0) > 0:
        security_annotations.append(
            f"SECURITY: risk_score={sec_flags['risk_score']}, "
            f"violations={sec_flags.get('violations', [])}"
        )
    if pii_fields:
        security_annotations.append(f"PII: fields {pii_fields} involved — mask if needed.")

    body = {
        "node": node_type,
        "entity": entity,
        "action": action,
        "conditions": conditions,
        "security_annotations": security_annotations,
        "pii_annotations": [f"PII_FIELD: {f}" for f in pii_fields],
        "requires_confirmation": ir.get("requires_confirmation", False),
        "blocked": ir.get("blocked", False)
    }

    ast = {
        "program": {
            "node": "PROGRAM",
            "language_hint": "python_sql",
            "body": body
        },
        "audit": [
            f"AST: Built {node_type} node for '{action}' on '{entity}'.",
            f"AST: {len(conditions)} condition node(s) generated.",
            f"AST: security_annotations={security_annotations}"
        ]
    }

    return ast
