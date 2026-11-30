"""Render weekly marketing artifacts as separate PDFs (one per part)."""

from pathlib import Path
from fpdf import FPDF

ROOT = Path("agency/draft")
PARTS = [
    (
        "part1_enforcement_signals",
        "Part 1 - Enforcement Signals",
        ROOT / "RESEarch_enforcement_signals_2026-05-27.md",
    ),
    (
        "part1_competitive_landscape",
        "Part 1 - Competitive Landscape",
        ROOT / "MINTEL_competitive_brief_2026-05-27.md",
    ),
    (
        "part2_brand_voice_strategy",
        "Part 2 - Brand Voice Strategy",
        ROOT / "STRAT_brand_voice_assets_2026-05-27.md",
    ),
    (
        "part3_content_production",
        "Part 3 - Content Production Pack",
        ROOT / "CONTENT_production_pack_2026-05-27.md",
    ),
    (
        "part4_visual_asset_prompts",
        "Part 4 - Visual Asset Prompts",
        ROOT / "CMO_image_prompts_week_2026-05-27.md",
    ),
]

NAVY = (30, 42, 74)
GOLD = (219, 162, 55)
OCHRE = (107, 81, 23)


def sanitize(text: str) -> str:
    return (
        text.replace("—", "-")
        .replace("–", "-")
        .replace("‘", "'")
        .replace("’", "'")
        .replace("“", '"')
        .replace("”", '"')
        .replace("…", "...")
        .replace("→", "->")
        .replace(" ", " ")
        .encode("latin-1", "replace")
        .decode("latin-1")
    )


class PDF(FPDF):
    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(*OCHRE)
        self.cell(
            0,
            6,
            f"Page {self.page_no()}  |  DRAFT - founder approval required",
            align="C",
        )


def break_long_tokens(text, max_len=60):
    parts = []
    for token in text.split(" "):
        while len(token) > max_len:
            parts.append(token[:max_len])
            token = token[max_len:]
        parts.append(token)
    return " ".join(parts)


def mc(pdf, h, text):
    pdf.set_x(pdf.l_margin)
    width = pdf.w - pdf.l_margin - pdf.r_margin
    pdf.multi_cell(w=width, h=h, text=break_long_tokens(text))


def render_md_line(pdf, line):
    s = sanitize(line.rstrip())
    if not s.strip():
        pdf.ln(3)
        return
    if s.startswith("# "):
        pdf.set_font("Helvetica", "B", 16)
        pdf.set_text_color(*NAVY)
        mc(pdf, 8, s[2:])
        pdf.ln(2)
    elif s.startswith("## "):
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_text_color(*OCHRE)
        mc(pdf, 7, s[3:])
        pdf.ln(1)
    elif s.startswith("### "):
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(*NAVY)
        mc(pdf, 6, s[4:])
    elif s.startswith("#### "):
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(*OCHRE)
        mc(pdf, 5, s[5:])
    elif s.startswith("---"):
        pdf.set_draw_color(*GOLD)
        y = pdf.get_y() + 2
        pdf.line(pdf.l_margin, y, pdf.w - pdf.r_margin, y)
        pdf.ln(5)
    elif s.startswith("- ") or s.startswith("* "):
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(*NAVY)
        mc(pdf, 5, "  - " + s[2:])
    else:
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(*NAVY)
        mc(pdf, 5, s)


def build_one(slug, title, src):
    out = ROOT / f"marketing_plan_{slug}_2026-05-27.pdf"
    pdf = PDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_margins(20, 18, 20)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(*NAVY)
    mc(pdf, 10, sanitize(title))
    pdf.set_draw_color(*GOLD)
    pdf.line(pdf.l_margin, pdf.get_y() + 1, pdf.w - pdf.r_margin, pdf.get_y() + 1)
    pdf.ln(6)
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(*OCHRE)
    mc(pdf, 5, "AGENCYOS Marketing Plan - Week of 2026-05-27 - DRAFT")
    pdf.ln(4)
    if not src.exists():
        pdf.set_font("Helvetica", "I", 10)
        pdf.set_text_color(*OCHRE)
        mc(pdf, 5, f"[MISSING: {src}]")
    else:
        for line in src.read_text(encoding="utf-8").splitlines():
            render_md_line(pdf, line)
    pdf.output(str(out))
    return out, out.stat().st_size / 1024


def main():
    for slug, title, src in PARTS:
        print(f"-> {slug}", flush=True)
        out, kb = build_one(slug, title, src)
        print(f"   {out} ({kb:.1f} KB)", flush=True)


if __name__ == "__main__":
    main()
