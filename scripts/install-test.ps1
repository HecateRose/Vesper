$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$version = (Get-Content -LiteralPath "package.json" -Raw -Encoding UTF8 | ConvertFrom-Json).version
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw "Invalid package version" }
$package = Join-Path $pwd "release\Vesper-Setup-$version-x64.exe"
$stage = Join-Path $pwd "release\Vesper-$version-x64"
$testData = Join-Path $pwd ".testdata"
New-Item -ItemType Directory -Force -Path $testData | Out-Null
$path = Join-Path $testData ("install-" + [guid]::NewGuid().ToString("N"))
$desktop = [Environment]::GetFolderPath("Desktop")
$menu = [Environment]::GetFolderPath("Programs")
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Vesper'
$autorun = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name Vesper -ErrorAction SilentlyContinue
if ((Test-Path -LiteralPath "$desktop\Vesper.lnk") -or (Test-Path -LiteralPath "$menu\Vesper.lnk") -or (Test-Path -LiteralPath $key) -or $autorun) {
    throw "Existing installation or shortcut. Skipping test."
}
$installer = Start-Process -FilePath $package -ArgumentList "/S /D=$path" -PassThru -Wait -WindowStyle Hidden
if ($installer.ExitCode -ne 0 -or !(Test-Path -LiteralPath "$path\Vesper.exe")) {
    throw "Install failed with exit code $($installer.ExitCode)"
}
$originalData = $env:VESPER_DATA
try {
    if ((Get-ItemProperty -LiteralPath $key).DisplayVersion -ne $version) { throw "Incorrect version in Windows uninstall settings" }
    foreach ($file in 'Vesper.exe','WebView2Loader.dll','runtime\VesperEngine.exe','README.md') {
        if ((Get-FileHash -LiteralPath "$path\$file").Hash -ne (Get-FileHash -LiteralPath "$stage\$file").Hash) {
            throw "File mismatch for $file"
        }
    }
    Write-Output "Installed and checked files"
    $env:VESPER_DATA = Join-Path $testData ("qa-" + [guid]::NewGuid().ToString("N"))
    $ErrorActionPreference = "Continue"
    python scripts/smoke.py "$path\runtime\VesperEngine.exe"
    $ErrorActionPreference = "Stop"
    if ($LASTEXITCODE -ne 0) { throw "Engine failed" }
} finally {
    $env:VESPER_DATA = $originalData
    if ((Get-ItemProperty -LiteralPath $key).DisplayIcon -ne "$path\Vesper.exe") { throw "Unexpected installation target" }
    $uninstall = Start-Process -FilePath "$path\Uninstall-Vesper.exe" -ArgumentList "/S" -PassThru -Wait -WindowStyle Hidden
    Start-Sleep -Seconds 2
    if ($uninstall.ExitCode -ne 0 -or (Test-Path -LiteralPath "$path\Vesper.exe") -or (Test-Path -LiteralPath "$desktop\Vesper.lnk") -or (Test-Path -LiteralPath "$menu\Vesper.lnk") -or (Test-Path -LiteralPath $key)) {
        throw "Uninstall incomplete"
    }
    Write-Output "Uninstalled test instance"
}
