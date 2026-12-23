<#
.SYNOPSIS
    Keep Tiga running: start it at sign-in, and again within five minutes if it has stopped.

.DESCRIPTION
    Registers one Windows scheduled task, "Tiga", for your own account (no administrator rights). It runs start_if_off.sh
    in WSL, which starts Tiga only when nothing answers on port 8000, so a copy you started yourself is left alone.
    The laptop still has to be awake: a sleeping laptop sends no mail.

.EXAMPLE
    .\autostart.ps1            install or update the task, and start Tiga now if it is off
    .\autostart.ps1 -Remove    take the task away (Tiga keeps running until you stop it)
    .\autostart.ps1 -DryRun    show what would be registered and change nothing
#>
param([switch]$Remove, [switch]$DryRun, [string]$Distro = "Ubuntu", [string]$Folder = "~/projects/TIGA")

$ErrorActionPreference = "Stop"
$name = "Tiga"

if ($Remove) {
    if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $name -Confirm:$false
        Write-Host "Removed. Tiga no longer starts by itself."
    } else { Write-Host "There is no '$name' task." }
    return
}

# conhost --headless: no window flashes up every five minutes. The script stays attached while Tiga runs, which also
# keeps WSL from shutting down under it, and the task never starts a second copy while the first is running.
$run = "--headless wsl.exe -d $Distro -e bash -lc `"exec $Folder/start_if_off.sh`""
$action = New-ScheduledTaskAction -Execute "conhost.exe" -Argument $run
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$signIn = New-ScheduledTaskTrigger -AtLogOn -User $user
$often = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 5)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

if ($DryRun) {
    Write-Host "Task '$name' for $user, at sign-in and every 5 minutes:"
    Write-Host "  conhost.exe $run"
    return
}
Register-ScheduledTask -TaskName $name -Action $action -Trigger $signIn, $often -Settings $settings -Principal $principal `
    -Description "Starts Tiga when it is off (TIGA/autostart.ps1)" -Force | Out-Null
Start-ScheduledTask -TaskName $name
Write-Host "Done. Tiga starts at sign-in and within 5 minutes if it stops. Open http://localhost:3000"
