#!/usr/bin/env bash
# AGENCYOS pre-lifecycle commit gate installer (POSIX / bash)
# REQ-3430-007
# Sentinel: # AGENCYOS-LIFECYCLE-HOOK v1
set -euo pipefail

REPO_ROOT="$(git rev-parse --show-toplevel)"
HOOK_DIR="$REPO_ROOT/.git/hooks"
HOOK_PATH="$HOOK_DIR/commit-msg"
SENTINEL='# AGENCYOS-LIFECYCLE-HOOK v1'

mkdir -p "$HOOK_DIR"

if [ -f "$HOOK_PATH" ]; then
    if grep -qF "$SENTINEL" "$HOOK_PATH"; then
        echo "AGENCYOS lifecycle hook already installed at .git/hooks/commit-msg"
        exit 0
    fi
    STAMP="$(date +%Y%m%d%H%M%S)"
    cp "$HOOK_PATH" "$HOOK_PATH.bak.$STAMP"
    echo "WARN: existing pre-commit backed up to $HOOK_PATH.bak.$STAMP" >&2
fi

cat > "$HOOK_PATH" <<EOF
#!/bin/sh
$SENTINEL
# Shim: delegates to tools/git-hooks/pre_commit_lifecycle.py
REPO_ROOT="\$(git rev-parse --show-toplevel)"
exec python "\$REPO_ROOT/tools/git-hooks/pre_commit_lifecycle.py" "\$@"
EOF

chmod +x "$HOOK_PATH"
echo "AGENCYOS lifecycle hook installed at .git/hooks/commit-msg"
