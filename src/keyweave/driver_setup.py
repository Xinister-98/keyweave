"""下载并校验固定版本的 Interception 驱动，通过管理员授权运行安装器。"""

import base64
import hashlib
import logging
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from . import __version__
from .windows import is_process_elevated

LOGGER = logging.getLogger(__name__)

URL = "https://github.com/oblitum/Interception/releases/download/v1.0.1/Interception.zip"
SHA256 = "ad038963d6413055765128b0b931f6e765147c9916dba79e65d872b261f9af10"
DOWNLOAD_URLS = (
    f"https://gh-proxy.com/{URL}",
    f"https://ghproxy.net/{URL}",
    f"https://github.akams.cn/{URL}",
    f"https://ghproxy.homeboyc.cn/{URL}",
    URL,
)
SUCCESS = "Interception successfully installed. You must reboot for it to take effect."


def cached_dll() -> Path:
    """返回当前用户的 DLL 缓存路径；文件存在不代表驱动已安装或设备可用。"""
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "KeyWeave/drivers/interception.dll"


def extract_package(data: bytes, directory: Path) -> tuple[Path, Path]:
    """校验压缩包 SHA-256 后提取 x64 DLL 和安装器，按此顺序返回路径。"""
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("驱动下载校验失败，请重试")
    archive = directory / "Interception.zip"
    archive.write_bytes(data)
    with zipfile.ZipFile(archive) as package:
        dll = directory / "interception.dll"
        installer = directory / "install-interception.exe"
        dll.write_bytes(package.read("Interception/library/x64/interception.dll"))
        installer.write_bytes(
            package.read("Interception/command line installer/install-interception.exe")
        )
    return dll, installer


def _quote(value: Path) -> str:
    """将路径转为 PowerShell 单引号字符串，并转义路径内的单引号。"""
    return "'" + str(value).replace("'", "''") + "'"


def _decode_output(raw: bytes) -> str:
    for encoding in ("utf-16", "utf-8", "mbcs"):
        try:
            text = raw.decode(encoding).strip()
            if text:
                return text
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace").strip()


def _format_os_error(error: OSError) -> str:
    winerror = getattr(error, "winerror", None)
    if winerror:
        return f"WinError {winerror}"
    return error.strerror or str(error)


def _cache_dll_file(dll: Path, target: Path) -> None:
    """若缓存目标已存在且哈希一致则跳过覆盖，避免被已加载进程锁定引发 WinError 5。"""
    payload = dll.read_bytes()
    if target.is_file() and hashlib.sha256(target.read_bytes()).digest() == hashlib.sha256(payload).digest():
        return
    staged = target.with_suffix(".tmp")
    staged.write_bytes(payload)
    staged.replace(target)


def run_installer(installer: Path, directory: Path) -> None:
    """运行驱动安装器并等待结束；未提权时先请求管理员授权，并输出清晰中文提示。"""
    try:
        if is_process_elevated():
            result = subprocess.run(
                [str(installer), "/install"],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            output = _decode_output(result.stdout or result.stderr or b"")
        else:
            log = directory / "install-output.txt"
            script = f"& {_quote(installer)} /install *> {_quote(log)}; exit $LASTEXITCODE"
            encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
            powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
            launcher = (
                "$ErrorActionPreference='Stop'; try { "
                f"$p=Start-Process -FilePath {_quote(powershell)} -Verb RunAs -WindowStyle Hidden "
                f"-ArgumentList '-NoProfile -NonInteractive -EncodedCommand {encoded}' -Wait -PassThru; "
                "exit $p.ExitCode } catch { Write-Output $_.Exception.Message; exit 1 }"
            )
            result = subprocess.run(
                [str(powershell), "-NoProfile", "-NonInteractive", "-Command", launcher],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            output = _decode_output(log.read_bytes()) if log.exists() else ""
    except OSError as error:
        LOGGER.exception("启动驱动安装器失败")
        code = _format_os_error(error)
        if getattr(error, "winerror", None) in (2, 5, 225) or isinstance(
            error, (PermissionError, FileNotFoundError)
        ):
            raise RuntimeError(
                f"驱动安装程序被系统安全软件拦截或无法运行（{code}），请暂时放行或关闭安全防护后重试。"
            ) from error
        raise RuntimeError(f"启动驱动安装程序失败（{code}），请重试。") from error

    lower = output.lower()
    if result.returncode == 0 and (SUCCESS in output or "already installed" in lower):
        return
    LOGGER.warning("驱动安装器返回非预期结果 code=%s output=%r", result.returncode, output)
    if "administrator" in lower or "privilege" in lower or "access is denied" in lower or (
        result.returncode != 0 and not output
    ):
        raise RuntimeError("需要管理员权限才能安装驱动，请以管理员身份运行键序后重试。")
    raise RuntimeError("驱动安装未完成，请暂时关闭安全软件拦截后以管理员身份重试。")


def _bundled_zip() -> Path | None:
    """查找随程序打包或仓库本地缓存的驱动压缩包，校验哈希一致后返回。"""
    roots: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass) / "assets")
    if getattr(sys, "frozen", False):
        roots.append(Path(sys.executable).resolve().parent / "assets")
    repo_root = Path(__file__).resolve().parents[2]
    roots.extend([repo_root / "assets", repo_root / "artifacts"])
    for directory in roots:
        for filename in ("Interception-v1.0.1.zip", "Interception.zip"):
            candidate = directory / filename
            if candidate.is_file() and hashlib.sha256(candidate.read_bytes()).hexdigest() == SHA256:
                return candidate
    return None


def download_package(report) -> bytes:
    """优先使用本地/内置驱动包；未命中时依次尝试国内镜像与 GitHub 官方源。"""
    bundled = _bundled_zip()
    if bundled is not None:
        report("正在使用本地驱动安装包…")
        return bundled.read_bytes()

    total = len(DOWNLOAD_URLS)
    for index, url in enumerate(DOWNLOAD_URLS, start=1):
        label = "GitHub 官方源" if url == URL else f"国内镜像 ({index}/{total - 1})"
        report(f"正在下载 Interception 驱动（{label}）…")
        request = urllib.request.Request(url, headers={"User-Agent": f"KeyWeave/{__version__}"})
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                data = response.read(16 * 1024 * 1024 + 1)
        except (urllib.error.URLError, TimeoutError, OSError):
            continue
        if len(data) <= 16 * 1024 * 1024 and hashlib.sha256(data).hexdigest() == SHA256:
            return data
    raise RuntimeError("所有驱动下载源均不可用，请检查网络连接后重试。")


def install_driver(report) -> None:
    """下载、校验并缓存 DLL 后安装驱动；report 接收进度文本，成功后仍需用户重启。"""
    if sys.platform != "win32":
        raise RuntimeError("驱动安装仅支持 Windows")
    if not is_process_elevated():
        raise PermissionError("安装驱动需要管理员权限，请先以管理员身份重启键序后再试。")
    data = download_package(report)
    target = cached_dll()
    LOGGER.info("开始安装 Interception 驱动 (target=%s)", target)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        LOGGER.exception("创建驱动缓存目录失败")
        raise RuntimeError(
            f"无法创建驱动目录（{_format_os_error(error)}），请检查磁盘权限后重试。"
        ) from error

    with tempfile.TemporaryDirectory(
        prefix="setup-", dir=target.parent, ignore_cleanup_errors=True
    ) as temporary:
        directory = Path(temporary)
        try:
            dll, installer = extract_package(data, directory)
        except (zipfile.BadZipFile, KeyError, OSError) as error:
            LOGGER.exception("驱动安装包解压失败")
            detail = _format_os_error(error) if isinstance(error, OSError) else type(error).__name__
            raise RuntimeError(f"驱动安装包解压失败（{detail}），请重试。") from error
        try:
            # 先写入 DLL（内容一致则跳过），避免驱动安装成功后才发现缓存目录无法写入。
            _cache_dll_file(dll, target)
        except OSError as error:
            LOGGER.exception("写入驱动 DLL 缓存失败")
            raise RuntimeError(
                f"写入 interception.dll 失败（{_format_os_error(error)}），请检查磁盘权限或杀毒软件拦截后重试。"
            ) from error
        report("正在安装驱动，请稍候…")
        run_installer(installer, directory)
    LOGGER.info("Interception 驱动安装完成")
