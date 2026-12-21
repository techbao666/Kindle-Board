#!/bin/sh
# Kindle Low-Power Sync Dashboard Script (Plan A: Native powerd Suspend)
# Optimized for Kindle Paperwhite 3 (KPW3 / FW <= 5.16.2.1.1) and Kindle 5.x
# Runs on Kindle Linux (Root)

# 强制东八区北京时间（POSIX TZ 东八区为 CST-8）
export TZ="CST-8"

# 每日定点刷新时间（北京时间：每天 2 次，早上 06:00 与 晚上 18:00）
MORNING_HOUR=6
EVENING_HOUR=18
# 低电量自保阈值（%）
LOW_BATTERY_THRESHOLD=10

# 请将此地址修改为您自己部署的服务器 IP 或域名（例如：http://192.168.1.100:8085/screen.png）
SERVER_URL="http://your-server-ip:8085/screen.png"
VERSION_URL=$(echo "$SERVER_URL" | sed 's|/screen\.png.*$|/version|; s|/dashboard\.png.*$|/version|')

TMP_IMG="/tmp/dashboard.png"
VER_FILE="/tmp/dashboard.ver"
STATE_FILE="/tmp/dashboard.state"
LOG_FILE="/mnt/us/dashboard.log"
LOCK_FILE="/tmp/dashboard.lock"
ONCE_LOCK="/tmp/dashboard_once.lock"
STOP_FILE="/mnt/us/stop_dashboard"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" >> "$LOG_FILE"
    if [ "$(wc -l < "$LOG_FILE" 2>/dev/null || echo 0)" -gt 240 ]; then
        tail -n 120 "$LOG_FILE" > "$LOG_FILE.tmp" && mv "$LOG_FILE.tmp" "$LOG_FILE"
    fi
}

# 获取纯数字电量（自动去除 % 等非数字字符）
get_battery() {
    BAT=$(gasgauge-info -c 2>/dev/null | tr -dc '0-9')
    if [ -z "$BAT" ] && [ -r /sys/devices/system/yoshi_battery/yoshi_battery0/battery_capacity ]; then
        BAT=$(tr -dc '0-9' < /sys/devices/system/yoshi_battery/yoshi_battery0/battery_capacity 2>/dev/null)
    fi
    if [ -z "$BAT" ]; then
        for f in /sys/class/power_supply/*/capacity; do
            if [ -r "$f" ]; then
                BAT=$(tr -dc '0-9' < "$f" 2>/dev/null)
                [ -n "$BAT" ] && break
            fi
        done
    fi
    echo "${BAT:-100}"
}

# 彻底关闭前光（兼容冷暖双色温机型）
turn_off_backlight() {
    lipc-set-prop com.lab126.powerd flIntensity 0 2>/dev/null
    lipc-set-prop com.lab126.powerd flWarmth 0 2>/dev/null
}

# 获取 powerd 当前状态字符串（Active / Screen Saver / Ready to suspend / Suspended）
get_powerd_state() {
    powerd_test -s 2>/dev/null | awk -F': ' '/Powerd state/ {print $2; exit}'
}

# 唤醒 Wi-Fi 并等待网络就绪（最多 15 秒）
wifi_on() {
    lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null
    COUNT=0
    while [ "$COUNT" -lt 15 ]; do
        if ip route 2>/dev/null | grep -q default; then
            return 0
        fi
        CM_STATE=$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)
        if [ "$CM_STATE" = "CONNECTED" ]; then
            sleep 1
            if ip route 2>/dev/null | grep -q default; then
                return 0
            fi
        fi
        sleep 1
        COUNT=$((COUNT + 1))
    done
    return 1
}

# 关闭 Wi-Fi 并等待射频驱动真正下电释放 wakelock
wifi_off() {
    lipc-set-prop com.lab126.cmd wirelessEnable 0 2>/dev/null
    COUNT=0
    while [ "$COUNT" -lt 10 ]; do
        HAS_ROUTE=0
        ip route 2>/dev/null | grep -q default && HAS_ROUTE=1
        CM_STATE=$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)
        if [ "$HAS_ROUTE" -eq 0 ] && [ "$CM_STATE" != "CONNECTED" ] && [ "$CM_STATE" != "PENDING" ]; then
            break
        fi
        sleep 1
        COUNT=$((COUNT + 1))
    done
    # 留出 2 秒让 Wi-Fi 内核模块完成下电并释放唤醒锁
    sleep 2
}

# 单次高质量全刷（相比 eips -c + eips -g 减少一半高压刷屏耗电）
draw_screen() {
    IMG_PATH="$1"
    [ -s "$IMG_PATH" ] || return 1
    eips -f -g "$IMG_PATH" 2>/dev/null || {
        eips -c 2>/dev/null
        eips -g "$IMG_PATH" 2>/dev/null
    }
}

# 联网检查版本并按需下载图片（参数 $1=1 表示强制刷新，$2=1 表示立即绘屏）
sync_dashboard() {
    FORCE_REFRESH="${1:-0}"
    DRAW_NOW="${2:-1}"
    UPDATED=0

    turn_off_backlight

    if ! wifi_on; then
        log "Wi-Fi connection timed out, keeping current screen."
        [ "$FORCE_REFRESH" -eq 1 ] && eips 0 39 "Wi-Fi timeout. Keeping screen." 2>/dev/null
        wifi_off
        return 1
    fi

    # 1. 轻量版本检查（顺带上报 Kindle 当前电量，零额外请求；内容无变更时跳过下载和刷屏）
    CUR_BAT=$(get_battery)
    case "$VERSION_URL" in
        *\?*) REQ_VER_URL="${VERSION_URL}&bat=${CUR_BAT}" ;;
        *)    REQ_VER_URL="${VERSION_URL}?bat=${CUR_BAT}" ;;
    esac
    case "$SERVER_URL" in
        *\?*) REQ_IMG_URL="${SERVER_URL}&bat=${CUR_BAT}" ;;
        *)    REQ_IMG_URL="${SERVER_URL}?bat=${CUR_BAT}" ;;
    esac

    REMOTE_VER=""
    LOCAL_VER=""
    [ -f "$VER_FILE" ] && LOCAL_VER=$(cat "$VER_FILE" 2>/dev/null)

    if [ "$FORCE_REFRESH" -eq 0 ] && [ -s "$TMP_IMG" ] && [ "$VERSION_URL" != "$SERVER_URL" ]; then
        REMOTE_VER=$(curl -s -k --connect-timeout 6 -m 10 "$REQ_VER_URL" 2>/dev/null | tr -dc '0-9a-fA-F')
        if [ -n "$REMOTE_VER" ] && [ "${#REMOTE_VER}" -ge 8 ] && [ "${#REMOTE_VER}" -le 64 ]; then
            if [ "$REMOTE_VER" = "$LOCAL_VER" ]; then
                log "Content unchanged (ver=${REMOTE_VER}, bat=${CUR_BAT}%), skipping download and refresh."
                wifi_off
                return 2
            fi
        fi
    fi

    # 2. 下载最新图片（支持 ETag / If-None-Match，并携带实时电量）
    TMP_DOWNLOAD="/tmp/dashboard_$$.png"
    HDR_FILE="/tmp/dashboard_$$.hdr"
    if [ "$FORCE_REFRESH" -eq 0 ] && [ -n "$LOCAL_VER" ] && [ -s "$TMP_IMG" ]; then
        HTTP_CODE=$(curl -s -k --connect-timeout 8 -m 20 -H "If-None-Match: \"$LOCAL_VER\"" -D "$HDR_FILE" -w "%{http_code}" "$REQ_IMG_URL" -o "$TMP_DOWNLOAD" 2>/dev/null)
    else
        HTTP_CODE=$(curl -s -k --connect-timeout 8 -m 20 -D "$HDR_FILE" -w "%{http_code}" "$REQ_IMG_URL" -o "$TMP_DOWNLOAD" 2>/dev/null)
    fi

    if [ "$HTTP_CODE" = "304" ]; then
        log "Server returned 304 Not Modified, skipping refresh."
        rm -f "$TMP_DOWNLOAD" "$HDR_FILE"
        wifi_off
        return 2
    fi

    FILE_SIZE=$(wc -c < "$TMP_DOWNLOAD" 2>/dev/null || echo 0)
    if [ "$HTTP_CODE" = "200" ] && [ -s "$TMP_DOWNLOAD" ] && [ "$FILE_SIZE" -gt 10000 ]; then
        mv -f "$TMP_DOWNLOAD" "$TMP_IMG"
        # 从响应头或版本接口保存最新版本号
        ETAG_VER=$(awk -F': ' 'tolower($1)=="etag" {gsub(/["\r\n ]/, "", $2); print $2; exit}' "$HDR_FILE" 2>/dev/null)
        if [ -n "$ETAG_VER" ]; then
            echo "$ETAG_VER" > "$VER_FILE"
        elif [ -n "$REMOTE_VER" ]; then
            echo "$REMOTE_VER" > "$VER_FILE"
        fi
        log "Image updated (${FILE_SIZE} bytes, ver=${ETAG_VER:-$REMOTE_VER})."
        UPDATED=1
        if [ "$DRAW_NOW" -eq 1 ]; then
            draw_screen "$TMP_IMG"
        fi
    else
        log "Download invalid (HTTP=${HTTP_CODE:-err}, ${FILE_SIZE} bytes), keeping current screen."
        rm -f "$TMP_DOWNLOAD"
        [ "$FORCE_REFRESH" -eq 1 ] && eips 0 39 "Download failed. Keeping screen." 2>/dev/null
    fi

    rm -f "$HDR_FILE"
    wifi_off
    [ "$UPDATED" -eq 1 ] && return 0
    return 1
}

# 计算距离下一个定点刷新（北京时间 06:00 或 18:00）的精确休眠秒数
calc_sleep_time() {
    H=$(date '+%H' | sed 's/^0//')
    M=$(date '+%M' | sed 's/^0//')
    S=$(date '+%S' | sed 's/^0//')
    H=${H:-0}
    M=${M:-0}
    S=${S:-0}

    NOW_SEC=$((H * 3600 + M * 60 + S))
    T1=$((MORNING_HOUR * 3600))
    T2=$((EVENING_HOUR * 3600))
    DAY_SEC=86400
    # 5 分钟防抖窗口：若 RTC 提前几秒唤醒并刚刷完，直接跳过本次瞄准下一个定点
    MARGIN=300

    if [ "$NOW_SEC" -lt $((T1 - MARGIN)) ]; then
        SECS=$((T1 - NOW_SEC))
    elif [ "$NOW_SEC" -lt $((T2 - MARGIN)) ]; then
        SECS=$((T2 - NOW_SEC))
    else
        SECS=$((DAY_SEC - NOW_SEC + T1))
    fi

    [ "$SECS" -lt 300 ] && SECS=300
    echo "$SECS"
}

# 进入 Kindle 原生屏保态，并把看板画面覆盖绘制到屏保上
enter_screensaver_and_draw() {
    # 绝不锁定 preventScreenSaver，让 powerd 正常管理屏保和深度休眠
    lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null
    turn_off_backlight

    STATE=$(get_powerd_state)
    if [ "$STATE" = "Active" ]; then
        log "Transitioning from Active to Screen Saver..."
        powerd_test -p 2>/dev/null
        # 等待原生屏保画完（约 3 秒），随后用看板覆盖屏保
        COUNT=0
        while [ "$COUNT" -lt 8 ]; do
            sleep 1
            STATE=$(get_powerd_state)
            if [ "$STATE" != "Active" ]; then
                break
            fi
            COUNT=$((COUNT + 1))
        done
        sleep 2
        if [ -s "$TMP_IMG" ]; then
            draw_screen "$TMP_IMG"
        fi
    fi
}

# 通过 Kindle 原生 powerd + rtcWakeup 实现真正的硬件深度休眠
suspend_via_powerd() {
    TARGET_SLEEP="$1"
    REMAINING="$TARGET_SLEEP"
    EARLY_COUNT=0

    while [ "$REMAINING" -gt 30 ]; do
        sync
        lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null
        turn_off_backlight

        # 1. 检查当前状态；若已被用户切到 Active 则立刻让出控制权
        STATE=$(get_powerd_state)
        if [ "$STATE" = "Active" ]; then
            return 10
        fi

        # 2. 先释放之前的挂起延迟，并等待 powerd 进入 Ready to suspend
        lipc-set-prop -i com.lab126.powerd deferSuspend 1 2>/dev/null
        if [ "$STATE" = "Screen Saver" ]; then
            EV=$(lipc-wait-event -s 20 com.lab126.powerd readyToSuspend,outOfScreenSaver 2>/dev/null)
            case "$EV" in
                *outOfScreenSaver*)
                    return 10
                    ;;
            esac
        fi

        # 3. 在 Ready to suspend 阶段写入 RTC 唤醒倒计时（由 powerd 统一管理硬件挂起）
        if lipc-set-prop -i com.lab126.powerd rtcWakeup "$REMAINING" 2>/dev/null; then
            RTC_MODE="powerd_rtcWakeup"
        else
            RTC_MODE="sysfs_fallback"
            for rtc in /sys/class/rtc/rtc1 /sys/class/rtc/rtc0; do
                if [ -w "$rtc/wakealarm" ]; then
                    echo 0 > "$rtc/wakealarm" 2>/dev/null
                    echo "+$REMAINING" > "$rtc/wakealarm" 2>/dev/null
                    break
                fi
            done
        fi

        START_TS=$(date +%s)
        echo "sleeping|${RTC_MODE}|${REMAINING}|${START_TS}" > "$STATE_FILE"
        log "Entering hardware suspend for ${REMAINING}s (mode=${RTC_MODE}, bat=$(get_battery)%)."

        # 4. 阻塞等待唤醒事件（CPU 挂起期间进程被内核冻结，几乎零功耗）
        WAIT_LIMIT=$((REMAINING + 90))
        WAKE_EV=$(lipc-wait-event -s "$WAIT_LIMIT" com.lab126.powerd wakeupFromSuspend,outOfScreenSaver 2>/dev/null)
        END_TS=$(date +%s)
        ELAPSED=$((END_TS - START_TS))
        [ "$ELAPSED" -lt 0 ] && ELAPSED=0

        case "$WAKE_EV" in
            *outOfScreenSaver*)
                echo "paused_active|${ELAPSED}|${END_TS}" > "$STATE_FILE"
                log "User woke Kindle after ${ELAPSED}s (Active mode). Pausing daemon until lock..."
                return 10
                ;;
            *wakeupFromSuspend*)
                REMAINING=$((REMAINING - ELAPSED))
                # 如果被非闹钟中断提前唤醒（还剩超过 60 秒），不开 Wi-Fi 直接续睡
                if [ "$REMAINING" -gt 60 ] && [ "$EARLY_COUNT" -lt 12 ]; then
                    EARLY_COUNT=$((EARLY_COUNT + 1))
                    log "Early wakeup after ${ELAPSED}s, resuming suspend for remaining ${REMAINING}s (#${EARLY_COUNT})."
                    continue
                fi
                # 正常到点唤醒：立即向 powerd 申请 60 秒工作窗口，防止刷新中途再次挂起
                lipc-set-prop -i com.lab126.powerd deferSuspend 60 2>/dev/null
                echo "awake_rtc|${ELAPSED}|${END_TS}" > "$STATE_FILE"
                log "Woke from hardware suspend after ${ELAPSED}s (target=${TARGET_SLEEP}s, bat=$(get_battery)%)."
                return 0
                ;;
            *)
                # 超时返回（例如插着 USB 充电时 powerd 不深度挂起）
                echo "awake_timeout|${ELAPSED}|${END_TS}" > "$STATE_FILE"
                log "Wait ended after ${ELAPSED}s (target=${TARGET_SLEEP}s, likely USB/charging, bat=$(get_battery)%)."
                return 0
                ;;
        esac
    done
    return 0
}

# ==========================================================
# 单次手动刷新模式（KUAL 菜单：立即刷新一次看板）
# 刷新后自动进入原生屏保态并覆写看板，让 powerd 几秒内深度休眠（绝不留 preventScreenSaver=1 耗电！）
# ==========================================================
if [ "$1" = "once" ]; then
    if [ -f "$ONCE_LOCK" ]; then
        PID=$(cat "$ONCE_LOCK" 2>/dev/null)
        if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
            eips 0 39 "Refreshing in progress, please wait..." 2>/dev/null
            exit 0
        fi
    fi
    echo $$ > "$ONCE_LOCK"
    lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null
    eips 0 39 "Refreshing dashboard..." 2>/dev/null
    sync_dashboard 1 0
    enter_screensaver_and_draw
    rm -f "$ONCE_LOCK"
    exit 0
fi

# ==========================================================
# 后台低功耗常驻模式（Plan A：原生 powerd 深度休眠）
# ==========================================================
if [ -f "$LOCK_FILE" ]; then
    PID=$(cat "$LOCK_FILE" 2>/dev/null)
    if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
        echo "Dashboard daemon is already running (PID $PID)."
        exit 0
    fi
fi

echo $$ > "$LOCK_FILE"
rm -f "$STOP_FILE"
log "Dashboard daemon started (PID $$, schedule=${MORNING_HOUR}:00/${EVENING_HOUR}:00 CST, bat=$(get_battery)%)."

# 首次启动：确保关闭背光并立刻拉取最新画面，再切入原生屏保态覆写看板
FIRST_RUN=1

while true; do
    if [ -f "$STOP_FILE" ]; then
        log "Stop signal detected. Exiting daemon."
        lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null
        rm -f "$STOP_FILE" "$LOCK_FILE" "$STATE_FILE"
        exit 0
    fi

    # 1. 低电量保护（低于阈值则暂停联网，直接进入 6 小时超长深度休眠）
    BATTERY=$(get_battery)
    if [ "$BATTERY" -lt "$LOW_BATTERY_THRESHOLD" ] 2>/dev/null; then
        log "Battery low (${BATTERY}%). Entering 6h protective suspend."
        wifi_off
        enter_screensaver_and_draw
        eips 0 39 "Battery low (${BATTERY}%). Please recharge." 2>/dev/null
        suspend_via_powerd 21600
        RET=$?
        if [ "$RET" -eq 10 ]; then
            lipc-wait-event com.lab126.powerd goingToScreenSaver 2>/dev/null
        fi
        continue
    fi

    # 2. 首次启动立即刷新并切入屏保；之后每天 06:00 和 18:00 到点静默同步
    if [ "$FIRST_RUN" -eq 1 ]; then
        FIRST_RUN=0
        sync_dashboard 1 0
        enter_screensaver_and_draw
    else
        # 在 Screen Saver 态下原地静默同步，不唤醒 Java UI 和触摸屏
        sync_dashboard 0 1
    fi

    # 若刷新期间检测到停止信号则立刻退出
    if [ -f "$STOP_FILE" ]; then
        log "Stop signal detected before suspend. Exiting daemon."
        lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null
        rm -f "$STOP_FILE" "$LOCK_FILE" "$STATE_FILE"
        exit 0
    fi

    # 3. 计算下次唤醒时间并交由 powerd 执行硬件深度休眠
    SLEEP_TIME=$(calc_sleep_time)
    suspend_via_powerd "$SLEEP_TIME"
    SUSPEND_RET=$?

    # 4. 如果用户主动按电源键唤醒 Kindle，静默暂停，等用户再次锁屏后自动恢复看板
    if [ "$SUSPEND_RET" -eq 10 ]; then
        while true; do
            [ -f "$STOP_FILE" ] && break
            EV=$(lipc-wait-event -s 600 com.lab126.powerd goingToScreenSaver 2>/dev/null)
            case "$EV" in
                *goingToScreenSaver*)
                    log "Device locked again. Restoring dashboard on screen saver..."
                    sleep 2
                    [ -s "$TMP_IMG" ] && draw_screen "$TMP_IMG"
                    break
                    ;;
            esac
            # 如果用户没触发事件但状态已经不在 Active，也恢复接管
            CUR_STATE=$(get_powerd_state)
            if [ -n "$CUR_STATE" ] && [ "$CUR_STATE" != "Active" ]; then
                sleep 2
                [ -s "$TMP_IMG" ] && draw_screen "$TMP_IMG"
                break
            fi
        done
    fi
done
