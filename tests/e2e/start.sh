#!/usr/bin/env bash
# Starts a throwaway Home Assistant with the made-up kitchen, in a new folder. Never a real house.
#   FAMILY_KITCHEN_TEST_DIR   where it lives (default /tmp/family_kitchen_test, wiped each time)
#   HASS                      the hass command (default: the one on the path)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
export FAMILY_KITCHEN_TEST_DIR="${FAMILY_KITCHEN_TEST_DIR:-/tmp/family_kitchen_test}"
export NO_PROXY="localhost,127.0.0.1" no_proxy="localhost,127.0.0.1"
hass="${HASS:-hass}"
case "$FAMILY_KITCHEN_TEST_DIR" in *family_kitchen_test*) ;; *) echo "The folder's name has to contain family_kitchen_test: it gets wiped." >&2; exit 1 ;; esac
[ -f "$FAMILY_KITCHEN_TEST_DIR/pid" ] && kill "$(cat "$FAMILY_KITCHEN_TEST_DIR/pid")" 2>/dev/null && sleep 2
if curl -sf localhost:8123/api/onboarding >/dev/null; then echo "Something already runs on port 8123. This only starts its own." >&2; exit 1; fi
rm -rf "$FAMILY_KITCHEN_TEST_DIR"
mkdir -p "$FAMILY_KITCHEN_TEST_DIR/config/custom_components"
ln -s "$here/../../custom_components/family_kitchen" "$FAMILY_KITCHEN_TEST_DIR/config/custom_components/family_kitchen"
cat > "$FAMILY_KITCHEN_TEST_DIR/config/configuration.yaml" <<YAML
homeassistant:
  name: Test
  time_zone: ${TZ:-America/Detroit}
  currency: USD
frontend:
config:
history:
image_upload:
mobile_app:
automation: !include automations.yaml
script: !include scripts.yaml
logger:
  default: warning
YAML
echo "[]" > "$FAMILY_KITCHEN_TEST_DIR/config/automations.yaml"
echo "{}" > "$FAMILY_KITCHEN_TEST_DIR/config/scripts.yaml"
"$hass" -c "$FAMILY_KITCHEN_TEST_DIR/config" > "$FAMILY_KITCHEN_TEST_DIR/hass.log" 2>&1 &
echo $! > "$FAMILY_KITCHEN_TEST_DIR/pid"
for _ in $(seq 180); do sleep 1; curl -sf localhost:8123/api/onboarding >/dev/null && break; done
python "$here/build.py"
