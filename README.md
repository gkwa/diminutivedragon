# diminutivedragon

Direct-to-AWS telemetry for Apollo TEMP-1 using ESPHome and AWS IoT Core.

## Motivation

The Apollo TEMP-1 is an ESP32-C3 temperature sensor.
This project provisions the AWS backend and builds firmware so the device
publishes temperature readings directly to AWS IoT Core over MQTT/TLS,
which routes them into DynamoDB for storage.

The device also runs the ESPHome native API so Home Assistant can read
sensor values alongside AWS.

## ESPHome Internal MQTT Discovery Topics

This is the most non-obvious gotcha when connecting ESPHome to AWS IoT Core.

ESPHome's MQTT component uses three topics for its own internal device discovery protocol
(separate from Home Assistant MQTT autodiscovery).
These topics are always active regardless of the `discovery: false` setting in the YAML,
because they belong to ESPHome's own device management layer, not the HA integration layer.

The topics are:

| Topic | Direction | Purpose |
|---|---|---|
| `esphome/ping/{device_id}` | Subscribe | Responds to ESPHome CLI ping requests |
| `esphome/discover` | Subscribe | Responds to network-wide ESPHome discovery broadcasts |
| `esphome/discover/{device_id}` | Publish | Announces the device in response to discovery |

AWS IoT Core closes the TCP connection immediately (with no warning other than EOF) when a
PUBLISH to an unauthorized topic is received.
The error code `0x8008` (`ESP_ERR_MBEDTLS_SSL_HANDSHAKE_FAILED`) is misleading — the TLS
handshake is not the problem.
The connection looks like: CONNACK(0) → ~100ms → EOF.
The "100ms" is how long it takes AWS to process the CONNECT packet, send CONNACK, and then
receive and reject ESPHome's first PUBLISH to `esphome/discover/{device_id}`.

### How to diagnose this yourself

Enable AWS IoT Core CloudWatch logging:

1. Add `logs:PutLogEvents` / `logs:CreateLogGroup` / `logs:CreateLogStream` permissions to the
   role used in `aws iot set-v2-logging-options`.
2. Create the `AWSIotLogsV2` log group in CloudWatch.
3. Connect the device and check the log streams.

The CloudWatch entry that reveals the cause looks like:

```json
{"eventType": "Publish-In", "status": "Failure", "topicName": "esphome/discover/temp1_kitchen"}
{"eventType": "Disconnect",  "status": "Success",  "disconnectReason": "CLIENT_ERROR"}
```

### Policy fix

Add these entries to every ESPHome device policy:

```hcl
# Publish statement: add esphome/discover/{device_id}
"arn:aws:iot:*:*:topic/esphome/discover/${var.device_id}"

# Subscribe statement: add esphome/ping/{device_id} and esphome/discover
"arn:aws:iot:*:*:topicfilter/esphome/ping/${var.device_id}"
"arn:aws:iot:*:*:topicfilter/esphome/discover"

# Receive statement: add esphome/ping/{device_id} and esphome/discover
"arn:aws:iot:*:*:topic/esphome/ping/${var.device_id}"
"arn:aws:iot:*:*:topic/esphome/discover"
```

This is already done in `terraform/modules/iot_device/main.tf`.

### MQTT log spam side-effect

ESPHome also publishes every log message to `{device_id}/debug` with `retain: true` by default.
This clutters the retained message store on AWS IoT Core.
For production, disable MQTT logging by adding to the YAML:

```yaml
mqtt:
  log_topic: ""
```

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

### 0. Create SSM Parameters

Two SSM parameters must exist before `terraform apply` and before the annotation scripts work.
Neither is managed by Terraform — create them once out of band.

**Alert email** (free Standard String — read by Terraform at plan time):

```bash
aws ssm put-parameter --name /temp1/alert_email --value "you@example.com" --type String
```

**Grafana service account token** (free SecureString — read by annotation scripts at runtime):

```bash
aws ssm put-parameter --name /diminutivedragon/grafana_token --value "YOUR_GRAFANA_TOKEN" --type SecureString --region us-west-2
```

The Grafana token is also stored in `terraform/grafana.tfvars` (gitignored) for use by the
Terraform Grafana provider.
That file must exist before `terraform apply` regardless of whether the SSM parameter exists.

To update either parameter later, add `--overwrite` to the same command.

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

## Grafana Dashboard Rebuild

The committed export under `grafana/export/` can be loaded into an empty local Grafana in Docker.

Docker, just, uv and AWS credentials for `us-west-2` are required.

Export the live dashboard, data source settings, plugin versions and annotations.

```bash
just --justfile /Users/mtm/pdev/taylormonacelli/diminutivedragon/justfile grafana-export
```

Remove the local container, create an empty one and load the export.

```bash
just --justfile /Users/mtm/pdev/taylormonacelli/diminutivedragon/justfile grafana-rebuild
```

The dashboard is then at http://127.0.0.1:3300/d/tatmmtv with no login.

Check the local copy against the export, its temperature rows against live, and live against the export.

```bash
just --justfile /Users/mtm/pdev/taylormonacelli/diminutivedragon/justfile grafana-check
```

The check prints nothing and exits 0 when everything matches.

It exits 1 when the local rebuild is wrong, and 2 when only the live Grafana has changed since the last export.

Remove the local container when finished.

```bash
just --justfile /Users/mtm/pdev/taylormonacelli/diminutivedragon/justfile grafana-destroy
```

The temperature data source sends an `x-api-key` header, and the rebuild reads that key from the `temp1_grafana_proxy` Lambda configuration.

The key is visible to `docker inspect` while the local container exists.

The temperature readings are not in the repo, so the temperature panel needs the live API Gateway, Lambda and DynamoDB table.

The image and the Infinity plugin are downloaded from Docker Hub and grafana.com.

## Speeding Up Builds

Two directories are volume-mounted into Docker to persist state between builds:

- `~/.platformio` — ESP-IDF toolchain, libraries, and package cache (~2-4 GB).
  Delete with `rm -rf ~/.platformio` to reclaim disk; it re-downloads on next compile.
- `esphome/.esphome/` — ESPHome/PlatformIO build output (compiled objects, sdkconfig, firmware ELF).
  This is what makes incremental recompiles fast: only changed source files are rebuilt.
  It is inside the repo directory and excluded from git via `.gitignore`.

Both mounts are already wired up in the `compile` and `upload` justfile recipes.
If you see a full rebuild when you expected incremental, check that neither directory was deleted.

## Current Status (2026-05-10)

Device is at `192.168.1.113`, connected and stable.
Telemetry is publishing to DynamoDB every 60 seconds.

All blockers resolved:

- WDT crash on WiFi connect: fixed by `CONFIG_ESP_TASK_WDT_TIMEOUT_S: "30"`.
- Slow TLS: fixed by switching to ECDSA P-256 certs.
- ESPHome QoS-2 discovery disconnect: fixed by `discover_ip: false` (see below).
- Dallas DS18B20 "Found no devices!": fixed by adding GPIO5/GPIO7 switches.

Current cert: `bb5fc36d308cce7d5149a2aa09eb128ef3a3f92af781d88826c19bd5b642fa7e`

### ESPHome QoS-2 / AWS IoT Core incompatibility

ESPHome's internal IP discovery protocol (`discover_ip`) subscribes to `esphome/discover`
and `esphome/ping/{device_id}` with **QoS 2**, and publishes to `esphome/discover/{device_id}`
with **QoS 2**.

AWS IoT Core does not support QoS 2.
It rejects QoS 2 subscriptions with SUBACK 0x80 and disconnects the client on a QoS 2 publish.
This was the root cause of the CLIENT_ERROR reconnect loop that persisted despite the policy
being provably correct (`test-authorization` returned ALLOW; `mosquitto_sub` succeeded at QoS 0 and 1).

The `discover_ip` feature only serves the ESPHome CLI on the local network.
It has no value when the MQTT broker is AWS IoT Core.
Fix: `discover_ip: false` in the `mqtt:` block.

### What to do for any future ESPHome + AWS IoT Core project

Always set `discover_ip: false` in the `mqtt:` block.
ESPHome's QoS-2 discovery is incompatible with AWS IoT Core.

## Next Steps

1. **Clean up firmware for production.**
   In `esphome/temp1.yaml`:
   - Remove `skip_cert_cn_check: true` from the `mqtt:` block.
   - Remove `CONFIG_MBEDTLS_DEBUG: "y"` and `CONFIG_MBEDTLS_DEBUG_LEVEL: "4"` from `esphome.platformio.sdkconfig_options`.
   - Add `log_topic: ""` under `mqtt:` to disable the retained debug log spam.
   Then compile and upload:
   ```bash
   just compile
   just --set device 192.168.1.113 upload
   ```

2. ~~**Verify telemetry reaches DynamoDB.**~~ Confirmed 2026-05-10.
   `RuleExecution: Success` observed in CloudWatch at 00:09:40 UTC.

3. ~~**Fix Dallas DS18B20 wiring on GPIO6.**~~ Resolved 2026-05-09.
   Root cause was missing GPIO5/GPIO7 switches in firmware.
   Four DS18B20 sensors enumerate on every boot.
