#!/bin/bash
# Ask for the farm WiFi name and password and write them into gateway/include/secrets.h.
# The password is not shown as you type, and neither value is printed afterwards.
# The gateway's radio is 2.4 GHz only, so give it a network that has a 2.4 GHz band.
set -euo pipefail
cd "$(dirname "$0")"
F=gateway/include/secrets.h
[ -f "$F" ] || { echo "run ./get_secrets.sh first: $F does not exist"; exit 1; }
printf 'WiFi name (SSID): '
IFS= read -r SSID
printf 'WiFi password (not shown as you type): '
IFS= read -rs PASS
echo
[ -n "$SSID" ] && [ -n "$PASS" ] || { echo "nothing written: both are needed"; exit 1; }
SSID="$SSID" PASS="$PASS" python3 - "$F" <<'PY'
import os
import re
import sys


def c_string(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


path = sys.argv[1]
text = open(path).read()
for name, value in (("WIFI_SSID", os.environ["SSID"]), ("WIFI_PASSWORD", os.environ["PASS"])):
    line = f"#define {name} {c_string(value)}"
    text, n = re.subn(rf"^#define {name} .*$", lambda m: line, text, flags=re.M)
    if not n:
        text += line + "\n"
open(path, "w").write(text)
PY
chmod 600 "$F"
echo "WiFi name and password written to $F (not shown)."
