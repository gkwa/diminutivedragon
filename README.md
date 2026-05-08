# diminutivedragon

Direct-to-AWS telemetry for Apollo TEMP-1 using ESPHome and AWS IoT Core.

## Motivation

The Apollo TEMP-1 is an ESP32-C3 temperature sensor.
This project provisions the AWS backend and builds firmware so the device
publishes temperature readings directly to AWS IoT Core over MQTT/TLS,
which routes them into DynamoDB for storage.

The device also runs the ESPHome native API so Home Assistant can read
sensor values alongside AWS.

## Architecture

- Device authenticates to AWS IoT Core using mutual TLS (device certificate + private key + Amazon Root CA)
- Temperature readings publish to `dt/temp-1/{device_id}/telemetry`
- An IoT topic rule routes all telemetry into a DynamoDB table (`temp1_telemetry`)
- The device can receive commands on `dt/temp-1/{device_id}/command`
- The ESPHome native API (port 6053) stays active so Home Assistant can also read the sensor

## Repository Structure

```
terraform/          AWS infrastructure (IoT thing, certificate, policy, DynamoDB, topic rule)
  modules/
    iot_core/       Shared resources: DynamoDB table, IAM role, topic rule
    iot_device/     Per-device resources: IoT thing, certificate, policy
esphome/
  temp1.yaml              Full firmware: MQTT/TLS + Dallas sensor + ESPHome API
  temp1-minimal.yaml      Bootstrap firmware: WiFi + ESPHome API only, no MQTT
  temp1-mqtt-only.yaml    Debug firmware: MQTT/TLS only, no Dallas sensor
  secrets.yaml            WiFi credentials, AWS endpoint, and inline cert content (not committed)
```

## Workflow

### 1. Provision Infrastructure

```bash
just deploy
```

This runs `terraform apply` and creates the IoT thing, certificate, policy, DynamoDB table, and topic rule.
It also extracts the device cert and private key into `esphome/certs/`.

Terraform provisions ECDSA (P-256) certificates for faster TLS handshakes on the ESP32-C3 RISC-V core.

### 2. Populate Secrets

After each `just deploy`, update `esphome/secrets.yaml` with the freshly extracted credentials.
The certificate values must be the full PEM content as a YAML multiline string, not file paths.

```yaml
wifi_ssid: "YOUR_WIFI_NAME"
wifi_password: "YOUR_WIFI_PASSWORD"
aws_iot_endpoint: "YOUR_ENDPOINT.iot.us-west-2.amazonaws.com"
aws_ca_cert: |
  -----BEGIN CERTIFICATE-----
  ...Amazon Root CA 1 content...
  -----END CERTIFICATE-----
aws_device_cert: |
  -----BEGIN CERTIFICATE-----
  ...content of esphome/certs/device-cert.pem...
  -----END CERTIFICATE-----
aws_device_key: |
  -----BEGIN PRIVATE KEY-----
  ...content of esphome/certs/device-key.pem (PKCS#8 format)...
  -----END PRIVATE KEY-----
```

The IoT endpoint is visible in the AWS IoT Core console under Settings.
The cert and key come from `esphome/certs/device-cert.pem` and `esphome/certs/device-key.pem`
(written by `just deploy`).

The private key must be in PKCS#8 format (`BEGIN PRIVATE KEY`), not SEC1 format (`BEGIN EC PRIVATE KEY`).
Terraform outputs PKCS#8 directly; no conversion is needed.
Always refresh secrets.yaml after a fresh `just deploy`.

### 3. Compile Firmware

```bash
just compile
```

Runs the ESPHome Docker image against `temp1.yaml`.
Build cache is persisted in `~/.platformio` for fast incremental builds.

### 4. Flash the Device

All flashing is done over the air (OTA) on port 3232.
The device must already be running ESPHome firmware (either from a prior OTA or an initial USB flash).
mDNS does not resolve through Docker on macOS, so use the device IP address directly.

```bash
just upload device=192.168.1.113
```

The device IP may change if the DHCP lease expires.
Check router DHCP leases if the upload fails to connect.

On first boot after a crash, the OTA port may not be available immediately.
Use the in-container retry loop to catch the boot window:

```bash
docker run --rm \
  -v "$(pwd)/esphome:/config" \
  --entrypoint bash ghcr.io/esphome/esphome \
  -c "while true; do result=\$(esphome upload temp1.yaml --device 192.168.1.113 2>&1); \
      if echo \"\$result\" | grep -q 'Successfully uploaded'; then echo DONE; break; fi; \
      echo RETRY; done"
```

If the full firmware crashes on boot, flash the minimal firmware first to get a stable OTA target,
then flash the full firmware.

### 5. Monitor Logs

```bash
just logs device=192.168.1.113
```

### 6. Tear Down

```bash
just destroy
```

Removes all AWS resources and deletes local certs.

## Speeding Up Builds

Two directories are volume-mounted into Docker to persist state between builds:

- `~/.platformio` — ESP-IDF toolchain, libraries, and package cache (~2-4 GB).
  Delete with `rm -rf ~/.platformio` to reclaim disk; it re-downloads on next compile.
- `esphome/.esphome/` — ESPHome/PlatformIO build output (compiled objects, sdkconfig, firmware ELF).
  This is what makes incremental recompiles fast: only changed source files are rebuilt.
  It is inside the repo directory and excluded from git via `.gitignore`.

Both mounts are already wired up in the `compile` and `upload` justfile recipes.
If you see a full rebuild when you expected incremental, check that neither directory was deleted.

## Current Status (2026-05-08)

The device is running stably at `192.168.1.113` (no crash-loops).

Resolved issues:
- WDT crash on WiFi connect: fixed by increasing `CONFIG_ESP_TASK_WDT_TIMEOUT_S` to `"30"`.
- Slow TLS: fixed by switching Terraform to ECDSA P-256 certs (was RSA-2048).
- Stale credentials: `esphome/secrets.yaml` now contains the current ECDSA cert and PKCS#8 key.
  The cert fingerprint matches AWS cert ID `bad44167c49562987b452241d7cb6e55bfcb7d94a0f45bbcdd70531afbbb31cb`.

Current blocker: MQTT TLS handshake still fails with error `0x8008`
(`ESP_ERR_MBEDTLS_SSL_HANDSHAKE_FAILED`).

The failure pattern is: TCP connects, MQTT CONNACK(0) received, then immediate EOF from AWS.
This means AWS accepts the connection at the protocol level but then closes it — likely a TLS
session-layer issue after the application-level CONNECT/CONNACK exchange.

Confirmed working from outside the device:
`mosquitto_pub` using the identical cert (`esphome/certs/device-cert.pem`) and the same
client ID (`temp1_kitchen`) connects successfully and publishes to the same topic.
This proves AWS configuration (cert, policy, thing, topic rule) is 100% correct.
The problem is isolated to the ESP32's mbedtls 3.x TLS 1.2 implementation.

Things already tried that did not fix it:
- Switched from RSA-2048 cert to ECDSA P-256 cert.
- Converted private key from SEC1 format to PKCS#8 format.
- Added `skip_cert_cn_check: true` to firmware MQTT config (still in place for debugging).

What is in `esphome/temp1.yaml` right now (pending compile + upload):
- `CONFIG_MBEDTLS_DEBUG: "y"` and `CONFIG_MBEDTLS_DEBUG_LEVEL: "4"` added to sdkconfig_options.
  This will emit verbose TLS handshake detail in device logs.
  These debug flags have NOT been compiled/uploaded to the device yet — this is the immediate next step.

Dallas temperature sensor: still reports "Found no devices!" on GPIO6.
The 1-wire pullup is enabled in firmware.
Physical wiring likely needs to be checked.

## Next Steps

See [[RESEARCH]] for Google search links on each open question below.

Before starting any debugging work in a new session: run WebSearch on the open questions
in [[RESEARCH]] first. Training data has a knowledge cutoff — recent GitHub issues,
ESP-IDF changelogs, and forum workarounds will not be in it. Always search before assuming
the answer is already known.

1. Use WebSearch on the open questions in [[RESEARCH]] — especially the "mosquitto works
   but ESP32 fails with same certificate on AWS IoT" pattern.
2. Run `just compile` — firmware already has mbedtls debug logging enabled in `temp1.yaml`.
3. Run `just upload device=192.168.1.113`.
4. Run `just logs device=192.168.1.113` and look for the TLS handshake detail lines.
   Specifically: which cipher suite mbedtls selects, what the server's Certificate Request
   contains, and at which `mbedtls_ssl_handshake` step the failure occurs.
5. Based on the debug output and search results, pick the fix:
   - If cipher suite mismatch: add `CONFIG_MBEDTLS_TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256: "y"`
     or disable conflicting suites.
   - If TLS version mismatch: try enabling TLS 1.3 with `CONFIG_MBEDTLS_SSL_PROTO_TLS1_3: "y"`.
   - If cert verification error: investigate mbedtls X.509 path validation for ECDSA chain.
6. Once MQTT connects: verify temperature readings in DynamoDB (`temp1_telemetry` table).
7. Check physical wiring for Dallas DS18B20 on GPIO6 once MQTT is resolved.
8. After debugging is complete: remove `skip_cert_cn_check: true` and the mbedtls debug
   sdkconfig options from `temp1.yaml` before treating the firmware as production-ready.
