# diminutivedragon

Direct-to-AWS telemetry for Apollo TEMP-1 using ESPHome and AWS IoT Core.

## Project Status: OFFLINE (Infrastructure Destroyed)
- **AWS Infrastructure:** Cleaned up to avoid costs. Ready for redeployment.
- **Certificates:** Local `esphome/certs/` directory removed.

## Immediate Next Steps (When you return)

### 1. Provision Infrastructure
Redeploy the AWS resources and extract fresh certificates:
```bash
just deploy
```

### 2. Finalize Secrets
Create/Update `esphome/secrets.yaml` in the project directory:
```yaml
wifi_ssid: "YOUR_WIFI_NAME"
wifi_password: "YOUR_WIFI_PASSWORD"
aws_iot_endpoint: "a2vukk6xfoz3is-ats.iot.us-west-2.amazonaws.com"
```

### 3. Flash the Device
Connect the Apollo TEMP-1 via USB and run the compilation:
```bash
just compile
```

## Management Commands
- `just deploy`: Provision infrastructure and extract local certificates.
- `just compile`: Build the ESPHome firmware.
- `just destroy`: Tear down all AWS resources and cleanup local certs.
