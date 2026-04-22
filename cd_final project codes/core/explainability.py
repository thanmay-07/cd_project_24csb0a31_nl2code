"""
core/explainability.py
Generates human-readable, transparent step-by-step audit explanation
of EVERY pipeline decision — not just what happened, but WHY.

Each stage includes:
  - What was checked
  - What was found
  - Why the decision was made (plain English)
  - What minimum security it ensures
  - What to do to fix blocked inputs
"""
from datetime import datetime


def _icon(status: str) -> str:
    s = status.upper()
    if "BLOCK" in s or "FAIL" in s or "CRITICAL" in s:
        return "🔴"
    if "WARN" in s or "PII" in s:
        return "🟡"
    if "OK" in s or "PASS" in s:
        return "🟢"
    return "🔵"


def generate_explanation(
    nl_input:        str,
    parsed_json:     dict,
    grammar_result:  dict,
    semantic_result: dict,
    security_result: dict,
    policy_result:   dict,
    ir:              dict,
    ast:             dict,
    code_result:     dict
) -> dict:
    """
    Compile a full transparent audit explanation from all pipeline stage results.
    Every decision includes WHY it was made in plain English.
    """
    ts     = datetime.utcnow().isoformat() + "Z"
    stages = []

    entity      = parsed_json.get("entity", "?")
    action      = parsed_json.get("action", "?")
    intent      = parsed_json.get("intent", "?")
    n_cs        = len(parsed_json.get("constraint_set", []))

    # ════════════════════════════════════════════════════
    # STAGE 1 — AI Assistant JSON Input
    # ════════════════════════════════════════════════════
    stages.append({
        "stage":  "1. AI Assistant (ChatGPT) JSON Input",
        "status": "OK",
        "summary": (
            f"Received structured JSON from AI. "
            f"Intent='{intent}', Action='{action}', Entity='{entity}', "
            f"{n_cs} constraint(s)."
        ),
        "decisions": [
            f"Intent     : {intent}",
            f"Action     : {action}",
            f"Entity     : {entity}",
            f"Constraints: {n_cs} item(s)",
        ],
        "reasoning": [
            f"The natural language input was converted to a structured JSON "
            f"by the AI. This JSON is the input to all downstream pipeline stages. "
            f"Intent tells us what KIND of operation this is (query/delete/update). "
            f"Action is the specific operation verb. Entity is the database table. "
            f"Constraints map to the WHERE clause in the generated SQL."
        ],
        "audit_lines": [
            f"[Stage 1] Input: intent={intent}, action={action}, "
            f"entity={entity}, constraints={n_cs}."
        ]
    })

    # ════════════════════════════════════════════════════
    # STAGE 2 — Grammar Validator
    # ════════════════════════════════════════════════════
    g_ok     = grammar_result.get("valid", True)
    g_status = "PASSED" if g_ok else "FAILED"
    ent_ok   = grammar_result.get("entity_in_ontology", True)
    ent_reason = grammar_result.get("entity_validation_reason", "")
    g_reasoning = grammar_result.get("reasoning", [])

    g_decisions = []
    if not ent_ok:
        g_decisions.append(f"🔴 [FAIL] Entity '{entity}' NOT in ontology")
    else:
        g_decisions.append(f"🟢 [OK] Entity '{entity}' validated in ontology")
    for r in grammar_result.get("constraint_results", []):
        icon = "🟢" if r["valid"] else "🔴"
        g_decisions.append(
            f"{icon} [{'OK' if r['valid'] else 'FAIL'}] '{r['expr']}'"
            + (f" → {r['error']}" if r.get("error") else "")
        )

    why_grammar = (
        f"The Grammar Validator performs two jobs: (1) It checks that the entity "
        f"'{entity}' is a real, registered table in the ontology — if the AI hallucinated "
        f"an entity name, the pipeline fails here before any further processing. "
        f"(2) It parses each constraint expression '{entity}.field OP value' using a "
        f"formal Lark grammar to ensure structural validity. "
    )
    if not g_ok:
        why_grammar += (
            f"This stage FAILED because: {ent_reason or '; '.join(grammar_result.get('errors', []))}. "
            f"The pipeline stops here — generating code for an unknown entity or "
            f"malformed constraint would produce incorrect SQL."
        )
    else:
        why_grammar += (
            f"All {len(grammar_result.get('constraint_results', []))} constraints "
            f"parsed successfully using the Lark grammar."
        )

    stages.append({
        "stage":   "2. Grammar Validator",
        "status":  g_status,
        "summary": (
            f"Grammar {g_status}. Entity membership: {'PASS' if ent_ok else 'FAIL'}. "
            f"{len(grammar_result.get('constraint_results', []))} constraint(s) checked."
        ),
        "decisions":  g_decisions,
        "reasoning":  g_reasoning if g_reasoning else [why_grammar],
        "audit_lines": grammar_result.get("audit", [])
    })

    # ════════════════════════════════════════════════════
    # STAGE 3 — Semantic Analyzer
    # ════════════════════════════════════════════════════
    s_ok     = semantic_result.get("valid", True)
    s_status = "PASSED" if s_ok else "FAILED"

    s_decisions = []
    for fr in semantic_result.get("field_results", []):
        icon = "🟢" if fr["valid"] else "🔴"
        pii_tag = " [⚠ PII]" if fr.get("pii") else ""
        s_decisions.append(
            f"{icon} [{'OK' if fr['valid'] else 'FAIL'}] "
            f"Field '{fr['field']}': declared={fr.get('declared_type','?')}, "
            f"inferred={fr.get('inferred_type','?')}{pii_tag}"
        )
    for uf in semantic_result.get("unknown_fields", []):
        s_decisions.append(f"🟡 [UNKNOWN FIELD] '{uf}' — not in ontology for '{entity}'")
    for w in semantic_result.get("warnings", []):
        s_decisions.append(f"🟡 WARN: {w}")

    why_semantic = (
        f"The Semantic Analyzer checks that each constraint field name "
        f"(e.g. 'age', 'salary') actually exists in the ontology definition of '{entity}'. "
        f"It also checks type compatibility: if the ontology says 'age' is an integer, "
        f"but the AI put a string value, this stage flags it. "
        f"PII fields (name, email, salary) are flagged here so downstream stages "
        f"can add data-privacy warnings. "
        f"Unknown fields trigger the Self-Healing Engine to propose adding them to the ontology."
    )

    stages.append({
        "stage":  "3. Semantic Analyzer (Ontology)",
        "status": s_status,
        "summary": (
            f"Entity '{entity}': {'FOUND' if semantic_result.get('entity_valid') else 'UNKNOWN'}. "
            f"{len(semantic_result.get('unknown_fields', []))} unknown field(s). "
            f"{len(semantic_result.get('field_results', []))} fields type-checked."
        ),
        "decisions":  s_decisions or ["🟢 No field issues detected."],
        "reasoning":  [why_semantic] + semantic_result.get("audit", [])[:3],
        "audit_lines": semantic_result.get("audit", [])
    })

    # ════════════════════════════════════════════════════
    # STAGE 4 — Security Analyzer
    # ════════════════════════════════════════════════════
    sec_ok     = security_result.get("safe", True)
    sec_status = "PASSED" if sec_ok else "BLOCKED"
    taut       = security_result.get("tautology_result", {})
    proposals  = security_result.get("policy_proposals", [])

    sec_decisions = []
    for v in security_result.get("violations", []):
        sec_decisions.append(
            f"🔴 [{v['severity']}] {v['category']} in '{v['field']}': '{v['pattern']}'"
        )
    if taut.get("has_tautology"):
        for t in taut["tautologies"]:
            sec_decisions.append(f"🔴 [TAUTOLOGY] '{t['expr']}' — always true!")
    for sf in taut.get("sensitive_fields", []):
        sec_decisions.append(f"🟡 [SENSITIVE FIELD] '{sf['field']}' — no protection rule")
    for sv in taut.get("suspicious_values", []):
        sec_decisions.append(f"🟡 [SUSPICIOUS VALUE] in '{sv['field']}': {sv['reason'][:60]}")
    if not sec_decisions:
        sec_decisions = ["🟢 No security threats detected."]

    # Collect policy proposals triggered
    proposal_lines = []
    for p in proposals:
        proposal_lines.append(
            f"💡 POLICY PROPOSAL: {p.get('description','')[:120]} "
            f"[Subtype: {p.get('subtype','')}]"
        )

    why_security = (
        f"The Security Analyzer applies {{}}-pattern matching against known attack signatures "
        f"(SQL injection, command injection, dangerous keywords) and additionally runs "
        f"the Tautology Detector. "
        f"SQL Injection (e.g. '; DROP TABLE') works by escaping the query string and appending "
        f"malicious SQL commands. "
        f"Tautologies (e.g. 1=1, age>=0) bypass WHERE clauses by making them always true — "
        f"exposing every record in the database without authentication. "
        f"Sensitive fields (password, token, ssn) must never be compared in plain text — "
        f"passwords must be hashed using bcrypt/argon2 which uses a one-way function "
        f"requiring billions of operations to reverse. "
        f"Risk score: {security_result.get('risk_score', 0)} "
        f"(threshold: {50})."
    )
    if not sec_ok:
        why_security += (
            f" This input is BLOCKED because the risk score or a critical pattern "
            f"violation exceeded safe limits. "
            f"If this is legitimate, the input must be sanitized: "
            f"use parameterized queries, escape special characters, "
            f"and never allow user-controlled values in SQL keywords."
        )

    all_sec_reasoning = security_result.get("reasoning", []) + ([why_security] if not security_result.get("reasoning") else [])
    if proposal_lines:
        all_sec_reasoning += proposal_lines

    stages.append({
        "stage":  "4. Security Analyzer",
        "status": sec_status,
        "summary": (
            f"Risk score: {security_result.get('risk_score', 0)}. "
            f"{len(security_result.get('violations', []))} injection violation(s). "
            f"Tautologies: {len(taut.get('tautologies', []))}. "
            f"Sensitive fields: {len(taut.get('sensitive_fields', []))}. "
            f"Policy proposals: {len(proposals)}."
        ),
        "decisions":  sec_decisions,
        "reasoning":  all_sec_reasoning,
        "audit_lines": security_result.get("audit", [])
    })

    # ════════════════════════════════════════════════════
    # STAGE 5 — Policy Engine
    # ════════════════════════════════════════════════════
    pol_ok     = policy_result.get("compliant", True)
    pol_status = "PASSED" if pol_ok else "BLOCKED"

    pol_decisions = []
    for v in policy_result.get("violations", []):
        # v may be a string or dict
        if isinstance(v, dict):
            vtype = v.get("type","violation")
            pol_decisions.append(f"🔴 VIOLATION [{vtype}]: {v.get('message', str(v))}")
        else:
            pol_decisions.append(f"🔴 VIOLATION: {v}")
    for w in policy_result.get("warnings", []):
        pol_decisions.append(f"🟡 WARN: {w}")
    for p in policy_result.get("pii_fields_accessed", []):
        pol_decisions.append(f"ℹ️  PII field accessed: '{p}'")
    if not pol_decisions:
        pol_decisions = ["🟢 All policy rules satisfied."]

    violated_rules = policy_result.get("violations", [])
    why_policy = (
        f"The Policy Engine enforces business and security rules that go beyond "
        f"syntax checks. Key rules: "
        f"(1) DELETE/UPDATE must have a WHERE clause — without it, ALL records would be "
        f"modified or deleted, which is irreversible and catastrophic. "
        f"(2) Role-based access — only admin/dba can perform DELETE operations. "
        f"A 'viewer' trying to delete data is a privilege escalation attempt. "
        f"(3) PII access — accessing fields like name, salary, email triggers a "
        f"GDPR/HIPAA data-privacy warning so the operation can be logged and audited. "
        f"Applied rules: {policy_result.get('applied_rules', ['none'])}. "
    )
    if not pol_ok:
        viol_str = "; ".join(
            (v.get("message", str(v)) if isinstance(v, dict) else str(v))
            for v in violated_rules[:3]
        )
        why_policy += (
            f"BLOCKED because: {viol_str}. "
            f"To fix: use a role with sufficient permissions, "
            f"add a WHERE clause, or request policy expansion via Self-Healing."
        )
    else:
        why_policy += "All policy constraints satisfied."

    stages.append({
        "stage":  "5. Policy Engine",
        "status": pol_status,
        "summary": (
            f"Compliance: {pol_status}. "
            f"Applied rules: {policy_result.get('applied_rules', [])}. "
            f"PII fields: {policy_result.get('pii_fields_accessed', [])}. "
            f"Requires confirmation: {policy_result.get('requires_confirmation', False)}."
        ),
        "decisions":  pol_decisions,
        "reasoning":  [why_policy],
        "audit_lines": policy_result.get("audit", [])
    })

    # ════════════════════════════════════════════════════
    # STAGE 6 — IR Generator
    # ════════════════════════════════════════════════════
    ir_status = "OK" if not ir.get("blocked") else "BLOCKED"
    ir_decisions = [
        f"Node type      : {ir.get('node_type')}",
        f"Risk score     : {ir.get('security_flags', {}).get('risk_score', 0)}",
        f"Sensitive action: {ir.get('policy_flags', {}).get('sensitive', False)}",
        f"Blocked        : {ir.get('blocked')}",
        f"PII fields     : {ir.get('pii_fields', [])}",
    ] + [f"🔴 BLOCK REASON: {r}" for r in ir.get("block_reasons", [])]

    why_ir = (
        f"The IR (Intermediate Representation) Generator translates the validated "
        f"pipeline data into a language-neutral structured form that the code generators "
        f"(Python, SQL) can consume. "
        f"It consolidates all security flags, policy flags, and block decisions "
        f"from the upstream stages. "
        f"If any stage blocked the operation, the IR is marked blocked=True and "
        f"carries the block reasons forward to the code generator, "
        f"which will output a commented-out 'BLOCKED' code stub instead of executable code. "
        f"This ensures that EVEN IF someone bypasses the UI, the generated code itself "
        f"is non-functional and clearly marked as blocked."
    )

    stages.append({
        "stage":  "6. IR Generator",
        "status": ir_status,
        "summary": (
            f"IR type: {ir.get('node_type')}. Blocked: {ir.get('blocked')}. "
            f"PII fields in IR: {ir.get('pii_fields', [])}."
        ),
        "decisions":  ir_decisions,
        "reasoning":  [why_ir],
        "audit_lines": ir.get("audit", [])
    })

    # ════════════════════════════════════════════════════
    # STAGE 7 — AST Builder
    # ════════════════════════════════════════════════════
    body      = ast.get("program", {}).get("body", {})
    n_conds   = len(body.get("conditions", []))

    why_ast = (
        f"The AST (Abstract Syntax Tree) Builder converts the IR into a tree "
        f"of nodes representing the program structure. "
        f"Each constraint becomes a condition node with: left operand, comparison operator, "
        f"and right operand. Logical connectors (AND/OR) become parent nodes. "
        f"This tree is what code generators traverse to produce executable code. "
        f"Why use a tree? Because trees naturally represent nested conditions "
        f"(e.g. (A AND B) OR C) and make code generation order-independent. "
        f"The AST has {n_conds} condition node(s) for this input."
    )

    stages.append({
        "stage":  "7. AST Builder",
        "status": "OK",
        "summary": f"AST built with {n_conds} condition node(s) for entity '{entity}'.",
        "decisions": [
            f"Program node : {ast.get('program', {}).get('node')}",
            f"Body node    : {body.get('node')}",
            f"Entity       : {body.get('entity')}",
            f"Conditions   : {n_conds}",
        ],
        "reasoning":  [why_ast],
        "audit_lines": ast.get("audit", [])
    })

    # ════════════════════════════════════════════════════
    # STAGE 8 — Code Generator
    # ════════════════════════════════════════════════════
    code_ok     = not code_result.get("blocked")
    code_status = "OK" if code_ok else "BLOCKED"
    py_lines    = len(code_result.get("python_code", "").splitlines())
    sql_lines   = len(code_result.get("sql_code", "").splitlines())

    why_code = (
        f"The Code Generator traverses the AST and produces two outputs: "
        f"(1) A Python function using list comprehension / ORM-style filtering — "
        f"suitable for application-layer use. "
        f"(2) A SQL query string — for direct database execution. "
    )
    if code_ok:
        _cs = parsed_json.get('constraint_set', [])
        _parts = [
            '{} {} {}'.format(c.get('left','?'), c.get('operator','?'), c.get('right','?'))
            for c in _cs if str(c.get('operator','')).upper() not in ('AND','OR')
        ]
        _where = ' AND '.join(_parts) if _parts else '(no conditions)'
        why_code += (
            f'Generated {py_lines} lines of Python and {sql_lines} lines of SQL. '
            f'WHERE clause implemented as: WHERE {_where}. '
            'Always use parameterized queries in production to prevent injection.'
        )
    else:
        why_code += (
            f"Code generation BLOCKED. A blocked code stub is written instead of executable code. "
            f"Block reasons: {'; '.join(ir.get('block_reasons', ['upstream stage blocked']))}. "
            f"The stub contains commented-out code and a BLOCKED marker so it is "
            f"immediately obvious that this code must not be executed."
        )

    stages.append({
        "stage":  "8. Code Generator",
        "status": code_status,
        "summary": (
            f"Python: {py_lines} lines, SQL: {sql_lines} lines. "
            f"Blocked: {code_result.get('blocked')}."
        ),
        "decisions": [
            f"Python code : {py_lines} lines",
            f"SQL query   : {sql_lines} lines",
            f"Blocked     : {code_result.get('blocked')}",
        ],
        "reasoning":  [why_code],
        "audit_lines": code_result.get("audit", [])
    })

    # ════════════════════════════════════════════════════
    # OVERALL DECISION
    # ════════════════════════════════════════════════════
    blocked     = ir.get("blocked", False) or code_result.get("blocked", False)
    has_warnings = bool(
        semantic_result.get("warnings")
        or security_result.get("warnings")
        or policy_result.get("warnings")
        or security_result.get("tautology_result", {}).get("sensitive_fields")
    )

    if blocked:
        overall = "BLOCKED"
        reasons = ir.get("block_reasons", [])
        decision_reason = " | ".join(reasons) if reasons else "See individual stage errors above."
    elif has_warnings:
        overall = "APPROVED_WITH_WARNINGS"
        decision_reason = (
            "Operation approved but warnings exist — review before execution. "
            "Warnings: PII access, sensitive fields, or tautology conditions detected."
        )
    else:
        overall = "APPROVED"
        decision_reason = (
            "All 8 pipeline stages passed. Grammar validated, entity confirmed in ontology, "
            "security scan clean, policy compliant. Code is ready for execution."
        )

    # Natural language summary
    nl_summary = _build_nl_summary(
        nl_input, parsed_json, stages, overall, decision_reason, security_result
    )

    # Full audit log
    full_audit = [f"[{ts}] Pipeline started — NL Input: '{nl_input}'"]
    for stage in stages:
        full_audit.append(f"\n--- {stage['stage']} [{stage['status']}] ---")
        full_audit.extend(stage.get("audit_lines", []))
    full_audit.append(f"\n[FINAL DECISION] {overall}: {decision_reason}")

    return {
        "timestamp":              ts,
        "nl_input":               nl_input,
        "pipeline_stages":        stages,
        "overall_decision":       overall,
        "decision_reason":        decision_reason,
        "natural_language_summary": nl_summary,
        "full_audit_log":         full_audit,
        "policy_proposals":       security_result.get("policy_proposals", [])
    }


def _build_nl_summary(
    nl_input: str, parsed_json: dict, stages: list,
    overall: str, reason: str, security_result: dict
) -> str:
    action   = parsed_json.get("action", "?")
    entity   = parsed_json.get("entity", "?")
    n_cs     = len(parsed_json.get("constraint_set", []))
    risk     = security_result.get("risk_score", 0)
    taut     = security_result.get("tautology_result", {})

    lines = [
        f"INPUT: \"{nl_input}\"",
        f"",
        f"The system processed a '{action}' operation on the '{entity}' entity "
        f"with {n_cs} constraint(s).",
        f"",
        f"Pipeline Results:",
    ]
    for s in stages:
        icon = "✅" if s["status"] in ("OK", "PASSED") else (
               "❌" if s["status"] == "BLOCKED" else "⚠️")
        lines.append(f"  {icon} {s['stage']}: {s['summary']}")

    lines += [
        f"",
        f"Security Risk Score: {risk}/100",
    ]
    if taut.get("has_tautology"):
        lines.append(
            f"⚠ TAUTOLOGY DETECTED: {len(taut['tautologies'])} always-true condition(s) found. "
            f"These bypass WHERE clause filtering."
        )
    if taut.get("sensitive_fields"):
        fnames = [sf["field"] for sf in taut["sensitive_fields"]]
        lines.append(
            f"⚠ SENSITIVE FIELDS: {fnames} accessed. "
            f"These require hash protection and access restriction."
        )

    lines += [
        f"",
        f"🔎 FINAL DECISION: {overall}",
        f"📋 Reason: {reason}",
    ]

    if overall == "BLOCKED":
        lines += [
            f"",
            f"How to fix:",
            f"  • If entity unknown: Add it via Self-Healing → Approve Proposal",
            f"  • If role insufficient: Use admin/dba role for sensitive operations",
            f"  • If injection detected: Remove dangerous SQL keywords from input values",
            f"  • If tautology: Remove always-true conditions (e.g. 1=1, age>=0)",
        ]

    return "\n".join(lines)


def print_explanation(explanation: dict, verbose: bool = True) -> None:
    """Print formatted explanation to console."""
    sep = "=" * 72
    print(f"\n{sep}")
    print(f"  PIPELINE AUDIT REPORT")
    print(f"  NL Input : {explanation['nl_input']}")
    print(f"  Timestamp: {explanation['timestamp']}")
    print(sep)

    for stage in explanation["pipeline_stages"]:
        ok   = stage["status"] in ("OK", "PASSED")
        icon = "[OK]" if ok else "[!!]"
        print(f"\n  {icon} {stage['stage']} -> [{stage['status']}]")
        print(f"     {stage['summary']}")
        if verbose:
            for d in stage.get("decisions", []):
                safe = d.encode("ascii", "replace").decode("ascii")
                print(f"       {safe}")
            for r in stage.get("reasoning", []):
                safe = r[:200].encode("ascii", "replace").decode("ascii")
                print(f"     WHY: {safe}")

    print(f"\n{sep}")
    print(f"  FINAL DECISION: {explanation['overall_decision']}")
    print(f"  Reason: {explanation['decision_reason']}")
    print(sep)
