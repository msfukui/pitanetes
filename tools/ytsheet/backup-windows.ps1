[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$Recipient,
    [Parameter(Mandatory)][string]$Archive
)
$ErrorActionPreference = 'Stop'
$null = Get-Command age.exe -CommandType Application
$launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
$pythonArgs = @()
if ($launcher) {
    $pythonArgs += '-3'
} else {
    $launcher = Get-Command python.exe -CommandType Application
}
& $launcher.Source @pythonArgs -c "import sys; sys.exit(sys.version_info < (3, 9))"
if ($LASTEXITCODE -ne 0) { throw 'Python 3.9+ is required' }
if (Test-Path -LiteralPath $Archive) { throw 'Choose a new archive filename' }
& $launcher.Source @pythonArgs (Join-Path $PSScriptRoot 'transfer.py') backup $Root $Archive --layout legacy --recipient $Recipient
if ($LASTEXITCODE -ne 0) { throw 'Backup failed' }
Get-FileHash -LiteralPath $Archive -Algorithm SHA256 | Select-Object -ExpandProperty Hash
