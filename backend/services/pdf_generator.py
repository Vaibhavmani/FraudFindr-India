"""
Synthetic PDF bank statement generator for SBI and HDFC formats.

Uses reportlab to create realistic-looking bank statement PDFs with
optional password protection for demo/testing purposes.
"""
import io
import random
from datetime import datetime, timedelta
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm, cm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.pdfbase import pdfmetrics

from services.synthetic_data import (
    generate_accounts, _generate_legitimate_transactions,
    _generate_fraud_patterns, _random_account_number,
    _format_date_sbi, _format_date_hdfc, INDIAN_NAMES
)


# ────────────────────────────────────────────────────────────
# Styles
# ────────────────────────────────────────────────────────────

def _get_styles():
    """Return paragraph styles for the PDF."""
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        "BankTitle", parent=styles["Heading1"],
        fontSize=16, textColor=colors.HexColor("#1a237e"),
        alignment=TA_CENTER, spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        "BankSubtitle", parent=styles["Normal"],
        fontSize=9, textColor=colors.HexColor("#555555"),
        alignment=TA_CENTER, spaceAfter=12,
    ))
    styles.add(ParagraphStyle(
        "SectionTitle", parent=styles["Heading2"],
        fontSize=11, textColor=colors.HexColor("#1a237e"),
        spaceBefore=12, spaceAfter=6,
    ))
    styles.add(ParagraphStyle(
        "InfoLabel", parent=styles["Normal"],
        fontSize=9, textColor=colors.HexColor("#666666"),
    ))
    styles.add(ParagraphStyle(
        "InfoValue", parent=styles["Normal"],
        fontSize=9, textColor=colors.HexColor("#111111"),
        fontName="Helvetica-Bold",
    ))
    styles.add(ParagraphStyle(
        "Footer", parent=styles["Normal"],
        fontSize=7, textColor=colors.HexColor("#999999"),
        alignment=TA_CENTER,
    ))
    return styles


# ────────────────────────────────────────────────────────────
# SBI Statement
# ────────────────────────────────────────────────────────────

def _build_sbi_content(styles, transactions, account_info):
    """Build the platypus flowables for an SBI statement."""
    elements = []

    # Bank header
    elements.append(Paragraph("STATE BANK OF INDIA", styles["BankTitle"]))
    elements.append(Paragraph(
        "Account Statement  •  The Banker to Every Indian",
        styles["BankSubtitle"],
    ))
    elements.append(HRFlowable(
        width="100%", thickness=1.5,
        color=colors.HexColor("#1a237e"), spaceAfter=10,
    ))

    # Account info section
    elements.append(Paragraph("Account Details", styles["SectionTitle"]))
    info_data = [
        ["Account Number:", account_info["number"],
         "Account Holder:", account_info["holder"]],
        ["IFSC Code:", account_info["ifsc"],
         "Branch:", account_info["branch"]],
        ["Statement Period:", account_info["period"],
         "CIF Number:", account_info["cif"]],
    ]
    info_table = Table(info_data, colWidths=[85, 130, 85, 130])
    info_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#666666")),
        ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#666666")),
        ("TEXTCOLOR", (1, 0), (1, -1), colors.HexColor("#111111")),
        ("TEXTCOLOR", (3, 0), (3, -1), colors.HexColor("#111111")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 10))

    # Transaction table
    elements.append(Paragraph("Transaction Statement", styles["SectionTitle"]))
    header = ["Txn Date", "Value Date", "Description", "Ref No./Cheque No.",
              "Debit", "Credit", "Balance"]
    table_data = [header]

    for txn in transactions:
        table_data.append([
            txn["date_formatted"],
            txn["value_date_formatted"],
            Paragraph(txn["description"][:55], ParagraphStyle(
                "cell", fontSize=7, leading=8)),
            txn["reference"][:12],
            f'₹{txn["debit"]:,.2f}' if txn["debit"] > 0 else "",
            f'₹{txn["credit"]:,.2f}' if txn["credit"] > 0 else "",
            f'₹{txn["balance"]:,.2f}',
        ])

    col_widths = [52, 52, 140, 65, 55, 55, 62]
    txn_table = Table(table_data, colWidths=col_widths, repeatRows=1)
    txn_table.setStyle(TableStyle([
        # Header
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a237e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        # Body
        ("FONTSIZE", (0, 1), (-1, -1), 7),
        ("ALIGN", (4, 1), (6, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f5f5ff")]),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cccccc")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    elements.append(txn_table)
    elements.append(Spacer(1, 15))

    # Footer
    elements.append(HRFlowable(
        width="100%", thickness=0.5,
        color=colors.HexColor("#cccccc"), spaceAfter=5,
    ))
    elements.append(Paragraph(
        "This is a computer-generated statement and does not require a signature. "
        "State Bank of India — Generated for demonstration purposes only.",
        styles["Footer"],
    ))

    return elements


# ────────────────────────────────────────────────────────────
# HDFC Statement
# ────────────────────────────────────────────────────────────

def _build_hdfc_content(styles, transactions, account_info):
    """Build the platypus flowables for an HDFC statement."""
    elements = []

    # Bank header
    elements.append(Paragraph("HDFC BANK", styles["BankTitle"]))
    elements.append(Paragraph(
        "Account Statement  •  We Understand Your World",
        styles["BankSubtitle"],
    ))
    elements.append(HRFlowable(
        width="100%", thickness=1.5,
        color=colors.HexColor("#004b87"), spaceAfter=10,
    ))

    # Account info section
    elements.append(Paragraph("Account Information", styles["SectionTitle"]))
    info_data = [
        ["Account No.:", account_info["number"],
         "Customer Name:", account_info["holder"]],
        ["IFSC:", account_info["ifsc"],
         "Branch:", account_info["branch"]],
        ["Period:", account_info["period"],
         "Customer ID:", account_info["cif"]],
    ]
    info_table = Table(info_data, colWidths=[85, 130, 85, 130])
    info_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#666666")),
        ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#666666")),
        ("TEXTCOLOR", (1, 0), (1, -1), colors.HexColor("#111111")),
        ("TEXTCOLOR", (3, 0), (3, -1), colors.HexColor("#111111")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 10))

    # Transaction table
    elements.append(Paragraph("Statement of Transactions", styles["SectionTitle"]))
    header = ["Date", "Narration", "Chq./Ref.No.", "Value Dt",
              "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"]
    table_data = [header]

    for txn in transactions:
        table_data.append([
            txn["date_formatted"],
            Paragraph(txn["description"][:55], ParagraphStyle(
                "cell", fontSize=7, leading=8)),
            txn["reference"][:12],
            txn["value_date_formatted"],
            f'₹{txn["debit"]:,.2f}' if txn["debit"] > 0 else "",
            f'₹{txn["credit"]:,.2f}' if txn["credit"] > 0 else "",
            f'₹{txn["balance"]:,.2f}',
        ])

    col_widths = [48, 145, 60, 48, 60, 55, 62]
    txn_table = Table(table_data, colWidths=col_widths, repeatRows=1)
    txn_table.setStyle(TableStyle([
        # Header
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#004b87")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        # Body
        ("FONTSIZE", (0, 1), (-1, -1), 7),
        ("ALIGN", (4, 1), (6, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f0f6ff")]),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cccccc")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    elements.append(txn_table)
    elements.append(Spacer(1, 15))

    # Footer
    elements.append(HRFlowable(
        width="100%", thickness=0.5,
        color=colors.HexColor("#cccccc"), spaceAfter=5,
    ))
    elements.append(Paragraph(
        "This is a system-generated statement and does not require a signature. "
        "HDFC Bank Ltd. — Generated for demonstration purposes only.",
        styles["Footer"],
    ))

    return elements


# ────────────────────────────────────────────────────────────
# Main generator
# ────────────────────────────────────────────────────────────

def _generate_pdf_transactions(bank_format: str, num_txns: int = 30):
    """Generate synthetic transactions formatted for PDF rendering."""
    accounts = generate_accounts(6)
    start_date = datetime(2025, 1, 1)

    legit = _generate_legitimate_transactions(accounts, start_date, int(num_txns * 0.8))
    fraud = _generate_fraud_patterns(accounts, start_date, int(num_txns * 0.2))

    all_txns = legit + fraud
    all_txns.sort(key=lambda t: t["date"])

    running_balance = round(random.uniform(80000, 250000), 2)
    formatted = []

    for txn in all_txns:
        running_balance = round(running_balance - txn["debit"] + txn["credit"], 2)
        if running_balance < 0:
            running_balance = round(random.uniform(20000, 80000), 2)

        if bank_format == "SBI":
            date_fmt = _format_date_sbi(txn["date"])
        else:
            date_fmt = _format_date_hdfc(txn["date"])

        formatted.append({
            "date_formatted": date_fmt,
            "value_date_formatted": date_fmt,
            "description": txn["description"],
            "reference": txn["reference"],
            "debit": txn["debit"],
            "credit": txn["credit"],
            "balance": running_balance,
        })

    return formatted, accounts[0]


def generate_sample_pdf(
    bank_format: str = "SBI",
    password: str | None = None,
    num_transactions: int = 30,
) -> bytes:
    """
    Generate a realistic bank statement PDF.

    Args:
        bank_format: "SBI" or "HDFC"
        password: Optional password to encrypt the PDF
        num_transactions: Number of synthetic transactions

    Returns:
        PDF file bytes
    """
    buf = io.BytesIO()
    styles = _get_styles()

    # Build document
    encrypt_param = password if password else None
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        title=f"{bank_format} Bank Statement",
        author="FraudFindr India — Demo",
        encrypt=encrypt_param,
    )

    # Generate data
    transactions, primary_account = _generate_pdf_transactions(
        bank_format, num_transactions
    )

    # Account info
    account_info = {
        "number": primary_account["number"],
        "holder": primary_account["holder"],
        "ifsc": primary_account["ifsc"],
        "branch": f'{random.choice(["Connaught Place", "Bandra West", "Koramangala", "T Nagar", "Salt Lake"])} Branch',
        "period": "01 Jan 2025 to 31 Mar 2025",
        "cif": "".join(random.choices("0123456789", k=11)),
    }

    # Build content based on bank
    if bank_format == "SBI":
        elements = _build_sbi_content(styles, transactions, account_info)
    else:
        elements = _build_hdfc_content(styles, transactions, account_info)

    doc.build(elements)
    return buf.getvalue()
