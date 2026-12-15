"""Tests for EU AI Act article registry — WQ-UNI-506."""
from __future__ import annotations

import re

from src.protocols.runtime.reporting.evf_matrix._eu_ai_act_articles import EU_AI_ACT_ARTICLES
from src.protocols.runtime.reporting.evf_matrix._matrix import _DOMAIN_ARTICLE_MAP

_KEY_RE = re.compile(r"^Art\. \d+$")
# In-scope-uncovered list per architect design §4.2
_IN_SCOPE_UNCOVERED = {
    "Art. 6",
    "Art. 7",
    "Art. 8",
    "Art. 26",
    "Art. 27",
    "Art. 50",
    "Art. 72",
}


class TestEuAiActArticleRegistry:
    """Static registry shape contract."""

    def test_registry_is_non_empty_dict(self):
        assert isinstance(EU_AI_ACT_ARTICLES, dict)
        assert len(EU_AI_ACT_ARTICLES) > 0

    def test_all_domain_article_map_values_are_keys(self):
        """Forward-coverage: every article _DOMAIN_ARTICLE_MAP refers to is registered."""
        missing = set(_DOMAIN_ARTICLE_MAP.values()) - set(EU_AI_ACT_ARTICLES.keys())
        assert missing == set(), f"Registry missing mapped articles: {missing}"

    def test_in_scope_uncovered_articles_present(self):
        """Pre-declared NOT_MAPPED articles must appear in registry."""
        missing = _IN_SCOPE_UNCOVERED - set(EU_AI_ACT_ARTICLES.keys())
        assert missing == set(), f"Missing in-scope-uncovered: {missing}"

    def test_keys_match_article_pattern(self):
        for key in EU_AI_ACT_ARTICLES:
            assert _KEY_RE.match(key), f"Key {key!r} fails regex"

    def test_values_are_2_tuples_of_non_empty_strings(self):
        for key, value in EU_AI_ACT_ARTICLES.items():
            assert isinstance(value, tuple), f"{key} value not tuple"
            assert len(value) == 2, f"{key} value not 2-tuple"
            title, obligation = value
            assert isinstance(title, str) and title, f"{key} empty title"
            assert isinstance(obligation, str) and obligation, f"{key} empty obligation"
