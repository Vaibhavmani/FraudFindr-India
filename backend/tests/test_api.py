import requests
import json
import time

BASE_URL = "http://127.0.0.1:8000"

def test_root():
    try:
        r = requests.get(f"{BASE_URL}/")
        print(f"Root endpoint: {r.status_code}")
        # print(r.json())
        return True
    except Exception as e:
        print(f"Root test failed: {e}")
        return False

def test_demo(bank):
    print(f"\nTesting demo for {bank}...")
    try:
        r = requests.post(f"{BASE_URL}/api/demo-data", 
                         json={"bank_format": bank})
        print(f"Demo {bank} status: {r.status_code}")
        data = r.json()
        print(f"Success: {data.get('success')}")
        print(f"Transactions: {data.get('total_transactions')}")
        return data.get('success')
    except Exception as e:
        print(f"Demo {bank} test failed: {e}")
        return False

if __name__ == "__main__":
    # Wait for backend to be ready
    for i in range(5):
        if test_root():
            break
        print("Waiting for backend...")
        time.sleep(2)
        
    sbi_ok = test_demo("SBI")
    hdfc_ok = test_demo("HDFC")
    if sbi_ok and hdfc_ok:
        print("\n=== ALL TESTS PASSED ===")
    else:
        print("\n=== SOME TESTS FAILED ===")
