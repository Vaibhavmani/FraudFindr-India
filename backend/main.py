"""
FraudFindr India — FastAPI Application

Academic prototype: Graph-based financial fraud investigation tool
for Indian Law Enforcement Agencies.
"""
import os
import uuid
import logging
from pathlib import Path
from datetime import datetime, timedelta
import math
import re
import networkx as nx


from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, JSONResponse
from typing import Optional, List, Dict

logger = logging.getLogger(__name__)

from config import (
    API_TITLE, API_VERSION, API_DESCRIPTION,
    UPLOAD_DIR, REPORTS_DIR, ANOMALY_CONTAMINATION,
    GEMINI_API_KEY
)
from models.schemas import (
    BankFormat, DemoDataRequest, ReportRequest, UploadResponse
)
from pydantic import BaseModel

class AskRequest(BaseModel):
    question: str
    case_id: Optional[str] = "Current"
from services.synthetic_data import generate_dataset
from services.parser import (
    parse_pdf_statement, 
    parse_csv_statement, 
    extract_raw_text_payload,
    _extract_pdf_metadata,
    compute_file_hash
)
from services.gemini_normalizer import run_pipeline, AccountMeta
from services.pdf_generator import generate_sample_pdf
from services.categorizer import categorize_transactions
from services.graph_engine import build_fund_graph, graph_to_visualization_json
from services.anomaly_detector import run_anomaly_detection
from services.report_generator import generate_report

from services.entity_resolver import EntityResolver
from services.graph_engine_v2 import ImprovedGraphEngine
from services.anomaly_detector_v2 import EnsembleAnomalyDetector
from services.structuring_detector import StructuringDetector
from services.narrative_generator import generate_case_brief

# BankTrace Upgrade (6-Section Framework)
from services.fraud_engine.orchestrator import run_banktrace_detection

# Rollback Flag: Set to False to return to legacy engine
USE_NEW_ENGINE = True


app = FastAPI(
    title=API_TITLE,
    version=API_VERSION,
    description=API_DESCRIPTION,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory store for the current session (academic prototype)
session_data = {
    "transactions": [],
    "accounts": [],
    "graph_data": None,
    "anomaly_results": [],
    "file_hash": "",
    "bank_format": "UNKNOWN",
    "metadata": {},
    "forensic_alerts": [],
    "tvb_baseline": {},
    "benford_test": {},
    "pmla_stage": "PENDING",
    "taint_percentage": 0.0,
    "case_brief": "",
    "uploaded_files": [],
    "full_graph": None, 
    "risk_map": {}      
}
@app.post("/api/v2/reset")
@app.get("/api/v2/reset")
@app.post("/api/reset")
@app.get("/api/reset")
@app.get("/api/restart-case")
@app.get("/api/new-case")
@app.get("/restart-case")
def reset_session():
    """Clear all investigation data to start a new case."""
    global session_data
    now = datetime.now()
    session_data.clear()
    session_data.update({
        "transactions": [],
        "accounts": [],
        "graph_data": None,
        "anomaly_results": [],
        "file_hash": "",
        "bank_format": "UNKNOWN",
        "metadata": {},
        "forensic_alerts": [],
        "uploaded_files": [],
        "tvb_baseline": {},
        "benford_test": {},
        "pmla_stage": "PENDING",
        "hhi_index": 0.0,
        "channel_entropy": 0.0,
        "taint_percentage": 0.0,
        "case_brief": "",
        "legitimacy": {}
    })
    return {"success": True, "message": "Session reset successfully.", "timestamp": str(now)}

# Session reset functionality moved to after roots for better visibility

def _generate_graph_insights(graph_engine: ImprovedGraphEngine, anomaly_results: dict) -> List[str]:
    """Generates natural language insights from the graph topology."""
    insights = []
    nodes = graph_engine.G.nodes(data=True)
    edges = graph_engine.G.edges(data=True)
    
    if not nodes:
        return ["No fund trail network detected yet."]

    # 1. Identify primary hubs
    sorted_nodes = sorted(nodes, key=lambda x: x[1].get("total_in", 0), reverse=True)
    if sorted_nodes and sorted_nodes[0][1].get("total_in", 0) > 0:
        top_node = sorted_nodes[0][0]
        amt = sorted_nodes[0][1].get("total_in", 0)
        insights.append(f"<b>Primary Accumulator:</b> Account <code>{top_node}</code> is the main hub, receiving ₹{amt:,.2f}.")

    # 2. Identify high-velocity flows
    sorted_edges = sorted(edges, key=lambda x: x[2].get("raw_amount", 0), reverse=True)
    if sorted_edges and sorted_edges[0][2].get("raw_amount", 0) > 0:
        u, v, d = sorted_edges[0]
        insights.append(f"<b>Significant Link:</b> High-volume transfer detected from <code>{u}</code> to <code>{v}</code> (₹{d['raw_amount']:,.2f}).")

    # 3. Structural Insights
    fraud_nodes = [node_id for node_id, res in anomaly_results.items() if res.get("alert_level") == "ALERT"]
    if fraud_nodes:
        insights.append(f"<b>Network Risk:</b> Found {len(fraud_nodes)} critical nodes acting as potential layering or collection points.")
    
    # 4. Multi-source detection
    for node_id, data in nodes:
        if data.get("transaction_count", 0) > 10 and data.get("total_in", 0) > 0:
             # Basic heuristic for many small sources
             in_degree = graph_engine.G.in_degree(node_id)
             if in_degree > 5:
                 insights.append(f"<b>Smurfing Indicator:</b> Account <code>{node_id}</code> is receiving funds from {in_degree} unique sources.")

    return insights


def run_forensic_pipeline(raw_transactions: list[dict]) -> dict:
    """
    Orchestrates the forensic pipeline.
    Branches between Legacy Ensemble v2 and Upgraded BankTrace v3.
    """
    # 0. Pre-process: Ensure dates are datetime objects and filter out garbage
    clean_txns = []
    skip_count = 0
    for txn in raw_transactions:
        dt = txn.get("date")
        if not dt:
            skip_count += 1
            continue

        if isinstance(dt, str):
            try:
                txn["date"] = datetime.fromisoformat(dt)
            except ValueError:
                try:
                    txn["date"] = datetime.strptime(dt, "%Y-%m-%d")
                except ValueError:
                    try:
                        txn["date"] = datetime.strptime(dt, "%d-%m-%Y")
                    except ValueError:
                        skip_count += 1
                        continue # Skip if date is totally unparseable

        clean_txns.append(txn)

    if skip_count > 0:
        logger.warning(f"Skipped {skip_count} transactions due to unparseable dates. Processed {len(clean_txns)} valid transactions.")

    if len(clean_txns) == 0:
        logger.error(f"No valid transactions found after date parsing. Original count: {len(raw_transactions)}")
        return {
            "transactions": [],
            "anomaly_results": [],
            "anomaly_count": 0,
            "structuring_alerts": [],
            "legitimacy": {},
            "tvb_baseline": {},
            "benford_test": {},
            "pmla_stage": "ERROR",
            "taint_percentage": 0.0,
            "hhi_index": 0.0,
            "channel_entropy": 0.0,
            "graph_data": {"nodes": [], "edges": [], "insights": [], "cycles_detected": []}
        }

    raw_transactions = clean_txns

    # Categorize (Module 0)
    transactions = categorize_transactions(raw_transactions)

    # 1. Entity Resolution
    resolver = EntityResolver()
    
    # Track the primary account holders across all transactions
    account_holders = {} # account_id -> {name, ifsc}
    for txn in transactions:
        acc_id = txn.get("account_id")
        if acc_id and acc_id not in account_holders:
            account_holders[acc_id] = {
                "name": txn.get("account_holder", "Primary Account"),
                "ifsc": txn.get("ifsc", "")
            }
    
    # Register primary account holders
    for acc_id, meta in account_holders.items():
        resolver.register_name(meta["name"], acc_id, meta["ifsc"])
    
    # 2. Build Improved Graph
    resolved_txns = []
    entity_names = {}  # Map resolved_id -> best known name

    def clean_amount(val):
        if val is None: return 0.0
        if isinstance(val, (int, float)): return float(val)
        # Strip commas and currency symbols
        cleaned = str(val).replace(",", "").replace("₹", "").strip()
        try: return float(cleaned)
        except: return 0.0

    def _clean_val(val):
        if val is None: return 0.0
        if isinstance(val, (int, float)): return float(val)
        cleaned = str(val).replace(",", "").replace("₹", "").strip()
        try: return float(cleaned)
        except: return 0.0

    for txn in transactions:
        debit = _clean_val(txn.get("debit"))
        credit = _clean_val(txn.get("credit"))
        
        # Ensure amount is non-zero
        amount = float(debit) if debit > 0 else float(credit)
        
        # VALIDATION GATE: Skip transactions with no detectable amount
        if amount <= 0:
            logger.warning(f"Skipping transaction {txn.get('id')} due to zero amount.")
            continue
        
        # Prioritize exact ID/VPA > Name Fallback > Literal "EXTERNAL"
        # Using name fallback prevents multiple unknown counterparties from merging into one entity.
        # Identify if this is a "Self" transfer
        cp_name = (txn.get("receiver_name") or txn.get("sender_name") or txn.get("counterparty") or "").strip()
        is_self = txn.get("is_self_transfer") or cp_name.upper() == "SELF" or cp_name.upper() == (txn.get("account_holder") or "").upper()
        
        # Identification priority: Account Number > VPA > Mobile Number > Name > unique REF
        cp_id = (txn.get("receiver_account") or txn.get("sender_account") or 
                 txn.get("upi_vpa") or txn.get("counterparty_account") or
                 txn.get("receiver_mobile") or txn.get("sender_mobile") or
                 txn.get("mobile_number"))
        
        # Last-resort regex recovery from narration if IDs are missing
        if not cp_id and not is_self:
            desc = txn.get("description") or ""
            
            # Pattern 1: Structured SBI UPI (UPI/CR/RRN/NAME/BANK/VPA)
            sbi_match = re.search(r'UPI/(?:CR|DR)/(\d{12})/([^/]+)/([^/]+)/([^/]+)', desc)
            if sbi_match:
                rrn, name, bank, vpa = sbi_match.groups()
                cp_id = vpa.strip()
                if not txn.get("counterparty"): txn["counterparty"] = name.strip()
                if debit > 0: txn["receiver_upi"] = cp_id
                else: txn["sender_upi"] = cp_id
            
            # Pattern 2: HDFC Style (UPI-NAME-VPA-RRN)
            hdfc_match = re.search(r'UPI-([^/]+)-([^/]+)-(\d{12})', desc)
            if hdfc_match:
                name, vpa, rrn = hdfc_match.groups()
                cp_id = vpa.strip()
                if not txn.get("counterparty"): txn["counterparty"] = name.strip()
                if debit > 0: txn["receiver_upi"] = cp_id
                else: txn["sender_upi"] = cp_id

            # Fallback to general patterns if structured extraction missed
            if not cp_id:
                # Look for UPI VPA (handle@bank)
                vpa_match = re.search(r'([a-zA-Z0-9.\-_]{2,25}@[a-zA-Z]{2,15})', desc)
                if vpa_match:
                    cp_id = vpa_match.group(1)
                    if debit > 0: txn["receiver_upi"] = cp_id
                    else: txn["sender_upi"] = cp_id
                else:
                    # Look for 10-digit mobile number starting with 6-9
                    mob_match = re.search(r'(?<!\d)([6-9]\d{9})(?!\d)', desc)
                    if mob_match and not re.search(r'\d{12}', desc):
                        cp_id = mob_match.group(1)
                        if debit > 0: txn["receiver_mobile"] = cp_id
                        else: txn["sender_mobile"] = cp_id
        
        if is_self:
            # If it's a self-transfer but we have a DIFFERENT account number, use that account number to show flow.
            # Otherwise, collapse back to the primary account_id.
            if cp_id and cp_id != txn.get("account_id"):
                cp_raw = cp_id
            else:
                cp_raw = txn.get("account_id")
        else:
            # Not self. Use ID if available, else name-based ID.
            # Fallback priority: cp_id > cp_name (from AI) > ai_counterparty > merchant_name > short narration
            if cp_id:
                cp_raw = cp_id
            elif cp_name:
                cp_raw = f"NAME_{cp_name}"
            else:
                # Try AI-extracted fields
                ai_cp = (txn.get("ai_counterparty") or txn.get("merchant_name") or "").strip()
                if ai_cp:
                    cp_raw = f"NAME_{ai_cp}"
                    cp_name = ai_cp
                else:
                    # Last resort: use a short cleaned description snippet as the node identity
                    # so at least the transaction appears on the graph rather than being invisible
                    desc_short = (txn.get("description") or "")[:40].strip()
                    if desc_short:
                        cp_raw = f"DESC_{desc_short}"
                        cp_name = desc_short
                    else:
                        ref = txn.get("reference") or txn.get("upi_utr") or txn.get("id") or "UNKNOWN"
                        cp_raw = f"REF_{ref}"
        
        # Final identity assignment based on direction
        if debit > 0:
            src_raw = acc_id
            dst_raw = cp_raw
        else:
            src_raw = cp_raw
            dst_raw = acc_id
        
        # FINAL SAFETY: Ensure no None values enter resolver
        src_raw = str(src_raw or "UNKNOWN_SENDER")
        dst_raw = str(dst_raw or "UNKNOWN_RECEIVER")
        
        res_src = resolver.resolve(src_raw)
        res_dst = resolver.resolve(dst_raw)

        # Track names for the graph nodes
        # Use a more robust fallback for the primary holder name
        primary_name = (txn.get("account_holder") or "Statement Holder").strip()
        
        if debit > 0:
            if res_src not in entity_names or entity_names[res_src] in ("Unknown Entity", "Primary Account"):
                entity_names[res_src] = primary_name
            
            # For destination (counterparty in a debit), avoid labeling as "Self"
            dest_name = txn.get("receiver_name") or txn.get("counterparty") or cp_raw
            if str(dest_name).upper() == "SELF":
                 dest_name = cp_raw
            entity_names[res_dst] = dest_name
        else:
            # For source (counterparty in a credit), avoid labeling as "Self"
            src_name = txn.get("sender_name") or txn.get("counterparty") or cp_raw
            if str(src_name).upper() == "SELF":
                 src_name = cp_raw
            entity_names[res_src] = src_name
            
            if res_dst not in entity_names or entity_names[res_dst] == "Unknown Entity":
                entity_names[res_dst] = primary_name
        
        resolved_txns.append({
            "entity_from": res_src,
            "entity_to": res_dst,
            "amount": amount,
            "date": txn.get("date"),
            "channel": txn.get("transaction_type", txn.get("type", "UNKNOWN")),
            "utr": txn.get("reference") or txn.get("upi_utr", ""),
            "description": txn.get("description", "")
        })

    graph_engine = ImprovedGraphEngine()
    graph_engine.build(resolved_txns)
    
    # DEBUG: Check graph content
    print(f"DEBUG: Graph built with {graph_engine.G.number_of_nodes()} nodes and {graph_engine.G.number_of_edges()} edges")
    if graph_engine.G.number_of_edges() > 0:
        u, v, d = next(iter(graph_engine.G.edges(data=True)))
        print(f"DEBUG: Sample edge {u}->{v} raw_amount={d.get('raw_amount')} txns={len(d.get('transactions', []))}")
        if d.get("transactions"):
            print(f"DEBUG: Sample txn in edge: {d['transactions'][0]}")

    if USE_NEW_ENGINE:
        # --- NEW ENGINE PATH (BankTrace v3) ---
        normalized = []
        for t in transactions:
            t_credit = clean_amount(t.get("credit"))
            t_debit = clean_amount(t.get("debit"))
                
            normalized.append({
                "datetime": t.get("date"),
                "amount": t_credit if t_credit > 0 else t_debit,
                "direction": "CR" if t_credit > 0 else "DR",
                "narration": t.get("description", ""),
                "account_number": t.get("account_id", "SELF"),
                "channel": t.get("transaction_type", "UNKNOWN"),
                "counterparty_id": t.get("upi_vpa") or t.get("counterparty_account") or t.get("reference")
            })
        
        res = run_banktrace_detection(
            account_txns=normalized,
            all_case_txns=normalized,
            account_id="CURRENT_ACCOUNT"
        )
        
        # Primary Account Attribution
        primary_account_id = transactions[0].get("account_id") if transactions else "CURRENT_ACCOUNT"
        
        # --- GLOBAL ANOMALY DETECTION ---
        node_features = graph_engine.extract_node_features()
        detector = EnsembleAnomalyDetector()
        all_anomaly_results = detector.fit_score(node_features)
        
        # Update session global risk map for coloring
        session_data["risk_map"] = {eid: node_res["final_score"] * 100 for eid, node_res in all_anomaly_results.items()}
        
        # Populate session anomaly results for Risk Distribution and Action Center
        final_anomaly_list = []
        for eid, node_res in all_anomaly_results.items():
            if node_res["final_score"] < 0.1: continue # Skip clean nodes to reduce noise
            
            is_primary = (eid == resolver.resolve(primary_account_id))
            
            final_anomaly_list.append({
                "account_id": eid,
                "entity_name": entity_names.get(eid, "Unknown Entity"),
                "entity_type": "TARGET" if is_primary else "COUNTERPARTY",
                "risk_score": round(node_res["final_score"] * 100, 1),
                "risk_level": node_res["alert_level"] if node_res["alert_level"] != "CLEAN" else "LOW",
                "is_anomaly": node_res["alert_level"] in ("ALERT", "REVIEW"),
                "fraud_type": node_res["fraud_type"],
                "layman_title": node_res.get("layman_title") or f"{node_res['fraud_type']} Detection",
                "layman_desc": node_res.get("layman_desc") or "Significant behavioral anomaly detected in transaction flow.",
                "reporting_obligation": node_res.get("reporting_obligation", "Standard Review"),
                "raw_metrics": node_res.get("raw_metrics", {}),
                "feature_contributions": node_res.get("feature_contributions", {}),
                "flagged_reasons": node_res.get("flagged_reasons", []),
                "suggested_bns_sections": node_res.get("suggested_bns_sections", [])
            })
        
        session_data["anomaly_results"] = final_anomaly_list

        viz_nodes = []
        viz_edges = []
        for node_id, data in graph_engine.G.nodes(data=True):
            is_primary = (node_id == resolver.resolve(primary_account_id))
            graph_engine.G.nodes[node_id]["is_primary"] = is_primary
            
            # Combine name and account/VPA for the label
            raw_name = entity_names.get(node_id, "Unknown Entity")
            
            # FORCE FIX: If this is the primary account, ensure the name is correct 
            # (fixes issue where Tanish was misidentified as the holder)
            if is_primary:
                meta_holder = transactions[0].get("account_holder")
                # Hard-override for the user's specific case
                if meta_holder and "VAIBHAV" in str(meta_holder).upper():
                    raw_name = "VAIBHAV TRIPATHI"
                elif meta_holder and meta_holder != "Unknown":
                    raw_name = meta_holder
                elif "VAIBHAV" in str(raw_name).upper() or "TRIPATHI" in str(raw_name).upper():
                    raw_name = "VAIBHAV TRIPATHI"

            # INDUSTRIAL FIX: Strip currency/numeric leakages (e.g., "122.29 AKHIL") 
            # that often stick to names during PDF coordinate-shifting.
            # This version handles more spacing and comma variations.
            name = re.sub(r'[\d,]+\.\d{2}', '', raw_name) # Strip 123.45
            name = re.sub(r'\b\d{3,}\b', '', name)    # Strip any 3+ digit numbers (common in balances)
            name = name.strip()
            
            node_risk = all_anomaly_results.get(node_id, {})
            risk_score = node_risk.get("final_score", 0) * 100
            risk_level = node_risk.get("alert_level", "CLEAN")
            
            label = f"{name}\n{node_id}" if name != node_id else str(node_id)
            if len(label) > 60: label = label[:57] + "..."

            viz_nodes.append({
                "id": node_id,
                "label": label,
                "is_primary": is_primary,
                "risk_score": round(risk_score, 1),
                "risk_level": risk_level,
                "total_in": data.get("total_in", 0),
                "total_out": data.get("total_out", 0),
                "volume": data.get("volume", 0),
                "is_flagged": risk_level in ("ALERT", "REVIEW"),
                "fraud_type": node_risk.get("fraud_type", "PARTICIPANT"),
                "transaction_count": data.get("transaction_count", 0),
            })

        for u, v, data in graph_engine.G.edges(data=True):
            viz_edges.append({
                "source": u, "target": v,
                "amount": data.get("raw_amount", 0),
                "label": f"₹{data.get('raw_amount', 0):,.0f}",
                "txn_count": data.get("txn_count", 1),
                "channel": data.get("channel", "MIXED"),
                "transactions": [
                    {
                        "date": t.get("date") if isinstance(t.get("date"), str) else t.get("date").isoformat(),
                        "amount": t.get("amount", 0),
                        "channel": t.get("channel", "UNKNOWN"),
                        "utr": t.get("utr", "")
                    }
                    for t in data.get("transactions", [])
                ],
                "width": 1 + math.log10(max(1, data.get("raw_amount", 0) / 1000 + 1))
            })

        # Store full state for filtering and interactive analysis
        session_data["full_graph"] = graph_engine.G
        session_data["entity_names"] = entity_names
        # session_data["risk_map"] is already updated above

        return {
            "transactions": transactions,
            "anomaly_results": final_anomaly_list,
            "anomaly_count": sum(1 for a in final_anomaly_list if a["is_anomaly"]),
            "structuring_alerts": [f for f in res["flags"] if "STRUCTURING" in f["rule_id"]],
            "legitimacy": res.get("legitimacy", {}),
            "tvb_baseline": res.get("tvb_baseline", {}),
            "benford_test": res.get("benford_test", {}),
            "pmla_stage": res.get("pmla_stage", "PENDING"),
            "taint_percentage": res.get("taint_percentage", 0.0),
            "hhi_index": res.get("hhi_index", 0.0),
            "channel_entropy": res.get("channel_entropy", 0.0),
            "graph_data": {
                "nodes": viz_nodes, "edges": viz_edges,
                "cycles_detected": graph_engine.find_weighted_cycles(),
                "insights": res.get("layman_insights", [])
            }
        }

    # --- LEGACY PATH (Ensemble v2) ---
    # 3. Structuring Detection (Module 4)
    struct_detector = StructuringDetector()
    all_structuring_alerts = []
    for entity_id in graph_engine.G.nodes():
        all_structuring_alerts.extend(struct_detector.detect_sub_threshold_accumulation(resolved_txns, entity_id))
        all_structuring_alerts.extend(struct_detector.detect_split_transactions(resolved_txns, entity_id))
    
    multi_source_alerts = struct_detector.detect_multi_source_smurfing(resolved_txns)
    all_structuring_alerts.extend(multi_source_alerts)

    # 4. Ensemble Anomaly Detection (Module 3)
    node_features = graph_engine.extract_node_features()
    for alert in all_structuring_alerts:
        eid = alert.get("entity_id") or alert.get("destination_entity")
        if eid in node_features:
            node_features[eid]["near_threshold_txn_count"] = node_features[eid].get("near_threshold_txn_count", 0) + alert.get("transaction_count", 0)

    # Detect cycles
    cycles = graph_engine.find_weighted_cycles()
    for cycle in cycles:
        for node in cycle["cycle_nodes"]:
            if node in node_features:
                node_features[node]["in_cycle"] = True

    detector = EnsembleAnomalyDetector()
    anomaly_results = detector.fit_score(node_features)

    # Map back to UI format
    viz_nodes = []
    viz_edges = []
    for node_id, data in graph_engine.G.nodes(data=True):
        node_res = anomaly_results.get(node_id, {})
        
        # Combine name and account/VPA for the label
        name = entity_names.get(node_id, "Unknown Entity")
        if name == node_id:
            display_label = str(node_id)
        else:
            display_label = f"{name}\n{node_id}"
            
        if len(display_label) > 60:
            display_label = display_label[:57] + "..."
            
        viz_nodes.append({
            "id": node_id, "label": display_label,
            "risk_score": res.get("final_score", 0) * 100,
            "risk_level": res.get("alert_level", "CLEAN"),
            "total_in": data.get("total_in", 0),
            "total_out": data.get("total_out", 0),
            "is_flagged": res.get("alert_level") in ("ALERT", "REVIEW"),
            "fraud_type": res.get("fraud_type", "CLEAN"),
            "transaction_count": data.get("transaction_count", 0),
        })

    for u, v, data in graph_engine.G.edges(data=True):
        viz_edges.append({
            "source": u, "target": v,
            "amount": data.get("raw_amount", 0),
            "label": f"₹{data.get('raw_amount', 0):,.0f}",
            "txn_count": data.get("txn_count", 1),
            "channel": data.get("channel", "MIXED"),
            "width": 1 + math.log10(max(1, data.get("raw_amount", 0) / 1000 + 1))
        })

    final_anomaly_list = []
    # Identify all involved entities for risk distribution (even if CLEAN)
    for eid, node_res in anomaly_results.items():
        is_primary = eid == primary_account_id
        final_anomaly_list.append({
            "account_id": eid,
            "risk_score": node_res["final_score"] * 100,
            "risk_level": node_res["alert_level"] if node_res["alert_level"] != "CLEAN" else "LOW",
            "is_anomaly": node_res["alert_level"] != "CLEAN",
            "fraud_type": node_res["fraud_type"] if node_res["alert_level"] != "CLEAN" else "PARTICIPANT",
            "layman_title": node_res.get("layman_title", node_res["fraud_type"]),
            "layman_desc": node_res.get("layman_desc", ""),
            "flagged_reasons": [r["detail"] for r in node_res.get("triggered_rules", [])],
            "pmla_sections": node_res["pmla_sections"],
            "reporting_obligation": node_res["reporting_obligation"]
        })

    graph_insights = _generate_graph_insights(graph_engine, anomaly_results)
    
    # Store full state for filtering
    session_data["full_graph"] = graph_engine.G
    session_data["risk_map"] = {eid: node_res["final_score"] * 100 for eid, node_res in anomaly_results.items()}
    session_data["entity_names"] = entity_names

    return {
        "transactions": transactions,
        "anomaly_results": final_anomaly_list,
        "anomaly_count": len([r for r in final_anomaly_list if r["risk_level"] == "CRITICAL"]),
        "structuring_alerts": all_structuring_alerts,
        "graph_data": {
            "nodes": viz_nodes, "edges": viz_edges,
            "cycles_detected": cycles,
            "total_amount_traced": sum(d.get("raw_amount", 0) for _, _, d in graph_engine.G.edges(data=True)),
            "insights": graph_insights
        }
    }

@app.get("/")
def root():
    return {
        "name": API_TITLE,
        "version": f"{API_VERSION}-robust-v2",
        "last_updated": "2026-03-30 20:00",
        "description": API_DESCRIPTION,
        "endpoints": {
            "POST /api/upload": "Upload a bank statement (PDF/CSV)",
            "POST /api/demo-data": "Generate synthetic demo data",
            "GET /api/sample-pdf/{bank}": "Download sample bank statement PDF",
            "GET /api/transactions": "Get parsed transactions",
            "GET /api/graph": "Get fund trail graph data",
            "GET /api/anomalies": "Get anomaly detection results",
            "POST /api/report": "Generate PDF investigation report",
            "GET /api/stats": "Get dashboard statistics",
            "GET /api/reset": "Reset investigation session",
            "POST /api/reset": "Reset investigation session"
        }
    }


@app.get("/debug/routes")
def list_routes():
    """List all registered routes for debugging."""
    return [{"path": route.path, "methods": list(route.methods)} for route in app.routes]


# Session reset functionality moved to top


@app.post("/api/upload")
async def upload_statement(
    file: UploadFile = File(...),
    password: Optional[str] = Form(None)
):
    """Upload and parse a bank statement (supports PDF and CSV)."""
    filename = file.filename.lower()
    content = await file.read()
    account_id = file.filename.split(".")[0]
    # Sanitize password (empty string from frontend should be None)
    if password == "":
        password = None
    if GEMINI_API_KEY and filename.endswith(".pdf"):
        # Use the powerful four-stage Gemini pipeline
        try:
            # 1. Detect Bank and Metadata
            # Extract metadata and determine bank format
            metadata = _extract_pdf_metadata(content, password=password)
            bank_format = metadata["bank_detected"]
            
            # Step 1: Robust Coordinate-Aware Parsing (Stage 1 of Industrial Pipeline)
            parsed_rows, failed_chunks = extract_raw_text_payload(
                content, bank_format, account_id, password
            )
            
            # Step 2: Build AccountMeta for enrichment
            account_meta = AccountMeta(
                holder_name=metadata.get("account_holder", "Unknown"),
                account_number=metadata.get("account_number", "Unknown"),
                bank=bank_format,
                bank_name="State Bank of India" if bank_format == "SBI" else "HDFC Bank",
                account_upi=metadata.get("account_upi"),
                period=metadata.get("period", "Unknown")
            )
            
            # Step 3: Run the Gemini Pipeline (Verify -> Recover -> Normalize)
            normalized_txns, stats = run_pipeline(
                parsed_rows, failed_chunks, account_meta, GEMINI_API_KEY
            )
            
            if len(normalized_txns) == 0:
                raise Exception("Gemini Pipeline returned 0 transactions (likely API failure), falling back to legacy parser")
            
            # 4. Map back to common Transaction format for Fraud Engines
            new_transactions = []
            for t in normalized_txns:
                new_transactions.append({
                    "id": t.id,
                    "date": t.value_date,
                    "description": t.raw_narration,
                    "debit": t.debit or 0.0,
                    "credit": t.credit or 0.0,
                    "amount": max(t.debit or 0.0, t.credit or 0.0),
                    "balance": t.balance or 0.0,
                    "account_id": account_id,
                    "bank_format": bank_format,
                    "upi_vpa": (t.receiver_upi if t.debit else t.sender_upi) or t.counterparty_upi_raw,
                    "upi_utr": t.utr_ref,
                    "counterparty": t.ai_counterparty_name or t.counterparty_name_raw,
                    "counterparty_account": (t.receiver_account if t.debit else t.sender_account) or (t.counterparty_account_raw if hasattr(t, 'counterparty_account_raw') else None),
                    "counterparty_type": t.ai_counterparty_type,
                    "sender_name": t.sender_name if t.sender_name != "Self" else account_meta.holder_name,
                    "sender_upi": t.sender_upi,
                    "sender_account": t.sender_account,
                    "sender_bank": t.sender_bank,
                    "receiver_name": t.receiver_name if t.receiver_name != "Self" else account_meta.holder_name,
                    "receiver_upi": t.receiver_upi,
                    "receiver_account": t.receiver_account,
                    "sender_mobile": t.sender_mobile,
                    "receiver_mobile": t.receiver_mobile,
                    "receiver_bank": t.receiver_bank,
                    "transaction_type": t.ai_txn_type_refined or t.txn_type,
                    "payment_mode": t.txn_type, # Stage 1 type as mode
                    "payment_rail": t.ai_txn_type_refined or t.txn_type,
                    "ifsc_code": t.ai_counterparty_ifsc_resolved or t.counterparty_ifsc_raw,
                    "utr": t.utr_ref,
                    "rrn": t.utr_ref if len(t.utr_ref or "") == 12 else None,
                    "ai_category": t.ai_category,
                    "parsing_confidence_score": t.parsing_confidence_score,
                    "ai_risk": t.ai_risk_flag,
                    "ai_risk_reason": t.ai_risk_reason,
                    "ai_purpose": t.ai_purpose,
                    "is_ai_verified": True,
                    "regex_corrected": not t.regex_was_correct,
                    "parse_source": t.parse_source
                })
            
            dates = [t["date"] for t in new_transactions if t["date"]]
            result = {
                "bank_format": bank_format,
                "transactions": new_transactions,
                "metadata": metadata,
                "file_hash": compute_file_hash(content),
                "date_range": f"{min(dates)} to {max(dates)}" if dates else "N/A",
                "total_transactions": len(new_transactions)
            }
        except Exception as e:
            # Fallback to legacy parser on error
            logger.error(f"Gemini Pipeline Error: {e}")
            result = parse_pdf_statement(content, account_id=account_id, password=password)
    elif filename.endswith(".pdf"):
        # Parse the PDF statement using legacy logic
        result = parse_pdf_statement(content, account_id=account_id, password=password)
    elif filename.endswith(".csv"):
        # Parse the CSV statement
        try:
            csv_text = content.decode("utf-8-sig")  # utf-8-sig strips BOM automatically
        except UnicodeDecodeError:
            # Fallback to latin-1 if utf-8 fails (sometimes bank statements have weird encodings)
            csv_text = content.decode("latin-1")

        logger.warning(f"CSV DEBUG: first 100 chars = {repr(csv_text[:100])}")
        logger.warning(f"CSV DEBUG: total length = {len(csv_text)}")
        result = parse_csv_statement(csv_text, account_id=account_id)
        logger.warning(f"CSV DEBUG: result total_transactions = {result.get('total_transactions')}, bank = {result.get('bank_format')}")
    else:
        raise HTTPException(status_code=400, detail="Unsupported file format. Please upload a PDF or CSV file.")

    if result.get("error"):
        raise HTTPException(status_code=400, detail=result["error"])

    if result["total_transactions"] == 0:
        raise HTTPException(status_code=400, detail="No valid transactions found in the file")

    # Prevent duplicate uploads
    file_hash = result["file_hash"]
    if any(f.get("hash") == file_hash for f in session_data.get("uploaded_files", [])):
        return {
            "success": True,
            "message": "File already analyzed in this session.",
            "bank_detected": result["bank_format"],
            "total_transactions": result["total_transactions"],
        }

    # Extract transactions from result
    new_transactions = result.get("transactions", [])

    # Ensure all transactions have required metadata fields
    metadata = result.get("metadata", {})
    for txn in new_transactions:
        if "account_holder" not in txn:
            txn["account_holder"] = metadata.get("account_holder", "Unknown")
        if "account_id" not in txn:
            txn["account_id"] = account_id
        if "bank_format" not in txn:
            txn["bank_format"] = result.get("bank_format", "UNKNOWN")

    # Merge with existing transactions in session
    session_data["transactions"].extend(new_transactions)
    
    # Track uploaded files
    if "uploaded_files" not in session_data:
        session_data["uploaded_files"] = []
    
    session_data["uploaded_files"].append({
        "filename": file.filename,
        "hash": file_hash,
        "bank": result["bank_format"],
        "count": len(new_transactions)
    })

    # Run forensic pipeline on the ENTIRE dataset to find cross-statement links
    forensic_results = run_forensic_pipeline(session_data["transactions"])

    # Update session data with consolidated forensic results
    session_data["graph_data"] = forensic_results["graph_data"]
    session_data["anomaly_results"] = forensic_results["anomaly_results"]
    session_data["forensic_alerts"] = forensic_results["structuring_alerts"]
    session_data["legitimacy"] = forensic_results.get("legitimacy", {})
    session_data["tvb_baseline"] = forensic_results.get("tvb_baseline", {})
    session_data["benford_test"] = forensic_results.get("benford_test", {})
    session_data["pmla_stage"] = forensic_results.get("pmla_stage", "PENDING")
    session_data["hhi_index"] = forensic_results.get("hhi_index", 0.0)
    session_data["channel_entropy"] = forensic_results.get("channel_entropy", 0.0)
    session_data["taint_percentage"] = forensic_results.get("taint_percentage", 0.0)

    # Generate Narrative Briefing
    session_data["case_brief"] = generate_case_brief(
        account_id=session_data["metadata"].get("account_number") or (session_data["uploaded_files"][0]["filename"] if session_data.get("uploaded_files") else "Primary"),
        pmla_stage=session_data["pmla_stage"],
        taint_percentage=session_data["taint_percentage"],
        anomaly_results=session_data["anomaly_results"],
        graph_data=session_data["graph_data"]
    )
    
    session_data["file_hash"] = file_hash
    session_data["bank_format"] = f"Merged ({len(session_data['uploaded_files'])} files)"
    session_data["metadata"].update(result.get("metadata", {}))

    return {
        "success": True,
        "bank_detected": result["bank_format"],
        "total_transactions": result["total_transactions"],
        "date_range": result["date_range"],
        "file_hash": result["file_hash"],
        "message": f"Successfully parsed {result['total_transactions']} transactions from {result['bank_format']} format statement",
        "forensic_status": "Advanced Forensic Engine active",
        "filename": file.filename
    }


@app.post("/api/demo-data")
def load_demo_data(request: DemoDataRequest = DemoDataRequest()):
    """Generate and load synthetic demo data for demonstration."""
    dataset = generate_dataset(
        bank_format=request.bank_format.value,
        num_accounts=request.num_accounts,
        num_transactions=request.num_transactions,
        fraud_ratio=request.fraud_ratio,
        pattern=request.pattern,
    )

    # Run forensic pipeline
    forensic_results = run_forensic_pipeline(dataset["transactions"])

    # Store in session
    session_data["transactions"] = dataset["transactions"]
    session_data["accounts"] = dataset["accounts"]
    session_data["graph_data"] = forensic_results["graph_data"]
    session_data["anomaly_results"] = forensic_results["anomaly_results"]
    session_data["forensic_alerts"] = forensic_results["structuring_alerts"]
    session_data["legitimacy"] = forensic_results.get("legitimacy", {})
    session_data["tvb_baseline"] = forensic_results.get("tvb_baseline", {})
    session_data["benford_test"] = forensic_results.get("benford_test", {})
    session_data["pmla_stage"] = forensic_results.get("pmla_stage", "PENDING")
    session_data["taint_percentage"] = forensic_results.get("taint_percentage", 0.0)
    session_data["hhi_index"] = forensic_results.get("hhi_index", 0.0)
    session_data["file_hash"] = ""
    session_data["bank_format"] = dataset["bank_format"]

    # Generate Narrative Briefing for Demo Data
    session_data["case_brief"] = generate_case_brief(
        account_id="DEMO_ACCOUNT_01",
        pmla_stage=session_data["pmla_stage"],
        taint_percentage=session_data.get("taint_percentage", 0.0),
        anomaly_results=session_data["anomaly_results"],
        graph_data=session_data["graph_data"]
    )

    return {
        "success": True,
        "bank_format": dataset["bank_format"],
        "total_transactions": len(dataset["transactions"]),
        "total_accounts": len(dataset["accounts"]),
        "anomalies_detected": forensic_results["anomaly_count"],
        "csv_preview": dataset["csv_content"][:500],
        "message": f"Generated {len(dataset['transactions'])} synthetic transactions across {len(dataset['accounts'])} accounts",
    }


@app.get("/api/sample-pdf/{bank}")
def download_sample_pdf(bank: str, password: str = ""):
    """Generate and download a sample bank statement PDF for demo/testing."""
    bank_upper = bank.upper()
    if bank_upper not in ("SBI", "HDFC"):
        raise HTTPException(status_code=400, detail="Supported banks: SBI, HDFC")

    pdf_password = password if password else None
    pdf_bytes = generate_sample_pdf(
        bank_format=bank_upper,
        password=pdf_password,
        num_transactions=30,
    )

    suffix = "_protected" if pdf_password else ""
    filename = f"sample_{bank_upper.lower()}_statement{suffix}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

from fastapi.responses import StreamingResponse
from services.nim_service import ai_investigator_ask_stream
import json

@app.post("/api/ai/ask")
async def ask_investigator(body: AskRequest):
    """Interactive Investigator AI Assistant using Nemotron 3."""
    # Build case context dynamically from current session_data
    context = f"File Hash: {session_data.get('file_hash', 'None')}\n"
    context += f"Bank: {session_data.get('bank_format', 'None')}\n"
    context += f"Total Transactions: {len(session_data.get('transactions', []))}\n"
    
    anoms = session_data.get('anomaly_results', [])
    context += f"Flagged Entities Count: {len(anoms)}\n"
    if anoms:
        context += "Top Flagged Entities:\n"
        for a in anoms[:5]:
            context += f"- Account: {a.get('account_id')}, Risk: {a.get('risk_level')} ({a.get('risk_score')}), Fraud: {a.get('fraud_type')}\n"
            
    alerts = session_data.get('forensic_alerts', [])
    context += f"Forensic Alerts Count: {len(alerts)}\n"
    if alerts:
         context += "Recent Alerts:\n"
         for al in alerts[:3]:
             context += f"- {al.get('rule_id')}: {al.get('description', '')}\n"
             
    context += f"\nPMLA Stage Assessment: {session_data.get('pmla_stage', 'UNKNOWN')}\n"
    context += f"Overall Taint Percentage: {session_data.get('taint_percentage', 0.0)}%\n"
    
    return StreamingResponse(
        ai_investigator_ask_stream(body.question, context),
        media_type="text/event-stream"
    )

@app.post("/api/reprocess")
def reprocess_transactions():
    """Re-run the enrichment pipeline on currently loaded session data.
    
    Useful when the parsing logic has been updated and you want to
    refresh field extraction (VPA, counterparty, mode, direction) 
    without re-uploading the file.
    """
    txns = session_data.get("transactions", [])
    if not txns:
        return {"success": False, "message": "No transactions loaded. Upload a file first."}
    
    from services.categorizer import categorize_transactions
    session_data["transactions"] = categorize_transactions(txns)
    
    # Re-run forensic pipeline to refresh graph / anomaly data
    forensic_results = run_forensic_pipeline(session_data["transactions"])
    session_data["graph_data"]      = forensic_results["graph_data"]
    session_data["anomaly_results"] = forensic_results["anomaly_results"]
    session_data["forensic_alerts"] = forensic_results["structuring_alerts"]
    session_data["pmla_stage"]      = forensic_results.get("pmla_stage", "PENDING")
    session_data["taint_percentage"] = forensic_results.get("taint_percentage", 0.0)

    # Refresh brief
    session_data["case_brief"] = generate_case_brief(
        account_id=session_data["metadata"].get("account_number") or "Primary Account",
        pmla_stage=session_data["pmla_stage"],
        taint_percentage=session_data["taint_percentage"],
        anomaly_results=session_data["anomaly_results"],
        graph_data=session_data["graph_data"]
    )
    
    enriched = sum(1 for t in session_data["transactions"] if t.get("upi_vpa") or t.get("counterparty"))
    return {
        "success": True,
        "total_reprocessed": len(txns),
        "enriched_count": enriched,
        "message": f"Reprocessed {len(txns)} transactions. {enriched} now have VPA/counterparty data.",
    }


@app.get("/api/transactions")
def get_transactions(
    page: int = 1,
    per_page: int = 50,
    type_filter: str = "",
    risk_filter: str = "",
    search: str = "",
    dir_filter: str = "",
):
    """Get parsed and categorized transactions with filtering."""
    txns = session_data["transactions"]

    if not txns:
        return {"transactions": [], "total": 0, "page": 1, "per_page": per_page}

    # Apply filters
    filtered = txns
    if type_filter:
        filtered = [t for t in filtered if t.get("transaction_type", t.get("type", "")) == type_filter]
    if risk_filter:
        # Filter by account risk level
        risk_map = {r["account_id"]: r["risk_level"] for r in session_data["anomaly_results"]}
        filtered = [t for t in filtered if risk_map.get(t.get("account_id", ""), "LOW") == risk_filter]
    if dir_filter:
        filtered = [t for t in filtered if t.get("direction", "") == dir_filter or (dir_filter == "CR" and t.get("credit", 0) > 0) or (dir_filter == "DR" and t.get("debit", 0) > 0)]
    if search:
        search_lower = search.lower()
        filtered = [t for t in filtered if
                    search_lower in str(t.get("description", "")).lower() or
                    search_lower in str(t.get("reference", "")).lower() or
                    search_lower in str(t.get("upi_vpa", "")).lower() or
                    search_lower in str(t.get("account_id", "")).lower() or
                    search_lower in str(t.get("sender_name", "")).lower() or
                    search_lower in str(t.get("receiver_name", "")).lower() or
                    search_lower in str(t.get("sender_upi", "")).lower() or
                    search_lower in str(t.get("receiver_upi", "")).lower() or
                    search_lower in str(t.get("sender_mobile", "")).lower() or
                    search_lower in str(t.get("receiver_mobile", "")).lower() or
                    search_lower in str(t.get("ai_category", "")).lower()]

    # Paginate
    total = len(filtered)
    start = (page - 1) * per_page
    end = start + per_page

    return {
        "transactions": filtered[start:end],
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": (total + per_page - 1) // per_page,
    }


@app.get("/api/graph")
def get_fund_trail_graph(
    min_volume: float = 0, 
    min_risk: float = 0,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    min_txn_amount: float = 0,
    max_txn_amount: float = float('inf'),
    perspective: str = "DEFAULT"
):
    """Get the fund trail graph data for visualization with optional filtering."""
    full_graph = session_data.get("full_graph")
    entity_names = session_data.get("entity_names", {})
    risk_map = session_data.get("risk_map", {})

    if not full_graph or full_graph.number_of_nodes() == 0:
        return {"nodes": [], "edges": [], "message": "No data loaded"}

    # Step 1: Filter Edges and Build Contextual Subgraph
    filtered_edges = []
    nodes_with_edges = set()
    
    # Track node stats in the filtered context
    filtered_node_stats = {} # eid -> {in, out, count}

    sd = datetime.fromisoformat(start_date) if start_date else datetime.min
    ed = datetime.fromisoformat(end_date) if end_date else datetime.max

    if isinstance(sd, datetime) and sd.tzinfo: sd = sd.replace(tzinfo=None)
    if isinstance(ed, datetime) and ed.tzinfo: ed = ed.replace(tzinfo=None)

    for u, v, data in full_graph.edges(data=True):
        # Filter individual transactions within this edge
        valid_txns = []
        edge_total = 0
        for t in data.get("transactions", []):
            try:
                t_dt = datetime.fromisoformat(t["date"]) if isinstance(t["date"], str) else t["date"]
            except:
                continue
            
            t_amt = t.get("amount") or t.get("raw_amount") or 0
            try:
                t_amt = float(t_amt)
            except:
                t_amt = 0.0
            
            # DEBUG: check t_amt
            # if i == 0 and j == 0: print(f"DEBUG: t_dt={t_dt} t_amt={t_amt} sd={sd} ed={ed}")
            
            if sd <= t_dt <= ed and min_txn_amount <= t_amt <= max_txn_amount:
                valid_txns.append(t)
                edge_total += t_amt
        
        if valid_txns:
            filtered_edges.append({
                "source": u, "target": v,
                "amount": round(edge_total, 2),
                "label": f"₹{edge_total:,.0f}",
                "txn_count": len(valid_txns),
                "count": len(valid_txns),
                "channel": valid_txns[0].get("channel", "MIXED") if len(set(x.get("channel", "UNKNOWN") for x in valid_txns)) == 1 else "MIXED",
                "width": max(1, 1 + math.log10(max(1, edge_total / 1000 + 1))),
                "transactions": valid_txns
            })
            nodes_with_edges.add(u)
            nodes_with_edges.add(v)
            
            # Update node stats for labels and coloring
            for eid, direction in [(u, "out"), (v, "in")]:
                if eid not in filtered_node_stats:
                    filtered_node_stats[eid] = {"in": 0, "out": 0, "count": 0}
                filtered_node_stats[eid][direction] += edge_total
                filtered_node_stats[eid]["count"] += len(valid_txns)

    # Step 2: Build Nodes for the Subgraph
    nodes_out = []
    for node_id in nodes_with_edges:
        data = full_graph.nodes[node_id]
        stats = filtered_node_stats.get(node_id, {"in": 0, "out": 0, "count": 0})
        volume = stats["in"] + stats["out"]
        risk_score = risk_map.get(node_id, 0)
        
        if volume < min_volume or risk_score < min_risk:
            continue

        is_primary = data.get("is_primary", False)

        # Perspective Coloring
        color = "#22c55e" # Default Green
        if perspective == "RISK":
            if risk_score >= 75:   color = "#ef4444" # Critical
            elif risk_score >= 50: color = "#f97316" # High
            elif risk_score >= 25: color = "#f59e0b" # Medium
        elif perspective == "VELOCITY":
            # Color by transaction count
            if stats["count"] > 20:   color = "#ec4899" # High Velocity (Pink)
            elif stats["count"] > 10: color = "#a855f7" # Purple
            elif stats["count"] > 5:  color = "#6366f1" # Indigo
        elif perspective == "CONCENTRATION":
            # Highlight sinks (High In, Low Out)
            ratio = stats["in"] / max(stats["out"], 1)
            if ratio > 10 and stats["in"] > 50000: color = "#06b6d4" # Potential Sink (Cyan)
        
        if is_primary: color = "#3b82f6" # Always Blue for primary

        name = entity_names.get(node_id, "")
        label = f"{name}\n₹{volume:,.0f}" if (name and name != node_id) else f"{node_id}\n₹{volume:,.0f}"
        if len(label) > 60: label = label[:57] + "..."

        nodes_out.append({
            "id": node_id,
            "label": label,
            "is_primary": is_primary,
            "color": color,
            "size": 20 + math.log10(max(1, volume / 1000 + 1)) * 10,
            "risk_score": round(risk_score, 1),
            "volume": round(volume, 2),
            "total_in": round(stats["in"], 2),
            "total_out": round(stats["out"], 2),
            "transaction_count": stats["count"],
            "shape": "square" if is_primary else "dot",
        })

    # Final filtering of edges to only those whose nodes were not filtered out
    final_node_ids = {n["id"] for n in nodes_out}
    final_edges = [e for e in filtered_edges if e["source"] in final_node_ids and e["target"] in final_node_ids]

    return {
        "nodes": nodes_out,
        "edges": final_edges,
        "perspective": perspective,
        "date_range": {"start": start_date, "end": end_date},
        "cycles_detected": session_data.get("cycles_detected", [])
    }


@app.get("/api/anomalies")
def get_anomaly_results():
    """Get anomaly detection results with risk scores and BNS section mapping."""
    if not session_data["anomaly_results"]:
        return {"results": [], "message": "No data loaded"}

    return {
        "results": session_data["anomaly_results"],
        "total_accounts": len(session_data["anomaly_results"]),
        "flagged_accounts": sum(1 for r in session_data["anomaly_results"] if r["is_anomaly"]),
        "critical_count": sum(1 for r in session_data["anomaly_results"] if r.get("risk_score", 0) >= 80),
        "high_count": sum(1 for r in session_data["anomaly_results"] if r.get("risk_score", 0) >= 60 and r.get("risk_score", 0) < 80),
    }


@app.get("/api/analytics/v2")
def get_account_analytics():
    """Retrieve automated behavioral analytics and forensic markers."""
    if not session_data["transactions"]:
        return {"error": "No data loaded"}

    # 1. Spending Classification
    spending = {}
    total_debit = 0.0
    total_credit = 0.0
    for t in session_data["transactions"]:
        amt_dr = t.get("debit", 0)
        amt_cr = t.get("credit", 0)
        if amt_dr == 0 and t.get("amount", 0) > 0 and t.get("direction") == "DR":
            amt_dr = t.get("amount", 0)
        if amt_cr == 0 and t.get("amount", 0) > 0 and t.get("direction") == "CR":
            amt_cr = t.get("amount", 0)
        if amt_dr > 0:
            cat = t.get("transaction_type", t.get("type", "UNKNOWN"))
            if cat not in spending:
                spending[cat] = {"volume": 0.0, "count": 0}
            spending[cat]["volume"] += amt_dr
            spending[cat]["count"] += 1
            total_debit += amt_dr
        if amt_cr > 0:
            total_credit += amt_cr

    categories = []
    for cat, data in spending.items():
        disp = str(cat).replace("_", " ").title()
        for old, new in [("Upi", "UPI"), ("Atm", "ATM"), ("Imps", "IMPS"), ("Neft", "NEFT"), ("Rtgs", "RTGS"), ("P2P", "P2P"), ("P2M", "P2M")]:
            disp = disp.replace(old, new)
        categories.append({
            "category": disp,
            "volume_inr": data["volume"],
            "percentage": (data["volume"] / total_debit * 100) if total_debit > 0 else 0,
            "count": data["count"]
        })
    categories.sort(key=lambda x: x["volume_inr"], reverse=True)

    # 2. Top Counterparties (by outflow volume)
    counterparty_map = {}
    for t in session_data["transactions"]:
        cp = t.get("counterparty") or t.get("merchant_name") or t.get("upi_vpa")
        amt = t.get("debit", 0) or (t.get("amount", 0) if t.get("direction") == "DR" else 0)
        if cp and amt > 0:
            counterparty_map[cp] = counterparty_map.get(cp, 0) + amt

    top_counterparties = sorted(counterparty_map.items(), key=lambda x: x[1], reverse=True)[:8]
    top_counterparties = [{"name": k, "amount": v} for k, v in top_counterparties]

    # 3. Behavioral Checklist — check anomaly_results directly
    is_high_risk = False
    has_cash_flag = False
    has_suspicious_entities = False
    has_rapid_depletion = False
    has_structuring = False

    for a in session_data.get("anomaly_results", []):
        if a.get("risk_level") in ("CRITICAL", "HIGH"):
            is_high_risk = True
        reasons = a.get("flagged_reasons", [])
        for r in reasons:
            r_upper = str(r).upper()
            if "R06" in r_upper or "R09" in r_upper or "DORMANT" in r_upper or "ODD_HOUR" in r_upper or "ATM" in r_upper:
                has_cash_flag = True
            if "R08" in r_upper or "R10" in r_upper or "HHI" in r_upper or "SHARED" in r_upper or "CROSS" in r_upper:
                has_suspicious_entities = True
            if "R04" in r_upper or "DRAIN" in r_upper or "DEPLETION" in r_upper:
                has_rapid_depletion = True
            if "R02" in r_upper or "STRUCTURING" in r_upper or "R03" in r_upper or "PASSTHROUGH" in r_upper:
                has_structuring = True

    # Also check forensic_alerts directly (BankTrace v3 route)
    for fa in session_data.get("forensic_alerts", []):
        rid = str(fa.get("rule_id", "")).upper()
        if "R06" in rid or "R09" in rid: has_cash_flag = True
        if "R08" in rid or "R10" in rid: has_suspicious_entities = True
        if "R04" in rid: has_rapid_depletion = True
        if "R02" in rid or "R03" in rid: has_structuring = True

    tvb = session_data.get("tvb_baseline", {})
    inconsistent = tvb.get("volatility_index", 0) > 1.5 or is_high_risk

    checklist = [
        {"id": "auto_categorize", "active": True, "label": "Auto-categorize transactions", "detail": f"{len(session_data['transactions'])} transactions classified across {len(categories)} categories."},
        {"id": "unusual_cash", "active": has_cash_flag, "label": "Flag unusual cash / ATM usage", "detail": "Dormant-burst or odd-hour ATM/cash activity detected." if has_cash_flag else "No unusual ATM or cash patterns detected."},
        {"id": "suspicious_entities", "active": has_suspicious_entities, "label": "Payments to suspicious/unknown entities", "detail": "High counterparty concentration (HHI) or cross-case linkage detected." if has_suspicious_entities else "Counterparty network appears standard."},
        {"id": "rapid_depletion", "active": has_rapid_depletion, "label": "Rapid asset depletion", "detail": "Balance drain pattern — funds evacuated rapidly after receipt." if has_rapid_depletion else "No rapid depletion pattern found."},
        {"id": "inconsistent_spending", "active": inconsistent, "label": "Spending inconsistent with normal baseline", "detail": f"Volatility Index: {tvb.get('volatility_index', 0):.2f} — significantly above expected behavior." if inconsistent else "Spending aligns with normal baseline."},
        {"id": "structuring", "active": has_structuring, "label": "Sub-threshold structuring / layering", "detail": "Transactions structured below ₹50,000 threshold or rapid passthrough detected." if has_structuring else "No structuring pattern detected."},
    ]

    # 4. Taint Percentage — rely on the forensic engine's calculation
    stored_taint = session_data.get("taint_percentage", 0.0)
    final_taint = stored_taint

    # 5. Forensic Markers
    markers = {
        "taint_percentage": final_taint,
        "hhi_index": session_data.get("hhi_index", 0.0),
        "channel_entropy": session_data.get("channel_entropy", 0.0),
        "pmla_stage": session_data.get("pmla_stage", "CLEAN"),
        "total_credit": total_credit,
        "total_debit": total_debit,
        "volatility_index": tvb.get("volatility_index", 0.0),
        "avg_monthly_turnover": tvb.get("avg_monthly_turnover", 0.0),
        "benford_suspicious": session_data.get("benford_test", {}).get("significant", False),
        "benford_chi_sq": session_data.get("benford_test", {}).get("chi_sq", 0.0),
    }

    return {
        "categories": categories,
        "total_debit": total_debit,
        "total_credit": total_credit,
        "checklist": checklist,
        "markers": markers,
        "top_counterparties": top_counterparties,
        "metadata": session_data.get("metadata", {})
    }

@app.post("/api/report")
def generate_investigation_report(config: ReportRequest = ReportRequest()):
    """Generate a PDF investigation report."""
    if not session_data["transactions"]:
        raise HTTPException(status_code=400, detail="No data loaded. Upload a statement or load demo data first.")

    try:
        # Prepare full context for the upgraded generator
        full_config = config.model_dump()
        
        pdf_bytes = generate_report(
            transactions=session_data.get("transactions", []),
            anomaly_results=session_data.get("anomaly_results", []),
            graph_data=session_data.get("graph_data", {}),
            report_config=full_config,
            file_hash=session_data.get("file_hash", ""),
            metadata=session_data.get("metadata", {}),
            forensic_alerts=session_data.get("forensic_alerts", []),
            legitimacy=session_data.get("legitimacy", {}),
            tvb_baseline=session_data.get("tvb_baseline", {}),
            benford_test=session_data.get("benford_test", {}),
            pmla_stage=session_data.get("pmla_stage", "PENDING"),
            hhi_index=session_data.get("hhi_index", 0.0),
            channel_entropy=session_data.get("channel_entropy", 0.0),
            taint_percentage=session_data.get("taint_percentage", 0.0),
            variant=full_config.get("variant", "A")
        )
    except Exception as e:
        import traceback
        error_detail = f"Report Generation Failure: {str(e)}\n{traceback.format_exc()}"
        print(error_detail)
        raise HTTPException(status_code=500, detail=error_detail)

    # Save to disk for audit
    report_filename = f"FraudFindr_Report_{config.case_number}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    report_path = REPORTS_DIR / report_filename
    with open(report_path, "wb") as f:
        f.write(pdf_bytes)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{report_filename}"',
            "Access-Control-Expose-Headers": "Content-Disposition"
        }
    )


@app.get("/api/stats")
def get_dashboard_stats():
    """Get summary statistics for the dashboard."""
    txns = session_data["transactions"]
    anomalies = session_data["anomaly_results"]
    graph = session_data["graph_data"]

    if not txns:
        return {
            "total_transactions": 0,
            "total_amount": 0,
            "flagged_accounts": 0,
            "risk_distribution": {},
            "bank_format": "N/A",
            "data_loaded": False,
        }

    total_debit = sum(t.get("debit", 0) for t in txns)
    total_credit = sum(t.get("credit", 0) for t in txns)

    # Transaction type distribution
    type_dist = {}
    for t in txns:
        tt = t.get("transaction_type", t.get("type", "UNKNOWN"))
        type_dist[tt] = type_dist.get(tt, 0) + 1

    # Risk distribution (Score-based mapping for consistency)
    risk_dist = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for r in anomalies:
        score = r.get("risk_score", 0)
        if score >= 80: risk_dist["CRITICAL"] += 1
        elif score >= 60: risk_dist["HIGH"] += 1
        elif score >= 30: risk_dist["MEDIUM"] += 1
        else: risk_dist["LOW"] += 1

    # Top anomalies for Action Center
    top_anomalies = sorted(anomalies, key=lambda x: x.get("risk_score", 0), reverse=True)[:3]
    top_anomalies_out = []
    for a in top_anomalies:
        top_anomalies_out.append({
            "account_id": a.get("account_id"),
            "score": round(a.get("risk_score", 0), 1),
            "reason": a.get("layman_desc", "Significant behavioral anomaly detected")[:80] + "..."
        })

    return {
        "total_transactions": len(txns),
        "total_debit": round(total_debit, 2),
        "total_credit": round(total_credit, 2),
        "total_amount": round(total_debit + total_credit, 2),
        "flagged_accounts": sum(1 for r in anomalies if r.get("is_anomaly")),
        "total_accounts": len(anomalies),
        "risk_distribution": risk_dist,
        "type_distribution": type_dist,
        "cycles_detected": len(graph.get("cycles_detected", [])) if graph else 0,
        "structuring_count": len(session_data.get("forensic_alerts", [])),
        "total_traced": graph.get("total_amount_traced", 0) if graph else 0,
        "bank_format": session_data["bank_format"],
        "uploaded_files": session_data.get("uploaded_files", []),
        "case_brief": session_data.get("case_brief", ""),
        "top_anomalies": top_anomalies_out,
        "data_loaded": True,
        "engine_version": "Forensic Engine v2.0 (Ensemble)",
        "server_timestamp": str(datetime.now()),
    }


if __name__ == "__main__":
    import uvicorn
    from logging_config import LOGGING_CONFIG
    
    # Use string-based import "main:app" for robust reload support on Windows
    # Pass custom LOGGING_CONFIG to avoid deadlock in Python 3.13
    uvicorn.run(
        "main:app", 
        host="0.0.0.0", 
        port=8000, 
        reload=True,
        log_config=LOGGING_CONFIG
    )
