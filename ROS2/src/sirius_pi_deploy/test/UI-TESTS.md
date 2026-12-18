# Проверка веб-пульта Sirius без оборудования

Из корня этого каталога:

```sh
assets=pkg/ROS2/src/sirius_pi_deploy/sirius_pi_deploy/static
node check-ui.cjs "$assets"
```

Тест с Node использует встроенные модули и имитацию DOM и API. Он проверяет
отдельные обозначения preview и lifted_bench, нейтральный ARM, удержание,
отпускание, клавиатуру, скрытие вкладки, STOP, reset, 401 и последовательность
кадров. Сервер, браузер и дополнительный пакет для него не нужны.

Дополнительно, на машине тестирования при уже установленных Node Playwright и
Chromium:

```sh
node check-browser.cjs "$assets"
# Или с имеющимся системным Chromium:
CHROMIUM_EXECUTABLE=/usr/bin/chromium node check-browser.cjs "$assets"
```

Аргумент обоих тестов — каталог, содержащий index.html, style.css, app.js.
Для браузерного теста модуль playwright должен разрешаться Node из каталога
скрипта или через NODE_PATH. Без CHROMIUM_EXECUTABLE Playwright использует
установленный им Chromium. Запуск идёт в отдельном временном headless-профиле,
320–360 px телефоном не эмулируется на физическом устройстве: это проверка
viewport 360 px и взаимодействия указателем в Chromium. Все HTTP-запросы
перехвачены; API, урл sirius.test, ключ оператора и статус оборудования
искусственные. Тест не затрагивает реальный ровер, Wi-Fi или профиль
пользователя; Playwright/Chromium не входят в зависимости Pi.
