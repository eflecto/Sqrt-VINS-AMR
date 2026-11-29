# Код Backpack, изученный для НСУ

20 ноября 2026 года. Изучен репозиторий [ExpressLRS/Backpack](https://github.com/ExpressLRS/Backpack), ветка `master`, локально клонирован без изменения проекта. [Лицензия GPL-3.0](https://github.com/ExpressLRS/Backpack/blob/master/LICENSE). Мы не копируем код прошивки; интерфейс воспроизведён по публичному протоколу.

| Участок исходника | Что подтверждает |
|---|---|
| [`src/Tx_main.cpp`](https://github.com/ExpressLRS/Backpack/blob/master/src/Tx_main.cpp) | `MSP_ELRS_BACKPACK_CRSF_TLM` передаётся в Wi-Fi функцией `sendMSPViaWiFiUDP`, которая сериализует целый MSP-пакет. |
| [`lib/MSP/msp.cpp`](https://github.com/ExpressLRS/Backpack/blob/master/lib/MSP/msp.cpp) | MSPv2 native: `$X<` либо `$X>`, далее `flags:1`, `function:2 LE`, `size:2 LE`, payload, CRC8 `0xD5` по заголовку и payload. |
| [`lib/MSP/msptypes.h`](https://github.com/ExpressLRS/Backpack/blob/master/lib/MSP/msptypes.h) | Код функции телеметрии `0x11`. |
| [`src/Vrx_main.cpp`](https://github.com/ExpressLRS/Backpack/blob/master/src/Vrx_main.cpp) | В payload MSP лежит полный CRSF-кадр, тип на смещении 2; обрабатываются GPS, батарея и качество связи. |
| [`lib/WIFI/devWIFI.cpp`](https://github.com/ExpressLRS/Backpack/blob/master/lib/WIFI/devWIFI.cpp) | UDP broadcast на настроенный SendPort в сервисе `WIFI_SERVICE_MAVLINK_TX`; код компилируется при `MAVLINK_ENABLED`. |
| [`hardware/targets.json`](https://github.com/ExpressLRS/Backpack/blob/master/hardware/targets.json), [`targets/txbp_esp.ini`](https://github.com/ExpressLRS/Backpack/blob/master/targets/txbp_esp.ini) | GX12 имеет цель `ESP32C3_TX_Backpack`, соответствующая сборка включает `MAVLINK_ENABLED`. |

Состояние поддержки: [релизы Backpack](https://github.com/ExpressLRS/Backpack/releases) содержат функцию с 1.5.6 и исправление Wi-Fi TLM в 1.5.8; [авторская инструкция](https://github.com/xNuclearSquirrel/SquirrelCast-Public/blob/main/manuals/receiving-telemetry-from-elrs-backpack-over-wifi.md) рекомендует 1.5.7+. Точная версия установленной прошивки GX12 и реальные радиопакеты пока не осмотрены.

Применённое: формат пакета, порт и способ включения Wi-Fi. Не применённое: код отправки ESP, ESP-NOW, видеотелеметрия SquirrelCast, MAVLink-сервис. [Решение](../../docs/decisions/2026-11-20-nsu-crsf-dashboard.md).
