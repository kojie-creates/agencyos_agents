#!/usr/bin/env python3
# AgencyOS Repo Hygiene Cleanup - NO DELETIONS

import os
import shutil
from pathlib import Path

print("=" * 80)
print("🚀 AgencyOS Repo Hygiene Cleanup")
print("(NO DELETIONS - all files preserved)")
print("=" * 80)
print()

# Get the current working directory (repo root)
repo_root = Path.cwd()
print(f"📁 Working in: {repo_root}")
print()

# Step 1: Create archive structure
print("[1/9] Creating archive structure...")
archive_dirs = [
    "archive/backups",
    "archive/temp-docker",
    "archive/temp-builds",
    "archive/logs",
    "archive/misc",
]

for dir_path in archive_dirs:
    full_path = repo_root / dir_path
    full_path.mkdir(parents=True, exist_ok=True)
    print(f"   ✓ Created {dir_path}")

print()

# Step 2: Move backup files
print("[2/9] Moving backup files to archive/backups/...")
backup_files = [".env.backup.20261216-153941", "docker-compose.yml.backup"]

for filename in backup_files:
    src = repo_root / filename
    if src.exists():
        dest = repo_root / "archive/backups" / filename
        shutil.move(str(src), str(dest))
        print(f"   ✓ {filename} → archive/backups/")
    else:
        print(f"   ⚠️  {filename} not found")

print()

# Step 3: Move Docker temp files
print("[3/9] Moving Docker temp files to archive/temp-docker/...")
docker_files = [
    "Dockerfile_bak",
    "Dockerfile.ui.temp",
    "Dockerfile.ui.simple",
    "docker-compose_rabbitmq.tmp",
]

for filename in docker_files:
    src = repo_root / filename
    if src.exists():
        dest = repo_root / "archive/temp-docker" / filename
        shutil.move(str(src), str(dest))
        print(f"   ✓ {filename} → archive/temp-docker/")
    else:
        print(f"   ⚠️  {filename} not found")

print()

# Step 4: Move build artifacts
print("[4/9] Moving build artifacts to archive/temp-builds/...")
build_files = ["build-output.txt", "floor_gemma.txt"]

for filename in build_files:
    src = repo_root / filename
    if src.exists():
        dest = repo_root / "archive/temp-builds" / filename
        shutil.move(str(src), str(dest))
        print(f"   ✓ {filename} → archive/temp-builds/")
    else:
        print(f"   ⚠️  {filename} not found")

print()

# Step 5: Move log files
print("[5/9] Moving log files to archive/logs/...")
log_files = ["build-ui.log"]

for filename in log_files:
    src = repo_root / filename
    if src.exists():
        dest = repo_root / "archive/logs" / filename
        shutil.move(str(src), str(dest))
        print(f"   ✓ {filename} → archive/logs/")
    else:
        print(f"   ⚠️  {filename} not found")

print()

# Step 6: Move misc items
print("[6/9] Moving miscellaneous items to archive/misc/...")
misc_files = ["C"]

for filename in misc_files:
    src = repo_root / filename
    if src.exists():
        dest = repo_root / "archive/misc" / filename
        shutil.move(str(src), str(dest))
        print(f"   ✓ {filename} → archive/misc/")
    else:
        print(f"   ⚠️  {filename} not found")

print()

# Step 7: Handle node_modules directory
print("[7/9] Handling node_modules directory...")
node_modules_src = repo_root / "node_modules"
if node_modules_src.exists() and node_modules_src.is_dir():
    dest = repo_root / "archive/backups" / "node_modules"
    shutil.move(str(node_modules_src), str(dest))
    print(f"   ✓ node_modules/ → archive/backups/")
else:
    print(f"   ⚠️  node_modules/ not found")

print()

# Step 8: Handle __pycache__ directories
print("[8/9] Handling __pycache__ directories...")
for item in repo_root.iterdir():
    if item.is_dir() and item.name == "__pycache__":
        dest = repo_root / "archive/backups" / "__pycache__"
        shutil.move(str(item), str(dest))
        print(f"   ✓ __pycache__/ → archive/backups/")

print()

# Step 9: Summary
print("[9/9] 📊 Cleanup Summary")
print("=" * 80)
print()

for dir_name in archive_dirs:
    dir_path = repo_root / dir_name
    if dir_path.exists():
        files = list(dir_path.glob("*"))
        print(f"📁 {dir_name}/ ({len(files)} items)")

print()
print("✅ Cleanup complete!")
print("=" * 80)
