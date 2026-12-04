# -*- coding: utf-8 -*-
"""系统默认录音设备：读 / 切 / 还原（纯 ctypes，不装任何东西、不要管理员）。

为什么需要它：「复用工具自带识别」（via=native）的那条路上，ZCode / WorkBuddy 这些
Electron 应用用 getUserMedia 录音时**不挑设备**，录的永远是系统默认录音设备。
而遥控器的声音只能从虚拟声卡（CABLE Output）出来 —— 所以说话那几秒必须让
「系统默认录音设备」= CABLE Output，说完再换回真实麦克风。只在那几秒里切，
平时微信 / 飞书 / 录音机照旧用真实麦克风。

用的是 Windows 自己的两个 COM 接口：
  · IMMDeviceEnumerator（公开、有文档）：枚举端点、读默认端点；
  · IPolicyConfig（**没有文档**，但 SoundSwitch / EarTrumpet / pycaw 都在用）：
    设置默认端点。它的虚表位置在不同 Windows 版本上不同（见 _POLICY_VARIANTS），
    所以每次设完都**读回核对** —— 对不上就如实报失败，绝不假装成功。

本文件不说话（不产生面向用户的文案），只返回 (ok, 错误串)，由 voice.py 翻译成人话。
"""
from __future__ import annotations

import ctypes
import os
import threading
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(HERE, "_mic_restore.txt")   # 崩溃自愈：进程被杀后下次启动据此还原

HRESULT = ctypes.c_long
VOID_P = ctypes.c_void_p
DWORD = wintypes.DWORD
LPWSTR = wintypes.LPWSTR

FLOW_RENDER, FLOW_CAPTURE = 0, 1
ROLE_CONSOLE, ROLE_MULTIMEDIA, ROLE_COMMUNICATIONS = 0, 1, 2
STATE_ACTIVE = 0x1

# PKEY_Device_FriendlyName：端点的名字，形如「麦克风 (Realtek(R) Audio)」「CABLE Output (VB-Audio…)」
# —— 和 sounddevice / 系统设置里看到的是同一个名字。
_PKEY_FRIENDLYNAME = ("{a45c254e-df1c-4efd-8020-67d146a850e0}", 14)

_CLSID_MMDeviceEnumerator = "{BCDE0395-E52F-467C-8E3D-C4579291692E}"
_IID_IMMDeviceEnumerator = "{A95664D2-9614-4F35-A746-DE8DB63617E6}"
_CLSID_PolicyConfig = "{870af99c-171d-4f9e-af0d-e63df40c2bc9}"
# (接口 IID, SetDefaultEndpoint 在虚表里的下标)。先试 Win7+ 那套，再退到 Vista 那套
# —— 顺序和 pycaw 一致（它这套在 Win10 / Win11 上被大量使用）。
_POLICY_VARIANTS = [
    ("{f8679f50-850a-41cf-9c72-430f290290c8}", 13),
    ("{568b9108-44bf-40b4-9006-86afe5b5a620}", 12),
]

_ole32 = ctypes.WinDLL("ole32", use_last_error=True)
# COM 对象都在同一次调用里建 / 释放；这把锁只是别让两个线程同时切设备。
# 必须可重入：set_default() 设完要在锁里调 default_endpoint() 读回核对。
_lock = threading.RLock()


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", DWORD), ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]


def _guid(text):
    t = text.strip().strip("{}").replace("-", "")
    return _GUID(int(t[0:8], 16), int(t[8:12], 16), int(t[12:16], 16),
                 (ctypes.c_ubyte * 8)(*bytes.fromhex(t[16:32])))


class _PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", DWORD)]


class _PV_U(ctypes.Union):
    # 带一个 8 字节对齐的成员，让联合体在 x64 上从偏移 8 开始（和系统一致）
    _fields_ = [("pwszVal", LPWSTR), ("llVal", ctypes.c_longlong),
                ("raw", ctypes.c_byte * 16)]


class _PROPVARIANT(ctypes.Structure):
    _fields_ = [("vt", wintypes.WORD), ("wReserved1", wintypes.WORD),
                ("wReserved2", wintypes.WORD), ("wReserved3", wintypes.WORD),
                ("u", _PV_U)]


_VT_LPWSTR = 31


# ============================================================ COM 基础
def _ensure_com():
    """本线程没初始化过 COM 就初始化成 MTA；已经初始化过（任何模式）就直接用。"""
    _ole32.CoInitializeEx(None, 0x0)


def _cocreate(clsid_text, iid_text):
    clsid, iid, obj = _guid(clsid_text), _guid(iid_text), VOID_P()
    hr = _ole32.CoCreateInstance(ctypes.byref(clsid), None, 0x17,
                                 ctypes.byref(iid), ctypes.byref(obj))
    if hr != 0 or not obj:
        raise OSError(f"CoCreateInstance({iid_text}) failed: 0x{hr & 0xFFFFFFFF:08X}")
    return obj


def _release(obj):
    if obj:
        try:
            _call(obj, 2, HRESULT)(obj)            # IUnknown::Release
        except Exception:
            pass


def _call(obj, index, restype, *argtypes):
    """按虚表下标调一个 COM 方法（x64 上 COM 方法都是同一个调用约定）。"""
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(VOID_P))).contents
    return ctypes.WINFUNCTYPE(restype, VOID_P, *argtypes)(vtbl[index])


# ============================================================ 枚举 / 读取
def _friendly_name(dev):
    store = VOID_P()
    hr = _call(dev, 4, HRESULT, DWORD, ctypes.POINTER(VOID_P))(dev, 0, ctypes.byref(store))
    if hr != 0 or not store:
        return ""
    try:
        key = _PROPERTYKEY(_guid(_PKEY_FRIENDLYNAME[0]), _PKEY_FRIENDLYNAME[1])
        pv = _PROPVARIANT()
        hr = _call(store, 5, HRESULT, ctypes.POINTER(_PROPERTYKEY),
                   ctypes.POINTER(_PROPVARIANT))(store, ctypes.byref(key), ctypes.byref(pv))
        if hr != 0 or pv.vt != _VT_LPWSTR:
            return ""
        return str(pv.u.pwszVal or "")
    finally:
        _release(store)


def _device_id(dev):
    p = VOID_P()
    hr = _call(dev, 5, HRESULT, ctypes.POINTER(VOID_P))(dev, ctypes.byref(p))
    if hr != 0 or not p:
        return ""
    try:
        return ctypes.wstring_at(p)            # 端点 id 是系统分配的，读完必须 CoTaskMemFree
    finally:
        _ole32.CoTaskMemFree(ctypes.cast(p, VOID_P))


def _device_state(dev):
    st = DWORD(0)
    _call(dev, 6, HRESULT, ctypes.POINTER(DWORD))(dev, ctypes.byref(st))
    return int(st.value)


def capture_devices(mask=STATE_ACTIVE):
    """录音端点：[{"id","name","state"}]。默认只列**在用**的（STATE_ACTIVE）。

    顺带说明 state（IMMDevice 的 DEVICE_STATE 位）：1=在用 2=已禁用 4=不存在 8=未插。
    """
    with _lock:
        _ensure_com()
        enum = _cocreate(_CLSID_MMDeviceEnumerator, _IID_IMMDeviceEnumerator)
        coll = VOID_P()
        out = []
        try:
            hr = _call(enum, 3, HRESULT, DWORD, DWORD,
                       ctypes.POINTER(VOID_P))(enum, FLOW_CAPTURE, mask,
                                               ctypes.byref(coll))
            if hr != 0 or not coll:
                return out
            n = wintypes.UINT(0)
            _call(coll, 3, HRESULT, ctypes.POINTER(wintypes.UINT))(coll, ctypes.byref(n))
            for i in range(n.value):
                dev = VOID_P()
                if _call(coll, 4, HRESULT, wintypes.UINT,
                         ctypes.POINTER(VOID_P))(coll, i, ctypes.byref(dev)) != 0 or not dev:
                    continue
                try:
                    did = _device_id(dev)
                    if did:
                        out.append({"id": did, "name": _friendly_name(dev),
                                    "state": _device_state(dev)})
                finally:
                    _release(dev)
            return out
        finally:
            _release(coll)
            _release(enum)


def find_endpoint(needle, exclude=("voicemeeter", "point")):
    """按名字子串（不区分大小写）找一个**在用**的录音端点；找不到返回空串。

    默认排除 Voicemeeter 的 "Point" 那一侧 —— 它的名字里也带 "CABLE …"，但那是另一个产品。
    """
    needle = (needle or "").lower()
    if not needle:
        return ""
    for d in capture_devices():
        name = d["name"].lower()
        if needle in name and not any(x in name for x in (exclude or ())):
            return d["id"]
    return ""


def endpoint_name(endpoint_id):
    for d in capture_devices():
        if d["id"] == endpoint_id:
            return d["name"]
    return ""


def set_default(endpoint_id, role=ROLE_CONSOLE):
    """把某个端点设成默认。返回 (ok, 错误串)。设完读回核对，对不上算失败。"""
    if not endpoint_id:
        return False, "no endpoint id"
    with _lock:
        _ensure_com()
        last = ""
        for iid, index in _POLICY_VARIANTS:
            try:
                pol = _cocreate(_CLSID_PolicyConfig, iid)
            except OSError as e:
                last = str(e)
                continue
            try:
                hr = _call(pol, index, HRESULT, wintypes.LPCWSTR,
                           DWORD)(pol, str(endpoint_id), role)
            except Exception as e:                  # 虚表位置不对时可能抛 AccessViolation
                last = f"{type(e).__name__}: {e}"
                continue
            finally:
                _release(pol)
            if hr < 0:
                last = f"SetDefaultEndpoint HRESULT 0x{hr & 0xFFFFFFFF:08X}"
                continue
            if default_endpoint(FLOW_CAPTURE, role) == endpoint_id:
                return True, ""
            last = "read-back mismatch"
        return False, last


# ============================================================ 崩溃自愈
# 进程在"说话那几秒"里被杀 / 崩溃，默认设备就会停在虚拟声卡上。所以切之前先把
# 原来的设备写进一个文件，还原后删掉；下次启动看到文件还在就把它还原回去。
def remember_default(endpoint_id, name=""):
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            f.write(f"{endpoint_id or ''}\n{name or ''}\n")
        return True
    except OSError:
        return False


def forget_default():
    try:
        os.remove(STATE_FILE)
    except OSError:
        pass


def recall_default():
    """上次没还原成的那次：返回 (端点 id, 名字) 或 None。"""
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    if not lines or not lines[0].strip():
        forget_default()
        return None
    return lines[0].strip(), (lines[1].strip() if len(lines) > 1 else "")


def default_endpoint(flow=FLOW_CAPTURE, role=ROLE_CONSOLE):
    """默认端点的 id（形如 {0.0.0.00000000}.{…}）；没有默认设备返回空串。"""
    with _lock:
        _ensure_com()
        enum = _cocreate(_CLSID_MMDeviceEnumerator, _IID_IMMDeviceEnumerator)
        dev = VOID_P()
        try:
            hr = _call(enum, 4, HRESULT, DWORD, DWORD,
                       ctypes.POINTER(VOID_P))(enum, flow, role, ctypes.byref(dev))
            if hr != 0 or not dev:
                return ""
            return _device_id(dev)
        finally:
            _release(dev)
            _release(enum)


def _diagnose(all_states=False):
    """`python audiodev.py [--all]`：列出录音端点和三个角色的默认设备。只读，不改任何设置。"""
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    mask = 0xF if all_states else STATE_ACTIVE
    label = {1: "active", 2: "disabled", 4: "notpresent", 8: "unplugged"}
    print(f"capture endpoints ({'all states' if all_states else 'active only'}):")
    for d in capture_devices(mask):
        print(f"  [{label.get(d['state'], d['state'])}] {d['id']}  {d['name']}")
    for role, nm in ((ROLE_CONSOLE, "console"), (ROLE_MULTIMEDIA, "multimedia"),
                     (ROLE_COMMUNICATIONS, "communications")):
        print(f"default capture ({nm}): {default_endpoint(FLOW_CAPTURE, role)}")
    print("default render (console):", default_endpoint(FLOW_RENDER, ROLE_CONSOLE))


if __name__ == "__main__":
    _diagnose("--all" in os.sys.argv)
