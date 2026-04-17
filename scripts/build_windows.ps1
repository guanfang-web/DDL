param(
    [switch]$OneDir,
    [switch]$IncludeEnvFile
)

$ErrorActionPreference = 'Stop'

function Get-DistTargetPath {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Leaf
    )

    if ($OneDir) {
        return Join-Path 'dist\DDLGuardian' $Leaf
    }
    return Join-Path 'dist' $Leaf
}

Write-Host 'Installing/Upgrading PyInstaller...'
py -m pip install --upgrade pyinstaller

$modeArgs = @('--onefile')
if ($OneDir) {
    $modeArgs = @('--onedir')
}

Write-Host 'Building executable...'
py -m PyInstaller --noconfirm --windowed @modeArgs --name DDLGuardian run.py

$envTarget = Get-DistTargetPath '.env'
if (Test-Path $envTarget) {
    Remove-Item -LiteralPath $envTarget -Force
}

if ($IncludeEnvFile) {
    if (Test-Path '.env') {
        Copy-Item '.env' $envTarget -Force
        Write-Warning 'Bundled .env into dist output. Use this only for trusted local debug builds.'
    }
}
elseif (Test-Path '.env') {
    Write-Host 'Skipping .env copy for a safer release artifact. Use -IncludeEnvFile only for local debug builds.'
}

$envExampleTarget = Get-DistTargetPath '.env.example'
if (Test-Path '.env.example') {
    Copy-Item '.env.example' $envExampleTarget -Force
}

if (Test-Path 'license_public.pem') {
    Copy-Item 'license_public.pem' (Get-DistTargetPath 'license_public.pem') -Force
}

Write-Host 'Build finished.'
if ($OneDir) {
    Write-Host 'Run: dist\\DDLGuardian\\DDLGuardian.exe'
}
else {
    Write-Host 'Run: dist\\DDLGuardian.exe'
}
