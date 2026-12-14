"""Own the lifetime of the local Windows packet-filter process."""

import ctypes
import os
import subprocess
import threading
import time
from ctypes import wintypes


YOUTUBE = (
    "youtube.com", "youtube-nocookie.com", "youtu.be", "googlevideo.com", "ytimg.com",
)
DISCORD = (
    "discord.com", "discord.gg", "discordapp.com", "discordapp.net", "discord.media", "discordcdn.com",
)
DOMAINS = YOUTUBE + DISCORD
ENGINE_FILES = (
    "winws2.exe", "WinDivert64.sys", "WinDivert.dll", "cygwin1.dll",
    "lua/zapret-lib.lua", "lua/zapret-antidpi.lua",
    "filters/windivert_part.discord_media.txt", "filters/windivert_part.quic_initial_ietf.txt",
    "files/quic_initial_www_google_com.bin",
)
READY_LINE = b"windivert initialized. capture is started."


class EngineError(RuntimeError):
    pass


BASE_PROFILES = {
    "Standard": "multidisorder:pos=1,midsld",
    "Split": "multisplit:pos=midsld",
    "Split+": "multisplit:pos=1,midsld",
    "Disorder": "multidisorder:pos=midsld",
}


# The first mode targets YouTube, the second Discord. Keep saved v0.5 names valid.
PROFILES = {name: (name, name) for name in BASE_PROFILES}
PROFILES.update({
    f"{yt} / {dc}": (yt, dc)
    for yt in BASE_PROFILES for dc in BASE_PROFILES if yt != dc
})


def _tls_rule(domains, mode):
    hosts = f"--hostlist-domains={','.join(domains)}"
    return [
        "--filter-tcp=443", "--filter-l7=tls", hosts, "--out-range=-d10",
        "--payload=tls_client_hello",
        "--lua-desync=fake:blob=fake_default_tls:tcp_md5:repeats=11:tls_mod=rnd,dupsid,sni=www.google.com",
        "--lua-desync=" + BASE_PROFILES[mode], "--new",
    ]


def engine_command(engine, profile="Standard"):
    yt, dc = PROFILES[profile]
    tls = _tls_rule(DOMAINS, yt) if yt == dc else _tls_rule(YOUTUBE, yt) + _tls_rule(DISCORD, dc)
    hosts = f"--hostlist-domains={','.join(DOMAINS)}"
    return [
        str(engine / "winws2.exe"), "--wf-l3=ipv4,ipv6", "--wf-tcp-out=443",
        "--lua-init=@lua/zapret-lib.lua", "--lua-init=@lua/zapret-antidpi.lua",
        "--wf-raw-part=@filters/windivert_part.quic_initial_ietf.txt",
        "--wf-raw-part=@filters/windivert_part.discord_media.txt",
        "--blob=quic_google:files/quic_initial_www_google_com.bin",
        *tls,
        "--filter-udp=443", "--filter-l7=quic", hosts, "--payload=quic_initial",
        "--lua-desync=fake:blob=quic_google:repeats=11", "--new",
        "--filter-l7=discord", "--payload=discord_ip_discovery",
        "--lua-desync=fake:blob=0x00000000000000000000000000000000:repeats=2",
    ]


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_longlong), ("job_time", ctypes.c_longlong),
        ("flags", wintypes.DWORD), ("min_working_set", ctypes.c_size_t),
        ("max_working_set", ctypes.c_size_t), ("active_process_limit", wintypes.DWORD),
        ("affinity", ctypes.c_size_t), ("priority_class", wintypes.DWORD),
        ("scheduling_class", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("basic", _BasicLimits), ("io_counters", ctypes.c_ulonglong * 6),
        ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
        ("peak_process_memory", ctypes.c_size_t), ("peak_job_memory", ctypes.c_size_t),
    ]


def _process_api():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
    ]
    kernel.SetInformationJobObject.restype = wintypes.BOOL
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    return kernel


class _EngineJob:
    def __init__(self):
        self._kernel = _process_api()
        self._handle = self._kernel.CreateJobObjectW(None, None)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = _ExtendedLimits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self._kernel.SetInformationJobObject(self._handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            error = ctypes.get_last_error()
            self.close()
            raise ctypes.WinError(error)

    def attach(self, pid):
        # AssignProcessToJobObject requires PROCESS_SET_QUOTA and PROCESS_TERMINATE.
        process = self._kernel.OpenProcess(0x101, False, pid)
        if not process:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not self._kernel.AssignProcessToJobObject(self._handle, process):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            self._kernel.CloseHandle(process)

    def close(self):
        if self._handle:
            self._kernel.CloseHandle(self._handle)
            self._handle = None


class Engine:
    def __init__(self, path):
        self.path = path
        self._process = None
        self._job = None

    @property
    def exit_code(self):
        return self._process.poll() if self._process else None

    @property
    def running(self):
        return self._process is not None and self._process.poll() is None

    def start(self, profile="Standard"):
        if self.running:
            return
        self.stop()
        if not all((self.path / name).is_file() for name in ENGINE_FILES):
            raise EngineError("Движок не найден. Распакуйте архив целиком и запустите приложение из этой папки.")
        if os.name != "nt" or not ctypes.windll.shell32.IsUserAnAdmin():
            raise EngineError("Для запуска сетевого фильтра нужны права администратора Windows.")
        try:
            self._job = _EngineJob()
            self._process = subprocess.Popen(
                engine_command(self.path, profile), cwd=self.path, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW,
            )
            # Keep draining output and retain only the startup marker.
            ready = threading.Event()
            reader = threading.Thread(target=self._read_startup, args=(self._process.stdout, ready), daemon=True)
            reader.start()
            self._job.attach(self._process.pid)
            deadline = time.monotonic() + 6
            while time.monotonic() < deadline:
                if not self.running:
                    raise EngineError(f"Фильтр завершился при запуске. Код {self._process.returncode}.")
                if ready.wait(0.08):
                    # WinDivert reports capture just before the engine initializes Lua.
                    time.sleep(0.2)
                    if self.running:
                        return
            raise EngineError("WinDivert не подтвердил запуск перехвата.")
        except (OSError, EngineError) as exc:
            self.stop()
            if isinstance(exc, EngineError):
                raise
            raise EngineError("Не удалось запустить сетевой фильтр.") from exc

    @staticmethod
    def _read_startup(output, ready):
        with output:
            for line in iter(lambda: output.readline(4096), b""):
                if line.strip() == READY_LINE:
                    ready.set()

    def stop(self):
        if self._job:
            self._job.close()
            self._job = None
        process, self._process = self._process, None
        if process and process.poll() is None:
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
