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

# agent.py already logs to agent.log via its rotating file handler;
# capture only uncaught output separately to avoid duplicate lines.
# caffeinate keeps the Mac awake for the whole run (-u forces full wake from
# the launchd DarkWake; -s only holds on AC, -i covers battery idle sleep).
# The watchdog kills the run after 45 min so a hung scrape can never wedge launchd.
MAX_RUNTIME=2700

/usr/bin/caffeinate -imsu "$PYTHON" agent.py >> "$DIR/cron.log" 2>&1 &
AGENT_PID=$!
( sleep "$MAX_RUNTIME" && kill "$AGENT_PID" 2>/dev/null && echo "WATCHDOG: killed run after ${MAX_RUNTIME}s: $(date)" >> "$LOG" ) &
WATCHDOG_PID=$!

set +e
wait "$AGENT_PID"
STATUS=$?
set -e
kill "$WATCHDOG_PID" 2>/dev/null || true

echo "Cron run complete (exit $STATUS): $(date)" >> "$LOG"
exit "$STATUS"
