"""
Obsidian Memory Service - Hybrid Sync Implementation
====================================================

Purpose: Bridge AgencyOS Knowledge Linker with Obsidian as persistent memory.
Approach: Hybrid (Direct File Sync + REST API)

Architecture:
┌─────────────────────────────────────────────────────────────┐
│                    AgencyOS System                          │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ Knowledge Linker Service                              │   │
│  │ - Learns from data                                     │   │
│  │ - Creates lessons learned                              │   │
│  │ - Reads lessons on startup                             │   │
│  └──────────────────────────────────────────────────────┘   │
│                        ↕ (sync)                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ Obsidian Memory Service (Hybrid)                      │   │
│  │  • File Sync: Direct .md file operations              │   │
│  │  • REST API: HTTP-based note operations               │   │
│  └──────────────────────────────────────────────────────┘   │
│                        ↕ (REST API)                           │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ Obsidian Vault (Community Plugins + REST API Plugin)  │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘

Lessons Learned Storage Structure:
  memory/lessons/
    ├── 2026-12-XX_lesson_title.md
    ├── 2026-12-XX_validation_result.md
    └── ...
"""

import json
import os
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any
import requests


class ObsidianMemoryService:
    """Hybrid Obsidian Memory Service - Direct File + REST API"""
    
    def __init__(self, vault_path: str, rest_api_url: Optional[str] = None):
        """
        Initialize the service.
        
        Args:
            vault_path: Path to Obsidian vault (for file-based operations)
            rest_api_url: Optional REST API URL (http://localhost:3000/)
        """
        self.vault_path = Path(vault_path).resolve()
        self.rest_api_url = rest_api_url
        self.lesson_folder = self.vault_path / "memory" / "lessons"
        self._ensure_directories()
        
    def _ensure_directories(self):
        """Create necessary directories if they don't exist."""
        self.lesson_folder.mkdir(parents=True, exist_ok=True)
        
    # ==================== DIRECT FILE SYNC METHODS ====================
    
    def read_lesson(self, filename: str) -> Optional[str]:
        """Read a lesson file directly from disk."""
        file_path = self.lesson_folder / filename
        if file_path.exists():
            return file_path.read_text(encoding='utf-8')
        return None
    
    def write_lesson(self, filename: str, content: str) -> bool:
        """Write a lesson file with metadata and versioning."""
        try:
            # Generate unique identifier from filename (remove .md extension)
            base_name = Path(filename).stem
            timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
            
            # Create versioned filename
            versioned_name = f"{timestamp}_{base_name}.md"
            file_path = self.lesson_folder / versioned_name
            
            # Write with metadata header
            metadata = {
                "title": base_name,
                "created": datetime.now().isoformat(),
                "version": "1.0",
                "source": "Knowledge Linker Service"
            }
            
            full_content = f"# Metadata\n{json.dumps(metadata, indent=2)}\n\n" + content
            file_path.write_text(full_content, encoding='utf-8')
            
            # Also keep a copy with original filename if it doesn't exist
            if not (self.lesson_folder / filename).exists():
                (self.lesson_folder / filename).write_text(full_content, encoding='utf-8')
            
            return True
        except Exception as e:
            print(f"Error writing lesson {filename}: {e}")
            return False
    
    def list_lessons(self) -> list:
        """List all lesson files."""
        if not self.lesson_folder.exists():
            return []
        
        lessons = []
        for file in sorted(self.lesson_folder.glob("*.md")):
            content = file.read_text(encoding='utf-8')
            # Extract metadata from first 50 lines
            lines = content.split('\n')[:50]
            if '# Metadata' in '\n'.join(lines):
                try:
                    start_idx = '\n'.join(lines).index('# Metadata')
                    metadata_str = '\n'.join(lines[start_idx:])
                    metadata = json.loads(metadata_str)
                    lessons.append({
                        "filename": file.name,
                        "title": metadata.get("title", ""),
                        "created": metadata.get("created", ""),
                        "version": metadata.get("version", "")
                    })
                except:
                    # Skip files without parseable metadata
                    pass
            else:
                # Legacy file without metadata header
                lessons.append({
                    "filename": file.name,
                    "title": Path(file.name).stem.split('_')[0] if '_' in file.name else file.name,
                    "created": "",
                    "version": ""
                })
        return lessons
    
    def delete_lesson(self, filename: str) -> bool:
        """Delete a lesson file (with confirmation for important files)."""
        # Don't allow deleting core onboarding docs
        if "onboarding" in str(filename).lower():
            raise PermissionError("Cannot delete onboarding documentation")
            
        file_path = self.lesson_folder / filename
        if file_path.exists():
            try:
                file_path.unlink()
                return True
            except Exception as e:
                print(f"Error deleting lesson {filename}: {e}")
                return False
        return False
    
    # ==================== REST API METHODS (when Obsidian REST API is running) ====================
    
    def _api_call(self, endpoint: str, method: str = "GET", data: Optional[Dict] = None) -> Optional[Dict]:
        """Make API call to Obsidian REST API."""
        if not self.rest_api_url:
            return None
            
        url = f"{self.rest_api_url}{endpoint}"
        
        try:
            if method == "GET":
                response = requests.get(url, timeout=10)
            elif method == "POST":
                response = requests.post(url, json=data, timeout=10)
            else:
                return None
                
            if response.status_code == 200 or response.status_code == 201:
                return response.json()
            return None
        except Exception as e:
            print(f"REST API call failed: {e}")
            return None
    
    def create_note_rest(self, filename: str, content: str) -> Optional[Dict]:
        """Create a note via REST API."""
        if not self.rest_api_url:
            return None
            
        data = {
            "content": content,
            "aliases": [filename.replace(".md", "")]
        }
        
        result = self._api_call(f"vault/{self.vault_path.name}/create", "POST", data)
        return result
    
    def update_note_rest(self, filename: str, content: str) -> Optional[Dict]:
        """Update a note via REST API."""
        if not self.rest_api_url:
            return None
            
        # Read existing file to get current state
        existing = self.read_lesson(filename)
        
        if existing and "filename" in filename.lower():
            result = self._api_call(f"vault/{self.vault_path.name}/edit", "POST", {
                "path": f"{self.vault_path.name}/{filename}",
                "content": content,
                "cursor": -1  # Replace all
            })
        else:
            # Create new note
            result = self._api_call(f"vault/{self.vault_path.name}/create", "POST", {
                "path": f"{filename}",
                "content": content
            })
            
        return result
    
    def read_note_rest(self, filename: str) -> Optional[str]:
        """Read a note via REST API."""
        if not self.rest_api_url:
            return None
            
        # Try to read from file system first (faster), then fall back to API
        file_content = self.read_lesson(filename)
        if file_content:
            return file_content
            
        result = self._api_call(f"vault/{self.vault_path.name}/files", "GET")
        if result and isinstance(result, list):
            for note in result:
                if filename.replace(".md", "") == note.get("path"):
                    return note.get("content", "")
        return None
    
    # ==================== KNOwLEDGE LINKER INTEGRATION METHODS ====================
    
    def learn_lesson(self, lesson_data: Dict[str, Any]) -> str:
        """
        Save a lesson learned from the Knowledge Linker.
        
        Args:
            lesson_data: Dictionary containing lesson information
            
        Returns:
            The filename where the lesson was saved
        """
        title = lesson_data.get("title", "Untitled Lesson")
        content = lesson_data.get("content", "")
        context = lesson_data.get("context", "")
        
        # Format as markdown lesson
        formatted_content = f"""## Learning Event

**Title:** {title}
**Date:** {datetime.now().strftime("%Y-%m-%d %H:%M")}
**Context:** {context}

---

{content}

---

## Key Takeaways

- [ ] {content.split('\n')[0] if content else 'Review full lesson'}
- [ ] Understand implications for future builds
- [ ] Note patterns or anti-patterns discovered

## Integration Notes

This lesson should be integrated into the next build cycle by:
1. Reviewing the core learning
2. Updating relevant configuration files
3. Creating test cases if applicable
4. Documenting any architectural changes needed

---

*Automatically saved by Knowledge Linker Service*"""
        
        # Generate a descriptive filename
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        safe_title = "".join(c for c in title.replace(" ", "_").replace("/", "_") if c.isalnum() or c == "_")
        filename = f"{timestamp}_{safe_title}.md"
        
        # Save to file system (primary storage)
        success = self.write_lesson(filename, formatted_content)
        
        # Optionally sync to REST API if available
        if self.rest_api_url and success:
            try:
                # Read the saved content
                saved_content = self.read_lesson(filename)
                if saved_content:
                    self.update_note_rest(filename, saved_content)
            except:
                pass  # REST API sync is optional
        
        return filename
    
    def get_all_lessons(self) -> list:
        """Get all lessons for Knowledge Linker to review on startup."""
        lessons = self.list_lessons()
        
        # Convert to detailed lesson objects
        detailed_lessons = []
        for lesson in lessons:
            content = self.read_lesson(lesson["filename"])
            if content:
                detailed_lessons.append({
                    "title": lesson["title"],
                    "filename": lesson["filename"],
                    "created": lesson["created"],
                    "content": content,
                    "version": lesson["version"]
                })
        
        return detailed_lessons
    
    def get_lesson(self, filename: str) -> Optional[Dict]:
        """Get a specific lesson for Knowledge Linker."""
        content = self.read_lesson(filename)
        if content:
            return {
                "title": Path(filename).stem.replace(".md", ""),
                "filename": filename,
                "content": content
            }
        return None


# ==================== SERVICE INSTANCES ====================

# Primary instance using direct file sync (always available)
obsidian_memory = ObsidianMemoryService(
    vault_path=r"C:\Users\felix\Desktop\workspace\agencyos_agents",
    rest_api_url=None  # Set to "http://localhost:3000/" when REST API plugin is enabled
)

# Alternative instance using REST API (optional, for advanced users)
try:
    import os
    obsidian_memory_rest = ObsidianMemoryService(
        vault_path=r"C:\Users\felix\Desktop\workspace\agencyos_agents",
        rest_api_url=os.getenv("OBSIDIAN_API_URL", "http://localhost:3000/")
    )
except ImportError:
    pass
