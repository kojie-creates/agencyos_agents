#!/usr/bin/env bash
# Deploy AgencyOS Compliance Dashboard via Docker

set -e

IMAGE_NAME="${UI_IMAGE:-agencyos-ui}"
IMAGE_TAG="${UI_TAG:-v4.0.0}"
PORT=8090

echo "=========================================="
echo "  AgencyOS UI Deployment (Docker)"
echo "=========================================="

cd "$(dirname "$0")/.."

# Check if new build exists, rebuild if needed
if [ ! -f "./client/build/index.html" ]; then
    echo "[PRE-REQUISITE] Building CRA production bundle..."
    cd client
    npm run build 2>&1 | tail -3
    cd ..
fi

echo ""
echo "[1/3] Using Dockerfile.ui from client/"
if [ ! -f "client/Dockerfile.ui" ]; then
    echo "      (creating default nginx Dockerfile)"
    cat > client/Dockerfile.ui << 'DOCKERFILE_EOF'
FROM nginx:alpine
WORKDIR /usr/share/nginx/html
COPY ../client/build/static/* .
COPY ../client/build/index.html .
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
DOCKERFILE_EOF
else
    echo "      (using existing Dockerfile.ui)"
fi

echo ""
echo "[2/3] Building Docker image..."
cd client
docker build -t "${IMAGE_NAME}:${IMAGE_TAG}" \
    -f ../Dockerfile.ui \
    .
cd ..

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

