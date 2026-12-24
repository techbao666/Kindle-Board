#!/bin/sh
# Start (or restart) background low-power daemon cleanly
eips 0 39 "Starting auto dashboard..." 2>/dev/null

# If an existing daemon is already running (e.g. paused in Active mode), stop it first
# so clicking "Start Auto Dashboard" ALWAYS refreshes immediately and enters low-power mode.
if [ -f /tmp/dashboard.lock ]; then
    OLD_PID=$(cat /tmp/dashboard.lock 2>/dev/null)
    if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
        for CHILD in $(ps -ef 2>/dev/null | awk -v p="$OLD_PID" '$3==p {print $2}'); do
            kill "$CHILD" 2>/dev/null
        done
        kill "$OLD_PID" 2>/dev/null
        sleep 1
        kill -9 "$OLD_PID" 2>/dev/null
    fi
    rm -f /tmp/dashboard.lock
fi

rm -f /mnt/us/stop_dashboard
nohup /bin/sh /mnt/us/dashboard.sh > /dev/null 2>&1 &
