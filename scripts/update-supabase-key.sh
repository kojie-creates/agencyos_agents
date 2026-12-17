#!/bin/bash
NEW_KEY="$1"
if [ -z "$NEW_KEY" ]; then
    echo "Usage: ./scripts/update-supabase-key.sh <new-anon-key>"
    exit 1
fi

# Backup original
cp client/src/supabaseClient.js client/src/supabaseClient.js.bak

# Update with new key
sed -i "s/const supabaseKey = \"[^\"]*\";/const supabaseKey = \"$NEW_KEY\";/" client/src/supabaseClient.js

echo "✓ Updated client/src/supabaseClient.js"
cat client/src/supabaseClient.js
