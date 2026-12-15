# src/utils.py
from typing import Any
import uuid


def clean_value(value: Any) -> str:
    """
    Flattens untrusted values for safe inline Markdown.
    Strips newlines, backticks, and HTML entities (<, >).
    This function replaces the common _clean() helper used across multiple services.
    """
    text = str(value).replace("\r", " ").replace("\n", " ").replace("`", "'")
    return text.replace("<", "&lt;").replace(">", "&gt;")


def generate_unique_id_prefix() -> str:
    """Generates a short, unique identifier prefix for file naming."""
    return uuid.uuid4().hex[:10]
