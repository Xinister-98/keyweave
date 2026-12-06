"""在 Windows x64 上生成包含 Python、Qt 运行库的单文件程序。"""

import argparse
import hashlib
import importlib.util
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read_version() -> str:
    """从包入口读取 __version__，作为打包文件名与版本信息的唯一来源。"""
    text = (ROOT / "src/keyweave/__init__.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    if not match:
        raise RuntimeError("未能在 src/keyweave/__init__.py 中找到 __version__")
    return match.group(1)


def _write_version_file(path: Path, version: str, exe_filename: str) -> None:
    """生成 PyInstaller VSVersionInfo 文件，写入 Windows exe 文件属性。"""
    parts = [int(p) for p in re.findall(r"\d+", version)[:3]]
    while len(parts) < 3:
        parts.append(0)
    quad = f"({parts[0]}, {parts[1]}, {parts[2]}, 0)"
    content = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={quad},
    prodvers={quad},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          '080404B0',
          [
            StringStruct('CompanyName', 'KeyWeave'),
            StringStruct('FileDescription', '键序 · KeyWeave 按键连发工具'),
            StringStruct('FileVersion', '{version}'),
            StringStruct('InternalName', 'KeyWeave'),
            StringStruct('LegalCopyright', 'MIT License'),
            StringStruct('OriginalFilename', '{exe_filename}'),
            StringStruct('ProductName', '键序 · KeyWeave'),
            StringStruct('ProductVersion', '{version}')
          ]
        )
      ]
    ),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])
  ]
)
"""
    path.write_text(content, encoding="utf-8")


def main() -> int:
    """检查构建环境后生成单文件 exe，并写出 SHA-256；构建失败时以非零状态结束。"""
    parser = argparse.ArgumentParser(description="生成 artifacts/KeyWeave.exe（Windows x64）")
    parser.parse_args()
    if sys.platform != "win32":
        parser.error("请在 Windows x64 上运行；PyInstaller 不支持从 Linux 交叉生成 Windows exe")
    if struct.calcsize("P") != 8 or platform.machine().lower() not in ("amd64", "x86_64"):
        parser.error("请使用 Windows x64 版本的 Python 3.11 或更新版本")
    if any(importlib.util.find_spec(name) is None for name in ("PyInstaller", "PySide6")):
        parser.error('缺少打包依赖，请先运行 python -m pip install ".[build]"')

    version = _read_version()
    exe_stem = f"KeyWeave-v{version}"
    exe_filename = f"{exe_stem}.exe"

    output = ROOT / "artifacts"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="keyweave-build-") as directory:
        temporary = Path(directory)
        version_file = temporary / "version_info.txt"
        _write_version_file(version_file, version, exe_filename)
        command = [
            sys.executable, "-m", "PyInstaller",
            "--noconfirm", "--clean", "--onefile", "--windowed", "--uac-admin",
            "--name", exe_stem,
            "--version-file", str(version_file),
            "--paths", str(ROOT / "src"),
            "--distpath", str(temporary / "dist"),
            "--workpath", str(temporary / "build"),
            "--specpath", str(temporary),
            "--add-data", f"{ROOT / 'LICENSE'}:.",
        ]
        env = os.environ.copy()
        conda_bin = Path(sys.base_prefix) / "Library/bin"
        if conda_bin.exists():
            env["PATH"] = f"{conda_bin}{os.pathsep}{env.get('PATH', '')}"
        dll = ROOT / "assets/interception.dll"
        if dll.exists():
            command.extend(["--add-data", f"{dll}:assets"])
        bundle_zip = ROOT / "artifacts/Interception-v1.0.1.zip"
        if bundle_zip.exists():
            command.extend(["--add-data", f"{bundle_zip}:assets"])
        command.append(str(ROOT / "run.py"))
        try:
            subprocess.run(command, cwd=ROOT, env=env, check=True)
        except subprocess.CalledProcessError as error:
            return error.returncode
        executable = output / exe_filename
        pending = output / f"{exe_filename}.tmp"
        shutil.copy2(temporary / "dist" / exe_filename, pending)
        pending.replace(executable)
    digest = hashlib.sha256(executable.read_bytes()).hexdigest()
    executable.with_suffix(".exe.sha256").write_text(
        f"{digest}  {executable.name}\n", encoding="utf-8"
    )
    print(f"已生成：{executable}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
