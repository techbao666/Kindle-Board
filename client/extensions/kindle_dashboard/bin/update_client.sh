#!/bin/sh
# OTA update Kindle dashboard scripts over Wi-Fi (no USB cable needed!)

DASH_SH="/mnt/us/dashboard.sh"
LOG_FILE="/mnt/us/dashboard.log"
TMP_ZIP="/tmp/kindle-files-ota.zip"
TMP_DIR="/tmp/kindle-ota-extract"

eips 0 39 "OTA: Stopping daemon & enabling Wi-Fi..." 2>/dev/null

# 1. Stop running daemon first
/bin/sh /mnt/us/extensions/kindle_dashboard/bin/stop_daemon.sh 2>/dev/null

# 2. Extract base URL from current dashboard.sh
SERVER_URL=$(awk -F'"' '/^SERVER_URL="/ {print $2; exit}' "$DASH_SH" 2>/dev/null)
ZIP_URL=$(echo "$SERVER_URL" | sed 's|/screen\.png.*$|/kindle-files.zip|; s|/dashboard\.png.*$|/kindle-files.zip|')
if [ -z "$ZIP_URL" ] || [ "$ZIP_URL" = "$SERVER_URL" ] || echo "$ZIP_URL" | grep -q 'your-server-ip'; then
    eips 0 39 "OTA Failed: configure SERVER_URL first." 2>/dev/null
    exit 1
fi

# 3. Enable Wi-Fi and wait up to 15s
lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null
COUNT=0
CONNECTED=0
while [ "$COUNT" -lt 15 ]; do
    if ip route 2>/dev/null | grep -q default; then
        CONNECTED=1
        break
    fi
    sleep 1
    COUNT=$((COUNT + 1))
done

if [ "$CONNECTED" -ne 1 ]; then
    eips 0 39 "OTA Failed: Wi-Fi timeout." 2>/dev/null
    lipc-set-prop com.lab126.cmd wirelessEnable 0 2>/dev/null
    exit 1
fi

# 4. Download zip package
eips 0 39 "OTA: Downloading latest scripts..." 2>/dev/null
rm -f "$TMP_ZIP"
rm -rf "$TMP_DIR"
HTTP_CODE=$(curl -s -k --connect-timeout 8 -m 25 -w "%{http_code}" "$ZIP_URL" -o "$TMP_ZIP" 2>/dev/null)
ZIP_SIZE=$(wc -c < "$TMP_ZIP" 2>/dev/null || echo 0)

if [ "$HTTP_CODE" != "200" ] || [ "$ZIP_SIZE" -lt 1000 ]; then
    eips 0 39 "OTA Failed: HTTP=${HTTP_CODE:-err} (${ZIP_SIZE}B)" 2>/dev/null
    rm -f "$TMP_ZIP"
    lipc-set-prop com.lab126.cmd wirelessEnable 0 2>/dev/null
    exit 1
fi

# 5. Extract to staging dir and verify dashboard.sh before overwriting
mkdir -p "$TMP_DIR"
if ! unzip -o -q "$TMP_ZIP" -d "$TMP_DIR" 2>/dev/null; then
    eips 0 39 "OTA Failed: unzip error." 2>/dev/null
    rm -rf "$TMP_ZIP" "$TMP_DIR"
    lipc-set-prop com.lab126.cmd wirelessEnable 0 2>/dev/null
    exit 1
fi

if [ ! -s "$TMP_DIR/dashboard.sh" ]; then
    eips 0 39 "OTA Failed: invalid package." 2>/dev/null
    rm -rf "$TMP_ZIP" "$TMP_DIR"
    lipc-set-prop com.lab126.cmd wirelessEnable 0 2>/dev/null
    exit 1
fi

# Backup old script and preserve custom SERVER_URL if downloaded template still has placeholder
cp -f "$DASH_SH" /mnt/us/dashboard.sh.bak 2>/dev/null
if grep -q 'your-server-ip' "$TMP_DIR/dashboard.sh" 2>/dev/null && [ -n "$SERVER_URL" ]; then
    sed "s|http://your-server-ip:8085/screen.png|$SERVER_URL|g" "$TMP_DIR/dashboard.sh" > "$TMP_DIR/dashboard.sh.new"
    mv -f "$TMP_DIR/dashboard.sh.new" "$TMP_DIR/dashboard.sh"
fi

cp -f "$TMP_DIR/dashboard.sh" "$DASH_SH"
if [ -d "$TMP_DIR/extensions/kindle_dashboard" ]; then
    cp -rf "$TMP_DIR/extensions/kindle_dashboard" /mnt/us/extensions/
fi
sync

rm -rf "$TMP_ZIP" "$TMP_DIR"
lipc-set-prop com.lab126.cmd wirelessEnable 0 2>/dev/null
echo "[$(date '+%Y-%m-%d %H:%M:%S')] OTA update completed from $ZIP_URL ($ZIP_SIZE bytes)." >> "$LOG_FILE"
eips 0 39 "OTA Success! Please start dashboard." 2>/dev/null
