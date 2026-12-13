#Requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Database,
    [Parameter(Mandatory=$true)][string]$Ledger,
    [Parameter(Mandatory=$true)][string]$Registry,
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [Parameter(Mandatory=$true)][string]$PythonExe,
    [switch]$AuthorizedPrivateUse,
    [switch]$PermissionConfirmed,
    [switch]$Install
)
$ErrorActionPreference = 'Stop'
if (-not $AuthorizedPrivateUse) { throw 'Explicit private-use authorization required.' }
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$runner = (Resolve-Path (Join-Path $PSScriptRoot 'badminton-private-ranking-refresh-runner.py')).Path
function PrivatePath([string]$value) {
    $full = [IO.Path]::GetFullPath($value)
    if ($full.Equals($root,[StringComparison]::OrdinalIgnoreCase) -or $full.StartsWith($root.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)) {
        throw 'Private paths must be outside the repository.'
    }
    return $full
}
$db=PrivatePath $Database
$ledgerPath=PrivatePath $Ledger
$reg=PrivatePath $Registry
$out=PrivatePath $OutputDirectory
if (-not (Test-Path -LiteralPath $reg -PathType Leaf) -or -not (Test-Path -LiteralPath $out -PathType Container)) { throw 'Registry and output directory required.' }
if (@(@($db,$ledgerPath,$reg) | Select-Object -Unique).Count -ne 3) { throw 'Distinct private file paths required.' }
foreach ($file in @($db,$ledgerPath)) {
    if (-not (Test-Path -LiteralPath (Split-Path -Parent $file) -PathType Container)) { throw 'Private database parent directory missing.' }
}
$python=(Get-Item -LiteralPath $PythonExe).FullName
if ([IO.Path]::GetExtension($python) -ne '.exe') { throw 'Use a trusted Python executable.' }
& $python $runner --self-test
if ($LASTEXITCODE -ne 0) { throw 'Ranking runner regression failed.' }
if (-not $Install) {
    Write-Output 'Offline validation only. No task or network request.'
    return
}
if (-not $PermissionConfirmed) { throw 'Confirm permission to collect and store source data before installing.' }
$argsList=@($runner,'--db',$db,'--ledger',$ledgerPath,'--registry',$reg,'--output-dir',$out,'--authorized-private-use','--live','--permission-confirmed')
$argLine=($argsList | ForEach-Object {
    if ($_ -match '["\r\n]' -or $_.EndsWith('\')) { throw 'Unsupported task argument.' }
    '"' + $_ + '"'
}) -join ' '
$name='Rallybook-Badminton-Weekly-Ranking-Sync'
if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { throw 'Task exists; review before replacement.' }
$action=New-ScheduledTaskAction -Execute $python -Argument $argLine -WorkingDirectory $root
# Check daily so a missed weekly date does not delay refresh by another week.
# The existing SQLite ledger enforces the actual seven-day request interval.
$trigger=New-ScheduledTaskTrigger -Daily -At '06:15'
$settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 20)
$user=[Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal=New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description 'Daily due check; guarded weekly private ranking refresh; no publication.' | Out-Null
Write-Output "Installed: $name. Local clock 06:15; current user must be logged in."
