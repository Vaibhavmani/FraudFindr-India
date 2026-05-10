# 🔍 BankTrace2 / FraudFindr India — Project Summary

## 1. Project Overview & Identity
**BankTrace2** (branded as **FraudFindr India**) is an industrial-grade financial forensics platform designed specifically for Indian Law Enforcement Agencies (LEAs). It automates the extraction, analysis, and visualization of suspicious bank transactions, transforming raw PDF/CSV statements into court-admissible forensic evidence.

## 2. Planning & Original Scope
The project was planned as a response to the "Money Mule" and "Cyber-Fraud" crisis in India, focusing on:
*   **UPI-Native Intelligence**: Native understanding of VPA (Virtual Private Addresses) and UTR (Unique Transaction Reference) codes.
*   **Multi-Bank Parsing**: Robust support for SBI and HDFC (India's largest banks), including handling password-protected PDFs.
*   **Legal Compliance**: Alignment with **BNS 2023** (Sections 318, 319, 111), **BSA 2023** (Section 63 Evidence Certificates), and **PMLA 2002**.
*   **Graph-Based Investigation**: Visualizing multi-hop fund trails to find ultimate beneficiaries.

## 3. Last Goal & Recent Objectives
The most recent phase focused on **Industrialization and Pipeline Enabling**:
*   **From Mock to Real**: Bridging the gap where the UI could handle real-world parsed data instead of just synthetic samples.
*   **Backend Stability**: Porting the backend to `aiosqlite` for cross-platform stability (Windows/Linux) and fixing critical router import errors.
*   **Advanced Detection**: Enabling the "BankTrace v3" engine which implements a 6-Section Framework for detection (Structuring, Layering, etc.).

## 4. Current Progress: What has been done
We have successfully implemented the core forensic pipeline:
*   ✅ **Parser Engine**: Stage-wise parsing (Table Extraction -> Row Merging -> Regex Fallback) for SBI/HDFC.
*   ✅ **Forensic Dashboard**: A high-fidelity React dashboard with real-time stats (Taint %, HHI Index) and risk scoring.
*   ✅ **Anomaly Detector**: 15+ specialized algorithms (Structuring, Smurfing, Round-figure bias, ATM velocity).
*   ✅ **Fund Trail Graph**: An interactive Cytoscape/Vis-network graph showing flow between entities.
*   ✅ **Automated Reporting**: Generation of PDF reports containing Section 63 BSA certificates and exhibit-style transaction tables.
*   ✅ **Synthetic Test Suite**: A "Demo Data" generator that creates realistic fraud patterns for validating the engine.

## 5. Technical Implementation (How)
*   **Backend**: Python FastAPI with a service-oriented architecture. Data is processed through an "Orchestrator" that runs enrichment (categorization), normalization, and detection in sequence.
*   **Frontend**: React (Vite) using Vanilla CSS for premium aesthetics. State management handles multi-file session merging.
*   **Data Strategy**: Uses a "Session" system allowing investigators to upload multiple accounts to a single case to detect cross-account fund flows.

## 6. What's Left to Append or Improve
While the core is functional, the following items are in the backlog for final "production-readiness":
*   **🛡️ Gemini Narrative Expansion**: Integrating Gemini Flash 2.0 to write the "Executive Summary" section of the report based on anomalous findings.
*   **🕸️ Multi-Hop Expansion**: Currently, the graph is 1-hop from the subject. Adding "Indirect Link" detection across separate cases would be a major leap.
*   **🎨 UI Polish**: Finalizing the "Edge-to-Edge" fluid layout and upgrading to Tailwind v4 / modern glassmorphism components as per the latest PRD.
*   **🏦 Bank Roster**: Expanding parsing support to ICICI, Axis, PNB, and BoB.
*   **⚡ Performance**: Optimizing the Graph Engine to handle cases with 50,000+ transactions without lag.
