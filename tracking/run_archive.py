"""Runner for the scheduled task "Betting odds archive": runs archive.py (save + status) with no console window,
appending all output to archive/archive_log.txt."""
import os, runpy, sys, traceback
from datetime import datetime
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
log = open(os.path.join(HERE, 'archive', 'archive_log.txt'), 'a', encoding='utf-8', buffering=1)
sys.stdout = sys.stderr = log
print(f"==== {datetime.now():%Y-%m-%d %H:%M} Lagos")
sys.argv = ['archive.py']
try:
    runpy.run_path(os.path.join(HERE, 'archive.py'), run_name='__main__')
except SystemExit as e:
    if e.code not in (None, 0): print("stopped:", e.code)
except Exception:
    traceback.print_exc()
