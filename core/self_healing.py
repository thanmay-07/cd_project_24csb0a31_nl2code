"""
core/self_healing.py
Self-Healing Engine: Detects unknown entities, fields, intents, and
suspicious patterns encountered during pipeline execution.
Logs them to unknown_patterns.json, proposes new rules, and processes
owner approvals to extend ontology and policy knowledge bases.
"""
import json, os, re
from datetime import datetime

_BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_UNKNOWN_PATH  = os.path.join(_BASE, "knowledge", "unknown_patterns.json")
_ONTOLOGY_PATH = os.path.join(_BASE, "knowledge", "ontology.json")
_POLICY_PATH   = os.path.join(_BASE, "knowledge", "policy_rules.json")


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def _save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


class SelfHealingEngine:
    """
    Collects unknown patterns during pipeline execution and
    proposes expansions to ontology and policy after each run.
    """

    def __init__(self):
        self._store = _load(_UNKNOWN_PATH)
        self._session_events = []

    def _ts(self):
        return datetime.utcnow().isoformat() + "Z"

    # ─── Logging methods (called by pipeline stages) ────────────────────

    def log_unknown(self, category: str, value: str):
        """Log an unknown intent, action, or entity."""
        bucket_map = {
            "intent": "unknown_intents",
            "action": "unknown_actions",
            "entity": "unknown_entities",
        }
        bucket = bucket_map.get(category, "unknown_entities")
        existing = [e["value"] for e in self._store.get(bucket, [])]
        if value not in existing:
            entry = {"value": value, "first_seen": self._ts(), "count": 1}
            self._store.setdefault(bucket, []).append(entry)
            self._session_events.append(("UNKNOWN_" + category.upper(), value))
        else:
            for e in self._store[bucket]:
                if e["value"] == value:
                    e["count"] = e.get("count", 1) + 1

    def log_unknown_field(self, entity: str, field: str):
        """Log an unknown field for a known entity."""
        existing = [e for e in self._store.get("unknown_fields", [])
                    if e["entity"] == entity and e["field"] == field]
        if not existing:
            entry = {"entity": entity, "field": field,
                     "first_seen": self._ts(), "count": 1}
            self._store.setdefault("unknown_fields", []).append(entry)
            self._session_events.append(("UNKNOWN_FIELD", f"{entity}.{field}"))
        else:
            existing[0]["count"] = existing[0].get("count", 1) + 1

    def log_suspicious_pattern(self, context: str, pattern: str, severity: str = "MEDIUM"):
        """Log a new suspicious pattern not yet in security_patterns.json."""
        existing = [e for e in self._store.get("suspicious_patterns", [])
                    if e["pattern"] == pattern]
        if not existing:
            entry = {"pattern": pattern, "context": context,
                     "severity": severity, "first_seen": self._ts(), "count": 1}
            self._store.setdefault("suspicious_patterns", []).append(entry)
            self._session_events.append(("SUSPICIOUS_PATTERN", pattern))
        else:
            existing[0]["count"] = existing[0].get("count", 1) + 1

    # ─── Rule Proposal ──────────────────────────────────────────────────

    def propose_rules(self) -> list:
        """
        Analyze accumulated unknowns and generate proposed rule additions.
        Returns list of proposal dicts for owner review.
        """
        proposals = []

        # Propose new entity additions
        for entry in self._store.get("unknown_entities", []):
            if entry.get("count", 0) >= 1:
                prop = {
                    "id": f"prop_{entry['value']}_{self._ts()[:10]}",
                    "type": "ADD_ENTITY",
                    "target": "ontology.json",
                    "entity": entry["value"],
                    "proposed_fields": {
                        "id": {"type": "integer", "pii": False, "nullable": False},
                        "name": {"type": "string", "pii": False, "nullable": True}
                    },
                    "reason": f"Entity '{entry['value']}' appeared {entry['count']} time(s) but is not in ontology.",
                    "status": "PENDING",
                    "created_at": self._ts()
                }
                existing_ids = [p["id"] for p in self._store.get("proposed_rules", [])]
                if prop["id"] not in existing_ids:
                    proposals.append(prop)

        # Propose new field additions
        for entry in self._store.get("unknown_fields", []):
            if entry.get("count", 0) >= 1:
                prop = {
                    "id": f"prop_field_{entry['entity']}_{entry['field']}_{self._ts()[:10]}",
                    "type": "ADD_FIELD",
                    "target": "ontology.json",
                    "entity": entry["entity"],
                    "field": entry["field"],
                    "proposed_definition": {"type": "string", "pii": False, "nullable": True},
                    "reason": f"Field '{entry['field']}' on entity '{entry['entity']}' appeared {entry['count']} time(s).",
                    "status": "PENDING",
                    "created_at": self._ts()
                }
                existing_ids = [p["id"] for p in self._store.get("proposed_rules", [])]
                if prop["id"] not in existing_ids:
                    proposals.append(prop)

        # Propose new security pattern
        for entry in self._store.get("suspicious_patterns", []):
            if entry.get("count", 0) >= 2:
                prop = {
                    "id": f"prop_sec_{entry['pattern'][:20].replace(' ','_')}_{self._ts()[:10]}",
                    "type": "ADD_SECURITY_PATTERN",
                    "target": "security_patterns.json",
                    "pattern": entry["pattern"],
                    "severity": entry["severity"],
                    "context": entry["context"],
                    "reason": f"Pattern appeared {entry['count']} time(s) in suspicious context.",
                    "status": "PENDING",
                    "created_at": self._ts()
                }
                existing_ids = [p["id"] for p in self._store.get("proposed_rules", [])]
                if prop["id"] not in existing_ids:
                    proposals.append(prop)

        self._store.setdefault("proposed_rules", []).extend(proposals)
        return proposals

    def add_policy_proposal(self, proposal: dict):
        """
        Directly add an externally-generated policy proposal (from batch-policy-test).
        Deduplicates by proposal id.
        """
        existing_ids = {p["id"] for p in self._store.get("proposed_rules", [])}
        if proposal.get("id") not in existing_ids:
            proposal.setdefault("status", "PENDING")
            proposal.setdefault("created_at", self._ts())
            self._store.setdefault("proposed_rules", []).append(proposal)
            self._session_events.append(("POLICY_PROPOSAL", proposal.get("id", "?")))

    # ─── Owner Approval ─────────────────────────────────────────────────

    def approve_proposal(self, proposal_id: str) -> dict:
        """Apply an approved proposal to the knowledge base."""
        proposal = next(
            (p for p in self._store.get("proposed_rules", []) if p["id"] == proposal_id),
            None
        )
        if not proposal:
            return {"success": False, "message": f"Proposal '{proposal_id}' not found."}

        proposal["status"] = "APPROVED"
        proposal["approved_at"] = self._ts()

        result = {"success": False, "message": "", "changes": []}

        try:
            if proposal["type"] == "ADD_ENTITY":
                ontology = _load(_ONTOLOGY_PATH)
                entity   = proposal["entity"]
                if entity not in ontology["entities"]:
                    ontology["entities"][entity] = {
                        "fields": proposal.get("proposed_fields", {}),
                        "primary_key": "id",
                        "relationships": []
                    }
                    _save(_ONTOLOGY_PATH, ontology)
                    result["changes"].append(f"Added entity '{entity}' to ontology.")
                result["success"] = True

            elif proposal["type"] == "ADD_FIELD":
                ontology = _load(_ONTOLOGY_PATH)
                entity   = proposal["entity"]
                field    = proposal["field"]
                if entity in ontology["entities"]:
                    ontology["entities"][entity]["fields"][field] = proposal.get(
                        "proposed_definition", {"type": "string", "pii": False, "nullable": True}
                    )
                    _save(_ONTOLOGY_PATH, ontology)
                    result["changes"].append(f"Added field '{field}' to entity '{entity}'.")
                result["success"] = True

            elif proposal["type"] == "ADD_SECURITY_PATTERN":
                from knowledge import security_patterns as sp_mod
                # Direct file update
                sec = _load(os.path.join(_BASE, "knowledge", "security_patterns.json"))
                new_entry = {
                    "pattern": proposal["pattern"],
                    "severity": proposal["severity"],
                    "type": proposal.get("context", "unknown")
                }
                sec.setdefault("sql_injection_patterns", []).append(new_entry)
                _save(os.path.join(_BASE, "knowledge", "security_patterns.json"), sec)
                result["changes"].append(f"Added security pattern '{proposal['pattern']}'.")
                result["success"] = True

        except Exception as e:
            result["message"] = f"Error applying proposal: {e}"
            return result

        self._store.setdefault("approved_rules", []).append(proposal)
        result["message"] = "Proposal applied successfully."
        self.save()
        return result

    def reject_proposal(self, proposal_id: str, reason: str = "") -> dict:
        """Mark a proposal as rejected."""
        proposal = next(
            (p for p in self._store.get("proposed_rules", []) if p["id"] == proposal_id),
            None
        )
        if not proposal:
            return {"success": False, "message": f"Proposal '{proposal_id}' not found."}
        proposal["status"] = "REJECTED"
        proposal["rejected_at"] = self._ts()
        proposal["rejection_reason"] = reason
        self._store.setdefault("rejected_rules", []).append(proposal)
        self.save()
        return {"success": True, "message": f"Proposal '{proposal_id}' rejected."}

    def get_session_events(self) -> list:
        """Return events from this session."""
        return self._session_events

    def get_pending_proposals(self) -> list:
        """Return all pending proposals."""
        return [p for p in self._store.get("proposed_rules", []) if p.get("status") == "PENDING"]

    def save(self):
        """Persist all accumulated unknowns and proposals."""
        self._store["_meta"]["last_updated"] = self._ts()
        _save(_UNKNOWN_PATH, self._store)

    def get_summary(self) -> dict:
        return {
            "unknown_entities": len(self._store.get("unknown_entities", [])),
            "unknown_fields"  : len(self._store.get("unknown_fields", [])),
            "unknown_intents" : len(self._store.get("unknown_intents", [])),
            "unknown_actions" : len(self._store.get("unknown_actions", [])),
            "suspicious_patterns": len(self._store.get("suspicious_patterns", [])),
            "pending_proposals"  : len(self.get_pending_proposals()),
            "approved_rules"     : len(self._store.get("approved_rules", [])),
        }
