# Sirius на Raspberry Pi 5

Ubuntu 24.04 64-bit, ROS 2 Jazzy, RealSense D435i. Эта ветка не меняет Gazebo и основную ветку. По умолчанию это **предпросмотр на реальном ROS**, UART не открываются. Точка доступа и разрешение на стендовый привод включаются отдельно; ни одно не запускается при загрузке.

## 1. Первый запуск без робота

С установленным ROS 2 Jazzy, из корня репозитория:

```bash
sudo apt install python3-colcon-common-extensions python3-serial
source /opt/ros/jazzy/setup.bash
cd ROS2
colcon build --symlink-install --packages-up-to sirius_pi_deploy
source install/setup.bash
python3 src/sirius_pi_deploy/tools/create_operator_token.py
ros2 launch sirius_pi_deploy pi.launch.py
```

Откройте **http://127.0.0.1:8765/** на Pi, введите показанный локально код оператора, нажмите «Разрешить», удерживайте и сдвиньте стик. Допустима клавиатура: фокус на стике, удерживать пробел и пользоваться стрелками. При отпускании режим разоружается; для следующего движения нужно снова нажать «Разрешить». Красная кнопка через браузер фиксирует программный стоп до отдельного сброса и повторного разрешения. При пропадании сообщений команды обнуляются за 250 мс плюс период ROS-таймера 25 мс в номинальном режиме. Это не физический E-stop и не обещание задержки Linux при перегрузке.

Из другого терминала (тот же workspace; установите `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`):

- `ros2 topic echo /sirius_pi/command` — нормированная пара L/R, не измеренные обороты.
- `ros2 topic echo /sirius_pi/status` — причина запрета, калибровка, свежесть VIO, состояние пульта.
- `/sirius_pi/{uart0,uart2,uart3}/preview` — три копии номинальной L/R рамки до индивидуальных знаков, **не отправка в порт**.

Код оператора хранится в `~/.config/sirius/operator.token`, права 0600. Скрипт не перезаписывает существующий файл.

## 2. Точка доступа Pi и телефон

Сначала прочитайте [локальную настройку и отмену AP](tools/HOTSPOT.md). Из консоли Pi, не через SSH, когда выделенный Wi‑Fi-интерфейс не занят текущей сетью:

```bash
sudo apt install dnsmasq-base
sudo bash src/sirius_pi_deploy/tools/sirius-hotspot.sh provision wlan0 Sirius-Rover
sudo bash src/sirius_pi_deploy/tools/sirius-hotspot.sh start
ros2 launch sirius_pi_deploy pi.launch.py bind:=10.42.71.1
```

На Android подключитесь к `Sirius-Rover` с заданным паролем и оставьте обычное DHCP. При предупреждении об отсутствии Интернета сохраните подключение, затем откройте **http://10.42.71.1:8765/**. DHCP работает только на WLAN точки, не рекламирует шлюз или DNS и не настраивает NAT. При недоступном DHCP используйте `start --static` и адрес телефона **10.42.71.2/24**. Пароль точки и код оператора разные; не публикуйте их. Пульт использует HTTP только внутри закрытой AP, слушает конкретный адрес, проверяет Origin/Host и не открывается в LAN/Интернет. Привязку AP не проксировать и не пробрасывать наружу. Отсоединение телефона само по себе не является физическим стопом.

Остановить сначала launch через Ctrl+C, затем с локальной консоли:
`sudo bash src/sirius_pi_deploy/tools/sirius-hotspot.sh stop`.
Автозапуск NetworkManager выключен. Инструкция по AP содержит обратимые команды восстановления, без массовой замены правил/сетей.

## 3. Настоящие D435i и √VINS без приводов

- Нужна **именно** D435i с серийным номером `947122071240` для включённой калибровки. Для другой камеры получите свой набор Kalibr и укажите её серийник, ожидаемые intrinsics и базу. Калибровку Gazebo не использовать.
- Используйте присутствовавший на этой Pi [профиль RealSense 4.59.1 и проверку USB 3/IIO](../../../tests/results/2026-11-19-d435i-ros2.md). Для пользователя, если нужно, примените [правило udev](../../../hardware/electronics/99-sirius-d435i.rules) через локального администратора. Не запускайте одновременно второй процесс RealSense.
- Для исходного √VINS после установки зависимостей можно выполнить `bash src/sirius_pi_deploy/tools/build_sqrtvins_pi.sh`: отдельная сборка коммита `30fafc89d89cfb896d06fdaa68fbda8545e02e9f` и проверенного патча совместимости Jazzy. Требуются также Eigen, Boost, OpenCV, ATLAS, SuiteSparse и ROS-пакеты cv_bridge, image_transport, message_filters, tf2_ros, tf2_geometry_msgs (точный apt-набор в существующем [Jazzy workflow](../../../.github/workflows/sirius-survey-ab.yml)). Скрипт не трогает уже существующий checkout. Если сборка есть, только подключите её `install/setup.bash`.

```bash
source /opt/ros/jazzy/setup.bash
source ~/sirius_sqrtvins_ws/install/setup.bash
source install/setup.bash
ros2 launch sirius_pi_deploy pi.launch.py camera:=true \
  config_path:="$(realpath ../data/calibration/d435i-947122071240/estimator_config.yaml)" \
  bind:=10.42.71.1 record_root:="$HOME/sirius-pi-logs"
```

Для первой проверки на Pi без AP можно убрать `bind:=...`. IR 640×480×30, D435i gyro 200 Гц + accel 63 Гц, линейная интерполяция в объединённый IMU; RGB 30 Гц отдельным `rgb:=true`. Запись MCAP без изображений по умолчанию; для анализа добавить `record_images:=true` и проверить свободное место. Нужен `ros-jazzy-rosbag2-storage-mcap` для записи. Оставьте машину неподвижной в первые 5–10 секунд. Проверьте две свежие ИК-темы, CameraInfo левой и правой, IMU, затем `/ov_srvins/poseimu` и `/ov_srvins/odomimu`.

Часы — реальные ROS stamps, lease — монотонное локальное время, без `/clock`. Пилот проверяет стереопару ≤2 мс и геометрию CameraInfo как **условие готовности**, а не как изменение внутреннего синхронизатора √VINS. Базовая камера имеет 50,33 мм и fx/fy ≈384,85 px. Наблюдатель маршрута остаётся заглушкой. Для отдельного маршрута только в предпросмотре задать `route_preview:=<CSV>` в системе методики и `imu_to_base:=x,y,z,qx,qy,qz,qw` по реально измеренному креплению; выходы `/sirius_exp/command` не подключены к веб-пульту/приводам. Gazebo-метки и его карта не запускаются на Pi; коррекция реальными метками потребует отдельной съёмки координат меток и проверки калибровки.

## 4. Граница между подготовкой и физической проверкой

Новые логические UART0/2/3 со слов владельца не равны `/dev/ttyAMA0/2/3` автоматически. В старом полевом наборе три контроллера были на CH340 (USB-хаб 1/3/4), а нативный UART0 использовался для CRSF. [Старый тест](../../../tests/results/2026-11-23-motor-hub-disconnect.md). Сверьте текущий кабельный жгут, консоль, уровни, устройство каждого контроллера, соответствие пар перед/середина/зад, полярность, прошивку **hoverboard4 FOC_CTRL/SPD_MODE/TANK_STEERING**, 115200 8N1 и фактический TTL/watchdog контроллера при разрыве провода. Команды SPD_MODE не равны оборотам; TRQ_MODE использовать нельзя. Сама Pi, сеть телефона и стендовые моторы этим CI не проверены.

Опциональный `mode:=lifted_bench` предназначен только **для вывешенного шасси с локальным оператором и физическим отключением питания под рукой**. Если стенд не подтверждён, оставьте `mode:=preview`. Шаблон [bench.example.json](tools/bench.example.json) намеренно не проходит проверку. Только после проверки оператор заполняет свой файл 0600, подтверждает отдельно `SIRIUS_CONFIRM_LIFTED_BENCH=YES`, задаёт `bench_manifest:=...` и включает реальную камеру; доступ с телефона дополнительно требует `SIRIUS_CONFIRM_AP_WHEELS_CLEAR=YES`. Запуск сам не разрешает движение. При потере VIO, отпускании стика, таймауте, зависании управляющего цикла, ошибке UART или стопе последующее движение не возобновляется само. Старую моторную службу предварительно остановить **явно** и проверить одного владельца каждого UART; новый launch ничего там не отключает. При потере питания/процесса/обрыве кабеля остановка зависит от проверенного встроенного watchdog и физической цепи. Маршрутный автопилот не может писать на UART.

Источники: [Raspberry Pi UART](https://www.raspberrypi.com/documentation/computers/configuration.html#configure-uarts), [RealSense ROS wrapper 4.59.1](https://github.com/realsenseai/realsense-ros/blob/4.59.1/realsense2_camera/launch/rs_launch.py), [ROS 2 Jazzy на Ubuntu](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html).
