"""Qt 主窗口、小窗和循环编辑器；Apple 极简交互与原位按键录入。"""

import json
import queue
import re
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QSignalBlocker, QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .config import from_dict, to_dict
from .driver_setup import install_driver
from .models import AppConfig, CycleStep
from .sound import play_sound
from .ui_widgets import (
    STYLE,
    AppleSlider,
    ComboBox,
    DotIndicator,
    ElidedLabel,
    InlineNumberField,
    KeyButton,
    SegmentedControl,
    SheetDialog,
    StatusPill,
    TitleBar,
    ToggleSwitch,
    TrafficLightControls,
    add_danger_action,
    add_status_header,
    button,
    create_menu,
    divider,
    label,
    make_icon,
    make_tray_icon,
    refresh_style,
)
from .windows import (
    WindowInfo,
    configure_window_frame,
    is_auto_start_enabled,
    is_process_elevated,
    relaunch_as_admin,
    set_auto_start,
    window_scope_matches,
)

HOTKEY_LABELS = {
    "toggle": "开关连发",
    "cycle": "切换按键",
    "switch_set": "切换分组",
    "reset_cycle": "循环归位",
    "auxiliary": "额外按键连发",
}
BACKENDS = {
    "自动（驱动优先）": "auto",
    "SendInput（免驱）": "sendinput",
    "Interception（驱动）": "interception",
}
HOTKEY_HELP = {
    "toggle": "按一次开启，再按一次停止主连发（右键可清除）。",
    "cycle": "按自定义循环选择下一步；未设循环时选择组内下一个按键（右键可清除）。",
    "switch_set": "选择下一个分组；右侧开关控制此快捷键是否生效（右键可清除）。",
    "reset_cycle": "回到循环的首个可用步骤；未设循环时选择组内首个可用按键（右键可清除）。",
    "auxiliary": "重复发送此快捷键本身；再按一次停止，最长 10 秒，可独立运行（右键可清除）。",
}
BEHAVIOR_MODES = (
    ("quick_switch", "按键直接切换", "按下已配置的键时直接选中，支持跨分组切换（例如按 Q 选中另一组的 Q）。"),
    ("sync_mode", "依次轮换发送", "当前组的启用按键按 50ms 间隔轮流触发；持续按住模式下不可用。"),
    ("wait_start", "按任意键开始", "启动后先等待，收到首个非热键的物理按键后开始发送。"),
    ("close_to_tray", "关闭最小化到托盘", "点击主窗口红点关闭时隐藏到系统托盘，从托盘右键菜单可彻底退出。"),
    (
        "pause_on_chinese_ime",
        "中文输入法暂停",
        "检测到前台开启 Windows 中文输入法时自动暂停连发，切回英文后自动恢复。",
    ),
)
MODE_OPTIONS = [
    ("auto", "自动连发"),
    ("hold_repeat", "按住连发"),
    ("hold_mode", "持续按住"),
]
MODE_TIPS = {
    "auto": "开启后持续自动发送当前选中按键",
    "hold_repeat": "按住已绑定按键连发，松手即停",
    "hold_mode": "保持持续按下当前选中键，直到停止",
}


def parse_cycle(text: str) -> tuple[CycleStep, ...]:
    """将从一开始的“组号.按键序号”转为内部索引；此处只检查格式与步数。"""
    tokens = re.split(r"[\s,，→>-]+", text.strip()) if text.strip() else []
    steps = []
    for token in tokens:
        if not re.fullmatch(r"[1-9][0-9]*\.[1-9][0-9]*", token):
            raise ValueError(f"无效步骤 {token!r}；请用1.1、2.5、3.12这样的组号.按键序号")
        group, slot = token.split(".")
        steps.append(CycleStep(int(group) - 1, int(slot) - 1))
    if len(steps) > 60:
        raise ValueError("最多60步")
    return tuple(steps)


def row(layout, spacing: int = 6):
    result = QHBoxLayout()
    result.setContentsMargins(0, 0, 0, 0)
    result.setSpacing(spacing)
    layout.addLayout(result)
    return result


def scroll_area(content):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    area.setWidget(content)
    return area


def set_combo(box, values, index):
    """更新下拉选项时阻断信号，防止程序同步被当成用户操作。"""
    with QSignalBlocker(box):
        box.clear()
        box.addItems(values)
        box.setCurrentIndex(index)


def toggle_caption(snapshot, hold_repeat: bool, hold_mode: bool = False) -> str:
    """根据当前运行态和连发模式生成主控制按钮文案。"""
    if snapshot.armed:
        return "取消等待"
    if hold_mode:
        return "停止持续按住" if snapshot.running else "启动持续按住"
    if hold_repeat:
        return "关闭按住连发" if snapshot.running else "开启按住连发"
    return "停止连发" if snapshot.running else "启动连发"


class CycleDialog(QDialog):
    """无边框纯白自定义循环编辑器；支持手动编辑与实时按键录制。"""

    def __init__(self, owner):
        super().__init__(owner, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.owner = owner
        self.last_recorded = None
        self._recording = False
        self._frame_configured = False
        self._drag_offset: QPoint | None = None
        self.setObjectName("window")
        self.setStyleSheet(STYLE)
        self.setWindowTitle("自定义循环顺序")
        self.setFixedWidth(440)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 1. 统一 36px 无边框顶栏
        header = QFrame(self)
        header.setObjectName("titlebar")
        header.setFixedHeight(36)
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(16, 0, 14, 0)
        h_layout.setSpacing(8)
        title_lbl = label("自定义循环顺序", heading=True)
        title_lbl.setStyleSheet("font-size: 12.5px; font-weight: 700; color: #0f172a;")
        h_layout.addWidget(title_lbl)
        self.step_pill = StatusPill("0 / 60 步", header)
        self.step_pill.set_state("0 / 60 步", "capturing", "当前循环步数上限为 60 步")
        h_layout.addWidget(self.step_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        h_layout.addStretch(1)
        close_dots = TrafficLightControls(header, show_minimize=False)
        close_dots.closeClicked.connect(self.reject)
        h_layout.addWidget(close_dots)
        root.addWidget(header)

        # 2. 编辑主体
        body = QVBoxLayout()
        body.setContentsMargins(16, 12, 16, 14)
        body.setSpacing(10)

        self.rec_strip = QFrame(self)
        self.rec_strip.setObjectName("rec_strip")
        self.rec_strip.setFixedHeight(28)
        r_layout = QHBoxLayout(self.rec_strip)
        r_layout.setContentsMargins(10, 0, 10, 0)
        self.status = label("未在录制 · 可直接编辑或点击下方开始录制", subtle=True)
        r_layout.addWidget(self.status, 1)
        r_layout.addWidget(label("最多 60 步", muted=True))
        body.addWidget(self.rec_strip)

        self.text = QPlainTextEdit(" → ".join(step.label for step in owner.config.cycle_steps))
        self.text.setFixedHeight(106)
        self.text.setStyleSheet(
            "background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 8px 10px; "
            "font-family: 'Consolas', 'Courier New', monospace; font-size: 12px; font-weight: 600;"
        )
        self.text.textChanged.connect(self._update_step_count)
        body.addWidget(self.text)

        hint = label("输入「组号.按键序号」（如 1.1 → 1.1 → 2.7），支持空格、逗号或箭头分隔", muted=True)
        hint.setWordWrap(True)
        body.addWidget(hint)
        root.addLayout(body)

        # 3. 轻量底部操作条
        footer = QFrame(self)
        footer.setObjectName("footer")
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(16, 10, 16, 10)
        f_layout.setSpacing(8)
        self.rec_toggle_btn = button("开始录制", self._toggle_recording)
        self.rec_toggle_btn.setFixedHeight(30)
        self.rec_toggle_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        clear_btn = button("清空", lambda: self.text.setPlainText(""))
        clear_btn.setFixedHeight(30)
        clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        f_layout.addWidget(self.rec_toggle_btn)
        f_layout.addWidget(clear_btn)
        f_layout.addStretch(1)
        cancel_btn = button("取消", self.reject)
        cancel_btn.setFixedHeight(30)
        cancel_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        save_btn = button("保存顺序", self.save, "primary")
        save_btn.setFixedHeight(30)
        save_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        f_layout.addWidget(cancel_btn)
        f_layout.addWidget(save_btn)
        root.addWidget(footer)

        self._update_step_count()
        if owner.snapshot is not None:
            self.render(owner.snapshot)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._frame_configured and sys.platform == "win32":
            self._frame_configured = True
            try:
                configure_window_frame(int(self.winId()))
            except OSError:
                pass

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 38:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def _update_step_count(self):
        raw = self.text.toPlainText().strip()
        tokens = [t for t in re.split(r"[\s,，→>-]+", raw) if t] if raw else []
        self.step_pill.set_state(f"{len(tokens)} / 60 步", "capturing", "当前循环步数上限为 60 步")

    def _toggle_recording(self):
        if self._recording:
            self.owner._command("stop_recording")
        else:
            self.last_recorded = None
            self.owner._command("start_recording")

    def render(self, snapshot):
        """同步录制状态；仅在录制内容变化时覆盖文本，保留手动编辑内容。"""
        self._recording = snapshot.recording
        self.rec_toggle_btn.setText("停止录制" if snapshot.recording else "开始录制")
        self.rec_strip.setProperty("recording", snapshot.recording)
        refresh_style(self.rec_strip)
        self.status.setText(
            f"● 正在录制 · 已记录 {len(snapshot.recorded_steps)} / 60 步"
            if snapshot.recording
            else "未在录制 · 可直接编辑或点击下方开始录制"
        )
        self.status.setStyleSheet(
            "font-size: 11.5px; font-weight: 600; color: #be123c;"
            if snapshot.recording
            else "font-size: 11.5px; color: #334155;"
        )
        if snapshot.recording and snapshot.recorded_steps != self.last_recorded:
            self.last_recorded = snapshot.recorded_steps
            self.text.setPlainText(" → ".join(step.label for step in snapshot.recorded_steps))

    def save(self):
        """先校验步骤引用再提交保存；本地校验失败时保持编辑器打开。"""
        try:
            steps = parse_cycle(self.text.toPlainText())
            replace(self.owner.config, cycle_steps=steps).validate()
        except ValueError as error:
            SheetDialog.alert(self, "循环顺序无效", str(error))
            return
        self.owner._command("set_cycle", steps)
        self.accept()

    def done(self, result):
        if not self.owner.closed:
            self.owner._command("stop_recording")
        self.owner.cycle_dialog = None
        super().done(result)


class MiniWindow(QWidget):
    """方案 B 极致迷你悬浮条（216px 宽）：无分组下拉，仅保留状态、紧凑小键帽与主开关。"""

    def __init__(self, owner):
        super().__init__(
            None,
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.owner = owner
        self._frame_configured = False
        self._drag_offset: QPoint | None = None
        self.setObjectName("mini_window")
        self.setStyleSheet(STYLE)
        self.setWindowTitle("键序 · 小窗")
        self.setWindowIcon(make_tray_icon(False))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFixedWidth(216)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 1. 26px 极简顶栏
        top_bar = QFrame(self)
        top_bar.setObjectName("titlebar")
        top_bar.setFixedHeight(26)
        top = QHBoxLayout(top_bar)
        top.setContentsMargins(10, 0, 7, 0)
        top.setSpacing(5)
        self.dot = DotIndicator(6, "#10b981", top_bar)
        self.status_lbl = label("就绪", heading=True)
        self.status_lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #0f172a;")
        top.addWidget(self.dot, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.status_lbl, 1, Qt.AlignmentFlag.AlignVCenter)

        self.alpha = button("100%", self.cycle_alpha, "alpha-txt")
        self.alpha.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.alpha.setToolTip("切换窗口透明度")
        top.addWidget(self.alpha)

        self.expand_btn = button("", self.close, "icon-btn", icon=make_icon("expand", "#64748b", 13))
        self.expand_btn.setFixedSize(22, 22)
        self.expand_btn.setIconSize(QSize(13, 13))
        self.expand_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.expand_btn.setToolTip("展开主窗口")
        top.addWidget(self.expand_btn)
        root.addWidget(top_bar)

        # 2. 紧凑 4 列键帽区
        self.keys = QWidget(self)
        self.grid = QGridLayout(self.keys)
        self.grid.setContentsMargins(9, 7, 9, 7)
        self.grid.setSpacing(5)
        self.area = scroll_area(self.keys)
        root.addWidget(self.area)

        # 3. 紧凑操作底栏
        footer = QFrame(self)
        footer.setObjectName("footer")
        actions = QHBoxLayout(footer)
        actions.setContentsMargins(9, 6, 9, 7)
        actions.setSpacing(5)
        self.auxiliary = button("辅助", lambda: owner._command("toggle_auxiliary"))
        self.auxiliary.setFixedHeight(28)
        self.auxiliary.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.toggle = button("启动连发", lambda: owner._command("toggle_running"), "primary")
        self.toggle.setFixedHeight(28)
        self.toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        actions.addWidget(self.auxiliary)
        actions.addWidget(self.toggle, 1)
        root.addWidget(footer)

        self.cards: list[QPushButton] = []
        self.slot_count = None

    def showEvent(self, event):
        super().showEvent(event)
        if not self._frame_configured and sys.platform == "win32":
            self._frame_configured = True
            try:
                configure_window_frame(int(self.winId()))
            except OSError:
                pass

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 28:
            handle = self.windowHandle()
            if handle is not None and handle.startSystemMove():
                event.accept()
                return
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def render(self, snapshot):
        config = snapshot.config
        if self.slot_count != len(config.slots):
            while self.grid.count():
                widget = self.grid.takeAt(0).widget()
                widget.hide()
                widget.deleteLater()
            self.cards = []
            self.slot_count = len(config.slots)
            if not config.slots:
                self.grid.addWidget(label("空分组", muted=True), 0, 0, 1, 4)
            for index in range(len(config.slots)):
                cap = button("", lambda checked=False, i=index: self.owner._command("select", i), "mini-cap")
                cap.setFixedHeight(32)
                cap.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                cap.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                cap.customContextMenuRequested.connect(
                    lambda point, i=index, btn=cap: self.owner._key_menu_at(
                        i, btn.mapToGlobal(point)
                    )
                )
                self.grid.addWidget(cap, index // 4, index % 4)
                self.cards.append(cap)
            for column in range(4):
                self.grid.setColumnStretch(column, 1)

        held = set(snapshot.held_keys)
        active = snapshot.running and snapshot.scope_allowed and not snapshot.ime_paused
        for index, slot in enumerate(config.slots):
            btn = self.cards[index]
            selected = index == config.selected_slot
            sending = active and (slot.binding in held if config.hold_repeat else selected) and slot.enabled
            text = slot.binding.label
            btn.setText(btn.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, 42))
            btn.setToolTip(text)
            btn.setProperty("compact", len(text) >= 4 or (not text.isascii() and len(text) >= 3))
            btn.setProperty("selected", selected and not sending and slot.enabled)
            btn.setProperty("sending", sending)
            btn.setProperty("inactive", not slot.enabled)
            refresh_style(btn)

        dot_color = (
            "#f59e0b"
            if snapshot.armed
            or (snapshot.running and not snapshot.scope_allowed)
            or (snapshot.running and snapshot.ime_paused)
            or (snapshot.running and config.hold_repeat and not snapshot.held_keys)
            else "#10b981"
        )
        self.dot.set_color(dot_color)
        self.status_lbl.setText(snapshot.status)
        self.toggle.setText(toggle_caption(snapshot, config.hold_repeat, config.hold_mode))
        self.toggle.setProperty(
            "state", "armed" if snapshot.armed else "running" if snapshot.running else "idle"
        )
        refresh_style(self.toggle)
        self.toggle.setEnabled(self.owner.toggle_button.isEnabled())
        has_aux = config.hotkeys.auxiliary is not None
        self.auxiliary.setVisible(has_aux)
        self.auxiliary.setEnabled(self.owner.auxiliary_btn.isEnabled())
        self.alpha.setText(f"{config.mini_alpha:.0%}")
        self.setWindowOpacity(config.mini_alpha)
        row_count = min(3, max(1, (len(config.slots) + 3) // 4))
        body_h = (row_count * 32 + (row_count - 1) * 5 + 14) if self.cards else 34
        self.area.setFixedHeight(body_h)
        self.adjustSize()

    def cycle_alpha(self):
        options = (1.0, 0.85, 0.7, 0.55)
        self.owner._command(
            "set_options",
            mini_alpha=options[(options.index(self.owner.config.mini_alpha) + 1) % len(options)],
        )

    def closeEvent(self, event):
        self.owner.mini = None
        if not self.owner.closed and not self.owner._force_quit:
            self.owner.showNormal()
            self.owner.raise_()
            self.owner.activateWindow()
        event.accept()


class Application(QWidget):
    """无边框纯白一体式主窗口（480×590，两页等高无滚动条），定时读取快照更新控件。"""

    def __init__(self, runtime, config: AppConfig, parent=None, *, release_instance=None):
        super().__init__(parent)
        self.runtime, self.config = runtime, config
        self._release_instance = release_instance
        self.snapshot = None
        self.rendered_backend = self.rendered_backend_note = ""
        self.rendered_capture = False
        self.rendered_capture_target = None
        self.pending_capture = None
        self.capture_target = None
        self.force_refresh = True
        self.closed = False
        self.mini = self.cycle_dialog = None
        self.driver_installing = False
        self.driver_events = queue.Queue()
        self.card_count = None
        self.cards = []
        self.add_key_tile = None
        self.group_state = None
        self._frame_configured = False
        self._last_nonzero_volume = config.volume if config.volume > 0 else 25
        self._force_quit = False
        self._tray_hint_shown = False
        self._window_items: tuple[WindowInfo, ...] = ()
        self._manual_refresh_pending = False
        self._picking_window = False
        self._rendered_scope_key: tuple[str, str, int] | None = None
        self._rendered_scope_text = "所有程序"
        self._rendered_scope_status: tuple[bool, int, bool] | None = None
        self._last_auto_refresh: float = 0.0
        self.tray = None
        self.tray_menu = None
        self._tray_dot = None
        self._tray_status_lbl = None
        self._tray_toggle_act = None
        self._tray_stop_act = None
        self._tray_mute_act = None

        self.setObjectName("window")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setStyleSheet(STYLE)
        self.setWindowTitle(f"键序 · KeyWeave v{__version__}")
        self.setWindowIcon(make_tray_icon(False))
        self.setFixedSize(480, 590)

        self._build()
        self._setup_tray()

        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self._hide_notice)

        self.volume_timer = QTimer(self)
        self.volume_timer.setSingleShot(True)
        self.volume_timer.setInterval(120)
        self.volume_timer.timeout.connect(self._commit_volume)

        self.timer = QTimer(self)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self._poll)
        self.timer.start()
        self._refresh_windows()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._frame_configured and sys.platform == "win32":
            self._frame_configured = True
            try:
                configure_window_frame(int(self.winId()))
            except OSError:
                pass
        self._refresh_windows(manual=False, force=True)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self._refresh_windows(manual=False)

    def _build(self):
        """一次性建立顶栏、驱动条、Tab 栏、两页等高内容区与底部主控制栏。"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 1. 自定义紧凑 36px 顶栏（无系统原生标题栏）
        self.titlebar = TitleBar(self)
        self.titlebar.miniRequested.connect(self.open_mini)
        self.titlebar.minimizeRequested.connect(self.showMinimized)
        self.titlebar.closeRequested.connect(self.close)
        layout.addWidget(self.titlebar)

        # 2. 独立一整行浅底驱动状态条（内嵌可切换的通知视图，绝不遮挡下方控件）
        driver_bar = QFrame(self)
        driver_bar.setObjectName("driver_bar")
        driver_bar.setFixedHeight(30)
        self.driver_bar = driver_bar
        bar_wrap = QHBoxLayout(driver_bar)
        bar_wrap.setContentsMargins(0, 0, 0, 0)
        bar_wrap.setSpacing(0)

        self.status_stack = QStackedWidget(driver_bar)
        self.status_stack.setFixedHeight(30)
        bar_wrap.addWidget(self.status_stack)

        driver_view = QWidget(self.status_stack)
        d_layout = QHBoxLayout(driver_view)
        d_layout.setContentsMargins(20, 0, 20, 0)
        d_layout.setSpacing(8)
        self.driver_dot = DotIndicator(8, "#10b981", driver_view)
        d_layout.addWidget(self.driver_dot)
        self.driver_title = label("正在检测输入驱动…", heading=True)
        d_layout.addWidget(self.driver_title)
        d_layout.addStretch(1)
        self.driver_progress = label("", muted=True)
        self.driver_progress.hide()
        d_layout.addWidget(self.driver_progress)
        self.admin_button = button("管理员重启 ›", self._relaunch_admin, "link")
        self.admin_button.setStyleSheet("color: #b45309; font-weight: 600;")
        self.admin_button.setToolTip("目标程序以管理员权限运行，需以管理员身份运行键序才能监听游戏内按键")
        self.admin_button.hide()
        d_layout.addWidget(self.admin_button)
        self.driver_button = button("安装驱动 ›", self._install_driver, "link")
        self.driver_button.hide()
        d_layout.addWidget(self.driver_button)
        self.status_stack.addWidget(driver_view)

        notice_view = QWidget(self.status_stack)
        n_layout = QHBoxLayout(notice_view)
        n_layout.setContentsMargins(20, 0, 16, 0)
        n_layout.setSpacing(7)
        self.notice_dot = DotIndicator(7, "#2563eb", notice_view)
        n_layout.addWidget(self.notice_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self.notice_label = ElidedLabel("", notice_view)
        self.notice_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        n_layout.addWidget(self.notice_label, 1, Qt.AlignmentFlag.AlignVCenter)
        self.notice_admin_btn = button("管理员重启 ›", self._relaunch_admin, "link")
        self.notice_admin_btn.setStyleSheet("color: #b45309; font-weight: 600;")
        self.notice_admin_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.notice_admin_btn.hide()
        n_layout.addWidget(self.notice_admin_btn)
        self.notice_close_btn = button("×", self._dismiss_notice, "link-muted")
        self.notice_close_btn.setFixedSize(18, 18)
        self.notice_close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        n_layout.addWidget(self.notice_close_btn)
        self.status_stack.addWidget(notice_view)
        layout.addWidget(driver_bar)

        # 3. 选项卡导航栏（左侧蓝下划线 Tab，右侧干净留白）
        tab_bar = QFrame(self)
        tab_bar.setObjectName("tab_bar")
        tab_bar.setFixedHeight(34)
        self.tab_bar = tab_bar
        nav = QHBoxLayout(tab_bar)
        nav.setContentsMargins(16, 0, 20, 0)
        nav.setSpacing(4)
        self.tab_buttons = []
        for index, text in enumerate(("按键控制", "高级设置")):
            tab = button(text, lambda checked=False, i=index: self.select_page(i), "tab")
            tab.setCheckable(True)
            nav.addWidget(tab)
            self.tab_buttons.append(tab)
        self.tab_buttons[0].setChecked(True)
        nav.addStretch(1)
        layout.addWidget(tab_bar)

        # 4. 中间内容区（两页等高，无外层滚动条）
        self.pages = QStackedWidget(self)
        self.main_page = QWidget()
        self.settings_page = QWidget()
        self._build_main(self.main_page)
        self._build_advanced(self.settings_page)
        self.pages.addWidget(self.main_page)
        self.pages.addWidget(self.settings_page)
        layout.addWidget(self.pages, 1)
        self.pages.currentChanged.connect(
            lambda i: [tab.setChecked(n == i) for n, tab in enumerate(self.tab_buttons)]
        )

        # 5. 底部固定主控制栏（主大按钮 + 1:1 等宽双列副按钮）
        self.footer = QFrame(self)
        self.footer.setObjectName("footer")
        self.footer.setFixedHeight(100)
        actions = QVBoxLayout(self.footer)
        actions.setContentsMargins(20, 12, 20, 12)
        actions.setSpacing(8)
        self.toggle_button = button("启动连发", lambda: self._command("toggle_running"), "primary")
        self.toggle_button.setFixedHeight(38)
        actions.addWidget(self.toggle_button)

        sub = QGridLayout()
        sub.setContentsMargins(0, 0, 0, 0)
        sub.setHorizontalSpacing(8)
        sub.setColumnStretch(0, 1)
        sub.setColumnStretch(1, 1)
        self.auxiliary_btn = button("辅助连发", lambda: self._command("toggle_auxiliary"))
        self.auxiliary_btn.setFixedHeight(30)
        self.stop_button = button("停止全部", lambda: self._command("stop"), "stop")
        self.stop_button.setFixedHeight(30)
        for action in (self.toggle_button, self.auxiliary_btn, self.stop_button):
            action.setEnabled(False)
        sub.addWidget(self.auxiliary_btn, 0, 0)
        sub.addWidget(self.stop_button, 0, 1)
        actions.addLayout(sub)
        layout.addWidget(self.footer)

    def select_page(self, index: int):
        """切换已有页面，保持窗口固定等高与控件状态。"""
        self.pages.setCurrentIndex(index)

    def _build_main(self, page: QWidget):
        """按键控制页：去重入口、直选连发模式胶囊、单层输入框与均衡呼吸感间距。"""
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 12, 20, 12)
        layout.setSpacing(10)

        # 1. 分组选择行（紧贴下拉框的 [ + ] 与 [ ··· ] 轻图标，避免与下方按键区产生歧义）
        group_row = row(layout, 6)
        group_row.addWidget(label("当前分组", heading=True))
        self.group_box = ComboBox()
        self.group_box.setFixedHeight(28)
        self.group_box.setMinimumWidth(145)
        self.group_box.setMaximumWidth(190)
        self.group_box.activated.connect(lambda i: self._command("switch_set", i))
        group_row.addWidget(self.group_box)
        self.add_group_btn = button(
            "", self._add_group, "act-icon", icon=make_icon("plus", "#64748b", 13)
        )
        self.add_group_btn.setFixedSize(28, 28)
        self.add_group_btn.setIconSize(QSize(13, 13))
        self.add_group_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.add_group_btn.setToolTip("新建分组")
        group_row.addWidget(self.add_group_btn)

        self.group_more_btn = button(
            "", self._show_group_menu, "act-icon", icon=make_icon("more", "#64748b", 14)
        )
        self.group_more_btn.setFixedSize(28, 28)
        self.group_more_btn.setIconSize(QSize(14, 14))
        self.group_more_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.group_more_btn.setToolTip("更多分组操作（重命名 / 删除）")
        group_row.addWidget(self.group_more_btn)
        self.group_buttons = [self.add_group_btn, self.group_more_btn]
        group_row.addStretch(1)

        # 2. 按键槽位区（固定两行沉稳高度，消除点击添删导致的上下跳动与过大空白）
        key_section = QVBoxLayout()
        key_section.setContentsMargins(0, 0, 0, 0)
        key_section.setSpacing(6)
        tools = row(key_section, 6)
        hint = label("点击选中 · 双击改键 · 右键菜单", muted=True)
        hint.setToolTip("单击选中当前键位 · 双击原位改键 · 右键启用/禁用/删除")
        tools.addWidget(hint)
        tools.addStretch(1)
        self.cycle_link = button("自定义循环 ›", self.open_cycle, "link-muted")
        tools.addWidget(self.cycle_link)

        self.key_content = QWidget()
        self.key_grid = QGridLayout(self.key_content)
        self.key_grid.setContentsMargins(0, 0, 0, 0)
        self.key_grid.setHorizontalSpacing(10)
        self.key_grid.setVerticalSpacing(8)
        self.key_area = scroll_area(self.key_content)
        self.key_area.setFixedHeight(134)
        key_section.addWidget(self.key_area)
        layout.addLayout(key_section)

        layout.addWidget(divider())

        # 3. 触发模式（全应用唯一入口：Apple 三段式胶囊 + 右侧实时说明）
        mode_block = QVBoxLayout()
        mode_block.setContentsMargins(0, 0, 0, 0)
        mode_block.setSpacing(6)
        mode_head = row(mode_block, 8)
        mode_lbl = label("触发模式", subtle=True)
        mode_lbl.setStyleSheet("font-weight: 600; color: #334155;")
        mode_head.addWidget(mode_lbl)
        mode_head.addStretch(1)
        self.mode_desc = label(MODE_TIPS["hold_repeat"], muted=True)
        mode_head.addWidget(self.mode_desc)
        self.mode_segment = SegmentedControl(MODE_OPTIONS, self)
        self.mode_segment.changed.connect(self._apply_trigger_mode)
        for key_name, tip in MODE_TIPS.items():
            self.mode_segment._buttons[key_name].setToolTip(tip)
        mode_block.addWidget(self.mode_segment)
        layout.addLayout(mode_block)

        # 4. 参数设置行（单层浅底圆角框，无内外双边框）
        timing_grid = QGridLayout()
        timing_grid.setContentsMargins(0, 0, 0, 0)
        timing_grid.setHorizontalSpacing(12)
        timing_grid.setColumnStretch(0, 1)
        timing_grid.setColumnStretch(1, 1)

        interval_field = InlineNumberField("连发间隔", 5, 2000, "ms", self)
        self.interval_entry = interval_field.spin
        self.interval_entry.editingFinished.connect(self._apply_timing)
        timing_grid.addWidget(interval_field, 0, 0)

        hold_field = InlineNumberField("按住时长", 1, 500, "ms", self)
        self.hold_entry = hold_field.spin
        self.hold_entry.editingFinished.connect(self._apply_timing)
        timing_grid.addWidget(hold_field, 0, 1)
        layout.addLayout(timing_grid)

        layout.addStretch(1)

        # 5. 响应程序单行（状态圆点 + 多开窗口下拉 + 点选锁定 + 刷新）
        scope_row = row(layout, 6)
        self.scope_dot = DotIndicator(7, "#94a3b8", self)
        scope_row.addWidget(self.scope_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        scope_lbl = label("响应程序", subtle=True)
        scope_lbl.setStyleSheet("font-weight: 600; color: #334155;")
        scope_row.addWidget(scope_lbl)
        scope_row.addStretch(1)
        self.scope_box = ComboBox()
        self.scope_box.setEditable(True)
        self.scope_box.addItem("所有程序（全局生效）", ("all", 0, "", ""))
        self.scope_box.setFixedSize(232, 30)
        self.scope_box.popupAboutToShow.connect(lambda: self._refresh_windows(manual=False, force=True))
        self.scope_box.activated.connect(self._on_scope_selected)
        self.scope_box.lineEdit().editingFinished.connect(self._on_scope_text_edited)
        scope_row.addWidget(self.scope_box)

        self.pick_window_btn = button(
            "点选",
            self._toggle_pick_window,
            "act-icon",
            icon=make_icon("crosshair", "#475569", 13),
        )
        self.pick_window_btn.setFixedHeight(30)
        self.pick_window_btn.setMinimumWidth(56)
        self.pick_window_btn.setIconSize(QSize(13, 13))
        self.pick_window_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pick_window_btn.setToolTip("点击后切到目标游戏/多开窗口点一下左键即可精准锁定")
        scope_row.addWidget(self.pick_window_btn)

        self.refresh_scope_btn = button(
            "",
            lambda: self._refresh_windows(manual=True),
            "act-icon",
            icon=make_icon("refresh", "#64748b", 13),
        )
        self.refresh_scope_btn.setFixedSize(30, 30)
        self.refresh_scope_btn.setIconSize(QSize(13, 13))
        self.refresh_scope_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.refresh_scope_btn.setToolTip("刷新当前打开的窗口列表")
        scope_row.addWidget(self.refresh_scope_btn)

    def _build_advanced(self, page: QWidget):
        """高级设置页：Apple HIG 极简排版，零重复控件、无滚动条。"""
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 9, 20, 9)
        layout.setSpacing(0)

        # 1. 行为与窗口（清爽双列开关网格，与下方快捷键完全齐边，悬停查看详细说明）
        behavior_sec = QVBoxLayout()
        behavior_sec.setContentsMargins(0, 0, 0, 0)
        behavior_sec.setSpacing(6)
        behavior_sec.addWidget(label("行为与窗口", caption=True))

        flags_grid = QGridLayout()
        flags_grid.setContentsMargins(0, 0, 0, 0)
        flags_grid.setHorizontalSpacing(14)
        flags_grid.setVerticalSpacing(4)
        flags_grid.setColumnStretch(0, 1)
        flags_grid.setColumnStretch(1, 1)

        self.flags = {}
        self.flag_labels = {}
        for idx, (name, title, help_text) in enumerate(BEHAVIOR_MODES):
            cell = QWidget()
            cell.setFixedHeight(25)
            c_row = QHBoxLayout(cell)
            c_row.setContentsMargins(0, 0, 0, 0)
            c_row.setSpacing(8)
            lbl = label(title, subtle=True)
            lbl.setToolTip(help_text)
            c_row.addWidget(lbl)
            c_row.addStretch(1)
            sw = ToggleSwitch(self)
            sw.setToolTip(help_text)
            sw.clicked.connect(lambda checked, n=name: self._toggle_option(n, checked))
            c_row.addWidget(sw)
            self.flags[name] = sw
            self.flag_labels[name] = lbl
            flags_grid.addWidget(cell, idx // 2, idx % 2)

        auto_cell = QWidget()
        auto_cell.setFixedHeight(25)
        a_row = QHBoxLayout(auto_cell)
        a_row.setContentsMargins(0, 0, 0, 0)
        a_row.setSpacing(8)
        auto_lbl = label("开机自动启动", subtle=True)
        auto_lbl.setToolTip("登录 Windows 时自动运行键序（无需管理员权限）")
        a_row.addWidget(auto_lbl)
        a_row.addStretch(1)
        self.autostart_switch = ToggleSwitch(self)
        self.autostart_switch.setToolTip("登录 Windows 时以管理员权限静默自动运行键序（免 UAC 弹窗）")
        self.autostart_switch.setChecked(is_auto_start_enabled())
        self.autostart_switch.clicked.connect(self._toggle_autostart)
        a_row.addWidget(self.autostart_switch)
        flags_grid.addWidget(auto_cell, len(BEHAVIOR_MODES) // 2, len(BEHAVIOR_MODES) % 2)
        behavior_sec.addLayout(flags_grid)
        layout.addLayout(behavior_sec)

        layout.addStretch(1)
        layout.addWidget(divider())
        layout.addStretch(1)

        # 2. 全局快捷键（去外框极简双列，文字左边缘一条直线对齐，启用开关右置）
        hk_sec = QVBoxLayout()
        hk_sec.setContentsMargins(0, 0, 0, 0)
        hk_sec.setSpacing(4)
        hk_head = row(hk_sec, 6)
        hk_head.addWidget(label("全局快捷键", caption=True))
        hk_head.addStretch(1)
        hk_head.addWidget(label("左键改键 · 右键清除", muted=True))

        hk_grid = QGridLayout()
        hk_grid.setContentsMargins(0, 0, 0, 0)
        hk_grid.setHorizontalSpacing(14)
        hk_grid.setVerticalSpacing(2)
        hk_grid.setColumnStretch(0, 1)
        hk_grid.setColumnStretch(1, 1)

        self.hotkey_buttons, self.hotkey_checks = {}, {}
        grid_specs = (
            ("toggle", 0, 0, 1),
            ("cycle", 0, 1, 1),
            ("switch_set", 1, 0, 1),
            ("reset_cycle", 1, 1, 1),
            ("auxiliary", 2, 0, 2),
        )
        for name, r, c, span in grid_specs:
            cell = QFrame()
            cell.setProperty("hkrow", True)
            cell.setFixedHeight(25)
            c_row = QHBoxLayout(cell)
            c_row.setContentsMargins(0, 0, 0, 0)
            c_row.setSpacing(6)
            title_w = label(HOTKEY_LABELS[name], subtle=True)
            title_w.setToolTip(HOTKEY_HELP[name])
            c_row.addWidget(title_w)
            if name == "auxiliary":
                c_row.addWidget(label("独立运行 · 最长 10s", muted=True))
            c_row.addStretch(1)
            if name in {"switch_set", "reset_cycle"}:
                flag = "switch_enabled" if name == "switch_set" else "reset_enabled"
                sw = ToggleSwitch(self, mini=True)
                sw.setToolTip(f"启用/关闭「{HOTKEY_LABELS[name]}」快捷键")
                sw.clicked.connect(
                    lambda checked, n=flag: self._command("set_hotkey_enabled", n, checked)
                )
                self.hotkey_checks[flag] = sw
                c_row.addWidget(sw)
            key_btn = button("未设置", lambda checked=False, n=name: self._capture_hotkey(n), "keycap")
            key_btn.setFixedHeight(20)
            key_btn.setMinimumWidth(30)
            key_btn.setMaximumWidth(86)
            key_btn.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
            key_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            key_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            key_btn.customContextMenuRequested.connect(
                lambda point, n=name: self._hotkey_menu(n, point)
            )
            self.hotkey_buttons[name] = key_btn
            c_row.addWidget(key_btn)
            hk_grid.addWidget(cell, r, c, 1, span)
        hk_sec.addLayout(hk_grid)
        layout.addLayout(hk_sec)

        layout.addStretch(1)
        layout.addWidget(divider())
        layout.addStretch(1)

        # 3. 系统与音频（清爽单行控件 + 一键静音图标 + Apple 蓝色实时滑块）
        sys_sec = QVBoxLayout()
        sys_sec.setContentsMargins(0, 0, 0, 0)
        sys_sec.setSpacing(6)

        be_row = row(sys_sec, 6)
        be_row.addWidget(label("输入后端", subtle=True))
        be_row.addStretch(1)
        self.backend_box = ComboBox()
        self.backend_box.addItems(BACKENDS)
        self.backend_box.setFixedSize(156, 28)
        self.backend_box.activated.connect(self._apply_backend)
        be_row.addWidget(self.backend_box)

        self.device_button = button(
            "设备 0",
            self._show_device_menu,
            "micro-pill",
            icon=make_icon("refresh", "#64748b", 12),
        )
        self.device_button.setIconSize(QSize(12, 12))
        self.device_button.setFixedHeight(28)
        self.device_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.device_button.setToolTip("Interception 键盘设备号（0=自动） · 点击切换设备或重新检测后端")
        be_row.addWidget(self.device_button)

        vol_row = row(sys_sec, 6)
        vol_row.addWidget(label("提示音量", subtle=True))
        vol_row.addStretch(1)
        self.mute_btn = button("", self._toggle_mute, "mute-btn", icon=make_icon("vol_on", "#64748b", 14))
        self.mute_btn.setFixedSize(24, 24)
        self.mute_btn.setIconSize(QSize(14, 14))
        self.mute_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mute_btn.setToolTip("点击静音 / 恢复音量")
        vol_row.addWidget(self.mute_btn)

        self.volume = AppleSlider(self)
        self.volume.setRange(0, 100)
        self.volume.setFixedWidth(166)
        self.volume.valueChanged.connect(self._on_volume_changed)
        vol_row.addWidget(self.volume)

        self.volume_label = label("25%", subtle=True, mono=True)
        self.volume_label.setFixedWidth(32)
        self.volume_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        vol_row.addWidget(self.volume_label)
        layout.addLayout(sys_sec)

        layout.addStretch(1)
        layout.addWidget(divider())
        layout.addStretch(1)

        # 4. 轻量配置工具条（图标文字链接，不再与底栏大按钮打架）
        cfg_row = row(layout, 4)
        cfg_row.setContentsMargins(0, 0, 0, 0)
        self.import_btn = button("导入配置", self.import_config, "ghost-action", icon=make_icon("import", "#64748b", 13))
        self.export_btn = button("导出配置", self.export_config, "ghost-action", icon=make_icon("export", "#64748b", 13))
        cfg_row.addWidget(self.import_btn)
        cfg_row.addWidget(label("·", muted=True))
        cfg_row.addWidget(self.export_btn)
        cfg_row.addStretch(1)
        self.reset_btn = button("恢复默认", self._reset_settings, "ghost-danger", icon=make_icon("reset", "#e11d48", 13))
        cfg_row.addWidget(self.reset_btn)

    def _hide_notice(self):
        self.toast_timer.stop()
        self.driver_bar.setProperty("notice", "")
        refresh_style(self.driver_bar)
        self.status_stack.setCurrentIndex(0)

    def _dismiss_notice(self):
        self._hide_notice()
        if self.pending_capture is not None:
            self._cancel_capture()

    def _command(self, name, *args, **kwargs):
        """返回命令是否成功入队；True 不代表运行线程已执行或保存成功。"""
        try:
            self.runtime.command(name, *args, **kwargs)
            return True
        except (RuntimeError, ValueError) as error:
            self._show_notice(str(error), "error")
            return False

    def _show_notice(self, text, kind="info", *, persist=False):
        self.toast_timer.stop()
        if not text:
            self._hide_notice()
            return
        palette = {
            "info": ("#2563eb", "#1e40af"),
            "success": ("#10b981", "#065f46"),
            "warning": ("#f59e0b", "#92400e"),
            "error": ("#e11d48", "#9f1239"),
        }
        dot_color, text_color = palette.get(kind, palette["info"])
        self.notice_dot.set_color(dot_color)
        self.notice_label.set_full_text(str(text))
        self.notice_label.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {text_color};")
        self.notice_admin_btn.setVisible(kind == "warning" and self.admin_button.isVisible())
        self.driver_bar.setProperty("notice", kind)
        refresh_style(self.driver_bar)
        self.status_stack.setCurrentIndex(1)
        if not persist and kind in {"info", "success"}:
            self.toast_timer.start(3200)

    def _apply_trigger_mode(self, mode: str):
        values = {
            "hold_repeat": mode == "hold_repeat",
            "hold_mode": mode == "hold_mode",
        }
        if mode == "hold_mode":
            values["sync_mode"] = False
        self._command("set_options", **values)

    def _apply_timing(self):
        values = self.interval_entry.value(), self.hold_entry.value()
        if values != (self.config.interval_ms, self.config.hold_ms):
            self._command("set_options", interval_ms=values[0], hold_ms=values[1])

    def _toggle_option(self, name, enabled):
        self._command("set_options", **{name: enabled})

    @staticmethod
    def _short_title(title: str, limit: int = 18) -> str:
        text = title.strip()
        return text if len(text) <= limit else text[: limit - 1] + "…"

    def _format_scope_display(self, scope_name: str, scope_title: str, scope_hwnd: int) -> str:
        if not scope_name and not scope_hwnd:
            return "所有程序"
        if scope_title:
            return f"{self._short_title(scope_title, 16)} · {scope_name}"
        return scope_name

    def _populate_scope_box(self, windows) -> None:
        normalized: list[WindowInfo] = []
        for item in windows:
            if isinstance(item, WindowInfo):
                normalized.append(item)
            elif isinstance(item, str) and item:
                normalized.append(WindowInfo(0, 0, item, ""))
        self._window_items = tuple(normalized)

        grouped: dict[str, list[WindowInfo]] = {}
        for info in normalized:
            grouped.setdefault(info.process_name.casefold(), []).append(info)

        current_text = self.scope_box.currentText()
        editing = self.scope_box.lineEdit().hasFocus()
        with QSignalBlocker(self.scope_box):
            self.scope_box.clear()
            self.scope_box.addItem("所有程序（全局生效）", ("all", 0, "", ""))
            self.scope_box.setItemData(
                0, "不限制前台窗口，对所有程序生效", Qt.ItemDataRole.ToolTipRole
            )
            for group in grouped.values():
                proc = group[0].process_name
                if len(group) >= 2:
                    idx = self.scope_box.count()
                    self.scope_box.addItem(
                        f"全部 {proc}（{len(group)} 个窗口）",
                        ("process", 0, proc, ""),
                    )
                    self.scope_box.setItemData(
                        idx,
                        f"匹配所有 {proc} 窗口（多开共用）",
                        Qt.ItemDataRole.ToolTipRole,
                    )
                    title_counts: dict[str, int] = {}
                    for w in group:
                        title_counts[w.title] = title_counts.get(w.title, 0) + 1
                    for order, w in enumerate(group, 1):
                        short = self._short_title(w.title, 22)
                        suffix = f" (PID {w.pid})" if title_counts[w.title] > 1 else ""
                        label_text = f"{short} #{order}{suffix} · {w.process_name}"
                        row_idx = self.scope_box.count()
                        self.scope_box.addItem(
                            label_text,
                            ("window", w.hwnd, w.process_name, w.title),
                        )
                        self.scope_box.setItemData(
                            row_idx,
                            f"{w.title}\n进程：{w.process_name} · PID {w.pid}",
                            Qt.ItemDataRole.ToolTipRole,
                        )
                else:
                    w = group[0]
                    if w.title:
                        label_text = f"{self._short_title(w.title, 24)} · {w.process_name}"
                        tip = f"{w.title}\n进程：{w.process_name} · PID {w.pid}"
                    else:
                        label_text = w.process_name
                        tip = w.process_name
                    row_idx = self.scope_box.count()
                    self.scope_box.addItem(
                        label_text,
                        ("window", w.hwnd, w.process_name, w.title),
                    )
                    self.scope_box.setItemData(row_idx, tip, Qt.ItemDataRole.ToolTipRole)
            self.scope_box.setCurrentText(current_text if editing else self._rendered_scope_text)

    def _commit_scope(
        self,
        scope_name: str,
        scope_title: str = "",
        scope_hwnd: int = 0,
        *,
        announce: bool = True,
    ) -> None:
        display = self._format_scope_display(scope_name, scope_title, scope_hwnd)
        self._rendered_scope_key = (scope_name, scope_title, scope_hwnd)
        self._rendered_scope_text = display
        with QSignalBlocker(self.scope_box):
            self.scope_box.setCurrentText(display)
        self._command("set_scope", scope_name, scope_title, scope_hwnd)
        if announce:
            if not scope_name:
                self._show_notice("已切换为：所有程序（全局生效）", "info")
            elif scope_hwnd:
                self._show_notice(f"已锁定窗口：{display}", "success")
            else:
                self._show_notice(f"已绑定响应程序：{display}", "success")

    def _on_scope_selected(self, index: int):
        data = self.scope_box.itemData(index)
        if isinstance(data, tuple) and len(data) == 4:
            _kind, hwnd, proc, title = data
            self._commit_scope(proc, title, int(hwnd), announce=True)
            return
        self._on_scope_text_edited()

    def _on_scope_text_edited(self):
        raw = self.scope_box.currentText().strip()
        if raw == self._rendered_scope_text:
            return
        if not raw or raw in ("所有程序", "所有程序（全局生效）"):
            self._commit_scope("", "", 0, announce=True)
            return
        for idx in range(self.scope_box.count()):
            if self.scope_box.itemText(idx) == raw:
                self._on_scope_selected(idx)
                return
        self._commit_scope(raw, "", 0, announce=True)

    def _refresh_windows(self, manual: bool = False, *, force: bool = False):
        now = time.monotonic()
        if not manual and not force and now - self._last_auto_refresh < 0.4:
            return
        self._last_auto_refresh = now
        if hasattr(self.runtime, "list_windows_now"):
            try:
                windows = self.runtime.list_windows_now()
            except OSError as error:
                if manual:
                    self._show_notice(f"刷新窗口列表失败：{error}", "error")
                return
            self._populate_scope_box(windows)
            if self.config.scope_name and int(getattr(self.runtime, "scope_hwnd", 0)) == 0:
                alive = any(
                    window_scope_matches(self.config.scope_name, self.config.scope_title, 0, w)
                    for w in self._window_items
                )
                if hasattr(self.runtime, "scope_target_alive"):
                    self.runtime.scope_target_alive = alive
                self.force_refresh = True
            if manual:
                self._show_notice(f"已刷新，检测到 {len(self._window_items)} 个窗口", "info")
            return
        self._manual_refresh_pending = bool(manual)
        self._command("list_windows")

    def _set_pick_state(self, picking: bool) -> None:
        self._picking_window = picking
        if picking:
            self.scope_dot.set_color("#2563eb")
            self.pick_window_btn.setText("取消")
            self.pick_window_btn.setIcon(make_icon("crosshair", "#2563eb", 13))
            self.pick_window_btn.setStyleSheet(
                "color: #2563eb; background: #eff6ff; border-color: #93c5fd;"
            )
            self._show_notice("请切到目标窗口点击左键锁定 · Esc 取消", "info", persist=True)
        else:
            self.pick_window_btn.setText("点选")
            self.pick_window_btn.setIcon(make_icon("crosshair", "#475569", 13))
            self.pick_window_btn.setStyleSheet("")

    def _toggle_pick_window(self):
        if self._picking_window:
            self._set_pick_state(False)
            self._hide_notice()
            self._command("cancel_pick_window")
        else:
            self._set_pick_state(True)
            if not self._command("pick_window"):
                self._set_pick_state(False)

    def _apply_backend(self, *_):
        self._command(
            "set_options",
            backend=BACKENDS[self.backend_box.currentText()],
            keyboard_device=self.config.keyboard_device,
        )

    def _set_keyboard_device(self, device: int):
        self._command(
            "set_options",
            backend=BACKENDS[self.backend_box.currentText()],
            keyboard_device=device,
        )

    def _toggle_autostart(self, enabled: bool):
        try:
            set_auto_start(enabled)
        except OSError as error:
            with QSignalBlocker(self.autostart_switch):
                self.autostart_switch.setChecked(not enabled)
            self._show_notice(f"开机启动设置失败：{error}", "error")
            return
        self._show_notice("已开启开机自动启动" if enabled else "已关闭开机自动启动", "success")

    def _toggle_mute(self):
        if self.config.volume > 0:
            self._last_nonzero_volume = self.config.volume
            target = 0
        else:
            target = self._last_nonzero_volume or 25
        with QSignalBlocker(self.volume):
            self.volume.setValue(target)
        self.volume_label.setText(f"{target}%")
        self._update_mute_visual(target)
        self.volume_timer.stop()
        self._command("set_options", volume=target)

    def _update_mute_visual(self, volume: int):
        muted = volume == 0
        self.mute_btn.setIcon(make_icon("vol_mute" if muted else "vol_on", "#e11d48" if muted else "#64748b", 14))
        self.mute_btn.setProperty("muted", muted)
        refresh_style(self.mute_btn)
        if self._tray_mute_act is not None:
            self._tray_mute_act.setText("取消静音" if muted else "静音提示音")

    def _setup_tray(self):
        """初始化系统托盘图标与统一圆角右键菜单。"""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(make_tray_icon(False), self)
        tray.setToolTip(f"键序 v{__version__} · 就绪")
        tray.activated.connect(self._on_tray_activated)

        menu = create_menu(self)
        _, self._tray_dot, self._tray_status_lbl = add_status_header(menu, "就绪 · 分组 1")
        menu.addSeparator()
        menu.addAction("显示主窗口", self.restore_main)
        menu.addAction("切换置顶小窗", self.open_mini)
        menu.addSeparator()
        self._tray_toggle_act = menu.addAction(
            "开启按住连发 (F8)", lambda: self._command("toggle_running")
        )
        self._tray_stop_act = menu.addAction("停止全部", lambda: self._command("stop"))
        menu.addSeparator()
        self._tray_mute_act = menu.addAction(
            "取消静音" if self.config.volume == 0 else "静音提示音",
            self._toggle_mute,
        )
        menu.addSeparator()
        add_danger_action(menu, "退出键序", self.quit_application)

        tray.setContextMenu(menu)
        tray.show()
        self.tray = tray
        self.tray_menu = menu

    def _on_tray_activated(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.restore_from_tray()

    def restore_from_tray(self):
        if self.mini is not None:
            self.mini.showNormal()
            self.mini.raise_()
            self.mini.activateWindow()
        else:
            self.restore_main()

    def restore_main(self):
        if self.mini is not None:
            self.mini.close()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit_application(self):
        self._force_quit = True
        self.close()

    def _build_device_menu(self):
        detected = tuple(getattr(self.runtime, "available_keyboards", ()))
        current = self.config.keyboard_device
        menu = create_menu(self)
        mark = lambda d: "✓ " if d == current else "   "
        menu.addAction(f"{mark(0)}设备 0（自动选择）", lambda: self._set_keyboard_device(0))
        if detected:
            for dev in detected:
                menu.addAction(
                    f"{mark(dev)}设备 {dev}（已连接键盘）",
                    lambda d=dev: self._set_keyboard_device(d),
                )
        else:
            empty_act = menu.addAction("   未检测到驱动键盘设备")
            empty_act.setEnabled(False)
        if current and current not in detected:
            menu.addAction(
                f"✓ 设备 {current}（未检测到）",
                lambda d=current: self._set_keyboard_device(d),
            )
        menu.addSeparator()
        menu.addAction("重新检测硬件设备", self._apply_backend)
        return menu

    def _show_device_menu(self):
        menu = self._build_device_menu()
        pos = self.device_button.rect().bottomLeft()
        menu.exec(self.device_button.mapToGlobal(pos))

    def _on_volume_changed(self, value: int):
        if value > 0:
            self._last_nonzero_volume = value
        self.volume_label.setText(f"{value}%")
        self._update_mute_visual(value)
        self.volume_timer.start()

    def _commit_volume(self):
        value = self.volume.value()
        if value != self.config.volume:
            self._command("set_options", volume=value)

    def _build_group_menu(self):
        menu = create_menu(self)
        menu.addAction("重命名分组…", self._rename_group)
        menu.addSeparator()
        add_danger_action(menu, "删除分组", self._remove_group)
        return menu

    def _show_group_menu(self):
        if self.pending_capture is not None:
            return
        pos = self.group_more_btn.rect().bottomLeft()
        self._build_group_menu().exec(self.group_more_btn.mapToGlobal(pos))

    def _add_group(self):
        if self.pending_capture is not None:
            return
        name, accepted = SheetDialog.prompt(self, "新建分组", "请输入新的分组名称")
        if accepted:
            self._command("add_group", name)

    def _rename_group(self):
        if self.pending_capture is not None:
            return
        expected = self.config
        name, accepted = SheetDialog.prompt(
            self,
            "重命名分组",
            "请输入新的分组名称",
            text=expected.group_labels[expected.active_set],
        )
        if accepted:
            self._command("rename_group", name, _expected_config=expected)

    def _remove_group(self):
        if self.pending_capture is not None:
            return
        if len(self.config.sets) == 1:
            self._show_notice("至少保留一个分组；可以删除组内所有按键。", "warning")
            return
        expected = self.config
        if SheetDialog.confirm(
            self,
            "删除分组？",
            f"将删除“{expected.group_labels[expected.active_set]}”及其中的全部按键配置。",
            confirm_text="删除",
            danger=True,
        ):
            self._command("remove_group", _expected_config=expected)

    def _add_key(self):
        if self.capture_target == ("add", None):
            self._cancel_capture()
            return
        expected = self.config
        self._capture(
            lambda binding: self._command("add_slot", binding, _expected_config=expected),
            target=("add", None),
            expected=expected,
        )

    def _capture_slot(self, index, expected=None):
        if self.capture_target == ("slot", index):
            self._cancel_capture()
            return
        expected = expected or self.config
        self._capture(
            lambda binding: self._command("set_slot", index, binding, _expected_config=expected),
            target=("slot", index),
            expected=expected,
        )

    def _capture_hotkey(self, name):
        if self.capture_target == ("hotkey", name):
            self._cancel_capture()
            return
        self._capture(
            lambda binding: self._command("set_hotkey", name, binding),
            target=("hotkey", name),
        )

    def _on_key_clicked(self, index: int):
        if self.capture_target == ("slot", index):
            self._cancel_capture()
            return
        if self.pending_capture is not None:
            return
        self._command("select", index)

    def _hotkey_menu(self, name, point):
        if self.pending_capture is not None:
            return
        menu = create_menu(self)
        menu.addAction("修改快捷键…", lambda: self._capture_hotkey(name))
        if getattr(self.config.hotkeys, name) is not None:
            menu.addSeparator()
            add_danger_action(menu, "清除快捷键", lambda: self._command("set_hotkey", name, None))
        menu.exec(self.hotkey_buttons[name].mapToGlobal(point))

    def _capture(self, callback, *, target, expected=None):
        """登记一次键位捕获回调并在原位显示录入反馈，支持再次点击取消。"""
        if self.pending_capture is not None:
            return
        focused = self.focusWidget()
        if focused is not None:
            focused.clearFocus()
        self.pending_capture = callback
        self.capture_target = target
        if not self._command("capture", _expected_config=expected or self.config):
            self.pending_capture = None
            self.capture_target = None
            return
        self._show_notice("请按下要绑定的按键（支持组合键/侧键/滚轮 · Esc 取消）", "info", persist=True)
        self._refresh_capture_state()

    def _cancel_capture(self):
        """用户点击 × 或再次点击录入控件时主动取消键位捕获。"""
        if self.pending_capture is None:
            return
        self.pending_capture = None
        self.capture_target = None
        self._hide_notice()
        self._command("cancel_capture")
        self._refresh_capture_state()

    def _refresh_capture_state(self):
        self.force_refresh = True
        if self.snapshot is not None:
            self._render(self.snapshot, self.rendered_backend, self.rendered_backend_note)

    def _key_menu(self, index, point):
        self._key_menu_at(index, self.cards[index].mapToGlobal(point))

    def _key_menu_at(self, index, global_point):
        """记录菜单打开时的配置，避免菜单操作误改随后切换到的分组。"""
        if self.pending_capture is not None:
            return
        expected = self.config
        menu = create_menu(self)
        menu.addAction("修改按键…", lambda: self._capture_slot(index, expected))
        menu.addAction(
            "禁用按键" if self.config.slots[index].enabled else "启用按键",
            lambda: self._command("toggle_slot", index, _expected_config=expected),
        )
        menu.addSeparator()
        add_danger_action(
            menu, "删除按键", lambda: self._command("remove_slot", index, _expected_config=expected)
        )
        menu.exec(global_point)

    def _render_keys(self, snapshot, unavailable):
        """按键数量变化时重建卡片，末尾常驻虚线 [ + ] 并支持原位录入高亮。"""
        slots = self.config.slots
        if self.card_count != len(slots):
            while self.key_grid.count():
                widget = self.key_grid.takeAt(0).widget()
                widget.hide()
                widget.deleteLater()
            self.cards = []
            self.card_count = len(slots)
            for index in range(len(slots)):
                key = KeyButton()
                key.clicked.connect(lambda checked=False, i=index: self._on_key_clicked(i))
                key.editRequested.connect(lambda i=index: self._capture_slot(i))
                key.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                key.customContextMenuRequested.connect(
                    lambda point, i=index: self._key_menu(i, point)
                )
                self.key_grid.addWidget(key, index // 4, index % 4)
                self.cards.append(key)
            add_tile = button("+", self._add_key, "add-key")
            add_tile.setFixedHeight(62)
            add_tile.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            add_tile.setToolTip("点击录入新按键")
            self.add_key_tile = add_tile
            pos = len(slots)
            self.key_grid.addWidget(add_tile, pos // 4, pos % 4)
            for column in range(4):
                self.key_grid.setColumnStretch(column, 1)
            for row_index in range(max(self.key_grid.rowCount(), (pos // 4) + 2)):
                self.key_grid.setRowStretch(row_index, 0)
            self.key_grid.setRowStretch((pos // 4) + 1, 1)

        held = set(snapshot.held_keys)
        capturing = self.pending_capture is not None
        for index, slot in enumerate(slots):
            selected = index == self.config.selected_slot
            active = (
                snapshot.running
                and snapshot.scope_allowed
                and not snapshot.ime_paused
                and not unavailable
            )
            sending = active and (slot.binding in held if self.config.hold_repeat else selected)
            suffix = (
                "已禁用"
                if not slot.enabled
                else "连发中"
                if sending
                else "当前选中"
                if selected
                else ""
            )
            slot_capturing = self.capture_target == ("slot", index)
            self.cards[index].set_state(
                slot.binding,
                selected or (active and slot.binding in held),
                slot.enabled,
                suffix,
                capturing=slot_capturing,
            )
            self.cards[index].setEnabled(slot_capturing or not capturing)

        if self.add_key_tile is not None:
            add_capturing = self.capture_target == ("add", None)
            self.add_key_tile.setText("请按键…\n点击取消" if add_capturing else "+")
            self.add_key_tile.setProperty("capturing", add_capturing)
            self.add_key_tile.setToolTip(
                "正在录入新按键：直接按下按键，点击此格或按 Esc 取消"
                if add_capturing
                else "点击添加新按键"
            )
            self.add_key_tile.setEnabled(add_capturing or not capturing)
            refresh_style(self.add_key_tile)

    def _sync_settings(self, previous, initial):
        """同步配置并阻断信号；数值、模式胶囊和滑动开关保持一致。"""
        for field, widget in (
            ("interval_ms", self.interval_entry),
            ("hold_ms", self.hold_entry),
        ):
            if (
                initial
                or self.force_refresh
                or getattr(previous, field) != getattr(self.config, field)
            ):
                with QSignalBlocker(widget):
                    widget.setValue(getattr(self.config, field))

        if initial or self.force_refresh or previous.volume != self.config.volume:
            if not self.volume.isSliderDown() and not self.volume_timer.isActive():
                with QSignalBlocker(self.volume):
                    self.volume.setValue(self.config.volume)
                self.volume_label.setText(f"{self.config.volume}%")
                if self.config.volume > 0:
                    self._last_nonzero_volume = self.config.volume
                self._update_mute_visual(self.config.volume)

        if initial or self.force_refresh or previous.keyboard_device != self.config.keyboard_device:
            self.device_button.setText(f"设备 {self.config.keyboard_device}")

        scope_hwnd = int(getattr(self.runtime, "scope_hwnd", 0))
        scope_key = (self.config.scope_name, self.config.scope_title, scope_hwnd)
        if initial or self.force_refresh or self._rendered_scope_key != scope_key:
            self._rendered_scope_key = scope_key
            self._rendered_scope_text = self._format_scope_display(
                self.config.scope_name, self.config.scope_title, scope_hwnd
            )
            if not self.scope_box.lineEdit().hasFocus() and not self.scope_box.view().isVisible():
                with QSignalBlocker(self.scope_box):
                    self.scope_box.setCurrentText(self._rendered_scope_text)

        if initial or self.force_refresh or previous.backend != self.config.backend:
            with QSignalBlocker(self.backend_box):
                self.backend_box.setCurrentIndex(
                    tuple(BACKENDS.values()).index(self.config.backend)
                )

        mode_key = (
            "hold_mode"
            if self.config.hold_mode
            else "hold_repeat"
            if self.config.hold_repeat
            else "auto"
        )
        self.mode_segment.set_current(mode_key)
        self.mode_desc.setText(MODE_TIPS[mode_key])
        capturing = self.pending_capture is not None
        self.mode_segment.setEnabled(not capturing)

        for name, sw in self.flags.items():
            with QSignalBlocker(sw):
                sw.setChecked(getattr(self.config, name))
            disabled_sync = name == "sync_mode" and self.config.hold_mode
            sw.setEnabled(not capturing and not disabled_sync)
            lbl = self.flag_labels.get(name)
            if lbl is not None and (bool(lbl.property("muted")) != disabled_sync):
                lbl.setProperty("muted", disabled_sync)
                lbl.setProperty("subtle", not disabled_sync)
                refresh_style(lbl)

        for name, key in self.hotkey_buttons.items():
            binding = getattr(self.config.hotkeys, name)
            hk_capturing = self.capture_target == ("hotkey", name)
            if hk_capturing:
                key.setText("按键中…")
                key.setToolTip("正在录入快捷键：直接按下新按键，再次点击或按 Esc 取消")
            else:
                full = binding.label if binding else "未设置"
                key.setText(key.fontMetrics().elidedText(full, Qt.TextElideMode.ElideRight, 76))
                key.setToolTip(full + "\n" + HOTKEY_HELP[name])
            key.setProperty("empty", binding is None and not hk_capturing)
            key.setProperty("capturing", hk_capturing)
            key.setEnabled(hk_capturing or not capturing)
            refresh_style(key)
            key.adjustSize()
            key.updateGeometry()

        for name, sw in self.hotkey_checks.items():
            binding = (
                self.config.hotkeys.switch_set
                if name == "switch_enabled"
                else self.config.hotkeys.reset_cycle
            )
            with QSignalBlocker(sw):
                sw.setChecked(getattr(self.config.hotkeys, name))
            sw.setEnabled(binding is not None and not capturing)

        self.force_refresh = False

    def _render(self, snapshot, backend, note):
        """将最新快照同步到已有控件，并更新小窗与循环编辑器。"""
        previous = self.config
        initial = self.snapshot is None
        if self.snapshot is not None and self.snapshot.running != snapshot.running:
            play_sound("on" if snapshot.running else "off", snapshot.config.volume)
        self.snapshot, self.config = snapshot, snapshot.config
        self.rendered_backend, self.rendered_backend_note = backend, note
        self.rendered_capture = self.pending_capture is not None
        self.rendered_capture_target = self.capture_target
        self._sync_settings(previous, initial)

        interception = "Interception" in backend
        unavailable = not (interception or "SendInput" in backend)
        detail = backend + ("\n" + note if note else "")
        if interception:
            self.driver_dot.set_color("#10b981")
            self.driver_title.setText("Interception 驱动模式")
        elif not unavailable:
            self.driver_dot.set_color("#3b82f6")
            self.driver_title.setText("SendInput 免驱模式")
        else:
            self.driver_dot.set_color("#f43f5e")
            self.driver_title.setText("输入后端不可用")
        self.driver_title.setToolTip(detail)
        self.driver_button.setVisible(not interception and not self.driver_installing)

        group = self.config.group_labels[self.config.active_set]
        group_state = (self.config.group_labels, self.config.active_set)
        if self.group_state != group_state:
            set_combo(self.group_box, self.config.group_labels, self.config.active_set)
            self.group_state = group_state
        self.group_box.setToolTip(group)
        capturing = self.pending_capture is not None
        self.group_box.setEnabled(not capturing)
        for action in self.group_buttons:
            action.setEnabled(not capturing)
        self.cycle_link.setEnabled(not capturing)

        key = (
            self.config.slots[self.config.selected_slot].binding.label
            if self.config.slots
            else "未添加按键"
        )
        if capturing:
            pill_text, pill_tone, pill_tip = "录入中", "capturing", "请按下要绑定的按键，再次点击目标或按 Esc 取消"
        elif unavailable:
            pill_text, pill_tone, pill_tip = "不可用", "error", detail
        elif snapshot.armed:
            pill_text, pill_tone, pill_tip = "等待按键", "warning", "等待物理按键触发连发"
        elif snapshot.running and not snapshot.scope_allowed:
            pill_text, pill_tone, pill_tip = "已暂停", "warning", "不在目标响应窗口，已暂停发送"
        elif snapshot.running and snapshot.ime_paused:
            pill_text, pill_tone, pill_tip = (
                "中文暂停",
                "warning",
                "检测到 Windows 中文输入法开启，已暂停发送；切回英文后自动恢复",
            )
        elif snapshot.running and self.config.hold_repeat and not snapshot.held_keys:
            pill_text, pill_tone, pill_tip = "按住就绪", "warning", "按住已配置按键即可连发"
        elif snapshot.running:
            pill_text, pill_tone, pill_tip = "连发中", "success", f"正在连发 · {key}"
        else:
            pill_text, pill_tone, pill_tip = "就绪", "ready", f"已就绪 · 当前按键：{key}"
        self.titlebar.status_pill.set_state(pill_text, pill_tone, pill_tip)

        toggle = self.config.hotkeys.toggle
        caption = toggle_caption(snapshot, self.config.hold_repeat, self.config.hold_mode)
        full_caption = caption + (f" ({toggle.label})" if toggle else "")
        self.toggle_button.setText(full_caption)
        self.toggle_button.setToolTip(full_caption)
        self.toggle_button.setProperty(
            "state", "armed" if snapshot.armed else "running" if snapshot.running else "idle"
        )
        refresh_style(self.toggle_button)

        can_start = (
            any(slot.enabled for slot in self.config.slots)
            and not unavailable
            and not capturing
        )
        self.toggle_button.setEnabled(snapshot.running or snapshot.armed or can_start)
        self.auxiliary_btn.setEnabled(
            self.config.hotkeys.auxiliary is not None
            and not unavailable
            and not capturing
        )
        self.stop_button.setEnabled(
            snapshot.running
            or snapshot.armed
            or snapshot.recording
            or bool(snapshot.auxiliary_remaining)
        )
        self._update_auxiliary(snapshot)

        if self.tray is not None:
            tray_active = snapshot.running or snapshot.armed
            self.tray.setIcon(make_tray_icon(tray_active))
            self.tray.setToolTip(f"键序 v{__version__} · {pill_text}")
            if self._tray_dot is not None:
                dot_color = (
                    "#f59e0b"
                    if pill_tone == "warning"
                    else "#e11d48"
                    if pill_tone == "error"
                    else "#2563eb"
                    if pill_tone == "capturing"
                    else "#10b981"
                )
                self._tray_dot.set_color(dot_color)
            if self._tray_status_lbl is not None:
                self._tray_status_lbl.setText(f"{pill_text} · {group}")
            if self._tray_toggle_act is not None:
                self._tray_toggle_act.setText(full_caption)
                self._tray_toggle_act.setEnabled(self.toggle_button.isEnabled())
            if self._tray_stop_act is not None:
                self._tray_stop_act.setEnabled(self.stop_button.isEnabled())

        scope = self.config.scope_name
        scope_hwnd = int(getattr(self.runtime, "scope_hwnd", 0))
        scope_alive = bool(getattr(self.runtime, "scope_target_alive", True))
        if self._picking_window:
            self.scope_dot.set_color("#2563eb")
            scope_tip = "正在等待点选目标窗口…"
        elif not scope:
            self.scope_dot.set_color("#94a3b8")
            scope_tip = "所有程序（全局生效，对任意前台窗口有效）"
        elif not scope_alive:
            self.scope_dot.set_color("#e11d48")
            scope_tip = f"已绑定的窗口（{self._rendered_scope_text}）未运行或已关闭，请重新选择或点选"
        elif snapshot.scope_allowed:
            self.scope_dot.set_color("#10b981")
            lock_mode = "精准单窗口锁定" if scope_hwnd else "进程匹配"
            scope_tip = f"{lock_mode}：{self._rendered_scope_text}（当前位于前台，连发已就绪）"
        else:
            self.scope_dot.set_color("#f59e0b")
            lock_mode = "精准单窗口锁定" if scope_hwnd else "进程匹配"
            scope_tip = f"{lock_mode}：{self._rendered_scope_text}（当前在后台，切回目标窗口后生效）"
        self.scope_dot.setToolTip(scope_tip)
        self.scope_box.setToolTip(scope_tip)
        self._rendered_scope_status = (scope_alive, scope_hwnd, self._picking_window)

        self._render_keys(snapshot, unavailable)
        if self.mini is not None:
            self.mini.render(snapshot)
        if self.cycle_dialog is not None:
            self.cycle_dialog.render(snapshot)

    def _update_auxiliary(self, snapshot):
        remaining = snapshot.auxiliary_remaining
        aux_key = self.config.hotkeys.auxiliary
        if remaining:
            text = f"辅助连发 · {remaining:.1f}s"
        else:
            text = f"辅助连发 ({aux_key.label})" if aux_key else "辅助连发"
        self.auxiliary_btn.setText(text)
        self.auxiliary_btn.setToolTip(
            "点击提前停止额外连发"
            if remaining
            else (f"触发额外连发快捷键 {aux_key.label}（最长 10 秒）" if aux_key else "请先在高级设置中配置额外按键连发")
        )
        if self.mini is not None:
            self.mini.auxiliary.setToolTip(text)

    def _needs_render(self, snapshot, backend, note):
        """判断可见状态是否变化；仅倒计时数值变化时使用局部更新。"""
        before = self.snapshot
        if before is None or self.force_refresh:
            return True
        return (
            self.rendered_capture != (self.pending_capture is not None)
            or self.rendered_capture_target != self.capture_target
            or self._rendered_scope_status
            != (
                bool(getattr(self.runtime, "scope_target_alive", True)),
                int(getattr(self.runtime, "scope_hwnd", 0)),
                self._picking_window,
            )
            or backend != self.rendered_backend
            or note != self.rendered_backend_note
            or any(
                getattr(before, field) != getattr(snapshot, field)
                for field in (
                    "config",
                    "status",
                    "scope_allowed",
                    "running",
                    "armed",
                    "recording",
                    "recorded_steps",
                    "held_keys",
                )
            )
            or bool(before.auxiliary_remaining) != bool(snapshot.auxiliary_remaining)
        )

    def _poll(self):
        """在 GUI 线程消费通知并取最新快照，状态未变化时只更新额外连发倒计时。"""
        if self.closed:
            return
        self._read_notifications()
        self._read_driver_events()
        latest = None
        while True:
            try:
                latest = self.runtime.snapshots.get_nowait()
            except queue.Empty:
                break
        if latest is not None:
            snapshot, backend, note = latest
            if self._needs_render(snapshot, backend, note):
                self._render(snapshot, backend, note)
            else:
                self.snapshot = snapshot
                self._update_auxiliary(snapshot)

    def _read_notifications(self):
        """处理运行线程的录入结果、错误和窗口列表，统一释放已结束的捕获回调。"""
        for _ in range(100):
            try:
                kind, value = self.runtime.notifications.get_nowait()
            except queue.Empty:
                break
            if kind == "captured":
                callback, self.pending_capture = self.pending_capture, None
                target, self.capture_target = self.capture_target, None
                if value is not None and callback is not None:
                    callback(value)
                duplicate_slot = value is not None and (
                    (target == ("add", None) and any(s.binding == value for s in self.config.slots))
                    or (
                        isinstance(target, tuple)
                        and len(target) == 2
                        and target[0] == "slot"
                        and any(
                            i != target[1] and s.binding == value
                            for i, s in enumerate(self.config.slots)
                        )
                    )
                )
                if duplicate_slot:
                    self._hide_notice()
                else:
                    self._show_notice(
                        "已取消录入" if value is None else f"已设置为：{value.label}",
                        "info" if value is None else "success",
                    )
                self._refresh_capture_state()
            elif kind == "capture_cancelled":
                self.pending_capture = None
                self.capture_target = None
                self._hide_notice()
                self._refresh_capture_state()
            elif kind == "windows":
                manual = self._manual_refresh_pending
                self._manual_refresh_pending = False
                self._populate_scope_box(value)
                if manual:
                    self._show_notice(f"已刷新，检测到 {len(self._window_items)} 个窗口", "info")
            elif kind == "window_picked":
                self._set_pick_state(False)
                if isinstance(value, WindowInfo):
                    display = self._format_scope_display(
                        value.process_name, value.title, value.hwnd
                    )
                    self._rendered_scope_key = (value.process_name, value.title, value.hwnd)
                    self._rendered_scope_text = display
                    with QSignalBlocker(self.scope_box):
                        self.scope_box.setCurrentText(display)
                    self._show_notice(f"已锁定窗口：{display}", "success")
                self.force_refresh = True
            elif kind == "pick_cancelled":
                self._set_pick_state(False)
                if value:
                    self._show_notice(value, "info")
                else:
                    self._hide_notice()
            elif kind == "admin_required":
                self.admin_button.show()
                self._show_notice(value, "warning", persist=True)
            else:
                if kind == "capture_timeout":
                    self.pending_capture = None
                    self.capture_target = None
                self.force_refresh = True
                self._show_notice(
                    value,
                    "success"
                    if kind == "reset_complete"
                    else "warning"
                    if kind == "capture_timeout"
                    else "error",
                )

    def _install_driver(self):
        """启动独立安装线程；未提权时先引导以管理员身份重启并自动续接安装。"""
        if self.driver_installing:
            return
        if not is_process_elevated():
            if SheetDialog.confirm(
                self,
                "需要管理员权限",
                "安装 Interception 驱动需要管理员权限。\n是否立即以管理员身份重启键序并自动安装驱动？",
                confirm_text="管理员重启并安装",
            ):
                self._relaunch_admin(extra_args=("--install-driver",))
            return
        self._command("stop")
        self.driver_installing = True
        self.driver_button.hide()
        self.driver_progress.setText("正在准备下载驱动…")
        self.driver_progress.show()

        def worker():
            try:
                install_driver(lambda text: self.driver_events.put(("progress", text)))
            except Exception as error:
                self.driver_events.put(("error", str(error)))
            else:
                self.driver_events.put(("done", "驱动安装完成，请重启电脑后再使用 Interception。"))

        threading.Thread(target=worker, name="driver-setup", daemon=True).start()

    def start_driver_install_if_elevated(self):
        """管理员重启携带 --install-driver 启动后自动接续驱动安装；未提权时忽略，避免循环重启。"""
        if is_process_elevated() and not self.driver_installing:
            self._install_driver()

    def _read_driver_events(self):
        """在 GUI 线程显示安装进度，收到完成或失败事件后给出清晰弹窗并恢复入口。"""
        while True:
            try:
                kind, text = self.driver_events.get_nowait()
            except queue.Empty:
                break
            if kind == "progress":
                self.driver_progress.setText(text)
                self.driver_progress.show()
            elif kind == "done":
                self.driver_installing = False
                self.driver_progress.hide()
                self.driver_button.setVisible("Interception" not in self.rendered_backend)
                self._show_notice("驱动安装完成，请重启电脑生效", "success", persist=True)
                SheetDialog.alert(self, "驱动安装完成", text)
            else:
                self.driver_installing = False
                self.driver_progress.hide()
                self.driver_button.setVisible("Interception" not in self.rendered_backend)
                self._show_notice("驱动安装未完成，请查看提示", "error")
                SheetDialog.alert(self, "驱动安装失败", text)

    def open_cycle(self):
        if self.cycle_dialog is None:
            self.cycle_dialog = CycleDialog(self)
        self.cycle_dialog.show()
        self.cycle_dialog.raise_()
        self.cycle_dialog.activateWindow()

    def open_mini(self):
        if self.snapshot is None:
            return
        if self.mini is None:
            self.mini = MiniWindow(self)
        self.mini.render(self.snapshot)
        self.mini.show()
        self.hide()

    def import_config(self):
        """读取并校验 JSON 后交给运行线程应用，由运行线程负责停止发送和保存。"""
        path, _ = QFileDialog.getOpenFileName(self, "导入配置", "", "JSON 配置 (*.json)")
        if not path:
            return
        try:
            config = from_dict(json.loads(Path(path).read_text(encoding="utf-8-sig")))
        except (OSError, ValueError, TypeError, KeyError) as error:
            SheetDialog.alert(self, "导入失败", str(error))
            return
        self._command("apply_config", config)

    def export_config(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "导出配置", "keyweave-config.json", "JSON 配置 (*.json)"
        )
        if not path:
            return
        try:
            Path(path).write_text(
                json.dumps(to_dict(self.config), ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except (OSError, ValueError) as error:
            SheetDialog.alert(self, "导出失败", str(error))
            return
        self._show_notice("配置已成功导出", "success")

    def _reset_settings(self):
        if not SheetDialog.confirm(
            self,
            "恢复默认设置？",
            "将清除自定义分组、按键、循环顺序与全局快捷键，恢复为初始默认配置。",
            confirm_text="恢复默认",
            danger=True,
        ):
            return
        self.pending_capture = None
        self.capture_target = None
        if self.cycle_dialog is not None:
            self.cycle_dialog.reject()
        self._command("reset")

    def _relaunch_admin(self, _checked: bool = False, *, extra_args: tuple[str, ...] = ()):
        """先触发 UAC 提权，确认放行后再关闭运行线程、释放单实例互斥锁并退出当前进程。"""
        if self.driver_installing:
            return
        if not relaunch_as_admin(("--relaunch", *extra_args)):
            self._show_notice("已取消管理员授权，程序将继续以普通权限运行", "warning")
            return
        try:
            if self.runtime.is_alive():
                self.runtime.close()
        except RuntimeError as error:
            self._show_notice(str(error), "error")
        if self._release_instance is not None:
            self._release_instance()
        self._force_quit = True
        self.closed = True
        self.timer.stop()
        self.toast_timer.stop()
        self.volume_timer.stop()
        if self.tray is not None:
            self.tray.hide()
        if self.mini is not None:
            self.mini.close()
        if self.cycle_dialog is not None:
            self.cycle_dialog.reject()
        QApplication.quit()

    def closeEvent(self, event):
        """默认关闭主窗时最小化到托盘；彻底退出时清理线程、托盘与附属窗口。"""
        if (
            not self._force_quit
            and self.config.close_to_tray
            and self.tray is not None
            and self.tray.isVisible()
        ):
            self.hide()
            if self.cycle_dialog is not None:
                self.cycle_dialog.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray.showMessage(
                    "键序",
                    "已最小化到系统托盘，右键托盘图标可彻底退出。",
                    make_tray_icon(self.snapshot.running if self.snapshot else False),
                    2500,
                )
            event.ignore()
            return
        if self.driver_installing:
            self._show_notice("正在安装驱动，请等待完成或取消管理员授权后再退出。", "warning")
            event.ignore()
            return
        try:
            if self.runtime.is_alive():
                self.runtime.close()
        except RuntimeError as error:
            self._show_notice(str(error), "error")
            event.ignore()
            return
        self.closed = True
        self.timer.stop()
        self.toast_timer.stop()
        self.volume_timer.stop()
        if self.tray is not None:
            self.tray.hide()
        if self.mini is not None:
            self.mini.close()
        if self.cycle_dialog is not None:
            self.cycle_dialog.reject()
        if self.runtime.shutdown_errors:
            SheetDialog.alert(self, "退出清理异常", "\n".join(self.runtime.shutdown_errors))
        event.accept()
        QApplication.quit()
