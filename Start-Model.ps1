param([ValidateSet('12b-q4','12b-q8','27b-iq3')][string]$Model='12b-q4')
$ErrorActionPreference='Stop'
. "$PSScriptRoot\Server-Control.ps1"
$root=$PSScriptRoot
$env:HF_HOME="$root\huggingface"
$env:HF_HUB_CACHE="$root\huggingface\hub"
$files=@{
 '12b-q4'='google_gemma-3-12b-it-Q4_K_M.gguf'
 '12b-q8'='google_gemma-3-12b-it-Q8_0.gguf'
 '27b-iq3'='google_gemma-3-27b-it-IQ3_M.gguf'
}
$modelFiles=@(Get-ChildItem -LiteralPath "$root\huggingface\hub" -Recurse -File -Filter $files[$Model])
if ($modelFiles.Count -ne 1) { throw "Expected exactly one downloaded model: $Model" }
$server = Invoke-ServerControl {
    Stop-ProjectServer
    Write-Host "Starting $Model. Open http://127.0.0.1:8080 when ready."
    $arguments = '-m "{0}" --alias {1} --no-mmproj -ngl all -c 2048 -np 1 --fit off -fa on -b 512 -ub 128 --seed 42 --no-cache-prompt --host 127.0.0.1 --port 8080 -lv 4' -f $modelFiles[0].FullName, $Model
    Start-Process -FilePath "$root\llama.cpp\llama-server.exe" -ArgumentList $arguments -NoNewWindow -PassThru
}
$server.WaitForExit()
Read-Host 'Server stopped. Press Enter to close'
