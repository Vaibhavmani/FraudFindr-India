"""Full verification test for FraudFindr India."""
import requests
import json
import sys
import os

os.environ["PYTHONIOENCODING"] = "utf-8"

BASE = "http://localhost:8000"
results = []

def test(name, fn):
    try:
        ok, msg = fn()
        status = "PASS" if ok else "FAIL"
        results.append((name, status, msg))
        tag = "[PASS]" if ok else "[FAIL]"
        print(f"{tag} {name}: {msg}")
    except Exception as e:
        results.append((name, "ERROR", str(e)))
        print(f"[ERR ] {name}: {e}")

# 1. SBI Demo Data
def test_sbi_demo():
    r = requests.post(f"{BASE}/api/demo-data", json={
        "bank_format": "SBI", "num_accounts": 5,
        "num_transactions": 100, "fraud_ratio": 0.2
    })
    d = r.json()
    ok = r.status_code == 200 and d.get("success") and d["bank_format"] == "SBI"
    return ok, f"{d.get('total_transactions', 0)} txns, {d.get('total_accounts', 0)} accounts, {d.get('anomalies_detected', 0)} anomalies"

test("SBI Demo Data", test_sbi_demo)

# 2. Verify stats after SBI demo
def test_stats_after_sbi():
    r = requests.get(f"{BASE}/api/stats")
    d = r.json()
    ok = d.get("data_loaded") and d["total_transactions"] > 0
    return ok, f"Loaded: {d['data_loaded']}, {d['total_transactions']} txns, bank: {d.get('bank_format')}"

test("Stats after SBI Demo", test_stats_after_sbi)

# 3. HDFC Demo Data
def test_hdfc_demo():
    r = requests.post(f"{BASE}/api/demo-data", json={
        "bank_format": "HDFC", "num_accounts": 5,
        "num_transactions": 100, "fraud_ratio": 0.2
    })
    d = r.json()
    ok = r.status_code == 200 and d.get("success") and d["bank_format"] == "HDFC"
    return ok, f"{d.get('total_transactions', 0)} txns, {d.get('total_accounts', 0)} accounts, {d.get('anomalies_detected', 0)} anomalies"

test("HDFC Demo Data", test_hdfc_demo)

# 4. Verify stats after HDFC demo
def test_stats_after_hdfc():
    r = requests.get(f"{BASE}/api/stats")
    d = r.json()
    ok = d.get("data_loaded") and d["bank_format"] == "HDFC"
    return ok, f"bank: {d.get('bank_format')}, {d['total_transactions']} txns"

test("Stats after HDFC Demo", test_stats_after_hdfc)

# 5. SBI CSV Upload
def test_sbi_csv_upload():
    with open("sample_data/test_sbi.csv", "rb") as f:
        r = requests.post(f"{BASE}/api/upload", files={"file": ("test_sbi.csv", f, "text/csv")})
    d = r.json()
    ok = r.status_code == 200 and d.get("success") and d["bank_detected"] == "SBI"
    return ok, f"Status {r.status_code}, bank: {d.get('bank_detected')}, {d.get('total_transactions', 0)} txns"

test("SBI CSV Upload", test_sbi_csv_upload)

# 6. HDFC CSV Upload
def test_hdfc_csv_upload():
    with open("sample_data/test_hdfc.csv", "rb") as f:
        r = requests.post(f"{BASE}/api/upload", files={"file": ("test_hdfc.csv", f, "text/csv")})
    d = r.json()
    ok = r.status_code == 200 and d.get("success") and d.get("bank_detected") == "HDFC"
    msg = f"Status {r.status_code}, bank: {d.get('bank_detected', 'N/A')}, txns: {d.get('total_transactions', d.get('detail', 'N/A'))}"
    return ok, msg

test("HDFC CSV Upload", test_hdfc_csv_upload)

# 7. Graph endpoint
def test_graph():
    r = requests.get(f"{BASE}/api/graph")
    d = r.json()
    ok = "nodes" in d and "edges" in d
    return ok, f"{len(d.get('nodes', []))} nodes, {len(d.get('edges', []))} edges"

test("Fund Trail Graph", test_graph)

# 8. Anomalies endpoint
def test_anomalies():
    r = requests.get(f"{BASE}/api/anomalies")
    d = r.json()
    ok = "results" in d
    return ok, f"{d.get('total_accounts', 0)} accounts, {d.get('flagged_accounts', 0)} flagged"

test("Anomaly Detection", test_anomalies)

# 9. Transactions endpoint
def test_transactions():
    r = requests.get(f"{BASE}/api/transactions")
    d = r.json()
    ok = "transactions" in d and d["total"] > 0
    return ok, f"{d['total']} total, page {d['page']}/{d.get('total_pages', 0)}"

test("Transactions Endpoint", test_transactions)

# 10. PDF Upload (with a fake PDF - should fail gracefully)
def test_pdf_upload_error():
    r = requests.post(f"{BASE}/api/upload", files={"file": ("test.pdf", b"%PDF-fake", "application/pdf")})
    ok = r.status_code == 400 and "detail" in r.json()
    return ok, f"Status {r.status_code}, graceful error: {r.json().get('detail', '')[:80]}"

test("PDF Upload Error Handling", test_pdf_upload_error)

# 11. Unsupported format
def test_unsupported():
    r = requests.post(f"{BASE}/api/upload", files={"file": ("test.txt", b"hello", "text/plain")})
    ok = r.status_code == 400
    return ok, f"Status {r.status_code}, msg: {r.json().get('detail', '')}"

test("Unsupported Format Rejection", test_unsupported)

# 12. Report generation
def test_report():
    # First load some data
    requests.post(f"{BASE}/api/demo-data", json={"bank_format": "SBI", "num_accounts": 5, "num_transactions": 50, "fraud_ratio": 0.2})
    r = requests.post(f"{BASE}/api/report", json={"case_number": "TEST-001", "officer_name": "Test Officer"})
    ok = r.status_code == 200 and r.headers.get("content-type") == "application/pdf"
    return ok, f"Status {r.status_code}, content-type: {r.headers.get('content-type')}, size: {len(r.content)} bytes"

test("PDF Report Generation", test_report)

# Summary
print()
print("=" * 60)
passed = sum(1 for _, s, _ in results if s == "PASS")
failed = sum(1 for _, s, _ in results if s == "FAIL")
errors = sum(1 for _, s, _ in results if s == "ERROR")
print(f"Results: {passed} passed, {failed} failed, {errors} errors out of {len(results)} tests")
print("=" * 60)
for name, status, msg in results:
    if status != "PASS":
        print(f"  {status}: {name} - {msg}")
if failed > 0 or errors > 0:
    sys.exit(1)
