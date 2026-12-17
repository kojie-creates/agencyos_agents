#!/usr/bin/env bash
# Build AgencyOS Compliance Dashboard UI

set -e

echo "=============================================="
echo "  AgencyOS Compliance UI Builder v4.0.0"
echo "=============================================="

UI_DIR="./client"
BUILD_DIR="${UI_DIR}/build"

cd "${UI_DIR}"

echo ""
echo "[1/3] Installing dependencies..."
npm ci || npm install

echo ""
echo "[2/3] Building UI for production..."
npm run build

echo ""
echo "[3/3] Build complete!"
echo ""
echo "Output location: ${BUILD_DIR}/"
echo ""
echo "Deployment options:"
echo "  - Copy ${BUILD_DIR} to web server document root"
echo "  - Deploy to Vercel/Netlify via git push"
echo "  - Serve locally: cd ${BUILD_DIR} && python -m http.server 8080"
echo ""
echo "=============================================="
