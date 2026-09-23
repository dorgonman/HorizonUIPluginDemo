[CmdletBinding()]
param(
    [string]$PackageVersion = $env:PACKAGE_VERSION,
    [switch]$Apply
)

$ErrorActionPreference = 'Stop'

if ([string]::IsNullOrWhiteSpace($PackageVersion)) {
    $PackageVersion = Read-Host 'Enter exact HorizonUIPluginDemo package version'
}
if ($PackageVersion -cnotmatch '^[0-9]+([.][0-9]+){2,3}([.-][0-9A-Za-z]+)*$') {
    Write-Error 'PackageVersion must be an exact numeric NuGet version.'
    exit 2
}

$requiredCommands = @('nuget', 'sh')
$missingCommands = @(
    $requiredCommands | Where-Object {
        -not (Get-Command $_ -ErrorAction SilentlyContinue)
    }
)
if ($missingCommands.Count -gt 0) {
    $missingList = $missingCommands -join ', '
    Write-Error "Missing required command(s): $missingList. Install them through the approved workstation-management process, then retry."
    exit 1
}

$env:PACKAGE_VERSION = $PackageVersion
$shellScript = Join-Path $PSScriptRoot 'install_game_package_from_nuget_org.sh'
$shellArguments = @($shellScript)
if ($Apply) {
    $shellArguments += '--apply'
}

Write-Output 'HorizonUI package prerequisites are available.'
& (Get-Command 'sh' -ErrorAction Stop).Source @shellArguments
exit $LASTEXITCODE
