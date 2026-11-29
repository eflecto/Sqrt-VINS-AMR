# Android-пакет НСУ: проверка без телефона и пульта

20 ноября 2026. Архив [`ground_station/releases/sirius-nsu-android.zip`](../../ground_station/releases/sirius-nsu-android.zip) содержит Python-сервер, приёмник MSPv2/CRSF, адаптивный экран, локальные шрифты и `start_android.sh`. Он рассчитан на Android с Termux и получение UDP 14550 от GX12 TX Backpack непосредственно на телефоне.

SHA-256 архива после добавления инструкции для GX12 и Android: `672EE1255FD8C15271A3FA2F651117E82AB6A590775ADF5CCFF63ED070B57B0A`.

Проверено на Raspberry Pi 5 с Ubuntu 24.04 как доступной Linux-среде: архив скопирован на Pi, распакован стандартным `python3 -m zipfile`, затем запущен [`tests/smoke_android_package.py`](../smoke_android_package.py) на отдельных портах 18766/14551. Скрипт поднял сервер из архива, передал синтетический MSPv2/CRSF пакет со статусом `LAN TEST` по UDP, прочитал его по HTTP, проверил `connected=true`, `packets=1`, `invalid=0` и доступность HTML. Результат: `ANDROID_PACKAGE_SMOKE_PASS`. Процесс тестового сервера завершён; штатные ROS-узлы не затронуты.

Это подтверждает работоспособность архива на Linux/Python и локального UDP→HTTP тракта. На пользовательском Android-смартфоне Termux, получение Wi-Fi broadcast, работа в фоне и реальный GX12 **не проверены**. APK не собран: Android SDK и Java/Gradle в среде разработки отсутствуют. Для телефона через браузер ноутбука отдельный Android-пакет не нужен.

После обновления инструкции и сообщения о локальном адресе архив повторно распакован и проверен тем же smoke-скриптом на Windows: `ANDROID_PACKAGE_SMOKE_PASS`; четыре теста `test_ground_station.py` прошли. Это также не является проверкой на Android или по радиоканалу.
