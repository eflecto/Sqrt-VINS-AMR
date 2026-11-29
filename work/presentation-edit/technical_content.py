"""Evidence-bound technical expansion. No robot configuration is modified."""
from pathlib import Path
import json

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent
slides=[]
CFG='data/calibration/d435i-947122071240/estimator_config.yaml'
CAL='data/calibration/d435i-947122071240/kalibr_imucam_chain.yaml'
IMU='data/calibration/d435i-947122071240/kalibr_imu_chain.yaml'
REPLAY='tests/results/2026-11-26-leader/replay.py'
TRACK='ROS2/src/sirius_perception/sirius_perception/identity_tracker.py'
SELECT='ROS2/src/sirius_perception/sirius_perception/selection.py'
NUM='docs/publications/2026-sqrtvins/revision-3/it-standard-manuscript.md'
RESULT='tests/results/2026-11-26-leader-135022/identity-v2/README.md'

def add(key,group,title,lead,headers,rows,sources,formula=None,widths=None):
    slides.append(dict(key=key,group=group,title=title,lead=lead,headers=headers,rows=rows,sources=sources,formula=formula,widths=widths))

add('plus','core',
 ['Что входит в √VINS++','Scope of the √VINS++ architecture'],
 ['Обозначение нашей архитектуры на базе √VINS: оценка движения, сопровождение личности и восстановление пути.',
  'A project architecture built around √VINS: ego-motion estimation, identity-preserving tracking and metric path reconstruction.'],
 [['Компонент','Содержание','Основание'],['Component','Contribution','Evidence']],
 [[['√VINS','Квадратнокорневой фильтр, стерео и IMU','Открытая реализация'],['Численный шаг','Расширенная задача QR в FP64','Матрицы первого шага G105'],['Восприятие','YOLO26n, KCF, автозахват и OSNet','Прогон D435i от 26.11'],['Путь проводника','Стереоглубина, перенос в локальную карту, сегменты','Координаты и видео прогона'],['Маски людей','Исключение динамических наблюдений из VIO','Архитектурное расширение']],
  [['√VINS','Square-root filter with stereo and IMU','Upstream implementation'],['Numerical update','Augmented QR least squares in FP64','Matched G105 first-step matrices'],['Perception','YOLO26n, KCF, automatic acquisition and OSNet','26 Nov D435i replay'],['Leader path','Stereo depth, local-frame transformation, segments','Logged coordinates and video'],['Human masks','Exclusion of dynamic VIO observations','Architectural extension']]],
 [CFG,NUM,RESULT],widths=[180,440,260])

add('streams','core',['Потоки данных D435i','D435i measurement streams'],
 ['Профиль записи: синхронная ИК-стереопара и объединённая IMU.','Recording profile: synchronized infrared stereo and combined IMU.'],
 [['Поток / опция','Значение','Назначение'],['Stream / option','Value','Role']],
 [[['Левая и правая ИК-камеры','640 × 480, 30 Гц','Движение камеры и стереоглубина'],['IMU','200 Гц','Угловая скорость и ускорение'],['unite_imu_method','2','Объединение гироскопа и акселерометра'],['Цвет и SDK depth','false / false','В этом профиле глубина считается по ИК-паре'],['ИК-проектор','emitter_enabled = 0','Естественные признаки сцены'],['Запись 13:50:22','682,600 с','20 387 стереопар, 136 747 сообщений IMU']],
  [['Left and right infrared','640 × 480 at 30 Hz','Ego-motion and stereo depth'],['Combined IMU','200 Hz','Angular velocity and acceleration'],['unite_imu_method','2','Gyroscope / accelerometer combination'],['Color / SDK depth','false / false','Depth reconstructed from the IR pair'],['IR emitter','emitter_enabled = 0','Natural scene texture'],['13:50:22 recording','682.600 s','20,387 stereo pairs, 136,747 IMU messages']]],
 ['scripts/start_sqrtvins_bench.sh','tests/results/2026-11-26-leader-135022/README.md'],widths=[250,240,390])

add('calibration','core',['Геометрия стереопары и IMU','Stereo and IMU calibration'],
 ['D435i № 947122071240. Координаты rectified-камеры преобразуются в оптическую систему IMU.',
  'D435i serial 947122071240. Rectified camera coordinates map to the IMU optical frame.'],
 [['Параметр','Значение','Смысл'],['Parameter','Value','Definition']],
 [[['Модель','pinhole + radtan','Коэффициенты дисторсии rectified-кадров равны 0'],['fₓ = fᵧ','384,845703 px','Фокусное расстояние'],['(cₓ, cᵧ)','(315,533722; 242,486588) px','Главная точка'],['Стереобаза B','50,334405 мм','Разнос оптических центров'],['t IMU←cam0','[−5,520; 5,100; 11,740] мм','Положение левой камеры относительно IMU'],['t IMU←cam1','[44,814; 5,100; 11,740] мм','Положение правой камеры относительно IMU'],['R IMU←cam0,1','I₃','Поворот в сохранённой rectified-модели']],
  [['Model','pinhole + radtan','Zero distortion coefficients for rectified frames'],['fₓ = fᵧ','384.845703 px','Focal length'],['(cₓ, cᵧ)','(315.533722, 242.486588) px','Principal point'],['Stereo baseline B','50.334405 mm','Optical-center separation'],['t IMU←cam0','[−5.520, 5.100, 11.740] mm','Left-camera translation in IMU coordinates'],['t IMU←cam1','[44.814, 5.100, 11.740] mm','Right-camera translation in IMU coordinates'],['R IMU←cam0,1','I₃','Rotation in the stored rectified-camera model']]],
 [CAL],widths=[235,280,365])

add('time','core',['Время и согласование измерений','Timestamp alignment and admission'],
 ['Частота датчика, ограничение приёма и частота детекции задаются раздельно.',
  'Sensor rate, estimator admission rate and detection cadence are separate quantities.'],
 [['Параметр','Значение','Применение'],['Parameter','Value','Interpretation']],
 [[['ros_stereo_max_interval_s','0,002 с','Допуск между метками левого и правого кадра'],['ros_imu_queue_depth','200','Размер очереди сообщений IMU'],['track_frequency','40 Гц','Потолок приёма VIO для потока 30 Гц'],['timeshift_cam_imu','0 с','Сохранённый профиль Linux'],['Старая запись Windows','Backend Timestamp − 14 мс','Коррекция только той записи с разными часами'],['Сопоставление с позой','|tpose − tframe| < 25 мс','Ближайшая рассчитанная поза в replay']],
  [['ros_stereo_max_interval_s','0.002 s','Left/right timestamp tolerance'],['ros_imu_queue_depth','200','IMU subscription queue depth'],['track_frequency','40 Hz','VIO admission ceiling for a 30 Hz stream'],['timeshift_cam_imu','0 s','Stored Linux profile'],['Earlier Windows capture','Backend Timestamp − 14 ms','Recording-specific clock-domain correction'],['Pose association','|tpose − tframe| < 25 ms','Nearest saved pose in the replay']]],
 [CFG,CAL,REPLAY,'tests/results/2026-11-23-d435i-laptop/verified-profile/README.md'],widths=[270,220,390])

add('state','core',['Оценка движения в √VINS','State estimation in √VINS'],
 ['Состояние IMU дополняется сохранёнными позами камер и долгоживущими ориентирами.',
  'The inertial state is augmented with camera-pose clones and persistent visual landmarks.'],
 [['Величина / операция','Обозначение','Назначение'],['Quantity / operation','Notation','Role']],
 [[['Ориентация, положение, скорость','R, p, v','Движение IMU в локальной системе'],['Смещения IMU','bɡ, bₐ','Оценка систематической составляющей'],['Клон позы','(Rᵢ, pᵢ)','Связывает наблюдения разных кадров'],['Прогноз','integration = rk4','Интегрирование инерциальных измерений'],['Визуальное обновление','MSCKF + SLAM features','Коррекция по геометрии наблюдений'],['Фактор ковариации','P = UᵀU','U хранит квадратнокорневое представление']],
  [['Orientation, position, velocity','R, p, v','IMU motion in the local reference frame'],['Inertial biases','bɡ, bₐ','Systematic IMU error states'],['Pose clone','(Rᵢ, pᵢ)','Couples observations across frames'],['Propagation','integration = rk4','Inertial measurement integration'],['Visual update','MSCKF + SLAM features','Geometric measurement correction'],['Covariance factor','P = UᵀU','U is the square-root representation']]],
 [CFG,NUM],formula=['x = (R, p, v, bɡ, bₐ, {Rᵢ, pᵢ}, {fⱼ})','x = (R, p, v, bɡ, bₐ, {Rᵢ, pᵢ}, {fⱼ})'],widths=[295,235,350])

add('frontend','core',['Визуальные признаки для VIO','VIO feature front end'],
 ['KLT отслеживает точки сцены. Это отдельный модуль от KCF, который ведёт рамку проводника.',
  'KLT tracks scene features. KCF, used later, tracks the leader bounding box.'],
 [['Ключ конфигурации','Значение','Назначение'],['Configuration key','Value','Role']],
 [[['use_klt / num_pts','true / 160','KLT и заданное число признаков'],['fast_threshold','20','Порог выделения углов'],['grid_x × grid_y','5 × 5','Распределение признаков по изображению'],['min_px_dist','10 px','Минимальное расстояние между точками'],['ransac_th','2,0','Порог геометрического отбора'],['histogram_method','HISTOGRAM','Выравнивание гистограммы'],['downsample_cameras','false','VIO использует полное разрешение'],['num_opencv_threads','1','Потоки OpenCV в профиле VIO']],
  [['use_klt / num_pts','true / 160','KLT and configured feature budget'],['fast_threshold','20','Corner detector threshold'],['grid_x × grid_y','5 × 5','Spatial feature distribution'],['min_px_dist','10 px','Minimum feature spacing'],['ransac_th','2.0','Geometric rejection threshold'],['histogram_method','HISTOGRAM','Histogram equalization'],['downsample_cameras','false','Full-resolution VIO images'],['num_opencv_threads','1','OpenCV thread count for VIO']]],
 [CFG],widths=[310,200,370])

add('budget','core',['Окно состояния и геометрические допуски','State budget and geometric gates'],
 ['Сохранённый профиль D435i ограничивает размер состояния и размер пакетов обновления.',
  'The stored D435i profile bounds state size and measurement-update batches.'],
 [['Ключ','Значение','Назначение'],['Key','Value','Interpretation']],
 [[['max_clones','10','Максимальное число клонов позы'],['max_slam','30','Лимит долгоживущих ориентиров'],['max_slam_in_update','25','Ориентиров в одном пакете обновления'],['max_msckf_in_update','30','MSCKF-признаков в одном обновлении'],['dt_slam_delay','1 с','Задержка включения SLAM-признаков'],['fi_max_cond_number','300 000','Допуск обусловленности триангуляции'],['up_msckf_sigma_px / up_slam_sigma_px','1 / 1 px','Шум визуальных измерений'],['χ²-множители MSCKF / SLAM','1 / 1','Масштаб статистического отбора']],
  [['max_clones','10','Maximum pose-clone count'],['max_slam','30','Persistent landmark budget'],['max_slam_in_update','25','Landmarks per update batch'],['max_msckf_in_update','30','MSCKF features per update'],['dt_slam_delay','1 s','Delay before SLAM feature inclusion'],['fi_max_cond_number','300,000','Triangulation condition-number gate'],['up_msckf_sigma_px / up_slam_sigma_px','1 / 1 px','Visual measurement noise'],['MSCKF / SLAM χ² multipliers','1 / 1','Statistical-gating scale']]],
 [CFG],widths=[400,145,335])

add('flags','core',['Включённые и выключенные опции','Estimator configuration switches'],
 ['Флаги сохранённого стереопрофиля D435i. Параметры описывают конфигурацию, а не отдельный эксперимент G105.',
  'Switches of the stored D435i stereo profile, distinct from the G105 numerical experiment.'],
 [['Опция','Состояние','Содержание'],['Option','Setting','Scope']],
 [[['use_stereo / max_cameras','true / 2','Две камеры'],['use_fej / init_use_fej','true / false','FEJ основного фильтра / инициализации'],['use_imuavg / use_rk4int','true / true','Усреднение IMU и RK4'],['Калибровка камеры онлайн','false','Intrinsics, extrinsics, time offset фиксированы'],['Калибровка IMU онлайн','false','Intrinsics и g-sensitivity фиксированы'],['use_aruco / use_mask','false / false','Маркеры и маскирование выключены'],['fi_refine_features','false','Дополнительное уточнение триангуляции выключено'],['multi_threading_subs / pubs','false / false','Штатные многопоточные подписки / публикации']],
  [['use_stereo / max_cameras','true / 2','Two-camera configuration'],['use_fej / init_use_fej','true / false','Filter FEJ / initializer FEJ'],['use_imuavg / use_rk4int','true / true','IMU averaging and RK4'],['Online camera calibration','false','Fixed intrinsics, extrinsics and time offset'],['Online IMU calibration','false','Fixed intrinsics and g-sensitivity'],['use_aruco / use_mask','false / false','Fiducials and masking disabled'],['fi_refine_features','false','Additional triangulation refinement disabled'],['multi_threading_subs / pubs','false / false','Built-in multithreaded subscriptions / publishing']]],
 [CFG],widths=[340,150,390])

add('noise','core',['Модель шума IMU','IMU stochastic model'],
 ['Белый шум оценён на нашем экземпляре D435i. Блуждание смещений взято из профиля MILUV.',
  'White-noise densities were estimated on this D435i. Bias random walks are inherited from MILUV.'],
 [['Параметр','Значение','Единица'],['Parameter','Value','Unit']],
 [[['gyroscope_noise_density','1,8 × 10⁻⁴','рад/с/√Гц'],['accelerometer_noise_density','1,4 × 10⁻³','м/с²/√Гц'],['gyroscope_random_walk','2,55594 × 10⁻⁶','рад/с²/√Гц'],['accelerometer_random_walk','2,13123 × 10⁻⁴','м/с³/√Гц'],['update_rate / gravity_mag','200 / 9,81','Гц / м/с²']],
  [['gyroscope_noise_density','1.8 × 10⁻⁴','rad/s/√Hz'],['accelerometer_noise_density','1.4 × 10⁻³','m/s²/√Hz'],['gyroscope_random_walk','2.55594 × 10⁻⁶','rad/s²/√Hz'],['accelerometer_random_walk','2.13123 × 10⁻⁴','m/s³/√Hz'],['update_rate / gravity_mag','200 / 9.81','Hz / m/s²']]],
 [IMU,CFG],formula=['ωₘ = ω + bɡ + nɡ       aₘ = Rᵀ(a − g) + bₐ + nₐ','ωₘ = ω + bɡ + nɡ       aₘ = Rᵀ(a − g) + bₐ + nₐ'],widths=[405,240,235])

add('static','core',['Статическая инициализация','Stationary initialization'],
 ['Выбранный старт: 4 секунды покоя перед движением. Гироскопический bias оценивается по измерениям окна.',
  'Selected startup: four seconds at rest before motion. Gyroscope bias is estimated from the initial window.'],
 [['Параметр','Значение','Смысл'],['Parameter','Value','Meaning']],
 [[['init_dyn_use','false','Используется статическая ветвь'],['init_window_time','4,0 с','Длительность окна старта'],['init_imu_thresh','2,0','Порог инерциального критерия движения'],['init_max_disparity','5,0 px','Визуальный порог инициализации'],['init_max_features / use_bg_estimator','160 / true','Признаки и оценка смещения гироскопа'],['Запись 26.11, STATIC_SUCCESS','4,035 с / 810 IMU','Фактическое принятое окно'],['Оценённый bɡ на этом старте','[−0,002446; 0,002343; −0,000996]','рад/с по трём осям']],
  [['init_dyn_use','false','Stationary initialization branch'],['init_window_time','4.0 s','Startup window duration'],['init_imu_thresh','2.0','Inertial motion-test threshold'],['init_max_disparity','5.0 px','Initializer visual-motion threshold'],['init_max_features / use_bg_estimator','160 / true','Features and gyro-bias estimation'],['26 Nov STATIC_SUCCESS','4.035 s / 810 IMU','Accepted initialization window'],['Estimated startup bɡ','[−0.002446, 0.002343, −0.000996]','rad/s on the three axes']]],
 [CFG,'tests/results/2026-11-26-leader-135022/vio-metrics.json'],widths=[345,295,240])

add('zupt','core',['ZUPT и старт из покоя','ZUPT and stationary startup'],
 ['В сохранённом профиле статический старт отделён от разрешения коррекций нулевой скорости.',
  'Stationary initialization and zero-velocity measurement acceptance are configured separately.'],
 [['Ключ','Значение','Роль'],['Key','Value','Role']],
 [[['try_zupt','true','Ветка проверки ZUPT доступна'],['zupt_only_at_beginning','true','Только начальный участок'],['zupt_chi2_multipler','0','Нулевой статистический допуск коррекции'],['zupt_max_disparity','0,0','Нет визуального обхода статистического теста'],['zupt_max_velocity','0,1 м/с','Скоростной порог'],['zupt_noise_multiplier','10','Множитель шума ZUPT'],['Результирующая конфигурация','Статический старт сохраняется','Нулевые допуски блокируют обычные ZUPT-коррекции']],
  [['try_zupt','true','ZUPT evaluation path enabled'],['zupt_only_at_beginning','true','Beginning of the trajectory only'],['zupt_chi2_multipler','0','Zero statistical acceptance threshold'],['zupt_max_disparity','0.0','No visual override of the statistical test'],['zupt_max_velocity','0.1 m/s','Velocity threshold'],['zupt_noise_multiplier','10','ZUPT noise multiplier'],['Effective setup','Stationary startup retained','Zero gates suppress ordinary ZUPT updates']]],
 [CFG,'tests/results/2026-11-23-d435i-laptop/verified-profile/README.md'],widths=[300,225,355])

add('dynamic','core',['Параметры динамического старта','Dynamic-initializer parameter block'],
 ['Сохранены в профиле. При init_dyn_use = false эта ветвь не участвует в статическом старте.',
  'Stored parameters. With init_dyn_use = false, this branch is inactive during stationary startup.'],
 [['Ключ','Значение','Назначение'],['Key','Value','Role']],
 [[['init_dyn_num_pose / init_dyn_min_deg','5 / −1','Позы в окне / порог изменения ориентации'],['init_min_feat / init_max_feat','20 / 50','Диапазон числа признаков'],['init_max_reproj','3,0 px','Допуск репроекции'],['init_dyn_mle_max_iter','10','Лимит итераций уточнения'],['init_ba_dx_converge_thres','10⁻⁶','Порог сходимости поправки'],['init_ba_res_converge_thres','10⁻⁴','Порог сходимости невязки'],['init_ba_huber_th / init_max_slam','999 / 0','Порог Huber / SLAM-ориентиры при старте'],['init_dyn_bias_g / init_dyn_bias_a','[0, 0, 0] / [0, 0, 0]','Начальные bias динамической ветви']],
  [['init_dyn_num_pose / init_dyn_min_deg','5 / −1','Window poses / orientation-change threshold'],['init_min_feat / init_max_feat','20 / 50','Feature-count bounds'],['init_max_reproj','3.0 px','Reprojection threshold'],['init_dyn_mle_max_iter','10','Maximum refinement iterations'],['init_ba_dx_converge_thres','10⁻⁶','Increment convergence threshold'],['init_ba_res_converge_thres','10⁻⁴','Residual convergence threshold'],['init_ba_huber_th / init_max_slam','999 / 0','Huber threshold / startup SLAM features'],['init_dyn_bias_g / init_dyn_bias_a','[0, 0, 0] / [0, 0, 0]','Dynamic-branch initial bias values']]],
 [CFG],widths=[410,190,280])

add('prior','core',['Априорные параметры и гравитация','Initialization priors and gravity solver'],
 ['Значения init_prior приведены как коэффициенты конфигурации. Активность калибровочных состояний задаётся отдельно.',
  'init_prior values are configuration coefficients. Calibration-state activation is controlled separately.'],
 [['Группа ключей','Значения','Содержание'],['Key group','Values','Meaning']],
 [[['init_prior_q / p / v','0,1 / 0 / 1','Ориентация, положение, скорость'],['init_prior_bg / ba','0,01 / 0,05','Смещения гироскопа и акселерометра'],['init_prior_t / qc / pc','0,001 / 0,001 / 0,001','Время и внешняя калибровка'],['init_prior_fc / dc1 / dc2','0,01 / 0,01 / 10⁻⁵','Внутренняя калибровка камеры'],['init_grav_opt_max_iter / init_lambda','100 / 100','Лимит и начальное демпфирование'],['init_grav_opt_converge_thres / lambda_decay','10⁻⁶ / 0,2','Сходимость и уменьшение демпфирования'],['init_grav_min_feat','10','Минимальное число признаков'],['init_window_offset','0,01 с / 0,04 с','Базовый профиль / архивный 19:50:51']],
  [['init_prior_q / p / v','0.1 / 0 / 1','Orientation, position and velocity'],['init_prior_bg / ba','0.01 / 0.05','Gyroscope and accelerometer biases'],['init_prior_t / qc / pc','0.001 / 0.001 / 0.001','Time offset and extrinsics'],['init_prior_fc / dc1 / dc2','0.01 / 0.01 / 10⁻⁵','Camera intrinsic parameters'],['init_grav_opt_max_iter / init_lambda','100 / 100','Iteration cap and initial damping'],['init_grav_opt_converge_thres / lambda_decay','10⁻⁶ / 0.2','Convergence and damping decay'],['init_grav_min_feat','10','Minimum feature count'],['init_window_offset','0.01 s / 0.04 s','Base profile / archived 19:50:51 profile']]],
 [CFG,'tests/results/2026-11-23-pi-field/195051-static-4s/estimator_config.yaml'],widths=[445,215,220])

add('mask','core',['Маскирование людей в архитектуре','Human masking in the architecture'],
 ['Маска ограничивает набор точек для оценки движения камеры. Трекинг проводника продолжает использовать изображение человека.',
  'The mask gates ego-motion features. Leader tracking still uses the person image.'],
 [['Элемент','Роль в архитектуре'],['Element','Architectural role']],
 [[['Mₜ(u, v) = 1','Пиксель принадлежит области исключения человека'],['Набор признаков Fₜ','Для VIO сохраняются точки вне Mₜ'],['YOLO и OSNet','Рамки и признаки внешности формируются до исключения'],['Сохранённый профиль D435i','use_mask = false'],['Прогон проводника 26.11','Использует рассчитанные позы и отдельный визуальный трекер']],
  [['Mₜ(u, v) = 1','Pixel belongs to a human exclusion region'],['Feature set Fₜ','VIO retains observations outside Mₜ'],['YOLO and OSNet','Detection and appearance extraction precede exclusion'],['Stored D435i profile','use_mask = false'],['26 Nov leader replay','Uses precomputed poses and a separate visual tracker']]],
 [CFG,REPLAY],formula=['Fₜ⁽VIO⁾ = { f ∈ Fₜ : Mₜ(u_f, v_f) = 0 }','Fₜ⁽VIO⁾ = { f ∈ Fₜ : Mₜ(u_f, v_f) = 0 }'],widths=[300,580])

add('qr','numerics',['Эквивалентная задача для поправки','Equivalent state-increment problem'],
 ['Изменяется вычисление поправки среднего состояния в итерационном уточнении инициализации.',
  'The change targets the mean-state increment inside iterative initialization refinement.'],
 [['Шаг','Математическая запись','Определение'],['Step','Mathematical expression','Definition']],
 [[['Нормировка','P = UᵀU,  A = HUᵀ','U: фактор ковариации, H: сжатый якобиан'],['Исходное решение','S = I + AAᵀ,  Sz = r','r: преобразованная правая часть'],['Поправка','δx = UᵀAᵀz','Приращение относительно априорного состояния'],['Расширенная задача','minᵧ (‖Ay − r‖²₂ + ‖y‖²₂)','Единичный блок сохраняет априорный член'],['QR-решение','B = [A; I] = QR,  Ry = Qᵀ[r; 0]','Тонкое QR, затем δx = Uᵀy']],
  [['Prior normalization','P = UᵀU,  A = HUᵀ','U: covariance factor, H: compressed Jacobian'],['Original solve','S = I + AAᵀ,  Sz = r','r: transformed right-hand side'],['State increment','δx = UᵀAᵀz','Increment relative to the prior state'],['Augmented problem','minᵧ (‖Ay − r‖²₂ + ‖y‖²₂)','Identity block retains the prior term'],['QR solve','B = [A; I] = QR,  Ry = Qᵀ[r; 0]','Thin QR followed by δx = Uᵀy']]],
 [NUM,'docs/publications/2026-sqrtvins/evidence/StateHelper-stable.diff'],widths=[190,365,325])

add('precision','numerics',['Граница модификации и точность','Precision boundary of the modification'],
 ['H и U переводятся в FP64 до умножения. Возвращаемая поправка сохраняет формат основного фильтра.',
  'H and U are promoted before multiplication. The returned increment retains the filter scalar type.'],
 [['Операция','Формат / размер','Содержание'],['Operation','Precision / dimensions','Meaning']],
 [[['Входные H, U, r','FP32 → FP64','Преобразование до образования A'],['H и U в G105','45 × 45','Один сохранённый первый шаг'],['Расширенная матрица B','90 × 45, FP64','A над единичным блоком'],['Решатель','Householder QR','Решение без S в вычислительном пути поправки'],['δx = Uᵀy','FP64 → FP32','Округление готовой поправки'],['Фактор ковариации','Штатная процедура','QR-правка среднего не заменяет весь фильтр']],
  [['Input H, U, r','FP32 → FP64','Promotion before forming A'],['G105 H and U','45 × 45','One saved first-step instance'],['Augmented matrix B','90 × 45, FP64','A stacked above the identity'],['Solver','Householder QR','S is bypassed in the increment computation'],['δx = Uᵀy','FP64 → FP32','Only the completed increment is rounded'],['Covariance factor','Original update procedure','The mean-update patch is not a new full filter']]],
 [NUM,'docs/publications/2026-sqrtvins/evidence/StateHelper-stable.diff'],widths=[260,250,370])

add('detector','vision',['Подготовка входа YOLO26n','YOLO26n input and output contract'],
 ['Прогон 26.11 использует Arm Runtime v0.1.0. Детектор выделяет всех кандидатов класса person.',
  'The 26 Nov replay uses Arm Runtime v0.1.0. The detector produces all person candidates.'],
 [['Этап','Параметры','Результат'],['Stage','Parameters','Output']],
 [[['Ориентация кадра','Поворот ИК-кадра на 180°','Вертикальное изображение проводника'],['Каналы','Gray → RGB','Три одинаковых канала'],['Размер / нормировка','640 × 640 / 255','Прямое масштабирование, FP32 NCHW'],['Arm Runtime','YOLO26n, CPU Raspberry Pi 5','Плотный выход [1, 84, 8400]'],['NMS адаптера','IoU 0,45; confidence 0,25','Отбор кандидатов'],['Порог прогона','person confidence ≥ 0,35','Рамки в координатах 640 × 480']],
  [['Frame orientation','180° rotation of the IR frame','Upright leader image'],['Channels','Gray → RGB','Three replicated intensity channels'],['Resize / normalization','640 × 640 / 255','Direct resize, FP32 NCHW input'],['Arm Runtime','YOLO26n on Raspberry Pi 5 CPU','Dense output [1, 84, 8400]'],['Adapter NMS','IoU 0.45; confidence 0.25','Candidate suppression'],['Replay threshold','person confidence ≥ 0.35','Boxes mapped to 640 × 480 coordinates']]],
 [REPLAY,'ROS2/src/sirius_perception/sirius_perception/tracker.py','research/github/2026-11-21-yolo-runtimes-pi5.md'],widths=[225,315,340])

add('cadence','vision',['Частоты YOLO и KCF','YOLO and KCF scheduling'],
 ['Запись камеры 30 Гц. В проверке сопровождения обрабатывается каждая третья стереопара, около 10 Гц.',
  'Camera capture is 30 Hz. The tracking replay processes every third stereo pair, approximately 10 Hz.'],
 [['Модуль','Частота / размер','Действие'],['Module','Cadence / size','Action']],
 [[['YOLO','Каждый 3-й обработанный кадр','Проверка рамки и поиск кандидатов'],['KCF','Два промежуточных кадра','Перенос рамки без запуска детектора'],['Изображение KCF','320 × 240','Вдвое меньше по каждой стороне'],['Подтверждение YOLO','Новая измеренная рамка','Повторная инициализация KCF'],['Сбой KCF','Переход в LOST','Следующая детекция проверяет личность'],['Установившийся TRACKING','YOLO ≈ 3,3 Гц; результат ≈ 10 Гц','Разделение дорогих и лёгких операций']],
  [['YOLO','Every 3rd processed frame','Box verification and candidate detection'],['KCF','Two intermediate frames','Box propagation without detector inference'],['KCF image','320 × 240','Half resolution along each axis'],['YOLO confirmation','New measured bounding box','KCF reinitialization'],['KCF failure','Transition to LOST','Identity check at the next detection'],['Steady TRACKING','YOLO ≈ 3.3 Hz; output ≈ 10 Hz','Separate expensive and inexpensive operations']]],
 [REPLAY,TRACK],formula=['YOLO  →  KCF  →  KCF  →  YOLO  →  KCF  →  KCF','YOLO  →  KCF  →  KCF  →  YOLO  →  KCF  →  KCF'],widths=[235,300,345])

add('selection','vision',['Взвешенный автозахват проводника','Weighted automatic leader acquisition'],
 ['Выбор учитывает близость к центру, дальность и длительность стабильного наблюдения.',
  'Acquisition combines image centrality, depth and the duration of a stable observation.'],
 [['Критерий','Параметры','Условие'],['Criterion','Parameters','Definition / gate']],
 [[['Центр кадра c','Вес 0,40; масштаб 0,35','c = uцентра / ширина кадра'],['Дальность z','Вес 0,35; масштаб 2 м','Глубина туловища 0,3–8 м'],['Время τ','Вес 0,25; насыщение 2 с','τ ≥ 1 с и ≥ 3 наблюдений'],['Разрыв и ассоциация','≤ 1 с; IoU ≥ 0,30','Сопоставление кандидата во времени'],['Стабильность','0,15 кадра/с; 0,5 м/с','Пороги скорости центра и глубины'],['Победитель','S₁ − S₂ ≥ 0,08','Отрыв при нескольких кандидатах']],
  [['Image center c','Weight 0.40; scale 0.35','c = box-center u / image width'],['Depth z','Weight 0.35; scale 2 m','Torso depth within 0.3–8 m'],['Dwell time τ','Weight 0.25; saturation at 2 s','τ ≥ 1 s and ≥ 3 observations'],['Gap and association','≤ 1 s; IoU ≥ 0.30','Temporal candidate matching'],['Stability','0.15 image units/s; 0.5 m/s','Center-velocity and depth-rate gates'],['Winner','S₁ − S₂ ≥ 0.08','Margin when multiple candidates remain']]],
 [SELECT],formula=['S = 0,40e^(−|c−0,5|/0,35) + 0,35e^(−z/2) + 0,25min(τ/2, 1)',
 'S = 0.40e^(−|c−0.5|/0.35) + 0.35e^(−z/2) + 0.25min(τ/2, 1)'],widths=[230,315,335])

add('gallery','vision',['Память внешности проводника','Leader appearance gallery'],
 ['OSNet x0.25 MSMT17 создаёт нормированный вектор внешности. Галерея привязана к первому автозахвату.',
  'OSNet x0.25 MSMT17 produces a normalized appearance embedding. The gallery is anchored at acquisition.'],
 [['Параметр','Значение','Роль'],['Parameter','Value','Role']],
 [[['Размер входа OSNet','128 × 256, batch 1','Фрагмент изображения внутри рамки'],['Рантайм','ONNX Runtime CPU, 2 потока','Отдельно от Arm Runtime детектора'],['Нормировка','μ = [0,485; 0,456; 0,406]','σ = [0,229; 0,224; 0,225]'],['Вектор e','e / max(‖e‖₂, 10⁻⁸)','Единичная длина'],['Пополнение галереи','Первые 8 с, интервал > 0,6 с','Сходство с первым эталоном ≥ 0,77'],['После 8 с','Галерея фиксирована','Память не переписывается прохожим']],
  [['OSNet input','128 × 256, batch 1','Bounding-box image crop'],['Runtime','ONNX Runtime CPU, 2 threads','Separate from the detector Arm Runtime'],['Normalization','μ = [0.485, 0.456, 0.406]','σ = [0.229, 0.224, 0.225]'],['Embedding e','e / max(‖e‖₂, 10⁻⁸)','Unit-length appearance vector'],['Gallery updates','First 8 s, interval > 0.6 s','Similarity to the first anchor ≥ 0.77'],['After 8 s','Gallery frozen','Passers-by cannot overwrite the reference']]],
 [TRACK,'docs/decisions/2026-11-26-leader-reidentification.md'],widths=[240,300,340])

add('reid','vision',['Потеря и возврат того же ID','Identity-preserving reacquisition'],
 ['Положение рамки подтверждает непрерывность. Внешность подтверждает соответствие сохранённому проводнику.',
  'Box overlap supports continuity. Appearance similarity supports the stored leader identity.'],
 [['Проверка','Порог','Действие'],['Test','Threshold','Action']],
 [[['Непрерывное сопровождение','IoU ≥ 0,24 и s ≥ 0,72','Принять рамку YOLO'],['Поиск после потери','Весь кадр','Оценить кандидатов по галерее'],['Лучшее сходство','s₁ ≥ 0,72','Кандидат проходит проверку внешности'],['Отрыв от второго','s₁ − s₂ ≥ 0,065','Применяется при наличии второго кандидата'],['Повторное подтверждение','2 детекции; IoU > 0,12; Δt < 0,9 с','Возврат TRACKING с прежним ID'],['Пересечение около 04:51','Возврат на 04:51,48','Новая версия удерживает личность проводника']],
  [['Continuous tracking','IoU ≥ 0.24 and s ≥ 0.72','Accept the YOLO box'],['Search after loss','Full frame','Rank candidates against the gallery'],['Top similarity','s₁ ≥ 0.72','Appearance acceptance'],['Runner-up margin','s₁ − s₂ ≥ 0.065','Applied when a second candidate exists'],['Temporal confirmation','2 detections; IoU > 0.12; Δt < 0.9 s','Return to TRACKING with the previous ID'],['Crossing near 04:51','Recovery at 04:51.48','Updated replay retains leader identity']]],
 [TRACK,RESULT],formula=['s(e, G) = max { eᵀg : g ∈ G, ‖e‖₂ = ‖g‖₂ = 1 }','s(e, G) = max { eᵀg : g ∈ G, ‖e‖₂ = ‖g‖₂ = 1 }'],widths=[240,335,305])

add('depth','vision',['Стереооценка расстояния до человека','Stereo range estimation'],
 ['Глубина туловища измеряется на исходной стереопаре. Поворот кадра для YOLO учитывается обратным переносом ROI.',
  'Torso depth is measured in the original stereo geometry. The detector-frame rotation is inverted for the ROI.'],
 [['Элемент','Параметры','Смысл'],['Element','Parameters','Interpretation']],
 [[['ROI туловища','x: 30–70%; y: 25–65% рамки','Меньше фона по краям'],['StereoSGBM','64 диспаратности; blockSize = 5','Локальное сопоставление в полном разрешении'],['Штрафы / uniqueness','P1 = 200; P2 = 800; ratio = 12','Параметры сглаживания и неоднозначности'],['Валидные значения','2 ≤ d < 63 px','Не менее 20 пикселей и 25% ROI'],['Проверка разброса','MAD(d) ≤ max(0,75; 0,12·median(d))','Отбор согласованной глубины'],['Геометрия','fₓ = 384,8457 px; B = 0,0503344 м','Z вдоль оптической оси камеры']],
  [['Torso ROI','x: 30–70%; y: 25–65% of the box','Reduced boundary background'],['StereoSGBM','64 disparities; blockSize = 5','Full-resolution local stereo matching'],['Penalties / uniqueness','P1 = 200; P2 = 800; ratio = 12','Smoothness and ambiguity parameters'],['Valid disparities','2 ≤ d < 63 px','At least 20 pixels and 25% of the ROI'],['Spread gate','MAD(d) ≤ max(0.75, 0.12·median(d))','Consistent-depth acceptance'],['Geometry','fₓ = 384.8457 px; B = 0.0503344 m','Z is optical-axis depth']]],
 [REPLAY],formula=['Z = fₓB / median(d)         d = uL − uR','Z = fₓB / median(d)         d = uL − uR'],widths=[230,385,265])

add('coordinates','vision',['Из рамки в локальные координаты','From bounding box to local coordinates'],
 ['Используется точка туловища: u = x + 0,5w, v = y + 0,45h. Положение камеры учитывает плечо относительно IMU.',
  'The torso point is u = x + 0.5w, v = y + 0.45h. Camera position includes the IMU-to-camera lever arm.'],
 [['Величина','Вычисление','Определение'],['Quantity','Computation','Definition']],
 [[['Точка в камере','pC = Z[(u−cₓ)/fₓ, (v−cᵧ)/fᵧ, 1]ᵀ','Метры в оптических осях'],['Положение камеры','pWC = pWI + RWI·tIC','Поза IMU и внешняя калибровка'],['Точка в локальной карте','pWL = pWC + RWI·pC','Для сохранённой модели RIC = I'],['Локальные оси робота','Вперёд / влево в горизонтальной плоскости','Оси получаются из ориентации камеры'],['Горизонтальная дальность','ρ = √(x²local + y²local)','Отличается от оптической глубины Z']],
  [['Camera-frame point','pC = Z[(u−cₓ)/fₓ, (v−cᵧ)/fᵧ, 1]ᵀ','Metric optical-frame coordinates'],['Camera position','pWC = pWI + RWI·tIC','IMU pose and extrinsic translation'],['Local-map point','pWL = pWC + RWI·pC','Stored model uses RIC = I'],['Robot-local axes','Forward / left on the horizontal plane','Basis follows camera orientation'],['Horizontal range','ρ = √(x²local + y²local)','Distinct from optical-axis depth Z']]],
 [REPLAY,CAL],widths=[240,400,240])

add('path','vision',['Формирование пути проводника','Leader-path construction'],
 ['Путь хранит последовательность наблюдённых положений в общей локальной системе координат.',
  'The path stores observed leader positions in a common local reference frame.'],
 [['Операция','Параметр','Результат'],['Operation','Parameter','Result']],
 [[['Фильтрация координат','Медиана за 420 мс','Подавление кратких выбросов'],['Достаточность окна','Не менее 3 точек','Первая сглаженная позиция'],['Новая путевая точка','Смещение ≥ 0,30 м','Сокращение избыточных точек'],['Пропуск координат','Очистка временного окна','Следующий участок получает новый segment'],['Большой скачок','Смещение > 1,25 м','Новый сегмент'],['Выход replay','Время, ID, local, world, knot, segment','Трек, координаты и опорные точки пути']],
  [['Coordinate filtering','Median over 420 ms','Suppress brief spatial outliers'],['Window support','At least 3 points','First filtered position'],['New waypoint','Displacement ≥ 0.30 m','Reduce redundant samples'],['Missing coordinates','Clear the temporal window','Next section receives a new segment'],['Large displacement','Step > 1.25 m','Start a new segment'],['Replay output','Time, ID, local, world, knot, segment','Track identity, coordinates and path knots']]],
 [REPLAY],formula=['qₖ = median { pWL(tᵢ) : tₖ − tᵢ ≤ 0,420 с }','qₖ = median { pWL(tᵢ) : tₖ − tᵢ ≤ 0.420 s }'],widths=[260,295,325])

add('profiles','vision',['Профили исполнения визуального модуля','Visual-module execution profiles'],
 ['Алгоритмы используются через общий модуль сопровождения. Входы и настройки задаются профилем запуска.',
  'Tracking algorithms share a common module. Inputs and execution parameters are launch-profile specific.'],
 [['Настройка','Прогон 26.11','ROS-узел: значения по умолчанию'],['Setting','26 Nov replay','ROS-node defaults']],
 [[['YOLO runtime','Arm Runtime v0.1.0','ONNX Runtime CPU'],['Вход изображения','Левое ИК, три канала','color/image_raw'],['Глубина','StereoSGBM по ИК-паре','aligned_depth_to_color/image_raw'],['Интервал YOLO','3 кадра','5 кадров'],['Порог person','0,35','0,50'],['OSNet','Передан путь reid_model','Включается при наличии файла модели'],['Выход','CSV / JSON с позой и путём','/perception/target_2d']],
  [['YOLO runtime','Arm Runtime v0.1.0','ONNX Runtime CPU'],['Image input','Left IR, replicated channels','color/image_raw'],['Depth source','StereoSGBM on the IR pair','aligned_depth_to_color/image_raw'],['YOLO interval','3 frames','5 frames'],['Person threshold','0.35','0.50'],['OSNet','Explicit reid_model path','Enabled when the model file is available'],['Output','CSV / JSON with positions and path','/perception/target_2d']]],
 [REPLAY,'ROS2/src/sirius_perception/sirius_perception/person_tracker_node.py'],widths=[245,290,345])

add('metrics','timing',['Метрики сопровождения на одной записи','Matched-recording tracking metrics'],
 ['5 584 кадра при включённом режиме. Сравнение исходного трекера и версии с OSNet и KCF ½.',
  '5,584 frames with tracking enabled. Baseline versus OSNet with half-resolution KCF.'],
 [['Показатель','Исходный','OSNet + KCF ½'],['Metric','Baseline','OSNet + KCF ½']],
 [[['Доля кадров с рамкой','29,9%','73,2%'],['Кадры с метрическими координатами','1 643','4 060'],['Путевые точки','518','1 200'],['Вычисление на кадр, среднее / p95','55,2 / 159,3 мс','44,7 / 110,4 мс'],['Задержка с очередью, медиана / p95','106,5 / 2 331,1 мс','24,1 / 99,5 мс'],['Результаты за 100 мс, минутный повтор','282 / 600','572 / 600'],['25 контрольных кадров: верно / подмена / пропуск','8 / 1 / 16','19 / 0 / 6']],
  [['Frames with a target box','29.9%','73.2%'],['Frames with metric coordinates','1,643','4,060'],['Waypoints','518','1,200'],['Compute per frame, mean / p95','55.2 / 159.3 ms','44.7 / 110.4 ms'],['Queued latency, median / p95','106.5 / 2,331.1 ms','24.1 / 99.5 ms'],['Results within 100 ms, one-minute replay','282 / 600','572 / 600'],['25 audit frames: correct / switched / absent','8 / 1 / 16','19 / 0 / 6']]],
 [RESULT,'tests/results/2026-11-26-leader-135022/identity-v2/comparison.json'],widths=[460,210,210])

add('protocol','timing',['Как измеряется задержка','Latency measurement protocol'],
 ['Интервал 02:04–03:04, подача по часам записи, около 10 Гц. Позы √VINS подготовлены до повтора.',
  'Interval 02:04–03:04, timestamp-paced input at approximately 10 Hz. √VINS poses are precomputed.'],
 [['Величина','Определение','Что входит'],['Quantity','Definition','Scope']],
 [[['Вычислительное время Cᵢ','tготово − tначало обработки','Трекинг, глубина, перенос координат, путь'],['Задержка Lᵢ','tготово − tплан кадра','Ожидание в очереди и вычисление'],['Бюджет периода','1 / 10 Гц = 100 мс','Срок выдачи результата одного кадра'],['Доля попаданий в бюджет','572 / 600 = 95,3%','Для минутного повтора новой версии'],['Состав опыта','YOLO + KCF + OSNet + stereo + path','VIO и кодирование выполнены отдельными этапами']],
  [['Compute time Cᵢ','tcomplete − tprocessing start','Tracking, depth, coordinates and path'],['Latency Lᵢ','tcomplete − tscheduled frame','Queue waiting plus computation'],['Period budget','1 / 10 Hz = 100 ms','Per-frame completion deadline'],['Deadline attainment','572 / 600 = 95.3%','Updated one-minute replay'],['Measured pipeline','YOLO + KCF + OSNet + stereo + path','VIO and video encoding are separate stages']]],
 [REPLAY,RESULT],formula=['Lᵢ = Qᵢ + Cᵢ        Qᵢ = tначало обработки − tплан кадра','Lᵢ = Qᵢ + Cᵢ        Qᵢ = tprocessing start − tscheduled frame'],widths=[245,305,330])

for s in slides:
    if s['key']=='budget': s['title'][0]='Окно состояния и допуски'
    if s['key']=='profiles': s['title'][0]='Профили визуального модуля'
    if s['key']=='metrics': s['title'][0]='Метрики сопровождения'
    if s['key']=='prior': s['widths']=[400,200,280]
    if s['key']=='selection':
        s['rows'][0][4][1]='0,15 норм. ед./с; 0,5 м/с'
        s['formula']=['S = 0,40 exp(−|c−0,5|/0,35) + 0,35 exp(−z/2) + 0,25 min(τ/2, 1)',
                      'S = 0.40 exp(−|c−0.5|/0.35) + 0.35 exp(−z/2) + 0.25 min(τ/2, 1)']
    for l in (0,1):
        assert all(len(r)==len(s['headers'][l]) for r in s['rows'][l]),s['key']
    for p in s['sources']: assert (ROOT/p).is_file(),p
(HERE/'technical-content.json').write_text(json.dumps(slides,ensure_ascii=False,indent=2),encoding='utf-8')
print(len(slides),'new technical slides per language')
