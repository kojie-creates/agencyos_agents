# InnerLight — Grok Runpack Manifest

Status: Ready for distribution-packager
Owner: InnerLight OS
Date: 2026-03-22
Purpose: Define the Grok host shim files to include in the Grok runpack.

---

## Runpack Directory Name

```
innerlight_v_next_grok_runpack/
```

Parallel to `innerlight_v_next_gpt_runpack/` and `innerlight_v_next_claude_runpack/` in `distributions/runpacks/`.

---

## Grok Host Shim Files (include)

These are the only Grok-specific files for this runpack. Both are required.

```
runtime/
└── host_shims/
    └── grok/
        ├── grok_host_wrapper.py
        └── response_guard.py
```

Source paths:
- `runtime/host_shims/grok/grok_host_wrapper.py`
- `runtime/host_shims/grok/response_guard.py`

---

## Explicitly Excluded Files

The following files must not appear in the Grok runpack:

| File | Reason |
|---|---|
| All canonical adapter docs | Excluded per SYSTEM_LAYERS.md — adapter docs are not included in any runpack |
| `gpt_kernel_state.py` | GPT-specific, no Grok equivalent |
| `gpt_runtime_snapshot.py` | GPT-specific, no Grok equivalent |
| `gpt_runtime_append.py` | GPT-specific, no Grok equivalent |
| `gpt_artifact_handoff.py` | GPT-specific, no Grok equivalent |

Absence of GPT state files is correct behavior per the adapter degradation rule. Do not substitute or create Grok equivalents.

---

## Validation

distribution-packager must confirm before closing:

- [ ] `runtime/host_shims/grok/grok_host_wrapper.py` is present in runpack
- [ ] `runtime/host_shims/grok/response_guard.py` is present in runpack
- [ ] No canonical adapter docs are present in runpack (excluded per SYSTEM_LAYERS.md)
- [ ] No GPT state files (`gpt_kernel_state.py`, `gpt_runtime_snapshot.py`, `gpt_runtime_append.py`, `gpt_artifact_handoff.py`) are present in runpack
- [ ] No other Grok-specific files added beyond the two listed above
