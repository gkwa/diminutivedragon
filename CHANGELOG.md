# Changelog

High-level record of progress by day.
For line-level detail, see `git log`.

---

## 2026-05-08

Status: research / debugging — no functional progress.

The TLS handshake failure (error 0x8008) persists despite correct ECDSA credentials.
The session was spent isolating the root cause:

- Rotated secrets.yaml to the freshly provisioned ECDSA P-256 cert and PKCS#8 private key.
- Verified the AWS configuration is 100% correct by running mosquitto_pub with the identical
  cert, key, client ID, and topic from outside the device — it connected and published successfully.
- Tried converting the EC private key from SEC1 format to PKCS#8 format — did not fix it.
- Added `skip_cert_cn_check: true` to firmware MQTT config — did not fix it.
- Confirmed the problem is isolated to the ESP32's mbedtls 3.x TLS 1.2 implementation.
- Added `CONFIG_MBEDTLS_DEBUG: "y"` and `CONFIG_MBEDTLS_DEBUG_LEVEL: "4"` to sdkconfig_options
  in temp1.yaml to enable verbose TLS handshake logging on next compile.
- Compiled the mbedtls debug firmware successfully (config_hash=0x6099544f,
  build_time=2026-05-08 16:52:45). Full rebuild took ~32 minutes due to sdkconfig change.

The debug firmware has not been uploaded to the device yet.
That is the immediate next step: `just upload device=192.168.1.113`, then read the logs.

---

## 2026-05-07

Status: significant real progress.

Multiple blockers resolved, device running stably for the first time:

- Fixed deterministic crash-loop on WiFi connect: increased Task Watchdog timeout to 30s
  (`CONFIG_ESP_TASK_WDT_TIMEOUT_S: "30"`).
  The ESP32-C3 RISC-V core was timing out during the TLS handshake before the watchdog
  could be fed.

- Switched Terraform to ECDSA P-256 certificates.
  RSA-2048 handshakes take ~10s on the RISC-V core; ECDSA takes ~1s.
  This was the likely contributor to the watchdog crash.

- Fixed AWS IoT policy to allow ESPHome's will topic and command subscription.
  Added `iot:RetainPublish` so the LWT (Last Will and Testament) message is accepted.
  Broadened policy to cover all topics prefixed with the device ID.

- Added OTA firmware upload: device flashes over WiFi on port 3232.
  No more USB cable required after the initial flash.

- Persisted PlatformIO and ESPHome build state on the host via Docker volume mounts.
  Incremental recompiles are now fast (seconds, not minutes).

- Added ESPHome native API (port 6053) so Home Assistant can read sensor values
  alongside the AWS MQTT pipeline.

- Added `just logs` recipe for live device log streaming.

---

## 2026-05-06

Status: initial scaffolding and first compilation.

- Terraform modules for AWS IoT Core: thing, ECDSA certificate, IoT policy, DynamoDB table,
  topic rule routing telemetry to DynamoDB.
- Justfile with `just deploy`, `just compile`, `just upload`, `just destroy`.
- ESPHome firmware config: MQTT/TLS to AWS IoT Core, Dallas DS18B20 temperature sensor on
  GPIO6, SNTP for timestamps, OTA update support.
- Docker-based compilation using the official ESPHome image.
- Certificate extraction from Terraform output into `esphome/certs/` and embedded into
  firmware via `secrets.yaml`.
- First successful firmware compile.
