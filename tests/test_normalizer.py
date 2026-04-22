"""
tests/test_normalizer.py
Unit tests for the constraint normalizer.
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import unittest
from nlp.constraint_normalizer import (
    normalize_operator, normalize_value, normalize_constraint, normalize_parsed_json
)


class TestNormalizeOperator(unittest.TestCase):
    def test_greater_than(self):
        self.assertEqual(normalize_operator("greater than"), ">")

    def test_equals(self):
        self.assertEqual(normalize_operator("equals"), "==")

    def test_is(self):
        self.assertEqual(normalize_operator("is"), "==")

    def test_less_than(self):
        self.assertEqual(normalize_operator("less than"), "<")

    def test_at_least(self):
        self.assertEqual(normalize_operator("at least"), ">=")

    def test_at_most(self):
        self.assertEqual(normalize_operator("at most"), "<=")

    def test_passthrough_symbol(self):
        self.assertEqual(normalize_operator(">"), ">")
        self.assertEqual(normalize_operator("=="), "==")
        self.assertEqual(normalize_operator("!="), "!=")


class TestNormalizeValue(unittest.TestCase):
    def test_integer_string(self):
        self.assertEqual(normalize_value("30"), 30)

    def test_float_string(self):
        self.assertAlmostEqual(normalize_value("3.14"), 3.14)

    def test_boolean_true(self):
        self.assertEqual(normalize_value("true"), True)

    def test_boolean_false(self):
        self.assertEqual(normalize_value("false"), False)

    def test_null(self):
        self.assertIsNone(normalize_value("null"))

    def test_string_passthrough(self):
        self.assertEqual(normalize_value("engineering"), "engineering")
        self.assertEqual(normalize_value("pending"), "pending")

    def test_quoted_string(self):
        self.assertEqual(normalize_value('"hello"'), "hello")


class TestNormalizeConstraint(unittest.TestCase):
    def test_nl_operator(self):
        cs = {"left": "age", "operator": "greater than", "right": "30"}
        result = normalize_constraint(cs)
        self.assertEqual(result["operator"], ">")
        self.assertEqual(result["right"], 30)

    def test_logical_passthrough(self):
        cs = {"left": "x", "operator": "AND", "right": "y"}
        self.assertEqual(normalize_constraint(cs), cs)

    def test_strip_whitespace(self):
        cs = {"left": "  salary  ", "operator": "equals", "right": "50000"}
        result = normalize_constraint(cs)
        self.assertEqual(result["left"], "salary")
        self.assertEqual(result["operator"], "==")
        self.assertEqual(result["right"], 50000)


class TestNormalizeParsedJson(unittest.TestCase):
    def test_full_normalization(self):
        raw = {
            "intent": "QUERY",
            "action": "FIND",
            "entity": "Users",
            "constraint_set": [
                {"left": "age", "operator": "greater than", "right": "25"},
                {"left": "is_active", "operator": "equals", "right": "true"}
            ]
        }
        result = normalize_parsed_json(raw)
        self.assertEqual(result["intent"], "query")
        self.assertEqual(result["entity"], "users")
        self.assertEqual(result["constraint_set"][0]["operator"], ">")
        self.assertEqual(result["constraint_set"][0]["right"], 25)
        self.assertEqual(result["constraint_set"][1]["right"], True)

    def test_pipeline_accepts_nl_operators(self):
        """Normalizer feeds correctly into the pipeline."""
        from core.pipeline import run_pipeline
        result = run_pipeline({
            "intent": "query",
            "action": "find",
            "entity": "users",
            "constraint_set": [{"left": "age", "operator": "greater than", "right": "30"}]
        }, nl_input="nl op test")
        self.assertIn(result["explanation"]["overall_decision"],
                      ("APPROVED", "APPROVED_WITH_WARNINGS"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
