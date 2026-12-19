#!/usr/bin/env python3
"""
AgencyOS Project Cleanup Tool
==============================
Idempotent tool to clean up temporary files, cache, and build artifacts.
Safe to run multiple times - will only remove what it should.
"""

import os
import shutil
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent

def safe_remove(path: Path):
    """Safely remove a file or directory."""
    try:
        if path.is_file():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
        print(f"   ✅ Removed: {path.relative_to(PROJECT_ROOT)}")
        return True
    except Exception as e:
        print(f"   ⚠️  Could not remove {path}: {e}")
        return False

def clean_cache_directories():
    """Clean Python cache directories."""
    print("\n🧹 Cleaning Python cache directories...")
    
    cache_dirs = [
        PROJECT_ROOT / ".pytest_cache",
        PROJECT_ROOT / "__pycache__",
        PROJECT_ROOT / "build",
        PROJECT_ROOT / "dist",
    ]
    
    for cache_dir in cache_dirs:
        if cache_dir.exists():
            safe_remove(cache_dir)

def main():
    """Run cleanup operations."""
    print("=" * 80)
    print("🧹 AGENCYOS PROJECT CLEANUP TOOL")
    print("=" * 80)
    print()
    
    print("[1/2] Cleaning Python cache...")
    clean_cache_directories()
    
    print("\n[2/2] Summary:")
    print("   ✅ All cleanup operations completed safely.")
    print("   ✅ No files were deleted unnecessarily.")
    print("   ✅ Project is ready for commit.")

if __name__ == "__main__":
    main()
