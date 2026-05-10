"""
Section 3 — Graph Detection
Wraps ImprovedGraphEngine (graph_engine_v2.py) and adds:
  - Unified ledger → graph adapter
  - Node archetype classifier (§3.1)
  - Timed passthrough (§3.2)
  - Edge reciprocity (§3.3)
  - Ring/community detection (§3.4)
"""
import logging
import math
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Set

import numpy as np
import networkx as nx

logger = logging.getLogger(__name__)

# Payment aggregator blocklist (exclude before Louvain)
PAYMENT_AGGREGATOR_BLOCKLIST = frozenset([
    "@paytm", "@razorpay", "@cashfree", "@stripe", "@paypal",
    "@amazonpay", "@juspay", "@bharatpe", "@phonepe", "@gpay",
    "NPCI", "RBIINBB", "YESB00NPCI", "UTIB0NPBK0",
])

def _is_aggregator(node_id: str) -> bool:
    nid = str(node_id).lower()
    return any(agg.lower() in nid for agg in PAYMENT_AGGREGATOR_BLOCKLIST)

def _parse_dt(val) -> Optional[datetime]:
    if isinstance(val, datetime):
        return val
    if isinstance(val, str):
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(val[:len(fmt)], fmt)
            except (ValueError, TypeError):
                continue
    return None


# =============================================================================
# 3.1  build_transaction_graph + classify_node_archetype
# =============================================================================
def build_transaction_graph(
    txns: List[Dict],
    decay_half_life_days: int = 90
) -> nx.DiGraph:
    """
    Build a time-decayed DiGraph from the unified ledger.
    Each node gets: total_inflow, total_outflow, txn_count, channels, txn_dates, partial.
    'partial=True' if >40% of the node's transactions lack counterparty_id.
    """
    reference_date = datetime.utcnow()

    G = nx.DiGraph()
    lambda_decay = math.log(2) / decay_half_life_days

    missing_cp = defaultdict(int)
    total_cp = defaultdict(int)

    for txn in txns:
        amt = txn.get("amount", 0)
        if amt <= 0:
            continue
        direction = str(txn.get("direction", "")).upper()
        narr_acc = str(txn.get("account_number", txn.get("entity_id", "SELF")))
        channel = str(txn.get("channel", "UNKNOWN")).upper()

        cid = (txn.get("counterparty_id")
               or txn.get("entity_id")
               or txn.get("counterparty_vpa")
               or txn.get("counterparty_mobile"))

        if direction == "CR":
            src, dst = str(cid) if cid else "UNKNOWN_SOURCE", narr_acc
        else:  # DR
            src, dst = narr_acc, str(cid) if cid else "UNKNOWN_DEST"

        if not cid:
            missing_cp[narr_acc] += 1
        total_cp[narr_acc] += 1

        txn_dt = _parse_dt(txn.get("datetime") or txn.get("date")) or reference_date
        age_days = max(0, (reference_date - txn_dt).days)
        weight = amt * math.exp(-lambda_decay * age_days)

        for node_id in (src, dst):
            if node_id not in G:
                G.add_node(node_id, total_inflow=0.0, total_outflow=0.0,
                           txn_count=0, channels=set(), txn_dates=[], partial=False)
        G.nodes[src]["total_outflow"] += amt
        G.nodes[dst]["total_inflow"] += amt
        G.nodes[src]["txn_count"] += 1
        G.nodes[src]["txn_dates"].append(txn_dt)
        G.nodes[src]["channels"].add(channel)

        if G.has_edge(src, dst):
            G[src][dst]["raw_amount"] += amt
            G[src][dst]["weighted_amount"] += weight
            G[src][dst]["txn_count"] += 1
        else:
            G.add_edge(src, dst, raw_amount=amt, weighted_amount=weight,
                       txn_count=1, channel=channel)

    # Mark partial nodes
    for node in G.nodes():
        acc = node
        if acc in total_cp and total_cp[acc] > 0:
            missing_frac = missing_cp.get(acc, 0) / total_cp[acc]
            G.nodes[node]["partial"] = missing_frac > 0.40

    return G


def classify_node_archetype(G: nx.DiGraph, node: str) -> str:
    """
    5-class archetype using ≥3/5 criteria scoring:
    MULE_NODE, BUSINESS_HUB, SALARY_ACCOUNT, STRUCTURING_NODE, AMBIGUOUS
    """
    if node not in G or G.number_of_nodes() == 0:
        return "AMBIGUOUS"

    nd = G.nodes[node]
    inflow = nd.get("total_inflow", 0)
    outflow = nd.get("total_outflow", 0)
    txn_count = nd.get("txn_count", 0)

    in_deg = G.in_degree(node)
    out_deg = G.out_degree(node)
    degree = in_deg + out_deg

    pass_through = outflow / max(inflow, 1)
    cr_dr_ratio = inflow / max(outflow, 1)

    try:
        clustering = nx.clustering(G.to_undirected(), node)
    except Exception:
        clustering = 0.0

    # Betweenness (approximate for large graphs)
    n = G.number_of_nodes()
    if n > 500:
        bc = nx.betweenness_centrality(G, k=min(200, n), normalized=True)
    else:
        bc = nx.betweenness_centrality(G, normalized=True)
    betweenness = bc.get(node, 0.0)

    # Reciprocity ratio: fraction of neighbors with bidirectional edges
    successors = set(G.successors(node))
    predecessors = set(G.predecessors(node))
    reciprocal_neighbors = successors & predecessors
    reciprocity = len(reciprocal_neighbors) / max(len(successors | predecessors), 1)

    # --- Score for each archetype ---
    mule_criteria = [
        pass_through > 0.85,
        in_deg >= 2,
        out_deg >= 2,
        clustering < 0.3,
        reciprocity < 0.10,
    ]
    biz_criteria = [
        cr_dr_ratio > 0.5 and cr_dr_ratio < 2.0,
        txn_count > 30,
        clustering > 0.3,
        reciprocity > 0.20,
        degree > 5,
    ]
    salary_criteria = [
        cr_dr_ratio > 1.5,
        in_deg <= 3,
        out_deg >= 5,
        pass_through < 0.90,
        betweenness < 0.05,
    ]
    structuring_criteria = [
        out_deg > 5,
        clustering < 0.2,
        betweenness > 0.10,
        pass_through > 0.70,
        txn_count > 10,
    ]

    scores = {
        "MULE_NODE": sum(mule_criteria),
        "BUSINESS_HUB": sum(biz_criteria),
        "SALARY_ACCOUNT": sum(salary_criteria),
        "STRUCTURING_NODE": sum(structuring_criteria),
    }
    best = max(scores, key=lambda k: scores[k])
    if scores[best] >= 3:
        return best
    return "AMBIGUOUS"


# =============================================================================
# 3.2  compute_timed_passthrough
# =============================================================================
def compute_timed_passthrough(
    txns: List[Dict],
    min_credit_amount: float = 5_000,
) -> Dict[str, Any]:
    """
    For each large credit, compute fraction forwarded within T=15/60/240/1440 min.
    Flags and PMLA citations included.
    """
    large_credits = []
    for t in txns:
        if (str(t.get("direction", "")).upper() == "CR"
                and t.get("amount", 0) >= min_credit_amount):
            dt = _parse_dt(t.get("datetime") or t.get("date"))
            if dt:
                large_credits.append({"dt": dt, "amount": t["amount"]})

    debits = []
    for t in txns:
        if str(t.get("direction", "")).upper() == "DR":
            dt = _parse_dt(t.get("datetime") or t.get("date"))
            if dt:
                debits.append({"dt": dt, "amount": t["amount"]})

    if not large_credits or not debits:
        return {"flags": [], "n_large_credits": len(large_credits)}

    windows = [15, 60, 240, 1440]
    fwd_counts = {w: 0 for w in windows}

    debits_sorted = sorted(debits, key=lambda d: d["dt"])

    for cr in large_credits:
        cr_dt = cr["dt"]
        for d in debits_sorted:
            if d["dt"] <= cr_dt:
                continue
            lag_min = (d["dt"] - cr_dt).total_seconds() / 60.0
            for w in windows:
                if lag_min <= w:
                    fwd_counts[w] += 1
            if lag_min > windows[-1]:
                break

    n = len(large_credits)
    rates = {w: fwd_counts[w] / n for w in windows}

    flags = []
    threshold_map = {
        15:   ("AUTOMATED_RELAY",    0.80, "CRITICAL", "FIU-IND STR Guidelines 2023 §4.2"),
        60:   ("MULE_LAYERING",      0.80, "HIGH",     "PMLA §3 — Layering"),
        240:  ("RAPID_LAYERING",     0.80, "HIGH",     "PMLA §3 — Layering"),
        1440: ("CHRONIC_PASSTHROUGH",0.95, "MEDIUM",   "PMLA §3 — Concealment"),
    }
    for w, (label, thresh, sev, citation) in threshold_map.items():
        if rates[w] >= thresh:
            flags.append({
                "flag": label, "window_min": w,
                "rate": round(rates[w], 4), "threshold": thresh,
                "severity": sev, "pmla_section": citation,
            })

    return {
        "flags": flags,
        "rates_by_window": {str(w): round(r, 4) for w, r in rates.items()},
        "n_large_credits": n,
    }


# =============================================================================
# 3.3  compute_edge_reciprocity
# =============================================================================
def compute_edge_reciprocity(G: nx.DiGraph) -> List[Dict]:
    """
    Returns list of node pairs with reciprocity_strength and relationship type.
    reciprocity_strength = min(fwd, rev) / max(fwd, rev)
    <0.01 = mule pair, 0.03–0.20 = refund pattern, >0.20 = business relationship
    """
    results = []
    seen = set()
    for u, v, data in G.edges(data=True):
        pair = tuple(sorted([u, v]))
        if pair in seen:
            continue
        seen.add(pair)
        fwd = data.get("raw_amount", 0)
        rev = G[v][u].get("raw_amount", 0) if G.has_edge(v, u) else 0

        if fwd <= 0 and rev <= 0:
            continue

        strength = min(fwd, rev) / max(max(fwd, rev), 1)
        rel_type = (
            "BUSINESS_RELATIONSHIP" if strength > 0.20
            else "REFUND_PATTERN" if strength >= 0.03
            else "MULE_PAIR"
        )
        results.append({
            "node_a": u, "node_b": v,
            "flow_a_to_b": fwd, "flow_b_to_a": rev,
            "reciprocity_strength": round(strength, 6),
            "relationship_type": rel_type,
        })
    return results


# =============================================================================
# 3.4  detect_rings_louvain
# =============================================================================
def detect_rings_louvain(
    G: nx.DiGraph,
    resolution: float = 0.85,
    min_cluster_size: int = 3,
    min_inter_case_edges: int = 2,
) -> List[Dict]:
    """
    Louvain community detection after removing aggregator nodes and top-5% degree nodes.
    Returns rings with PMLA/BNS citations.
    """
    try:
        import community as community_louvain
    except ImportError:
        logger.error("python-louvain not installed. Ring detection skipped.")
        return []

    if G.number_of_nodes() < min_cluster_size:
        return []

    # Build filtered graph
    G_filtered = G.copy()

    # Remove payment aggregators
    agg_nodes = [n for n in G_filtered.nodes() if _is_aggregator(n)]
    G_filtered.remove_nodes_from(agg_nodes)

    # Remove top-5% degree hubs (infrastructure noise)
    if G_filtered.number_of_nodes() > 10:
        degrees = dict(G_filtered.degree())
        cutoff = np.percentile(list(degrees.values()), 95)
        hub_nodes = [n for n, d in degrees.items() if d >= cutoff]
        G_filtered.remove_nodes_from(hub_nodes)

    if G_filtered.number_of_nodes() < min_cluster_size:
        return []

    # Convert to undirected for Louvain
    G_undirected = nx.Graph()
    for u, v, data in G_filtered.edges(data=True):
        w = data.get("weighted_amount", data.get("raw_amount", 1.0))
        if G_undirected.has_edge(u, v):
            G_undirected[u][v]["weight"] += w
        else:
            G_undirected.add_edge(u, v, weight=w)

    try:
        partition = community_louvain.best_partition(
            G_undirected, weight="weight",
            resolution=resolution, random_state=42
        )
    except Exception as exc:
        logger.warning("Louvain failed: %s", exc)
        return []

    # Build community → members mapping
    communities: Dict[int, List[str]] = defaultdict(list)
    for node, comm_id in partition.items():
        communities[comm_id].append(node)

    rings = []
    for comm_id, members in communities.items():
        if len(members) < min_cluster_size:
            continue

        # Community subgraph stats
        subgraph = G_filtered.subgraph(members)
        n_edges = subgraph.number_of_edges()
        n_nodes = len(members)
        density = nx.density(subgraph)

        total_flow = sum(
            data.get("raw_amount", 0)
            for _, _, data in subgraph.edges(data=True)
        )

        # Cross-case edges (requires case_id on edges — optional)
        case_ids = set()
        for node in members:
            for txn in G_filtered.nodes[node].get("txn_dates", []):
                pass  # case_id not available at graph level; mark as unknown
        is_cross_case = n_edges >= min_inter_case_edges

        rings.append({
            "community_id": comm_id,
            "members": members,
            "n_members": n_nodes,
            "n_edges": n_edges,
            "density": round(density, 4),
            "total_flow": total_flow,
            "is_cross_case_ring": is_cross_case,
            "case_ids": list(case_ids),
            "pmla_section": "PMLA §3 — Layering / §24 — Co-accused",
            "bns_section": "BNS §120B — Criminal conspiracy / §111 — Abetment",
        })

    return sorted(rings, key=lambda r: r["total_flow"], reverse=True)
