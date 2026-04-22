# Explainable Secure Self-Healing NL-to-Code Compilation Framework

> **Version 2.0** · Python 3.11 · Flask GUI · ChatGPT Manual Bridge · Self-Healing Engine

---

## What This Is

A compiler framework that converts **natural language instructions** → **secure Python + SQL code**, using:

- **ChatGPT** as the AI assistant (manual copy-paste — no API costs)
- An **8-stage security pipeline** (grammar → semantic → security → policy → IR → AST → code → explain)
- A **self-healing engine** that learns from unknown inputs and proposes new rules
- A **premium web GUI** with 4 panels (compiler, tests, training, knowledge base)

---

## Quick Start

### 1. Install dependencies
```powershell
.\venv\Scripts\python.exe -m pip install lark flask flask-cors
```

### 2. Start the GUI
```powershell
$env:PYTHONUTF8=1; .\venv\Scripts\python.exe gui_server.py
```
Then open **http://localhost:5000**

### 3. OR use the CLI
```powershell
$env:PYTHONUTF8=1; .\venv\Scripts\python.exe main.py
$env:PYTHONUTF8=1; .\venv\Scripts\python.exe main.py --role admin --test
```

### 4. Run tests
```powershell
.\venv\Scripts\python.exe -m pytest tests\test_pipeline.py -v
.\venv\Scripts\python.exe tests\api_smoke_test.py
```

---

## The Pipeline (8 Stages)

```
User NL Input
    │
    ▼
[ChatGPT Prompt Display]   ← Shows strict JSON extraction prompt
    │  (copy → ChatGPT → paste JSON back)
    ▼
Structured JSON  { intent, action, entity, constraint_set }
    │
    ├─► [1] Grammar Validator     Lark parser checks constraint structure
    ├─► [2] Semantic Analyzer     Ontology: entity exists? field valid? types match?
    ├─► [3] Security Analyzer     SQL injection, XSS, Python injection, risk score
    ├─► [4] Policy Engine         DELETE/UPDATE rules, PII fields, role-based access
    ├─► [5] IR Generator          Tagged intermediate representation + security flags
    ├─► [6] AST Builder           Typed AST nodes with PII/security annotations
    ├─► [7] Code Generator        Python function + SQL query (with security comments)
    └─► [8] Explainability        Step-by-step human-readable audit report
              │
              └─► Self-Healing    Detects unknowns → proposes rules → owner approves
```

---

## Pipeline Decision Matrix

| Input | Decision |
|---|---|
| Clean filter query with known fields | `APPROVED` |
| Query accessing PII field (salary, email) | `APPROVED_WITH_WARNINGS` |
| No-constraint query (returns all records) | `APPROVED_WITH_WARNINGS` |
| SQL injection `'; DROP TABLE` | **`BLOCKED`** |
| `UNION SELECT` injection | **`BLOCKED`** |
| Python injection `__import__('os')` | **`BLOCKED`** |
| XSS `<script>alert(1)</script>` | **`BLOCKED`** |
| DELETE without WHERE clause | **`BLOCKED`** |
| Sensitive action by low-privilege role | **`BLOCKED`** |
| Unknown entity (not in ontology) | **`BLOCKED`** + self-heal trigger |
| Unknown field on known entity | **`BLOCKED`** + self-heal trigger |

---

## GUI Panels

| Panel | What it does |
|---|---|
| 🔬 **Live Compiler** | Type NL → get ChatGPT prompt → paste JSON → run pipeline → see audit + generated code |
| 🧪 **Sample Tests** | Run any or all 20 pre-built scenarios; view decisions, code, audit |
| 🧠 **Training & Self-Healing** | Upload CSV datasets; approve/reject self-healing rule proposals |
| 📚 **Knowledge Base** | Browse live ontology, policy rules, security patterns |

---

## Self-Healing Workflow

```
Pipeline encounters unknown entity/field
    │
    ├─ Logs to knowledge/unknown_patterns.json
    ├─ Generates proposal: "Add entity 'X' with default fields"
    │
    ▼
GUI → Training & Self-Healing panel
    ├─ [Owner clicks Approve] → entity/field added to ontology.json LIVE
    └─ [Owner clicks Reject]  → logged with reason; pattern noted
```

---

## ChatGPT Strict Prompt Rules

The system shows a strict prompt for ChatGPT. ChatGPT must:
- Output **ONLY valid JSON** (no markdown, no explanation)
- Extract: `intent`, `action`, `entity`, `constraint_set`
- Normalize every condition to `{left, operator, right}` form
- Set `constraint_set: []` if no conditions

---

## API Endpoints (GUI Server)

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/run` | Run full pipeline on JSON input |
| `POST` | `/api/chatgpt-prompt` | Get ChatGPT prompt for NL input |
| `GET`  | `/api/sample-tests` | List all 20 sample test cases |
| `POST` | `/api/run-sample-test` | Run a single test by ID |
| `POST` | `/api/run-all-tests` | Run all 20 tests, get summary |
| `GET`  | `/api/self-healing/proposals` | Get pending rule proposals |
| `POST` | `/api/self-healing/approve` | Approve a proposal (applies to KB) |
| `POST` | `/api/self-healing/reject` | Reject a proposal |
| `POST` | `/api/upload-dataset` | Upload CSV training dataset |
| `GET`  | `/api/ontology` | View current ontology |
| `GET`  | `/api/policy` | View current policy rules |
| `GET`  | `/api/security-patterns` | View security patterns |

---

## Extending the System

### Add a new entity (manually)
Edit `knowledge/ontology.json`:
```json
"invoices": {
  "fields": {
    "id":     {"type": "integer", "pii": false, "nullable": false},
    "amount": {"type": "float",   "pii": false, "nullable": false}
  },
  "primary_key": "id",
  "relationships": ["orders"]
}
```

### Add a security pattern (manually)
Edit `knowledge/security_patterns.json`:
```json
{"pattern": "YOUR_PATTERN", "severity": "HIGH", "type": "custom"}
```

### Add a policy rule (manually)
Edit `knowledge/policy_rules.json` under `sensitive_actions`.

---

## Test Results

```
pytest tests/test_pipeline.py     →  18 / 18 PASSED
python tests/api_smoke_test.py    →  10 / 10 PASSED
python main.py --test --role admin →  20 / 20 sample tests completed
```

---

## Project Structure

```
nl2code - Copy (2)/
├── core/               ← 11 pipeline modules
├── knowledge/          ← 4 extensible JSON knowledge bases
├── grammar/            ← Lark grammar + parser
├── gui/                ← index.html + style.css + app.js
├── data/test_cases/    ← 20 sample tests
├── tests/              ← unit tests + API smoke tests
├── main.py             ← CLI entry point
├── gui_server.py       ← Flask REST API
└── requirements_gui.txt
```
