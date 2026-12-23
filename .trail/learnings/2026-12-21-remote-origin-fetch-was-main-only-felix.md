---
title: "remote.origin.fetch was main-only, so origin/dev tracking ref silently froze"
author: Felix
date: 2026-12-21
branch: dev
id: l-6dcda38c
scope: repo
status: active
src: agent
touches:
  - agent-skills
  - requirements.txt
---

## Decided
- This repo's remote.origin.fetch was set to +refs/heads/main:refs/remotes/origin/main - only main was fetched. Local origin/dev then sat at a stale commit forever: git rev-list dev...origin/dev claimed dev was about 12 commits ahead and git merge-base --is-ancestor against origin/dev failed, while pushes (which ignore the fetch refspec) kept succeeding. Fixed with git config remote.origin.fetch "+refs/heads/*:refs/remotes/origin/*" followed by git fetch --prune; refs reconciled to 0/0.
## Tried and ruled out
- Re-pushing dev to fix the remote: unnecessary - git ls-remote origin refs/heads/dev (server truth) showed the remote was already in sync; the stale local tracking ref was the only problem.
## Watch out
- Never trust a local remote-tracking ref for remote state; git ls-remote is the server truth. A main-only fetch refspec rots every other tracking ref silently while pushes keep working - this nearly caused a false alarm that my commits were overwritten on the remote.
