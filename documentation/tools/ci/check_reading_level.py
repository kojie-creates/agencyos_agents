#!/usr/bin/env python3
"""
WQ-UNI-3020-A: Flesch-Kincaid reading-level CI check for narrative output.

Computes Flesch-Kincaid Grade Level and Reading Ease for narrative text
and reports violations against configurable thresholds.

Usage:
    python3 tools/ci/check_reading_level.py [--text "Some text"]
    python3 tools/ci/check_reading_level.py --file path/to/narrative.txt
    python3 tools/ci/check_reading_level.py --grade-level 9 --reading-ease 60

Exit codes:
    0 — all thresholds met
    1 — grade level exceeds threshold
    2 — reading ease below threshold
    3 — both violations
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


# Default thresholds (executive narratives)
DEFAULT_MAX_GRADE_LEVEL = 9.0
DEFAULT_MIN_READING_EASE = 60.0


def count_syllables(word: str) -> int:
    """Approximate syllable count for an English word.

    Uses a simple heuristic based on vowel groups. This is an approximation
    sufficient for CI gating, not a linguistic-grade analyzer.
    """
    word = word.lower().strip(".,!?;:\"'()[]{}")
    if not word:
        return 0

    # Common suffix adjustments
    if word.endswith("es") or word.endswith("ed"):
        if len(word) > 4:
            word = word[:-2]

    vowels = "aeiouy"
    count = 0
    prev_vowel = False
    for ch in word:
        is_vowel = ch in vowels
        if is_vowel and not prev_vowel:
            count += 1
        prev_vowel = is_vowel

    # Minimum 1 syllable per word
    if count == 0:
        count = 1

    return count


def count_words(text: str) -> int:
    """Count words in text."""
    words = re.findall(r"[a-zA-Z]+(?:['’][a-zA-Z]+)?", text)
    return len(words)


def count_sentences(text: str) -> int:
    """Count sentences in text."""
    sentences = re.split(r'[.!?]+', text)
    # Filter empty strings
    sentences = [s.strip() for s in sentences if s.strip()]
    return len(sentences)


def count_complex_words(text: str) -> int:
    """Count words with 3+ syllables (complex words)."""
    words = re.findall(r"[a-zA-Z]+(?:['’][a-zA-Z]+)?", text)
    return sum(1 for w in words if count_syllables(w) >= 3)


def compute_flesch_kincaid_grade_level(text: str) -> float:
    """Compute Flesch-Kincaid Grade Level.

    Formula: 0.39 * (words / sentences) + 11.8 * (syllables / words) - 15.59

    Returns 0.0 for empty or single-word text.
    """
    n_words = count_words(text)
    n_sentences = count_sentences(text)

    if n_words == 0 or n_sentences == 0:
        return 0.0

    total_syllables = sum(count_syllables(w) for w in re.findall(r"[a-zA-Z]+(?:['’][a-zA-Z]+)?", text))

    grade = 0.39 * (n_words / n_sentences) + 11.8 * (total_syllables / n_words) - 15.59
    return max(0.0, round(grade, 1))


def compute_flesch_kincaid_reading_ease(text: str) -> float:
    """Compute Flesch Reading Ease.

    Formula: 206.835 - 1.015 * (words / sentences) - 84.6 * (syllables / words)

    Returns 100.0 for empty text (highest ease).
    """
    n_words = count_words(text)
    n_sentences = count_sentences(text)

    if n_words == 0 or n_sentences == 0:
        return 100.0

    total_syllables = sum(count_syllables(w) for w in re.findall(r"[a-zA-Z]+(?:['’][a-zA-Z]+)?", text))

    ease = 206.835 - 1.015 * (n_words / n_sentences) - 84.6 * (total_syllables / n_words)
    return max(0.0, min(100.0, round(ease, 1)))


def check_reading_level(
    text: str,
    max_grade_level: float = DEFAULT_MAX_GRADE_LEVEL,
    min_reading_ease: float = DEFAULT_MIN_READING_EASE,
) -> tuple[float, float, int]:
    """Check text against reading-level thresholds.

    Parameters
    ----------
    text:
        The text to analyze.
    max_grade_level:
        Maximum permitted Flesch-Kincaid Grade Level (default 9.0).
    min_reading_ease:
        Minimum permitted Flesch Reading Ease (default 60.0).

    Returns
    -------
    Tuple of (grade_level, reading_ease, exit_code).
    Exit code: 0=pass, 1=grade violation, 2=ease violation, 3=both.
    """
    grade = compute_flesch_kincaid_grade_level(text)
    ease = compute_flesch_kincaid_reading_ease(text)

    exit_code = 0
    if grade > max_grade_level:
        exit_code |= 1
    if ease < min_reading_ease:
        exit_code |= 2

    return grade, ease, exit_code


def _read_text_from_file(path: str | Path) -> str:
    """Read text from a file, supporting JSON and plain text."""
    path = Path(path)
    raw = path.read_text(encoding="utf-8")

    # Try JSON parsing (supports fixture files with "body" key)
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            # Look for common text-containing keys
            for key in ("body", "text", "content", "narrative"):
                if key in data and isinstance(data[key], str):
                    return data[key]
            # Concatenate all string values
            parts = [str(v) for v in data.values() if isinstance(v, str) and len(v) > 20]
            if parts:
                return " ".join(parts)
        if isinstance(data, list):
            texts = []
            for item in data:
                if isinstance(item, dict):
                    for key in ("body", "text", "content"):
                        if key in item and isinstance(item[key], str):
                            texts.append(item[key])
            if texts:
                return " ".join(texts)
    except (json.JSONDecodeError, ValueError):
        pass

    return raw


def _main() -> None:
    parser = argparse.ArgumentParser(
        description="Flesch-Kincaid reading-level CI check for narrative output.",
    )
    parser.add_argument(
        "--text", type=str, default=None,
        help="Inline text to check.",
    )
    parser.add_argument(
        "--file", type=str, default=None,
        help="Path to a text or JSON file containing narrative text.",
    )
    parser.add_argument(
        "--grade-level", type=float, default=DEFAULT_MAX_GRADE_LEVEL,
        help=f"Maximum permitted grade level (default: {DEFAULT_MAX_GRADE_LEVEL}).",
    )
    parser.add_argument(
        "--reading-ease", type=float, default=DEFAULT_MIN_READING_EASE,
        help=f"Minimum permitted reading ease (default: {DEFAULT_MIN_READING_EASE}).",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="Output results as JSON.",
    )

    args = parser.parse_args()

    if args.text and args.file:
        print("ERROR: Provide either --text or --file, not both.", file=sys.stderr)
        sys.exit(1)

    if not args.text and not args.file:
        # Read from stdin
        text = sys.stdin.read().strip()
        if not text:
            print("ERROR: No input text provided. Use --text, --file, or pipe input.", file=sys.stderr)
            sys.exit(1)
    elif args.file:
        text = _read_text_from_file(args.file)
    else:
        text = args.text

    grade, ease, exit_code = check_reading_level(
        text,
        max_grade_level=args.grade_level,
        min_reading_ease=args.reading_ease,
    )

    n_words = count_words(text)
    n_sentences = count_sentences(text)
    n_syllables_total = sum(count_syllables(w) for w in re.findall(r"[a-zA-Z]+(?:['’][a-zA-Z]+)?", text))

    result = {
        "grade_level": grade,
        "reading_ease": ease,
        "words": n_words,
        "sentences": n_sentences,
        "syllables": n_syllables_total,
        "max_grade_level": args.grade_level,
        "min_reading_ease": args.reading_ease,
        "grade_level_pass": grade <= args.grade_level,
        "reading_ease_pass": ease >= args.reading_ease,
        "exit_code": exit_code,
    }

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Flesch-Kincaid Grade Level: {grade} (target <= {args.grade_level}) {'PASS' if grade <= args.grade_level else 'FAIL'}")
        print(f"Flesch Reading Ease:        {ease} (target >= {args.reading_ease}) {'PASS' if ease >= args.reading_ease else 'FAIL'}")
        print(f"Words: {n_words} | Sentences: {n_sentences} | Syllables: {n_syllables_total}")
        if exit_code == 0:
            print("RESULT: PASS")
        else:
            failures = []
            if exit_code & 1:
                failures.append(f"grade level ({grade} > {args.grade_level})")
            if exit_code & 2:
                failures.append(f"reading ease ({ease} < {args.reading_ease})")
            print(f"RESULT: FAIL — {'; '.join(failures)}")

    sys.exit(exit_code)


if __name__ == "__main__":
    _main()
