# Research Links

Open questions for ongoing work.
Each section maps to a next step in README.

Important: at the start of each session, use the WebSearch tool to search these questions
before relying on training data alone.
Training data has a knowledge cutoff and will miss recent GitHub issues, forum posts,
and version-specific workarounds.
The Google links below are starting points — run them via WebSearch, not just a browser.

---

## RESOLVED: TLS handshake failure (0x8008)

Root cause found 2026-05-09: not a TLS problem at all.
ESPHome publishes to `esphome/discover/{device_id}` immediately after CONNACK.
That topic was not in the AWS IoT policy, causing an immediate CLIENT_ERROR disconnect.
Diagnosed via CloudWatch `AWSIotLogsV2` log group.
Fix: added esphome/* topics to Terraform policy and pushed as policy v3.
See CHANGELOG 2026-05-09 and README "ESPHome Internal MQTT Discovery Topics" section.

---

## RESOLVED: MQTT CLIENT_ERROR disconnect (2026-05-10)

Root cause: ESPHome's `discover_ip` feature subscribes to `esphome/discover` and
`esphome/ping/{device_id}` with QoS 2, and publishes to `esphome/discover/{device_id}`
with QoS 2. AWS IoT Core does not support QoS 2.

Fix: `discover_ip: false` in the `mqtt:` block.
The policy itself was always correct — `mosquitto_sub` at QoS 0 and 1 both succeeded.
The misleading `test-authorization ALLOW` vs CloudWatch Failure contradiction was because
`test-authorization` does not simulate QoS-level evaluation.

---

## RESOLVED: Verifying DynamoDB receives telemetry (2026-05-10)

Confirmed via CloudWatch at 00:09:40 UTC 2026-05-10:
- Publish to `dt/temp-1/temp1_kitchen/telemetry`: Success
- RuleMatch and RuleExecution: Success
- DynamoDB write: Success

---

## Idea: batch metrics parquet aggregation

Sketch of how to collect 24h of DynamoDB temperature readings and write them to parquet for run-length encoding compression.

[diminutivedragon batch metrics parquet aggregation](obsidian://open?vault=Obsidian%20Vault&file=diminutivedragon%20batch%20metrics%20parquet%20aggregation)

---

## Dallas DS18B20 sensor not found on GPIO6

Separate from the MQTT issue.
The 1-wire sensor enumerates zero devices despite pullup being enabled in firmware.
Physical wiring needs to be checked.

- [ESPHome Dallas DS18B20 no devices found GPIO](https://www.google.com/search?q=esphome+dallas+ds18b20+found+no+devices+GPIO+one+wire)
- [ESP32-C3 GPIO6 1-wire pullup requirements](https://www.google.com/search?q=esp32-c3+GPIO6+one+wire+dallas+pullup+resistor+requirements)
- [Apollo TEMP-1 DS18B20 wiring pinout](https://www.google.com/search?q=Apollo+TEMP-1+ESP32+temperature+sensor+DS18B20+wiring+pinout)
- [ESPHome one_wire platform gpio pullup external resistor](https://www.google.com/search?q=esphome+one_wire+gpio+pullup+external+resistor+4.7k+dallas)

---

## Removing debug flags from production firmware

The current firmware has debug flags that need to be stripped before production.

- [ESPHome sdkconfig remove mbedtls debug flags](https://www.google.com/search?q=esphome+remove+CONFIG_MBEDTLS_DEBUG+sdkconfig_options+production)
- [ESPHome skip_cert_cn_check security implications](https://www.google.com/search?q=esphome+mqtt+skip_cert_cn_check+security+what+it+disables)
- [ESPHome mqtt log_topic disable](https://www.google.com/search?q=esphome+mqtt+log_topic+empty+disable+retained+messages)
