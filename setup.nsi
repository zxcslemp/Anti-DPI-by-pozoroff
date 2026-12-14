Unicode true
!include "MUI2.nsh"
!include "x64.nsh"
Name "Pozorof Anti-DPI"
VIProductVersion "0.6.0.0"
VIAddVersionKey "ProductName" "Pozorof Anti-DPI"
VIAddVersionKey "FileDescription" "Pozorof Anti-DPI Setup"
VIAddVersionKey "FileVersion" "0.6.0.0"
VIAddVersionKey "ProductVersion" "0.6"
VIAddVersionKey "LegalCopyright" "Pozorof"
OutFile "Pozorof-Anti-DPI-Setup-x64.exe"
InstallDir "$PROGRAMFILES64\Pozorof Anti-DPI"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
!define MUI_ICON "anti_dpi_windows\pozorof.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\PozorofAntiDPI.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Запустить Pozorof Anti-DPI"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Russian"
Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "Нужна 64-разрядная версия Windows."
    Abort
  ${EndIf}
FunctionEnd
Section
  SetShellVarContext all
  SetRegView 64
  SetOutPath "$INSTDIR"
  File /r "payload\Pozorof-Anti-DPI\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\Pozorof Anti-DPI.lnk" "$INSTDIR\PozorofAntiDPI.exe"
  CreateShortcut "$DESKTOP\Pozorof Anti-DPI.lnk" "$INSTDIR\PozorofAntiDPI.exe"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\PozorofAntiDPI" "DisplayName" "Pozorof Anti-DPI"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\PozorofAntiDPI" "DisplayVersion" "0.6"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\PozorofAntiDPI" "DisplayIcon" "$INSTDIR\PozorofAntiDPI.exe"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\PozorofAntiDPI" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
  SetShellVarContext all
  SetRegView 64
  Delete "$SMPROGRAMS\Pozorof Anti-DPI.lnk"
  Delete "$DESKTOP\Pozorof Anti-DPI.lnk"
  DeleteRegKey HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\PozorofAntiDPI"
  Delete "$INSTDIR\PozorofAntiDPI.exe"
  Delete "$INSTDIR\README.md"
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\engine"
  RMDir /r "$INSTDIR\licenses"
  RMDir /r "$INSTDIR\third-party-source"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
