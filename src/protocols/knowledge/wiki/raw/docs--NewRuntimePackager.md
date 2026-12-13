# Invoke Distribution Packager

Package: v1_gpt_runpack
Target host: gpt
Manifest: innerlight_v_next/distributions/manifests/gpt_runpack_v1.md

Output mode: folder + zip
Layout: flat single-directory
Proceed with packaging using the manifest at the declared location.
Do not infer files.
Do not substitute missing files.
Stop immediately on:

- missing required files
- manifest mismatch
- flat filename collisions
  Return only the Packaging Report.
