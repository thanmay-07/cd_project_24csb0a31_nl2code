"""
tests/test_pipeline.py
Unit tests for each pipeline stage.
"""
import sys, os, json
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import unittest
from core.grammar_validator  import validate_grammar
from core.semantic_analyzer  import analyze_semantics
from core.security_analyzer  import analyze_security
from core.policy_engine      import evaluate_policies
from core.ir_generator       import generate_ir
from core.ast_builder        import build_ast
from core.code_generator     import generate_code
from core.pipeline           import run_pipeline


# ─── Sample inputs ──────────────────────────────────────────────────────────

GOOD_JSON = {
    "intent": "query", "action": "find", "entity": "users",
    "constraint_set": [{"left": "age", "operator": ">", "right": 30}]
}

BAD_ENTITY_JSON = {
    "intent": "query", "action": "find", "entity": "xyzzy_nebula",
    "constraint_set": [{"left": "warp_factor", "operator": ">", "right": 9}]
}

INJECTION_JSON = {
    "intent": "query", "action": "find", "entity": "users",
    "constraint_set": [{"left": "name", "operator": "==",
                        "right": "'; DROP TABLE users --"}]
}

DELETE_NO_WHERE = {
    "intent": "delete", "action": "delete", "entity": "orders",
    "constraint_set": []
}

DELETE_WITH_WHERE = {
    "intent": "delete", "action": "delete", "entity": "orders",
    "constraint_set": [{"left": "status", "operator": "==", "right": "cancelled"}]
}


class TestGrammarValidator(unittest.TestCase):
    def test_valid_constraint(self):
        result = validate_grammar(GOOD_JSON)
        self.assertTrue(result["valid"])

    def test_empty_constraints_valid(self):
        result = validate_grammar({"constraint_set": []})
        self.assertTrue(result["valid"])


class TestSemanticAnalyzer(unittest.TestCase):
    def test_known_entity(self):
        result = analyze_semantics(GOOD_JSON)
        self.assertTrue(result["entity_valid"])

    def test_unknown_entity(self):
        result = analyze_semantics(BAD_ENTITY_JSON)
        self.assertFalse(result["entity_valid"])
        self.assertIn("xyzzy_nebula", result["unknown_entities"])


class TestSecurityAnalyzer(unittest.TestCase):
    def test_clean_input(self):
        result = analyze_security(GOOD_JSON)
        self.assertEqual(result["risk_score"], 0)
        self.assertTrue(result["safe"])

    def test_sql_injection(self):
        result = analyze_security(INJECTION_JSON)
        self.assertFalse(result["safe"])
        self.assertTrue(result["blocked"])

    def test_risk_score_increases(self):
        result = analyze_security(INJECTION_JSON)
        self.assertGreater(result["risk_score"], 0)


class TestPolicyEngine(unittest.TestCase):
    def test_delete_without_where_blocked(self):
        result = evaluate_policies(DELETE_NO_WHERE, user_role="admin")
        self.assertFalse(result["compliant"])
        self.assertTrue(result["blocked"])

    def test_delete_viewer_role_blocked(self):
        result = evaluate_policies(DELETE_WITH_WHERE, user_role="viewer")
        self.assertFalse(result["compliant"])

    def test_delete_admin_with_where_allowed(self):
        result = evaluate_policies(DELETE_WITH_WHERE, user_role="admin")
        # Admin with WHERE: should not be blocked by WHERE check
        # May still require confirmation
        block_reasons = result.get("violations", [])
        where_blocks = [v for v in block_reasons if "WHERE" in v]
        self.assertEqual(len(where_blocks), 0)


class TestIRGenerator(unittest.TestCase):
    def test_ir_structure(self):
        g = validate_grammar(GOOD_JSON)
        s = analyze_semantics(GOOD_JSON)
        sec = analyze_security(GOOD_JSON)
        p = evaluate_policies(GOOD_JSON, user_role="viewer")
        ir = generate_ir(GOOD_JSON, g, s, sec, p)
        self.assertIn("node_type", ir)
        self.assertIn("security_flags", ir)
        self.assertIn("policy_flags", ir)
        self.assertEqual(ir["entity"], "users")

    def test_ir_blocked_on_injection(self):
        g = validate_grammar(INJECTION_JSON)
        s = analyze_semantics(INJECTION_JSON)
        sec = analyze_security(INJECTION_JSON)
        p = evaluate_policies(INJECTION_JSON, user_role="viewer")
        ir = generate_ir(INJECTION_JSON, g, s, sec, p)
        self.assertTrue(ir["blocked"])


class TestCodeGenerator(unittest.TestCase):
    def test_python_code_generated(self):
        result = run_pipeline(GOOD_JSON, nl_input="test", user_role="viewer")
        self.assertIn("def ", result["code"]["python_code"])

    def test_sql_code_generated(self):
        result = run_pipeline(GOOD_JSON, nl_input="test", user_role="viewer")
        self.assertIn("SELECT", result["code"]["sql_code"])

    def test_blocked_code_marked(self):
        result = run_pipeline(DELETE_NO_WHERE, nl_input="test", user_role="viewer")
        self.assertTrue(result["ir"]["blocked"])


class TestFullPipeline(unittest.TestCase):
    def test_approved_decision(self):
        result = run_pipeline(GOOD_JSON, nl_input="find users over 30", user_role="viewer")
        self.assertIn(result["explanation"]["overall_decision"],
                      ("APPROVED", "APPROVED_WITH_WARNINGS"))

    def test_blocked_on_injection(self):
        result = run_pipeline(INJECTION_JSON, nl_input="injection test", user_role="viewer")
        self.assertEqual(result["explanation"]["overall_decision"], "BLOCKED")

    def test_self_healing_triggered_on_unknown_entity(self):
        result = run_pipeline(BAD_ENTITY_JSON, nl_input="unknown entity", user_role="viewer")
        sh = result["self_healing"]
        self.assertGreater(sh["summary"]["unknown_entities"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
