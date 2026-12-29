cd /home/claude; . ha/bin/activate
pkill -f "hass -c cfg"; sleep 1; rm -rf cfg/.storage cfg/.ha_run.lock
nohup hass -c cfg > hass.log 2>&1 &
for i in $(seq 60); do sleep 1; curl -sf --noproxy '*' localhost:8123/api/onboarding >/dev/null && break; done
sleep 2
NO_PROXY='*' no_proxy='*' python private/live_kitchen.py
grep -v -i turbojpeg hass.log | grep -i -E "family_kitchen|error|exception|Traceback" | tail -20 | cut -c1-300
