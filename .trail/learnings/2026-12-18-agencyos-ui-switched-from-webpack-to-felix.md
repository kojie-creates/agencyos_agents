---
title: "agencyos-ui switched from webpack to Vite, Docker build fixed"
author: Felix
date: 2026-12-18
branch: main
id: l-1944920d
scope: repo
status: active
src: agent
touches:
  - ".env.example"
  - Dockerfile
  - Dockerfile.ui
  - FIXES_APPLIED.md
  - INFRA_STATUS.md
  - LESSONS_LEARNED.md
  - STATUS.md
  - build/asset-manifest.json
  - build/static/css/main.9e338a0b.css
  - build/static/css/main.9e338a0b.css.map
---

## Decided
agencyos-ui builds with Vite, not webpack/CRA. client/package.json declares react/react-dom explicitly (previously only transitive via MUI peer deps); scripts are vite / vite build / vite preview; webpack+babel devDeps removed. Build entry is client/index.html at client root. client/public/index.html moved out of public/ to client/legacy_cra_index.html because Vite copies public/ verbatim into dist and would overwrite the built index.html.

## Tried and ruled out
Dockerfile.ui used npm ci --only=production in builder: strips vite/@vitejs/plugin-react, build fails. Full npm ci required. compose built from ./client/build with dockerfile ../Dockerfile.ui; now context ./client, dockerfile ./Dockerfile.ui, host volume mount removed. scripts/deploy-ui-docker.sh fallback Dockerfile had COPY ../client/build/ paths that never resolved; replaced with -f ./Dockerfile.ui plus a client/dist/index.html existence check.

## Watch out
nginx:alpine has no www-data user/group; chown www-data:www-data fails unknown user/group. Use 101:101 (nginx user). Do not set USER nginx: master must stay root or nginx cannot open /run/nginx.pid, container exits 1. Verified: vite build emitted dist/index.html plus assets, docker build succeeded, container served 200 on port 8091 with bundled JS at 394114 bytes.
