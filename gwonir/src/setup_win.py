# -*- coding: utf-8 -*-
"""궈니르어 설치 도우미 (Windows). 설치 프로그램(setup.exe)이 부릅니다.

  setup_win.py install [--path] [--assoc]
  setup_win.py uninstall

설치 폴더는 이 파일이 있는 lib 폴더의 바로 위 폴더예요.
관리자 권한 없이 현재 사용자(HKCU)에만 씁니다.
"""
import ctypes
import os
import sys
import winreg

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GU = os.path.join(HOME, "gu.exe")
EDITOR = os.path.join(HOME, "gu-editor.exe")
ICO = os.path.join(HOME, "gu.ico")
TEMPLATE = os.path.join(HOME, "lib", "새 파일.gu")
PROGID = "Gwonir.File"
H = winreg.HKEY_CURRENT_USER
C = r"Software\Classes"
APP_PATHS = r"Software\Microsoft\Windows\CurrentVersion\App Paths"


def set_key(path, values):
    with winreg.CreateKeyEx(H, path, 0, winreg.KEY_WRITE) as k:
        for name, val in values.items():
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)


def del_tree(path):
    try:
        with winreg.OpenKey(H, path, 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
            while True:
                try:
                    sub = winreg.EnumKey(k, 0)
                except OSError:
                    break
                del_tree(path + "\\" + sub)
        winreg.DeleteKey(H, path)
    except OSError:
        pass


def broadcast():
    res = ctypes.c_ulong()
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "Environment", 2, 5000, ctypes.byref(res))
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)


def _norm(p):
    return os.path.normcase(os.path.expandvars(p).rstrip("\\"))


def path_edit(add):
    with winreg.CreateKeyEx(H, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
        try:
            cur, kind = winreg.QueryValueEx(k, "Path")
        except FileNotFoundError:
            cur, kind = "", winreg.REG_EXPAND_SZ
        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
            kind = winreg.REG_EXPAND_SZ
        parts = [p for p in cur.split(";") if p and _norm(p) != _norm(HOME)]
        if add:
            parts.insert(0, HOME)
        winreg.SetValueEx(k, "Path", 0, kind, ";".join(parts))


def install(with_path, with_assoc):
    with open(TEMPLATE, "w", encoding="utf-8", newline="\n") as f:
        f.write("권일아 시작해\n\n권일아 끝내\n")
    for exe in ("gu.exe", "guw.exe", "gu-editor.exe"):
        set_key(rf"{APP_PATHS}\{exe}", {"": os.path.join(HOME, exe), "Path": HOME})
    if with_assoc:
        set_key(rf"{C}\.gu", {"": PROGID, "Content Type": "text/plain", "PerceivedType": "text"})
        set_key(rf"{C}\.gu\ShellNew", {"FileName": TEMPLATE})
        set_key(rf"{C}\{PROGID}", {"": "궈니르어 코드", "FriendlyTypeName": "궈니르어 코드"})
        set_key(rf"{C}\{PROGID}\DefaultIcon", {"": f"{ICO},0"})
        set_key(rf"{C}\{PROGID}\shell", {"": "open"})
        set_key(rf"{C}\{PROGID}\shell\open", {"": "실행"})
        set_key(rf"{C}\{PROGID}\shell\open\command", {"": f'"{GU}" --pause "%1"'})
        set_key(rf"{C}\{PROGID}\shell\edit", {"": "궈니르어 에디터로 편집", "Icon": f"{ICO},0"})
        set_key(rf"{C}\{PROGID}\shell\edit\command", {"": f'"{EDITOR}" "%1"'})
        for base, arg in ((r"Directory\shell", "%1"), (r"Directory\Background\shell", "%V")):
            set_key(rf"{C}\{base}\Gwonir", {"": "궈니르어 에디터로 열기", "Icon": f"{ICO},0"})
            set_key(rf"{C}\{base}\Gwonir\command", {"": f'"{EDITOR}" "{arg}"'})
        set_key(rf"{C}\Applications\gu-editor.exe\SupportedTypes", {".gu": "", ".py": "", ".txt": ""})
        try:  # 예전에 .gu를 다른 프로그램으로 열도록 골라 둔 선택 지우기
            winreg.DeleteKey(H, r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.gu\UserChoice")
        except OSError:
            pass
    if with_path:
        path_edit(True)
    broadcast()


def uninstall():
    for k in (rf"{C}\.gu", rf"{C}\{PROGID}", rf"{C}\Directory\shell\Gwonir", rf"{C}\Directory\Background\shell\Gwonir",
              rf"{C}\Applications\gu-editor.exe", rf"{APP_PATHS}\gu.exe", rf"{APP_PATHS}\guw.exe",
              rf"{APP_PATHS}\gu-editor.exe"):
        del_tree(k)
    path_edit(False)
    broadcast()


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["install"]:
        install("--path" in a, "--assoc" in a)
    elif a[:1] == ["uninstall"]:
        uninstall()
    else:
        print(__doc__)
        sys.exit(2)
