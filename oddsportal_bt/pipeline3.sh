#!/usr/bin/env bash
# Final sweep after pipeline2: re-run every preset (cached pages are instant) to pick up leagues
# skipped by network drops, fetch their odds, and write the final report.
cd "$(dirname "$0")"
log() { echo "[$(date '+%Y-%m-%d %H:%M')] $*" | tee -a pipeline_log.txt; }
while ! grep -q "pipeline2 done" pipeline_log.txt 2>/dev/null; do sleep 120; done
log "stage 5: sweep for leagues skipped by network drops"
python -u collect.py preset football_top --seasons 4 >> pipeline_log.txt 2>&1
python -u collect.py preset basketball_top --seasons 4 >> pipeline_log.txt 2>&1
python -u collect.py preset football_second --seasons 2 >> pipeline_log.txt 2>&1
python -u collect.py odds --sport football --workers 2 >> pipeline_log.txt 2>&1
python -u collect.py odds --sport basketball --workers 2 >> pipeline_log.txt 2>&1
# reuse pipeline2's report() for the final report
eval "$(sed -n '/^report()/,/^}/p' pipeline2.sh)"
report final_all_data
log "pipeline3 done"
