"""
gui_server.py
Flask REST API server bridging the web GUI with the Python pipeline.
Run: python gui_server.py
Then open: http://localhost:5000
"""
import sys, os, json, csv, io, traceback
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, request, jsonify, send_from_directory, send_file
from flask_cors import CORS

from core.pipeline       import run_pipeline
from core.chatgpt_bridge import parse_and_validate_json, get_chatgpt_prompt
from core.self_healing   import SelfHealingEngine

app = Flask(__name__, static_folder="gui", static_url_path="")
CORS(app)

_BASE = os.path.dirname(os.path.abspath(__file__))


# ─── Serve GUI ───────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return send_from_directory("gui", "index.html")


# ─── Pipeline Endpoint ───────────────────────────────────────────────────────

@app.route("/api/run", methods=["POST"])
def api_run():
    """
    POST /api/run
    Body: { "json_input": {...}, "nl_input": "...", "role": "viewer" }
    """
    try:
        body     = request.get_json(force=True)
        raw_json = body.get("json_input")
        nl_input = body.get("nl_input", "")
        role     = body.get("role", "viewer")

        if isinstance(raw_json, str):
            parsed = parse_and_validate_json(raw_json)
        elif isinstance(raw_json, dict):
            parsed = raw_json
        else:
            return jsonify({"error": "json_input must be a JSON object or string"}), 400

        result = run_pipeline(parsed, nl_input=nl_input, user_role=role)
        return jsonify(_serialize(result))

    except ValueError as e:
        return jsonify({"error": str(e)}), 422
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()}), 500


# ─── ChatGPT Prompt Endpoint ─────────────────────────────────────────────────

@app.route("/api/chatgpt-prompt", methods=["POST"])
def api_chatgpt_prompt():
    """
    POST /api/chatgpt-prompt
    Body: { "nl_input": "..." }
    Returns the formatted ChatGPT prompt string.
    """
    body     = request.get_json(force=True)
    nl_input = body.get("nl_input", "")
    return jsonify({"prompt": get_chatgpt_prompt(nl_input)})


# ─── Auto-Run (OpenAI API Integration) ──────────────────────────────────────

@app.route("/api/auto-run", methods=["POST"])
def api_auto_run():
    """
    POST /api/auto-run
    Body: { "nl_input": "...", "api_key": "sk-...", "role": "viewer", "model": "gpt-3.5-turbo" }
    Calls the OpenAI API automatically — no manual JSON paste needed.
    Returns the complete pipeline result plus the JSON that OpenAI generated.
    """
    try:
        body     = request.get_json(force=True)
        nl_input = body.get("nl_input", "").strip()
        api_key  = body.get("api_key", "").strip()
        role     = body.get("role", "viewer")
        model    = body.get("model", "gpt-3.5-turbo")

        if not nl_input:
            return jsonify({"error": "nl_input is required"}), 400
        if not api_key or not api_key.startswith("sk-"):
            return jsonify({"error": "A valid OpenAI API key (starting with sk-) is required."}), 400

        from core.openai_bridge import auto_parse_and_run
        result = auto_parse_and_run(nl_input, api_key, user_role=role, model=model)
        return jsonify(_serialize(result))

    except ValueError as e:
        return jsonify({"error": str(e)}), 422
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()}), 500


# ─── Batch Policy Test (CSV upload) ─────────────────────────────────────────

@app.route("/api/batch-policy-test", methods=["POST"])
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
                    "metrics": result.get("metrics", {})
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


@app.route("/api/sample-tests", methods=["GET"])
def api_sample_tests():
    """Return the list of sample test cases."""
    path = os.path.join(_BASE, "data", "test_cases", "sample_tests.json")
    with open(path, encoding="utf-8") as f:
        tests = json.load(f)
    return jsonify(tests)


@app.route("/api/run-sample-test", methods=["POST"])
def api_run_sample_test():
    """
    POST /api/run-sample-test
    Body: { "test_id": "T001", "role": "admin" }
    """
    body    = request.get_json(force=True)
    test_id = body.get("test_id")
    role    = body.get("role", "admin")

    path = os.path.join(_BASE, "data", "test_cases", "sample_tests.json")
    with open(path, encoding="utf-8") as f:
        tests = json.load(f)

    test = next((t for t in tests if t["id"] == test_id), None)
    if not test:
        return jsonify({"error": f"Test '{test_id}' not found"}), 404

    # Per-test role overrides the request-level role
    test_role = test.get("role", role)
    result = run_pipeline(test["json"], nl_input=test["nl"], user_role=test_role)
    result["test_meta"] = {
        "id": test["id"],
        "label": test["label"],
        "expected_decision": test["expected_decision"],
        "actual_decision": result["explanation"]["overall_decision"],
        "match": result["explanation"]["overall_decision"] == test["expected_decision"]
    }
    return jsonify(_serialize(result))


@app.route("/api/run-all-tests", methods=["POST"])
def api_run_all_tests():
    """Run all sample tests and return summary."""
    body = request.get_json(force=True) or {}
    role = body.get("role", "admin")

    path = os.path.join(_BASE, "data", "test_cases", "sample_tests.json")
    with open(path, encoding="utf-8") as f:
        tests = json.load(f)

    results = []
    for test in tests:
        try:
            # Per-test role overrides the request-level default role
            test_role = test.get("role", role)
            result = run_pipeline(test["json"], nl_input=test["nl"], user_role=test_role)
            actual = result["explanation"]["overall_decision"]
            results.append({
                "id": test["id"],
                "label": test["label"],
                "nl": test["nl"],
                "expected": test["expected_decision"],
                "actual": actual,
                "match": actual == test["expected_decision"],
                "blocked": result["ir"].get("blocked", False),
                "risk_score": result["security"].get("risk_score", 0),
                "pii_fields": result["ir"].get("pii_fields", []),
                "metrics": result.get("metrics", {})
            })
        except Exception as e:
            results.append({
                "id": test["id"], "label": test["label"],
                "error": str(e), "match": False
            })

    passed = sum(1 for r in results if r.get("match"))
    return jsonify({
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "results": results
    })


# ─── Self-Healing Endpoints ───────────────────────────────────────────────────

@app.route("/api/self-healing/proposals", methods=["GET"])
def api_get_proposals():
    healer = SelfHealingEngine()
    return jsonify({
        "pending": healer.get_pending_proposals(),
        "summary": healer.get_summary()
    })


@app.route("/api/self-healing/approve", methods=["POST"])
def api_approve_proposal():
    body        = request.get_json(force=True)
    proposal_id = body.get("proposal_id")
    healer      = SelfHealingEngine()
    result      = healer.approve_proposal(proposal_id)
    return jsonify(result)


@app.route("/api/self-healing/reject", methods=["POST"])
def api_reject_proposal():
    body        = request.get_json(force=True)
    proposal_id = body.get("proposal_id")
    reason      = body.get("reason", "")
    healer      = SelfHealingEngine()
    result      = healer.reject_proposal(proposal_id, reason)
    return jsonify(result)


# ─── Training Dataset Upload ──────────────────────────────────────────────────

@app.route("/api/upload-dataset", methods=["POST"])
def api_upload_dataset():
    """Upload a training CSV dataset."""
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    f    = request.files["file"]
    kind = request.form.get("kind", "intent")  # intent | constraint

    dest_dir = os.path.join(_BASE, "data", f"{kind}_dataset")
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, f"train_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.csv")
    f.save(dest)

    # Count rows
    row_count = 0
    with open(dest, encoding="utf-8") as cf:
        reader = csv.reader(cf)
        row_count = sum(1 for _ in reader) - 1  # exclude header

    return jsonify({
        "success": True,
        "saved_to": dest,
        "rows": row_count,
        "kind": kind
    })


# ─── Ontology & Policy Viewers ────────────────────────────────────────────────

@app.route("/api/ontology", methods=["GET"])
def api_get_ontology():
    path = os.path.join(_BASE, "knowledge", "ontology.json")
    with open(path, encoding="utf-8") as f:
        return jsonify(json.load(f))

@app.route("/api/policy", methods=["GET"])
def api_get_policy():
    path = os.path.join(_BASE, "knowledge", "policy_rules.json")
    with open(path, encoding="utf-8") as f:
        return jsonify(json.load(f))

@app.route("/api/security-patterns", methods=["GET"])
def api_get_security_patterns():
    path = os.path.join(_BASE, "knowledge", "security_patterns.json")
    with open(path, encoding="utf-8") as f:
        return jsonify(json.load(f))


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _serialize(obj):
    """Make pipeline result JSON-serializable."""
    if isinstance(obj, dict):
        return {k: _serialize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_serialize(i) for i in obj]
    return obj


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  NL-to-Code Compiler GUI Server")
    print("  Open: http://localhost:5000")
    print("  Press Ctrl+C to stop.")
    print("=" * 60 + "\n")
    app.run(debug=True, port=5000, host="0.0.0.0")
