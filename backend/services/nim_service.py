import os
import json
import hashlib
import logging
from openai import OpenAI
from functools import lru_cache

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# Client (reads key from environment only — never hardcode)
# ------------------------------------------------------------------
def get_client() -> OpenAI:
    api_key = os.environ.get("NVIDIA_NIM_API_KEY")
    if not api_key:
        logger.warning("NVIDIA_NIM_API_KEY is not set in the environment.")
        # Fallback to dummy key to prevent immediate crash if initialized without using it
        api_key = "dummy"

    return OpenAI(
        base_url="https://integrate.api.nvidia.com/v1",
        api_key=api_key
    )

MODEL = "nvidia/nemotron-3-super-120b-a12b"

# Shared call params (official recommended values)
NIM_PARAMS = dict(
    temperature=1.0,
    top_p=0.95,
    max_tokens=16384,
    extra_body={
        "chat_template_kwargs": {"enable_thinking": True},
        "reasoning_budget": 16384
    }
)

# ------------------------------------------------------------------
# Internal streamer — collects full response from stream
# Returns: (reasoning_trace: str, final_response: str)
# ------------------------------------------------------------------
def _stream_collect(messages: list[dict]) -> tuple[str, str]:
    client = get_client()
    reasoning_parts = []
    response_parts  = []

    try:
        completion = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            stream=True,
            **NIM_PARAMS
        )
        for chunk in completion:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            reasoning = getattr(delta, "reasoning_content", None)
            if reasoning:
                reasoning_parts.append(reasoning)
            if delta.content:
                response_parts.append(delta.content)

    except Exception as e:
        logger.error(f"NIM API call failed: {e}")
        raise

    return "".join(reasoning_parts), "".join(response_parts)

# Simple LRU cache for narrations to prevent repeating the same API calls
@lru_cache(maxsize=2000)
def _cached_ai_parse_narration(narration_hash: str, narration: str) -> str:
    SYSTEM = """You are a financial forensics assistant trained on Indian bank statement narrations from SBI, HDFC, ICICI, Axis, PNB, and cooperative banks. You understand UPI VPA formats, UTR numbers, NEFT/RTGS/IMPS/ATM narration structures, and Indian payment rail naming conventions.

Extract structured metadata from the narration string the user provides.

Respond ONLY with a valid JSON object. No explanation, no markdown formatting blocks like ```json. Use null for any field you cannot determine with confidence.

Required JSON keys:
  "payment_rail"     : one of ["UPI", "NEFT", "RTGS", "IMPS", "ATM", "NACH", "LOAN", "CRYPTO_GATEWAY", "GAMING_PLATFORM", "CHEQUE", "UNKNOWN"]
  "counterparty_name": full name of the sender or receiver (string or null)
  "upi_vpa"          : UPI Virtual Payment Address ending in @provider (or null)
  "utr_number"       : UTR or reference number (string or null)
  "rrn"              : 12-digit RRN for UPI transactions (string or null)
  "mobile_number"    : 10-digit Indian mobile number if present (string or null)
  "amount_hint"      : any amount mentioned in the narration as a number (float or null)
  "confidence_score" : float between 0.0 and 1.0 indicating confidence in extraction

Examples of valid output:
{"payment_rail":"UPI","counterparty_name":"Rahul Sharma", "upi_vpa":"rahulsharma@okaxis","utr_number":null,"rrn":"320912345678","mobile_number":null,"amount_hint":null,"confidence_score":0.95}

{"payment_rail":"NEFT","counterparty_name":"Reliance Retail Ltd", "upi_vpa":null,"utr_number":"HDFC0012345678","rrn":null,"mobile_number":null,"amount_hint":50000,"confidence_score":0.98}"""

    USER = f"Narration: {narration}"
    _, response = _stream_collect([
        {"role": "system", "content": SYSTEM},
        {"role": "user",   "content": USER}
    ])
    return response

# ==================================================================
# ROLE 1 — Narration Parser Fallback
# Triggered by: categorizer.py when regex returns None / "UNKNOWN"
# ==================================================================
def ai_parse_narration(narration: str) -> dict:
    """
    Uses Nemotron to extract structured metadata from an unparseable
    Indian bank narration string. Returns a dict with keys:
    payment_rail, counterparty_name, upi_vpa, utr_number, amount_hint
    Falls back to all-null dict on any failure.
    """
    if not narration or len(narration.strip()) < 5:
        return {
            "payment_rail": "UNKNOWN",
            "counterparty_name": None,
            "upi_vpa": None,
            "utr_number": None,
            "rrn": None,
            "mobile_number": None,
            "amount_hint": None,
            "confidence_score": 0.0,
            "parse_method": "ai_fallback"
        }

    # Cache by narration hash to avoid duplicate API calls
    cache_key = hashlib.md5(narration.encode()).hexdigest()

    fallback = {
        "payment_rail": "UNKNOWN",
        "counterparty_name": None,
        "upi_vpa": None,
        "utr_number": None,
        "rrn": None,
        "mobile_number": None,
        "amount_hint": None,
        "confidence_score": 0.0,
        "parse_method": "ai_fallback"
    }

    try:
        response_text = _cached_ai_parse_narration(cache_key, narration)
        # Strip potential markdown code blocks that the model might incorrectly output
        if response_text.startswith("```"):
            response_text = "\n".join(response_text.split("\n")[1:-1])
        
        parsed = json.loads(response_text.strip())
        parsed["parse_method"] = "ai_fallback"
        return parsed
    except Exception as e:
        logger.warning(f"ai_parse_narration failed for '{narration[:60]}': {e}")
        return fallback


# ==================================================================
# ROLE 2 — Anomaly Score Cross-Checker
# Triggered by: anomaly_detector_v2.py for combined_risk_score >= 50
# ==================================================================
def ai_validate_anomaly(account_id: str, account_summary: str) -> dict:
    """
    Secondary AI validation of ML anomaly flags. Advisory only —
    never overrides the ensemble score.
    Returns dict with: rule_verdicts, additional_observations,
                       final_verdict, officer_summary
    """

    SYSTEM = """You are a senior financial crime investigator at a Financial Intelligence Unit (FIU) in India, reviewing automated anomaly flags produced by a machine learning fraud detection system called FraudFindr. You operate under the Bharatiya Nyaya Sanhita (BNS) 2023 and the Prevention of Money Laundering Act (PMLA) 2002.

Your job when reviewing a flagged account:
1. Confirm, dispute, or mark as uncertain each triggered rule.
2. Identify any suspicious patterns the automated rules may have missed.
3. Assign a final risk verdict based on the totality of evidence.
4. Write a plain-language explanation a non-technical police officer can quote in an FIR or present to a magistrate.

Your response MUST be a single valid JSON object. No explanation, no markdown formatting blocks like ```json.

Required JSON structure:
{
  "rule_verdicts": {
    "<rule_id>": "confirmed" | "disputed" | "uncertain"
  },
  "additional_observations": [
    "observation string 1",
    "observation string 2"
  ],
  "final_verdict": "HIGH" | "MEDIUM" | "LOW" | "FALSE_POSITIVE",
  "officer_summary": "<max 150 words, plain Hindi-friendly English, no jargon, suitable for FIR attachment>"
}

Rules for your verdicts:
- confirmed   : the data clearly supports the flag
- disputed    : the data does not support the flag (likely false positive)
- uncertain   : insufficient data to confirm or dispute
- Only flag FALSE_POSITIVE as final_verdict if the majority of triggered rules are disputed AND there is a clear innocent explanation
- When in doubt, prefer MEDIUM over FALSE_POSITIVE"""

    USER = f"""Review the following flagged account and provide your forensic assessment.

{account_summary}

Remember: your assessment is advisory. A human investigator must sign off before any enforcement action."""

    fallback = {
        "rule_verdicts": {},
        "additional_observations": ["AI cross-check skipped (Local Heuristics used)"],
        "final_verdict": "UNCERTAIN",
        "officer_summary": None,
        "ai_assisted": False
    }

    try:
        reasoning, response = _stream_collect([
            {"role": "system", "content": SYSTEM},
            {"role": "user",   "content": USER}
        ])
        
        # Strip potential markdown code blocks
        if response.startswith("```"):
            response = "\n".join(response.split("\n")[1:-1])

        result = json.loads(response.strip())
        result["ai_assisted"] = True
        result["reasoning_trace"] = reasoning[:2000] if reasoning else ""  # store first 2k of chain-of-thought
        return result
    except Exception as e:
        logger.warning(f"ai_validate_anomaly failed for {account_id}: {e}")
        return fallback


# ==================================================================
# ROLE 3 — Forensic Report Narrative Generator
# Triggered by: report_generator.py on "Generate Report" click
# ==================================================================
def ai_generate_report_narrative(case_data: str) -> str:
    """
    Generates the narrative body section of a FIR-ready forensic PDF report.
    Returns plain text (no markdown) suitable for direct insertion into
    the PDF between data tables.
    """

    SYSTEM = """You are a certified forensic accountant and expert witness with specialisation in Indian financial crime law. You write investigative reports that are admitted as expert opinion evidence in Indian courts under the Bharatiya Sakshya Adhiniyam (BSA) 2023.

Write the narrative section of a forensic financial investigation report.
Your output will be inserted verbatim into an official law enforcement PDF.

Mandatory structure (use these exact section headings):
1. EXECUTIVE SUMMARY
2. TRANSACTION PATTERN ANALYSIS
3. FUND TRAIL AND NETWORK ANALYSIS
4. LEGAL ASSESSMENT
5. INVESTIGATIVE RECOMMENDATIONS

Legal Assessment must reference specific sections:
- PMLA 2002 Section 3 (money laundering offence definition)
- PMLA 2002 Section 4 (punishment for money laundering)
- PMLA 2002 Section 24 (burden of proof reversal)
- BNS 2023 relevant sections where applicable
- IT Act 2000 Section 66C/66D for cyber-enabled fraud where applicable

Formatting rules:
- Plain text only. No markdown, no asterisks, no bullet symbols.
- Use numbered sub-points within sections when listing items.
- Every factual claim must reference a specific UTR, date, amount, or account number from the case data.
- Do NOT speculate or infer beyond what the data explicitly shows.
- Write in formal legal English, not conversational English.
- Total length: 450 to 600 words. Do not exceed 600 words.
- End with: "Report generated by FraudFindr India. All findings are subject to independent verification by the investigating officer." """

    USER = f"""Generate the forensic narrative report for the following case.

CASE DATA:
{case_data}

Ensure all UTR numbers, VPAs, amounts, and account identifiers mentioned in the case data are referenced in the appropriate report sections."""

    try:
        _, response = _stream_collect([
            {"role": "system", "content": SYSTEM},
            {"role": "user",   "content": USER}
        ])
        return response.strip()
    except Exception as e:
        logger.warning(f"ai_generate_report_narrative failed: {e}")
        return (
            "NARRATIVE GENERATION UNAVAILABLE\n\n"
            "The AI-assisted narrative could not be generated for this report. "
            "Please refer to the data tables below for all findings. "
            "Manual narrative must be added by the investigating officer."
        )


# ==================================================================
# ROLE 4 — Interactive Investigator Assistant (streaming to frontend)
# Triggered by: POST /api/ai/ask  (SSE stream to InvestigatorAssistant.jsx)
# ==================================================================
def ai_investigator_ask_stream(question: str, case_context: str):
    """
    Generator function. Yields text chunks for SSE streaming to frontend.
    FastAPI endpoint wraps this in StreamingResponse.
    """

    SYSTEM = f"""You are an AI investigation assistant embedded inside FraudFindr India, a forensic financial platform used by Indian Law Enforcement Agencies.

You have been provided with a complete summary of the active investigation case loaded in the platform. This includes:
- All bank accounts and their transaction records (summarised)
- Anomaly detection results and triggered fraud rules
- Fund trail graph analysis (key hubs, mule chains, UBO candidates)
- Cross-case linkage data

Answer the investigating officer's questions using ONLY the case data provided. If the answer is not in the data, say clearly: "That information is not available in the loaded case data."

Tone: professional, precise, factual. No speculation.
If a question implies a legal conclusion (e.g. "is this person guilty?"), clarify that you can only speak to the financial data, not legal guilt. Reference specific account numbers, UTRs, amounts, and dates in your answers.

ACTIVE CASE DATA:
{case_context}"""

    USER = question

    # DEMO MODE FALLBACK (for Academic Prototype environments without keys)
    api_key = os.environ.get("NVIDIA_NIM_API_KEY", "dummy")
    if api_key == "dummy":
        yield "data: [ACADEMIC PROTOTYPE MODE - SIMULATED RESPONSE]\n\n"
        yield f"data: I have analyzed the case context provided. Based on the {case_context.split('\\n')[2] if '\\n' in case_context else 'transactions'}, I can observe the following:\n\n"
        if "CRITICAL" in case_context or "HIGH" in case_context:
            yield "data: 1. **Risk Alert**: Multiple transactions have been flagged by the Ensemble Detector. You should examine the UTR chains for these high-risk entities immediately.\n\n"
        else:
            yield "data: 1. **Baseline Assessment**: No critical anomalies detected in this batch. The velocity and channel entropy appear consistent with legitimate usage.\n\n"
        
        yield "data: 2. **Next Steps**: You may want to generate a Section 63 BSA certificate for these records if you plan to present them as evidence.\n\n"
        yield "data: How else can I help you with this forensic audit?\n\n"
        yield "data: [DONE]\n\n"
        return

    client = get_client()
    try:
        completion = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM},
                {"role": "user",   "content": USER}
            ],
            stream=True,
            **NIM_PARAMS
        )
        for chunk in completion:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            # Skip reasoning trace for streaming — investigators see only the final answer in real time
            if delta.content:
                # Replace newlines with proper SSE format
                lines = delta.content.split('\n')
                for line in lines:
                    yield f"data: {line}\n\n"

        yield "data: [DONE]\n\n"

    except Exception as e:
        logger.error(f"ai_investigator_ask_stream failed: {e}")
        yield "data: [ERROR] AI assistant is temporarily unavailable.\n\n"
