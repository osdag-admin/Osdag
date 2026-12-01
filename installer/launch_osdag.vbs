' Activates the conda env, then runs osdag.exe hidden.
' If activation or Osdag fails (non-zero exit code), a console window
' opens showing the captured output and the error code.

Option Explicit

Dim objShell, fso, q, root, activate, exe, logFile, cmd, exitCode, showCmd

Set objShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
q = Chr(34)

root = fso.GetParentFolderName(WScript.ScriptFullName)
activate = root & "\Scripts\activate.bat"
exe = root & "\Scripts\osdag.exe"
logFile = objShell.ExpandEnvironmentStrings("%TEMP%") & "\osdag_launch.log"

If Not fso.FileExists(activate) Then
    MsgBox "activate.bat not found:" & vbCrLf & activate, vbCritical, "Osdag"
    WScript.Quit 1
End If

' Clear the previous run's log
If fso.FileExists(logFile) Then
    On Error Resume Next
    fso.DeleteFile logFile, True
    On Error GoTo 0
End If

' Builds:
' cmd /c "(call "<root>\Scripts\activate.bat" "<root>" && "<root>\Scripts\osdag.exe") > "<log>" 2>&1"
cmd = "cmd /c " & q & _
      "(call " & q & activate & q & " " & q & root & q & _
      " && " & q & exe & q & ")" & _
      " > " & q & logFile & q & " 2>&1" & _
      q

objShell.CurrentDirectory = root

' 0 = hidden window, True = wait for it to finish so we get the exit code
exitCode = objShell.Run(cmd, 0, True)

If exitCode <> 0 Then
    ' Open a visible console showing what went wrong
    showCmd = "cmd /k " & q & _
              "title Osdag - launch error & type " & q & logFile & q & _
              " & echo. & echo ------------------------------------------- " & _
              " & echo Osdag exited with error code " & exitCode & _
              " & echo Log file: " & logFile & _
              q
    objShell.Run showCmd, 1, False
End If