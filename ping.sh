#!/bin/bash
# Skill: PING "IP" - Pings a given IP address and reports comprehensive results.

# Usage: ./ping.sh <target_ip>
# Example: ./ping.sh 8.8.8.8

if [ -z "$1" ]; then
    echo "Usage: $0 <target_ip>"
    exit 1
fi

TARGET_IP="$1"

echo "--- Starting ping test to $TARGET_IP ---"
# The standard 'ping' command is run. We capture its output for the report.
ping "$TARGET_IP"
EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
    echo ""
    echo "--- Ping Test Complete: Successful connectivity reported. ---"
elif [ $EXIT_CODE -ne 1 ]; then
    # Note: ping often returns code 1 on failure, which is expected for timeouts/unreachability.
    # We rely mostly on the output content itself for reporting.
    echo ""
    echo "--- Ping Test Complete: Check output above for detailed loss statistics. ---"
fi