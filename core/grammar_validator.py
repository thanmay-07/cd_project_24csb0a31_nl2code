"""
core/grammar_validator.py
Validates the structure of each constraint in the parsed JSON using
the Lark grammar, AND validates that the entity and action fields
belong to the known sets from the ontology.

If an AI-generated JSON contains an entity like 'ghost_entity' that the
ontology does not know, the grammar stage FAILS immediately with a clear
reason — stopping the pipeline before expensive downstream stages run.
"""
import sys, os, json
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from grammar.parser import parse_constraint, tree_to_dict

_ONTOLOGY_PATH = os.path.join(os.path.dirname(__file__), "..", "knowledge", "ontology.json")


def _load_ontology() -> dict:
    with open(_ONTOLOGY_PATH, encoding="utf-8") as f:
        return json.load(f)


def _constraint_to_expr(cs: dict) -> str:
    """Convert a constraint dict to a string for grammar parsing."""
    left  = str(cs.get("left",  ""))
    op    = str(cs.get("operator", ""))
    right = cs.get("right", "")

    op_map = {"==": "==", "=": "==", "!=": "!=",
              ">": ">", "<": "<", ">=": ">=", "<=": "<="}
    op = op_map.get(op, op)

    if isinstance(right, str) and not right.replace(".", "").replace("-", "").isdigit():
        if right.lower() not in ("true", "false", "null"):
            right = f'"{right}"'

    return f"{left} {op} {right}"


def validate_grammar(parsed_json: dict) -> dict:
    """
    Validate:
      1. Entity exists in ontology  (NEW — fails fast with clear reason)
      2. Action is a known action   (NEW — warns on unknown action)
      3. All constraint expressions are syntactically valid

    Returns:
    {
      "valid": bool,
      "entity_in_ontology": bool,          # NEW
      "entity_validation_reason": str,     # NEW — plain-English reason
      "constraint_results": [...]
      "errors": [str],
      "reasoning": [str],                  # NEW — plain-English per-step
      "audit": [str]
    }
    """
    onto = _load_ontology()
    known_entities = set(onto.get("entities", {}).keys())
    valid_actions  = set(onto.get("valid_actions", []))
    valid_intents  = set(onto.get("valid_intents", []))

    entity = str(parsed_json.get("entity", "")).strip().lower()
    action = str(parsed_json.get("action", "")).strip().lower()
    intent = str(parsed_json.get("intent", "")).strip().lower()

    result = {
        "valid":                   True,
        "entity_in_ontology":      True,
        "entity_validation_reason": "",
        "constraint_results":       [],
        "errors":                   [],
        "reasoning":                [],
        "audit":                    []
    }

    # ── Check 1: Entity must be in ontology ──────────────────────────────
    if entity and entity not in known_entities:
        result["valid"]              = False
        result["entity_in_ontology"] = False
        reason = (
            f"Entity '{entity}' was returned by the AI but does NOT exist in the "
            f"ontology (known entities: {sorted(known_entities)}). "
            f"This means the AI either hallucinated the entity name or the ontology "
            f"needs to be expanded via the Self-Healing panel. "
            f"The pipeline is stopped at Grammar stage to prevent processing unknown data structures."
        )
        result["entity_validation_reason"] = reason
        result["errors"].append(f"UNKNOWN ENTITY: {reason}")
        result["reasoning"].append(
            f"🔴 Grammar Fail — Unknown Entity: The AI returned entity='{entity}' which is not "
            f"registered in ontology.json. Known entities are: {sorted(known_entities)}. "
            f"Failing early at Grammar stage is more efficient than letting an unknown entity "
            f"propagate through all 8 pipeline stages. "
            f"Fix: Add '{entity}' to ontology.json via Self-Healing → Approve Proposal."
        )
        result["audit"].append(
            f"Grammar: FAILED — Entity '{entity}' not in ontology. "
            f"Known: {sorted(known_entities)}."
        )
    else:
        result["entity_validation_reason"] = (
            f"Entity '{entity}' is registered in the ontology with "
            f"{len(onto.get('entities',{}).get(entity,{}).get('fields',{}))} known fields."
        )
        result["reasoning"].append(
            f"✅ Entity '{entity}' found in ontology. "
            f"Fields available: {list(onto.get('entities',{}).get(entity,{}).get('fields',{}).keys())}."
        )
        result["audit"].append(f"Grammar: Entity '{entity}' — found in ontology. OK.")

    # ── Check 2: Action must be known ────────────────────────────────────
    if action and action not in valid_actions:
        result["reasoning"].append(
            f"⚠ Action '{action}' is not in the ontology's valid_actions list "
            f"({sorted(valid_actions)}). This may indicate a misspelled or hallucinated action. "
            f"Proceeding with caution but downstream stages may reject it."
        )
        result["audit"].append(f"Grammar: WARN — Action '{action}' not in valid_actions.")
    else:
        result["audit"].append(f"Grammar: Action '{action}' — valid. OK.")

    # ── Check 3: Intent must be known ────────────────────────────────────
    if intent and intent not in valid_intents:
        result["audit"].append(f"Grammar: WARN — Intent '{intent}' not in valid_intents.")
    else:
        result["audit"].append(f"Grammar: Intent '{intent}' — valid. OK.")

    # ── Check 4: Constraint expression syntax ────────────────────────────
    constraints = parsed_json.get("constraint_set", [])

    if not constraints:
        result["audit"].append(
            "Grammar: No constraints to validate — structure is trivially valid "
            "(empty constraint_set means no WHERE clause conditions)."
        )
        result["reasoning"].append(
            "ℹ No constraints in constraint_set. This query has no WHERE clause — "
            "it will operate on ALL records of the entity. "
            "This is allowed but the Policy Engine will warn about unconstrained operations."
        )
        return result

    for i, cs in enumerate(constraints):
        # Skip logical-only entries
        op = str(cs.get("operator", "")).upper()
        if op in ("AND", "OR"):
            result["constraint_results"].append({
                "index": i, "expr": f"LOGICAL:{op}", "valid": True,
                "error": None, "tree": {"rule": "logical_op", "value": op}
            })
            result["audit"].append(
                f"Grammar[{i}]: Logical connector '{op}' — "
                f"joins the previous and next constraint conditions."
            )
            result["reasoning"].append(
                f"ℹ Constraint[{i}]: '{op}' is a logical connector, not a data condition — skipped structural parse."
            )
            continue

        expr = _constraint_to_expr(cs)
        tree, error = parse_constraint(expr)

        entry = {
            "index": i, "expr": expr,
            "valid": error is None, "error": error,
            "tree":  tree_to_dict(tree) if tree else {}
        }
        result["constraint_results"].append(entry)

        left_field  = str(cs.get("left", "?"))
        right_value = cs.get("right", "?")

        if error:
            result["valid"] = False
            result["errors"].append(f"Constraint[{i}] '{expr}': {error}")
            result["audit"].append(f"Grammar[{i}]: FAILED — '{expr}' → {error}")
            result["reasoning"].append(
                f"🔴 Constraint[{i}] FAILED: The expression '{expr}' could not be parsed by "
                f"the Lark grammar. Error: {error}. "
                f"This usually means the AI returned a malformed constraint — e.g., "
                f"missing left field, unsupported operator, or non-standard value format."
            )
        else:
            result["audit"].append(f"Grammar[{i}]: OK — '{expr}' parsed successfully.")
            result["reasoning"].append(
                f"✅ Constraint[{i}]: '{expr}' — valid. "
                f"Field='{left_field}', Operator='{cs.get('operator','?')}', Value='{right_value}'. "
                f"This constraint will filter records where {left_field} {cs.get('operator','?')} {right_value}."
            )

    return result
