# Sirius: ROS 2 + Gazebo Harmonic

Это эксперимент для **наземного шестиколёсного** Sirius. Официальная пара: [Ubuntu 24.04, ROS 2 Jazzy, Gazebo Harmonic](https://gazebosim.org/docs/harmonic/ros_installation/). Pi 5B 8 GB / ARM64 — целевая конфигурация; 30 FPS в реальном времени на ней ещё не гарантируются. Симулятор можно запустить на отдельном ПК с Noble; на Pi записывать или воспроизводить ROS-потоки. Интерфейс ROS остаётся тем же.

## Что связано

```text
  Gazebo: IMU 200 Hz ─► Filter ──────────────────► √VINS IMU propagation ─► odomimu
 stereo left/right 30 Hz ──────────────────────► √VINS visual update ────► poseimu
                  RGB 30 Hz ───────────────────► MP4 + таблица временных меток
                         odomimu + свежий poseimu
                                   │
                Observer_calc ◄────┼────► Control_calc_and_send (50 Hz)
                (zero_stub, 200 Hz)└─◄─────── [Л, П] в рад/с ────────────────┐
                                                     ├── Controller 1 / логический UART0
                                                     ├── Controller 2 / логический UART2
                                                     ├── Controller 3 / логический UART3
                                                     └── Twist → одна DiffDrive → 6 колёс
```

* SDF описывает геометрию и массу **модели**, не измеренное шасси: радиус колеса 80 мм, колея 500 мм, два борта по три шарнира. [DiffDrive](https://gazebosim.org/api/sim/8/classgz_1_1sim_1_1systems_1_1DiffDrive.html) принимает одну команду скорости и управляет всеми шестью колёсами без трёх конкурирующих приводных плагинов. Калибровочные параметры CSV не могут бесшумно изменить геометрию SDF.
* В Gazebo датчики повторяют интерфейсы D435i, но не физику конкретного экземпляра. Калибровка стереопары здесь вычислена из поз SDF (база 95 мм, 640×480, fx/fy=430 px, нулевая дисторсия); реальную калибровку D435i сюда не подставляют. Отдельный RGB 424×240 при цели 30 Гц оставляет пропускную способность стереопаре; кадры RGB не участвуют в VIO. IMU совпадает по началу и осям с базой модели. `Filter` пропускает только валидные монотонные IMU-пакеты, не синтезирует выборки, сохраняет время измерения; альфа по умолчанию 1.0. Коэффициент меньше 1 включает экспериментальное сглаживание и добавляет запаздывание, не откалиброванное для √VINS.
* [√VINS](https://github.com/rpng/sqrtVINS/blob/30fafc89d89cfb896d06fdaa68fbda8545e02e9f/ov_srvins/src/ros/ROS2Visualizer.cpp) принимает стерео и IMU. `poseimu` — визуальные обновления, `odomimu` — прогноз с IMU на её временной сетке при наличии подписчика. 30 Гц и 200 Гц — входной номинал, не обещание частоты выходного оценивателя или скорости Pi. Для нулевой команды использованы также проверка свежести визуальной коррекции, валидность кватерниона, время измерения по `/clock` и возраст по локальным часам. Запуск ждёт не менее 5 секунд модельного времени для начальной неподвижной инициализации. Визуальная потеря не переключает робота на истинную позу Gazebo.
* `Observer_calc` пока публикует только три нуля (`alpha_rad,lambda_r,lambda_l`), это заглушка, не оценка реального проскальзывания. `ObserverParams.csv` задаёт явный режим, частоту, сроки свежести и коэффициент фильтра; `ControlParams.csv` содержит параметры модели и ограничения колёс. Маршрут `path.csv` задаёт x/y и профиль кривизны/скорости.
* UART0/2/3 — **логические** ярлыки, принятые ранее; это не физическое соответствие tty. Все три preview несут одну пару L/R. Только `/sirius_gz/drive/cmd_vel` передаётся в Gazebo. Нет доступа к физическим портам, запуска CRSF, RC, systemd или внешнего TCP-сервера. Для газебо-команд принят порядок [left,right]. В существующей офлайн-ветке `/sirius_exp/command` порядок другой, поэтому в обоих случаях проверяются имена JointState, а старые интерфейсы не перезаписываются.

## Запуск

На Ubuntu 24.04 с настроенным официальным репозиторием [ROS 2 Jazzy](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html):

```bash
sudo apt install ros-jazzy-ros-base ros-jazzy-ros-gz \
  python3-colcon-common-extensions ros-jazzy-rosbag2-storage-default-plugins ffmpeg
source /opt/ros/jazzy/setup.bash
cd ROS2
colcon build --symlink-install --packages-up-to sirius_gazebo_experiment
source install/setup.bash
export ROS_DOMAIN_ID=108  # выделенный локальный домен
ros2 launch sirius_gazebo_experiment sirius_gazebo.launch.py pose_source:=truth_smoke
```

Это проверяет физику модели с **явно выбранной истинной позой Gazebo**, а не VIO. Для окна Gazebo добавьте `gui:=true`. По умолчанию работает headless OGRE2, для некоторых машин нужны Mesa EGL и `LIBGL_ALWAYS_SOFTWARE=1`. Симуляция камеры требует работающего графического backend даже без окна.

Для режима с VIO потребуется ROS 2 overlay с `ov_core` и `ov_srvins` (проверить upstream `30fafc89` и наличие `run_subscribe_msckf` для своей Jazzy-сборки). Не подменяйте этот пакет узлом со «случайной» одометрией для демонстрации. Локальная калибровка VIO устанавливается вместе с пакетом. При внешнем overlay сначала подключите его:

```bash
source /путь/к/sqrtvins_ws/install/setup.bash
ros2 launch sirius_gazebo_experiment sirius_gazebo.launch.py pose_source:=sqrtvins
```

`sqrtvins` по умолчанию: отсутствие пакета останавливает запуск, отсутствие визуальной коррекции оставляет команду нулевой. Есть аргументы `path_csv`, `observer_csv`, `control_csv`, `vio_config`, `output`, `record_bag`, `rgb_video`. Указывайте новый каталог `output`, не перезаписывая старый опыт. `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` ограничивает обнаружение ROS; отдельный `GZ_PARTITION` не соединяет две Gazebo-сессии. Данные состояния и истинная поза доступны и в режиме VIO для сравнения, но истина **никогда не подаётся на регулятор в этом режиме**.

## Файлы в выходном каталоге

| Блок | Файл |
| --- | --- |
| RGB | `RGBVideo_log.mp4` (30 FPS воспроизведения), `RGBVideo_timestamps.csv` (исходная метка кадра), `RGBVideo_result.txt` (счётчики пропусков и состояние кодировщика) |
| IMU | `IMU_log.csv` и `IMU_filtered.csv` с исходными метками и единицами |
| SQRTVINS | `SQRTVINS_pose.csv` (коррекции по камерам), `SQRTVINS_propagated.csv` (прогноз по IMU), с xyz/xyzw и stamp_ns; в truth-режиме этих файлов нет |
| Observer, Control | `Observer_log.csv`, `Control_log.csv` (последний статус на момент получения команды, не отдельная синхронизация по stamp) |
| Диагностика | `Gazebo_ground_truth.csv`, `pose_source.txt`; опционально `bag/` с сырыми сенсорами, выходами и `/clock` для точной временной привязки и ковариации VIO |

Закрытие профиля Ctrl+C финализирует MP4 и bag. Если были пропуски, MP4 само по себе не сохраняет интервалы времени; аналитика использует прилагаемый CSV или raw bag. Для режима VIO неподтверждённое в диаграмме YAML заменено датированным CSV и опциональным bag.

## Как проверить, а не просто запустить

В корне репозитория после сборки из ROS 2 overlay:

```bash
bash ROS2/src/sirius_gazebo_experiment/test/run_gazebo_smoke.sh truth_smoke
bash ROS2/src/sirius_gazebo_experiment/test/run_gazebo_smoke.sh sqrtvins
```

Свидетель не пишет команд. Он проверяет реальные ROS-сообщения и метки времени симуляции, диапазон частот камер/IMU/наблюдателя/регулятора, поворот всех шести шарниров, перемещение Gazebo, достижение цели, остановку 0/0 на трёх preview и запись CSV/MP4. Второй тест дополнительно требует реальные публикации `poseimu` и `odomimu`; подмена ground truth запрещена. `truth_smoke` полезен для раздельной диагностики: если он проходит, а VIO нет, проверяйте частоту изображений, их метки, калибровку, инициализацию и загруженность CPU. Ни один из этих тестов не подтверждает поведение физического ровера.
