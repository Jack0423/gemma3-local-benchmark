# Hold the same Windows byte-range lock used by the Python evaluation suites.
function Invoke-ServerControl([scriptblock]$Action) {
    $path = Join-Path $PSScriptRoot 'experiment\suite.lock'
    $file = [IO.File]::Open($path, 'OpenOrCreate', 'ReadWrite', 'ReadWrite')
    try {
        try { $file.Lock(0, 1) } catch [IO.IOException] {
            throw 'An evaluation or server switch is running. Try again after it finishes.'
        }
        & $Action
    } finally { $file.Dispose() }
}

function Stop-ProjectServer {
    if (-not (Get-Process -Name llama-server -ErrorAction SilentlyContinue)) { return }
    $exe = Join-Path $PSScriptRoot 'llama.cpp\llama-server.exe'
    Get-CimInstance Win32_Process -Filter "Name = 'llama-server.exe'" |
        Where-Object { $_.ExecutablePath -eq $exe -and $_.CommandLine -match '--port\s+8080(?:\s|$)' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -ErrorAction Stop }
}

