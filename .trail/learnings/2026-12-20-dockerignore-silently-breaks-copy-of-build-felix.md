---
title: ".dockerignore silently breaks COPY of build inputs"
author: Felix
date: 2026-12-20
branch: dev
id: l-407e8ac9
scope: repo
status: active
src: agent
touches:
  - ".dockerignore"
  - Dockerfile.ui
  - agent-skills
  - client/Dockerfile.ui
  - client/index.html
  - client/server.py
  - client/src/App.jsx
  - client/src/index.jsx
  - client/src/main.css
  - client/vite.config.ts
---

## Decided
- Docker build inputs must not be listed in .dockerignore. When requirements.txt was ignored, BuildKit failed with '"/requirements.txt": not found' (CopyIgnoredFile warning) even though the file exists in the repo.
## Watch out
- .dockerignore additions are silent: the file is excluded from the build context and a COPY fails at an unrelated step. Before adding a pattern, check every COPY line in every Dockerfile against it. Context size is not the issue (BuildKit streams on demand); the ignore list is.
