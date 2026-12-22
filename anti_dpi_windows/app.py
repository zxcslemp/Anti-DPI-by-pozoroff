"""Pozorof Anti-DPI for Windows."""

import base64
import ctypes
import hashlib
import http.client
import json
import os
import tempfile
from datetime import datetime
import socket
import ssl
import sys
import threading
import time
import winreg
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import webview

from engine import BASE_PROFILES, Engine, EngineError, PROFILES


TITLE = "Pozorof Anti-DPI"
TARGETS = {"youtube": "www.youtube.com", "discord": "discord.com"}


def _document():
    frozen = getattr(sys, "_MEIPASS", None)
    root = Path(frozen) if frozen else Path(__file__).resolve().parent
    ui = root / "ui"
    assets = root / "brand" if frozen else root.parent / "web" / "assets"
    css = (ui / "app.css").read_text(encoding="utf-8")
    script = (ui / "app.js").read_text(encoding="utf-8")
    html = (ui / "index.html").read_text(encoding="utf-8")

    def data(name, mime):
        blob = base64.b64encode((assets / name).read_bytes()).decode("ascii")
        return f"data:{mime};base64,{blob}"

    def csp_hash(value):
        return base64.b64encode(hashlib.sha256(value.encode("utf-8")).digest()).decode("ascii")

    for font in ("mini-mono.ttf", "mini-title.ttf"):
        encoded = base64.b64encode((ui / font).read_bytes()).decode("ascii")
        css = css.replace(font, "data:font/ttf;base64," + encoded)
    return (html.replace("brand-mark.png", data("pozorof-favicon.png", "image/png"))
            .replace("script-src 'self'; style-src 'self'",
                     f"script-src 'sha256-{csp_hash(script)}'; style-src 'sha256-{csp_hash(css)}'")
            .replace('<link rel="stylesheet" href="app.css">', f"<style>{css}</style>")
            .replace('<script src="app.js" defer></script>', f"<script>{script}</script>"))


def _probe(host):
    start = time.monotonic()
    connection = http.client.HTTPSConnection(host, timeout=5)
    try:
        connection.request("HEAD", "/", headers={"User-Agent": "PozorofAntiDPI/1.0"})
        response = connection.getresponse()
        return {"code": response.status, "ms": round((time.monotonic() - start) * 1000)}
    except ssl.SSLError:
        return {"error": "tls"}
    except socket.gaierror:
        return {"error": "dns"}
    except TimeoutError:
        return {"error": "timeout"}
    except (OSError, http.client.HTTPException):
        return {"error": "connection"}
    finally:
        connection.close()


def _system_proxy_enabled():
    try:
        path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return winreg.QueryValueEx(key, "ProxyEnable")[0] == 1
    except OSError:
        return False


INTERVAL = 15 * 60


def measure():
    with ThreadPoolExecutor(max_workers=len(TARGETS)) as workers:
        return dict(zip(TARGETS, workers.map(_probe, TARGETS.values()), strict=True))


def reachable(report, site):
    return 200 <= report.get(site, {}).get("code", 0) < 400


def healthy(report):
    return all(reachable(report, site) for site in TARGETS)


def candidates(original, auto, partial, working):
    first = [original] + [n for n in BASE_PROFILES if n != original and auto]
    yield from first
    if not auto or working:
        return
    # Try combinations only when each service worked on a different base profile.
    for name, (yt, dc) in PROFILES.items():
        if name not in first and yt in partial["youtube"] and dc in partial["discord"]:
            yield name


class App:
    def __init__(self, path):
        self._engine = Engine(path)
        self._lock = threading.Lock()
        self._expected_running = False
        self._file = None
        self._last_log = None
        self._log_error = False
        self._reported_exit = False
        self._settings = Path(os.environ["LOCALAPPDATA"]) / "PozorofAntiDPI" / "last-profile.txt"
        try:
            with self._settings.open(encoding="utf-8") as file:
                saved = file.read(64).strip()
        except (OSError, UnicodeError):
            saved = None
        self._saved = saved if saved in PROFILES else None
        self._profile = self._saved or "Standard"
        self._mode = "Авто"
        self._timer = None
        self._epoch = 0
        self._progress = ""
        self._report = {}
        self._message = ""
        self._closed = False
        self._maximized = False

    def _record(self, event, **fields):
        if self._file is None:
            return
        try:
            self._file.write(json.dumps(dict(time=datetime.now().astimezone().isoformat(timespec="milliseconds"),
                                             event=event, **fields)) + "\n")
            self._file.flush()
        except OSError:
            self._log_error = True
            self._finish_log()

    def _finish_log(self):
        stream, self._file = self._file, None
        if stream:
            try:
                stream.close()
            except OSError:
                self._log_error = True

    def _log_state(self):
        return dict(recording=self._file is not None, available=self._last_log is not None,
                    failed=self._log_error)

    def set_recording(self, enabled):
        with self._lock:
            if enabled and not self._file:
                self._log_error = False
                try:
                    folder = Path(os.environ["LOCALAPPDATA"]) / "PozorofAntiDPI" / "logs"
                    folder.mkdir(parents=True, exist_ok=True)
                    self._file = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder,
                        prefix=datetime.now().strftime("test-%Y%m%d-%H%M%S-"), suffix=".log", delete=False)
                    self._last_log = Path(self._file.name)
                    self._record("start", version="0.7", profile=self._profile, active=self._engine.running, proxy=_system_proxy_enabled())
                except (KeyError, OSError):
                    self._log_error = True
            elif not enabled:
                self._record("stop")
                self._finish_log()
            return self._log_state()

    def open_log(self):
        with self._lock:
            try:
                if self._last_log and self._last_log.is_file():
                    os.startfile(str(self._last_log.parent))
                    return True
            except OSError:
                pass
            return False

    def status(self):
        with self._lock:
            running = self._engine.running
            if self._expected_running and not running and not self._reported_exit:
                self._record("unexpected_exit", code=self._engine.exit_code)
                self._reported_exit = True
            return {"active": running, "interrupted": self._expected_running and not running,
                    "log": self._log_state(), "mode": self._mode, "profile": self._profile,
                    "modes": ["Авто", *PROFILES], "progress": self._progress,
                    "report": self._report, "message": self._message,
                    "system_proxy": _system_proxy_enabled()}

    def _cancel(self):
        self._epoch += 1
        if self._timer:
            self._timer.cancel()
            self._timer = None
        self._progress = ""

    def _switch(self, name):
        if self._engine.running and name == self._profile:
            return
        self._engine.stop()
        self._engine.start(name)
        self._profile = name
        self._record("filter", profile=name, active=True)

    def _remember(self, name):
        if name == self._saved:
            return
        try:
            self._settings.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", dir=self._settings.parent, delete=False,
                                             encoding="utf-8") as temp:
                temp.write(name)
            os.replace(temp.name, self._settings)
        except OSError:
            self._message = "Не удалось сохранить профиль на диске."
        self._saved = name

    def _schedule(self, delay):
        if self._timer:
            self._timer.cancel()
        self._timer = threading.Timer(delay, self._scan, args=(self._epoch,))
        self._timer.daemon = True
        self._timer.start()

    def _scan(self, epoch):
        with self._lock:
            if epoch != self._epoch or self._closed or self._progress:
                return
            original = self._profile
            auto = self._expected_running and self._mode == "Авто"
            initial = auto and not self._saved
            partial = {site: set() for site in TARGETS}
            self._progress = "Проверка…"
            self._message = ""
        started = time.monotonic()
        original_report = {}
        working = {}
        try:
            for index, name in enumerate(candidates(original, auto, partial, working), 1):
                with self._lock:
                    if epoch != self._epoch:
                        return
                    self._progress = f"Проверка · {name}" if auto else "Проверка…"
                    if initial and name in BASE_PROFILES:
                        self._progress = f"Первый подбор · {index}/{len(BASE_PROFILES)} · {name}"
                    if auto and (name != self._profile or not self._engine.running):
                        try:
                            self._switch(name)
                        except (EngineError, OSError) as exc:
                            self._record("start_error", profile=name, reason=type(exc).__name__)
                            continue
                    self._record("check", profile=name, active=self._engine.running, proxy=_system_proxy_enabled())
                attempts = 2 if auto and not initial and name == original else 1
                for attempt in range(attempts):
                    report = measure()
                    with self._lock:
                        if epoch != self._epoch:
                            return
                        self._record("results", profile=name, attempt=attempt + 1, **report)
                        if name == original:
                            original_report = report
                        if not auto:
                            self._report = report
                            if not healthy(report):
                                self._message = "Не все сервисы ответили успешно."
                            return
                        if not self._engine.running:
                            break
                        if name in BASE_PROFILES:
                            for site in TARGETS:
                                if reachable(report, site):
                                    partial[site].add(name)
                        if healthy(report):
                            if initial and name in BASE_PROFILES:
                                working[name] = report
                                break
                            self._report = report
                            self._remember(name)
                            self._record("selected", profile=name)
                            return
                        if attempt + 1 < attempts:
                            self._progress = f"Повторная проверка · {name}"
                    if attempt + 1 < attempts:
                        time.sleep(1)
                        with self._lock:
                            if epoch != self._epoch:
                                return
            with self._lock:
                if epoch != self._epoch:
                    return
                for name, report in working.items():
                    try:
                        self._switch(name)
                    except (EngineError, OSError):
                        continue
                    self._report = report
                    self._remember(name)
                    self._record("selected", profile=name)
                    return
                self._switch(original)
                self._report = original_report
                self._message = "Не найден профиль с доступом к обоим сервисам. Возвращён исходный."
        except Exception as exc:
            with self._lock:
                if epoch == self._epoch:
                    self._record("check_error", reason=type(exc).__name__)
                    self._message = "Сбой проверки."
                    self._report = {}
                    if auto:
                        try:
                            self._switch(original)
                        except (EngineError, OSError):
                            self._message = "Не удалось восстановить фильтр."
        finally:
            with self._lock:
                if epoch == self._epoch:
                    self._progress = ""
                    if auto:
                        self._schedule(max(1, INTERVAL - (time.monotonic() - started)))

    def _apply(self, mode, enabled):
        self._cancel()
        previous = self._profile
        was_running = self._expected_running
        self._report = {}
        self._message = ""
        self._reported_exit = False
        try:
            if enabled:
                if mode == "Авто":
                    target = self._saved or previous
                    try:
                        self._switch(target)
                    except (EngineError, OSError):
                        # A profile-specific startup failure should not prevent fallback.
                        self._profile = target
                        self._record("start_error", profile=target)
                else:
                    self._switch(mode)
            else:
                self._engine.stop()
                self._record("filter", active=False)
            self._mode = mode
            self._expected_running = enabled
            if enabled:
                self._schedule(0)
        except (EngineError, OSError) as exc:
            self._message = str(exc)
            self._record("filter_error", reason=type(exc).__name__)
            if was_running and enabled:
                try:
                    self._switch(previous)
                except (EngineError, OSError):
                    self._message = "Не удалось восстановить фильтр."
                if self._mode == "Авто":
                    self._schedule(INTERVAL)
            self._expected_running = self._engine.running

    def toggle(self):
        with self._lock:
            if not self._closed:
                self._apply(self._mode, not (self._engine.running or self._progress and self._expected_running))

    def select_mode(self, mode):
        with self._lock:
            if not self._closed and mode in ["Авто", *PROFILES] and mode != self._mode:
                self._apply(mode, self._expected_running)

    def diagnose(self):
        with self._lock:
            if not self._closed and not self._progress:
                self._cancel()
                self._schedule(0)

    def window_action(self, action):
        window = webview.windows[0]
        if action == "close":
            window.destroy()
        elif action == "minimize":
            window.minimize()
        elif action == "size":
            if self._maximized:
                window.restore()
            else:
                window.maximize()
            self._maximized = not self._maximized

    def _close(self):
        with self._lock:
            self._closed = True
            self._cancel()
            self._record("close")
            self._finish_log()
            self._engine.stop()


def main():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    mutex = kernel.CreateMutexW(None, False, r"Local\PozorofAntiDPI")
    if not mutex:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if ctypes.get_last_error() == 183:
            ctypes.windll.user32.MessageBoxW(None, "Pozorof Anti-DPI уже открыт.", TITLE, 0x40)
            return
        installation = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
        app = App(installation / "engine")
        window = webview.create_window(TITLE, html=_document(), js_api=app, width=550, height=548, frameless=True, easy_drag=False,
                                       min_size=(470, 455), background_color="#1b1b24", text_select=False)
        window.events.closing += app._close
        try:
            webview.start(gui="edgechromium")
        finally:
            app._close()
    finally:
        kernel.CloseHandle(mutex)


if __name__ == "__main__":
    try:
        main()
    except (OSError, webview.WebViewException) as error:
        ctypes.windll.user32.MessageBoxW(None, str(error), TITLE, 0x10)
