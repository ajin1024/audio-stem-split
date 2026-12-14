# No installs, no profile changes; launch the prepared Python interpreter with bytecode disabled.
$candidates = @()
if ($env:SPLIT_PYTHON) { $candidates += $env:SPLIT_PYTHON }
$candidates += (Join-Path $PSScriptRoot '.venv\Scripts\python.exe')

$pythonPath = $null
foreach ($c in $candidates) {
    if ($c -and (Test-Path -LiteralPath $c -PathType Leaf)) {
        $pythonPath = $c
        break
    }
}
if (!$pythonPath) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $pythonPath = $cmd.Source }
}
if (!$pythonPath) {
    throw 'Prepared Python interpreter not found. Create .venv in this skill directory or set $env:SPLIT_PYTHON.'
}

$previous = $env:PYTHONUTF8
try {
    $env:PYTHONUTF8 = '1'
    & $pythonPath -B -X utf8 (Join-Path $PSScriptRoot 'split.py') @args
    $code = $LASTEXITCODE
} finally {
    $env:PYTHONUTF8 = $previous
}
exit $code
