# 在 Windows 上构建 Vesper

## 一次性准备

使用 Windows x64、PowerShell、uv、Python 3.12、Node.js 24 与 npm、Rust stable、Visual Studio C++ 生成工具和 Windows SDK。运行桌面程序需要 Microsoft Edge WebView2 Runtime。安装 NSIS 3，将 `makensis.exe` 所在目录加入 PATH，或将环境变量 `MAKENSIS` 设为它的完整路径。

从仓库根目录运行以下命令。隔离的 `VESPER_DATA` 只用于本次构建和测试，避免读取个人设置。从另一个终端启动正式版即可恢复正常数据路径。

```powershell
$env:PYTHONUTF8 = "1"
$env:PYTHONPATH = Join-Path $PWD "engine"
$env:VESPER_DATA = Join-Path $PWD ".testdata\local-build"
New-Item -ItemType Directory -Path ".testdata" -Force | Out-Null
.\scripts\build.ps1
.\.venv\Scripts\python.exe scripts\check_release.py
```

首次运行会下载依赖及两套本地识别模型。`scripts/asr.py` 固定模型版本并核对 SHA-256。若已有同版本资源，可在装完 Python 依赖后先运行 `python scripts/asr.py <中文目录> <英文目录>`，每个目录均需包含 `model.int8.onnx` 和 `tokens.txt`。

构建脚本使用专用 `.venv`、`node_modules` 和 `build/runtime/VesperEngine`，会重新生成其中的构建产物。请勿在这些目录放置个人文件。`release` 中会得到 x64 安装程序、完整便携目录、ZIP 和 `SHA256SUMS.txt`。校验脚本会比较 ZIP 中的每个文件和解压目录。

## 单独验证

以下命令沿用上面的环境变量。在还没有完整构建时可先运行前四条安装依赖和编译前端。UI 检查需要本机 Google Chrome。

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
npm.cmd ci
npm.cmd run build
$env:Path = "$PWD\.venv\Scripts;$env:Path"
python -m pytest tests -q
npm.cmd run test:ui
cargo test --locked --manifest-path src-tauri/Cargo.toml
```

已有 `.venv` 时跳过创建步骤。`websockets` 用于模拟协议对端，`websocket-client` 用于客户端。Python 测试和 UI 检查无需个人密钥。桌面开发版可用 `cargo run --locked --manifest-path src-tauri/Cargo.toml` 启动，请先从托盘退出其他实例。

## 发布前检查

以下命令使用已构建的 Windows 引擎。`decision_check.py` 使用本机模拟对话服务。`minimax_test.py` 使用本机 WebSocket 服务和音频输出设备。`upgrade_test.py` 还需要解压后的 `release/Vesper-0.8.0-x64/runtime/VesperEngine.exe` 及同目录运行依赖，使用隔离的演示配置和测试凭据。更早版本可用时追加相应迁移检查。

```powershell
$version = (Get-Content -LiteralPath package.json -Encoding UTF8 -Raw | ConvertFrom-Json).version
$engine = Join-Path $PWD "release\Vesper-$version-x64\runtime\VesperEngine.exe"
python scripts\decision_check.py
python scripts\minimax_test.py $engine
python scripts\upgrade_test.py
```

真实桌面测试会改变焦点。请在空闲的测试桌面运行，具体步骤见 [桌面操控说明](CONTROL_08.md)。`scripts/install-test.ps1` 会在当前 Windows 账户中临时安装和卸载，期间会创建开始菜单及桌面快捷方式和卸载注册信息。请在未安装 Vesper 的测试账户运行。

## 重打包

打包脚本从 `package.json` 获取版本，将版本与临时目录名传入 NSIS。单独打包用 `python scripts/package.py src-tauri/target/release`，参数目录需有 `vesper.exe` 与 `WebView2Loader.dll`。`VESPER_FROZEN` 可选择其他 PyInstaller 单目录输出，`CARGO_HOME` 需与编译时一致以便归集 Rust 依赖许可证。

打包输入只来自构建产物、固定资源和声明文件。在新的 `build/exports-*/` 目录完成打包后，同名旧产物和原摘要会移至该目录下的 `previous/`。其他版本的程序包留在原位。遇到 Windows 文件占用时先退出运行中的同版本测试程序。若在旧便携目录放过自建文件，请在清理构建目录前核对 `previous/`。

Git 仓库保留源码、依赖锁文件、许可和测试。分发时将经校验的安装包、便携包及 SHA-256 文本作为 GitHub Release 附件。不要随包附带个人配置、实际测试档案或签名材料。
