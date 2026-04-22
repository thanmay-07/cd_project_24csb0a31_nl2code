"""
grammar/parser.py
Lark-based constraint grammar parser.
"""
import os
from lark import Lark, UnexpectedInput, UnexpectedCharacters, UnexpectedToken

_GRAMMAR_FILE = os.path.join(os.path.dirname(__file__), "constraint_grammar.lark")

with open(_GRAMMAR_FILE, encoding="utf-8") as _f:
    _grammar = _f.read()

_parser = Lark(_grammar, start="constraint", parser="earley", ambiguity="resolve")


def parse_constraint(text: str):
    """
    Parse a constraint expression string.
    Returns (tree, None) on success, (None, error_message) on failure.
    """
    try:
        tree = _parser.parse(text)
        return tree, None
    except (UnexpectedInput, UnexpectedCharacters, UnexpectedToken) as e:
        return None, f"Grammar parse error at position {e.column}: {str(e)}"
    except Exception as e:
        return None, f"Unexpected parse error: {str(e)}"


def tree_to_dict(tree) -> dict:
    """Convert a Lark tree to a JSON-serializable nested dict."""
    if tree is None:
        return {}
    if not hasattr(tree, "data"):
        return {"token": str(tree)}
    return {
        "rule": tree.data,
        "children": [tree_to_dict(c) for c in tree.children]
    }