# Tool-Aware Incremental Deployment Methodology

**Version:** 1.0  
**Author:** AgencyOS Development Team  
**Purpose:** Standard Operating Procedure for Model Operations  
**Applicable Models:** All LLM agents working on this project (including Qwen4)

---

## Executive Summary

This document codifies an effective operational methodology that prevents common issues like:
- **Task looping** — Repeating simple operations without progress
- **Distraction** — Getting sidetracked from primary objectives  
- **Over-engineering** — Adding unnecessary complexity early in development
- **Tool misuse** — Selecting inappropriate tools for specific tasks

The methodology emphasizes **understanding before acting**, **small verified steps**, and **tool selection by purpose**.

---

## Core Principles

### 1. Understand First, Act Second

**DO:**
```bash
# Read requirements BEFORE taking action
read path="src/services/authorization_engine_entry.py" limit=50

# Inspect current file state before editing
cat /path/to/file | head -20

# Map tools to task needs:
# - read/edit/write → File content operations
# - bash → System commands (Docker, RabbitMQ, etc.)
# - obsidian_write → Knowledge management
```

**DON'T:**
- Start writing code without understanding current implementation
- Make tool calls without verifying what exists first
- Assume you know the best approach before reading existing patterns

---

### 2. Build in Small Verified Steps

**Pattern for Docker Operations:**

```bash
# WRONG: Long chained commands that hide failures
docker-compose down && docker-compose build && docker-compose up -d

# RIGHT: Step-by-step with verification
docker-compose down authorization_engine --remove-orphans
docker-compose build authorization_engine  # Verify image built
docker-compose up -d authorization_engine  # Verify service started
sleep 5 && docker logs ... | grep "SUCCESS"  # Verify success before proceeding
```

**Pattern for Code Edits:**

```python
# WRONG: Multiple edits in one call when file is complex
edit(path="file.py", edits=[big_edit, another_big_edit])

# RIGHT: Single edit per logical block
edit(path="file.py", edits=[small_edit])  # Verify change worked
edit(path="file.py", edits=[next_edit])   # Continue incrementally
```

---

### 3. Tool Selection by Purpose

Use the right tool for the job — don't misuse tools or force them beyond their strengths.

| Task Category | Recommended Tools | Why |
|---------------|-------------------|-----|
| **File Reading** | `read`, `bash (cat)`, `grep` | Direct inspection of contents |
| **File Editing** | `edit` | Precise text replacement with validation |
| **New Content** | `write` | Clean creation, overwrites safely |
| **System Ops** | `bash` | Full control over Docker/RabbitMQ/system calls |
| **Knowledge Mgmt** | `obsidian_write`, `wiki_*` | Persistence and linking |
| **Web Research** | `web_search`, `fetch_content` | External information gathering |
| **Agent Delegation** | `subagent` | Offload focused sub-tasks |

**Tool Synergy Pattern:**
```python
# File operation: Read → Edit → Write → Verify
read(path="file.txt")          # Understand current state
edit(path="file.txt", edits=[...])  # Make targeted change
bash(command="cat file.txt")      # Verify change applied
```

---

### 4. Fail Fast, Verify Often

**Pattern:** One command at a time when uncertain

```bash
# WRONG: Complex pipeline that fails silently
docker-compose down && docker-compose up -d || echo "failed"

# RIGHT: Check each step individually
docker-compose ps                  # Are services running?
docker logs service-1 --tail 5    # Any errors in recent output?
curl http://localhost/health       # Health check passed?
```

**Pattern:** Don't compound errors with chained commands

```bash
# WRONG: Chain multiple operations that could each fail
docker-compose down && docker-compose build && docker-compose up -d

# RIGHT: Verify before proceeding
docker-compose down -v 2>&1 | tail -3 || true
if [ $? -eq 0 ]; then
  docker-compose build service-name
else
  echo "Failed at step: docker-compose down"
  exit 1
fi
```

---

### 5. Document Alongside Action

**DO:**
- Create guides when you create something new
- Write procedures for what was discovered during deployment
- Keep the "why" alongside the "how" in documentation

```bash
# WRONG: Just make it work, don't document
docker-compose up -d authorization_engine

# RIGHT: Document and explain
write(path="docs/methods/authorization-engine-deploy-guide.md", content="...")
```

**Pattern:** Create reference material for future maintenance

---

### 6. Tool Synergy

Treat the toolset as an orchestra, not solo instruments.

| Layer | Tools Used | Example |
|-------|-----------|---------|
| **Inspection** | `read`, `bash (ls)`, `grep` | Understand current state |
| **Modification** | `edit`, `write`, `obsidian_write` | Make targeted changes |
| **Execution** | `bash`, `docker-compose` | Run system commands |
| **Verification** | `bash (curl, docker ps)`, logs | Confirm success before proceeding |

**Complete Operation Pattern:**

```bash
# 1. INSPECT — Read current state
read(path=".env")                      # What's configured?
bash(command="docker-compose ps")      # What's running?

# 2. PLAN — Map tools to task needs
# - edit for config file changes
# - bash for Docker commands
# - write for documentation updates

# 3. ACT — Execute in small verified steps
edit(path=".env", edits=[...])         # Make targeted change
bash(command="docker-compose build service")  # Verify rebuild
bash(command="docker-compose up -d service")   # Start service

# 4. VERIFY — Confirm success
bash(command="docker logs ... --tail 5")  # Check for success messages
bash(command="curl http://localhost/health")  # Health check

# 5. DOCUMENT — Record what was done and why
write(path="docs/deployment-guide.md", content="...")
```

---

## Anti-Patterns to Avoid

### 🚫 **Task Looping**

**Symptom:** Same simple operation repeated 3+ times without progress

```bash
# WRONG: Loops on Docker commands
docker-compose up -d service1
docker-compose up -d service2  
docker-compose up -d service3
docker-compose up -d service4
# ... repeats forever

# RIGHT: Batch related operations, verify each batch
docker-compose up -d all-services  # One command for all
bash(command="docker-compose ps")   # Verify one step
```

### 🚫 **Distraction from Primary Objective**

**Symptom:** Working on tangential tasks that don't advance main goal

```bash
# WRONG: Switched focus multiple times
read(path="file1.py")  # Service A
edit(path="file2.py")  # Service B - not the target!
bash(command="docker ps service_c")  # Service C - yet another!
# Back to original task without completion

# RIGHT: Complete one task fully before starting next
read(path=".env")              # Understand configuration
edit(path=".env", edits=[...]) # Make necessary changes  
bash(command="docker-compose build auth_engine")  # Verify rebuild
bash(command="docker-compose up -d auth_engine")   # Verify running
# Now move to next task when this one is DONE
```

### 🚫 **Over-Engineering Early**

**Symptom:** Adding complexity before understanding requirements

```bash
# WRONG: Premature optimization / complex patterns
write(path="complex_config.sh", content="#!/bin/bash\n# 300-line script...\n")
# When simple tools would suffice

# RIGHT: Start with minimal viable implementation
bash(command="docker-compose ps")         # Verify current state
read(path=".env")                         # Understand requirements  
edit(path=".env", edits=[simple_change])  # Minimal targeted change
```

---

## Emergency Protocols

### If Task Loops Occur:

1. **STOP** — Cancel current operation immediately
2. **VERBIFY** — Read the last successful state
3. **SPLIT** — Break task into smaller sub-tasks
4. **EXECUTE** — Work on one sub-task at a time
5. **VERIFY** — Check success before continuing

```bash
# Example recovery pattern:
docker-compose down -v                  # Reset to last good state
read(path="file_that_needs_fixing")     # Understand current issue
edit(path="...", edits=[minimal_fix])    # Targeted change only
docker-compose up -d service            # Restart with fix
docker logs service --tail 5            # Verify it started correctly
```

### If Model Gets Distracted:

1. **GENTLY RE-ANCHOR** — Remind of primary objective
2. **SIMPLIFY** — Reduce task to minimum viable steps
3. **VERIFY PROGRESS** — Confirm each step completed before moving on

---

## Success Checklist

Before proceeding with any complex operation, verify:

- [ ] I have read the current state of files involved
- [ ] I have selected the right tool for this specific task
- [ ] My plan involves small, verifiable steps
- [ ] I know how to verify success after each step
- [ ] I understand what would constitute a failure and how to recover

---

## Related Documentation

| Document | Location | Purpose |
|----------|----------|---------|
| Deployment Procedure | `docs/reports/deployment_agencyos_procedure_2026-12-13_revised.md` | Step-by-step deployment guide |
| Authorization Config Guide | `docs/reports/ADR-020_Authorization_Configuration_Guide.md` | Human-involvement boundary config |
| ADR-020 Roadmap | `docs/reports/ADR-020_Review_and_Implementation_Roadmap.md` | Full implementation status |

---

## Version History

| Version | Date | Change |
|---------|------|--------|
| 1.0 | 2026-12-14 | Initial methodology documentation based on successful deployment operations |

---

**Last Updated:** December 14, 2026  
**Applicable to:** All LLM agents working on AgencyOS project  
**Review Frequency:** Quarterly (or after major toolset changes)
