param(
    [switch]$OneDir
)

$ErrorActionPreference = 'Stop'

Write-Host 'Installing/Upgrading PyInstaller...'
py -m pip install --upgrade pyinstaller

$modeArgs = @('--onefile')
if ($OneDir) {
    $modeArgs = @('--onedir')
}

Write-Host 'Building executable...'
py -m PyInstaller --noconfirm --windowed @modeArgs --name DDLGuardian run.py

if (Test-Path '.env') {
    if ($OneDir) {
        Copy-Item '.env' 'dist\\DDLGuardian\\.env' -Force
    }
    else {
        Copy-Item '.env' 'dist\\.env' -Force
    }
}

if (Test-Path 'license_public.pem') {
    if ($OneDir) {
        Copy-Item 'license_public.pem' 'dist\\DDLGuardian\\license_public.pem' -Force
    }
    else {
        Copy-Item 'license_public.pem' 'dist\\license_public.pem' -Force
    }
}

Write-Host 'Build finished.'
if ($OneDir) {
    Write-Host 'Run: dist\\DDLGuardian\\DDLGuardian.exe'
}
else {
    Write-Host 'Run: dist\\DDLGuardian.exe'
}
