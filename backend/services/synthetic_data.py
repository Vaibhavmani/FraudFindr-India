"""
Synthetic Indian transaction dataset generator.

Generates realistic bank statement data in SBI and HDFC CSV formats
with embedded fraud patterns (mule chains, structuring, velocity spikes).
"""
import csv
import random
import string
import io
from datetime import datetime, timedelta
from pathlib import Path

# --- Indian bank constants ---
INDIAN_BANKS_IFSC = {
    "SBI": ["SBIN0001234", "SBIN0005678", "SBIN0009012"],
    "HDFC": ["HDFC0001234", "HDFC0005678", "HDFC0009012"],
    "ICICI": ["ICIC0001234", "ICIC0005678"],
    "AXIS": ["UTIB0001234", "UTIB0005678"],
    "PNB": ["PUNB0001234", "PUNB0005678"],
    "BOB": ["BARB0001234"],
    "KOTAK": ["KKBK0001234"],
}

UPI_HANDLES = [
    "@sbi", "@oksbi", "@hdfc", "@hdfcbank", "@icici", "@okaxis",
    "@axisbank", "@paytm", "@ybl", "@ibl", "@upi", "@kotak",
]

INDIAN_NAMES = [
    "Rajesh Kumar", "Priya Sharma", "Amit Patel", "Sunita Devi",
    "Vikram Singh", "Anita Gupta", "Rohit Verma", "Kavita Joshi",
    "Suresh Yadav", "Meena Reddy", "Arun Tiwari", "Deepa Nair",
    "Manoj Dubey", "Rekha Iyer", "Sanjay Mishra", "Pooja Saxena",
    "Ramesh Pandey", "Geeta Chauhan", "Nitin Agarwal", "Swati Kulkarni",
]

MERCHANT_NAMES = [
    "Reliance Fresh", "Big Bazaar", "DMart", "Amazon India",
    "Flipkart", "Swiggy", "Zomato", "Ola", "Uber India",
    "IRCTC", "BookMyShow", "PhonePe Merchant", "Paytm Mall",
    "MakeMyTrip", "Jio Recharge", "Airtel Prepaid",
    "LIC Premium", "HDFC Life", "SBI MF", "Zerodha",
]

GOVT_SCHEMES = [
    "PM-KISAN", "DBT/LPG SUBSIDY", "MGNREGA WAGES",
    "PM-SVANIDHI", "SCHOLARSHIP/GOI",
]


def _random_account_number():
    return "".join(random.choices(string.digits, k=random.choice([11, 12, 14])))


def _random_vpa(name: str):
    clean = name.lower().replace(" ", "")
    suffix = random.choice(UPI_HANDLES)
    return f"{clean}{random.randint(1, 99)}{suffix}"


def _random_utr():
    return "".join(random.choices(string.digits, k=12))


def _random_rrn():
    return "".join(random.choices(string.digits, k=12))


def _format_date_sbi(dt: datetime) -> str:
    return dt.strftime("%d %b %Y")


def _format_date_hdfc(dt: datetime) -> str:
    return dt.strftime("%d/%m/%y")


def generate_accounts(num_accounts: int = 8):
    """Generate a set of account profiles."""
    accounts = []
    for i in range(num_accounts):
        bank = random.choice(list(INDIAN_BANKS_IFSC.keys()))
        accounts.append({
            "id": f"ACC_{i+1:03d}",
            "number": _random_account_number(),
            "holder": random.choice(INDIAN_NAMES),
            "bank": bank,
            "ifsc": random.choice(INDIAN_BANKS_IFSC[bank]),
            "vpa": _random_vpa(random.choice(INDIAN_NAMES)),
            "is_mule": False,
        })
    return accounts


def _generate_legitimate_transactions(
    accounts: list, start_date: datetime, num_txns: int
) -> list:
    """Generate legitimate transaction patterns."""
    transactions = []
    for _ in range(num_txns):
        src = random.choice(accounts)
        is_debit = random.random() < 0.55

        txn_date = start_date + timedelta(
            days=random.randint(0, 90),
            hours=random.randint(8, 22),
            minutes=random.randint(0, 59),
        )

        # Determine transaction type
        txn_type = random.choices(
            ["UPI", "NEFT", "IMPS", "ATM", "POS", "EMI", "GOVT", "INTEREST"],
            weights=[35, 15, 15, 10, 10, 5, 5, 5],
            k=1,
        )[0]

        amount = 0
        description = ""
        ref = _random_utr()
        counterparty = random.choice(accounts)

        if txn_type == "UPI":
            amount = round(random.uniform(50, 15000), 2)
            if random.random() < 0.4:
                merchant = random.choice(MERCHANT_NAMES)
                description = f"UPI/{ref}/{merchant}/{counterparty['vpa']}"
            else:
                description = f"UPI/{ref}/{counterparty['holder']}/{counterparty['vpa']}"
        elif txn_type == "NEFT":
            amount = round(random.uniform(5000, 200000), 2)
            description = f"NEFT/N{ref[:9]}/{counterparty['holder']}/{counterparty['ifsc']}"
        elif txn_type == "IMPS":
            amount = round(random.uniform(1000, 100000), 2)
            description = f"IMPS/{ref}/{counterparty['holder']}"
        elif txn_type == "ATM":
            is_debit = True
            amount = random.choice([500, 1000, 2000, 5000, 10000, 20000])
            description = f"ATM/CASH WDL/{random.choice(['SBI ATM', 'HDFC ATM', 'AXIS ATM'])}/{src['ifsc'][:8]}"
        elif txn_type == "POS":
            is_debit = True
            amount = round(random.uniform(100, 25000), 2)
            description = f"POS/{ref[:8]}/{random.choice(MERCHANT_NAMES)}"
        elif txn_type == "EMI":
            is_debit = True
            amount = random.choice([3999, 5499, 7999, 12499, 15999])
            description = f"EMI/LOAN REPAYMENT/{random.choice(['HDFC LTD', 'BAJAJ FIN', 'SBI CARDS'])}"
        elif txn_type == "GOVT":
            is_debit = False
            amount = random.choice([2000, 6000, 3456, 1500, 5000])
            description = f"GOVT/{random.choice(GOVT_SCHEMES)}/DBT"
        elif txn_type == "INTEREST":
            is_debit = False
            amount = round(random.uniform(10, 500), 2)
            description = "INT/INTEREST CREDIT"

        transactions.append({
            "date": txn_date,
            "account": src,
            "debit": amount if is_debit else 0,
            "credit": amount if not is_debit else 0,
            "description": description,
            "reference": ref,
            "type": txn_type,
            "counterparty_account": counterparty["id"],
        })

    return transactions


def _generate_fraud_patterns(
    accounts: list, start_date: datetime, num_fraud_txns: int, pattern: str = "MIXED"
) -> list:
    """Generate fraud transaction patterns — mule chains, structuring, velocity spikes."""
    transactions = []

    # Mark some accounts as mule
    num_mules = max(1, len(accounts) // 3)
    # Ensure we don't mark ALL accounts as mules if there are very few
    if num_mules >= len(accounts):
        num_mules = max(1, len(accounts) - 1)

    mule_indices = random.sample(range(len(accounts)), num_mules)
    for idx in mule_indices:
        accounts[idx]["is_mule"] = True
    mule_accounts = [accounts[i] for i in mule_indices]
    
    potential_victims = [a for a in accounts if not a.get("is_mule", False)]
    if not potential_victims:
        # Fallback: if somehow everyone is a mule, pick someone to be a victim anyway
        victim = accounts[0]
        victim["is_mule"] = False
    else:
        victim = random.choice(potential_victims)

    txns_per_pattern = num_fraud_txns // 3

    patterns_to_run = []
    if pattern == "MIXED":
        patterns_to_run = ["MULE_CHAIN", "STRUCTURING", "VELOCITY"]
    elif pattern == "CIRCULAR":
        patterns_to_run = ["CIRCULAR"]
        txns_per_pattern = num_fraud_txns
    else:
        patterns_to_run = [pattern]
        txns_per_pattern = num_fraud_txns

    # --- Pattern 1: Mule chain (victim -> mule1 -> mule2 -> mule3 -> cash out) ---
    if "MULE_CHAIN" in patterns_to_run:
        chain_date = start_date + timedelta(days=random.randint(10, 50))
        chain_amount = round(random.uniform(50000, 300000), 2)
        remaining = chain_amount

        for i, mule in enumerate(mule_accounts):
            hop_amount = round(remaining * random.uniform(0.6, 0.9), 2) if i < len(mule_accounts) - 1 else remaining
            ref = _random_utr()

            # Incoming to mule
            desc_in = f"UPI/{ref}/{victim['holder'] if i == 0 else mule_accounts[i-1]['holder']}/{victim['vpa'] if i == 0 else mule_accounts[i-1]['vpa']}"
            transactions.append({
                "date": chain_date + timedelta(minutes=random.randint(2, 30) * (i + 1)),
                "account": mule,
                "debit": 0,
                "credit": hop_amount,
                "description": desc_in,
                "reference": ref,
                "type": "UPI",
                "counterparty_account": victim["id"] if i == 0 else mule_accounts[i-1]["id"],
            })

            # Outgoing from mule (cash withdrawal or next hop)
            if i == len(mule_accounts) - 1:
                desc_out = f"ATM/CASH WDL/RAPID WITHDRAWAL/{mule['ifsc'][:8]}"
            else:
                desc_out = f"IMPS/{_random_utr()}/{mule_accounts[i+1]['holder']}"

            transactions.append({
                "date": chain_date + timedelta(minutes=random.randint(2, 30) * (i + 1) + random.randint(3, 15)),
                "account": mule,
                "debit": hop_amount,
                "credit": 0,
                "description": desc_out,
                "reference": _random_utr(),
                "type": "ATM" if i == len(mule_accounts) - 1 else "IMPS",
                "counterparty_account": "" if i == len(mule_accounts) - 1 else mule_accounts[i+1]["id"],
            })
            remaining = hop_amount

    # --- Pattern 2: Structuring (amounts just below ₹50,000) ---
    if "STRUCTURING" in patterns_to_run:
        struct_date = start_date + timedelta(days=random.randint(20, 60))
        struct_mule = random.choice(mule_accounts)
        for j in range(max(6, min(txns_per_pattern, 15))):
            amount = round(random.uniform(45000, 49999), 2)
            ref = _random_utr()
            transactions.append({
                "date": struct_date + timedelta(hours=j * random.randint(1, 4)),
                "account": struct_mule,
                "debit": 0,
                "credit": amount,
                "description": f"NEFT/N{ref[:9]}/STRUCTURED DEPOSIT/{random.choice(INDIAN_NAMES)}",
                "reference": ref,
                "type": "NEFT",
                "counterparty_account": _random_account_number(), # Stay as random number to simulate external source
            })
            # Immediate withdrawal
            transactions.append({
                "date": struct_date + timedelta(hours=j * random.randint(1, 4), minutes=random.randint(10, 45)),
                "account": struct_mule,
                "debit": amount - round(random.uniform(100, 500), 2),
                "credit": 0,
                "description": f"ATM/CASH WDL/{random.choice(['SBI ATM', 'HDFC ATM'])}/{struct_mule['ifsc'][:8]}",
                "reference": _random_utr(),
                "type": "ATM",
                "counterparty_account": "",
            })

    # --- Pattern 3: Velocity spike (many small UPI txns in short period) ---
    if "VELOCITY" in patterns_to_run:
        spike_date = start_date + timedelta(days=random.randint(30, 70))
        spike_mule = random.choice(mule_accounts)
        for k in range(max(16, min(txns_per_pattern, 40))):
            amount = round(random.uniform(500, 9999), 2)
            ref = _random_utr()
            target = random.choice(accounts)
            transactions.append({
                "date": spike_date + timedelta(minutes=k * random.randint(1, 10)),
                "account": spike_mule,
                "debit": amount,
                "credit": 0,
                "description": f"UPI/{ref}/{target['holder']}/{target['vpa']}",
                "reference": ref,
                "type": "UPI",
                "counterparty_account": target["id"],
            })
            
    # --- Pattern 4: Circular Trading ---
    if "CIRCULAR" in patterns_to_run and len(mule_accounts) >= 3:
        circ_date = start_date + timedelta(days=random.randint(10, 40))
        circ_amount = round(random.uniform(100000, 500000), 2)
        # Send from A -> B -> C -> A
        loop_accounts = mule_accounts[:3]
        for idx in range(len(loop_accounts)):
            snd = loop_accounts[idx]
            rcv = loop_accounts[(idx + 1) % len(loop_accounts)]
            ref = _random_utr()
            
            transactions.append({
                "date": circ_date + timedelta(hours=idx * 2),
                "account": rcv,
                "debit": 0,
                "credit": circ_amount,
                "description": f"RTGS/{ref}/{snd['holder']}/{snd['ifsc']}",
                "reference": ref,
                "type": "RTGS",
                "counterparty_account": snd["id"],
            })
            transactions.append({
                "date": circ_date + timedelta(hours=idx * 2),
                "account": snd,
                "debit": circ_amount,
                "credit": 0,
                "description": f"RTGS/{ref}/{rcv['holder']}/{rcv['ifsc']}",
                "reference": ref,
                "type": "RTGS",
                "counterparty_account": rcv["id"],
            })

    return transactions


def generate_dataset(
    bank_format: str = "SBI",
    num_accounts: int = 8,
    num_transactions: int = 200,
    fraud_ratio: float = 0.2,
    pattern: str = "MIXED",
) -> dict:
    """
    Generate a complete synthetic dataset.

    Returns a dict with:
      - accounts: list of account dicts
      - transactions: list of normalized transaction dicts
      - csv_content: CSV string in the specified bank format
    """
    accounts = generate_accounts(num_accounts)
    start_date = datetime(2025, 1, 1)

    legit_count = int(num_transactions * (1 - fraud_ratio))
    fraud_count = num_transactions - legit_count

    legit_txns = _generate_legitimate_transactions(accounts, start_date, legit_count)
    fraud_txns = _generate_fraud_patterns(accounts, start_date, fraud_count, pattern)

    all_txns = legit_txns + fraud_txns
    all_txns.sort(key=lambda t: t["date"])

    # Build per-account CSV and normalized output
    # Flatten all transactions into a single statement (for demo)
    running_balance = round(random.uniform(50000, 200000), 2)
    normalized = []

    for i, txn in enumerate(all_txns):
        running_balance = round(running_balance - txn["debit"] + txn["credit"], 2)
        if running_balance < 0:
            running_balance = round(random.uniform(10000, 50000), 2)

        normalized.append({
            "id": f"TXN_{i+1:05d}",
            "date": txn["date"].strftime("%Y-%m-%d"),
            "value_date": txn["date"].strftime("%Y-%m-%d"),
            "description": txn["description"],
            "reference": txn["reference"],
            "debit": txn["debit"],
            "credit": txn["credit"],
            "balance": running_balance,
            "type": txn["type"],
            "account_id": txn["account"]["id"],
            "account_holder": txn["account"]["holder"],
            "account_number": txn["account"]["number"],
            "is_mule_account": txn["account"]["is_mule"],
            "counterparty_account": txn["counterparty_account"],
        })

    # Generate CSV in requested bank format
    csv_content = _to_bank_csv(normalized, bank_format, all_txns)

    return {
        "accounts": accounts,
        "transactions": normalized,
        "csv_content": csv_content,
        "bank_format": bank_format,
    }


def _to_bank_csv(normalized: list, bank_format: str, raw_txns: list) -> str:
    """Convert normalized transactions to bank-specific CSV format."""
    output = io.StringIO()

    if bank_format == "SBI":
        writer = csv.writer(output)
        writer.writerow(["Txn Date", "Value Date", "Description", "Ref No./Cheque No.", "Debit", "Credit", "Balance"])
        for txn, raw in zip(normalized, raw_txns):
            writer.writerow([
                _format_date_sbi(raw["date"]),
                _format_date_sbi(raw["date"]),
                txn["description"],
                txn["reference"],
                f"{txn['debit']:,.2f}" if txn["debit"] > 0 else "",
                f"{txn['credit']:,.2f}" if txn["credit"] > 0 else "",
                f"{txn['balance']:,.2f}",
            ])
    elif bank_format == "HDFC":
        writer = csv.writer(output)
        writer.writerow(["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"])
        for txn, raw in zip(normalized, raw_txns):
            writer.writerow([
                _format_date_hdfc(raw["date"]),
                txn["description"],
                txn["reference"],
                _format_date_hdfc(raw["date"]),
                f"{txn['debit']:,.2f}" if txn["debit"] > 0 else "",
                f"{txn['credit']:,.2f}" if txn["credit"] > 0 else "",
                f"{txn['balance']:,.2f}",
            ])

    return output.getvalue()
