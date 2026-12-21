#!/bin/sh
# Signal dashboard daemon to stop cleanly
touch /mnt/us/stop_dashboard
lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null

if [ -f /tmp/dashboard.lock ]; then
    PID=$(cat /tmp/dashboard.lock 2>/dev/null)
    if [ -n "$PID" ]; then
        # 先终止该守护进程下的 lipc-wait-event 等子进程，避免残留
        for CHILD in $(ps -ef 2>/dev/null | awk -v p="$PID" '$3==p {print $2}'); do
            kill "$CHILD" 2>/dev/null
        done
        kill "$PID" 2>/dev/null
        sleep 1
        kill -9 "$PID" 2>/dev/null
    fi
    rm -f /tmp/dashboard.lock
fi

rm -f /tmp/dashboard.state
eips 0 39 "Dashboard daemon stopped." 2>/dev/null
