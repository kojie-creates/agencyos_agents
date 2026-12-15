# InnerLight Runpack Manifests

## Canonical manifest location
The active runpack manifests live at:

- `innerlight_v_next/distributions/manifests/`

## Packager rule
The distribution packager must read manifests from:

- `innerlight_v_next/distributions/manifests/`

This location is explicit.
It is not inferred.

## Role split
- The distribution packager owns the packaging process.
- These manifest files own what gets packaged for each host.
- Source paths are verification paths only.
- Final runpack output must be a flat single-directory package.

## Active manifests
- `gpt_runpack_v1.md`
- `claude_runpack_v1.md`
- `grok_runpack_v1.md`
