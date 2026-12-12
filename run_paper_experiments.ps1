# Runs every paper experiment that needs the internet or this PC, then verifies and commits. Rs 0.
#   cd "C:\Users\Mufeed\Downloads\haressed"
#   powershell -ExecutionPolicy Bypass -File .\run_paper_experiments.ps1
# Ctrl+C is safe: finished calls are cached and every step resumes when you run this again.
# If the free daily Gemma quota (14,000 requests) runs out, the remaining Gemma steps stop with
# "quota" in the log; run this script again after midnight Pacific (1:30 pm IST) and they continue.
# Keep the PC awake (locking the screen is fine; sleep is not).

$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot
$env:PYTHONIOENCODING = "utf-8"
$log = "paper_runs_log.txt"
"=== started $(Get-Date -Format o)" | Tee-Object -FilePath $log -Append
& powercfg /change standby-timeout-ac 0 2>&1 | Tee-Object -FilePath $log -Append   # keep the PC awake while plugged in
& powercfg /change hibernate-timeout-ac 0 2>&1 | Tee-Object -FilePath $log -Append

function Step($title, [string[]]$cmd) {
    "`n=== $title  START $(Get-Date -Format o)" | Tee-Object -FilePath $log -Append
    & python @cmd 2>&1 | Tee-Object -FilePath $log -Append
    "=== $title  END $(Get-Date -Format o)  exit code $LASTEXITCODE" | Tee-Object -FilePath $log -Append
}

# T10: this computer (for the methods section)
$hw = "paper_hardware.txt"
"Recorded $(Get-Date -Format o)" | Out-File $hw -Encoding utf8
& python --version 2>&1 | Out-File $hw -Append -Encoding utf8
Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, OSArchitecture | Format-List | Out-File $hw -Append -Encoding utf8
Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed | Format-List | Out-File $hw -Append -Encoding utf8
Get-CimInstance Win32_ComputerSystem | Select-Object @{n="RAM_GB";e={[math]::Round($_.TotalPhysicalMemory/1GB,1)}} | Format-List | Out-File $hw -Append -Encoding utf8
Get-CimInstance Win32_VideoController | Select-Object Name, @{n="VRAM_GB";e={[math]::Round($_.AdapterRAM/1GB,1)}} | Format-List | Out-File $hw -Append -Encoding utf8

# Gemma / Gemini steps (free tier)
Step "T1 informed AI proposer"            @("run_until_done.py", "--config", "config.gemma.json", "--script", "run_ai_informed.py")
Step "T2 replication, worlds 600-615"     @("run_until_done.py", "--config", "config.gemma.json", "--script", "run_replicate.py")
Step "T7 naive loop baseline"             @("run_until_done.py", "--config", "config.gemma.json", "--script", "run_naive_loop.py")
Step "T5 replication, worlds 620-635"     @("run_until_done.py", "--config", "config.gemma.json", "--script", "run_replicate.py", "--script-args=--start-seed=620")
Step "T5 replication, worlds 640-655"     @("run_until_done.py", "--config", "config.gemma.json", "--script", "run_replicate.py", "--script-args=--start-seed=640")
Step "T9 Gemma thinking tokens (50 calls)" @("measure_thinking_tokens.py", "--config", "config.gemma.json", "--n", "50")

# T3: second player model, local (no internet quota)
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if ($null -eq $ollama) {
    "`n=== T3 NOT RUN: Ollama is not installed or not on PATH. Install it from https://ollama.com, then run this script again." | Tee-Object -FilePath $log -Append
} else {
    & ollama --version 2>&1 | Tee-Object -FilePath $log -Append
    & ollama pull qwen2.5:7b 2>&1 | Select-Object -Last 3 | Tee-Object -FilePath $log -Append
    & ollama list 2>&1 | Out-File "paper_ollama_model.txt" -Encoding utf8
    & ollama show qwen2.5:7b 2>&1 | Out-File "paper_ollama_model.txt" -Append -Encoding utf8
    Step "T3 second player qwen2.5:7b (human v2 lesson)" @("run_until_done.py", "--config", "config.ollama.json", "--script", "run_human_control.py", "--v2", "--workers", "2", "--script-args=--tag=_ollama")
}

# Verification
Step "verify records" @("-m", "gk.verify")
Step "unit tests" @("-m", "unittest", "discover", "-s", "tests")
Step "offline ablation" @("analyze_ablation.py")

# Commit the result files (local commit; push yourself with: git push)
$paths = @("acceptance_ai", "acceptance_replicate", "acceptance_replicate_620", "acceptance_replicate_640", "acceptance_naive",
           "acceptance_human", "pilot", "experiments.jsonl", "calls.jsonl", "usage_ledger.json", "thinking_tokens.json",
           "ablation.json", "paper_hardware.txt", "paper_ollama_model.txt") + (Get-ChildItem cache_*.jsonl | ForEach-Object { $_.Name })
foreach ($p in $paths) { if (Test-Path $p) { & git add -- $p 2>&1 | Tee-Object -FilePath $log -Append } }
& git commit -m "Paper experiments: informed proposer, replications, naive loop, second model, thinking tokens" 2>&1 | Tee-Object -FilePath $log -Append
& git rev-parse --short HEAD 2>&1 | Tee-Object -FilePath $log -Append
"`n=== all done $(Get-Date -Format o). Tell Claude: 'paper runs finished' (log: $log)" | Tee-Object -FilePath $log -Append
