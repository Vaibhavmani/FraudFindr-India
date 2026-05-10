from collections import defaultdict
from datetime import timedelta
import numpy as np

PMLA_THRESHOLDS = [50_000, 1_00_000, 2_00_000, 5_00_000, 10_00_000, 20_00_000]
BELOW_THRESHOLD_PCT = 0.04   # 4% below threshold = structuring zone
SPLIT_WINDOW_HOURS = 48       # transactions within 48h considered a 'split set'
MIN_SPLIT_COUNT = 3           # minimum splits to flag

class StructuringDetector:
    """
    Three structuring patterns for Indian LEAs:
    1. Sub-threshold accumulation
    2. Split-transaction smurfing
    3. Multi-source smurfing (smurf network)
    """

    def detect_sub_threshold_accumulation(
        self, txns: list[dict], entity_id: str
    ) -> list[dict]:
        alerts = []
        for threshold in PMLA_THRESHOLDS:
            lower = threshold * (1 - BELOW_THRESHOLD_PCT)
            near_threshold = [
                t for t in txns
                if lower <= t["amount"] < threshold
                and t.get("entity_from") == entity_id
                and t.get("channel") not in ("INTEREST", "CHARGES", "ECS_ACH")
            ]
            if len(near_threshold) >= 3:
                alerts.append({
                    "pattern": "SUB_THRESHOLD_ACCUMULATION",
                    "threshold": threshold,
                    "transaction_count": len(near_threshold),
                    "total_amount": sum(t["amount"] for t in near_threshold),
                    "txn_dates": [t["date"] for t in near_threshold],
                    "pmla": "Section 3 PMLA · Rule 3(1)(D) PMLA Rules — CTR avoidance",
                    "bns": "Section 318(4) BNS",
                    "severity": "HIGH" if len(near_threshold) >= 5 else "MEDIUM",
                })
        return alerts

    def detect_split_transactions(
        self, txns: list[dict], entity_id: str
    ) -> list[dict]:
        """
        Detects when a large payment is broken into sub-threshold parts.
        Optimized sliding window.
        """
        alerts = []
        txns_sorted = sorted(
            [t for t in txns if t.get("entity_from") == entity_id],
            key=lambda t: t["date"]
        )

        n = len(txns_sorted)
        j = 0
        for i in range(n):
            window_end = txns_sorted[i]["date"] + timedelta(hours=SPLIT_WINDOW_HOURS)
            # Advance j while it's in the window
            while j < n and txns_sorted[j]["date"] <= window_end:
                j += 1
            
            # window is txns_sorted[i:j]
            window = txns_sorted[i:j]
            
            for threshold in PMLA_THRESHOLDS:
                sub_threshold = [t for t in window if t["amount"] < threshold]
                if len(sub_threshold) >= MIN_SPLIT_COUNT:
                    total = sum(t["amount"] for t in sub_threshold)
                    if total >= threshold:
                        alerts.append({
                            "pattern": "SPLIT_TRANSACTION_SMURFING",
                            "threshold_evaded": threshold,
                            "split_count": len(sub_threshold),
                            "combined_amount": total,
                            "window_hours": SPLIT_WINDOW_HOURS,
                            "pmla": "Section 3 PMLA — Concealment through structuring",
                            "bns": "Section 420 BNS — Cheating · Section 120B BNS",
                            "severity": "HIGH",
                        })
                        break
        
        return self._deduplicate_structuring(alerts)

    def detect_multi_source_smurfing(
        self, txns: list[dict], window_hours: int = 24
    ) -> list[dict]:
        """
        Detects smurf networks: multiple sources → single destination.
        Optimized grouped sliding window.
        """
        alerts = []
        # Pre-group by destination
        by_dest = defaultdict(list)
        for t in txns:
            dest = t.get("entity_to")
            if dest:
                by_dest[dest].append(t)

        for dest, dest_txns in by_dest.items():
            dest_txns.sort(key=lambda x: x["date"])
            n = len(dest_txns)
            k = 0
            for i in range(n):
                window_end = dest_txns[i]["date"] + timedelta(hours=window_hours)
                while k < n and dest_txns[k]["date"] <= window_end:
                    k += 1
                
                window = dest_txns[i:k]
                unique_sources = {t.get("entity_from", "") for t in window}
                
                if len(unique_sources) >= 3:
                    for threshold in PMLA_THRESHOLDS:
                        near = [t for t in window
                                if threshold * (1 - BELOW_THRESHOLD_PCT) <= t["amount"] < threshold]
                        
                        if len(near) >= 3:
                            alerts.append({
                                "pattern": "MULTI_SOURCE_SMURFING",
                                "destination_entity": dest,
                                "source_count": len(unique_sources),
                                "transaction_count": len(near),
                                "total_deposited": sum(t["amount"] for t in near),
                                "window_hours": window_hours,
                                "threshold_evaded": threshold,
                                "pmla": "Section 3 PMLA — Placement via smurf network",
                                "bns": "Section 120B BNS — Criminal conspiracy · Section 420 BNS",
                                "severity": "HIGH",
                            })
                            break
        return alerts

    def _deduplicate_structuring(self, alerts: list[dict]) -> list[dict]:
        seen = set()
        unique = []
        for a in alerts:
            key = (a["pattern"], a.get("threshold_evaded", a.get("threshold")))
            if key not in seen:
                seen.add(key)
                unique.append(a)
        return unique
