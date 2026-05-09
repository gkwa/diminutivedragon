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

## Current Status (2026-05-09)

The device is running stably at `192.168.1.113` (no crash-loops).

Resolved issues:
- WDT crash on WiFi connect: fixed by increasing `CONFIG_ESP_TASK_WDT_TIMEOUT_S` to `"30"`.
- Slow TLS: fixed by switching Terraform to ECDSA P-256 certs (was RSA-2048).
- Stale credentials: `esphome/secrets.yaml` now contains the current ECDSA cert and PKCS#8 key.
  The cert fingerprint matches AWS cert ID `bad44167c49562987b452241d7cb6e55bfcb7d94a0f45bbcdd70531afbbb31cb`.
- MQTT disconnect (root cause found 2026-05-09): the error `0x8008` was misleading — the TLS
  handshake was succeeding all along.
  The real cause: ESPHome's MQTT client immediately publishes to `esphome/discover/temp1_kitchen`
  and subscribes to `esphome/ping/temp1_kitchen` and `esphome/discover` after CONNACK.
  These are ESPHome's internal MQTT-based device discovery topics (unrelated to HA discovery).
  They were not in the IoT policy, causing an authorization failure and immediate disconnect
  (`CLIENT_ERROR` disconnect reason, visible in CloudWatch `AWSIotLogsV2` log group).
  Fix: added `esphome/discover/{device_id}` (Publish), `esphome/ping/{device_id}` (Subscribe/Receive),
  and `esphome/discover` (Subscribe/Receive) to the IoT policy in Terraform and applied live.
  Policy propagation takes up to 8 minutes after `aws iot create-policy-version`.

Pending confirmation: AWS IoT policy v3 pushed 2026-05-09.
Waiting for policy propagation to confirm device stays connected.

Dallas temperature sensor: still reports "Found no devices!" on GPIO6.
The 1-wire pullup is enabled in firmware.
Physical wiring likely needs to be checked.

## Next Steps

1. Confirm MQTT connection is stable after policy propagation (check `just logs device=192.168.1.113`).
2. Once MQTT connects stably: verify temperature readings reach DynamoDB (`temp1_telemetry` table).
   Run `just logs` and wait for a temperature publish, then check DynamoDB.
3. Clean up firmware for production:
   - Remove `skip_cert_cn_check: true` from `temp1.yaml`.
   - Remove `CONFIG_MBEDTLS_DEBUG` and `CONFIG_MBEDTLS_DEBUG_LEVEL` from sdkconfig_options.
   - Compile and upload the clean firmware.
4. Check physical wiring for Dallas DS18B20 on GPIO6.
5. Run `terraform apply` to reconcile live policy with Terraform state (the live policy was
   patched directly via CLI; `terraform apply` will update the Terraform-managed version to match).
