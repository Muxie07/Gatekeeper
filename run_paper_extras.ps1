# Extra paper jobs, run AFTER run_paper_experiments.ps1 has finished. Rs 0 (free tier).
#   cd "C:\Users\Mufeed\Downloads\haressed"
#   powershell -ExecutionPolicy Bypass -File .\run_paper_extras.ps1
# Ctrl+C is safe: finished calls are cached; run it again to continue.

$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot
$env:PYTHONIOENCODING = "utf-8"
$log = "paper_extras_log.txt"
"=== started $(Get-Date -Format o)" | Tee-Object -FilePath $log -Append
& powercfg /change standby-timeout-ac 0 2>&1 | Tee-Object -FilePath $log -Append
& powercfg /change hibernate-timeout-ac 0 2>&1 | Tee-Object -FilePath $log -Append

function Step($title, [string[]]$cmd) {
    for ($try = 1; $try -le 2; $try++) {
        "`n=== $title  try $try  START $(Get-Date -Format o)" | Tee-Object -FilePath $log -Append
        & python @cmd 2>&1 | Tee-Object -FilePath $log -Append
        $code = $LASTEXITCODE
        "=== $title  try $try  END $(Get-Date -Format o)  exit code $code" | Tee-Object -FilePath $log -Append
        if ($code -eq 0) { return 0 }
    }
    return $code
}

# AB: only the games the offline ablation could not decide, then the ablation again (offline)
Step "AB ablation games" @("run_until_done.py", "--config", "config.gemma.json", "--script", "run_ablation_games.py")
Step "AB ablation table" @("analyze_ablation.py")

# H3: the stopped third human candidate (iteration 1 replays from cache; only the hidden-cost variant is new)
Step "H3 third human candidate" @("run_until_done.py", "--config", "config.gemma.json", "--script", "run_human_control.py")

# Proposer check, then T1-v2 with the first proposer model that answers (new folder and phase; e0012-e0015 untouched)
"`n=== proposer check  $(Get-Date -Format o)" | Tee-Object -FilePath $log -Append
& python check_proposers.py 2>&1 | Tee-Object -FilePath $log -Append
$pc = $LASTEXITCODE
if ($pc -eq 0) { $cfg = "config.gemma.proposer38.json" } elseif ($pc -eq 3) { $cfg = "config.gemma.proposer36.json" } else { $cfg = "" }
if ($cfg -eq "") {
    "=== T1-v2 NOT RUN: neither gemini-3.8-flash nor gemini-3.6-flash answered (see proposer_check.json)" | Tee-Object -FilePath $log -Append
} else {
    Step "T1-v2 informed proposer ($cfg)" @("run_until_done.py", "--config", $cfg, "--script", "run_ai_informed.py", "--script-args=--out=acceptance_ai_v2 --phase=ai_informed_v2")
}

# Verify, commit, push
Step "verify records" @("-m", "gk.verify")
Step "unit tests" @("-m", "unittest", "discover", "-s", "tests")
$paths = @("acceptance_ablation", "ablation.json", "acceptance_human", "acceptance_ai_v2", "proposer_check.json",
           "acceptance_replicate", "acceptance_replicate_620", "acceptance_replicate_640", "acceptance_naive",
           "thinking_tokens.json", "paper_ollama_model.txt", "experiments.jsonl", "calls.jsonl", "usage_ledger.json") + (Get-ChildItem cache_*.jsonl | ForEach-Object { $_.Name })
foreach ($p in $paths) { if (Test-Path $p) { & git add -- $p 2>&1 | Tee-Object -FilePath $log -Append } }
& git commit -m "Paper extras: ablation games, third human candidate, proposer check, informed proposer v2" 2>&1 | Tee-Object -FilePath $log -Append
& git push 2>&1 | Tee-Object -FilePath $log -Append
& git rev-parse --short HEAD 2>&1 | Tee-Object -FilePath $log -Append
"`n=== all done $(Get-Date -Format o). Tell Claude: 'extras finished'" | Tee-Object -FilePath $log -Append
