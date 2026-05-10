"""
Indian transaction categorization engine.

Classifies transactions into Indian payment rail types (UPI, NEFT, RTGS, IMPS)
and sub-categories. Extracts structured metadata from free-text descriptions.

Samples handled:
  UPI/CR/533649858252/RAKSHIT ATRI/rakshitatri@sbi/UPI
  NEFT/N123456789/SOME NAME/SBIN0001234
  IMPS/012589456321/COUNTERPARTY NAME
  ATM/CASH WDL/SBI ATM/SBIN00001234
  POS/12345678/RELIANCE RETAIL
  Also handles date-prefixed narrations like:
  02/12/2025 02/12/2025 UPI/CR/533...
"""
import re
from typing import Optional, Dict, Any, Tuple, List

from models.schemas import TransactionType
from services.nim_service import ai_parse_narration

# ──────────────────────────────────────────────────────────────
# Core regex patterns
# ──────────────────────────────────────────────────────────────
# UPI VPA (name@bank) - stricter pattern to avoid catching surrounding text
VPA_PATTERN = re.compile(r"\b[a-zA-Z0-9.\-_+]{3,64}@[a-zA-Z0-9.\-]{3,64}\b", re.IGNORECASE)
# UTR / Reference number (11-22 chars)
UTR_PATTERN = re.compile(r"\b([A-Z0-9]{11,22})\b", re.IGNORECASE)
# IFSC code  (e.g., SBIN0001234)
IFSC_PATTERN = re.compile(r"\b([A-Z]{4}0[A-Z0-9]{6})\b", re.IGNORECASE)
# Account number (9-18 digits, excluding mobile numbers and 12-digit UTRs)
ACCT_PATTERN = re.compile(r"\b(?!(?:[6-9]\d{9})\b)(?!\b\d{12}\b)(\d{9,18})\b")
# Mobile Number (exactly 10 digits starting with 6-9, bounded by non-word chars)
MOBILE_PATTERN = re.compile(r"\b([6-9]\d{9})\b")

# Date prefixes to strip from narrations (common in SBI PDFs)
_DATE_PREFIX_RE = re.compile(
    r"^\s*(?:"
    r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|"  # dd/mm/yyyy or dd-mm-yyyy
    r"\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4}|"  # dd Mon yyyy
    r"\d{1,2}[/-][A-Za-z]{3,4}[/-]\d{2,4}"  # dd-Mon-yyyy
    r")\s*",
    re.IGNORECASE | re.MULTILINE
)


# ──────────────────────────────────────────────────────────────
# Classification patterns (checked in priority order)
# ──────────────────────────────────────────────────────────────
PATTERNS = {
    # UPI Merchant (P2M) — checked BEFORE generic UPI
    TransactionType.UPI_P2M: [
        re.compile(r"POS.*UPI", re.IGNORECASE),
        re.compile(r"UPI/.+/(Reliance|BigBazaar|DMart|Amazon|Flipkart|Swiggy|Zomato|BookMyShow|IRCTC|PhonePe\s*Merchant|Paytm\s*Mall|MakeMyTrip|Jio|Airtel|Uber|Ola|Netflix|Starbucks|McDonalds|Pizza\s*Hut|KFC|Dominos|Indane|BharatGas|HPGas|LIC|CRED|Razorpay|Instamojo|Billdesk|PayU|Google\s*Pay|GPay|Apple)", re.IGNORECASE),
        re.compile(r"@(razorpay|paytm|ptsbi|icici|axisbank|ybl|okhdfcbank|okicici|okaxis|okbizaxis|axl|ibl)\b.*(MERCHANT|STORE|RETAIL|PVT|LTD|CORP)", re.IGNORECASE),
        re.compile(r"\b(LTD|PVT|LIMITED|PRIVATE|RETAIL|STORE|SHOP|MART|VENTURES|SOLUTIONS|SERVICES|FASHION|MALL|RESTAURANT|CAFE|BAKERY|HOSPITAL|PHARMA|CLINIC)\b", re.IGNORECASE),
    ],
    # UPI Person-to-person
    TransactionType.UPI_P2P: [
        re.compile(r"UPI/", re.IGNORECASE),          # any UPI/ prefix
        re.compile(r"UPI-[A-Z]+", re.IGNORECASE),
        re.compile(r"@(sbi|oksbi|hdfc|hdfcbank|icici|okaxis|axisbank|paytm|ybl|ibl|upi|kotak|okhdfcbank|okicici|apl)", re.IGNORECASE),
    ],
    TransactionType.NEFT: [
        re.compile(r"NEFT", re.IGNORECASE),
    ],
    TransactionType.RTGS: [
        re.compile(r"RTGS", re.IGNORECASE),
    ],
    TransactionType.IMPS: [
        re.compile(r"IMPS", re.IGNORECASE),
        re.compile(r"MMT/IMPS", re.IGNORECASE),
    ],
    TransactionType.ATM: [
        re.compile(r"ATM", re.IGNORECASE),
        re.compile(r"CASH\s*WDL", re.IGNORECASE),
        re.compile(r"CASH\s*WITHDRAWAL", re.IGNORECASE),
        re.compile(r"NFS/", re.IGNORECASE),
    ],
    TransactionType.CASH_DEPOSIT: [
        re.compile(r"CASH\s*DEP", re.IGNORECASE),
        re.compile(r"CDM\s*DEPOSIT", re.IGNORECASE),
        re.compile(r"BY\s*CASH", re.IGNORECASE),
    ],
    TransactionType.POS: [
        re.compile(r"\bPOS\b", re.IGNORECASE),
    ],
    TransactionType.EMI: [
        re.compile(r"EMI", re.IGNORECASE),
        re.compile(r"LOAN\s*REPAY", re.IGNORECASE),
    ],
    TransactionType.GOVERNMENT: [
        re.compile(r"PM-KISAN", re.IGNORECASE),
        re.compile(r"\bDBT\b", re.IGNORECASE),
        re.compile(r"MGNREGA", re.IGNORECASE),
        re.compile(r"SVANIDHI", re.IGNORECASE),
        re.compile(r"SCHOLARSHIP", re.IGNORECASE),
        re.compile(r"SUBSIDY", re.IGNORECASE),
        re.compile(r"GOVT/", re.IGNORECASE),
    ],
    TransactionType.WALLET: [
        re.compile(r"PAYTM", re.IGNORECASE),
        re.compile(r"PHONEPE", re.IGNORECASE),
        re.compile(r"MOBIKWIK", re.IGNORECASE),
        re.compile(r"FREECHARGE", re.IGNORECASE),
        re.compile(r"GPAY", re.IGNORECASE),
        re.compile(r"AMAZON\s*PAY", re.IGNORECASE),
    ],
    TransactionType.DEP_TFR: [
        re.compile(r"DEP_TFR", re.IGNORECASE),
        re.compile(r"DEP\s*TFR", re.IGNORECASE),
        re.compile(r"INTERNAL\s*TRANSFER", re.IGNORECASE),
        re.compile(r"DEPOSIT\s*TRANSFER", re.IGNORECASE),
        re.compile(r"TFR\s*DEP", re.IGNORECASE),
        re.compile(r"TRANSFER\s*FROM\s*\d{10,}", re.IGNORECASE),
        re.compile(r"TRFR\s*FROM", re.IGNORECASE),
        re.compile(r"OWN\s*A/C\s*TRANSFER", re.IGNORECASE),
    ],
    TransactionType.CHEQUE: [
        re.compile(r"CHQ\s*DEP", re.IGNORECASE),
        re.compile(r"\bCHEQUE\b", re.IGNORECASE),
        re.compile(r"BY\s*CLG", re.IGNORECASE),
        re.compile(r"\bCLG\b", re.IGNORECASE),
    ],
    TransactionType.INTEREST: [
        re.compile(r"INT\.?/INTEREST", re.IGNORECASE),
        re.compile(r"INTEREST\s*CREDIT", re.IGNORECASE),
        re.compile(r"INT\.PAID", re.IGNORECASE),
        re.compile(r"\bSAVING\s*INTEREST\b", re.IGNORECASE),
    ],
    TransactionType.CHARGES: [
        re.compile(r"SERVICE\s*CHARGE", re.IGNORECASE),
        re.compile(r"SMS\s*CHARGE", re.IGNORECASE),
        re.compile(r"MAINTENANCE\s*CHARGE", re.IGNORECASE),
        re.compile(r"\bGST\b", re.IGNORECASE),
        re.compile(r"ANNUAL\s*FEE", re.IGNORECASE),
    ],
}



def _strip_date_prefixes(text: str) -> str:
    """Strip leading date tokens from a narration string (can appear 1-2 times)."""
    if not text:
        return text
    # Apply up to 3 times to handle double date prefixes (e.g., "02/12/2025 02/12/2025 UPI/...")
    for _ in range(3):
        new_text = _DATE_PREFIX_RE.sub("", text, count=1).strip()
        if new_text == text:
            break
        text = new_text
    return text


def _is_ref_token(s: str) -> bool:
    """Return True if token looks like a pure reference ID (numeric / N+numeric)."""
    s = s.strip()
    if not s or len(s) < 2:
        return True
    if s.isdigit():
        return True
    # Typical NEFT/UTR prefix: N123456789012
    if len(s) >= 8 and s[0].upper() in "NRP" and s[1:].isdigit():
        return True
    return False


BANK_BRANCH_SUFFIXES = [
    "MUM", "DEL", "BLR", "HYD", "MAA", "CCU", "PNQ", "AMD", "STV", "VNS", "LKO", "JPR", "CHD", 
    "HO", "BR", "BRANCH", "NDB", "IFSC", "RTGS", "NEFT", "IMPS", "UPI", "NRO", "NRE", "SAVINGS",
    "CURRENT", "LOAN", "OD", "CC", "RECOVERY", "INTERNAL", "TRANSFER", "TRFR", "COMM", "GST",
    "TAX", "VAT", "BILL", "PAY", "WALLET", "MOBILE", "PHONE", "P2A", "P2P", "P2M",
    "GURGAON", "NOIDA", "KOLKATA", "CHENNAI", "BANGALORE", "MUMBAI", "PUNE", "THANE", "SURAT",
    "AHMEDABAD", "JAIPUR", "INDORE", "LUCKNOW", "KANPUR", "NAGPUR", "PATNA", "BHOPAL", "LUDHIANA",
    "PUNB", "BARB", "UTBI", "KKBK", "BKID", "CNRB", "UBIN", "IOBA", "SRCB", "FDRL", "KVBL", "TMBL", 
    "CSBK", "DCBL", "RATN", "SIBL", "IDIB", "ALLA", "ANDB", "CORP", "ORBC", "SYNB", "VIJB", "CBI",
    "JANDK", "KJSB", "MAHB", "PSB", "SCBL", "SUTB", "YESB", "IDFB", "NESF", "NDB", "BOM", "BOI",
    "HSBC", "CITI", "DBSS", "STCB", "SCBK", "ABHY", "SVCB", "TJSB", "NKGS", "PMCB", "SMCB", "COSB",
    "GSCB", "MSCI", "KACE", "BAITALPUR", "ROHINI", "DELH", "SEC", "DLH", "GOREGAON", "MALAD", "KANDIVALI", "ANDHERI", "BANDRA", 
    "DADAR", "COLABA", "POWAI", "THANE", "VASHI", "NAVI", "KOPARKHAIRANE", "NERUL", "JUHU", "DWARKA", 
    "SAKET", "LAJPAT", "JANAKPURI", "OKHLA", "NOIDA", "GURGAON", "GURUGRAM", "SALTLAKE", "WHITEFIELD", 
    "KORMANGALA", "JAYANAGAR", "INDOR", "BHOPAL", "LUCKNOW", "KANPUR", "PATNA", "RANCHI", "RAIPUR",
    "DELHI", "MUMBAI", "PUNE", "BANGLORE", "CHENNAI", "KOLKATA", "HYDERABAD", "AHMEDABAD", "SURAT", "JAIPUR",
    "WDL", "DEP", "TFR", "TRANSFER", "TRFR", "IFT", "CLG", "CHQ", "CHEQUE", "CASH", "ATM", "POS", "DR", "CR",
    "INT", "INTEREST", "CHARGES", "TAX", "TDS", "GST", "BR", "BRANCH", "HO", "HEAD", "OFFICE", "MAIN",
    "MAH", "GUJ", "RAJ", "MP", "UP", "UK", "HR", "PB", "BR", "JH", "WB", "OR", "KA", "KL", "TN", "AP", "TS",
    "ST", "ROAD", "STREET", "AVENUE", "PLAZA", "MALL", "COMPLEX", "BLDG", "BUILDING", "FLR", "FLOOR"
]

def _looks_like_name(token: str) -> bool:
    """Return True if token likely contains part of a person/merchant name."""
    if not token or len(token) < 2:
        return False
    
    # Ignore purely numeric tokens
    if token.isdigit():
        return False
        
    token_up = token.upper()
    # Explicit ignore list for common bank markers that aren't names
    if token_up in ("UPI", "CR", "DR", "NEFT", "RTGS", "IMPS", "TRANSFER", "TRFR", "BY", "TO", "FROM", "VIA"):
        return False
        
    # If token is exactly a known bank suffix, it's probably not part of the name
    if token_up in BANK_BRANCH_SUFFIXES:
        return False
        
    return True

def _clean_name(name: str) -> str:
    """Sanitize extracted name by stripping bank-specific junk tokens."""
    if not name: return ""
    
    # 1. Normalize and strip common prefixes
    name = re.sub(r"^(?:UPI[/-]|NEFT[/-]|RTGS[/-]|IMPS[/-]|BY\s+|TO\s+|FROM\s+)", "", name, flags=re.IGNORECASE).strip()
    
    # 2. Tokenize and filter
    tokens = re.split(r'[/ \-]', name)
    clean_tokens = []
    for t in tokens:
        if not t: continue
        t_up = t.upper()
        
        # Skip if it's a known junk suffix
        if t_up in BANK_BRANCH_SUFFIXES:
            continue
            
        # Skip purely numeric or very short noise
        if t.isdigit() or (len(t) == 1 and not t.isalpha()):
            continue
            
        clean_tokens.append(t)
    
    # 3. Final polish
    cleaned = " ".join(clean_tokens).strip()
    # Remove trailing/leading special chars
    cleaned = re.sub(r"^[./ \-]+|[./ \-]+$", "", cleaned)
    return cleaned

def extract_upi_vpa(text: str) -> Optional[str]:
    """Extract and validate UPI VPA from narration."""
    if not text: return None
    match = VPA_PATTERN.search(text)
    if match:
        return match.group(0).lower()
    return None

def extract_mobile(text: str) -> Optional[str]:
    """Extract 10-digit Indian mobile number."""
    if not text: return None
    match = MOBILE_PATTERN.search(text)
    if match:
        return match.group(1)
    return None

def _is_valid_vpa(vpa: Optional[str]) -> bool:
    if not vpa or not isinstance(vpa, str): return False
    return "@" in vpa and bool(VPA_PATTERN.match(vpa))

def _is_valid_name(s: Optional[str]) -> bool:
    """Return True if s is a plausible counterparty / merchant name."""
    if not s or not isinstance(s, str): return False
    s = s.strip()
    if not s or len(s) < 3: return False
    
    lower_s = s.lower()
    if any(x in lower_s for x in ("none", "n/a", "null", "unknown", "sender", "receiver", "self", "other")):
        return False
        
    if _DATE_ARTIFACT_RE.match(s):
        return False
        
    if re.match(r"^[\d\s/\-]+$", s):  # pure digits / slashes
        return False
        
    return True

def _is_valid_acct(acct: Optional[str]) -> bool:
    if not acct or not isinstance(acct, str): return False
    # Standard Indian bank account lengths 9-18
    return acct.isdigit() and 9 <= len(acct) <= 18


# ──────────────────────────────────────────────────────────────
# Public API: structured description parser
# ──────────────────────────────────────────────────────────────

def parse_description_structured(description: str, debit: float = 0, credit: float = 0) -> Dict[str, Any]:
    """
    Master parser for Indian bank narrations.

    Returns a dict with:
        transaction_type  – str  (UPI_P2P, NEFT, …)
        payment_mode      – str  (UPI / NEFT / RTGS / IMPS / ATM / POS / CHEQUE / GOVT / CASH)
        direction         – str  (CR / DR)
        upi_vpa           – str | None
        counterparty      – str | None   (human / merchant name)
        counterparty_acct – str | None   (account number if visible)
        ifsc_code         – str | None
        utr               – str | None
        rrn               – str | None
    """
    result: Dict[str, Any] = {
        "transaction_type": "UNKNOWN",
        "payment_mode": None,
        "direction": "DR" if debit > 0 else ("CR" if credit > 0 else None),
        "upi_vpa": None,
        "counterparty": None,
        "counterparty_acct": None,
        "ifsc_code": None,
        "utr": None,
        "rrn": None,
        "mobile_number": None,
    }

    if not description:
        return result

    # ── 0. Normalize whitespace/newlines before anything else
    # This prevents multi-line SBI narrations from breaking regex bounds
    description = description.replace("\n", " ")

    # ── 1. Strip repeated date prefixes
    clean = _strip_date_prefixes(description)
    up = clean.upper()

    # ── 2. Direction detection from embedded CR/DR tokens
    #        e.g.  UPI/CR/533...  or  UPI/DR/533...
    dir_match = re.search(r"UPI/(CR|DR)/", clean, re.IGNORECASE)
    if not dir_match:
        # Also check for "-CR-" or "-DR-" formats in some banks
        dir_match = re.search(r"-(CR|DR)-", clean, re.IGNORECASE)

    if dir_match:
        d = dir_match.group(1).upper()
        result["direction"] = d
        # Infer debit/credit from direction when caller didn't supply them
        if debit == 0 and credit == 0:
            if d == "CR":
                credit = 1.0  # placeholder so categorization logic works
            else:
                debit = 1.0
    
    # NEW: Safety fallback if regex didn't find CR/DR in text but we have non-zero amounts
    if not result["direction"]:
        if debit > 0: result["direction"] = "DR"
        elif credit > 0: result["direction"] = "CR"

    # ── 3. Payment rail / mode detection
    txn_type = categorize_transaction(clean, debit, credit)
    result["transaction_type"] = txn_type.value

    mode_map = {
        "UPI_P2P": "UPI", "UPI_P2M": "UPI",
        "NEFT": "NEFT", "RTGS": "RTGS", "IMPS": "IMPS",
        "ATM": "ATM", "CASH_WITHDRAWAL": "ATM", "CASH_DEPOSIT": "CASH",
        "POS": "POS", "EMI": "EMI",
        "GOVERNMENT": "GOVT", "WALLET": "WALLET",
        "CHEQUE": "CHEQUE", "INTEREST": "INTEREST", "CHARGES": "CHARGES",
    }
    result["payment_mode"] = mode_map.get(txn_type.value, txn_type.value)

    # ── 4. VPA extraction
    result["upi_vpa"] = extract_upi_vpa(clean)

    # ── 5. UTR / RRN extraction
    result["utr"] = extract_utr(clean)
    result["rrn"] = extract_rrn(clean)

    # ── 6. IFSC extraction
    ifsc_m = IFSC_PATTERN.search(clean)
    if ifsc_m:
        result["ifsc_code"] = ifsc_m.group(1).upper()

    # ── 7. Mobile extraction
    mob_m = MOBILE_PATTERN.search(clean)
    if mob_m:
        result["mobile_number"] = mob_m.group(1)

    # ── 8. Identity extraction (Deep)
    ident = _extract_structured_identity(clean, txn_type.value)
    result["counterparty"] = ident["name"]
    result["counterparty_acct"] = ident["acct"]
    if ident["vpa"]: result["upi_vpa"] = ident["vpa"]
    if ident["mob"]: result["mobile_number"] = ident["mob"]

    return result


def _extract_structured_identity(clean: str, txn_type: str) -> Dict[str, Any]:
    """
    Deep extraction for Indian Bank specific structures.
    Uses a priority-based approach:
    1. Extract obvious entities (VPA, Mobile, IFSC, UTR).
    2. Remove them from string to reduce noise.
    3. Look for name in remaining text using bank-specific prefixes or fallback stitching.
    """
    res = {"name": None, "acct": None, "vpa": None, "mob": None}
    working_text = clean
    
    # 1. Extract VPA (Priority 1)
    vpa = extract_upi_vpa(working_text)
    if vpa:
        res["vpa"] = vpa
        # Remove VPA from working text to prevent it being caught as a name
        working_text = working_text.replace(vpa, " ").replace(vpa.upper(), " ")

    # 2. Extract Mobile
    mob = extract_mobile(working_text)
    if mob:
        res["mob"] = mob
        working_text = working_text.replace(mob, " ")

    # 3. Extract IFSC
    ifsc_m = IFSC_PATTERN.search(working_text)
    if ifsc_m:
        ifsc = ifsc_m.group(1)
        working_text = working_text.replace(ifsc, " ")

    # 4. Extract UTR/RRN (to avoid them being caught as names)
    utr = extract_utr(working_text)
    if utr:
        working_text = working_text.replace(utr, " ")

    # 5. Extract Account Number (if not already found)
    acct_m = ACCT_PATTERN.search(working_text)
    if acct_m:
        res["acct"] = acct_m.group(1)
        working_text = working_text.replace(res["acct"], " ")

    # 6. Name Extraction - Priority 1: Explicit Bank Prefixes
    up = working_text.upper()
    
    # HDFC / Generic UPI-NAME
    hdfc_m = re.search(r"UPI[/-]([A-Z\s]{3,30})(?:[/\-]|@|$)", working_text, re.IGNORECASE)
    if hdfc_m:
        candidate = _clean_name(hdfc_m.group(1))
        if _is_valid_name(candidate):
            res["name"] = candidate

    # TRANSFER FROM / TO / BY TRANSFER
    if not res["name"]:
        # Try finding name between TRANSFER FROM and end/account/vpa
        trans_m = re.search(r"(?:TRANSFER FROM|TRFR FROM|BY TRANSFER|TRANSFER TO|TRFR TO|TO TRANSFER|BY TRFR)\s+([A-Z\s]{3,30})(?:[/\-]|@|$)", working_text, re.IGNORECASE)
        if trans_m:
            candidate = _clean_name(trans_m.group(1))
            if _is_valid_name(candidate):
                res["name"] = candidate

    # 7. Fallback: Token stitching (last resort)
    if not res["name"]:
        # Remove common bank jargon that confuses name stitching
        temp_text = re.sub(r'\b(?:UPI|CR|DR|NEFT|RTGS|IMPS|TRANSFER|TRFR|PAYMENT|FROM|TO|BY|BY\s+TRANSFER|TO\s+TRANSFER)\b', ' ', working_text, flags=re.IGNORECASE)
        tokens = [t.strip() for t in re.split(r'[/ \-]', temp_text) if t.strip()]
        
        name_parts = []
        for t in tokens:
            if _looks_like_name(t):
                name_parts.append(t)
                if len(name_parts) >= 3: break # Most Indian names are 2-3 words
            elif name_parts:
                break
        
        if name_parts:
            candidate = _clean_name(" ".join(name_parts))
            if _is_valid_name(candidate):
                res["name"] = candidate

    return res



def categorize_transaction(description: str, debit: float = 0, credit: float = 0) -> TransactionType:
    """Classify a transaction based on its description text."""
    if not description:
        return TransactionType.UNKNOWN

    clean = _strip_date_prefixes(description)

    # UPI Merchant (P2M) — checked BEFORE generic UPI (P2P)
    for pattern in PATTERNS[TransactionType.UPI_P2M]:
        if pattern.search(clean):
            return TransactionType.UPI_P2M

    for txn_type, patterns in PATTERNS.items():
        if txn_type == TransactionType.UPI_P2M:
            continue
        for pattern in patterns:
            if pattern.search(clean):
                if txn_type == TransactionType.ATM and credit > 0 and debit == 0:
                    return TransactionType.CASH_DEPOSIT
                return txn_type

    return TransactionType.UNKNOWN


def extract_transaction_metadata(description: str, debit: float = 0, credit: float = 0) -> dict:
    """Extract structured metadata — now delegates to parse_description_structured."""
    structured = parse_description_structured(description, debit, credit)
    return {
        "payment_rail": structured["payment_mode"],
        "merchant_name": structured["counterparty"],
        "ifsc_code": structured["ifsc_code"],
        "upi_vpa": structured["upi_vpa"],
        "utr": structured["utr"],
        "rrn": structured["rrn"],
        "counterparty": structured["counterparty"],
        "counterparty_acct": structured["counterparty_acct"],
        "direction": structured["direction"],
    }


def extract_upi_vpa(text: str) -> Optional[str]:
    """Extract a UPI Virtual Payment Address (e.g. user@okicici)."""
    if not text: return None
    
    # Use a pattern that avoids capturing preceding words connected by hyphens
    # handle@bank. handle usually doesn't have hyphens in many bank formats.
    # Domain usually doesn't have hyphens either, or stops at the first hyphen if followed by digits.
    m = re.search(r"\b([a-zA-Z0-9._+]{2,64}@[a-zA-Z0-9.]+)\b", text)
    if m:
        return m.group(1).lower()
        
    # Second pass: if hyphen is present, only take the part immediately before @
    m2 = re.search(r"([a-zA-Z0-9.\-_+]+@[a-zA-Z0-9.\-_]+)", text)
    if m2:
        vpa = m2.group(1).lower()
        # If it looks like name-vpa@bank-rrn, trim it
        parts = re.split(r'[-/]', vpa)
        for p in parts:
            if "@" in p:
                return p.strip()
        return vpa
        
    return None
                
    # Fallback for formats like UPI/CR/123/name/bank/vpa@bank
    m = re.search(r"([a-z0-9.\-_+]+@[a-z0-9.\-]+)", text, re.IGNORECASE)
    if m:
        vpa = m.group(1).lower()
        return re.sub(r'^[^a-z0-9]+|[^a-z0-9]+$', '', vpa)
        
    return None


def extract_utr(text: str) -> Optional[str]:
    """Extract standard UTR/Reference ID."""
    if not text: return None
    
    m = UTR_PATTERN.search(text)
    if m:
        return m.group(1)
        
    # NEFT format N123456789...
    neft_m = re.search(r"\b([NRP]\d{10,20})\b", text)
    if neft_m:
        return neft_m.group(1).upper()
        
    return None


def extract_rrn(description: str) -> Optional[str]:
    """Extract RRN (Retrieval Reference Number) from description."""
    match = re.search(r"(?:RRNO|RRN)[:\s]*(\d{12})", description, re.IGNORECASE)
    if match:
        return match.group(1)
    return None


def extract_counterparty(description: str) -> Optional[str]:
    """Extract counterparty name — now delegates to the structured parser."""
    if not description:
        return None
    ident = _extract_structured_identity(_strip_date_prefixes(description), "OTHER")
    name = ident.get("name")
    # Fallback: last-resort keyword scan if structured parse returns nothing
    if not name:
        name = _counterparty_last_resort(_strip_date_prefixes(description))
    return name


def _counterparty_last_resort(clean: str) -> Optional[str]:
    """Fallback: extract a rough name when classification produces no result."""
    up = clean.upper()
    # Transfer patterns
    for pat in [
        r"BY TRANSFER FROM\s+([A-Za-z][\w\s]{2,30})",
        r"TRANSFER (?:TO|FROM)\s+([A-Za-z][\w\s]{2,30})",
        r"TRFR (?:TO|FROM)\s+([A-Za-z][\w\s]{2,30})",
    ]:
        m = re.search(pat, clean, re.IGNORECASE)
        if m:
            candidate = m.group(1).strip()
            candidate = re.split(r"\s{0,2}\d{5,}", candidate)[0].strip()
            if _looks_like_name(candidate):
                return candidate
    # "TO <NAME>" / "FROM <NAME>"
    m = re.match(r"^(?:TO|FROM)\s+([A-Za-z][A-Za-z\s]{2,})", clean, re.IGNORECASE)
    if m:
        candidate = m.group(1).strip()
        candidate = re.split(r"\s{0,2}\d{5,}", candidate)[0].strip()
        if _looks_like_name(candidate):
            return candidate
    # First word(s) if they look like a name
    words = clean.split()
    if words and _looks_like_name(words[0]) and words[0].upper() not in (
        "CASH", "ATM", "INTEREST", "CHARGES", "TAX", "TDS", "UPI", "NEFT", "RTGS", "IMPS"
    ):
        return " ".join(words[:min(3, len(words))])
    return None


# ──────────────────────────────────────────────────────────────
# Validation helpers (used to sanitize cached / stale values)
# ──────────────────────────────────────────────────────────────

_DATE_ARTIFACT_RE = re.compile(
    r"^\s*(?:"
    r"\d{4}\s*\d{2}|"           # "2025 02" or "202502"
    r"\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}|"  # dd/mm/yyyy
    r"\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4}"  # dd Mon yyyy
    r")\s*$",
    re.IGNORECASE
)



def _looks_like_acct(s: str) -> bool:
    """True if token looks like a bank account (pure digits, 9-18 len)."""
    return s.isdigit() and 9 <= len(s) <= 18


def categorize_transactions(transactions: list[dict]) -> list[dict]:
    """
    Categorize + enrich a list of normalized transactions.

    Strategy:
      1. Always run the structured parser on the description.
      2. For Gemini-enriched fields (ai_* prefix), those take highest priority.
      3. For regex-derived fields, VALIDATE existing value first:
         - If existing value is a date artifact / "None" string / empty → replace with fresh parse.
         - If existing value passes validation → keep it (may be a previous-upload manual correction).
      4. Payment-infrastructure fields (mode, UTR, IFSC) — always overwrite with fresh data.
    """
    for txn in transactions:
        desc = txn.get("description", "")
        debit  = txn.get("debit", 0)  or 0
        credit = txn.get("credit", 0) or 0

        # ── 1. Structured parse
        structured = parse_description_structured(desc, debit, credit)

        # ── 1.5. Nim AI Cross-Verification Fallback
        # Trigger if UNKNOWN, or if it's a high-value transfer missing core identity fields.
        needs_ai = False
        if structured["transaction_type"] == "UNKNOWN" and len(desc.strip()) > 5:
            needs_ai = True
        elif (debit > 5000 or credit > 5000) and not structured.get("upi_vpa") and not structured.get("counterparty_acct"):
            needs_ai = True

        if needs_ai:
            import logging
            logging.getLogger(__name__).info(f"Regex insufficient for '{desc[:30]}...', invoking Nim cross-verification.")
            ai_data = ai_parse_narration(desc)
            
            # Only merge if AI has high confidence or it's our only hope
            if ai_data.get("confidence_score", 1.0) > 0.7:
                if ai_data.get("payment_rail") and ai_data["payment_rail"] != "UNKNOWN":
                    structured["transaction_type"] = ai_data["payment_rail"]
                    structured["payment_mode"] = ai_data["payment_rail"]
                if ai_data.get("counterparty_name") and not structured["counterparty"]:
                    structured["counterparty"] = ai_data["counterparty_name"]
                if ai_data.get("upi_vpa") and not structured["upi_vpa"]:
                    structured["upi_vpa"] = ai_data["upi_vpa"]
                if ai_data.get("utr_number") and not structured["utr"]:
                    structured["utr"] = ai_data["utr_number"]
                if ai_data.get("rrn") and not structured["rrn"]:
                    structured["rrn"] = ai_data["rrn"]
                if ai_data.get("mobile_number") and not structured["mobile_number"]:
                    structured["mobile_number"] = ai_data["mobile_number"]
                if "merchant" in str(ai_data.get("counterparty_type", "")).lower():
                    structured["is_merchant"] = True

        # ── 2. Transaction type  (overwrite UNKNOWN / OTHER / missing)
        existing_type = txn.get("transaction_type", "") or ""
        if existing_type in ("", "UNKNOWN", "OTHER"):
            txn["transaction_type"] = structured["transaction_type"]
        
        # ── 2.5 Merchant Detection
        if txn["transaction_type"] == TransactionType.UPI_P2M or structured.get("is_merchant"):
            txn["counterparty_type"] = "MERCHANT"
        else:
            txn["counterparty_type"] = "INDIVIDUAL"

        # ── 3. Infrastructure fields — always use fresh parse
        txn["payment_mode"] = structured["payment_mode"] or txn.get("payment_mode")
        txn["payment_rail"] = structured["payment_mode"] or txn.get("payment_rail")
        txn["ifsc_code"]    = structured["ifsc_code"]    or txn.get("ifsc_code")
        txn["utr"]          = structured["utr"]          or txn.get("utr")
        txn["rrn"]          = structured["rrn"]          or txn.get("rrn")
        txn["mobile_number"]= structured.get("mobile_number") or txn.get("mobile_number")
        if not txn.get("direction"):
            txn["direction"] = structured["direction"]

        # ── 4. Identity fields — Gemini (ai_*) > fresh parse > valid existing
        ai_vpa  = txn.get("ai_vpa")          or txn.get("ai_counterparty_vpa")
        ai_cp   = txn.get("ai_counterparty") or txn.get("ai_counterparty_name")
        ai_acct = txn.get("ai_counterparty_acct")

        # UPI VPA
        existing_vpa = txn.get("upi_vpa")
        txn["upi_vpa"] = (ai_vpa if _is_valid_vpa(ai_vpa) else None) or structured["upi_vpa"] or (
            existing_vpa if _is_valid_vpa(existing_vpa) else None
        )

        # Counterparty name
        existing_cp = txn.get("counterparty")
        txn["counterparty"] = (ai_cp if _is_valid_name(ai_cp) else None) or structured["counterparty"] or (
            existing_cp if _is_valid_name(existing_cp) else None
        )

        # Counterparty account
        existing_acct = txn.get("counterparty_acct")
        txn["counterparty_acct"] = (ai_acct if _is_valid_acct(ai_acct) else None) or structured["counterparty_acct"] or (
            existing_acct if _is_valid_acct(existing_acct) else None
        )

        # Merchant name (alias for counterparty)
        txn["merchant_name"] = txn["counterparty"] or txn.get("merchant_name")

        # ── 5. Seed Sender/Receiver for UI (if not set by Gemini)
        is_dr = txn.get("direction") == "DR"
        if not txn.get("sender_name"):
            txn["sender_name"] = "Self" if is_dr else txn["counterparty"]
        if not txn.get("receiver_name"):
            txn["receiver_name"] = txn["counterparty"] if is_dr else "Self"
        
        if not txn.get("sender_upi") and not is_dr:
            txn["sender_upi"] = txn["upi_vpa"]
        if not txn.get("receiver_upi") and is_dr:
            txn["receiver_upi"] = txn["upi_vpa"]
            
        # UI convenience fields for Detail Card
        txn["vpa"] = txn.get("upi_vpa")
        txn["mobile"] = txn.get("mobile_number")

        # ── 6. Self-transfer detection
        is_self = False
        upper_desc = desc.upper()
        if any(kw in upper_desc for kw in ["SELF", "OWN A/C", "S/O", "TRFR TO SELF", "TRANSFER TO SELF"]):
            is_self = True
        elif txn.get("counterparty") and str(txn.get("counterparty")).upper() == "SELF":
            is_self = True
        elif txn.get("ai_category") == "Transfer to Self":
            is_self = True
            
        txn["is_self_transfer"] = is_self
        
        # ── 7. Internal Transfer Risk Calibration
        if txn.get("transaction_type") == TransactionType.DEP_TFR:
            if not txn.get("ai_risk") or txn.get("ai_risk") == "NONE":
                txn["ai_risk"] = "LOW"
            if not txn.get("ai_category"):
                txn["ai_category"] = "Internal Transfer"
            if not txn.get("ai_purpose"):
                txn["ai_purpose"] = "Movement of funds between own accounts / internal bank transfer"

    return transactions
