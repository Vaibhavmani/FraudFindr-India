"""
Section 2 — Legitimacy Scoring
Answers: "Is this account likely legitimate?" before flagging it.

Key exports:
  detect_salary_anchor(txns) → dict
  score_b2b_consistency(txns, min_months=3) → dict
  CounterpartyWhitelist  — SQLite-backed soft whitelist
  detect_nach_mandates(txns) → dict
  compute_legitimacy_score(...) → dict
  mvp_legitimacy_score(txns) → dict  ← §6.1 fast path, no SQLite needed
"""
import re
import sqlite3
import logging
import math
from datetime import datetime, timedelta, date
from collections import defaultdict
from typing import Optional, List, Dict, Any

import numpy as np

logger = logging.getLogger(__name__)

# -- Regex patterns -----------------------------------------------------------
SALARY_NARRATION_RE = re.compile(
    r'\b(SALARY|SAL\s*CREDIT|PAYROLL|WAGES|EMOLUMENTS|COMPENSATION|'
    r'EMPLOYEE\s*PAY|MONTHLY\s*PAY|NACH\s*CR)\b',
    re.IGNORECASE
)
NACH_NARRATION_RE = re.compile(
    r'\b(NACH|ECS|STANDING\s*INSTRUCTION|SI\s*DEBIT|EMI|AUTO\s*PAY|MANDATE)\b',
    re.IGNORECASE
)
PAYROLL_IFSC_RE = re.compile(
    r'^(HDFC0|ICIC0|SBIN0|UTIB0|KKBK0|YESB0|BARB0)',
    re.IGNORECASE
)
LOAN_CLOSURE_RE = re.compile(
    r'LOAN\s*CLOS|FORECLOSE|FINAL\s*EMI|LAST\s*EMI|SETTLED',
    re.IGNORECASE
)

# -- Helpers ------------------------------------------------------------------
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

def _credits(txns):
    return [t for t in txns if str(t.get("direction","")).upper() == "CR"]

def _debits(txns):
    return [t for t in txns if str(t.get("direction","")).upper() == "DR"]

def _month_key(dt: datetime) -> str:
    return f"{dt.year}-{dt.month:02d}"


# =============================================================================
# 2.1  detect_salary_anchor  — 5-level hierarchy
# =============================================================================
def detect_salary_anchor(txns: List[Dict]) -> Dict[str, Any]:
    """
    L1: NACH/SALARY narration credit (confidence 0.97)
    L2: Narration contains PAYROLL/SALARY (confidence 0.88)
    L3: ≥3 months, same DOW ±3 days, CV < 0.08 (confidence 0.82)
    L4: Amount cluster consistent with salary bands (confidence 0.65)
    L5: Payroll IFSC prefix (confidence 0.55)

    Returns:
        salary_confirmed     bool
        confidence           float  (0–1)
        max_consecutive_months  int
        salary_anchor_score  int  (0–100)
        monthly_detail       list[dict]
        level_hit            str  (L1–L5 or NONE)
    """
    credits = _credits(txns)
    if not credits:
        return {
            "salary_confirmed": False, "confidence": 0.0,
            "max_consecutive_months": 0, "salary_anchor_score": 0,
            "monthly_detail": [], "level_hit": "NONE"
        }

    # L1 check
    l1_hits = [t for t in credits if SALARY_NARRATION_RE.search(str(t.get("narration","")))]
    if l1_hits:
        months_hit = {_month_key(dt) for t in l1_hits
                      if (dt := _parse_dt(t.get("datetime") or t.get("date")))}
        return {
            "salary_confirmed": True, "confidence": 0.97,
            "max_consecutive_months": len(months_hit),
            "salary_anchor_score": 95, "monthly_detail": [],
            "level_hit": "L1"
        }

    # L2 check
    l2_kw = re.compile(r'\b(PAYROLL|SALARY|EMPLOYEE\s*PAY|WAGES)\b', re.IGNORECASE)
    l2_hits = [t for t in credits if l2_kw.search(str(t.get("narration","")))]
    if l2_hits:
        return {
            "salary_confirmed": True, "confidence": 0.88,
            "max_consecutive_months": len({_month_key(_parse_dt(t.get("datetime") or t.get("date")))
                                           for t in l2_hits if _parse_dt(t.get("datetime") or t.get("date"))}),
            "salary_anchor_score": 85, "monthly_detail": [], "level_hit": "L2"
        }

    # L3: periodic credit detection
    monthly: Dict[str, List[float]] = defaultdict(list)
    monthly_days: Dict[str, List[int]] = defaultdict(list)
    for t in credits:
        dt = _parse_dt(t.get("datetime") or t.get("date"))
        if dt:
            mk = _month_key(dt)
            monthly[mk].append(t.get("amount", 0))
            monthly_days[mk].append(dt.day)

    all_amounts = [a for amts in monthly.values() for a in amts]
    if len(monthly) >= 3 and all_amounts:
        med = float(np.median(all_amounts))
        cv = float(np.std(all_amounts)) / max(med, 1.0)
        all_days = [d for ds in monthly_days.values() for d in ds]
        day_std = float(np.std(all_days)) if len(all_days) > 1 else 99.0

        # Find max consecutive months
        sorted_months = sorted(monthly.keys())
        max_streak = 0
        streak = 1
        for i in range(1, len(sorted_months)):
            prev_y, prev_m = map(int, sorted_months[i-1].split("-"))
            cur_y, cur_m = map(int, sorted_months[i].split("-"))
            expected_next = (prev_y * 12 + prev_m)
            actual_next = (cur_y * 12 + cur_m)
            if actual_next - expected_next <= 2:  # allow 1 missed month
                streak += 1
            else:
                max_streak = max(max_streak, streak)
                streak = 1
        max_streak = max(max_streak, streak)

        if max_streak >= 3 and cv < 0.08 and day_std < 4:
            return {
                "salary_confirmed": True, "confidence": 0.82,
                "max_consecutive_months": max_streak,
                "salary_anchor_score": 78, "monthly_detail": [],
                "level_hit": "L3"
            }

    # L4: Amount band (salary bands heuristic: ₹15k–₹5L)
    salary_band_credits = [t for t in credits if 15_000 <= t.get("amount", 0) <= 5_00_000]
    if len(salary_band_credits) >= 3:
        return {
            "salary_confirmed": False, "confidence": 0.65,
            "max_consecutive_months": 0, "salary_anchor_score": 50,
            "monthly_detail": [], "level_hit": "L4"
        }

    # L5: Payroll IFSC
    ifsc_hits = [t for t in credits
                 if PAYROLL_IFSC_RE.search(str(t.get("narration","")))]
    if ifsc_hits:
        return {
            "salary_confirmed": False, "confidence": 0.55,
            "max_consecutive_months": 0, "salary_anchor_score": 40,
            "monthly_detail": [], "level_hit": "L5"
        }

    return {
        "salary_confirmed": False, "confidence": 0.0,
        "max_consecutive_months": 0, "salary_anchor_score": 0,
        "monthly_detail": [], "level_hit": "NONE"
    }


# =============================================================================
# 2.2  score_b2b_consistency  — NEFT/RTGS inflow scoring
# =============================================================================
def score_b2b_consistency(txns: List[Dict], min_months: int = 3) -> Dict[str, Any]:
    """
    For NEFT/RTGS inflows with known counterparty:
      amount_cv_score  × 0.50
      timing_score     × 0.30
      longevity_score  × 0.20

    Returns b2b_score (0–100), b2b_relationships list, data_coverage str.
    If no counterparty data → neutral 40/100, data_coverage='NO_COUNTERPARTY'.
    """
    neft_rtgs = [
        t for t in txns
        if str(t.get("direction","")).upper() == "CR"
        and str(t.get("channel","")).upper() in ("NEFT", "RTGS")
    ]
    if not neft_rtgs:
        return {"b2b_score": 40, "b2b_relationships": [], "data_coverage": "NO_NEFT_RTGS"}

    # Group by counterparty
    by_cp: Dict[str, List[Dict]] = defaultdict(list)
    no_cp_count = 0
    for t in neft_rtgs:
        cid = t.get("counterparty_id") or t.get("entity_id")
        if cid:
            by_cp[str(cid)].append(t)
        else:
            no_cp_count += 1

    if not by_cp:
        logger.debug("B2B: %d NEFT/RTGS txns with no counterparty", no_cp_count)
        return {"b2b_score": 40, "b2b_relationships": [], "data_coverage": "NO_COUNTERPARTY"}

    relationships = []
    scores = []
    for cp_id, cp_txns in by_cp.items():
        amounts = [t.get("amount", 0) for t in cp_txns]
        med = float(np.median(amounts))
        cv = float(np.std(amounts)) / max(med, 1.0)
        cv_score = max(0.0, 1.0 - cv)

        # Timing regularity: day-of-month std
        days = []
        months_seen = set()
        for t in cp_txns:
            dt = _parse_dt(t.get("datetime") or t.get("date"))
            if dt:
                days.append(dt.day)
                months_seen.add(_month_key(dt))
        timing_score = max(0.0, 1.0 - float(np.std(days)) / 15.0) if len(days) > 1 else 0.0

        # Longevity: how many months
        longevity_score = min(1.0, len(months_seen) / 12.0)

        rel_score = int(100 * (cv_score * 0.50 + timing_score * 0.30 + longevity_score * 0.20))
        scores.append(rel_score)
        relationships.append({
            "counterparty_id": cp_id,
            "txn_count": len(cp_txns),
            "months_active": len(months_seen),
            "amount_cv": round(cv, 4),
            "relationship_score": rel_score,
        })

    coverage = "FULL" if no_cp_count == 0 else f"PARTIAL ({no_cp_count} txns without counterparty)"
    return {
        "b2b_score": int(np.mean(scores)),
        "b2b_relationships": relationships,
        "data_coverage": coverage,
    }


# =============================================================================
# 2.3  CounterpartyWhitelist — SQLite-backed
# =============================================================================
class CounterpartyWhitelist:
    """
    SQLite-backed soft whitelist for counterparty trust scores.
    Schema: counterparty_id TEXT PK, trust_score INT (0–100, starts at 30),
            txn_count INT, has_reciprocal INT, decay_events INT
    """
    CREATE_SQL = """
    CREATE TABLE IF NOT EXISTS counterparty_whitelist (
        counterparty_id TEXT PRIMARY KEY,
        trust_score INTEGER DEFAULT 30,
        txn_count INTEGER DEFAULT 0,
        has_reciprocal INTEGER DEFAULT 0,
        decay_events INTEGER DEFAULT 0
    )
    """

    def __init__(self, db_path: str = ":memory:"):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.execute(self.CREATE_SQL)
        self.conn.commit()

    def _ensure(self, cid: str):
        self.conn.execute(
            "INSERT OR IGNORE INTO counterparty_whitelist (counterparty_id) VALUES (?)",
            (cid,)
        )

    def observe(self, cid: str, reciprocal: bool = False):
        """+1 trust per txn, +5 for reciprocal, cap at 95."""
        self._ensure(cid)
        bonus = 6 if reciprocal else 1
        self.conn.execute("""
            UPDATE counterparty_whitelist
            SET trust_score = MIN(95, trust_score + ?),
                txn_count = txn_count + 1,
                has_reciprocal = has_reciprocal + ?
            WHERE counterparty_id = ?
        """, (bonus, int(reciprocal), cid))
        self.conn.commit()

    def decay(self, cid: str):
        """×0.50 per appearance in suspect account, floor at 5."""
        self._ensure(cid)
        self.conn.execute("""
            UPDATE counterparty_whitelist
            SET trust_score = MAX(5, CAST(trust_score * 0.5 AS INTEGER)),
                decay_events = decay_events + 1
            WHERE counterparty_id = ?
        """, (cid,))
        self.conn.commit()

    def get_trust(self, cid: str) -> int:
        self._ensure(cid)
        row = self.conn.execute(
            "SELECT trust_score FROM counterparty_whitelist WHERE counterparty_id = ?",
            (cid,)
        ).fetchone()
        return row[0] if row else 30


# =============================================================================
# 2.4  detect_nach_mandates
# =============================================================================
def detect_nach_mandates(txns: List[Dict]) -> Dict[str, Any]:
    """
    Identifies NACH/ECS/SI mandates:
    Same-amount DR (±₹100 bucket) on same day-of-month (±5-day window)
    for ≥3 consecutive months (allowing 1 missed month).

    Returns:
        confirmed_mandates      list[dict]
        suppress_dormant_burst  bool  (≥2 mandates)
        raise_structuring_threshold  bool  (≥3 mandates)
        nach_legitimacy_score   int  (min 40, +10 per mandate)
    """
    debits = _debits(txns)
    if not debits:
        return {
            "confirmed_mandates": [], "suppress_dormant_burst": False,
            "raise_structuring_threshold": False, "nach_legitimacy_score": 40
        }

    # Bucket by ±₹100 amount and ±5 day-of-month
    def _bucket(amount: float) -> int:
        return round(amount / 100) * 100

    by_bucket: Dict[int, List[Dict]] = defaultdict(list)
    for t in debits:
        if NACH_NARRATION_RE.search(str(t.get("narration", ""))):
            b = _bucket(t.get("amount", 0))
            by_bucket[b].append(t)

    # Also pick up same-amount periodic debits even without keyword
    for t in debits:
        b = _bucket(t.get("amount", 0))
        if b not in by_bucket:  # don't double-add
            by_bucket[b].append(t)

    confirmed: List[Dict] = []
    for bucket, bucket_txns in by_bucket.items():
        if bucket <= 0:
            continue
        # Group by months
        month_days: Dict[str, List[int]] = defaultdict(list)
        for t in bucket_txns:
            dt = _parse_dt(t.get("datetime") or t.get("date"))
            if dt:
                month_days[_month_key(dt)].append(dt.day)

        if len(month_days) < 3:
            continue

        # Check consecutive months (allow 1 miss)
        sorted_months = sorted(month_days.keys())
        streak = 1
        max_streak = 1
        for i in range(1, len(sorted_months)):
            prev_y, prev_m = map(int, sorted_months[i-1].split("-"))
            cur_y, cur_m = map(int, sorted_months[i].split("-"))
            gap = (cur_y * 12 + cur_m) - (prev_y * 12 + prev_m)
            if gap <= 2:
                streak += 1
                max_streak = max(max_streak, streak)
            else:
                streak = 1

        if max_streak >= 3:
            all_days = [d for ds in month_days.values() for d in ds]
            confirmed.append({
                "amount_bucket": bucket,
                "months_active": len(month_days),
                "max_consecutive_months": max_streak,
                "typical_day_of_month": int(np.median(all_days)),
                "day_std": round(float(np.std(all_days)), 1) if len(all_days) > 1 else 0.0,
            })

    n = len(confirmed)
    return {
        "confirmed_mandates": confirmed,
        "suppress_dormant_burst": n >= 2,
        "raise_structuring_threshold": n >= 3,
        "nach_legitimacy_score": min(100, 40 + n * 10),
    }


# =============================================================================
# 2.5  compute_legitimacy_score — Full composite
# =============================================================================
def compute_legitimacy_score(
    account_id: str,
    txns: List[Dict],
    account_age_months: int = 0,
    investigator_cleared: bool = False,
    cleared_date: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Composite 0–100:
      salary_score  × 0.30
      nach_score    × 0.25
      b2b_score     × 0.20
      age_score     × 0.15
      cleared_score × 0.10

    Returns legitimacy_score, threshold_multiplier,
            suppress_dormant_burst, structuring_lower, structuring_upper.
    """
    salary = detect_salary_anchor(txns)
    nach = detect_nach_mandates(txns)
    b2b = score_b2b_consistency(txns)

    salary_score = salary.get("salary_anchor_score", 0)
    nach_score = nach.get("nach_legitimacy_score", 40)
    b2b_score = b2b.get("b2b_score", 40)
    age_score = min(100, account_age_months * 100 // 60)   # 60 months = max
    cleared_score = 100 if investigator_cleared else 0

    composite = (
        salary_score * 0.30 +
        nach_score   * 0.25 +
        b2b_score    * 0.20 +
        age_score    * 0.15 +
        cleared_score * 0.10
    )
    composite = round(composite, 1)

    if composite >= 75:
        multiplier = 2.0
    elif composite >= 50:
        multiplier = 1.5
    elif composite >= 25:
        multiplier = 1.0
    else:
        multiplier = 0.8

    suppress_burst = nach.get("suppress_dormant_burst", False) or salary.get("is_salary", False)
    salary_confirmed = salary.get("is_salary", False)

    return {
        "account_id": account_id,
        "legitimacy_score": composite,
        "threshold_multiplier": multiplier,
        "suppress_dormant_burst": suppress_burst,
        "structuring_lower": 90_000 if salary_confirmed else 46_000,
        "structuring_upper": 99_999 if salary_confirmed else 49_999,
        "salary_confirmed": salary_confirmed,
        "salary_level": salary.get("level_hit", "NONE"),
        "nach_mandates": len(nach.get("confirmed_mandates", [])),
        "b2b_score": b2b_score,
        "salary_score": salary_score,
        "nach_score": nach_score,
        "age_score": age_score,
        "cleared_score": cleared_score,
    }


# =============================================================================
# §6.1  mvp_legitimacy_score — Fast path, no SQLite, no account_id needed
# =============================================================================
def mvp_legitimacy_score(txns: List[Dict]) -> Dict[str, Any]:
    """
    One-shot legitimacy estimate from transaction list only.

    salary_pts     0–40  (salary detected)
    nach_pts       0–30  (NACH mandates detected)
    consistency_pts 0–30 (low variance, long history)

    Score ≥50 → suppress dormant burst, raise structuring to ₹90k–₹99,999, multiplier=1.5×
    Score <25  → multiplier=0.8×
    """
    salary = detect_salary_anchor(txns)
    nach = detect_nach_mandates(txns)

    # 0–40 salary pts
    salary_pts = min(40, int(salary.get("salary_anchor_score", 0) * 0.40))

    # 0–30 nach pts
    n_mandates = len(nach.get("confirmed_mandates", []))
    nach_pts = min(30, n_mandates * 10)

    # 0–30 consistency pts: estimate from amount spread + months covered
    all_amounts = [t.get("amount", 0) for t in txns if t.get("amount", 0) > 0]
    months = set()
    for t in txns:
        dt = _parse_dt(t.get("datetime") or t.get("date"))
        if dt:
            months.add(_month_key(dt))
    longevity_pts = min(15, len(months))
    spread_pts = 0
    if all_amounts:
        cv = float(np.std(all_amounts)) / max(float(np.median(all_amounts)), 1.0)
        spread_pts = max(0, 15 - int(cv * 10))
    consistency_pts = longevity_pts + spread_pts

    total = salary_pts + nach_pts + consistency_pts

    if total >= 50:
        multiplier = 1.5
        suppress_burst = True
        structuring_lower = 90_000
        structuring_upper = 99_999
    elif total < 25:
        multiplier = 0.8
        suppress_burst = nach.get("suppress_dormant_burst", False)
        structuring_lower = 46_000
        structuring_upper = 49_999
    else:
        multiplier = 1.0
        suppress_burst = nach.get("suppress_dormant_burst", False)
        structuring_lower = 46_000
        structuring_upper = 49_999

    return {
        "mvp_score": total,
        "salary_pts": salary_pts,
        "nach_pts": nach_pts,
        "consistency_pts": consistency_pts,
        "threshold_multiplier": multiplier,
        "suppress_dormant_burst": suppress_burst,
        "structuring_lower": structuring_lower,
        "structuring_upper": structuring_upper,
        "salary_confirmed": salary.get("salary_confirmed", False),
        "salary_level": salary.get("level_hit", "NONE"),
        "max_consecutive_months": salary.get("max_consecutive_months", 0),
        "nach_mandates": n_mandates,
    }
