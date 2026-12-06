"""Policies of the 2 x 2 design (who does relocations x what is done first).

    현행        P1   rule (dispatching), no sharing
    분담        P1S  rule, sharing
    계획        P2L  rolling MILP plan, no sharing
    계획 + 분담 P2   rolling MILP plan, sharing (proposal)

Gate pre-information policies of the earlier design (P3, P4, P4L) were removed on 2026-12-06; see CHANGELOG.md.
"""
from .realtime import P1, P1S
from .rolling import P2, P2L, Rolling

POLICIES = {"P1": P1, "P1S": P1S, "P2L": P2L, "P2": P2}
NAMES = {"P1": "현행", "P1S": "분담", "P2L": "계획", "P2": "계획 + 분담"}
