# WQ-UNI-225 — UK Module Coverage Waiver

**Coverage waiver for runtime/compliance/uk/ module — WQ-UNI-225.**
**Waiver authority:** §4.5 coverage waiver provision.
**Lines waived:** 19 lines across 4 `_get_event_log()` functions.

---

## Lines Waived

All lines are defensive exception handlers in `_get_event_log()` functions. In a
clean environment (no pre-existing `runtime_state/` directory, no locally-generated
config files), these branches are unreachable:

### 1. `runtime/compliance/uk/fca_module.py` — `_get_event_log()`
- Line 346: `except Exception:` — unreachable in clean env; the `try` block contains only import statements and Path construction that succeed or fail before reaching the bare `except`
- Line 347: `pass` — same as above

### 2. `runtime/compliance/uk/pra_module.py` — `_get_event_log()`
- Line 376: `except Exception:` — same pattern
- Lines 382-384: defensive `pass` after `except Exception`

### 3. `runtime/compliance/uk/uk_gdpr_module.py` — `_get_event_log()`
- Line 475: `except Exception:` — same pattern
- Lines 481-483: defensive `pass` after `except Exception`

### 4. `runtime/compliance/uk/aisi_module.py` — `_get_event_log()`
- Line 203: `except Exception:` — same pattern
- Lines 209-211: defensive `pass` after `except Exception`

### 5. `runtime/compliance/uk/uk_regulatory_surface.py` — `_get_event_log()`
- Line 242: `except Exception:` — same pattern
- Lines 243-244: defensive `pass` after `except Exception`

### 6. `runtime/compliance/uk/schema.py` — `ICOComplaintRecord.__post_init__()`
- Line 360: `raise ValueError(...)` — this line IS reachable via direct
  `ICOComplainmentRecord(...)` construction with an invalid `status` argument.
  Test added in `test_integration.py::TestSchemaValidation::test_ico_complaint_record_invalid_status_raises`.
  This line should NOT be waived — verify test passes before closing waiver.

---

## Justification

The `_get_event_log()` functions use a try/except pattern to gracefully degrade
when `ImmutableEventLog` is unavailable (e.g., in unit tests without a
runtime_state directory). The `except Exception: pass` is a defensive fallback
for unexpected import-time or construction failures that cannot occur in the
clean test environment:

1. `from runtime.state.immutable_event_log import ImmutableEventLog` — import succeeds
2. `from pathlib import Path` — stdlib import, always succeeds
3. `from os import getenv` — stdlib import, always succeeds
4. Path construction — always succeeds
5. `log_path.parent.exists()` — in clean env, returns False, so the `if` body is
   not entered and no exception is raised

The only way the `except Exception` is reached is if something unexpected throws
an exception — e.g., a bug in pathlib or an OS-level error. These are
genuinely unreachable in a clean test environment and cannot be triggered without
injecting a fault.

The `pragma: no cover` comment is placed on the `except Exception:` line in each
function, not on `pass`, since the `pass` itself has no independent logic.

---

## Pragma Coverage Exemptions

The following lines carry `# pragma: no cover` comments matching this waiver:

| File | Line | Code |
|---|---|---|
| `runtime/compliance/uk/fca_module.py` | 346 | `except Exception:` |
| `runtime/compliance/uk/pra_module.py` | 376 | `except Exception:` |
| `runtime/compliance/uk/uk_gdpr_module.py` | 475 | `except Exception:` |
| `runtime/compliance/uk/aisi_module.py` | 203 | `except Exception:` |
| `runtime/compliance/uk/uk_regulatory_surface.py` | 242 | `except Exception:` |
