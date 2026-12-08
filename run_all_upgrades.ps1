# Runs the three free upgrade experiments one after another, then stops. Rs 0: Gemma free tier + a local Ollama model.
#   cd "C:\Users\Mufeed\Downloads\haressed"
#   powershell -ExecutionPolicy Bypass -File .\run_all_upgrades.ps1
# Safe to stop with Ctrl+C and start again: finished work is cached and every step resumes.
# Keep the PC awake (locking the screen is fine; sleep is not).

$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot
$env:PYTHONIOENCODING = "utf-8"
$log = "upgrades_log.txt"
"=== started $(Get-Date)" | Tee-Object -FilePath $log -Append

function Step($title, [string[]]$cmd) {
    "`n=== $title  ($(Get-Date))" | Tee-Object -FilePath $log -Append
    & python @cmd 2>&1 | Tee-Object -FilePath $log -Append
    "=== $title finished with exit code $LASTEXITCODE" | Tee-Object -FilePath $log -Append
}

# 1. AI-written lessons with the same information the human control had (Gemma plays, Gemini proposes)
Step "1/3 informed AI proposer" @("run_until_done.py", "--config", "config.gemma.json", "--script", "run_ai_informed.py")

# 2. Every recorded lesson judged again on 16 fresh held-out worlds (noise check)
Step "2/3 replication on fresh worlds" @("run_until_done.py", "--config", "config.gemma.json", "--script", "run_replicate.py")

# 3. Second player model, running locally in Ollama (no internet quota, no money)
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if ($null -eq $ollama) {
    "`n=== 3/3 skipped: Ollama is not installed or not on PATH (https://ollama.com)" | Tee-Object -FilePath $log -Append
} else {
    "`n=== 3/3 making sure the local model is downloaded (one time, about 4.7 GB)" | Tee-Object -FilePath $log -Append
    & ollama pull qwen2.5:7b 2>&1 | Select-Object -Last 2 | Tee-Object -FilePath $log -Append
    Step "3/3 second player model (qwen2.5:7b, local)" @("run_until_done.py", "--config", "config.ollama.json", "--script", "run_human_control.py", "--v2", "--workers", "2", "--script-args=--tag=_ollama")
}

"`n=== all done $(Get-Date). Tell Claude: 'upgrades finished' (the log is upgrades_log.txt)" | Tee-Object -FilePath $log -Append
