"""
core/security_analyzer.py
Scans all inputs for:
 - SQL injection, command injection, dangerous keywords
 - Always-true / tautology conditions (1=1, age>=0, id!=0)
 - Sensitive field access (password, token, ssn) with no protection rule
 - Suspicious right-side values

Computes a security risk score and provides detailed plain-English reasoning
for every decision made.
"""
import json, os, re, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.tautology_detector import detect_tautologies

_PATTERNS_PATH = os.path.join(os.path.dirname(__file__), "..", "knowledge", "security_patterns.json")


def _load_patterns() -> dict:
    with open(_PATTERNS_PATH, encoding="utf-8") as f:
        return json.load(f)


def _scan_value(value: str, patterns_data: dict) -> list:
    """Scan a single string value against all pattern categories. Returns list of hits."""
    hits = []
    val_upper = value.upper()

    for cat_key, cat_label in [
        ("sql_injection_patterns", "SQL Injection"),
        ("input_injection_patterns", "Input Injection")
    ]:
        for entry in patterns_data.get(cat_key, []):
            pattern = entry["pattern"].upper()
            if pattern in val_upper:
                hits.append({
                    "category":    cat_label,
                    "pattern":     entry["pattern"],
                    "severity":    entry["severity"],
                    "type":        entry.get("type", "unknown"),
                    "value_scanned": value[:80],
                    "why": (
                        f"The value '{value[:60]}' contains the pattern '{entry['pattern']}' "
                        f"which is a known {cat_label} signature. "
                        f"This pattern is used by attackers to manipulate database queries "
                        f"and bypass authentication or extract/destroy data."
                    )
                })

    for entry in patterns_data.get("dangerous_keywords", []):
        kw = entry["keyword"].upper()
        if re.search(r'\b' + re.escape(kw) + r'\b', val_upper):
            hits.append({
                "category": "Dangerous Keyword",
                "pattern":  entry["keyword"],
                "severity": entry["severity"],
                "type":     entry.get("context", "unknown"),
                "value_scanned": value[:80],
                "why": (
                    f"The dangerous keyword '{entry['keyword']}' was found in input. "
                    f"Context: {entry.get('context','database')}. "
                    f"This keyword has no valid use in a normal query constraint value — "
                    f"its presence likely indicates an injection or privilege escalation attempt."
                )
            })

    return hits


def analyze_security(parsed_json: dict) -> dict:
    """
    Full security analysis of a pipeline input.

    Returns:
    {
      "safe": bool,
      "risk_score": int,
      "blocked": bool,
      "violations": [{field, category, pattern, severity, type, why}],
      "warnings":  [str],
      "errors":    [str],
      "audit":     [str],                    # machine audit lines
      "reasoning": [str],                    # plain-English reasoning (NEW)
      "tautology_result": {...},             # from tautology_detector (NEW)
      "policy_proposals": [...]              # rule proposals from tautology/sensitivity (NEW)
    }
    """
    patterns_data   = _load_patterns()
    severity_levels = patterns_data.get("severity_levels", {})
    safe_threshold  = patterns_data.get("safe_threshold_score", 50)

    result = {
        "safe":             True,
        "risk_score":       0,
        "blocked":          False,
        "violations":       [],
        "warnings":         [],
        "errors":           [],
        "audit":            [],
        "reasoning":        [],       # NEW: plain-English explanations
        "tautology_result": {},       # NEW: tautology scan output
        "policy_proposals": []        # NEW: proposals for policy expansion
    }

    # ── Tautology + sensitive field scan ─────────────────────────────────────
    constraints = parsed_json.get("constraint_set", [])
    taut_result = detect_tautologies(constraints)
    result["tautology_result"] = taut_result
    result["policy_proposals"].extend(taut_result.get("proposals", []))

    if taut_result["has_tautology"]:
        for t in taut_result["tautologies"]:
            result["warnings"].append(
                f"TAUTOLOGY DETECTED: '{t['expr']}' — {t['reason']}"
            )
            result["risk_score"] += 30
            result["reasoning"].append(
                f"⚠ Always-True Condition: The constraint '{t['expr']}' evaluates to TRUE for "
                f"every record in the database. This is a classic SQL injection bypass technique. "
                f"Reason: {t['reason']} "
                f"Risk: An attacker could use this to read ALL records, bypassing filters."
            )
            result["audit"].append(
                f"Security: TAUTOLOGY — '{t['expr']}' is always true. Risk +30."
            )

    if taut_result["sensitive_fields"]:
        for sf in taut_result["sensitive_fields"]:
            result["warnings"].append(
                f"SENSITIVE FIELD: '{sf['field']}' accessed directly. {sf['reason']}"
            )
            result["risk_score"] += 20
            result["reasoning"].append(
                f"⚠ Sensitive Field Access: The field '{sf['field']}' is a credential/PII field. "
                f"{sf['reason']} "
                f"Why passwords must be hashed: Storing or comparing passwords in plain text "
                f"means a database breach instantly exposes all user credentials. "
                f"bcrypt/argon2 hashing ensures each password requires millions of iterations "
                f"to crack even with stolen data."
            )
            result["audit"].append(
                f"Security: SENSITIVE FIELD '{sf['field']}' — no protection rule. Risk +20."
            )

    if taut_result["suspicious_values"]:
        for sv in taut_result["suspicious_values"]:
            result["warnings"].append(
                f"SUSPICIOUS VALUE in '{sv['field']}': {sv['reason']}"
            )
            result["risk_score"] += 25
            result["reasoning"].append(
                f"⚠ Suspicious Value: The right-side value in constraint [{sv['index']}] "
                f"contains a suspicious pattern. {sv['reason']} "
                f"This type of value in a query constraint is almost never legitimate "
                f"and signals a manual injection attempt."
            )
            result["audit"].append(
                f"Security: SUSPICIOUS VALUE in '{sv['field']}' — {sv['reason']}. Risk +25."
            )

    # ── Pattern-based injection scan ─────────────────────────────────────────
    scan_targets = []
    scan_targets.append(("entity",  str(parsed_json.get("entity",  ""))))
    scan_targets.append(("intent",  str(parsed_json.get("intent",  ""))))
    scan_targets.append(("action",  str(parsed_json.get("action",  ""))))

    for i, cs in enumerate(constraints):
        scan_targets.append((f"constraint[{i}].left",     str(cs.get("left",     ""))))
        scan_targets.append((f"constraint[{i}].right",    str(cs.get("right",    ""))))
        scan_targets.append((f"constraint[{i}].operator", str(cs.get("operator", ""))))

    for field_name, value in scan_targets:
        hits = _scan_value(value, patterns_data)
        for hit in hits:
            hit["field"] = field_name
            result["violations"].append(hit)

            sev_data = severity_levels.get(hit["severity"], {"block": False, "score": 10})
            result["risk_score"] += sev_data.get("score", 10)

            msg = (
                f"[{hit['severity']}] {hit['category']} detected in '{field_name}': "
                f"pattern='{hit['pattern']}' type={hit['type']}"
            )
            # Add plain-English reasoning for each violation
            result["reasoning"].append(
                f"🔴 {hit['category']} in '{field_name}' (severity={hit['severity']}): "
                f"{hit.get('why', msg)} "
                f"Security score increased by {sev_data.get('score', 10)} points."
            )

            if sev_data.get("block", False):
                result["safe"]    = False
                result["blocked"] = True
                result["errors"].append(msg)
                result["audit"].append(f"Security: BLOCKED — {msg}")
            else:
                result["warnings"].append(msg)
                result["audit"].append(f"Security: WARN — {msg}")

    # ── Final threshold assessment ─────────────────────────────────────────
    if result["risk_score"] >= safe_threshold and not result["blocked"]:
        result["safe"] = False
        result["audit"].append(
            f"Security: FAILED — Risk score {result['risk_score']} "
            f"exceeds safe threshold {safe_threshold}. "
            f"Multiple low-severity patterns accumulate beyond acceptable limit."
        )
        result["reasoning"].append(
            f"🔴 Risk Threshold Exceeded: Combined risk score is {result['risk_score']}, "
            f"which is above the safe threshold of {safe_threshold}. "
            f"Even without a single critical injection, the combination of suspicious "
            f"indicators is sufficient to block this query."
        )
    elif not result["violations"] and not result["tautology_result"].get("has_tautology"):
        result["audit"].append(
            f"Security: PASSED — No threats detected. Risk score: {result['risk_score']}."
        )
        result["reasoning"].append(
            f"✅ Security PASSED: All constraint values were scanned against {len(patterns_data.get('sql_injection_patterns',[]))} "
            f"SQL injection patterns, {len(patterns_data.get('dangerous_keywords',[]))} dangerous keywords, "
            f"and tautology conditions. No threats found. Risk score: {result['risk_score']}."
        )
    else:
        result["audit"].append(
            f"Security: Risk score={result['risk_score']}, blocked={result['blocked']}."
        )

    return result
