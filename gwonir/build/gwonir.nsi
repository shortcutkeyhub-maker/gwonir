Unicode true
ManifestDPIAware true
SetCompressor /SOLID lzma
RequestExecutionLevel user

!define NAME "궈니르어"
!define VERSION "1.0.0"
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Gwonir"

Name "${NAME} ${VERSION}"
OutFile "gwonir-1.0-setup.exe"
InstallDir "$LOCALAPPDATA\Programs\Gwonir"
InstallDirRegKey HKCU "Software\Gwonir" "InstallDir"
BrandingText "궈니르어 ${VERSION}"

VIProductVersion "1.0.0.0"
VIAddVersionKey /LANG=1042 "ProductName" "궈니르어"
VIAddVersionKey /LANG=1042 "FileDescription" "궈니르어 설치"
VIAddVersionKey /LANG=1042 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1042 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1042 "LegalCopyright" "궈니르어"

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "Sections.nsh"

!define MUI_ICON "gu.ico"
!define MUI_UNICON "gu.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "궈니르어 ${VERSION} 설치"
!define MUI_WELCOMEPAGE_TEXT "파이썬과 1:1로 대응하는 한국어 프로그래밍 언어, 궈니르어를 설치합니다.$\r$\n$\r$\n설치하면:$\r$\n  • cmd에서 gu 를 쳐서 바로 쓸 수 있어요 (python 처럼)$\r$\n  • .gu 파일을 더블클릭하면 실행돼요$\r$\n  • 궈니르어 에디터가 함께 설치돼요$\r$\n$\r$\n파이썬이 따로 없어도 돼요. 관리자 권한도 필요 없어요."
!define MUI_COMPONENTSPAGE_SMALLDESC
!define MUI_FINISHPAGE_RUN "$INSTDIR\gu-editor.exe"
!define MUI_FINISHPAGE_RUN_TEXT "궈니르어 에디터 열기"
!define MUI_FINISHPAGE_TEXT "설치가 끝났어요.$\r$\n$\r$\n새 cmd 창을 열고 gu 를 쳐 보세요.$\r$\n예제는 설치 폴더의 '예제' 폴더에 있어요."

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Korean"

Section "궈니르어 (필수)" SecCore
  SectionIn RO
  ; 예전 버전이 있으면 프로그램 파일만 바꿉니다 (예제는 사용자가 고쳤을 수 있으니 그대로)
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\lib"
  SetOutPath "$INSTDIR"
  File "stage\Gwonir\gu.exe"
  File "stage\Gwonir\guw.exe"
  File "stage\Gwonir\gu-editor.exe"
  File "stage\Gwonir\gu.ico"
  File "stage\Gwonir\README.md"
  File /r "stage\Gwonir\runtime"
  File /r "stage\Gwonir\lib"
  SetOverwrite off
  File /r "stage\Gwonir\예제"
  SetOverwrite on
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "Software\Gwonir" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "Software\Gwonir" "Version" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "궈니르어 ${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "Publisher" "궈니르어"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\gu.ico"
  WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${UNKEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1
  CreateDirectory "$SMPROGRAMS\궈니르어"
  CreateShortCut "$SMPROGRAMS\궈니르어\궈니르어 에디터.lnk" "$INSTDIR\gu-editor.exe" "" "$INSTDIR\gu.ico" 0
  CreateShortCut "$SMPROGRAMS\궈니르어\궈니르어 (대화형).lnk" "$INSTDIR\gu.exe" "" "$INSTDIR\gu.ico" 0
  CreateShortCut "$SMPROGRAMS\궈니르어\예제 폴더.lnk" "$INSTDIR\예제"
  CreateShortCut "$SMPROGRAMS\궈니르어\궈니르어 지우기.lnk" "$INSTDIR\uninstall.exe"
SectionEnd

Section "gu 를 PATH에 추가 (cmd에서 gu 로 실행)" SecPath
SectionEnd

Section ".gu 파일 연결 (더블클릭 실행, 오른쪽 메뉴)" SecAssoc
SectionEnd

Section /o "바탕화면에 에디터 바로가기" SecDesk
  CreateShortCut "$DESKTOP\궈니르어 에디터.lnk" "$INSTDIR\gu-editor.exe" "" "$INSTDIR\gu.ico" 0
SectionEnd

Section "-레지스트리"
  StrCpy $0 ""
  ${If} ${SectionIsSelected} ${SecPath}
    StrCpy $0 "$0 --path"
  ${EndIf}
  ${If} ${SectionIsSelected} ${SecAssoc}
    StrCpy $0 "$0 --assoc"
  ${EndIf}
  DetailPrint "설정을 적용하는 중…"
  nsExec::ExecToLog '"$INSTDIR\runtime\python.exe" -I -X utf8 "$INSTDIR\lib\setup_win.py" install $0'
  Pop $1
  ${If} $1 != "0"
    MessageBox MB_ICONEXCLAMATION "설정 일부를 적용하지 못했어요 (코드 $1).$\r$\n궈니르어는 설치 폴더의 gu.exe 로 쓸 수 있어요."
  ${EndIf}
  DetailPrint "파이썬 라이브러리를 미리 컴파일하는 중… (처음 실행이 빨라져요)"
  nsExec::ExecToLog '"$INSTDIR\runtime\python.exe" -I -m compileall -q -j 0 "$INSTDIR\runtime\Lib" "$INSTDIR\lib"'
  Pop $1
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecCore} "실행기(gu.exe, guw.exe), 에디터, 파이썬 3.12 런타임, 예제"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecPath} "어느 폴더의 cmd에서든 gu 를 칠 수 있게 사용자 PATH에 설치 폴더를 넣어요."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecAssoc} ".gu 더블클릭 → 실행, 오른쪽 메뉴 '궈니르어 에디터로 편집', '새로 만들기 > 궈니르어 코드', 폴더에서 '궈니르어 에디터로 열기'"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesk} "바탕화면에 궈니르어 에디터 바로가기를 만들어요."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  nsExec::ExecToLog '"$INSTDIR\runtime\python.exe" -I -X utf8 "$INSTDIR\lib\setup_win.py" uninstall'
  Pop $0
  Delete "$DESKTOP\궈니르어 에디터.lnk"
  RMDir /r "$SMPROGRAMS\궈니르어"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\lib"
  Delete "$INSTDIR\gu.exe"
  Delete "$INSTDIR\guw.exe"
  Delete "$INSTDIR\gu-editor.exe"
  Delete "$INSTDIR\gu.ico"
  Delete "$INSTDIR\README.md"
  Delete "$INSTDIR\uninstall.exe"
  ; 예제 폴더는 사용자가 만든 파일이 있을 수 있어서 비어 있을 때만 지워요
  !include "examples.nsh"
  RMDir "$INSTDIR\예제"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNKEY}"
  DeleteRegKey HKCU "Software\Gwonir"
SectionEnd
