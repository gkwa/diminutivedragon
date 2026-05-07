# diminutivedragon

Direct-to-AWS telemetry for Apollo TEMP-1 using ESPHome and AWS IoT Core.

## Motivation

The Apollo TEMP-1 is an ESP32-C3 temperature sensor.
This project provisions the AWS backend and builds firmware so the device
publishes temperature readings directly to AWS IoT Core over MQTT/TLS,
which routes them into DynamoDB for storage.

## Architecture

- Device authenticates to AWS IoT Core using mutual TLS (device certificate + private key + Amazon Root CA)
- Temperature readings publish to `dt/temp-1/{device_id}/telemetry`
- An IoT topic rule routes all telemetry into a DynamoDB table (`temp1_telemetry`)
- The device can receive commands on `dt/temp-1/{device_id}/command`

## Repository Structure

```
terraform/          AWS infrastructure (IoT thing, certificate, policy, DynamoDB, topic rule)
  modules/
    iot_core/       Shared resources: DynamoDB table, IAM role, topic rule
    iot_device/     Per-device resources: IoT thing, certificate, policy
esphome/
  temp1.yaml        ESPHome firmware config for the TEMP-1 device
  secrets.yaml      WiFi credentials and IoT endpoint (not committed)
  certs/            Device certificate, private key, Amazon Root CA (not committed)
```

## Workflow

### 1. Provision Infrastructure and Extract Certificates
```bash
just deploy
```

This runs `terraform apply`, then extracts the device certificate, private key, and Amazon Root CA
into `esphome/certs/` so the firmware build can embed them.

### 2. Populate Secrets
Create `esphome/secrets.yaml`:
```yaml
wifi_ssid: "YOUR_WIFI_NAME"
wifi_password: "YOUR_WIFI_PASSWORD"
aws_iot_endpoint: "YOUR_ENDPOINT.iot.us-west-2.amazonaws.com"
```

The IoT endpoint is visible in the AWS IoT Core console under Settings.

### 3. Compile Firmware
```bash
just compile
```

Runs the ESPHome Docker image against `temp1.yaml`.

### 4. Flash the Device
Connect the Apollo TEMP-1 via USB and upload the built firmware.

### 5. Tear Down
```bash
just destroy
```

Removes all AWS resources and deletes local certs.
