# Quick-Reference Checklist for LLM Agents

**Purpose:** Prevent task looping, distraction, and tool misuse during deployment operations  
**Applicable to:** All LLM models (Qwen4, Gemma, etc.) working on AgencyOS project  

---

## 🎯 Before Each Operation

### ✅ Verify Current State
- [ ] Have I read the current state of files involved? (`read(path="...")`)
- [ ] Do I know what's currently running in Docker? (`docker-compose ps`)
- [ ] What permissions exist for this vhost? (`rabbitmqctl list_permissions -p agencyos`)

### ✅ Select Right Tool for Task
| Task Type | Use This Tool | Don't Use This Tool |
|-----------|---------------|---------------------|
| Read file content | `read()` | `bash cat` (unless host filesystem) |
| Edit existing file | `edit()` with single edit blocks | Multiple overlapping edits |
| Create new content | `write()` | Modifying existing files |
| System commands (Docker/RabbitMQ) | `bash` | Other tools |
| Web research | `web_search()` | Making assumptions without sources |

### ✅ Plan Before Acting
- [ ] What single operation will advance this task?
- [ ] How will I verify success after this operation?
- [ ] What recovery step if it fails?

---

## 🔄 During Multi-Step Operations

### ✅ Complete One Logical Unit Before Moving On

**Example: Configure Authorization Engine**
```bash
# Step 1: Understand requirements
read(path=".env.authorization_engine")

# Step 2: Apply changes (single operation)
edit(path=".env", edits=[merge_config])

# Step 3: Rebuild (verify before continuing)
bash(command="docker-compose build authorization_engine")
verify_output() { if ! grep -q "Built" <<< "$(docker-compose build ...)" ; then echo "Build failed"; exit 1; fi }

# Step 4: Start service (verify startup)
bash(command="docker-compose up -d authorization_engine")
bash(command="docker logs auth_engine --tail 5 | grep 'SUCCESS'")

# ✅ NOT DONE YET — don't jump to next task until this is complete!
```

### ❌ DON'T Switch Between Tasks Mid-Operation
```bash
# WRONG: Jumping between unrelated services
read(path=".env.authorization_engine")   # Task A
edit(path="src/services/runner.py")      # Task B - lost focus!
bash(command="docker ps service_c")      # Task C - yet another!
# ... back to original task without completion
```

---

## 🛠️ System Commands Checklist (Docker/RabbitMQ)

### ✅ Before Any Destructive Operation
- [ ] Read command documentation / understand side effects
- [ ] Check current state first (`docker-compose ps`, `rabbitmqctl list_vhosts`)
- [ ] Know what will be lost/reset before executing

### ✅ Example: Down Before Build
```bash
# ❌ WRONG: Blind destructive operation
docker-compose down -v && docker-compose build service

# ✅ CORRECT: Verify and understand first
docker-compose ps                                      # What's running?
read(path="src/services/service_entry.py")             # Understand dependencies
if grep -q "exited" $(docker-compose ps | grep service) 2>/dev/null; then
    echo "Service not running, safe to rebuild"
else
    echo "Service already healthy, no need to rebuild"
fi
docker-compose build service                           # Only if needed
```

---

## 📋 Verification Pattern Template

```bash
# After any operation, verify success before proceeding:

OPERATION="docker-compose up -d service_name"  # or whatever you did

# Run operation
$OPERATION

# Check it started (not just command output)
sleep 5 && docker logs service_name --tail 5 | grep "SUCCESS\|started\|ready"

# Health check if endpoint exists
curl http://localhost:8087/health 2>/dev/null || true

# Verify in ps output  
docker-compose ps | grep service_name | grep -q "Up" && echo "✓ Service running"
```

---

## 🚨 Error Recovery Protocol

### When Something Fails:

1. **STOP** — Don't retry immediately
2. **READ ERROR** — Get full error message from logs
3. **ISOLATE** — Identify which step failed
4. **RECOVER** — Take targeted recovery action
5. **VERIFY** — Confirm recovery worked

```bash
# Example: Authorization engine not starting

docker-compose up -d auth_engine      # Fails
echo "=== STOP & READ ERROR ==="       # Don't retry yet!
docker logs auth_engine --tail 20     # Read error specifically for this service
bash(command="grep 'error|Error' /var/log/auth.log")  # Search logs

# Now you understand the failure, take recovery action
# ... targeted fix ...
```

---

## 📝 Documentation Pattern

### Create Documentation When You Solve Something New:

```bash
# After solving a problem for first time:
write(path="docs/methodology/problem-pattern.md", content="# Problem: X\nSolution: Y")
edit(path="deployment_procedure.md", edits=[add_step_for_future_maintenance])
```

**Why:** Future you (or another model) won't need to rediscover the solution.

---

## 🎯 Quick Decision Flowchart

```
Task received?
  │
  ├─ What files need inspection? → read(path="...")
  ├─ What system operation needed? → bash(command="...")
  ├─ Do I have external info? → web_search(query="...")
  └─ Creating knowledge artifact? → write(path="...", content="...")

Before each tool call:
  │
  ├─ Read current state if modifying (read)
  ├─ Plan single operation that advances task
  ├─ Know verification step after
  └─ Document if this is first-time solution

After tool call completes:
  │
  ├─ Verify success with appropriate check (logs/health/ps)
  ├─ If failed → error recovery protocol
  ├─ If succeeded → complete logical unit before moving on
  └─ If documentation needed → write guide for future reference
```

---

## ⚠️ Anti-Patterns to Watch For

### Red Flags:
- [ ] Same simple command repeated 3+ times without verification
- [ ] Jumping between unrelated services/tasks mid-operation
- [ ] Complex chained commands with no intermediate verification
- [ ] Modifying files without first reading their current state
- [ ] Assuming system operation succeeded before checking results
- [ ] Multiple edits touching same file region

### Green Flags:
- [ ] Read files before editing them
- [ ] Single edit blocks, no overlaps
- [ ] Verification after each Docker/system command
- [ ] Documentation created for first-time solutions
- [ ] Error messages read before retrying
- [ ] One logical unit completed before starting next

---

## 📋 Quick Command Reference

| Goal | Command Pattern |
|------|----------------|
| Check running services | `docker-compose ps` |
| Read config file | `read(path=".env")` or `bash(command="cat .env")` |
| Single edit with verification | `edit(path="...", edits=[...])` then `read(path="...")` |
| Rebuild service | `bash(command="docker-compose build service_name")` |
| Start service | `bash(command="docker-compose up -d service_name")` |
| Check service logs | `bash(command="docker logs service_name --tail 30")` |
| Health check | `curl http://localhost:8087/health` |
| Check RabbitMQ vhosts | `bash(command="docker exec rabbitmqctl list_vhosts")` |
| List RabbitMQ users | `bash(command="docker exec rabbitmqctl list_users")` |

---

## 🚀 Success Checklist (End of Task)

Before considering a task "done":

- [ ] Service running and healthy (`docker-compose ps` shows "Up")
- [ ] Logs show successful startup (no errors in recent output)
- [ ] Health endpoint responds (if applicable)
- [ ] Documentation created for future reference
- [ ] No pending verification steps

---

**Last Updated:** December 14, 2026  
**Applicable to:** All LLM agents on AgencyOS project  
