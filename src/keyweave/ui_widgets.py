"""Qt 共用样式和自定义组件：Apple 风格无边框顶栏、分段胶囊、滑动开关、滑块与按键槽位。"""

from . import __version__
from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QProxyStyle,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStyle,
    QStyleOptionSlider,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

STYLE = """
QWidget {
    color: #0f172a;
    font-size: 12px;
}
QWidget#window, QWidget#mini_window {
    background: #ffffff;
}
QFrame#titlebar {
    background: #ffffff;
    border-bottom: 1px solid #f1f5f9;
}
QFrame#driver_bar {
    background: #f8fafc;
    border-bottom: 1px solid #f1f5f9;
}
QFrame#driver_bar[notice="info"] {
    background: #eff6ff;
    border-bottom: 1px solid #93c5fd;
}
QFrame#driver_bar[notice="success"] {
    background: #ecfdf5;
    border-bottom: 1px solid #6ee7b7;
}
QFrame#driver_bar[notice="warning"] {
    background: #fffbeb;
    border-bottom: 1px solid #fcd34d;
}
QFrame#driver_bar[notice="error"] {
    background: #fff1f2;
    border-bottom: 1px solid #fda4af;
}
QFrame#tab_bar {
    background: #ffffff;
    border-bottom: 1px solid #f1f5f9;
}
QFrame#footer {
    background: #f8fafc;
    border-top: 1px solid #f1f5f9;
}
QFrame[divider="true"] {
    background: #f1f5f9;
    border: none;
    min-height: 1px;
    max-height: 1px;
}
QFrame[vdivider="true"] {
    background: #e2e8f0;
    border: none;
    min-width: 1px;
    max-width: 1px;
}
QFrame[fieldbox="true"] {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
}
QFrame[fieldbox="true"][focused="true"] {
    background: #ffffff;
    border-color: #2563eb;
}
QFrame[hkrow="true"] {
    background: transparent;
    border: none;
    border-radius: 6px;
}
QFrame[hkrow="true"]:hover {
    background: #f8fafc;
}
QFrame#segmented_track {
    background: #f1f5f9;
    border: none;
    border-radius: 8px;
}
QFrame#status_pill {
    border-radius: 10px;
    background: #ecfdf5;
    border: 1px solid #a7f3d0;
}
QFrame#status_pill[tone="success"] {
    background: #ecfdf5;
    border: 1px solid #6ee7b7;
}
QFrame#status_pill[tone="warning"] {
    background: #fffbeb;
    border: 1px solid #fde68a;
}
QFrame#status_pill[tone="error"] {
    background: #fff1f2;
    border: 1px solid #fecdd3;
}
QFrame#status_pill[tone="capturing"] {
    background: #eff6ff;
    border: 1px solid #93c5fd;
}
QFrame#toast {
    background: #eff6ff;
    border: 1.5px solid #3b82f6;
    border-radius: 10px;
}
QFrame#toast[tone="success"] {
    background: #ecfdf5;
    border: 1.5px solid #10b981;
}
QFrame#toast[tone="warning"] {
    background: #fffbeb;
    border: 1.5px solid #f59e0b;
}
QFrame#toast[tone="error"] {
    background: #fff1f2;
    border: 1.5px solid #f43f5e;
}
QLabel {
    background: transparent;
    border: none;
}
QLabel[muted="true"] {
    color: #94a3b8;
}
QLabel[caption="true"] {
    color: #94a3b8;
    font-size: 11px;
    font-weight: 600;
}
QLabel[subtle="true"] {
    color: #334155;
}
QLabel[heading="true"] {
    font-weight: 700;
    color: #1e293b;
}
QLabel[mono="true"] {
    font-family: "Consolas", "Courier New", monospace;
}
QLabel#brand {
    font-size: 13px;
    font-weight: 700;
    color: #0f172a;
}
QLabel#brand_en {
    font-size: 11px;
    color: #94a3b8;
    font-family: "Consolas", "Courier New", monospace;
}
QPushButton {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 7px;
    padding: 5px 10px;
    color: #334155;
    font-weight: 500;
}
QPushButton:hover {
    background: #f8fafc;
    border-color: #cbd5e1;
}
QPushButton:pressed {
    background: #f1f5f9;
}
QPushButton:disabled {
    color: #94a3b8;
    background: #f8fafc;
    border-color: #e2e8f0;
}
QPushButton[role="seg-btn"] {
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 0 8px;
    color: #64748b;
    font-size: 11px;
    font-weight: 500;
}
QPushButton[role="seg-btn"]:hover {
    color: #0f172a;
}
QPushButton[role="seg-btn"][active="true"] {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    color: #0f172a;
    font-weight: 700;
}
QPushButton[role="seg-btn"]:disabled {
    color: #94a3b8;
    background: transparent;
    border: none;
}
QPushButton[role="seg-btn"][active="true"]:disabled {
    background: #f8fafc;
    color: #94a3b8;
    border: 1px solid #e2e8f0;
}
QPushButton[role="link"] {
    background: transparent;
    border: none;
    border-radius: 4px;
    padding: 2px 3px;
    color: #2563eb;
    font-weight: 500;
}
QPushButton[role="link"]:hover {
    color: #1d4ed8;
    text-decoration: underline;
}
QPushButton[role="link"]:disabled {
    background: transparent;
    color: #94a3b8;
    text-decoration: none;
}
QPushButton[role="link-muted"] {
    background: transparent;
    border: none;
    border-radius: 4px;
    padding: 2px 3px;
    color: #64748b;
    font-weight: 500;
}
QPushButton[role="link-muted"]:hover {
    color: #0f172a;
}
QPushButton[role="link-muted"]:disabled {
    background: transparent;
    color: #cbd5e1;
}
QPushButton[role="link-danger"] {
    background: transparent;
    border: none;
    border-radius: 4px;
    padding: 2px 3px;
    color: #e11d48;
    font-weight: 500;
}
QPushButton[role="link-danger"]:hover {
    color: #be123c;
    text-decoration: underline;
}
QPushButton[role="link-danger"]:disabled {
    background: transparent;
    color: #fda4af;
    text-decoration: none;
}
QPushButton[role="ghost-action"] {
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 3px 6px;
    color: #475569;
    font-weight: 500;
}
QPushButton[role="ghost-action"]:hover {
    background: #f1f5f9;
    color: #0f172a;
}
QPushButton[role="ghost-action"]:disabled {
    background: transparent;
    color: #cbd5e1;
}
QPushButton[role="ghost-danger"] {
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 3px 6px;
    color: #e11d48;
    font-weight: 500;
}
QPushButton[role="ghost-danger"]:hover {
    background: #fff1f2;
    color: #be123c;
}
QPushButton[role="ghost-danger"]:disabled {
    background: transparent;
    color: #fda4af;
}
QPushButton[role="micro-pill"] {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 0 8px;
    color: #334155;
    font-size: 12px;
    font-weight: 500;
}
QPushButton[role="micro-pill"]:hover {
    background: #f1f5f9;
    border-color: #cbd5e1;
    color: #0f172a;
}
QPushButton[role="pip"] {
    background: transparent;
    border: none;
    border-radius: 5px;
    padding: 3px 7px;
    color: #64748b;
    font-weight: 500;
    font-size: 11px;
}
QPushButton[role="pip"]:hover {
    background: #f1f5f9;
    color: #2563eb;
}
QPushButton[role="tab"] {
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    padding: 7px 14px 6px 14px;
    color: #94a3b8;
    font-size: 12px;
    font-weight: 600;
}
QPushButton[role="tab"]:hover {
    color: #334155;
}
QPushButton[role="tab"]:checked {
    color: #2563eb;
    border-bottom: 2px solid #2563eb;
}
QPushButton[role="primary"] {
    background: #2563eb;
    color: #ffffff;
    border: none;
    border-radius: 9px;
    font-size: 12px;
    font-weight: 700;
    padding: 0 14px;
}
QPushButton[role="primary"]:hover {
    background: #1d4ed8;
}
QPushButton[role="primary"]:pressed {
    background: #1e40af;
}
QPushButton[role="primary"][state="running"] {
    background: #e11d48;
}
QPushButton[role="primary"][state="running"]:hover {
    background: #be123c;
}
QPushButton[role="primary"][state="armed"] {
    background: #d97706;
}
QPushButton[role="primary"][state="armed"]:hover {
    background: #b45309;
}
QPushButton[role="primary"]:disabled {
    background: #e2e8f0;
    color: #94a3b8;
}
QPushButton[role="stop"]:hover {
    background: #fff1f2;
    border-color: #fecdd3;
    color: #e11d48;
}
QPushButton[role="key"] {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    color: #0f172a;
    font-size: 17px;
    font-weight: 700;
    padding: 4px 3px;
    text-align: center;
}
QPushButton[role="key"]:hover {
    background: #f8fafc;
    border-color: #cbd5e1;
}
QPushButton[role="key"][compact="true"] {
    font-size: 11px;
    font-weight: 600;
}
QPushButton[role="key"][selected="true"] {
    background: #eff6ff;
    border: 2px solid #2563eb;
    color: #1d4ed8;
}
QPushButton[role="key"][capturing="true"] {
    background: #eff6ff;
    border: 2px dashed #2563eb;
    color: #1d4ed8;
}
QPushButton[role="key"][inactive="true"] {
    color: #94a3b8;
    background: #f8fafc;
    border: 1px solid #e2e8f0;
}
QPushButton[role="add-key"] {
    background: #ffffff;
    border: 1px dashed #cbd5e1;
    border-radius: 8px;
    color: #94a3b8;
    font-size: 18px;
    font-weight: 400;
    padding: 0;
}
QPushButton[role="add-key"]:hover {
    border-color: #2563eb;
    color: #2563eb;
    background: #f8fafc;
}
QPushButton[role="add-key"][capturing="true"] {
    background: #eff6ff;
    border: 2px dashed #2563eb;
    color: #1d4ed8;
    font-size: 11px;
    font-weight: 600;
}
QPushButton[role="add-key"]:disabled {
    background: #f8fafc;
    border-color: #e2e8f0;
    color: #cbd5e1;
}
QPushButton[role="keycap"] {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 5px;
    padding: 1px 8px;
    color: #2563eb;
    font-family: "Consolas", "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-weight: 700;
    font-size: 11px;
}
QPushButton[role="keycap"]:hover {
    border-color: #93c5fd;
    background: #eff6ff;
}
QPushButton[role="keycap"][empty="true"] {
    color: #94a3b8;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-weight: 500;
}
QPushButton[role="keycap"][capturing="true"] {
    background: #2563eb;
    border: 1px solid #2563eb;
    color: #ffffff;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-weight: 600;
}
QPushButton[role="accent"] {
    background: #eff6ff;
    border: 1px solid #93c5fd;
    color: #1d4ed8;
}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 3px 8px;
    color: #0f172a;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {
    border-color: #2563eb;
}
QSpinBox[borderless="true"] {
    background: transparent;
    border: none;
    padding: 0 2px;
    font-family: "Consolas", "Courier New", monospace;
    font-weight: 700;
    font-size: 12px;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 22px;
    border: none;
    background: transparent;
}
QComboBox::down-arrow {
    image: none;
    width: 0px;
    height: 0px;
}
QComboBox QAbstractItemView {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 3px;
    outline: 0;
    selection-background-color: #eff6ff;
    selection-color: #1d4ed8;
}
QScrollArea {
    background: transparent;
    border: none;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #cbd5e1;
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #94a3b8;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
}
QToolTip {
    background: #0f172a;
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 6px 8px;
    font-size: 11px;
}
QMenu {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 9px;
    padding: 5px;
}
QMenu::item {
    padding: 5px 12px;
    border-radius: 6px;
    color: #0f172a;
    font-size: 12px;
    min-width: 112px;
}
QMenu::item:selected {
    background: #f1f5f9;
    color: #0f172a;
}
QMenu::item:disabled {
    color: #94a3b8;
}
QMenu::separator {
    height: 1px;
    background: #f1f5f9;
    margin: 4px 6px;
}
QPushButton[role="icon-btn"] {
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 0;
}
QPushButton[role="icon-btn"]:hover {
    background: #f1f5f9;
}
QPushButton[role="act-icon"] {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 0;
}
QPushButton[role="act-icon"]:hover {
    background: #f8fafc;
    border-color: #cbd5e1;
}
QPushButton[role="act-icon"]:disabled {
    background: #f8fafc;
    border-color: #e2e8f0;
}
QPushButton[role="mute-btn"] {
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 0;
}
QPushButton[role="mute-btn"]:hover {
    background: #f1f5f9;
}
QPushButton[role="mute-btn"][muted="true"] {
    background: #fff1f2;
}
QPushButton[role="alpha-txt"] {
    background: transparent;
    border: none;
    border-radius: 5px;
    padding: 2px 5px;
    color: #94a3b8;
    font-family: "Consolas", "Courier New", monospace;
    font-size: 11px;
    font-weight: 600;
}
QPushButton[role="alpha-txt"]:hover {
    background: #f1f5f9;
    color: #0f172a;
}
QPushButton[role="mini-cap"] {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 7px;
    color: #0f172a;
    font-family: "Consolas", "Courier New", monospace;
    font-size: 12px;
    font-weight: 700;
    padding: 0 3px;
}
QPushButton[role="mini-cap"]:hover {
    background: #f8fafc;
    border-color: #cbd5e1;
}
QPushButton[role="mini-cap"][compact="true"] {
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 10px;
    font-weight: 600;
}
QPushButton[role="mini-cap"][selected="true"] {
    background: #eff6ff;
    border: 2px solid #2563eb;
    color: #1d4ed8;
}
QPushButton[role="mini-cap"][sending="true"] {
    background: #ecfdf5;
    border: 2px solid #10b981;
    color: #047857;
}
QPushButton[role="mini-cap"][inactive="true"] {
    background: #f8fafc;
    color: #94a3b8;
    border: 1px solid #e2e8f0;
}
QPushButton[role="menu-danger"] {
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 5px 12px;
    color: #e11d48;
    font-size: 12px;
    text-align: left;
}
QPushButton[role="menu-danger"]:hover {
    background: #fff1f2;
    color: #be123c;
}
QPushButton[role="sheet-cancel"] {
    background: #f1f5f9;
    border: none;
    border-radius: 8px;
    color: #334155;
    font-size: 12px;
    font-weight: 600;
}
QPushButton[role="sheet-cancel"]:hover {
    background: #e2e8f0;
}
QPushButton[role="sheet-blue"] {
    background: #2563eb;
    border: none;
    border-radius: 8px;
    color: #ffffff;
    font-size: 12px;
    font-weight: 600;
}
QPushButton[role="sheet-blue"]:hover {
    background: #1d4ed8;
}
QPushButton[role="sheet-rose"] {
    background: #e11d48;
    border: none;
    border-radius: 8px;
    color: #ffffff;
    font-size: 12px;
    font-weight: 600;
}
QPushButton[role="sheet-rose"]:hover {
    background: #be123c;
}
QFrame#sheet_card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
}
QFrame#rec_strip {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 7px;
}
QFrame#rec_strip[recording="true"] {
    background: #fff1f2;
    border-color: #fecdd3;
}
"""


class _CleanFusionStyle(QProxyStyle):
    """禁用 Qt Fusion 置灰文字自带的白色浮雕阴影，保持清晰锐利。"""

    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint in (QStyle.StyleHint.SH_EtchDisabledText, QStyle.StyleHint.SH_DitherDisabledText):
            return 0
        return super().styleHint(hint, option, widget, returnData)


def setup_qt(app: QApplication) -> None:
    """统一控件风格和中文字体；必须在 QApplication 创建后调用。"""
    app.setStyle(_CleanFusionStyle("Fusion"))
    families = set(QFontDatabase.families())
    family = next(
        (
            name
            for name in ("Microsoft YaHei UI", "PingFang SC", "Noto Sans CJK SC", "Segoe UI")
            if name in families
        ),
        app.font().family(),
    )
    app.setFont(QFont(family, 9))
    app.setApplicationName("KeyWeave")
    app.setOrganizationName("KeyWeave")


def refresh_style(widget: QWidget) -> None:
    """动态属性变化后重新应用样式，让属性选择器立即生效。"""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def make_icon(kind: str, color: str = "#64748b", size: int = 14) -> QIcon:
    """使用 QPainter 生成 2x 高分矢量图标，无需外部图标资源文件。"""
    scale = 2
    px = QPixmap(size * scale, size * scale)
    px.setDevicePixelRatio(scale)
    px.fill(Qt.GlobalColor.transparent)
    painter = QPainter(px)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(
        QColor(color),
        1.5,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if kind == "pip":
        painter.drawRoundedRect(QRectF(1.5, 2.5, 11.0, 9.0), 1.6, 1.6)
        painter.drawRoundedRect(QRectF(6.8, 6.2, 4.4, 3.6), 0.8, 0.8)
    elif kind == "import":
        painter.drawLine(QPointF(7.0, 2.0), QPointF(7.0, 9.2))
        painter.drawPolyline([QPointF(4.3, 6.6), QPointF(7.0, 9.3), QPointF(9.7, 6.6)])
        painter.drawPolyline([QPointF(2.2, 9.5), QPointF(2.2, 11.8), QPointF(11.8, 11.8), QPointF(11.8, 9.5)])
    elif kind == "export":
        painter.drawLine(QPointF(7.0, 9.3), QPointF(7.0, 2.1))
        painter.drawPolyline([QPointF(4.3, 4.8), QPointF(7.0, 2.1), QPointF(9.7, 4.8)])
        painter.drawPolyline([QPointF(2.2, 9.5), QPointF(2.2, 11.8), QPointF(11.8, 11.8), QPointF(11.8, 9.5)])
    elif kind == "reset":
        painter.drawArc(QRectF(2.6, 2.6, 8.8, 8.8), 160 * 16, -295 * 16)
        painter.drawPolyline([QPointF(2.1, 2.8), QPointF(2.4, 5.4), QPointF(5.0, 4.8)])
    elif kind == "refresh":
        painter.drawArc(QRectF(2.5, 2.5, 9.0, 9.0), 35 * 16, 285 * 16)
        painter.drawPolyline([QPointF(9.3, 2.3), QPointF(11.4, 3.4), QPointF(10.2, 5.4)])
    elif kind == "expand":
        painter.drawPolyline([QPointF(8.8, 2.5), QPointF(11.5, 2.5), QPointF(11.5, 5.2)])
        painter.drawPolyline([QPointF(5.2, 11.5), QPointF(2.5, 11.5), QPointF(2.5, 8.8)])
        painter.drawLine(QPointF(11.5, 2.5), QPointF(8.0, 6.0))
        painter.drawLine(QPointF(2.5, 11.5), QPointF(6.0, 8.0))
    elif kind == "vol_on":
        painter.drawPolygon([QPointF(2.5, 5.4), QPointF(5.2, 5.4), QPointF(8.2, 3.0), QPointF(8.2, 11.0), QPointF(5.2, 8.6), QPointF(2.5, 8.6)])
        painter.drawArc(QRectF(7.8, 4.4, 3.8, 5.2), -55 * 16, 110 * 16)
        painter.drawArc(QRectF(8.8, 2.8, 4.8, 8.4), -55 * 16, 110 * 16)
    elif kind == "vol_mute":
        painter.drawPolygon([QPointF(2.5, 5.4), QPointF(5.2, 5.4), QPointF(8.2, 3.0), QPointF(8.2, 11.0), QPointF(5.2, 8.6), QPointF(2.5, 8.6)])
        painter.drawLine(QPointF(10.0, 5.2), QPointF(12.6, 8.8))
        painter.drawLine(QPointF(12.6, 5.2), QPointF(10.0, 8.8))
    elif kind == "plus":
        painter.drawLine(QPointF(7.0, 2.8), QPointF(7.0, 11.2))
        painter.drawLine(QPointF(2.8, 7.0), QPointF(11.2, 7.0))
    elif kind == "more":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        for cx in (3.2, 7.0, 10.8):
            painter.drawEllipse(QPointF(cx, 7.0), 1.1, 1.1)
    elif kind == "crosshair":
        painter.drawEllipse(QPointF(7.0, 7.0), 4.0, 4.0)
        painter.drawLine(QPointF(7.0, 1.5), QPointF(7.0, 3.6))
        painter.drawLine(QPointF(7.0, 10.4), QPointF(7.0, 12.5))
        painter.drawLine(QPointF(1.5, 7.0), QPointF(3.6, 7.0))
        painter.drawLine(QPointF(10.4, 7.0), QPointF(12.5, 7.0))
    painter.end()
    return QIcon(px)


def make_tray_icon(active: bool = False) -> QIcon:
    """生成系统托盘矢量图标；运行/按住就绪时右下角显示翠绿状态角标。"""
    scale, size = 2, 18
    px = QPixmap(size * scale, size * scale)
    px.setDevicePixelRatio(scale)
    px.fill(Qt.GlobalColor.transparent)
    painter = QPainter(px)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#2563eb"))
    painter.drawRoundedRect(QRectF(1.5, 1.5, 15.0, 15.0), 4.0, 4.0)

    pen = QPen(
        QColor("#ffffff"),
        1.7,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawLine(QPointF(6.0, 5.0), QPointF(6.0, 13.0))
    painter.drawLine(QPointF(6.0, 9.0), QPointF(11.5, 5.0))
    painter.drawLine(QPointF(8.0, 7.6), QPointF(11.8, 13.0))

    if active:
        painter.setPen(QPen(QColor("#ffffff"), 1.5))
        painter.setBrush(QColor("#10b981"))
        painter.drawEllipse(QRectF(11.2, 11.2, 5.8, 5.8))
    painter.end()
    return QIcon(px)


def label(text="", *, muted=False, caption=False, subtle=False, heading=False, mono=False):
    widget = QLabel(text)
    if muted:
        widget.setProperty("muted", True)
    if caption:
        widget.setProperty("caption", True)
    if subtle:
        widget.setProperty("subtle", True)
    if heading:
        widget.setProperty("heading", True)
    if mono:
        widget.setProperty("mono", True)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    return widget


def button(text, command=None, role=None, icon=None):
    widget = QPushButton(text)
    widget.setAutoDefault(False)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if role:
        widget.setProperty("role", role)
    if icon is not None:
        widget.setIcon(icon)
        widget.setIconSize(QSize(13, 13))
    if command:
        widget.clicked.connect(command)
    return widget


def divider():
    line = QFrame()
    line.setProperty("divider", True)
    return line


def vdivider(height: int = 12):
    line = QFrame()
    line.setProperty("vdivider", True)
    line.setFixedHeight(height)
    return line


def create_menu(parent=None) -> QMenu:
    """创建统一纯白圆角弹出菜单（无系统黑边阴影）。"""
    menu = QMenu(parent)
    menu.setStyleSheet(STYLE)
    menu.setWindowFlags(
        menu.windowFlags()
        | Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.NoDropShadowWindowHint
    )
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    return menu


def add_danger_action(menu: QMenu, text: str, callback) -> QWidgetAction:
    """向菜单添加玫瑰红危险操作项，点击后自动关闭菜单并触发回调。"""
    action = QWidgetAction(menu)
    btn = button(text, role="menu-danger")
    btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def _trigger():
        menu.close()
        callback()

    btn.clicked.connect(_trigger)
    action.setDefaultWidget(btn)
    menu.addAction(action)
    return action


def add_status_header(menu: QMenu, text: str, dot_color: str = "#10b981"):
    """为托盘右键菜单添加只读状态首行。"""
    box = QWidget(menu)
    layout = QHBoxLayout(box)
    layout.setContentsMargins(12, 5, 12, 5)
    layout.setSpacing(6)
    dot = DotIndicator(6, dot_color, box)
    lbl = label(text, subtle=True)
    lbl.setStyleSheet("font-size: 11px; font-weight: 600; color: #64748b;")
    layout.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
    layout.addWidget(lbl, 1, Qt.AlignmentFlag.AlignVCenter)
    action = QWidgetAction(menu)
    action.setDefaultWidget(box)
    menu.addAction(action)
    return action, dot, lbl


class DotIndicator(QWidget):
    """抗锯齿状态圆点。"""

    def __init__(self, diameter: int = 8, color: str = "#10b981", parent=None):
        super().__init__(parent)
        self._diameter = diameter
        self._color = QColor(color)
        self.setFixedSize(diameter, diameter)

    def set_color(self, color: str) -> None:
        if self._color.name().lower() == color.lower():
            return
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._color)
        painter.drawEllipse(QRectF(0.5, 0.5, self._diameter - 1.0, self._diameter - 1.0))


class StatusPill(QFrame):
    """标题栏左侧圆角状态胶囊（圆点 + 状态文本）。"""

    _COLORS = {
        "ready": ("#10b981", "#047857", "ready"),
        "success": ("#10b981", "#047857", "success"),
        "warning": ("#f59e0b", "#b45309", "warning"),
        "error": ("#f43f5e", "#be123c", "error"),
        "capturing": ("#2563eb", "#1d4ed8", "capturing"),
    }

    def __init__(self, text: str = "就绪", parent=None):
        super().__init__(parent)
        self.setObjectName("status_pill")
        self.setFixedHeight(20)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(7, 0, 8, 0)
        layout.setSpacing(5)
        self.dot = DotIndicator(6, "#10b981", self)
        self.text_label = QLabel(text, self)
        self.text_label.setTextFormat(Qt.TextFormat.PlainText)
        self.text_label.setStyleSheet("font-size: 11px; font-weight: 600; color: #047857;")
        layout.addWidget(self.dot, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.text_label, 0, Qt.AlignmentFlag.AlignVCenter)
        self._state = None

    def set_state(self, text: str, tone: str = "ready", tooltip: str = "") -> None:
        state = (text, tone, tooltip)
        if self._state == state:
            return
        self._state = state
        dot_color, text_color, prop_tone = self._COLORS.get(tone, self._COLORS["ready"])
        self.dot.set_color(dot_color)
        self.text_label.setText(text)
        self.text_label.setStyleSheet(f"font-size: 11px; font-weight: 600; color: {text_color};")
        self.setToolTip(tooltip or text)
        self.setProperty("tone", prop_tone)
        refresh_style(self)


class TrafficLightControls(QWidget):
    """纯净 Apple 风格交通灯圆点（11px 直径、无悬停字符，支持仅关闭模式）。"""

    minimizeClicked = Signal()
    closeClicked = Signal()

    def __init__(self, parent=None, *, show_minimize: bool = True):
        super().__init__(parent)
        self._show_minimize = show_minimize
        self.setFixedSize(33 if show_minimize else 15, 20)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover_target = None
        self._pressed = None
        if show_minimize:
            self._yellow_rect = QRectF(2.0, 4.5, 11.0, 11.0)
            self._red_rect = QRectF(20.0, 4.5, 11.0, 11.0)
        else:
            self._yellow_rect = QRectF()
            self._red_rect = QRectF(2.0, 4.5, 11.0, 11.0)

    def _hit(self, pos: QPointF):
        if self._show_minimize and self._yellow_rect.adjusted(-2, -2, 2, 2).contains(pos):
            return "minimize"
        if self._red_rect.adjusted(-2, -2, 2, 2).contains(pos):
            return "close"
        return None

    def leaveEvent(self, event):
        self._hover_target = None
        self._pressed = None
        self.setToolTip("")
        self.update()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        target = self._hit(event.position())
        if target != self._hover_target:
            self._hover_target = target
            self.update()
        self.setToolTip("最小化" if target == "minimize" else "关闭" if target == "close" else "")
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = self._hit(event.position())
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            target = self._hit(event.position())
            pressed, self._pressed = self._pressed, None
            self.update()
            if target and target == pressed:
                if target == "minimize":
                    self.minimizeClicked.emit()
                elif target == "close":
                    self.closeClicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        edge = QPen(QColor(15, 23, 42, 34), 0.6)

        if self._show_minimize:
            y_color = (
                "#d39515"
                if self._pressed == "minimize"
                else "#e5a61d"
                if self._hover_target == "minimize"
                else "#febc2e"
            )
            painter.setPen(edge)
            painter.setBrush(QColor(y_color))
            painter.drawEllipse(self._yellow_rect)

        r_color = (
            "#cf3f37"
            if self._pressed == "close"
            else "#e64c44"
            if self._hover_target == "close"
            else "#ff5f57"
        )
        painter.setPen(edge)
        painter.setBrush(QColor(r_color))
        painter.drawEllipse(self._red_rect)


class TitleBar(QFrame):
    """自定义紧凑 36px 无边框顶栏，支持左键拖拽移动窗口，禁用双击最大化。"""

    miniRequested = Signal()
    minimizeRequested = Signal()
    closeRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("titlebar")
        self.setFixedHeight(36)
        self._drag_offset: QPoint | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 14, 0)
        layout.setSpacing(8)

        brand = label("键序")
        brand.setObjectName("brand")
        layout.addWidget(brand)

        version_lbl = label(f"v{__version__}", muted=True, mono=True)
        version_lbl.setObjectName("version_tag")
        version_lbl.setStyleSheet("font-size: 11px; color: #94a3b8; margin-top: 2px;")
        layout.addWidget(version_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self.status_pill = StatusPill("就绪", self)
        layout.addWidget(self.status_pill, 0, Qt.AlignmentFlag.AlignVCenter)

        layout.addStretch(1)

        self.mini_btn = button("", self.miniRequested.emit, "icon-btn", icon=make_icon("pip", "#64748b", 14))
        self.mini_btn.setFixedSize(24, 24)
        self.mini_btn.setIconSize(QSize(14, 14))
        self.mini_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mini_btn.setToolTip("置顶小窗")
        layout.addWidget(self.mini_btn)

        layout.addWidget(vdivider(12))

        self.controls = TrafficLightControls(self)
        self.controls.minimizeClicked.connect(self.minimizeRequested.emit)
        self.controls.closeClicked.connect(self.closeRequested.emit)
        layout.addWidget(self.controls)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            win = self.window()
            handle = win.windowHandle()
            if handle is not None and handle.startSystemMove():
                event.accept()
                return
            self._drag_offset = event.globalPosition().toPoint() - win.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        event.accept()


class SegmentedControl(QFrame):
    """Apple 风格三段式胶囊切换器。"""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self.setObjectName("segmented_track")
        self.setFixedHeight(30)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        self._buttons: dict[str, QPushButton] = {}
        self._current = options[0][0]
        for key, text in options:
            btn = button(text, lambda checked=False, k=key: self._select(k), "seg-btn")
            btn.setFixedHeight(24)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            layout.addWidget(btn, 1)
            self._buttons[key] = btn
        self.set_current(self._current)

    def current(self) -> str:
        return self._current

    def set_current(self, key: str) -> None:
        if key not in self._buttons:
            return
        self._current = key
        for item_key, btn in self._buttons.items():
            btn.setProperty("active", item_key == key)
            refresh_style(btn)

    def _select(self, key: str) -> None:
        if key == self._current:
            return
        self.set_current(key)
        self.changed.emit(key)


class ToggleSwitch(QAbstractButton):
    """Apple iOS/macOS 风格抗锯齿胶囊滑动开关。"""

    def __init__(self, parent=None, *, mini: bool = False):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mini = mini
        self.setFixedSize(22 if mini else 28, 13 if mini else 16)

    def sizeHint(self) -> QSize:
        return self.size()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        checked = self.isChecked()
        enabled = self.isEnabled()

        if not enabled:
            track = QColor("#93c5fd" if checked else "#e2e8f0")
        elif checked:
            track = QColor("#1d4ed8" if self.underMouse() else "#2563eb")
        else:
            track = QColor("#94a3b8" if self.underMouse() else "#cbd5e1")

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0.0, 0.0, w, h), h / 2.0, h / 2.0)

        margin = 1.5 if self._mini else 2.0
        knob = h - margin * 2.0
        kx = (w - margin - knob) if checked else margin
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QRectF(kx, margin, knob, knob))


class AppleSlider(QSlider):
    """Apple 风格极简蓝轨滑块，拖拽顺滑并拦截滚轮事件。"""

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setFixedHeight(20)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def wheelEvent(self, event):
        super().wheelEvent(event)
        event.accept()

    def _handle_x(self) -> float:
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        span = max(1, self.maximum() - self.minimum())
        ratio = (self.value() - self.minimum()) / span
        usable = max(1.0, self.width() - 16.0)
        return 8.0 + ratio * usable

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().x()
            usable = max(1.0, self.width() - 16.0)
            ratio = min(1.0, max(0.0, (pos - 8.0) / usable))
            value = round(self.minimum() + ratio * (self.maximum() - self.minimum()))
            self.setValue(value)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            pos = event.position().x()
            usable = max(1.0, self.width() - 16.0)
            ratio = min(1.0, max(0.0, (pos - 8.0) / usable))
            value = round(self.minimum() + ratio * (self.maximum() - self.minimum()))
            self.setValue(value)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cy = self.height() / 2.0
        left_x = 7.0
        right_x = self.width() - 7.0
        hx = self._handle_x()
        enabled = self.isEnabled()

        # 背景灰轨
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e2e8f0"))
        painter.drawRoundedRect(QRectF(left_x, cy - 2.0, right_x - left_x, 4.0), 2.0, 2.0)

        # 已填充蓝轨
        if hx > left_x:
            painter.setBrush(QColor("#2563eb" if enabled else "#93c5fd"))
            painter.drawRoundedRect(QRectF(left_x, cy - 2.0, hx - left_x, 4.0), 2.0, 2.0)

        # 白色圆形滑块
        painter.setPen(QPen(QColor("#cbd5e1" if enabled else "#e2e8f0"), 1.2))
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QRectF(hx - 7.0, cy - 7.0, 14.0, 14.0))


class SpinBox(QSpinBox):
    """隐藏上下小箭头，支持直接输入与滚轮微调（不向父滚动区传播）。"""

    def __init__(self, parent=None, *, arrowless: bool = True):
        super().__init__(parent)
        if arrowless:
            self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)

    def wheelEvent(self, event):
        super().wheelEvent(event)
        event.accept()


class InlineNumberField(QFrame):
    """单层浅底数字输入容器（标签 + 无框等宽输入框 + 单位），彻底消除盒中套盒。"""

    def __init__(self, caption: str, minimum: int, maximum: int, suffix: str = "ms", parent=None):
        super().__init__(parent)
        self.setProperty("fieldbox", True)
        self.setFixedHeight(38)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(6)
        layout.addWidget(label(caption, subtle=True))
        layout.addStretch(1)

        self.spin = SpinBox(arrowless=True)
        self.spin.setProperty("borderless", True)
        self.spin.setRange(minimum, maximum)
        self.spin.setFixedSize(56, 26)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.spin.setKeyboardTracking(False)
        self.spin.installEventFilter(self)
        layout.addWidget(self.spin)

        if suffix:
            layout.addWidget(label(suffix, muted=True, mono=True))

    def eventFilter(self, watched, event):
        if watched is self.spin:
            if event.type() == QEvent.Type.FocusIn:
                self.setProperty("focused", True)
                refresh_style(self)
            elif event.type() == QEvent.Type.FocusOut:
                self.setProperty("focused", False)
                refresh_style(self)
        return super().eventFilter(watched, event)


class ComboBox(QComboBox):
    """白底扁平下拉框，带自定义简洁尖角箭头，支持展开前通知并拦截滚轮事件。"""

    popupAboutToShow = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumContentsLength(6)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def showPopup(self):
        self.popupAboutToShow.emit()
        if self.count() > 0:
            self.view().setMinimumWidth(max(self.width(), 340))
        super().showPopup()

    def wheelEvent(self, event):
        super().wheelEvent(event)
        event.accept()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(
            QColor("#64748b" if self.isEnabled() else "#cbd5e1"),
            1.5,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setPen(pen)
        cx = self.width() - 12.0
        cy = self.height() / 2.0 + 0.5
        painter.drawPolyline([QPointF(cx - 3.5, cy - 1.8), QPointF(cx, cy + 1.8), QPointF(cx + 3.5, cy - 1.8)])


class ElidedLabel(QLabel):
    """按可用宽度省略文本，悬浮提示始终显示完整内容。"""

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.full_text = text
        self.setMinimumWidth(20)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.set_full_text(text)

    def sizeHint(self):
        return QSize(
            min(self.maximumWidth(), self.fontMetrics().horizontalAdvance(self.full_text) + 12),
            super().sizeHint().height(),
        )

    def set_full_text(self, text):
        self.full_text = text
        self.setToolTip(text)
        self._fit()
        self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        self.setText(
            self.fontMetrics().elidedText(
                self.full_text, Qt.TextElideMode.ElideRight, max(20, self.width() - 8)
            )
        )


class KeyButton(QPushButton):
    """展示键位、选中态及原位改键录入态，双击通过 editRequested 请求录入。"""

    editRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("role", "key")
        self.setMinimumWidth(60)
        self.setFixedHeight(62)
        self.setAutoDefault(False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._key_text = ""
        self._sub_text = ""
        self._compact = False
        self._selected = False
        self._inactive = False
        self._capturing = False
        self._state = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self._capturing:
            self.editRequested.emit()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def set_state(self, binding, selected: bool, enabled: bool, suffix: str = "", *, capturing: bool = False):
        """按组合键长度排版，并将状态副标题绘制为更克制的小字号。"""
        if capturing:
            key_text = "按下新键…"
            sub_text = "点击或 Esc 取消"
            compact = True
        else:
            full = binding.label
            font = QFont(self.font())
            font.setPixelSize(17)
            compact = QFontMetrics(font).horizontalAdvance(full) > 74
            font.setPixelSize(11 if compact else 17)
            metrics = QFontMetrics(font)
            parts, line = [], ""
            for part in full.split("+"):
                candidate = f"{line}+{part}" if line else part
                if line and metrics.horizontalAdvance(candidate + "+") > 74:
                    parts.append(line + "+")
                    line = part
                else:
                    line = candidate
            parts.append(line)
            key_text = "\n".join(parts) if compact else full
            sub_text = suffix

        state = (key_text, sub_text, selected, enabled, compact, capturing)
        if self._state == state:
            return
        self._state = state
        self._key_text = key_text
        self._sub_text = sub_text
        self._compact = compact
        self._selected = selected
        self._inactive = not enabled
        self._capturing = capturing
        self.setText("")
        self.setToolTip(
            "正在录入新按键：直接按下按键，点击此卡或按 Esc 取消"
            if capturing
            else (binding.label + (f" · {suffix}" if suffix else ""))
        )
        self.setProperty("selected", selected and not capturing)
        self.setProperty("capturing", capturing)
        self.setProperty("inactive", not enabled and not capturing)
        self.setProperty("compact", compact)
        refresh_style(self)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self._capturing:
            main_color = QColor("#1d4ed8")
            sub_color = QColor("#3b82f6")
        elif self._inactive:
            main_color = QColor("#94a3b8")
            sub_color = QColor("#94a3b8")
        elif self._selected:
            main_color = QColor("#1d4ed8")
            sub_color = QColor("#2563eb")
        else:
            main_color = QColor("#0f172a")
            sub_color = QColor("#64748b")

        key_font = QFont("Consolas" if self._key_text.isascii() else self.font().family())
        key_font.setPixelSize(12 if self._compact else 18)
        key_font.setWeight(
            QFont.Weight.Bold if (self._selected or self._capturing) else QFont.Weight.DemiBold
        )

        if self._sub_text:
            painter.setFont(key_font)
            painter.setPen(main_color)
            main_rect = QRectF(4, 7, self.width() - 8, self.height() - 25)
            painter.drawText(main_rect, Qt.AlignmentFlag.AlignCenter, self._key_text)

            sub_font = QFont(self.font().family())
            sub_font.setPixelSize(10)
            sub_font.setWeight(QFont.Weight.Medium)
            painter.setFont(sub_font)
            painter.setPen(sub_color)
            sub_rect = QRectF(4, self.height() - 21, self.width() - 8, 15)
            painter.drawText(sub_rect, Qt.AlignmentFlag.AlignCenter, self._sub_text)
        else:
            painter.setFont(key_font)
            painter.setPen(main_color)
            painter.drawText(self.rect().adjusted(4, 4, -4, -4), Qt.AlignmentFlag.AlignCenter, self._key_text)


class FloatingToast(QFrame):
    """醒目浮动提示条，紧贴工作区顶部显示录入引导或状态反馈；点击关闭发出 dismissed 信号。"""

    dismissed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("toast")
        self.hide()
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(15, 23, 42, 34))
        self.setGraphicsEffect(shadow)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 8, 8)
        layout.setSpacing(8)
        self.dot = DotIndicator(7, "#2563eb", self)
        layout.addWidget(self.dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self.text_label = QLabel(self)
        self.text_label.setTextFormat(Qt.TextFormat.PlainText)
        self.text_label.setWordWrap(True)
        self.text_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.text_label, 1)
        self.close_btn = button("×", self._on_close, "link-muted")
        self.close_btn.setFixedSize(18, 18)
        self.close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.close_btn)

    def _on_close(self):
        self.hide()
        self.dismissed.emit()

    def show_message(self, text: str, tone: str = "info") -> None:
        if not text:
            self.hide()
            return
        palette = {
            "info": ("#2563eb", "#1e40af"),
            "success": ("#10b981", "#065f46"),
            "warning": ("#f59e0b", "#92400e"),
            "error": ("#e11d48", "#9f1239"),
        }
        dot_color, text_color = palette.get(tone, palette["info"])
        self.dot.set_color(dot_color)
        self.text_label.setText(text)
        self.text_label.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {text_color};")
        self.setProperty("tone", tone)
        refresh_style(self)
        self.show()
        self.raise_()


class SheetDialog(QDialog):
    """macOS 原生居中 Sheet 风格无边框轻量弹窗（256px 宽，纯白大圆角一体卡片）。"""

    def __init__(
        self,
        parent,
        title: str,
        message: str = "",
        *,
        input_text: str | None = None,
        confirm_text: str = "确定",
        cancel_text: str | None = "取消",
        danger: bool = False,
    ):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(STYLE)
        self.setModal(True)
        self._drag_offset: QPoint | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)

        card = QFrame(self)
        card.setObjectName("sheet_card")
        card.setFixedWidth(256)
        outer.addWidget(card)

        body = QVBoxLayout(card)
        body.setContentsMargins(18, 20, 18, 16)
        body.setSpacing(8)

        title_lbl = QLabel(title, card)
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_lbl.setWordWrap(True)
        title_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #0f172a;")
        body.addWidget(title_lbl)

        if message:
            desc_lbl = QLabel(message, card)
            desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            desc_lbl.setWordWrap(True)
            desc_lbl.setStyleSheet("font-size: 11px; color: #64748b;")
            body.addWidget(desc_lbl)

        self.line_edit: QLineEdit | None = None
        if input_text is not None:
            edit = QLineEdit(input_text, card)
            edit.setFixedHeight(32)
            edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
            edit.setStyleSheet(
                "background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 0 10px; font-size: 12px;"
            )
            edit.returnPressed.connect(self.accept)
            edit.selectAll()
            body.addSpacing(2)
            body.addWidget(edit)
            self.line_edit = edit

        body.addSpacing(6)
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(8)

        if cancel_text is not None:
            cancel_btn = button(cancel_text, self.reject, "sheet-cancel")
            cancel_btn.setFixedHeight(32)
            cancel_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            actions.addWidget(cancel_btn, 1)

        ok_btn = button(confirm_text, self.accept, "sheet-rose" if danger else "sheet-blue")
        ok_btn.setFixedHeight(32)
        ok_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        actions.addWidget(ok_btn, 1)
        body.addLayout(actions)

        self.adjustSize()
        if self.line_edit is not None:
            self.line_edit.setFocus()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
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

    @classmethod
    def confirm(
        cls,
        parent,
        title: str,
        message: str,
        *,
        confirm_text: str = "确定",
        cancel_text: str = "取消",
        danger: bool = False,
    ) -> bool:
        dialog = cls(
            parent,
            title,
            message,
            confirm_text=confirm_text,
            cancel_text=cancel_text,
            danger=danger,
        )
        return dialog.exec() == QDialog.DialogCode.Accepted

    @classmethod
    def prompt(
        cls,
        parent,
        title: str,
        message: str = "",
        *,
        text: str = "",
        confirm_text: str = "确定",
        cancel_text: str = "取消",
    ) -> tuple[str, bool]:
        dialog = cls(
            parent,
            title,
            message,
            input_text=text,
            confirm_text=confirm_text,
            cancel_text=cancel_text,
        )
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        value = dialog.line_edit.text() if dialog.line_edit is not None else ""
        return value, accepted

    @classmethod
    def alert(cls, parent, title: str, message: str, *, confirm_text: str = "知道了") -> None:
        dialog = cls(parent, title, message, confirm_text=confirm_text, cancel_text=None)
        dialog.exec()
