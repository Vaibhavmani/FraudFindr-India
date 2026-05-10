import networkx as nx
import numpy as np
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Optional
import math

# pip install python-louvain networkx
import community as community_louvain


class ImprovedGraphEngine:
    """
    Graph engine with time-decay edges, PageRank, Louvain community detection,
    hop-path mule chain analysis, and pass-through ratio computation.
    All node features are extracted as a vector for the anomaly detector.
    """

    # Time decay half-life in days — transactions >90 days old have
    # significantly lower edge weight. This prevents old legitimate 
    # activity from masking recent fraud.
    DECAY_HALF_LIFE_DAYS = 90

    def __init__(self):
        self.G = nx.DiGraph()
        self._reference_date: Optional[datetime] = None

    def build(self, transactions: list[dict], reference_date: Optional[datetime] = None) -> None:
        """
        Build the graph from normalised transaction list.
        Each transaction must have: entity_from, entity_to, amount, date, channel, utr.
        entity_from and entity_to should already be resolved canonical entity IDs.
        """
        self._reference_date = reference_date or datetime.utcnow()
        self.G.clear()

        for txn in transactions:
            src = txn["entity_from"]
            dst = txn["entity_to"]
            raw_val = txn.get("amount") or 0
            if isinstance(raw_val, (int, float)):
                amount = float(raw_val)
            else:
                cleaned = str(raw_val).replace(",", "").replace("₹", "").strip()
                try: amount = float(cleaned)
                except: amount = 0.0
            
            txn_date = txn["date"]
            if isinstance(txn_date, str):
                try:
                    txn_date = datetime.fromisoformat(txn_date)
                except ValueError:
                    try:
                        txn_date = datetime.strptime(txn_date, "%Y-%m-%d")
                    except ValueError:
                        continue # Skip this transaction if date is invalid
            
            if not isinstance(txn_date, datetime):
                continue # Safety check
            
            channel = txn.get("channel", "UNKNOWN")

            # ── Time-decay weight ─────────────────────────────────────────
            # w = amount × e^(−λ × age_days)
            # λ = ln(2) / half_life
            age_days = (self._reference_date - txn_date).days
            decay = math.exp(-math.log(2) * max(0, age_days) / self.DECAY_HALF_LIFE_DAYS)
            weighted_amount = amount * decay

            # ── Node metadata ─────────────────────────────────────────────
            for node_id in (src, dst):
                if node_id not in self.G:
                    self.G.add_node(node_id, total_in=0.0, total_out=0.0,
                                    volume=0.0,
                                    transaction_count=0, txn_dates=[], channels=set())

            self.G.nodes[src]["total_out"] += amount
            self.G.nodes[dst]["total_in"] += amount
            self.G.nodes[src]["volume"] += amount
            self.G.nodes[dst]["volume"] += amount
            self.G.nodes[src]["transaction_count"] += 1
            self.G.nodes[src]["txn_dates"].append(txn_date)
            self.G.nodes[src]["channels"].add(channel)

            # ── Edge accumulation ─────────────────────────────────────────
            txn_entry = {
                "date": txn_date.isoformat(),
                "amount": amount,
                "channel": channel,
                "utr": txn.get("utr", "")
            }

            if self.G.has_edge(src, dst):
                self.G[src][dst]["raw_amount"] += amount
                self.G[src][dst]["weighted_amount"] += weighted_amount
                self.G[src][dst]["txn_count"] += 1
                self.G[src][dst]["transactions"].append(txn_entry)
            else:
                self.G.add_edge(src, dst,
                    raw_amount=amount,
                    weighted_amount=weighted_amount,
                    txn_count=1,
                    first_txn=txn_date,
                    last_txn=txn_date,
                    transactions=[txn_entry],
                    channel=channel)

    # ── Algorithm 1: PageRank (improved over betweenness-only) ───────────────
    def compute_pagerank(self, alpha: float = 0.85) -> dict[str, float]:
        """
        PageRank with WEIGHTED edges — standard NX PageRank uses topology only.
        We weight by 'weighted_amount' so high-value flows dominate the rank.
        A high PageRank node is a destination that receives from many important sources.
        This reliably finds: accumulator accounts, controller accounts, final layering targets.
        """
        if len(self.G) == 0: return {}
        return nx.pagerank(self.G, alpha=alpha, weight="weighted_amount")

    # ── Algorithm 2: Betweenness centrality (keep, but improve) ──────────────
    def compute_betweenness(self) -> dict[str, float]:
        """
        Use approximate betweenness (k=200 samples) for large graphs.
        Falls back to exact for graphs < 500 nodes.
        A high betweenness node is a 'bridge' — removing it disconnects the network.
        This finds: layering hubs, hawala operators, transfer agents.
        """
        n = self.G.number_of_nodes()
        if n == 0: return {}
        if n <= 500:
            return nx.betweenness_centrality(self.G, weight="weighted_amount",
                                             normalized=True)
        else:
            return nx.betweenness_centrality(self.G, weight="weighted_amount",
                                             normalized=True, k=min(200, n))

    # ── Algorithm 3: Louvain community detection ─────────────────────────────
    def compute_communities(self) -> dict[str, int]:
        """
        Louvain algorithm finds densely-connected groups (communities).
        In fraud networks: a community is a criminal enterprise.
        Multiple separate fraud rings appear as separate communities.
        
        IMPORTANT: Louvain works on undirected graphs. We convert by
        summing bidirectional edge weights — the direction is captured
        in the per-node in/out features.
        """
        if len(self.G) == 0: return {}
        G_undirected = nx.Graph()
        for u, v, data in self.G.edges(data=True):
            w = data.get("weighted_amount", 1.0)
            if G_undirected.has_edge(u, v):
                G_undirected[u][v]["weight"] += w
            else:
                G_undirected.add_edge(u, v, weight=w)
        
        partition = community_louvain.best_partition(G_undirected, weight="weight",
                                                      random_state=42)
        return partition  # {node_id: community_id}

    # ── Algorithm 4: Weighted cycle detection ────────────────────────────────
    def find_weighted_cycles(
        self,
        min_cycle_amount: float = 100_000,
        max_cycle_length: int = 5
    ) -> list[dict]:
        """
        Finds circular fund flows — the core layering signature.
        
        Algorithm: DFS-based cycle detection with pruning.
        We only report cycles where the minimum edge weight along the path
        exceeds min_cycle_amount (prevents noise from tiny circular payments).
        
        To prevent combinatorial explosion on dense graphs (especially cross-statement),
        we prune 'super-nodes' (degree > 50) as they are usually institutional hubs,
        not true layering rings.
        """
        cycles = []
        
        # Pre-compute degrees to prune super-nodes
        in_degrees = dict(self.G.in_degree())
        out_degrees = dict(self.G.out_degree())
        valid_nodes = {n for n in self.G.nodes() if in_degrees.get(n, 0) + out_degrees.get(n, 0) < 50}
        
        def dfs(start: str, current: str, path: list[str],
                path_set: set[str], min_edge: float):
            if len(path) > max_cycle_length:
                return
            for neighbor in self.G.successors(current):
                if neighbor not in valid_nodes and neighbor != start:
                    continue  # Prune paths through super-nodes (unless it's the start node completing the cycle)
                    
                edge_w = self.G[current][neighbor]["raw_amount"]
                new_min = min(min_edge, edge_w)
                if neighbor == start and len(path) >= 2:
                    # Found a cycle — record it
                    cycles.append({
                        "cycle_nodes": path + [start],
                        "length": len(path),
                        "min_edge_amount": new_min,
                        "total_cycled": new_min,  # conservative estimate
                        "pmla_section": "Section 3 PMLA — Layering",
                        "bns_section": "Section 420 BNS — Cheating",
                    })
                elif neighbor not in path_set:
                    path_set.add(neighbor)
                    dfs(start, neighbor, path + [neighbor], path_set, new_min)
                    path_set.discard(neighbor)

        for node in valid_nodes:
            dfs(node, node, [node], {node}, float("inf"))

        # Filter by minimum amount and deduplicate rotations
        significant = [c for c in cycles if c["min_edge_amount"] >= min_cycle_amount]
        return self._deduplicate_cycles(significant)

    def _deduplicate_cycles(self, cycles: list[dict]) -> list[dict]:
        """Remove cycles that are rotations of each other."""
        seen_frozensets = set()
        unique = []
        for c in cycles:
            key = frozenset(c["cycle_nodes"])
            if key not in seen_frozensets:
                seen_frozensets.add(key)
                unique.append(c)
        return unique

    # ── Algorithm 5: Hop-path mule chain analysis ─────────────────────────────
    def find_mule_chains(
        self,
        seed_entities: list[str],
        max_hops: int = 5,
        min_hop_amount: float = 10_000
    ) -> list[dict]:
        """
        BFS from high-velocity or high-flag seed entities to trace mule chains.
        
        A mule chain signature:
        - Money arrives (CR) in large chunks
        - Is forwarded (DR) very quickly (< 48h) to the next node
        - Very little is retained (pass-through ratio > 0.85)
        - Chain terminates at an ATM withdrawal or CASH_DEP (the liquidation point)
        
        This detects the "4 hops to cash" pattern that's universal in
        Indian cybercrime fund flows.
        """
        chains = []
        
        for seed in seed_entities:
            if seed not in self.G:
                continue
            
            visited = {seed: {"hops": 0, "cumulative_amount": 0, "path": [seed]}}
            queue = [seed]
            
            while queue:
                current = queue.pop(0)
                current_info = visited[current]
                
                if current_info["hops"] >= max_hops:
                    continue
                
                for neighbor in self.G.successors(current):
                    edge = self.G[current][neighbor]
                    if edge["raw_amount"] < min_hop_amount:
                        continue
                    if neighbor in visited:
                        continue
                    
                    # Check pass-through signature for current node
                    node_data = self.G.nodes[current]
                    inflow = node_data.get("total_in", 0)
                    outflow = node_data.get("total_out", 0)
                    pass_through = outflow / max(inflow, 1)
                    
                    hop_info = {
                        "hops": current_info["hops"] + 1,
                        "cumulative_amount": edge["raw_amount"],
                        "path": current_info["path"] + [neighbor],
                        "pass_through_at_current": pass_through,
                    }
                    visited[neighbor] = hop_info
                    queue.append(neighbor)
                    
                    # Check if this is a cash-out terminus
                    neighbor_node = self.G.nodes.get(neighbor, {})
                    if "ATM" in neighbor_node.get("channels", set()) or \
                       "CASH_DEP" in neighbor_node.get("channels", set()):
                        chains.append({
                            "chain_path": hop_info["path"],
                            "total_hops": hop_info["hops"],
                            "terminus_type": "CASH_OUT",
                            "estimated_amount": hop_info["cumulative_amount"],
                            "pmla_section": "Section 3 PMLA — Placement/Layering",
                            "bns_section": "Section 318 BNS — Cheating / 420 BNS",
                        })
        return chains

    # ── Algorithm 6: Pass-through ratio ──────────────────────────────────────
    def compute_pass_through_ratios(self) -> dict[str, float]:
        """
        Pass-through ratio = total_outflow / total_inflow
        
        A legitimate salary account: receives salary (CR), pays bills/EMIs (DR).
        Pass-through ~ 0.7–0.9 (some savings kept).
        
        A mule account: receives fraud money, immediately forwards it.
        Pass-through > 0.95 — almost everything received is passed forward.
        
        This is MORE useful than the current cr_dr_ratio > 10x heuristic
        because it catches accounts that both receive AND send large amounts
        (the actual mule pattern) rather than just one-directional flows.
        """
        ratios = {}
        for node in self.G.nodes():
            inflow = self.G.nodes[node].get("total_in", 0)
            outflow = self.G.nodes[node].get("total_out", 0)
            if inflow > 0:
                ratios[node] = min(outflow / inflow, 5.0)  # cap at 5x to avoid inf
            else:
                ratios[node] = 0.0
        return ratios

    # ── Feature vector extraction ─────────────────────────────────────────────
    def extract_node_features(self) -> dict[str, dict]:
        """
        Extract a 20-feature vector per node for the anomaly detector.
        This replaces the incomplete feature set in the current anomaly_detector.py.
        """
        if len(self.G) == 0: return {}
        
        pr = self.compute_pagerank()
        bc = self.compute_betweenness()
        communities = self.compute_communities()
        pt_ratios = self.compute_pass_through_ratios()

        features = {}
        for node in self.G.nodes():
            nd = self.G.nodes[node]
            inflow = nd.get("total_in", 0)
            outflow = nd.get("total_out", 0)
            txn_count = nd.get("transaction_count", 0)

            # Temporal features from transaction date list
            dates = sorted(nd.get("txn_dates", []))
            night_count = 0
            weekend_count = 0
            max_hourly_velocity = 0
            burst_count = 0

            if dates:
                for d in dates:
                    if hasattr(d, "hour") and 0 <= d.hour < 5:
                        night_count += 1
                    if hasattr(d, "weekday") and d.weekday() >= 5:
                        weekend_count += 1
                
                # Velocity in sliding 1-hour windows
                if len(dates) >= 2:
                    for i in range(len(dates)):
                        window_end = dates[i] + timedelta(hours=1)
                        window_txns = sum(1 for d in dates[i:] if d <= window_end)
                        max_hourly_velocity = max(max_hourly_velocity, window_txns)
                        if window_txns >= 10:
                            burst_count += 1

            # Extract all transactions and counterparties from connected edges
            node_txns = []
            counterparties = set()
            
            # Incoming transactions
            for pred in self.G.predecessors(node):
                counterparties.add(pred)
                for t in self.G[pred][node].get("transactions", []):
                    node_txns.append({**t, "counterparty": pred, "type": "CREDIT"})
                    
            # Outgoing transactions
            for succ in self.G.successors(node):
                counterparties.add(succ)
                for t in self.G[node][succ].get("transactions", []):
                    node_txns.append({**t, "counterparty": succ, "type": "DEBIT"})
            
            # Sort transactions by date descending
            node_txns.sort(key=lambda x: x.get("date", ""), reverse=True)

            # Round amount analysis
            round_count = 0
            max_cash = 0
            for t in node_txns:
                amt = t.get("amount", 0)
                if amt > 0 and (amt % 100 == 0 or amt % 500 == 0 or amt % 1000 == 0):
                    round_count += 1
                if "ATM" in t.get("channel", "") or "CASH" in t.get("channel", ""):
                    max_cash = max(max_cash, amt)

            features[node] = {
                # Structural
                "in_degree":              self.G.in_degree(node),
                "out_degree":             self.G.out_degree(node),
                "pagerank":               pr.get(node, 0),
                "betweenness":            bc.get(node, 0),
                "clustering_coeff":       nx.clustering(self.G.to_undirected(), node),
                "community_id":           communities.get(node, -1),
                # Flow
                "total_inflow":           inflow,
                "total_outflow":          outflow,
                "cr_dr_ratio":            inflow / max(outflow, 1),
                "pass_through_ratio":     pt_ratios.get(node, 0),
                "unique_counterparties":  self.G.degree(node),
                "avg_txn_amount":         (inflow + outflow) / max(txn_count, 1),
                "round_amount_ratio":     round_count / max(txn_count, 1),
                "max_single_cash_txn":    max_cash,
                # Temporal
                "txn_count":              txn_count,
                "night_ratio":            night_count / max(txn_count, 1),
                "weekend_ratio":          weekend_count / max(txn_count, 1),
                "max_hourly_velocity":    max_hourly_velocity,
                "burst_count":            burst_count,
                # Composite
                "net_flow":               inflow - outflow,
                "flow_concentration":     max(inflow, outflow) / max(min(inflow, outflow), 1),
                "channel_diversity":      len(nd.get("channels", set())),
                # Raw Evidence Data for UI
                "transactions":           node_txns,
                "counterparties":         list(counterparties)
            }
        return features
