# ROS 2-граф Sirius Robot (исправленное предложение)

Предложение от 19 ноября 2026 года. Таблицы ниже описывают целевой граф. Для первого этапа подготовлены [исходники узлов датчиков](../../ROS2/README.md). [Данные GNSS, RC, магнитометра](../../tests/results/2026-11-19-rpi5-uart-i2c.md) и [ROS-потоки D435i](../../tests/results/2026-11-19-d435i-ros2.md) проверялись на Raspberry Pi 5. Работа без лидара. Выбор VIO/SLAM, модели детекции, регулятора и привода остаётся открытым.

## Пакеты рабочего пространства `ROS2/`

| Пакет | Исполняемые узлы / содержимое | Статус |
|---|---|---|
| `sirius_interfaces` | `RcState.msg` (Header, 16 каналов, качество и валидность), `TrackedPerson.msg` (Header, ID, поза с ковариацией, уверенность, валидность), `SystemMode.msg` (режим и причина) | создать до узлов-потребителей |
| `sirius_description` | URDF/Xacro, `robot_state_publisher` конфигурация, статические крепления датчиков | геометрия пока не измерена |
| `sirius_bringup` | `sensors.launch.py`, `manual.launch.py`, `follow.launch.py`; YAML параметров и remappings | создать |
| `sirius_sensors` | `qmc5883l_node`; GNSS-обёртка только после определения UBX/NMEA | создать |
| `sirius_rc` | `crsf_reader_node`, `rc_teleop_node` | основа CRSF-парсера исследована, код не перенесён |
| `sirius_drive` | `motor_bridge_node` и публикация колёсной одометрии | протокол мотоконтроллера неизвестен |
| `sirius_perception` | `person_detector_node`, `person_tracker_node`, `person_depth_node` | модель и производительность открыты |
| `sirius_follow` | `path_recorder_node`, `path_controller_node` | алгоритм ведения не выбран |
| `sirius_safety` | `mode_manager_node`, `cmd_mux_node`, `safety_supervisor_node` | создать и испытать до включения моторов |

Это предложенные имена наших пакетов, а не утверждение об их существовании в установленном ROS 2. Готовые внешние пакеты: `realsense2_camera` (установлен), `nmea_navsat_driver` (установлен, годится только при NMEA), `robot_localization` (кандидат, рабочая конфигурация не сделана), `nav2_collision_monitor` (кандидат, в базовую установку не входил). Для интерфейса детекций потребуется проверить и установить `vision_msgs` в Jazzy; он не был частью проверенной базовой установки.

## Запускаемые узлы и конкретные интерфейсы

`/camera/camera/...` ниже — имена из документации RealSense ROS; фактический граф и параметры D435i проверить после подключения. Для собственных топиков задана целевая схема имён.

| Пакет → узел | Подписки / устройство | Публикации: топик (`тип`) | Владелец функции |
|---|---|---|---|
| `realsense2_camera` → `/camera/camera` | USB D435i | `/camera/camera/color/image_raw` (`sensor_msgs/msg/Image`), `/camera/camera/color/camera_info` (`sensor_msgs/msg/CameraInfo`), `/camera/camera/aligned_depth_to_color/image_raw` (`sensor_msgs/msg/Image` при `align_depth.enable`), `/camera/camera/imu` (`sensor_msgs/msg/Imu` при включённых gyro/accel и объединении), `/camera/camera/depth/color/points` (`sensor_msgs/msg/PointCloud2` при `pointcloud.enable`) | Только драйвер камеры. |
| `sirius_sensors` → `/qmc5883l_node` | `/dev/i2c-1`, адрес после сканирования | `/sensors/mag` (`sensor_msgs/msg/MagneticField`), `/diagnostics` (`diagnostic_msgs/msg/DiagnosticArray`) | Сырые данные магнитометра, без самостоятельной ориентации робота. |
| GNSS-драйвер → `/gnss_node` | Последовательный порт GEP-M10Q | `/sensors/gnss/fix` (`sensor_msgs/msg/NavSatFix`), `/diagnostics` | Для UBX нужен совместимый драйвер; если устройство переключено на NMEA, можно использовать установленный `nmea_navsat_driver`. |
| `sirius_rc` → `/crsf_reader_node` | Отдельный UART 420000 бод, после согласования уровней | `/rc/state` (`sirius_interfaces/msg/RcState`), `/diagnostics` (`diagnostic_msgs/msg/DiagnosticArray`) | Проверка длины/CRC, 16 каналов, link quality и времени последнего валидного кадра. Источник идей — PX4 CRSF, не весь PX4. |
| `sirius_rc` → `/rc_teleop_node` | `/rc/state` | `/cmd_vel_manual` (`geometry_msgs/msg/Twist`), `/rc/enable` (`std_msgs/msg/Bool`) | Маппинг стиков, переключателя режима и deadman; публикует ноль/нет разрешения при потере связи. |
| `sirius_drive` → `/motor_bridge_node` | **только** `/cmd_vel` (`geometry_msgs/msg/Twist`) | `/wheel/odom` (`nav_msgs/msg/Odometry`), `/drive/estop` (`std_msgs/msg/Bool`), `/diagnostics` (`diagnostic_msgs/msg/DiagnosticArray`) | Команда в прошивку; датчики Холла в одометрию. Аппаратный стоп подключается к контроллеру и лишь отражается в ROS. Здесь не публиковать TF `odom → base_link`. Собственный watchdog прошивки обязателен. |
| кандидат `robot_localization` → `/ekf_filter_node` | `/wheel/odom`, `/camera/camera/imu`, позже `/visual/odom` | `/odometry/filtered` (`nav_msgs/msg/Odometry`), TF `odom → base_link` | Единственный владелец локального TF после настройки и проверки фильтра; до этого локализацию не выдавать как достоверную. |
| ещё не выбранный VIO/SLAM → `/visual_odometry_node` | Изображения/глубина/IMU | `/visual/odom` (`nav_msgs/msg/Odometry`) или другой согласованный выход | Алгоритм выбирается после замеров Pi. `map → odom` публикует только выбранная глобальная локализация, если она появится. |
| `sirius_perception` → `/person_detector_node` | RGB и запрос детекции | `/perception/detections` (`vision_msgs/msg/Detection2DArray`) | Выбрано семейство YOLO. Актуальные контракты трекера, пути и команды контроллера для миссии следования — в [уточнении от 20 ноября](../decisions/2026-11-20-person-following-yolo.md). Остальные строки ниже отражают первоначальный вариант от 19 ноября. |
| `sirius_perception` → `/person_tracker_node` | `/perception/detections`, RGB | `/perception/target_2d` (`vision_msgs/msg/Detection2D`), `/diagnostics` (`diagnostic_msgs/msg/DiagnosticArray`) | Удержание идентичности выбранного человека; выбор и потеря цели. |
| `sirius_perception` → `/person_depth_node` | `/perception/target_2d`, выровненная глубина, `CameraInfo`, TF | `/person/pose` (`sirius_interfaces/msg/TrackedPerson`) | 3D-положение с `header.stamp`, `frame_id`, ID, уверенностью и ковариацией; недостоверная глубина отмечается явно. |
| `sirius_follow` → `/path_recorder_node` | `/person/pose`, TF и `/odometry/filtered` | `/person/path` (`nav_msgs/msg/Path` в `odom`), `/diagnostics` (`diagnostic_msgs/msg/DiagnosticArray`) | Упорядоченная история пути человека; локальный путь не пересчитывается автоматически при будущей коррекции `map`. |
| `sirius_follow` → `/path_controller_node` | `/person/path`, `/odometry/filtered` | `/cmd_vel_follow` (`geometry_msgs/msg/Twist`) | Команда по пройденной человеком траектории; контроллер пока не выбран. |
| `sirius_safety` → `/mode_manager_node` | `/rc/state`, `/rc/enable`, `/person/pose`, `/odometry/filtered`, `/diagnostics`, `/drive/estop` | `/system/mode` (`sirius_interfaces/msg/SystemMode`) | Состояния `DISARMED`, `MANUAL`, `FOLLOW`, `FAULT` и причины переходов. |
| `sirius_safety` → `/cmd_mux_node` | `/system/mode`, `/cmd_vel_manual`, `/cmd_vel_follow` | `/cmd_vel_requested` (`geometry_msgs/msg/Twist`) | Единственный выбор ручной или автономной команды; проверяет свежесть каждого источника. |
| `sirius_safety` → `/safety_supervisor_node` | `/cmd_vel_requested`, облако глубины, `/system/mode`, статусы/возраст данных | **`/cmd_vel`** (`geometry_msgs/msg/Twist`), `/diagnostics` (`diagnostic_msgs/msg/DiagnosticArray`) | Единственный программный издатель конечной команды; остановка при препятствии, потере обязательного потока или неверном состоянии. |

Не ставить `path_controller_node`, RC-узел или GUI прямым издателем `/cmd_vel`. Если позже будет выбран `nav2_collision_monitor`, его нужно поставить последним издателем `/cmd_vel`, а `safety_supervisor_node` перенаправить на вход монитора. Одновременно двух издателей конечной команды быть не должно. Облако глубины покрывает только поле зрения камеры; оно не гарантирует обнаружение всех препятствий.

## TF, время и QoS

- `robot_state_publisher` владеет геометрией `base_link → camera_link` после измерения положения камеры. TF, уже публикуемые RealSense между собственными оптическими кадрами, не дублировать в URDF.
- `/ekf_filter_node`, если выбран, единолично публикует `odom → base_link`; драйвер колёс публикует только `nav_msgs/msg/Odometry`. `map → odom` отсутствует до выбора глобальной локализации. Такую цепочку рекомендует [Nav2 State Estimation](https://docs.nav2.org/rolling/getting_started/navigation_concepts/state_estimation/).
- У изображений, IMU, позы человека и одометрии сохранять метку **измерения**; для синхронизации RGB/глубины использовать подходящий message filter или механизм драйвера, а не предполагать совпадение времени получения.
- Подписчики камерных потоков используют совместимый с издателем Sensor Data QoS. Для команд `Twist` применяется контроль возраста на узле-получателе и отсутствие долговременного хранения (`volatile`); сам тип `Twist` не имеет timestamp, поэтому таймаут считается по времени получения. Для статуса RC/человека нужны `Header` и явный флаг валидности.

## Реальные границы внедрения

1. `sensors.launch.py`: D435i, GNSS, QMC5883L, CRSF; подтвердить имена устройств, уровни, частоты, QoS и ROS-топики; записать rosbag. Никаких команд мотору.
2. `manual.launch.py`: RC → teleop → mode/mux → safety → заглушка привода; проверить потерю RC, неверный CRC, старые команды и аппаратный стоп. Только затем подключать моторный контроллер.
3. `follow.launch.py`: локализация → 2D-детекция → выбранный человек → 3D-поза → путь → контроллер → тот же safety/motor pipeline. Перед движением измерить CPU/RAM/задержки на Pi 5 при одновременной работе.

Разделение сохраняет выбор VIO/SLAM, детектора и регулятора открытым. Полный Nav2 — возможная последующая альтернатива, но его не следует считать уже принятым ядром системы. Источники и ограничения: [исследование открытого кода](../../research/github/ros2-architecture-sources-2026-11-19.md), [работа о пути человека](../../research/papers/teach-by-showing-2026-11-19.md), [RealSense ROS](https://github.com/realsenseai/realsense-ros), [Nav2 Collision Monitor](https://docs.nav2.org/jazzy/configuration_and_development/configuration_guide/core_servers/collision_monitor/configuring_collision_monitor_node/).


