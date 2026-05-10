# FraudFindr — Product Requirements Document (Build-Ready)

> **Product Requirements Document · Build-Ready**
> Complete specification to build the full FraudFindr financial forensics platform in a single implementation prompt — covering all data schemas, component specs, parser logic, anomaly algorithms, UI states, and API contracts.

**Tags:** SBI + HDFC Parsers · Gemini AI Integration · 15+ Anomaly Detectors · Fund Trail Graph · Cross-Statement Mode · LEA Court Reports · React + FastAPI + PostgreSQL

---

## Table of Contents

- [Section 00 — System Overview](#section-00--system-overview)
- [Section 01 — Data Schemas](#section-01--data-schemas)
- [Module 01 — Statement Upload](#module-01--statement-upload)
- [Module 02 — Parser: SBI & HDFC](#module-02--parser-sbi--hdfc)
- [Module 03 — Normaliser & Transaction Table](#module-03--normaliser--transaction-table)
- [Module 04 — Account Analytics](#module-04--account-analytics)
- [Module 05 — Transactions Page](#module-05--transactions-page)
- [Module 06 — Fund Trail Graph](#module-06--fund-trail-graph)
- [Module 07 — Anomaly Detection Engine](#module-07--anomaly-detection-engine)
- [Module 08 — Report Generation](#module-08--report-generation)
- [Module 09 — Cross-Statement Mode](#module-09--cross-statement-mode)
- [Section 10 — Synthetic Data Spec](#section-10--synthetic-data-spec)
- [Section 11 — Gemini API Spec](#section-11--gemini-api-spec)
- [Section 12 — Tech Stack & Routes](#section-12--tech-stack--routes)
- [Section 13 — Single-Prompt Build Guide](#section-13--single-prompt-build-guide)

---

## Section 00 — System Overview

FraudFindr is a React + FastAPI web application for Indian LEA financial crime investigation. It ingests SBI and HDFC bank statements (PDF/CSV), parses and normalises transactions, runs 15+ anomaly detections, visualises fund trails, and generates court-admissible reports.

### Two Investigation Modes

**🔍 Individual Mode** (`SINGLE_ACCOUNT` · Default)

One bank statement uploaded and analysed in isolation. All 8 modules run on transactions from that single account. Fund trail graph shows subject account as root node + all counterparties as child nodes. Anomaly detection runs within-statement only.

**🕸️ Cross-Statement Mode** (`MULTI_ACCOUNT` · Case-level)

Up to 20 statements loaded per case. Shared entity detection, cross-account fund flow graph, coordinated timing detection, amount-matching across accounts, and unified case report. Mode is selected at case creation and cannot be changed mid-case without reset.

### Application Routes

| Route | Page/Component | Mode |
|---|---|---|
| `/` | LandingPage — mode selector + case list | Both |
| `/case/new` | NewCase — mode selection + upload | Both |
| `/case/:caseId` | CaseDashboard — overview | Both |
| `/case/:caseId/analytics` | AccountAnalytics | Both (adapted) |
| `/case/:caseId/transactions` | TransactionsPage | Both (adapted) |
| `/case/:caseId/fund-trail` | FundTrailGraph | Both (merged/split) |
| `/case/:caseId/anomaly` | AnomalyDashboard | Both (adapted) |
| `/case/:caseId/report` | ReportBuilder | Both |
| `/case/:caseId/statement/:sid` | IndividualStatementView (within Cross mode) | Cross only |

---

## Section 01 — Data Schemas

These TypeScript interfaces define ALL data structures. The backend returns JSON matching these types. Frontend reads them verbatim.

### Core Types

```typescript
// types/index.ts — Complete Type Definitions

// ── CASE ──────────────────────────────────────────
interface Case {
  id: string;                    // UUID
  name: string;                  // "Vaibhav Tripathi Case"
  mode: 'INDIVIDUAL' | 'CROSS';
  created_at: string;            // ISO datetime
  officer_name: string;
  officer_id: string;
  agency: string;               // "CBI" | "FIU" | "Cyber Cell" | "ED" | "I4C" | "Other"
  fir_number?: string;
  case_type: string;            // "CYBER_FRAUD" | "HAWALA" | "PMLA" | "TERROR" | "DRUG" | "OTHER"
  statements: Statement[];
  metadata?: CaseMetadata;
  overall_risk_score?: number;  // 0–100, set after anomaly run
}

// ── STATEMENT ─────────────────────────────────────
interface Statement {
  id: string;                    // UUID
  case_id: string;
  label: string;               // "Accused Account" | "Mule-1" | user-set
  bank: 'SBI' | 'HDFC' | 'UNKNOWN';
  file_name: string;
  file_sha256: string;         // for 65B certificate
  file_size_bytes: number;
  upload_timestamp: string;
  page_count: number;
  parse_status: 'PENDING' | 'PARSING' | 'ENRICHING' | 'DONE' | 'ERROR';
  account_meta: AccountMeta;
  transactions: Transaction[];
  statement_summary: StatementSummary;
}

// ── ACCOUNT META ──────────────────────────────────
interface AccountMeta {
  // Holder
  holder_name: string;
  holder_salutation?: string;   // "MR" | "MRS" | "MS"
  holder_email?: string;
  holder_address?: string;
  holder_city?: string;
  holder_state?: string;
  holder_phone?: string;
  joint_holders?: string[];
  nomination?: string;
  guardian_so?: string;        // S/O field from SBI
  // Account
  account_number: string;
  account_type?: string;       // "SAVINGS - RESIDENTS(113)"
  account_status?: string;     // "Regular" | "OPEN"
  account_open_date?: string;
  currency: string;            // "INR"
  od_limit?: number;
  monthly_avg_balance?: number;
  clear_balance?: number;
  interest_rate?: string;
  drawing_power?: number;
  lien?: number;
  // Bank
  bank_name: string;
  branch_name: string;
  branch_code?: string;
  branch_address?: string;
  branch_email?: string;
  branch_phone?: string;
  ifsc: string;
  micr?: string;
  rtgs_neft_ifsc?: string;
  cust_id?: string;
  cif_number?: string;
  ckycr_number?: string;
  product?: string;           // "PRIME POTENTIAL" | "Savings Account"
  // Statement period
  statement_from: string;
  statement_to: string;
  statement_date?: string;
  // AI-generated
  ai_bank_name?: string;      // Gemini resolved from IFSC
  ai_account_overview?: string; // 600-word Gemini narrative
  ai_occupation_inference?: string;
  ai_income_sources?: string[];
  ai_risk_posture?: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
}

// ── TRANSACTION ───────────────────────────────────
interface Transaction {
  id: string;                    // UUID
  statement_id: string;
  case_id: string;
  row_index: number;            // original row order
  // Dates
  value_date: string;           // YYYY-MM-DD
  post_date?: string;           // YYYY-MM-DD (SBI only)
  // Amount
  debit?: number;               // null if credit
  credit?: number;              // null if debit
  balance: number;
  direction: 'DEBIT' | 'CREDIT';
  amount: number;               // always positive
  // Raw
  raw_narration: string;
  chq_ref_no?: string;         // Chq/Ref from HDFC
  // Parsed UPI fields
  txn_type: 'UPI_CR' | 'UPI_DR' | 'ATM_WDL' | 'NEFT' | 'IMPS' | 'RTGS' | 'INTEREST' | 'AUTODEBIT' | 'CHEQUE' | 'DEP_TFR' | 'WDL_TFR' | 'OTHER';
  utr_ref?: string;            // UTR number from narration
  // Counterparty (raw extracted)
  counterparty_name_raw?: string;
  counterparty_upi_raw?: string;
  counterparty_ifsc_raw?: string;
  atm_location?: string;      // for ATM_WDL type
  // AI-enriched (Gemini)
  ai_counterparty_name?: string;  // cleaned name
  ai_counterparty_type?: 'INDIVIDUAL' | 'MERCHANT' | 'GOVERNMENT' | 'BANK' | 'CRYPTO' | 'GAMBLING' | 'UNKNOWN';
  ai_counterparty_bank?: string;  // from IFSC
  ai_category?: string;        // "Food & Dining" | "Rent" | "Salary" etc.
  ai_intent_tags?: string[];  // ["SIP investment","suspicious","rent"]
  ai_risk_flag?: 'NONE' | 'LOW' | 'MEDIUM' | 'HIGH';
  ai_risk_reason?: string;
  ai_purpose?: string;        // human-readable purpose
  // Investigator
  is_suspicious: boolean;      // default false
  investigator_note?: string;
  annotated_at?: string;
  included_in_report: boolean;
  // Anomaly
  anomaly_flags: AnomalyFlag[];
  anomaly_score: number;       // sum of contributing anomaly scores, 0–100
  // Cross-statement
  cross_statement_links?: CrossLink[];
}

// ── ANOMALY FLAG (per transaction) ────────────────
interface AnomalyFlag {
  anomaly_id: string;          // "ANM-RFPT"
  score_contribution: number;  // this txn's contribution to that anomaly score
  reason: string;              // one-line reason
}

// ── CROSS LINK ────────────────────────────────────
interface CrossLink {
  linked_statement_id: string;
  linked_txn_id: string;
  link_type: 'SAME_ENTITY' | 'AMOUNT_MATCH' | 'TIMING_MATCH';
  confidence: number;          // 0–1
}

// ── STATEMENT SUMMARY ─────────────────────────────
interface StatementSummary {
  opening_balance?: number;
  closing_balance: number;
  total_debits: number;
  total_credits: number;
  dr_count: number;
  cr_count: number;
  period_from: string;
  period_to: string;
}

// ── ENTITY (Fund Trail Node) ──────────────────────
interface Entity {
  entity_id: string;           // derived: sha256(upi_id || name)
  canonical_name: string;
  upi_ids: string[];           // all UPI IDs mapped to this entity
  ifsc?: string;
  bank?: string;
  entity_type: 'SUBJECT' | 'INDIVIDUAL' | 'MERCHANT' | 'ATM' | 'GOVERNMENT' | 'CRYPTO' | 'GAMBLING' | 'UNKNOWN';
  total_received: number;
  total_sent: number;
  txn_count: number;
  is_suspicious: boolean;
  appears_in_statements: string[]; // statement IDs
}

// ── ANOMALY RESULT (statement-level) ─────────────
interface AnomalyResult {
  anomaly_id: string;          // "ANM-RFPT"
  name: string;
  score: number;               // 0–100
  confidence: 'LOW' | 'MEDIUM' | 'HIGH';
  triggered: boolean;
  forensic_explanation: string; // 2–4 sentences for LEA officers
  regulatory_reference: string; // "PMLA S.3 placement phase"
  proof_txn_ids: string[];     // transaction IDs that triggered this
  details: Record<string, any>; // anomaly-specific metrics
}

// ── CASE METADATA (optional pre-processing input) ─
interface CaseMetadata {
  subject_occupation?: string;
  subject_known_associates?: string[];
  geographic_region?: string;
  investigation_period_from?: string;
  investigation_period_to?: string;
  case_notes?: string;
}
```

---

## Module 01 — Statement Upload

The upload page is the entry point for both modes. It must handle PDF decryption client-side, auto-detect bank format, collect optional metadata, and hash files for evidence integrity.

> **⚠️ Critical Requirement:** PDF password decryption MUST happen entirely client-side using `pdf-lib` or `PDF.js`. The encrypted file bytes must never reach the server. Only the extracted plain text is sent to the backend parser API.

### Upload Page UI Spec

| UI Element | Spec | Priority |
|---|---|---|
| Mode Selector | Two large cards: "Individual Investigation" and "Cross-Statement Case". Card has icon, title, subtitle. Selected card gets red border. Default: Individual. | P1 |
| Drop Zone | Full-width dashed border drop zone. Accepts PDF + CSV. Shows file type icons. Drag text: "Drop SBI or HDFC bank statements here". Multi-file in Cross mode. | P1 |
| File Preview List | Each uploaded file shows: filename, size, detected bank (SBI/HDFC badge), parse status spinner, label input (Cross mode), remove button. | P1 |
| Password Field | Appears below each file card ONLY if PDF is detected as encrypted. Shows: 🔒 icon + "This PDF is password-protected. Enter password:" + input[type=password] + eye toggle + "Unlock" button. Max 5 attempts then lockout. | P1 |
| SHA-256 Display | After file load, show truncated hash (first 16 chars + ...) in mono font. Tooltip shows full hash. Labelled "Evidence Hash (SHA-256)". | P1 |
| Case Metadata Form | Collapsible section "Enhance Detection Accuracy (Optional)": Officer Name*, Officer ID*, Agency* (dropdown), FIR Number, Case Type (dropdown), Subject Occupation, Known Associates (tag input), Geographic Region, Investigation Period (date range). | P2 |
| Process Button | Large "Begin Analysis →" CTA. Disabled until at least one file is successfully unlocked. Shows progress: "Parsing... Page 2 of 13". | P1 |

### Client-Side File Processing Logic

```typescript
// upload.service.ts

async function processFile(file: File, password?: string): Promise<ProcessedFile> {
  // 1. Hash the raw file BEFORE decryption
  const hash = await sha256File(file);

  // 2. Detect if encrypted
  const isLocked = await isPDFEncrypted(file);
  
  // 3. Decrypt if needed
  let pdfBytes = await file.arrayBuffer();
  if (isLocked && password) {
    // Use pdf-lib: PDFDocument.load(bytes, { password })
    pdfBytes = await decryptPDF(pdfBytes, password);
  }

  // 4. Extract text using PDF.js
  const pages = await extractPDFText(pdfBytes);

  // 5. Detect bank from header text
  const bank = detectBank(pages[0]);
  // detectBank: looks for "HDFC BANK" or "State Bank of India" in first 500 chars

  return { hash, pages, bank, page_count: pages.length };
}

function detectBank(firstPage: string): 'SBI' | 'HDFC' | 'UNKNOWN' {
  if (/HDFC BANK/i.test(firstPage)) return 'HDFC';
  if (/State Bank of India/i.test(firstPage)) return 'SBI';
  return 'UNKNOWN';
}
```

---

## Module 02 — Parser: SBI & HDFC

Two deterministic regex-based parsers run on the raw PDF text. They produce a `ParsedStatement` JSON. Then the Gemini enrichment pipeline augments each transaction with AI-resolved fields.

### SBI Parser — Regex Patterns

```typescript
// parser/sbi.parser.ts

// ── ACCOUNT META PATTERNS ─────────────────────────
const SBI_PATTERNS = {
  holder_name:    /(?:Mr\.|Mrs\.|Ms\.)\s+([A-Z ]+?)(?=\n)/,
  email:          /([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})/,
  account_number: /Account Number\s*:\s*(\d{11,18})/,
  ifsc:           /IFSC Code\s*:\s*(SBIN\d{7})/,
  cif:            /CIF Number\s*:\s*(\d+)/,
  ckycr:          /CKYCR Number\s*:\s*(\d+)/,
  micr:           /MICR Code\s*:\s*(\d+)/,
  branch_code:    /Branch Code\s*:\s*(\d+)/,
  branch_name:    /Branch Name\s*:\s*([A-Z]+)/,
  branch_phone:   /Branch Phone\s*:\s*(\d+)/,
  branch_email:   /Branch Email ID\s*:\s*([^\s]+)/,
  open_date:      /Account open Date\s*:\s*(\d{2}\/\d{2}\/\d{4})/,
  status:         /Account Status\s*:\s*(OPEN|CLOSED|FROZEN)/,
  mab:            /Monthly Avg Balance\s*:\s*([\d.]+)/,
  clear_balance:  /Clear Balance\s*:\s*([\d,]+\.?\d*)(CR|DR)?/,
  stmt_from:      /Statement From\s*:\s*(\d{2}-\d{2}-\d{4})/,
  stmt_to:        /to\s+(\d{2}-\d{2}-\d{4})/,
  guardian:       /S\/O:\s*([A-Za-z ]+?)(?:,|\n)/,

  // ── TRANSACTION ROW ──────────────────────────────
  // SBI row format: VALUE_DATE POST_DATE DETAIL REF DEBIT CREDIT BALANCE
  txn_row: /^(\d{2}\/\d{2}\/\d{4})\s+(\d{2}\/\d{2}\/\d{4})\s+([\s\S]+?)\s+-\s+([\d,]*\.?\d*)\s+([\d,]*\.?\d*)\s+([\d,]+\.\d{2})\s*$/gm,

  // SBI narration UPI format:
  // UPI/CR/533649858252/Akhil Ya/NESF/9671009506/UPI
  upi_cr:     /UPI\/CR\/(\d+)\/(.+?)\/([A-Z]{4})\/([0-9@.a-z]+)\/(.+)/i,
  upi_dr:     /UPI\/DR\/(\d+)\/(.+?)\/([A-Z]{4})\/([0-9@.a-z]+)\/(.+)/i,
  atm_wdl:    /ATM WDL\s+ATM CASH\s+(\d+)\s+\+?(.+)/,
  interest:   /INTEREST CREDIT/,
  autope:     /AUTOPE/,

  // Statement summary
  summary:    /(\d+\.?\d*CR?)\s+(\d+)\s+(\d+)\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2}CR?)/,
};

// ── HDFC PATTERNS ────────────────────────────────
const HDFC_PATTERNS = {
  account_number: /Account No\s*:\s*(\d{14})\s+(PRIME POTENTIAL|SAVINGS)?/,
  ifsc:           /RTGS\/NEFT IFSC:\s*(HDFC\d{7})/,
  branch_code:    /Branch Code\s*:\s*(\d+)/,
  open_date:      /A\/C Open Date\s*:\s*(\d{2}\/\d{2}\/\d{4})/,
  cust_id:        /Cust ID\s*:\s*(\d+)/,
  od_limit:       /OD Limit\s*:\s*([\d.]+)/,
  stmt_period:    /From\s*:\s*(\d{2}\/\d{2}\/\d{4})\s+To\s*:\s*(\d{2}\/\d{2}\/\d{4})/,

  // HDFC row: DATE NARRATION(multiline) REF VALUE_DT WITHDRAWAL DEPOSIT BALANCE
  // HDFC narration: UPI-VAIBHAV TRIPATHI-BALENDUMANITRIPATH I-3@OKSBI-SBIN0016538-107871348348-UPI
  upi_narr:   /UPI-(.+?)-(\S+@\S+)-(\S+)-(\d+)-(.+)/,
  
  // Opening balance from summary
  open_bal:   /Opening Balance\s+([\d,]+\.\d{2})/,
  summary:    /Dr Count\s+Cr Count\s+Debits\s+Credits\s+Closing Bal\s+([\d,]+\.\d{2})\s+(\d+)\s+(\d+)\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})/s,
};
```

### UPI Narration Decomposition

| Pattern | Example | Extracted Fields |
|---|---|---|
| SBI Credit | `UPI/CR/533649858252/Akhil Ya/NESF/9671009506/UPI` | utr=533649858252, name=Akhil Ya, ifsc=NESF, upi=9671009506 |
| SBI Debit | `UPI/DR/534375135330/Dominos/INDB/dominos.pa/UPIIn` | utr=534375135330, name=Dominos, ifsc=INDB, upi=dominos.pa |
| SBI ATM | `ATM WDL ATM CASH 535318008666 +DELHI ROHINI SEC 3 DELH` | ref=535318008666, location=DELHI ROHINI SEC 3 |
| HDFC UPI | `UPI-VAIBHAV TRIPATHI-BALENDUMANITRIPATH I-3@OKSBI-SBIN0016538-107871348348-UPI` | name=VAIBHAV TRIPATHI, upi=I-3@OKSBI, ifsc=SBIN0016538, ref=107871348348 |
| HDFC Zepto | `UPI-ZEPTO MARKETPLACE-ZEPTONOW-2.BDPG@HDFCBANK-HDFC0MERUPI-100927208186-ZEPTOKIRANA KART` | name=ZEPTO MARKETPLACE, upi=ZEPTONOW-2.BDPG@HDFCBANK, ref=100927208186 |
| HDFC IRCTC | `UPI-IRCTC WEB UPI-PAYTM-651536@PTYBL-YESB0PTMUPI-518701817875-UPI` | name=IRCTC WEB UPI, upi=PAYTM-651536@PTYBL, ifsc=YESB0PTMUPI |

> **⚠️ Parser Edge Cases:**
> - HDFC narrations wrap across multiple lines — join all lines between two date rows as a single narration string before parsing
> - SBI page numbers appear between transaction rows — strip lines matching `/^Page no\. \d+$/`
> - HDFC opening balance is on Page 1 before the table — capture it separately, not from transaction rows
> - Amounts with comma separators: strip commas before parseFloat. Handle "CR" suffix for credits.
> - SBI ATM location extraction: everything after the reference number and optional "+" is the location string

---

## Module 03 — Normaliser & Transaction Table

The normaliser maps bank-specific parsed output into the canonical `Transaction` schema and renders a forensic-grade investigation table with expandable detail panels.

### Transaction Table — Column Spec

| Column | Field | Width | Sortable | Notes |
|---|---|---|---|---|
| Date | `value_date` | 100px | Yes | Toggle to post_date via header dropdown |
| Counterparty | `ai_counterparty_name` \|\| `counterparty_name_raw` | 200px | No | Bold name, muted UPI ID below in mono |
| Bank | `ai_counterparty_bank` | 80px | No | Short bank abbreviation badge |
| Type | `txn_type` | 90px | Yes | Color-coded pill: UPI_CR=green, UPI_DR=red, ATM=amber |
| Category | `ai_category` | 130px | Yes | Gemini category with emoji icon |
| Debit ₹ | `debit` | 110px | Yes | Right-aligned red text, blank if null |
| Credit ₹ | `credit` | 110px | Yes | Right-aligned green text, blank if null |
| Balance ₹ | `balance` | 110px | No | Right-aligned, muted |
| Risk | `ai_risk_flag` | 70px | Yes | Colored dot: NONE=gray, LOW=yellow, MED=orange, HIGH=red |
| ⚑ Flags | `anomaly_flags.length` | 60px | Yes | Count badge, red if >0 |

### Row States

- **Suspicious row:** red left border (3px), very light red background (#FFF5F5)
- **Annotated row:** 📎 paperclip icon in rightmost column
- **High anomaly:** amber left border if `anomaly_flags.length >= 2`
- **ATM row:** amber background tint, location shown in muted text below counterparty
- **Interest row:** green tint, "Interest Credit" label

### Transaction Detail Drawer

Clicking any row opens a right-side slide-over drawer (480px wide) with these sections stacked vertically:

- **Header:** date, direction badge (CREDIT/DEBIT), amount in large font (₹XX,XXX), balance after in small muted text
- **Narration Block:** two-column — "Raw Narration" (mono, original text) | "AI Cleaned" (plain text). Each copyable.
- **Entity Card:** name, UPI ID, bank, IFSC, entity type badge, "All transactions with this entity" count (link to filtered view)
- **AI Analysis:** Category chip, Intent Tags as chips, Risk Flag badge + risk_reason paragraph, AI Purpose sentence
- **Forensic Details:** UTR/ref number, value vs post date gap (if >0 show warning), txn velocity context ("5 other transactions within ±6 hours")
- **Anomaly Flags Section:** each triggered anomaly shows: ID + name, score contribution bar, one-line reason, "View full anomaly →" link
- **Cross-Statement Links** (if mode=CROSS): list of linked transactions in other statements with link_type badge
- **Actions Bar:** [Mark Suspicious ⚑] [Add Note ✏] [Include in Report 📋] [View in Graph 🕸] [Export Row ↓]

---

## Module 04 — Account Analytics

Full account profiling with pattern charts, Gemini narrative, and forensic artifact flags. In Cross-Statement mode shows per-account views plus a merged case overview.

### Dashboard Layout (Top-Down)

| Section | Content | Data Source |
|---|---|---|
| Account Profile Card | All AccountMeta fields in two-column grid. Bank logo. Holder name large. All IDs in mono. Copy buttons. | AccountMeta |
| Statement Summary Strip | 6 metric cards: Opening Balance, Closing Balance, Total Debits, Total Credits, Debit Count, Credit Count | StatementSummary |
| Gemini AI Overview | 800-word narrative in serif font. Expandable. Includes: occupation inference, income sources, key relationships, risk summary. Refresh button to regenerate. | Gemini API |
| Transaction Volume Chart | Bar chart: daily/weekly toggle. X=date, Y=amount. Two series: Credits (green), Debits (red). Recharts BarChart. | transactions[] |
| Balance Trend Chart | Area chart of closing balance over time. Highlight anomalous dips/spikes. Recharts AreaChart. | transactions[].balance |
| Category Breakdown | Donut chart: spending by ai_category. Click slice to filter transactions. Recharts PieChart. | ai_category |
| Hour-of-Day Heatmap | 24-column heatmap: transaction count per hour. Highlights off-hours clustering. | value_date (hour parsed from narration context) |
| Top Counterparties | Table: rank, name, UPI ID, bank, total sent, total received, txn count, risk badge. Clicking a row filters transactions page. | entities derived from transactions |
| Forensic Artifacts Panel | See below | Computed |

### Forensic Artifact Flags

Each artifact card shows: artifact name, severity badge, score (0–100), one-line summary. Clicking opens a modal with: full explanation, regulatory context, evidence transactions in standard table.

| ID | Name | Risk | Algorithm | Description |
|---|---|---|---|---|
| ART-ZMAB | Zero Monthly Avg Balance | CRITICAL | `MAB < 500 AND total_credits > 50000` | Classic mule account indicator. High flow, zero retention. Compute: average of all balance values. Flag if avg_balance < 500 INR despite total_credits > ₹50,000. |
| ART-CDVR | High Credit-Debit Velocity | CRITICAL | `cr_count / dr_count < 0.5 AND pass-through_rate > 0.8` | Credits closely followed by debits. Compute: for each credit, check if >= 80% of amount is debited within 48hrs. Pass-through rate = ratio of credits with matching debits. |
| ART-UGEO | Unusual Geographic ATM | HIGH | `ATM location != account_city` | ATM withdrawals in cities other than account registered city. Extract city from ATM narration string. Compare against holder_city from AccountMeta. |
| ART-CCON | Counterparty Concentration | HIGH | `top3_entities_value / total_value > 0.7` | Top 3 counterparties dominate >70% of total transaction value. Compute Herfindahl-Hirschman Index (HHI) on entity value shares. Flag if top-3 share > 0.7. |
| ART-AAVM | Account Age vs Volume | HIGH | `account_age_days < 365 AND monthly_vol > 100000` | New account with disproportionate transaction volume. Compute: days since account_open_date. If < 365 days AND total_credits > ₹1L, flag as new-account-high-volume. |
| ART-PLIN | Periodic Large Inflows | HIGH | `Credits with std_dev < 0.15 * mean AND count >= 3` | Regular large credits of similar amounts. Group credits above ₹5,000. Apply coefficient of variation (std/mean). If CV < 0.15 and count >= 3, flag as periodic structured inflows. |

---

## Module 05 — Transactions Page

The primary investigative workspace. Full normalised ledger with advanced filtering, bulk actions, and forensic annotations.

### Filter Panel Spec

| Filter | Type | Description |
|---|---|---|
| `dateRange` | DateRangePicker | Custom from/to. Quick presets: "Last 7 days", "Last 30 days", "Last 3 months", "Full statement period" |
| `amountMin / amountMax` | NumberInput | Filter by transaction amount. Currency-formatted. "Above ₹50,000" preset for threshold detection |
| `direction` | ToggleGroup | ALL / CREDITS ONLY / DEBITS ONLY |
| `txnType` | MultiSelect | UPI_CR, UPI_DR, ATM_WDL, NEFT, IMPS, RTGS, INTEREST, AUTODEBIT, CHEQUE |
| `counterpartySearch` | TextInput | Searches: ai_counterparty_name, counterparty_upi_raw, counterparty_name_raw. Instant filter. |
| `aiCategory` | MultiSelect | All Gemini categories present in statement. Dynamically populated. |
| `riskFlag` | MultiSelect | NONE, LOW, MEDIUM, HIGH |
| `anomalyType` | MultiSelect | List of all triggered anomaly IDs. Filter to txns with that flag. |
| `suspiciousOnly` | Toggle | Show only rows where is_suspicious=true |
| `fullTextSearch` | TextInput | Searches raw_narration + ai_category + counterparty fields. Debounced 300ms. |

### Bulk Actions Bar

Appears when any row is checkbox-selected: "N transactions selected" + [Mark All Suspicious] [Clear All Suspicious] [Add to Report] [Export Selected CSV]

---

## Module 06 — Fund Trail Graph

Network visualisation using Cytoscape.js. Subject account as root node. Every unique entity (deduplicated by UPI ID) as a node. Transactions as directed weighted edges.

### Graph Construction Algorithm

```typescript
// fund-trail.service.ts

function buildGraph(transactions: Transaction[], entities: Entity[]) {
  // NODES
  const nodes = entities.map(e => ({
    id: e.entity_id,
    label: e.canonical_name,
    upi: e.upi_ids.join(', '),
    bank: e.bank,
    type: e.entity_type,
    size: scaleLog(e.total_received + e.total_sent, 20, 80),
    color: NODE_COLORS[e.entity_type],   // see color map below
    is_suspicious: e.is_suspicious,
  }));

  // EDGES — aggregate multiple transactions between same pair
  const edgeMap = new Map<string, EdgeAgg>();
  for (const txn of transactions) {
    if (!txn.ai_counterparty_name) continue;
    const [src, dst] = txn.direction === 'DEBIT'
      ? [SUBJECT_ENTITY_ID, txn.entity_id]
      : [txn.entity_id, SUBJECT_ENTITY_ID];
    const key = `${src}→${dst}`;
    const agg = edgeMap.get(key) || { total: 0, count: 0, txns: [], suspicious_count: 0 };
    agg.total += txn.amount;
    agg.count++;
    agg.txns.push(txn.id);
    if (txn.is_suspicious) agg.suspicious_count++;
    edgeMap.set(key, agg);
  }

  const edges = [...edgeMap.entries()].map(([key, agg]) => ({
    source: key.split('→')[0],
    target: key.split('→')[1],
    weight: agg.total,
    width: scale(agg.count, 1, 10),
    color: agg.suspicious_count > 0 ? '#D32F2F' : '#9E9E9E',
    txn_ids: agg.txns,
    suspicious_count: agg.suspicious_count,
  }));

  return { nodes, edges };
}

const NODE_COLORS = {
  SUBJECT:    '#D32F2F',   // red
  INDIVIDUAL: '#1565C0',   // blue
  MERCHANT:   '#00695C',   // teal
  ATM:        '#E65100',   // amber
  GOVERNMENT: '#1B5E20',   // green
  CRYPTO:     '#4A148C',   // purple
  GAMBLING:   '#880E4F',   // pink
  UNKNOWN:    '#616161',   // gray
};
```

### Hover Card Content

**Node hover card** (appear on mouseenter, persist while hovering node or card):
- Entity name (large), entity type badge
- UPI IDs listed in mono font
- Bank name (IFSC resolved)
- Total received from subject / total sent to subject
- Transaction count, risk flag badge
- Appears in N statements (Cross-Statement mode)
- [View all transactions] button → filters Transactions page to this entity

**Edge hover card:**
- Direction arrow: "Subject → Entity" or "Entity → Subject"
- Total amount, transaction count, date range
- Suspicious transactions: "3 of 7 flagged suspicious" (red badge)
- [Show transactions] → opens slide-over with filtered table

### Graph Filter Controls

| Control | Type | Effect |
|---|---|---|
| Suspicious Only | Toggle | Remove all edges with suspicious_count=0 and their orphaned nodes |
| Date Range | Dual-handle slider | Recompute edge aggregates for only transactions in range. Animate if user drags. |
| Min Amount | NumberInput | Hide edges with total amount below threshold |
| Entity Type | Checkbox group | Show/hide node categories and their connected edges |
| Layout | Select | Force-directed (default) / Breadthfirst / Circle / Grid |
| Hop Depth | Slider 1–4 | Cross-Statement only: show N hops from subject. Default 2. |
| Export | Button group | PNG / SVG / GraphML download |

---

## Module 07 — Anomaly Detection Engine

15 independent detection algorithms. Each runs on the full transaction array and returns an `AnomalyResult`. All algorithms described with full implementation logic below.

> **Implementation Note:** All anomaly algorithms run server-side in Python (FastAPI). Each is a pure function `detect_XYZ(transactions: List[Transaction], meta: AccountMeta) → AnomalyResult`. They are called in parallel after the Gemini enrichment step completes. Results are stored in the DB and referenced by `proof_txn_ids[]`.

### All 15 Anomaly Detectors — Full Algorithm Spec

| ID | Name | Risk | Algorithm | Logic |
|---|---|---|---|---|
| ANM-RFPT | Rapid Fund Pass-Through | CRITICAL | Window: 24h. Threshold: 80% forwarded | For each CREDIT txn, sum all DEBIT txns within 24 hours after it. If total_debits / credit_amount >= 0.8, it's a pass-through pair. Score = (pass_through_pairs / total_credits) * 100. Proof = all credit+debit txns in matched pairs. |
| ANM-STRC | Structuring / Smurfing | CRITICAL | Threshold bands: ₹45K-₹49.9K, ₹1.9L-₹1.99L | Count transactions in ranges [45000–49999] and [190000–199999]. If count >= 3 in either range, flag. Score = min(count * 20, 100). These ranges are just below FIU-IND mandatory reporting thresholds. |
| ANM-RNDB | Round Figure Bias | HIGH | Round = divisible by 500 or 1000. Expected rate: < 25% | round_count = txns where amount % 500 == 0. rate = round_count / total_txns. If rate > 0.45: score = 80+. If rate > 0.35: score = 50+. Normal range is 15–25%. Also apply Benford's first-digit test; chi-square p-value < 0.05 adds 20 to score. |
| ANM-LAYR | Layering Pattern | CRITICAL | Same amount in / out within 48h, different counterparty | For each credit, find debits within 48h with amount within 2% tolerance AND different counterparty. Match count >= 3 = strong layering. In Cross-Statement mode, also match across accounts. Score = match_count * 25, capped at 100. |
| ANM-INCM | Income-Expenditure Mismatch | HIGH | total_credits > inferred_annual_income * 1.5 | If occupation metadata provided, use occupation→income mapping (e.g., teacher=₹40K/mo, student=₹10K/mo). Annualise. Compare with annualised total_credits. Ratio > 1.5 = medium, > 3 = high. Without metadata, flag if monthly avg credits > ₹2L. |
| ANM-GMBL | Gambling Platform Activity | CRITICAL | Entity UPI / name in GAMBLING_PLATFORM_DB | Maintain GAMBLING_PLATFORM_DB: { "paytmqr281", "paytmqr6rl", "dream11", "mpl", "myteam11", "rummycircle", "pokerbaazi" }. Match counterparty_upi_raw against all entries. Also use ai_counterparty_type == 'GAMBLING'. Score = 60 + (txn_count * 5), max 100. |
| ANM-CRPT | Crypto Exchange Activity | HIGH | UPI in CRYPTO_EXCHANGE_DB or ai_type == CRYPTO | CRYPTO_EXCHANGE_DB: { "wazirx", "coindcx", "zebpay", "bitbns", "coinswitch" }. Match narration text for crypto keywords. Score = 50 for presence, +10 per additional txn, max 90. |
| ANM-OFHR | Off-Hours Transaction Cluster | HIGH | 11PM–5AM txn rate > 25% of daily total | Parse transaction hour from narration reference number timestamp where available. Group txns by hour-of-day. If 23:00–05:00 accounts for > 25%, score = 60+. Note: SBI UTR 9-digit prefix encodes date, not time — use value_date patterns for SBI. |
| ANM-SACT | Sudden Account Activation | CRITICAL | Gap of 30+ days with zero txns followed by high-velocity period | Sort txns by date. Find the largest gap between consecutive transactions. If gap >= 30 days AND post-gap monthly_volume > pre-gap monthly_volume * 5, flag. Score = min(gap_days, 100). Proof = the 10 txns after the gap. |
| ANM-HWLA | Hawala Indicator Pattern | CRITICAL | Multiple same-amount debits to different individuals, no merchant context | Group DEBIT txns to INDIVIDUAL entities (not merchants). Find clusters where amount is within 5% of each other AND counterparty is different AND no ai_category maps to a known merchant. If cluster_size >= 4, strong hawala indicator. Score = cluster_size * 15, max 100. |
| ANM-MULE | Mule Account Composite | CRITICAL | Weighted composite: MAB + pass-through + no merchant + few counterparties | Composite score = (ANM-RFPT.score * 0.35) + (ART-ZMAB.score * 0.25) + (zero_merchant_debit_rate * 20) + (unique_counterparties < 5 ? 20 : 0). Score range 0–100. |
| ANM-BFRD | Benford's Law Deviation | HIGH | Chi-square test on first-digit distribution | Extract first digit of each transaction amount. Expected Benford distribution: [30.1, 17.6, 12.5, 9.7, 7.9, 6.7, 5.8, 5.1, 4.6] %. Compute chi-square statistic. If p < 0.05: score = 50. If p < 0.01: score = 80. Needs minimum 30 transactions to be valid. |
| ANM-NRKW | Suspicious Narration Keywords | HIGH | KEYWORD_DB match on raw_narration | KEYWORD_DB = ["agent", "commission", "reward", "bonus", "task", "wfh", "work from home", "investment return", "mining", "wallet", "crypto", "usdt", "betting", "lottery", "prize"]. Score = min(match_count * 8, 100). |
| ANM-IFBW | Immediate Full-Balance Withdrawal | CRITICAL | ATM withdrawal >= 90% of balance within 4 hours of large credit | Find credits > ₹5,000. For each, check if the next ATM_WDL txn (within same day) has amount >= 0.9 * credit_amount. Match count >= 2 = score 80. Each additional match adds 10, max 100. |
| ANM-CTMA | Coordinated Timing Attack | CRITICAL | Cross-Statement: Same amount ±5% at same date across accounts | CROSS-STATEMENT ONLY. Group all transactions across all statements by value_date. Within each date, find amount clusters (±5% tolerance) where the txns are in DIFFERENT statements. Cluster size >= 3 = coordination signal. Score = cluster_size * 25, max 100. |

### Composite Risk Score

```python
# anomaly/composite.py
WEIGHTS = {
  'ANM-RFPT': 0.15, 'ANM-STRC': 0.12, 'ANM-RNDB': 0.06,
  'ANM-LAYR': 0.14, 'ANM-INCM': 0.08, 'ANM-GMBL': 0.07,
  'ANM-CRPT': 0.06, 'ANM-OFHR': 0.04, 'ANM-SACT': 0.07,
  'ANM-HWLA': 0.08, 'ANM-MULE': 0.10, 'ANM-BFRD': 0.04,
  'ANM-NRKW': 0.04, 'ANM-IFBW': 0.09, 'ANM-CTMA': 0.06,
}  # weights sum = 1.20 → normalise to 1.0 after

def compute_composite_score(results: List[AnomalyResult]) -> float:
  total_weight = sum(WEIGHTS.values())
  weighted_sum = sum(r.score * WEIGHTS.get(r.anomaly_id, 0) for r in results if r.triggered)
  return min(weighted_sum / total_weight, 100)
  
RISK_BANDS = { 'LOW': (0, 30), 'MEDIUM': (30, 60), 'HIGH': (60, 85), 'CRITICAL': (85, 100) }
```

---

## Module 08 — Report Generation

Court-admissible PDF report generated server-side using WeasyPrint. 10 sections. Three output formats: PDF, XLSX, JSON evidence package.

### Report API Contract

```json
// POST /api/cases/{case_id}/report
{
  "format": "PDF" | "XLSX" | "JSON",
  "include_sections": ["cover", "executive_summary", "account_profile",
    "integrity_cert", "transactions", "anomaly_findings",
    "fund_trail", "entity_intelligence", "annotations", "methodology"],
  "include_suspicious_only": false,
  "confidentiality_level": "RESTRICTED" | "CONFIDENTIAL" | "SECRET",
  "officer_signature_text": "Sub-Inspector Ramesh Yadav, Badge #UP-CY-4421"
}

// Response: { "report_url": "/reports/{id}.pdf", "expires_at": "..." }
```

### Report Sections

| # | Section | Key Content | Legal Reference |
|---|---|---|---|
| 1 | Cover Page | Case number, FIR, officer, agency, date, confidentiality stamp, FraudFindr seal | — |
| 2 | Executive Summary | Gemini-generated 800-word summary: holder profile, suspicious activities, total suspicious value, risk score, recommended sections to invoke | — |
| 3 | Account Holder Profile | All AccountMeta fields in formal table layout. Bank letterhead details. | — |
| 4 | Section 65B Certificate | File name, SHA-256 hash, upload timestamp, page count, bank detected, processing log, certifying statement | IEA S.65B |
| 5 | Transaction Analysis | Full normalised transaction table as formal exhibit. Summary: debits, credits, net flow. Suspicious rows highlighted, numbered Exhibit A-1, A-2... | — |
| 6 | Anomaly Detection Findings | Each triggered anomaly as formal finding: name, score, forensic explanation, regulatory significance, supporting transaction exhibit | PMLA 2002, IT Act 2000 |
| 7 | Fund Trail Diagram | Static graph render as exhibit, entity table with UPI IDs/banks/amounts, suspicious path annotations | — |
| 8 | Entity Intelligence | All unique counterparties: name, UPI ID, bank, total value, txn count, type, risk flag, cross-statement appearance | — |
| 9 | Investigator Annotations | All officer notes, suspicious flags, overrides with timestamps and officer ID | — |
| 10 | Technical Methodology | Parser description, AI usage disclosure, anomaly algorithm descriptions, human oversight statement | — |

---

## Module 09 — Cross-Statement Mode

### Entity Deduplication (Critical Algorithm)

```python
# cross_statement/entity_resolver.py

def resolve_entities(all_statements: List[Statement]) -> Dict[str, Entity]:
  """
  Build a global entity map across all statements.
  Two entities are the SAME if:
    1. Exact UPI ID match (primary key)
    2. Fuzzy name match (Levenshtein ratio > 0.85) AND same bank IFSC
    3. Same phone number extracted from narration
  """
  entity_map = {}  # entity_id → Entity
  upi_to_entity = {}  # upi_id → entity_id
  
  for stmt in all_statements:
    for txn in stmt.transactions:
      upi = txn.counterparty_upi_raw
      name = txn.ai_counterparty_name or txn.counterparty_name_raw
      
      if upi and upi in upi_to_entity:
        # Merge: add this statement to existing entity
        eid = upi_to_entity[upi]
        entity_map[eid].appears_in_statements.add(stmt.id)
      else:
        # New entity
        eid = generate_entity_id(upi, name)
        entity_map[eid] = build_entity(txn, stmt.id)
        if upi: upi_to_entity[upi] = eid
  
  # Flag entities appearing in 2+ statements as SHARED
  shared = [e for e in entity_map.values() if len(e.appears_in_statements) > 1]
  return entity_map, shared
```

### Cross-Statement Detection Logic

- **Shared Entity Alert:** Entity appears in 2+ statements → badge on entity card, alert in Case Dashboard, highlighted in unified graph
- **Amount Matching (ANM-CTMA):** Same amount (±5%) on same date in different statements → CrossLink with type='AMOUNT_MATCH'
- **Timing Match:** Transactions within 30 minutes of each other across different accounts → CrossLink with type='TIMING_MATCH'
- **Fund Chain Detection:** Statement A debits to entity X → Statement B credits from same entity X → Annotate as "Potential fund chain: A → X → B"

### Case Dashboard UI

The Case Dashboard (home page for Cross mode) shows:
- Case header: name, mode badge, officer, agency, FIR number, date
- Statement cards: grid of uploaded statements, each showing bank logo, holder name, period, risk score, parse status
- Shared entities panel: list of entities appearing in 2+ statements, with which statements and total value
- Cross-statement alerts: ANM-CTMA findings, amount matches, timing matches
- Case-level metrics: total accounts, total transactions, combined suspicious value, aggregate risk score
- Navigation: tabs for Unified View vs Individual Statement View

---

## Section 10 — Synthetic Data Spec

Two synthetic statements to generate as test fixtures. They must be real PDFs mimicking exact SBI and HDFC formats, seeded with specific fraud patterns to validate all 15 anomaly detectors.

### Synthetic SBI Statement — "RANJIT KUMAR" Mule Account

> **File Output:** Generate as `synthetic_sbi_mule_ranjit.py` using ReportLab to produce a pixel-accurate SBI PDF. Must trigger: ANM-RFPT, ANM-STRC, ANM-SACT, ANM-IFBW, ANM-MULE, ANM-HWLA, ANM-OFHR

| Field | Value |
|---|---|
| Holder Name | MR RANJIT KUMAR SHARMA |
| Account Number | 41556789012345 |
| IFSC | SBIN0001234 |
| Branch | LUCKNOW MAIN |
| Account Open Date | 15/09/2024 (recent — triggers ART-AAVM) |
| Monthly Avg Balance | 0.00 (triggers ART-ZMAB) |
| Statement Period | 01-01-2025 to 31-03-2025 |
| Opening Balance | ₹3.89 |

```python
# Seeded transaction pattern for synthetic_sbi_mule_ranjit.py
TRANSACTIONS = [
  # Dormant period: Jan 1–20 (zero txns) → triggers ANM-SACT
  
  # Activation burst: Jan 21
  ("21/01/2025", "DEP TFR UPI/CR/600001111111/UNKNOWN/SBIN/unknown1/UPI", None, 47500),  # ANM-STRC
  ("21/01/2025", "WDL TFR UPI/DR/600001111112/RAJESH/SBIN/8800001111/UPI", 15000, None),
  ("21/01/2025", "WDL TFR UPI/DR/600001111113/SURESH/SBIN/8800002222/UPI", 15000, None),
  ("21/01/2025", "WDL TFR UPI/DR/600001111114/VIKRAM/SBIN/8800003333/UPI", 15000, None),  # ANM-HWLA: 3 same-amt debits to diff individuals
  
  # Pass-through: Jan 25
  ("25/01/2025", "DEP TFR UPI/CR/600002222221/AGENT1/HDFC/9900001111/UPI", None, 49000),  # ANM-STRC
  ("25/01/2025", "ATM WDL ATM CASH 600002222229 +MUMBAI ANDHERI W MUMB", 45000, None),  # ANM-IFBW: 92% withdrawn
  
  # Repeat pattern: Feb 1, Feb 8, Feb 15 (periodic) → triggers ART-PLIN
  # ... 60+ total transactions following these patterns
]
```

### Synthetic HDFC Statement — "PRIYA MALHOTRA" Hawala Operator

> **File Output:** Generate as `synthetic_hdfc_hawala_priya.py`. Must trigger: ANM-HWLA, ANM-RNDB, ANM-LAYR, ANM-INCM, ANM-BFRD, ANM-GMBL, ANM-NRKW

| Field | Value |
|---|---|
| Holder Name | MRS PRIYA MALHOTRA |
| Account Number | 50100987654321 PRIME POTENTIAL |
| IFSC / Branch | HDFC0002345 / DELHI CONNAUGHT PLACE |
| Email | priyamalhotra.pm@gmail.com |
| Account Open Date | 05/03/2019 |
| Monthly Avg Balance | 12500.00 |
| Statement Period | 01-06-2024 to 30-09-2024 |

```python
# Key seeded patterns for HDFC synthetic
PATTERNS = {
  "hawala_collection": [
    # Same-day multiple debits to different individuals, all ₹5000
    "UPI-AGENT A-agenta@OKSBI-SBIN0001111-ref1-commission",
    "UPI-AGENT B-agentb@OKSBI-SBIN0002222-ref2-payment",
    "UPI-AGENT C-agentc@OKSBI-SBIN0003333-ref3-transfer",
    "UPI-AGENT D-agentd@OKSBI-SBIN0004444-ref4-reward",  # ANM-NRKW: "reward"
  ],
  "round_figures": [
    5000, 10000, 5000, 20000, 5000, 10000, 15000, 5000,  # >60% round
  ],
  "gambling": [
    "UPI-DREAM11-paytmqr281xxx@YESB-ref-UPI",  # ANM-GMBL
    "UPI-MPL FANTASY-mpl.games@HDFC-ref-UPI",
  ],
  "layering": [
    # Credit ₹25000 from unknown → debit ₹25000 to different unknown within 24h
    # Repeat 5 times with different counterparties → ANM-LAYR
  ]
}
```

---

## Section 11 — Gemini API Spec

### Transaction Batch Enrichment Prompt

```python
# Called once per statement, not per transaction
SYSTEM_PROMPT = """You are a financial forensics AI assistant for Indian Law Enforcement Agencies.
Analyse the provided bank transaction narrations and return structured JSON.
Context: This is for a criminal financial investigation. Be precise and flag anything suspicious.
Output ONLY valid JSON, no markdown, no explanation outside the JSON."""

USER_PROMPT = f"""Analyse these {len(transactions)} bank transactions from a {bank} account.

Account Holder: {holder_name}
Account Type: {account_type}
Statement Period: {period}
{f"Subject Occupation: {occupation}" if occupation else ""}
{f"Investigation Type: {case_type}" if case_type else ""}

Transactions (JSON array):
{json.dumps([{"id": t.id, "date": t.value_date, "narration": t.raw_narration, 
              "direction": t.direction, "amount": t.amount, "balance": t.balance} 
             for t in transactions])}

For EACH transaction, return:
{
  "id": "transaction_id",
  "counterparty_name": "clean resolved name",
  "counterparty_type": "INDIVIDUAL|MERCHANT|GOVERNMENT|BANK|CRYPTO|GAMBLING|UNKNOWN",
  "counterparty_bank": "bank name from IFSC if detectable",
  "category": "one of: Food & Dining | Transport | E-commerce | Rent | Salary | Utilities | Medical | Education | Investment | Gaming | Crypto | Hawala | Unknown",
  "intent_tags": ["list", "of", "tags"],
  "risk_flag": "NONE|LOW|MEDIUM|HIGH",
  "risk_reason": "one line reason or null",
  "purpose": "human-readable sentence about what this transaction is"
}

Return: {"transactions": [...]}"""

# Also call separately for account narrative:
NARRATIVE_PROMPT = f"""Generate a forensic intelligence narrative (600-800 words) for this bank account.
Account: {account_meta_json}
Transaction Summary: {summary_json}
Top Counterparties: {top_entities_json}
Triggered Anomalies: {anomaly_ids}

Write in formal LEA report language. Include:
1. Account holder profile and inferred occupation
2. Primary income sources
3. Primary expenditure categories  
4. Key financial relationships and counterparties
5. Behavioural anomalies observed
6. Overall risk assessment and investigation recommendations
Do NOT mention specific account numbers or PII beyond what's necessary."""
```

### Gemini API Call Config

| Parameter | Value | Reason |
|---|---|---|
| Model | `gemini-1.5-pro` | Best comprehension for complex Indian UPI narrations |
| Batch size | Max 100 transactions per call | Avoid token limit. Split large statements. |
| Temperature | 0.1 | Deterministic structured output |
| Response MIME | `application/json` | Force JSON output |
| Retry logic | 3 retries, exponential backoff | Rate limit handling |
| Timeout | 30 seconds per batch | UX: show progress during enrichment |

---

## Section 12 — Tech Stack & Routes

### Tech Stack

| Layer | Technology | Package / Version | Purpose |
|---|---|---|---|
| Frontend Framework | React 18 + TypeScript | `react@18, typescript@5` | Component-based UI |
| Build Tool | Vite | `vite@5` | Fast dev + build |
| Styling | Tailwind CSS | `tailwindcss@3` | Utility-first styling |
| State Management | Zustand | `zustand@4` | Global state (case, filters, drawer) |
| PDF Processing | PDF.js + pdf-lib | `pdfjs-dist@4, pdf-lib` | Client-side extraction + decryption |
| Graph Visualisation | Cytoscape.js | `cytoscape@3` | Fund trail network graph |
| Charts | Recharts | `recharts@2` | Analytics charts |
| Table | TanStack Table | `@tanstack/react-table@8` | Virtualised transaction table |
| Date Handling | date-fns | `date-fns@3` | Date parsing, formatting |
| Backend | FastAPI (Python) | `fastapi, uvicorn` | Async REST API |
| AI / NLP | Google Gemini | `google-generativeai` | Narration enrichment, narratives |
| PDF Report Gen | WeasyPrint | `weasyprint` | Court-quality PDF from HTML template |
| Database | PostgreSQL + SQLAlchemy | `sqlalchemy, asyncpg` | ACID-compliant data persistence |
| IFSC Lookup | Razorpay IFSC offline DB | GitHub: razorpay/ifsc | Bank/branch from IFSC |
| File Hash | Web Crypto API | Native browser | SHA-256 client-side hashing |
| String Matching | python-Levenshtein | `python-Levenshtein` | Entity name deduplication |
| Excel Export | openpyxl | `openpyxl` | XLSX evidence export |

### Backend API Routes

```
# FastAPI router structure

POST   /api/cases                     # Create case
GET    /api/cases                     # List cases
GET    /api/cases/{id}                # Get case with statements
DELETE /api/cases/{id}                # Delete case

POST   /api/cases/{id}/statements     # Upload + parse statement (body: {pages[], bank, meta})
DELETE /api/cases/{id}/statements/{sid}

GET    /api/cases/{id}/transactions   # With filter query params
PATCH  /api/cases/{id}/transactions/{tid}  # Update is_suspicious, note, included_in_report

GET    /api/cases/{id}/analytics      # Account profiling data
GET    /api/cases/{id}/entities       # Fund trail entities + edges
GET    /api/cases/{id}/anomalies      # All AnomalyResults
POST   /api/cases/{id}/anomalies/run  # Re-run anomaly detection

POST   /api/cases/{id}/report         # Generate report
GET    /api/reports/{report_id}       # Download report

POST   /api/enrich/transactions       # Gemini batch enrichment (internal use)
GET    /api/ifsc/{code}               # IFSC → bank/branch lookup
```

---

## Section 13 — Single-Prompt Build Guide

Instructions for collapsing this entire PRD into one implementation prompt to pass to a code-generation AI. The prompt sequence and file structure below guarantees full feature coverage.

> **Strategy:** Generate the entire application as a monorepo with `frontend/` and `backend/` directories. The prompt must include: (1) all TypeScript types, (2) all regex patterns, (3) all anomaly algorithms in pseudocode, (4) all Gemini prompts, (5) all UI component specs, (6) all API routes. **This PRD IS the prompt — it contains every specification needed.**

### Recommended File Structure

```
fraudfindr/
├── frontend/
│   ├── src/
│   │   ├── types/index.ts              # All TypeScript interfaces (from Section 01)
│   │   ├── services/
│   │   │   ├── upload.service.ts       # PDF processing, SHA-256, bank detection
│   │   │   ├── api.service.ts          # All API calls with typed responses
│   │   │   └── graph.service.ts        # Entity/edge building for Cytoscape
│   │   ├── store/
│   │   │   └── case.store.ts           # Zustand: currentCase, filters, drawerTxn
│   │   ├── pages/
│   │   │   ├── Landing.tsx
│   │   │   ├── NewCase.tsx             # Upload + mode selector
│   │   │   ├── CaseDashboard.tsx
│   │   │   ├── AccountAnalytics.tsx
│   │   │   ├── TransactionsPage.tsx
│   │   │   ├── FundTrailPage.tsx
│   │   │   ├── AnomalyPage.tsx
│   │   │   └── ReportPage.tsx
│   │   ├── components/
│   │   │   ├── upload/
│   │   │   │   ├── DropZone.tsx
│   │   │   │   ├── FileCard.tsx        # With password field logic
│   │   │   │   └── MetadataForm.tsx
│   │   │   ├── transactions/
│   │   │   │   ├── TransactionTable.tsx  # TanStack Table implementation
│   │   │   │   ├── TransactionDrawer.tsx # Right-side detail panel
│   │   │   │   └── FilterPanel.tsx
│   │   │   ├── analytics/
│   │   │   │   ├── AccountProfileCard.tsx
│   │   │   │   ├── VolumeChart.tsx
│   │   │   │   ├── BalanceTrendChart.tsx
│   │   │   │   ├── CategoryDonut.tsx
│   │   │   │   └── ArtifactFlagCard.tsx
│   │   │   ├── fund-trail/
│   │   │   │   ├── GraphCanvas.tsx     # Cytoscape wrapper
│   │   │   │   ├── GraphFilters.tsx
│   │   │   │   ├── NodeHoverCard.tsx
│   │   │   │   └── EdgeHoverCard.tsx
│   │   │   └── anomaly/
│   │   │       ├── RiskGauge.tsx       # Composite score dial
│   │   │       ├── AnomalyCard.tsx     # Per-anomaly expandable card
│   │   │       └── ProofTable.tsx      # Reusable evidence table
├── backend/
│   ├── app/
│   │   ├── main.py                     # FastAPI app + CORS
│   │   ├── models.py                   # SQLAlchemy ORM models
│   │   ├── schemas.py                  # Pydantic schemas matching TS types
│   │   ├── routers/
│   │   │   ├── cases.py
│   │   │   ├── statements.py
│   │   │   ├── transactions.py
│   │   │   ├── analytics.py
│   │   │   ├── entities.py
│   │   │   ├── anomalies.py
│   │   │   └── reports.py
│   │   ├── parsers/
│   │   │   ├── sbi_parser.py           # All SBI regex patterns
│   │   │   ├── hdfc_parser.py          # All HDFC regex patterns
│   │   │   └── upi_decomposer.py       # UPI narration field extraction
│   │   ├── enrichment/
│   │   │   ├── gemini_client.py        # Gemini API wrapper
│   │   │   └── ifsc_lookup.py          # Razorpay IFSC DB
│   │   ├── anomaly/
│   │   │   ├── engine.py               # Runs all detectors, returns results
│   │   │   ├── detectors/
│   │   │   │   ├── rfpt.py             # ANM-RFPT
│   │   │   │   ├── strc.py             # ANM-STRC ... one file per detector
│   │   │   │   └── ... (15 files)
│   │   │   └── composite.py            # Weighted score calculator
│   │   ├── cross_statement/
│   │   │   ├── entity_resolver.py      # Deduplication algorithm
│   │   │   └── link_detector.py        # Amount/timing matching
│   │   └── report/
│   │       ├── generator.py            # WeasyPrint PDF generation
│   │       ├── templates/
│   │       │   └── report.html         # Jinja2 template for PDF
│   │       └── xlsx_exporter.py
├── synthetic/
│   ├── synthetic_sbi_mule_ranjit.py    # SBI test fixture generator
│   └── synthetic_hdfc_hawala_priya.py  # HDFC test fixture generator
└── README.md
```

### Condensed Single-Prompt Template

> **How to Use:** Copy the content of this entire PRD document as the system context. Then append the prompt below as the user instruction. The combination gives the AI full specification to generate the complete codebase.

```
"""
BUILD PROMPT — paste after providing this PRD as system context:

Build the complete FraudFindr application according to the PRD above.

Generate the FULL codebase with ALL files in the directory structure from Section 13.
Do not stub or abbreviate any logic. Implement every feature fully.

Key requirements checklist:
□ TypeScript types from Section 01 — exact field names, exact types
□ SBI parser with all regex patterns from Section 02
□ HDFC parser with all regex patterns from Section 02  
□ UPI narration decomposition for all 6 patterns in Section 02
□ Gemini batch enrichment with the exact prompts from Section 11
□ All 15 anomaly detectors with the exact algorithms from Section 07
□ Composite risk score with the exact weights from Section 07
□ Cytoscape.js graph with node colors, edge weights, hover cards from Section 06
□ Transaction table with all 10 columns, all row states from Section 03
□ Transaction detail drawer with all sections from Section 03
□ Account analytics with all 6 chart types from Section 04
□ All 6 forensic artifact detectors from Section 04
□ Fund trail filters (7 controls) from Section 06
□ All 10 filter types in Transactions page from Section 05
□ Cross-statement entity resolution algorithm from Section 09
□ All 10 report sections from Section 08
□ WeasyPrint PDF generation with Section 65B certificate block
□ Synthetic SBI statement generator from Section 10
□ Synthetic HDFC statement generator from Section 10
□ Individual vs Cross-Statement mode toggle adapting all modules
□ FastAPI with all routes from Section 12
□ PostgreSQL SQLAlchemy models matching all data schemas

Start with: types/index.ts → main.py → models.py → parsers → anomaly detectors → 
UI components → pages → synthetic data generators.
"""
```
