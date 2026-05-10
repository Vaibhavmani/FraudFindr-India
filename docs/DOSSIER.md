# FraudFindr Project Dossier: Industrializing Financial Forensic Analytics
**Internal Reference for Claude / Research Report Drafting**

## 1. Project Overview
**System Name**: FraudFindr (BankTrace v2.0)
**Core Mission**: To provide Law Enforcement Agencies (LEAs) with an industrialized, judicial-grade platform for bank statement analysis and illicit fund-trail detection.
**Primary Shift**: Moving from "AI Summaries" (Probabilistic) to "Mathematical Proofs" (Deterministic KRIs).

---

## 2. Technical Architecture
### A. Industrial Parsing Engine (The Base)
*   **Technology**: Python + `pdfplumber` + Coordinate-Aware Logic.
*   **Innovation**: Unlike standard parsers that fail on multi-line narrations, FraudFindr maps words to specific `x0` and `top` baselines. 
*   **Feature**: Handles wrapped SBI and HDFC statements where amounts are vertically offset from the transaction date. 
*   **Result**: 99% data alignment accuracy, eliminating "Column Shifting" errors.

### B. Forensic Detection Engine (The Intelligence)
*   **Ruleset**: ADT-01 to ADT-12 (Anomaly Detection Templates).
*   **V3 Normalization**: Standardizes transaction objects into a unified schema: `date`, `description`, `debit`, `credit`, `balance`, `counterparty`, `utr`, and `upi_vpa`.

---

## 3. Mathematical Forensic Markers (KRIs)
These metrics provide the "Mathematical Proof" required by Section 63 of the Bhartiya Sakshya Adhiniyam (BSA).

1.  **HHI (Herfindahl-Hirschman Index)**:
    *   **Formula**: $\sum (S_i^2)$ where $S_i$ is the share of funds to counterparty $i$.
    *   **Use Case**: Detects beneficiary concentration. HHI > 0.6 flags a "Sink Account" (Final destination of fraud funds).
2.  **Channel Entropy**:
    *   **Formula**: $- \sum (p_i \log p_i)$ where $p_i$ is the frequency of transaction mode $i$.
    *   **Use Case**: High volume + Low entropy indicates automated/structured fund entry (e.g., thousands of ₹1 transactions via a single UPI gateway).
3.  **Taint Attribution**:
    *   **Logic**: Calculates the percentage of funds originating from flagged high-risk entities or nodes in the fund trail graph.

---

## 4. Legal Mapping Layer
Every anomaly detected is mapped to a specific Indian legal statute:
*   **ADT-02 (Structuring)**: Mapped to **Section 318 of BNS** (Cheating) and **Section 3 of PMLA** (Money Laundering). It identifies patterns where transactions are kept just below the ₹50,000 reporting limit.
*   **ADT-03 (Layering)**: Mapped to **Section 5 of PMLA**. Identifies "Hot Potato" behavior where funds are moved out within minutes of arrival to obfuscate the trail.
*   **ADT-05 (Velocity Spikes)**: Identifies accounts that suddenly become active with 100x their historical volume, a signature of "Mule Account" activation.

---

## 5. UI/UX Innovation: The FAP (Forensic Alert Profile)
*   **The Problem**: Investigators were overwhelmed by raw risk scores.
*   **The Solution**: A structured "Dossier Layout" that presents evidence top-to-bottom:
    1.  **Executive Summary**: Layman explanation of the risk.
    2.  **Mathematical Proof (KRI Grid)**: Raw features (Velocity, Structuring count, In/Out Ratios).
    3.  **Explainable AI (XAI)**: A "Feature Contribution" bar chart showing exactly which metric (e.g., "Cash-Out Ratio") drove the risk score.
    4.  **Legal Reference**: Direct citations of BNS/PMLA.

---

## 6. Implementation Stack
*   **Backend**: Python 3.10+, FastAPI, NetworkX (Graph cycles), NumPy/Pandas (Analytics).
*   **Frontend**: React 18, TailwindCSS (for glassmorphism), Chart.js (for XAI).
*   **Database**: SQLite (for local case-based isolation).

---

## 7. Key Accomplishments (Summary for Claude)
1.  **Industrialization**: Fixed the critical "Zero-Balance Visibility" bug and multi-line parsing alignment for major Indian banks.
2.  **Evidence-Ready**: The platform now generates forensic markers (HHI/Entropy) as deterministic proofs instead of opaque AI guesses.
3.  **Compliant**: Built-in mapping for BNS/PMLA ensures the tool is ready for field deployment by Indian LEAs.
