param([string]$TargetDir="src-tauri\target")
$ErrorActionPreference="Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:UV_CACHE_DIR="$pwd\.cache\uv"
$env:npm_config_cache="$pwd\.cache\npm"
$env:PYINSTALLER_CONFIG_DIR="$pwd\.cache\pyi"
$env:PYTHONUTF8="1"
function Invoke-VesperBuildStep([string]$Program,[string[]]$Arguments){
 & $Program @Arguments
 if($LASTEXITCODE -ne 0){throw "Build failed in $Program"}
}
if(!(Test-Path .venv\Scripts\python.exe)){Invoke-VesperBuildStep uv @("venv","--python","3.12",".venv")}
$env:Path="$pwd\.venv\Scripts;$env:Path"
Invoke-VesperBuildStep uv @("pip","install","--python",".venv\Scripts\python.exe","-r","requirements.txt")
Invoke-VesperBuildStep npm.cmd @("ci","--no-fund","--no-audit")
Invoke-VesperBuildStep npm.cmd @("run","build")
Invoke-VesperBuildStep python @("-m","pytest","tests","-q")
Invoke-VesperBuildStep cargo @("build","--locked","--manifest-path","src-tauri/Cargo.toml","--target-dir",$TargetDir,"--release")
Invoke-VesperBuildStep python @("-m","PyInstaller","--noconfirm","--clean","--onedir","--name","VesperEngine","--workpath","build/pyi","--distpath","build/runtime","--icon","src-tauri/icon.ico","--add-data","engine/icon.png;.","--add-data","engine/voices.json;.","--collect-binaries","sherpa_onnx","--collect-all","_sounddevice_data","--collect-all","_soundfile_data","--hidden-import","win32timezone","--hidden-import","mcp.server.fastmcp","--exclude-module","pytest","engine/main.py")
Invoke-VesperBuildStep python @("scripts/asr.py")
Invoke-VesperBuildStep python @("scripts/package.py","$TargetDir\release")