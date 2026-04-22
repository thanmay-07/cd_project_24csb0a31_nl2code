"""
core/pipeline.py
Master pipeline orchestrator.
Runs all stages in order, collects outputs, and returns a complete result dict.
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.grammar_validator  import validate_grammar
from core.semantic_analyzer  import analyze_semantics
from core.security_analyzer  import analyze_security
from core.policy_engine      import evaluate_policies
from core.ir_generator       import generate_ir
from core.ast_builder        import build_ast
from core.code_generator     import generate_code
from core.explainability     import generate_explanation
from core.self_healing       import SelfHealingEngine
from nlp.constraint_normalizer import normalize_parsed_json


def run_pipeline(parsed_json: dict,
                 nl_input: str = "",
                 user_role: str = "viewer",
                 save_self_healing: bool = True) -> dict:
    """
    Run the full compiler pipeline on a validated JSON dict.

    Args:
        parsed_json: dict from chatgpt_bridge.parse_and_validate_json()
        nl_input: original NL string (for audit log)
        user_role: role for policy checks (default: viewer)
        save_self_healing: persist unknown patterns to disk (default: True)

    Returns: full pipeline result dict
    """
    import time
    healer = SelfHealingEngine()

    metrics = {"stage_times": {}}
    
    # ── Step 0: Normalize operators & values ─────────────────────────────
    t0 = time.perf_counter()
    parsed_json = normalize_parsed_json(parsed_json)
    metrics["stage_times"]["0_normalize"] = (time.perf_counter() - t0) * 1000

    # ── Stage 1: Grammar Validation ──────────────────────────────────────
    t0 = time.perf_counter()
    grammar_result = validate_grammar(parsed_json)
    metrics["stage_times"]["1_grammar"] = (time.perf_counter() - t0) * 1000

    # ── Stage 2: Semantic Analysis ───────────────────────────────────────
    t0 = time.perf_counter()
    semantic_result = analyze_semantics(parsed_json, self_healer=healer)
    metrics["stage_times"]["2_semantic"] = (time.perf_counter() - t0) * 1000

    # ── Stage 3: Security Analysis ───────────────────────────────────────
    t0 = time.perf_counter()
    security_result = analyze_security(parsed_json)
    metrics["stage_times"]["3_security"] = (time.perf_counter() - t0) * 1000

    # ── Stage 4: Policy Engine ───────────────────────────────────────────
    t0 = time.perf_counter()
    policy_result = evaluate_policies(
        parsed_json,
        user_role=user_role,
        semantic_result=semantic_result
    )
    metrics["stage_times"]["4_policy"] = (time.perf_counter() - t0) * 1000

    # ── Stage 5: IR Generation ───────────────────────────────────────────
    t0 = time.perf_counter()
    ir = generate_ir(parsed_json, grammar_result, semantic_result,
                     security_result, policy_result)
    metrics["stage_times"]["5_ir"] = (time.perf_counter() - t0) * 1000

    # ── Stage 6: AST Building ─────────────────────────────────────────────
    t0 = time.perf_counter()
    ast = build_ast(ir)
    metrics["stage_times"]["6_ast"] = (time.perf_counter() - t0) * 1000

    # ── Stage 7: Code Generation ─────────────────────────────────────────
    t0 = time.perf_counter()
    code_result = generate_code(ast)
    metrics["stage_times"]["7_code"] = (time.perf_counter() - t0) * 1000

    # ── Stage 8: Explainability ───────────────────────────────────────────
    t0 = time.perf_counter()
    explanation = generate_explanation(
        nl_input, parsed_json,
        grammar_result, semantic_result,
        security_result, policy_result,
        ir, ast, code_result
    )
    metrics["stage_times"]["8_explain"] = (time.perf_counter() - t0) * 1000

    # ── Self-Healing: propose rules from unknowns ─────────────────────────
    t0 = time.perf_counter()
    proposals = healer.propose_rules()
    if save_self_healing:
        healer.save()
    metrics["stage_times"]["self_healing"] = (time.perf_counter() - t0) * 1000
    
    # Calculate Overall Complexity
    metrics["complexity_words"] = len(nl_input.strip().split()) if nl_input else 0
    metrics["complexity_nodes"] = len(parsed_json.get("constraint_set", [])) if isinstance(parsed_json, dict) else 0
    metrics["code_lines"] = len(code_result.get("python_code", "").splitlines())

    return {
        "status": "ok",
        "nl_input": nl_input,
        "parsed_json": parsed_json,
        "grammar":  grammar_result,
        "semantic": semantic_result,
        "security": security_result,
        "policy":   policy_result,
        "ir":       ir,
        "ast":      ast,
        "code":     code_result,
        "explanation": explanation,
        "metrics": metrics,
        "self_healing": {
            "session_events": healer.get_session_events(),
            "new_proposals":  proposals,
            "summary":        healer.get_summary()
        }
    }
