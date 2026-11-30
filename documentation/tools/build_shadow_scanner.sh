#!/usr/bin/env bash
# Build Shadow AI Discovery Scanner binary via PyInstaller.
# Usage: bash tools/build_shadow_scanner.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
DIST_DIR="$SCRIPT_DIR/distributions/portable"

echo "==> Installing pyinstaller..."
pip install pyinstaller 2>/dev/null || true

echo "==> Building shadow-scanner binary..."
cd "$SCRIPT_DIR"
pyinstaller --clean tools/shadow_scanner.spec

echo "==> Copying to distributions/portable/"
cp dist/shadow-scanner "$DIST_DIR/" 2>/dev/null || true
cp dist/shadow-scanner.exe "$DIST_DIR/" 2>/dev/null || true

echo "==> Done. Binary at:"
ls -lh "$DIST_DIR/shadow-scanner"* 2>/dev/null || echo "  (build may have failed — check dist/ for output)"
