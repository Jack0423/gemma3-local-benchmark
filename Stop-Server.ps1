$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\Server-Control.ps1"
Invoke-ServerControl { Stop-ProjectServer }
