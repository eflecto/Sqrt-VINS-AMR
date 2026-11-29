# Подготовка Raspberry Pi 5: базовая среда

Дата: 18 ноября 2026 года. Статус: базовая программная среда установлена и проверена без датчиков.

## Исходное состояние

- Ubuntu 24.04.5 LTS, `aarch64`, ядро `6.8.0-1068-raspi`, Raspberry Pi 5 с 7.7 GiB RAM.
- Корневой раздел: 117 GiB, свободно около 105 GiB на момент проверки.
- ROS 2 отсутствовал. На USB видны клавиатура и мышь; RealSense, GNSS и UART-адаптеры не обнаружены. `/dev/i2c-1` существует.
- Пользователь `sirius_robot` состоял в группе `sudo`, но не `dialout`.

## Обоснование состава

Для Ubuntu 24.04/arm64 выбран пакетный ROS 2 Jazzy через официальный `ros2-apt-source`, базовый набор `ros-jazzy-ros-base` и `ros-dev-tools`. [Инструкция ROS 2](https://github.com/ros2/ros2_documentation/blob/rolling/source/Get-Started/Installation/Ubuntu-Install-Debs.rst) описывает эти пакеты и метод подключения репозитория. Пакет `ros-jazzy-realsense2-camera` доступен для `arm64`; [репозиторий обёртки RealSense](https://github.com/realsenseai/realsense-ros) публикуется под Apache-2.0. Это подготовка интерфейса камеры, а не подтверждение её работы. Установка отдельных алгоритмов локализации и слежения потребует исследования и измерений на Pi; выбор пока открыт.

Дополнительные пакеты: `vision-opencv`, `camera-calibration`, `nmea-navsat-driver`, `imu-tools`; Python OpenCV, NumPy, SciPy, serial, SMBus, GPIO; `i2c-tools`, `gpiod`, `gpsd`; компилятор и CMake. Для RealSense [librealsense](https://github.com/realsenseai/librealsense/blob/master/doc/installation.md) отмечает требования к ядру и USB; применимость к установленному Raspberry Pi будет проверена после подключения D435i.

## Выполненные действия и оставшиеся проверки

- Установлен пакет `ros2-apt-source` версии `1.3.0~noble`, `apt-get update` завершился с кодом `0`.
- В APT подтверждены кандидаты `ros-jazzy-ros-base`, `ros-jazzy-realsense2-camera`, `ros-jazzy-cv-bridge`, `ros-jazzy-nmea-navsat-driver`, `ros-jazzy-imu-tools` и `ros-jazzy-camera-calibration` для `arm64`.
- Основная установка завершилась с кодом `0`; дополнительная установка `ros-jazzy-rosbag2`, `ros-jazzy-image-tools`, `ros-jazzy-rqt-image-view` также с кодом `0`. Журналы на Pi: `/tmp/sirius-apt-install.log` и `/tmp/sirius-apt-extra.log`.
- `dpkg --audit` не сообщил о незавершённых настройках. `ros2 --help` и `ros2 bag --help` завершились с кодом `0`.
- В ROS доступны `realsense2_camera`, `nmea_navsat_driver`, `cv_bridge`, `camera_calibration`, `imu_tools`, `rosbag2`, `image_tools`.
- Python импортировал `cv2`, `numpy`, `scipy`, `serial`, `smbus`; OpenCV 4.6.0, NumPy 1.26.4, `cv2.ORB_create` доступен.
- Проверка `rclpy`: узел опубликовал строку `ok` и получил её подпиской (`ROS_PUBSUB_OK ['ok']`).
- Пользователь `sirius_robot` добавлен в группы `dialout` и `i2c`; новые права действуют после повторного входа. В `~/.bashrc` добавлена загрузка `/opt/ros/jazzy/setup.bash` при входе в интерактивную оболочку.
- Установлены `ros-jazzy-librealsense2` 2.59.1, `ros-jazzy-realsense2-camera` 4.59.1 и ROS-сообщения камеры. Утилита `rs-enumerate-devices` отсутствует; проверка камеры возможна через ROS-узел после подключения.

Датчики физически не подключены. Не проверены получение кадров и IMU от D435i, NMEA от GNSS, CRSF от ELRS, чтение QMC5883L и работа моторов. Конкретные UART/I²C порты и скорость, параметры камеры, прошивка и алгоритмы слежения/локализации остаются предметом дальнейших проверок. Установка пакетов не означает успешной работы всей системы или подтверждения производительности на Pi.
