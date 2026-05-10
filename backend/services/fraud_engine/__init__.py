"""
BankTrace Fraud Detection Framework v3
Full-spec engine: Feature Engineering, Legitimacy Scoring, Graph Detection,
False Positive Mitigation, and 10 Heuristic Rules.
Compatible with the existing pipeline — set USE_NEW_ENGINE=True in main.py to activate.
"""
from .orchestrator import run_banktrace_detection
from .features import (
    compute_credit_periodicity_score,
    compute_hhi_adjusted,
    compute_inflow_outflow_lag,
    compute_balance_velocity_ratio,
    compute_channel_entropy,
)
from .legitimacy import mvp_legitimacy_score, compute_legitimacy_score
from .false_positive import apply_salary_exemption, get_dynamic_thresholds, infer_account_type

__all__ = [
    "run_banktrace_detection",
    "compute_credit_periodicity_score",
    "compute_hhi_adjusted",
    "compute_inflow_outflow_lag",
    "compute_balance_velocity_ratio",
    "compute_channel_entropy",
    "mvp_legitimacy_score",
    "compute_legitimacy_score",
    "apply_salary_exemption",
    "get_dynamic_thresholds",
    "infer_account_type",
]
