"""输入运行线程：串行执行界面命令、消费物理输入并发布状态快照。"""

import logging
import os
import queue
import threading
import time
from dataclasses import replace
from pathlib import Path

from .backends import (
    InterceptionBackend,
    UnavailableBackend,
    create_backend,
    detect_interception_keyboards,
)
from .config import ConfigStore
from .controller import Controller
from .engine import BackendError, Scheduler
from .hooks import MODIFIER_FLAGS, InjectionTracker, InputListener, KeyEvent
from .models import AppConfig, KeyBinding
from .windows import WinAPI, WindowInfo, window_scope_matches

LOGGER = logging.getLogger(__name__)
COMMANDS = frozenset(
    {
        "set_options",
        "set_slot",
        "toggle_slot",
        "add_group",
        "rename_group",
        "remove_group",
        "add_slot",
        "remove_slot",
        "set_hotkey",
        "set_hotkey_enabled",
        "toggle_running",
        "select",
        "switch_set",
        "next_slot",
        "reset_cycle",
        "set_cycle",
        "toggle_auxiliary",
        "stop",
        "start_recording",
        "stop_recording",
        "apply_config",
        "reset",
    }
)


class Runtime(threading.Thread):
    """拥有 Win32 资源、控制器和后端；跨线程通信使用命令、通知及快照队列。"""

    def __init__(self, config: AppConfig, store: ConfigStore, dll_path: Path):
        super().__init__(name="key-runtime", daemon=False)
        self.initial_config = config
        self.store = store
        self.dll_path = dll_path
        self.commands: queue.Queue = queue.Queue()
        self.input_events: queue.Queue = queue.Queue()
        self.notifications: queue.Queue = queue.Queue()
        self.snapshots: queue.Queue = queue.Queue(maxsize=1)
        self.stopping = threading.Event()
        self.ready = threading.Event()
        self.controller: Controller | None = None
        self.backend = None
        self.api: WinAPI | None = None
        self.listener: InputListener | None = None
        self.capture_until: float | None = None
        self.capture_modifier: KeyBinding | None = None
        self.backend_note = ""
        self.backend_error = ""
        self.available_keyboards: tuple[int, ...] = ()
        self.shutdown_errors: list[str] = []
        self.injected = InjectionTracker()
        self.needs_admin = False
        self._warned_admin = False
        self.scope_hwnd: int = 0
        self.scope_target_alive: bool = True
        self.picking_window: bool = False
        self._pick_until: float | None = None
        self._pick_wait_release: bool = False
        self._last_alive_check: float = 0.0
        self._last_ime_check: float = 0.0
        self._ime_active: bool = False

    def command(self, name: str, *args, **kwargs) -> None:
        """校验命令名并入队，不等待执行结果；后续执行错误通过 notifications 返回。"""
        if self.ready.is_set() and not self.is_alive():
            raise RuntimeError("输入服务已经退出，请重新启动程序")
        if name not in COMMANDS and name not in (
            "capture",
            "cancel_capture",
            "list_windows",
            "list_devices",
            "set_scope",
            "pick_window",
            "cancel_pick_window",
        ):
            raise ValueError(f"未知命令：{name}")
        self.commands.put((name, args, kwargs))

    def list_windows_now(self) -> tuple[WindowInfo, ...]:
        """供界面在打开窗口或展开下拉框前同步枚举实时窗口，避免先展示旧缓存。"""
        api = self.api or WinAPI()
        return tuple(api.list_windows())

    def run(self) -> None:
        """建立单实例、后端和监听线程；退出或启动失败时统一清理资源。"""
        try:
            self.api = WinAPI()
            try:
                self._open_backend(self.initial_config)
            except (OSError, AttributeError) as error:
                self.backend = UnavailableBackend(str(error))
                self.backend_error = str(error) or "输入后端异常"
                LOGGER.warning("后端初始化失败：%s", error)
            self.controller = Controller(
                self.initial_config, Scheduler(self.backend), self.store.save
            )
            self.listener = InputListener(self.api, self.input_events, self.injected)
            self.listener.start()
            if not self.listener.ready.wait(3):
                raise RuntimeError("键鼠监听启动超时")
            if self.listener.startup_error:
                raise self.listener.startup_error
            self.ready.set()
            self._loop()
        except Exception as error:
            LOGGER.exception("运行时退出")
            self.notifications.put(("error", str(error)))
        finally:
            self._cleanup()
            self.capture_until = self.capture_modifier = None
            self.notifications.put(("capture_cancelled", ""))
            self.ready.set()

    def _loop(self) -> None:
        """交替处理输入、调度和界面命令，等待时长由调度截止时间决定。"""
        while not self.stopping.is_set():
            try:
                self._update_pick_window()
                self._update_scope()
            except BackendError as error:
                self._handle_failure(error)
            self._drain_inputs()
            self._safe_tick()
            self._publish()
            delay = min(0.02, self.controller.scheduler.next_deadline(time.monotonic()))
            try:
                command = self.commands.get(timeout=max(0.001, delay))
            except queue.Empty:
                continue
            self._execute(*command)

    def _execute(self, name: str, args: tuple, kwargs: dict) -> None:
        """仅在运行线程执行命令；结构已变化时拒绝旧界面提交的操作。"""
        try:
            expected = kwargs.pop("_expected_config", None)
            current = self.controller.config
            if expected is not None and (
                current.active_set != expected.active_set
                or current.sets != expected.sets
                or current.group_labels != expected.group_labels
            ):
                raise ValueError("分组或按键已变化，请重新操作，未修改任何内容。")
            if self.backend_error and name in {"toggle_running", "toggle_auxiliary"}:
                raise ValueError("输入后端异常，请重新应用发送方式后再启动。")
            if name == "reset":
                self.scope_hwnd = 0
                self.picking_window = False
                self._pick_until = None
                self._reset()
                return
            if self.capture_until is not None and name in {
                "switch_set",
                "add_group",
                "remove_group",
                "rename_group",
                "add_slot",
                "remove_slot",
                "apply_config",
            }:
                raise ValueError("请先完成按键录入，或按 Esc 取消后再修改分组")
            if name == "capture":
                self.controller.stop()
                self.picking_window = False
                self._pick_until = None
                self.capture_until = time.monotonic() + 12
                self.capture_modifier = None
                return
            if name == "cancel_capture":
                self.capture_until = None
                self.capture_modifier = None
                return
            if name == "list_windows":
                self.notifications.put(("windows", tuple(self.api.list_windows())))
                return
            if name == "set_scope":
                scope_name = args[0] if len(args) > 0 else ""
                scope_title = args[1] if len(args) > 1 else ""
                scope_hwnd = int(args[2]) if len(args) > 2 else 0
                self.scope_hwnd = scope_hwnd
                self._last_alive_check = 0.0
                self.controller.set_options(scope_name=scope_name, scope_title=scope_title)
                return
            if name == "pick_window":
                self.controller.stop()
                self.capture_until = None
                self.capture_modifier = None
                self.picking_window = True
                self._pick_until = time.monotonic() + 15.0
                self._pick_wait_release = bool(self.api.user32.GetAsyncKeyState(0x01) & 0x8000)
                return
            if name == "cancel_pick_window":
                self.picking_window = False
                self._pick_until = None
                self.notifications.put(("pick_cancelled", ""))
                return
            if name == "list_devices":
                self._refresh_available_keyboards()
                return
            if name == "apply_config":
                self.controller.stop()
                self.scope_hwnd = 0
                self.picking_window = False
                self._pick_until = None
            candidate = self._backend_candidate(name, args, kwargs)
            if candidate is not None:
                self._change_backend(candidate)
                return
            getattr(self.controller, name)(*args, **kwargs)
            if name == "start_recording":
                self.capture_until = None
        except ValueError as error:
            self.notifications.put(("error", str(error)))
            if name == "capture":
                self.notifications.put(("capture_cancelled", ""))
        except Exception as error:
            self._handle_failure(error)
            if name == "capture":
                self.notifications.put(("capture_cancelled", ""))

    def _reset(self) -> None:
        """停止发送并取消录入，恢复默认配置；后端参数改变时重新创建后端。"""
        self.controller.stop()
        self.capture_until = None
        self.capture_modifier = None
        self.notifications.put(("capture_cancelled", ""))
        config = AppConfig()
        current = self.controller.config
        if (current.backend, current.keyboard_device) != (config.backend, config.keyboard_device):
            self._change_backend(config)
        else:
            self.controller.apply_config(config)
        self.controller.recorded_steps.clear()
        self.controller.cycle_position = -1
        self.notifications.put(("reset_complete", "已恢复默认设置"))

    def _backend_candidate(self, name: str, args: tuple, kwargs: dict) -> AppConfig | None:
        """返回需要重建后端的配置；明确应用同一发送方式也会触发重建。"""
        current = self.controller.config
        candidate = args[0] if name == "apply_config" else current
        if name == "set_options":
            candidate = replace(current, **kwargs)
        before = (current.backend, current.keyboard_device)
        after = (candidate.backend, candidate.keyboard_device)
        explicit_apply = name == "set_options" and bool(
            {"backend", "keyboard_device"} & kwargs.keys()
        )
        return candidate if before != after or explicit_apply else None

    def _change_backend(self, config: AppConfig) -> None:
        """停止旧发送，创建候选后端并保存配置；提交失败时关闭候选后端。"""
        config.validate()
        self.controller.stop()
        old_backend = self.backend
        replacement, note = self._build_backend(config)
        try:
            self.controller.apply_config(config)
        except Exception:
            replacement.close()
            raise
        self.backend, self.backend_note = replacement, note
        self.controller.scheduler = Scheduler(replacement)
        old_backend.close()
        self.backend_error = ""
        self._refresh_available_keyboards()

    def _open_backend(self, config: AppConfig) -> None:
        self.backend, self.backend_note = self._build_backend(config)
        self._refresh_available_keyboards()

    def _refresh_available_keyboards(self) -> None:
        if isinstance(self.backend, InterceptionBackend):
            self.available_keyboards = self.backend.available_keyboards
        else:
            self.available_keyboards = detect_interception_keyboards(self.dll_path)

    def _build_backend(self, config: AppConfig):
        return create_backend(
            self.api, config.backend, self.dll_path, config.keyboard_device, injected=self.injected
        )

    def _update_pick_window(self) -> None:
        if not self.picking_window:
            return
        now = time.monotonic()
        if self._pick_until is not None and now >= self._pick_until:
            self.picking_window = False
            self._pick_until = None
            self.notifications.put(("pick_cancelled", "点选窗口已超时"))
            return
        if self.api.user32.GetAsyncKeyState(0x1B) & 0x8000:
            self.picking_window = False
            self._pick_until = None
            self.notifications.put(("pick_cancelled", "已取消点选窗口"))
            return
        left_down = bool(self.api.user32.GetAsyncKeyState(0x01) & 0x8000)
        if self._pick_wait_release:
            if not left_down:
                self._pick_wait_release = False
            return
        if not left_down:
            return
        info = self.api.window_at_cursor() or self.api.foreground_window()
        if info is None or info.pid == os.getpid():
            self._pick_wait_release = True
            return
        self.picking_window = False
        self._pick_until = None
        self.scope_hwnd = info.hwnd
        self.scope_target_alive = True
        self._last_alive_check = now
        self.controller.set_options(scope_name=info.process_name, scope_title=info.title)
        self.notifications.put(("windows", tuple(self.api.list_windows())))
        self.notifications.put(("window_picked", info))

    def _update_scope(self) -> None:
        cfg = self.controller.config
        fg = self.api.foreground_window()
        if self.scope_hwnd:
            alive = self.api.is_window_alive(self.scope_hwnd)
            self.scope_target_alive = alive
            allowed = alive and window_scope_matches(cfg.scope_name, cfg.scope_title, self.scope_hwnd, fg)
        elif cfg.scope_name:
            allowed = window_scope_matches(cfg.scope_name, cfg.scope_title, 0, fg)
            if allowed:
                self.scope_target_alive = True
            else:
                now = time.monotonic()
                if now - self._last_alive_check >= 0.8:
                    self._last_alive_check = now
                    self.scope_target_alive = any(
                        window_scope_matches(cfg.scope_name, cfg.scope_title, 0, w)
                        for w in self.api.list_windows()
                    )
        else:
            allowed = True
            self.scope_target_alive = True
        self.controller.set_scope_allowed(allowed)
        self._sync_ime(fg)
        blocked = allowed and self.api.is_foreground_elevated()
        self.needs_admin = blocked
        if blocked and not self._warned_admin:
            self._warned_admin = True
            self.notifications.put(
                (
                    "admin_required",
                    "目标窗口以管理员运行，请点击右侧「管理员重启」以启用游戏内监听",
                )
            )

    def _sync_ime(self, fg: WindowInfo | None = None, *, force: bool = False) -> None:
        """同步前台窗口的 Windows 中文输入法状态，仅在允许发送且开启选项时检测。"""
        if not self.controller.config.pause_on_chinese_ime or not self.controller.scope_allowed:
            self._ime_active = False
            self.controller.set_ime_paused(False)
            return
        now = time.monotonic()
        if not force and now - self._last_ime_check < 0.05:
            return
        self._last_ime_check = now
        hwnd = fg.hwnd if fg is not None else None
        result = self.api.is_chinese_ime_active(hwnd)
        if result is not None:
            self._ime_active = result
        self.controller.set_ime_paused(self._ime_active)

    def _drain_inputs(self) -> None:
        """每轮最多消费一百个输入；录入优先，后端故障时仍允许录入和录制。"""
        now = time.monotonic()
        if self.capture_until is not None and now >= self.capture_until:
            self.capture_until = None
            self.capture_modifier = None
            self.notifications.put(("capture_timeout", "设置按键超时"))
        for _ in range(100):
            try:
                event = self.input_events.get_nowait()
            except queue.Empty:
                return
            if isinstance(event, Exception):
                raise event
            if self.capture_until is not None:
                self._capture_event(event)
                continue
            if self.backend_error and not self.controller.recording:
                continue
            if (
                event.pressed
                and self.controller.config.pause_on_chinese_ime
                and self.controller.scope_allowed
                and not self.controller.recording
                and time.monotonic() - self._last_ime_check >= 0.015
            ):
                self._sync_ime(force=True)
            try:
                self.controller.handle_input(event.binding, pressed=event.pressed)
            except ValueError as error:
                self.notifications.put(("error", str(error)))
            except Exception as error:
                self._handle_failure(error)

    def _capture_event(self, event: KeyEvent) -> None:
        """捕获一个键位；单独修饰键在松开时确认，Esc 作为取消结果返回。"""
        binding = event.binding
        if event.pressed and binding.vk in MODIFIER_FLAGS:
            self.capture_modifier = binding
            return
        if not event.pressed:
            if self.capture_modifier is None or binding.vk != self.capture_modifier.vk:
                return
            binding = self.capture_modifier
        self.capture_until = None
        self.capture_modifier = None
        self.notifications.put(("captured", None if binding.vk == 27 else binding))

    def _safe_tick(self) -> None:
        try:
            self.controller.tick(time.monotonic())
        except Exception as error:
            self._handle_failure(error)

    def _handle_failure(self, error: Exception) -> None:
        """停止发送并报告错误；仅发送或释放失败会将后端标记为故障。"""
        LOGGER.error("输入操作失败", exc_info=error)
        if isinstance(error, BackendError):
            self.backend_error = str(error) or "输入后端异常"
        try:
            self.controller.stop()
        except Exception as release_error:
            if isinstance(release_error, BackendError):
                self.backend_error = str(release_error) or "按键释放失败"
            LOGGER.exception("失败后的按键释放未成功")
        self.notifications.put(("error", str(error)))

    def _publish(self) -> None:
        """用最新快照替换队列中的旧值，避免界面积压；后端故障时同时发布原因。"""
        snapshot = self.controller.snapshot()
        if self.snapshots.full():
            try:
                self.snapshots.get_nowait()
            except queue.Empty:
                pass
        name = UnavailableBackend.name if self.backend_error else self.backend.name
        note = (
            f"{self.backend.name}：{self.backend_error}"
            if self.backend_error
            else self.backend_note
        )
        self.snapshots.put_nowait((snapshot, name, note))

    def close(self) -> None:
        """唤醒并等待运行线程退出；超时则报错，由界面保留窗口供用户处理。"""
        self.stopping.set()
        self.commands.put(("stop", (), {}))
        self.join(timeout=5)
        if self.is_alive():
            raise RuntimeError("输入线程仍未退出，暂不关闭窗口")

    def _cleanup(self) -> None:
        """按监听、按键、后端、单实例的顺序清理；单项失败仍继续处理其余资源。"""
        for cleanup in (
            self.listener.stop if self.listener else None,
            self.controller.stop if self.controller else None,
            self.backend.close if self.backend else None,
            self.api.release_instance if self.api else None,
        ):
            if cleanup is None:
                continue
            try:
                cleanup()
            except Exception as error:
                LOGGER.exception("清理资源失败")
                self.shutdown_errors.append(str(error))
                self.notifications.put(("error", f"退出清理失败：{error}"))
