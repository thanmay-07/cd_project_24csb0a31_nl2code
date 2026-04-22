"""
tests/api_smoke_test.py
API smoke tests against the running Flask server.
Skipped automatically when server is not running.
Run standalone: python tests/api_smoke_test.py
Run via pytest: pytest tests/api_smoke_test.py -v  (requires server running)
"""
import urllib.request, json, sys
import pytest

BASE = "http://localhost:5000/api"


# ── Helpers ──────────────────────────────────────────────────────────────────

def _get(endpoint):
    return json.loads(urllib.request.urlopen(f"{BASE}/{endpoint}", timeout=5).read())


def _post(endpoint, body):
    data = json.dumps(body).encode()
    req  = urllib.request.Request(
        f"{BASE}/{endpoint}", data=data,
        headers={"Content-Type": "application/json"}
    )
    return json.loads(urllib.request.urlopen(req, timeout=10).read())


def _server_reachable():
    try:
        urllib.request.urlopen(f"{BASE}/sample-tests", timeout=2)
        return True
    except Exception:
        return False


# Skip all tests in this module if the server is offline
pytestmark = pytest.mark.skipif(
    not _server_reachable(),
    reason="Flask server not running — start: python gui_server.py"
)


# ── Tests ─────────────────────────────────────────────────────────────────────

def test_sample_tests_list():
    tests = _get("sample-tests")
    assert len(tests) == 20, f"Expected 20 tests, got {len(tests)}"


def test_approved_pipeline_run():
    res = _post("run", {
        "json_input": {"intent": "query", "action": "find", "entity": "users",
                       "constraint_set": [{"left": "age", "operator": ">", "right": 30}]},
        "nl_input": "Find users over 30",
        "role": "viewer"
    })
    decision = res["explanation"]["overall_decision"]
    assert "APPROVED" in decision, f"Expected APPROVED, got {decision}"


def test_sql_injection_blocked():
    res = _post("run", {
        "json_input": {"intent": "query", "action": "find", "entity": "users",
                       "constraint_set": [{"left": "name", "operator": "==",
                                           "right": "'; DROP TABLE users --"}]},
        "nl_input": "injection test",
        "role": "viewer"
    })
    assert res["explanation"]["overall_decision"] == "BLOCKED"


def test_delete_without_where_blocked():
    res = _post("run", {
        "json_input": {"intent": "delete", "action": "delete", "entity": "orders",
                       "constraint_set": []},
        "nl_input": "delete all orders",
        "role": "admin"
    })
    assert res["explanation"]["overall_decision"] == "BLOCKED"


def test_self_healing_proposals_endpoint():
    sh = _get("self-healing/proposals")
    assert "summary" in sh
    assert "pending" in sh


def test_run_all_20_sample_tests():
    res = _post("run-all-tests", {"role": "admin"})
    assert res["total"] == 20
    mismatches = [r for r in res["results"] if not r.get("match")]
    assert mismatches == [], f"Test mismatches: {mismatches}"


def test_ontology_endpoint():
    ont = _get("ontology")
    assert len(ont.get("entities", {})) >= 5


def test_policy_endpoint():
    pol = _get("policy")
    assert "sensitive_actions" in pol
    assert "delete" in pol["sensitive_actions"]


def test_security_patterns_endpoint():
    sec = _get("security-patterns")
    assert len(sec.get("sql_injection_patterns", [])) >= 10


def test_chatgpt_prompt_endpoint():
    res = _post("chatgpt-prompt", {"nl_input": "Find all users where age > 30"})
    assert "prompt" in res
    assert len(res["prompt"]) > 100
    assert "JSON" in res["prompt"]


# ── Standalone runner (python tests/api_smoke_test.py) ───────────────────────

if __name__ == "__main__":
    if not _server_reachable():
        print("[ERROR] Server not running. Start: python gui_server.py")
        sys.exit(1)

    tests_to_run = [
        ("GET  /sample-tests",          lambda: len(_get("sample-tests")) == 20),
        ("POST /run [QUERY->APPROVED]", lambda: "APPROVED" in _post("run", {
            "json_input": {"intent":"query","action":"find","entity":"users",
                           "constraint_set":[{"left":"age","operator":">","right":30}]},
            "nl_input":"test","role":"viewer"})["explanation"]["overall_decision"]),
        ("POST /run [INJECTION->BLOCK]",lambda: _post("run", {
            "json_input": {"intent":"query","action":"find","entity":"users",
                           "constraint_set":[{"left":"name","operator":"==",
                                              "right":"'; DROP TABLE users --"}]},
            "nl_input":"inj","role":"viewer"})["explanation"]["overall_decision"] == "BLOCKED"),
        ("POST /run [DEL no WHERE]",    lambda: _post("run", {
            "json_input": {"intent":"delete","action":"delete","entity":"orders",
                           "constraint_set":[]},
            "nl_input":"del","role":"admin"})["explanation"]["overall_decision"] == "BLOCKED"),
        ("GET  /self-healing/proposals",lambda: "summary" in _get("self-healing/proposals")),
        ("POST /run-all-tests 20/20",   lambda: _post("run-all-tests",{"role":"admin"})["passed"] == 20),
        ("GET  /ontology",              lambda: len(_get("ontology").get("entities",{})) >= 5),
        ("GET  /policy",                lambda: "sensitive_actions" in _get("policy")),
        ("GET  /security-patterns",     lambda: len(_get("security-patterns").get("sql_injection_patterns",[])) >= 10),
        ("POST /chatgpt-prompt",        lambda: len(_post("chatgpt-prompt",{"nl_input":"test"}).get("prompt","")) > 100),
    ]

    print("\n" + "=" * 65)
    print("  NL-to-Code Compiler  |  API Smoke Test Results")
    print("=" * 65)
    passed = 0
    for label, fn in tests_to_run:
        try:
            ok = fn()
            icon = "[PASS]" if ok else "[FAIL]"
            if ok: passed += 1
        except Exception as e:
            icon = "[FAIL]"
            label += f" -- ERROR: {e}"
        print(f"  {icon}  {label}")
    print("=" * 65)
    print(f"  {passed}/{len(tests_to_run)} passed")
    print("=" * 65)
    sys.exit(0 if passed == len(tests_to_run) else 1)
