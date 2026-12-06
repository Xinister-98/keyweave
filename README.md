# 键序 · KeyWeave

键序是一款 Windows 按键连发工具。你可以按分组管理键位，连发键盘按键、组合键和鼠标滚轮，或者将连发和快捷键限制在某个程序或指定窗口内。当前版本为 **0.6.3**。

## 快速开始

在 Windows x64 上可以直接运行打包生成的 `KeyWeave-v0.6.3.exe`。EXE 已包含 Python 和 PySide6 运行库，启动时会请求管理员权限。打包方法见下文的 [构建 Windows EXE](#构建-windows-exe)。

从源码运行需要 Windows x64 和 Python 3.11 或更新版本。在项目根目录打开 PowerShell 运行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe run.py
```

安装后也可使用 `.\.venv\Scripts\python.exe -m keyweave` 启动。程序启动时处于停止状态。初次使用默认有一个分组和按键 `1`，`F8` 启停连发，`F9` 切换按键。重复打开程序时会尝试唤出已有窗口。

## 使用方法

### 分组与按键

- 在“按键控制”页，点击分组旁的 `+` 新建分组，通过 `···` 菜单重命名或删除分组。至少保留一个分组。
- 点击按键区的 `+` 录入键位。支持组合键、鼠标中键和侧键，以及滚轮上、下。同一分组内的键位不能重复。
- 单击按键卡片选中，双击修改。右键菜单可修改、启用、禁用或删除键位。单独录入 `Ctrl`、`Shift` 等修饰键时，松开按键确认。按 `Esc` 取消录入，或等待 12 秒超时。

### 触发模式

| 模式 | 启动后的行为 |
| --- | --- |
| 自动连发 | 按设定间隔重复发送当前选中的键位。 |
| 按住连发 | 实际按住已配置的键位时连发，松手即停。滚轮不参与此模式。 |
| 持续按住 | 保持当前键位按下，直到停止或切出目标窗口。 |

连发间隔可设为 5–2000 毫秒，按住时长可设为 1–500 毫秒。在“高级设置”中启用“依次轮换发送”，可在当前组的启用键位之间轮换，每键间隔 50 毫秒。普通连发的按住时长须小于或等于发送间隔，轮换时须小于或等于 50 毫秒。“持续按住”和“依次轮换发送”不能同时启用。

“按键直接切换”允许物理按下已绑定的键时选中对应键位，支持跨分组切换。“按任意键开始”会在启动后等待，直到收到一个非快捷键的物理按键。“中文输入法暂停”默认开启，检测到前台处于 Windows 中文输入法输入态时自动暂停连发，切回英文后自动恢复。

### 绑定响应程序

在“按键控制”页底部的“响应程序”一栏选择范围。打开下拉框时会刷新窗口列表，也可点击右侧的刷新图标。

| 选择 | 生效范围 |
| --- | --- |
| 所有程序（全局生效） | 任意前台窗口。 |
| 全部 `程序名.exe` | 同一进程名有多个窗口时会出现此选项。也可直接输入完整的 `程序名.exe`，对该程序的所有窗口生效。 |
| 一项“窗口标题 · 进程名” | 仅指定窗口。同一程序打开多个窗口时，可用编号和进程 ID 区分。 |
| 点选 | 点击“点选”，再到目标窗口单击左键。按 `Esc` 取消，15 秒后自动退出点选。 |

切出目标窗口时，主连发和额外连发会暂停，并释放程序持有的按键。左侧圆点可显示前台匹配、后台暂停和目标关闭等状态，悬停可查看详情。程序重启后，单窗口绑定按保存的进程名和窗口标题匹配。若标题改变或需要区分同名窗口，请重新点选。

如果目标程序以管理员身份运行，而键序以普通权限运行，界面会提示“管理员重启”。

### 循环顺序与额外连发

- **自定义循环**：点击“自定义循环”，输入 `组号.按键序号`，如 `1.1 → 1.1 → 2.3`。也可点“开始录制”，依次按下已配置的键位。最多保存 60 步，允许重复。设置后，“切换按键”会按顺序前进，“循环归位”会回到首个可用步骤。
- **额外按键连发**：在“高级设置”中配置对应快捷键。触发后重复发送该快捷键本身，每 100 毫秒调度一次，每次按住 20 毫秒，最长 10 秒。再次触发可提前停止。
- **停止全部**：停止主连发、额外连发和循环录制。

### 小窗、托盘与自动启动

点击顶栏的小窗图标可打开置顶小窗，在小窗内切换分组、选键、启停连发及调整透明度。默认关闭主窗口会收起到系统托盘，右键托盘图标可显示主窗口或退出程序。

“高级设置”中的“开机自动启动”在登录 Windows 时启动键序。以管理员身份开启时，程序通过任务计划程序创建高权限登录任务。以普通权限运行源码版时，使用当前用户的 Windows 启动项。

## 输入后端与驱动

| 发送方式 | 行为 |
| --- | --- |
| 自动（驱动优先） | 优先使用 Interception。驱动不可用时回退到 SendInput，并显示原因。 |
| SendInput（免驱） | 使用 Windows 输入接口，无需额外安装驱动。 |
| Interception（驱动） | 使用已安装的 Interception 驱动。驱动不可用时显示错误。 |

可在“高级设置”切换发送方式或重新检测硬件设备。Interception 的键盘设备号 `0` 表示自动选择，`1–10` 表示指定设备。

需要安装驱动时，点击顶部驱动状态条上的“安装驱动”。安装需要管理员权限，完成后请重启电脑。程序优先使用通过 SHA-256 校验的本地或内置驱动包。如果没有可用的本地包，才依次尝试镜像和 GitHub 官方源。

默认 DLL 查找顺序为 `%LOCALAPPDATA%\KeyWeave\drivers\interception.dll`、程序旁的 `assets\interception.dll`、打包时附带的 DLL。可用 `--driver-dll` 覆盖路径。Interception 模式还需要系统驱动已安装并生效。

## 配置和启动参数

默认配置文件为 `%APPDATA%\KeyWeave\config.sqlite3`，日志 `app.log` 位于同一目录。修改会自动保存。“高级设置”支持导入、导出 JSON 配置和恢复默认设置。导入要求 `schema_version` 为 `1`，并会先停止发送。配置读取失败时，原文件会保留，后续修改写入 `recovered-config.sqlite3`。

| 参数 | 用途 |
| --- | --- |
| `--backend auto\|sendinput\|interception` | 指定本次启动使用的发送方式。 |
| `--driver-dll "C:\Drivers\interception.dll"` | 指定已有 x64 Interception DLL 的路径。 |
| `--config "D:\KeyWeave\config.sqlite3"` | 使用指定的 SQLite 配置文件。 |

例如，使用免驱模式启动：

```powershell
.\.venv\Scripts\python.exe run.py --backend sendinput
```

## 构建 Windows EXE

在 Windows x64 上使用 **64 位 Python 3.11 或更新版本**，双击 [build_exe.bat](build_exe.bat)，或在已创建的虚拟环境中运行：

```powershell
.\.venv\Scripts\python.exe -m pip install ".[build]"
.\.venv\Scripts\python.exe tools\build_exe.py
```

打包脚本从 `src/keyweave/__init__.py` 读取版本号，将其写入文件名和 Windows 文件属性。0.6.3 的输出为 `artifacts\KeyWeave-v0.6.3.exe` 和 `artifacts\KeyWeave-v0.6.3.exe.sha256`。

如果打包前有 `artifacts\Interception-v1.0.1.zip`，脚本会将它嵌入 EXE，供通过校验后离线安装。若 `assets\interception.dll` 存在，也会一同打包。

## 构建源码包与 wheel

```powershell
.\.venv\Scripts\python.exe -m pip install "setuptools>=68"
.\.venv\Scripts\python.exe tools\build_release.py
```

输出位于 `artifacts`，包含源码 ZIP、wheel 以及记录文件大小和 SHA-256 的 `checksums.json`。

## 许可证

键序使用 MIT 许可证，见 [LICENSE](LICENSE)。Interception 驱动由其原项目单独发布。
