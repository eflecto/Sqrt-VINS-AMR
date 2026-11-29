# Первая НСУ: CRSF-телеметрия через GX12 TX Backpack

Статус: реализованный **прототип приёма и отображения**, 20 ноября 2026. Выбор для текущего режима, пока приёмник работает на CRSF. Реальная радиопроверка GX12 и мобильного устройства не выполнена, поскольку пульт выключен. [Код](../../ground_station/README.md) · [Локальные проверки](../../tests/results/2026-11-20-ground-station-local.md) · [технические первоисточники](../../research/papers/2026-11-20-crsf-backpack-telemetry.md).

## Решение

```text
Pi 5: GNSS → ROS 2 → CRSF GPS/статус → UART RX приёмника
                                        ↓
                                ELRS, 2–4 км цель испытаний
                                        ↓
GX12 TX Backpack → Wi-Fi рядом с оператором → UDP 14550 → НСУ
                                                          ├─ экран ноутбука
                                                          └─ экран телефона в той же сети
```

На ноутбуке или Android с Python работает один небольшой шлюз на стандартной библиотеке Python. Он принимает MSPv2 `0x11`, проверяет CRC внешнего и внутреннего CRSF-кадра и отдаёт JSON по HTTP. Один адаптивный браузерный экран показывает положение, последние точки, GPS, статус и диагностику. Отдельные измерения имеют срок годности. Черновик A/B сохраняется в браузере и выгружается JSON. Он **не отправляется на робота**.

## Подтверждённое источниками

- [ExpressLRS Backpack PR #211](https://github.com/ExpressLRS/Backpack/pull/211/files): TX Backpack передаёт телеметрический MSP-пакет в Wi-Fi UDP broadcast. [`Tx_main.cpp`](https://github.com/ExpressLRS/Backpack/blob/master/src/Tx_main.cpp) вызывает `msp.convertToByteArray` для `MSP_ELRS_BACKPACK_CRSF_TLM` и отправляет результат. В исходнике [MSP encoder](https://github.com/ExpressLRS/Backpack/blob/master/lib/MSP/msp.cpp) показаны `$X`, байт направления, little-endian заголовок `flags/function/size` и CRC8 DVB-S2. Внутри `payload` лежит целый CRSF-кадр. Константа команды `0x11` задана [в `msptypes.h`](https://github.com/ExpressLRS/Backpack/blob/master/lib/MSP/msptypes.h).
- [Мишень GX12 в Backpack](https://github.com/ExpressLRS/Backpack/blob/master/hardware/targets.json) — `ESP32C3_TX_Backpack`; [сборка ESP32-C3](https://github.com/ExpressLRS/Backpack/blob/master/targets/txbp_esp.ini) содержит `MAVLINK_ENABLED`, нужный для Wi-Fi UDP-сервиса в исходнике.
- [Инструкция автора функции](https://github.com/xNuclearSquirrel/SquirrelCast-Public/blob/main/manuals/receiving-telemetry-from-elrs-backpack-over-wifi.md): рабочий режим задаётся в ELRS Lua `Backpack → Telemetry → WiFi`; порт по умолчанию 14550, Backpack и клиент должны быть в одной локальной Wi-Fi сети. Автор рекомендует Backpack 1.5.7+, а [release 1.5.8](https://github.com/ExpressLRS/Backpack/releases) содержит исправление TLM Wi-Fi. Версия на нашем GX12 неизвестна.
- [TBS CRSF specification](https://github.com/tbs-fpv/tbs-crsf-spec/blob/main/crsf.md): кадры GPS, текстового режима, батареи и link statistics, CRC8 DVB-S2.

## Почему так и компромиссы

Доступный GX12 остаётся ручным пультом, приёмник и действующий `/rc/state` не переключаются на MAVLink. Нагрузка парсинга вынесена на устройство оператора; Pi только отправляет уже добавленные короткие CRSF-кадры по тому же UART. Для карты нужен интернет на операторском устройстве, но координаты и сетка работают без подложки. Браузер телефона не может слушать UDP сам, поэтому ему нужен шлюз на ноутбуке либо Python-сервер непосредственно на Android (Termux, ещё не проверено).

**Ограничение:** TX Backpack в данном CRSF-режиме передаёт поток к экрану в одну сторону. НСУ не обещает старт, паузу или загрузку задания по радио. Для этих действий остаётся [предложение MAVLink-шлюза](2026-11-20-ground-station-proposal.md); перед ним нужно проверить поддержку и обновление прошивок, безопасный менеджер режимов и подтверждение команд. Дальность 2–4 км — требование пользователя, а не результат испытания. Качество связи и батарея появятся только при наличии соответствующих CRSF-кадров; их нельзя выдумывать по GPS.

## Проверка

Протокол, UDP→HTTP, отказ CRC и устаревание полей проверены локально тестом. В браузере проверены десктопная и мобильная компоновка при синтетическом GNSS. На Pi проверен ROS-узел отправки CRSF через псевдотерминал без радиосвязи. Следующая аппаратная проверка: включить связанный GX12, убедиться в прошивке Backpack 1.5.8+, включить Telemetry WiFi, подключить устройство оператора, увидеть входящие UDP 14550 и изменение GNSS/статуса. Сравнить координаты с данными Pi и убедиться, что при выключении пульта экран за 5 с показывает потерю потока.
