# config/labels.py

INTENT_LABELS = {
    "sorting_operation": 0,
    "string_operation": 1,
    "math_operation": 2,
    "search_operation": 3,
    "text_operation": 4
}

ACTION_LABELS = {
    "sort": 0,
    "reverse": 1,
    "compute": 2,
    "search": 3,
    "count": 4
}

ENTITY_LABELS = {
    "numbers": 0,
    "string": 1,
    "factorial": 2,
    "element": 3,
    "words": 4
}

# reverse mapping for inference
INTENT_ID2LABEL = {v: k for k, v in INTENT_LABELS.items()}
ACTION_ID2LABEL = {v: k for k, v in ACTION_LABELS.items()}
ENTITY_ID2LABEL = {v: k for k, v in ENTITY_LABELS.items()}