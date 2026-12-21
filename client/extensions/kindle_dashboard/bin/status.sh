#!/bin/sh
# Show status via eips
BAT=$(gasgauge-info -c 2>/dev/null | tr -dc '0-9')
[ -z "$BAT" ] && BAT=$(cat /sys/devices/system/yoshi_battery/yoshi_battery0/battery_capacity 2>/dev/null | tr -dc '0-9')
BAT="${BAT:-?}"

RUNNING="Stopped"
if [ -f /tmp/dashboard.lock ]; then
    PID=$(cat /tmp/dashboard.lock 2>/dev/null)
    if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
        RUNNING="Running(PID:$PID)"
    fi
fi

VER="none"
[ -f /tmp/dashboard.ver ] && VER=$(cat /tmp/dashboard.ver 2>/dev/null | cut -c1-8)

STATE="idle"
[ -f /tmp/dashboard.state ] && STATE=$(cut -d'|' -f1 /tmp/dashboard.state 2>/dev/null)

MSG="Board:$RUNNING | Bat:${BAT}% | Ver:${VER} | ${STATE}"
eips 0 39 "$MSG" 2>/dev/null
