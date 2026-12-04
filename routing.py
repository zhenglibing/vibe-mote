# -*- coding: utf-8 -*-
"""前台窗口路由：**当前前台是哪个工具，就用哪套 profile**（按键映射 + 语音键目标）。

上游 VibeMote 同一时刻只有一套生效配置（config.json 顶层的 keys / voice），
换工具要到界面里手动套一次预设。这个模块把它扩成「多个 profile 并存 + 按前台窗口自动切换」：

    ┌ 前台窗口 ─→ 进程名 / 标题 ─→ 命中某个 profile ─→ keys + voice ┐
    │   (ZCode.exe)                 (zcode)                           │
    └ 一个都没命中 ─→ 回落 profile（= 顶层 keys / voice，和上游行为一致）┘

术语：
  · **应用预设**（profiles.APPS）：某个工具的一整套按键映射，如 zcode / workbuddy。
  · **语音目标**（profiles.VOICES）：语音键该发什么，如 zcode-native / qwen / windows。
  · **profile**（本模块）：一条路由规则 = 匹配条件 + 应用预设 + 语音目标，外加可选的内联覆盖。

只用标准库；按键线程（keys.KeyTap）和语音线程（voice.VoiceRole）都会调 Router.current()，
所以它必须线程安全、而且便宜（进程名带缓存，一次调用通常只花几十微秒）。
"""
from __future__ import annotations

import ctypes
import fnmatch
import os
import threading
import time
from ctypes import wintypes

import i18n

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_QueryFullProcessImageNameW = kernel32.QueryFullProcessImageNameW
_QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                        ctypes.POINTER(wintypes.DWORD)]
_QueryFullProcessImageNameW.restype = wintypes.BOOL

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_TITLE_MAX = 400          # 标题只用来匹配和显示，截掉超长的（终端标题有时带整条命令行）
_PID_TTL = 10.0           # 进程名缓存多久重查一次（PID 会被复用，不能永久缓存）

DEFAULT_PROFILE_ID = "default"
_FALLBACK_NAME_ZH = "默认（未匹配的工具）"
_FALLBACK_NAME_EN = "Default (unmatched tools)"


# ============================================================ 前台窗口
_exe_cache = {}           # pid -> (进程名, 查询时刻)
_exe_lock = threading.Lock()


def _exe_name(pid):
    """pid → 可执行文件名（如 ZCode.exe）；拿不到返回空串。

    只申请 PROCESS_QUERY_LIMITED_INFORMATION：对商店应用 / 别的用户的进程也常常能拿到，
    而且不会像 PROCESS_QUERY_INFORMATION 那样被拒。
    """
    now = time.monotonic()
    with _exe_lock:
        hit = _exe_cache.get(pid)
        if hit and now - hit[1] < _PID_TTL:
            return hit[0]
    name = ""
    if pid:
        h = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if h:
            try:
                size = wintypes.DWORD(1024)
                buf = ctypes.create_unicode_buffer(1024)
                if _QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                    name = os.path.basename(buf.value)
            finally:
                kernel32.CloseHandle(h)
    with _exe_lock:
        _exe_cache[pid] = (name, now)
        if len(_exe_cache) > 512:              # 防泄漏：缓存太大就整体重来
            _exe_cache.clear()
    return name


def _window_title(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    n = min(n, _TITLE_MAX)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def foreground():
    """(进程名, 窗口标题, pid, hwnd)。没有前台窗口时各项为空 / 0。

    GetWindowTextW 对别的进程的窗口**不发消息**（读的是系统缓存的那份标题），
    所以不会把卡死的窗口拖进来一起卡。
    """
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return "", "", 0, 0
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return _exe_name(pid.value), _window_title(hwnd), pid.value, hwnd


# ============================================================ profile 归一化
def _str_list(v):
    """配置里的匹配模式 → 小写、去空白、去空的列表。"""
    if isinstance(v, str):
        v = [v]
    out = []
    for x in (v or []):
        s = str(x).strip().lower()
        if s and s not in out:
            out.append(s)
    return out


def normalize_profile(p, idx=0):
    """一条路由规则 → 运行时用的形状。不合法的项一律给安全默认值，不抛异常。"""
    if not isinstance(p, dict):
        p = {}
    keys = p.get("keys") if isinstance(p.get("keys"), dict) else {}
    vs = p.get("voice_spec") if isinstance(p.get("voice_spec"), dict) else None
    pid = str(p.get("id") or "").strip()
    # 模板里的名字可能是 (zh, en) 一对：按当前语言取一条（直接 str() 会得到元组的字面量）
    name = i18n.pick(p.get("name"))
    return {
        "id": pid or f"route{idx}",
        "name": str(name or "").strip(),
        "enabled": bool(p.get("enabled", True)),
        "process": _str_list(p.get("process")),
        "title": _str_list(p.get("title")),
        "app": str(p.get("app") or "").strip(),        # 应用预设 id；default = 用顶层 keys
        "voice": str(p.get("voice") or "").strip(),    # 语音目标 id
        "keys": dict(keys),                           # 内联覆盖（叠在预设之上）
        "voice_spec": dict(vs) if vs else None,       # 内联语音目标（优先于 voice id）
    }


def sanitize_routes(routes):
    """配置里的 routes 段 → 干净的可落盘形状（save_config 用）。"""
    r = routes if isinstance(routes, dict) else {}
    profs = r.get("profiles")
    if not isinstance(profs, list):
        profs = []
    return {
        "enabled": bool(r.get("enabled", True)),
        "profiles": [normalize_profile(p, i) for i, p in enumerate(profs)],
    }


# ============================================================ 路由器
class Router:
    """按前台窗口挑 profile。

    用法：
        r = Router()
        r.configure(cfg)                 # cfg 是整份运行时配置（含 routes / keys / voice）
        prof = r.current()               # {"id","name","keys","voice_spec",...}

    ``enabled=False`` 或一条规则都没有时，current() 永远返回回落 profile ——
    也就是上游的行为（顶层 keys + 顶层 voice），界面上的「按键映射」「语音」两页照常可用。
    """

    def __init__(self, on_change=None):
        self._lock = threading.Lock()
        self._on_change = on_change
        self.enabled = True
        self.profiles = []               # 归一化后的路由规则（保持配置里的顺序）
        self.resolved = []               # 解析好 keys / voice 的 profile，供 current() 直接用
        self.fallback = {}               # 回落 profile：顶层 keys + 顶层 voice
        self.base_keys = {}
        self.base_voice = {}
        self.lang = "zh"
        self.last = None                 # 上一次 current() 返回的 profile（给 snapshot 用）
        self.last_info = ("", "", 0, 0)

    # ---------- 配置 ----------
    def configure(self, cfg, lang=None):
        """用整份配置重建规则表。配置怎么写坏都不该让路由器挂掉。"""
        cfg = cfg or {}
        import profiles

        with self._lock:
            self.lang = lang or self.lang
            self.enabled = bool((cfg.get("routes") or {}).get("enabled", True))
            self.base_keys = dict(cfg.get("keys") or {})
            self.base_voice = dict(cfg.get("voice") or {})
            self.fallback = {
                "id": DEFAULT_PROFILE_ID,
                "name": (_FALLBACK_NAME_ZH if self.lang != "en" else _FALLBACK_NAME_EN),
                "keys": self.base_keys,
                "voice_spec": dict(self.base_voice),
                "voice_kind": (self.base_voice or {}).get("via", "ime"),
                "process": [], "title": [], "app": "", "voice": "",
            }
            self.profiles = sanitize_routes(cfg.get("routes"))["profiles"]
            self.resolved = [self._resolve(p, profiles) for p in self.profiles]
            self.last = None

    def _resolve(self, p, profiles):
        """规则 → 可直接使用的 profile：应用预设 + 内联覆盖 → keys；语音目标 → spec。

        ``app`` 三种写法：
          · 省略 / 空串 → 只用内联 keys（没有就是"这个工具不映射任何键"）；
          · ``default``   → 继承顶层 keys（界面「按键映射」页改的那套），再叠内联覆盖；
          · 其它          → profiles.APPS 里的一套预设，再叠内联覆盖。
        """
        keys = {}
        app = p["app"]
        if app == DEFAULT_PROFILE_ID:
            keys.update(self.base_keys)
        elif app:
            preset = profiles.APPS.get(app)
            keys.update(dict((preset or {}).get("keys") or {}))
            if not p["name"]:
                p["name"] = (preset or {}).get("name") or app
        if not p["name"]:
            p["name"] = p["id"]
        # 模板里的名字可能是 (zh, en) 一对 —— 按当前语言取一条，免得进日志 / 界面时还是个元组
        p["name"] = profiles.i18n.pick(p["name"])
        keys.update(p["keys"])

        spec = p["voice_spec"]
        if spec is None:
            target = profiles.VOICES.get(p["voice"]) if p["voice"] else None
            spec = dict(target["spec"]) if (target and target.get("spec")) else None
        out = dict(p)
        out["keys"] = keys
        out["voice_spec"] = spec
        out["voice_kind"] = (spec or {}).get("via", "ime")
        return out

    def _match(self, exe, title):
        """进程名和标题两组模式，任一命中即匹配；规则按顺序，先到先得。模式已小写。"""
        exe = (exe or "").lower()
        title = (title or "").lower()
        for p in self.resolved:
            if not p["enabled"]:
                continue
            if exe and any(fnmatch.fnmatchcase(exe, pat) for pat in p["process"]):
                return p
            if title and any(fnmatch.fnmatchcase(title, pat) for pat in p["title"]):
                return p
        return None

    def _pick(self):
        """前台窗口 → profile（不回调）。调用方持有 self._lock。"""
        exe, title, pid, hwnd = foreground()
        prof = self._match(exe, title) or self.fallback
        changed = (self.last is None or self.last["id"] != prof["id"])
        self.last = prof
        self.last_info = (exe, title, pid, hwnd)
        return prof, changed

    # ---------- 查询 ----------
    def current(self):
        """现在该用哪个 profile。永远有返回值（最差是回落 profile）。"""
        with self._lock:
            if not self.enabled or not self.resolved:
                self.last, self.last_info = self.fallback, ("", "", 0, 0)
                return self.fallback
            prof, changed = self._pick()
        if changed and self._on_change:
            try:
                self._on_change(prof, *self.last_info[:2])
            except Exception:
                pass
        return prof

    def mapped_keys(self):
        """所有**会生效**的 profile 里被映射的按键 id 的并集。

        keys.KeyTap 靠它决定钩子里"清位"哪些 usage：清位必须发生在**按键报文进系统的那一刻**，
        而那时还没解析 profile —— 所以只要任何一个 profile 映射了这个键，就得清位，
        否则那个键会"原生动作 + 映射动作"双发（音量键就会顺带调系统音量）。
        路由关着 / 这条规则没启用时，它的键不在并集里：否则清了位却没人发映射动作，键就"失灵"了。
        """
        with self._lock:
            if not self.enabled:
                return set(self.base_keys)
            out = set(self.base_keys)
            for p in self.resolved:
                if p["enabled"]:
                    out.update(p["keys"])
            return out

    def all_voice_specs(self):
        """所有启用 profile 的语音目标 spec（启动时一次性校验 / 日志用）。"""
        with self._lock:
            return [dict(p["voice_spec"]) for p in self.resolved
                    if p["enabled"] and p["voice_spec"]]

    def snapshot(self, probe=False):
        """给界面 / 诊断用：当前前台是谁、解析到了哪个 profile。

        ``probe=True`` 现场再看一眼前台窗口（界面上那个"当前工具"就是靠它实时刷新的）；
        否则回报的是上一次按键 / 语音事件解析到的结果。
        """
        with self._lock:
            if probe and self.enabled and self.resolved:
                prof = self._pick()[0]
            else:
                prof = self.last or self.fallback
            exe, title, pid, hwnd = self.last_info
            return {
                "enabled": bool(self.enabled),
                "count": len(self.resolved),
                "exe": exe, "title": title, "pid": pid,
                "profile": prof.get("id", ""),
                "profile_name": prof.get("name", ""),
                "voice_kind": prof.get("voice_kind", "ime"),
                "voice": dict(prof.get("voice_spec") or {}),
            }
