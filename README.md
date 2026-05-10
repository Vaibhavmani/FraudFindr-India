<div align="center">

![FraudFindr Hero Banner](https://img.shields.io/badge/FraudFindr-Forensics-blue?style=for-the-badge)

# 🔍 FraudFindr India
### **Industrial-Grade Financial Forensics for Indian Law Enforcement**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![React 18](https://img.shields.io/badge/Frontend-React%2018-61dafb.svg)](https://reactjs.org/)
[![Compliance](https://img.shields.io/badge/Compliance-BSA%202023-red.svg)](#-legal-compliance)

[**Explore Features**](#-key-features) • [**Quick Start**](#-quick-start) • [**Legal Compliance**](#-legal-compliance) • [**Architecture**](#-technical-architecture)

</div>

---

## 📜 Abstract

The rapid digitization of financial services in India has led to a catastrophic rise in "Money Mule" networks and sophisticated cyber-financial fraud. This project introduces **FraudFindr (BankTrace2)**, an automated financial forensic tool designed to exploit the structural weaknesses in traditional transaction analysis. By integrating coordinate-aware bank statement parsing, graph-based fund trail reconstruction, and machine learning-driven anomaly detection, FraudFindr empowers investigators to identify layering patterns and bypass the obfuscation techniques used by cyber-criminals. The software operates as a full-stack platform, facilitating the creation of targeted investigation instances and the generation of court-admissible evidence reports in compliance with the Bharatiya Sakshya Adhiniyam (BSA) 2023.

---

## 📖 Overview

**FraudFindr** is a specialized forensic intelligence platform engineered for **Investigating Officers (IOs)**. It automates the ingestion of raw, multi-format bank statements (SBI, HDFC, etc.) and uses advanced algorithms to identify financial crimes such as structuring (smurfing), high-velocity churn, and money laundering layering.

---

### 🧠 Forensic Intelligence
The platform implements 20+ specialized forensic algorithms, including:
*   **Structuring (Smurfing)**: Detecting split transactions to bypass the ₹50,000 PMLA reporting threshold.
*   **Identical Amount Clustering**: Identifying repeated specific amounts used to balance illicit ledgers.
*   **High-Velocity Churn**: Detecting 'Spike-and-Drain' signatures typical of cyber-enabled fraud.
*   **Taint Analysis**: Calculating the "Criminality Index" based on suspicious inflows.
*   **AI Narrative Synthesis**: Uses Gemini Flash 2.0 to generate investigator briefs that reference specific UTRs and PMLA/BNS sections.

### 🌙 Premium UI/UX
*   **Stealth Mode (Dark/Light)**: Toggle between professional dark and high-clarity light themes.
*   **Fund Trail Graphs**: powered by `vis-network`, visualize the flow of money between entities.
*   **Processing Overlays**: Real-time feedback during deep-graph analysis and AI synthesis.

---

## 🛠️ Technical Architecture

```mermaid
graph TD
    A[Raw Bank Statement] --> B[Forensic Parser]
    B --> C[Normalization Engine]
    C --> D[Enrichment Layer]
    D --> E[ADT Engine]
    E --> F[Graph Engine]
    F --> G[Forensic Dashboard]
    E --> H[PDF Report Generator]
    H --> I[Court-Admissible Evidence]
```

*   **Backend**: FastAPI (Python 3.10+), `aiosqlite`, NetworkX, Scikit-Learn.
*   **Frontend**: React 18, Vite, `vis-network`.
*   **AI Engine**: Gemini Flash 2.0 (for Narrative Generation).

---

## 🚀 Quick Start

### 1️⃣ One-Click Launch (Windows)
Simply run the included batch script to start both Backend and Frontend:
```bash
.\start.bat
```

### 2️⃣ Manual Setup
**Backend:** `cd backend && pip install -r requirements.txt && python main.py`
**Frontend:** `cd frontend && npm install && npm run dev`

---

## ⚖️ Legal Compliance

| Act | Coverage & Application |
|:---|:---|
| **BNS 2023** | Sections 318 (Cheating), 319 (Personation), 111 (Organized Crime). |
| **BSA 2023** | Automated generation of Section 63 (Electronic Evidence) certificates. |
| **PMLA 2002** | Layering and integration pattern detection for money laundering cases. |

---

## 📝 License & Contributing

This project is licensed under the **MIT License**. We welcome contributions from forensic accountants, LEAs, and developers. See [CONTRIBUTING.md](./CONTRIBUTING.md) for guidelines.

## 👤 Author & Support

Developed by **[Vaibhav Tripathi](https://github.com/Vaibhavmani)**.

> [!NOTE]
> **Project Reference**: This project's structure and academic documentation style were inspired by the [cyberforQ](https://github.com/kaushiktarun05/cyberforQ) portfolio by Tarun Kaushik, applying similar dissertation-grade rigor to the field of financial forensics.

---

<div align="center">
    <b>Built with ❤️ for a Safer India</b>
</div>
