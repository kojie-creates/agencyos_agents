# Observed Patterns Guide

**Version:** 1.0  
**Author:** AgencyOS Development Team  
**Purpose:** Document effective patterns and anti-patterns observed during deployment operations  
**Applicable Models:** All LLM agents working on this project

---

## Effective Patterns (Do This)

### Pattern 1: Tool Selection by Task Type

**Observation:** Each tool excels at specific tasks. Using the right tool reduces errors.

```bash
# ✅ CORRECT: Read before editing
read(path=".env")                              # Understand current state
edit(path=".env", edits=[...])                 # Then make targeted change
verify(bash(command="cat .env | grep APPROVERS"))  # Confirm change worked

# ❌ WRONG: Edit without understanding
edit(path=".env", edits=[change])              # Risk of breaking existing config
```

**Key Insight:** Never edit a file you haven't recently read to understand its context.

---

### Pattern 2: Verification Before Progression

**Observation:** Docker operations are destructive and irreversible. Always verify before continuing.

```bash
# ✅ CORRECT: Step-by-step with verification
docker-compose down -v                         # Step 1: Clean state (verify no containers running)
docker-compose build service                   # Step 2: Build (verify image built)
docker-compose up -d service                   # Step 3: Start (verify health in logs)

# ❌ WRONG: Chain multiple destructive operations without verification
docker-compose down && docker-compose build && docker-compose up -d
```

**Key Insight:** One operation, one verification. Don't compound errors with chained commands.

---

### Pattern 3: Batch Related Operations

**Observation:** Scattered operations lead to distraction and context switching.

```bash
# ✅ CORRECT: Complete entire task before moving on
# Task: Configure authorization engine
read(path=".env.authorization_engine")         # Inspect all settings
edit(path=".env.authorization_engine", edits=[...])  # Make needed changes
bash(command="docker-compose build auth")      # Rebuild image once
bash(command="docker-compose up -d auth")      # Start service once
verify(bash(command="docker logs ... --tail 5"))   # Check all relevant logs together

# ❌ WRONG: Switch between unrelated tasks
read(path=".env.authorization_engine")
edit(path="src/services/runner.py")            # Unrelated task!
bash(command="docker ps")                      # Checking progress on different service
# Lost the thread of what you were originally working on
```

**Key Insight:** Complete one logical unit before starting another. Don't jump between services or tasks.

---

### Pattern 4: Document Alongside Action

**Observation:** Knowledge created during deployment is valuable for future maintenance.

```bash
# ✅ CORRECT: Create documentation as you solve problems
write(path="docs/deployment-guide.md", content="...")      # Record what was done
edit(path="deployment_agencyos_procedure.md", edits=[...]) # Update procedures with lessons learned

# ❌ WRONG: Just make it work without recording
docker-compose up -d service  # But how do I restart this next week?
```

**Key Insight:** Every operational decision deserves documentation for future maintainability.

---

### Pattern 5: Fail Fast, Recover Gracefully

**Observation:** Long chained commands hide individual failures and make recovery difficult.

```bash
# ✅ CORRECT: Isolate failure points
docker-compose ps                            # Check what's actually running
docker logs service-name --tail 20           # Read error output specifically for this service
grep "error|Error" "$LOG_FILE"               # Search logs directly without assuming state

# ❌ WRONG: Complex pipelines that obscure failures
docker-compose down && docker-compose build && docker-compose up || echo "something went wrong"
```

**Key Insight:** When something fails, isolate which step failed before trying to recover.

---

### Pattern 6: Understand Before Acting on System Commands

**Observation:** System commands (Docker, RabbitMQ) have side effects. Understanding prevents data loss.

```bash
# ✅ CORRECT: Read command documentation and verify impact first
bash(command="docker exec rabbitmqctl list_vhosts")        # Check what exists before modifying
read(path="./scripts/deploy-agencyos-system.sh")           # Review script before running it
verify(bash(command="docker exec rabbitmqctl list_users"))   # Know who exists before adding users

# ❌ WRONG: Run destructive commands without checking current state
bash(command="docker-compose down -v --remove-orphans")     # Could wipe production data!
```

**Key Insight:** System operations require understanding of current state before execution.

---

## Anti-Patterns to Avoid (Don't Do This)

### Anti-Pattern 1: Premature Optimization

**Symptom:** Adding complexity before understanding requirements.

```bash
# ❌ AVOID: Complex scripts for simple tasks
write(path="complex_config.sh", content="#!/bin/bash\n# 300 lines...\n")

# ✅ ALTERNATIVE: Use simple tools first
read(path=".env")                     # Simple inspection
grep "^APPROVERS=" .env               # Simple query
cat .env | head -10                  # Simple preview
```

---

### Anti-Pattern 2: Overlapping File Edits

**Symptom:** Multiple edits affecting same region of file.

```bash
# ❌ AVOID: Two edits touching same lines
edit(path="file.py", edits=[
    {"oldText": "line1\nline2", "newText": "modified_line1"},
    {"oldText": "line2\nline3", "newText": "modified_line3"}  # Overlaps line2!
])

# ✅ ALTERNATIVE: Merge overlapping regions into single edit
edit(path="file.py", edits=[
    {"oldText": "line1\nline2\nline3", "newText": "modified_line1\nmodified_line3"}
])
```

---

### Anti-Pattern 3: Assumed Context in Chained Operations

**Symptom:** Assuming previous operation succeeded before starting next.

```bash
# ❌ AVOID: Assume down() worked before building
docker-compose down && docker-compose build auth_engine  # What if down failed?

# ✅ ALTERNATIVE: Verify each step independently
docker-compose ps                                       # Check current state
if grep -q "exited" $(docker-compose ps | grep auth); then
    echo "Need to restart first"
fi
docker-compose down auth_engine                         # Only when needed
docker-compose build auth_engine                        # Then build
```

---

### Anti-Pattern 4: Ignoring Tool Capabilities

**Symptom:** Using bash for file operations or read for system commands.

```bash
# ❌ AVOID: Using wrong tool for task
bash(command="cat src/services/authorization_entry.py | head -30")  # Should use read()
read(path="/var/log/docker.log")                                    # Can't access host files from tools.read()

# ✅ ALTERNATIVE: Use appropriate tools for each domain
read(path="src/services/authorization_entry.py")                     # LLM tool for text files
bash(command="docker logs auth_engine --tail 30")                    # bash for system operations
```

---

### Anti-Pattern 5: Multiple Tool Calls Without Strategy

**Symptom:** Sequential tool calls that don't build on each other.

```bash
# ❌ AVOID: Independent calls without coordination
read(path="file1.py")
edit(path="file2.py", edits=[change1])
web_search(query="python best practices")
bash(command="docker ps")  # Checking different service?
write(path="file3.md", content="...")

# ✅ ALTERNATIVE: Sequential, dependent calls
read(path=".env.authorization_engine")              # Step 1: Understand what needs changing
edit(path=".env", edits=[merge_auth_config])        # Step 2: Apply changes based on reading
bash(command="docker-compose build auth_engine")    # Step 3: Rebuild with new config
bash(command="docker-compose up -d auth_engine")    # Step 4: Start service
verify(bash(command="docker logs ..."))             # Step 5: Verify result
```

---

## Decision Framework for Tool Selection

When facing a task, ask:

1. **Is this a file content operation?** → Use `read`, `edit`, `write`
2. **Is this a system command (Docker/RabbitMQ)?** → Use `bash`
3. **Do I need external information?** → Use `web_search` or `fetch_content`
4. **Am I creating knowledge artifacts?** → Use `obsidian_write` or `wiki_*`
5. **Should I delegate sub-tasks?** → Use `subagent`

**Tool Synergy Pattern:**
```
Read files (read/bash) → Understand context
Edit content (edit/write) → Make changes  
Run system ops (bash/docker-compose) → Execute commands
Verify results (bash/logs/ps) → Confirm success
Document outcomes (write/wiki) → Record learnings
```

---

## Error Recovery Patterns

### Pattern A: Read Error Message Before Retry

```bash
# ✅ CORRECT: Understand error context before retrying
docker-compose up -d service1                 # Fails
bash(command="docker logs service1 --tail 20")  # Read specific error
read(path="src/services/service_entry.py")     # Check related code
edit(path="...", edits=[fix])                  # Targeted fix based on error reading

# ❌ WRONG: Retry without understanding
docker-compose up -d service1                 # Just retrying blindly
```

### Pattern B: Verify Health Before Assuming Success

```bash
# ✅ CORRECT: Explicit verification after operations
docker-compose build auth_engine              # Build completes, but was it successful?
bash(command="docker images | grep auth")     # Check if image actually built
docker-compose up -d auth_engine              # Start service
bash(command="docker logs auth --tail 5")     # Verify startup message

# ❌ WRONG: Assume success from command output alone
```

---

## Checklist for Complex Operations

Before executing complex multi-step operations, verify:

- [ ] I've read the current state of files involved
- [ ] I understand what each operation will do (side effects)
- [ ] Each step can be verified independently  
- [ ] I have a recovery plan if something fails
- [ ] I'll document the operation and its purpose
- [ ] I'm not chaining operations that could compound errors

---

## Related Documentation

| Document | Location | Purpose |
|----------|----------|---------|
| Tool-Aware Incremental Deployment | `docs/methodology/TOOL-AWARE-INCREMENTAL-DEPLOYMENT.md` | Core methodology principles |
| Authorization Config Guide | `docs/reports/ADR-020_Authorization_Configuration_Guide.md` | Human-involvement config |
| Deployment Procedure | `docs/reports/deployment_agencyos_procedure_2026-12-13_revised.md` | Step-by-step guide |

---

**Last Updated:** December 14, 2026  
**Applicable to:** All LLM agents working on AgencyOS project  
**Review Frequency:** Quarterly or after major toolset changes
