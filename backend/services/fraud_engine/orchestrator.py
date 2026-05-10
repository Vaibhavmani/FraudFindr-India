"""
Section 6 — Orchestration
Main entry point for the upgraded BankTrace detection engine.
"""
import logging
import sqlite3
from typing import Optional, List, Dict, Any

from .legitimacy import mvp_legitimacy_score
from .false_positive import is_in_cooldown, apply_salary_exemption, get_dynamic_thresholds
from .rules import (
    R01_utr_chain_verification,
    R02_structuring_sub_threshold,
    R03_sixty_minute_passthrough,
    R04_balance_drain,
    R05_nach_periodicity_break,
    R06_dormant_burst,
    R07_channel_entropy,
    R08_counterparty_hhi,
    R09_odd_hour_high_value,
    R10_shared_counterparty_cross_case
)
from .graph_detection import build_transaction_graph, detect_rings_louvain, classify_node_archetype
from ..forensic_analytics import calculate_benford_law, calculate_tvb

logger = logging.getLogger(__name__)

def determine_pmla_stage(flags: List[Dict]) -> str:
    """
    Maps detected alerts to PMLA Money Laundering stages.
    Placement: R02, R06, R09
    Layering: R01, R03, R04, S01
    Integration: R07, R08, R10, G01
    """
    stages = set()
    
    mapping = {
        "R02_STRUCTURING": ("PLACEMENT", "Focus on threshold avoidance (₹49,900 deposits) to evade mandatory reporting."),
        "R06_DORMANT_BURST": ("PLACEMENT", "Initial activation/entry of illicit funds into a dormant account."),
        "R09_ODD_HOUR": ("PLACEMENT", "Unaccounted credit during non-business hours suggesting automated entry."),
        "R01_UTR_CHAIN": ("LAYERING", "Audit Trail Fracturing via direct fund linkage across multiple accounts."),
        "R03_PASSTHROUGH": ("LAYERING", "High-velocity dispersion (Hot Potato) signature for immediate layering."),
        "R04_BALANCE_DRAIN": ("LAYERING", "Rapid fund evacuation to fracture the trail after receipt."),
        "R07_CHANNEL_ENTROPY": ("INTEGRATION", "Obfuscation via high channel variety to blend illicit funds."),
        "R08_HHI_CONCENTRATION": ("INTEGRATION", "Beneficiary concentration at a dedicated 'Sink' or 'Collection' hub."),
        "R10_SHARED_CROSS_CASE": ("INTEGRATION", "Linkage to an organized criminal ring involving multiple cases."),
    }

    for f in flags:
        rid = f.get("rule_id", "")
        if rid in mapping:
            stage, sig = mapping[rid]
            stages.add(stage)
            f["forensic_significance"] = sig
    
    if "INTEGRATION" in stages: return "INTEGRATION (Wealth Re-entry)"
    if "LAYERING" in stages: return "LAYERING (Audit Trail Fracturing)"
    if "PLACEMENT" in stages: return "PLACEMENT (Illicit Entry)"
    
    return "NA / AMBIGUOUS"

def run_banktrace_detection(
    account_txns: List[Dict],
    all_case_txns: Optional[List[Dict]] = None,
    db_conn: Optional[sqlite3.Connection] = None,
    account_id: str = "UNKNOWN"
) -> Dict[str, Any]:
    """
    Orchestrates the full detection pipeline with professional forensic modules.
    """
    # 1. Cooldown Check
    if is_in_cooldown(db_conn, account_id):
        return {
            "account_id": account_id, "risk_level": "CLEAN", "status": "COOLDOWN",
            "flags": [], "legitimacy": {}, "pmla_stage": "CLEAN"
        }

    # 2. Analytic Baselines
    legitimacy = mvp_legitimacy_score(account_txns)
    tvb = calculate_tvb(account_txns)
    amounts = [t.get('amount', 0) for t in account_txns]
    benford = calculate_benford_law(amounts)

    # 3. Rule Execution
    raw_flags = []
    raw_flags.extend(R02_structuring_sub_threshold(account_txns, legitimacy, all_case_txns=all_case_txns))
    raw_flags.extend(R03_sixty_minute_passthrough(account_txns))
    raw_flags.extend(R04_balance_drain(account_txns))
    raw_flags.extend(R05_nach_periodicity_break(account_txns))
    raw_flags.extend(R06_dormant_burst(account_txns))
    raw_flags.extend(R07_channel_entropy(account_txns))
    raw_flags.extend(R08_counterparty_hhi(account_txns))
    raw_flags.extend(R09_odd_hour_high_value(account_txns))

    if all_case_txns:
        raw_flags.extend(R01_utr_chain_verification(all_case_txns))
        raw_flags.extend(R10_shared_counterparty_cross_case(all_case_txns))

    # 4. Graph Analysis & Archetypes
    G = build_transaction_graph(account_txns)
    archetype = classify_node_archetype(G, account_id)
    rings = detect_rings_louvain(G)

    # 5. False Positive Mitigation
    filtered_flags, suppression_report = apply_salary_exemption(
        account_id, account_txns, raw_flags, legitimacy
    )

    # 6. High-Precision Analytics (Forensic Reconstruction)
    from ..forensic_analytics import (
        calculate_counterparty_hhi, 
        calculate_channel_entropy, 
        calculate_taint_percentage
    )
    
    hhi_index = calculate_counterparty_hhi(account_txns)
    entropy = calculate_channel_entropy(account_txns)
    taint_pct = calculate_taint_percentage(account_txns, filtered_flags)

    # 7. PMLA Staging & Suspect Profiling
    pmla_stage = determine_pmla_stage(filtered_flags)
    
    # Risk Level Determination
    severity_map = {"CRITICAL": 3, "HIGH": 2, "MEDIUM": 1}
    max_sev = max([severity_map.get(f.get("severity", "MEDIUM"), 1) for f in filtered_flags]) if filtered_flags else 0
    
    risk_level = "CLEAN"
    if max_sev == 3: risk_level = "CRITICAL"
    elif max_sev == 2: risk_level = "HIGH"
    elif max_sev == 1: risk_level = "MEDIUM"

    return {
        "account_id": account_id,
        "risk_level": risk_level,
        "n_flags": len(filtered_flags),
        "flags": filtered_flags,
        "legitimacy": legitimacy,
        "tvb_baseline": tvb,
        "benford_test": benford,
        "pmla_stage": pmla_stage,
        "graph_archetype": archetype,
        "rings_detected": len(rings),
        "hhi_index": hhi_index,
        "channel_entropy": entropy,
        "taint_percentage": taint_pct,
        "suppressed_count": suppression_report["suppressed_count"]
    }
