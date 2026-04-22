"""
core/openai_bridge.py
Calls the OpenAI ChatCompletion API automatically using the user's API key.
Replaces the manual copy-paste ChatGPT bridge when an API key is provided.
No external packages required — uses Python's built-in urllib.
"""
import json, urllib.request, urllib.error

OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"

# Strict system prompt — same rules as the manual bridge
_SYSTEM_PROMPT = """You are a structured data extraction assistant for an NL-to-Code compiler.
Output ONLY a single valid JSON object. No markdown, no explanation, no extra text.

From the user instruction extract:
{
  "intent": one of: query | sort | compute | search | update | delete | insert | create,
  "action": one of: find | sort | count | compute | delete | update | insert | create | filter | aggregate,
  "entity": the primary data object mentioned (e.g. users, orders, employees, products),
  "constraint_set": list of condition objects, each: {"left": field_name, "operator": ==|!=|>|<|>=|<=, "right": value}
}

STRICT RULES:
1. Output ONLY the JSON — no text before or after.
2. constraint_set contains ALL conditions after the entity in the sentence.
3. Numbers must be numeric (not quoted). true/false must be quoted strings.
4. If there are no conditions, set constraint_set to [].
5. Use only standard ASCII operators: ==, !=, >, <, >=, <=
"""


def call_openai_api(nl_input: str, api_key: str,
                    model: str = "gpt-3.5-turbo") -> dict:
    """
    Call OpenAI API with nl_input and return the parsed JSON dict.
    Raises ValueError on API error or bad JSON response.
    """
    payload = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user",   "content": nl_input.strip()}
        ],
        "temperature": 0,
        "max_tokens": 400
    }).encode()

    req = urllib.request.Request(
        OPENAI_API_URL, data=payload,
        headers={
            "Content-Type":  "application/json",
            "Authorization": f"Bearer {api_key.strip()}"
        }
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            result  = json.loads(resp.read())
            content = result["choices"][0]["message"]["content"].strip()
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise ValueError(f"OpenAI API error {e.code}: {body[:300]}")
    except urllib.error.URLError as e:
        raise ValueError(f"Network error reaching OpenAI: {e.reason}")

    # Strip markdown fences if model added them
    if content.startswith("```"):
        lines   = content.split("\n")
        content = "\n".join(lines[1:])
        if content.rstrip().endswith("```"):
            content = content.rstrip()[:-3].rstrip()

    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        raise ValueError(f"OpenAI returned non-JSON content: {content[:200]}\nError: {e}")


def auto_parse_and_run(nl_input: str, api_key: str,
                       user_role: str = "viewer",
                       model: str = "gpt-3.5-turbo") -> dict:
    """
    Full auto flow: call OpenAI → normalise → run pipeline.
    Returns the complete pipeline result dict, plus the parsed_json from OpenAI.
    """
    from nlp.constraint_normalizer import normalize_parsed_json
    from core.pipeline import run_pipeline

    raw_json = call_openai_api(nl_input, api_key, model)
    normalised = normalize_parsed_json(raw_json)
    result = run_pipeline(normalised, nl_input=nl_input, user_role=user_role)
    result["openai_raw_json"] = raw_json
    return result
