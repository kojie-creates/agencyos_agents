---
title: pika 1.5.2 thread-safe queue_declare returns frame.Method envelope - unwrap .method
author: Felix
date: 2026-12-21
branch: dev
id: l-2955c38f
scope: repo
status: active
src: agent
touches:
  - ".dockerignore"
  - Dockerfile.ui
  - agent-skills
  - client/Dockerfile.ui
  - client/index.html
  - client/nginx.conf
  - client/server.py
  - client/src/App.jsx
  - client/src/index.jsx
  - client/src/main.css
---

## Decided
- pika 1.5.2 thread_safe_connection.Channel.queue_declare() returns a frame.Method ENVELOPE (frame.py: class Method(Frame, Generic)), not the parsed spec frame. The Queue.DeclareOk with message_count/consumer_count is at .method (frame.py:95 self.method = method). Correct stats access: ok.method.message_count / ok.method.consumer_count.
- Root cause of the "'Method' object has no attribute 'message_count'" bug in message_bus_ui_service.py get_queue_stats: code accessed ok.message_count on the envelope. Fixed 2026-12-20 with hasattr fallback: method = ok.method if hasattr(ok, 'method') else ok.
## Tried and ruled out
- Prior-session learning l-718be493 recorded DeclareOk as carrying message_count on "the stock API surface" - true for stock BlockingChannel, but the thread-safe channel's _blocking_rpc (thread_safe_connection.py:1087) delivers the frame envelope to callbacks, so .method unwrapping is required here.
## Watch out
- The hasattr fallback keeps the code compatible with stock pika (where the callback receives the spec frame directly). Runtime re-verification pending: Docker daemon was hung (nothing on :2375/:2376) when the fix landed.
