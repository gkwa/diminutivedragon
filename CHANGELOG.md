# Changelog

High-level record of progress by day.
For line-level detail, see `git log`.

---

## Upcoming

- Recalibrate probe0 and probe3 (thermalwell ice bath, same process as 2026-05-15)

---

## 2026-05-15

Recalibrated probe1 and probe2 using ice bath with thermalwells.

Probes were inserted into thermalwells submerged in an ice-water slurry.
Readings were taken from DynamoDB at 30s intervals and calibration was applied
once readings stabilized (probe2) or slowed to one DS18B20 step per 60s (probe1,
accepted as close enough).

Stable ice bath readings (filtered, with old offsets still active):
- probe1: 1.19°C (raw 1.9375°C)
- probe2: 0.50°C (raw 1.0625°C)

Initial offsets after ice bath stabilization:
- probe1: -1.9375 (was -0.75)
- probe2: -1.0625 (was -0.5625)

Post-flash verification showed probe1 = 0.00°C, probe2 = -0.06°C — slightly low.

Reference thermometer correction steps:

1. Removed DS18B20 probes from thermalwells (leaving thermalwells in the ice bath).
2. Inserted a calibrated reference thermometer into each thermalwell in turn.
3. Reference read 33–34°F (0.56–1.11°C), midpoint ~0.83°C.
4. This confirmed the ice bath was ~0.83°C above 0°C — insufficient ice-to-water ratio
   prevented the bath from reaching a true 0°C slurry.
5. Chose +0.75°C correction (nearest DS18B20-friendly step to 0.83°C).
6. Added +0.75 to each offset: probe1 -1.9375 → -1.1875, probe2 -1.0625 → -0.3125.
7. Compiled and OTA-flashed the updated firmware.
8. Re-inserted DS18B20 probes into thermalwells and verified readings.

Post-correction verification: probe1 = 0.81°C, probe2 = 1.19°C — consistent with
reference thermometer range (33–34°F).

Note: calibrating in-thermalwell is correct since that is the operational condition.
Thermalwell thermal resistance causes probe readings to lag and plateau slightly above
the bath temperature; the offset accounts for this.

Tolerance analysis at 45°F (7.2°C) — cold retard range for sourdough:

| Error source                                          | probe2   | probe1   |
|-------------------------------------------------------|----------|----------|
| Reference thermometer quantization (±0.5°F = ±0.28°C) | ±0.28°C | ±0.28°C |
| Calibration rounding (+0.75 vs true ~0.83°C)          | ±0.08°C | ±0.08°C |
| Probe1 not fully settled at calibration read          | —        | ~0.15°C |
| DS18B20 repeatability (post-calibration noise)        | ±0.06°C | ±0.06°C |

Combined worst-case:
- probe2: ±0.4°C / ±0.7°F  →  expect 44.3°F – 45.7°F
- probe1: ±0.6°C / ±1.1°F  →  expect 43.9°F – 46.1°F

The dominant error source is the reference thermometer's 1°F display resolution — it
toggled between 33°F and 34°F but could not reveal whether the bath was 33.2°F or 33.8°F.
The DS18B20 probes are more precise than the reference after calibration.

For sourdough cold retard this tolerance is acceptable.
Fermentation rate is temperature-dependent: a retard 1°F warmer than the probe shows
means the dough is fermenting slightly faster than expected.
Over a 12-hour overnight retard at 45°F, a 1°F error accumulates to roughly 45–60 minutes
of extra fermentation — equivalent to pulling the dough about an hour earlier than planned.
In practice bakers check the dough rather than relying on a fixed timer, so this margin
falls within normal judgment.

---

## 2026-05-13

Added a staleness watchdog to alert when no telemetry has reached DynamoDB for 15 minutes.

The watchdog uses the free built-in DynamoDB CloudWatch metric `ConsumedWriteCapacityUnits`.
A CloudWatch alarm evaluates once per 15-minute window and treats missing data as breaching.
When the threshold is crossed, SNS sends one email to the configured address.
A recovery email is sent when data resumes.

The alert email is stored in SSM Parameter Store at `/temp1/alert_email` as a free Standard String parameter.
It is read by Terraform at plan time and never appears in the repository.
To create or update it: `aws ssm put-parameter --name /temp1/alert_email --value "you@example.com" --type String --overwrite`.

The staleness threshold is configurable via `staleness_threshold_minutes` in `terraform.tfvars` (default: 15).

Cost: $0.10/month for the CloudWatch alarm.
Everything else (DynamoDB metric, SNS, email delivery) is free at this scale.

The watchdog was verified end-to-end by toggling WiFi on the device and confirming OK and ALARM emails arrive within the expected window.

---

## 2026-05-12

Switched DS18B20 probe binding from index-based to ROM address-based in `esphome/temp1.yaml`.

Each probe is now identified by its factory-burned 64-bit ROM address rather than its enumeration index.
This means probes can be connected in any splitter jack and in any order — the correct calibration offset
will always be applied regardless of how many probes are connected or which jacks they occupy.

ROM address to probe mapping:

| Name | ROM address          |
|------|----------------------|
| p0   | 0x62000010ba8bb028   |
| p1   | 0x63000010bc054e28   |
| p2   | 0xf8000010bb4cfe28   |
| p3   | 0x91000010ba0b4d28   |

The `device_id` values written to DynamoDB are unchanged (`temp1_kitchen_probe0` through `temp1_kitchen_probe3`).

---

Calibrated probe 0 (DS18B20 index 0) using an ice bath.

Ice bath readings were stable at 0.875°C across multiple 30-second cycles after full reboot
with all four probes connected.

Applied an offset filter of -0.875 to probe 0 in `esphome/temp1.yaml`:

```yaml
filters:
  - offset: -0.875
```

Compiled and OTA-flashed the firmware.

Verified post-flash: probe 0 outputs 0.0°C (filtered) while raw reading remains 0.875°C.
Probes 1, 2, and 3 are uncalibrated and reading room temperature (~18–21°C).

Key finding: the DS18B20 1-Wire bus enumerates only at boot time.
All probes must be physically connected before the device powers on, or they will not be
discovered until the next reboot.

---

## 2026-05-10

Root cause of the MQTT CLIENT_ERROR disconnect found and fixed.

ESPHome subscribes to `esphome/discover` and `esphome/ping/{device_id}` with QoS 2,
and publishes to `esphome/discover/{device_id}` with QoS 2.
AWS IoT Core does not support QoS 2 — it rejects QoS 2 subscriptions with SUBACK 0x80
and disconnects the client on a QoS 2 publish.

This was confirmed by:
1. `mosquitto_sub` with the same cert → SUBACK: 0 (QoS 0), SUBACK: 1 (QoS 1) both succeed.
2. `mosquitto_pub` to `esphome/discover/temp1_kitchen` → succeeds with QoS 0.
3. Reading ESPHome `mqtt_client.cpp`: the `subscribe()` and `publish_json()` calls for the
   internal discovery protocol all pass `2` as the QoS argument.
4. ESPHome's `discover_ip` feature guards all three of these operations.

Fix: added `discover_ip: false` to the `mqtt:` block in `temp1.yaml`.
This disables ESPHome's device IP discovery protocol, which has no function when connecting
to AWS IoT Core (it only matters for the ESPHome CLI / dashboard tools on the local network).

After OTA flash, the device connected and stayed connected.
First telemetry read at 00:09:40 UTC:
- MQTT Publish to `dt/temp-1/temp1_kitchen/telemetry`: Success
- IoT Topic Rule match and execution: Success
- DynamoDB write: Success

The end-to-end pipeline is confirmed working.

---

## 2026-05-09 (DS18B20 fix)

Root cause found for "Found no devices!" on the Dallas DS18B20 probe.

The Apollo TEMP-1 powers the 3.5mm probe jack through a GPIO5 output switch ("Accessory Power").
Our firmware was missing this switch entirely, so the DS18B20 had no supply voltage and could
never enumerate on the 1-wire bus.

There is also a GPIO7 output ("sensor selector") that routes the 3.5mm jack to either DS18B20
mode (HIGH) or NTC thermistor mode (LOW).
Both were absent.

Fix: added both switches to `esphome/temp1.yaml` matching the official Apollo TEMP-1 ESPHome
config from `github://ApolloAutomation/TEMP-1/Integrations/ESPHome/Core.yaml`.

Also removed the explicit `mode: input: true, pullup: true` from the GPIO6 one-wire pin — the
official config omits those options, and the internal pullup on an output-driven bus pin is
irrelevant here.

Confirmed: after compile and OTA flash, the device immediately enumerated four DS18B20 sensors
on the one-wire bus (addresses 0x62…, 0x63…, 0xf8…, 0x91…).
The "Found no devices!" error is fully resolved.

---

## 2026-05-09 (continued, part 2)

Certificate rotation did NOT fix the subscribe failure.

New cert `bb5fc36d...` fails `esphome/discover` Subscribe identically from its very first
connection attempt. This rules out per-cert cache entirely.

Key finding: `aws iot test-authorization` returns ALLOW for `esphome/discover` Subscribe
using the current cert and policy. CloudWatch returns Failure. These two results contradict
each other — the policy is provably correct at the control plane but is being denied at runtime.

Hypothesis: the AWS IoT Core edge nodes in us-west-2 are evaluating an outdated policy document
that predates our changes. This is not a per-cert cache but a per-policy-document cache.
Neither cert rotation nor policy version bumps have cleared it after 1+ hour of waiting.

Next diagnostic: use mosquitto_sub with the same cert to test whether the Subscribe
actually works with a standard MQTT client. If mosquitto succeeds and ESPHome fails, the
issue is in how ESPHome sends the SUBSCRIBE packet (QoS, flags, or MQTT version). If
mosquitto also fails, contact AWS Support with test-authorization results as evidence.

---

## 2026-05-09 (continued)

Certificate rotation to bypass stale edge node cache:

Policy v3 and v4 were both correct (confirmed via `aws iot test-authorization`), but
AWS IoT Core edge nodes cached a deny for `esphome/discover` Subscribe per-certificate-ID.
The cache persisted 30+ minutes despite correct policies.

Fix: rotated the ECDSA certificate via `terraform taint module.devices["temp1_kitchen"].tls_private_key.this`
followed by `terraform apply`. New cert ID: `bb5fc36d308cce7d5149a2aa09eb128ef3a3f92af781d88826c19bd5b642fa7e`.
New cert has no cached policy decisions on any edge node.

Also fixed: `tls_private_key.private_key_pem` outputs SEC1 format for ECDSA, not PKCS#8.
ESPHome requires PKCS#8. Updated Terraform output to use `private_key_pem_pkcs8`.
Converted key manually for this rotation using `openssl pkcs8 -topk8 -nocrypt`.

secrets.yaml updated with new cert and PKCS#8 key.
Firmware recompile in progress with new credentials.
OTA upload pending.

---

## 2026-05-09

Status: root cause found and fix applied.

The MQTT disconnect was never a TLS problem.
The error code `0x8008` and "TLS handshake failed" label were misleading — the TLS handshake
was succeeding all along (CONNACK(0) received, `tls stack error: 0x0`).

Root cause: ESPHome's MQTT client publishes to `esphome/discover/{device_id}` and subscribes
to `esphome/ping/{device_id}` and `esphome/discover` immediately after CONNACK.
These are ESPHome's internal MQTT-based device discovery topics (separate from HA discovery,
not controlled by `discovery: false`).
None of these topics were in the AWS IoT Core policy.
AWS IoT closes the connection with `CLIENT_ERROR` when a PUBLISH is denied.

How it was diagnosed:
- Enabled CloudWatch logging for IoT Core (added logs:PutLogEvents permission to the IoT role,
  created `AWSIotLogsV2` log group).
- CloudWatch showed the exact sequence: Connect→Success, Publish-In→Failure (esphome/discover/*),
  Subscribe→Failure (esphome/ping/*), Disconnect→CLIENT_ERROR.

Fix applied:
- Added to Terraform IoT policy (modules/iot_device/main.tf):
  - Publish: `esphome/discover/{device_id}`
  - Subscribe: `esphome/ping/{device_id}`, `esphome/discover`
  - Receive: `esphome/ping/{device_id}`, `esphome/discover`
- Pushed live via `aws iot create-policy-version` (policy v3).
- Policy propagation in progress (up to 8 minutes).

Remaining open items: confirm MQTT stable, clean up debug firmware, fix DS18B20 wiring.

---

## 2026-05-08

Status: research / debugging — no functional progress.

The TLS handshake failure (error 0x8008) persists despite correct ECDSA credentials.
The session was spent isolating the root cause:

- Rotated secrets.yaml to the freshly provisioned ECDSA P-256 cert and PKCS#8 private key.
- Verified the AWS configuration is 100% correct by running mosquitto_pub with the identical
  cert, key, client ID, and topic from outside the device — it connected and published successfully.
- Tried converting the EC private key from SEC1 format to PKCS#8 format — did not fix it.
- Added `skip_cert_cn_check: true` to firmware MQTT config — did not fix it.
- Confirmed the problem is isolated to the ESP32's mbedtls 3.x TLS 1.2 implementation.
- Added `CONFIG_MBEDTLS_DEBUG: "y"` and `CONFIG_MBEDTLS_DEBUG_LEVEL: "4"` to sdkconfig_options
  in temp1.yaml to enable verbose TLS handshake logging on next compile.
- Compiled the mbedtls debug firmware successfully (config_hash=0x6099544f,
  build_time=2026-05-08 16:52:45). Full rebuild took ~32 minutes due to sdkconfig change.

The debug firmware has not been uploaded to the device yet.
That is the immediate next step: `just upload device=192.168.1.113`, then read the logs.

---

## 2026-05-07

Status: significant real progress.

Multiple blockers resolved, device running stably for the first time:

- Fixed deterministic crash-loop on WiFi connect: increased Task Watchdog timeout to 30s
  (`CONFIG_ESP_TASK_WDT_TIMEOUT_S: "30"`).
  The ESP32-C3 RISC-V core was timing out during the TLS handshake before the watchdog
  could be fed.

- Switched Terraform to ECDSA P-256 certificates.
  RSA-2048 handshakes take ~10s on the RISC-V core; ECDSA takes ~1s.
  This was the likely contributor to the watchdog crash.

- Fixed AWS IoT policy to allow ESPHome's will topic and command subscription.
  Added `iot:RetainPublish` so the LWT (Last Will and Testament) message is accepted.
  Broadened policy to cover all topics prefixed with the device ID.

- Added OTA firmware upload: device flashes over WiFi on port 3232.
  No more USB cable required after the initial flash.

- Persisted PlatformIO and ESPHome build state on the host via Docker volume mounts.
  Incremental recompiles are now fast (seconds, not minutes).

- Added ESPHome native API (port 6053) so Home Assistant can read sensor values
  alongside the AWS MQTT pipeline.

- Added `just logs` recipe for live device log streaming.

---

## 2026-05-06

Status: initial scaffolding and first compilation.

- Terraform modules for AWS IoT Core: thing, ECDSA certificate, IoT policy, DynamoDB table,
  topic rule routing telemetry to DynamoDB.
- Justfile with `just deploy`, `just compile`, `just upload`, `just destroy`.
- ESPHome firmware config: MQTT/TLS to AWS IoT Core, Dallas DS18B20 temperature sensor on
  GPIO6, SNTP for timestamps, OTA update support.
- Docker-based compilation using the official ESPHome image.
- Certificate extraction from Terraform output into `esphome/certs/` and embedded into
  firmware via `secrets.yaml`.
- First successful firmware compile.
