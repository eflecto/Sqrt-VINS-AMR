# Источники рисунка «Сенсорная система робота „Сириус“»

## Образцы оформления

- Физические компоненты внутри общей границы платформы и голубая заливка — B. F. Abaza, *AI-Driven Dynamic Covariance for ROS 2 Mobile Robot Localization*, Sensors, 2025, рис. 3. [Оригинал](https://www.mdpi.com/1424-8220/25/10/3026#fig3-sensors-25-03026).
- Серые группы с вложенными белыми блоками и бирюзовые поля данных — C. Campos и др., *ORB-SLAM3*, IEEE Transactions on Robotics, 2021, рис. 1. [Рисунок в авторской версии, с. 5](https://arxiv.org/pdf/2007.11898#page=5).
- Красная пунктирная рамка с вынесенной подписью и направленные связи — T. Qin, P. Li, S. Shen, *VINS-Mono*, IEEE Transactions on Robotics, 2018, рис. 2. В схеме «Сириуса» рамка объединяет топики с общим префиксом. [Рисунок в авторской версии, с. 3](https://arxiv.org/pdf/1708.03852#page=3).

## Оборудование и стендовые данные

| Файл | Источник и использование |
|---|---|
| `d435i.jpg` | Изображение модели RealSense D435i из каталога производителя. Убраны белые поля, уменьшен размер. [Страница RealSense](https://www.realsenseai.com/products/depth-camera-d435i/) · [Оригинал](https://www.realsenseai.com/wp-content/uploads/2025/07/D435i.png). |
| `pi5.jpg` | Фотография Raspberry Pi 5 из официальной документации Raspberry Pi Ltd. Изображение уменьшено. [Оригинал](https://github.com/raspberrypi/documentation/blob/master/documentation/asciidoc/computers/sbcs/images/rpi5.jpg) · [Лицензия источника](https://github.com/raspberrypi/documentation/blob/master/LICENSE.md) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). |
| `elrs-example.jpg` | Изображение GEPRC C3 Gemini Xrossband как пример исполнения RC-приёмника ELRS. Маркировка установленной RC-платы неизвестна. Убраны поля, уменьшен размер. [Страница GEPRC](https://geprc.com/product/geprc-elrs-915m-2-4g-c3-gemini-xrossband-receiver/) · [Оригинал](https://geprc.com/wp-content/uploads/2025/11/3_DeMain_0000-1.jpg). |
| `gnss-example.jpg` | Изображение GEPRC GEP-M10Q как пример совмещённой платы GNSS и магнитометра. Модель сменной платы на стенде не идентифицирована. Убраны поля, уменьшен размер. [Страница GEPRC](https://geprc.com/product/gep-m10-series-gps-module/) · [Оригинал](https://geprc.com/wp-content/uploads/2023/08/3-7.jpg). |
| `rviz-rgb.png`, `rviz-depth.png` | Два фрагмента сохранённого окна RViz от 19.11.2026, без изменения яркости или цвета. Кадр глубины относится к `depth/image_rect_raw`. [Исходный снимок в проекте](<../../../../tests/results/2026-11-19-screenshots/Screenshot from 2026-11-19 18-22-52.png>). |

Имена пакетов и состав узлов сверены с [файлом запуска](../../../../ROS2/src/sirius_bringup/launch/sensors.launch.py). Имена топиков и подписки RViz сверены со [снимком графа](<../../../../tests/results/2026-11-19-screenshots/Screenshot from 2026-11-19 18-23-50.png>) и [отчётом о проверке драйверов](../../../../tests/results/2026-11-19-d435i-ros2.md). Стрелки от оборудования обозначают интерфейсы передачи измерений. На участке ROS 2 стрелки обозначают публикацию и две наблюдавшиеся подписки RViz. Для четырёх потоков D435i общий префикс имени топика вынесен на пунктирную рамку.
