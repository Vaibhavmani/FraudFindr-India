"""
Section 1 — Feature Engineering
5 standalone feature extractors for the BankTrace fraud detection framework.

Each function:
- Accepts a list of transaction dicts (unified ledger format)
- Handles counterparty_id=None gracefully (no crash, logs count)
- Returns a typed dict with all computed signals

Unified ledger fields used:
    account_number, date, datetime, direction (CR/DR), amount, running_balance,
    narration, channel, counterparty_id, counterparty_vpa, counterparty_mobile,
    entity_id, case_id, transaction_id
"""
import re
import math
import logging
from datetime import datetime, timedelta
from collections import defaultdict, Counter
from typing import Optional, List, Dict, Any

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)

# ── Channel taxonomy ────────────────────────────────────────────────────────────
CHANNEL_TAXONOMY = frozenset([
    "UPI", "NEFT", "RTGS", "IMPS", "ATM", "CASH", "CHEQUE", "ECS_ACH",
    "INTEREST", "CHARGES",
])

# Salary / NACH narration keywords
SALARY_KEYWORDS = re.compile(
    r'\b(SALARY|SAL|SAL-|SALARY CREDIT|PAYROLL|WAGES|PAY|COMPENSATION|'
    r'EMOLUMENT|NACH|ECS|STANDING INSTRUCTION|SI)\b',
    re.IGNORECASE
)
LOAN_CLOSURE_RE = re.compile(
    r'LOAN\s*CLOS|FORECLOSE|FINAL\s*EMI|LAST\s*EMI|SETTLED',
    re.IGNORECASE
)

# ── Helper: parse datetime safely ───────────────────────────────────────────────
def _parse_dt(val) -> Optional[datetime]:
    if isinstance(val, datetime):
        return val
    if isinstance(val, str):
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(val[:len(fmt)], fmt)
            except (ValueError, TypeError):
                continue
    return None


def _credits(txns: List[Dict]) -> List[Dict]:
    return [t for t in txns if str(t.get("direction", "")).upper() == "CR"]


def _debits(txns: List[Dict]) -> List[Dict]:
    return [t for t in txns if str(t.get("direction", "")).upper() == "DR"]


# ─────────────────────────────────────────────────────────────────────────────
# 1.1  Credit Periodicity Score — NACH / Salary via 3-signal composite
# ─────────────────────────────────────────────────────────────────────────────
def compute_credit_periodicity_score(txns: List[Dict]) -> Dict[str, Any]:
    """
    Detects NACH/salary via 3-signal composite:
      - Amount CV (coefficient of variation)
      - Date jitter (std-dev of day-of-month)
      - Narration keyword match

    Returns:
        periodicity_score  float  0–1
        salary_day         int    most common credit day-of-month (or None)
        salary_amount_median  float
        salary_cv          float
        is_salary          bool   (score ≥ 0.75 = CONFIRMED_SALARY)
        salary_label       str    (CONFIRMED_SALARY | LIKELY_SALARY | UNLIKELY_SALARY)
    """
    credits = _credits(txns)
    if len(credits) < 3:
        return {
            "periodicity_score": 0.0, "salary_day": None,
            "salary_amount_median": 0.0, "salary_cv": 1.0,
            "is_salary": False, "salary_label": "UNLIKELY_SALARY"
        }

    amounts = [t["amount"] for t in credits if t.get("amount", 0) > 0]
    if not amounts:
        return {
            "periodicity_score": 0.0, "salary_day": None,
            "salary_amount_median": 0.0, "salary_cv": 1.0,
            "is_salary": False, "salary_label": "UNLIKELY_SALARY"
        }

    med = float(np.median(amounts))
    std = float(np.std(amounts))
    cv = std / max(med, 1.0)

    # Signal 1: Amount CV (lower = more periodic)
    cv_score = max(0.0, 1.0 - cv * 2.0)  # CV=0 → 1.0, CV=0.5 → 0.0

    # Signal 2: Day-of-month jitter
    days = []
    for t in credits:
        dt = _parse_dt(t.get("datetime") or t.get("date"))
        if dt:
            days.append(dt.day)

    if len(days) >= 3:
        salary_day = int(Counter(days).most_common(1)[0][0])
        day_std = float(np.std(days))
        day_score = max(0.0, 1.0 - day_std / 10.0)  # std=0 → 1.0, std≥10 → 0
    else:
        salary_day = None
        day_score = 0.0

    # Signal 3: Narration keywords
    keyword_hits = sum(
        1 for t in credits
        if SALARY_KEYWORDS.search(str(t.get("narration", "")))
    )
    kw_score = min(1.0, keyword_hits / max(len(credits), 1) * 2.0)

    score = round(cv_score * 0.45 + day_score * 0.35 + kw_score * 0.20, 4)

    label = (
        "CONFIRMED_SALARY" if score >= 0.75
        else "LIKELY_SALARY" if score >= 0.50
        else "UNLIKELY_SALARY"
    )

    return {
        "periodicity_score": score,
        "salary_day": salary_day,
        "salary_amount_median": med,
        "salary_cv": round(cv, 4),
        "is_salary": score >= 0.75,
        "salary_label": label,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 1.2  HHI Adjusted — Herfindahl-Hirschman Index with unknown-counterparty bounds
# ─────────────────────────────────────────────────────────────────────────────
def compute_hhi_adjusted(txns: List[Dict]) -> Dict[str, Any]:
    """
    Amount-based HHI with explicit lower/upper bounds when counterparties are
    unknown (counterparty_id=None — common in SBI bare UPI narrations).

    Returns:
        hhi_lower          float  (pessimistic: unknowns are max-dispersed)
        hhi_upper          float  (worst-case: unknowns are one counterparty)
        hhi_mid            float  (midpoint estimate)
        unknown_fraction   float  (fraction of total amount with no counterparty)
        top_counterparty_share  float|None
    """
    total = sum(t.get("amount", 0) for t in txns if t.get("amount", 0) > 0)
    if total <= 0:
        return {
            "hhi_lower": 0.0, "hhi_upper": 0.0, "hhi_mid": 0.0,
            "unknown_fraction": 1.0, "top_counterparty_share": None
        }

    known: Dict[str, float] = defaultdict(float)
    unknown_amount = 0.0

    none_count = 0
    for t in txns:
        amt = t.get("amount", 0)
        if amt <= 0:
            continue
        cid = t.get("counterparty_id") or t.get("counterparty_vpa") or t.get("entity_id")
        if cid:
            known[str(cid)] += amt
        else:
            unknown_amount += amt
            none_count += 1

    if none_count > 0:
        logger.debug("HHI: %d transactions have no counterparty_id (%.1f%%)",
                     none_count, 100 * unknown_amount / total)

    # Shares for known counterparties
    known_hhi = sum((v / total) ** 2 for v in known.values())
    unknown_fraction = unknown_amount / total

    # Lower bound: unknowns are perfectly dispersed (0 contribution)
    hhi_lower = known_hhi

    # Upper bound: all unknown amount belongs to single new counterparty
    hhi_upper = known_hhi + (unknown_fraction) ** 2

    hhi_mid = (hhi_lower + hhi_upper) / 2.0

    top_share = max(known.values()) / total if known else None

    return {
        "hhi_lower": round(hhi_lower, 6),
        "hhi_upper": round(hhi_upper, 6),
        "hhi_mid": round(hhi_mid, 6),
        "unknown_fraction": round(unknown_fraction, 4),
        "top_counterparty_share": round(top_share, 4) if top_share else None,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 1.3  Inflow-Outflow Lag — minutes from large credit to first debit
# ─────────────────────────────────────────────────────────────────────────────
_LAG_ENUM_MAP = [
    (0, 15,    "AUTOMATED_RELAY"),
    (15, 60,   "RAPID_FORWARD"),
    (60, 480,  "SAME_DAY_FORWARD"),
    (480, 1440,"OVERNIGHT_FORWARD"),
]

def compute_inflow_outflow_lag(
    txns: List[Dict],
    min_credit_amount: float = 10_000
) -> Dict[str, Any]:
    """
    For each credit ≥ min_credit_amount, measures minutes to first subsequent debit.

    Returns:
        lag_signal         str  (AUTOMATED_RELAY / RAPID_FORWARD / SAME_DAY_FORWARD /
                                OVERNIGHT_FORWARD / NORMAL_BUSINESS)
        median_lag_min     float
        rapid_15min_rate   float  (fraction of large credits forwarded within 15 min)
        rapid_60min_rate   float  (fraction forwarded within 60 min)
        mule_lag_flag      bool  (>50% of large credits forwarded within 60 min)
        n_large_credits    int
    """
    all_txns_sorted = sorted(
        txns,
        key=lambda t: _parse_dt(t.get("datetime") or t.get("date")) or datetime.min
    )

    large_credits = [
        t for t in all_txns_sorted
        if str(t.get("direction", "")).upper() == "CR"
        and t.get("amount", 0) >= min_credit_amount
        and _parse_dt(t.get("datetime") or t.get("date")) is not None
    ]

    debits_sorted = [
        t for t in all_txns_sorted
        if str(t.get("direction", "")).upper() == "DR"
        and _parse_dt(t.get("datetime") or t.get("date")) is not None
    ]

    if not large_credits or not debits_sorted:
        return {
            "lag_signal": "NORMAL_BUSINESS", "median_lag_min": None,
            "rapid_15min_rate": 0.0, "rapid_60min_rate": 0.0,
            "mule_lag_flag": False, "n_large_credits": len(large_credits),
        }

    lags_min: List[float] = []
    for cr in large_credits:
        cr_dt = _parse_dt(cr.get("datetime") or cr.get("date"))
        subsequent = [
            _parse_dt(d.get("datetime") or d.get("date"))
            for d in debits_sorted
            if (_parse_dt(d.get("datetime") or d.get("date")) or datetime.min) > cr_dt
        ]
        if subsequent:
            first_dr_dt = min(subsequent)
            lag = (first_dr_dt - cr_dt).total_seconds() / 60.0
            lags_min.append(lag)

    if not lags_min:
        return {
            "lag_signal": "NORMAL_BUSINESS", "median_lag_min": None,
            "rapid_15min_rate": 0.0, "rapid_60min_rate": 0.0,
            "mule_lag_flag": False, "n_large_credits": len(large_credits),
        }

    med_lag = float(np.median(lags_min))
    rapid_15 = sum(1 for l in lags_min if l <= 15) / len(lags_min)
    rapid_60 = sum(1 for l in lags_min if l <= 60) / len(lags_min)
    mule_flag = rapid_60 > 0.50

    # Classify median lag
    signal = "NORMAL_BUSINESS"
    for lo, hi, label in _LAG_ENUM_MAP:
        if lo <= med_lag < hi:
            signal = label
            break

    return {
        "lag_signal": signal,
        "median_lag_min": round(med_lag, 1),
        "rapid_15min_rate": round(rapid_15, 4),
        "rapid_60min_rate": round(rapid_60, 4),
        "mule_lag_flag": mule_flag,
        "n_large_credits": len(large_credits),
    }


# ─────────────────────────────────────────────────────────────────────────────
# 1.4  Balance Velocity Ratio
# ─────────────────────────────────────────────────────────────────────────────
_BVR_THRESHOLDS = [
    (0, 2,    "SAVINGS_PATTERN"),
    (2, 10,   "BUSINESS_NORMAL"),
    (10, 50,  "HIGH_TURNOVER_REVIEW"),
    (50, 200, "PASS_THROUGH_SUSPICIOUS"),
    (200, float("inf"), "MULE_PATTERN"),
]

def compute_balance_velocity_ratio(txns: List[Dict]) -> Dict[str, Any]:
    """
    BVR = throughput / avg_daily_balance
    throughput = (sum_debits + sum_credits) / 2
    Denominator clamped to ₹1,000 minimum.

    Returns:
        bvr               float
        bvr_signal        str
        avg_post_credit_min  float (avg min balance in 24h after large credit)
        avg_daily_balance float
    """
    total_cr = sum(t.get("amount", 0) for t in txns if str(t.get("direction","")).upper() == "CR")
    total_dr = sum(t.get("amount", 0) for t in txns if str(t.get("direction","")).upper() == "DR")
    throughput = (total_cr + total_dr) / 2.0

    # Running balance — average if provided
    balances = [
        t.get("running_balance") for t in txns
        if t.get("running_balance") is not None
    ]
    if balances:
        avg_bal = float(np.mean([float(b) for b in balances]))
    else:
        avg_bal = max(abs(total_cr - total_dr) / 2.0, 1000.0)

    avg_bal = max(avg_bal, 1000.0)
    bvr = throughput / avg_bal

    signal = "SAVINGS_PATTERN"
    for lo, hi, label in _BVR_THRESHOLDS:
        if lo <= bvr < hi:
            signal = label
            break

    # Post-credit minimum balance (proxy for drain speed)
    cr_txns = [
        t for t in txns
        if str(t.get("direction","")).upper() == "CR"
        and t.get("amount", 0) >= 10_000
        and t.get("running_balance") is not None
    ]
    post_mins: List[float] = []
    for ct in cr_txns:
        cr_dt = _parse_dt(ct.get("datetime") or ct.get("date"))
        if not cr_dt:
            continue
        window_24h_end = cr_dt + timedelta(hours=24)
        window_bals = [
            float(t["running_balance"])
            for t in txns
            if t.get("running_balance") is not None
            and cr_dt <= (_parse_dt(t.get("datetime") or t.get("date")) or cr_dt) <= window_24h_end
        ]
        if window_bals:
            post_mins.append(min(window_bals))

    avg_post_credit_min = float(np.mean(post_mins)) if post_mins else None

    return {
        "bvr": round(bvr, 4),
        "bvr_signal": signal,
        "avg_daily_balance": round(avg_bal, 2),
        "avg_post_credit_min": round(avg_post_credit_min, 2) if avg_post_credit_min is not None else None,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 1.5  Channel Entropy
# ─────────────────────────────────────────────────────────────────────────────
def compute_channel_entropy(txns: List[Dict]) -> Dict[str, Any]:
    """
    Shannon entropy (bits) on channel distribution per day, then aggregate:
    - within_day_entropy_mean
    - cross_day_variance
    Signal: entropy > 2.0 bits AND cross-day variance > 0.05 = OBFUSCATION_LIKELY

    Returns:
        within_day_entropy_mean  float
        cross_day_variance       float
        channel_entropy_signal   str  (NORMAL | OBFUSCATION_LIKELY)
        channel_distribution     dict  {channel: count}
    """
    def _shannon(counts: List[int]) -> float:
        total = sum(counts)
        if total == 0:
            return 0.0
        return -sum((c / total) * math.log2(c / total) for c in counts if c > 0)

    # Normalise channel values
    def _norm_channel(ch: str) -> str:
        ch = str(ch).upper().strip()
        if "UPI" in ch:
            return "UPI"
        if "NEFT" in ch:
            return "NEFT"
        if "RTGS" in ch:
            return "RTGS"
        if "IMPS" in ch:
            return "IMPS"
        if "ATM" in ch:
            return "ATM"
        if "CASH" in ch:
            return "CASH"
        if "CHEQUE" in ch or "CHQ" in ch:
            return "CHEQUE"
        if "ECS" in ch or "NACH" in ch or "ACH" in ch:
            return "ECS_ACH"
        if "INT" in ch:
            return "INTEREST"
        if "CHARGE" in ch or "FEE" in ch:
            return "CHARGES"
        return ch or "UNKNOWN"

    by_date: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    channel_dist: Dict[str, int] = defaultdict(int)

    for t in txns:
        ch = _norm_channel(t.get("channel", "UNKNOWN"))
        dt = _parse_dt(t.get("datetime") or t.get("date"))
        date_key = dt.strftime("%Y-%m-%d") if dt else "unknown"
        by_date[date_key][ch] += 1
        channel_dist[ch] += 1

    day_entropies: List[float] = []
    for date_key, ch_counts in by_date.items():
        ent = _shannon(list(ch_counts.values()))
        day_entropies.append(ent)

    within_day_mean = float(np.mean(day_entropies)) if day_entropies else 0.0
    cross_day_var = float(np.var(day_entropies)) if len(day_entropies) > 1 else 0.0

    obfuscation = within_day_mean > 2.0 and cross_day_var > 0.05
    signal = "OBFUSCATION_LIKELY" if obfuscation else "NORMAL"

    return {
        "within_day_entropy_mean": round(within_day_mean, 4),
        "cross_day_variance": round(cross_day_var, 6),
        "channel_entropy_signal": signal,
        "channel_distribution": dict(channel_dist),
    }
