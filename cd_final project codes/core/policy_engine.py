"""
core/policy_engine.py
Enforces business and security policies:
- Sensitive action rules (DELETE/UPDATE/INSERT/CREATE)
- PII field access rules
- Missing WHERE clause detection
- Role-based access control
"""
import json, os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

_POLICY_PATH = os.path.join(os.path.dirname(__file__), "..", "knowledge", "policy_rules.json")
_ONTOLOGY_PATH = os.path.join(os.path.dirname(__file__), "..", "knowledge", "ontology.json")


def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def evaluate_policies(parsed_json: dict, user_role: str = "viewer",
                      semantic_result: dict = None) -> dict:
    """
    Evaluate all applicable policy rules against the parsed intent.

    Returns:
    {
      "compliant": bool,
      "blocked": bool,
      "applied_rules": [str],
      "violations": [str],
      "warnings": [str],
      "pii_fields_accessed": [str],
      "requires_confirmation": bool,
      "confirmation_messages": [str],
      "audit": [str]
    }
    """
    policy     = _load_json(_POLICY_PATH)
    ontology   = _load_json(_ONTOLOGY_PATH)

    sensitive_actions = policy.get("sensitive_actions", {})
    pii_rules         = policy.get("pii_rules", {})
    constraint_rules  = policy.get("constraint_rules", {})
    role_hierarchy    = policy.get("role_hierarchy", {})

    entities  = ontology.get("entities", {})

    action = parsed_json.get("action", "").lower().strip()
    entity = parsed_json.get("entity", "").lower().strip()
    constraints = parsed_json.get("constraint_set", [])

    result = {
        "compliant": True,
        "blocked": False,
        "applied_rules": [],
        "violations": [],
        "warnings": [],
        "pii_fields_accessed": [],
        "requires_confirmation": False,
        "confirmation_messages": [],
        "audit": []
    }

    # --- User role capabilities ---
    user_permissions = role_hierarchy.get(user_role, [user_role])
    result["audit"].append(f"Policy: User role='{user_role}', permissions={user_permissions}.")

    # --- Sensitive action check ---
    if action in sensitive_actions:
        rule = sensitive_actions[action]
        allowed_roles = rule.get("requires_role", [])
        result["applied_rules"].append(f"Sensitive action rule: {action.upper()}")
        result["audit"].append(f"Policy: Sensitive action '{action}' detected — rule applied.")

        # Role check
        has_role = any(r in user_permissions for r in allowed_roles)
        if not has_role:
            result["compliant"] = False
            result["blocked"] = True
            msg = (f"POLICY BLOCK: Action '{action.upper()}' requires role in {allowed_roles}. "
                   f"Current role '{user_role}' is insufficient.")
            result["violations"].append(msg)
            result["audit"].append(f"Policy: BLOCKED — {msg}")
        else:
            result["audit"].append(f"Policy: Role check PASSED for '{action}'.")

        # Confirmation check
        if rule.get("requires_confirmation"):
            result["requires_confirmation"] = True
            result["confirmation_messages"].append(rule.get("message", f"{action.upper()} requires confirmation."))
            result["audit"].append(f"Policy: Confirmation required for '{action}'.")

        # Mandatory audit
        if rule.get("audit_mandatory"):
            result["audit"].append(f"Policy: AUDIT MANDATORY for '{action}' — all activity logged.")

    # --- WHERE clause enforcement ---
    has_constraints = bool(constraints)
    non_logical_constraints = [
        cs for cs in constraints
        if str(cs.get("operator", "")).upper() not in ("AND", "OR")
    ]

    if action == "delete" and not non_logical_constraints:
        rule = constraint_rules.get("delete_without_where", {})
        if rule.get("action") == "BLOCK":
            result["compliant"] = False
            result["blocked"] = True
            msg = rule.get("message", "DELETE without WHERE is forbidden.")
            result["violations"].append(msg)
            result["audit"].append(f"Policy: BLOCKED — {msg}")

    if action == "update" and not non_logical_constraints:
        rule = constraint_rules.get("update_without_where", {})
        if rule.get("action") == "BLOCK":
            result["compliant"] = False
            result["blocked"] = True
            msg = rule.get("message", "UPDATE without WHERE is forbidden.")
            result["violations"].append(msg)
            result["audit"].append(f"Policy: BLOCKED — {msg}")

    if not has_constraints and action not in ("delete", "update"):
        rule = constraint_rules.get("wildcard_query", {})
        if rule.get("action") == "WARN":
            result["warnings"].append(rule.get("message", "Unconstrained query."))
            result["audit"].append("Policy: WARN — Unconstrained query may return all records.")

    # --- PII check ---
    if entity in entities:
        entity_fields = entities[entity].get("fields", {})
        pii_list = pii_rules.get("pii_fields", [])
        for cs in constraints:
            left = str(cs.get("left", "")).split(".")[-1]
            if left in entity_fields and entity_fields[left].get("pii", False):
                result["pii_fields_accessed"].append(left)

        if result["pii_fields_accessed"]:
            result["warnings"].append(
                f"PII fields accessed: {result['pii_fields_accessed']}. "
                f"Ensure data privacy compliance (GDPR/HIPAA)."
            )
            result["audit"].append(
                f"Policy: PII access — fields {result['pii_fields_accessed']} accessed on '{entity}'."
            )

    if result["compliant"] and not result["blocked"]:
        result["audit"].append("Policy: All rules PASSED — compliant.")

    return result
