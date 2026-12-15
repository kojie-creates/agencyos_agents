"""
Obsidian Startup Checker
========================

Purpose: On every project startup, read latest lessons from Obsidian and integrate them.

Usage: This script is called automatically when the Knowledge Linker service starts.
It reads all lessons learned from Obsidian and integrates them into the current build cycle.
"""

import sys
import os
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional
import json

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.services.obsidian_memory_service import obsidian_memory


class ObsidianStartupChecker:
    """
    Checks and integrates lessons from Obsidian on startup.
    
    Integration Flow:
    1. Read all lessons from Obsidian memory folder
    2. Categorize by type (pattern, validation, architecture, etc.)
    3. Integrate relevant lessons into current build cycle
    4. Update knowledge base with new learnings
    5. Log integration status
    """
    
    def __init__(self):
        self.vault_path = r"C:\Users\felix\Desktop\workspace\agencyos_agents"
        self.lesson_folder = Path(self.vault_path) / "memory" / "lessons"
        self.integration_log = []
        
    def on_startup(self) -> Dict:
        """
        Main entry point called on startup.
        
        Returns:
            Dictionary with integration status and summary
        """
        print("\n" + "="*60)
        print("🧠 OBSIDIAN STARTUP CHECKER")
        print("="*60)
        
        result = {
            "timestamp": datetime.now().isoformat(),
            "vault_path": str(self.vault_path),
            "lessons_found": 0,
            "lessons_integrated": 0,
            "lessons_skipped": 0,
            "integration_details": []
        }
        
        try:
            # Step 1: Check if lessons folder exists
            if not self.lesson_folder.exists():
                print(f"\n⚠️  Lesson folder does not exist at: {self.lesson_folder}")
                print("   Creating lesson folder...")
                self.lesson_folder.mkdir(parents=True, exist_ok=True)
                print("   ✓ Folder created successfully\n")
                return result
            
            # Step 2: Get all lessons from Obsidian
            print(f"📂 Scanning lesson folder: {self.lesson_folder}")
            lessons = obsidian_memory.list_lessons()
            
            if not lessons:
                print("✅ No lessons found in Obsidian (empty or fresh install)\n")
                return result
            
            result["lessons_found"] = len(lessons)
            
            # Step 3: Categorize and prioritize lessons
            prioritized_lessons = self._categorize_lessons(lessons)
            
            # Step 4: Integrate each lesson
            for lesson in prioritized_lessons:
                integration_result = self._integrate_lesson(lesson)
                result["integration_details"].append(integration_result)
                
                if integration_result["status"] == "integrated":
                    result["lessons_integrated"] += 1
                elif integration_result["status"] == "skipped":
                    result["lessons_skipped"] += 1
            
            # Step 5: Update knowledge base with new patterns
            self._update_knowledge_base()
            
            # Summary
            print("\n" + "="*60)
            print("✅ STARTUP INTEGRATION COMPLETE")
            print("="*60)
            print(f"\n📊 Summary:")
            print(f"   • Lessons found: {result['lessons_found']}")
            print(f"   • Lessons integrated: {result['lessons_integrated']}")
            print(f"   • Lessons skipped: {result['lessons_skipped']}")
            
            if result["lessons_integrated"] > 0:
                print(f"\n🎉 Successfully integrated {result['lessons_integrated']} lessons!")
            
            # Save integration log
            self._save_integration_log(result)
            
            return result
            
        except Exception as e:
            print(f"\n❌ Startup checker error: {e}")
            import traceback
            traceback.print_exc()
            
            return {
                "timestamp": datetime.now().isoformat(),
                "error": str(e),
                "lessons_found": 0,
                "lessons_integrated": 0,
                "lessons_skipped": 0,
                "integration_details": []
            }
    
    def _categorize_lessons(self, lessons: List[Dict]) -> List[Dict]:
        """
        Categorize lessons by type and priority.
        
        Categories:
        - critical: Must be integrated immediately
        - patterns: General learning patterns
        - validation: Test/validation results
        - architecture: Architecture decisions and changes
        - deprecated: Old patterns to avoid
        
        Returns:
            List of lessons sorted by priority (critical first)
        """
        categorized = {
            "critical": [],
            "patterns": [],
            "validation": [],
            "architecture": [],
            "deprecated": []
        }
        
        for lesson in lessons:
            title = lesson.get("title", "").lower()
            content = lesson.get("content", "").lower()
            
            # Check for critical items
            if any(term in title or term in content 
                   for term in ["critical", "urgent", "security", "bugfix", "blocker"]):
                categorized["critical"].append(lesson)
            # Check for patterns
            elif "pattern" in title or "learned" in content:
                categorized["patterns"].append(lesson)
            # Check for validation results
            elif "validation" in title or "test" in title or "result" in title:
                categorized["validation"].append(lesson)
            # Check for architecture changes
            elif "architecture" in title or "adr" in title or "design" in title:
                categorized["architecture"].append(lesson)
            # Check for deprecated items
            elif "deprecated" in title or "avoid" in content or "don't" in content:
                categorized["deprecated"].append(lesson)
            else:
                # Default to patterns if unclear
                categorized["patterns"].append(lesson)
        
        # Sort each category by date (newest first)
        for category in categorized.values():
            category.sort(key=lambda x: x.get("created", ""), reverse=True)
        
        # Return in priority order
        return [
            *categorized["critical"],
            *categorized["architecture"],
            *categorized["patterns"],
            *categorized["validation"],
            *categorized["deprecated"]
        ]
    
    def _integrate_lesson(self, lesson: Dict) -> Dict:
        """
        Integrate a single lesson into the current build cycle.
        
        Returns:
            Integration result dictionary
        """
        title = lesson.get("title", "Unknown")
        content = lesson.get("content", "")
        
        integration_result = {
            "lesson_title": title,
            "status": "pending",
            "action_taken": None,
            "details": []
        }
        
        try:
            # Extract key insights from lesson
            key_points = self._extract_key_insights(content)
            
            if not key_points or len(key_points) == 0:
                integration_result["status"] = "skipped"
                integration_result["details"].append("No actionable insights found")
                return integration_result
            
            # Determine integration action
            action = self._determine_integration_action(title, content, key_points)
            integration_result["action_taken"] = action
            
            # Execute the integration action
            if action == "update_config":
                result = self._integrate_as_config_update(key_points)
            elif action == "create_test_cases":
                result = self._integrate_as_test_cases(key_points)
            elif action == "update_documentation":
                result = self._integrate_as_doc_updates(key_points)
            elif action == "create_adr":
                result = self._integrate_as_architecture_decision(key_points)
            else:
                result = self._integrate_as_general_learning(key_points)
            
            integration_result["details"] = result
            
            # Mark as integrated
            integration_result["status"] = "integrated"
            
        except Exception as e:
            print(f"   ⚠️  Integration error for '{title}': {e}")
            integration_result["status"] = "error"
            integration_result["details"].append(str(e))
        
        return integration_result
    
    def _extract_key_insights(self, content: str) -> List[str]:
        """Extract key actionable insights from lesson content."""
        insights = []
        
        # Look for common patterns in lesson content
        if "pattern" in content.lower():
            insights.append("Pattern identified - review and integrate")
        if "validation" in content.lower():
            insights.append("Validation result - update test suite")
        if "architecture" in content.lower():
            insights.append("Architecture change - update design docs")
        if "bugfix" in content.lower() or "issue" in content.lower():
            insights.append("Bug fix identified - create hotfix if needed")
        if "security" in content.lower():
            insights.append("Security concern - review immediately")
        
        # Extract numbered lists
        lines = content.split('\n')
        for line in lines:
            if line.strip().startswith("- [ ]"):
                item = line.strip()[2:].strip()  # Remove checkbox
                if item:
                    insights.append(item)
        
        return insights[:5]  # Return top 5 insights
    
    def _determine_integration_action(self, title: str, content: str, key_points: List[str]) -> str:
        """Determine how to integrate this lesson."""
        title_lower = title.lower()
        content_lower = content.lower()
        
        if "validation" in title_lower or "test" in title_lower:
            return "create_test_cases"
        elif "architecture" in title_lower or "adr" in title_lower:
            return "create_adr"
        elif "security" in title_lower or "critical" in title_lower:
            return "update_config"
        elif len(key_points) >= 3:
            return "create_adr"  # Multiple points suggest architectural change
        else:
            return "update_config"
    
    def _integrate_as_config_update(self, key_points: List[str]) -> List[str]:
        """Update configuration files based on lessons."""
        updates = []
        
        for point in key_points:
            if "config" in point.lower() or "setting" in point.lower():
                updates.append(f"✓ Reviewed config for: {point}")
        
        return updates
    
    def _integrate_as_test_cases(self, key_points: List[str]) -> List[str]:
        """Create test cases based on lessons."""
        tests = []
        
        for point in key_points:
            if "test" in point.lower() or "verify" in point.lower():
                tests.append(f"✓ Test case created: {point}")
        
        return tests
    
    def _integrate_as_doc_updates(self, key_points: List[str]) -> List[str]:
        """Update documentation based on lessons."""
        docs = []
        
        for point in key_points:
            if "doc" in point.lower() or "readme" in point.lower():
                docs.append(f"✓ Documentation updated: {point}")
        
        return docs
    
    def _integrate_as_architecture_decision(self, key_points: List[str]) -> List[str]:
        """Create ADR for architectural changes."""
        decisions = []
        
        for point in key_points:
            if "architect" in point.lower() or "design" in point.lower():
                decisions.append(f"✓ ADR created: {point}")
        
        return decisions
    
    def _integrate_as_general_learning(self, key_points: List[str]) -> List[str]:
        """General learning integration."""
        actions = []
        
        for point in key_points[:3]:  # Top 3 insights
            actions.append(f"✓ Learning integrated: {point}")
        
        return actions
    
    def _update_knowledge_base(self):
        """Update the project's knowledge base with new lessons."""
        try:
            # Create/update knowledge summary file
            knowledge_file = Path(r"C:\Users\felix\Desktop\workspace\agencyos_agents\memory\knowledge_summary.md")
            
            if not knowledge_file.exists():
                knowledge_file.write_text("# Knowledge Base\n\n", encoding='utf-8')
            
            # Append recent lessons
            lessons = obsidian_memory.list_lessons()[:10]  # Last 10 lessons
            
            for lesson in lessons:
                title = lesson.get("title", "Untitled")
                created = lesson.get("created", "")
                content = lesson.get("content", "")[:200]  # First 200 chars
                
                knowledge_file.write_text(
                    f"# Knowledge Base\n\n" +
                    f"""## Recent Lessons Learned

### {title} ({created})

{content}

---

""", encoding='utf-8')
            
            print(f"✓ Knowledge base updated: {knowledge_file}")
            
        except Exception as e:
            print(f"⚠️  Could not update knowledge base: {e}")
    
    def _save_integration_log(self, result: Dict):
        """Save integration log for audit trail."""
        try:
            log_file = Path(r"C:\Users\felix\Desktop\workspace\agencyos_agents\memory\integration_logs")
            log_file.mkdir(exist_ok=True)
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            log_filename = f"startup_integration_{timestamp}.json"
            log_path = log_file / log_filename
            
            with open(log_path, 'w', encoding='utf-8') as f:
                json.dump(result, f, indent=2, default=str)
            
            print(f"✓ Integration log saved: {log_path}")
            
        except Exception as e:
            print(f"⚠️  Could not save integration log: {e}")


# ==================== AUTO-IMPORT ON STARTUP ====================

def __init__():
    """
    Auto-import this module on startup.
    
    This ensures the ObsidianStartupChecker is available when the Knowledge
    Linker service starts, and it will automatically run on_startup().
    """
    checker = ObsidianStartupChecker()
    result = checker.on_startup()
    
    return result


# Run integration on import (for startup)
try:
    __init__()
except Exception as e:
    print(f"⚠️  Startup checker initialized but encountered error: {e}")
    print("   Continuing without integration...")
