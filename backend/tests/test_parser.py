import sys
import json
import logging
import os
sys.path.append('d:/BankTrace2/backend')

from services.parser import parse_pdf_statement
from services.categorizer import categorize_transactions

logging.basicConfig(level=logging.INFO)

print("Parsing SBI...")
with open(os.path.join(sys.path[-1], 'sample_data', 'sample_sbi_statement.pdf'), 'rb') as f:
    sbi_bytes = f.read()
sbi_res = parse_pdf_statement(sbi_bytes)
txns = categorize_transactions(sbi_res.get('transactions', []))
with open('test_sbi.json', 'w') as f:
    json.dump(txns, f, indent=2)
print(f"Parsed {len(txns)} SBI transactions.")

print("Parsing HDFC...")
with open(os.path.join(sys.path[-1], 'sample_data', 'sample_hdfc_statement.pdf'), 'rb') as f:
    hdfc_bytes = f.read()
hdfc_res = parse_pdf_statement(hdfc_bytes)
txns2 = categorize_transactions(hdfc_res.get('transactions', []))
with open('test_hdfc.json', 'w') as f:
    json.dump(txns2, f, indent=2)
print(f"Parsed {len(txns2)} HDFC transactions.")
