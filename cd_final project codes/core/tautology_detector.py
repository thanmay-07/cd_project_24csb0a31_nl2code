"""
core/tautology_detector.py
Detects always-true / tautology conditions and sensitive field access
that should trigger policy-engine expansion proposals.

Examples of tautologies:
  - 1 == 1 (literal equality)
  - age >= 0  (age is always >= 0)
  - is_active == true AND is_active == false  (contradiction, but still a red flag)
  - OR 1=1 injection pattern
  - username != ''  (almost always true)

Examples of sensitive-field access without a rule:
  - password, token, ssn, card_number, secret, api_key, credit_card
"""
import re
from typing import List, Dict, Any


# Fields that are inherently sensitive and must have a policy rule
SENSITIVE_FIELD_KEYWORDS = [
    "password", "passwd", "pwd", "secret", "token", "api_key", "apikey",
    "auth_token", "access_token", "refresh_token",
    "ssn", "social_security", "tax_id",
    "credit_card", "card_number", "cvv", "ccv",
    "private_key", "encryption_key", "master_key",
    "pin", "otp", "mfa_code",
    "bank_account", "routing_number",
    "biometric", "fingerprint",
]

# Operators that with certain right-values are trivially always-true
TAUTOLOGY_PATTERNS = [
    # Literal 1=1
    {"left_pattern": r"^1$",        "op": "==",  "right_pattern": r"^1$",   "reason": "Literal '1 == 1' is always true — classic SQL injection tautology."},
    {"left_pattern": r"^0$",        "op": "==",  "right_pattern": r"^0$",   "reason": "Literal '0 == 0' is always true."},
    {"left_pattern": r"^'.*'$",     "op": "==",  "right_pattern": r"^'.*'$","reason": "Two identical quoted strings are always equal."},
    # age >= 0  (numeric field always >= 0)
    {"left_pattern": r"^(age|id|count|quantity|stock|price|amount|salary|score)$",
     "op": ">=", "right_pattern": r"^0(\.0*)?$",
     "reason": "'{left} >= 0' is almost always true for non-negative numeric fields — potential filter bypass."},
    # id != 0  (practically always true)
    {"left_pattern": r"^(id|user_id|order_id|product_id)$",
     "op": "!=", "right_pattern": r"^0$",
     "reason": "'{left} != 0' is almost always true for auto-increment IDs — this filters nothing useful."},
    # is_active == true  (not a tautology by itself but combined is suspicious)
]

# Right-value patterns that are suspicious regardless of field
SUSPICIOUS_RIGHT_VALUES = [
    (r"or\s+1\s*=\s*1",          "Contains 'OR 1=1' injection pattern in value."),
    (r"'\s*or\s*'",              "Contains quote-or-quote injection in value."),
    (r"--\s*$",                   "Value ends with SQL comment '--' — injection attempt."),
    (r";\s*(drop|delete|insert)", "Value contains SQL command after semicolon."),
    (r"union\s+select",          "Value contains UNION SELECT — injection attempt."),
    (r"sleep\s*\(",               "Value contains SLEEP() — time-based injection."),
    (r"benchmark\s*\(",          "Value contains BENCHMARK() — DoS injection."),
    (r"xp_cmdshell",             "Value contains xp_cmdshell — remote execution attempt."),
]


def detect_tautologies(constraint_set: List[Dict]) -> Dict[str, Any]:
    """
    Scan constraint_set for always-true conditions and suspicious values.

    Returns:
    {
      "has_tautology": bool,
      "tautologies": [{index, expr, reason, risk}],
      "sensitive_fields": [{field, reason}],
      "suspicious_values": [{index, field, value, reason}],
      "audit": [str],
      "proposals": [{id, type, description, suggested_rule}]
    }
    """
    result = {
        "has_tautology":    False,
        "tautologies":      [],
        "sensitive_fields": [],
        "suspicious_values": [],
        "audit":            [],
        "proposals":        []
    }

    for i, cs in enumerate(constraint_set):
        left  = str(cs.get("left",     "")).strip().lower()
        op    = str(cs.get("operator", "")).strip()
        right = cs.get("right", "")
        right_str = str(right).strip().lower()
        expr  = f"{left} {op} {right}"

        # ── 1. Sensitive field check ──────────────────────────────────────
        for kw in SENSITIVE_FIELD_KEYWORDS:
            if kw in left:
                reason = (
                    f"Field '{left}' matches sensitive keyword '{kw}'. "
                    f"Accessing or comparing sensitive fields directly may expose credentials. "
                    f"Passwords should be hashed (bcrypt/argon2) — never compared in plain text. "
                    f"Tokens should be opaque references, not stored/compared as-is."
                )
                if not any(sf["field"] == left for sf in result["sensitive_fields"]):
                    result["sensitive_fields"].append({"field": left, "reason": reason})
                    result["audit"].append(
                        f"Tautology/Sensitivity[{i}]: SENSITIVE FIELD '{left}' — {reason}"
                    )
                    result["proposals"].append({
                        "id":   f"sensitive_field_policy_{left}",
                        "type": "policy_rule",
                        "subtype": "sensitive_field_protection",
                        "description": (
                            f"Field '{left}' is sensitive but no protection policy exists. "
                            f"Proposed: hash comparison enforcement, access restriction, or field redaction."
                        ),
                        "suggested_rule": {
                            "field":  left,
                            "policy": "hash_and_restrict",
                            "reason": f"Sensitive keyword '{kw}' detected in field name."
                        },
                        "occurrence_count": 1
                    })
                break

        # ── 2. Tautology pattern check ────────────────────────────────────
        for pattern in TAUTOLOGY_PATTERNS:
            if (op == pattern["op"]
                    and re.match(pattern["left_pattern"],  left,      re.I)
                    and re.match(pattern["right_pattern"], right_str, re.I)):
                reason = pattern["reason"].replace("{left}", left)
                result["has_tautology"] = True
                result["tautologies"].append({
                    "index": i, "expr": expr, "reason": reason, "risk": "HIGH"
                })
                result["audit"].append(
                    f"Tautology[{i}]: DETECTED — '{expr}' → {reason}"
                )
                result["proposals"].append({
                    "id":   f"tautology_block_{i}_{left}_{op}",
                    "type": "policy_rule",
                    "subtype": "tautology_prevention",
                    "description": (
                        f"Always-true condition detected: '{expr}'. "
                        f"{reason} "
                        f"Proposed rule: block or warn on constraints that are trivially always true, "
                        f"as they bypass filtering and expose all records."
                    ),
                    "suggested_rule": {
                        "condition_pattern": expr,
                        "action": "BLOCK",
                        "reason": reason
                    },
                    "occurrence_count": 1
                })
                break

        # ── 3. Suspicious right-value scan ────────────────────────────────
        for regex, reason in SUSPICIOUS_RIGHT_VALUES:
            if re.search(regex, right_str, re.I):
                result["suspicious_values"].append({
                    "index": i, "field": left, "value": right_str[:80], "reason": reason
                })
                result["audit"].append(
                    f"Tautology/Injection[{i}]: SUSPICIOUS VALUE in '{left}' — {reason}"
                )
                break

    if not result["tautologies"] and not result["sensitive_fields"] and not result["suspicious_values"]:
        result["audit"].append("Tautology: No always-true conditions or sensitive fields detected.")

    return result


def scan_csv_for_patterns(rows: list) -> Dict[str, Any]:
    """
    Scan multiple pipeline rows (from CSV batch) for cumulative patterns.
    Returns aggregated proposals across all rows.
    """
    cumulative_proposals: Dict[str, Dict] = {}
    total_tautologies   = 0
    total_sensitive     = 0
    total_suspicious    = 0

    for row in rows:
        cs_raw = row.get("constraint_set_json", row.get("constraint_set", "[]"))
        try:
            import json
            cs = json.loads(cs_raw) if isinstance(cs_raw, str) else cs_raw
        except Exception:
            cs = []

        det = detect_tautologies(cs)
        total_tautologies += len(det["tautologies"])
        total_sensitive   += len(det["sensitive_fields"])
        total_suspicious  += len(det["suspicious_values"])

        for prop in det["proposals"]:
            pid = prop["id"]
            if pid in cumulative_proposals:
                cumulative_proposals[pid]["occurrence_count"] += 1
            else:
                cumulative_proposals[pid] = dict(prop)

    return {
        "total_rows_scanned":   len(rows),
        "total_tautologies":    total_tautologies,
        "total_sensitive":      total_sensitive,
        "total_suspicious":     total_suspicious,
        "proposals":            list(cumulative_proposals.values())
    }
