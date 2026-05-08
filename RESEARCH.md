# Research Links

Open questions for the current TLS debugging work.
Each section maps to a next step in [[README]].

Important: at the start of each session, use the WebSearch tool to search these questions
before relying on training data alone.
Training data has a knowledge cutoff and will miss recent GitHub issues, forum posts,
and version-specific workarounds.
The Google links below are starting points — run them via WebSearch, not just a browser.

---

## Reading the mbedtls debug output

When `CONFIG_MBEDTLS_DEBUG_LEVEL: "4"` is active, the device log will emit
verbose TLS handshake lines. These links help interpret what you see.

- [What mbedtls debug level 4 output looks like](https://www.google.com/search?q=mbedtls+debug+level+4+output+TLS+handshake+trace+example)
- [mbedtls ssl_handshake error codes reference](https://www.google.com/search?q=mbedtls+ssl_handshake+error+codes+list+-0x0000)
- [How to read ESP-IDF TLS handshake failure logs](https://www.google.com/search?q=esp-idf+mbedtls+TLS+handshake+debug+log+interpretation)
- [ESP-IDF esp_tls error 0x8008 causes](https://www.google.com/search?q=esp-idf+esp_tls+error+0x8008+ESP_ERR_MBEDTLS_SSL_HANDSHAKE_FAILED+cause)

---

## AWS IoT Core TLS requirements

AWS IoT Core enforces specific TLS versions and cipher suites.
Understanding what it requires narrows down what mbedtls must offer.

- [AWS IoT Core supported TLS cipher suites](https://www.google.com/search?q=aws+iot+core+supported+TLS+cipher+suites+1.2)
- [AWS IoT Core TLS 1.2 minimum requirements](https://www.google.com/search?q=aws+iot+core+TLS+1.2+requirements+certificate+authentication)
- [AWS IoT Core ECDSA certificate mutual TLS](https://www.google.com/search?q=aws+iot+core+ECDSA+P-256+mutual+TLS+device+certificate)
- [AWS IoT Core transport security documentation](https://www.google.com/search?q=aws+iot+core+transport+security+TLS+protocol+requirements+site:docs.aws.amazon.com)

---

## ESP32 mbedtls cipher suite configuration

The cipher suite mbedtls selects during the ClientHello must be one AWS accepts.
If there is a mismatch, the handshake fails at the ServerHello step.

- [ESP32 mbedtls ECDHE-ECDSA cipher suite sdkconfig](https://www.google.com/search?q=esp32+mbedtls+ECDHE+ECDSA+AES+GCM+cipher+suite+sdkconfig+enable)
- [ESP-IDF sdkconfig mbedtls cipher suite options](https://www.google.com/search?q=esp-idf+sdkconfig+CONFIG_MBEDTLS+cipher+suite+list+options)
- [ESP32 mbedtls TLS 1.2 cipher suite negotiation with AWS](https://www.google.com/search?q=esp32+mbedtls+TLS+1.2+cipher+suite+negotiation+AWS+IoT)
- [ECDHE-RSA vs ECDHE-ECDSA with ECDSA client certificate](https://www.google.com/search?q=TLS+1.2+ECDHE-RSA+vs+ECDHE-ECDSA+cipher+suite+ECDSA+client+certificate)

---

## Enabling TLS 1.3 on ESP-IDF

If TLS 1.2 remains broken, TLS 1.3 is worth trying.
AWS IoT Core supports TLS 1.3 and mbedtls 3.x has partial support.

- [ESP-IDF enable TLS 1.3 CONFIG_MBEDTLS_SSL_PROTO_TLS1_3](https://www.google.com/search?q=esp-idf+CONFIG_MBEDTLS_SSL_PROTO_TLS1_3+enable+TLS+1.3)
- [mbedtls 3.x TLS 1.3 support status and limitations](https://www.google.com/search?q=mbedtls+3+TLS+1.3+support+status+limitations+esp32)
- [ESPHome ESP-IDF TLS 1.3 MQTT](https://www.google.com/search?q=esphome+esp-idf+TLS+1.3+mqtt+aws+iot)
- [AWS IoT Core TLS 1.3 support](https://www.google.com/search?q=aws+iot+core+TLS+1.3+support+announcement)

---

## Community reports of the same failure pattern

Others have likely hit this exact pairing of ESP32 mbedtls + AWS IoT Core.

- [ESP32 AWS IoT MQTT TLS handshake failed](https://www.google.com/search?q=esp32+aws+iot+core+MQTT+TLS+handshake+failed+0x8008)
- [ESPHome AWS IoT Core MQTT TLS connection refused](https://www.google.com/search?q=esphome+aws+iot+core+mqtt+tls+connection+refused+handshake)
- [ESP-IDF AWS IoT Core ECDSA certificate TLS failure](https://www.google.com/search?q=esp-idf+aws+iot+core+ECDSA+certificate+TLS+failure+mbedtls)
- [mosquitto works but ESP32 fails TLS same certificate](https://www.google.com/search?q=mosquitto+connects+but+esp32+fails+TLS+same+certificate+aws+iot)

---

## Dallas DS18B20 sensor not found on GPIO6

Separate from the TLS issue.
The 1-wire sensor enumerates zero devices despite pullup being enabled in firmware.

- [ESPHome Dallas DS18B20 no devices found GPIO](https://www.google.com/search?q=esphome+dallas+ds18b20+found+no+devices+GPIO+one+wire)
- [ESP32-C3 GPIO6 1-wire pullup requirements](https://www.google.com/search?q=esp32-c3+GPIO6+one+wire+dallas+pullup+resistor+requirements)
- [Apollo TEMP-1 DS18B20 wiring pinout](https://www.google.com/search?q=Apollo+TEMP-1+ESP32+temperature+sensor+DS18B20+wiring+pinout)
- [ESPHome one_wire platform gpio pullup external resistor](https://www.google.com/search?q=esphome+one_wire+gpio+pullup+external+resistor+4.7k+dallas)
