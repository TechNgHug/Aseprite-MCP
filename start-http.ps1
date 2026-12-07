param(
    [ValidateSet('old', 'new')][string]$Profile = 'new',
    [int]$Port = 0,
    [string]$Workspace = (Join-Path $PSScriptRoot 'artifacts'),
    [switch]$Studio
)
$ErrorActionPreference = 'Stop'
if (-not $env:ASEPRITE_MCP_TOKEN) {
    throw 'Set ASEPRITE_MCP_TOKEN to a private bearer token in this terminal first. See README.md.'
}
if ($Port -eq 0) {
    if ($Profile -eq 'old') { $Port = 8765 } else { $Port = 8766 }
}
$studioArgs = @()
if ($Studio) {
    $studioArgs += '--studio'
    Write-Host "Aseprite Studio: http://127.0.0.1:$Port/studio"
}
& (Join-Path $PSScriptRoot '.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'mcp_cli.py') --profile $Profile --workspace $Workspace --transport streamable-http --port $Port @studioArgs
exit $LASTEXITCODE
