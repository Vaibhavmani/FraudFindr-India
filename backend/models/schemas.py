"""Pydantic models for FraudFindr India API."""
from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class BankFormat(str, Enum):
    SBI = "SBI"
    HDFC = "HDFC"
    UNKNOWN = "UNKNOWN"


class TransactionType(str, Enum):
    UPI_P2P = "UPI_P2P"
    UPI_P2M = "UPI_P2M"
    NEFT = "NEFT"
    RTGS = "RTGS"
    IMPS = "IMPS"
    CASH_DEPOSIT = "CASH_DEPOSIT"
    CASH_WITHDRAWAL = "CASH_WITHDRAWAL"
    ATM = "ATM"
    POS = "POS"
    EMI = "EMI"
    GOVERNMENT = "GOVERNMENT"
    WALLET = "WALLET"
    CHEQUE = "CHEQUE"
    INTEREST = "INTEREST"
    CHARGES = "CHARGES"
    DEP_TFR = "DEP_TFR"
    UNKNOWN = "UNKNOWN"


class RiskLevel(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class NormalizedTransaction(BaseModel):
    """A bank-agnostic normalized transaction."""
    id: str
    date: str
    value_date: Optional[str] = None
    description: str
    reference: Optional[str] = None
    debit: float = 0.0
    credit: float = 0.0
    balance: float = 0.0
    transaction_type: TransactionType = TransactionType.UNKNOWN
    upi_vpa: Optional[str] = None
    upi_utr: Optional[str] = None
    counterparty: Optional[str] = None
    mobile_number: Optional[str] = None
    account_id: str = ""
    bank_format: BankFormat = BankFormat.UNKNOWN
    risk_score: float = 0.0
    risk_level: RiskLevel = RiskLevel.LOW


class AccountProfile(BaseModel):
    """Profile of an account derived from its transactions."""
    account_id: str
    total_debit: float = 0.0
    total_credit: float = 0.0
    transaction_count: int = 0
    unique_counterparties: int = 0
    avg_transaction_amount: float = 0.0
    max_transaction: float = 0.0
    cash_out_ratio: float = 0.0
    velocity_score: float = 0.0
    risk_score: float = 0.0
    risk_level: RiskLevel = RiskLevel.LOW
    flagged_features: list[str] = Field(default_factory=list)
    suggested_bns_sections: list[str] = Field(default_factory=list)


class GraphNode(BaseModel):
    """Node in the fund trail graph."""
    id: str
    label: str
    risk_score: float = 0.0
    risk_level: str = "LOW"
    total_in: float = 0.0
    total_out: float = 0.0
    transaction_count: int = 0
    is_flagged: bool = False


class GraphEdge(BaseModel):
    """Edge in the fund trail graph."""
    source: str
    target: str
    amount: float
    count: int = 1
    transaction_type: str = ""
    label: str = ""


class FundTrailGraph(BaseModel):
    """Complete fund trail graph for visualization."""
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    cycles_detected: list[list[str]] = Field(default_factory=list)
    max_chain_length: int = 0
    total_amount_traced: float = 0.0


class AnomalyResult(BaseModel):
    """Result of anomaly detection for an account."""
    account_id: str
    risk_score: float
    risk_level: RiskLevel
    is_anomaly: bool
    feature_contributions: dict[str, float] = Field(default_factory=dict)
    flagged_reasons: list[str] = Field(default_factory=list)
    suggested_bns_sections: list[str] = Field(default_factory=list)


class ReportRequest(BaseModel):
    """Request to generate a report."""
    case_number: str = "CASE-2026-001"
    officer_name: str = "Investigation Officer"
    officer_rank: str = "Sub Inspector"
    police_station: str = "Cyber Crime Cell"
    district: str = ""
    state: str = ""
    include_fund_trail: bool = True
    include_anomaly_scores: bool = True
    include_transaction_summary: bool = True
    variant: str = "A"  # A = Court-Ready, B = Investigator Brief


class UploadResponse(BaseModel):
    """Response after uploading a bank statement."""
    success: bool
    bank_detected: BankFormat
    total_transactions: int
    date_range: str
    message: str


class DemoDataRequest(BaseModel):
    """Request for generating demo data."""
    bank_format: BankFormat = BankFormat.SBI
    num_accounts: int = 8
    num_transactions: int = 200
    fraud_ratio: float = 0.2
    pattern: str = "MIXED"
