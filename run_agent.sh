#!/bin/bash
# Daily job hunt agent runner
# Called by launchd every morning at 8:00 AM

set -e

DIR="/Users/shailendrasingh/job-agent/job-hunt-agent"
LOG="$DIR/agent.log"
PYTHON="$DIR/venv/bin/python3"

cd "$DIR"

echo "" >> "$LOG"
echo "========================================" >> "$LOG"
echo "Cron run: $(date)" >> "$LOG"
echo "========================================" >> "$LOG"

"$PYTHON" agent.py >> "$LOG" 2>&1

echo "Cron run complete: $(date)" >> "$LOG"
