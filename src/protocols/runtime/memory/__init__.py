"""
InnerLight — Memory Layer

Provides the append-only memory_event store.
Memory events record meaningful, verified state shifts in the system.

Usage:
    from src.protocols.runtime.memory import memory_store
    memory_store.append({
        "what": "...",
        "when": "...",
        "why": "...",
        "who": [...],
        "where": "...",
        "how": "..."
    })
"""
