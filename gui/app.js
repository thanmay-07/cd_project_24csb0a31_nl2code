/**
 * app.js — NL-to-Code Compiler GUI Application Logic
 */

const API = "http://localhost:5000/api";
let _selectedFile = null;
let _policyFile   = null;
let _currentResult = null;
let _allTests = [];
let _currentMode = "manual";  // "auto" | "manual"

// ─── TAB NAVIGATION ──────────────────────────────────────────────────────────

function switchTab(tab) {
  document.querySelectorAll(".panel").forEach(p => p.classList.add("hidden"));
  document.querySelectorAll(".nav-tab").forEach(b => b.classList.remove("active"));
  document.getElementById(`panel-${tab}`).classList.remove("hidden");
  document.getElementById(`tab-${tab}`).classList.add("active");

  if (tab === "training")   loadProposals();
  if (tab === "tests")      initTestPanel();
  if (tab === "knowledge")  { loadOntology(); loadPolicy(); loadSecurityPatterns(); }
}

// ─── SERVER HEALTH CHECK ──────────────────────────────────────────────────────

async function checkServer() {
  try {
    const r = await fetch(`${API}/sample-tests`);
    const ok = r.ok;
    document.getElementById("status-dot").className = `status-dot ${ok ? "active" : ""}`;
    document.getElementById("status-label").textContent = ok ? "Server OK" : "Server Offline";
  } catch {
    document.getElementById("status-dot").className = "status-dot";
    document.getElementById("status-label").textContent = "Server Offline";
  }
}

// ─── COMPILER PANEL ───────────────────────────────────────────────────────────

async function getPrompt() {
  const nl = document.getElementById("nl-input").value.trim();
  if (!nl) { showToast("Enter a natural language instruction first.", "warn"); return; }

  showLoading("Generating ChatGPT prompt...");
  try {
    const r = await fetch(`${API}/chatgpt-prompt`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ nl_input: nl })
    });
    const data = await r.json();
    const promptText = data.prompt;

    document.getElementById("prompt-text").textContent = promptText;
    document.getElementById("prompt-box").classList.remove("hidden");

    // Auto-copy to clipboard immediately
    try {
      await navigator.clipboard.writeText(promptText);
      showToast("✅ Prompt generated and copied to clipboard! Now open ChatGPT.", "success");
    } catch {
      showToast("Prompt ready — click 'Copy Again' to copy.", "warn");
    }
  } catch (e) {
    showToast("Failed to connect to server. Is gui_server.py running?", "error");
  } finally {
    hideLoading();
  }
}

function copyPrompt() {
  const text = document.getElementById("prompt-text").textContent;
  navigator.clipboard.writeText(text)
    .then(() => showToast("Prompt copied to clipboard!", "success"))
    .catch(() => {
      // Fallback: select all text
      const pre = document.getElementById("prompt-text");
      const range = document.createRange();
      range.selectNodeContents(pre);
      window.getSelection().removeAllRanges();
      window.getSelection().addRange(range);
      showToast("Text selected — press Ctrl+C to copy.", "warn");
    });
}

function openChatGPTSideBySide() {
  // Calculate: our window takes left half, ChatGPT takes right half
  const sw = window.screen.availWidth;
  const sh = window.screen.availHeight;
  const half = Math.floor(sw / 2);

  // Shrink our own window to the left half
  try {
    window.moveTo(0, 0);
    window.resizeTo(half, sh);
  } catch(e) {
    // Some browsers disallow resizing — ignore
  }

  // Open ChatGPT in right half
  const chatWin = window.open(
    "https://chatgpt.com",
    "chatgpt_window",
    `width=${half},height=${sh},left=${half},top=0,resizable=yes,scrollbars=yes`
  );

  if (!chatWin) {
    showToast("Popup blocked! Allow popups for localhost:5000 in your browser settings.", "error");
    return;
  }

  showToast("ChatGPT opened on the right side! Paste the prompt there, get JSON, paste it back here.", "success");
}

// ─── MODE SWITCH (Auto/Manual) ──────────────────────────────────────────────

function switchMode(mode) {
  _currentMode = mode;
  const isAuto = mode === "auto";

  // API key section (inside input card — toggle hidden class)
  const keySection = document.getElementById("api-key-section");
  if (keySection) {
    isAuto ? keySection.classList.remove("hidden") : keySection.classList.add("hidden");
  }

  // Info text in mode box
  const autoInfo   = document.getElementById("auto-mode-info");
  const manualInfo = document.getElementById("manual-mode-info");
  if (autoInfo)   autoInfo.classList.toggle("hidden", !isAuto);
  if (manualInfo) manualInfo.classList.toggle("hidden", isAuto);

  // Hide/show manual-only elements
  const getPromptBtn = document.getElementById("btn-get-prompt");
  if (getPromptBtn) getPromptBtn.classList.toggle("hidden", isAuto);

  const promptBox = document.getElementById("prompt-box");
  if (promptBox) promptBox.classList.add("hidden");

  const jsonSection = document.getElementById("json-section");
  if (jsonSection) jsonSection.classList.toggle("hidden", isAuto);

  // Update run button label
  const label = document.getElementById("run-btn-label");
  if (label) {
    label.textContent = isAuto
      ? "Run Pipeline (Auto — ChatGPT API)"
      : "Step 4: Run Compiler Pipeline";
  }
}

function loadSampleJson() {
  const sample = {
    "intent": "query", "action": "find", "entity": "users",
    "constraint_set": [
      {"left": "age", "operator": ">", "right": 30},
      {"left": "is_active", "operator": "==", "right": "true"}
    ]
  };
  document.getElementById("json-input").value = JSON.stringify(sample, null, 2);
  showToast("Sample JSON loaded.", "success");
}

async function runPipeline() {
  const nl   = document.getElementById("nl-input").value.trim();
  const role = document.getElementById("role-select").value;

  if (!nl) { showToast("Enter a natural language instruction first.", "warn"); return; }

  // ── AUTO MODE: call OpenAI directly ─────────────────────────────────────
  if (_currentMode === "auto") {
    const apiKey = document.getElementById("openai-api-key").value.trim();
    const model  = document.getElementById("gpt-model").value;
    if (!apiKey || !apiKey.startsWith("sk-")) {
      showToast("Enter your OpenAI API key (starts with sk-) in the settings bar.", "warn");
      return;
    }
    showLoading("Calling ChatGPT API and running pipeline...");
    try {
      const r = await fetch(`${API}/auto-run`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ nl_input: nl, api_key: apiKey, role, model })
      });
      const result = await r.json();
      if (result.error) { showToast("Error: " + result.error, "error"); return; }

      // Show what OpenAI extracted
      if (result.openai_raw_json) {
        document.getElementById("json-input") &&
          (document.getElementById("json-input").value =
            JSON.stringify(result.openai_raw_json, null, 2));
      }
      _currentResult = result;
      renderPipelineResult(result);
      if(window.updateAnalyticsFromRun) window.updateAnalyticsFromRun(result);
      showToast("Auto pipeline complete!", "success");
    } catch (e) {
      showToast("Auto-run error: " + e.message, "error");
    } finally {
      hideLoading();
    }
    return;
  }

  // ── MANUAL MODE: use pasted JSON ────────────────────────────────────────
  const raw = document.getElementById("json-input").value.trim();
  if (!raw) { showToast("Paste the JSON from ChatGPT first — or switch to Auto mode.", "warn"); return; }

  let parsedJson;
  try { parsedJson = JSON.parse(raw); }
  catch { showToast("Invalid JSON — check formatting.", "error"); return; }

  showLoading("Running compiler pipeline...");
  try {
    const r = await fetch(`${API}/run`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ json_input: parsedJson, nl_input: nl, role })
    });
    const result = await r.json();
    if (result.error) { showToast(result.error, "error"); return; }
    _currentResult = result;
    renderPipelineResult(result);
    if(window.updateAnalyticsFromRun) window.updateAnalyticsFromRun(result);
  } catch (e) {
    showToast("Pipeline error: " + e.message, "error");
  } finally {
    hideLoading();
  }
}

function renderPipelineResult(result) {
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

function toggleStage(header) {
  const body = header.nextElementSibling;
  const chevron = header.querySelector(".chevron");
  const isOpen = body.classList.contains("open");
  body.classList.toggle("open", !isOpen);
  chevron.classList.toggle("open", !isOpen);
}

function switchCodeTab(tab) {
  ["python", "sql", "ir", "ast"].forEach(t => {
    let el = document.getElementById("code-" + t);
    let tabEl = document.getElementById("ctab-" + t);
    if(el) el.classList.toggle("hidden", tab !== t);
    if(tabEl) tabEl.classList.toggle("active", tab === t);
  });
}

function renderHealingAlerts(sh) {
  const container = document.getElementById("healing-alerts");
  container.innerHTML = "";
  const events   = sh.session_events || [];
  const proposals = sh.new_proposals || [];

  if (!events.length && !proposals.length) {
    container.classList.add("hidden"); return;
  }

  container.classList.remove("hidden");
  proposals.forEach(prop => {
    const el = document.createElement("div");
    el.className = "healing-alert";
    el.innerHTML = `
      <div class="healing-alert-header">🔧 Self-Healing: ${prop.type}</div>
      <div class="healing-alert-body">${prop.reason}</div>
      <div class="healing-alert-actions">
        <button class="btn btn-sm btn-success" onclick="approveProposal('${prop.id}')">✓ Approve</button>
        <button class="btn btn-sm btn-ghost" onclick="rejectProposal('${prop.id}')">✕ Reject</button>
      </div>`;
    container.appendChild(el);
  });
}

// ─── TRAINING & SELF-HEALING PANEL ────────────────────────────────────────────

async function loadProposals() {
  try {
    const r    = await fetch(`${API}/self-healing/proposals`);
    const data = await r.json();
    const sum  = data.summary || {};

    document.getElementById("sh-entities").querySelector(".stat-num").textContent = sum.unknown_entities ?? "—";
    document.getElementById("sh-fields").querySelector(".stat-num").textContent   = sum.unknown_fields ?? "—";
    document.getElementById("sh-proposals").querySelector(".stat-num").textContent = sum.pending_proposals ?? "—";
    document.getElementById("sh-approved").querySelector(".stat-num").textContent  = sum.approved_rules ?? "—";

    const list = document.getElementById("proposals-list");
    const pending = data.pending || [];
    if (!pending.length) {
      list.innerHTML = `<div class="empty-state"><div class="empty-icon">✅</div><p>No pending proposals.</p></div>`;
      return;
    }
    list.innerHTML = "";
    pending.forEach(prop => {
      const el = document.createElement("div");
      el.className = "proposal-card";
      el.innerHTML = `
        <span class="proposal-type">${prop.type}</span>
        <div class="proposal-reason">${prop.reason}</div>
        <div class="proposal-actions">
          <button class="btn btn-sm btn-success" onclick="approveProposal('${prop.id}')">✓ Approve</button>
          <button class="btn btn-sm btn-danger"  onclick="rejectProposal('${prop.id}')">✕ Reject</button>
        </div>`;
      list.appendChild(el);
    });
  } catch (e) {
    appendLog(`[ERROR] Failed to load proposals: ${e.message}`, "error");
  }
}

async function approveProposal(id) {
  try {
    const r    = await fetch(`${API}/self-healing/approve`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ proposal_id: id })
    });
    const data = await r.json();
    if (data.success) {
      showToast("Proposal approved! Knowledge base updated.", "success");
      appendLog(`[HEAL] Approved proposal ${id}: ${(data.changes||[]).join(", ")}`, "heal");
      loadProposals();
    } else {
      showToast(data.message, "error");
    }
  } catch (e) { showToast(e.message, "error"); }
}

async function rejectProposal(id) {
  try {
    const r    = await fetch(`${API}/self-healing/reject`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ proposal_id: id, reason: "Owner rejected." })
    });
    const data = await r.json();
    showToast(data.success ? "Proposal rejected." : data.message,
              data.success ? "warn" : "error");
    loadProposals();
  } catch (e) { showToast(e.message, "error"); }
}

function handleFileSelect(e) {
  _selectedFile = e.target.files[0];
  if (_selectedFile) {
    document.getElementById("btn-upload").disabled = false;
    appendLog(`[UPLOAD] Selected: ${_selectedFile.name} (${(_selectedFile.size/1024).toFixed(1)} KB)`, "info");
  }
}

function handleDrop(e) {
  e.preventDefault();
  document.getElementById("upload-zone").classList.remove("drag-over");
  _selectedFile = e.dataTransfer.files[0];
  if (_selectedFile) {
    document.getElementById("btn-upload").disabled = false;
    appendLog(`[UPLOAD] Dropped: ${_selectedFile.name}`, "info");
  }
}

async function uploadDataset() {
  if (!_selectedFile) { showToast("No file selected.", "warn"); return; }
  const kind  = document.getElementById("dataset-kind").value;
  const form  = new FormData();
  form.append("file", _selectedFile);
  form.append("kind", kind);

  showLoading("Uploading dataset...");
  try {
    const r    = await fetch(`${API}/upload-dataset`, { method: "POST", body: form });
    const data = await r.json();
    if (data.success) {
      showToast(`Uploaded ${data.rows} rows to ${kind} dataset.`, "success");
      appendLog(`[UPLOAD] ✅ ${data.rows} rows saved to ${data.saved_to}`, "success");
    } else {
      showToast(data.error, "error");
    }
  } catch (e) {
    showToast("Upload failed: " + e.message, "error");
    appendLog(`[ERROR] Upload failed: ${e.message}`, "error");
  } finally {
    hideLoading();
  }
}

function appendLog(msg, type = "info") {
  const log = document.getElementById("training-log");
  const el  = document.createElement("div");
  const ts  = new Date().toLocaleTimeString();
  el.className = `log-entry log-${type}`;
  el.textContent = `[${ts}] ${msg}`;
  log.appendChild(el);
  log.scrollTop = log.scrollHeight;
}

function clearLog() {
  document.getElementById("training-log").innerHTML =
    `<div class="log-entry log-info">[SYSTEM] Log cleared.</div>`;
}

// ─── SAMPLE TESTS PANEL ───────────────────────────────────────────────────────

async function initTestPanel() {
  if (_allTests.length) return;
  try {
    const r = await fetch(`${API}/sample-tests`);
    _allTests = await r.json();
    renderTestCards(_allTests);
  } catch (e) {
    document.getElementById("tests-grid").innerHTML =
      `<div class="empty-state"><div class="empty-icon">❌</div><p>Failed to load tests: ${e.message}</p></div>`;
  }
}

function renderTestCards(tests, results = {}) {
  const grid = document.getElementById("tests-grid");
  grid.innerHTML = "";
  tests.forEach(test => {
    const res    = results[test.id];
    const actual = res?.actual;
    const match  = res?.match;
    const card   = document.createElement("div");
    card.className = `test-card ${res ? (match ? "match" : "no-match") : "pending"}`;
    card.id = `test-card-${test.id}`;
    card.onclick = () => viewTestDetail(test.id);
    card.innerHTML = `
      <div class="test-card-id">${test.id}</div>
      <div class="test-card-label">${test.label}</div>
      <div class="test-card-nl">${test.nl}</div>
      <div class="test-card-result">
        <span>Expected: <span class="badge badge-${badgeClass(test.expected_decision)}">${test.expected_decision.replace(/_/g," ")}</span></span>
        ${actual ? `<span>Actual: <span class="badge badge-${badgeClass(actual)}">${actual.replace(/_/g," ")}</span></span>` : "<span class='badge badge-pending'>Pending</span>"}
      </div>`;
    grid.appendChild(card);
  });
}

function badgeClass(d) {
  if (!d) return "pending";
  if (d === "APPROVED") return "approved";
  if (d === "BLOCKED")  return "blocked";
  return "warn";
}

async function runAllTests() {
  const role = document.getElementById("test-role-select").value;
  showLoading("Running all sample tests...");

  try {
    const r    = await fetch(`${API}/run-all-tests`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ role })
    });
    const data = await r.json();

    // Build results map
    const resMap = {};
    (data.results || []).forEach(r => { resMap[r.id] = r; });
    renderTestCards(_allTests, resMap);

    // Summary
    const sum = document.getElementById("test-summary");
    sum.innerHTML = `
      <div class="test-stat total"><div class="test-stat-num">${data.total}</div><div class="test-stat-label">Total</div></div>
      <div class="test-stat pass"><div class="test-stat-num">${data.passed}</div><div class="test-stat-label">Passed</div></div>
      <div class="test-stat fail"><div class="test-stat-num">${data.failed}</div><div class="test-stat-label">Failed</div></div>`;
    sum.classList.remove("hidden");
    
    if(window.updateAnalyticsFromBatch) window.updateAnalyticsFromBatch(data);
    
    showToast(`Tests done: ${data.passed}/${data.total} passed.`,
              data.failed === 0 ? "success" : "warn");
  } catch (e) {
    showToast("Tests failed: " + e.message, "error");
  } finally {
    hideLoading();
  }
}

async function viewTestDetail(testId) {
  const test = _allTests.find(t => t.id === testId);
  if (!test) return;

  const role = document.getElementById("test-role-select").value;
  showLoading(`Running ${testId}...`);
  try {
    const r    = await fetch(`${API}/run-sample-test`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ test_id: testId, role })
    });
    const result = await r.json();
    hideLoading();

    const meta     = result.test_meta || {};
    const decision = result.explanation?.overall_decision || "—";
    const detail   = document.getElementById("test-detail-content");
    detail.innerHTML = `
      <div class="test-summary" style="display:flex;gap:20px;padding:14px 18px;background:var(--bg-elevated);border-radius:12px;">
        <div><strong>${test.id}</strong>: ${test.label}</div>
        <div>Expected: <span class="badge badge-${badgeClass(meta.expected_decision)}">${(meta.expected_decision||"").replace(/_/g," ")}</span></div>
        <div>Actual: <span class="badge badge-${badgeClass(decision)}">${decision.replace(/_/g," ")}</span></div>
        <div>${meta.match ? "✅ MATCH" : "❌ MISMATCH"}</div>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
        <div>
          <div style="font-size:0.8rem;font-weight:600;margin-bottom:8px;color:var(--accent-secondary);">Generated Python</div>
          <pre class="code-block">${escHtml(result.code?.python_code || "")}</pre>
        </div>
        <div>
          <div style="font-size:0.8rem;font-weight:600;margin-bottom:8px;color:var(--accent-secondary);">Generated SQL</div>
          <pre class="code-block">${escHtml(result.code?.sql_code || "")}</pre>
        </div>
      </div>
      <div>
        <div style="font-size:0.8rem;font-weight:600;margin-bottom:8px;color:var(--accent-secondary);">Audit Summary</div>
        <div class="result-summary">${(result.explanation?.natural_language_summary || "").replace(/\n/g, "<br>")}</div>
      </div>`;

    document.getElementById("test-detail-title").textContent = `Test Detail: ${test.label}`;
    document.getElementById("test-detail-card").classList.remove("hidden");
    document.getElementById("test-detail-card").scrollIntoView({ behavior: "smooth" });
  } catch (e) {
    hideLoading();
    showToast("Failed: " + e.message, "error");
  }
}

function closeTestDetail() {
  document.getElementById("test-detail-card").classList.add("hidden");
}

// ─── KNOWLEDGE BASE PANEL ─────────────────────────────────────────────────────

async function loadOntology() {
  try {
    const r = await fetch(`${API}/ontology`);
    document.getElementById("ontology-viewer").textContent = JSON.stringify(await r.json(), null, 2);
  } catch (e) { document.getElementById("ontology-viewer").textContent = "Error: " + e.message; }
}
async function loadPolicy() {
  try {
    const r = await fetch(`${API}/policy`);
    document.getElementById("policy-viewer").textContent = JSON.stringify(await r.json(), null, 2);
  } catch (e) { document.getElementById("policy-viewer").textContent = "Error: " + e.message; }
}
async function loadSecurityPatterns() {
  try {
    const r = await fetch(`${API}/security-patterns`);
    document.getElementById("security-viewer").textContent = JSON.stringify(await r.json(), null, 2);
  } catch (e) { document.getElementById("security-viewer").textContent = "Error: " + e.message; }
}

// ─── BATCH POLICY TEST ────────────────────────────────────────────────────────

function handlePolicyFileSelect(e) {
  _policyFile = e.target.files[0];
  if (_policyFile) {
    document.getElementById("policy-file-name").textContent = _policyFile.name;
    document.getElementById("btn-batch-policy").disabled = false;
    appendLog(`[BATCH] Selected: ${_policyFile.name} (${(_policyFile.size/1024).toFixed(1)} KB)`, "info");
  }
}

async function runBatchPolicyTest() {
  if (!_policyFile) { showToast("Select a CSV file first.", "warn"); return; }
  const role = document.getElementById("policy-batch-role").value;
  const form = new FormData();
  form.append("file", _policyFile);
  form.append("role", role);

  showLoading("Running batch policy test...");
  try {
    const r    = await fetch(`${API}/batch-policy-test`, { method: "POST", body: form });
    const data = await r.json();
    if (data.error) { showToast("Error: " + data.error, "error"); hideLoading(); return; }

    const resultsDiv = document.getElementById("batch-policy-results");
    resultsDiv.classList.remove("hidden");

    if (window.updateAnalyticsFromBatch) window.updateAnalyticsFromBatch(data);

    // Summary stats
    document.getElementById("batch-policy-summary").innerHTML = `
      <div class="test-summary" style="flex-wrap:wrap;gap:20px;">
        <div class="test-stat total">
          <div class="test-stat-num">${data.total}</div>
          <div class="test-stat-label">Total Rows</div>
        </div>
        <div class="test-stat pass">
          <div class="test-stat-num">${data.passed}</div>
          <div class="test-stat-label">Passed</div>
        </div>
        <div class="test-stat fail">
          <div class="test-stat-num">${data.blocked}</div>
          <div class="test-stat-label">Blocked</div>
        </div>
        <div class="test-stat total">
          <div class="test-stat-num" style="color:var(--violet)">${data.new_policy_proposals}</div>
          <div class="test-stat-label">New Proposals</div>
        </div>
      </div>`;

    // Policy proposals
    const propDiv = document.getElementById("batch-policy-proposals");
    propDiv.innerHTML = "";
    if (data.proposals && data.proposals.length) {
      const h = document.createElement("div");
      h.innerHTML = `<div class="section-label" style="margin-bottom:8px;margin-top:8px;">
        Auto-Generated Policy Rule Proposals</div>`;
      propDiv.appendChild(h);
      data.proposals.forEach(p => {
        const el = document.createElement("div");
        el.className = "proposal-card";
        el.innerHTML = `
          <span class="proposal-type" style="background:var(--violet-light);color:var(--violet);">
            POLICY&nbsp;${p.subtype || "RULE"}
          </span>
          <div class="proposal-reason"><strong>${p.description}</strong></div>
          <div style="font-size:0.75rem;color:#6b7280;">
            Occurred ${p.occurrence_count} time(s) in batch
          </div>
          <div class="proposal-actions">
            <button class="btn btn-sm btn-success" onclick="approveProposal('${p.id}')">&#10003; Approve</button>
            <button class="btn btn-sm btn-danger"  onclick="rejectProposal('${p.id}')">&#10007; Reject</button>
          </div>`;
        propDiv.appendChild(el);
      });
      showToast(`${data.new_policy_proposals} new policy proposals generated!`, "warn");
      appendLog(`[BATCH] ${data.new_policy_proposals} proposals from ${data.total} rows. Pass:${data.passed} Block:${data.blocked}`, "heal");
    } else {
      propDiv.innerHTML = `<div class="empty-state"><div class="empty-icon">&#9989;</div>
        <p>No new policy proposals — all violations match existing rules.</p></div>`;
      showToast("Batch complete. No new policy issues.", "success");
    }

    // Log violation summary
    const viol = data.policy_violations_summary || {};
    if (Object.keys(viol).length) {
      appendLog(`[BATCH] Violations: ${Object.entries(viol).map(([k,v])=>k+":"+v).join(" | ")}`, "warn");
    }
  } catch (e) {
    showToast("Batch test error: " + e.message, "error");
    appendLog("[ERROR] Batch test: " + e.message, "error");
  } finally {
    hideLoading();
  }
}

// ─── TOASTS ───────────────────────────────────────────────────────────────────

function showToast(msg, type = "info") {
  const c  = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = msg;
  c.appendChild(el);
  setTimeout(() => { el.remove(); }, 4500);
}

// ─── LOADING ──────────────────────────────────────────────────────────────────

function showLoading(text = "Working...") {
  document.getElementById("loading-text").textContent = text;
  document.getElementById("loading-overlay").classList.remove("hidden");
}
function hideLoading() {
  document.getElementById("loading-overlay").classList.add("hidden");
}

// ─── UTILS ────────────────────────────────────────────────────────────────────

function escHtml(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

// ─── INIT ─────────────────────────────────────────────────────────────────────

document.addEventListener("DOMContentLoaded", () => {
  checkServer();
  setInterval(checkServer, 15000);
  switchMode("manual");  // start in manual mode by default
});
