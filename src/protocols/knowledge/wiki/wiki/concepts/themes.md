---
authority: derived
source: raw/themes--pdf_theme_reference.md
last_updated: 2026-04-05
---

# PDF Themes

## Overview

PDF themes define the approved visual theme family used for all InnerLight client PDF artifacts.

This is the authoritative source used during the `/client` artifact builder theme compliance stage.

All rendered PDFs must conform to one approved theme mode defined here.

## Theme System Authority

InnerLight supports three approved PDF theme modes:

- dark
- minimal
- classic

These modes are all valid completion paths for `/client`.

A rendered PDF does not need to match single canonical appearance.

It must match one approved theme mode from this reference.

## Shared Structural Requirements

### Standardized Section Heading Rule

All approved theme modes must use standardized section heading size of 16pt.

This applies to:

- dark
- minimal
- classic

Do not vary section heading size by theme unless intentionally re-approved and updated in canonical theme reference.

All approved theme modes must preserve same baseline artifact structure.

### Required Shared Elements

- cover title
- subtitle
- prepared-for line

## Theme Compliance in /client

Before returning `status: executed`, artifact builder must verify each required PDF complies with one approved theme mode.

Minimum compliance signals:

- header present in approved theme treatment
- footer present in approved theme treatment
- cover-page treatment present
- section hierarchy present
- locked font stack applied
- approved color system visibly applied
- presentation clearly themed rather than plain-exported

A PDF does not need to match single canonical appearance. Must clearly match one approved theme mode.

## Plain PDF Guard

Do not treat plain default PDF export, raw text dump, or minimally styled paragraph rendering as successful `/client` PDF completion.

If output is technically a PDF but visually equivalent to unthemed text export: treat as renderer/theme failure against this reference.

Applies even when:

- file exists
- file opens correctly
- content is technically present

## Key Relationships

- [Builder](builder.md) — builder verifies PDF theme compliance before artifact completion
- [Commands](commands.md) — `/client` command uses theme modes for PDF deliverables
- [Schemas](schemas.md) — `/client` schema requires themed PDF output

## Key Terms

- **Theme mode**: Approved visual treatment (dark, minimal, classic)
- **Theme compliance**: PDF visually matches one approved theme mode from reference
- **Baseline artifact structure**: Shared elements required across all themes (cover, headings, etc.)
- **Plain PDF guard**: Protection against unthemed text export presenting as complete artifact
- **Renderer failure**: Renderer could not apply approved theme to PDF
