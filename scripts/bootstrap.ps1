# Windows entry point. Never change the execution policy or install without approval.
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
function Find-Python {
    foreach ($candidate in @('py', 'python')) {
        if (Get-Command $candidate -ErrorAction SilentlyContinue) {
            $prefix = if ($candidate -eq 'py') { @('-3') } else { @() }
            & $candidate @prefix -c "import sys; assert sys.version_info >= (3,12)" 2>$null
            if ($LASTEXITCODE -eq 0) { return @{Command=$candidate; Prefix=$prefix} }
        }
    }
    return $null
}
$python = Find-Python
if (-not $python) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw 'Install Python 3.12+ from python.org.' }
    Write-Host 'Proposed command: winget install --id Python.Python.3.12 --exact --source winget'
    if ($env:PYTHON_INSTALL_APPROVED -ne '1' -and (Read-Host 'Proceed? [y/N]') -notin @('y', 'yes')) { exit 1 }
    & winget install --id Python.Python.3.12 --exact --source winget
    if ($LASTEXITCODE -ne 0) { throw 'Python installation failed.' }
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + $env:Path
    $python = Find-Python
    if (-not $python) { throw 'Restart the terminal and rerun; Python 3.12+ is not yet discoverable.' }
}
$prefix = $python.Prefix
& $python.Command @prefix scripts/bootstrap.py run
exit $LASTEXITCODE
