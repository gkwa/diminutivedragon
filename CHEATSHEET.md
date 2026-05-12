


**[[temp-1]]

Project repo: `~/pdev/taylormonacelli/diminutivedragon`

[Apollo TEMP-1](https://apolloautomation.com/products/temp-1) — ESP32-C3 temperature sensor publishing to AWS IoT Core over MQTT/TLS.

Publish interval: 30 s per probe, 4 probes total.
Setting: `update_interval` on each `dallas_temp` sensor in `esphome/temp1.yaml`.
Change it there and OTA-flash to take effect.

Temperature unit: always Celsius.
DS18B20 only speaks °C; ESPHome's `dallas_temp` component never converts.
The `temperature` field in DynamoDB is °C. Query output below labels it `temperature_c`.

DynamoDB device_id per probe: `temp1_kitchen_probe0` … `temp1_kitchen_probe3`.
(Old data from before 2026-05-10 used `device_id = temp1_kitchen` with one row per minute.)

```bash
# ── Build ──────────────────────────────────────────────────────────────

# Compile firmware (incremental ~30 s, full rebuild ~6 min)
just compile

# OTA upload to device (must be on same LAN; check router DHCP if IP changed)
just --set device 192.168.1.113 upload

# Stream live device logs
just --set device 192.168.1.113 logs

# ── DynamoDB queries ───────────────────────────────────────────────────
# All queries output JSON so results can be piped to jq, files, etc.
# temperature_c is always Celsius (DS18B20 + ESPHome dallas_temp never convert).

# Shared formatter — paste inline or save as ~/bin/fmt-temp.py
FMT='
import sys, json
from datetime import datetime, timezone
now = datetime.now(timezone.utc).timestamp()
data = json.load(sys.stdin)
result = []
for item in data.get("Items", []):
    ts   = int(item["timestamp"]["N"])
    temp = float(item["temperature"]["N"])
    pid  = item.get("device_id", {}).get("S", "")
    iso  = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    d    = int(now - ts)
    h, r = divmod(d, 3600); m, s = divmod(r, 60)
    ago  = f"{h}h{m:02d}m" if h else f"{m}m{s:02d}s" if m else f"{s}s"
    result.append({"probe": pid, "iso_time": iso, "ago": ago, "temperature_c": temp})
print(json.dumps(result, indent=2))
'

# Single probe, last 10 minutes
TEN_MIN_AGO=$(( $(date +%s) - 600 ))
aws dynamodb query \
  --table-name temp1_telemetry \
  --key-condition-expression "device_id = :dev AND #ts > :cut" \
  --expression-attribute-names '{"#ts": "timestamp"}' \
  --expression-attribute-values "{\":dev\":{\"S\":\"temp1_kitchen_probe0\"},\":cut\":{\"N\":\"$TEN_MIN_AGO\"}}" \
  --no-scan-index-forward --output json \
| python3 -c "$FMT"

# All four probes, last 10 minutes — each to its own file
TEN_MIN_AGO=$(( $(date +%s) - 600 ))
for probe in 0 1 2 3; do
  aws dynamodb query \
    --table-name temp1_telemetry \
    --key-condition-expression "device_id = :dev AND #ts > :cut" \
    --expression-attribute-names '{"#ts": "timestamp"}' \
    --expression-attribute-values "{\":dev\":{\"S\":\"temp1_kitchen_probe${probe}\"},\":cut\":{\"N\":\"$TEN_MIN_AGO\"}}" \
    --no-scan-index-forward --output json \
  | python3 -c "$FMT" > probe${probe}.json
done
cat probe0.json probe1.json probe2.json probe3.json | jq -s 'add | sort_by(.iso_time)'

# All four probes, last hour, merged and sorted by time
ONE_HOUR_AGO=$(( $(date +%s) - 3600 ))
for probe in 0 1 2 3; do
  aws dynamodb query \
    --table-name temp1_telemetry \
    --key-condition-expression "device_id = :dev AND #ts > :cut" \
    --expression-attribute-names '{"#ts": "timestamp"}' \
    --expression-attribute-values "{\":dev\":{\"S\":\"temp1_kitchen_probe${probe}\"},\":cut\":{\"N\":\"$ONE_HOUR_AGO\"}}" \
    --no-scan-index-forward --output json \
  | python3 -c "$FMT"
done | jq -s 'add | sort_by(.iso_time)'

# Smoke test — most recent rows from probe0 (last 2 minutes)
# Use a keyed query, not a scan. scan --limit returns arbitrary rows,
# not the most recent, so it cannot confirm the device is alive.
TWO_MIN_AGO=$(( $(date +%s) - 120 ))
aws dynamodb query \
  --table-name temp1_telemetry \
  --key-condition-expression "device_id = :dev AND #ts > :cut" \
  --expression-attribute-names '{"#ts": "timestamp"}' \
  --expression-attribute-values "{\":dev\":{\"S\":\"temp1_kitchen_probe0\"},\":cut\":{\"N\":\"$TWO_MIN_AGO\"}}" \
  --no-scan-index-forward --output json \
| python3 -c "$FMT"

# ── DynamoDB record counts ─────────────────────────────────────────────
# Approximate total (no scan; AWS updates this every ~6 h — may lag)
aws dynamodb describe-table --table-name temp1_telemetry --query 'Table.ItemCount'

# Exact count for one probe (keyed query, not a scan)
aws dynamodb query \
  --table-name temp1_telemetry \
  --select COUNT \
  --key-condition-expression "device_id = :d" \
  --expression-attribute-values '{":d": {"S": "temp1_kitchen_probe0"}}' \
  --query 'Count'

# Exact total across all four probes (sum of four queries, still no scan)
for probe in 0 1 2 3; do
  aws dynamodb query \
    --table-name temp1_telemetry \
    --select COUNT \
    --key-condition-expression "device_id = :d" \
    --expression-attribute-values "{\":d\":{\"S\":\"temp1_kitchen_probe${probe}\"}}" \
    --query 'Count'
done | python3 -c "import sys; print(sum(int(l) for l in sys.stdin))"

# ── CloudWatch: IoT connection events ──────────────────────────────────

# Last 10 minutes of events for this device (summarised)
START=$(( ($(date +%s) - 600) * 1000 ))
aws logs filter-log-events \
  --log-group-name AWSIotLogsV2 \
  --filter-pattern "temp1_kitchen" \
  --start-time $START \
  --query 'events[].message' \
  --output text \
| tr '\t' '\n' \
| python3 -c "
import sys, json
for line in sys.stdin:
    line = line.strip()
    if not line: continue
    try:
        o = json.loads(line)
        print(f'{o.get(\"timestamp\",\"\")} | {o.get(\"eventType\",\"\")} | {o.get(\"status\",\"\")} | {o.get(\"topicName\",\"\")}')
    except: pass
"

# ── MQTT diagnostics (run from project root) ───────────────────────────
# Set AWS_IOT_ENDPOINT before running these commands:
#   export AWS_IOT_ENDPOINT=$(aws iot describe-endpoint --endpoint-type iot:Data-ATS --query endpointAddress --output text)
# Format: <prefix>-ats.iot.<region>.amazonaws.com
# Example: a1b2c3d4e5xyz9-ats.iot.us-west-2.amazonaws.com

# Subscribe to a topic — verify policy allows it (QoS 0)
docker run --rm \
  -v "$(pwd)/esphome/certs:/certs" \
  eclipse-mosquitto \
  mosquitto_sub \
    -h "$AWS_IOT_ENDPOINT" -p 8883 \
    --cafile /certs/AmazonRootCA1.pem \
    --cert /certs/device-cert.pem \
    --key /certs/device-key-pkcs8.pem \
    -i temp1_kitchen \
    -t 'dt/temp-1/temp1_kitchen/telemetry' \
    -d -W 120

# Publish a test message manually
docker run --rm \
  -v "$(pwd)/esphome/certs:/certs" \
  eclipse-mosquitto \
  mosquitto_pub \
    -h "$AWS_IOT_ENDPOINT" -p 8883 \
    --cafile /certs/AmazonRootCA1.pem \
    --cert /certs/device-cert.pem \
    --key /certs/device-key-pkcs8.pem \
    -i temp1_kitchen \
    -t 'dt/temp-1/temp1_kitchen/telemetry' \
    -m '{"device_id":"temp1_kitchen","timestamp":1000000000,"temperature":22.5}' \
    -d

# ── Probe indexing and calibration ────────────────────────────────────

# Why must the same probes be connected at every boot?
#
# ESPHome enumerates all DS18B20 sensors on the 1-Wire bus at boot and
# sorts them by their factory-burned ROM address (lowest first). It then
# assigns index 0, 1, 2, 3 in that sorted order. The calibration offsets
# in temp1.yaml are keyed to these indices, not to ROM addresses.
#
# If a probe that was present during calibration is missing at the next
# boot, the remaining probes shift to fill the gap — a probe previously
# at index 2 may become index 1, and the wrong offset is applied.
#
# This applies to any subset, not just "all four". If you permanently
# remove a probe, you must recalibrate the remaining ones.
#
# The splitter jack position does not matter — only which physical probes
# are connected matters, because the ROM address is burned into the probe
# itself, not the jack.
#
# Rule: always boot the device with exactly the same set of probes that
# were connected during calibration.

# Current calibration offsets (ice bath method, 2026-05-12):
#   probe0: -0.875
#   probe1: -0.75
#   probe2: -0.5625
#   probe3: -0.625

# ── Infrastructure ─────────────────────────────────────────────────────

# Deploy / update all AWS resources
just deploy

# Destroy all AWS resources and delete local certs
just destroy

# Rotate the device certificate (forces new cert with no edge-node cache)
terraform -chdir=terraform taint 'module.devices["temp1_kitchen"].tls_private_key.this'
just deploy
# Then update esphome/secrets.yaml with new cert/key from esphome/certs/

# Test IoT policy authorization (control-plane check only — does not test QoS)
aws iot test-authorization \
  --principal "arn:aws:iot:us-west-2:$(aws sts get-caller-identity --query Account --output text):cert/bb5fc36d308cce7d5149a2aa09eb128ef3a3f92af781d88826c19bd5b642fa7e" \
  --auth-infos '[{"actionType":"SUBSCRIBE","resources":["arn:aws:iot:us-west-2:*:topicfilter/esphome/discover"]}]'
```
