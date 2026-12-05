$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $Root

try {
    & g++ -std=c++17 -Wall -Wextra -Wpedantic -O2 `
        -static -static-libgcc -static-libstdc++ `
        ".\src\game.cpp" ".\src\console_main.cpp" `
        -o ".\DeepSpaceMinesweeperConsole.exe"
    if ($LASTEXITCODE -ne 0) {
        throw "Console edition compilation failed."
    }
    Write-Host "Build complete: $Root\DeepSpaceMinesweeperConsole.exe" -ForegroundColor Green
} finally {
    Pop-Location
}
