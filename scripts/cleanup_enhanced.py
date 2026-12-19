#!/usr/bin/env python3
# AgencyOS Repo Hygiene Cleanup - Enhanced Version
# Includes PROJECT_* file organization

import os
import shutil
from pathlib import Path

print("=" * 80)
print("🚀 AgencyOS Repo Hygiene Cleanup (Enhanced)")
print("(NO DELETIONS - all files preserved)")
print("=" * 80)
print()

# Get the current working directory (repo root)
repo_root = Path.cwd()
print(f"📁 Working in: {repo_root}")
print()

# Step 1: Create enhanced archive structure
print("[1/12] Creating enhanced archive structure...")
archive_dirs = [
    "archive/backups",
    "archive/temp-docker",
    "archive/temp-builds",
    "archive/logs",
    "archive/misc",
    "archive/documentation/handover",
    "archive/documentation/deployment",
    "archive/documentation/status",
    "archive/documentation/inventory"
]

for dir_path in archive_dirs:
    full_path = repo_root / dir_path
    full_path.mkdir(parents=True, exist_ok=True)
    print(f"   ✓ Created {dir_path}")

print()

# Step 2: Move backup files
print("[2/12] Moving backup files to archive/backups/...")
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
print("[3/12] Moving Docker temp files to archive/temp-docker/...")
docker_files = ["Dockerfile_bak", "Dockerfile.ui.temp", "Dockerfile.ui.simple", "docker-compose_rabbitmq.tmp"]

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
print("[4/12] Moving build artifacts to archive/temp-builds/...")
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
print("[5/12] Moving log files to archive/logs/...")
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
print("[6/12] Moving miscellaneous items to archive/misc/...")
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
print("[7/12] Handling node_modules directory...")
node_modules_src = repo_root / "node_modules"
if node_modules_src.exists() and node_modules_src.is_dir():
    dest = repo_root / "archive/backups" / "node_modules"
    shutil.move(str(node_modules_src), str(dest))
    print(f"   ✓ node_modules/ → archive/backups/")
else:
    print(f"   ⚠️  node_modules/ not found")

print()

# Step 8: Handle __pycache__ directories
print("[8/12] Handling __pycache__ directories...")
for item in repo_root.iterdir():
    if item.is_dir() and item.name == "__pycache__":
        dest = repo_root / "archive/backups" / "__pycache__"
        shutil.move(str(item), str(dest))
        print(f"   ✓ __pycache__/ → archive/backups/")

print()

# Step 9: Move PROJECT_* handover files
print("[9/12] Organizing PROJECT_* handover files to archive/documentation/handover/...")
handover_files = [f for f in repo_root.iterdir() if f.is_file() and f.name.startswith("PROJECT_HANDOVER")]

for filename in sorted(handover_files, key=lambda x: x.name):
    src = filename
    dest = repo_root / "archive/documentation/handover" / filename.name
    shutil.move(str(src), str(dest))
    print(f"   ✓ {filename.name} → archive/documentation/handover/")

print()

# Step 10: Move PROJECT_* init files
print("[10/12] Organizing PROJECT_INIT_* files to archive/documentation/init/...")
init_dir = repo_root / "archive/documentation/init"
init_dir.mkdir(parents=True, exist_ok=True)

init_files = [f for f in repo_root.iterdir() if f.is_file() and f.name.startswith("PROJECT_INIT")]

for filename in sorted(init_files, key=lambda x: x.name):
    src = filename
    dest = init_dir / filename.name
    shutil.move(str(src), str(dest))
    print(f"   ✓ {filename.name} → archive/documentation/init/")

print()

# Step 11: Handle DEPLOYMENT_* files if they exist
print("[11/12] Organizing DEPLOYMENT_* files to archive/documentation/deployment/...")
deployment_dir = repo_root / "archive/documentation/deployment"

for item in repo_root.iterdir():
    if item.is_file() and item.name.startswith("DEPLOYMENT_"):
        dest = deployment_dir / item.name
        shutil.move(str(item), str(dest))
        print(f"   ✓ {item.name} → archive/documentation/deployment/")

print()

# Step 12: Handle SYSTEM_INVENTORY and status files
print("[12/12] Organizing inventory and status files...")
inventory_dir = repo_root / "archive/documentation/inventory"
status_dir = repo_root / "archive/documentation/status"

for item in repo_root.iterdir():
    if item.is_file() and ("INVENTORY" in item.name or "ACCURATE_CURRENT_STATE" in item.name):
        dest = inventory_dir / item.name
        shutil.move(str(item), str(dest))
        print(f"   ✓ {item.name} → archive/documentation/inventory/")

for item in repo_root.iterdir():
    if item.is_file() and item.name.startswith("STATUS_") or item.name == "STATUS.md":
        dest = status_dir / item.name
        shutil.move(str(item), str(dest))
        print(f"   ✓ {item.name} → archive/documentation/status/")

print()

# Final Summary
print("=" * 80)
print("📊 Cleanup Summary")
print("=" * 80)
print()

# List archive contents
for dir_name in archive_dirs:
    dir_path = repo_root / dir_name
    if dir_path.exists():
        files = list(dir_path.glob("*"))
        if files:
            print(f"📁 {dir_name}/ ({len(files)} items)")
            for f in sorted(files, key=lambda x: x.name):
                size = f.stat().st_size if f.exists() else 0
                print(f"   - {f.name} ({size:,} bytes)")

print()
print("✅ Cleanup complete!")
print("=" * 80)
