"""Win32 类型与函数声明，以及进程识别、单实例和窗口边框操作。"""

import ctypes as ct
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from xml.sax.saxutils import escape as xml_escape

UINT = ct.c_uint32
WORD = ct.c_uint16
LONG = ct.c_int32
HANDLE = ct.c_void_p
ULONG_PTR = ct.c_size_t
LRESULT = ct.c_ssize_t
CALLBACK = getattr(ct, "WINFUNCTYPE", ct.CFUNCTYPE)
HOOKPROC = CALLBACK(LRESULT, ct.c_int, ULONG_PTR, ct.c_ssize_t)
ENUMPROC = CALLBACK(ct.c_int32, HANDLE, ct.c_ssize_t)
INPUT_MARKER = 0x4B575631  # 只用于辨认本程序的事件，防止热键递归。
WM_IME_CONTROL = 0x0283
IMC_GETCONVERSIONMODE = 0x0001
IMC_GETOPENSTATUS = 0x0005
IME_CMODE_NATIVE = 0x0001
SMTO_IME_FLAGS = 0x0003  # SMTO_BLOCK | SMTO_ABORTIFHUNG
LANG_CHINESE = 0x04


class Point(ct.Structure):
    _fields_ = [("x", LONG), ("y", LONG)]


class Rect(ct.Structure):
    _fields_ = [("left", LONG), ("top", LONG), ("right", LONG), ("bottom", LONG)]


class GuiThreadInfo(ct.Structure):
    _fields_ = [
        ("cbSize", UINT),
        ("flags", UINT),
        ("hwndActive", HANDLE),
        ("hwndFocus", HANDLE),
        ("hwndCapture", HANDLE),
        ("hwndMenuOwner", HANDLE),
        ("hwndMoveSize", HANDLE),
        ("hwndCaret", HANDLE),
        ("rcCaret", Rect),
    ]


class MouseInput(ct.Structure):
    _fields_ = [
        ("dx", LONG),
        ("dy", LONG),
        ("mouseData", UINT),
        ("dwFlags", UINT),
        ("time", UINT),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KeyboardInput(ct.Structure):
    _fields_ = [
        ("wVk", WORD),
        ("wScan", WORD),
        ("dwFlags", UINT),
        ("time", UINT),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HardwareInput(ct.Structure):
    _fields_ = [("message", UINT), ("param_low", WORD), ("param_high", WORD)]


class InputUnion(ct.Union):
    _fields_ = [
        ("mouse", MouseInput),
        ("keyboard", KeyboardInput),
        ("hardware", HardwareInput),
    ]


class Input(ct.Structure):
    _fields_ = [("type", UINT), ("data", InputUnion)]


class KeyboardHookData(ct.Structure):
    _fields_ = [
        ("vkCode", UINT),
        ("scanCode", UINT),
        ("flags", UINT),
        ("time", UINT),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MouseHookData(ct.Structure):
    _fields_ = [
        ("point", Point),
        ("mouseData", UINT),
        ("flags", UINT),
        ("time", UINT),
        ("dwExtraInfo", ULONG_PTR),
    ]


class Message(ct.Structure):
    _fields_ = [
        ("hwnd", HANDLE),
        ("message", UINT),
        ("wParam", ULONG_PTR),
        ("lParam", ct.c_ssize_t),
        ("time", UINT),
        ("point", Point),
        ("private", UINT),
    ]


def declare(library, name: str, arguments: list, result) -> None:
    """为 ctypes 函数设置参数和返回类型，避免句柄被默认整数类型截断。"""
    function = getattr(library, name)
    function.argtypes = arguments
    function.restype = result


@dataclass(frozen=True, slots=True)
class WindowInfo:
    """可见顶层窗口元数据，用于区分同进程多开窗口并按句柄精准绑定。"""

    hwnd: int
    pid: int
    process_name: str
    title: str


class WinAPI:
    """加载 Windows 系统库并声明调用签名；实例持有单实例互斥量句柄。"""

    def __init__(self):
        if os.name != "nt":
            raise OSError("按键输入仅支持 Windows")
        self.user32 = ct.WinDLL("user32", use_last_error=True)
        self.kernel32 = ct.WinDLL("kernel32", use_last_error=True)
        self.imm32 = ct.WinDLL("imm32", use_last_error=True)
        user = self.user32
        kernel = self.kernel32
        declare(self.imm32, "ImmGetDefaultIMEWnd", [HANDLE], HANDLE)
        declare(user, "SendInput", [UINT, ct.POINTER(Input), ct.c_int], UINT)
        declare(user, "MapVirtualKeyW", [UINT, UINT], UINT)
        declare(user, "GetForegroundWindow", [], HANDLE)
        declare(user, "GetWindowThreadProcessId", [HANDLE, ct.POINTER(UINT)], UINT)
        declare(user, "GetAsyncKeyState", [ct.c_int], ct.c_int16)
        declare(user, "IsWindowVisible", [HANDLE], ct.c_int32)
        declare(user, "IsWindow", [HANDLE], ct.c_int32)
        declare(user, "GetWindowTextW", [HANDLE, ct.c_wchar_p, ct.c_int], ct.c_int)
        declare(user, "GetCursorPos", [ct.POINTER(Point)], ct.c_int32)
        declare(user, "WindowFromPoint", [Point], HANDLE)
        declare(user, "GetAncestor", [HANDLE, UINT], HANDLE)
        declare(user, "EnumWindows", [ENUMPROC, ct.c_ssize_t], ct.c_int32)
        declare(user, "SetWindowsHookExW", [ct.c_int, HOOKPROC, HANDLE, UINT], HANDLE)
        declare(user, "CallNextHookEx", [HANDLE, ct.c_int, ULONG_PTR, ct.c_ssize_t], LRESULT)
        declare(user, "UnhookWindowsHookEx", [HANDLE], ct.c_int32)
        declare(user, "GetMessageW", [ct.POINTER(Message), HANDLE, UINT, UINT], ct.c_int32)
        declare(
            user,
            "PeekMessageW",
            [ct.POINTER(Message), HANDLE, UINT, UINT, UINT],
            ct.c_int32,
        )
        declare(
            user,
            "PostThreadMessageW",
            [UINT, UINT, ULONG_PTR, ct.c_ssize_t],
            ct.c_int32,
        )
        declare(user, "GetKeyboardLayout", [UINT], HANDLE)
        declare(user, "GetGUIThreadInfo", [UINT, ct.POINTER(GuiThreadInfo)], ct.c_int32)
        declare(
            user,
            "SendMessageTimeoutW",
            [HANDLE, UINT, ULONG_PTR, ct.c_ssize_t, UINT, UINT, ct.POINTER(ULONG_PTR)],
            LRESULT,
        )
        declare(kernel, "GetCurrentThreadId", [], UINT)
        declare(kernel, "GetModuleHandleW", [ct.c_wchar_p], HANDLE)
        declare(kernel, "CreateMutexW", [ct.c_void_p, ct.c_int32, ct.c_wchar_p], HANDLE)
        declare(kernel, "OpenProcess", [UINT, ct.c_int32, UINT], HANDLE)
        declare(kernel, "CloseHandle", [HANDLE], ct.c_int32)
        declare(
            kernel,
            "QueryFullProcessImageNameW",
            [HANDLE, UINT, ct.c_wchar_p, ct.POINTER(UINT)],
            ct.c_int32,
        )

        self.instance_handle = None
        self._is_elevated: bool | None = None

    def is_elevated(self) -> bool:
        """检查当前进程是否以管理员权限运行并缓存结果。"""
        if self._is_elevated is None:
            self._is_elevated = bool(ct.WinDLL("shell32").IsUserAnAdmin())
        return self._is_elevated

    def is_foreground_elevated(self) -> bool:
        """若当前自身非管理员，检测前台窗口所属进程是否以高完整性（管理员）运行。"""
        if self.is_elevated():
            return False
        window = self.user32.GetForegroundWindow()
        if not window:
            return False
        process_id = UINT()
        self.user32.GetWindowThreadProcessId(window, ct.byref(process_id))
        pid = process_id.value
        if not pid:
            return False
        ct.set_last_error(0)
        handle = self.kernel32.OpenProcess(0x0400, False, pid)
        if handle:
            self.kernel32.CloseHandle(handle)
            return False
        if ct.get_last_error() == 5:
            limited = self.kernel32.OpenProcess(0x1000, False, pid)
            if limited:
                self.kernel32.CloseHandle(limited)
                return True
        return False

    def acquire_instance(self) -> None:
        """申请当前会话的命名互斥量；已有实例（含管理员实例）时关闭新句柄并报错。"""
        ct.set_last_error(0)
        handle = self.kernel32.CreateMutexW(None, False, "Local\\KeyWeave")
        error = ct.get_last_error()
        if not handle:
            if error == 5:
                raise RuntimeError("键序已在运行，请先关闭现有窗口")
            raise ct.WinError(error)
        if error == 183:
            self.kernel32.CloseHandle(handle)
            raise RuntimeError("键序已在运行，请先关闭现有窗口")
        self.instance_handle = handle

    def release_instance(self) -> None:
        if self.instance_handle:
            self.kernel32.CloseHandle(self.instance_handle)
            self.instance_handle = None
        self._is_elevated: bool | None = None

    def process_name(self, window) -> str:
        """查询窗口所属进程的文件名；进程不可访问时返回空字符串。"""
        process_id = UINT()
        self.user32.GetWindowThreadProcessId(window, ct.byref(process_id))
        handle = self.kernel32.OpenProcess(0x1000, False, process_id.value)
        if not handle:
            return ""
        try:
            buffer = ct.create_unicode_buffer(32768)
            size = UINT(len(buffer))
            if self.kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ct.byref(size)):
                return PureWindowsPath(buffer.value).name
            return ""
        finally:
            self.kernel32.CloseHandle(handle)

    def window_info(self, window) -> WindowInfo | None:
        """查询窗口的句柄、PID、进程文件名与标题；无效或不可访问时返回 None。"""
        if not window:
            return None
        process_id = UINT()
        self.user32.GetWindowThreadProcessId(window, ct.byref(process_id))
        pid = int(process_id.value)
        if not pid:
            return None
        name = self.process_name(window)
        if not name:
            return None
        title = ct.create_unicode_buffer(512)
        self.user32.GetWindowTextW(window, title, len(title))
        return WindowInfo(int(window), pid, name, title.value.strip())

    def foreground_name(self) -> str:
        return self.process_name(self.user32.GetForegroundWindow())

    def foreground_window(self) -> WindowInfo | None:
        return self.window_info(self.user32.GetForegroundWindow())

    def window_at_cursor(self) -> WindowInfo | None:
        """返回鼠标当前所在顶层窗口的元数据。"""
        point = Point()
        if not self.user32.GetCursorPos(ct.byref(point)):
            return None
        raw = self.user32.WindowFromPoint(point)
        if not raw:
            return None
        root = self.user32.GetAncestor(raw, 2) or raw  # GA_ROOT = 2
        return self.window_info(root)

    def is_window_alive(self, hwnd: int) -> bool:
        return bool(hwnd and self.user32.IsWindow(hwnd))

    def is_chinese_ime_active(self, hwnd: int | None = None) -> bool | None:
        """检测指定（或当前前台）窗口是否处于中文输入法中文输入态；超时返回 None。"""
        target_root = hwnd if hwnd is not None else self.user32.GetForegroundWindow()
        if not target_root:
            return False
        tid = self.user32.GetWindowThreadProcessId(target_root, None)
        if not tid:
            return False
        hkl = self.user32.GetKeyboardLayout(tid)
        if not hkl or (int(hkl) & 0x03FF) != LANG_CHINESE:
            return False
        gui = GuiThreadInfo()
        gui.cbSize = ct.sizeof(GuiThreadInfo)
        focus_hwnd = (
            gui.hwndFocus
            if (self.user32.GetGUIThreadInfo(tid, ct.byref(gui)) and gui.hwndFocus)
            else target_root
        )
        ime_hwnd = self.imm32.ImmGetDefaultIMEWnd(focus_hwnd)
        if not ime_hwnd and focus_hwnd != target_root:
            ime_hwnd = self.imm32.ImmGetDefaultIMEWnd(target_root)
        if not ime_hwnd:
            return False
        open_status = ULONG_PTR()
        if not self.user32.SendMessageTimeoutW(
            ime_hwnd,
            WM_IME_CONTROL,
            IMC_GETOPENSTATUS,
            0,
            SMTO_IME_FLAGS,
            15,
            ct.byref(open_status),
        ):
            return None
        if not open_status.value:
            return False
        conv_mode = ULONG_PTR()
        if not self.user32.SendMessageTimeoutW(
            ime_hwnd,
            WM_IME_CONTROL,
            IMC_GETCONVERSIONMODE,
            0,
            SMTO_IME_FLAGS,
            15,
            ct.byref(conv_mode),
        ):
            return True
        return bool(conv_mode.value & IME_CMODE_NATIVE)

    def list_windows(self) -> list[WindowInfo]:
        """枚举有标题的可见顶层窗口（排除键序自身与系统桌面壳），支持区分多开。"""
        windows: list[WindowInfo] = []
        self_pid = os.getpid()

        @ENUMPROC
        def visit(window, _):
            if self.user32.IsWindowVisible(window):
                info = self.window_info(window)
                if info and info.title and info.pid != self_pid:
                    if info.title not in ("Program Manager", "Windows Input Experience") and (
                        info.process_name.casefold() != "textinputhost.exe"
                    ):
                        windows.append(info)
            return 1

        ct.set_last_error(0)
        if not self.user32.EnumWindows(visit, 0):
            error = ct.get_last_error()
            if error:
                raise ct.WinError(error)
        windows.sort(key=lambda w: (w.process_name.casefold(), w.title.casefold(), w.pid, w.hwnd))
        return windows

    def window_names(self) -> list[str]:
        """收集有标题的可见窗口所属进程，返回去重并排序后的文件名。"""
        return sorted({w.process_name for w in self.list_windows()}, key=str.casefold)


def scope_matches(target: str, foreground: str) -> bool:
    """忽略路径和大小写比较进程文件名；目标为空时允许所有前台程序。"""
    if not target:
        return True
    target = PureWindowsPath(target).name.casefold()
    foreground = PureWindowsPath(foreground).name.casefold()
    return target == foreground


def window_scope_matches(
    scope_name: str,
    scope_title: str,
    scope_hwnd: int,
    foreground: WindowInfo | None,
) -> bool:
    """优先按精准窗口句柄匹配；无句柄时按进程名（及可选标题）匹配；均为空则全局生效。"""
    if not scope_name and not scope_hwnd:
        return True
    if foreground is None:
        return False
    if scope_hwnd:
        return foreground.hwnd == scope_hwnd
    if not scope_matches(scope_name, foreground.process_name):
        return False
    if scope_title:
        return foreground.title.casefold() == scope_title.casefold()
    return True


def configure_window_frame(window_id: int) -> None:
    """保留系统最小化/任务栏行为，移除重复标题栏，并请求 Windows 11 圆角与细边框。"""
    user = ct.WinDLL("user32", use_last_error=True)
    declare(user, "GetParent", [HANDLE], HANDLE)
    declare(user, "GetWindowLongW", [HANDLE, ct.c_int], LONG)
    declare(user, "SetWindowLongW", [HANDLE, ct.c_int, LONG], LONG)
    declare(user, "SetWindowPos", [HANDLE, HANDLE, ct.c_int, ct.c_int, ct.c_int, ct.c_int, UINT], ct.c_int)
    handle = user.GetParent(window_id) or window_id
    style = user.GetWindowLongW(handle, -16)
    # 移除 WS_CAPTION、WS_THICKFRAME、WS_MAXIMIZEBOX；保留/启用 WS_SYSMENU、WS_MINIMIZEBOX。
    style &= ~(0x00C00000 | 0x00040000 | 0x00010000)
    style |= 0x00020000 | 0x00080000
    ct.set_last_error(0)
    previous = user.SetWindowLongW(handle, -16, style)
    if not previous and ct.get_last_error():
        raise ct.WinError(ct.get_last_error())
    if not user.SetWindowPos(handle, None, 0, 0, 0, 0, 0x0037):
        raise ct.WinError(ct.get_last_error())
    try:
        dwm = ct.WinDLL("dwmapi", use_last_error=True)
        declare(dwm, "DwmSetWindowAttribute", [HANDLE, UINT, ct.c_void_p, UINT], LONG)
        preference = ct.c_int(2)  # DWMWCP_ROUND；旧系统忽略不支持的属性。
        dwm.DwmSetWindowAttribute(handle, 33, ct.byref(preference), ct.sizeof(preference))
        border = ct.c_uint32(0x00F0E8E2)  # COLORREF for #e2e8f0 (BGR)
        dwm.DwmSetWindowAttribute(handle, 34, ct.byref(border), ct.sizeof(border))
    except OSError:
        pass


def is_process_elevated() -> bool:
    """检查当前进程是否以管理员权限运行。"""
    if os.name != "nt":
        return False
    return bool(ct.WinDLL("shell32").IsUserAnAdmin())


def relaunch_as_admin(extra_args: tuple[str, ...] = ()) -> bool:
    """触发 UAC 提权以管理员身份重新启动当前程序，可附带一次性启动参数。"""
    if os.name != "nt":
        return False
    base = sys.argv[1:] if getattr(sys, "frozen", False) else list(sys.argv)
    cleaned = [arg for arg in base if arg not in ("--install-driver", "--relaunch")]
    args = [*cleaned, *extra_args]
    params = subprocess.list2cmdline(args)
    result = ct.WinDLL("shell32").ShellExecuteW(
        None, "runas", sys.executable, params, os.getcwd(), 1
    )
    return int(result) > 32


_STARTUP_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
_STARTUP_REG_NAME = "KeyWeave"
_STARTUP_TASK_NAME = "KeyWeave"


def _startup_command() -> str:
    """生成当前用户登录时无黑框启动键序的命令行。"""
    exe = Path(sys.executable).resolve()
    if getattr(sys, "frozen", False):
        return f'"{exe}"'
    pythonw = exe.with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else exe
    run_py = Path(__file__).resolve().parents[2] / "run.py"
    if run_py.exists():
        return f'"{runner}" "{run_py}"'
    return f'"{runner}" -m keyweave'


def _schtasks_exe() -> str:
    return str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/schtasks.exe")


def _startup_exec() -> tuple[str, str, str]:
    """返回开机启动计划任务所需的可执行文件、参数和工作目录。"""
    exe = Path(sys.executable).resolve()
    if getattr(sys, "frozen", False):
        return str(exe), "", str(exe.parent)
    pythonw = exe.with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else exe
    run_py = Path(__file__).resolve().parents[2] / "run.py"
    if run_py.exists():
        return str(runner), f'"{run_py}"', str(run_py.parent)
    return str(runner), "-m keyweave", str(exe.parent)


def _task_xml() -> str:
    """生成支持最高权限静默登录启动的 Windows 任务计划 XML。"""
    user = os.environ.get("USERNAME", "")
    domain = os.environ.get("USERDOMAIN", "")
    principal_user = f"{domain}\\{user}" if domain and user else user
    user_elem = f"      <UserId>{xml_escape(principal_user)}</UserId>\n" if principal_user else ""
    command, arguments, working_dir = _startup_exec()
    args_elem = (
        f"      <Arguments>{xml_escape(arguments)}</Arguments>\n" if arguments else ""
    )
    return (
        '<?xml version="1.0" encoding="UTF-16"?>\n'
        '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">\n'
        "  <Triggers>\n"
        "    <LogonTrigger>\n"
        "      <Enabled>true</Enabled>\n"
        f"{user_elem}"
        "    </LogonTrigger>\n"
        "  </Triggers>\n"
        "  <Principals>\n"
        '    <Principal id="Author">\n'
        f"{user_elem}"
        "      <LogonType>InteractiveToken</LogonType>\n"
        "      <RunLevel>HighestAvailable</RunLevel>\n"
        "    </Principal>\n"
        "  </Principals>\n"
        "  <Settings>\n"
        "    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>\n"
        "    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>\n"
        "    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>\n"
        "    <AllowHardTerminate>false</AllowHardTerminate>\n"
        "    <StartWhenAvailable>true</StartWhenAvailable>\n"
        "    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>\n"
        "    <Enabled>true</Enabled>\n"
        "  </Settings>\n"
        '  <Actions Context="Author">\n'
        "    <Exec>\n"
        f"      <Command>{xml_escape(command)}</Command>\n"
        f"{args_elem}"
        f"      <WorkingDirectory>{xml_escape(working_dir)}</WorkingDirectory>\n"
        "    </Exec>\n"
        "  </Actions>\n"
        "</Task>\n"
    )


def _run_schtasks(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [_schtasks_exe(), *args],
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _has_startup_task() -> bool:
    try:
        return _run_schtasks(["/Query", "/TN", _STARTUP_TASK_NAME]).returncode == 0
    except OSError:
        return False


def _has_registry_startup() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _STARTUP_REG_PATH, 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, _STARTUP_REG_NAME)
            return bool(str(value).strip())
    except OSError:
        return False


def _delete_registry_startup() -> None:
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _STARTUP_REG_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, _STARTUP_REG_NAME)
    except OSError:
        pass


def is_auto_start_enabled() -> bool:
    """读取开机自动启动状态（优先检测高权限计划任务，源码模式兼容旧注册表项）。"""
    if os.name != "nt":
        return False
    return _has_startup_task() or (
        not getattr(sys, "frozen", False) and _has_registry_startup()
    )


def set_auto_start(enabled: bool) -> None:
    """配置开机自动启动：管理员权限下使用免 UAC 最高权限计划任务，并清理旧注册表项。"""
    if os.name != "nt":
        raise OSError("开机启动仅支持 Windows")
    import winreg

    if enabled:
        if is_process_elevated():
            tmp_path = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="wb", suffix=".xml", delete=False
                ) as tmp:
                    tmp.write(_task_xml().encode("utf-16"))
                    tmp_path = tmp.name
                result = _run_schtasks(
                    ["/Create", "/TN", _STARTUP_TASK_NAME, "/XML", tmp_path, "/F"]
                )
            finally:
                if tmp_path:
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass
            if result.returncode != 0:
                raise OSError("创建开机启动计划任务失败，请以管理员身份重试。")
            _delete_registry_startup()
            return
        if getattr(sys, "frozen", False):
            raise PermissionError("设置开机自动启动需要管理员权限，请以管理员身份运行键序后重试。")
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _STARTUP_REG_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.SetValueEx(key, _STARTUP_REG_NAME, 0, winreg.REG_SZ, _startup_command())
        return

    _delete_registry_startup()
    if _has_startup_task():
        result = _run_schtasks(["/Delete", "/TN", _STARTUP_TASK_NAME, "/F"])
        if result.returncode != 0:
            raise OSError("移除开机启动计划任务失败，请以管理员身份重试。")
