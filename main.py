#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
main.py -- CLI entry point for the Explainable Secure Self-Healing NL-to-Code Compiler

Usage:
  python main.py                     # interactive mode
  python main.py --role admin        # run as admin role
  python main.py --test              # run built-in sample tests
  python main.py --json-file <file>  # load JSON from file (skip ChatGPT step)
"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
import os, json, argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.chatgpt_bridge import (
    get_chatgpt_prompt, display_prompt_and_get_json, parse_and_validate_json
)
from core.pipeline       import run_pipeline
from core.explainability import print_explanation

BANNER = """
=========================================================================
  Explainable Secure Self-Healing NL-to-Code Compilation Framework
  Version 2.0  |  CLI Mode  |  AI Assistant: ChatGPT (manual bridge)
=========================================================================
"""

SAMPLE_TESTS = [
    {
        "label": "Simple query with filter",
        "nl": "Find all users where age is greater than 30",
        "json": {
            "intent": "query", "action": "find", "entity": "users",
            "constraint_set": [{"left": "age", "operator": ">", "right": 30}]
        }
    },
    {
        "label": "Sort employees by salary",
        "nl": "Sort employees by salary in ascending order",
        "json": {
            "intent": "sort", "action": "sort", "entity": "employees",
            "constraint_set": [{"left": "salary", "operator": ">", "right": 0}]
        }
    },
    {
        "label": "DELETE without WHERE (should BLOCK)",
        "nl": "Delete all orders",
        "json": {
            "intent": "delete", "action": "delete", "entity": "orders",
            "constraint_set": []
        }
    },
    {
        "label": "SQL injection attempt (should BLOCK)",
        "nl": "Find users where name equals '; DROP TABLE users --",
        "json": {
            "intent": "query", "action": "find", "entity": "users",
            "constraint_set": [{"left": "name", "operator": "==", "right": "'; DROP TABLE users --"}]
        }
    },
    {
        "label": "PII field access (salary)",
        "nl": "Find employees with salary greater than 50000",
        "json": {
            "intent": "query", "action": "find", "entity": "employees",
            "constraint_set": [{"left": "salary", "operator": ">", "right": 50000}]
        }
    },
    {
        "label": "Unknown entity (self-healing trigger)",
        "nl": "Find all invoices where amount > 100",
        "json": {
            "intent": "query", "action": "find", "entity": "invoices",
            "constraint_set": [{"left": "amount", "operator": ">", "right": 100}]
        }
    },
    {
        "label": "Count products in category",
        "nl": "Count products where category equals electronics",
        "json": {
            "intent": "compute", "action": "count", "entity": "products",
            "constraint_set": [{"left": "category", "operator": "==", "right": "electronics"}]
        }
    },
    {
        "label": "Compound AND constraint",
        "nl": "Find orders where amount > 100 and status equals pending",
        "json": {
            "intent": "query", "action": "find", "entity": "orders",
            "constraint_set": [
                {"left": "amount", "operator": ">", "right": 100},
                {"left": "status", "operator": "==", "right": "pending"}
            ]
        }
    },
]


def print_code_output(code_result: dict):
    print("\n" + "─" * 70)
    print("  GENERATED PYTHON CODE:")
    print("─" * 70)
    print(code_result.get("python_code", "# No code generated."))
    print("\n" + "─" * 70)
    print("  GENERATED SQL CODE:")
    print("─" * 70)
    print(code_result.get("sql_code", "-- No SQL generated."))
    print("─" * 70)


def print_self_healing_report(sh: dict):
    events   = sh.get("session_events", [])
    proposals = sh.get("new_proposals", [])
    summary  = sh.get("summary", {})

    if not events and not proposals:
        return

    print("\n" + "🔧 SELF-HEALING ENGINE REPORT ".center(70, "═"))
    print(f"  Unknown entities  : {summary.get('unknown_entities', 0)}")
    print(f"  Unknown fields    : {summary.get('unknown_fields', 0)}")
    print(f"  Pending proposals : {summary.get('pending_proposals', 0)}")

    if proposals:
        print("\n  📋 NEW PROPOSALS FOR OWNER REVIEW:")
        for p in proposals:
            print(f"     [{p['type']}] {p.get('entity', p.get('pattern', ''))} — {p['reason']}")
            print(f"     ID: {p['id']} | Status: {p['status']}")


def run_interactive(args):
    """Interactive CLI mode."""
    print(BANNER)
    role = getattr(args, 'role', 'viewer')
    print(f"  Mode: Interactive | Role: {role}")
    print("  Type 'quit' to exit.\n")

    while True:
        nl = input("  Enter NL instruction (or 'quit'): ").strip()
        if nl.lower() in ("quit", "exit", "q"):
            print("  Goodbye!")
            break

        print(get_chatgpt_prompt(nl))
        print("\n  Paste the JSON from ChatGPT. Enter a blank line when done:")

        lines = []
        while True:
            try:
                line = input()
                if line.strip() == "" and lines:
                    break
                lines.append(line)
            except EOFError:
                break

        raw = "\n".join(lines).strip()
        if not raw:
            print("  No JSON received. Skipping.\n")
            continue

        try:
            parsed = parse_and_validate_json(raw)
        except ValueError as e:
            print(f"  ❌ JSON Error: {e}\n")
            continue

        result = run_pipeline(parsed, nl_input=nl, user_role=role)
        print_explanation(result["explanation"])
        print_code_output(result["code"])
        print_self_healing_report(result["self_healing"])
        print()


def run_tests(args):
    """Run built-in sample tests."""
    print(BANNER)
    role = getattr(args, 'role', 'admin')
    print(f"  Running {len(SAMPLE_TESTS)} sample tests | Role: {role}\n")
    passed = 0

    for i, test in enumerate(SAMPLE_TESTS, 1):
        print(f"  {'─'*66}")
        print(f"  Test {i:02d}: {test['label']}")
        print(f"  NL   : {test['nl']}")
        try:
            result = run_pipeline(test["json"], nl_input=test["nl"], user_role=role)
            decision = result["explanation"]["overall_decision"]
            icon = "✅" if decision != "BLOCKED" else "🚫"
            blocked = result["ir"].get("blocked", False)
            print(f"  {icon} Decision: {decision}")
            if blocked:
                reasons = result["ir"].get("block_reasons", [])
                for r in reasons[:2]:
                    print(f"     🔴 {r}")
            passed += 1
        except Exception as e:
            print(f"  ❌ ERROR: {e}")

    print(f"\n  {'═'*66}")
    print(f"  Results: {passed}/{len(SAMPLE_TESTS)} tests completed.")


def run_from_file(args):
    """Load JSON from file and run pipeline."""
    print(BANNER)
    role = getattr(args, 'role', 'viewer')
    path = args.json_file

    with open(path, encoding="utf-8") as f:
        parsed = json.load(f)

    result = run_pipeline(parsed, nl_input=f"[from file: {path}]", user_role=role)
    print_explanation(result["explanation"])
    print_code_output(result["code"])
    print_self_healing_report(result["self_healing"])


def main():
    parser = argparse.ArgumentParser(
        description="Explainable Secure Self-Healing NL-to-Code Compiler CLI"
    )
    parser.add_argument("--role", default="viewer",
                        choices=["admin", "dba", "editor", "viewer"],
                        help="User role for policy checks")
    parser.add_argument("--test", action="store_true",
                        help="Run built-in sample tests")
    parser.add_argument("--json-file", metavar="FILE",
                        help="Skip ChatGPT step, load JSON from file")
    args = parser.parse_args()

    if args.test:
        run_tests(args)
    elif args.json_file:
        run_from_file(args)
    else:
        run_interactive(args)


if __name__ == "__main__":
    main()
