#!/usr/bin/env bash
# Restarts pipeline2.sh if the collection stalls (no log/report/db change for 20 min) or dies.
# Exits when pipeline3 is done.
cd "$(dirname "$0")"
log() { echo "[$(date '+%Y-%m-%d %H:%M')] $*" | tee -a pipeline_log.txt; }
latest() { stat -c %Y pipeline_log.txt op_backtest.db reports/stage*.txt reports/final*.txt 2>/dev/null | sort -n | tail -1; }
running() { timeout 90 powershell -NoProfile -NonInteractive -Command "@(Get-CimInstance Win32_Process | Where-Object { \$_.Name -eq 'bash.exe' -and \$_.CommandLine -like '*bash.exe\" pipeline2.sh*' }).Count" < /dev/null | tr -dc '0-9'; }
restart() {
  timeout 120 powershell -NoProfile -NonInteractive -Command "Get-CimInstance Win32_Process | Where-Object { (\$_.Name -eq 'bash.exe' -and \$_.CommandLine -like '*bash.exe\" pipeline2.sh*') -or (\$_.Name -eq 'python.exe' -and \$_.CommandLine -like '*collect.py*') } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force -ErrorAction SilentlyContinue }" < /dev/null
  sleep 5
  log "watchdog: $1 -> restarting pipeline2"
  nohup bash pipeline2.sh > /dev/null 2>&1 &
}
while ! grep -q "pipeline3 done" pipeline_log.txt 2>/dev/null; do
  sleep 300
  echo "[$(date +%H:%M)] watchdog tick: running=$(running) idle=$(( ($(date +%s) - $(latest)) / 60 ))min"
  grep -q "pipeline2 done" pipeline_log.txt && continue   # pipeline3 handles the rest
  now=$(date +%s); last=$(latest)
  if [ "$(running)" = "0" ]; then restart "pipeline2 not running"
  elif [ $((now - last)) -gt 1200 ]; then restart "no progress for $(( (now-last)/60 )) min"
  fi
done
