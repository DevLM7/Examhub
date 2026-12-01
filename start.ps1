$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = 'python'
if (Test-Path -LiteralPath '.venv\Scripts\python.exe') {
    $python = '.\.venv\Scripts\python.exe'
} else {
    $ready = $false
    try {
        & $python -c "import flask, jwt, celery, redis, zoneinfo; zoneinfo.ZoneInfo('Asia/Kolkata')" 2>$null
        $ready = $LASTEXITCODE -eq 0
    } catch { $ready = $false }
    if (-not $ready) {
        & $python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 or later is required.' }
        $python = '.\.venv\Scripts\python.exe'
        & $python -m pip install -r requirements.txt
        if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    }
}
& $python -m flask --app app seed-demo
if ($LASTEXITCODE -ne 0) { throw 'Database initialization failed.' }
& $python app.py