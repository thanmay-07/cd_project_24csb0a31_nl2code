"""
nlp/constraint_normalizer.py
Normalizes raw constraint expressions extracted from natural language
into the structured { left, operator, right } format expected by the pipeline.

This is now used as a pre-processing utility before passing to the grammar validator.
"""
import re


# Operator alias map: natural language → canonical operator
_OP_ALIASES = {
    "equals":           "==",
    "equal to":         "==",
    "is":               "==",
    "is equal to":      "==",
    "not equal":        "!=",
    "not equal to":     "!=",
    "greater than":     ">",
    "more than":        ">",
    "above":            ">",
    "greater than or equal to": ">=",
    "at least":         ">=",
    "less than":        "<",
    "below":            "<",
    "fewer than":       "<",
    "less than or equal to":    "<=",
    "at most":          "<=",
    "=":                "==",
}


def normalize_operator(raw_op: str) -> str:
    """Normalize a natural language or symbolic operator to canonical form."""
    raw_lower = raw_op.strip().lower()
    return _OP_ALIASES.get(raw_lower, raw_op.strip())


def normalize_value(val: str):
    """
    Normalize a string value to its Python type if possible.
    Returns int, float, bool, None, or str.
    """
    v = val.strip().strip('"').strip("'")
    v_lower = v.lower()

    if v_lower == "null":   return None
    if v_lower == "true":   return True
    if v_lower == "false":  return False

    try: return int(v)
    except ValueError: pass
    try: return float(v)
    except ValueError: pass

    return v


def normalize_constraint(cs: dict) -> dict:
    """
    Normalize a single constraint dict:
    - normalizes operator aliases
    - casts right-side value to correct Python type
    - strips whitespace from field names

    Input:  {"left": "age", "operator": "greater than", "right": "30"}
    Output: {"left": "age", "operator": ">", "right": 30}
    """
    op = cs.get("operator", "")
    # Skip logical connectors
    if str(op).upper() in ("AND", "OR", "NOT"):
        return cs

    return {
        "left":     str(cs.get("left", "")).strip(),
        "operator": normalize_operator(str(op)),
        "right":    normalize_value(str(cs.get("right", "")))
    }


def normalize_constraint_set(constraint_set: list) -> list:
    """
    Normalize all constraints in a constraint_set list.
    Returns a new list with all operators and values normalized.
    """
    return [normalize_constraint(cs) for cs in constraint_set]


def normalize_parsed_json(parsed_json: dict) -> dict:
    """
    Normalize the full parsed JSON dict:
    - normalizes entity, intent, action (lowercase strip)
    - normalizes all constraint_set entries

    Returns a new dict (does not mutate input).
    """
    return {
        "intent":         str(parsed_json.get("intent", "")).lower().strip(),
        "action":         str(parsed_json.get("action", "")).lower().strip(),
        "entity":         str(parsed_json.get("entity", "")).lower().strip(),
        "constraint_set": normalize_constraint_set(
            parsed_json.get("constraint_set", [])
        )
    }
