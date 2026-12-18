# Узлы датчиков Sirius Robot

Рабочее пространство рассчитано на ROS 2 Jazzy. Пакеты находятся в `src/`. Для установленного комплекта датчиков применяется один запуск:

```bash
cd ~/sirius_ws
source /opt/ros/jazzy/setup.bash
colcon build --symlink-install --packages-up-to sirius_bringup
source install/setup.bash
ros2 launch sirius_bringup sensors.launch.py
```

Для одной лишь телеметрии GX12/НСУ без камеры и нагрузки YOLO:

```bash
ros2 launch sirius_bringup telemetry.launch.py
```

Этот запуск поднимает только `gnss_node` и `crsf_reader_node`. На текущем стенде без радиатора он предпочтителен для проверки радиоканала. [НСУ на ноутбуке/телефоне](../ground_station/README.md).

| Узел | Устройство | Топик и содержимое |
|---|---|---|
| gnss_node | UART4, 230400 бод | `/sensors/gnss/fix` — NavSatFix из UBX-NAV-PVT. Без решения публикует STATUS_NO_FIX и NaN. Высота 3D-решения относительно эллипсоида WGS84. |
| qmc5883l_node | I²C-1, 0x0D | `/sensors/mag` — MagneticField, три оси в теслах в системе датчика. Диапазон ±2 Гс, 10 Гц. |
| crsf_reader_node | UART0, 420000 бод | `/rc/state` — RcState с 16 сырыми каналами, свежестью и качеством радиолинии. Отчёт 50 Гц, последнее значение каналов может повторяться. |
| camera | D435i, USB 3 | `/camera/camera/color/image_raw`, `depth/image_rect_raw`, `aligned_depth_to_color/image_raw` и `imu` в пространстве камеры. |

В `gnss_node` добавлен `/sensors/gnss/pvt` (`sirius_interfaces/msg/GnssPvt`) с координатами, скоростью, направлением, высотой над MSL и числом использованных спутников из одного UBX NAV-PVT. При отсутствии действительного 3D-фикса числовые поля недействительны. `crsf_reader_node` использует этот топик для обратной телеметрии: краткий статус GNSS раз в 2 с и CRSF GPS до 1 Гц только при свежем 3D-фиксе. Параметр `telemetry_enabled` отключает передачу. Нужна двусторонняя линия UART0 через согласование уровней; доставка до GX12 пока не подтверждена. [Схема и ограничения](../docs/decisions/2026-11-20-crsf-telemetry.md).

У каждого собственного узла есть `/diagnostics`. Метки времени собственных драйверов соответствуют получению данных на Pi. RC-сообщение хранит время последнего принятого кадра каналов. По истечении 100 мс без нового кадра `channels_fresh=false`; качество старше 500 мс обозначается −1. `valid` требует свежих каналов и положительного свежего качества связи. Назначение стиков, калибровка компаса и TF креплений предстоят.

## Автозахват человека

В `sirius_perception` добавлен прототип YOLO26n в ONNX Runtime и OpenCV KCF. По выровненной глубине и RGB он оценивает нескольких кандидатов по положению в кадре, глубине и времени устойчивого наблюдения. Публикует `/perception/target_2d` типа `sirius_interfaces/msg/TargetTrack2D`. Координаты рамки выражены в пикселях исходного RGB. В сообщении есть оценка, глубина и время устойчивости на момент захвата. `source` показывает YOLO или KCF, а `last_detection` хранит время последней детекции YOLO. При потере состояние становится `LOST`. Сервис `/person_tracker_node/reset` начинает новый поиск и увеличивает ID при следующем захвате. [Формула и параметры](../docs/decisions/2026-11-20-weighted-autoselection.md).

Для запуска нужны ONNX Runtime и модель YOLO26n стороннего экспорта из [стендового протокола](../tests/results/2026-11-20-msmpt-s2-pi.md). После сборки `sirius_interfaces` и `sirius_perception` Python-процесс узла должен видеть ROS-пакеты и установленный `onnxruntime`. Параметры узла перечислены в [описании метода](../docs/decisions/2026-11-20-weighted-autoselection.md). Узел собран в основном workspace на Pi и проверен на 21 кадре S2 через ROS с повторной публикацией при отсутствии ответа. [Результаты и ограничения](../tests/results/2026-11-20-autolock-pi.md).

Параметр `reid_model_path` узла `person_tracker_node` задаёт путь к ONNX-модели повторного поиска проводника. На Pi установлена `~/sirius_ws/models/osnet-msmt17-b1.onnx`. После повторного захвата сохраняется прежний ID, подтверждённая детектором рамка публикуется с источником YOLO. Подробности и параметры приведены в [описании повторного захвата](../docs/decisions/2026-11-26-leader-reidentification.md).

Один узел можно запустить отдельно, например `ros2 run sirius_sensors gnss_node`. Для запуска камеры от обычного пользователя нужно [правило доступа D435i](../hardware/electronics/99-sirius-d435i.rules). [Стендовая проверка камеры](../tests/results/2026-11-19-d435i-ros2.md).

## Эксперимент «Сириус»: замкнутый контур без моторов

[Сборка, запуск, запись rosbag и границы проверки](src/sirius_control_experiment/README.md). Изолированный launch `ros2 launch sirius_control_experiment sirius.launch.py` объединяет позу, наблюдатель, регулятор и три предпросмотра UART. Существующий ручной режим не меняется.

## Sirius на Gazebo Harmonic

[Запуск одного ROS 2 графа, калибровка виртуальной стереопары, тесты и логи](src/sirius_gazebo_experiment/README.md). Пакет совместим с Jazzy и не открывает физические UART.
