"""Authority conflict resolution."""
from __future__ import annotations

class AuthorityConflictResolver:
    def resolve(self, grants):
        priority = ["deny", "warn", "allow"]
        return min(grants, key=lambda g: priority.index(g) if g in priority else len(priority))
