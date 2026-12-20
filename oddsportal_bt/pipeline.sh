#!/usr/bin/env bash
# Full collection + report pipeline. Resumable: every HTTP response is cached and finished odds are skipped.
# Log: pipeline_log.txt   Reports: reports/*.txt
cd "$(dirname "$0")"
mkdir -p reports
log() { echo "[$(date '+%Y-%m-%d %H:%M')] $*" | tee -a pipeline_log.txt; }

report() {  # $1 = report name
  local out="reports/$1.txt"
  {
    echo "### generated $(date '+%Y-%m-%d %H:%M')"
    python collect.py status
    for sport in football basketball; do
      for fair in sharp avg; do
        python backtest.py scan --sport "$sport" --fair "$fair" --min-n 80 --top 30
      done
      # out-of-sample: last season vs this season
      python backtest.py scan --sport "$sport" --fair sharp --min-n 60 --top 25 --to 2026-07-15
      python backtest.py scan --sport "$sport" --fair sharp --min-n 60 --top 25 --from 2026-07-15
    done
    python backtest.py run strategies/football.json --acca 3 --by-league --min-league 40
    python backtest.py run strategies/basketball.json --acca 3 --by-league --min-league 40
    python backtest.py quick --sport football --market OU_FT --sel over --line 2.5 --min-prob 0.55 --max-prob 0.70 --fair sharp --by-league --min-league 40 --acca 3 --to 2026-07-15 --name "O2.5 55-70% LAST season"
    python backtest.py quick --sport football --market OU_FT --sel over --line 2.5 --min-prob 0.55 --max-prob 0.70 --fair sharp --by-league --min-league 40 --acca 3 --from 2026-07-15 --name "O2.5 55-70% THIS season"
  } > "$out" 2>&1
  log "report written: $out"
}

# wait for the running refresh (started earlier) to finish
while [ "$(grep -c 'saved' refresh_log.txt 2>/dev/null)" -lt 2 ]; do sleep 60; done
log "refresh finished"

log "stage 1: top football + basketball, current and last season"
python -u collect.py preset football_top --seasons 2 >> pipeline_log.txt 2>&1
python -u collect.py odds --sport football --workers 4 >> pipeline_log.txt 2>&1
python -u collect.py preset basketball_top --seasons 2 >> pipeline_log.txt 2>&1
python -u collect.py odds --sport basketball --workers 4 >> pipeline_log.txt 2>&1
report stage1_top_leagues

log "stage 2: second-tier football leagues, current and last season"
python -u collect.py preset football_second --seasons 2 >> pipeline_log.txt 2>&1
python -u collect.py odds --sport football --workers 4 >> pipeline_log.txt 2>&1
report stage2_with_second_tier
log "pipeline done"
