"""patch_ir_ast.py - adds IR and AST visibility tabs """
import os

BASE = os.path.dirname(os.path.abspath(__file__))
index_path = os.path.join(BASE, "gui", "index.html")
js_path    = os.path.join(BASE, "gui", "app.js")

# --- Patch index.html ---
with open(index_path, encoding="utf-8") as f:
    idx = f.read()

# Live Compiler modal tabs
old_live_tabs = '''<button class="code-tab active" onclick="switchCodeTab('python')" id="ctab-python">Python Function</button>
          <button class="code-tab" onclick="switchCodeTab('sql')" id="ctab-sql">SQL Query</button>'''
new_live_tabs = '''<button class="code-tab active" onclick="switchCodeTab('python')" id="ctab-python">Python Function</button>
          <button class="code-tab" onclick="switchCodeTab('sql')" id="ctab-sql">SQL Query</button>
          <button class="code-tab" onclick="switchCodeTab('ir')" id="ctab-ir">Raw IR</button>
          <button class="code-tab" onclick="switchCodeTab('ast')" id="ctab-ast">Raw AST</button>'''

idx = idx.replace(old_live_tabs, new_live_tabs)

# Live Compiler code blocks
old_live_code = '''<pre class="code-block" id="code-python"></pre>
        <pre class="code-block hidden" id="code-sql"></pre>'''
new_live_code = '''<pre class="code-block" id="code-python"></pre>
        <pre class="code-block hidden" id="code-sql"></pre>
        <pre class="code-block hidden" id="code-ir"></pre>
        <pre class="code-block hidden" id="code-ast"></pre>'''

idx = idx.replace(old_live_code, new_live_code)

with open(index_path, "w", encoding="utf-8") as f:
    f.write(idx)


# --- Patch app.js ---
with open(js_path, encoding="utf-8") as f:
    appjs = f.read()

# renderPipelineResult assignments
old_render = '''document.getElementById("code-python").textContent = result.code.python_code || "# No code generated.";
  document.getElementById("code-sql").textContent    = result.code.sql_code    || "-- No SQL generated.";
  codeEl.classList.remove("hidden");'''

new_render = '''document.getElementById("code-python").textContent = result.code.python_code || "# No code generated.";
  document.getElementById("code-sql").textContent    = result.code.sql_code    || "-- No SQL generated.";
  document.getElementById("code-ir") && (document.getElementById("code-ir").textContent = JSON.stringify(result.ir || {}, null, 2));
  document.getElementById("code-ast") && (document.getElementById("code-ast").textContent = JSON.stringify(result.ast || {}, null, 2));
  codeEl.classList.remove("hidden");'''

if 'document.getElementById("code-ir") &&' not in appjs:
    appjs = appjs.replace(old_render, new_render)

# switchCodeTab function
old_switch = '''function switchCodeTab(tab) {
  document.getElementById("code-python").classList.toggle("hidden", tab !== "python");
  document.getElementById("code-sql").classList.toggle("hidden", tab !== "sql");
  document.getElementById("ctab-python").classList.toggle("active", tab === "python");
  document.getElementById("ctab-sql").classList.toggle("active", tab === "sql");
}'''
new_switch = '''function switchCodeTab(tab) {
  ["python", "sql", "ir", "ast"].forEach(t => {
    let el = document.getElementById("code-" + t);
    let tabEl = document.getElementById("ctab-" + t);
    if(el) el.classList.toggle("hidden", tab !== t);
    if(tabEl) tabEl.classList.toggle("active", tab === t);
  });
}'''

if '["python", "sql", "ir", "ast"].forEach' not in appjs:
    appjs = appjs.replace(old_switch, new_switch)

# Test Modal Detail tab generation (the modal creates tabs dynamically so we patch openTestDetail if present)
# Search for dynamically created tabs in Test Suite modal
old_modal_tabs = '''<button class="code-tab active" onclick="switchModalTab('python')" id="mtab-python">Python</button>
            <button class="code-tab" onclick="switchModalTab('sql')" id="mtab-sql">SQL</button>'''
new_modal_tabs = '''<button class="code-tab active" onclick="switchModalTab('python')" id="mtab-python">Python</button>
            <button class="code-tab" onclick="switchModalTab('sql')" id="mtab-sql">SQL</button>
            <button class="code-tab" onclick="switchModalTab('ir')" id="mtab-ir">Raw IR</button>
            <button class="code-tab" onclick="switchModalTab('ast')" id="mtab-ast">Raw AST</button>'''

if old_modal_tabs in appjs:
    appjs = appjs.replace(old_modal_tabs, new_modal_tabs)

old_modal_code = '''<pre class="code-block" id="mcode-python">${escHtml(result.code?.python_code || "# No code")}</pre>
          <pre class="code-block hidden" id="mcode-sql">${escHtml(result.code?.sql_code || "-- No SQL")}</pre>'''
new_modal_code = '''<pre class="code-block" id="mcode-python">${escHtml(result.code?.python_code || "# No code")}</pre>
          <pre class="code-block hidden" id="mcode-sql">${escHtml(result.code?.sql_code || "-- No SQL")}</pre>
          <pre class="code-block hidden" id="mcode-ir">${escHtml(JSON.stringify(result.ir || {}, null, 2))}</pre>
          <pre class="code-block hidden" id="mcode-ast">${escHtml(JSON.stringify(result.ast || {}, null, 2))}</pre>'''

if old_modal_code in appjs:
    appjs = appjs.replace(old_modal_code, new_modal_code)

# switchModalTab
old_mswitch = '''window.switchModalTab = function(tab) {
    document.getElementById("mcode-python").classList.toggle("hidden", tab !== "python");
    document.getElementById("mcode-sql").classList.toggle("hidden", tab !== "sql");
    document.getElementById("mtab-python").classList.toggle("active", tab === "python");
    document.getElementById("mtab-sql").classList.toggle("active", tab === "sql");
  };'''
new_mswitch = '''window.switchModalTab = function(tab) {
    ["python", "sql", "ir", "ast"].forEach(t => {
      let el = document.getElementById("mcode-" + t);
      let tabEl = document.getElementById("mtab-" + t);
      if(el) el.classList.toggle("hidden", tab !== t);
      if(tabEl) tabEl.classList.toggle("active", tab === t);
    });
  };'''

if old_mswitch in appjs:
    appjs = appjs.replace(old_mswitch, new_mswitch)

with open(js_path, "w", encoding="utf-8") as f:
    f.write(appjs)

print("HTML/JS patches for IR/AST viewer applied.")
