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
  secrets.yaml            WiFi credentials, AWS endpoint, and inline cert content (not committed)
```

## Workflow

### 1. Provision Infrastructure

```bash
just deploy
```

This runs `terraform apply` and creates the IoT thing, certificate, policy, DynamoDB table, and topic rule.

### 2. Populate Secrets

Create `esphome/secrets.yaml` with the following keys.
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
  ...device cert from terraform output device_certs...
  -----END CERTIFICATE-----
aws_device_key: |
  -----BEGIN RSA PRIVATE KEY-----
  ...private key from terraform output device_private_keys...
  -----END RSA PRIVATE KEY-----
```

The IoT endpoint is visible in the AWS IoT Core console under Settings.
Cert and key values come from `terraform output -json device_certs` and `terraform output -json device_private_keys`.

### 3. Compile Firmware

```bash
just compile
```

Runs the ESPHome Docker image against `temp1.yaml`.
Build cache lives inside the container and is discarded after each run.
To speed up incremental builds, mount `~/.platformio` as a persistent volume (see Speeding Up Builds below).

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

If the full firmware crashes on boot (see Known Issues), flash the minimal firmware first to get a stable OTA target, then flash the full firmware.

### 5. Tear Down

```bash
just destroy
```

Removes all AWS resources and deletes local certs.

## Speeding Up Builds

By default each `docker run` discards the PlatformIO build cache, so every compile rebuilds everything from source (several minutes).
To make incremental builds fast, persist the PlatformIO cache on the host:

```bash
docker run --rm \
  -v "$(pwd)/esphome:/config" \
  -v "$HOME/.platformio:/root/.platformio" \
  ghcr.io/esphome/esphome compile temp1.yaml
```

The `~/.platformio` directory will grow to 2–4 GB as toolchains and platform packages accumulate.
Delete it with `rm -rf ~/.platformio` to reclaim disk space; it re-downloads on next compile.

## Known Issues / Next Steps

The device (Apollo TEMP-1, ESP32-C3) crash-loops when running the full MQTT+TLS firmware.
The crash is deterministic and occurs immediately after WiFi connects.
The suspected cause is that RSA-2048 TLS handshake takes longer than the ESP-IDF task watchdog timeout (default 5 seconds) on the ESP32-C3 RISC-V core at 160 MHz.

What has been tried and confirmed working:
- AWS infrastructure is deployed and the IoT policy is correctly scoped (including `iot:RetainPublish` for the ESPHome LWT message)
- Certificate content is correctly embedded in firmware via `secrets.yaml` multiline strings
- `CONFIG_LWIP_MAX_SOCKETS: "20"` is required; the default of 10 is exhausted by WiFi + mDNS + API before MQTT gets a socket
- The minimal firmware (WiFi + ESPHome API only) runs stably on the device

Active investigation:
- Testing `CONFIG_ESP_TASK_WDT_TIMEOUT_S: "30"` in `sdkconfig_options` to give TLS more time to complete
- If WDT extension does not fix it, the next approach is to provision ECDSA certificates instead of RSA (much faster on RISC-V, reduces handshake time from ~10s to ~1s)

To provision ECDSA certs via Terraform, change `aws_iot_certificate` to use an externally generated EC key pair and pass the CSR, or use `tls_private_key` with `algorithm = "ECDSA"` and `ecdsa_curve = "P256"`.
