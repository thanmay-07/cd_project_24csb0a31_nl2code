"""patch_server.py — replaces the batch-policy-test route in gui_server.py"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
server_path = os.path.join(BASE, "gui_server.py")

with open(server_path, encoding="utf-8") as f:
    content = f.read()

# Find boundaries
start_marker = '@app.route("/api/batch-policy-test"'
end_marker   = '@app.route("/api/sample-tests"'

si = content.index(start_marker)
ei = content.index(end_marker)

NEW_BATCH = '''@app.route("/api/batch-policy-test", methods=["POST"])
def api_batch_policy_test():
    """
    POST /api/batch-policy-test
    CSV cols: id, nl, intent, action, entity, role, constraint_set_json
    Runs pipeline on each row, detects tautologies/sensitive fields,
    and auto-proposes policy rules.
    """
    try:
        rows = []
        default_role = "viewer"

        if request.content_type and "multipart" in request.content_type:
            if "file" not in request.files:
                return jsonify({"error": "No file uploaded"}), 400
            f = request.files["file"]
            default_role = request.form.get("role", "viewer")
            raw = f.read().decode("utf-8", errors="replace")
            reader = csv.DictReader(io.StringIO(raw))
            for row in reader:
                rows.append(row)
        else:
            body = request.get_json(force=True) or {}
            rows = body.get("rows", [])
            default_role = body.get("role", "viewer")

        results           = []
        policy_violations = {}
        new_proposals     = []

        policy_path = os.path.join(_BASE, "knowledge", "policy_rules.json")
        with open(policy_path, encoding="utf-8") as pf:
            current_policy = json.load(pf)
        known_sensitive = set(current_policy.get("sensitive_actions", {}).keys())

        # Tautology + sensitivity scan across ALL rows
        from core.tautology_detector import scan_csv_for_patterns
        taut_scan = scan_csv_for_patterns(rows)
        for prop in taut_scan.get("proposals", []):
            if not any(p["id"] == prop["id"] for p in new_proposals):
                new_proposals.append(prop)

        for row in rows:
            row_id = row.get("id", "?")
            nl     = row.get("nl", row.get("text", ""))
            role   = row.get("role", default_role)

            try:
                cs_raw = row.get("constraint_set_json", row.get("constraint_set", "[]"))
                cs = json.loads(cs_raw) if isinstance(cs_raw, str) else cs_raw
                parsed = {
                    "intent": row.get("intent", "query"),
                    "action": row.get("action", "find"),
                    "entity": row.get("entity", "records"),
                    "constraint_set": cs
                }
            except Exception:
                results.append({"id": row_id, "error": "Bad constraint_set_json"})
                continue

            try:
                result   = run_pipeline(parsed, nl_input=nl, user_role=role,
                                        save_self_healing=False)
                decision = result["explanation"]["overall_decision"]
                violations = result.get("policy", {}).get("violations", [])

                # Merge security proposals
                for prop in result.get("security", {}).get("policy_proposals", []):
                    existing = next((p for p in new_proposals if p["id"] == prop["id"]), None)
                    if existing:
                        existing["occurrence_count"] = existing.get("occurrence_count", 1) + 1
                    else:
                        new_proposals.append(prop)

                taut_r = result.get("security", {}).get("tautology_result", {})
                results.append({
                    "id": row_id, "nl": nl, "role": role,
                    "intent": parsed["intent"], "action": parsed["action"],
                    "entity": parsed["entity"],
                    "decision": decision,
                    "violations": [v if isinstance(v, dict) else {"message": v} for v in violations],
                    "risk_score": result["security"].get("risk_score", 0),
                    "tautologies": taut_r.get("tautologies", []),
                    "sensitive_fields": taut_r.get("sensitive_fields", []),
                })

                for v in violations:
                    vtype = v.get("type", "violation") if isinstance(v, dict) else "violation"
                    policy_violations[vtype] = policy_violations.get(vtype, 0) + 1
                    v_str = v.get("message", str(v)) if isinstance(v, dict) else str(v)
                    akey  = parsed["action"]
                    if "role" in v_str.lower() and akey not in known_sensitive:
                        pk = f"allow_{akey}_for_{role}"
                        if not any(p["id"] == pk for p in new_proposals):
                            new_proposals.append({
                                "id": pk, "type": "policy_rule",
                                "subtype": "role_permission",
                                "description": (
                                    f"Action '{akey}' blocked for role '{role}' — "
                                    "no explicit rule. Proposed: add to role_permissions."
                                ),
                                "suggested_rule": {
                                    "entity": parsed["entity"],
                                    "action": akey, "role": role,
                                    "policy": "add_to_role_permissions"
                                },
                                "occurrence_count": 1
                            })

            except Exception as e:
                results.append({"id": row_id, "nl": nl, "error": str(e)})

        if new_proposals:
            healer = SelfHealingEngine()
            for prop in new_proposals:
                healer.add_policy_proposal(prop)
            healer.save()

        passed  = sum(1 for r in results if r.get("decision") in
                      ("APPROVED", "APPROVED_WITH_WARNINGS"))
        blocked = sum(1 for r in results if r.get("decision") == "BLOCKED")

        return jsonify({
            "total": len(results), "passed": passed, "blocked": blocked,
            "error_rows": len(results) - passed - blocked,
            "tautologies_found": taut_scan.get("total_tautologies", 0),
            "sensitive_fields_found": taut_scan.get("total_sensitive", 0),
            "policy_violations_summary": policy_violations,
            "new_policy_proposals": len(new_proposals),
            "proposals": new_proposals, "results": results
        })

    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()}), 500


'''

new_content = content[:si] + NEW_BATCH + content[ei:]
with open(server_path, "w", encoding="utf-8") as f:
    f.write(new_content)
print(f"Patched gui_server.py — {new_content.count(chr(10))} lines total")
