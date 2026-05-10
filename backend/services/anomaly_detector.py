"""
ML-based anomaly detection for Indian financial fraud.

Uses Isolation Forest with custom feature engineering for
Indian transaction patterns. Outputs per-account risk scores
with explainable feature contributions and BNS section mapping.
"""
import numpy as np
from collections import defaultdict
from datetime import datetime
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler


# BNS (Bharatiya Nyaya Sanhita) section mapping for detected anomaly types
BNS_SECTION_MAP = {
    "high_velocity": {
        "section": "BNS Section 318",
        "title": "Cheating",
        "description": "Rapid transaction velocity indicating coordinated fraud",
    },
    "structuring": {
        "section": "BNS Section 318 r/w Section 61",
        "title": "Cheating with Criminal Conspiracy",
        "description": "Amounts structured below reporting threshold (₹50,000)",
    },
    "mule_pattern": {
        "section": "BNS Section 111",
        "title": "Organized Crime",
        "description": "Account used as intermediary in money mule chain",
    },
    "rapid_cashout": {
        "section": "PMLA Section 3",
        "title": "Money Laundering",
        "description": "Rapid conversion to cash after receiving digital transfers",
    },
    "circular_flow": {
        "section": "PMLA Section 3 r/w BNS Section 336",
        "title": "Money Laundering with Forgery",
        "description": "Circular fund flows indicating layering",
    },
    "impersonation": {
        "section": "BNS Section 319",
        "title": "Cheating by Personation",
        "description": "Pattern consistent with impersonation-based fraud",
    },
    "high_value_anomaly": {
        "section": "BNS Section 318 r/w IT Act Section 66D",
        "title": "Cheating using Computer Resource",
        "description": "Anomalous high-value transaction detected",
    },
}


def compute_account_features(transactions: list[dict]) -> dict[str, dict]:
    """
    Compute per-account features for anomaly detection.
    """
    accounts = defaultdict(lambda: {
        "transactions": [],
        "debits": [],
        "credits": [],
        "counterparties": set(),
        "cash_outs": 0,
        "near_threshold": 0,
        "daily_counts": defaultdict(int),
        "night_txns": 0,
    })

    for txn in transactions:
        acct_id = txn.get("account_id", "unknown")
        acct = accounts[acct_id]
        acct["transactions"].append(txn)

        debit = txn.get("debit", 0)
        credit = txn.get("credit", 0)
        amount = debit if debit > 0 else credit

        if debit > 0:
            acct["debits"].append(debit)
        if credit > 0:
            acct["credits"].append(credit)

        # Counterparty tracking
        cp = txn.get("counterparty") or txn.get("counterparty_account") or txn.get("upi_vpa")
        if cp:
            acct["counterparties"].add(cp)

        # Cash-out detection
        txn_type = txn.get("transaction_type", txn.get("type", ""))
        if txn_type in ("ATM", "CASH_WITHDRAWAL", "CASH WDL") and debit > 0:
            acct["cash_outs"] += 1

        # Structuring detection (amounts between 45K-50K)
        if 45000 <= amount <= 50000:
            acct["near_threshold"] += 1

        # Daily velocity
        date_str = txn.get("date", "")
        if date_str:
            acct["daily_counts"][date_str[:10]] += 1

        # Night transactions
        try:
            if len(date_str) > 10:
                hour = int(date_str[11:13])
                if hour < 6 or hour >= 23:
                    acct["night_txns"] += 1
        except (ValueError, IndexError):
            pass

    # Compute feature vectors
    features = {}
    for acct_id, acct in accounts.items():
        all_amounts = acct["debits"] + acct["credits"]
        total_txns = len(acct["transactions"])

        if total_txns == 0:
            continue

        total_debit = sum(acct["debits"])
        total_credit = sum(acct["credits"])
        avg_amount = np.mean(all_amounts) if all_amounts else 0
        std_amount = np.std(all_amounts) if len(all_amounts) > 1 else 0
        max_amount = max(all_amounts) if all_amounts else 0

        credit_debit_ratio = total_credit / total_debit if total_debit > 0 else (10.0 if total_credit > 0 else 0)
        cash_out_ratio = acct["cash_outs"] / total_txns if total_txns > 0 else 0
        max_daily = max(acct["daily_counts"].values()) if acct["daily_counts"] else 0
        night_ratio = acct["night_txns"] / total_txns if total_txns > 0 else 0

        features[acct_id] = {
            "transaction_count": total_txns,
            "total_debit": round(total_debit, 2),
            "total_credit": round(total_credit, 2),
            "credit_debit_ratio": round(credit_debit_ratio, 3),
            "avg_amount": round(avg_amount, 2),
            "max_amount": round(max_amount, 2),
            "std_amount": round(std_amount, 2),
            "unique_counterparties": len(acct["counterparties"]),
            "cash_out_ratio": round(cash_out_ratio, 3),
            "structuring_score": acct["near_threshold"],
            "velocity_score": max_daily,
            "night_ratio": round(night_ratio, 3),
        }

    return features


def run_anomaly_detection(
    transactions: list[dict],
    contamination: float = 0.15,
) -> list[dict]:
    """
    Run Isolation Forest anomaly detection on account-level features.
    """
    features = compute_account_features(transactions)

    if len(features) < 1:
        return []
    
    raw_scores = []
    predictions = []
    X_scaled = []
    min_score, max_score, score_range = 0, 0, 1
    
    account_ids = list(features.keys())
    feature_names = [
        "transaction_count", "total_debit", "total_credit",
        "credit_debit_ratio", "avg_amount", "max_amount", "std_amount",
        "unique_counterparties", "cash_out_ratio", "structuring_score",
        "velocity_score", "night_ratio",
    ]

    if len(features) >= 2:
        X = np.array([[features[aid][f] for f in feature_names] for aid in account_ids])
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)

        clf = IsolationForest(
            contamination=min(contamination, 0.5),
            random_state=42,
            n_estimators=100,
        )
        clf.fit(X_scaled)
        raw_scores = clf.decision_function(X_scaled)
        predictions = clf.predict(X_scaled)

        min_score = raw_scores.min()
        max_score = raw_scores.max()
        score_range = max_score - min_score if max_score != min_score else 1

    results = []
    for i, acct_id in enumerate(account_ids):
        # Default values
        risk_score = 50.0
        is_anomaly = False
        risk_level = "MEDIUM"
        
        if len(account_ids) >= 2:
            risk_score = round((1 - (raw_scores[i] - min_score) / score_range) * 100, 1)
            risk_score = max(0, min(100, risk_score))
            is_anomaly = predictions[i] == -1
            
            if risk_score >= 85: risk_level = "CRITICAL"
            elif risk_score >= 65: risk_level = "HIGH"
            elif risk_score >= 40: risk_level = "MEDIUM"
            else: risk_level = "LOW"

        # Identify flagged reasons and map to BNS sections
        flagged_reasons = []
        warnings = []
        bns_sections = []
        feat = features[acct_id]

        if len(account_ids) < 2:
             warnings.append("Statistical analysis unavailable (requires 2+ accounts); showing rule-based findings only.")

        # Fraud Rule: High Velocity (Tuned to 15+)
        if feat["velocity_score"] >= 15:
            flagged_reasons.append(f"High velocity: {feat['velocity_score']} transactions in a single day")
            bns_sections.append(BNS_SECTION_MAP["high_velocity"])

        # Fraud Rule: Structuring (Tuned to 5+)
        if feat["structuring_score"] >= 5:
            flagged_reasons.append(f"Structuring detected: {feat['structuring_score']} transactions near ₹50K threshold")
            bns_sections.append(BNS_SECTION_MAP["structuring"])

        # Fraud Rule: Cash-out
        if feat["cash_out_ratio"] >= 0.5:
            flagged_reasons.append(f"High cash-out ratio: {feat['cash_out_ratio']:.0%} of transactions are cash withdrawals")
            bns_sections.append(BNS_SECTION_MAP["rapid_cashout"])

        # Fraud Rule: Money Mule (High Ratio)
        if feat["credit_debit_ratio"] > 10:
            flagged_reasons.append(f"Accumulator/Mule pattern: credit/debit ratio of {feat['credit_debit_ratio']:.1f}")
            bns_sections.append(BNS_SECTION_MAP["mule_pattern"])

        # Fraud Rule: Pass-through
        if 0.90 < feat["credit_debit_ratio"] < 1.10 and feat["transaction_count"] >= 2:
            flagged_reasons.append("High-volume or rapid pass-through flow detected")
            bns_sections.append(BNS_SECTION_MAP["mule_pattern"])

        # Fraud Rule: High Value
        if feat["max_amount"] > 500000:
            flagged_reasons.append(f"High-value transaction: ₹{feat['max_amount']:,.0f}")
            bns_sections.append(BNS_SECTION_MAP["high_value_anomaly"])

        # Final anomaly check: hit any fraud rule OR ML flagged with high score
        actual_anomaly = len(flagged_reasons) > 0 or (is_anomaly and risk_score > 70)
        
        # Adjust risk level based on fraud rules if not already high
        if len(flagged_reasons) >= 2 and risk_level in ("LOW", "MEDIUM"):
            risk_level = "HIGH"
            risk_score = max(risk_score, 75.0)

        # Feature contributions
        feature_contributions = {}
        for j, fname in enumerate(feature_names):
            if len(account_ids) < 2:
                is_driver = any(fname.replace("_", " ") in reason.lower() or fname in reason.lower() for reason in flagged_reasons)
                feature_contributions[fname] = 100.0 if is_driver else 0.0
            else:
                deviation = abs(X_scaled[i][j])
                feature_contributions[fname] = round(min(deviation * 20, 100), 1)

        results.append({
            "account_id": acct_id,
            "risk_score": risk_score,
            "risk_level": risk_level,
            "is_anomaly": actual_anomaly,
            "warnings": warnings,
            "feature_contributions": feature_contributions,
            "flagged_reasons": flagged_reasons,
            "raw_metrics": feat,
            "suggested_bns_sections": [
                {"section": s["section"], "title": s["title"], "description": s["description"]}
                for s in bns_sections
            ],
        })

    results.sort(key=lambda r: r["risk_score"], reverse=True)
    return results
