---
authority: derived
source: raw/builder--artifact_builder.md
last_updated: 2026-04-05
---

# Artifact Builder

## Overview

The artifact builder defines the post-generation build execution for commands that produce deliverable files. It is not a command definition—it is what happens after a command schema has been validated and resolved.

## Scope

Applies to commands that must create deliverable files rather than only returning structured chat output.

Current command in scope: `/client`

## Builder Principle

If a command schema requires named deliverable artifacts, the runtime must not stop at schema-shaped summary output. It must continue into artifact build execution.

## Authority

Canonical source: `artifact_builder.md`

This file defines post-schema, build-stage execution. It does not define commands or schemas.

## Promotion Rule

- Active verified runpack builder during live testing → becomes authority during development
- After promotion → copied to `pipeline/artifact_builder.md`
- Pipeline copy → repository canonical reference
- Future runpacks generated from this file unless intentional test branch underway

**Rule:** Do not maintain competing logic across builder copies. Promote verified changes into canonical file, then propagate outward.

## Delivery Modes

### Build Mode

The canonical completion path.

Use when host supports:

- file writing
- PDF rendering
- package creation
- artifact delivery or accessible staged outputs

Must produce required deliverable files.

### Portable Mode

Official fallback when host cannot complete final delivery stages but can still generate client-facing artifact source content.

Use when:

- build context resolved successfully
- artifact content generation succeeded
- final PDFs, ZIP packaging, or downloadable delivery could not complete in current host

**Portable Mode does not replace Build Mode.** It preserves artifact continuity when host boundary interrupts canonical path.

## /client Build Contract

After `/client [target]` resolves build context, runtime must execute these stages in order:

1. Generate profession operating system content
2. Generate reflection content
3. Generate agent prompt files
4. Attempt required PDF rendering
5. Verify PDF theme compliance
6. Write outputs into delivery package path
7. Package delivery bundle when supported
8. Return completion status only after file generation succeeds

If final delivery cannot be completed, preserve generated client-facing source artifacts for Portable Mode.

## Required Outputs

Build Mode must produce:

- `artifacts/delivered/[slug]/profession_os.pdf`
- `artifacts/delivered/[slug]/reflection.pdf`
- `artifacts/delivered/[slug]/agent_prompts/`

If these files are not created, `/client` must not return `status: executed`.

## Portable Outputs

Portable Mode should return or stage:

- profession operating system markdown
- reflection markdown
- agent prompt source files or equivalent prompt text blocks

**Rules:**
- Must remain client-facing and render-ready
- Do not satisfy final artifact completion
- Official fallback handoff for external rendering or packaging

## Status Rules

- `status: executed` — required files created AND PDF theme compliance passed
- `status: incomplete` — content resolved but build inputs missing
- `status: blocked` — content generation succeeded but final file writing, PDF rendering, packaging, or theme-compliant completion could not run in current host
- `status: invalid_command` — invalid commands only

**Portable Mode returns:** `status: blocked` (because required final deliverables not completed in current host)

## Build Attempt Rule

For artifact-producing commands, runtime must attempt real build execution before concluding host is blocked.

Do not infer host incapability from chat format alone.

A blocked response is valid only after one of:

1. Capability probing confirms required file-writing or PDF-rendering functions unavailable
2. Concrete build step was invoked and failed
3. Host explicitly denied the build action

## Host Capability Probe Rule

Before returning `status: blocked`, runtime must test available host path for:

- file creation
- PDF rendering
- package creation

If host exposes artifact generation, filesystem access, temporary writable storage, or attachment delivery, builder must use that path.

Temporary or sandboxed writable storage counts as valid file-creation path.

## Host Boundary Rule

If host cannot complete final file writing, PDF rendering, or downloadable packaging:

1. Attempt any supported intermediate file generation first
2. Preserve generated client-facing source artifacts
3. Stop before claiming artifact completion
4. Return `status: blocked`
5. Name blocked build stage
6. Report what succeeded
7. Optionally return generated artifact content inline for external build execution

If temporary or sandboxed writable storage available, use it for staged outputs before declaring host blocked.

## Inline Fallback Rule

When file generation blocked by host limitations, `/client` may return:

- Build summary
- Profession operating system content
- Reflection content
- Agent prompt content

But must clearly mark that artifacts were not written as final deliverables.

Inline content is official Portable Mode fallback. It is not artifact completion.

## Markdown Source Rule

Builder may use intermediate client-facing markdown sources before PDF rendering:

- Long-form markdown
- Short-form markdown
- Prompt source files

These may be written as staged build artifacts in temporary or sandboxed writable storage.

Intermediate markdown files do not replace required PDFs.

If staged files written successfully but PDF rendering failed: return `status: blocked` and report that intermediate file generation succeeded while PDF rendering did not.

## Packaging Rule

All `/client` outputs must be written only inside: `artifacts/delivered/[slug]/`

Do not write system files, workflow documents, or source documentation into delivered package.

## Delivery Bundle Rule

After required outputs written inside `artifacts/delivered/[slug]/`, runtime should package that directory into ZIP archive for host delivery when host supports downloadable attachments.

If host does not support final downloadable delivery but does support temporary writable storage, builder may still create staged package contents.

**Recommended handoff artifact:** `artifacts/delivered/[slug].zip`

`/client` must not report `status: executed` unless declared `delivery_bundle` path exists at response time. Does not replace requirement to generate files inside `artifacts/delivered/[slug]/`.

If ZIP creation fails after successful PDF generation, report: blocked stage: delivery bundle packaging.

## PDF Rule

Required PDFs:

- `profession_os.pdf`
- `reflection.pdf`

PDFs must be rendered from generated client-facing content, not from internal notes.

## PDF Theme Execution Rule

For `/client` PDF outputs, builder must apply one approved PDF theme mode defined in: `system/themes/pdf_theme_reference.md`

Do not use default plain-text rendering as completion path.

Minimum required styling behavior must satisfy one approved theme mode.

## Canonical Renderer Authority Rule

For `/client`, canonical themed PDF renderer: `pipeline/render_client_package.py`

Renderer availability must be determined against this file.

If `pipeline/render_client_package.py` present in active runtime pack or verified execution bundle, treat themed PDF renderer as available.

Do not treat themed PDF rendering as unavailable merely because multiple PDF-capable utilities exist.

Supporting files (may exist but not primary authority unless explicitly promoted):

- `pipeline/run_client_build.py`
- `pipeline/build_os.py`
- `pipeline/format_pipeline.py`

**Renderer discovery order:**

1. `pipeline/render_client_package.py`
2. Explicit promoted replacement if intentionally declared
3. Otherwise report renderer unavailable only after confirming canonical renderer absent

If renderer present but execution fails: report as concrete renderer execution failure, not renderer absence.

If renderer present but produces PDFs failing approved theme-mode visual checks: report as PDF theme compliance failure.

Do not collapse renderer discovery, execution, and theme compliance into same failure state.

## PDF Theme Compliance Rule

Technically valid PDF is not sufficient for `/client` completion.

Before returning `status: executed`, builder must verify each required PDF complies with one approved theme mode defined in: `system/themes/pdf_theme_reference.md`

Minimum compliance signals:

- header present in approved theme treatment
- footer present in approved theme treatment
- cover-page treatment present
- section hierarchy present
- locked font stack applied
- approved color system visibly applied
- presentation clearly themed rather than plain-exported

PDF does not need to match single canonical appearance. Must clearly match one approved theme mode.

If PDF exists but fails checks: treat build as not fully complete.

Return: `status: blocked`

Report:

- failed stage: PDF theme compliance
- reference: `system/themes/pdf_theme_reference.md`
- expected outputs
- observed condition
- next required action

## Plain PDF Guard

Do not treat plain default PDF export, raw text dump, or minimally styled paragraph rendering as successful `/client` PDF completion.

If output is technically a PDF but visually equivalent to unthemed text export: treat as renderer/theme failure against `system/themes/pdf_theme_reference.md`

Applies even when:

- file exists
- file opens correctly
- content is technically present

## Key Relationships

- [Commands](commands.md) — `/client` is artifact-producing command
- [Schemas](schemas.md) — artifact builder continues after `/client` schema generation
- [Host Wrapper Spec](host.md) — wrapper dispatches `/client` to execution bridge, which hands off to builder
- [Themes](themes.md) — builder enforces PDF theme compliance

## Key Terms

- **Build Mode**: Canonical completion path; produces required file deliverables
- **Portable Mode**: Fallback when final deliverables cannot be created; produces source artifacts only
- **Build contract**: Ordered stages from context resolution through package creation
- **Blocked build stage**: Specific failure point when execution cannot continue
- **Theme compliance**: PDF visually matches one approved theme mode from reference
- **Artifact completion**: All required files successfully created with theme compliance verified
