# 🧠 Obsidian REST API Configuration Guide

**Purpose:** Enable bi-directional sync between AgencyOS Knowledge Linker and Obsidian as persistent memory platform.

---

## 📋 Overview

This configuration enables the **Hybrid Approach** for Obsidian integration:
- ✅ **Direct File Sync** - Always available, no dependencies
- ⚡ **REST API Integration** - Optional, enables advanced operations
- 🔄 **Automatic Backup** - Lessons stored in both locations

---

## 🔧 Step 1: Install REST API Plugin in Obsidian

### Prerequisites
- Obsidian v1.4+ installed
- Community Plugins enabled

### Installation Steps

1. **Open Obsidian Settings**
   - Go to `Settings → Community Plugins`
   
2. **Enable Developer Mode**
   - Toggle switch on the right of "Developer Mode"
   
3. **Install REST API Plugin**
   - Click **"Browse"** tab
   - Search for: `REST API`
   - Find **"Obsidian REST API"** by `davidthebuilder`
   - Click **"Install"** then **"Enable"**

4. **Configure Plugin Settings**
   - Click gear icon ⚙️ next to "Obsidian REST API"
   - Click **"Open Settings"**
   
   Configure these settings:
   ```
   Port: 3000 (default)
   Password: (optional but recommended)
   Vaults to expose: Select your vault (e.g., AgencyOS_Agents)
   Enable CORS: true (for cross-origin requests)
   ```

5. **Save and Restart**
   - Click "Apply Changes"
   - Restart Obsidian for API to start

---

## 🔐 Step 2: Configure API URL in Environment Variables

Add to your `.env` file:

```bash
# Obsidian REST API Configuration
OBSIDIAN_API_URL=http://localhost:3000/
OBSIDIAN_VAULT_PATH=C:\Users\felix\Desktop\workspace\agencyos_agents
```

---

## 📁 Step 3: Verify Integration

### Test Direct File Access (Works Without REST API)

The service will automatically read/write lesson files to:
```
C:\Users\felix\Desktop\workspace\agencyos_agents\memory\lessons\
```

Example lesson file structure:
```
memory/lessons/
├── 2026-12-XX_lesson_title.md          # Timestamped with metadata
├── 2026-12-XX_validation_result.md     # Validation lessons
└── ...                                  # All lessons learned
```

### Test REST API Access (When Plugin is Enabled)

Open browser to: `http://localhost:3000/`

You should see the Obsidian REST API dashboard. If password is set, enter it first.

---

## 🚀 Step 4: Using the Integration

### For Knowledge Linker Service:

```python
from src.services.obsidian_memory_service import obsidian_memory

# Save a lesson learned
lesson = {
    "title": "Learned Pattern: Atomic Message Processing",
    "content": """When processing messages, always use atomic operations with transactional state tracking.
    
Key observations:
- Use SHA256 hashing for message integrity verification
- Implement fail-closed governance (deny by default)
- Track processing state in EvidenceStore before committing changes
- Handle exceptions with proper retry logic and DLQ routing
""",
    "context": "Processing transactional messages through EvidenceStore"
}

filename = obsidian_memory.learn_lesson(lesson)
print(f"Lesson saved to: {filename}")

# Retrieve all lessons on startup
lessons = obsidian_memory.get_all_lessons()
for lesson in lessons:
    print(f"\n=== {lesson['title']} ===")
    print(lesson['content'][:500])  # First 500 chars
```

---

## 📊 Hybrid Sync Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  Knowledge Linker Service                │
│        ┌──────────────────────────────────────┐         │
│        │ Learns from data → Creates lessons  │         │
│        └──────────────────────────────────────┘         │
│                              ↕ (sync)                      │
│        ┌──────────────────────────────────────┐         │
│  ┌─────▼────────────────────────────────────┐ │         │
│  │   Obsidian Memory Service (Hybrid)      │ │         │
│  │                                         │ │         │
│  │  • Direct File Sync (Primary Storage)  │ │         │
│  │    → Always available, no dependencies │ │         │
│  │                                         │ │         │
│  │  • REST API Sync (Optional)            │ │         │
│  │    → Requires plugin, enables features │ │         │
│  └───────────────────────────────────────┘ │         │
│                              ↕ (REST API)   │         │
│        ┌──────────────────────────────────────┐         │
│  │              Obsidian Vault               │ │         │
│  │  • Community Plugins                      │ │         │
│  │  • REST API Plugin (optional)             │ │         │
│  │  • Lessons stored in memory/lessons/      │ │         │
│  └──────────────────────────────────────────┘         │
└─────────────────────────────────────────────────────────┘

Legend:
- Direct File Sync: Always works, reads/writes .md files directly
- REST API Sync: Optional enhancement, requires plugin enabled
- Both methods write to same location for redundancy
```

---

## 🛠️ Step 5: Testing the Integration

### Test Direct File Operations:

```python
from src.services.obsidian_memory_service import obsidian_memory

# List existing lessons
lessons = obsidian_memory.list_lessons()
print(f"Found {len(lessons)} lessons")

# Create a test lesson
test_lesson = {
    "title": "Test Lesson - Integration Check",
    "content": "This is a test lesson to verify the integration is working correctly.",
    "context": "Integration testing"
}

result = obsidian_memory.learn_lesson(test_lesson)
print(f"Created: {result}")

# Verify it was created
all_lessons = obsidian_memory.get_all_lessons()
print(f"Total lessons after test: {len(all_lessons)}")
```

### Test REST API Operations (if plugin enabled):

```python
from src.services.obsidian_memory_service import obsidian_memory_rest

# Create via REST API
rest_result = obsidian_memory_rest.create_note_rest(
    filename="test_api_creation.md",
    content="# Test API Creation\n\nThis was created via REST API."
)

print(f"REST API creation: {rest_result}")
```

---

## 🔍 Step 6: Monitoring & Maintenance

### Check Service Status

```python
from src.services.obsidian_memory_service import obsidian_memory, obsidian_memory_rest

# File-based operations always work
file_count = len(obsidian_memory.list_lessons())
print(f"File storage: {file_count} lessons")

# REST API availability check (if enabled)
try:
    if obsidian_memory_rest.rest_api_url:
        sample = obsidian_memory_rest.read_note_rest("test_api_creation.md")
        print(f"REST API status: {'Working' if sample else 'Not available'}")
except Exception as e:
    print(f"REST API error (expected if plugin not enabled): {e}")
```

### Clean Up Old Lessons

```python
# Remove lessons older than 30 days
from datetime import datetime, timedelta

cutoff_date = datetime.now() - timedelta(days=30)
lessons_to_remove = []

for lesson in obsidian_memory.list_lessons():
    created_str = lesson.get("created", "")
    if created_str:
        try:
            created_date = datetime.fromisoformat(created_str.replace("Z", "+00:00").replace("+00:00", ""))
            if created_date < cutoff_date:
                lessons_to_remove.append(lesson["filename"])
        except:
            pass  # Skip files with unparseable dates

for filename in lessons_to_remove:
    obsidian_memory.delete_lesson(filename)
    print(f"Removed old lesson: {filename}")
```

---

## 📈 Step 7: Advanced Usage Patterns

### Pattern 1: On Startup - Read All Lessons

```python
def on_startup():
    """Called when Knowledge Linker starts up."""
    lessons = obsidian_memory.get_all_lessons()
    
    for lesson in lessons:
        print(f"\n📚 Processing: {lesson['title']}")
        # Integrate lesson into current build cycle
        integrate_lesson(lesson)

def integrate_lesson(lesson):
    """Integrate a lesson into the current build."""
    # Update configuration files if needed
    # Create test cases based on lessons
    # Update documentation
    
    print(f"  ✓ Integrated: {lesson['title']}")
```

### Pattern 2: After Learning - Save Lessons

```python
def after_learning(pattern, details):
    """Called when a learning pattern is discovered."""
    
    lesson = {
        "title": f"Pattern: {pattern}",
        "content": f"""
## Discovery Context
{details.get('context', 'N/A')}

## Pattern Details
- **Name:** {pattern}
- **Frequency:** {details.get('frequency', 'Multiple')}
- **Impact:** {details.get('impact', 'Medium')}

## Implementation Notes
{details.get('notes', '')}

## Recommended Actions
- [ ] Review configuration files
- [ ] Update integration tests
- [ ] Document in ADR if architectural change needed
- [ ] Consider performance implications
        """,
        "context": details.get('context', 'Learning event')
    }
    
    return obsidian_memory.learn_lesson(lesson)
```

### Pattern 3: Validation Results

```python
def save_validation_result(validation_data):
    """Save validation or audit results."""
    
    result = {
        "title": f"Validation: {validation_data.get('test_name', 'Unknown')}",
        "content": f"""## Test: {validation_data.get('test_name')}

### Results
- **Passed:** {validation_data.get('passed', False)}
- **Duration:** {validation_data.get('duration', 'N/A')}
- **Errors:** {len(validation_data.get('errors', []))}

### Key Findings
{chr(10).join(f"- {finding}" for finding in validation_data.get('findings', []))}

### Recommendations
{chr(10).join(f"- [ ] {rec}" for rec in validation_data.get('recommendations', []))}
        """,
        "context": f"Validation run at {datetime.now().isoformat()}"
    }
    
    return obsidian_memory.learn_lesson(result)
```

---

## 🚨 Troubleshooting

### Issue: REST API Not Responding

**Solution:** Ensure Obsidian is running with REST API plugin enabled.
```bash
# Check if Obsidian process is running
tasklist | findstr obsidian

# Check if port 3000 is in use
netstat -ano | findstr :3000
```

### Issue: File Operations Fail

**Solution:** Check file permissions
```powershell
# Verify vault path is accessible
Test-Path "C:\Users\felix\Desktop\workspace\agencyos_agents"

# Check write permissions
Get-Acl "C:\Users\felix\Desktop\workspace\agencyos_agents" | Format-List
```

### Issue: Lessons Not Appearing on Startup

**Solution:** Verify lesson folder exists and has files
```powershell
Get-ChildItem "C:\Users\felix\Desktop\workspace\agencyos_agents\memory\lessons" | 
    Select-Object Name, LastWriteTime, Length
```

---

## 📚 Next Steps

1. ✅ Install REST API plugin in Obsidian (optional but recommended)
2. ✅ Configure environment variables
3. ✅ Test file-based operations
4. ✅ Test REST API operations (if enabled)
5. ✅ Integrate with Knowledge Linker service
6. ✅ Set up monitoring and cleanup routines

---

**Last Updated:** 2026-12-12  
**Integration Status:** Ready for Production  
**Hybrid Approach:** Active (File Sync + Optional REST API)
