# InnerLight PDF Theme Reference

Purpose

Defines the approved visual theme family used for all InnerLight client PDF artifacts.

This file is the authoritative source used during the `/client` artifact builder
theme compliance stage.

All rendered PDFs must conform to one approved theme mode defined here.

---

## Theme System Authority

InnerLight supports three approved PDF theme modes:

- dark
- minimal
- classic

These modes are all valid completion paths for `/client`.

A rendered PDF does not need to match a single canonical appearance.
It must match one approved theme mode from this reference.

---

## Shared Structural Requirements

### Standardized Section Heading Rule

All approved theme modes must use a standardized section heading size of 16pt.

This applies to:

- dark
- minimal
- classic

Do not vary section heading size by theme unless intentionally re-approved and updated in this canonical theme reference.


All approved theme modes must preserve the same baseline artifact structure.

Required shared elements:

- cover title
- subtitle
- prepared-for line
- generated date
- section hierarchy
- readable body typography
- page header
- page footer
- client-facing presentation quality

All theme modes must remain:

- professional
- readable
- clearly intentional
- visually distinct from plain text export

A technically valid PDF is not sufficient if it appears visually equivalent to
a raw markdown dump or default text rendering.

---

## Approved Theme Modes

### 1. dark

Intent

High-contrast, premium, strong brand presence.

Use when the artifact should feel bold, polished, and presentation-forward.

Typography

Font stack

Helvetica-Bold
Helvetica

Hierarchy

Cover Title: 24pt
Subtitle: 14pt
Section Heading: 16pt
Body Text: 10.5pt
Meta Text: 9pt

Color System

PRIMARY_DARK #0D4F5C
ACCENT_MID #1A7A8A
LIGHT_FILL #E8F4F7
HIGHLIGHT #C8963E
BODY_TEXT #2D2D2D
SECONDARY_TEXT #666666

Layout

Page size

Letter

Margins

Top: 1.0 inch
Bottom: 0.75 inch
Left: 0.7 inch
Right: 0.7 inch

Header

Header bar

PRIMARY_DARK background
White text

Left text

INNERLIGHT

Right text

Client name

Footer

Footer bar

PRIMARY_DARK background
White text

Left text

Confidential · InnerLight

Right text

Page number

Section Bands

Section headings render inside a full-width band.

Background

PRIMARY_DARK

Text

White
Bold

---

### 2. minimal

Intent

Quiet, restrained, editorial, clean.

Use when the artifact should feel calm, modern, and understated.

Typography

Font stack

Helvetica-Bold
Helvetica

Hierarchy

Cover Title: 22pt
Subtitle: 13pt
Section Heading: 16pt
Body Text: 10.5pt
Meta Text: 9pt

Color System

PRIMARY_DARK #2D2D2D
ACCENT_MID #666666
LIGHT_FILL #F5F5F5
HIGHLIGHT #C8963E
BODY_TEXT #2D2D2D
SECONDARY_TEXT #666666

Layout

Page size

Letter

Margins

Top: 1.0 inch
Bottom: 0.75 inch
Left: 0.75 inch
Right: 0.75 inch

Header

Header treatment may be either:

- thin rule with dark text
- or understated light band with dark text

Left text

INNERLIGHT

Right text

Client name

Footer

Footer treatment may be either:

- thin rule with text
- or understated light band with dark text

Left text

Confidential · InnerLight

Right text

Page number

Section Headings

Section headings must remain clearly hierarchical.

Allowed treatments:

- bold text with spacing
- light fill band
- thin-rule editorial divider

Full-width dark bands are optional in minimal mode.

---

### 3. classic

Intent

Structured, timeless, formal, publication-like.

Use when the artifact should feel established, composed, and durable.

Typography

Font stack

Helvetica-Bold
Helvetica

Hierarchy

Cover Title: 24pt
Subtitle: 14pt
Section Heading: 16pt
Body Text: 10.5pt
Meta Text: 9pt

Color System

PRIMARY_DARK #1F3E46
ACCENT_MID #4F6B73
LIGHT_FILL #EEF3F4
HIGHLIGHT #B58A3A
BODY_TEXT #2D2D2D
SECONDARY_TEXT #666666

Layout

Page size

Letter

Margins

Top: 1.0 inch
Bottom: 0.75 inch
Left: 0.75 inch
Right: 0.75 inch

Header

Header treatment should feel formal and stable.

Allowed treatments:

- dark bar with white text
- or classic small-cap style header with rule line

Left text

INNERLIGHT

Right text

Client name

Footer

Footer must include:

Left text

Confidential · InnerLight

Right text

Page number

Section Headings

Section headings should feel publication-grade and composed.

Allowed treatments:

- dark or muted band
- ruled heading with bold text
- formal section block with strong spacing

---

## Compliance Requirement

A `/client` build must render PDFs using one approved theme mode from this reference.

Approved theme modes:

- dark
- minimal
- classic

If a host environment cannot apply one of these approved theme modes,
the artifact builder must block the final delivery stage and
report a PDF theme compliance failure.

---

## Plain PDF Guard

Do not treat a plain default PDF export, raw text dump, or minimally styled paragraph rendering
as successful `/client` PDF completion.

A PDF passes only when it clearly matches one approved theme mode and preserves
client-facing presentation quality.
