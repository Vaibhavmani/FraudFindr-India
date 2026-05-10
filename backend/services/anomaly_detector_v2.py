import numpy as np
from datetime import timedelta

from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler
from sklearn.cluster import DBSCAN
from sklearn.neighbors import NearestNeighbors
from typing import Optional
import warnings
import json
from services.nim_service import ai_validate_anomaly

FEATURE_COLUMNS = [
    "in_degree", "out_degree", "pagerank", "betweenness", "clustering_coeff",
    "total_inflow", "total_outflow", "cr_dr_ratio", "pass_through_ratio",
    "unique_counterparties", "avg_txn_amount",
    "txn_count", "night_ratio", "weekend_ratio",
    "max_hourly_velocity", "burst_count",
    "net_flow", "flow_concentration", "channel_diversity",
]

# ── Indian PMLA / IT Act thresholds for the rule engine ──────────────────────
PMLA_THRESHOLDS = [50_000, 1_00_000, 2_00_000, 5_00_000, 10_00_000, 20_00_000]

# Legal mapping for every fraud pattern
LEGAL_MAP = {
    "STRUCTURING": {
        "pmla": "Section 3 PMLA — Concealment of proceeds · Rule 3 PMLA Rules",
        "bns":  "Section 318(4) BNS — Cheating · Section 420 IPC equivalent",
        "reporting": "Cash Transaction Report (CTR) under Rule 3(1)(B) PMLA Rules",
        "layman_title": "Structuring (Smurfing)",
        "layman_desc": "The account is showing a pattern of 'Structuring' or 'Smurfing'. This is when someone deliberately breaks a large amount of money into many smaller transactions (often just below ₹50,000 or ₹1 Lakh) to avoid being flagged by bank monitoring systems. From a forensic perspective, this is a major red flag for trying to bypass Anti-Money Laundering (AML) laws."
    },
    "MULE_CHAIN": {
        "pmla": "Section 3 PMLA — Layering · Section 4 PMLA — Possession of proceeds",
        "bns":  "Section 111 BNS — Abetment · Section 317 BNS — Dishonest assistance",
        "reporting": "Suspicious Transaction Report (STR) under Rule 3(1)(A)",
        "layman_title": "Money Mule Activity",
        "layman_desc": "This account is operating as a 'Money Mule'. We see funds arriving from one source and being immediately transferred out to another party, with almost nothing left in the account. The money is never 'resting' here; it's simply 'passing through'. In criminal investigations, these accounts are used as temporary pit-stops to create 'layers' and hide the original source of stolen money."
    },
    "ROUND_TRIP_LAYERING": {
        "pmla": "Section 3 PMLA — Layering/Integration · Section 8 PMLA — Attachment",
        "bns":  "Section 420 BNS — Cheating · Section 406 BNS — Criminal breach of trust",
        "reporting": "STR under Rule 3(1)(A) · FATF Recommendation 16",
        "layman_title": "Circular Fund Mapping (Layering)",
        "layman_desc": "We have detected a 'Circular Flow' where funds move through several accounts and eventually return to where they started. This is a classic 'Round Tripping' technique. The only reason to do this is to create a digital paper trail of fake business activity to turn 'dirty' money into 'clean' money that looks like a legitimate business loan or investment."
    },
    "ACCOUNT_TAKEOVER_VELOCITY": {
        "pmla": "Section 66 IT Act — Unauthorised access · Section 43 IT Act",
        "bns":  "Section 308 BNS — Extortion · Section 318 BNS — Cheating by impersonation",
        "reporting": "Cyber incident report to CERT-In within 6 hours",
        "layman_title": "Account Hijacking Signature",
        "layman_desc": "This account was quiet for a long time and then suddenly exploded with high-volume activity in a matter of hours. This 'Velocity Spike' is the digital fingerprint of an account takeover. It typically happens after a scammer gains control via a phishing link or OTP fraud and is now racing to drain as much money as possible before the victim or the bank can block it."
    },
    "HAWALA": {
        "pmla": "Section 3 PMLA — Placement · FEMA Section 13 — Contravention",
        "bns":  "Section 420 BNS — Cheating · Section 120B BNS — Criminal conspiracy",
        "reporting": "STR under Rule 3(1)(A) · Report to FIU-IND",
        "layman_title": "Informal Fund Transfer (Hawala)",
        "layman_desc": "The account is showing 'Hawala' signatures—specifically, periodic large-value transfers in 'round numbers' (like exactly ₹5,00,000) instead of organic amounts. These often happen through UPI or IMPS but lack a clear commercial narrative. It suggests these transfers are settleing debts in an informal, illegal parallel banking system."
    },
    "HIGH_VALUE_CASH": {
        "pmla": "Section 12 PMLA — Record keeping · Rule 3(1)(D) PMLA Rules",
        "bns":  "Section 269ST IT Act — Cash transaction > Rs 2 Lakh",
        "reporting": "CTR mandatory under Rule 3 PMLA Rules",
        "layman_title": "Illegal Cash Transaction",
        "layman_desc": "This account record shows a single cash transaction exceeding the legally allowed limit of ₹2 Lakh. Under the Income Tax Act, receiving more than ₹2 Lakh in cash from a single person in a day is prohibited. This is an immediate reporting obligation for banks and a key starting point for tax evasion or money laundering investigations."
    },
}


class AdaptiveRuleEngine:
    """
    Rules calibrated RELATIVE to peer-group baseline, not absolute thresholds.
    This solves the vegetable-vendor-vs-mule false positive problem.
    """

    def classify_account_type(self, features: dict) -> str:
        """
        Heuristic account type classifier — drives threshold selection.
        """
        pt = features.get("pass_through_ratio", 0)
        txn_count = features.get("txn_count", 0)
        cd = features.get("channel_diversity", 1)
        avg_amt = features.get("avg_txn_amount", 0)
        velocity = features.get("max_hourly_velocity", 0)

        if txn_count <= 5:
            return "dormant"
        if pt > 0.90 and velocity >= 5:
            return "suspected_mule"
        if cd >= 4 and txn_count >= 50:
            return "business"
        return "personal_salary"

    def compute_z_score(self, value: float, population: list[float]) -> float:
        """Z-score relative to a peer population."""
        if len(population) < 3:
            return 0.0
        mu = np.mean(population)
        sigma = np.std(population)
        if sigma < 1e-10:
            return 0.0
        return (value - mu) / sigma

    def score(self, entity_id: str, features: dict,
              all_features: dict[str, dict]) -> tuple[float, list[dict]]:
        """
        Returns (rule_score ∈ [0,1], list_of_triggered_rules).
        Uses z-score against peer group rather than hard thresholds.
        """
        acct_type = self.classify_account_type(features)
        peer_features = {
            k: v for k, v in all_features.items()
            if self.classify_account_type(v) == acct_type and k != entity_id
        }

        triggered = []
        score_components = []

        # ── Rule R1: Structuring (sub-threshold accumulation) ─────────────
        near_threshold = features.get("near_threshold_txn_count", 0)
        if near_threshold >= 3:
            score_components.append(min(near_threshold / 10.0, 1.0))
            triggered.append({
                "rule": "R1_STRUCTURING",
                "detail": f"Detected {near_threshold} transactions just below mandatory reporting thresholds—indicates 'smurfing' to avoid detection.",
                "fraud_type": "STRUCTURING",
                "severity": "HIGH" if near_threshold >= 5 else "MEDIUM",
            })

        # ── Rule R2: Pass-through velocity (mule signature) ───────────────
        pt = features.get("pass_through_ratio", 0)
        velocity = features.get("max_hourly_velocity", 0)
        peer_pt = [v.get("pass_through_ratio", 0) for v in peer_features.values()]
        if len(peer_pt) >= 3:
            pt_z = self.compute_z_score(pt, peer_pt)
            if pt_z > 2.5 and pt > 0.80:
                score_components.append(min(pt_z / 5.0, 1.0))
                triggered.append({
                    "rule": "R2_MULE_PASSTHROUGH",
                    "detail": f"High-velocity 'pass-through' behavior—{pt:.0%} of incoming funds are immediately moved out to other accounts.",
                    "fraud_type": "MULE_CHAIN",
                    "severity": "HIGH",
                })
        elif pt > 0.97 and features.get("total_inflow", 0) > 25000:  # stricter absolute fallback
            score_components.append(0.65)
            triggered.append({
                "rule": "R2_MULE_PASSTHROUGH",
                "detail": f"Extreme pass-through signature—{pt:.0%} of funds dispersed immediately with zero retention (Volume: ₹{features.get('total_inflow',0):,.0f}).",
                "fraud_type": "MULE_CHAIN",
                "severity": "MEDIUM",
            })

        # ── Rule R3: Adaptive velocity (relative to account type) ─────────
        peer_vel = [v.get("max_hourly_velocity", 0) for v in peer_features.values()]
        if len(peer_vel) >= 3:
            vel_z = self.compute_z_score(velocity, peer_vel)
            if vel_z > 3.0:
                score_components.append(min(vel_z / 6.0, 1.0))
                triggered.append({
                    "rule": "R3_VELOCITY_SPIKE",
                    "detail": f"Sudden burst of {velocity} transactions in one hour—highly atypical compared to similar personal accounts.",
                    "fraud_type": "ACCOUNT_TAKEOVER_VELOCITY",
                    "severity": "HIGH",
                })
        elif velocity >= 25:
            score_components.append(0.70)
            triggered.append({
                "rule": "R3_VELOCITY_SPIKE",
                "detail": f"Hourly velocity {velocity} ≥ 25 (absolute threshold)—indicates automated/bot-driven disbursement.",
                "fraud_type": "ACCOUNT_TAKEOVER_VELOCITY",
                "severity": "HIGH",
            })

        # ── Rule R4: High pagerank + betweenness = layering hub ───────────
        pr = features.get("pagerank", 0)
        bc = features.get("betweenness", 0)
        peer_pr = [v.get("pagerank", 0) for v in peer_features.values()]
        if len(peer_pr) >= 3:
            pr_z = self.compute_z_score(pr, peer_pr)
            if pr_z > 2.0 and bc > 0.1:
                score_components.append(min(pr_z / 4.0, 1.0))
                triggered.append({
                    "rule": "R4_LAYERING_HUB",
                    "detail": "Acting as a central 'Layering Hub'—this account is the primary bridge connecting multiple otherwise unrelated fund trails.",
                    "fraud_type": "ROUND_TRIP_LAYERING",
                    "severity": "HIGH",
                })

        # ── Rule R5: Large round amounts (hawala signature) ────────────────
        round_ratio = features.get("round_amount_ratio", 0)
        if round_ratio > 0.60 and features.get("total_inflow", 0) > 5_00_000:
            score_components.append(round_ratio)
            triggered.append({
                "rule": "R5_HAWALA_ROUND_AMOUNTS",
                "detail": f"Uses 'Round Numbers' for {round_ratio:.0%} of volume—highly suspicious sign of informal debt settlement (Hawala).",
                "fraud_type": "HAWALA",
                "severity": "MEDIUM",
            })

        # ── Rule R6: Section 269ST — >2L cash ─────────────────────────────
        cash_amount = features.get("max_single_cash_txn", 0)
        if cash_amount >= 2_00_000:
            score_components.append(0.85)
            triggered.append({
                "rule": "R6_SECTION_269ST",
                "detail": f"Cash transaction of ₹{cash_amount:,.0f} exceeds IT Act Section 269ST limit",
                "fraud_type": "HIGH_VALUE_CASH",
                "severity": "CRITICAL",
            })

        # ── Rule R7: U-Turn / Rapid Layering (FATF Red Flag) ──────────────
        pt = features.get("pass_through_ratio", 0)
        velocity = features.get("max_hourly_velocity", 0)
        if pt > 0.90 and velocity >= 8:
            # Check if inflow and outflow are close in value (typical layering)
            inflow = features.get("total_inflow", 0)
            outflow = features.get("total_outflow", 0)
            if inflow > 50000 and abs(inflow - outflow) / max(1, inflow) < 0.05:
                score_components.append(0.85)
                triggered.append({
                    "rule": "R7_UTURN_LAYERING",
                    "detail": "Rapid In-and-Out flow (U-Turn) detected with high precision. 90%+ funds dispersed within hours.",
                    "fraud_type": "MULE_CHAIN",
                    "severity": "CRITICAL",
                })

        # ── Rule R8: Dormancy Velocity Spike (RBI Master Direction) ───────
        dates = features.get("txn_dates", [])
        if len(dates) >= 5:
            sorted_dates = sorted(dates)
            # If 80% of transactions happened in the last 48 hours of the statement
            # and there's a gap before that, it's a spike.
            recent_threshold = sorted_dates[-1] - timedelta(hours=48)
            recent_txns = [d for d in sorted_dates if d > recent_threshold]
            if len(recent_txns) >= 5 and len(recent_txns) / len(dates) > 0.8:
                score_components.append(0.75)
                triggered.append({
                    "rule": "R8_DORMANCY_SPIKE",
                    "detail": "Sudden high-velocity activity (80% of volume in 48h) in previously quiet account.",
                    "fraud_type": "ACCOUNT_TAKEOVER_VELOCITY",
                    "severity": "HIGH",
                })

        # ── Rule R9: Multi-Source Smurfing (PMLA Rule 3) ───────────────────
        unique_src = features.get("unique_counterparties", 0)
        if unique_src >= 20 and features.get("in_degree", 0) > 30:
            # If many small sources are paying one account
            score_components.append(0.75)
            triggered.append({
                "rule": "R9_SMURFING_COLLECTION",
                "detail": f"Unusual accumulation from {unique_src} unique sources—high-risk collection signature.",
                "fraud_type": "STRUCTURING",
                "severity": "HIGH",
            })

        # ── Rule R10: Identical Amount Clustering (Ledger Balancing) ──────
        txns = features.get("transactions", [])
        if len(txns) >= 5:
            amounts = [t.get("amount", 0) for t in txns]
            from collections import Counter
            counts = Counter(amounts)
            most_common_amt, count = counts.most_common(1)[0]
            if count >= 4 and most_common_amt > 1000:
                score_components.append(0.60)
                triggered.append({
                    "rule": "R10_IDENTICAL_AMOUNT_CLUSTERING",
                    "detail": f"Detected {count} transactions of exactly ₹{most_common_amt:,.2f}. Repeated identical amounts are used to balance illicit ledgers.",
                    "fraud_type": "ROUND_TRIP_LAYERING",
                    "severity": "MEDIUM",
                })

        rule_score = max(score_components) if score_components else 0.0
        return rule_score, triggered


class EnsembleAnomalyDetector:
    """
    Combines Isolation Forest + DBSCAN + adaptive rules into a weighted ensemble.
    """

    IF_WEIGHT = 0.35
    DBSCAN_WEIGHT = 0.30
    RULE_WEIGHT = 0.35
    ALERT_THRESHOLD = 0.55
    REVIEW_THRESHOLD = 0.40

    def __init__(self):
        self.iso_forest = IsolationForest(
            n_estimators=200,
            contamination=0.05,
            max_features=0.8,
            bootstrap=True,
            random_state=42,
        )
        self.scaler = RobustScaler()
        self.rule_engine = AdaptiveRuleEngine()
        self._dbscan_labels = None
        self._feature_matrix = None

    def _compute_adaptive_dbscan_eps(self, X: np.ndarray, k: int = 5) -> float:
        """
        Compute eps from the k-NN distance distribution of the data.
        """
        nbrs = NearestNeighbors(n_neighbors=k).fit(X)
        distances, _ = nbrs.kneighbors(X)
        knn_distances = distances[:, -1]
        return float(np.mean(knn_distances) + 1.5 * np.std(knn_distances))

    def fit_score(
        self,
        entity_features: dict[str, dict],
    ) -> dict[str, dict]:
        """
        Fit the ensemble and return anomaly scores + investigation alerts for all entities.
        """
        entity_ids = list(entity_features.keys())
        if len(entity_ids) < 5:
            # Fallback for small datasets: rule engine only
            results = {}
            for eid in entity_ids:
                rule_score, triggered = self.rule_engine.score(eid, entity_features[eid], entity_features)
                results[eid] = {
                    "final_score": round(rule_score, 4),
                    "if_score": 0.0,
                    "dbscan_anomaly": False,
                    "rule_score": round(rule_score, 4),
                    "triggered_rules": triggered,
                    "fraud_type": triggered[0]["fraud_type"] if triggered else "CLEAN",
                    "alert_level": "ALERT" if rule_score >= 0.5 else "CLEAN",
                    "pmla_sections": "—",
                    "bns_sections": "—",
                    "reporting_obligation": "—",
                    "layman_title": LEGAL_MAP.get(triggered[0]["fraud_type"], {}).get("layman_title", "") if triggered else "",
                    "layman_desc": LEGAL_MAP.get(triggered[0]["fraud_type"], {}).get("layman_desc", "") if triggered else "",
                }
            return results

        # ── Build feature matrix ──────────────────────────────────────────
        X_raw = []
        for eid in entity_ids:
            row = [entity_features[eid].get(f, 0) for f in FEATURE_COLUMNS]
            X_raw.append(row)
        
        X_raw = np.array(X_raw, dtype=np.float32)
        X_raw = np.nan_to_num(X_raw, nan=0.0, posinf=0.0, neginf=0.0)
        
        X_scaled = self.scaler.fit_transform(X_raw)
        self._feature_matrix = X_scaled

        # ── Isolation Forest ──────────────────────────────────────────────
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.iso_forest.fit(X_scaled)
            raw_if_scores = self.iso_forest.decision_function(X_scaled)
        
        if_range = raw_if_scores.max() - raw_if_scores.min()
        if if_range > 1e-9:
             if_scores = (raw_if_scores.max() - raw_if_scores) / if_range
        else:
             if_scores = np.zeros_like(raw_if_scores)

        # ── DBSCAN with adaptive eps ──────────────────────────────────────
        eps = self._compute_adaptive_dbscan_eps(X_scaled)
        dbscan = DBSCAN(eps=eps, min_samples=3, metric="euclidean", n_jobs=-1)
        self._dbscan_labels = dbscan.fit_predict(X_scaled)
        dbscan_scores = np.where(self._dbscan_labels == -1, 1.0, 0.0)

        # ── Adaptive rules ────────────────────────────────────────────────
        results = {}
        for i, entity_id in enumerate(entity_ids):
            features = entity_features[entity_id]
            rule_score, triggered_rules = self.rule_engine.score(
                entity_id, features, entity_features
            )

            final_score = (
                self.IF_WEIGHT * float(if_scores[i]) +
                self.DBSCAN_WEIGHT * float(dbscan_scores[i]) +
                self.RULE_WEIGHT * rule_score
            )

            fraud_type = "UNKNOWN"
            if triggered_rules:
                for severity in ("HIGH", "MEDIUM", "LOW"):
                    high_sev = [r for r in triggered_rules if r.get("severity") == severity]
                    if high_sev:
                        fraud_type = high_sev[0]["fraud_type"]
                        break
            elif final_score < self.REVIEW_THRESHOLD:
                fraud_type = "CLEAN"

            if features.get("in_cycle", False):
                fraud_type = "ROUND_TRIP_LAYERING"
                final_score = max(final_score, 0.70)

            legal = LEGAL_MAP.get(fraud_type, {})

            results[entity_id] = {
                "final_score":    round(final_score, 4),
                "if_score":       round(float(if_scores[i]), 4),
                "dbscan_anomaly": bool(dbscan_scores[i] > 0),
                "rule_score":     round(rule_score, 4),
                "triggered_rules": triggered_rules,
                "fraud_type":     fraud_type,
                "alert_level": (
                    "ALERT" if final_score >= self.ALERT_THRESHOLD
                    else "REVIEW" if final_score >= self.REVIEW_THRESHOLD
                    else "CLEAN"
                ),
                "pmla_sections":  legal.get("pmla", "—"),
                "bns_sections":   legal.get("bns", "—"),
                "reporting_obligation": legal.get("reporting", "—"),
                "layman_title":   legal.get("layman_title", ""),
                "layman_desc":    legal.get("layman_desc", ""),
                
                # New fields for Frontend Forensic Alert Profile (FAP)
                "raw_metrics": {
                    "total_credit": features.get("total_inflow", 0),
                    "total_debit": features.get("total_outflow", 0),
                    "credit_debit_ratio": features.get("cr_dr_ratio", 0),
                    "velocity_score": features.get("max_hourly_velocity", 0),
                    "structuring_score": features.get("near_threshold_txn_count", 0),
                    "cash_out_ratio": features.get("pass_through_ratio", 0), # using pass-through as proxy for cash-out in v2
                    "unique_counterparties": features.get("unique_counterparties", 0),
                    "transactions": features.get("transactions", []),
                    "counterparties": features.get("counterparties", [])
                },
                "feature_contributions": {
                    "Pass-Through Ratio": features.get("pass_through_ratio", 0) * 100,
                    "Velocity Spike": min(features.get("max_hourly_velocity", 0) * 5, 100),
                    "Structuring Risk": min(features.get("near_threshold_txn_count", 0) * 20, 100),
                    "Centrality (Hub)": min(features.get("pagerank", 0) * 1000, 100)
                },
                "flagged_reasons": [tr.get('detail', 'Unknown rule trigger') for tr in triggered_rules],
                "suggested_bns_sections": [
                    {
                        "section": legal.get("bns", "—").split("—")[0].strip(),
                        "title": legal.get("bns", "—").split("—")[-1].strip() if "—" in legal.get("bns", "—") else "Unknown",
                        "description": legal.get("pmla", "—")
                    }
                ] if fraud_type != "CLEAN" and legal else []
            }

            # Nim AI validation for high-risk entities
            if final_score >= self.ALERT_THRESHOLD:
                # Prepare a summary string for the AI
                summary = f"Entity: {entity_id}\nRisk Score: {final_score*100:.1f} / 100\nFraud Type: {fraud_type}\n"
                summary += "Triggered Rules:\n"
                for tr in triggered_rules:
                    summary += f"- {tr.get('rule')}: {tr.get('detail')}\n"
                summary += f"\nFeature summary: Inflow={features.get('total_inflow',0)}, Outflow={features.get('total_outflow',0)}, "
                summary += f"TxnCount={features.get('txn_count',0)}, MaxVelocity={features.get('max_hourly_velocity',0)}"
                
                try:
                    ai_verdict = ai_validate_anomaly(entity_id, summary)
                    results[entity_id]["ai_validation"] = ai_verdict
                    # Override layman_desc only if AI successfully assisted
                    if ai_verdict.get("ai_assisted") and ai_verdict.get("officer_summary"):
                        results[entity_id]["layman_desc"] = ai_verdict["officer_summary"]
                except Exception as e:
                    import logging
                    logging.getLogger(__name__).warning(f"AI Anomaly Validation skipped for {entity_id}: {e}")

        return dict(sorted(
            results.items(),
            key=lambda kv: kv[1]["final_score"],
            reverse=True
        ))
