import sys
import json
import logging
sys.path.append('d:/BankTrace2/backend')

from services.parser import parse_pdf_statement
from services.categorizer import categorize_transactions

logging.basicConfig(level=logging.INFO)

print("Parsing SBI...")
with open('d:/BankTrace2/AccountStatement_23032026_18112_unlocked.pdf', 'rb') as f:
    sbi_bytes = f.read()
sbi_res = parse_pdf_statement(sbi_bytes)
txns = categorize_transactions(sbi_res.get('transactions', []))
with open('test_sbi.json', 'w') as f:
    json.dump(txns, f, indent=2)
print(f"Parsed {len(txns)} SBI transactions.")

print("Parsing HDFC...")
with open('d:/BankTrace2/HDFC OG.pdf', 'rb') as f:
    hdfc_bytes = f.read()
hdfc_res = parse_pdf_statement(hdfc_bytes)
txns2 = categorize_transactions(hdfc_res.get('transactions', []))
with open('test_hdfc.json', 'w') as f:
    json.dump(txns2, f, indent=2)
print(f"Parsed {len(txns2)} HDFC transactions.")
