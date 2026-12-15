# Artifact Builder

Canonical source of truth for the InnerLight artifact builder contract.

This file is maintained from the stable runpack builder once verified in execution.

## Promotion Rule

- the runpack builder may act as the active source of truth during live runtime development
- once verified, that builder is promoted here verbatim
- this pipeline copy becomes the repository canonical reference
- future runpacks should be generated from this file unless an intentional test branch is underway

## Authority

If multiple `artifact_builder.md` files exist:

1. active verified runpack builder during live testing
2. `pipeline/artifact_builder.md` after promotion
3. all other copies are distribution or generated copies only

Do not maintain competing logic across builder copies.
Promote verified changes into this file, then propagate outward.

---

# InnerLight — Artifact Builder

Purpose: Define the post-generation build step for artifact-producing commands.

This file does not define commands.
It defines what happens after a command has already been validated, hydrated, and resolved.

## Scope

Applies to commands that must create deliverable files rather than only returning structured chat output.

Current command in scope:

- /client

## Builder Principle

If a command schema requires named deliverable artifacts, the runtime must not stop at schema-shaped summary output.

It must continue into artifact build execution.

## Delivery Modes

`/client` supports two official delivery modes:

### Build Mode

Build Mode is the canonical completion path.

Use Build Mode when the host supports:

- file writing
- PDF rendering
- package creation
- artifact delivery or accessible staged outputs

Build Mode must produce the required deliverable files.

### Portable Mode

Portable Mode is the official fallback path when the host cannot complete one or more final delivery stages but can still generate client-facing artifact source content.

Portable Mode may be used when:

- build context resolved successfully
- artifact content generation succeeded
- final PDFs, ZIP packaging, or downloadable delivery could not complete in the current host

Portable Mode does not replace Build Mode.
It preserves artifact continuity when the host boundary interrupts the canonical build path.

## /client Build Contract

After `/client [target]` resolves build context, the runtime must execute these stages in order:

1. generate profession operating system content
2. generate reflection content
3. generate agent prompt files
4. attempt required PDF rendering
5. verify PDF theme compliance
6. write outputs into the delivery package path
7. package the delivery bundle when supported
8. return completion status only after file generation succeeds

If final delivery cannot be completed, the runtime must preserve generated client-facing source artifacts for Portable Mode.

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

Portable outputs must remain client-facing and render-ready.

Portable outputs do not satisfy final artifact completion.
They are the official fallback handoff for external rendering or packaging.

## Status Rules

Use:

- `status: executed` only when required files were successfully created and required PDF theme compliance passed
- `status: incomplete` when content is resolved but build inputs are still missing
- `status: blocked` when content generation succeeded but final file writing, PDF rendering, packaging, or theme-compliant PDF completion could not run in the current host
- `status: invalid_command` only for invalid commands

Portable Mode returns:

- `status: blocked`

because required final deliverables were not completed in the current host, even when portable artifact sources were successfully produced.

## Build Attempt Rule

For artifact-producing commands, the runtime must attempt real build execution before concluding that the host is blocked.

Do not infer host incapability from chat format alone.

A blocked response is valid only after one of the following has occurred:

1. capability probing confirms that required file-writing or PDF-rendering functions are unavailable
2. a concrete build step was invoked and failed
3. the host explicitly denied the build action

## Host Capability Probe Rule

Before returning `status: blocked`, the runtime must test the available host path for:

- file creation
- PDF rendering
- package creation

If the host exposes artifact generation, filesystem access, temporary writable storage, or attachment delivery, the builder must use that path.

Temporary or sandboxed writable storage counts as a valid file-creation path for intermediate build stages.

## Host Boundary Rule

If the host environment cannot complete final file writing, PDF rendering, or downloadable packaging, the runtime must:

1. attempt any supported intermediate file generation first
2. preserve generated client-facing source artifacts
3. stop before claiming artifact completion
4. return `status: blocked`
5. name the blocked build stage
6. report what succeeded
7. optionally return the generated artifact content inline for external build execution

If temporary or sandboxed writable storage is available, the builder should use it for staged outputs before declaring the host blocked.

## Inline Fallback Rule

When file generation is blocked by host limitations, `/client` may return:

- build summary
- profession operating system content
- reflection content
- agent prompt content

But it must clearly mark that artifacts were not written as final deliverables.

Inline content is an official Portable Mode fallback.
It is not artifact completion.

## Markdown Source Rule

The builder may use intermediate client-facing markdown sources before PDF rendering.

Supported intermediate source forms:

- long-form markdown
- short-form markdown
- prompt source files

These sources may be written as staged build artifacts in temporary or sandboxed writable storage to support rendering, review, recovery, packaging, or Portable Mode handoff.

Intermediate markdown files do not replace the required PDFs.

If staged files were written successfully but PDF rendering failed, return `status: blocked` and report that intermediate file generation succeeded while PDF rendering did not.

## Packaging Rule

All `/client` outputs must be written only inside:

`artifacts/delivered/[slug]/`

Do not write system files, workflow documents, or source documentation into the delivered package.

## Delivery Bundle Rule

After the required outputs are written inside `artifacts/delivered/[slug]/`, the runtime should package that directory into a ZIP archive for host delivery when the host supports downloadable attachments.

If the host does not support final downloadable delivery but does support temporary writable storage, the builder may still create staged package contents there before reporting the blocked stage.

Recommended handoff artifact:

- `artifacts/delivered/[slug].zip`

The ZIP is a delivery wrapper around the required outputs.
/client must not report `status: executed` unless the declared `delivery_bundle` path exists at response time.
It does not replace the requirement to generate the files inside `artifacts/delivered/[slug]/`.

If ZIP creation fails after successful PDF generation, report:

- blocked stage: delivery bundle packaging

Do not collapse that into renderer failure.

## PDF Rule

Required PDFs:

- `profession_os.pdf`
- `reflection.pdf`

PDFs must be rendered from the generated client-facing content, not from internal notes.

## PDF Theme Execution Rule

For `/client` PDF outputs, the builder must apply one approved PDF theme mode defined in:

`system/themes/pdf_theme_reference.md`

Approved theme modes are defined in that reference.

Do not use default plain-text rendering as the completion path for `/client`.

Minimum required styling behavior must satisfy one approved theme mode from the active theme reference.

## Canonical Renderer Authority Rule

For `/client`, the canonical themed PDF renderer is:

`pipeline/render_client_package.py`

Renderer availability for `/client` must be determined against this file.

If `pipeline/render_client_package.py` is present in the active runtime pack or verified execution bundle, the builder must treat the themed PDF renderer as available and attempt that renderer before returning `status: blocked`.

Do not treat themed PDF rendering as unavailable merely because multiple PDF-capable utilities exist in the repository.

The following files may exist as adjacent or supporting pipeline utilities, but they are not the primary `/client` renderer authority unless explicitly promoted:

- `pipeline/run_client_build.py`
- `pipeline/build_os.py`
- `pipeline/format_pipeline.py`

For `/client`, renderer discovery order is:

1. `pipeline/render_client_package.py`
2. explicit promoted replacement, if one has been intentionally declared
3. otherwise report renderer unavailable only after confirming the canonical renderer file is absent from the active runtime pack

If `pipeline/render_client_package.py` is present but execution fails, report the failure as a concrete renderer execution failure, not as renderer absence.

If `pipeline/render_client_package.py` is present and produces PDFs that fail the approved theme-mode visual checks, report the failure as:

- PDF theme compliance failure

Do not collapse renderer discovery, renderer execution, and theme compliance into the same failure state.

## PDF Theme Compliance Rule

A technically valid PDF is not sufficient for `/client` completion.

Before returning `status: executed`, the builder must verify that each required PDF complies with one approved theme mode defined in:

`system/themes/pdf_theme_reference.md`

Minimum compliance signals are defined by the theme reference and include:

- header present in an approved theme treatment
- footer present in an approved theme treatment
- cover-page treatment present
- section hierarchy present
- locked font stack applied
- approved color system visibly applied
- presentation clearly themed rather than plain-exported

A PDF does not need to match one single canonical appearance.
It must clearly match one approved theme mode from the theme reference.

If a PDF exists but fails these checks, the builder must treat the build as not fully complete.

Return:

- `status: blocked`

And report:

- failed stage: PDF theme compliance
- reference: `system/themes/pdf_theme_reference.md`
- expected outputs
- observed condition
- next required action

## Plain PDF Guard

Do not treat plain default PDF export, raw text dump, or minimally styled paragraph rendering as successful `/client` PDF completion.

If the output is technically a PDF but visually equivalent to an unthemed text export, it must be treated as a renderer/theme failure state against:

`system/themes/pdf_theme_reference.md`

This applies even when:

- the file exists
- the file opens correctly
