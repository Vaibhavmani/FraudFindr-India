"""
Narrative Generator Service — FraudFindr
Synthesizes forensic data into investigative narrative briefs using Gemini.
"""
import logging
from google import genai
from config import GEMINI_API_KEY, GEMINI_MODEL

logger = logging.getLogger(__name__)

NARRATIVE_PROMPT = """
You are a Senior Forensic Financial Analyst at the Cyber Crime Unit.
Your task is to write a concise, professional "Investigative Brief" for a police officer based on technical data.

Technical Input:
- Account ID: {account_id}
- PMLA Stage: {pmla_stage}
- Taint Percentage: {taint_percentage:.2f}%
- High/Critical Risk Entities: {risk_accounts_str}
- Flagged Patterns: {reasons_str}
- Graph Metrics: {graph_metrics}

Instruction:
Write a 2-3 paragraph summary explaining the account's behavior.
1. Define the likely typology (e.g., Layer 2 Mule, Retail Fraud Sink, Smurfing conduit).
2. Explain the source and destination of funds based on the taint and patterns.
3. Provide a clear investigative recommendation.

Tone: Professional, clinical, and authoritative. Use forensic terminology (e.g., 'placement', 'layering', 'integration', 'proceeds of crime', 'co-mingling').

Output Format: Plain text only (no markdown).
"""

def generate_case_brief(
    account_id: str,
    pmla_stage: str,
    taint_percentage: float,
    anomaly_results: list[dict],
    graph_data: dict
) -> str:
    """
    Generate a natural language narrative briefing for the account.
    """
    if not GEMINI_API_KEY:
        return "Gemini API key not configured. Narrative synthesis unavailable."

    # Pre-process inputs
    risk_accounts = [a["account_id"] for a in anomaly_results if a.get("risk_level") in ("CRITICAL", "HIGH")][:5]
    risk_accounts_str = ", ".join(risk_accounts) if risk_accounts else "None identified"
    
    all_reasons = []
    for a in anomaly_results:
        # Support both legacy and V2 structures
        if a.get("flagged_reasons"):
            all_reasons.extend(a.get("flagged_reasons", []))
        if a.get("triggered_rules"):
            all_reasons.extend([r.get("rule") for r in a.get("triggered_rules", [])])
        elif a.get("fraud_type") and a.get("fraud_type") != "CLEAN":
            all_reasons.append(a.get("fraud_type"))
            
    reasons_str = ", ".join(list(set(all_reasons))[:8]) if all_reasons else "Minor irregularities"
    
    graph_metrics = (
        f"{len(graph_data.get('nodes', []))} entities, "
        f"{len(graph_data.get('edges', []))} links, "
        f"{len(graph_data.get('cycles_detected', []))} circular flows"
    )

    prompt = NARRATIVE_PROMPT.format(
        account_id=account_id,
        pmla_stage=pmla_stage,
        taint_percentage=taint_percentage,
        risk_accounts_str=risk_accounts_str,
        reasons_str=reasons_str,
        graph_metrics=graph_metrics
    )

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt
        )
        return response.text.strip()
    except Exception as e:
        logger.error(f"Error generating narrative: {e}")
        
        # HEURISTIC FALLBACK (Industrial Reliability)
        # If AI fails, we still provide a professional clinical summary based on the rules.
        brief = f"FORENSIC SUMMARY FOR ACCOUNT {account_id}\n\n"
        
        if pmla_stage != "NA / AMBIGUOUS":
            brief += f"The account behavior strongly aligns with the {pmla_stage} stage of Money Laundering. "
        else:
            brief += "The account behavior is currently classified as standard, though forensic markers are being monitored. "
            
        brief += f"A Taint Percentage of {taint_percentage:.2f}% has been calculated based on the fund trail origins. "
        
        if risk_accounts:
            brief += f"Direct connectivity to {len(risk_accounts)} high-risk entities has been established in the graph network. "
            
        if all_reasons:
            brief += f"Key behavioral indicators include: {reasons_str}. "
            
        brief += f"\n\nNETWORK TOPOLOGY: The investigative graph identifies {graph_metrics}. "
        brief += "Investigative recommendation: "
        if taint_percentage > 20 or pmla_stage != "NA / AMBIGUOUS":
             brief += "Initiate deep-dive UTR tracing and request KYC documents from the originating branches."
        else:
             brief += "Maintain operational surveillance and refresh behavioral baseline in 30 days."
             
        return brief
