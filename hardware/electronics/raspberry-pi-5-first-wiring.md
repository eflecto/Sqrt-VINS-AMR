# Первое подключение датчиков к Raspberry Pi 5

Статус: предварительная схема для ручной сборки, обновлено 19 ноября 2026 года. Пользователь подтвердил уровень сигнала RC-приёмника 5 В. Перед подачей питания сверить надписи именно на платах. Нумерация ниже — **физические номера контактов** 40-контактного разъёма Pi, а не номера GPIO.

| Устройство/сигнал | Контакт Pi 5 |
|---|---|
| D435i | USB 3.0 (синий порт), без проводов к GPIO |
| Общая земля GNSS и магнитометра | 6 GND |
| Питание модуля GEP-M10Q при подтверждённом диапазоне 3,3–5 В | 1 (3V3) |
| GNSS TX → Pi RX | 33 (GPIO13 / RXD4), сигнал 3,3 В |
| GNSS RX ← Pi TX | 32 (GPIO12 / TXD4), сигнал 3,3 В |
| Магнитометр на GEP-M10Q: SDA | 3 (GPIO2 / I²C SDA) |
| Магнитометр на GEP-M10Q: SCL | 5 (GPIO3 / I²C SCL) |

Для отдельного модуля QMC5883L: VCC → pin 1 (3V3), GND → pin 6, SDA → pin 3, SCL → pin 5. Если магнитометр уже встроен в GEP-M10Q, отдельный модуль не нужен. Перед параллельным включением проверить адреса I²C. Чип QMC5883L рассчитан на 2,16–3,6 В; неизвестную плату нельзя питать от 5 В без проверки её схемы.

Для GNSS включить UART4 через `dtoverlay=uart4-pi5` без CTS/RTS. Для RC включить UART0 на контактах 8/10. Имена устройств проверить после перезагрузки. GNSS GEPRC заявлен с UART/UBX на 115200 бод; NMEA-драйвер ROS 2 потребует настройки NMEA-вывода либо другого драйвера UBX.

ELRS использует UART0. TX приёмника → согласователь 5→3,3 В → пин 10 (GPIO15 / RXD0). Для телеметрии пин 8 (GPIO14 / TXD0) → согласователь 3,3→5 В → RX приёмника. Общая земля обязательна. Выбирать согласователь, который поддерживает push-pull UART и скорость CRSF 420000 бод; пример подходящего класса — два направленно настроенных канала на SN74LVC1T45. Если это именно GEPRC ELRS 915M/2.4G C3 Gemini Xrossband, его инструкция указывает питание **5 В** и контакты `RX, TX, 5V, GND`; питание можно взять с контакта Pi 4 (5V), землю — с контакта 14 (GND) после проверки потребления и питания Pi. Точная модель платы пока не подтверждена. GPIO Pi не выдерживают 5 В.

Моторы BLDC, аккумулятор и силовые линии не подключать к GPIO напрямую; схема зависит от фактического драйвера/контроллера и питания.

Источники: [распиновка и ограничения Pi](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html), [настройка UART Pi 5](https://www.raspberrypi.com/documentation/computers/configuration.html), [GEP-M10 series](https://geprc.com/product/gep-m10-series-gps-module/), [даташит QMC5883L](https://www.qstcorp.com/upload/pdf/202512/13-52-04%20QMC5883L%20Datasheet%20Rev.%20B.pdf), [инструкция GEPRC ELRS C3 Gemini](https://geprc.com/wp-content/uploads/2026/01/ELRS-915M2.4G-C3-Gemini-Xrossband-Receiver.pdf), [схема UART ExpressLRS](https://www.expresslrs.org/quick-start/receivers/wiring-up/), [скорость CRSF ExpressLRS](https://www.expresslrs.org/quick-start/webui/), [согласователь уровней TI](https://www.ti.com/product/SN74LVC1T45).
