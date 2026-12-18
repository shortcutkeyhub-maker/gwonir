#!/bin/sh
# 궈니르어 Windows 설치 파일 만들기 (리눅스/WSL)
# 필요: micromamba, mingw-w64, nsis   (예: sudo apt install mingw-w64 nsis)
set -e
cd "$(dirname "$0")"
ROOT=..
# 1) Windows용 파이썬 3.12 런타임 (conda-forge)
[ -d winpy ] || micromamba create -y -p ./winpy --platform win-64 -c conda-forge --override-channels "python=3.12" tk
# 2) 런처: gu.exe(python.exe 처럼), guw.exe(pythonw.exe 처럼), gu-editor.exe
cp $ROOT/src/gu.ico .
for spec in "gu:1::궈니르어" "guw:2:-mwindows:궈니르어 (창 없음)" "gu-editor:3:-mwindows:궈니르어 에디터"; do
  name=${spec%%:*}; rest=${spec#*:}; kind=${rest%%:*}; rest=${rest#*:}; flag=${rest%%:*}; desc=${rest#*:}
  printf '#define DESC "%s"\n#define ORIG "%s.exe"\n' "$desc" "$name" > ver.h
  sed '1a #include "ver.h"' res.rc > r.rc
  x86_64-w64-mingw32-windres -c 65001 r.rc -O coff -o r.o
  x86_64-w64-mingw32-gcc -O2 -s -municode -static -DGU_KIND=$kind $flag launcher.c r.o -o $name.exe
done
# 3) 설치 폴더 모으기
S=stage/Gwonir; rm -rf stage; mkdir -p $S/lib $S/예제
cp gu.exe guw.exe gu-editor.exe gu.ico $S/
cp $ROOT/README.md $S/
cp $ROOT/src/gwonir_core.py $ROOT/src/gu.py $ROOT/src/gu_editor.pyw $ROOT/src/setup_win.py $S/lib/
cp $ROOT/예제/*.gu $ROOT/게임/*.gu $S/예제/
cp -a winpy $S/runtime
R=$S/runtime
rm -rf $R/conda-meta $R/include $R/libs $R/bin $R/share $R/etc $R/Tools $R/Scripts $R/Library/include $R/Library/share
rm -rf $R/Lib/test $R/Lib/idlelib $R/Lib/turtledemo $R/Lib/tkinter/test $R/Lib/ensurepip/_bundled
if [ -d $R/lib/python3.12/site-packages ]; then mv $R/lib/python3.12/site-packages/* $R/Lib/site-packages/; rm -rf $R/lib; fi
find $R \( -name "*.pdb" -o -name "*.lib" -o -name "*.sh" \) -delete
find $R -name "__pycache__" -type d -prune -exec rm -rf {} +
# 4) 설치 파일 (지울 때 쓸 예제 목록도 만들어요)
for f in $ROOT/예제/*.gu $ROOT/게임/*.gu; do printf '  Delete "$INSTDIR\\예제\\%s"\n' "$(basename "$f")"; done > examples.nsh
LANG=C.UTF-8 makensis gwonir.nsi
echo "만들었어요: build/gwonir-1.0-setup.exe"
