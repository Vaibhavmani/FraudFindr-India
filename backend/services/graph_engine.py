"""
Graph-based fund trail engine using NetworkX.

Builds a directed multigraph of fund flows, detects cycles (circular
transactions), computes centrality metrics, and exports visualization
data for the frontend.
"""
import networkx as nx
from collections import defaultdict
from typing import Optional


def build_fund_graph(transactions: list[dict]) -> nx.DiGraph:
    """
    Build a directed graph from transactions.

    Nodes = accounts/VPAs/counterparties/UTRs
    Edges = money flows (weighted by amount)
    """
    G = nx.DiGraph()

    for txn in transactions:
        account_id = txn.get("account_id", "unknown")
        counterparty = txn.get("counterparty") or txn.get("counterparty_account") or txn.get("upi_vpa")
        utr = txn.get("upi_utr") or txn.get("utr")
        debit = txn.get("debit", 0)
        credit = txn.get("credit", 0)
        txn_type = txn.get("transaction_type", txn.get("type", "UNKNOWN"))
        description = txn.get("description", "")
        amount = debit if debit > 0 else credit

        if amount == 0:
            continue
            
        if not counterparty:
            # If we have a UTR but no name, use UTR as counterparty
            if utr:
                counterparty = f"UTR:{utr}"
            else:
                counterparty = "EXTERNAL_ENTITY"

        # Determine direction: debit = money OUT, credit = money IN
        if debit > 0:
            src, dst = account_id, counterparty
        else:
            src, dst = counterparty, account_id

        # Add or update edge
        # We use a key based on src-dst to aggregate, but we keep details
        if G.has_edge(src, dst):
            G[src][dst]["weight"] += amount
            G[src][dst]["count"] += 1
            if amount not in G[src][dst]["amounts"]:
                G[src][dst]["amounts"].append(amount)
        else:
            G.add_edge(
                src, dst,
                weight=amount,
                count=1,
                amounts=[amount],
                transaction_type=txn_type,
                description=description,
                utr=utr
            )
            
        # Bridge logic: If we have a UTR, we also want to ensure the UTR itself is a searchable node
        # if the counterparty is just a name. This allows linking multiple names to one UTR.
        if utr and not counterparty.startswith("UTR:"):
            utr_node = f"UTR:{utr}"
            # Link counterparty to UTR (metadata link)
            if not G.has_edge(counterparty, utr_node):
                G.add_edge(counterparty, utr_node, weight=0, count=0, type="metadata")

    # Compute node attributes
    for node in G.nodes():
        total_in = sum(G[u][node]["weight"] for u in G.predecessors(node))
        total_out = sum(G[node][v]["weight"] for v in G.successors(node))
        txn_count = sum(G[u][node]["count"] for u in G.predecessors(node)) + \
                    sum(G[node][v]["count"] for v in G.successors(node))

        G.nodes[node]["total_in"] = round(total_in, 2)
        G.nodes[node]["total_out"] = round(total_out, 2)
        G.nodes[node]["transaction_count"] = txn_count
        G.nodes[node]["volume"] = total_in + total_out
        G.nodes[node]["in_out_ratio"] = round(total_in / total_out, 3) if total_out > 0 else float("inf")

    return G


def detect_cycles(G: nx.DiGraph) -> list[list[str]]:
    """Detect circular transaction patterns (money laundering indicator)."""
    try:
        # Ignore metadata-only edges for cycle detection
        subgraph = nx.DiGraph([(u, v, d) for u, v, d in G.edges(data=True) if d.get("weight", 0) > 0])
        cycles = list(nx.simple_cycles(subgraph))
        cycles.sort(key=len, reverse=True)
        return cycles[:20]
    except Exception:
        return []


def find_fund_trails(G: nx.DiGraph, source: str, max_hops: int = 10) -> list[list[str]]:
    """Find all fund trails originating from a source account."""
    if source not in G:
        return []

    trails = []
    for target in G.nodes():
        if target == source:
            continue
        try:
            paths = list(nx.all_simple_paths(G, source, target, cutoff=max_hops))
            trails.extend(paths)
        except nx.NetworkXError:
            continue

    trails.sort(key=len, reverse=True)
    return trails[:50]


def compute_centrality(G: nx.DiGraph) -> dict[str, float]:
    """Compute betweenness centrality."""
    if len(G) == 0:
        return {}
    try:
        # Use only financial edges for centrality
        subgraph = nx.DiGraph([(u, v, d) for u, v, d in G.edges(data=True) if d.get("weight", 0) > 0])
        centrality = nx.betweenness_centrality(subgraph, weight="weight")
        return {k: round(v, 4) for k, v in centrality.items()}
    except Exception:
        return {}


def graph_to_visualization_json(G, risk_scores=None, centrality=None, cycles=None, 
                                 min_volume=0, min_risk=0, entity_names=None):
    """
    Export NetworkX graph to vis.js format with forensic styling and server-side filtering.
    """
    if risk_scores is None: risk_scores = {}
    if cycles is None: cycles = []
    if entity_names is None: entity_names = {}
    
    # Calculate centrality if not provided
    if centrality is None:
        try:
            centrality = nx.degree_centrality(G)
        except:
            centrality = {n: 0 for n in G.nodes()}

    # ── 1. Determine which nodes to keep (Smart Pruning) ──────────────────
    nodes_to_keep = set()
    centrality = compute_centrality(G)
    cycles = detect_cycles(G)

    # Heuristic: Auto-calculate a noise threshold if min_volume is 0 but graph is massive
    effective_min_volume = min_volume
    if min_volume == 0 and len(G.nodes) > 50:
        # Default to pruning nodes with < 1% of total volume for large graphs
        total_graph_vol = sum(d.get("volume", 0) for _, d in G.nodes(data=True))
        effective_min_volume = total_graph_vol * 0.01

    for node_id, node_data in G.nodes(data=True):
        score = risk_scores.get(node_id, centrality.get(node_id, 0) * 100)
        # Fallback volume if not explicitly set
        volume = node_data.get("volume", node_data.get("total_in", 0) + node_data.get("total_out", 0))
        
        # Primary account always kept
        if node_data.get("is_primary") or "Primary Account" in str(node_id) or "AccountStatement" in str(node_id):
            nodes_to_keep.add(node_id)
            continue
            
        # Flagged nodes (high risk or in cycles) always kept
        if score >= 50 or any(node_id in c for c in cycles):
            nodes_to_keep.add(node_id)
            continue
            
        # Threshold check
        if volume >= effective_min_volume and score >= min_risk:
            nodes_to_keep.add(node_id)
            continue

    # ── 2. Build nodes ────────────────────────────────────────────────────
    nodes = []
    # Calculate max volume among KEPT nodes for relative sizing
    kept_volumes = [G.nodes[nid].get("volume", 0) for nid in nodes_to_keep]
    max_vol = max(kept_volumes + [1])
    
    for node_id in nodes_to_keep:
        node_data = G.nodes[node_id]
        score = risk_scores.get(node_id, centrality.get(node_id, 0) * 100)
        volume = node_data.get("volume", node_data.get("total_in", 0) + node_data.get("total_out", 0))

        # Build Rich Label
        name = entity_names.get(node_id, "Unknown Entity")
        if name == node_id or name == "Unknown Entity":
            label = str(node_id)
        else:
            label = f"{name}\n{node_id}"
        
        if len(label) > 40:
            label = label[:37] + "..."

        risk_level = "LOW"
        color = "#10b981" # Green
        if score >= 75: 
            risk_level = "CRITICAL"
            color = "#ef4444" # Red
        elif score >= 50: 
            risk_level = "HIGH"
            color = "#f97316" # Orange
        elif score >= 25: 
            risk_level = "MEDIUM"
            color = "#eab308" # Yellow

        # Node size based on volume (log scale or relative)
        size = 20 + (volume / max_vol) * 40

        nodes.append({
            "id": node_id,
            "label": label,
            "risk_score": round(score, 1),
            "risk_level": risk_level,
            "color": color,
            "total_in": node_data.get("total_in", 0),
            "total_out": node_data.get("total_out", 0),
            "volume": volume,
            "transaction_count": node_data.get("transaction_count", 0),
            "is_flagged": score >= 50 or any(node_id in c for c in cycles),
            "centrality": centrality.get(node_id, 0),
            "size": size,
            "node_type": "UTR" if str(node_id).startswith("UTR:") else "ACCOUNT",
            "borderWidth": 3 if any(node_id in c for c in cycles) else 1,
            "shadow": score >= 50
        })

    # ── 3. Build edges ────────────────────────────────────────────────────
    edges = []
    for src, dst, data in G.edges(data=True):
        if src not in nodes_to_keep or dst not in nodes_to_keep:
            continue
            
        if data.get("type") == "metadata":
             edges.append({
                "source": src,
                "target": dst,
                "amount": 0,
                "count": 0,
                "transaction_type": "METADATA",
                "label": "LINK",
                "style": "dashed",
                "color": "rgba(255,255,255,0.2)"
            })
             continue

        # Edge color based on direction/risk
        edge_color = "rgba(255,255,255,0.3)"
        src_score = risk_scores.get(src, 0)
        dst_score = risk_scores.get(dst, 0)
        if src_score >= 50 or dst_score >= 50:
            edge_color = "#f43f5e" # Rose red for risky edges

        edges.append({
            "source": src,
            "target": dst,
            "amount": round(data.get("weight", 0), 2),
            "count": data.get("count", 1),
            "transaction_type": data.get("transaction_type", ""),
            "label": f"₹{data.get('weight', 0):,.0f}",
            "width": 1 + (data.get("weight", 0) / max_vol) * 10,
            "color": edge_color,
            "arrows": "to"
        })

    # Stats
    max_chain = 0
    if cycles:
        max_chain = max(len(c) for c in cycles)

    total_traced = sum(d.get("weight", 0) for _, _, d in G.edges(data=True) if d.get("type") != "metadata")

    return {
        "nodes": nodes,
        "edges": edges,
        "cycles_detected": cycles,
        "max_chain_length": max_chain,
        "total_amount_traced": round(total_traced, 2),
        "num_nodes": len(nodes),
        "num_edges": len(edges),
        "filtered": min_volume > 0 or min_risk > 0
    }
