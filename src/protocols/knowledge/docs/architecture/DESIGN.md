# Design System Document: The Sentinel Interface

## 1. Overview & Creative North Star
**Creative North Star: "The Observational Engine"**

This design system is not a standard dashboard; it is a high-fidelity window into the complex machinery of AI Governance. Moving away from the "SaaS-standard" flat white grids, this system embraces **The Observational Engine**—a philosophy that treats data as live, glowing filaments contained within a deep, structured void. 

We break the traditional "template" look through **Tonal Depth** and **Technical Editorialism**. By utilizing high-contrast typography scales (Space Grotesk vs. Manrope) and intentional asymmetry, we create a UI that feels like a mission-critical terminal. Elements should overlap slightly where appropriate, and deep layering replaces the need for restrictive borders, allowing the user to focus on the flow of 'Gate Chains' and 'Memory Architectures' without visual noise.

---

## 2. Colors & Surface Philosophy

The color palette is built on a foundation of deep nocturnal blues (`background: #11131d`) and technical charcoals.

### The "No-Line" Rule
**Explicit Instruction:** Designers are prohibited from using 1px solid borders to define major sections. 
Boundaries must be defined solely through:
1.  **Background Color Shifts:** Use `surface_container_low` against the `background` to define a sidebar.
2.  **Tonal Transitions:** Use `surface_container_highest` for interactive elements to make them emerge from the dark background naturally.

### Surface Hierarchy & Nesting
Treat the UI as a physical stack of semi-translucent materials.
*   **Base:** `surface_dim` (#11131d) for the primary application canvas.
*   **Level 1 (Sections):** `surface_container_low` (#191b26) for large regional containers (e.g., The AI Registry list).
*   **Level 2 (Cards):** `surface_container` (#1d1f2a) for technical cards like 'Gate Chain'.
*   **Level 3 (Interaction):** `surface_bright` (#373844) for hovered states or active inputs.

### The "Glass & Gradient" Rule
To achieve a premium, custom feel, use **Glassmorphism** for floating elements (modals, tooltips). Apply `surface_variant` at 60% opacity with a `20px` backdrop-blur. 
*   **Signature Textures:** Main CTAs (e.g., "Add Project") should use a subtle linear gradient from `primary` (#adc6ff) to `on_primary_container` (#307ff8) at a 135-degree angle. This provides a "holographic" polish that flat colors lack.

---

## 3. Typography

The typography strategy balances "Technical Precision" with "Human Readability."

*   **Display & Headlines (Space Grotesk):** Used for high-level technical labels and titles. Its geometric, slightly "monospaced" personality conveys a sense of AI-driven architecture.
*   **Body & Titles (Manrope):** A modern sans-serif that ensures high readability for complex data tables like 'Memory Architecture'.
*   **Labels (Inter):** Used for micro-data and status indicators.

**Editorial Hierarchy:** Use `display-lg` for dashboard headers to create a bold, authoritative entry point. Pair it with `label-sm` in `primary_fixed` color for metadata to create a "Technical Blueprint" aesthetic.

---

## 4. Elevation & Depth

We eschew traditional drop shadows for **Ambient Tonal Layering**.

*   **The Layering Principle:** Place a `surface_container_lowest` card inside a `surface_container_high` section to create "recessed" depth. This mimics a physical motherboard where components are etched into a surface.
*   **Ambient Shadows:** For floating elements, use a shadow with a 40px blur, 0px offset, and 6% opacity, using the `primary` color as the shadow tint. This creates a "glow" rather than a dark "weight."
*   **The "Ghost Border" Fallback:** If a separator is required for accessibility, use the `outline_variant` token at **15% opacity**. Never use 100% opaque lines.
*   **Glow Effects:** Use the `tertiary` (#ffb59c) and `primary` (#adc6ff) colors for subtle outer glows (2-4px) on status indicators to signify "Live" or "Active" states.

---

## 5. Components

### Technical Cards (Gate Chain & Observable State)
*   **Style:** No borders. Use `surface_container` background with `xl` (0.75rem) rounded corners.
*   **Header:** Use `title-sm` with a left-aligned colored accent bar (2px width) using `surface_tint`.
*   **Content:** Avoid dividers; use `body-sm` with 1.5x line height to create breathing room between data rows.

### Status Indicators (High, Low, Design, Production)
*   **Low/Design:** Use `secondary_container` with `on_secondary_container` text. Subtle and recessed.
*   **High/Production:** Use `error_container` with `on_error_container` text. Add a 4px glow using the `error` token at 20% opacity.
*   **Shapes:** Use "Pill" shapes (`full` roundedness) for statuses and "Technical Rectangles" (`sm` roundedness) for system tags.

### Structured Tables (AI Registry / Memory Architecture)
*   **Header Row:** `surface_container_low` background, no bottom border. Text in `label-md` uppercase with 0.05em letter spacing.
*   **Rows:** Alternating background shifts are forbidden. Instead, use a subtle `surface_bright` highlight on hover only.
*   **Cells:** Vertical alignment should be top-heavy to support multi-line technical strings.

### Buttons
*   **Primary:** Gradient (Primary to On-Primary-Container), `md` roundedness, `title-sm` weight.
*   **Secondary:** Ghost style. `outline` at 20% opacity for the border, `primary` text.
*   **Tertiary:** No background. `on_surface_variant` text that shifts to `primary` on hover.

---

## 6. Do's and Don'ts

### Do
*   **DO** use varying font weights to distinguish between "System Labels" (light/regular) and "User Data" (medium/bold).
*   **DO** leave ample white space (use the `xl` spacing scale) between 'Observable State' cards to allow the background depth to breathe.
*   **DO** use colored pips (small circles) next to 'Gate Chain' steps to indicate logic flow (Success/Fail/Pending).

### Don't
*   **DON'T** use pure black (#000000) or pure white (#FFFFFF). Use the provided `background` and `on_surface` tokens to maintain the sophisticated nocturnal tone.
*   **DON'T** use 1px dividers to separate list items. Use 12px or 16px of vertical padding instead.
*   **DON'T** use standard system icons. Use "Thin-Stroke" or "Technical/Duotone" icons that match the `outline` token weight.