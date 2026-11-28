#!/bin/bash
# Fetch the network key and the gateway token from Hermes and write the firmware's secrets.h
# files. Nothing secret is printed. Run again any time; your WiFi lines are kept.
set -euo pipefail
cd "$(dirname "$0")"
HOST="${HERMES_HOST:-justin@192.168.4.11}"
# shellcheck disable=SC2086
HDR="$(ssh -o BatchMode=yes ${HERMES_SSH_OPTS:-} "$HOST" 'python3 ~/.hermes/scripts/microclimate.py firmware-secrets')"
KEY_LINE="$(printf '%s\n' "$HDR" | grep '^#define FN_NETWORK_KEY ')"
TOK_LINE="$(printf '%s\n' "$HDR" | grep '^#define GW_INGEST_TOKEN ')"
umask 077
printf '// Written by get_secrets.sh. Do not commit or share.\n%s\n' "$KEY_LINE" > node/include/secrets.h
GW=gateway/include/secrets.h
if [ -f "$GW" ]; then
  grep -v '^#define GW_INGEST_TOKEN ' "$GW" > "$GW.tmp"
  printf '%s\n' "$TOK_LINE" >> "$GW.tmp"
  mv "$GW.tmp" "$GW"
else
  cat > "$GW" <<EOT
// Written by get_secrets.sh. Do not commit or share.
#define GW_NAME "gw1"
#define GW_INGEST_URL "http://192.168.4.11:8720/ingest"
// Type the farm WiFi name and password on the next two lines yourself.
#define WIFI_SSID "CHANGE_ME"
#define WIFI_PASSWORD "CHANGE_ME"
$TOK_LINE
EOT
fi
echo "wrote node/include/secrets.h and $GW (values not shown)"
grep -q 'CHANGE_ME' "$GW" && echo "next: open $GW and fill in WIFI_SSID and WIFI_PASSWORD" || true
