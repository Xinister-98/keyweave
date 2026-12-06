"""程序入口：读取配置、初始化 Qt，并管理输入线程的启动与退出。"""

import argparse
import logging
import sys
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from .config import ConfigStore, config_path
from .driver_setup import cached_dll
from .models import AppConfig
from .runtime import Runtime
from .ui import Application
from .ui_widgets import SheetDialog, setup_qt
from .windows import WinAPI

_SINGLE_INSTANCE_SERVER = "KeyWeave-SingleInstance"


def _wake_existing_instance() -> bool:
    """尝试通过本地套接字通知已运行的键序实例唤出窗口。"""
    socket = QLocalSocket()
    socket.connectToServer(_SINGLE_INSTANCE_SERVER)
    if not socket.waitForConnected(400):
        return False
    socket.write(b"activate")
    socket.waitForBytesWritten(300)
    socket.disconnectFromServer()
    return True


def _acquire_with_retry(instance_api: WinAPI, wait_seconds: float) -> bool:
    """获取单实例互斥锁；提权重启交接期允许短时等待旧进程退出释放锁。"""
    deadline = time.monotonic() + max(0.0, wait_seconds)
    while True:
        try:
            instance_api.acquire_instance()
            return True
        except RuntimeError:
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.08)


def main(argv=None) -> int:
    """解析启动参数并进入 Qt 事件循环；配置损坏时改用恢复文件保存。"""
    parser = argparse.ArgumentParser(description="键序 · KeyWeave")
    parser.add_argument("--config", type=Path, help="使用指定的本地 SQLite 数据库")
    parser.add_argument("--backend", choices=("auto", "sendinput", "interception"))
    parser.add_argument("--driver-dll", type=Path, help="明确指定现有的x64 interception.dll")
    parser.add_argument("--install-driver", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--relaunch", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        parser.error("键序仅支持 Windows")
    path = args.config or config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=path.with_name("app.log"),
        encoding="utf-8",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    store = ConfigStore(path)
    load_error = None
    try:
        config = store.load()
    except (ValueError, TypeError, KeyError, OSError) as error:
        config = AppConfig()
        load_error = str(error)
        # 使用单独的恢复文件，不让后续保存覆盖原始坏配置。
        store = ConfigStore(path.with_name("recovered-config.sqlite3"))
    if args.backend:
        config = replace(config, backend=args.backend)
    application_dir = (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parents[2]
    )
    dll_path = args.driver_dll
    if dll_path is None:
        candidates = [
            cached_dll(),
            application_dir / "assets/interception.dll",
        ]
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "assets/interception.dll")
        dll_path = next((p for p in candidates if p.exists()), candidates[1])

    qt = QApplication.instance() or QApplication(sys.argv[:1])
    setup_qt(qt)
    qt.setQuitOnLastWindowClosed(False)

    instance_api = WinAPI()
    wait_seconds = 2.5 if (args.relaunch or args.install_driver) else 0.0
    if not _acquire_with_retry(instance_api, wait_seconds):
        if not _wake_existing_instance():
            SheetDialog.alert(
                None,
                "键序已在运行",
                "程序已在运行或位于系统托盘中，请勿重复打开。\n若看不到窗口，请点击任务栏右下角托盘图标唤出。",
            )
        return 0

    server = QLocalServer(qt)
    QLocalServer.removeServer(_SINGLE_INSTANCE_SERVER)
    server.listen(_SINGLE_INSTANCE_SERVER)

    def release_instance() -> None:
        if server.isListening():
            server.close()
        instance_api.release_instance()

    runtime = Runtime(config, store, dll_path)
    window = Application(runtime, config, release_instance=release_instance)

    def _on_new_instance() -> None:
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            if conn is not None:
                conn.waitForReadyRead(100)
                conn.close()
                conn.deleteLater()
        window.restore_from_tray()

    server.newConnection.connect(_on_new_instance)
    window.show()
    runtime.start()
    if args.install_driver:
        QTimer.singleShot(250, window.start_driver_install_if_elevated)
    if load_error:
        QTimer.singleShot(
            100,
            lambda: SheetDialog.alert(
                window, "配置读取失败", f"已使用默认配置，原文件已保留。\n{load_error}"
            ),
        )
    try:
        return qt.exec()
    finally:
        if runtime.is_alive():
            runtime.close()
        release_instance()


if __name__ == "__main__":
    raise SystemExit(main())
