"""
Section 5 — 10 Heuristic Rules (R01–R10)
Every function returns list[dict]. Every flag includes:
  rule_id, severity, pmla_section, bns_section (where applicable),
  evidence, description (layman explanation), affected_txns (sample)
"""
import re
import logging
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

import numpy as np

logger = logging.getLogger(__name__)

# ── Shared helpers ────────────────────────────────────────────────────────────
def _parse_dt(val) -> Optional[datetime]:
    if isinstance(val, datetime): return val
    if isinstance(val, str):
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try: return datetime.strptime(val[:len(fmt)], fmt)
            except (ValueError, TypeError): pass
    return None

def _credits(txns): return [t for t in txns if str(t.get("direction","")).upper() == "CR"]
def _debits(txns):  return [t for t in txns if str(t.get("direction","")).upper() == "DR"]

PAYMENT_AGGREGATOR_BLOCKLIST = frozenset([
    "@paytm", "@razorpay", "@cashfree", "@stripe", "@paypal",
    "@amazonpay", "@juspay", "@bharatpe", "@phonepe", "@gpay",
    "NPCI", "RBIINBB",
])
def _is_aggregator(s: str) -> bool:
    s = str(s).lower()
    return any(a.lower() in s for a in PAYMENT_AGGREGATOR_BLOCKLIST)

# ── UTR patterns ──────────────────────────────────────────────────────────────
_UTR_NEFT_RE  = re.compile(r'\b([A-Z]{4}[A-Z0-9]{12})\b')       # 4 alpha + 12 alphanum
_UTR_RTGS_RE  = re.compile(r'\b([A-Z]{4}[A-Z0-9]{18})\b')       # 4 alpha + 18 alphanum
_UTR_IMPS_RE  = re.compile(r'\b(\d{12})\b')                      # 12 digits

LOAN_CLOSURE_RE = re.compile(
    r'LOAN\s*CLOS|FORECLOSE|FINAL\s*EMI|LAST\s*EMI|SETTLED', re.IGNORECASE
)
NACH_RE = re.compile(
    r'\b(NACH|ECS|SI\s*DEBIT|STANDING\s*INSTRUCTION|EMI|MANDATE|AUTO\s*PAY)\b',
    re.IGNORECASE
)


# =============================================================================
# R01 — UTR Chain Verification
# =============================================================================
def R01_utr_chain_verification(all_case_txns: List[Dict]) -> List[Dict]:
    """
    Extract UTRs from narrations. Flag UTRs appearing in ≥2 different accounts.
    CRITICAL if ≥3 accounts share a UTR.
    Skips transactions with no counterparty silently (logs count).
    PMLA §3, §4.
    Evidence: 'A UTR (Unique Transaction Reference) is a government-issued ID.
    It uniquely identifies a single transfer. If the same UTR appears in two or more
    bank accounts, it means the accounts are directly linked in the same illegal fund flow.'
    """
    if not all_case_txns:
        return []

    utr_to_accounts: Dict[str, set] = defaultdict(set)
    no_cp = 0

    for t in all_case_txns:
        narr = str(t.get("narration", ""))
        account = str(t.get("account_number") or t.get("entity_id") or "UNKNOWN")
        cid = t.get("counterparty_id") or t.get("counterparty_vpa")
        if not cid:
            no_cp += 1

        for utr in (_UTR_NEFT_RE.findall(narr) + _UTR_RTGS_RE.findall(narr) + _UTR_IMPS_RE.findall(narr)):
            utr_to_accounts[utr].add(account)

    if no_cp > 0:
        logger.debug("R01: %d transactions have no counterparty_id (skipped silently)", no_cp)

    flags = []
    for utr, accounts in utr_to_accounts.items():
        n = len(accounts)
        if n < 2:
            continue
        severity = "CRITICAL" if n >= 3 else "HIGH"
        flags.append({
            "rule_id": "R01_UTR_CHAIN",
            "severity": severity,
            "pmla_section": "PMLA 2002 §3 — Concealment, §4 — Possession of proceeds",
            "bns_section": "BNS §111 — Abetment / §120B — Criminal conspiracy",
            "utr": utr,
            "linked_accounts": list(accounts),
            "n_linked_accounts": n,
            "evidence": "UTR is a government-issued unique identifier for this transfer. "
                        f"It was found in {n} separate accounts, indicating direct fund linkage.",
            "description": (
                "A UTR (Unique Transfer Receipt) is like a government-issued serial number "
                "for a bank transfer. Think of it as a fingerprint for a single money movement. "
                f"Investigators found the same UTR appearing in {n} different bank accounts "
                "— this is impossible unless these accounts were directly involved in the same "
                "illegal fund flow. This is one of the strongest forensic links available."
            ),
        })

    return flags


# =============================================================================
# R02 — Structuring Sub-Threshold (3 patterns)
# =============================================================================
def R02_structuring_sub_threshold(
    txns: List[Dict],
    legitimacy: Optional[Dict] = None,
    window_days: int = 7,
    min_count: int = 3,
    all_case_txns: Optional[List[Dict]] = None,
) -> List[Dict]:
    """
    Pattern A: ≥3 txns in ₹46k–₹50k band within one week
    Pattern B: ≥3 sub-₹50k txns collectively ≥₹50k within 48 hours
    Pattern C: cross-account smurfing (all_case_txns required)
    Uses dynamic threshold from legitimacy score.
    PMLA §3, PMLA Rules 2005 Rule 3(1)(D).
    """
    struct_lower = 46_000
    struct_upper = 49_999
    if legitimacy:
        struct_lower = legitimacy.get("structuring_lower", struct_lower)
        struct_upper = legitimacy.get("structuring_upper", struct_upper)

    flags = []

    # Pattern A: threshold band within window_days
    debits = _debits(txns)
    debits_sorted = sorted(debits, key=lambda t: _parse_dt(t.get("datetime") or t.get("date")) or datetime.min)

    band_txns = [t for t in debits_sorted if struct_lower <= t.get("amount", 0) <= struct_upper]
    if len(band_txns) >= min_count:
        # Check within window_days
        for i in range(len(band_txns)):
            start_dt = _parse_dt(band_txns[i].get("datetime") or band_txns[i].get("date"))
            if not start_dt:
                continue
            window_end = start_dt + timedelta(days=window_days)
            window = [t for t in band_txns if
                      start_dt <= (_parse_dt(t.get("datetime") or t.get("date")) or start_dt) <= window_end]
            if len(window) >= min_count:
                flags.append({
                    "rule_id": "R02_STRUCTURING",
                    "pattern": "A — THRESHOLD_BAND_WEEK",
                    "severity": "HIGH",
                    "pmla_section": "PMLA 2002 §3 — Concealment · PMLA Rules 2005 Rule 3(1)(D)",
                    "bns_section": "BNS §318(4) — Cheating",
                    "structuring_lower": struct_lower,
                    "structuring_upper": struct_upper,
                    "n_transactions": len(window),
                    "total_amount": sum(t.get("amount", 0) for t in window),
                    "amount": sum(t.get("amount", 0) for t in window),
                    "evidence": f"{len(window)} debits between ₹{struct_lower:,} and ₹{struct_upper:,} within {window_days} days.",
                    "description": (
                        "The account shows 'Structuring' — a classic money laundering trick where large "
                        f"amounts are broken into smaller pieces (here, ₹{struct_lower:,}–₹{struct_upper:,}) "
                        "to stay just below the bank's mandatory reporting threshold of ₹50,000. "
                        "This is like splitting a ₹2 lakh payment into 5 payments of ₹40,000 each "
                        "to avoid triggering a Cash Transaction Report (CTR)."
                    ),
                })
                break

    # Pattern B: sub-₹50k txns collectively ≥₹50k within 48 hours
    for i in range(len(debits_sorted)):
        start_dt = _parse_dt(debits_sorted[i].get("datetime") or debits_sorted[i].get("date"))
        if not start_dt:
            continue
        window_end = start_dt + timedelta(hours=48)
        window = [t for t in debits_sorted if
                  t.get("amount", 0) < 50_000
                  and start_dt <= (_parse_dt(t.get("datetime") or t.get("date")) or start_dt) <= window_end]
        if len(window) >= min_count:
            total = sum(t.get("amount", 0) for t in window)
            if total >= 50_000:
                flags.append({
                    "rule_id": "R02_STRUCTURING",
                    "pattern": "B — COLLECTIVE_THRESHOLD_48H",
                    "severity": "HIGH",
                    "pmla_section": "PMLA 2002 §3 — Concealment · PMLA Rules 2005 Rule 3(1)(D)",
                    "bns_section": "BNS §318(4) — Cheating / §120B",
                    "n_transactions": len(window),
                    "total_amount": total,
                    "amount": total,
                    "evidence": f"{len(window)} sub-₹50k transactions totalling ₹{total:,.0f} within 48 hours.",
                    "description": (
                        "Multiple small transactions, each under ₹50,000, collectively total over ₹50,000 "
                        "within just 48 hours. Even though each individual payment appears small, together "
                        "they indicate deliberate splitting to evade CTR reporting. "
                        "The law treats the sum, not individual transactions."
                    ),
                })
                break

    # Pattern C: Cross-account smurfing
    if all_case_txns:
        same_dest: Dict[str, List] = defaultdict(list)
        for t in all_case_txns:
            dest = t.get("counterparty_id") or t.get("entity_id")
            if dest and struct_lower <= t.get("amount", 0) <= (struct_upper + 5000):
                same_dest[dest].append(t)
        for dest, src_txns in same_dest.items():
            sources = {t.get("account_number") or t.get("entity_id") for t in src_txns}
            if len(sources) >= 3:
                flags.append({
                    "rule_id": "R02_STRUCTURING",
                    "pattern": "C — CROSS_ACCOUNT_SMURFING",
                    "severity": "CRITICAL",
                    "pmla_section": "PMLA 2002 §3 — Placement · §24 — Co-accused",
                    "bns_section": "BNS §120B — Criminal conspiracy",
                    "destination": dest,
                    "n_source_accounts": len(sources),
                    "total_amount": sum(t.get("amount", 0) for t in src_txns),
                    "amount": sum(t.get("amount", 0) for t in src_txns),
                    "evidence": f"{len(sources)} accounts all sending near-threshold amounts to the same destination.",
                    "description": (
                        f"A 'Smurf Network' was detected. {len(sources)} different accounts are all sending "
                        f"near-threshold amounts to the same destination ({dest}). This is coordinated "
                        "structuring, indicating a criminal conspiracy where multiple people are working "
                        "together to move money in a way that dodges detection."
                    ),
                })

    return flags


# =============================================================================
# R03 — 60-minute Passthrough (with graceful degradation)
# =============================================================================
def R03_sixty_minute_passthrough(
    txns: List[Dict],
    min_credit: float = 25_000,
    threshold: float = 0.85,
) -> List[Dict]:
    """
    Requires datetime column. Graceful degradation: if no time data, falls back
    to same-day passthrough proxy at 0.90 threshold with MEDIUM severity.
    PMLA §3, FIU-IND STR Guideline 2023 §4.2.
    """
    large_credits = [
        t for t in txns
        if str(t.get("direction","")).upper() == "CR" and t.get("amount", 0) >= min_credit
    ]
    debits = _debits(txns)

    if not large_credits:
        return []

    # Check if we have time-level data
    sample_dts = [_parse_dt(t.get("datetime") or t.get("date")) for t in txns[:10]]
    has_time = any(
        dt and (dt.hour != 0 or dt.minute != 0)
        for dt in sample_dts
    )

    if not has_time:
        # Graceful degradation: same-day proxy
        fallback_threshold = 0.90
        forwarded = 0
        credit_dates = {_parse_dt(t.get("date") or t.get("datetime")) for t in large_credits if _parse_dt(t.get("date") or t.get("datetime"))}
        debit_dates = {_parse_dt(t.get("date") or t.get("datetime")) for t in debits if _parse_dt(t.get("date") or t.get("datetime"))}
        forwarded = len(credit_dates & debit_dates)
        rate = forwarded / max(len(large_credits), 1)
        if rate >= fallback_threshold:
            return [{
                "rule_id": "R03_PASSTHROUGH",
                "severity": "MEDIUM",
                "pmla_section": "PMLA 2002 §3 — Layering",
                "bns_section": "BNS §111 — Abetment",
                "rate": round(rate, 4),
                "note": "Time data unavailable — same-day passthrough proxy used",
                "evidence": f"{forwarded}/{len(large_credits)} large credit days had same-day debits.",
                "description": (
                    "Exact timing data was not available, but the pattern suggests that on the majority of "
                    f"days when large money arrived (₹{min_credit:,}+), money also left the same day. "
                    "This is consistent with a 'money mule' account that passes funds through rapidly."
                ),
            }]
        return []

    # Full version: 60-min passthrough
    debits_sorted = sorted(debits, key=lambda t: _parse_dt(t.get("datetime") or t.get("date")) or datetime.min)
    forward_count = 0

    for cr in large_credits:
        cr_dt = _parse_dt(cr.get("datetime") or cr.get("date"))
        if not cr_dt:
            continue
        cutoff = cr_dt + timedelta(minutes=60)
        for dr in debits_sorted:
            dr_dt = _parse_dt(dr.get("datetime") or dr.get("date"))
            if dr_dt and cr_dt < dr_dt <= cutoff:
                forward_count += 1
                break

    rate = forward_count / len(large_credits)
    if rate >= threshold:
        return [{
            "rule_id": "R03_PASSTHROUGH",
            "severity": "HIGH",
            "pmla_section": "PMLA 2002 §3 — Layering",
            "bns_section": "BNS §317 — Dishonest assistance",
            "rate": round(rate, 4),
            "n_large_credits": len(large_credits),
            "forwarded_60min": forward_count,
            "evidence": f"{forward_count}/{len(large_credits)} large credits ({rate:.1%}) forwarded within 60 minutes.",
            "description": (
                f"Over {rate:.0%} of large incoming transactions (₹{min_credit:,}+) were immediately "
                "forwarded out — within just 60 minutes. This is a core 'Money Mule' signature. "
                "Legitimate salary accounts take days or weeks to spend money. "
                "This account acts like a relay station: money arrives and immediately leaves, "
                "suggesting the account holder is knowingly or unknowingly participating in fund layering."
            ),
        }]
    return []


# =============================================================================
# R04 — Balance Drain
# =============================================================================
def R04_balance_drain(
    txns: List[Dict],
    min_credit_trigger: float = 20_000,
    drain_floor_inr: float = 2_000,
    drain_window_days: int = 3,
) -> List[Dict]:
    """
    For each credit ≥₹10k, check if balance drops ≤₹2,000 within 3 days.
    CRITICAL if min_balance ≤₹500, else HIGH.
    PMLA §3, §8.
    """
    large_credits = [
        t for t in txns
        if str(t.get("direction","")).upper() == "CR"
        and t.get("amount", 0) >= min_credit_trigger
        and _parse_dt(t.get("datetime") or t.get("date")) is not None
    ]
    if not large_credits:
        return []

    balance_txns = [t for t in txns if t.get("running_balance") is not None]
    if not balance_txns:
        return []

    balance_txns_sorted = sorted(
        balance_txns,
        key=lambda t: _parse_dt(t.get("datetime") or t.get("date")) or datetime.min
    )

    flags = []
    for cr in large_credits:
        cr_dt = _parse_dt(cr.get("datetime") or cr.get("date"))
        window_end = cr_dt + timedelta(days=drain_window_days)
        window_balances = [
            float(t["running_balance"]) for t in balance_txns_sorted
            if cr_dt <= (_parse_dt(t.get("datetime") or t.get("date")) or cr_dt) <= window_end
        ]
        if not window_balances:
            continue
        min_bal = min(window_balances)
        if min_bal <= drain_floor_inr:
            severity = "CRITICAL" if min_bal <= 500 else "HIGH"
            flags.append({
                "rule_id": "R04_BALANCE_DRAIN",
                "severity": severity,
                "pmla_section": "PMLA 2002 §3 — Placement / §8 — Attachment powers",
                "bns_section": "BNS §111 — Abetment",
                "trigger_credit_amount": cr.get("amount", 0),
                "amount": cr.get("amount", 0),
                "min_balance_after": min_bal,
                "drain_window_days": drain_window_days,
                "evidence": f"Balance dropped to ₹{min_bal:,.2f} within {drain_window_days} days of receiving ₹{cr.get('amount',0):,.0f}.",
                "description": (
                    f"After receiving ₹{cr.get('amount',0):,.0f}, the account balance drained to just "
                    f"₹{min_bal:,.2f} within {drain_window_days} days. A legitimate person keeps some "
                    "money in their account. A mule account rapidly empties itself after each deposit — "
                    "consistent with someone who received stolen funds and immediately transferred them elsewhere."
                ),
            })
    return _dedup_flags(flags, key="rule_id")


# =============================================================================
# R05 — NACH Periodicity Break
# =============================================================================
def R05_nach_periodicity_break(
    txns: List[Dict],
    min_mandate_history: int = 3,
    max_gap_months: int = 2,
) -> List[Dict]:
    """
    For each confirmed mandate, detect if it vanished for ≥2 months.
    Excludes if narration has loan closure keywords.
    RBI Master Direction on Fraud 2016 §8.3.
    """
    from .legitimacy import detect_nach_mandates
    nach = detect_nach_mandates(txns)
    mandates = nach.get("confirmed_mandates", [])
    if not mandates:
        return []

    flags = []
    debits = _debits(txns)

    for mandate in mandates:
        bucket = mandate.get("amount_bucket", 0)
        if bucket <= 0:
            continue

        # Find all months with this mandate
        mandate_months = sorted(set(
            f"{_parse_dt(t.get('datetime') or t.get('date')).year}-{_parse_dt(t.get('datetime') or t.get('date')).month:02d}"
            for t in debits
            if abs(t.get("amount", 0) - bucket) <= 150
            and _parse_dt(t.get("datetime") or t.get("date")) is not None
        ))

        if len(mandate_months) < min_mandate_history:
            continue

        # Detect gaps
        for i in range(1, len(mandate_months)):
            prev_y, prev_m = map(int, mandate_months[i-1].split("-"))
            cur_y, cur_m = map(int, mandate_months[i].split("-"))
            gap_months = (cur_y * 12 + cur_m) - (prev_y * 12 + prev_m)
            if gap_months > max_gap_months:
                # Check for loan closure explanation
                window_narr = " ".join(
                    str(t.get("narration","")) for t in debits
                    if _parse_dt(t.get("datetime") or t.get("date")) is not None
                    and f"{_parse_dt(t.get('datetime') or t.get('date')).year}-{_parse_dt(t.get('datetime') or t.get('date')).month:02d}" == mandate_months[i-1]
                )
                if LOAN_CLOSURE_RE.search(window_narr):
                    continue  # Benign — loan closed
                flags.append({
                    "rule_id": "R05_NACH_BREAK",
                    "severity": "MEDIUM",
                    "pmla_section": "RBI Master Direction on Fraud 2016 §8.3",
                    "bns_section": "BNS §420 — Cheating",
                    "mandate_amount": bucket,
                    "gap_months": gap_months,
                    "last_payment": mandate_months[i-1],
                    "resumed_at": mandate_months[i],
                    "evidence": f"NACH mandate of ₹{bucket:,}/month vanished for {gap_months} months without a loan closure.",
                    "description": (
                        f"A regular automatic payment (NACH mandate) of ₹{bucket:,} per month "
                        f"suddenly stopped for {gap_months} consecutive months with no explanation. "
                        "This can indicate the account became dormant while being 'rested' between fraud cycles, "
                        "or it may mean the account was temporarily frozen by the fraudster. "
                        "RBI flags unexplained breaks in standing instructions as a potential account misuse indicator."
                    ),
                })
    return flags


# =============================================================================
# R06 — Dormant Burst
# =============================================================================
def R06_dormant_burst(
    txns: List[Dict],
    dormancy_days: int = 90,
    burst_amount_inr: float = 10_000,
    legitimacy: Optional[Dict] = None,
) -> List[Dict]:
    """
    Gap of ≥90 days followed by transaction ≥₹10k.
    Immediately returns [] if legitimacy.suppress_dormant_burst is True.
    PMLA §3 Placement.
    """
    if legitimacy and legitimacy.get("suppress_dormant_burst", False):
        return []

    txns_sorted = sorted(
        txns,
        key=lambda t: _parse_dt(t.get("datetime") or t.get("date")) or datetime.min
    )
    if len(txns_sorted) < 2:
        return []

    flags = []
    for i in range(1, len(txns_sorted)):
        prev_dt = _parse_dt(txns_sorted[i-1].get("datetime") or txns_sorted[i-1].get("date"))
        cur_dt  = _parse_dt(txns_sorted[i].get("datetime") or txns_sorted[i].get("date"))
        if not prev_dt or not cur_dt:
            continue
        gap = (cur_dt - prev_dt).days
        if gap >= dormancy_days and txns_sorted[i].get("amount", 0) >= burst_amount_inr:
            flags.append({
                "rule_id": "R06_DORMANT_BURST",
                "severity": "HIGH",
                "pmla_section": "PMLA 2002 §3 — Placement",
                "bns_section": "BNS §420 — Cheating",
                "dormancy_days": gap,
                "burst_amount": txns_sorted[i].get("amount", 0),
                "amount": txns_sorted[i].get("amount", 0),
                "dormancy_end": cur_dt.isoformat(),
                "evidence": f"{gap}-day dormancy followed by ₹{txns_sorted[i].get('amount',0):,.0f} transaction.",
                "description": (
                    "This account was completely inactive for "
                    f"{gap} days, then suddenly received/sent ₹{txns_sorted[i].get('amount',0):,.0f}. "
                    "Fraudsters often 'rest' mule accounts between criminal operations to throw investigators "
                    "off track. A sudden burst of activity after months of silence is a PMLA 'Placement' red flag — "
                    "it may signal the start of a new layering cycle."
                ),
            })
    return _dedup_flags(flags[:3], key="rule_id")  # Max 3 burst events


# =============================================================================
# R07 — Channel Entropy
# =============================================================================
def R07_channel_entropy(txns: List[Dict]) -> List[Dict]:
    """
    Wrapper around compute_channel_entropy.
    Flags if OBFUSCATION_LIKELY.
    PMLA §3 Concealment.
    """
    from .features import compute_channel_entropy
    ent = compute_channel_entropy(txns)
    if ent.get("channel_entropy_signal") != "OBFUSCATION_LIKELY":
        return []
    return [{
        "rule_id": "R07_CHANNEL_ENTROPY",
        "severity": "MEDIUM",
        "pmla_section": "PMLA 2002 §3 — Concealment",
        "bns_section": "BNS §111 — Abetment",
        "entropy_mean": ent.get("within_day_entropy_mean"),
        "cross_day_variance": ent.get("cross_day_variance"),
        "channel_distribution": ent.get("channel_distribution"),
        "evidence": f"Entropy {ent.get('within_day_entropy_mean'):.2f} bits with variance {ent.get('cross_day_variance'):.4f}.",
        "description": (
            "The account is using an unusually high mix of different payment channels "
            "(UPI, NEFT, IMPS, ATM, Cash) in randomised combinations day by day. "
            "This 'Channel Obfuscation' pattern is a classic anti-forensics technique used by sophisticated fraudsters. "
            "Mixing channels makes it harder for bank monitoring systems to detect patterns. "
            "Legitimate customers are generally consistent in how they transact."
        ),
    }]


# =============================================================================
# R08 — Counterparty HHI Concentration
# =============================================================================
def R08_counterparty_hhi(txns: List[Dict]) -> List[Dict]:
    """
    Wrapper around compute_hhi_adjusted.
    Flag if hhi_upper > 0.50 AND unknown_fraction < 0.90.
    HIGH if hhi_upper > 0.80.
    PMLA §3 Concealment.
    """
    from .features import compute_hhi_adjusted
    hhi = compute_hhi_adjusted(txns)

    hhi_upper = hhi.get("hhi_upper", 0)
    unknown_fraction = hhi.get("unknown_fraction", 1.0)

    if hhi_upper <= 0.50 or unknown_fraction >= 0.90:
        return []

    severity = "HIGH" if hhi_upper > 0.80 else "MEDIUM"
    return [{
        "rule_id": "R08_HHI_CONCENTRATION",
        "severity": severity,
        "pmla_section": "PMLA 2002 §3 — Concealment",
        "bns_section": "BNS §420 — Cheating",
        "hhi_upper": hhi_upper,
        "top_counterparty_share": hhi.get("top_counterparty_share"),
        "unknown_fraction": unknown_fraction,
        "evidence": f"HHI upper bound = {hhi_upper:.3f} (>0.80 = HIGH concentration).",
        "description": (
            "The account's fund flows are heavily concentrated around one or very few counterparties. "
            "Think of the HHI index like a market monopoly score — a score near 1.0 means one entity "
            "controls almost all the transactions. "
            f"The top counterparty accounts for {(hhi.get('top_counterparty_share',0) or 0)*100:.1f}% of all flows. "
            "This level of concentration is unusual for a legitimate personal account and suggests "
            "the account is being used exclusively as a channel for a specific illicit arrangement."
        ),
    }]


# =============================================================================
# R09 — Odd Hour High Value
# =============================================================================
def R09_odd_hour_high_value(
    txns: List[Dict],
    min_amount: float = 50_000,
    odd_hour_start: int = 1,
    odd_hour_end: int = 5,
) -> List[Dict]:
    """
    Transactions ≥₹50k between 1am–5am IST.
    Requires datetime with actual time variance (skip if hour.std() < 0.1).
    HIGH severity if ≥3 transactions.
    RBI Master Direction on Fraud 2016 §8.3.
    """
    hours = [
        _parse_dt(t.get("datetime") or t.get("date")).hour
        for t in txns
        if _parse_dt(t.get("datetime") or t.get("date")) is not None
    ]
    if not hours or (len(hours) > 1 and float(np.std(hours)) < 0.1):
        return []  # No real time variance — skip

    odd_txns = [
        t for t in txns
        if t.get("amount", 0) >= min_amount
        and _parse_dt(t.get("datetime") or t.get("date")) is not None
        and odd_hour_start <= _parse_dt(t.get("datetime") or t.get("date")).hour < odd_hour_end
    ]
    if not odd_txns:
        return []

    severity = "HIGH" if len(odd_txns) >= 3 else "MEDIUM"
    return [{
        "rule_id": "R09_ODD_HOUR",
        "severity": severity,
        "pmla_section": "RBI Master Direction on Fraud 2016 §8.3",
        "bns_section": "BNS §420 — Cheating / §308 — Extortion",
        "n_transactions": len(odd_txns),
        "total_amount": sum(t.get("amount", 0) for t in odd_txns),
        "amount": sum(t.get("amount", 0) for t in odd_txns),
        "odd_hours": f"{odd_hour_start}AM–{odd_hour_end}AM IST",
        "evidence": f"{len(odd_txns)} transactions ≥₹{min_amount:,} between {odd_hour_start}AM–{odd_hour_end}AM.",
        "description": (
            f"There are {len(odd_txns)} high-value transactions (₹{min_amount:,}+) happening between "
            f"{odd_hour_start}AM and {odd_hour_end}AM — the early hours when banks are closed and "
            "humans are asleep. Real business doesn't happen at 2AM. "
            "This pattern is consistent with: (1) automated fraud bots dispersing funds before fraud is detected, "
            "(2) international cybercrime operations in different time zones, "
            "or (3) deliberate night-time transfers to evade real-time monitoring."
        ),
    }]


# =============================================================================
# R10 — Shared Counterparty Cross-Case
# =============================================================================
def R10_shared_counterparty_cross_case(
    all_case_txns: List[Dict],
    min_cases: int = 3,
) -> List[Dict]:
    """
    Counterparty VPA/ID/mobile appearing in ≥3 separate case_ids.
    CRITICAL if ≥5 cases.
    PMLA §3, §24; BNS §120B.
    """
    if not all_case_txns:
        return []

    cp_to_cases: Dict[str, set] = defaultdict(set)
    no_cp = 0

    for t in all_case_txns:
        case_id = str(t.get("case_id", "UNKNOWN"))
        for field in ("counterparty_id", "counterparty_vpa", "counterparty_mobile"):
            cid = t.get(field)
            if cid and not _is_aggregator(str(cid)):
                cp_to_cases[str(cid)].add(case_id)
                break
        else:
            no_cp += 1

    if no_cp > 0:
        logger.debug("R10: %d transactions have no counterparty (skipped silently)", no_cp)

    flags = []
    for cp, cases in cp_to_cases.items():
        n = len(cases)
        if n < min_cases:
            continue
        severity = "CRITICAL" if n >= 5 else "HIGH"
        flags.append({
            "rule_id": "R10_CROSS_CASE_COUNTERPARTY",
            "severity": severity,
            "pmla_section": "PMLA 2002 §3 — Concealment / §24 — Co-accused",
            "bns_section": "BNS §120B — Criminal conspiracy",
            "counterparty_id": cp,
            "n_cases": n,
            "case_ids": list(cases),
            "evidence": f"Counterparty '{cp}' appears in {n} different investigation cases.",
            "description": (
                f"A single entity ({cp}) has been found connected to {n} separate criminal investigation cases. "
                "This is extremely significant. A legitimate person or business may appear in one case "
                "by coincidence, but appearing in multiple cases simultaneously is a strong indicator "
                "of a 'controller' or 'coordinator' — the person or entity managing multiple mule "
                "accounts or receiving the final proceeds from multiple fraud schemes."
            ),
        })
    return flags


# ── Dedup helper ─────────────────────────────────────────────────────────────
def _dedup_flags(flags: List[Dict], key: str = "rule_id") -> List[Dict]:
    seen = set()
    out = []
    for f in flags:
        k = f.get(key)
        if k not in seen:
            seen.add(k)
            out.append(f)
    return out
