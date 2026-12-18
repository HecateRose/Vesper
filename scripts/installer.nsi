Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"
!ifndef VESPER_VERSION
 !error "Build via scripts/package.py so all artifacts use package.json"
!endif
!ifndef VESPER_BUILD
 !error "Missing isolated staging directory"
!endif
!define VESPER_OUTPUT "..\build\${VESPER_BUILD}"
Name "Vesper"
OutFile "${VESPER_OUTPUT}\Vesper-Setup-${VESPER_VERSION}-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\Vesper"
RequestExecutionLevel user
SetCompressor /SOLID lzma
Icon "..\src-tauri\icon.ico"
UninstallIcon "..\src-tauri\icon.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\Vesper.exe"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "TradChinese"
LangString WebError ${LANG_SIMPCHINESE} "需要 Microsoft Edge WebView2 Runtime。现在打开微软下载页吗？"
LangString WebError ${LANG_TRADCHINESE} "需要 Microsoft Edge WebView2 Runtime。現在開啟微軟下載頁嗎？"
LangString WebError ${LANG_ENGLISH} "Microsoft Edge WebView2 Runtime is required. Open the Microsoft download page?"
LangString FolderError ${LANG_SIMPCHINESE} "请选择空目录，避免覆盖已有文件。"
LangString FolderError ${LANG_TRADCHINESE} "請選擇空資料夾，以免覆寫既有檔案。"
LangString FolderError ${LANG_ENGLISH} "Choose an empty folder to avoid overwriting existing files."
Function .onInit
 ReadRegStr $0 HKLM "SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
 StrCmp $0 "" 0 ready
 ReadRegStr $0 HKCU "SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
 StrCmp $0 "" 0 ready
 MessageBox MB_YESNO "$(WebError)" /SD IDNO IDNO abortinstall
 ExecShell "open" "https://developer.microsoft.com/microsoft-edge/webview2/"
 abortinstall:
 Abort
 ready:
FunctionEnd
Section "Vesper"
 IfFileExists "$INSTDIR\Uninstall-Vesper.exe" ok
 IfFileExists "$INSTDIR\*.*" 0 ok
 MessageBox MB_OK "$(FolderError)" /SD IDOK
 Abort
 ok:
 SetOutPath "$INSTDIR"
 File /r "${VESPER_OUTPUT}\Vesper-${VESPER_VERSION}-x64\*.*"
 WriteUninstaller "$INSTDIR\Uninstall-Vesper.exe"
 CreateShortcut "$SMPROGRAMS\Vesper.lnk" "$INSTDIR\Vesper.exe"
 CreateShortcut "$DESKTOP\Vesper.lnk" "$INSTDIR\Vesper.exe"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Vesper" "DisplayName" "Vesper"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Vesper" "DisplayVersion" "${VESPER_VERSION}"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Vesper" "DisplayIcon" "$INSTDIR\Vesper.exe"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Vesper" "UninstallString" '"$INSTDIR\Uninstall-Vesper.exe"'
SectionEnd
Section "Uninstall"
 DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Vesper"
 DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "Vesper"
 Delete "$SMPROGRAMS\Vesper.lnk"
 Delete "$DESKTOP\Vesper.lnk"
 !include "${VESPER_OUTPUT}\uninstall-list.nsh"
 Delete "$INSTDIR\Uninstall-Vesper.exe"
 RMDir "$INSTDIR"
SectionEnd