# Chạy toàn bộ test: powershell -ExecutionPolicy Bypass -File .\test.ps1
Set-Location $PSScriptRoot
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { $env:PATH = "$PSScriptRoot\assets;$env:PATH" }
py -3.14 -m unittest discover -s tests -t .
exit $LASTEXITCODE
