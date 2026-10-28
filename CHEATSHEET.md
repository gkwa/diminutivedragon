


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

# Celsius-to-Fahrenheit converter — pipe FMT output through this
C2F='
import sys, json
data = json.load(sys.stdin)
for item in data:
    item["temperature_f"] = round(item["temperature_c"] * 9/5 + 32, 2)
print(json.dumps(data, indent=2))
'

# Single probe, last 10 minutes
CUTOFF=$(( $(date +%s) - 600 ))
aws dynamodb query \
  --table-name temp1_telemetry \
  --key-condition-expression "device_id = :dev AND #ts > :cut" \
  --expression-attribute-names '{"#ts": "timestamp"}' \
  --expression-attribute-values "{\":dev\":{\"S\":\"temp1_kitchen_probe0\"},\":cut\":{\"N\":\"$CUTOFF\"}}" \
  --no-scan-index-forward --output json \
| python3 -c "$FMT"

# All four probes, last 10 minutes — each to its own file
CUTOFF=$(( $(date +%s) - 600 ))
for probe in 0 1 2 3; do
  aws dynamodb query \
    --table-name temp1_telemetry \
    --key-condition-expression "device_id = :dev AND #ts > :cut" \
    --expression-attribute-names '{"#ts": "timestamp"}' \
    --expression-attribute-values "{\":dev\":{\"S\":\"temp1_kitchen_probe${probe}\"},\":cut\":{\"N\":\"$CUTOFF\"}}" \
    --no-scan-index-forward --output json \
  | python3 -c "$FMT" > probe${probe}.json
done
cat probe0.json probe1.json probe2.json probe3.json | jq -s 'add | sort_by(.iso_time)'

# All four probes, last hour, merged and sorted by time
CUTOFF=$(( $(date +%s) - 3600 ))
for probe in 0 1 2 3; do
  aws dynamodb query \
    --table-name temp1_telemetry \
    --key-condition-expression "device_id = :dev AND #ts > :cut" \
    --expression-attribute-names '{"#ts": "timestamp"}' \
    --expression-attribute-values "{\":dev\":{\"S\":\"temp1_kitchen_probe${probe}\"},\":cut\":{\"N\":\"$CUTOFF\"}}" \
    --no-scan-index-forward --output json \
  | python3 -c "$FMT"
done | jq -s 'add | sort_by(.iso_time)'

# Smoke test — most recent rows from probe0 (last 2 minutes)
# Use a keyed query, not a scan. scan --limit returns arbitrary rows,
# not the most recent, so it cannot confirm the device is alive.
CUTOFF=$(( $(date +%s) - 120 ))
aws dynamodb query \
  --table-name temp1_telemetry \
  --key-condition-expression "device_id = :dev AND #ts > :cut" \
  --expression-attribute-names '{"#ts": "timestamp"}' \
  --expression-attribute-values "{\":dev\":{\"S\":\"temp1_kitchen_probe0\"},\":cut\":{\"N\":\"$CUTOFF\"}}" \
  --no-scan-index-forward --output json \
| python3 -c "$FMT"

# Most recent 100 rows for one probe — no time cutoff (works even if data is hours/days old)
aws dynamodb query \
  --table-name temp1_telemetry \
  --key-condition-expression "device_id = :dev" \
  --expression-attribute-values '{":dev":{"S":"temp1_kitchen_probe0"}}' \
  --no-scan-index-forward \
  --limit 100 \
  --output json \
| python3 -c "$FMT" \
| python3 -c "$C2F"

# Time-weighted average over the same clock window on consecutive days.
# Readings are cached per probe per UTC day in /Users/mtm/.cache/diminutivedragon;
# finished days come from disk, only the current day hits DynamoDB.
uv run --no-active --script /Users/mtm/pdev/taylormonacelli/diminutivedragon/scripts/window-average.py --start 15:00 --end 11:00 --days 4 --probe 2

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
CUTOFF_MS=$(( ($(date +%s) - 600) * 1000 ))
aws logs filter-log-events \
  --log-group-name AWSIotLogsV2 \
  --filter-pattern "temp1_kitchen" \
  --start-time $CUTOFF_MS \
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

# Probes are bound by ROM address (2026-05-12 onwards).
#
# Each DS18B20 has a unique 64-bit ROM address burned in at the factory.
# temp1.yaml binds each sensor by address, so the correct calibration
# offset is applied regardless of splitter jack position or boot order.
#
# Probes can be connected in any jack and in any combination — a missing
# probe at boot is simply absent, it does not shift the others.
#
# ROM address to probe mapping:
#   p0  0x62000010ba8bb028
#   p1  0x63000010bc054e28
#   p2  0xf8000010bb4cfe28
#   p3  0x91000010ba0b4d28
#
# Keep these four probes with this device.
# The ROM addresses and calibration offsets are configured specifically
# in this device's firmware. Moving a probe to another TEMP-1 device
# will not carry the calibration — that device has its own probe list.

# Current calibration offsets (ice bath / thermalwell method):
#   probe0: -0.875   (2026-05-12)
#   probe1: -0.0625  (2026-05-17, updated from -0.625, +0.5625 second reference thermometer correction)
#   probe2: -1.125   (2026-05-17, updated from -0.3125)
#   probe3: -0.625   (2026-05-12)

# ── Grafana annotations ────────────────────────────────────────────────

# Dashboard: https://taylormonacelli1.grafana.net/d/tatmmtv/
#
# Token is fetched automatically from SSM Parameter Store at runtime:
#   /diminutivedragon/grafana_token  (us-west-2, SecureString)
#
# Override for local testing: set GRAFANA_TOKEN in the environment.
# The token is also in terraform/grafana.tfvars (gitignored) for Terraform use.

# Annotate (token fetched from SSM automatically):
uv run --directory ~/pdev/taylormonacelli/diminutivedragon \
  scripts/annotate-grafana.py \
  --time 2026-05-21T23:30:00 --label feed_time \
  --time 2026-05-22T09:46:00 --label peak_time \
  --time 2026-05-22T10:10:00 --label mix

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
