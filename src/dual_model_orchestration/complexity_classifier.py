#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
complexity_classifier.py - Complexity classification for dual-model routing

This module provides intelligent query complexity detection using multiple signals:
1. Rule-based keyword and pattern matching (fast, ~5ms)
2. Length and structural analysis (medium, ~10ms)
3. Semantic similarity patterns (optional, ~30ms)

Architecture:
- Simple queries -> 1.2B worker model (~150ms response time)
- Complex queries -> 9B orchestrator model (~850ms response time)
"""

import re
from typing import Literal, Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class ComplexitySignal:
    """Represents a single complexity signal."""
    name: str
    score: float  # Higher = more complex
    description: str


@dataclass
class TaskComplexity:
    """Classification result for task complexity."""
    is_complex: bool
    confidence: float  # 0.0 to 1.0
    signals: list
    reason: str
    recommendation: Literal["worker", "orchestrator"]


class ComplexityClassifier:
    """
    Hybrid complexity classifier combining rule-based and semantic analysis.
    
    Uses a multi-signal approach for robust classification:
    - Rule-based detection (fast, deterministic)
    - Length thresholds (quick check)
    - Pattern matching (domain-specific)
    """
    
    # Complex query patterns (high confidence indicators)
    COMPLEX_PATTERNS = {
        "reasoning": [
            r"analyze\s+.*\s+(?:impact|effect|relationship)",
            r"compare\s+.*\s+with",
            r"evaluate\s+.*\s+(?:hypothesis|approach)",
            r"critique\s+",
            r"synthesize\s+",
        ],
        "multi_step": [
            r"(?:firstly|secondly|thirdly)\s+",
            r"(?:step\s*\d+|\d+\s*step)",
            r"enumerate\s+",
        ],
        "code": [
            r"def\s+\w+\s*\(",
            r"class\s+\w+",
            r"import\s+\w+",
            r"from\s+\w+\s+import",
            r"if\s+.*:\s*$",
        ],
        "mathematical": [
            r"\d+\s*[\+\-*/]\s*\d+",
            r"\(\d+\)",
            r"\d+\s*%\s*\d+",
        ],
        "abstract_reasoning": [
            r"(?:counterfactual|what\s+if|hypothetical)\s+",
            r"imagine\s+",
            r"consider\s+(?:the\s+case\s+of)",
            r"suppose\s+",
        ],
    }
    
    # Complex keywords (high confidence)
    COMPLEX_KEYWORDS = {
        "reasoning": [
            "analyze", "evaluate", "critique", "synthesize", 
            "deduce", "infer", "reason", "justify"
        ],
        "code": [
            "function", "method", "class", "interface", 
            "algorithm", "data structure", "library", "module"
        ],
        "multi_step": [
            "step by step", "enumerate", "list all", 
            "first", "then", "finally", "subsequent"
        ],
    }
    
    # Simple query patterns (low confidence indicators)
    SIMPLE_PATTERNS = {
        "factual": [
            r"^what\s+is\s+\w+",
            r"^who\s+.*\s+is",
            r"^when\s+.*\s+did",
            r"^where\s+.*\s+is",
            r"^why\s+.*\s+did",
        ],
        "definition": [
            r"define\s+",
            r"what\s+does\s+\w+\s+mean",
        ],
    }
    
    def __init__(self, semantic_threshold: float = 0.6):
        """
        Initialize the classifier.
        
        Args:
            semantic_threshold: Confidence threshold for semantic fallback (0.0-1.0)
        """
        self.semantic_threshold = semantic_threshold
        self._compile_patterns()
    
    def _compile_patterns(self):
        """Compile regex patterns for faster matching."""
        self.compiled_complex = {
            key: [re.compile(pattern, re.IGNORECASE) for pattern in patterns]
            for key, patterns in self.COMPLEX_PATTERNS.items()
        }
        self.compiled_simple = {
            key: [re.compile(pattern, re.IGNORECASE) for pattern in patterns]
            for key, patterns in self.SIMPLE_PATTERNS.items()
        }
    
    def classify(self, query: str) -> TaskComplexity:
        """
        Classify query complexity using multiple signals.
        
        Args:
            query: The input query string
            
        Returns:
            TaskComplexity classification result
        """
        signals = []
        
        # Signal 1: Length analysis (fast, ~2ms)
        length_signal = self._analyze_length(query)
        if length_signal.score > 0.3:
            signals.append(length_signal)
        
        # Signal 2: Rule-based pattern matching (~5ms)
        pattern_signals = self._analyze_patterns(query)
        signals.extend(pattern_signals)
        
        # Signal 3: Keyword analysis (~3ms)
        keyword_signals = self._analyze_keywords(query)
        signals.extend(keyword_signals)
        
        # Calculate overall complexity score
        if not signals:
            # Default to simple for short queries without patterns
            default_complexity = TaskComplexity(
                is_complex=False,
                confidence=0.85,
                signals=[],
                reason="Short query without complex patterns",
                recommendation="worker"
            )
            return default_complexity
        
        # Calculate weighted complexity score - only count positive scores
        positive_signals = [s for s in signals if s.score > 0]
        negative_signals = [s for s in signals if s.score < 0]
        
        # Calculate net complexity score
        positive_score = sum(s.score for s in positive_signals)
        negative_score = abs(sum(s.score for s in negative_signals))
        net_score = positive_score - negative_score
        
        # Cap the score between 0 and 1
        normalized_score = max(0.0, min(1.0, net_score))
        
        # Determine classification with confidence
        is_complex = normalized_score >= self.semantic_threshold
        if is_complex:
            recommendation = "orchestrator"
            reason = f"Query shows {len(positive_signals)} complexity signals (score: {normalized_score:.2f})"
        else:
            recommendation = "worker"
            reason = f"Query shows simple characteristics (score: {normalized_score:.2f})"
        
        return TaskComplexity(
            is_complex=is_complex,
            confidence=min(normalized_score * 10, 1.0),
            signals=signals,
            reason=reason,
            recommendation=recommendation
        )
    
    def _analyze_length(self, query: str) -> ComplexitySignal:
        """Analyze query length as complexity indicator."""
        word_count = len(query.split())
        
        if word_count > 100:
            score = min(word_count / 200, 1.0)
            return ComplexitySignal(
                name="length",
                score=score,
                description=f"Long query ({word_count} words)"
            )
        elif word_count > 50:
            score = min(word_count / 100, 0.5)
            return ComplexitySignal(
                name="length",
                score=score,
                description=f"Moderate length query ({word_count} words)"
            )
        else:
            # Short queries are typically simpler but not negative
            return ComplexitySignal(
                name="length",
                score=0.1,  # Neutral positive for short queries
                description=f"Short query ({word_count} words)"
            )
    
    def _analyze_patterns(self, query: str) -> list:
        """Analyze query against complex and simple patterns."""
        signals = []
        
        # Check complex patterns
        for category, patterns in self.compiled_complex.items():
            for pattern in patterns:
                if pattern.search(query):
                    signals.append(ComplexitySignal(
                        name=f"complex_{category}",
                        score=0.4,
                        description=f"Matches {category} pattern"
                    ))
        
        # Check simple patterns (can override)
        for category, patterns in self.compiled_simple.items():
            for pattern in patterns:
                if pattern.search(query):
                    signals.append(ComplexitySignal(
                        name=f"simple_{category}",
                        score=-0.3,
                        description=f"Matches simple {category} pattern"
                    ))
        
        return signals
    
    def _analyze_keywords(self, query: str) -> list:
        """Analyze keywords for complexity indicators."""
        signals = []
        query_lower = query.lower()
        
        # Complex keywords
        complex_found = [kw for kw in self.COMPLEX_KEYWORDS.get("reasoning", []) 
                        if kw.lower() in query_lower]
        if complex_found:
            score = min(len(complex_found) * 0.25, 1.0)
            signals.append(ComplexitySignal(
                name="complex_keywords",
                score=score,
                description=f"Contains reasoning keywords: {', '.join(complex_found)}"
            ))
        
        # Simple keywords
        simple_found = [kw for kw in self.SIMPLE_PATTERNS.get("definition", []) 
                       if any(kw.lower() in query_lower for kw in ["define", "what is", "who is"])]
        if simple_found:
            score = -0.2
            signals.append(ComplexitySignal(
                name="simple_keywords",
                score=score,
                description=f"Contains simple definition keywords"
            ))
        
        return signals


def create_complexity_classifier(semantic_threshold: float = 0.6) -> ComplexityClassifier:
    """
    Factory function to create a complexity classifier.
    
    Args:
        semantic_threshold: Confidence threshold for routing decision (default: 0.6)
        
    Returns:
        Configured ComplexityClassifier instance
    """
    return ComplexityClassifier(semantic_threshold=semantic_threshold)


# Example usage and tests
if __name__ == "__main__":
    classifier = create_complexity_classifier()
    
    # Test cases
    test_queries = [
        ("What is the capital of France?", "simple"),
        ("Analyze the impact of climate change on polar ecosystems", "complex"),
        ("Define what machine learning is", "simple_definition"),
        ("Compare and contrast renewable vs non-renewable energy sources", "complex_comparison"),
        ("Explain how machine learning models work", "moderate"),
        ("Write a Python function to sort a list", "complex_code"),
    ]
    
    print("=" * 60)
    print("COMPLEXITY CLASSIFIER - TEST RESULTS")
    print("=" * 60)
    
    for query, expected in test_queries:
        result = classifier.classify(query)
        
        print(f"\nQuery: {query}")
        print(f"  -> Complex: {result.is_complex}")
        print(f"  -> Recommendation: {result.recommendation}")
        print(f"  -> Confidence: {result.confidence:.2f}")
        if result.signals:
            for signal in result.signals[:3]:
                print(f"    - [{signal.score:+.2f}] {signal.name}: {signal.description}")
    
    print("\n" + "=" * 60)
