#!/usr/bin/env python3
"""Simple wiki server — renders markdown files as HTML."""

import os
import re
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import markdown

WIKI_ROOT = Path(__file__).parent

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title} — InnerLight Wiki</title>
<style>
  :root {{
    --bg: #0f1117;
    --surface: #1a1d27;
    --border: #2a2d3a;
    --accent: #6c8ebf;
    --text: #e0e4ef;
    --muted: #7a7f99;
    --tag-context: #3a5a3a;
    --tag-derived: #3a3a5a;
    --tag-operational: #5a3a3a;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    background: var(--bg);
    color: var(--text);
    display: flex;
    min-height: 100vh;
  }}
  nav {{
    width: 260px;
    min-width: 260px;
    background: var(--surface);
    border-right: 1px solid var(--border);
    padding: 20px 0;
    overflow-y: auto;
    position: fixed;
    top: 0; bottom: 0; left: 0;
  }}
  nav h2 {{
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--muted);
    padding: 12px 20px 6px;
    margin-top: 8px;
  }}
  nav h2:first-child {{ margin-top: 0; }}
  nav a {{
    display: block;
    padding: 5px 20px;
    color: var(--text);
    text-decoration: none;
    font-size: 13px;
    line-height: 1.4;
    border-left: 2px solid transparent;
  }}
  nav a:hover {{ background: var(--border); border-left-color: var(--accent); }}
  nav .logo {{
    font-size: 15px;
    font-weight: 700;
    color: var(--text);
    padding: 16px 20px 12px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 8px;
    display: block;
    text-decoration: none;
  }}
  main {{
    margin-left: 260px;
    flex: 1;
    padding: 40px 48px;
    max-width: 860px;
  }}
  .authority-badge {{
    display: inline-block;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    padding: 2px 8px;
    border-radius: 4px;
    margin-bottom: 16px;
  }}
  .authority-derived {{ background: var(--tag-derived); color: #a0b0e0; }}
  .authority-context {{ background: var(--tag-context); color: #a0e0a0; }}
  .authority-context-mirror {{ background: var(--tag-context); color: #a0e0a0; }}
  .authority-operational {{ background: var(--tag-operational); color: #e0a0a0; }}
  h1 {{ font-size: 26px; font-weight: 700; margin-bottom: 24px; line-height: 1.3; }}
  h2 {{ font-size: 18px; font-weight: 600; margin: 32px 0 12px; color: var(--text); border-bottom: 1px solid var(--border); padding-bottom: 6px; }}
  h3 {{ font-size: 15px; font-weight: 600; margin: 24px 0 8px; }}
  p {{ margin-bottom: 14px; line-height: 1.7; font-size: 14px; color: var(--text); }}
  a {{ color: var(--accent); text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  ul, ol {{ margin: 0 0 14px 20px; }}
  li {{ margin-bottom: 4px; font-size: 14px; line-height: 1.6; }}
  code {{ background: var(--surface); border: 1px solid var(--border); border-radius: 3px; padding: 1px 5px; font-size: 12px; font-family: 'SF Mono', 'Fira Code', monospace; }}
  pre {{ background: var(--surface); border: 1px solid var(--border); border-radius: 6px; padding: 16px; overflow-x: auto; margin-bottom: 16px; }}
  pre code {{ background: none; border: none; padding: 0; font-size: 12px; }}
  table {{ border-collapse: collapse; width: 100%; margin-bottom: 16px; font-size: 13px; }}
  th {{ background: var(--surface); padding: 8px 12px; text-align: left; border: 1px solid var(--border); font-weight: 600; }}
  td {{ padding: 7px 12px; border: 1px solid var(--border); }}
  blockquote {{ border-left: 3px solid var(--accent); padding-left: 16px; margin: 0 0 14px; color: var(--muted); }}
  em {{ color: var(--muted); font-style: italic; }}
  hr {{ border: none; border-top: 1px solid var(--border); margin: 24px 0; }}
  .frontmatter {{ background: var(--surface); border: 1px solid var(--border); border-radius: 6px; padding: 12px 16px; margin-bottom: 24px; font-size: 12px; color: var(--muted); font-family: monospace; }}
</style>
</head>
<body>
<nav>
  <a class="logo" href="/">InnerLight Wiki</a>
  {nav_html}
</nav>
<main>
  {content}
</main>
</body>
</html>"""


def build_nav():
    nav = []

    def section(title, folder, prefix=""):
        pages = sorted(
            p
            for p in (WIKI_ROOT / "wiki" / folder).glob("*.md")
            if not p.name.startswith("_")
        )
        if not pages:
            return
        nav.append(f"<h2>{title}</h2>")
        for p in pages:
            name = p.stem.replace("-", " ").replace("_", " ").title()
            nav.append(f'<a href="/wiki/{folder}/{p.name}">{name}</a>')

    nav.append('<a href="/wiki/index.md">Index</a>')
    nav.append('<a href="/wiki/log.md">Log</a>')
    section("Concepts", "concepts")
    section("Entities", "entities")
    section("Decisions", "decisions")
    section("Handoffs", "handoffs")
    section("Queries", "queries")
    return "\n".join(nav)


def render_md(path: Path) -> str:
    text = path.read_text()

    # Extract and render frontmatter
    frontmatter_html = ""
    authority = ""
    fm_match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if fm_match:
        fm_text = fm_match.group(1)
        frontmatter_html = f'<div class="frontmatter">{fm_text}</div>'
        auth_match = re.search(r"^authority:\s*(.+)$", fm_text, re.MULTILINE)
        if auth_match:
            authority = auth_match.group(1).strip()
        text = text[fm_match.end() :]

    # Resolve relative wiki links
    text = re.sub(r"\]\((?:\.\./raw/|\.\.\/raw\/)(.*?)\)", r"](/raw/\1)", text)
    text = re.sub(r"\]\((?:\.\.\/)?wiki\/(.*?)\)", r"](/wiki/\1)", text)
    text = re.sub(
        r"\]\(((?:concepts|entities|decisions|handoffs|queries)/.*?\.md)\)",
        r"](/wiki/\1)",
        text,
    )

    body = markdown.markdown(text, extensions=["tables", "fenced_code"])

    badge = ""
    if authority:
        cls = "authority-" + authority.replace(" ", "-").replace("-mirror", "-mirror")
        badge = f'<span class="authority-badge {cls}">{authority}</span><br>'

    return badge + frontmatter_html + body


class WikiHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]

        if path == "/" or path == "":
            self.redirect("/wiki/index.md")
            return

        if path.startswith("/wiki/"):
            rel = path[len("/wiki/") :]
            file_path = WIKI_ROOT / "wiki" / rel
        elif path.startswith("/raw/"):
            rel = path[len("/raw/") :]
            file_path = WIKI_ROOT / "raw" / rel
        else:
            self.send_error(404)
            return

        if not file_path.exists():
            self.send_error(404, f"Not found: {file_path}")
            return

        if file_path.suffix == ".md":
            nav = build_nav()
            content = render_md(file_path)
            title = file_path.stem.replace("-", " ").replace("_", " ").title()
            html = HTML_TEMPLATE.format(title=title, nav_html=nav, content=content)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode())
        else:
            data = file_path.read_bytes()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(data)

    def redirect(self, url):
        self.send_response(302)
        self.send_header("Location", url)
        self.end_headers()

    def log_message(self, format, *args):
        pass  # suppress request logs


if __name__ == "__main__":
    port = 7771
    server = HTTPServer(("0.0.0.0", port), WikiHandler)
    print(f"Wiki server running at http://localhost:{port}")
    server.serve_forever()
