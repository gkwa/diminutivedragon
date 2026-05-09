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

Device is at `192.168.1.113`, in a reconnect loop.
MQTT connects (TLS works, CONNACK received) but immediately disconnects with `CLIENT_ERROR`
because Subscribe to `esphome/discover` is denied at runtime.

Resolved issues:
- WDT crash on WiFi connect: fixed by increasing `CONFIG_ESP_TASK_WDT_TIMEOUT_S` to `"30"`.
- Slow TLS: fixed by switching Terraform to ECDSA P-256 certs (was RSA-2048).
- ESPHome internal MQTT discovery topics identified and added to IoT policy (see section above).
- `aws iot test-authorization` confirms the current cert IS authorized to subscribe to `esphome/discover`.

Active blocker (as of 2026-05-09 17:00):
Subscribe to `esphome/discover` is denied at runtime despite being explicitly allowed in the policy.
The policy (v4) contains both `topicfilter/esphome/discover` and `topicfilter/esphome/#` in the
Subscribe statement. `aws iot test-authorization` returns ALLOW. CloudWatch returns Failure.
Certificate rotation (new cert `bb5fc36d...`) did not help — new cert fails identically from
the first connection. This rules out a per-cert cache. The policy document cache on AWS IoT
Core edge nodes is the suspected cause, but certificate rotation should have bypassed it.

Current cert in `esphome/secrets.yaml`: `bb5fc36d308cce7d5149a2aa09eb128ef3a3f92af781d88826c19bd5b642fa7e`

Dallas temperature sensor: root cause found — GPIO5 (Accessory Power) and GPIO7 (sensor
selector) switches were missing from the firmware.
The probe jack has no supply voltage without GPIO5 HIGH, so the DS18B20 can never enumerate.
Both switches have been added to `temp1.yaml`; pending compile and OTA flash to verify.

## Next Steps

Resume from step 1.
Steps are ordered — do not skip ahead until the prior step is confirmed.

1. **Diagnose the `esphome/discover` subscribe denial with mosquitto.**
   This is the critical diagnostic: if `mosquitto_sub` with the same cert can subscribe to
   `esphome/discover`, the issue is ESPHome-specific (packet format, QoS, protocol flags).
   If mosquitto also fails, the policy is not being evaluated correctly and AWS Support is needed.
   ```bash
   mosquitto_sub \
     -h a2vukk6xfoz3is-ats.iot.us-west-2.amazonaws.com -p 8883 \
     --cafile esphome/certs/AmazonRootCA1.pem \
     --cert esphome/certs/device-cert.pem \
     --key esphome/certs/device-key-pkcs8.pem \
     -t 'esphome/discover' -d
   ```
   Expected: connects and stays connected.
   If it disconnects immediately: confirm the failure topic in CloudWatch, then contact AWS Support
   with the `test-authorization` output showing ALLOW vs CloudWatch showing Failure.

2. **If mosquitto succeeds (ESPHome-specific issue):**
   ESPHome is sending something in its SUBSCRIBE packet that AWS IoT Core rejects.
   Possible causes: QoS level, clean session interaction, or MQTT protocol version mismatch.
   Try adding `keepalive: 60` and `clean_session: false` to the `mqtt:` block in `temp1.yaml`,
   compile, and re-flash.

3. **Once MQTT is stable — verify telemetry reaches DynamoDB.**
   ```bash
   aws dynamodb scan --table-name temp1_telemetry --limit 5
   ```

4. **Clean up firmware for production.**
   In `esphome/temp1.yaml`:
   - Remove `skip_cert_cn_check: true` from the `mqtt:` block.
   - Remove `CONFIG_MBEDTLS_DEBUG: "y"` and `CONFIG_MBEDTLS_DEBUG_LEVEL: "4"` from `esphome.platformio.sdkconfig_options`.
   - Add `log_topic: ""` under `mqtt:` to disable the retained debug log spam.
   Then compile and upload:
   ```bash
   just compile
   just device=192.168.1.113 upload
   ```

5. **Verify DS18B20 enumerates after firmware fix.**
   GPIO5 (Accessory Power) and GPIO7 (sensor selector) were missing from `temp1.yaml`.
   Both are now added.
   Compile and OTA-flash, then watch logs for the sensor address instead of "Found no devices!".
   ```bash
   just compile
   just upload device=192.168.1.113
   just logs device=192.168.1.113
   ```
