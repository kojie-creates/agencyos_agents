"""
Decision Continuity Graph — WQ-264.

Links policy → rule → trace → decision → report into a single queryable chain.

Public surface:
    schema.py   — node/edge type definitions and DecisionChain envelope
    builder.py  — DecisionGraphBuilder (stub; full implementation in Engineering pass)
    query.py    — DecisionGraphQuery (stub; full implementation in Engineering pass)

Usage (after Engineering pass):
    from src.protocols.runtime.decision_graph.builder import DecisionGraphBuilder
    from src.protocols.runtime.decision_graph.query import DecisionGraphQuery
"""
