Unicode true
RequestExecutionLevel user
SetCompressor /FINAL zlib
Name "SmartApp"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\SmartApp"
!include "MUI2.nsh"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"
Section
 SetOutPath "$INSTDIR"
 File /r "${INPUT}\*"
 WriteUninstaller "$INSTDIR\Uninstall.exe"
 IfSilent done
 CreateShortcut "$SMPROGRAMS\SmartApp.lnk" "$INSTDIR\SmartApp.exe"
 CreateShortcut "$DESKTOP\SmartApp.lnk" "$INSTDIR\SmartApp.exe"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\SmartApp" "DisplayName" "SmartApp"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\SmartApp" "UninstallString" '"$INSTDIR\Uninstall.exe"'
 Exec '"$INSTDIR\SmartApp.exe"'
 done:
SectionEnd
Section "Uninstall"
 !include "${REMOVE}"
 Delete "$INSTDIR\Uninstall.exe"
 RMDir "$INSTDIR"
 IfSilent done
 Delete "$SMPROGRAMS\SmartApp.lnk"
 Delete "$DESKTOP\SmartApp.lnk"
 DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\SmartApp"
 done:
SectionEnd
