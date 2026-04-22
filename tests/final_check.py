"""
tests/final_check.py
Quick final verification: 37 unit tests + 20 sample API tests + smoke test.
"""
import sys, subprocess, os, json
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

print("=" * 62)
print("  FINAL VERIFICATION")
print("=" * 62)

# ── 1. Unit tests ──────────────────────────────────────────
print("\n[1/3] Running 37 unit tests...")
loader  = unittest.TestLoader()
suite   = loader.discover(os.path.join(BASE, "tests"),
                          pattern="test_*.py")
runner  = unittest.TextTestRunner(verbosity=0, stream=open(os.devnull,"w"))
result  = runner.run(suite)
unit_ok = result.wasSuccessful()
total_u = result.testsRun
fail_u  = len(result.failures) + len(result.errors)
print(f"    Unit tests : {total_u - fail_u}/{total_u} passed  {'✅' if unit_ok else '❌'}")
if not unit_ok:
    for fail in result.failures + result.errors:
        print(f"    FAIL: {fail[0]}")

# ── 2. Sample tests via API ────────────────────────────────
print("\n[2/3] Running 20 sample tests via API...")
try:
    import urllib.request, urllib.error
    payload = json.dumps({"role": "admin"}).encode()
    req = urllib.request.Request(
        "http://localhost:5000/api/run-all-tests",
        data=payload,
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())
    passed = data["passed"]
    total  = data["total"]
    api_ok = passed == total
    print(f"    Sample tests: {passed}/{total} passed  {'✅' if api_ok else '❌'}")
    for r in data["results"]:
        if not r.get("match"):
            print(f"    FAIL {r['id']}: expected={r.get('expected')}  actual={r.get('actual')}")
except Exception as e:
    api_ok = False
    print(f"    ❌ API error: {e}")
    print("    (Is gui_server.py running?)")

# ── 3. Batch policy CSV test ───────────────────────────────
print("\n[3/3] Batch policy CSV test...")
csv_path = os.path.join(BASE, "data", "test_cases", "sample_policy_test.csv")
try:
    import urllib.request
    with open(csv_path, "rb") as f:
        csv_bytes = f.read()

    boundary = b"----boundary1234"
    body  = b"--" + boundary + b"\r\n"
    body += b'Content-Disposition: form-data; name="role"\r\n\r\nviewer\r\n'
    body += b"--" + boundary + b"\r\n"
    body += b'Content-Disposition: form-data; name="file"; filename="test.csv"\r\n'
    body += b"Content-Type: text/csv\r\n\r\n"
    body += csv_bytes + b"\r\n"
    body += b"--" + boundary + b"--\r\n"

    req = urllib.request.Request(
        "http://localhost:5000/api/batch-policy-test",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary.decode()}"}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        bd = json.loads(resp.read())
    batch_ok = "total" in bd and "error" not in bd
    print(f"    Batch: {bd.get('total',0)} rows, "
          f"{bd.get('passed',0)} passed, "
          f"{bd.get('blocked',0)} blocked, "
          f"{bd.get('new_policy_proposals',0)} proposals  {'✅' if batch_ok else '❌'}")
except Exception as e:
    batch_ok = False
    print(f"    ❌ Batch error: {e}")

# ── Summary ────────────────────────────────────────────────
print("\n" + "=" * 62)
all_ok = unit_ok and api_ok and batch_ok
status = "ALL SYSTEMS GREEN ✅" if all_ok else "⚠ SOME CHECKS FAILED"
print(f"  {status}")
print(f"  Unit: {total_u - fail_u}/{total_u}  |  "
      f"Sample API: {passed if api_ok else '?'}/{total if api_ok else '?'}  |  "
      f"Batch: {'OK' if batch_ok else 'FAIL'}")
print("=" * 62)
sys.exit(0 if all_ok else 1)
