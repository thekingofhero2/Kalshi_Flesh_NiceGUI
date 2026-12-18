# Windows 一键打包：调用跨平台 build.py（优先使用项目 .venv）
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

if (Test-Path .\.venv\Scripts\python.exe) {
    & .\.venv\Scripts\python.exe build.py @args
} else {
    python build.py @args
}
