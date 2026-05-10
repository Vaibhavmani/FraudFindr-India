"""
Forensic Analytics Service — BankTrace
Mathematical foundations for Benford's Law, Baselines, and PMLA Staging.
"""
import math
from collections import Counter
from typing import List, Dict, Any, Tuple
# Use a simple chi-square if scipy is not available, but let's assume it is.
# Actually, I'll implement a simple one to avoid dependency issues if scipy is missing.

def chi_squared_test(observed, expected):
    """Simple chi-squared test for Benford's Law."""
    chi_sq = 0
    for o, e in zip(observed, expected):
        if e > 0:
            chi_sq += (o - e) ** 2 / e
    return chi_sq

def calculate_benford_law(amounts: List[float]) -> Dict[str, Any]:
    """
    Performs Chi-Squared test for Benford's Law on the first digits of transaction amounts.
    Standard for forensic auditing of financial record authenticity.
    """
    if len(amounts) < 50:
        return {
            "status": "INSUFFICIENT_DATA",
            "message": "Benford's Law requires >50 samples for statistical significance.",
            "chi_sq": 0,
            "p_value": 1.0,
            "significant": False
        }

    # Extract first digits (1-9)
    first_digits = []
    for amt in amounts:
        try:
            val = abs(float(amt))
            if val <= 0: continue
            s = str(val).replace(".", "").lstrip("0")
            if s: first_digits.append(int(s[0]))
        except: continue

    if len(first_digits) < 50:
         return {"status": "INSUFFICIENT_DATA"}

    # Expected Benford Distribution
    expected_probs = [math.log10(1 + 1/d) for d in range(1, 10)]
    expected_counts = [p * len(first_digits) for p in expected_probs]

    # Observed Counts
    counts = Counter(first_digits)
    observed_counts = [counts.get(d, 0) for d in range(1, 10)]

    # Chi-Squared Test
    chi_sq = chi_squared_test(observed_counts, expected_counts)
    
    # Critical value for df=8 (9 digits - 1) at alpha=0.05 is 15.507
    is_suspicious = chi_sq > 15.507

    return {
        "status": "SUCCESS",
        "chi_sq": float(chi_sq),
        "significant": is_suspicious,
        "observed_dist": observed_counts,
        "expected_dist": [round(c, 2) for c in expected_counts]
    }

def calculate_tvb(transactions: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Establishes the Transaction Velocity Baseline (TVB).
    """
    if not transactions: return {}

    total_volume = sum(abs(float(t.get('amount', 0))) for t in transactions)
    total_count = len(transactions)
    
    # Get all valid dates to compute actual timespan
    import datetime
    dates = []
    for t in transactions:
        try:
            # Parse '2025-12-02' or similar
            d_str = t.get('date', '')[:10]
            dates.append(datetime.datetime.strptime(d_str, '%Y-%m-%d'))
        except:
            pass

    if len(dates) >= 2:
        timespan_days = (max(dates) - min(dates)).days
    else:
        timespan_days = 1

    days = max(1, timespan_days)
    
    # Turnover is typically defined by credits (inflow)
    total_credit_volume = sum(abs(float(t.get('credit', 0) or (t.get('amount', 0) if t.get('direction') == 'CR' else 0))) for t in transactions)
    
    avg_daily_volume = total_credit_volume / days
    avg_monthly_volume = avg_daily_volume * 30.44  # Average days in a month
    
    amounts = [abs(float(t.get('amount', 0))) for t in transactions if float(t.get('amount', 0)) > 0]
    mean_amt = sum(amounts) / len(amounts) if amounts else 0
    variance = sum((x - mean_amt)**2 for x in amounts) / len(amounts) if amounts else 0
    std_dev = math.sqrt(variance)

    # Volatility Index (Standard deviation of current activity vs rolling baseline)
    volatility = std_dev / mean_amt if mean_amt > 0 else 0

    return {
        "avg_monthly_turnover": avg_monthly_volume,
        "avg_transaction_quantum": mean_amt,
        "volatility_index": volatility,
        "standard_deviation": std_dev,
        "transaction_count": total_count,
        "days_mapped": days
    }

def calculate_counterparty_hhi(transactions: List[Dict[str, Any]], direction: str = "OUT") -> float:
    """
    Calculates the Herfindahl-Hirschman Index (HHI) for counterparty concentration.
    HHI = sum(s_i^2) where s_i is the % share of total flow.
    If direction="OUT", it measures 'Destination Hub' (where money goes).
    If direction="IN", it measures 'Collection Hub' (where money comes from).
    """
    if direction == "OUT":
        txns = [t for t in transactions if float(t.get('debit', 0) or (t.get('amount', 0) if t.get('direction') == 'DR' else 0)) > 0]
        total_flow = sum(float(t.get('debit', 0) or (t.get('amount', 0) if t.get('direction') == 'DR' else 0)) for t in txns)
    else:
        txns = [t for t in transactions if float(t.get('credit', 0) or (t.get('amount', 0) if t.get('direction') == 'CR' else 0)) > 0]
        total_flow = sum(float(t.get('credit', 0) or (t.get('amount', 0) if t.get('direction') == 'CR' else 0)) for t in txns)
    
    if not txns or total_flow <= 0: return 0.0
    
    counterparties = {}
    for t in txns:
        # Support both legacy and v3 normalized keys
        cp = t.get('counterparty_id') or t.get('counterparty') or t.get('upi_vpa') or t.get('account_number') or "UNKNOWN"
        amt = float(t.get('debit', 0) or t.get('credit', 0) or t.get('amount', 0))
        counterparties[cp] = counterparties.get(cp, 0) + amt
    
    hhi = sum((val / total_flow)**2 for val in counterparties.values())
    return hhi

def calculate_channel_entropy(transactions: List[Dict[str, Any]]) -> float:
    """
    Calculates Shannon Entropy for transaction channel variety.
    Low entropy indicates obfuscation via channel mixing.
    """
    if not transactions: return 0.0
    channels = [t.get('channel', 'UNKNOWN') for t in transactions]
    counts = Counter(channels)
    total = len(channels)
    
    entropy = -sum((count/total) * math.log2(count/total) for count in counts.values())
    return entropy

def calculate_taint_percentage(transactions: List[Dict[str, Any]], illicit_flags: List[Dict[str, Any]]) -> float:
    """
    Calculates the 'Taint Percentage' of an account for Section 5 PMLA attachment.
    Ratio of illicit credits to total turnover.
    """
    # Support legacy credit fields and v3 direction='CR' fields
    total_credits = 0.0
    for t in transactions:
        if t.get('credit') and float(t.get('credit')) > 0:
            total_credits += float(t.get('credit'))
        elif t.get('direction') == 'CR' and t.get('amount'):
            total_credits += float(t.get('amount'))
            
    if total_credits <= 0: return 0.0
    
    flagged_txn_ids = set()
    illicit_total = 0.0
    
    for flag in illicit_flags:
        # If flag has an aggregate amount (e.g. from a rule that sums multiple txns)
        # and NO specific txn list, use that amount.
        if flag.get('amount') and not flag.get('affected_txns'):
            illicit_total += float(flag['amount'])
        # Otherwise, collect individual transaction IDs to sum them once
        elif flag.get('affected_txns'):
            for txn_id in flag['affected_txns']:
                flagged_txn_ids.add(txn_id)
    
    # Sum unique flagged transaction amounts (only count credits toward taint)
    if flagged_txn_ids:
        # Create a lookup
        txn_map = {str(t.get('id')): t for t in transactions}
        for tid in flagged_txn_ids:
            t = txn_map.get(str(tid))
            if t:
                amt = 0.0
                if t.get('credit') and float(t.get('credit')) > 0:
                    amt = float(t.get('credit'))
                elif t.get('direction') == 'CR' and t.get('amount'):
                    amt = float(t.get('amount'))
                
                # Note: We only count the CREDIT part as 'taint' (money entering the system)
                if amt > 0:
                    illicit_total += amt

    return min(100.0, (illicit_total / total_credits) * 100.0)
