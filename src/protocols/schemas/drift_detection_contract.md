# Runtime Drift Detection Contract
# WQ-103 — Implement runtime drift detection

Authority: innerlight_v_next/canonical/schemas/
Relates to: distributions/manifests/, distributions/runpacks/, distributions/portable/

---

## Purpose

Prevent divergence between canonical source (innerlight_v_next) and distributed
runtime artifacts (runpacks, portable zips). Drift must block release.
No warning-only mode.

---

## 1. Canonical Artifact Set

The canonical artifact set is defined by the manifest files:
- `distributions/manifests/claude_runpack_v1.md`
- `distributions/manifests/gpt_runpack_v1.md`
- `distributions/manifests/grok_runpack_v1.md`

Each manifest declares the exact source paths that must be present in the
corresponding runpack. The canonical source for each declared file is
`innerlight_v_next/<declared_path>`.

The canonical artifact set is the union of all files declared across all
active manifests. A file is canonical if it appears in any active manifest.

---

## 2. Drift Definition

Drift occurs when any of the following is true for a manifest-declared file:

```
drift_conditions:
  MISSING:    file declared in manifest is absent from the runpack
  MODIFIED:   file in runpack does not match canonical source (sha256 mismatch)
  EXTRA:      file in runpack is not declared in any active manifest
              (unauthorized addition)
  STALE_ZIP:  portable zip at distributions/portable/ does not match the
              current runpack directory contents (zip built from stale state)
```

Any drift condition is a blocking drift event. Not a warning.

---

## 3. Automated Diff Check Specification

The drift detection check must:

```
drift_check_algorithm:
  for each active manifest:
    1. Parse all declared source paths from manifest
    2. For each declared path:
       a. Read canonical source: innerlight_v_next/<path>
       b. Read runpack copy: distributions/runpacks/<runpack_name>/<path>
       c. Compute sha256 of each
       d. If sha256 mismatch → DRIFT: MODIFIED, record path + expected_sha + actual_sha
       e. If runpack copy absent → DRIFT: MISSING, record path
    3. Scan runpack directory for files not in manifest → DRIFT: EXTRA, record path
    4. Compute sha256 of zip at distributions/portable/<runpack>.zip
       vs sha256 of directory tree → if mismatch → DRIFT: STALE_ZIP

  output:
    DriftReport:
      runpack:          string          # runpack name
      drift_detected:   bool
      drift_events:     DriftEvent[]
      release_blocked:  bool           # true if drift_detected=true

  DriftEvent:
    condition:          string         # MISSING | MODIFIED | EXTRA | STALE_ZIP
    path:               string         # affected file path
    expected_sha256:    string | null  # canonical source sha256 (null for EXTRA/STALE_ZIP)
    actual_sha256:      string | null  # runpack file sha256 (null for MISSING)
```

---

## 4. Release Block Rules

```
release_block_rules:
  1. If DriftReport.drift_detected = true → release_blocked = true
  2. release_blocked = true must hard-fail the release pipeline
  3. No warning-only mode — drift is a hard block, not a soft alert
  4. Release may only proceed when all DriftReports for all active manifests
     show drift_detected = false
  5. A release that bypasses a drift block is an unauthorized release
```

---

## 5. Trigger Points

Drift detection must run:
- Before every distribution packaging step (pre-package gate)
- After every runpack rebuild (post-build verification)
- On demand via `/verify` command (as a registered check)

---

## Constraints

- No warning-only mode — drift blocks release.
- No manifest inference — only declared manifest paths are checked.
- sha256 is the diff primitive — no line-level diff for release decisions.
- If violated → drift reintroduces previously fixed bugs into distributed artifacts.

---

## Authority

This document is the canonical definition for WQ-103.
Engineering must implement DriftReport generation and release block enforcement.
Distribution Packager must run drift detection before every package step.
QA must validate: MODIFIED drift is detected and blocks release; MISSING drift
is detected and blocks release; clean state passes without blocking.
