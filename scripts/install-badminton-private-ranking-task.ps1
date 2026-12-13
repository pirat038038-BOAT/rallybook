#Requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Database,
    [Parameter(Mandatory=$true)][string]$Registry,
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [Parameter(Mandatory=$true)][string]$PythonExe,
    [switch]$AuthorizedPrivateUse,
    [switch]$Install
)
$ErrorActionPreference = 'Stop'
if (-not $AuthorizedPrivateUse) { throw 'Explicit authorization for private use is required.' }
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$script = (Resolve-Path (Join-Path $PSScriptRoot 'badminton-private-daily-ranking-html.py')).Path
function Resolve-PrivatePath([string]$value, [bool]$directory) {
    $item = Get-Item -LiteralPath $value -ErrorAction Stop
    if ($item.PSIsContainer -ne $directory) { throw 'Invalid private input or output type.' }
    $full = $item.FullName
    if ($full.Equals($root, [StringComparison]::OrdinalIgnoreCase) -or
        $full.StartsWith($root.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Private files must be outside the repository.'
    }
    return $full
}
$db = Resolve-PrivatePath $Database $false
$reg = Resolve-PrivatePath $Registry $false
$out = Resolve-PrivatePath $OutputDirectory $true
$python = (Get-Item -LiteralPath $PythonExe).FullName
if ([IO.Path]::GetExtension($python) -ne '.exe') { throw 'Use a trusted Python executable.' }
$arguments = @($script, '--db', $db, '--registry', $reg, '--output-dir', $out, '--authorized-private-use')
& $python $script --self-test
if ($LASTEXITCODE -ne 0) { throw 'HTML regression failed.' }
if (-not $Install) {
    Write-Output 'Validation only. No task installed. Re-run with -Install to opt in.'
    return
}
# Quote each argument for Windows command-line parsing. Paths cannot contain quotes.
$argLine = ($arguments | ForEach-Object {
    if ($_ -match '["\r\n]' -or $_.EndsWith('\')) { throw 'Unsupported task argument.' }
    '"' + $_ + '"'
}) -join ' '
$name = 'Rallybook-Badminton-Private-Ranking-Hourly'
if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
    throw 'Task already exists; review it manually before replacement.'
}
$action = New-ScheduledTaskAction -Execute $python -Argument $argLine -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 1)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description 'Local private ranking HTML only; no provider calls or publication.' | Out-Null
Write-Output "Installed: $name (runs while the current user is logged in)."
