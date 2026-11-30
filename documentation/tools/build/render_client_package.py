#!/usr/bin/env python3
"""
InnerLight /client renderer — RendererRegistry pattern.

Standalone: distribution build tool. Referenced by runpack manifests only.
Not wired into production runtime. Intentional standalone.

No PDF library is imported at module level.
Rendering is a capability fulfilled by whoever can do it.

Renderer priority:
  1. HostRenderer      — HOST_PDF_CAPABLE=1
  2. ReportlabRenderer — reportlab importable locally
  3. MarkdownRenderer  — always available, zero deps

Theme modes (sourced from context/themes/pdf_theme_reference.md):
  dark | minimal | classic
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# context theme registry — sourced from context/themes/pdf_theme_reference.md
# Three approved modes: dark | minimal | classic
# ---------------------------------------------------------------------------
THEMES: Dict[str, Dict[str, Any]] = {
    "dark": {
        "colors": {
            "primary_dark": "#0D4F5C",
            "accent_mid": "#1A7A8A",
            "light_fill": "#E8F4F7",
            "highlight": "#C8963E",
            "body_text": "#2D2D2D",
            "secondary_text": "#666666",
        },
        "typography": {
            "cover_title_size": 24,
            "subtitle_size": 14,
            "section_size": 16,
            "body_size": 10.5,
            "meta_size": 9,
        },
        "section_band": "full_dark",
        "header_style": "dark_bar",
        "footer_style": "dark_bar",
        "margins": {"top": 1.0, "bottom": 0.75, "left": 0.7, "right": 0.7},
    },
    "minimal": {
        "colors": {
            "primary_dark": "#2D2D2D",
            "accent_mid": "#666666",
            "light_fill": "#F5F5F5",
            "highlight": "#C8963E",
            "body_text": "#2D2D2D",
            "secondary_text": "#666666",
        },
        "typography": {
            "cover_title_size": 22,
            "subtitle_size": 13,
            "section_size": 16,
            "body_size": 10.5,
            "meta_size": 9,
        },
        "section_band": "light_fill",
        "header_style": "rule",
        "footer_style": "rule",
        "margins": {"top": 1.0, "bottom": 0.75, "left": 0.75, "right": 0.75},
    },
    "classic": {
        "colors": {
            "primary_dark": "#1F3E46",
            "accent_mid": "#4F6B73",
            "light_fill": "#EEF3F4",
            "highlight": "#B58A3A",
            "body_text": "#2D2D2D",
            "secondary_text": "#666666",
        },
        "typography": {
            "cover_title_size": 24,
            "subtitle_size": 14,
            "section_size": 16,
            "body_size": 10.5,
            "meta_size": 9,
        },
        "section_band": "full_dark",
        "header_style": "dark_bar",
        "footer_style": "dark_bar",
        "margins": {"top": 1.0, "bottom": 0.75, "left": 0.75, "right": 0.75},
    },
}

APPROVED_THEME_MODES = set(THEMES.keys())
DEFAULT_THEME_MODE = "dark"


def resolve_theme(mode: Optional[str]) -> Dict[str, Any]:
    key = (mode or DEFAULT_THEME_MODE).strip().lower()
    return THEMES.get(key, THEMES[DEFAULT_THEME_MODE])


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class Document:
    output_stem: str
    title: str
    subtitle: str
    sections: List[Tuple[str, str]]


@dataclass
class ClientPayload:
    slug: str
    client_name: str
    out_root: str
    generated_on: str
    documents: List[Document]
    prompts_dir_src: Optional[str]
    theme_mode: str = DEFAULT_THEME_MODE


@dataclass
class RenderResult:
    kind: str
    renderer_name: str
    outputs: List[str]


# ---------------------------------------------------------------------------
# Renderers
# ---------------------------------------------------------------------------


class HostRenderer:
    name = "host"

    @classmethod
    def is_available(cls) -> bool:
        return os.environ.get("HOST_PDF_CAPABLE", "").strip() == "1"

    def render(self, payload: ClientPayload, output_dir: Path) -> RenderResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        theme = resolve_theme(payload.theme_mode)
        handoff = {
            "schema": "innerlight_host_handoff_v1",
            "slug": payload.slug,
            "client_name": payload.client_name,
            "out_root": payload.out_root,
            "generated_on": payload.generated_on,
            "theme_mode": payload.theme_mode,
            "design_tokens": theme["colors"],
            "typography": theme["typography"],
            "documents": [
                {
                    "output_filename": f"{doc.output_stem}.pdf",
                    "title": doc.title,
                    "subtitle": doc.subtitle,
                    "sections": [{"heading": h, "content": c} for h, c in doc.sections],
                }
                for doc in payload.documents
            ],
            "prompts_dir_src": payload.prompts_dir_src,
            "status": "host_delegated",
        }
        path = output_dir / "client_package_handoff.json"
        path.write_text(
            json.dumps(handoff, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return RenderResult(
            kind="handoff_json", renderer_name=self.name, outputs=[str(path)]
        )


class ReportlabRenderer:
    name = "reportlab"

    @classmethod
    def is_available(cls) -> bool:
        # Use actual import attempt rather than find_spec — more reliable
        # across subprocess environments where sys.path may differ.
        try:
            import reportlab  # noqa: F401

            return True
        except ImportError:
            return False

    def render(self, payload: ClientPayload, output_dir: Path) -> RenderResult:
        # Late import — NEVER at module level
        from reportlab.lib import colors as C
        from reportlab.lib.pagesizes import LETTER
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

        output_dir.mkdir(parents=True, exist_ok=True)
        theme = resolve_theme(payload.theme_mode)
        colors = theme["colors"]
        typo = theme["typography"]
        hc = lambda k: C.HexColor(colors[k])
        outputs = []

        for doc in payload.documents:
            pdf_path = output_dir / f"{doc.output_stem}.pdf"
            self._build(
                pdf_path,
                payload.client_name,
                doc,
                payload.generated_on,
                theme,
                hc,
                C,
                LETTER,
                ParagraphStyle,
                getSampleStyleSheet,
                inch,
                Paragraph,
                SimpleDocTemplate,
                Spacer,
            )
            outputs.append(str(pdf_path))

        return RenderResult(kind="pdf", renderer_name=self.name, outputs=outputs)

    def _build(
        self,
        pdf_path,
        client_name,
        doc,
        generated_on,
        theme,
        hc,
        C,
        LETTER,
        ParagraphStyle,
        getSampleStyleSheet,
        inch,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
    ):
        st = getSampleStyleSheet()
        typo = theme["typography"]
        colors = theme["colors"]
        section_band = theme.get("section_band", "full_dark")

        cover = ParagraphStyle(
            "CT",
            parent=st["Title"],
            fontName="Helvetica-Bold",
            fontSize=typo["cover_title_size"],
            leading=typo["cover_title_size"] + 4,
            textColor=hc("primary_dark"),
            spaceAfter=8,
            alignment=0,
        )
        sub = ParagraphStyle(
            "CS",
            parent=st["Normal"],
            fontName="Helvetica",
            fontSize=typo["subtitle_size"],
            leading=typo["subtitle_size"] + 4,
            textColor=hc("secondary_text"),
            spaceAfter=18,
        )
        meta = ParagraphStyle(
            "M",
            parent=st["Normal"],
            fontName="Helvetica",
            fontSize=typo["meta_size"],
            leading=12,
            textColor=hc("secondary_text"),
            spaceAfter=6,
        )
        body = ParagraphStyle(
            "B",
            parent=st["BodyText"],
            fontName="Helvetica",
            fontSize=typo["body_size"],
            leading=14,
            textColor=hc("body_text"),
            spaceAfter=8,
        )

        if section_band == "full_dark":
            section_heading = ParagraphStyle(
                "SH",
                parent=st["Normal"],
                fontName="Helvetica-Bold",
                fontSize=typo["section_size"],
                leading=typo["section_size"] + 2,
                textColor=C.white,
                spaceAfter=0,
            )
        else:
            section_heading = ParagraphStyle(
                "SH",
                parent=st["Normal"],
                fontName="Helvetica-Bold",
                fontSize=typo["section_size"],
                leading=typo["section_size"] + 2,
                textColor=hc("primary_dark"),
                spaceAfter=4,
            )

        story = [
            Spacer(1, 0.2 * inch),
            Paragraph(doc.title, cover),
            Paragraph(doc.subtitle, sub),
            Paragraph(f"Prepared for {client_name}", meta),
            Paragraph(f"Generated on {generated_on}", meta),
            Spacer(1, 0.18 * inch),
        ]

        for heading, content in doc.sections:
            if section_band == "full_dark":
                story.append(
                    Paragraph(
                        f'<para backColor="{colors["primary_dark"]}"><font color="white">{_esc(heading)}</font></para>',
                        section_heading,
                    )
                )
            elif section_band == "light_fill":
                story.append(
                    Paragraph(
                        f'<para backColor="{colors["light_fill"]}">{_esc(heading)}</para>',
                        section_heading,
                    )
                )
            else:
                story.append(Paragraph(_esc(heading), section_heading))

            story.append(Spacer(1, 0.07 * inch))
            for p in _paras(content):
                story.append(Paragraph(_esc(p), body))
            story.append(Spacer(1, 0.08 * inch))

        m = theme["margins"]

        def hf(canvas, doc_obj):
            canvas.saveState()
            pw, ph = LETTER
            lm = m["left"] * inch
            header_style = theme.get("header_style", "dark_bar")

            if header_style == "dark_bar":
                canvas.setFillColor(hc("primary_dark"))
                canvas.rect(0, ph - 0.55 * inch, pw, 0.55 * inch, stroke=0, fill=1)
                canvas.setFillColor(C.white)
                canvas.setFont("Helvetica-Bold", 9)
                canvas.drawString(lm, ph - 0.34 * inch, "INNERLIGHT")
                canvas.setFont("Helvetica", 9)
                rw = canvas.stringWidth(client_name, "Helvetica", 9)
                canvas.drawString(pw - lm - rw, ph - 0.34 * inch, client_name)
                canvas.setFillColor(hc("primary_dark"))
                canvas.rect(0, 0, pw, 0.45 * inch, stroke=0, fill=1)
                canvas.setFillColor(C.white)
                canvas.setFont("Helvetica", 8.5)
                canvas.drawString(lm, 0.17 * inch, "Confidential · InnerLight")
                pn = str(canvas.getPageNumber())
                canvas.drawString(
                    pw - lm - canvas.stringWidth(pn, "Helvetica", 8.5), 0.17 * inch, pn
                )
            else:  # rule style (minimal)
                canvas.setStrokeColor(hc("primary_dark"))
                canvas.setLineWidth(0.5)
                canvas.line(lm, ph - 0.55 * inch, pw - lm, ph - 0.55 * inch)
                canvas.setFillColor(hc("primary_dark"))
                canvas.setFont("Helvetica-Bold", 9)
                canvas.drawString(lm, ph - 0.4 * inch, "INNERLIGHT")
                canvas.setFont("Helvetica", 9)
                rw = canvas.stringWidth(client_name, "Helvetica", 9)
                canvas.drawString(pw - lm - rw, ph - 0.4 * inch, client_name)
                canvas.line(lm, 0.45 * inch, pw - lm, 0.45 * inch)
                canvas.setFont("Helvetica", 8.5)
                canvas.drawString(lm, 0.28 * inch, "Confidential · InnerLight")
                pn = str(canvas.getPageNumber())
                canvas.drawString(
                    pw - lm - canvas.stringWidth(pn, "Helvetica", 8.5), 0.28 * inch, pn
                )

            canvas.restoreState()

        d = SimpleDocTemplate(
            str(pdf_path),
            pagesize=LETTER,
            leftMargin=m["left"] * inch,
            rightMargin=m["right"] * inch,
            topMargin=m["top"] * inch,
            bottomMargin=m["bottom"] * inch,
            title=f"{client_name} — {doc.title}",
            author="InnerLight",
        )
        d.build(story, onFirstPage=hf, onLaterPages=hf)


class MarkdownRenderer:
    """Zero-dependency fallback. Always available. Portable Mode."""

    name = "markdown"

    @classmethod
    def is_available(cls) -> bool:
        return True

    def render(self, payload: ClientPayload, output_dir: Path) -> RenderResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        outputs = []
        for doc in payload.documents:
            md_path = output_dir / f"{doc.output_stem}.md"
            lines = [
                f"# {doc.title}",
                f"*{doc.subtitle}*",
                f"*Prepared for {payload.client_name} · {payload.generated_on}*",
                f"*Theme: {payload.theme_mode}*",
                "",
            ]
            for heading, content in doc.sections:
                lines += [f"## {heading}", "", content.strip(), ""]
            md_path.write_text("\n".join(lines), encoding="utf-8")
            outputs.append(str(md_path))
        return RenderResult(kind="markdown", renderer_name=self.name, outputs=outputs)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


class RendererRegistry:
    _priority = [HostRenderer, ReportlabRenderer, MarkdownRenderer]

    def select(self):
        for cls in self._priority:
            if cls.is_available():
                return cls()
        return MarkdownRenderer()


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------


def _esc(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _paras(text: str) -> List[str]:
    text = (text or "").strip()
    if not text:
        return ["No content provided."]
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()] or [text]


def _slugify(v: str) -> str:
    v = v.strip().lower()
    v = re.sub(r"[^a-z0-9]+", "-", v)
    return re.sub(r"-+", "-", v).strip("-") or "client"


def _load_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Profile JSON not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _load_text(path_str: Optional[str]) -> str:
    if not path_str:
        return ""
    p = Path(path_str)
    return p.read_text(encoding="utf-8").strip() if p.exists() else ""


def _copy_prompts(src_str: Optional[str], dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    if not src_str:
        return
    src = Path(src_str)
    if src.exists() and src.is_dir():
        for f in src.iterdir():
            if f.is_file():
                shutil.copy2(f, dst / f.name)


def _default_prompts(profile: dict, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "core_agent.md").write_text(
        f"# Agent Prompt\n\n"
        f"Client: {profile.get('name','Client')}\n\n"
        f"Primary use case: {profile.get('primary_use_case','Not provided.')}\n\n"
        f"Target audience: {profile.get('target_audience','Not provided.')}\n\n"
        f"Current friction: {profile.get('biggest_current_friction','Not provided.')}\n\n"
        f"Desired outcome: {profile.get('desired_outcome','Not provided.')}\n",
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# Content builders
# ---------------------------------------------------------------------------


def _profession_sections(profile: dict, staged_md: str) -> List[Tuple[str, str]]:
    if staged_md:
        return [("Profession Operating System", staged_md)]
    return [
        (
            "Orientation",
            profile.get("summary") or "Generated from normalized client context.",
        ),
        ("Primary Use Case", profile.get("primary_use_case") or "Not provided."),
        ("Target Audience", profile.get("target_audience") or "Not provided."),
        (
            "Current Friction",
            profile.get("biggest_current_friction") or "Not provided.",
        ),
        ("Desired Outcome", profile.get("desired_outcome") or "Not provided."),
        ("Profile Context", profile.get("profile_context") or "Not provided."),
    ]


def _reflection_sections(profile: dict, staged_md: str) -> List[Tuple[str, str]]:
    if staged_md:
        return [("Reflection", staged_md)]
    return [
        (
            "Reflection",
            profile.get("reflection")
            or "Reflection captured from normalized signal at build time.",
        ),
        (
            "Builder Notes",
            "The /client renderer consumed normalized client context rather than legacy CSV intake.",
        ),
    ]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="InnerLight /client renderer. Renderer selected automatically."
    )
    p.add_argument("--slug", required=False)
    p.add_argument("--profile-json", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--profession-md", required=False)
    p.add_argument("--reflection-md", required=False)
    p.add_argument("--prompts-dir", required=False)
    p.add_argument(
        "--theme-mode",
        required=False,
        default=DEFAULT_THEME_MODE,
        choices=list(APPROVED_THEME_MODES),
        help="context theme mode: dark | minimal | classic (default: dark)",
    )
    return p.parse_args()


def main() -> None:
    args = parse_args()
    profile = _load_json(Path(args.profile_json))
    name = str(profile.get("name") or profile.get("client_name") or "Client").strip()
    slug = args.slug.strip() if args.slug else _slugify(name)
    out = Path(args.out)
    outdir = out / slug

    payload = ClientPayload(
        slug=slug,
        client_name=name,
        out_root=str(out),
        generated_on=date.today().isoformat(),
        theme_mode=args.theme_mode or DEFAULT_THEME_MODE,
        documents=[
            Document(
                "profession_os",
                "Profession Operating System",
                "InnerLight client delivery",
                _profession_sections(profile, _load_text(args.profession_md)),
            ),
            Document(
                "reflection",
                "Reflection",
                "InnerLight reflection delivery",
                _reflection_sections(profile, _load_text(args.reflection_md)),
            ),
        ],
        prompts_dir_src=args.prompts_dir,
    )

    renderer = RendererRegistry().select()
    result = renderer.render(payload, outdir)

    prompts_dir = outdir / "agent_prompts"
    _copy_prompts(args.prompts_dir, prompts_dir)
    if not any(prompts_dir.iterdir()):
        _default_prompts(profile, prompts_dir)

    print(
        f"[innerlight] renderer: {result.renderer_name}  kind: {result.kind}  theme: {payload.theme_mode}"
    )
    for p in result.outputs:
        print(f"  -> {p}")
    for f in sorted(prompts_dir.iterdir()):
        print(f"  -> {f}")


if __name__ == "__main__":
    main()
