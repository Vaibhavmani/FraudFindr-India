"""
backend/services/gemini_normalizer.py

FraudFindr — Four-Stage Parsing & Normalization Pipeline
=========================================================

Stage 1 (external): Regex parser         → parsed_rows + failed_chunks
Stage 2 (this):     Gemini Verification  → corrects ALL regex-parsed rows
Stage 3 (this):     Gemini Fallback      → recovers failed_chunks
Stage 4 (this):     Gemini Normalization → populates ai_* fields on everything

Key design decision:
    Gemini does NOT just handle fallback rows. It double-checks every single
    row the regex produced by comparing the extracted fields against the raw
    source text. Silently wrong values (misaligned columns, OCR-corrupted
    amounts, wrong date picked, direction flipped) are caught and corrected
    before anything reaches the anomaly engine.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field, asdict
from typing import Any, Optional, List, Dict

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────────────────────

GEMINI_MODEL = "gemini-2.0-flash"
VERIFY_BATCH_SIZE = 75    # rows per verification call
FALLBACK_BATCH_SIZE = 40  # chunks per fallback call (more context per chunk)
NORMALIZE_BATCH_SIZE = 100
TEMPERATURE_STRUCTURED = 0.0   # zero temp for parsing/verification — deterministic
TEMPERATURE_NORMALIZE = 0.1    # slight warmth for name completion / category labels
API_RETRY_ATTEMPTS = 3
API_RETRY_DELAY_S = 2.0


# ─────────────────────────────────────────────────────────────
# Data Models
# ─────────────────────────────────────────────────────────────

@dataclass
class RawChunk:
    """A block of raw text lines that the regex parser failed to parse."""
    chunk_index: int
    raw_lines: list[str]
    context_before: list[str]
    context_after: list[str]


@dataclass
class RegexParsedRow:
    """
    A transaction row as produced by the regex parser.
    Includes the original source lines so Gemini can verify against them.
    """
    id: str                              # stable row ID (page_idx:line_idx or similar)
    source_lines: list[str]             # raw PDF text lines this row was parsed from

    # ── Fields regex extracted ──────────────────────────────
    value_date: str | None              # YYYY-MM-DD
    post_date: str | None               # YYYY-MM-DD or None
    raw_narration: str | None
    debit: float | None
    credit: float | None
    balance: float | None
    direction: str | None               # DEBIT | CREDIT
    utr_ref: str | None
    counterparty_name_raw: str | None
    counterparty_upi_raw: str | None
    counterparty_ifsc_raw: str | None
    txn_type: str | None                # UPI_CR|UPI_DR|ATM_WDL|NEFT|IMPS|RTGS|...


@dataclass
class VerifiedRow:
    """
    A RegexParsedRow after Gemini has verified (and possibly corrected) its fields.
    Original regex values are preserved alongside corrections for audit trail.
    """
    id: str
    source_lines: list[str]

    # ── Verified / corrected core fields ───────────────────
    value_date: str | None
    post_date: str | None
    raw_narration: str | None
    debit: float | None
    credit: float | None
    balance: float | None
    direction: str | None
    utr_ref: str | None
    counterparty_name_raw: str | None
    counterparty_upi_raw: str | None
    counterparty_ifsc_raw: str | None
    txn_type: str | None

    # ── Verification metadata ───────────────────────────────
    regex_was_correct: bool = True       # False if Gemini corrected ≥1 field
    corrections: dict[str, Any] = field(default_factory=dict)  # {field: {from, to}}
    verify_confidence: str = "HIGH"      # HIGH | MEDIUM | LOW
    verify_notes: str | None = None
    parse_source: str = "REGEX_VERIFIED" # REGEX_VERIFIED | GEMINI_FALLBACK


@dataclass
class NormalizedTransaction:
    """Final output: verified core fields + ai_* enrichment fields."""
    # ── Core (from VerifiedRow) ─────────────────────────────
    id: str
    value_date: str | None
    post_date: str | None
    raw_narration: str | None
    debit: float | None
    credit: float | None
    balance: float | None
    direction: str | None
    utr_ref: str | None
    counterparty_name_raw: str | None
    counterparty_upi_raw: str | None
    counterparty_ifsc_raw: str | None
    txn_type: str | None
    parse_source: str
    regex_was_correct: bool
    corrections: dict[str, Any]
    verify_confidence: str
    verify_notes: str | None

    # ── AI enrichment ───────────────────────────────────────
    ai_counterparty_name: str | None = None
    ai_counterparty_type: str | None = None   # INDIVIDUAL|MERCHANT|GOVERNMENT|BANK|CRYPTO|GAMBLING|UNKNOWN
    ai_counterparty_bank: str | None = None
    ai_counterparty_ifsc_resolved: str | None = None
    sender_name: str | None = None
    sender_upi: str | None = None
    sender_account: str | None = None
    sender_mobile: str | None = None
    sender_bank: str | None = None
    receiver_name: str | None = None
    receiver_upi: str | None = None
    receiver_account: str | None = None
    receiver_mobile: str | None = None
    receiver_bank: str | None = None
    ai_txn_type_refined: str | None = None
    ai_category: str | None = None
    ai_intent_tags: list[str] = field(default_factory=list)
    ai_risk_flag: str = "NONE"           # NONE|LOW|MEDIUM|HIGH
    ai_risk_reason: str | None = None
    ai_purpose: str | None = None
    ai_parse_notes: str | None = None
    parsing_confidence_score: float = 1.0  # 0.0 - 1.0


@dataclass
class ParseStats:
    regex_parsed: int = 0
    regex_corrected_by_gemini: int = 0   # rows where verify found errors
    gemini_fallback_parsed: int = 0
    total: int = 0
    gemini_low_confidence: int = 0
    parse_success_rate: float = 0.0
    correction_rate: float = 0.0         # what fraction of regex rows had errors


@dataclass
class AccountMeta:
    holder_name: str
    account_number: str
    bank: str                            # SBI | HDFC
    bank_name: str                       # full bank name
    account_upi: str | None
    period: str                          # e.g. "01/01/2025 to 31/03/2025"


# ─────────────────────────────────────────────────────────────
# Prompts
# ─────────────────────────────────────────────────────────────

VERIFY_SYSTEM = """You are a precision financial data verifier for Indian bank statements
(SBI and HDFC Bank). You receive rows that a regex parser has already extracted, 
alongside the original raw PDF text lines those rows came from.

Your job: compare each regex extraction against its source text and confirm whether the 
extracted values are correct. If any field is wrong, return the corrected value.

Common regex errors you must catch:
- Wrong date picked when multiple dates appear on one line (value_date vs post_date swapped)
- Amount misalignment: regex picked balance column value as debit/credit or vice versa
- Truncated narration: regex stopped at a line break mid-narration
- Direction wrong: CR/DR suffix missed, or debit/credit column misidentified
- OCR artifacts in dates: letter O instead of digit 0 (e.g. "2O25" should be "2025")  
- Indian amount format errors: "5,00,000.00" parsed as 500.00 instead of 500000.00
- Parenthesis-negative amounts: "(25,000.00)" means -25000.00 (debit)
- CR suffix without space: "5,00,000.00CR" means credit of 500000.00
- NEFT/RTGS narrations containing IFSC codes that regex missed (e.g. HDFC0001234)
- UPI narration with wrapped line: two source lines that form one narration

Output ONLY valid JSON. No markdown. No explanation outside the JSON structure."""


VERIFY_USER = """
Bank: {bank}
Statement period: {period}
Account holder: {holder_name}

Below are {n} transactions that the regex parser extracted, each with their original 
source text. Verify every field of every row against its source text.

For each row return:
{{
  "id": "<row id, unchanged>",
  "verified": {{
    "value_date": "YYYY-MM-DD",
    "post_date": "YYYY-MM-DD or null",
    "raw_narration": "<full narration — join wrapped lines if source spans multiple lines>",
    "debit": <float or null>,
    "credit": <float or null>,
    "balance": <float — must match the running balance column in source>,
    "direction": "DEBIT or CREDIT",
    "utr_ref": "<UTR/ref number or null>",
    "counterparty_name_raw": "<name as it appears in narration, or null>",
    "counterparty_upi_raw": "<UPI ID from narration or null>",
    "counterparty_ifsc_raw": "<IFSC or bank code from narration or null — extract from NEFT/RTGS/IMPS narrations>",
    "txn_type": "UPI_CR|UPI_DR|ATM_WDL|NEFT|IMPS|RTGS|INTEREST|AUTODEBIT|CHEQUE|DEP_TFR|OTHER"
  }},
  "regex_was_correct": <true if no corrections needed, false if any field was changed>,
  "corrections": {{
    "<field_name>": {{"from": <regex value>, "to": <corrected value>}}
  }},
  "verify_confidence": "HIGH|MEDIUM|LOW",
  "verify_notes": "<one sentence if anything was unusual, else null>"
}}

Return a JSON array of these objects, one per input row.
If a row is a page header, footer, or opening/closing balance line (not a transaction),
return: {{"id": "<id>", "is_transaction": false}}

Rows to verify (with their source text):
{rows_json}
"""


FALLBACK_SYSTEM = """You are parsing Indian bank statement text (SBI and HDFC Bank) that 
failed automated regex extraction. Extract structured transaction data from raw text.
Output ONLY valid JSON. No markdown. No explanation outside the JSON structure."""


FALLBACK_USER = """
Bank: {bank}
Statement period: {period}
Account currency: INR

The following text chunks failed automated parsing. Each chunk includes surrounding 
context lines. Extract each transaction.

For each chunk return:
{{
  "chunk_index": <index>,
  "value_date": "YYYY-MM-DD",
  "post_date": "YYYY-MM-DD or null",
  "raw_narration": "<full narration string, joined if wrapped across lines>",
  "debit": <float or null>,
  "credit": <float or null>,
  "balance": <float>,
  "direction": "DEBIT or CREDIT",
  "utr_ref": "<UTR/ref or null>",
  "counterparty_name_raw": "<name or null>",
  "counterparty_upi_raw": "<UPI ID or null>",
  "counterparty_ifsc_raw": "<IFSC or bank routing code or null>",
  "txn_type": "UPI_CR|UPI_DR|ATM_WDL|NEFT|IMPS|RTGS|INTEREST|AUTODEBIT|CHEQUE|DEP_TFR|OTHER",
  "parse_confidence": "HIGH|MEDIUM|LOW",
  "parse_notes": "<one line about what made this hard to parse, or null>"
}}

If a chunk is a header, footer, or balance summary line (not a transaction), return:
{{"chunk_index": <n>, "is_transaction": false}}

Chunks to parse:
{chunks_json}
"""


NORMALIZE_SYSTEM = """You are a financial data normalization engine for Indian LEA 
financial forensics. You receive bank transactions parsed from SBI and HDFC bank 
statements. Normalize, clean, and enrich each transaction.
Output ONLY valid JSON. No markdown. No explanation outside the JSON structure."""


NORMALIZE_USER = """
Normalize these {n} transactions from a {bank} bank statement.

Account Holder: {holder_name}
Account Number / UPI: {account_ref}
Account Bank: {bank_name}
Statement Period: {period}

For EACH transaction return:
{{
  "id": "<transaction id, unchanged>",

  "ai_counterparty_name": "<full cleaned name — complete truncated names using context. If no name found, use the best available identifier (UPI/Account) as name>",
  "ai_counterparty_type": "<INDIVIDUAL|MERCHANT|GOVERNMENT|BANK|CRYPTO|GAMBLING|UNKNOWN>",
  "ai_counterparty_bank": "<full bank name resolved from IFSC or 4-char routing code>",
  "ai_counterparty_ifsc_resolved": "<full 11-char IFSC if determinable, else null>",

  "sender_name": "<entity sending money>",
  "sender_upi": "<UPI ID of sender or null>",
  "sender_account": "<bank account number of sender if visible or null>",
  "sender_mobile": "<10-digit mobile number of sender if visible or null>",
  "sender_bank": "<bank name of sender>",
  "receiver_name": "<entity receiving money>",
  "receiver_upi": "<UPI ID of receiver or null>",
  "receiver_account": "<bank account number of receiver if visible or null>",
  "receiver_mobile": "<10-digit mobile number of receiver if visible or null>",
  "receiver_bank": "<bank name of receiver>",

  "ai_txn_type_refined": "<UPI_CR|UPI_DR|ATM_WDL|NEFT|IMPS|RTGS|INTEREST|AUTODEBIT|CHEQUE|DEP_TFR|OTHER>",
  "ai_category": "<Food & Dining|Transport|E-commerce|Rent|Salary|Utilities|Medical|Education|Investment|Gaming|Crypto|Hawala|Loan EMI|Insurance|Cash Deposit|Cash Withdrawal|Unknown>",
  "ai_intent_tags": ["<tag1>", "<tag2>"],

  "ai_risk_flag": "<NONE|LOW|MEDIUM|HIGH>",
  "ai_risk_reason": "<one sentence or null>",
  "ai_purpose": "<one plain-English sentence describing what this transaction is>",
  "ai_parse_notes": "<one sentence if anything unusual, else null>",
  "parsing_confidence_score": <float between 0.0 and 1.0 indicating your parsing certainty>
}}

Classification rules:
- MERCHANT = any registered business, app, or service (Swiggy, Jio, IRCTC, Zepto, 
  Amazon, Dominos, MakeMyTrip, Dream11, any @razorpay/@paytm handle that is a business).
  Do NOT classify a personal name as MERCHANT.
- ANTI-BANK-POLLUTION RULE: Ignore 4-letter bank codes (SBIN, HDFC, PUNB, BARB, ICIC, UTBI, etc.) when extracting "ai_counterparty_name". If only a bank code is found, set the name to "Unknown [Bank Name]" or prioritize the VPA/Mobile/Account number if available.
- IDENTIFIER PRIORITY: If the name is missing or is just a bank code, prioritize identifiers in this order: Account Number > UPI VPA > Mobile Number. Use these to populate the `ai_counterparty_name` if no real person/business name exists.
- MANDATORY MULTI-IDENTIFIER EXTRACTION: You MUST hunt for AND return all visible identifiers. Even if you found a name, if an account number, 10-digit mobile number, or UPI ID is also present in the narration, you MUST populate the corresponding `sender_account`/`receiver_account`, `sender_mobile`/`receiver_mobile`, or `sender_upi`/`receiver_upi` fields.
- INDIVIDUAL = private person identified by personal name or personal UPI ID 
  (@oksbi, @ybl, @okhdfcbank with a person's name, 10-digit phone number @upi).
- GOVERNMENT = tax payments, court fees, municipal payments, LIC (LIC is GOVERNMENT 
  not MERCHANT). IRCTC is MERCHANT.
- CRYPTO = WazirX, CoinDCX, ZebPay, BitBNS, CoinSwitch, or similar exchange keywords.
- GAMBLING = Dream11, MPL, MyTeam11, RummyCircle, PokerBaazi, fantasy sports, 
  online betting platforms.

Common 4-char bank routing codes to resolve:
  NESF → North East Small Finance Bank
  INDB → IndusInd Bank
  KKBK → Kotak Mahindra Bank
  UTIB → Axis Bank
  IOBA → Indian Overseas Bank
  UBIN → Union Bank of India
  PUNB → Punjab National Bank
  SRCB → Saraswat Cooperative Bank
  BARB → Bank of Baroda
  CNRB → Canara Bank
  BKID → Bank of India
  ALLA → Allahabad Bank (now Indian Bank)
  IDIB → Indian Bank
  FDRL → Federal Bank
  KVBL → Karur Vysya Bank
  TMBL → Tamilnad Mercantile Bank
  CSBK → CSB Bank
  DCBL → DCB Bank
  RATN → RBL Bank
  SIBL → South Indian Bank

Sender / receiver assignment:
- CREDIT transaction: Counterparty is the SENDER. Account Holder ({holder_name}) is the RECEIVER.
- DEBIT transaction: Account Holder ({holder_name}) is the SENDER. Counterparty is the RECEIVER.

Forensic Decoding Rules for Counterparty:
- HDFC UPI: In "UPI-NAME-VPA-UTR", NAME is the counterparty name, VPA is counterparty_upi.
- HDFC NEFT/RTGS: In "NETW-NAME-IFSC-BANK", NAME is counterparty name, IFSC/BANK is counterparty_bank.
- SBI UPI: In "UPI/CR/UTR/NAME/BANK/VPA", NAME is counterparty name, VPA is counterparty_upi.
- SBI TRANSFER: In "TRFR FROM NAME", NAME is the sender. In "TRFR TO NAME", NAME is the receiver.
- CHEQUE: Identify the person/entity mentioned near "CHQ" or "CHEQUE" as the counterparty.
- POS: Identify the merchant name (e.g., "SWIGGY", "AMAZON") as the receiver.
- IMPORTANT: 12-digit numbers in UPI narrations (RRNs) are UTRs. DO NOT extract them as counterparty account numbers. 
- ACCOUNT NUMBERS: Actively hunt for 9-18 digit account numbers in NEFT/IMPS/TRANSFER narrations. If you see "A/C NO XXXXXXXXXX" or just a long digit run that is not a date or UTR, extract it into the appropriate account field.
- SELF TRANSFERS: If the narration mentions "SELF" or "OWN A/C", still try to find if a destination account number is mentioned (e.g., "TRFR TO SELF 50100..."). This is critical for mapping internal fund flow.

Assign the extracted names and VPAs to sender_name/sender_upi or receiver_name/receiver_upi strictly following the CREDIT=INWARD, DEBIT=OUTWARD rule.

Transactions:
{transactions_json}
"""


# ─────────────────────────────────────────────────────────────
# Gemini Client
# ─────────────────────────────────────────────────────────────

class GeminiClient:
    """Thin wrapper around the Gemini SDK with retry logic and JSON extraction."""

    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)

    def call(
        self,
        system: str,
        user: str,
        temperature: float = 0.0,
    ) -> list | dict:
        """
        Call Gemini and return parsed JSON. Retries on transient failures.
        Returns empty list on unrecoverable error (caller handles gracefully).
        """
        prompt = f"{system}\n\n{user}"

        for attempt in range(1, API_RETRY_ATTEMPTS + 1):
            try:
                response = self.client.models.generate_content(
                    model=GEMINI_MODEL,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=temperature,
                        response_mime_type="application/json",
                    )
                )
                raw = response.text.strip()
                # Strip markdown fences if model emits them despite mime type
                raw = re.sub(r"^```(?:json)?\s*", "", raw)
                raw = re.sub(r"\s*```$", "", raw)
                return json.loads(raw)
            except json.JSONDecodeError as exc:
                logger.warning("Gemini JSON parse error (attempt %d): %s", attempt, exc)
                if attempt == API_RETRY_ATTEMPTS:
                    logger.error("Gemini call failed after %d attempts", API_RETRY_ATTEMPTS)
                    return []
            except Exception as exc:  # noqa: BLE001
                logger.warning("Gemini API error (attempt %d): %s", attempt, exc)
                if attempt < API_RETRY_ATTEMPTS:
                    time.sleep(API_RETRY_DELAY_S * attempt)
                else:
                    logger.error("Gemini call failed after %d attempts", API_RETRY_ATTEMPTS)
                    return []
        return []


# ─────────────────────────────────────────────────────────────
# Stage 2 — Gemini Verification Pass (all regex-parsed rows)
# ─────────────────────────────────────────────────────────────

def verify_parsed_rows(
    parsed_rows: list[RegexParsedRow],
    account_meta: AccountMeta,
    client: GeminiClient,
) -> list[VerifiedRow]:
    """
    Send every regex-parsed row to Gemini together with its source lines.
    Gemini compares the extracted fields against the raw text and corrects
    any misaligned columns, OCR errors, wrapped narrations, wrong direction, etc.

    This is the critical quality gate: regex is fast but silently wrong on
    edge cases. Gemini catches the errors before they propagate downstream.

    Args:
        parsed_rows:  All rows the regex parser produced (including partial ones).
        account_meta: Statement metadata for prompt context.
        client:       Configured GeminiClient.

    Returns:
        List of VerifiedRow — one per input row, with corrections logged.
    """
    if not parsed_rows:
        return []

    verified: list[VerifiedRow] = []
    
    # ── Serialise rows for the prompt ──────────────────────────────────────
    def _row_payload(row: RegexParsedRow) -> dict:
        return {
            "id": row.id,
            "source_lines": row.source_lines,
            "regex_extracted": {
                "value_date": row.value_date,
                "post_date": row.post_date,
                "raw_narration": row.raw_narration,
                "debit": row.debit,
                "credit": row.credit,
                "balance": row.balance,
                "direction": row.direction,
                "utr_ref": row.utr_ref,
                "counterparty_name_raw": row.counterparty_name_raw,
                "counterparty_upi_raw": row.counterparty_upi_raw,
                "counterparty_ifsc_raw": row.counterparty_ifsc_raw,
                "txn_type": row.txn_type,
            },
        }

    # ── Batch and call ──────────────────────────────────────────────────────
    for batch_start in range(0, len(parsed_rows), VERIFY_BATCH_SIZE):
        batch = parsed_rows[batch_start : batch_start + VERIFY_BATCH_SIZE]
        rows_payload = [_row_payload(r) for r in batch]

        prompt_user = VERIFY_USER.format(
            bank=account_meta.bank,
            period=account_meta.period,
            holder_name=account_meta.holder_name,
            n=len(batch),
            rows_json=json.dumps(rows_payload, ensure_ascii=False, indent=2),
        )

        logger.info(
            "Verify batch %d–%d / %d rows",
            batch_start + 1,
            batch_start + len(batch),
            len(parsed_rows),
        )

        results = client.call(
            system=VERIFY_SYSTEM,
            user=prompt_user,
            temperature=TEMPERATURE_STRUCTURED,
        )

        if not results:
            # API completely failed — fall back to trusting regex for this batch
            logger.warning("Verify batch %d failed; trusting regex output", batch_start)
            for row in batch:
                verified.append(_regex_row_as_verified(row))
            continue

        # ── Map results back to rows ──────────────────────────────────────
        result_map: dict[str, dict] = {}
        for item in (results if isinstance(results, list) else [results]):
            rid = item.get("id")
            if rid:
                result_map[rid] = item

        for row in batch:
            gemini_result = result_map.get(row.id)

            if not gemini_result:
                # Row not in response — trust regex
                verified.append(_regex_row_as_verified(row))
                continue

            if gemini_result.get("is_transaction") is False:
                # Gemini says this is a header/footer — skip it
                logger.debug("Row %s identified as non-transaction by verify pass", row.id)
                continue

            v = gemini_result.get("verified", {})
            corrections = gemini_result.get("corrections", {})
            verified.append(
                VerifiedRow(
                    id=row.id,
                    source_lines=row.source_lines,
                    value_date=v.get("value_date", row.value_date),
                    post_date=v.get("post_date", row.post_date),
                    raw_narration=v.get("raw_narration", row.raw_narration),
                    debit=v.get("debit", row.debit),
                    credit=v.get("credit", row.credit),
                    balance=v.get("balance", row.balance),
                    direction=v.get("direction", row.direction),
                    utr_ref=v.get("utr_ref", row.utr_ref),
                    counterparty_name_raw=v.get("counterparty_name_raw", row.counterparty_name_raw),
                    counterparty_upi_raw=v.get("counterparty_upi_raw", row.counterparty_upi_raw),
                    counterparty_ifsc_raw=v.get("counterparty_ifsc_raw", row.counterparty_ifsc_raw),
                    txn_type=v.get("txn_type", row.txn_type),
                    regex_was_correct=gemini_result.get("regex_was_correct", True),
                    corrections=corrections,
                    verify_confidence=gemini_result.get("verify_confidence", "HIGH"),
                    verify_notes=gemini_result.get("verify_notes"),
                    parse_source="REGEX_VERIFIED",
                )
            )

    return verified


def _regex_row_as_verified(row: RegexParsedRow) -> VerifiedRow:
    """Wrap a RegexParsedRow as VerifiedRow when Gemini verification is unavailable."""
    return VerifiedRow(
        id=row.id,
        source_lines=row.source_lines,
        value_date=row.value_date,
        post_date=row.post_date,
        raw_narration=row.raw_narration,
        debit=row.debit,
        credit=row.credit,
        balance=row.balance,
        direction=row.direction,
        utr_ref=row.utr_ref,
        counterparty_name_raw=row.counterparty_name_raw,
        counterparty_upi_raw=row.counterparty_upi_raw,
        counterparty_ifsc_raw=row.counterparty_ifsc_raw,
        txn_type=row.txn_type,
        regex_was_correct=True,   # assumed — no verification done
        corrections={},
        verify_confidence="HIGH",
        verify_notes="Verification skipped (API unavailable); trusting regex.",
        parse_source="REGEX_VERIFIED",
    )


# ─────────────────────────────────────────────────────────────
# Stage 3 — Gemini Fallback Parser (rows regex failed on)
# ─────────────────────────────────────────────────────────────

def fallback_parse(
    failed_chunks: list[RawChunk],
    account_meta: AccountMeta,
    client: GeminiClient,
) -> list[VerifiedRow]:
    """
    For text chunks that regex couldn't parse at all, ask Gemini to extract
    the transaction data from scratch using surrounding context.

    Returns VerifiedRow objects (same schema as verify_parsed_rows output)
    with parse_source = "GEMINI_FALLBACK".
    """
    if not failed_chunks:
        return []

    recovered: list[VerifiedRow] = []

    for batch_start in range(0, len(failed_chunks), FALLBACK_BATCH_SIZE):
        batch = failed_chunks[batch_start : batch_start + FALLBACK_BATCH_SIZE]

        chunks_payload = [
            {
                "chunk_index": chunk.chunk_index,
                "context_before": chunk.context_before,
                "raw_lines": chunk.raw_lines,
                "context_after": chunk.context_after,
            }
            for chunk in batch
        ]

        prompt_user = FALLBACK_USER.format(
            bank=account_meta.bank,
            period=account_meta.period,
            n=len(batch),
            chunks_json=json.dumps(chunks_payload, ensure_ascii=False, indent=2),
        )

        logger.info(
            "Fallback parse batch %d–%d / %d chunks",
            batch_start + 1,
            batch_start + len(batch),
            len(failed_chunks),
        )

        results = client.call(
            system=FALLBACK_SYSTEM,
            user=prompt_user,
            temperature=TEMPERATURE_STRUCTURED,
        )

        if not results:
            logger.warning("Fallback parse batch %d failed", batch_start)
            continue

        chunk_map: dict[int, RawChunk] = {c.chunk_index: c for c in batch}

        for item in (results if isinstance(results, list) else [results]):
            idx = item.get("chunk_index")
            if item.get("is_transaction") is False:
                continue
            if idx is None:
                continue

            chunk = chunk_map.get(idx)
            source_lines = chunk.raw_lines if chunk else []
            confidence = item.get("parse_confidence", "MEDIUM")

            recovered.append(
                VerifiedRow(
                    id=f"fallback_{idx}",
                    source_lines=source_lines,
                    value_date=item.get("value_date"),
                    post_date=item.get("post_date"),
                    raw_narration=item.get("raw_narration"),
                    debit=item.get("debit"),
                    credit=item.get("credit"),
                    balance=item.get("balance"),
                    direction=item.get("direction"),
                    utr_ref=item.get("utr_ref"),
                    counterparty_name_raw=item.get("counterparty_name_raw"),
                    counterparty_upi_raw=item.get("counterparty_upi_raw"),
                    counterparty_ifsc_raw=item.get("counterparty_ifsc_raw"),
                    txn_type=item.get("txn_type"),
                    regex_was_correct=False,
                    corrections={},
                    verify_confidence=confidence,
                    verify_notes=item.get("parse_notes"),
                    parse_source="GEMINI_FALLBACK",
                )
            )

    return recovered


# ─────────────────────────────────────────────────────────────
# Stage 4 — Gemini Normalization Pass (all transactions)
# ─────────────────────────────────────────────────────────────

def normalize_transactions(
    verified_rows: list[VerifiedRow],
    account_meta: AccountMeta,
    client: GeminiClient,
) -> list[NormalizedTransaction]:
    """
    Enrich all verified rows with ai_* fields: counterparty type, bank name,
    sender/receiver endpoints, category, risk flags, and human-readable purpose.

    Runs on ALL rows regardless of parse_source.
    """
    if not verified_rows:
        return []

    # Pre-populate NormalizedTransaction objects from VerifiedRow
    normalized_map: dict[str, NormalizedTransaction] = {}
    for row in verified_rows:
        normalized_map[row.id] = NormalizedTransaction(
            id=row.id,
            value_date=row.value_date,
            post_date=row.post_date,
            raw_narration=row.raw_narration,
            debit=row.debit,
            credit=row.credit,
            balance=row.balance,
            direction=row.direction,
            utr_ref=row.utr_ref,
            counterparty_name_raw=row.counterparty_name_raw,
            counterparty_upi_raw=row.counterparty_upi_raw,
            counterparty_ifsc_raw=row.counterparty_ifsc_raw,
            txn_type=row.txn_type,
            parse_source=row.parse_source,
            regex_was_correct=row.regex_was_correct,
            corrections=row.corrections,
            verify_confidence=row.verify_confidence,
            verify_notes=row.verify_notes,
        )

    # ── Batch normalization calls ───────────────────────────────────────────
    rows_list = list(verified_rows)

    for batch_start in range(0, len(rows_list), NORMALIZE_BATCH_SIZE):
        batch = rows_list[batch_start : batch_start + NORMALIZE_BATCH_SIZE]

        txns_payload = [
            {
                "id": r.id,
                "value_date": r.value_date,
                "direction": r.direction,
                "debit": r.debit,
                "credit": r.credit,
                "balance": r.balance,
                "raw_narration": r.raw_narration,
                "counterparty_name_raw": r.counterparty_name_raw,
                "counterparty_upi_raw": r.counterparty_upi_raw,
                "counterparty_ifsc_raw": r.counterparty_ifsc_raw,
                "txn_type": r.txn_type,
            }
            for r in batch
        ]

        prompt_user = NORMALIZE_USER.format(
            bank=account_meta.bank,
            holder_name=account_meta.holder_name,
            account_ref=account_meta.account_upi or account_meta.account_number,
            bank_name=account_meta.bank_name,
            period=account_meta.period,
            n=len(batch),
            transactions_json=json.dumps(txns_payload, ensure_ascii=False, indent=2),
        )

        logger.info(
            "Normalize batch %d–%d / %d rows",
            batch_start + 1,
            batch_start + len(batch),
            len(rows_list),
        )

        results = client.call(
            system=NORMALIZE_SYSTEM,
            user=prompt_user,
            temperature=TEMPERATURE_NORMALIZE,
        )

        if not results:
            logger.warning("Normalize batch %d failed; ai_* fields will be null", batch_start)
            continue

        for item in (results if isinstance(results, list) else [results]):
            rid = item.get("id")
            if not rid or rid not in normalized_map:
                continue
            txn = normalized_map[rid]
            txn.ai_counterparty_name = item.get("ai_counterparty_name")
            txn.ai_counterparty_type = item.get("ai_counterparty_type")
            txn.ai_counterparty_bank = item.get("ai_counterparty_bank")
            txn.ai_counterparty_ifsc_resolved = item.get("ai_counterparty_ifsc_resolved")
            txn.sender_name = item.get("sender_name")
            txn.sender_upi = item.get("sender_upi")
            txn.sender_account = item.get("sender_account")
            txn.sender_mobile = item.get("sender_mobile")
            txn.sender_bank = item.get("sender_bank")
            txn.receiver_name = item.get("receiver_name")
            txn.receiver_upi = item.get("receiver_upi")
            txn.receiver_account = item.get("receiver_account")
            txn.receiver_mobile = item.get("receiver_mobile")
            txn.receiver_bank = item.get("receiver_bank")
            txn.ai_txn_type_refined = item.get("ai_txn_type_refined")
            txn.ai_category = item.get("ai_category")
            txn.ai_intent_tags = item.get("ai_intent_tags", [])
            txn.ai_risk_flag = item.get("ai_risk_flag", "NONE")
            txn.ai_risk_reason = item.get("ai_risk_reason")
            txn.ai_purpose = item.get("ai_purpose")
            txn.ai_parse_notes = item.get("ai_parse_notes")

    return list(normalized_map.values())


# ─────────────────────────────────────────────────────────────
# Pipeline Orchestrator
# ─────────────────────────────────────────────────────────────

def run_pipeline(
    parsed_rows: list[RegexParsedRow],
    failed_chunks: list[RawChunk],
    account_meta: AccountMeta,
    gemini_api_key: str,
) -> tuple[list[NormalizedTransaction], ParseStats]:
    """
    Full four-stage pipeline entry point.

    Stage 1 (caller):  Regex parser produces parsed_rows + failed_chunks.
    Stage 2 (here):    Gemini verifies ALL regex-parsed rows.
    Stage 3 (here):    Gemini fallback-parses failed_chunks.
    Stage 4 (here):    Gemini normalizes everything.

    Args:
        parsed_rows:     Rows the regex parser produced (RegexParsedRow list).
        failed_chunks:   Text chunks regex could not parse at all (RawChunk list).
        account_meta:    Statement metadata.
        gemini_api_key:  Gemini API key.

    Returns:
        (normalized_transactions, parse_stats)
    """
    client = GeminiClient(api_key=gemini_api_key)

    # ── Stage 2: Verify all regex-parsed rows ──────────────────────────────
    logger.info("Stage 2: Verifying %d regex-parsed rows", len(parsed_rows))
    verified_regex_rows = verify_parsed_rows(parsed_rows, account_meta, client)

    corrections_count = sum(1 for r in verified_regex_rows if not r.regex_was_correct)
    logger.info(
        "Stage 2 complete: %d/%d rows had regex errors corrected by Gemini",
        corrections_count,
        len(verified_regex_rows),
    )

    # ── Stage 3: Fallback-parse rows regex couldn't touch ─────────────────
    logger.info("Stage 3: Fallback-parsing %d failed chunks", len(failed_chunks))
    fallback_rows = fallback_parse(failed_chunks, account_meta, client)
    logger.info("Stage 3 complete: recovered %d rows from fallback", len(fallback_rows))

    # ── Merge streams ──────────────────────────────────────────────────────
    all_verified = verified_regex_rows + fallback_rows

    # Sort by value_date so the anomaly engine sees chronological order
    all_verified.sort(key=lambda r: r.value_date or "")

    # ── Stage 4: Normalize everything ─────────────────────────────────────
    logger.info("Stage 4: Normalizing %d total rows", len(all_verified))
    normalized = normalize_transactions(all_verified, account_meta, client)

    # ── Stats ──────────────────────────────────────────────────────────────
    total = len(normalized)
    low_confidence = sum(
        1 for r in all_verified if r.verify_confidence == "LOW"
    )
    stats = ParseStats(
        regex_parsed=len(parsed_rows),
        regex_corrected_by_gemini=corrections_count,
        gemini_fallback_parsed=len(fallback_rows),
        total=total,
        gemini_low_confidence=low_confidence,
        parse_success_rate=round(total / max(len(parsed_rows) + len(failed_chunks), 1), 4),
        correction_rate=round(corrections_count / max(len(parsed_rows), 1), 4),
    )

    logger.info(
        "Pipeline complete | total=%d regex=%d corrected=%d fallback=%d low_conf=%d",
        stats.total,
        stats.regex_parsed,
        stats.regex_corrected_by_gemini,
        stats.gemini_fallback_parsed,
        stats.gemini_low_confidence,
    )

    return normalized, stats


# ─────────────────────────────────────────────────────────────
# Utility: Correction Report
# ─────────────────────────────────────────────────────────────

def build_correction_report(normalized: list[NormalizedTransaction]) -> list[dict]:
    """
    Returns a list of all rows where Gemini corrected the regex output.
    Useful for debugging and QA of the regex parser itself.

    Output format (one dict per corrected row):
        {
            "id": str,
            "value_date": str,
            "raw_narration": str,
            "corrections": { field: {from, to}, ... },
            "verify_notes": str | None,
        }
    """
    return [
        {
            "id": t.id,
            "value_date": t.value_date,
            "raw_narration": t.raw_narration,
            "corrections": t.corrections,
            "verify_notes": t.verify_notes,
        }
        for t in normalized
        if not t.regex_was_correct
    ]
