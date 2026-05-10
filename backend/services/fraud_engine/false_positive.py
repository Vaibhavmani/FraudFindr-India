"""
Section 4 — False Positive Mitigation
Answers: "Should we suppress this flag?" after detection.

Exports:
  compute_reputation_score(...)
  set_investigator_clearance(db, account_id, risk_score, officer_id)
  is_in_cooldown(db, account_id) → bool
  infer_account_type(txns) → str
  get_dynamic_thresholds(account_id, txns, legitimacy) → dict
  apply_salary_exemption(account_id, txns, existing_flags) → (filtered_flags, report)
"""
import sqlite3
import logging
import math
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Tuple

import numpy as np

logger = logging.getLogger(__name__)

# ── Clearance table DDL ──────────────────────────────────────────────────────
_CLEARANCE_DDL = """
CREATE TABLE IF NOT EXISTS investigator_clearances (
    account_id            TEXT NOT NULL,
    officer_id            TEXT NOT NULL,
    risk_score_at_clearance REAL NOT NULL,
    cleared_at            TEXT NOT NULL,
    cooldown_days         INTEGER NOT NULL,
    PRIMARY KEY (account_id)
)
"""

def _ensure_clearance_table(conn: sqlite3.Connection):
    conn.execute(_CLEARANCE_DDL)
    conn.commit()


# =============================================================================
# 4.1  compute_reputation_score
# =============================================================================
def compute_reputation_score(
    account_id: str,
    account_age_months: int,
    legitimacy_components: Dict[str, float],
    behavior_change_zscore: float = 0.0,
    investigator_cleared: bool = False,
    cleared_date: Optional[str] = None,
    cleared_risk_score: float = 0.0,
) -> Dict[str, Any]:
    """
    Components:
      age          × 0.25
      consistency  × 0.25 (salary_score from legitimacy)
      salary       × 0.20
      nach         × 0.15 (nach_score from legitimacy)
      cleared      × 0.10
      employer     × 0.05 (IFSC-based)
    Apply 30% penalty if Z-score > 3.0.
    """
    age_score = min(100, account_age_months * 100 // 60)
    consistency_score = legitimacy_components.get("b2b_score", 40)
    salary_score = legitimacy_components.get("salary_score", 0)
    nach_score = legitimacy_components.get("nach_score", 40)
    employer_score = legitimacy_components.get("employer_score", 0)
    cleared_score = 80 if investigator_cleared else 0

    raw = (
        age_score        * 0.25 +
        consistency_score * 0.25 +
        salary_score      * 0.20 +
        nach_score        * 0.15 +
        cleared_score     * 0.10 +
        employer_score    * 0.05
    )

    if behavior_change_zscore > 3.0:
        raw *= 0.70
        penalized = True
    else:
        penalized = False

    return {
        "account_id": account_id,
        "reputation_score": round(raw, 1),
        "behavior_z_score": round(behavior_change_zscore, 3),
        "penalized_for_behavior_change": penalized,
        "component_breakdown": {
            "age": age_score,
            "consistency": consistency_score,
            "salary": salary_score,
            "nach": nach_score,
            "cleared": cleared_score,
            "employer": employer_score,
        },
    }


# =============================================================================
# 4.2  Investigator Clearance — SQLite-backed with cooldown
# =============================================================================
def set_investigator_clearance(
    db_conn: sqlite3.Connection,
    account_id: str,
    risk_score_at_clearance: float,
    officer_id: str,
) -> Dict[str, Any]:
    """
    Store a clearance. Cooldown = min(90, 30 + risk_score × 60) days.
    """
    _ensure_clearance_table(db_conn)
    cooldown = int(min(90, 30 + risk_score_at_clearance * 60))
    now_str = datetime.utcnow().isoformat()
    db_conn.execute("""
        INSERT OR REPLACE INTO investigator_clearances
            (account_id, officer_id, risk_score_at_clearance, cleared_at, cooldown_days)
        VALUES (?, ?, ?, ?, ?)
    """, (account_id, officer_id, risk_score_at_clearance, now_str, cooldown))
    db_conn.commit()
    logger.info("Clearance set for %s by %s. Cooldown: %d days", account_id, officer_id, cooldown)
    return {
        "account_id": account_id, "officer_id": officer_id,
        "cleared_at": now_str, "cooldown_days": cooldown,
        "cooldown_expires": (datetime.utcnow() + timedelta(days=cooldown)).isoformat()
    }


def is_in_cooldown(db_conn: Optional[sqlite3.Connection], account_id: str) -> bool:
    """
    Returns True if account is within its clearance cooldown window.
    Gracefully returns False if db_conn is None.
    """
    if db_conn is None:
        return False
    try:
        _ensure_clearance_table(db_conn)
        row = db_conn.execute("""
            SELECT cleared_at, cooldown_days FROM investigator_clearances
            WHERE account_id = ?
        """, (account_id,)).fetchone()
        if not row:
            return False
        cleared_dt = datetime.fromisoformat(row[0])
        cooldown_days = row[1]
        expires = cleared_dt + timedelta(days=cooldown_days)
        return datetime.utcnow() < expires
    except Exception as exc:
        logger.warning("Cooldown check failed for %s: %s", account_id, exc)
        return False


# =============================================================================
# 4.3  infer_account_type + get_dynamic_thresholds
# =============================================================================
def infer_account_type(txns: List[Dict]) -> str:
    """
    JAN_DHAN_BASIC    → balance <₹5k AND txn_count <20
    BUSINESS_CURRENT  → txn_count >100 OR RTGS >5% OR avg_credit >₹1L
    HIGH_VALUE        → balance >₹5L
    SALARY_SAVINGS    → default
    """
    if not txns:
        return "SALARY_SAVINGS"

    txn_count = len(txns)
    balances = [t.get("running_balance", 0) for t in txns if t.get("running_balance") is not None]
    avg_balance = float(np.mean([float(b) for b in balances])) if balances else 0.0
    credits = [t for t in txns if str(t.get("direction","")).upper() == "CR"]
    avg_credit = float(np.mean([t.get("amount", 0) for t in credits])) if credits else 0.0

    rtgs_count = sum(1 for t in txns if str(t.get("channel","")).upper() == "RTGS")
    rtgs_share = rtgs_count / max(txn_count, 1)

    if avg_balance < 5_000 and txn_count < 20:
        return "JAN_DHAN_BASIC"
    if avg_balance > 5_00_000:
        return "HIGH_VALUE"
    if txn_count > 100 or rtgs_share > 0.05 or avg_credit > 1_00_000:
        return "BUSINESS_CURRENT"
    return "SALARY_SAVINGS"


_ACCOUNT_MULTIPLIERS = {
    "JAN_DHAN_BASIC":   1.0,
    "SALARY_SAVINGS":   1.5,
    "BUSINESS_CURRENT": 3.0,
    "HIGH_VALUE":       5.0,
}

# Base thresholds (per spec §4.3)
_BASE_THRESHOLDS = {
    "structuring_lower":      46_000,
    "structuring_upper":      49_999,
    "dormant_burst_amount":   10_000,
    "velocity_txn_per_hour":  10,
    "passthrough_60min_flag": 0.80,
    "balance_drain_floor":    2_000,
}

def get_dynamic_thresholds(
    account_id: str,
    txns: List[Dict],
    legitimacy: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Combines account-type multiplier × legitimacy multiplier.
    Overrides structuring range for confirmed salary accounts.
    """
    acct_type = infer_account_type(txns)
    acct_mult = _ACCOUNT_MULTIPLIERS.get(acct_type, 1.0)
    leg_mult = legitimacy.get("threshold_multiplier", 1.0)
    combined = acct_mult * leg_mult

    thresholds = {k: v for k, v in _BASE_THRESHOLDS.items()}

    # Salary override
    if legitimacy.get("salary_confirmed", False):
        thresholds["structuring_lower"] = legitimacy.get("structuring_lower", 90_000)
        thresholds["structuring_upper"] = legitimacy.get("structuring_upper", 99_999)
    else:
        thresholds["structuring_lower"] = int(_BASE_THRESHOLDS["structuring_lower"] * combined)
        thresholds["structuring_upper"] = int(_BASE_THRESHOLDS["structuring_upper"] * combined)

    thresholds["dormant_burst_amount"] = int(_BASE_THRESHOLDS["dormant_burst_amount"] * combined)
    thresholds["velocity_txn_per_hour"] = int(_BASE_THRESHOLDS["velocity_txn_per_hour"] * combined)
    thresholds["combined_multiplier"] = round(combined, 3)
    thresholds["account_type"] = acct_type
    thresholds["account_multiplier"] = acct_mult
    thresholds["legitimacy_multiplier"] = leg_mult

    return thresholds


# =============================================================================
# 4.4  apply_salary_exemption — post-detection filter
# =============================================================================
def apply_salary_exemption(
    account_id: str,
    txns: List[Dict],
    existing_flags: List[Dict],
    legitimacy: Optional[Dict] = None,
) -> Tuple[List[Dict], Dict[str, Any]]:
    """
    Runs AFTER all rules.
    Suppresses:
      - R06_DORMANT_BURST if salary confirmed ≥3 months OR ≥2 NACH mandates
      - R07_CHANNEL_ENTROPY if salary confirmed ≥3 months
    Raises R02 structuring threshold for confirmed salary accounts.
    Returns (filtered_flags, suppression_report).
    """
    if legitimacy is None:
        from .legitimacy import mvp_legitimacy_score
        legitimacy = mvp_legitimacy_score(txns)

    salary_confirmed = legitimacy.get("salary_confirmed", False)
    nach_mandates = legitimacy.get("nach_mandates", 0)
    salary_months = legitimacy.get("max_consecutive_months", 0) if salary_confirmed else 0

    suppressed = []
    kept = []

    for flag in existing_flags:
        rule_id = flag.get("rule_id", "")
        suppress = False

        if rule_id == "R06_DORMANT_BURST":
            if salary_confirmed and salary_months >= 3:
                suppress = True
                reason = "Salary confirmed ≥3 months — dormant burst likely due to leave/transfer"
            elif nach_mandates >= 2:
                suppress = True
                reason = f"{nach_mandates} NACH mandates detected — dormant period explained by payment patterns"
            if suppress:
                suppressed.append({"rule_id": rule_id, "reason": reason})

        elif rule_id == "R07_CHANNEL_ENTROPY":
            if salary_confirmed and salary_months >= 3:
                suppress = True
                reason = "Channel entropy suppressed — multiple channels expected for salary account (EMI, utility, UPI)"
                suppressed.append({"rule_id": rule_id, "reason": reason})

        if not suppress:
            kept.append(flag)

    report = {
        "account_id": account_id,
        "salary_confirmed": salary_confirmed,
        "nach_mandates": nach_mandates,
        "flags_before": len(existing_flags),
        "flags_after": len(kept),
        "suppressed_count": len(suppressed),
        "suppressed": suppressed,
    }
    return kept, report
