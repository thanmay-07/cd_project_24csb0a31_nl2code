"""
core/chatgpt_bridge.py
Manages the ChatGPT manual interaction bridge.
Displays the strict prompt for ChatGPT, accepts pasted JSON from the user,
and validates the basic structure before passing downstream.
"""
import json
import sys

# NOTE: Do NOT use str.format() on this template directly — the JSON example
# block contains literal { } braces that would break str.format().
# Use get_chatgpt_prompt() which uses str.replace() for the placeholder only.
CHATGPT_STRICT_PROMPT_TEMPLATE = """
============================================================
   CHATGPT ASSISTANT PROMPT -- COPY BELOW THIS LINE
============================================================

You are an AI assistant for an NL-to-Code compiler system.
Output ONLY valid JSON. No markdown, no explanation, no extra text.

Given a natural language instruction, extract and return exactly this structure:

EXAMPLE OUTPUT FORMAT:
  intent        : one of  query | sort | compute | search | update | delete | insert | create
  action        : one of  find | sort | count | compute | delete | update | insert | create | reverse | filter | aggregate | join
  entity        : one of  users | orders | products | employees | records | numbers | strings
  constraint_set: list of objects, each with keys: left, operator, right

JSON SCHEMA:
  "intent": string
  "action": string
  "entity": string
  "constraint_set": [ {"left": string, "operator": string, "right": string|number} ]

STRICT RULES:
1. Output ONLY the JSON object — no extra text before or after.
2. constraint_set = ALL conditions AFTER the first entity reference in the input.
3. Normalize every condition into left / operator / right form.
4. For compound conditions (AND/OR), create separate objects in the array.
5. If no constraints exist, set constraint_set to [].
6. Quoted strings must stay quoted. Numbers must be numeric (not quoted).

============================================================
USER INSTRUCTION TO PROCESS:
__NL_INPUT__
============================================================
"""

REQUIRED_KEYS = {"intent", "action", "entity", "constraint_set"}
VALID_INTENTS  = {"query", "sort", "compute", "search", "update", "delete", "insert", "create"}
VALID_ACTIONS  = {"find", "sort", "count", "compute", "delete", "update", "insert",
                  "create", "reverse", "filter", "aggregate", "join"}


def get_chatgpt_prompt(nl_input: str) -> str:
    """Return the formatted ChatGPT prompt string (safe: uses str.replace, not .format)."""
    return CHATGPT_STRICT_PROMPT_TEMPLATE.replace("__NL_INPUT__", nl_input)


def accept_json_from_user(prompt_override: str = None) -> dict:
    """
    CLI mode: display instructions, read multi-line JSON paste from stdin.
    Returns parsed dict or raises ValueError on bad JSON.
    """
    print("\n" + "=" * 70)
    print("  STEP: Paste the JSON output from ChatGPT below.")
    print("  When finished, enter a blank line then press Enter.")
    print("=" * 70 + "\n")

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
    return parse_and_validate_json(raw)


def parse_and_validate_json(raw: str) -> dict:
    """
    Parse raw JSON string and validate required structure.
    Returns validated dict or raises ValueError with descriptive message.
    """
    # Strip markdown code fences if user accidentally copied them
    if raw.startswith("```"):
        raw = "\n".join(raw.split("\n")[1:])
    if raw.endswith("```"):
        raw = "\n".join(raw.split("\n")[:-1])
    raw = raw.strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON: {e}") from e

    missing = REQUIRED_KEYS - set(data.keys())
    if missing:
        raise ValueError(f"JSON missing required keys: {missing}")

    if not isinstance(data["constraint_set"], list):
        raise ValueError("'constraint_set' must be a list.")

    for i, cs in enumerate(data["constraint_set"]):
        if not isinstance(cs, dict):
            raise ValueError(f"constraint_set[{i}] must be a dict.")
        for key in ("left", "operator", "right"):
            if key not in cs:
                raise ValueError(f"constraint_set[{i}] missing key '{key}'.")

    return data


def display_prompt_and_get_json(nl_input: str) -> dict:
    """
    Full CLI flow: show prompt → wait for paste → validate and return.
    """
    prompt = get_chatgpt_prompt(nl_input)
    print(prompt)
    print("\n  → Copy the prompt above, open ChatGPT, paste it, and get the JSON.")
    print("  → Then paste the ChatGPT JSON response below.\n")
    return accept_json_from_user()
