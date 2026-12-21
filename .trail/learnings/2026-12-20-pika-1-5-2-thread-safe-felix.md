---
title: pika 1.5.2 thread_safe_connection API differs from stock pika
author: Felix
date: 2026-12-20
branch: dev
id: l-718be493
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
- The container's pika 1.5.2 thread_safe_connection.Connection connects inside __init__ (is_open True immediately after); there is no connect() method, and is_open/is_closed are properties (not callable). Use connection.channel() for the thread-safe Channel. BlockingChannel.__init__ takes (channel_impl, connection) - two args.
## Watch out
- This pika build's basic_get uses auto_ack= (not stock pika's no_ack=) and returns a 3-tuple (method, properties, body). Recall of the stock-pika API produces TypeError/ValueError here.
