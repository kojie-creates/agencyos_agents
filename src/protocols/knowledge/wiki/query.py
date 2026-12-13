#!/usr/bin/env python3
"""
wiki query tool — search wiki pages by keyword and surface relevant content.

Usage:
  python3 query.py "your question here"
  python3 query.py "your question here" --top 5
  python3 query.py "your question here" --raw       # also search raw/ files
  python3 query.py --list                            # list all wiki pages

Output is printed to stdout. The LLM reads this output and synthesizes an answer with citations.
"""

import sys
import re
import argparse
from pathlib import Path
from collections import defaultdict

WIKI_ROOT = Path(__file__).parent
WIKI_DIR = WIKI_ROOT / "wiki"
RAW_DIR = WIKI_ROOT / "raw"

FOLDERS = ["concepts", "entities", "decisions", "handoffs", "queries"]


def load_pages(include_raw=False):
    pages = {}

    # index and log
    for name in ["index.md", "log.md"]:
        p = WIKI_DIR / name
        if p.exists():
            pages[f"wiki/{name}"] = p.read_text()

    for folder in FOLDERS:
        for p in sorted((WIKI_DIR / folder).glob("*.md")):
            if not p.name.startswith("_"):
                pages[f"wiki/{folder}/{p.name}"] = p.read_text()

    if include_raw:
        for p in sorted(RAW_DIR.glob("*.md")):
            if not p.name.startswith("."):
                pages[f"raw/{p.name}"] = p.read_text()

    return pages


def score_page(query_terms, text, path):
    text_lower = text.lower()
    score = 0
    matched_terms = []

    for term in query_terms:
        count = text_lower.count(term.lower())
        if count > 0:
            score += count
            matched_terms.append(term)

    # boost pages whose path contains a query term
    for term in query_terms:
        if term.lower() in path.lower():
            score += 5

    # boost title matches (first 3 lines)
    first_lines = "\n".join(text.splitlines()[:3]).lower()
    for term in query_terms:
        if term.lower() in first_lines:
            score += 3

    return score, matched_terms


def extract_snippet(text, query_terms, max_chars=400):
    """Find the most relevant passage containing query terms."""
    text_lower = text.lower()
    best_pos = 0
    best_count = 0

    for term in query_terms:
        pos = text_lower.find(term.lower())
        if pos >= 0:
            window = text_lower[max(0, pos-50):pos+200]
            count = sum(window.count(t.lower()) for t in query_terms)
            if count > best_count:
                best_count = count
                best_pos = pos

    start = max(0, best_pos - 100)
    end = min(len(text), best_pos + max_chars)
    snippet = text[start:end].strip()

    # strip frontmatter if it's at the start
    snippet = re.sub(r'^---.*?---\n', '', snippet, flags=re.DOTALL)
    snippet = snippet.strip()

    if start > 0:
        snippet = "..." + snippet
    if end < len(text):
        snippet = snippet + "..."

    return snippet


def list_pages():
    pages = load_pages()
    print(f"\n{'PATH':<55} {'LINES':>6}")
    print("-" * 65)
    for path, text in sorted(pages.items()):
        lines = len(text.splitlines())
        print(f"{path:<55} {lines:>6}")
    print(f"\nTotal: {len(pages)} pages")


def query(question, top_n=8, include_raw=False):
    # tokenize question into meaningful terms
    stopwords = {"a","an","the","is","are","was","were","what","how","why","when","where",
                 "which","who","does","do","did","in","on","at","to","for","of","and","or",
                 "with","that","this","it","its","be","been","being","have","has","had",
                 "can","could","should","would","will","may","might","about","from","by"}
    raw_terms = re.findall(r'\b\w+\b', question.lower())
    query_terms = [t for t in raw_terms if t not in stopwords and len(t) > 2]

    if not query_terms:
        query_terms = raw_terms

    pages = load_pages(include_raw)
    scored = []

    for path, text in pages.items():
        score, matched = score_page(query_terms, text, path)
        if score > 0:
            scored.append((score, matched, path, text))

    scored.sort(key=lambda x: x[0], reverse=True)
    top = scored[:top_n]

    print(f"\n{'='*70}")
    print(f"QUERY: {question}")
    print(f"Terms: {', '.join(query_terms)}")
    print(f"Results: {len(scored)} pages matched | showing top {min(top_n, len(scored))}")
    print(f"{'='*70}\n")

    if not top:
        print("No matching pages found.")
        return

    for i, (score, matched, path, text) in enumerate(top, 1):
        print(f"[{i}] {path}  (score: {score}, matched: {', '.join(matched)})")
        snippet = extract_snippet(text, query_terms)
        # indent snippet
        for line in snippet.splitlines():
            print(f"     {line}")
        print()

    print("-" * 70)
    print("SOURCES (for citations):")
    for i, (score, matched, path, text) in enumerate(top, 1):
        # extract frontmatter authority if present
        auth_match = re.search(r'^authority:\s*(.+)$', text, re.MULTILINE)
        authority = auth_match.group(1).strip() if auth_match else "unknown"
        print(f"  [{i}] {path}  [authority: {authority}]")
    print()


def main():
    parser = argparse.ArgumentParser(description="Query the InnerLight wiki")
    parser.add_argument("question", nargs="?", help="Question to ask")
    parser.add_argument("--top", type=int, default=8, help="Number of results to return (default: 8)")
    parser.add_argument("--raw", action="store_true", help="Also search raw/ source files")
    parser.add_argument("--list", action="store_true", help="List all wiki pages")
    args = parser.parse_args()

    if args.list:
        list_pages()
    elif args.question:
        query(args.question, top_n=args.top, include_raw=args.raw)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
