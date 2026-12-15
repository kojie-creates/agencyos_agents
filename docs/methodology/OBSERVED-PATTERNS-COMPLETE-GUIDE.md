# Observed Patterns Complete Guide

**Version:** 1.0  
**Author:** AgencyOS Development Team  
**Purpose:** Consolidated patterns and checklist for preventing task looping, distraction, and tool misuse  
**Applicable to:** All LLM agents working on AgencyOS project (Qwen4, Gemma, etc.)

---

## Overview

This guide consolidates observed patterns from successful deployment operations into a concise reference. Use this as a quick-checklist before and during complex operations.

---

## Observed Patterns Table

| Pattern Name | Do This (Effective) | Don't Do This (Anti-Pattern) | Key Lesson |
|--------------|---------------------|------------------------------|------------|
| **Tool Selection by Task** | Use `read()` for file inspection, `edit()` for modifications, `bash` for system commands | Using wrong tool (e.g., bash for file reads) or multiple tools without clear purpose | Each tool has a specific strength—use the right one |
| **Sequential Task Completion** | Complete entire logical unit before moving to next task | Jumping between unrelated services/tasks mid-operation | Focus on one thing at a time until done |
| **Fail-Fast, Verify-Often** | Single operation per step with verification checkpoints | Long chained commands (A && B && C) that hide individual failures | Catch errors early; don't compound them |
| **Understand Before Editing** | Read file contents before making edits to it | Editing without knowing current state or purpose of changes | Context prevents mistakes |
| **Batch Related Operations** | Group all steps for one task together | Scattered operations across different services | Don't lose focus mid-operation |
| **Document Alongside Action** | Create guides when solving problems for first time | Just making it work without recording the why/how | Future maintenance depends on this |
| **System Command Caution** | Check current state before destructive Docker/RabbitMQ ops | Running down/build/stop without verifying what exists | Side effects require awareness |
| **Error Recovery Protocol** | STOP → READ ERROR → ISOLATE → RECOVER → VERIFY | Retry immediately or ignore error messages | Understand failure before fixing it |
| **Verification After Operations** | Check logs/health endpoints after Docker commands | Assuming success from command output alone | Verify with concrete evidence |
| **Tool Synergy Orchestration** | Read → Edit → Build → Start → Verify (sequential flow) | Random tool calls without building on each other | Tools work best together in sequence |
| **Documentation for First-Time Solutions** | Write guide after solving novel problem | Leaving solution undocumented | Others won't need to rediscover it |

---

## Pattern Checklist

Use this checklist before, during, and after operations:

### Before Operation

- [ ] Read current state of files/system involved
  - Use `read()` for file contents
  - Run `docker-compose ps` to see running services
  - Check `rabbitmqctl` commands for vhost/user states
  
- [ ] Select right tool for task type (use the table above)
  - File inspection → `read()`
  - File modification → `edit()` or `write()`
  - System commands → `bash`
  - External info → `web_search()`
  
- [ ] Plan verification step after operation
  - What will confirm success?
  - What recovery action if it fails?

### During Operation

- [ ] Complete one logical unit before moving on
  - Don't jump between unrelated services/tasks
  
- [ ] Follow sequential tool calls: Read → Edit → Build → Start → Verify
  
- [ ] Document if this is first-time solution
  - Write guide for future reference

### After Operation

- [ ] Verify success with concrete evidence
  - Check logs: `docker logs service --tail 30`
  - Health endpoint: `curl http://localhost:8087/health`
  - Service status: `docker-compose ps | grep service_name`
  
- [ ] If failed → Error Recovery Protocol
  
### Error Recovery Protocol

When something fails, follow this sequence:

1. **STOP** — Don't retry immediately
2. **READ ERROR** — Get full error message from logs
3. **ISOLATE** — Identify which step/component failed
4. **RECOVER** — Take targeted recovery action
5. **VERIFY** — Confirm recovery worked before proceeding

---

## Quick Reference Commands

| Goal | Command Pattern |
|------|-----------------|
| Check running services | `docker-compose ps` |
| Read config file | `read(path=".env")` |
| Single edit (verify after) | `edit(path="...", edits=[...])` then `read()` |
| Rebuild service | `bash(command="docker-compose build service_name")` |
| Start service | `bash(command="docker-compose up -d service_name")` |
| Check logs | `bash(command="docker logs service --tail 30")` |
| Health check | `curl http://localhost:8087/health` |
| List RabbitMQ vhosts | `bash(command="docker exec rabbitmqctl list_vhosts")` |

---

## Anti-Pattern Red Flags

Watch for these signs of problematic behavior:

- [x] Same simple command repeated 3+ times without verification → **Looping**
- [x] Jumping between unrelated services/tasks mid-operation → **Distraction**
- [x] Complex chained commands with no intermediate verification → **Hidden failures**
- [x] Modifying files without first reading current state → **Blind edits**
- [x] Assuming system operation succeeded before checking results → **Unverified success**
- [x] Multiple edits touching same file region → **Overlap errors**

---

## Green Flags (Good Behavior)

Look for these indicators of correct operation:

- [ ] Read files before editing them
- [ ] Single edit blocks, no overlaps
- [ ] Verification after each Docker/system command
- [ ] Documentation created for first-time solutions
- [ ] Error messages read before retrying
- [ ] One logical unit completed before starting next

---

## Pattern Flow Diagram

```
Task Received
    │
    ├─ Pre-Operation Checklist:
    │   ├─ Read current state (read/bash)
    │   ├─ Select right tool (read/edit/bash/search)
    │   └─ Plan verification step
    │
    ├─ Execute Single Operation
    │   └─ One logical step at a time
    │
    ├─ Post-Operation Verification
    │   ├─ Check success evidence (logs/health)
    │   ├─ If failed → Error Recovery Protocol
    │   └─ If succeeded → Complete unit before next task
    │
    └─ Document first-time solutions
```

---

## Related Documentation

| Document | Location | Purpose |
|----------|----------|---------|
| Tool-Aware Incremental Deployment | `docs/methodology/TOOL-AWARE-INCREMENTAL-DEPLOYMENT.md` | Core methodology principles |
| Observed Patterns Guide | `docs/methodology/OBSERVED-PATTERNS-GUIDE.md` | Detailed anti-patterns and recovery |
| Quick Reference Checklist | `docs/methodology/QUICK-REFERENCE-CHECKLIST.md` | Compact checklist version |
| Deployment Procedure | `docs/reports/deployment_agencyos_procedure_2026-12-13_revised.md` | Step-by-step deployment guide |
| ADR-020 Authorization Guide | `docs/reports/ADR-020_Authorization_Configuration_Guide.md` | Human-involvement config |

---

## Success Criteria

A task is considered complete when:

- [x] Service running and healthy (`docker-compose ps` shows "Up")
- [x] Logs show successful startup (no errors in recent output)
- [x] Health endpoint responds (if applicable)
- [x] Documentation created for future reference
- [x] No pending verification steps

---

**Last Updated:** December 14, 2026  
**Applicable to:** All LLM agents on AgencyOS project  
