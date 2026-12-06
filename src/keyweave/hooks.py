"""Windows 键鼠钩子线程：过滤注入事件，将物理按下和松开事件写入队列。"""

import ctypes as ct
import logging
import queue
import threading
import time
from collections import deque
from dataclasses import dataclass

from .models import WHEEL_DOWN_VK, WHEEL_UP_VK, KeyBinding, Modifier
from .windows import (
    HOOKPROC,
    INPUT_MARKER,
    KeyboardHookData,
    Message,
    MouseHookData,
    WinAPI,
)

LOGGER = logging.getLogger(__name__)
NORMALIZED_KEYS = {160: 16, 161: 16, 162: 17, 163: 17, 164: 18, 165: 18, 92: 91}
MODIFIER_FLAGS = {
    16: Modifier.SHIFT,
    17: Modifier.CTRL,
    18: Modifier.ALT,
    91: Modifier.WIN,
}


@dataclass(frozen=True, slots=True)
class KeyEvent:
    """标准化后的物理输入；pressed 为 False 表示松开。"""

    binding: KeyBinding
    pressed: bool = True


class InjectionTracker:
    """记录本程序通过驱动发出的注入按键，过滤在底层钩子中回弹的伪物理事件。"""

    def __init__(self, ttl: float = 0.08):
        self.ttl = ttl
        self._lock = threading.Lock()
        self._pending: dict[tuple[int, bool], deque[float]] = {}
        self._marker_verified = False

    def _prune(self, bucket: deque[float], now: float) -> None:
        while bucket and bucket[0] < now:
            bucket.popleft()

    def mark_marker_verified(self) -> None:
        """确认底层钩子可收到 INPUT_MARKER 后停用时间窗口兜底，避免高频率下误吞真实松键。"""
        with self._lock:
            self._marker_verified = True
            self._pending.clear()

    def record(self, vk: int, pressed: bool) -> None:
        now = time.monotonic()
        with self._lock:
            if self._marker_verified:
                return
            bucket = self._pending.setdefault((vk, pressed), deque())
            self._prune(bucket, now)
            bucket.append(now + self.ttl)

    def unrecord(self, vk: int, pressed: bool) -> None:
        with self._lock:
            bucket = self._pending.get((vk, pressed))
            if bucket:
                bucket.pop()

    def consume(self, vk: int, pressed: bool) -> bool:
        now = time.monotonic()
        with self._lock:
            if self._marker_verified:
                return False
            bucket = self._pending.get((vk, pressed))
            if not bucket:
                return False
            self._prune(bucket, now)
            if not bucket:
                return False
            bucket.popleft()
            return True


class InputListener(threading.Thread):
    """独立运行 Windows 消息循环；钩子回调只入队，业务处理留给 Runtime。"""

    def __init__(self, api: WinAPI, events: queue.Queue, injected: InjectionTracker | None = None):
        super().__init__(name="input-hooks", daemon=False)
        self.api = api
        self.events = events
        self.injected = injected
        self.ready = threading.Event()
        self.startup_error: Exception | None = None
        self.thread_id = 0
        self.pressed: set[int] = set()
        self.keyboard_callback = HOOKPROC(self._keyboard)
        self.mouse_callback = HOOKPROC(self._mouse)

    def run(self) -> None:
        """安装键鼠钩子并处理消息；启动失败通过 startup_error 和事件队列报告。"""
        user = self.api.user32
        self.thread_id = self.api.kernel32.GetCurrentThreadId()
        message = Message()
        user.PeekMessageW(ct.byref(message), None, 0, 0, 0)
        module = self.api.kernel32.GetModuleHandleW(None)
        keyboard = user.SetWindowsHookExW(13, self.keyboard_callback, module, 0)
        mouse = user.SetWindowsHookExW(14, self.mouse_callback, module, 0)
        try:
            if not keyboard or not mouse:
                raise ct.WinError(ct.get_last_error())
            self.pressed.update(vk for vk in NORMALIZED_KEYS if user.GetAsyncKeyState(vk) & 0x8000)
            self.ready.set()
            while True:
                result = user.GetMessageW(ct.byref(message), None, 0, 0)
                if result == 0:
                    break
                if result == -1:
                    raise ct.WinError(ct.get_last_error())
        except Exception as error:
            self.startup_error = error
            self.events.put(error)
        finally:
            self.ready.set()
            for handle in (keyboard, mouse):
                if handle:
                    user.UnhookWindowsHookEx(handle)

    def stop(self) -> None:
        """向监听线程发送退出消息并等待卸载钩子；超时或发送失败时抛出异常。"""
        self.ready.wait(2)
        if self.is_alive() and self.thread_id:
            if not self.api.user32.PostThreadMessageW(self.thread_id, 0x12, 0, 0):
                raise ct.WinError(ct.get_last_error())
        self.join(timeout=3)
        if self.is_alive():
            raise RuntimeError("键鼠钩子线程未结束")

    def _modifiers(self, exclude: int = 0) -> Modifier:
        result = Modifier.NONE
        for raw in self.pressed:
            vk = NORMALIZED_KEYS.get(raw, raw)
            if vk != exclude:
                result |= MODIFIER_FLAGS.get(vk, Modifier.NONE)
        return result

    def _keyboard(self, code: int, message: int, address: int) -> int:
        try:
            if code == 0:
                event = ct.cast(address, ct.POINTER(KeyboardHookData)).contents
                if event.dwExtraInfo == INPUT_MARKER or (event.flags & 0x10):
                    if event.dwExtraInfo == INPUT_MARKER and not (event.flags & 0x10) and self.injected:
                        self.injected.mark_marker_verified()
                    return self.api.user32.CallNextHookEx(None, code, message, address)
                is_down = message in (0x100, 0x104)
                is_up = message in (0x101, 0x105)
                if is_down or is_up:
                    vk = NORMALIZED_KEYS.get(event.vkCode, event.vkCode)
                    if self.injected and self.injected.consume(vk, is_down):
                        return self.api.user32.CallNextHookEx(None, code, message, address)
                self._keyboard_event(event.vkCode, message)
        except Exception:
            LOGGER.exception("处理键盘钩子失败")
        return self.api.user32.CallNextHookEx(None, code, message, address)

    def _keyboard_event(self, raw_vk: int, message: int) -> None:
        """合并左右修饰键的键码，忽略系统重复按下，并为松键保留独立事件。"""
        if message in (0x101, 0x105):
            self.pressed.discard(raw_vk)
            vk = NORMALIZED_KEYS.get(raw_vk, raw_vk)
            self.events.put(KeyEvent(KeyBinding(vk, self._modifiers(exclude=vk)), False))
            return
        if message not in (0x100, 0x104) or raw_vk in self.pressed:
            return
        self.pressed.add(raw_vk)
        vk = NORMALIZED_KEYS.get(raw_vk, raw_vk)
        self.events.put(KeyEvent(KeyBinding(vk, self._modifiers(exclude=vk))))

    def _mouse(self, code: int, message: int, address: int) -> int:
        try:
            if code == 0 and message in (0x207, 0x208, 0x20A, 0x20B, 0x20C):
                event = ct.cast(address, ct.POINTER(MouseHookData)).contents
                if event.dwExtraInfo == INPUT_MARKER or (event.flags & 1):
                    if event.dwExtraInfo == INPUT_MARKER and not (event.flags & 1) and self.injected:
                        self.injected.mark_marker_verified()
                    return self.api.user32.CallNextHookEx(None, code, message, address)
                if message == 0x20A:
                    delta = ct.c_int16(event.mouseData >> 16).value
                    if delta:
                        vk = WHEEL_UP_VK if delta > 0 else WHEEL_DOWN_VK
                        if self.injected and self.injected.consume(vk, True):
                            return self.api.user32.CallNextHookEx(None, code, message, address)
                        self.events.put(KeyEvent(KeyBinding(vk, self._modifiers()), True))
                    return self.api.user32.CallNextHookEx(None, code, message, address)
                vk = 4 if message in (0x207, 0x208) else 4 + (event.mouseData >> 16)
                if vk in (4, 5, 6):
                    pressed = message in (0x207, 0x20B)
                    if self.injected and self.injected.consume(vk, pressed):
                        return self.api.user32.CallNextHookEx(None, code, message, address)
                    self.events.put(KeyEvent(KeyBinding(vk, self._modifiers()), pressed))
        except Exception:
            LOGGER.exception("处理鼠标钩子失败")
        return self.api.user32.CallNextHookEx(None, code, message, address)
