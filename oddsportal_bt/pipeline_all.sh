#!/usr/bin/env bash
# Stage A "quick" download for EVERY OddsPortal league (sitemap list in all_leagues_<sport>.json):
# 4 seasons of archive pages = scores + closing 1X2 / moneyline per bookmaker (enough to test the favourite rules).
# Resumable: finished leagues are listed in all_leagues_done.txt. Run with:  nohup bash pipeline_all.sh &
cd "$(dirname "$0")"
LOG=all_leagues_log.txt
log() { echo "[$(date '+%Y-%m-%d %H:%M')] $*" | tee -a $LOG; }
touch all_leagues_done.txt
log "pipeline_all start"
for sport in football basketball; do
  python -c "import json;print('\n'.join(json.load(open('all_leagues_$sport.json'))))" | tr -d '\r' | while read -r lg; do
    grep -qxF "$lg" all_leagues_done.txt && continue
    log "$lg"
    if timeout 2400 python -u collect.py league "${lg#/}" --seasons 4 >> $LOG 2>&1; then
      echo "$lg" >> all_leagues_done.txt
    else
      log "  ! failed or timed out: $lg (will retry on the next run)"
    fi
  done
done
log "pipeline_all done"
