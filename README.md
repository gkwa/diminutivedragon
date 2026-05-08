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
  -----BEGIN EC PRIVATE KEY-----
  ...content of esphome/certs/device-key.pem...
  -----END EC PRIVATE KEY-----
```

The IoT endpoint is visible in the AWS IoT Core console under Settings.
The cert and key come from `esphome/certs/device-cert.pem` and `esphome/certs/device-key.pem`
(written by `just deploy`).

Important: if secrets.yaml still has old RSA credentials after switching to ECDSA, the TLS
handshake will fail with error 0x8008 even though TCP connects successfully.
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

Build cache is persisted via `-v "$HOME/.platformio:/root/.platformio"` in the compile recipe.
This avoids a multi-minute full rebuild on every compile.
The `~/.platformio` directory will grow to 2-4 GB as toolchains accumulate.
Delete it with `rm -rf ~/.platformio` to reclaim disk space; it re-downloads on next compile.

## Current Status (2026-05-08)

The device is running stably (no crash-loops).

The WDT timeout was increased to 30s (`CONFIG_ESP_TASK_WDT_TIMEOUT_S: "30"`) which resolved the
deterministic crash that occurred immediately after WiFi connected.
Terraform was also switched to ECDSA (P-256) certificates, which are much faster to handshake
on the ESP32-C3 RISC-V core (~1s vs ~10s for RSA-2048).

Current blocker: MQTT TLS handshake fails with error `0x8008` (ESP_ERR_MBEDTLS_SSL_HANDSHAKE_FAILED).
The TCP connection to AWS IoT Core succeeds but the TLS handshake is rejected immediately (EOF from server).
The likely cause is stale RSA credentials in secrets.yaml: after the latest `just deploy` provisioned
new ECDSA certs, the firmware was recompiled but secrets.yaml was not updated with the new cert/key.
AWS rejects the old certificate because the IoT thing was destroyed and recreated.

## Next Steps

1. Update `esphome/secrets.yaml` with the new ECDSA cert and key from `esphome/certs/`
2. Run `just compile` to bake the new credentials into the firmware
3. Run `just upload device=192.168.1.113` to flash the device
4. Run `just logs device=192.168.1.113` and confirm MQTT connects without error
5. Verify temperature readings appear in DynamoDB (`temp1_telemetry` table)

Also: the Dallas temperature sensor reports "Found no devices!" on GPIO6.
The 1-wire pullup is enabled in firmware (`mode: input: true, pullup: true`).
If the sensor still does not enumerate after the firmware update, check the physical wiring.
