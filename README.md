# Pozorof Anti-DPI для Windows

Приложение для прямого подключения к YouTube и Discord. При первом включении оно подбирает профиль, а затем проверяет связь каждые 15 минут. Пока оба сервиса отвечают, фильтр продолжает работать без перезапуска.

**[Скачать установщик v0.7 для Windows x64](https://github.com/zxcslemp/Anti-DPI-by-pozoroff/releases/download/v0.7/Pozorof-Anti-DPI-Setup-x64.exe)** · [SHA-256](https://github.com/zxcslemp/Anti-DPI-by-pozoroff/releases/download/v0.7/Pozorof-Anti-DPI-Setup-x64.exe.sha256.txt?download=1)

**[Портативная версия v0.7 для Windows x64 · ZIP](https://github.com/zxcslemp/Anti-DPI-by-pozoroff/releases/download/v0.7/Pozorof-Anti-DPI-Windows-x64-v0.7.zip)** · [SHA-256](https://github.com/zxcslemp/Anti-DPI-by-pozoroff/releases/download/v0.7/Pozorof-Anti-DPI-Windows-x64-v0.7.sha256.txt?download=1)

<img src="docs/window.png" width="530" alt="Окно Pozorof Anti-DPI с автоматическим выбором профиля и проверкой двух сервисов">

[Светлая тема](docs/light.png) · На снимках показана v0.7 с демонстрационными результатами проверки.

В v0.7 обновили оформление в стиле мини-приложения Pozorof VPN. Пиксельные шрифты Monocraft и Press Start 2P входят в сборку. Их лицензии находятся в папке `_internal/ui`.

## Первый запуск

1. Закройте предыдущую версию. Запустите установщик и нажмите «Готово». Если выбрали ZIP, распакуйте архив целиком и запустите `PozorofAntiDPI.exe`. Обе сборки без цифровой подписи.
2. Для сетевого драйвера WinDivert нужны права администратора. Интерфейс использует Microsoft Edge WebView2 Runtime.
3. Оставьте режим «Авто», включите фильтр и дождитесь окончания проверки. При первом подборе возможны краткие перерывы связи.

Приложение работает через текущее подключение. Оно не скрывает ваш IP-адрес. Активный VPN или системный прокси может повлиять на результат проверки.

## Как выбирается профиль

Доступны 16 вариантов. Четыре общих профиля используют один режим для обоих сервисов. В остальных 12 парах первым указан режим YouTube, вторым — Discord. Например, **Split / Standard** применяет Split для YouTube и Standard для Discord.

Если ни один общий профиль не подошёл, «Авто» собирает пары из успешных проверок каждого сервиса. Программа проверяет оба сайта ещё раз с выбранной парой и сохраняет её только при общем успехе. Если один из сайтов не ответил ни разу, лишних попыток перебора пар нет. Проверка HTTPS не гарантирует воспроизведение видео или работу голосового чата.


- При первом включении приложение проверяет **Standard**, **Split**, **Split+** и **Disorder**. Оно запоминает первый профиль, с которым оба сайта ответили успешно.
- При следующих включениях сразу запускается сохранённый профиль. Имя хранится в `%LOCALAPPDATA%\PozorofAntiDPI\last-profile.txt`.
- Если проверка не удалась, приложение повторяет её через секунду. После двух ошибок подряд оно ищет замену до первого успешного результата. Если ни один профиль не подошёл, возвращается исходный.
- Ручной выбор закрепляет профиль до смены режима или закрытия приложения. После перезапуска выбран режим «Авто», фильтр выключен.

«Проверить связь» отправляет HTTPS-запросы HEAD к `www.youtube.com` и `discord.com`. Успешными считаются ответы HTTP 200–399. Время в миллисекундах показывает задержку запроса. Для проверки воспроизведения видео или голосового чата откройте сам сервис.

## Диагностика

Нажмите «Записать лог», воспроизведите проблему, остановите запись и откройте «Папка логов». Журнал содержит время, профиль, состояние фильтра и системного прокси, результаты проверок и ошибки. По умолчанию запись выключена. Файлы остаются на компьютере в `%LOCALAPPDATA%\PozorofAntiDPI\logs` до удаления вручную.

## Тесты и сборка

Исходники приложения находятся в [anti_dpi_windows](anti_dpi_windows). Для запуска тестов после установки зависимостей выполните `python anti_dpi_windows/test_auto.py`. Тесты моделируют ответы сервисов и работу движка. Лицензии сторонних компонентов и исходники распространяемых зависимостей находятся в папках `licenses` и `third-party-source` внутри ZIP.


Для сборки интерфейса нужны Python x64, `pywebview==6.2.1` и `PyInstaller==6.22.3`. Из корня репозитория запустите:

```powershell
python -m pip install pywebview==6.2.1 pyinstaller==6.22.3
python -m PyInstaller --icon anti_dpi_windows/pozorof.ico --onedir --windowed --uac-admin --name PozorofAntiDPI --add-data "anti_dpi_windows/ui;ui" --add-data "web/assets/pozorof-favicon.png;brand" --add-data "web/assets/russo-one.woff2;brand" anti_dpi_windows/app.py
```

Создайте папку `engine` рядом с `PozorofAntiDPI.exe` и разместите в ней `winws2.exe` и `cygwin1.dll` из `binaries/windows-x86_64` архива [Zapret 2 v1.0.8](https://github.com/bol-van/zapret2/releases/tag/v1.0.8), а также `lua/zapret-lib.lua` и `lua/zapret-antidpi.lua` из того же архива. Добавьте `WinDivert.dll` и `WinDivert64.sys` из каталога `x64` [WinDivert v2.2.2](https://github.com/basil00/WinDivert/releases/tag/v2.2.2). Для распространения приложите лицензии и исходники распространяемых компонентов.

Скопируйте `windivert_part.quic_initial_ietf.txt` и `windivert_part.discord_media.txt` из `init.d/windivert.filter.examples` Zapret 2 в `engine/filters`. Файл `files/fake/quic_initial_www_google_com.bin` скопируйте в `engine/files`.
