$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Executable = Join-Path $Root "DeepSpaceMinesweeperConsole.exe"

if (-not (Test-Path -LiteralPath $Executable)) {
    & (Join-Path $Root "build.ps1")
}

& $Executable
