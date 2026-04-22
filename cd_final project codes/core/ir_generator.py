"""
core/ir_generator.py
Generates a tagged Intermediate Representation (IR) from the validated
parsed JSON. The IR carries security flags, policy flags, and PII markers
through to the downstream code generation stages.
"""
from datetime import datetime


def generate_ir(parsed_json: dict,
                grammar_result: dict,
                semantic_result: dict,
                security_result: dict,
                policy_result: dict) -> dict:
    """
    Build the Intermediate Representation dict.

    IR structure:
    {
      "ir_version": "1.0",
      "timestamp": ...,
      "node_type": "QUERY_NODE" | "MUTATION_NODE" | ...,
      "intent": ...,
      "action": ...,
      "entity": ...,
      "constraint_set": [...],
      "security_flags": {...},
      "policy_flags": {...},
      "pii_fields": [...],
      "requires_confirmation": bool,
      "blocked": bool,
      "block_reasons": [...],
      "warnings": [...],
      "field_types": {field: type},
      "audit": [str]
    }
    """
    action = parsed_json.get("action", "").lower()
    intent = parsed_json.get("intent", "").lower()
    entity = parsed_json.get("entity", "").lower()

    # Determine IR node type
    node_type_map = {
        "find": "QUERY_NODE",
        "filter": "QUERY_NODE",
        "search": "QUERY_NODE",
        "count": "AGGREGATE_NODE",
        "aggregate": "AGGREGATE_NODE",
        "sort": "SORT_NODE",
        "reverse": "SORT_NODE",
        "compute": "COMPUTE_NODE",
        "delete": "MUTATION_NODE",
        "update": "MUTATION_NODE",
        "insert": "MUTATION_NODE",
        "create": "DDL_NODE",
        "join": "JOIN_NODE",
    }
    node_type = node_type_map.get(action, "QUERY_NODE")

    # Collect all block reasons
    block_reasons = []
    if not security_result.get("safe", True):
        block_reasons.extend(security_result.get("errors", []))
    if policy_result.get("blocked", False):
        block_reasons.extend(policy_result.get("violations", []))
    if not grammar_result.get("valid", True):
        block_reasons.extend(grammar_result.get("errors", []))
    if not semantic_result.get("valid", True):
        block_reasons.extend(semantic_result.get("errors", []))

    blocked = bool(block_reasons)

    # Collect PII fields
    pii_fields = list(set(
        [fr["field"] for fr in semantic_result.get("field_results", []) if fr.get("pii")]
        + policy_result.get("pii_fields_accessed", [])
    ))

    # Build field type map from semantic result
    field_types = {
        fr["field"]: fr.get("declared_type", "unknown")
        for fr in semantic_result.get("field_results", [])
    }

    # Combine warnings
    all_warnings = list(set(
        semantic_result.get("warnings", []) +
        security_result.get("warnings", []) +
        policy_result.get("warnings", [])
    ))

    ir = {
        "ir_version": "1.0",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "node_type": node_type,
        "intent": intent,
        "action": action,
        "entity": entity,
        "constraint_set": parsed_json.get("constraint_set", []),
        "security_flags": {
            "safe": security_result.get("safe", True),
            "risk_score": security_result.get("risk_score", 0),
            "violations": [v.get("pattern") for v in security_result.get("violations", [])],
        },
        "policy_flags": {
            "compliant": policy_result.get("compliant", True),
            "applied_rules": policy_result.get("applied_rules", []),
            "sensitive": action in ("delete", "update", "insert", "create"),
        },
        "pii_fields": pii_fields,
        "requires_confirmation": policy_result.get("requires_confirmation", False),
        "confirmation_messages": policy_result.get("confirmation_messages", []),
        "blocked": blocked,
        "block_reasons": block_reasons,
        "warnings": all_warnings,
        "field_types": field_types,
        "audit": [
            f"IR: Generated {node_type} for action='{action}' on entity='{entity}'.",
            f"IR: blocked={blocked}, pii_fields={pii_fields}, risk_score={security_result.get('risk_score',0)}.",
        ]
    }

    return ir
