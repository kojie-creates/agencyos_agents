#!/usr/bin/env python3
"""Generate a single-file HTML wiki viewer."""

import re, markdown
from pathlib import Path

WIKI_ROOT = Path(__file__).parent

CSS = """
:root {
  --bg: #0f1117; --surface: #1a1d27; --border: #2a2d3a;
  --accent: #6c8ebf; --text: #e0e4ef; --muted: #7a7f99;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
       background: var(--bg); color: var(--text); display: flex; min-height: 100vh; }
nav { width: 260px; min-width: 260px; background: var(--surface);
      border-right: 1px solid var(--border); padding: 20px 0;
      overflow-y: auto; position: fixed; top: 0; bottom: 0; left: 0; }
nav .logo { font-size: 15px; font-weight: 700; color: var(--text);
            padding: 16px 20px 12px; border-bottom: 1px solid var(--border);
            margin-bottom: 8px; display: block; cursor: pointer; }
.search-wrap { padding: 10px 14px 4px; }
.search-wrap input {
  width: 100%; background: var(--bg); border: 1px solid var(--border);
  border-radius: 6px; padding: 7px 10px; color: var(--text); font-size: 13px;
  outline: none; }
.search-wrap input:focus { border-color: var(--accent); }
nav h2 { font-size: 11px; font-weight: 600; letter-spacing: 0.1em;
         text-transform: uppercase; color: var(--muted); padding: 12px 20px 6px; margin-top: 8px; }
nav a, nav span[data-page] { display: block; padding: 5px 20px; color: var(--text); text-decoration: none;
        font-size: 13px; line-height: 1.4; border-left: 2px solid transparent; cursor: pointer; }
nav a:hover, nav span[data-page]:hover, nav a.active, nav span[data-page].active { background: var(--border); border-left-color: var(--accent); }
.wikilink { color: var(--accent); cursor: pointer; text-decoration: underline; }
.rawlink { color: var(--muted); font-family: monospace; font-size: 12px; cursor: default; }
main { margin-left: 260px; flex: 1; padding: 40px 48px; max-width: 860px; }
section { display: none; }
section.active { display: block; }
#search-results { display: none; }
#search-results.active { display: block; }
.search-result { background: var(--surface); border: 1px solid var(--border);
  border-radius: 8px; padding: 16px 20px; margin-bottom: 12px; cursor: pointer; }
.search-result:hover { border-color: var(--accent); }
.search-result-title { font-size: 15px; font-weight: 600; color: var(--accent); margin-bottom: 4px; }
.search-result-path { font-size: 11px; color: var(--muted); margin-bottom: 8px; font-family: monospace; }
.search-result-snippet { font-size: 13px; color: var(--text); line-height: 1.6; }
.search-result-snippet mark { background: #3a3a1a; color: #e0e0a0; border-radius: 2px; padding: 0 2px; }
.search-empty { color: var(--muted); font-size: 14px; padding: 24px 0; }
.authority-badge { display: inline-block; font-size: 11px; font-weight: 600;
  letter-spacing: 0.05em; text-transform: uppercase; padding: 2px 8px;
  border-radius: 4px; margin-bottom: 16px; }
.authority-derived { background: #2a2a4a; color: #a0b0e0; }
.authority-context-mirror { background: #2a4a2a; color: #a0e0a0; }
.authority-operational { background: #4a2a2a; color: #e0a0a0; }
h1 { font-size: 26px; font-weight: 700; margin-bottom: 24px; line-height: 1.3; }
h2 { font-size: 18px; font-weight: 600; margin: 32px 0 12px;
     border-bottom: 1px solid var(--border); padding-bottom: 6px; }
h3 { font-size: 15px; font-weight: 600; margin: 24px 0 8px; }
p { margin-bottom: 14px; line-height: 1.7; font-size: 14px; }
a { color: var(--accent); text-decoration: none; cursor: pointer; }
a:hover { text-decoration: underline; }
ul, ol { margin: 0 0 14px 20px; }
li { margin-bottom: 4px; font-size: 14px; line-height: 1.6; }
code { background: var(--surface); border: 1px solid var(--border);
       border-radius: 3px; padding: 1px 5px; font-size: 12px;
       font-family: 'SF Mono', 'Fira Code', monospace; }
pre { background: var(--surface); border: 1px solid var(--border);
      border-radius: 6px; padding: 16px; overflow-x: auto; margin-bottom: 16px; }
pre code { background: none; border: none; padding: 0; font-size: 12px; }
table { border-collapse: collapse; width: 100%; margin-bottom: 16px; font-size: 13px; }
th { background: var(--surface); padding: 8px 12px; text-align: left;
     border: 1px solid var(--border); font-weight: 600; }
td { padding: 7px 12px; border: 1px solid var(--border); }
blockquote { border-left: 3px solid var(--accent); padding-left: 16px;
             margin: 0 0 14px; color: var(--muted); }
hr { border: none; border-top: 1px solid var(--border); margin: 24px 0; }
.frontmatter { background: var(--surface); border: 1px solid var(--border);
               border-radius: 6px; padding: 12px 16px; margin-bottom: 24px;
               font-size: 12px; color: var(--muted); font-family: monospace;
               white-space: pre-wrap; }
"""


def page_id(folder, stem):
    return f"{folder}-{stem}"


def render_md(path, all_ids):
    text = path.read_text()
    authority = ""
    frontmatter_html = ""
    fm_match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if fm_match:
        fm_text = fm_match.group(1)
        frontmatter_html = f'<div class="frontmatter">{fm_text}</div>'
        auth_match = re.search(r"^authority:\s*(.+)$", fm_text, re.MULTILINE)
        if auth_match:
            authority = auth_match.group(1).strip()
        text = text[fm_match.end() :]

    # Rewrite internal wiki links to data-page anchors
    def rewrite_link(m):
        href = m.group(1)
        # strip leading ../  or ./
        clean = re.sub(r"^(\.\.\/)+", "", href)
        clean = re.sub(r"^\.\/", "", clean)

        parts = clean.split("/")

        if len(parts) == 2 and parts[1].endswith(".md"):
            # folder/page.md or ../folder/page.md
            folder_part = parts[0]
            stem = parts[1][:-3]
            pid = page_id(folder_part, stem)
            if pid in all_ids:
                return f"](WIKILINK:{pid})"

        if len(parts) == 1 and parts[0].endswith(".md"):
            # bare page.md — same folder as current file
            stem = parts[0][:-3]
            # try current folder first, then all folders
            for f in ["concepts", "entities", "decisions", "handoffs", "queries"]:
                pid = page_id(f, stem)
                if pid in all_ids:
                    return f"](WIKILINK:{pid})"

        return m.group(0)

    text = re.sub(r"\]\(([^)]+\.md)\)", rewrite_link, text)
    text = re.sub(
        r"\[([^\]]+)\]\((?:\.\./raw/|\.\.\/raw\/|raw\/)([^)]+)\)",
        r'<span class="rawlink" title="raw/\2">\1</span>',
        text,
    )

    body = markdown.markdown(text, extensions=["tables", "fenced_code"])
    # Replace sentinel hrefs with data-page spans (no href — avoids iframe navigation)
    body = re.sub(
        r'<a href="WIKILINK:([^"]+)">([^<]+)</a>',
        r'<span class="wikilink" data-page="\1">\2</span>',
        body,
    )
    badge = ""
    if authority:
        cls = "authority-" + authority.replace(" ", "-")
        badge = f'<span class="authority-badge {cls}">{authority}</span><br>'
    return badge + frontmatter_html + body


def build():
    folders = ["concepts", "entities", "decisions", "handoffs", "queries"]

    # Collect all page ids first for link rewriting
    all_ids = set()
    all_ids.add("index")
    all_ids.add("log")
    for folder in folders:
        for p in (WIKI_ROOT / "wiki" / folder).glob("*.md"):
            if not p.name.startswith("_"):
                all_ids.add(page_id(folder, p.stem))

    # Build search index — strip frontmatter, collect plain text per page
    import json

    search_index = []

    def plain_text(path):
        t = path.read_text()
        t = re.sub(r"^---\n.*?\n---\n", "", t, flags=re.DOTALL)
        t = re.sub(r"[#*`_\[\]()>]", " ", t)
        t = re.sub(r"\s+", " ", t).strip()
        return t[:2000]  # cap per page

    for slug, path in [
        ("index", WIKI_ROOT / "wiki" / "index.md"),
        ("log", WIKI_ROOT / "wiki" / "log.md"),
    ]:
        search_index.append(
            {
                "id": slug,
                "title": slug.title(),
                "path": f"wiki/{slug}.md",
                "text": plain_text(path),
            }
        )
    for folder in ["concepts", "entities", "decisions", "handoffs", "queries"]:
        for p in sorted((WIKI_ROOT / "wiki" / folder).glob("*.md")):
            if p.name.startswith("_"):
                continue
            pid = page_id(folder, p.stem)
            label = p.stem.replace("-", " ").replace("_", " ").title()
            search_index.append(
                {
                    "id": pid,
                    "title": label,
                    "path": f"wiki/{folder}/{p.name}",
                    "text": plain_text(p),
                }
            )

    search_index_json = json.dumps(search_index)

    # Build nav
    nav_parts = ['<span class="logo" data-page="index">InnerLight Wiki</span>']
    nav_parts.append(
        '<div class="search-wrap"><input type="text" id="search-input" placeholder="Search wiki…" autocomplete="off"></div>'
    )
    nav_parts.append('<span data-page="index">Index</span>')
    nav_parts.append('<span data-page="log">Log</span>')

    folder_labels = {
        "concepts": "Concepts",
        "entities": "Entities",
        "decisions": "Decisions",
        "handoffs": "Handoffs",
        "queries": "Queries",
    }

    sections = []

    # Index and log
    for slug, path in [
        ("index", WIKI_ROOT / "wiki" / "index.md"),
        ("log", WIKI_ROOT / "wiki" / "log.md"),
    ]:
        content = render_md(path, all_ids)
        title = slug.title()
        sections.append(f'<section id="{slug}"><h1>{title}</h1>{content}</section>')

    for folder in folders:
        pages = sorted(
            p
            for p in (WIKI_ROOT / "wiki" / folder).glob("*.md")
            if not p.name.startswith("_")
        )
        if not pages:
            continue
        nav_parts.append(f"<h2>{folder_labels[folder]}</h2>")
        for p in pages:
            pid = page_id(folder, p.stem)
            label = p.stem.replace("-", " ").replace("_", " ").title()
            nav_parts.append(f'<span data-page="{pid}">{label}</span>')
            content = render_md(p, all_ids)
            sections.append(f'<section id="{pid}"><h1>{label}</h1>{content}</section>')

    nav_html = "\n".join(nav_parts)
    sections_html = "\n".join(sections)

    js = f"""
var SEARCH_INDEX = {search_index_json};

function showPage(id) {{
  document.querySelectorAll('section').forEach(s => s.classList.remove('active'));
  document.getElementById('search-results').classList.remove('active');
  document.querySelectorAll('nav [data-page]').forEach(a => a.classList.remove('active'));
  var sec = document.getElementById(id);
  if (sec) sec.classList.add('active');
  var link = document.querySelector('nav [data-page="' + id + '"]');
  if (link) link.classList.add('active');
  window.scrollTo(0, 0);
  document.getElementById('search-input').value = '';
}}

function highlight(text, terms) {{
  var result = text;
  terms.forEach(function(term) {{
    var re = new RegExp('(' + term.replace(/[.*+?^${{}}()|[\\]\\\\]/g, '\\\\$&') + ')', 'gi');
    result = result.replace(re, '<mark>$1</mark>');
  }});
  return result;
}}

function doSearch(query) {{
  var sr = document.getElementById('search-results');
  if (!query || query.length < 2) {{
    sr.classList.remove('active');
    document.querySelectorAll('section').forEach(s => s.classList.remove('active'));
    document.getElementById('index').classList.add('active');
    return;
  }}
  var stopwords = new Set(['a','an','the','is','are','was','were','in','on','at','to','for',
    'of','and','or','with','that','this','it','be','been','by','from','do','does','did']);
  var terms = query.toLowerCase().split(/\\s+/).filter(t => t.length > 1 && !stopwords.has(t));
  if (!terms.length) return;

  var scored = [];
  SEARCH_INDEX.forEach(function(page) {{
    var haystack = (page.title + ' ' + page.text).toLowerCase();
    var score = 0;
    var matched = [];
    terms.forEach(function(t) {{
      var count = (haystack.match(new RegExp(t, 'g')) || []).length;
      if (count) {{ score += count; matched.push(t); }}
      if (page.title.toLowerCase().includes(t)) score += 5;
    }});
    if (score > 0) scored.push({{page: page, score: score, matched: matched}});
  }});
  scored.sort((a, b) => b.score - a.score);

  document.querySelectorAll('section').forEach(s => s.classList.remove('active'));
  document.querySelectorAll('nav [data-page]').forEach(a => a.classList.remove('active'));
  sr.classList.add('active');

  if (!scored.length) {{
    sr.innerHTML = '<h1>Search</h1><p class="search-empty">No results for <strong>' + query + '</strong></p>';
    return;
  }}

  var html = '<h1>Search: ' + query + '</h1><p style="color:var(--muted);font-size:13px;margin-bottom:20px">' + scored.length + ' results</p>';
  scored.slice(0, 12).forEach(function(r) {{
    var text = r.page.text;
    var firstTerm = r.matched[0];
    var pos = text.toLowerCase().indexOf(firstTerm);
    var start = Math.max(0, pos - 80);
    var snippet = (start > 0 ? '…' : '') + text.slice(start, start + 300) + '…';
    snippet = highlight(snippet, r.matched);
    html += '<div class="search-result" data-page="' + r.page.id + '">';
    html += '<div class="search-result-title">' + r.page.title + '</div>';
    html += '<div class="search-result-path">' + r.page.path + '</div>';
    html += '<div class="search-result-snippet">' + snippet + '</div>';
    html += '</div>';
  }});
  sr.innerHTML = html;
}}

document.addEventListener('DOMContentLoaded', function() {{
  var input = document.getElementById('search-input');
  var timer;
  input.addEventListener('input', function() {{
    clearTimeout(timer);
    timer = setTimeout(function() {{ doSearch(input.value.trim()); }}, 180);
  }});
  input.addEventListener('keydown', function(e) {{
    if (e.key === 'Escape') {{ input.value = ''; doSearch(''); }}
  }});

  document.addEventListener('click', function(e) {{
    var el = e.target.closest('[data-page]');
    if (el) {{ e.preventDefault(); showPage(el.dataset.page); }}
  }});

  showPage('index');
}});
"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>InnerLight Wiki</title>
<style>{CSS}</style>
</head>
<body>
<nav>{nav_html}</nav>
<main>
<div id="search-results"></div>
{sections_html}
</main>
<script>{js}</script>
</body>
</html>"""

    out = WIKI_ROOT / "wiki-viewer.html"
    out.write_text(html)
    print(f"Written: {out}")
    print(f"Pages: {len(sections)}")


if __name__ == "__main__":
    build()
