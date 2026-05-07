# diminutivedragon

Direct-to-AWS telemetry for Apollo TEMP-1 using ESPHome and AWS IoT Core.

## Project Status: ACTIVE (Testing Phase)

AWS infrastructure is deployed and certificates are in place.
Goal: get temp1_kitchen device talking to AWS IoT Core.

## Current State

- AWS Infrastructure: deployed (IoT thing, certificate, policy, DynamoDB, topic rule)
- Certificates: extracted to `esphome/certs/` (device-cert.pem, device-key.pem, AmazonRootCA1.pem)
- Secrets: `esphome/secrets.yaml` populated with WiFi credentials and IoT endpoint
- Firmware: not yet compiled or flashed

## Known Issue: IoT Policy Missing Command Topic Permissions

The device config (`temp1.yaml`) subscribes to `dt/temp-1/temp1_kitchen/command`, but the
IoT policy in `terraform/modules/iot_device/main.tf` only allows Subscribe/Receive on
`$aws/things/temp1_kitchen/shadow/*` topics.

This will cause subscription to the command topic to be rejected by AWS.
For now this only affects inbound commands; telemetry publish should still work.

## Next Steps

### 1. Compile Firmware
```bash
just compile
```

### 2. Flash Device
Connect the Apollo TEMP-1 via USB. ESPHome OTA or serial flash:
```bash
esphome upload esphome/temp1.yaml
```
(No `just flash` target yet — add one once compile is confirmed working.)

### 3. Verify Connectivity
Check AWS IoT Core MQTT test client for messages on `dt/temp-1/temp1_kitchen/telemetry`.
Check DynamoDB table `temp1_telemetry` for incoming rows.

### 4. Fix Command Topic Policy (optional)
Add Subscribe/Receive permissions for `dt/temp-1/temp1_kitchen/command` to
`terraform/modules/iot_device/main.tf` then run `just deploy`.

## Management Commands

- `just deploy`: Provision infrastructure and extract local certificates.
- `just compile`: Build the ESPHome firmware via Docker.
- `just destroy`: Tear down all AWS resources and clean up local certs.
