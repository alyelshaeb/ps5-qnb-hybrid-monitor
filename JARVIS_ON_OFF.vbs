Option Explicit
Dim shell, fso, baseDir, flagPath, toggleScript, choice, cmd, nl
nl = vbCrLf
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
flagPath = baseDir & "\SYSTEM_PAUSED.flag"
toggleScript = baseDir & "\jarvis_toggle.ps1"

If fso.FileExists(flagPath) Then
    choice = MsgBox( _
        "JARVIS & all PS5 / SSD watchers are currently OFF (Paused)." & nl & nl & _
        "Click YES to turn everything back ON.", _
        vbYesNo + vbQuestion, _
        "JARVIS Master Switch (Currently OFF)" _
    )
    If choice = vbYes Then
        cmd = "powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & toggleScript & """ -Action On"
        shell.Run cmd, 0, True
        MsgBox _
            "JARVIS is now ON (Running)!" & nl & nl & _
            "All laptop watchers, Jarvis call listener, online backup, and Telegram alerts are active again.", _
            vbInformation, _
            "JARVIS Master Switch — ON"
    End If
Else
    choice = MsgBox( _
        "JARVIS & all PS5 / SSD watchers are currently ON (Running)." & nl & nl & _
        "Click YES to turn everything OFF (Pause).", _
        vbYesNo + vbQuestion, _
        "JARVIS Master Switch (Currently ON)" _
    )
    If choice = vbYes Then
        cmd = "powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & toggleScript & """ -Action Off"
        shell.Run cmd, 0, True
        MsgBox _
            "JARVIS is now OFF (Paused)." & nl & nl & _
            "All laptop watchers, Jarvis call listener, online backup, and Telegram alerts are paused.", _
            vbInformation, _
            "JARVIS Master Switch — OFF"
    End If
End If
