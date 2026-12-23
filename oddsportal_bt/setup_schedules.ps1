# Creates (or re-creates) the Windows scheduled tasks that collect data every day. Run once per computer:
#   pwsh -File oddsportal_bt\setup_schedules.ps1
# Times are the PC's local time (Lagos). A run missed while the PC was off starts when it is next on.
$dir = $PSScriptRoot
$py = (Get-Command python -ErrorAction Stop).Source

function New-Launcher($name, $script, $log, $note) {
    Set-Content "$dir\$name" -Encoding ascii -Value @"
@echo off
rem $note
cd /d "%~dp0"
echo ==== %date% %time% >> $log
"$py" -u $script >> $log 2>&1
"@
}
New-Launcher run_sporty_archive.cmd sporty_archive.py sporty_archive_log.txt "Saves every SportyBet market and price for games in the next 14 hours (sporty_archive.py)."
New-Launcher run_sr_results.cmd sr_results.py sr_results_log.txt "Saves Sportradar results for every finished game in the SportyBet price archive (sr_results.py)."

$tasks = @(
    @{ Name = "SportyBet price archive 0900"; At = "09:00"; Cmd = "run_sporty_archive.cmd"; Hours = 2 },
    @{ Name = "SportyBet price archive 1300"; At = "13:00"; Cmd = "run_sporty_archive.cmd"; Hours = 2 },
    @{ Name = "SportyBet price archive 1700"; At = "17:00"; Cmd = "run_sporty_archive.cmd"; Hours = 2 },
    @{ Name = "SportyBet price archive 1930"; At = "19:30"; Cmd = "run_sporty_archive.cmd"; Hours = 2 },
    @{ Name = "Sportradar results saver 0600"; At = "06:00"; Cmd = "run_sr_results.cmd"; Hours = 3 }
)
foreach ($t in $tasks) {
    $act = New-ScheduledTaskAction -Execute "$dir\$($t.Cmd)" -WorkingDirectory $dir
    $set = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours $t.Hours) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName $t.Name -Action $act -Trigger (New-ScheduledTaskTrigger -Daily -At $t.At) -Settings $set -Force | Out-Null
    "{0}: next run {1}" -f $t.Name, (Get-ScheduledTask -TaskName $t.Name | Get-ScheduledTaskInfo).NextRunTime
}

# Halftime price logger (ht_logger.py): every 5 minutes, all day. Runs with pythonw (no console window popping up every
# 5 minutes); the script writes its own log to ht_logger_log.txt.
$pyw = Join-Path (Split-Path $py) "pythonw.exe"
$act = New-ScheduledTaskAction -Execute $pyw -Argument "-u ht_logger.py --log=ht_logger_log.txt" -WorkingDirectory $dir
$trg = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 5)
$set = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 4) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "SportyBet halftime logger" -Action $act -Trigger $trg -Settings $set -Force | Out-Null
"SportyBet halftime logger: next run {0}" -f (Get-ScheduledTask -TaskName "SportyBet halftime logger" | Get-ScheduledTaskInfo).NextRunTime
