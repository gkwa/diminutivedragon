# diminutivedragon

Direct-to-AWS telemetry for Apollo TEMP-1 using ESPHome and AWS IoT Core.

## Project Status: ACTIVE
- **AWS Infrastructure:** Fully deployed.
  - IoT Thing: `temp1_kitchen`
  - DynamoDB Table: `temp1_telemetry`
  - IoT Rule: Routes `dt/temp-1/+/telemetry` to DynamoDB.
- **Certificates:** Extracted and ready in `esphome/certs/`.
  - `device-cert.pem`
  - `device-key.pem`
  - `AmazonRootCA1.pem`

## Immediate Next Steps (When you return)

### 1. Finalize Secrets
Create `esphome/secrets.yaml` in the project directory. Use the following values (WiFi needs your local info):

```yaml
wifi_ssid: "YOUR_WIFI_NAME"
wifi_password: "YOUR_WIFI_PASSWORD"
aws_iot_endpoint: "a2vukk6xfoz3is-ats.iot.us-west-2.amazonaws.com"
```

### 2. Flash the Device
Connect the Apollo TEMP-1 via USB and run the compilation:
```bash
just compile
```
This will bake the AWS certificates directly into the firmware so the device can connect securely without Home Assistant.

### 3. Verify Data Flow
Once flashed and powered, the device will post readings to the `temp1_telemetry` DynamoDB table.

## Management Commands
- `just deploy`: Refresh infrastructure and sync local certificates.
- `just compile`: Build the ESPHome firmware.
- `just destroy`: Tear down all AWS resources and cleanup local certs.
