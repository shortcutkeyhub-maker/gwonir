# -*- coding: utf-8 -*-
"""사용법: gu [옵션] [-c 명령 | -m 모듈 | 파일 | -] [인자...]

  gu                       대화형 모드 (한 줄씩 바로 실행)
  gu 파일.gu [인자...]     궈니르어 파일 실행 (.py 파일은 파이썬 그대로 실행)
  gu -c "명령"             명령 한 줄 실행  (예: gu -c "권일아 말해(1+2)")
  gu -m 모듈 [인자...]     모듈 실행        (예: gu -m pip install requests)
  gu -                     표준 입력에서 코드를 읽어 실행
  gu -i 파일.gu            실행이 끝나면 대화형 모드로
  gu -q                    대화형 모드 시작 문구 생략
  gu -V, --version         버전 보기
  gu -h, --help            이 도움말

궈니르어 전용:
  gu --check 파일.gu       실행하지 않고 오류·경고만 검사
  gu --py 파일.gu          바뀐 파이썬 코드 보여주기
  gu --to-py 파일.gu       같은 폴더에 파일.py로 저장
"""
import builtins
import importlib.abc
import importlib.util
import linecache
import os
import runpy
import sys
import traceback

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import gwonir_core as G  # noqa: E402
sys.path.remove(_HERE)

IS_WIN = os.name == "nt"


# ---------- 화면 출력 ----------
def _enable_color():
    if os.environ.get("NO_COLOR") or not sys.stderr.isatty():
        return False
    if IS_WIN:
        os.system("")  # Windows 콘솔에서 색 켜기
    return True


_COLOR = False


def _c(code, s):
    return f"\033[{code}m{s}\033[0m" if _COLOR else s


def red(s): return _c("91", s)
def yellow(s): return _c("93", s)
def dim(s): return _c("90", s)
def green(s): return _c("92", s)


def _setup_console(title=None):
    global _COLOR
    for s in (sys.stdout, sys.stderr, sys.stdin):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    _COLOR = _enable_color()
    if IS_WIN and title and sys.stdout.isatty():
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW(title)
        except Exception:
            pass


def _read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read().replace("\r\n", "\n")


def show_problems(path, src, problems, out=None):
    out = out or sys.stderr
    lines = src.split("\n")
    name = os.path.basename(path)
    for p in problems:
        tag = red("오류") if p.level == "e" else yellow("경고")
        print(f"{tag} {name} {p.line}번째 줄: {p.msg}", file=out)
        if 1 <= p.line <= len(lines) and lines[p.line - 1].strip():
            print(dim(f"    {p.line:>4} | ") + lines[p.line - 1].rstrip(), file=out)


def show_runtime(exc, out=None):
    out = out or sys.stderr
    tb = traceback.extract_tb(exc.__traceback__)
    mine = [f for f in tb if f.filename.endswith(".gu") or f.filename.startswith("<")]
    frames = [f for f in mine if f.filename != "<frozen runpy>"] or tb[-1:]
    print(red("실행 중 오류가 났어요."), file=out)
    for f in frames:
        print(dim(f"  {os.path.basename(f.filename)} {f.lineno}번째 줄"), file=out)
        text = linecache.getline(f.filename, f.lineno).rstrip()
        if text:
            print(f"      {text.strip()}", file=out)
    if isinstance(exc, SyntaxError):
        print(red(f"{type(exc).__name__}: {exc.msg}"), file=out)
    else:
        print(red(f"{type(exc).__name__}: {G.ko_runtime(exc)}"), file=out)
        if str(exc):
            print(dim(f"  (원문: {exc})"), file=out)


# ---------- .gu 코드 → 코드 객체 ----------
class GuSyntaxError(SyntaxError):
    pass


def compile_gu(path, src=None, require_frame=True):
    """궈니르어 코드를 검사하고 파이썬 코드 객체로 만듭니다. 오류가 있으면 GuSyntaxError."""
    src = _read(path) if src is None else src
    res = G.analyze(src, require_frame=require_frame)
    errs = res.errors
    if not errs:
        p = G.python_check(res.python, path)
        if p:
            errs = [p]
    if errs:
        e = GuSyntaxError(errs[0].msg, (path, errs[0].line, 1, None))
        e.problems, e.src = errs, src
        raise e
    if not path.startswith("<"):
        linecache.checkcache(path)
    else:  # -c, 표준 입력: 오류가 나면 원래 궈니르어 줄을 보여주려고 등록
        linecache.cache[path] = (len(src), None, src.splitlines(True), path)
    return compile(res.python, path, "exec")


# ---------- .gu 파일 불러오기 (권일아 가져와 내모듈) ----------
class _GuLoader(importlib.abc.Loader):
    def __init__(self, path):
        self.path = path

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        module.__file__ = self.path
        exec(compile_gu(self.path), module.__dict__)


class _GuFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        base = fullname.rpartition(".")[2]
        for d in (path or sys.path):
            d = d or os.getcwd()
            if not isinstance(d, str) or not os.path.isdir(d):
                continue
            f = os.path.join(d, base + ".gu")
            if os.path.isfile(f):
                return importlib.util.spec_from_file_location(fullname, f, loader=_GuLoader(f))
            pkg = os.path.join(d, base, "__init__.gu")
            if os.path.isfile(pkg):
                return importlib.util.spec_from_file_location(
                    fullname, pkg, loader=_GuLoader(pkg), submodule_search_locations=[os.path.join(d, base)])
        return None


def install_import_hook():
    if not any(isinstance(f, _GuFinder) for f in sys.meta_path):
        sys.meta_path.append(_GuFinder())


# ---------- 실행 ----------
def _main_globals(path):
    return {"__name__": "__main__", "__file__": path, "__builtins__": builtins, "__doc__": None,
            "__package__": None, "__spec__": None, "__loader__": None}


def _exec(fn):
    """fn()을 실행하고 (종료 코드, 전역 변수)를 돌려줍니다."""
    try:
        return 0, fn()
    except SystemExit as e:
        code = e.code
        if code is None:
            return 0, None
        if isinstance(code, int):
            return code, None
        print(code, file=sys.stderr)
        return 1, None
    except KeyboardInterrupt:
        print(yellow("\n멈췄어요. (Ctrl+C)"), file=sys.stderr)
        return 130, None
    except GuSyntaxError as e:
        show_problems(e.filename, e.src, e.problems)
        return 1, None
    except BaseException as e:  # noqa: B902
        show_runtime(e)
        return 1, None
    finally:
        try:
            sys.stdout.flush()
        except Exception:
            pass


def run_source(src, name, g, require_frame):
    code = compile_gu(name, src, require_frame)
    exec(code, g)
    return g


def run_file(path, args, inspect=False):
    path = os.path.abspath(path)
    sys.argv = [path] + list(args)
    sys.path.insert(0, os.path.dirname(path))
    install_import_hook()
    if path.lower().endswith(".py"):
        rc, g = _exec(lambda: runpy.run_path(path, run_name="__main__"))
    else:
        g0 = _main_globals(path)
        rc, g = _exec(lambda: run_source(_read(path), path, g0, True))
        g = g or g0
    if inspect:
        return repl(g, quiet=True)
    return rc


def run_command(cmd, args, inspect=False):
    sys.argv = ["-c"] + list(args)
    sys.path.insert(0, "")
    install_import_hook()
    g0 = _main_globals(None)
    rc, _ = _exec(lambda: run_source(cmd.replace("\\n", "\n"), "<명령>", g0, False))
    return repl(g0, quiet=True) if inspect else rc


def run_module(mod, args, inspect=False):
    sys.argv = [mod] + list(args)
    sys.path.insert(0, os.getcwd())
    install_import_hook()
    rc, g = _exec(lambda: runpy.run_module(mod, run_name="__main__", alter_sys=True))
    return repl(g or _main_globals(None), quiet=True) if inspect else rc


def run_stdin(args, inspect=False):
    sys.argv = ["-"] + list(args)
    sys.path.insert(0, "")
    install_import_hook()
    src = sys.stdin.read()
    g0 = _main_globals("<표준 입력>")
    rc, _ = _exec(lambda: run_source(src, "<표준 입력>", g0, True))
    return repl(g0, quiet=True) if inspect else rc


# ---------- 대화형 모드 ----------
def repl(g=None, quiet=False):
    import code

    class GuConsole(code.InteractiveConsole):
        def push(self, line, *a, **k):
            s = line.strip()
            if s == "권일아 끝내" and not self.buffer:
                raise SystemExit
            if s == "권일아 시작해" and not self.buffer:
                return False
            toks = G.scan(line)
            bad = [t for t in toks if t.err]
            if bad:
                for t in bad:
                    print(red("오류: ") + t.err, file=sys.stderr)
                self.resetbuffer()
                return False
            return super().push(G.translate_tokens(toks))

        def showsyntaxerror(self, *a, **k):
            e = sys.exc_info()[1]
            print(red("오류: ") + G.ko_syntax(getattr(e, "msg", str(e))), file=sys.stderr)

        def showtraceback(self, *a, **k):
            e = sys.exc_info()[1]
            print(red(f"{type(e).__name__}: {G.ko_runtime(e)}"), file=sys.stderr)
            if str(e):
                print(dim(f"  (원문: {e})"), file=sys.stderr)

    install_import_hook()
    if "" not in sys.path:
        sys.path.insert(0, "")
    sys.ps1, sys.ps2 = ">>> ", "... "
    banner = "" if quiet else (
        f"궈니르어 {G.VERSION} (파이썬 {sys.version.split()[0]} 기반) on {sys.platform}\n"
        "'권일아 도와줘()'로 도움말, '권일아 끝내' 또는 '권일아 나가()'로 끝내요.")
    try:
        import readline  # noqa: F401  (리눅스·맥: 화살표로 이전 줄)
    except ImportError:
        pass
    g = g if g is not None else _main_globals(None)
    try:
        GuConsole(locals=g).interact(banner=banner, exitmsg="")
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 0
    return 0


def _pause():
    print(dim("\n[아무 키나 누르면 창이 닫혀요]"), end="", flush=True)
    try:
        if IS_WIN:
            import msvcrt
            msvcrt.getwch()
        else:
            input()
    except Exception:
        pass


def _tool(mode, path):
    src = _read(path)
    res = G.analyze(src)
    probs = list(res.problems)
    if not res.errors:
        p = G.python_check(res.python, path)
        if p:
            probs.append(p)
    errs = [p for p in probs if p.level == "e"]
    if mode == "--check":
        if probs:
            show_problems(path, src, probs, sys.stdout)
        print(red(f"오류 {len(errs)}개") if errs else green("오류 없어요."), dim(f"(경고 {len(probs) - len(errs)}개)"))
        return 1 if errs else 0
    if errs:
        show_problems(path, src, errs)
        return 1
    if mode == "--py":
        print(res.python)
        return 0
    out = os.path.splitext(path)[0] + ".py"
    with open(out, "w", encoding="utf-8", newline="") as f:
        f.write(res.python)
    print(green(f"저장했어요: {out}"))
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    pause = "--pause" in argv
    if pause:
        argv.remove("--pause")
    inspect = quiet = False
    tool = None
    rc = 0
    title = "궈니르어"
    try:
        while argv and argv[0].startswith("-") and argv[0] != "-":
            a = argv.pop(0)
            if a in ("-h", "--help", "-?", "/?"):
                _setup_console(); print(__doc__.strip()); return 0
            if a in ("-V", "--version"):
                _setup_console(); print(f"궈니르어 {G.VERSION} (파이썬 {sys.version.split()[0]})"); return 0
            if a == "-i":
                inspect = True
            elif a == "-q":
                quiet = True
            elif a in ("-u", "-B", "-E", "-s", "-I"):
                pass  # 파이썬과 같은 옵션: 실행기에서 이미 처리
            elif a in ("--check", "--py", "--to-py"):
                tool = a
            elif a == "-c":
                if not argv:
                    _setup_console(); print(red("-c 다음에 실행할 명령을 써 주세요."), file=sys.stderr); return 2
                _setup_console(title)
                return run_command(argv[0], argv[1:], inspect)
            elif a == "-m":
                if not argv:
                    _setup_console(); print(red("-m 다음에 모듈 이름을 써 주세요."), file=sys.stderr); return 2
                _setup_console(title)
                return run_module(argv[0], argv[1:], inspect)
            else:
                _setup_console(); print(red(f"모르는 옵션이에요: {a}"), file=sys.stderr)
                print(__doc__.strip(), file=sys.stderr); return 2
        if not argv:
            _setup_console(title)
            if sys.stdin.isatty():
                return repl(quiet=quiet)
            return run_stdin([], inspect)
        target, rest = argv[0], argv[1:]
        if target == "-":
            _setup_console(title)
            return run_stdin(rest, inspect)
        _setup_console(f"궈니르어 - {os.path.basename(target)}")
        if not os.path.isfile(target):
            print(red(f"파일을 찾을 수 없어요: {target}"), file=sys.stderr)
            rc = 2
        elif tool:
            rc = _tool(tool, target)
        else:
            rc = run_file(target, rest, inspect)
        return rc
    finally:
        if pause:
            _pause()


if __name__ == "__main__":
    sys.exit(main())
