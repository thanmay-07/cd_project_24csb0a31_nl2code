"""patch_explainability.py — fixes f-string backslash SyntaxError at line 394"""
import os

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "core", "explainability.py")

with open(path, encoding="utf-8") as f:
    lines = f.readlines()

# Line 390-397 (0-indexed: 389-396) is the if code_ok block
# Replace lines 390-397 (1-indexed) = index 389-396

NEW_BLOCK = [
    "    if code_ok:\n",
    "        _cs = parsed_json.get('constraint_set', [])\n",
    "        _parts = [\n",
    "            '{} {} {}'.format(c.get('left','?'), c.get('operator','?'), c.get('right','?'))\n",
    "            for c in _cs if str(c.get('operator','')).upper() not in ('AND','OR')\n",
    "        ]\n",
    "        _where = ' AND '.join(_parts) if _parts else '(no conditions)'\n",
    "        why_code += (\n",
    "            f'Generated {py_lines} lines of Python and {sql_lines} lines of SQL. '\n",
    "            f'WHERE clause implemented as: WHERE {_where}. '\n",
    "            'Always use parameterized queries in production to prevent injection.'\n",
    "        )\n",
]

# Replace lines 389..396 (0-indexed, inclusive)
new_lines = lines[:389] + NEW_BLOCK + lines[397:]

content = "".join(new_lines)

# Verify compiles
try:
    compile(content, path, "exec")
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Success: fixed explainability.py ({len(new_lines)} lines)")
except SyntaxError as e:
    print(f"STILL broken at line {e.lineno}: {e.msg}")
    # Print context
    for i in range(max(0, e.lineno-3), min(len(new_lines), e.lineno+3)):
        print(f"  {i+1}: {new_lines[i].rstrip()}")
