#!/usr/bin/env bash
# Deploy AgencyOS Compliance Dashboard via Docker (Vite build)

set -e

IMAGE_NAME="${UI_IMAGE:-agencyos-ui}"
IMAGE_TAG="${UI_TAG:-v4.0.0}"
PORT=8090

echo "=========================================="
echo "  AgencyOS UI Deployment (Docker + Vite)"
echo "=========================================="

cd "$(dirname "$0")/.."

# Build with Vite; output lands in client/dist
echo ""
echo "[1/3] Building production bundle with Vite..."
cd client
npm run build 2>&1 | tail -3
cd ..

if [ ! -f "./client/dist/index.html" ]; then
    echo "ERROR: vite build produced no client/dist/index.html"
    exit 1
fi

echo ""
echo "[2/3] Building Docker image (Dockerfile.ui at repo root, context ./client)"
docker build -t "${IMAGE_NAME}:${IMAGE_TAG}" \
    -f ./Dockerfile.ui \
    ./client

echo ""
echo "[3/3] Stopping existing container (if any)..."
CONTAINER_EXISTS=$(docker ps -aq -f name=agencyos-ui 2>/dev/null || echo "none")
if [ "$CONTAINER_EXISTS" != "none" ]; then
    docker stop agencyos-ui || true
    docker rm agencyos-ui || true
fi

echo ""
echo "[4/4] Starting container on port ${PORT}..."
docker run -d \
    --name agencyos-ui \
    --restart unless-stopped \
    -p "${PORT}:80" \
    --memory 512m \
    --memory-swappiness=10 \
    --network innerlight_net \
    "${IMAGE_NAME}:${IMAGE_TAG}"

echo ""
echo "=========================================="
echo "  Deployment Complete!"
echo "=========================================="
echo ""
echo "Access your UI at: http://localhost:${PORT}"
echo ""
echo "Commands:"
echo "  - View logs:     docker logs -f agencyos-ui"
echo "  - Restart:       docker restart agencyos-ui"
echo "  - Stop:          docker stop agencyos-ui"
echo "  - Remove:        docker rm agencyos-ui"
echo ""
echo "=========================================="