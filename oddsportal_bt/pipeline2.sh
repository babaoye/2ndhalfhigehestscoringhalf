#!/usr/bin/env bash
# Stage 3+: more history after pipeline.sh finishes. Resumable (cached HTTP, finished odds skipped).
cd "$(dirname "$0")"
mkdir -p reports
log() { echo "[$(date '+%Y-%m-%d %H:%M')] $*" | tee -a pipeline_log.txt; }

report() {
  local out="reports/$1.txt"
  {
    echo "### generated $(date '+%Y-%m-%d %H:%M')"
    python collect.py status
    for sport in football basketball; do
      for fair in sharp avg; do
        python backtest.py scan --sport "$sport" --fair "$fair" --min-n 150 --top 30
      done
      # walk-forward: older seasons vs the newest two
      python backtest.py scan --sport "$sport" --fair sharp --min-n 100 --top 25 --to 2025-07-15
      python backtest.py scan --sport "$sport" --fair sharp --min-n 100 --top 25 --from 2025-07-15
    done
    python backtest.py run strategies/football.json --acca 3 --by-league --min-league 60
    python backtest.py run strategies/basketball.json --acca 3 --by-league --min-league 60
    for win in "--to 2025-07-15" "--from 2025-07-15 --to 2026-07-15" "--from 2026-07-15"; do
      python backtest.py quick --sport football --market OU_FT --sel over --line 2.5 --min-prob 0.55 --max-prob 0.70 \
        --fair sharp --by-league --min-league 40 --acca 3 $win --name "O2.5 55-70% [$win]"
    done
  } > "$out" 2>&1
  log "report written: $out"
}

while ! grep -q "pipeline done" pipeline_log.txt 2>/dev/null; do sleep 120; done

log "stage 3: top football + basketball, 4 seasons back"
python -u collect.py preset football_top --seasons 4 >> pipeline_log.txt 2>&1
python -u collect.py odds --sport football --workers 8 >> pipeline_log.txt 2>&1
python -u collect.py preset basketball_top --seasons 4 >> pipeline_log.txt 2>&1
python -u collect.py odds --sport basketball --workers 8 >> pipeline_log.txt 2>&1

log "stage 4: retry pass for anything that failed"
python -u collect.py odds --sport football --workers 8 >> pipeline_log.txt 2>&1
python -u collect.py odds --sport basketball --workers 8 >> pipeline_log.txt 2>&1
report stage3_four_seasons
log "pipeline2 done"
