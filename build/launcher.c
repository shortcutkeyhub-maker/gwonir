/* 궈니르어 실행기 런처: gu.exe / guw.exe / gu-editor.exe
 * 같은 폴더의 runtime\python(w).exe 로 lib\ 아래 스크립트를 실행합니다.
 * python.exe 와 py.exe 런처처럼, 인자는 그대로 넘기고 종료 코드도 그대로 돌려줍니다. */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <wchar.h>
#include <stdio.h>

#if GU_KIND == 3          /* gu-editor.exe */
#define GUI
#define TARGET_PY L"pythonw.exe"
#define TARGET_SCRIPT L"gu_editor.pyw"
#elif GU_KIND == 2        /* guw.exe (pythonw.exe 처럼 창 없이) */
#define GUI
#define TARGET_PY L"pythonw.exe"
#define TARGET_SCRIPT L"gu.py"
#else                     /* gu.exe (python.exe 처럼) */
#define TARGET_PY L"python.exe"
#define TARGET_SCRIPT L"gu.py"
#endif

static const wchar_t *skip_arg0(const wchar_t *cl) {
    int q = 0;
    while (*cl && (q || (*cl != L' ' && *cl != L'\t'))) { if (*cl == L'"') q = !q; cl++; }
    while (*cl == L' ' || *cl == L'\t') cl++;
    return cl;
}

static void fail(const wchar_t *msg, const wchar_t *path) {
    wchar_t buf[40000];
    swprintf(buf, 40000, L"%ls\n%ls", msg, path);
#ifdef GUI
    MessageBoxW(NULL, buf, L"궈니르어", MB_ICONERROR);
#else
    HANDLE h = GetStdHandle(STD_ERROR_HANDLE); DWORD w;
    if (!WriteConsoleW(h, buf, (DWORD)wcslen(buf), &w, NULL)) {
        char u[120000]; int n = WideCharToMultiByte(CP_UTF8, 0, buf, -1, u, sizeof u, NULL, NULL);
        if (n > 1) WriteFile(h, u, n - 1, &w, NULL);
    }
    WriteConsoleW(h, L"\n", 1, &w, NULL);
#endif
}

static int run(void) {
    static wchar_t dir[32768], py[33000], script[33000], tcl[33000], tk[33000];
    DWORD n = GetModuleFileNameW(NULL, dir, 32768);
    if (!n || n >= 32768) return 101;
    wchar_t *p = wcsrchr(dir, L'\\'); if (p) *p = 0;
    swprintf(py, 33000, L"%ls\\runtime\\%ls", dir, TARGET_PY);
    swprintf(script, 33000, L"%ls\\lib\\%ls", dir, TARGET_SCRIPT);
    swprintf(tcl, 33000, L"%ls\\runtime\\Library\\lib\\tcl8.6", dir);
    swprintf(tk, 33000, L"%ls\\runtime\\Library\\lib\\tk8.6", dir);
    if (GetFileAttributesW(py) == INVALID_FILE_ATTRIBUTES) { fail(L"궈니르어 런타임을 찾을 수 없어요. 다시 설치해 주세요.", py); return 103; }
    if (GetFileAttributesW(script) == INVALID_FILE_ATTRIBUTES) { fail(L"궈니르어 파일을 찾을 수 없어요. 다시 설치해 주세요.", script); return 103; }
    SetEnvironmentVariableW(L"TCL_LIBRARY", tcl);
    SetEnvironmentVariableW(L"TK_LIBRARY", tk);
    SetEnvironmentVariableW(L"GWONIR_HOME", dir);

    const wchar_t *args = skip_arg0(GetCommandLineW());
    size_t len = wcslen(py) + wcslen(script) + wcslen(args) + 64;
    wchar_t *cmd = (wchar_t *)HeapAlloc(GetProcessHeap(), 0, len * sizeof(wchar_t));
    if (!cmd) return 102;
    /* -I: 사용자 PYTHON* 환경 변수와 섞이지 않게, -X utf8: 파일을 UTF-8로, -u: 출력 바로 보내기 */
    swprintf(cmd, len, L"\"%ls\" -I -X utf8 -u \"%ls\" %ls", py, script, args);

    HANDLE job = CreateJobObjectW(NULL, NULL);
    if (job) {
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION info; ZeroMemory(&info, sizeof info);
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK;
        SetInformationJobObject(job, JobObjectExtendedLimitInformation, &info, sizeof info);
    }
#ifndef GUI
    SetConsoleCtrlHandler(NULL, TRUE); /* Ctrl+C 는 자식(파이썬)이 받도록 */
#endif
    STARTUPINFOW si; PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof si); si.cb = sizeof si;
    if (!CreateProcessW(py, cmd, NULL, NULL, TRUE, CREATE_UNICODE_ENVIRONMENT, NULL, NULL, &si, &pi)) {
        fail(L"궈니르어를 시작하지 못했어요.", py); return 104;
    }
    if (job) AssignProcessToJobObject(job, pi.hProcess);
    CloseHandle(pi.hThread);
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD rc = 0; GetExitCodeProcess(pi.hProcess, &rc);
    CloseHandle(pi.hProcess);
    return (int)rc;
}

#ifdef GUI
int WINAPI wWinMain(HINSTANCE a, HINSTANCE b, LPWSTR c, int d) { (void)a; (void)b; (void)c; (void)d; return run(); }
#else
int wmain(void) { return run(); }
#endif
