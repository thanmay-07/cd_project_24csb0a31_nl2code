"""patch_css.py — appends new reasoning/audit CSS rules to style.css"""
import os

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gui", "style.css")

NEW_CSS = """
/* --- STAGE DECISIONS + REASONING (NEW) ---------------------------------- */
.stage-body.open { max-height: 600px !important; padding: 14px 16px; overflow-y: auto; }

.stage-decisions  { display: flex; flex-direction: column; gap: 3px; margin-bottom: 10px; }
.stage-decision-line {
  font-size: 0.79rem; font-family: var(--font-mono);
  color: var(--text-primary); line-height: 1.7;
  background: var(--bg-code); padding: 4px 10px; border-radius: 4px;
}

/* Reasoning box - plain-English WHY */
.stage-reasoning-box {
  margin-top: 10px; background: #f0f9ff;
  border: 1.5px solid #bae6fd; border-radius: var(--radius-sm); padding: 10px 14px;
}
.reasoning-label {
  font-size: 0.73rem; font-weight: 800; color: #0369a1;
  text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 6px;
}
.stage-reasoning-line {
  font-size: 0.8rem; color: #075985; line-height: 1.65;
  margin-bottom: 6px; padding-left: 8px; border-left: 3px solid #7dd3fc;
}

/* Raw audit log collapsible */
.audit-details {
  margin-top: 10px; border: 1px solid var(--border-light);
  border-radius: var(--radius-sm); overflow: hidden;
}
.audit-details summary {
  padding: 7px 12px; font-size: 0.75rem; font-weight: 600;
  color: var(--text-muted); cursor: pointer;
  background: var(--bg-surface); list-style: none;
  display: flex; align-items: center; gap: 6px;
}
.audit-details summary:hover { background: var(--bg-muted); color: var(--text-primary); }
.audit-log-block {
  display: flex; flex-direction: column; gap: 2px;
  padding: 8px 12px; background: var(--bg-code);
  max-height: 160px; overflow-y: auto;
}
.audit-line {
  font-family: var(--font-mono); font-size: 0.73rem; color: var(--text-code);
  line-height: 1.6; display: block; white-space: pre-wrap;
}
"""

with open(path, "a", encoding="utf-8") as f:
    f.write(NEW_CSS)

print(f"Appended {len(NEW_CSS)} bytes to style.css")
