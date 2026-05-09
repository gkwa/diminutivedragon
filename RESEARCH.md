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

## Verifying DynamoDB receives telemetry

Once MQTT connection is confirmed stable, verify the IoT topic rule is routing messages
to the DynamoDB table `temp1_telemetry`.

- [AWS IoT Core topic rule DynamoDB integration test](https://www.google.com/search?q=aws+iot+core+topic+rule+DynamoDB+verify+data+received+cli)
- [aws dynamodb scan query from CLI](https://www.google.com/search?q=aws+dynamodb+scan+table+cli+recent+items)
- [AWS IoT rule error action logging](https://www.google.com/search?q=aws+iot+rule+error+action+DynamoDB+failed+cloudwatch+log)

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
