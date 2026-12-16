# Register two logon tasks: study server + QQ reminder loop.
# Re-run this file any time to reset them:  pwsh -File server\register-tasks.ps1
$ErrorActionPreference = 'Stop'

$project = 'C:\Users\24652\Desktop\projects\study'
$python  = 'C:\Users\24652\AppData\Local\Programs\Python\Python313\python.exe'
$pythonw = 'C:\Users\24652\AppData\Local\Programs\Python\Python313\pythonw.exe'
$user    = "$env:COMPUTERNAME\$env:USERNAME"

$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$trigger   = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings  = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit ([TimeSpan]::Zero)

# 1) server/app.py, hidden window, logs appended to data\server-out.txt
$serverCmd = "Set-Location '$project'; & '$python' 'server\app.py' >> 'data\server-out.txt' 2>> 'data\server-err.txt'"
$serverAction = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command `"$serverCmd`"" `
    -WorkingDirectory $project
Register-ScheduledTask -TaskName 'StudyCheckServer' -Action $serverAction -Trigger $trigger `
    -Settings $settings -Principal $principal -Force `
    -Description 'Study check-in server on 127.0.0.1:8787' | Out-Null
Write-Output 'registered: StudyCheckServer'

# 2) nudge.py --loop under pythonw (no console window)
$nudgeAction = New-ScheduledTaskAction -Execute $pythonw `
    -Argument "`"$project\server\nudge.py`" --loop" `
    -WorkingDirectory $project
Register-ScheduledTask -TaskName 'StudyQQNudge' -Action $nudgeAction -Trigger $trigger `
    -Settings $settings -Principal $principal -Force `
    -Description 'QQ study reminder loop: 12:30 / 17:30 / 21:30' | Out-Null
Write-Output 'registered: StudyQQNudge'

Get-ScheduledTask -TaskName 'StudyCheckServer', 'StudyQQNudge' |
    Select-Object TaskName, State |
    Format-Table -AutoSize | Out-String
