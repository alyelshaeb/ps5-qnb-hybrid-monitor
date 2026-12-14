Option Explicit
Dim shell, args, i, cmd, fso
Set fso = CreateObject("Scripting.FileSystemObject")
If fso.FileExists(fso.GetParentFolderName(WScript.ScriptFullName) & "\SYSTEM_PAUSED.flag") Then WScript.Quit 0
Set shell = CreateObject("WScript.Shell")
Set args = WScript.Arguments
If args.Count < 1 Then WScript.Quit 1
cmd = "powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & args(0) & """"
For i = 1 To args.Count - 1
    cmd = cmd & " " & args(i)
Next
shell.Run cmd, 0, False
