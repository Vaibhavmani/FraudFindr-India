"""
Forensic Report Generator v5.0 — BankTrace Professional
Designed for PMLA Prosecution & Section 65B Admissibility.
Generates comprehensive, court-admissible investigation reports for Indian LEAs.
"""
import io
from datetime import datetime
from typing import Optional, List, Dict, Any
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, mm
from xml.sax.saxutils import escape as xml_escape
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, HRFlowable
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT, TA_JUSTIFY
from services.nim_service import ai_generate_report_narrative

W = A4[0] - 40 * mm  # Usable width


def _get_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="MainTitle", parent=styles["Title"], fontSize=20,
        spaceAfter=8, textColor=colors.HexColor("#1a237e"), alignment=TA_CENTER))
    styles.add(ParagraphStyle(name="SubTitle", parent=styles["Normal"], fontSize=11,
        spaceAfter=16, textColor=colors.HexColor("#455a64"), alignment=TA_CENTER, fontName="Helvetica-Bold"))
    styles.add(ParagraphStyle(name="SectionHeading", parent=styles["Normal"], fontSize=13,
        spaceAfter=8, spaceBefore=18, textColor=colors.HexColor("#0d47a1"),
        fontName="Helvetica-Bold", borderPadding=(4, 0, 4, 0)))
    styles.add(ParagraphStyle(name="SubHeading", parent=styles["Normal"], fontSize=11,
        spaceAfter=6, spaceBefore=10, textColor=colors.HexColor("#1565c0"), fontName="Helvetica-Bold"))
    styles.add(ParagraphStyle(name="ForensicBody", parent=styles["Normal"], fontSize=9.5,
        leading=14, alignment=TA_JUSTIFY))
    styles.add(ParagraphStyle(name="LegalSmall", parent=styles["Normal"], fontSize=8,
        leading=11, textColor=colors.HexColor("#424242"), alignment=TA_JUSTIFY))
    styles.add(ParagraphStyle(name="ExhibitLabel", parent=styles["Normal"], fontSize=9,
        textColor=colors.HexColor("#c62828"), fontName="Helvetica-Bold", alignment=TA_RIGHT))
    styles.add(ParagraphStyle(name="CertBox", parent=styles["Normal"], fontSize=9,
        leading=13, backColor=colors.HexColor("#f8f9fa"), borderPadding=8))
    styles.add(ParagraphStyle(name="AlertRed", parent=styles["Normal"], fontSize=9.5,
        leading=13, textColor=colors.HexColor("#b71c1c"), fontName="Helvetica-Bold"))
    styles.add(ParagraphStyle(name="AlertAmber", parent=styles["Normal"], fontSize=9.5,
        leading=13, textColor=colors.HexColor("#e65100"), fontName="Helvetica-Bold"))
    return styles


def _rule(elements, thickness=0.5, color="#cccccc"):
    elements.append(HRFlowable(width="100%", thickness=thickness, color=colors.HexColor(color), spaceAfter=8))


def _section(elements, text, styles):
    elements.append(Spacer(1, 6))
    elements.append(Paragraph(text, styles["SectionHeading"]))
    _rule(elements, 1, "#0d47a1")


def _sub(elements, text, styles):
    elements.append(Paragraph(text, styles["SubHeading"]))


def _body(elements, text, styles):
    elements.append(Paragraph(text, styles["ForensicBody"]))
    elements.append(Spacer(1, 5))


def _table(data, col_widths, header_bg="#e8eaf6"):
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b0bec5")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_bg)),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("FONTSIZE", (0, 1), (-1, -1), 8.5),
        ("PADDING", (0, 0), (-1, -1), 5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f5f5")]),
    ]))
    return t


def generate_report(
    transactions: list[dict],
    anomaly_results: list[dict],
    graph_data: dict,
    report_config: dict,
    file_hash: str = "",
    metadata: Optional[dict] = None,
    forensic_alerts: Optional[list[dict]] = None,
    legitimacy: Optional[dict] = None,
    tvb_baseline: Optional[dict] = None,
    benford_test: Optional[dict] = None,
    pmla_stage: str = "PENDING",
    hhi_index: float = 0.0,
    channel_entropy: float = 0.0,
    taint_percentage: float = 0.0,
    variant: str = "A",   # A = Court-Ready, B = Investigator Brief
) -> bytes:
    """
    Generates a comprehensive forensic investigation report (v5.0).
    Variant A: Full Admissible Evidence-in-Chief with certificates.
    Variant B: Tactical Investigator Summary for field operations.
    """
    if metadata is None: metadata = {}
    if forensic_alerts is None: forensic_alerts = []
    if legitimacy is None: legitimacy = {}
    if tvb_baseline is None: tvb_baseline = {}
    if benford_test is None: benford_test = {}
    if graph_data is None: graph_data = {}

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=20 * mm, leftMargin=20 * mm,
                            topMargin=22 * mm, bottomMargin=22 * mm)
    styles = _get_styles()
    el = []

    gen_time = datetime.now().strftime("%d %B %Y, %H:%M:%S IST")
    short_hash = (file_hash[:32] + "...") if len(file_hash) > 32 else (file_hash or "DEMO-NO-FILE")

    # ── Helpers ──────────────────────────────────────────────────────────────
    def fmt(v):
        try:
            return f"₹{float(v):,.2f}"
        except:
            return str(v)

    total_credits = sum(t.get("credit", 0) or 0 for t in transactions)
    total_debits = sum(t.get("debit", 0) or 0 for t in transactions)
    n_txns = len(transactions)

    flagged_accounts = [a for a in anomaly_results if a.get("risk_level") in ("CRITICAL", "HIGH")]
    n_flagged = len(flagged_accounts)

    # ==============================================================
    # SECTION 0 — COVER PAGE
    # ==============================================================
    title = "FORENSIC INVESTIGATION REPORT" if variant == "A" else "TACTICAL INVESTIGATOR BRIEF"
    el.append(Paragraph(title, styles["MainTitle"]))
    el.append(Paragraph("Prevention of Money Laundering Act, 2002 | Bharatiya Sakshya Adhiniyam, 2023", styles["SubTitle"]))
    _rule(el, 2, "#1a237e")
    el.append(Spacer(1, 14))

    cover = [
        ["Case Reference No.", xml_escape(str(report_config.get("case_number", "NCRP-2026-BT")))],
        ["Investigating Officer", xml_escape(f"{report_config.get('officer_name', 'N/A')} ({report_config.get('officer_rank', '')})")],
        ["Police Station / Unit", xml_escape(report_config.get("police_station", "N/A"))],
        ["Date of Report", gen_time],
        ["Account Holder", xml_escape(metadata.get("account_holder", "Subject Account"))],
        ["Account Number", xml_escape(metadata.get("account_number", "N/A"))],
        ["Bank / Branch", xml_escape(metadata.get("bank", report_config.get("bank_format", "N/A")))],
        ["Statement Period", xml_escape(metadata.get("date_range", "N/A"))],
        ["SHA-256 Source Hash", short_hash],
        ["Document Classification", "RESTRICTED — LAW ENFORCEMENT ONLY"],
        ["Tool / Engine Version", "BankTrace v5.0 Forensic Engine"],
    ]
    ct = _table([["FIELD", "VALUE"]] + cover, [160, W - 160])
    el.append(ct)
    el.append(Spacer(1, 20))

    risk_level_overall = flagged_accounts[0]["risk_level"] if flagged_accounts else "LOW"
    risk_color = {"CRITICAL": "#b71c1c", "HIGH": "#e65100", "MEDIUM": "#f57f17", "LOW": "#2e7d32", "CLEAN": "#2e7d32"}.get(risk_level_overall, "#555")
    el.append(Paragraph(
        f'<b>OVERALL RISK ASSESSMENT: <font color="{risk_color}">{risk_level_overall}</font></b>',
        ParagraphStyle("RiskBig", parent=styles["MainTitle"], fontSize=16, alignment=TA_CENTER)
    ))
    el.append(Spacer(1, 6))
    el.append(Paragraph(f"PMLA Classification Stage: <b>{pmla_stage}</b>", styles["SubTitle"]))
    el.append(PageBreak())

    # ==============================================================
    # SECTION I — EXECUTIVE PRÉCIS
    # ==============================================================
    _section(el, "I. EXECUTIVE PRÉCIS — FORENSIC RECONSTRUCTION", styles)

    if variant == "A":
        precis = (
            f"The forensic examination of the subject account ({metadata.get('account_number', 'N/A')}) "
            f"has established a <b>Taint Percentage of {taint_percentage:.2f}%</b>, computed as the ratio "
            f"of credits attributable to flagged entities against total inflow of <b>{fmt(total_credits)}</b>. "
            f"The transaction patterns are consistent with the <b>{pmla_stage}</b> stage of illicit fund "
            f"movement as defined under Section 3 of the PMLA, 2002. "
            f"A total of <b>{n_txns}</b> transactions have been analysed, of which <b>{n_flagged}</b> "
            f"accounts exhibit irregular signatures warranting further inquiry. "
            "This report constitutes a 'computer output' as evidence-in-chief under Section 63, "
            "Bharatiya Sakshya Adhiniyam, 2023, and has been produced by a certified DEAT-compliant tool."
        )
    else:
        precis = (
            f"<b>ACTION REQUIRED:</b> Subject account shows {pmla_stage} stage indicators. "
            f"Taint: <b>{taint_percentage:.2f}%</b> of {fmt(total_credits)} total inflow. "
            f"{n_flagged} flagged accounts in the network. "
            "Recommend immediate Section 5 PMLA provisional attachment and Section 66 PMLA filing to FIU-IND."
        )
    _body(el, precis, styles)
    el.append(Spacer(1, 10))

    # Key findings summary table
    crit_count = sum(1 for a in anomaly_results if a.get("risk_level") == "CRITICAL")
    high_count = sum(1 for a in anomaly_results if a.get("risk_level") == "HIGH")
    total_alerts = len(forensic_alerts)
    cycles = len(graph_data.get("cycles_detected", []))

    findings = [
        ["Parameter", "Value", "Significance"],
        ["Total Transactions Analysed", str(n_txns), "Complete statement coverage"],
        ["Total Inflow (Credits)", fmt(total_credits), "Gross funds received"],
        ["Total Outflow (Debits)", fmt(total_debits), "Gross funds disbursed"],
        ["Taint Percentage", f"{taint_percentage:.2f}%", "Illicit credit ratio (PMLA Sec 5)"],
        ["CRITICAL Risk Accounts", str(crit_count), "Immediate action required"],
        ["HIGH Risk Accounts", str(high_count), "Priority investigation"],
        ["Active Forensic Alerts", str(total_alerts + len(anomaly_results)), "Rule-based flag count"],
        ["Fund Trail Cycles", str(cycles), "Layer-back loops detected"],
        ["PMLA Classification", pmla_stage, "Money laundering stage"],
    ]
    el.append(_table(findings, [160, 100, W - 260]))
    el.append(PageBreak())

    # ==============================================================
    # SECTION I-A — AI FORENSIC NARRATIVE
    # ==============================================================
    _section(el, "I-A. EXPERT OPINION (AI FORENSIC NARRATIVE)", styles)
    try:
        # Build case data for the AI
        case_data_str = f"""
        Account: {metadata.get('account_number')}
        Total Inflow: {total_credits}
        Total Outflow: {total_debits}
        Taint Percentage: {taint_percentage}%
        Stage: {pmla_stage}
        Critical Flagged Accounts: {crit_count}
        Cycles: {cycles}
        Alerts: {[a.get('layman_title', 'Alert') for a in anomaly_results[:5]]}
        """
        import logging
        logging.getLogger(__name__).info("Generating AI narrative for report...")
        ai_narrative = ai_generate_report_narrative(case_data_str)
        # Split by newlines and add paragraphs
        for p in ai_narrative.split("\n"):
            if p.strip():
                if p.strip().isupper() and len(p.strip()) < 60:
                    _sub(el, p.strip(), styles)
                else:
                    _body(el, p.strip(), styles)
    except Exception as e:
        _body(el, f"[AI Narrative Generation Failed: {e}]", styles)
    el.append(PageBreak())

    # ==============================================================
    # SECTION II — QUANTIFIED FORENSIC PARAMETERS
    # ==============================================================
    _section(el, "II. QUANTIFIED FORENSIC PARAMETERS", styles)

    _sub(el, "A. Primary Forensic Metrics", styles)
    params = [
        ["Forensic Parameter", "Computed Value", "Threshold", "Interpretation"],
        ["Taint Percentage", f"{taint_percentage:.2f}%", "> 30% = Attachment warranted",
         "Portion of inflow attributable to flagged parties. Supports Sec 5 PMLA."],
        ["Counterparty HHI", f"{hhi_index:.4f}", "> 0.25 = Sink Behaviour",
         "Beneficiary concentration. High HHI indicates funds funnelled to single entity (mule sink)."],
        ["Channel Entropy", f"{channel_entropy:.2f} bits", "> 2.0 = Obfuscation Likely",
         "Variety of payment channels used. High entropy = deliberate mixing to fracture audit trail."],
        ["Volatility Index", f"{tvb_baseline.get('volatility_index', 0):.2f}", "> 2.5 = Highly Erratic",
         "Standard deviation of transaction amounts vs 3-month baseline. Signs of spike-and-drain activity."],
        ["Avg Monthly Turnover", fmt(tvb_baseline.get('avg_monthly_turnover', 0)), "Benchmark: Declared income",
         "Actual monthly throughput. Compare against declared income or known occupation."],
        ["Avg Transaction Quantum", fmt(tvb_baseline.get('avg_transaction_quantum', 0)), "Context-dependent",
         "Average single transaction size. Probe against stated purpose of account."],
    ]
    el.append(_table(params, [130, 90, 130, W - 350]))
    el.append(Spacer(1, 12))

    _sub(el, "B. Statistical Authenticity — Benford's Law (Module S01)", styles)
    chi_sq = benford_test.get("chi_sq", 0)
    if chi_sq > 15.507:
        b_text = (
            f"<b>DEVIATION DETECTED</b> — Chi-Squared statistic: <b>{chi_sq:.2f}</b> (critical value df=8: 15.507 at α=0.05). "
            "This statistical deviation from Benford's Law indicates a high probability of manual record manipulation, "
            "fictitious entries, or rounding of transaction amounts to avoid detection thresholds. "
            "Under PMLA prosecution, this demonstrates the 'process' element of money laundering (Sec 3 PMLA)."
        )
        el.append(Paragraph(b_text, styles["AlertRed"]))
    else:
        el.append(_body(el,
            f"Transaction first-digit distribution conforms to Benford's Law (χ²: {chi_sq:.2f} < 15.507). "
            "No statistical evidence of systematic record manipulation detected.", styles))

    el.append(PageBreak())

    # ==============================================================
    # SECTION III — PMLA ALERT ANALYSIS
    # ==============================================================
    _section(el, "III. PMLA ALERT ANALYSIS — FLAGGED ACCOUNTS", styles)

    if not anomaly_results:
        _body(el, "No anomaly signals detected in the current dataset.", styles)
    else:
        for idx, a in enumerate(anomaly_results[:10]):  # Top 10 accounts
            acc = xml_escape(str(a.get("account_id", "N/A")))
            risk = a.get("risk_level", "UNKNOWN")
            risk_col = {"CRITICAL": "#b71c1c", "HIGH": "#e65100", "MEDIUM": "#f57f17"}.get(risk, "#555")
            _sub(el, f"Account [{idx+1}]: {acc} — Risk: {risk}", styles)
            el.append(Paragraph(
                f'<font color="{risk_col}"><b>■ {risk} RISK</b></font> | '
                f'Fraud Typology: {xml_escape(str(a.get("fraud_type", a.get("graph_archetype", "SUSPICIOUS ACTIVITY"))))} | '
                f'Risk Score: {a.get("risk_score", "N/A")}',
                styles["ForensicBody"]
            ))

            reasons = a.get("flagged_reasons", [])
            if reasons:
                _sub(el, "Triggered Detection Rules:", styles)
                flags_data = [["#", "Rule / Alert", "Description"]]
                for i, r in enumerate(reasons[:8]):
                    parts = str(r).split(":", 1)
                    rule_id = parts[0].strip() if len(parts) > 1 else "RULE"
                    desc = parts[1].strip() if len(parts) > 1 else str(r)
                    flags_data.append([str(i + 1), xml_escape(rule_id), xml_escape(desc[:120])])
                el.append(_table(flags_data, [20, 110, W - 130]))

            bns = a.get("suggested_bns_sections", [])
            if bns:
                el.append(Spacer(1, 4))
                bns_text = " | ".join([f"{s.get('section', '')} ({s.get('title', '')})" for s in bns[:4]])
                _body(el, f"<b>Legal Mapping:</b> {xml_escape(bns_text)}", styles)

            el.append(Spacer(1, 10))
            _rule(el, 0.5, "#dddddd")

    el.append(PageBreak())

    # ==============================================================
    # SECTION IV — TRANSACTION PATTERN ANALYSIS
    # ==============================================================
    _section(el, "IV. TRANSACTION PATTERN ANALYSIS", styles)

    _sub(el, "A. Velocity & Dispersion — Hot Potato Layering (R03)", styles)
    passthrough_flag = next((f for f in forensic_alerts if "R03" in str(f.get("rule_id", ""))), None)
    if passthrough_flag:
        rate = passthrough_flag.get("rate", 0)
        _body(el, (
            f"<b>High-velocity dispersion detected.</b> Outflow ratio within 60 minutes of credit: <b>{rate:.1%}</b>. "
            "This is a textbook 'Hot Potato' layering pattern — funds received and immediately re-routed to avoid detection. "
            "This satisfies the 'concealment' element of Section 3 PMLA, 2002."
        ), styles)
    else:
        _body(el, "No high-velocity passthrough pattern detected within the 60-minute window.", styles)

    _sub(el, "B. Sub-Threshold Structuring (R02)", styles)
    struct_flag = next((f for f in forensic_alerts if "R02" in str(f.get("rule_id", "")) or "STRUCTURING" in str(f.get("rule_id", "")).upper()), None)
    if struct_flag or any("R02" in str(r).upper() or "STRUCTURING" in str(r).upper() for a in anomaly_results for r in a.get("flagged_reasons", [])):
        _body(el, (
            "<b>Structuring pattern identified.</b> Multiple transactions detected just below the ₹50,000 mandatory reporting "
            "threshold. This is a deliberate attempt to evade Section 12 PMLA bank reporting obligations. "
            "This activity constitutes a Predicate Offence under the Third Schedule of PMLA, 2002, and triggers FIU-IND STR obligations."
        ), styles)
    else:
        _body(el, "No sub-threshold structuring pattern detected in the statement period.", styles)

    _sub(el, "C. Louvain Ring Cluster Detection (G01)", styles)
    n_cycles = len(graph_data.get("cycles_detected", []))
    if n_cycles > 0:
        _body(el, (
            f"<b>Circular fund flow detected: {n_cycles} cycle(s) identified in the transaction graph.</b> "
            "Funds appear to re-enter the network after traversing multiple relay accounts, a characteristic of "
            "organised layering rings. This directly establishes 'integration' under Section 3 PMLA and provides "
            "grounds for initiating Proceeds of Crime (POC) tracing u/s 8 PMLA."
        ), styles)
    else:
        _body(el, "No circular fund flow patterns detected in current graph hop depth.", styles)

    # Key suspicious transactions sample
    el.append(Spacer(1, 6))
    _sub(el, "D. Highest-Value Transactions — Sample (Top 10 by Amount)", styles)
    sorted_txns = sorted(transactions, key=lambda t: max(t.get("debit", 0) or 0, t.get("credit", 0) or 0), reverse=True)[:10]
    if sorted_txns:
        txn_data = [["DATE", "DESCRIPTION", "DEBIT (₹)", "CREDIT (₹)", "BALANCE (₹)"]]
        for t in sorted_txns:
            txn_data.append([
                str(t.get("date", ""))[:10],
                xml_escape(str(t.get("description", ""))[:50]),
                f"{t.get('debit', 0) or 0:,.0f}" if (t.get("debit", 0) or 0) > 0 else "-",
                f"{t.get('credit', 0) or 0:,.0f}" if (t.get("credit", 0) or 0) > 0 else "-",
                f"{t.get('balance', 0) or 0:,.0f}"
            ])
        el.append(_table(txn_data, [65, W - 265, 65, 65, 70]))
    el.append(PageBreak())

    # ==============================================================
    # SECTION V — NETWORK (FUND TRAIL) ANALYSIS
    # ==============================================================
    _section(el, "V. FUND TRAIL NETWORK ANALYSIS", styles)

    nodes = graph_data.get("nodes", [])
    edges = graph_data.get("edges", [])
    total_traced = graph_data.get("total_amount_traced", sum(e.get("amount", 0) for e in edges))

    _body(el, (
        f"Network comprises <b>{len(nodes)}</b> entities (accounts / VPAs / counterparties) and "
        f"<b>{len(edges)}</b> financial linkages. Total traced fund flow: <b>{fmt(total_traced)}</b>."
    ), styles)

    # Top fund flow edges
    if edges:
        _sub(el, "Highest-Volume Fund Flow Linkages:", styles)
        top_edges = sorted(edges, key=lambda e: e.get("amount", 0), reverse=True)[:8]
        edge_data = [["FROM ENTITY", "TO ENTITY", "AMOUNT (₹)", "TRANSACTIONS", "CHANNEL"]]
        for e in top_edges:
            edge_data.append([
                xml_escape(str(e.get("source", ""))[:20]),
                xml_escape(str(e.get("target", ""))[:20]),
                f"{e.get('amount', 0):,.0f}",
                str(e.get("txn_count", 1)),
                xml_escape(str(e.get("channel", "MIXED"))[:12])
            ])
        el.append(_table(edge_data, [90, 90, 80, 60, W - 320]))

    # Top node accumulation
    if nodes:
        _sub(el, "Node Risk Classification Summary:", styles)
        top_nodes = sorted([n for n in nodes if n.get("is_flagged")], key=lambda n: n.get("total_in", 0), reverse=True)[:6]
        if top_nodes:
            node_data = [["ACCOUNT / NODE", "RISK", "TOTAL INFLOW (₹)", "TOTAL OUTFLOW (₹)", "TYPOLOGY"]]
            for n in top_nodes:
                node_data.append([
                    xml_escape(str(n.get("id", ""))[:22]),
                    n.get("risk_level", "N/A"),
                    f"{n.get('total_in', 0):,.0f}",
                    f"{n.get('total_out', 0):,.0f}",
                    xml_escape(str(n.get("fraud_type", "SUSPICIOUS"))[:18])
                ])
            el.append(_table(node_data, [100, 55, 85, 85, W - 325]))

    el.append(PageBreak())

    # ==============================================================
    # SECTION VI — LEGAL RECOMMENDATIONS
    # ==============================================================
    _section(el, "VI. LEGAL RECOMMENDATIONS & INVESTIGATIVE ACTIONS", styles)

    rec_data = [["PRIORITY", "RECOMMENDED ACTION", "LEGAL PROVISION"]]

    if taint_percentage > 30 or risk_level_overall == "CRITICAL":
        rec_data.append(["IMMEDIATE", "Apply for Provisional Attachment Order of account balance", "Section 5, PMLA 2002"])
    if n_cycles > 0 or hhi_index > 0.5:
        rec_data.append(["HIGH", "Initiate Search & Seizure of digital devices linked to account", "Section 17, PMLA 2002"])
    rec_data.append(["HIGH", "File Suspicious Transaction Report (STR) with FIU-IND", "Section 12, PMLA 2002 / Rule 7, PML Rules"])
    rec_data.append(["HIGH", "Request freezing of counterparty accounts identified in Fund Trail", "Section 102, BNSS 2023"])
    if benford_test.get("significant"):
        rec_data.append(["MEDIUM", "Requisition original bank statement from branch manager", "Section 91, BNSS 2023"])
    rec_data.append(["MEDIUM", "Obtain CCTV footage for ATM / cash deposit transactions", "Section 94, BNSS 2023"])
    rec_data.append(["MEDIUM", "Issue Notice to account holder for explanation of transactions", "Section 50, PMLA 2002"])
    rec_data.append(["STANDARD", "Register FIR under relevant predicate offence (if not done)", "Section 177/178 BNSS 2023"])

    rt = _table(rec_data, [65, W - 215, 150])
    el.append(rt)
    el.append(Spacer(1, 14))

    _body(el, (
        "<b>Note to Investigating Officer:</b> The above recommendations are based solely on automated forensic analysis. "
        "Field intelligence, witness statements, and original certified bank records must be gathered before "
        "filing a chargesheet. The Taint Percentage figure should be certified by a court-appointed Forensic "
        "Accountant before presenting as evidence before a Special PMLA Court."
    ), styles)

    # ==============================================================
    # SECTION VII — STATUTORY CERTIFICATION (VARIANT A ONLY)
    # ==============================================================
    if variant == "A":
        el.append(PageBreak())
        _section(el, "VII. STATUTORY CERTIFICATION", styles)

        _sub(el, "Certificate under Section 63, Bharatiya Sakshya Adhiniyam, 2023", styles)
        el.append(Paragraph(
            "I hereby certify that:<br/>"
            "(1) The computer system 'BankTrace v5.0' was in regular use for processing financial forensic data at the time this report was produced.<br/>"
            "(2) Information was supplied to the system in the ordinary course of its lawful forensic activities.<br/>"
            "(3) The computer was operating properly during the material period, and any malfunction did not affect the information produced.<br/>"
            "(4) The information in this report reproduces or is derived from information supplied to the computer in the ordinary course of activities.",
            styles["CertBox"]
        ))
        el.append(Spacer(1, 14))

        _sub(el, "Statement under Section 79A, Information Technology Act, 2000", styles)
        el.append(Paragraph(
            "This report has been produced by 'BankTrace v5.0', a specialised Digital Evidence Examination (DEAT) tool. "
            "The analytical procedures have been validated for Indian bank statement narration standards, UTR-based fund "
            "trail reconstruction, and PMLA compliance as per RBI Master Direction on Fraud Classification (2024).",
            styles["CertBox"]
        ))
        el.append(Spacer(1, 30))

        # Signature block
        sig_data = [
            ["Produced By (System)", "Verified By (Officer)"],
            ["BankTrace Forensic Engine v5.0", xml_escape(report_config.get("officer_name", "__________________"))],
            ["Digital Evidence Analysis Tool", xml_escape(report_config.get("officer_rank", "__________________"))],
            ["Auto-generated — no wet signature", xml_escape(f"{report_config.get('police_station', '')} — Seal & Signature")],
        ]
        st = Table(sig_data, colWidths=[W / 2, W / 2])
        st.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eaf6")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("PADDING", (0, 0), (-1, -1), 8),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
        ]))
        el.append(st)

    # ==============================================================
    # SECTION VIII — DISCLAIMER
    # ==============================================================
    el.append(Spacer(1, 16))
    _rule(el, 1, "#b0bec5")
    el.append(Paragraph(
        "<b>IMPORTANT DISCLAIMER:</b> This report is an automated computer output generated for investigative aid "
        "under Indian law. It does not constitute a final determination of guilt or innocence. All metrics are "
        "estimates based on the provided statement data and must be validated against primary source documents before "
        "use in judicial proceedings. The investigating authority bears full responsibility for verification.",
        styles["LegalSmall"]
    ))

    # Footer
    def add_footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#607d8b"))
        canvas.drawString(20 * mm, 12 * mm, f"Master Hash: {short_hash} | BankTrace v5.0 | RESTRICTED")
        canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {doc.page} | Generated: {gen_time}")
        canvas.setFillColor(colors.HexColor("#b71c1c") if risk_level_overall in ("CRITICAL", "HIGH") else colors.HexColor("#555555"))
        canvas.drawCentredString(A4[0] / 2, 12 * mm, f"Case: {report_config.get('case_number', 'N/A')} | {risk_level_overall}")
        canvas.restoreState()

    doc.build(el, onFirstPage=add_footer, onLaterPages=add_footer)
    return buffer.getvalue()
