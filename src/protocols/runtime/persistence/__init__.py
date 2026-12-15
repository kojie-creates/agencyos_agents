"""Persistence abstraction package (WQ-UNI-3139).

Public surface:

- :class:`Backend` — storage substrate Protocol.
- :class:`Filter`, :class:`Order` — query value types.
- :func:`get_backend` — driver factory.

Driver bodies are implemented in WQ-UNI-3140; caller migrations in 3141/3142.
"""
from __future__ import annotations

from .backend import Backend, Filter, FilterOp, Order
from .factory import get_backend

__all__ = ["Backend", "Filter", "FilterOp", "Order", "get_backend"]
