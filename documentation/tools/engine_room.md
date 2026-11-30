# Engine Room — Ollama + Claude Coordinator Setup

Two windows. Claude coordinates. Ollama does the work.

---

## Step 1 — Stop any Ollama that's already running

```powershell
taskkill /IM ollama.exe /F
```

---

## Step 2 — Window 1: Start the engine room

Open a PowerShell window and run these three lines. Leave this window open the whole time.

```powershell
$env:OLLAMA_NUM_PARALLEL = "8"
$env:OLLAMA_MAX_LOADED_MODELS = "1"
$env:CUDA_VISIBLE_DEVICES = "0"
ollama serve
```

You'll see startup lines and then it sits quietly. That's correct — don't close it.

---

## Step 3 — Main window: Open Claude as coordinator

This is your Claude Code session (`claude --dangerously-skip-permissions`).
This is the only Claude instance you need. Do NOT open a second one.

---

## Step 4 — Tell Claude to process tickets

In the Claude session, type:

```
process the next batch of open tickets
```

Claude will:
1. Query Supabase for the oldest open tickets
2. Build a prompt for each one
3. Dispatch all prompts to Ollama in parallel (up to 4 at once)
4. Read the results and handle routing, attestations, and stage updates
5. Report back what was done

You don't touch anything while it works.

---

## Options you can specify

```
process the next 8 engineering-stage tickets
process only P1 tickets
process the next batch, dry run only
```

Or run the coordinator directly from PowerShell:

```powershell
# Oldest 4 open tickets (default)
python tools/coordinator.py

# Oldest 8, engineering stage only
python tools/coordinator.py --limit 8 --stage engineering

# Preview prompts without dispatching
python tools/coordinator.py --dry-run
```

---

## What each window does

| Window | Role | Command |
|--------|------|---------|
| PowerShell (Window 1) | Engine room — Ollama inference server | `ollama serve` |
| Main window | Coordinator — Claude Code session | `claude --dangerously-skip-permissions` |

The old `ollama launch claude` second window is no longer needed.
This Claude session replaced it.

---

## What changed vs before

| Before | Now |
|--------|-----|
| 4 windows — paste manually into each | 2 windows — one instruction |
| Separate Claude harness window for coordination | Main Claude window handles coordination |
| You relay results between windows | Claude reads results directly from Ollama |
| 4 model copies in memory | 1 model copy, 4 parallel slots |
| You decide which tickets next | Claude pulls oldest open tickets from Supabase |

---

## If something goes wrong

- **"connection refused"** — Window 1 isn't running; redo Step 2
- **model not found** — Run `ollama pull hf.co/bartowski/DeepSeek-Coder-V2-Lite-Instruct-GGUF:q4_K_M` in a spare window, then close it
- **out of memory** — Set `OLLAMA_NUM_PARALLEL = "2"` in Step 2
