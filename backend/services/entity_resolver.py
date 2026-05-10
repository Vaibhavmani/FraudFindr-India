from dataclasses import dataclass, field
from typing import Optional
import re
import jellyfish  # pip install jellyfish

@dataclass
class RawIdentity:
    raw_id: str           # original account_id or VPA or mobile
    id_type: str          # "account" | "vpa" | "mobile" | "name"
    bank: Optional[str] = None
    ifsc: Optional[str] = None
    raw_name: Optional[str] = None

class UnionFind:
    """Path-compressed union-find for entity merging."""
    def __init__(self):
        self.parent: dict[str, str] = {}
        self.rank: dict[str, int] = {}
        self.members: dict[str, set[str]] = {}

    def find(self, x: str) -> str:
        if x not in self.parent:
            self.parent[x] = x
            self.rank[x] = 0
            self.members[x] = {x}
        if self.parent[x] != x:
            self.parent[x] = self.find(self.parent[x])  # path compression
        return self.parent[x]

    def union(self, x: str, y: str) -> None:
        rx, ry = self.find(x), self.find(y)
        if rx == ry:
            return
        if self.rank[rx] < self.rank[ry]:
            rx, ry = ry, rx
        self.parent[ry] = rx
        self.members[rx] |= self.members[ry]
        if self.rank[rx] == self.rank[ry]:
            self.rank[rx] += 1

    def get_entity_id(self, x: str) -> str:
        return self.find(x)

    def get_all_members(self, x: str) -> set[str]:
        root = self.find(x)
        return self.members.get(root, {x})


class EntityResolver:
    """
    Resolves raw identifiers into canonical entities using 4 linking rules.
    This is the foundation of graph accuracy — run before building the graph.
    """

    # Minimum Jaro-Winkler similarity to consider names as the same person.
    # Set to 0.88 — tighter than typical 0.85 to reduce false positives in Indian names.
    NAME_SIM_THRESHOLD = 0.88

    # If two names share the same 4-char IFSC prefix (same bank region),
    # lower the threshold slightly — geographic proximity boosts confidence.
    NAME_SIM_THRESHOLD_WITH_IFSC = 0.84

    def __init__(self):
        self.uf = UnionFind()
        self._mobile_to_vpas: dict[str, list[str]] = {}
        self._name_to_ids: dict[str, list[tuple[str, Optional[str]]]] = {}

    # ─── Rule 1: VPA → mobile linking ────────────────────────────────────────
    def register_vpa(self, vpa: str, account_id: str) -> None:
        """
        VPAs often contain the registered mobile number.
        Pattern: '9876543210@ybl' — the prefix IS the mobile number.
        If two VPAs share the same mobile prefix → same person.
        """
        vpa = vpa.lower().strip()
        mobile_match = re.match(r'^(9[0-9]{9}|8[0-9]{9}|7[0-9]{9}|6[0-9]{9})@', vpa)
        if mobile_match:
            mobile = mobile_match.group(1)
            self._mobile_to_vpas.setdefault(mobile, []).append(vpa)
            # Link this VPA and account under the mobile number
            self.uf.union(vpa, mobile)
            self.uf.union(mobile, account_id)

        # Also link VPA directly to the account that owns it
        self.uf.union(vpa, account_id)

    # ─── Rule 2: Fuzzy name matching ─────────────────────────────────────────
    def register_name(self, name: str, raw_id: str, ifsc: Optional[str] = None) -> None:
        """
        'RAJESH KUMAR' and 'RAJESH K' and 'R KUMAR' all refer to the same person
        when they transact with the same counterparty account.
        Uses Jaro-Winkler distance — better than Levenshtein for Indian names
        because it gives extra weight to prefix matches (common in Indian names).
        """
        name_key = self._normalise_name(name)
        for existing_name, (existing_id, existing_ifsc) in self._name_to_ids.items():
            sim = jellyfish.jaro_winkler_similarity(name_key, existing_name)
            threshold = (
                self.NAME_SIM_THRESHOLD_WITH_IFSC
                if ifsc and existing_ifsc and ifsc[:4] == existing_ifsc[:4]
                else self.NAME_SIM_THRESHOLD
            )
            if sim >= threshold:
                self.uf.union(raw_id, existing_id)
        self._name_to_ids[name_key] = (raw_id, ifsc)

    # ─── Rule 3: UTR cross-reference ─────────────────────────────────────────
    def register_utr(self, utr: str, account_id: str) -> None:
        """
        A UTR appearing in two different statements' narrations means:
        - The debit side of the transaction (sender) 
        - The credit side of the transaction (receiver)
        This is the strongest possible link — a government-issued immutable ref.
        Union both accounts under the UTR.
        """
        self.uf.union(utr, account_id)

    # ─── Rule 4: Co-activity temporal linking ────────────────────────────────
    def register_co_activity(
        self,
        id_a: str,
        id_b: str,
        shared_counterparty: str,
        time_gap_seconds: int
    ) -> None:
        """
        Two accounts sending money to the SAME counterparty within a very short
        window (< 120 seconds) suggests coordinated control (a money controller
        operating multiple mule accounts simultaneously).
        
        NOTE: This does NOT merge identities — it creates a 'co_controller' edge
        in the graph. We separate identity merging from behavioral co-activity.
        """
        if time_gap_seconds <= 120:
            # Don't union — flag as co-controlled instead
            # Stored as a separate edge type in the graph builder
            self.uf.union(f"ctrl_{id_a}", f"ctrl_{id_b}")

    # ─── Utility ─────────────────────────────────────────────────────────────
    def _normalise_name(self, name: str) -> str:
        """Strip noise, uppercase, remove honorifics."""
        name = name.upper().strip()

        # INDUSTRIAL FIX: Strip currency/numeric leakages (e.g., "122.29 AKHIL") 
        # that often stick to names during PDF coordinate-shifting.
        # This version handles more spacing and comma variations.
        name = re.sub(r'[\d,]+\.\d{2}', '', name) # Strip 123.45
        name = re.sub(r'\b\d{3,}\b', '', name)    # Strip any 3+ digit numbers (common in balances)

        # Remove common Indian honorifics that confuse fuzzy matching
        for prefix in ["MR ", "MRS ", "MS ", "DR ", "SHRI ", "SMT ", "KU ", "KUMARI "]:
            if name.startswith(prefix):
                name = name[len(prefix):]
        # Remove noise characters
        name = re.sub(r"[^A-Z\s]", "", name)
        name = re.sub(r"\s+", " ", name).strip()
        return name

    def resolve(self, raw_id: str) -> str:
        """Return the canonical entity_id for any raw identifier."""
        return self.uf.get_entity_id(raw_id)

    def get_identity_set(self, raw_id: str) -> set[str]:
        """Return all known raw identifiers for an entity."""
        return self.uf.get_all_members(raw_id)

    def get_identity_confidence(self, entity_id: str) -> float:
        """
        How confident are we this is truly one person?
        UTR links = 1.0, VPA+mobile links = 0.95, name-only links = 0.70–0.85
        """
        members = self.get_identity_set(entity_id)
        has_utr = any(len(m) in (16, 22) and m.isalnum() for m in members)
        has_mobile_vpa = any("@" in m and re.match(r'^[0-9]{10}@', m) for m in members)
        if has_utr:
            return 1.0
        if has_mobile_vpa:
            return 0.95
        return 0.75  # name-only match
