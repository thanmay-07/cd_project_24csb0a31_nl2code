"""patch_appjs.py — replaces renderPipelineResult in app.js with enhanced version"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
path = os.path.join(BASE, "gui", "app.js")

with open(path, encoding="utf-8") as f:
    content = f.read()

start_marker = "function renderPipelineResult(result) {"
end_marker   = "function toggleStage(header) {"

si = content.index(start_marker)
ei = content.index(end_marker)

NEW_RENDER = r"""function renderPipelineResult(result) {
  const explanation = result.explanation;
  const decision    = explanation.overall_decision;

  // Decision badge
  const badge = document.getElementById("decision-badge");
  badge.textContent = decision.replace(/_/g, " ");
  badge.className   = "decision-badge " +
    (decision === "APPROVED" ? "approved" :
     decision === "BLOCKED"  ? "blocked"  : "warnings");
  badge.classList.remove("hidden");

  // Summary
  const summaryEl = document.getElementById("result-summary");
  summaryEl.textContent = explanation.natural_language_summary.split("\n")[0];
  summaryEl.classList.remove("hidden");

  // Stage accordion
  const container = document.getElementById("stages-container");
  container.innerHTML = "";

  explanation.pipeline_stages.forEach((stage, i) => {
    const isOk      = stage.status === "PASSED" || stage.status === "OK";
    const isBlocked = stage.status === "BLOCKED" || stage.status === "FAILED";
    const statusClass = isOk ? "passed" : isBlocked ? "blocked" : "failed";
    const statusColor = isOk ? "green"  : isBlocked ? "red"     : "yellow";

    const decisionLines = (stage.decisions || []).map(d =>
      `<div class="stage-decision-line">${escHtml(d)}</div>`
    ).join("");

    const reasoningLines = (stage.reasoning || []).map(r =>
      `<div class="stage-reasoning-line">${escHtml(r)}</div>`
    ).join("");
    const reasoningSection = reasoningLines ? `
      <div class="stage-reasoning-box">
        <div class="reasoning-label">&#128161; WHY this decision was made:</div>
        ${reasoningLines}
      </div>` : "";

    const auditLines = (stage.audit_lines || []).map(a =>
      `<code class="audit-line">${escHtml(a)}</code>`
    ).join("");
    const auditSection = auditLines ? `
      <details class="audit-details">
        <summary>&#128221; Raw Audit Log (${stage.audit_lines.length} lines)</summary>
        <div class="audit-log-block">${auditLines}</div>
      </details>` : "";

    const el = document.createElement("div");
    el.className = `stage-item ${statusClass}`;
    el.innerHTML = `
      <div class="stage-header" onclick="toggleStage(this)">
        <div class="stage-num">${i + 1}</div>
        <div class="stage-name">${stage.stage.replace(/^\d+\.\s*/, "")}</div>
        <span class="stage-status ${statusColor}">${stage.status}</span>
        <span class="chevron">&#9662;</span>
      </div>
      <div class="stage-body">
        <div class="stage-summary">${escHtml(stage.summary)}</div>
        ${decisionLines ? `<div class="stage-decisions">${decisionLines}</div>` : ""}
        ${reasoningSection}
        ${auditSection}
      </div>`;
    container.appendChild(el);
  });

  // Policy proposals banner
  const proposals = explanation.policy_proposals || [];
  if (proposals.length > 0) {
    const propEl = document.createElement("div");
    propEl.style.cssText =
      "margin-top:12px;border:2px solid #f59e0b;border-radius:10px;" +
      "padding:14px;background:#fffbeb;";
    const propItems = proposals.map(p => {
      const label = p.subtype === "tautology_prevention"       ? "&#128260; Tautology Rule"
                  : p.subtype === "sensitive_field_protection" ? "&#128273; Sensitive Field Rule"
                  : "&#128203; Policy Rule";
      const desc  = escHtml((p.description || "").substring(0, 140));
      return `<div style="padding:8px 0;border-bottom:1px solid #fde68a;">
        <div style="font-size:0.78rem;font-weight:700;color:#92400e;">${label}: ${desc}</div>
        <div style="display:flex;gap:8px;margin-top:6px;">
          <button class="btn btn-sm btn-success" onclick="approveProposal('${p.id}')">
            &#10003; Approve Rule
          </button>
          <button class="btn btn-sm btn-ghost" onclick="rejectProposal('${p.id}')">
            &#10005; Reject
          </button>
        </div>
      </div>`;
    }).join("");
    propEl.innerHTML = `
      <div style="font-size:0.82rem;font-weight:800;color:#92400e;margin-bottom:8px;">
        &#128161; ${proposals.length} Policy Expansion Proposal(s) detected —
        approve to expand the policy engine
      </div>${propItems}`;
    container.appendChild(propEl);
  }

  // Code outputs
  const codeEl = document.getElementById("code-outputs");
  document.getElementById("code-python").textContent =
    result.code.python_code || "# No code generated.";
  document.getElementById("code-sql").textContent =
    result.code.sql_code    || "-- No SQL generated.";
  codeEl.classList.remove("hidden");

  renderHealingAlerts(result.self_healing || {});
}

"""

new_content = content[:si] + NEW_RENDER + content[ei:]
with open(path, "w", encoding="utf-8") as f:
    f.write(new_content)
print(f"Patched app.js — {new_content.count(chr(10))} lines total")
