# -*- coding: utf-8 -*-
"""预设方案：目标应用 × 输入法 → 一整套映射。

数据来源（都写清楚了，别凭印象改）：

  · WorkBuddy：**它自己的设置页 → 快捷键**（以该页为准）。原样对应：
    Ctrl+, 打开设置 / Ctrl+D 语音录制开关 /
    Ctrl+F 对话内搜索 / Enter 发送 / Shift+Enter 换行 / Ctrl+N 新建对话 /
    Esc 停止生成 / Ctrl+[ 上一个任务 / Ctrl+] 下一个任务 / Ctrl+B 左侧栏 /
    Ctrl+Shift+B 右侧产物面板 / F11 全屏 / Shift+Alt+W 唤起隐藏主窗口。

  · Codex = ChatGPT 桌面客户端：**官方 Commands 参考页**（Windows 一节）。
    最关键的几条：核准请求 = Enter、拒绝请求 = Esc；上一个/下一个聊天 =
    Ctrl+Shift+[ / ]；下一个需要关注的聊天 = Ctrl+Alt+A；新建聊天 = Ctrl+N；
    切换侧边栏 = Ctrl+B；切换底部面板 = Ctrl+J；切换终端 = Ctrl+`；
    搜索文件 = Ctrl+P；字号 = Ctrl+= / Ctrl+-；全屏 = F11。

  · 输入法语音键：开源参考实现 ZSTDJan/windows-remote-mic-app 的
    voice_hotkey_sync_windows.py（DEFAULT_PROVIDER_HOTKEYS）——
    搜狗 rctrl、微信输入法 lctrl+lwin、Windows 语音输入 win+h。
    千问 = 右 Alt，依据它自己的 voice_settings.json（windows.vk.165）。
"""

# 中英双语：界面上的名字与备注按当前语言取（机制见 i18n.py）。
import i18n

# 每个映射：type 取 key/combo/hold/holdcombo/mouse/text
def _k(v):
    return {"type": "key", "value": v, "mods": [], "text": ""}


def _c(v, *mods):
    return {"type": "combo", "value": v, "mods": list(mods), "text": ""}


def _wheel(direction):
    """上/下 = 滚轮，而且是**按住不放连续滚**（轻点滚一格，按住一直滚）。

    跟出厂默认保持一致（app.py 的 RECOMMENDED 也是 holdmouse）：
    不然"一键套预设"会把默认那个更好用的行为换回"按一下只滚一格"。
    """
    return {"type": "holdmouse", "value": direction, "mods": [], "text": ""}


# 「审批」这两个动作：ChatGPT/Codex 官方就是 Enter 批准、Esc 拒绝。
# 抽成函数，将来要换成 y/n 或 1/2 只改这一处。
def _approve_yes():
    return _k("ENTER")


def _approve_no():
    return _k("ESC")


def _text(s):
    """文本动作：按下就把这段字**打进去**。

    ⚠ 故意**不补回车**（按 OK 才是回车）—— 2026-09-15 跟需求方确认过：
    `/clear`、`/exit`、`commit + push` 这些打完字，由用户自己按 OK 提交，
    这样也能先看一眼、不满意就删掉，比自动回车安全。
    """
    return {"type": "text", "value": "", "mods": [], "text": s}


APPS = {
    "workbuddy": {
        "name": i18n.pair("WorkBuddy", "WorkBuddy"),
        "note": i18n.pair("按 WorkBuddy 自己的快捷键页做的（最准）",
                          "Built from WorkBuddy's own shortcuts page (most accurate)"),
        "keys": {
            "ok":      _k("ENTER"),                      # 发送消息
            "back":    _k("ESC"),                        # 停止生成
            "up":      _wheel("wheel_up"),
            "down":    _wheel("wheel_down"),
            "left":    _c("LBRACKET", "CTRL"),           # 上一个任务
            "right":   _c("RBRACKET", "CTRL"),           # 下一个任务
            "home":    _c("N", "CTRL"),                  # 新建对话
            "power":   _c("W", "SHIFT", "ALT"),          # 唤起/隐藏主窗口
            "input":   _c("F", "CTRL"),                  # 对话内搜索
            "mute":    _c("B", "CTRL"),                  # 切换左侧栏
            "volup":   _c("B", "CTRL", "SHIFT"),         # 切换右侧产物面板
            "voldown": _k("F11"),                        # 全屏
            "youtube": _approve_yes(),                   # 审批：同意
            "netflix": _approve_no(),                    # 审批：拒绝
        },
    },
    "codex": {
        "name": i18n.pair("Codex / ChatGPT 客户端", "Codex / ChatGPT desktop app"),
        "note": i18n.pair("按 OpenAI 官方 Commands 参考页（Windows）做的",
                          "Built from OpenAI's official Commands reference (Windows)"),
        "keys": {
            "ok":      _k("ENTER"),                      # 发送 / 批准请求
            "back":    _k("ESC"),                        # 停止 / 拒绝请求
            "up":      _wheel("wheel_up"),
            "down":    _wheel("wheel_down"),
            "left":    _c("LBRACKET", "CTRL", "SHIFT"),  # 上一个聊天
            "right":   _c("RBRACKET", "CTRL", "SHIFT"),  # 下一个聊天
            "home":    _c("N", "CTRL"),                  # 新建聊天
            "power":   _k("F11"),                        # 全屏
            "input":   _c("A", "CTRL", "ALT"),           # 下一个需要关注的聊天
            "mute":    _c("B", "CTRL"),                  # 切换侧边栏
            "volup":   _c("EQUAL", "CTRL"),              # 增大字号
            "voldown": _c("MINUS", "CTRL"),              # 减小字号
            "youtube": _approve_yes(),
            "netflix": _approve_no(),
        },
    },
    "zcode": {
        # 依据：ZCode 4.1.2 自带的快捷键默认表（app.asar 里的 defaultBindings，Windows 一侧）。
        "name": i18n.pair("ZCode", "ZCode"),
        "note": i18n.pair("按 ZCode 自己的默认快捷键做的（4.1.2）",
                          "Built from ZCode's own default shortcuts (4.1.2)"),
        "keys": {
            "ok":      _k("ENTER"),                      # 发送消息（composerSend）
            "back":    _k("ESC"),                        # 取消 / 关掉补全
            "up":      _wheel("wheel_up"),
            "down":    _wheel("wheel_down"),
            "left":    _c("LBRACKET", "CTRL", "SHIFT"),  # 上一个任务
            "right":   _c("RBRACKET", "CTRL", "SHIFT"),  # 下一个任务
            "home":    _c("N", "CTRL"),                  # 新建任务
            "power":   _c("F", "CTRL", "SHIFT"),         # 进入/退出全视图
            "input":   _c("K", "CTRL"),                  # 打开命令中心
            "mute":    _c("J", "CTRL"),                  # 切换终端
            "volup":   _c("B", "CTRL", "ALT"),           # 切换右侧面板
            "voldown": _c("B", "CTRL"),                  # 切换侧边栏
            "youtube": _approve_yes(),                   # 审批：同意
            "netflix": _approve_no(),                    # 审批：拒绝
        },
    },
    "claude": {
        "name": i18n.pair("Claude Code", "Claude Code"),
        "note": i18n.pair("按 Claude Code 命令行的习惯做的：方向键导航，另三个键直接打斜杠命令/指令",
                          "Built around Claude Code's CLI habits: arrow-key navigation plus three "
                          "keys that type slash commands / a prompt"),
        "keys": {
            "ok":      _k("ENTER"),                      # 提交输入
            "back":    _k("BACKSPACE"),                  # 删一个字符
            "up":      _k("UP"),                         # ↓ 普通方向键（不用滚轮：菜单/历史更直观）
            "down":    _k("DOWN"),
            "left":    _k("LEFT"),
            "right":   _k("RIGHT"),
            "home":    _k("ESC"),                        # 取消当前输入 / 关掉补全
            "power":   _text("/exit"),                   # 打字：退出
            "input":   _c("TAB", "SHIFT"),               # 反向切换（权限模式 / 补全候选）
            "mute":    _k("ENTER"),                      # 和 OK 一样是回车（需求方确认：保持截图那套）
            "volup":   _wheel("wheel_up"),               # 侧边：按住不放连续滚
            "voldown": _wheel("wheel_down"),
            "youtube": _text("/clear"),                  # 打字：清空上下文
            "netflix": _text("commit + push"),           # 打字：让它提交并推送
        },
    },
    "generic": {
        "name": i18n.pair("通用（浏览器 / 任意程序）", "Generic (browser / any app)"),
        "note": i18n.pair("只用各程序都常见的键，不依赖具体 App",
                          "Only keys that are common across apps; not tied to one app"),
        "keys": {
            "ok":      _k("ENTER"),
            "back":    _k("ESC"),
            "up":      _wheel("wheel_up"),
            "down":    _wheel("wheel_down"),
            "left":    _c("PAGEUP", "CTRL"),             # 上一个标签页/会话
            "right":   _c("PAGEDOWN", "CTRL"),           # 下一个标签页/会话
            "home":    _c("T", "CTRL"),                  # 新标签页
            "power":   _k("F11"),                        # 全屏
            "input":   _c("L", "CTRL"),                  # 地址栏 / 行号
            "mute":    _c("B", "CTRL"),                  # 侧边栏
            "volup":   _c("EQUAL", "CTRL"),
            "voldown": _c("MINUS", "CTRL"),
            "youtube": _approve_yes(),
            "netflix": _approve_no(),
        },
    },
}

# 输入法 → 语音键。status: ok=已确认 / try=照参考实现填、未确认 / no=已知不行
IMES = {
    "qwen": {
        "name": i18n.pair("千问输入法", "Qianwen IME"),
        "spec": {"mode": "hold", "key": "RALT", "mods": []},
        "status": "ok",
        "note": i18n.pair("按住右 Alt。依据它自己的配置（windows.vk.165）。"
                         "需要在「语音」页开一次「允许注入」，否则它会丢弃程序发的按键。",
                         "Hold Right Alt. Based on its own config (windows.vk.165). "
                         "You must turn on “allow injection” once on the “Voice” page, "
                         "otherwise it discards the keys this program sends."),
    },
    "sogou": {
        "name": i18n.pair("搜狗语音输入", "Sogou voice input"),
        "spec": {"mode": "hold", "key": "RCTRL", "mods": []},
        "status": "ok",
        "note": i18n.pair("按住右 Ctrl。已确认：搜狗语音助手自己的日志里写着 "
                         "`[KeyboardService] Loaded long press hotkey from store: RightCtrl`，"
                         "而且 longPressHotkeyEnabled/freespeakEnabled 都是 true。"
                         "它跟千问的语音键（右 Alt）**不冲突**，可以同时装。"
                         "（搜狗那个设置界面偶尔会被卡在新手引导里打不开，但语音键照旧是这个。）",
                         "Hold Right Ctrl. Confirmed: Sogou's own voice-assistant log says "
                         "`[KeyboardService] Loaded long press hotkey from store: RightCtrl`, "
                         "and longPressHotkeyEnabled/freespeakEnabled are both true. "
                         "It does **not conflict** with Qianwen's voice key (Right Alt), "
                         "so both can be installed at the same time. "
                         "(Sogou's settings window occasionally gets stuck in its "
                         "onboarding wizard, but the voice key is still this one.)"),
    },
    "wechat": {
        "name": i18n.pair("微信输入法", "WeChat IME"),
        "spec": {"mode": "hold", "key": "LWIN", "mods": ["CTRL", "LWIN"]},
        "status": "try",
        "note": i18n.pair("按住 Ctrl+Win（微信输入法 2.1.2 迁移后的默认）。"
                         "它不提供静默改键接口，改完要在它自己的设置里核对一致。",
                         "Hold Ctrl+Win (the default after the WeChat IME 2.1.2 migration). "
                         "It offers no silent rebinding API, so check that its own settings "
                         "agree with this."),
    },
    "windows": {
        "name": i18n.pair("Windows 语音输入（系统自带）", "Windows voice typing (built in)"),
        "spec": {"mode": "tap", "key": "H", "mods": ["LWIN"]},
        "status": "ok",
        "note": i18n.pair("按一下 Win+H。系统固定，且是**开关式**不是按住，所以模式必须是「按一下」。"
                         "中文识别质量一般。",
                         "Tap Win+H. Fixed by the OS — and it is a **toggle**, not "
                         "push-to-talk, so the mode must be “tap”. Recognition quality "
                         "is mediocre."),
    },
    "doubao": {
        "name": i18n.pair("豆包输入法", "Doubao IME"),
        "spec": {"mode": "hold", "key": "RALT", "mods": []},
        "status": "no",
        "note": i18n.pair("按住右 Alt。⚠ 已知不行：豆包会拦程序注入的按键"
                         "（要挂进它的进程里抹掉注入标记，本程序不做这种事）。",
                         "Hold Right Alt. ⚠ Known not to work: Doubao blocks injected "
                         "keystrokes (getting around it would mean hooking its process "
                         "to wipe the injection flag — this program does not do that)."),
    },
    "custom": {
        "name": i18n.pair("自定义（不动现有语音设置）", "Custom (leave the voice settings alone)"),
        "spec": None,
        "status": "ok",
        "note": i18n.pair("保持你当前在「语音」页里的设置不变。",
                         "Keeps whatever you currently have on the “Voice” page."),
    },
}

DEFAULT_APP = "workbuddy"
DEFAULT_IME = "qwen"


# ============================================================ 语音目标
# 语音键该发什么。spec 比上游多一个 **via** 字段，决定"声音从哪个设备被听见"：
#
#   via = "ime"（缺省，= 上游行为）
#       不动系统默认录音设备。输入法里把麦克风选成 CABLE Output，它只认那一路。
#
#   via = "native"（复用工具自带的识别）
#       ZCode / WorkBuddy / 系统听写这些用 getUserMedia 录音时**不挑设备**，录的是
#       系统默认录音设备。所以说话那几秒，桥接把默认录音设备切到 CABLE Output，
#       再发工具自己的语音快捷键；文字由工具自己的云端识别直接进它的输入框。
#       不需要任何输入法，代价是声音会进那个工具自己的云。
#
# native 的几个可调项（都有默认值，写在 spec 里即可覆盖）：
#   lead_ms  按下语音键后，音频先攒多久再往声卡放（工具从收到快捷键到真正开始录音
#            要 0.5~1.5 秒：开麦克风 + 取票 + 握手），默认 900 —— 不然开头一个字会被吃掉
#   tail_ms  发完"停止"后等多久再把默认录音设备还原（给工具收尾的时间），默认 800
#   stop     松开语音键时怎么结束：tap = 再按一下快捷键（开关式的工具，缺省）；
#            release = 抬住不放的那些键（mode=hold 时自动用）；none = 什么都不发
NATIVE_DEFAULT_LEAD_MS = 900
NATIVE_DEFAULT_TAIL_MS = 800
VOICE_MODES = ("hold", "tap")
VOICE_STOPS = ("tap", "release", "none")


def normalize_voice_spec(spec):
    """语音目标 spec → 干净形状；认不出主键就返回 None（= 语音键不发任何键）。"""
    if not isinstance(spec, dict):
        return None
    key = str(spec.get("key") or "").strip().upper()
    if not key:
        return None
    out = {"mode": "tap" if spec.get("mode") == "tap" else "hold",
           "key": key,
           "mods": [str(m).strip().upper() for m in (spec.get("mods") or []) if str(m).strip()],
           "via": "native" if spec.get("via") == "native" else "ime"}
    if out["via"] == "native":
        for name, default, lo, hi in (("lead_ms", NATIVE_DEFAULT_LEAD_MS, 0, 5000),
                                      ("tail_ms", NATIVE_DEFAULT_TAIL_MS, 0, 10000)):
            try:
                v = int(spec.get(name, default))
            except (TypeError, ValueError):
                v = default
            out[name] = max(lo, min(hi, v))
        stop = str(spec.get("stop") or "")
        out["stop"] = stop if stop in VOICE_STOPS else "tap"
    return out


def _native(key, *mods):
    return {"mode": "hold", "key": key, "mods": list(mods), "via": "native"}


def _native_tap(key, *mods):
    return {"mode": "tap", "key": key, "mods": list(mods), "via": "native"}


VOICES = {
    # —— 复用工具自带识别（需要虚拟声卡；桥接会临时切系统默认录音设备）——
    "zcode-native": {
        "name": i18n.pair("ZCode 自带语音输入", "ZCode built-in voice input"),
        "spec": _native_tap("D", "CTRL", "SHIFT"),
        "status": "try",
        "note": i18n.pair(
            "按一下 Ctrl+Shift+D 开始、再按一下结束（ZCode 4.1.2 的默认快捷键，可在它的"
            "「设置 → 快捷键」里改）。识别用的是 ZCode 自己的云端，文字直接进输入框。"
            "说话期间桥接会把系统默认麦克风临时切到虚拟声卡。",
            "Tap Ctrl+Shift+D to start and tap again to stop (ZCode 4.1.2's default shortcut; "
            "change it under Settings → Shortcuts). Recognition is ZCode's own cloud service and "
            "text lands in its composer. While you speak the bridge temporarily switches the "
            "system default microphone to the virtual cable."),
    },
    "workbuddy-native": {
        "name": i18n.pair("WorkBuddy 自带语音输入", "WorkBuddy built-in voice input"),
        "spec": _native("ALT"),
        "status": "try",
        "note": i18n.pair(
            "长按 Alt（WorkBuddy 自己的快捷键页就是这么写的；另有锁定的 Ctrl+D 开关）。"
            "按住遥控器语音键 = 按住 Alt，松开 = 松开。长按/开关的实际手感要在真机上确认，"
            "不对就把这条改成「按一下 CTRL+D」。",
            "Hold Alt (that is what WorkBuddy's own shortcuts page lists; it also has a locked "
            "Ctrl+D toggle). Holding the remote's voice key holds Alt; releasing releases it. "
            "The exact hold/toggle behaviour still has to be confirmed on real hardware — if it "
            "is wrong, change this target to “tap Ctrl+D”."),
    },
    "doubao-native": {
        "name": i18n.pair("豆包自带语音输入", "Doubao built-in voice input"),
        "spec": _native("RALT"),
        "status": "no",
        "note": i18n.pair(
            "长按右 Alt。⚠ 已知不行：豆包会拦程序注入的按键（需要虚拟 HID 键盘，本程序不做）"
            " —— 这条路由默认是关的。",
            "Hold Right Alt. ⚠ Known not to work: Doubao blocks injected keystrokes (it would "
            "take a virtual HID keyboard, which this program does not provide) — this route is "
            "disabled by default."),
    },
    "windows": {
        # 系统听写录的也是系统默认录音设备，所以同样走 native：说话期间临时切到虚拟声卡
        "name": i18n.pair("Windows 语音输入（系统自带）", "Windows voice typing (built-in)"),
        "spec": _native_tap("H", "LWIN"),
        "status": "try",
        "note": i18n.pair(
            "按一下 Win+H 开始，松开语音键时再按一下结束（按住说话的手感）。"
            "系统自带的听写、不用装输入法，但中文识别质量一般，而且同样录系统默认麦克风"
            "（所以桥接会临时切到虚拟声卡）。适合终端里的 Claude Code 这类没有语音功能的工具。",
            "Tap Win+H to start, tap again when the voice key is released (push-to-talk feel). "
            "Built into Windows, no IME needed, but Chinese accuracy is mediocre — and it also "
            "records the system default microphone (so the bridge switches it temporarily). "
            "Meant for tools with no voice feature of their own, like Claude Code in a terminal."),
    },
    # —— 输入法（上游原有）——
    "qwen": {
        "name": i18n.pair("千问输入法", "Qianwen IME"),
        "spec": {"mode": "hold", "key": "RALT", "mods": []},
        "status": "ok",
        "note": i18n.pair("按住右 Alt。依据它自己的配置（windows.vk.165）。"
                         "需要在「语音」页开一次「允许注入」，否则它会丢弃程序发的按键。",
                         "Hold Right Alt. Based on its own config (windows.vk.165). "
                         "You must turn on “allow injection” once on the “Voice” page, "
                         "otherwise it discards the keys this program sends."),
    },
    "sogou": {
        "name": i18n.pair("搜狗语音输入", "Sogou voice input"),
        "spec": {"mode": "hold", "key": "RCTRL", "mods": []},
        "status": "ok",
        "note": i18n.pair("按住右 Ctrl。已确认：搜狗语音助手自己的日志里写着 "
                         "`[KeyboardService] Loaded long press hotkey from store: RightCtrl`，"
                         "而且 longPressHotkeyEnabled/freespeakEnabled 都是 true。"
                         "它跟千问的语音键（右 Alt）**不冲突**，可以同时装。"
                         "（搜狗那个设置界面偶尔会被卡在新手引导里打不开，但语音键照旧是这个。）",
                         "Hold Right Ctrl. Confirmed: Sogou's own voice-assistant log says "
                         "`[KeyboardService] Loaded long press hotkey from store: RightCtrl`, "
                         "and longPressHotkeyEnabled/freespeakEnabled are both true. "
                         "It does **not conflict** with Qianwen's voice key (Right Alt), "
                         "so both can be installed at the same time. "
                         "(Sogou's settings window occasionally gets stuck in its "
                         "onboarding wizard, but the voice key is still this one.)"),
    },
    "wechat": {
        "name": i18n.pair("微信输入法", "WeChat IME"),
        "spec": {"mode": "hold", "key": "LWIN", "mods": ["CTRL", "LWIN"]},
        "status": "try",
        "note": i18n.pair("按住 Ctrl+Win（微信输入法 2.1.2 迁移后的默认）。"
                         "它不提供静默改键接口，改完要在它自己的设置里核对一致。",
                         "Hold Ctrl+Win (the default after the WeChat IME 2.1.2 migration). "
                         "It offers no silent rebinding API, so check that its own settings "
                         "agree with this."),
    },
    "doubao": {
        "name": i18n.pair("豆包输入法", "Doubao IME"),
        "spec": {"mode": "hold", "key": "RALT", "mods": []},
        "status": "no",
        "note": i18n.pair("按住右 Alt。⚠ 已知不行：豆包会拦程序注入的按键"
                         "（要挂进它的进程里抹掉注入标记，本程序不做这种事）。",
                         "Hold Right Alt. ⚠ Known not to work: Doubao blocks injected "
                         "keystrokes (getting around it would mean hooking its process "
                         "to wipe the injection flag — this program does not do that)."),
    },
}

# 上游界面里的「输入法预设」下拉框只认这些（custom = 保持现状，spec 为 None）
IMES = {k: VOICES[k] for k in ("qwen", "sogou", "wechat", "windows", "doubao")}
IMES["custom"] = {
    "name": i18n.pair("自定义（不动现有语音设置）", "Custom (leave the voice settings alone)"),
    "spec": None,
    "status": "ok",
    "note": i18n.pair("保持你当前在「语音」页里的设置不变。",
                     "Keeps whatever you currently have on the “Voice” page."),
}


# ============================================================ 路由模板
# 「多工具路由」里一键可用的现成规则（见 routing.py）。process 写的是可执行文件名，
# 不区分大小写，可带 * 通配。name 留空 = 界面上显示应用预设的名字。
ROUTE_TEMPLATES = [
    {"id": "zcode", "process": ["ZCode.exe"], "app": "zcode", "voice": "zcode-native",
     "enabled": True},
    {"id": "workbuddy", "process": ["WorkBuddy.exe"], "app": "workbuddy",
     "voice": "workbuddy-native", "enabled": True},
    # 豆包会拦注入按键，语音这条暂时走不通 —— 规则留着但默认关
    {"id": "doubao", "name": i18n.pair("豆包", "Doubao"), "process": ["Doubao.exe"],
     "app": "generic", "voice": "doubao-native", "enabled": False},
    # 终端里跑的 Claude Code 这类：没有自带语音 → 系统听写（Win+H）
    {"id": "terminal", "name": i18n.pair("终端（Claude Code 等）", "Terminal (Claude Code etc.)"),
     "process": ["WindowsTerminal.exe"], "app": "claude", "voice": "windows", "enabled": True},
]


def default_routes():
    """全新配置（config.json 里还没有 routes 段）时用的默认规则表。"""
    return [dict(t) for t in ROUTE_TEMPLATES]


def template_catalog():
    """给界面的模板列表：名字按应用预设解析好。"""
    out = []
    for t in ROUTE_TEMPLATES:
        t = dict(t)
        if not t.get("name"):
            preset = APPS.get(t.get("app") or "")
            t["name"] = i18n.pick((preset or {}).get("name") or t["id"])
        else:
            t["name"] = i18n.pick(t["name"])
        out.append(t)
    return out


def catalog():
    """给前端用的完整目录（含每个键的中文名与说明）。"""
    return {
        "apps": [{"id": k, "name": i18n.pick(v["name"]), "note": i18n.pick(v["note"]),
                  "keys": v["keys"]} for k, v in APPS.items()],
        "imes": [{"id": k, "name": i18n.pick(v["name"]), "spec": v["spec"],
                  "status": v["status"], "note": i18n.pick(v["note"])}
                 for k, v in IMES.items()],
        "voices": [{"id": k, "name": i18n.pick(v["name"]), "spec": v["spec"],
                    "status": v["status"], "note": i18n.pick(v["note"])}
                   for k, v in VOICES.items()],
        "routes": template_catalog(),
        "default_app": DEFAULT_APP,
        "default_ime": DEFAULT_IME,
    }


def build(app_id, ime_id, current=None):
    """返回 (keys, voice)。voice 为 None 表示「保持现有」。"""
    app = APPS.get(app_id) or APPS[DEFAULT_APP]
    ime = IMES.get(ime_id) or IMES[DEFAULT_IME]
    keys = {k: dict(v) for k, v in app["keys"].items()}   # 深拷贝一份
    voice = None if ime["spec"] is None else dict(ime["spec"])
    return keys, voice
