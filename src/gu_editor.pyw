# -*- coding: utf-8 -*-
"""궈니르어 에디터 — VS Code 스타일

  gu-editor [파일.gu | 폴더]

F5 실행(아래 터미널) · Ctrl+F5 새 cmd 창에서 실행 · Ctrl+Shift+P 명령 팔레트 · Ctrl+P 파일 빨리 열기
Ctrl+S 저장 · Ctrl+E .py로 내보내기 · Ctrl+F 찾기 · Ctrl+H 바꾸기 · Ctrl+B 사이드바 · Ctrl+J 패널 · Ctrl+K V 파이썬 미리보기
"""
import bisect
import codecs
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import tkinter as tk
import unicodedata
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter import font as tkfont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gwonir_core as G  # noqa: E402

IS_WIN = os.name == "nt"
HOME = os.environ.get("GWONIR_HOME") or os.path.dirname(HERE)
GU_EXE = os.path.join(HOME, "gu.exe")
RUNNER = os.path.join(HERE, "gu.py")
NEW_TEMPLATE = "권일아 시작해\n\n권일아 끝내\n"
TEXT_EXT = {".gu", ".py", ".txt", ".md", ".json", ".csv", ".ini", ".cfg", ".toml", ".yaml", ".yml", ".bat", ".html", ".css", ".js"}
NOWIN = 0x08000000 if IS_WIN else 0

# VS Code "Dark Modern" 색
T = dict(bg="#1f1f1f", side="#181818", act="#181818", tabbar="#181818", tab="#181818", tab_act="#1f1f1f",
         border="#2b2b2b", fg="#cccccc", text="#d4d4d4", mute="#9d9d9d", dim="#6e7681", ln="#6e7681", ln_act="#cccccc",
         cur="#262626", sel="#264f78", sel_in="#3a3d41", accent="#0078d4", status="#181818", status_fg="#cccccc",
         status_run="#cc6633", input="#313131", hover="#2a2d2e", list_sel="#04395e", err="#f14c4c", warn="#cca700",
         info="#3794ff", find="#623315", find_cur="#515c6a", widget="#202020", widget_bd="#454545",
         k="#c586c0", fn="#dcdcaa", val="#569cd6", str="#ce9178", num="#b5cea8", com="#6a9955", id="#9cdcfe",
         cls="#4ec9b0", ok="#89d185")


def cfg_file():
    base = os.environ.get("APPDATA") if IS_WIN else os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base or os.path.expanduser("~"), "Gwonir", "editor.json")


def console_python():
    d, b = os.path.split(sys.executable)
    if b.lower() == "pythonw.exe" and os.path.isfile(os.path.join(d, "python.exe")):
        return os.path.join(d, "python.exe")
    return sys.executable


def gu_command(path, pause=False):
    """이 에디터가 쓰는 궈니르어로 파일을 실행하는 명령"""
    extra = ["--pause"] if pause else []
    if IS_WIN and os.path.isfile(GU_EXE):
        return [GU_EXE] + extra + [path]
    return [console_python(), "-I", "-X", "utf8", "-u", RUNNER] + extra + [path]


PY_RE = re.compile(
    r"(?P<com>#[^\n]*)|(?P<str>[rRbBfFuU]{0,2}(?:'''[\s\S]*?'''|\"\"\"[\s\S]*?\"\"\"|'[^'\n]*'|\"[^\"\n]*\"))"
    r"|(?P<k>\b(?:if|elif|else|for|while|break|continue|pass|return|yield|try|except|finally|raise|with|match|case|import|from|as|assert|del|global|nonlocal|async|await|lambda)\b)"
    r"|(?P<val>\b(?:True|False|None|and|or|not|in|is|def|class|type)\b)|(?P<num>\b\d[\d_.]*\b)")
PY_FN = re.compile(r"\b(" + "|".join(sorted(G.PYFN, key=len, reverse=True)) + r")(?=\s*\()")


def dwidth(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def pad(s, n):
    return s + " " * max(1, n - dwidth(s))


class Doc:
    """열린 파일 하나 (탭 하나)"""
    _n = 0

    def __init__(self, app, path=None, content=""):
        Doc._n += 1
        self.app, self.path, self.dirty, self.loading = app, path, False, False
        self.untitled = f"제목 없음-{Doc._n}"
        self.result, self.pyprob, self.after_id = None, None, None
        self.is_gu = (path or ".gu").lower().endswith(".gu")
        t = self.text = tk.Text(app.edhost, font=app.mono, bg=T["bg"], fg=T["id"] if self.is_gu else T["text"],
                                insertbackground="#aeafad", insertwidth=2, selectbackground=T["sel"],
                                inactiveselectbackground=T["sel_in"], selectforeground="", relief="flat",
                                borderwidth=0, highlightthickness=0, padx=6, pady=4, wrap="none", undo=True,
                                autoseparators=True, maxundo=-1, spacing1=2, spacing3=2,
                                tabs=(app.mono.measure("    "),), exportselection=True)
        for tag, color in (("cmd", T["k"]), ("fn", T["fn"]), ("word", T["val"]), ("str", T["str"]),
                           ("num", T["num"]), ("op", T["text"])):
            t.tag_configure(tag, foreground=color)
        t.tag_configure("com", foreground=T["com"], font=app.mono_i)
        t.tag_configure("curline", background=T["cur"])
        t.tag_configure("find", background=T["find"])
        t.tag_configure("findcur", background=T["find_cur"])
        t.tag_configure("bracket", background="#3a3a3a")
        for tag, col in (("bad", T["err"]), ("wrn", T["warn"])):
            try:
                t.tag_configure(tag, underline=True, underlinefg=col)
            except tk.TclError:
                t.tag_configure(tag, underline=True)
        t.tag_lower("curline")
        t.tag_raise("sel")
        self.set_content(content)
        app.bind_doc(self)

    @property
    def name(self):
        return os.path.basename(self.path) if self.path else self.untitled

    def set_content(self, s):
        self.loading = True
        self.text.delete("1.0", "end")
        self.text.insert("1.0", s)
        self.text.edit_reset()
        self.text.edit_modified(False)
        self.dirty = False
        self.saved = s
        self.loading = False
        self.analyze()

    def get(self):
        return self.text.get("1.0", "end-1c")

    def analyze(self):
        """색칠하고 오류를 찾습니다."""
        self.after_id = None
        src = self.get()
        t = self.text
        for tag in ("cmd", "fn", "word", "str", "num", "com", "bad", "wrn", "op"):
            t.tag_remove(tag, "1.0", "end")
        if not self.is_gu:
            self.result, self.pyprob = None, None
            if self.path and self.path.lower().endswith(".py"):
                self._color_python(src)
            return
        res = self.result = G.analyze(src)
        self.pyprob = None if res.errors or not src.strip() else G.python_check(res.python)
        starts = [0] + [m.end() for m in re.finditer("\n", src)]

        def idx(p):
            ln = bisect.bisect_right(starts, p)
            return f"{ln}.{p - starts[ln - 1]}"

        tagmap = {"word": "word", "str": "str", "num": "num", "com": "com"}
        for tok in res.tokens:
            if tok.type in ("ws", "nl") or (tok.type == "id" and not tok.err and not tok.warn):
                continue
            a, b = idx(tok.pos), idx(tok.pos + len(tok.text))
            tag = ("fn" if tok.cmd.fn else "cmd") if (tok.type == "cmd" and tok.cmd) else (
                "cmd" if tok.type == "cmd" else tagmap.get(tok.type, "op" if tok.type == "op" else None))
            if tag:
                t.tag_add(tag, a, b)
            if tok.err:
                t.tag_add("bad", a, b)
            elif tok.warn:
                t.tag_add("wrn", a, b)
        if self.pyprob:
            ln = self.pyprob.line
            t.tag_add("bad", f"{ln}.0", f"{ln}.end")

    def _color_python(self, src):
        t = self.text
        for m in PY_RE.finditer(src):
            t.tag_add(m.lastgroup if m.lastgroup != "k" else "cmd", f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        for m in PY_FN.finditer(src):
            t.tag_add("fn", f"1.0+{m.start()}c", f"1.0+{m.end()}c")

    @property
    def problems(self):
        if not self.result:
            return []
        return list(self.result.problems) + ([self.pyprob] if self.pyprob else [])

    def token_at(self, index):
        if not self.result:
            return None
        ln, col = map(int, self.text.index(index).split("."))
        src = self.get()
        starts = [0] + [m.end() for m in re.finditer("\n", src)]
        if ln > len(starts):
            return None
        pos = starts[ln - 1] + col
        for tok in self.result.tokens:
            if tok.pos <= pos < tok.pos + len(tok.text) and tok.type not in ("ws", "nl"):
                return tok
        return None


class App:
    def __init__(self, root, arg=None):
        self.root = root
        self.docs, self.cur = [], None
        self.folder = None
        self.proc = None
        self.outq = queue.Queue()
        self.hist, self.hist_i = [], 0
        self.find_matches, self.find_i = [], -1
        self.ac_items, self.ac_from = [], 0
        self.hover_after = None
        self.palette = None
        self.cfg = self._load_cfg()

        root.title("궈니르어 에디터")
        root.geometry(self.cfg.get("geometry", "1280x800"))
        root.minsize(820, 500)
        root.configure(bg=T["bg"])
        ico = os.path.join(HOME, "gu.ico") if os.path.isfile(os.path.join(HOME, "gu.ico")) else os.path.join(HERE, "gu.ico")
        if IS_WIN and os.path.isfile(ico):
            try:
                root.iconbitmap(default=ico)
            except tk.TclError:
                pass
        self._fonts()
        self._style()
        self._icons()
        self._build()
        self._keys()
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.after(60, self._pump)
        self.refresh_tree()

        # 처음 열기
        if arg and os.path.isdir(arg):
            self.open_folder(arg)
        elif arg and os.path.isfile(arg):
            self.open_folder(os.path.dirname(os.path.abspath(arg)))
            self.open_file(arg)
        else:
            if self.cfg.get("folder") and os.path.isdir(self.cfg["folder"]):
                self.open_folder(self.cfg["folder"])
            for p in self.cfg.get("files", []):
                if os.path.isfile(p):
                    self.open_file(p)
            if not self.docs:
                self.new_file()
        if self.cfg.get("preview", True):
            self.toggle_preview(True)
        self.term_write(f"궈니르어 {G.VERSION} 터미널. 명령을 쓰고 Enter (예: gu --version). F5로 지금 파일을 실행해요.\n", "dim")

    # ---------- 설정 ----------
    def _load_cfg(self):
        try:
            with open(cfg_file(), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save_cfg(self):
        self.cfg.update(folder=self.folder, files=[d.path for d in self.docs if d.path],
                        geometry=self.root.geometry(), preview=self.preview_on, font_size=self.mono.cget("size"))
        try:
            os.makedirs(os.path.dirname(cfg_file()), exist_ok=True)
            with open(cfg_file(), "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, ensure_ascii=False, indent=1)
        except OSError:
            pass

    # ---------- 모양 ----------
    def _fonts(self):
        fams = set(tkfont.families(self.root))
        pick = lambda names, d: next((f for f in names if f in fams), d)  # noqa: E731
        mono = pick(("D2Coding", "D2Coding ligature", "NanumGothicCoding", "나눔고딕코딩", "Cascadia Mono", "Consolas",
                     "Menlo", "DejaVu Sans Mono"), "TkFixedFont")
        ui = pick(("Malgun Gothic", "맑은 고딕", "Segoe UI", "Apple SD Gothic Neo", "Noto Sans CJK KR", "Noto Sans KR"), "TkDefaultFont")
        self.iconfont = pick(("Segoe Fluent Icons", "Segoe MDL2 Assets"), None)
        size = int(self.cfg.get("font_size", 13))
        self.mono = tkfont.Font(self.root, family=mono, size=size)
        self.mono_i = tkfont.Font(self.root, family=mono, size=size, slant="italic")
        self.mono_s = tkfont.Font(self.root, family=mono, size=max(9, size - 2))
        self.ui = tkfont.Font(self.root, family=ui, size=9)
        self.ui_b = tkfont.Font(self.root, family=ui, size=9, weight="bold")
        self.ui_s = tkfont.Font(self.root, family=ui, size=8)
        self.ico_f = tkfont.Font(self.root, family=self.iconfont, size=15) if self.iconfont else tkfont.Font(self.root, family=ui, size=15)
        self.ico_s = tkfont.Font(self.root, family=self.iconfont, size=10) if self.iconfont else self.ui

    def _style(self):
        s = ttk.Style(self.root)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure(".", background=T["side"], foreground=T["fg"], font=self.ui, borderwidth=0)
        s.configure("Treeview", background=T["side"], fieldbackground=T["side"], foreground=T["fg"], rowheight=22,
                    borderwidth=0, font=self.ui)
        s.map("Treeview", background=[("selected", T["list_sel"])], foreground=[("selected", "#ffffff")])
        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.configure("Prob.Treeview", background=T["bg"], fieldbackground=T["bg"])
        s.configure("Pal.Treeview", background=T["widget"], fieldbackground=T["widget"], rowheight=24)
        for o in ("Vertical", "Horizontal"):
            s.configure(f"{o}.TScrollbar", troughcolor=T["bg"], background="#424242", bordercolor=T["bg"],
                        lightcolor="#424242", darkcolor="#424242", arrowcolor=T["bg"], gripcount=0, arrowsize=10)
            s.map(f"{o}.TScrollbar", background=[("active", "#4f4f4f")])

    def _icons(self):
        def img(color, text_color=None):
            im = tk.PhotoImage(width=16, height=16)
            im.put(color, to=(3, 2, 13, 14))
            if text_color:
                im.put(text_color, to=(5, 5, 11, 7))
                im.put(text_color, to=(5, 9, 9, 11))
            return im
        self.img = {"gu": img("#0d7680", "#ffffff"), "py": img("#3572a5", "#ffd43b"), "file": img("#6e7681"),
                    "dir": tk.PhotoImage(width=1, height=16)}

    def _glyph(self, mdl, fallback):
        return mdl if self.iconfont else fallback

    def _btn(self, parent, text, cmd, font=None, bg=None, fg=None, hover=None, padx=6, pady=2, tip=None):
        b = tk.Label(parent, text=text, font=font or self.ui, bg=bg or parent["bg"], fg=fg or T["fg"], padx=padx,
                     pady=pady, cursor="hand2")
        base = bg or parent["bg"]
        b.bind("<Enter>", lambda e: b.configure(bg=hover or T["hover"]))
        b.bind("<Leave>", lambda e: b.configure(bg=base))
        b.bind("<Button-1>", lambda e: cmd())
        if tip:
            self._tip(b, tip)
        return b

    def _tip(self, w, text):
        tipw = {}

        def show(_e):
            if tipw.get("w"):
                return
            x, y = w.winfo_rootx() + 4, w.winfo_rooty() + w.winfo_height() + 4
            tw = tk.Toplevel(w)
            tw.overrideredirect(True)
            tw.geometry(f"+{x}+{y}")
            tk.Label(tw, text=text, bg=T["widget"], fg=T["fg"], font=self.ui, padx=8, pady=4,
                     highlightthickness=1, highlightbackground=T["widget_bd"]).pack()
            tipw["w"] = tw

        def hide(_e):
            if tipw.get("w"):
                tipw.pop("w").destroy()
        w.bind("<Enter>", lambda e: (w.after(500, lambda: show(e) if w.winfo_containing(*w.winfo_pointerxy()) == w else None)), add="+")
        w.bind("<Leave>", hide, add="+")
        w.bind("<Button-1>", hide, add="+")

    # ---------- 화면 만들기 ----------
    def _build(self):
        r = self.root
        # 메뉴 줄 (VS Code 제목 표시줄처럼)
        top = tk.Frame(r, bg=T["act"], height=34)
        top.pack(fill="x")
        tk.Label(top, text=" 궈 ", font=(self.ui.cget("family"), 11, "bold"), bg="#0d7680", fg="white").pack(side="left", padx=(8, 6), pady=6)
        self.menus = {}
        for name, items in self._menu_spec():
            mb = tk.Menubutton(top, text=name, font=self.ui, bg=T["act"], fg=T["fg"], activebackground=T["hover"],
                               activeforeground=T["fg"], relief="flat", padx=8, pady=4, borderwidth=0)
            m = tk.Menu(mb, tearoff=0, bg=T["widget"], fg=T["fg"], activebackground=T["list_sel"],
                        activeforeground="white", font=self.ui, borderwidth=1, relief="solid")
            for it in items:
                if it is None:
                    m.add_separator()
                else:
                    m.add_command(label=it[0], accelerator=it[1], command=it[2])
            mb.configure(menu=m)
            mb.pack(side="left")
            self.menus[name] = m
        self.title_lbl = tk.Label(top, text="", font=self.ui, bg=T["act"], fg=T["mute"])
        self.title_lbl.place(relx=0.5, rely=0.5, anchor="center")
        self._btn(top, "명령 팔레트  Ctrl+Shift+P", self.show_palette, bg=T["input"], fg=T["mute"], padx=14, pady=3).pack(side="right", padx=10, pady=5)
        tk.Frame(r, bg=T["border"], height=1).pack(fill="x")

        # 상태 표시줄 (맨 아래)
        self.sbar = tk.Frame(r, bg=T["status"], height=24)
        self.sbar.pack(side="bottom", fill="x")
        tk.Frame(r, bg=T["border"], height=1).pack(side="bottom", fill="x")
        self._build_status()

        body = tk.Frame(r, bg=T["bg"])
        body.pack(fill="both", expand=True)
        # 활동 표시줄
        self.actbar = tk.Frame(body, bg=T["act"], width=48)
        self.actbar.pack(side="left", fill="y")
        self.actbar.pack_propagate(False)
        tk.Frame(body, bg=T["border"], width=1).pack(side="left", fill="y")
        self.act_btns = {}
        for key, mdl, fb, tip in (("files", "\uE8C8", "⧉", "탐색기 (Ctrl+Shift+E)"), ("search", "\uE721", "⌕", "검색 (Ctrl+Shift+F)"),
                                  ("run", "\uE768", "▶", "실행 (Ctrl+Shift+D)"), ("ref", "\uE8FD", "☰", "명령어 목록 (F1)")):
            b = tk.Label(self.actbar, text=self._glyph(mdl, fb), font=self.ico_f, bg=T["act"], fg=T["dim"], pady=10, cursor="hand2")
            b.pack(fill="x")
            b.bind("<Button-1>", lambda e, k=key: self.show_side(k))
            self._tip(b, tip)
            self.act_btns[key] = b
        gear = tk.Label(self.actbar, text=self._glyph("\uE713", "⚙"), font=self.ico_f, bg=T["act"], fg=T["dim"], pady=10, cursor="hand2")
        gear.pack(side="bottom", fill="x")
        gear.bind("<Button-1>", lambda e: self.show_palette(">"))
        self._tip(gear, "설정 · 명령")

        # 사이드바 | 편집 영역
        self.hpane = tk.PanedWindow(body, orient="horizontal", bg=T["border"], sashwidth=3, borderwidth=0, sashrelief="flat")
        self.hpane.pack(fill="both", expand=True)
        self.side = tk.Frame(self.hpane, bg=T["side"], width=250)
        self.hpane.add(self.side, minsize=170, width=self.cfg.get("side_w", 250))
        self._build_side()

        self.vpane = tk.PanedWindow(self.hpane, orient="vertical", bg=T["border"], sashwidth=3, borderwidth=0, sashrelief="flat")
        self.hpane.add(self.vpane, minsize=300)
        self.edpane = tk.PanedWindow(self.vpane, orient="horizontal", bg=T["border"], sashwidth=3, borderwidth=0, sashrelief="flat")
        self.vpane.add(self.edpane, minsize=150, stretch="always")
        self._build_editor()
        self._build_preview()
        self.panel = tk.Frame(self.vpane, bg=T["bg"])
        self.vpane.add(self.panel, minsize=80, height=210)
        self.panel_on = True
        self._build_panel()
        self.show_side("files")

    def _menu_spec(self):
        return [
            ("파일", [("새 파일", "Ctrl+N", self.new_file), ("파일 열기…", "Ctrl+O", self.open_dialog),
                     ("폴더 열기…", "Ctrl+K Ctrl+O", self.open_folder_dialog), None,
                     ("저장", "Ctrl+S", self.save), ("다른 이름으로 저장…", "Ctrl+Shift+S", self.save_as),
                     ("모두 저장", "", self.save_all), (".py로 내보내기…", "Ctrl+E", self.export_py), None,
                     ("편집기 닫기", "Ctrl+W", self.close_cur), ("끝내기", "", self.quit)]),
            ("편집", [("실행 취소", "Ctrl+Z", lambda: self._ev("<<Undo>>")), ("다시 실행", "Ctrl+Y", lambda: self._ev("<<Redo>>")), None,
                     ("잘라내기", "Ctrl+X", lambda: self._ev("<<Cut>>")), ("복사", "Ctrl+C", lambda: self._ev("<<Copy>>")),
                     ("붙여넣기", "Ctrl+V", lambda: self._ev("<<Paste>>")), None,
                     ("찾기", "Ctrl+F", self.show_find), ("바꾸기", "Ctrl+H", lambda: self.show_find(True)),
                     ("줄 주석 전환", "Ctrl+/", self.toggle_comment), ("줄로 이동…", "Ctrl+G", self.goto_line_dialog)]),
            ("보기", [("명령 팔레트…", "Ctrl+Shift+P", self.show_palette), ("파일 빨리 열기…", "Ctrl+P", lambda: self.show_palette("")), None,
                     ("탐색기", "Ctrl+Shift+E", lambda: self.show_side("files")), ("검색", "Ctrl+Shift+F", lambda: self.show_side("search")),
                     ("명령어 목록", "F1", lambda: self.show_side("ref")), None,
                     ("사이드바 전환", "Ctrl+B", self.toggle_side), ("패널 전환", "Ctrl+J", self.toggle_panel),
                     ("파이썬 미리보기 전환", "Ctrl+K V", self.toggle_preview), None,
                     ("글자 크게", "Ctrl+=", lambda: self.zoom(1)), ("글자 작게", "Ctrl+-", lambda: self.zoom(-1))]),
            ("실행", [("실행", "F5", self.run), ("새 cmd 창에서 실행", "Ctrl+F5", self.run_external), ("멈춤", "Shift+F5", self.stop), None,
                     ("오류 검사", "", self.check_now), (".py로 내보내기…", "Ctrl+E", self.export_py)]),
            ("터미널", [("새 터미널 / 터미널 보기", "Ctrl+`", self.focus_terminal), ("터미널 지우기", "", self.term_clear)]),
            ("도움말", [("궈니르어 명령어 목록", "F1", lambda: self.show_side("ref")), ("단축키", "", self.show_keys),
                      ("궈니르어 정보", "", self.about)]),
        ]

    def _build_status(self):
        sb = self.sbar
        mk = lambda txt, cmd=None, side="left": self._status_item(sb, txt, cmd, side)  # noqa: E731
        self.st_remote = tk.Label(sb, text=" 궈 ", font=self.ui_b, bg=T["accent"], fg="white", padx=6)
        self.st_remote.pack(side="left")
        self.st_prob = mk("⊗ 0  ⚠ 0", lambda: self.show_panel("problems"))
        self.st_run = mk("", None)
        self.st_lang = mk("궈니르어", None, "right")
        self.st_eol = mk("LF", None, "right")
        self.st_enc = mk("UTF-8", None, "right")
        self.st_ind = mk("스페이스: 4", None, "right")
        self.st_pos = mk("줄 1, 칸 1", self.goto_line_dialog, "right")

    def _status_item(self, parent, txt, cmd, side):
        b = tk.Label(parent, text=txt, font=self.ui, bg=T["status"], fg=T["status_fg"], padx=8)
        b.pack(side=side, fill="y")
        if cmd:
            b.configure(cursor="hand2")
            b.bind("<Button-1>", lambda e: cmd())
            b.bind("<Enter>", lambda e: b.configure(bg="#333333"))
            b.bind("<Leave>", lambda e: b.configure(bg=T["status"]))
        return b

    # ----- 사이드바 -----
    def _side_head(self, parent, title):
        h = tk.Frame(parent, bg=T["side"])
        h.pack(fill="x")
        tk.Label(h, text=title, font=self.ui_s, bg=T["side"], fg=T["mute"], padx=18, pady=9, anchor="w").pack(side="left")
        return h

    def _entry(self, parent, var=None, width=None):
        e = tk.Entry(parent, textvariable=var, font=self.ui, bg=T["input"], fg=T["fg"], insertbackground=T["fg"],
                     relief="flat", highlightthickness=1, highlightbackground=T["input"], highlightcolor=T["accent"])
        if width:
            e.configure(width=width)
        return e

    def _build_side(self):
        self.pages = {}
        # 탐색기
        p = self.pages["files"] = tk.Frame(self.side, bg=T["side"])
        h = self._side_head(p, "탐색기")
        for g, fb, cmd, tip in (("\uE72C", "↻", self.refresh_tree, "새로 고침"), ("\uE8F4", "▣", self.new_folder, "새 폴더"),
                                ("\uE8A5", "+", self.new_file_in_folder, "새 파일")):
            self._btn(h, self._glyph(g, fb), cmd, font=self.ico_s, fg=T["mute"], tip=tip).pack(side="right", padx=1)
        self.folder_lbl = tk.Label(p, text="", font=self.ui_b, bg=T["side"], fg=T["fg"], anchor="w", padx=10)
        self.folder_lbl.pack(fill="x")
        self.tree = ttk.Treeview(p, show="tree", selectmode="browse")
        self.tree.pack(fill="both", expand=True, padx=(2, 0))
        self.tree.bind("<<TreeviewOpen>>", self._tree_open)
        self.tree.bind("<Double-1>", self._tree_activate)
        self.tree.bind("<Return>", self._tree_activate)
        self.tree.bind("<Button-3>", self._tree_menu)
        self.no_folder = tk.Frame(p, bg=T["side"])
        tk.Label(self.no_folder, text="아직 폴더를 열지 않았어요.", font=self.ui, bg=T["side"], fg=T["fg"],
                 wraplength=200, justify="left").pack(anchor="w", padx=18, pady=(12, 10))
        self._btn(self.no_folder, "폴더 열기", self.open_folder_dialog, bg=T["accent"], fg="white", hover="#026ec1",
                  padx=20, pady=5).pack(fill="x", padx=18)
        # 검색
        p = self.pages["search"] = tk.Frame(self.side, bg=T["side"])
        self._side_head(p, "검색")
        self.search_var = tk.StringVar()
        e = self._entry(p, self.search_var)
        e.pack(fill="x", padx=12, ipady=4)
        e.bind("<Return>", lambda ev: self.do_search())
        self.search_entry = e
        self.search_info = tk.Label(p, text="폴더의 .gu·.py 파일에서 찾아요. Enter로 검색", font=self.ui_s, bg=T["side"],
                                    fg=T["mute"], anchor="w", padx=12, pady=6)
        self.search_info.pack(fill="x")
        self.search_tree = ttk.Treeview(p, show="tree", selectmode="browse")
        self.search_tree.pack(fill="both", expand=True)
        self.search_tree.bind("<<TreeviewSelect>>", self._search_open)
        # 실행
        p = self.pages["run"] = tk.Frame(self.side, bg=T["side"])
        self._side_head(p, "실행")
        for txt, cmd, primary in (("실행 (F5)", self.run, True), ("새 cmd 창에서 실행 (Ctrl+F5)", self.run_external, False),
                                  ("오류 검사", self.check_now, False), (".py로 내보내기 (Ctrl+E)", self.export_py, False),
                                  ("멈춤 (Shift+F5)", self.stop, False)):
            self._btn(p, txt, cmd, bg=T["accent"] if primary else T["input"], fg="white" if primary else T["fg"],
                      hover="#026ec1" if primary else "#3c3c3c", padx=14, pady=6).pack(fill="x", padx=14, pady=3)
        tk.Label(p, text="F5는 아래 터미널에서 실행해요.\n입력(권일아 물어봐)도 터미널 아래 칸에 쓰면 돼요.",
                 font=self.ui_s, bg=T["side"], fg=T["mute"], justify="left", padx=14, pady=10).pack(anchor="w")
        # 명령어 목록
        p = self.pages["ref"] = tk.Frame(self.side, bg=T["side"])
        self._side_head(p, "궈니르어 명령어")
        self.ref_var = tk.StringVar()
        e = self._entry(p, self.ref_var)
        e.pack(fill="x", padx=12, ipady=4)
        self.ref_entry = e
        tk.Label(p, text="두 번 누르면 코드에 넣어요", font=self.ui_s, bg=T["side"], fg=T["mute"], anchor="w",
                 padx=12, pady=6).pack(fill="x")
        self.ref_tree = ttk.Treeview(p, show="tree", selectmode="browse")
        self.ref_tree.pack(fill="both", expand=True)
        self.ref_tree.bind("<Double-1>", self._ref_insert)
        self.ref_tree.bind("<Return>", self._ref_insert)
        self.ref_tree.tag_configure("cat", foreground=T["mute"], font=self.ui_b)
        self.ref_var.trace_add("write", lambda *a: self._fill_ref())
        self._fill_ref()
        self.side_cur = None

    def show_side(self, key):
        if not self.side_on():
            self.toggle_side()
        if self.side_cur == key:
            return
        for k, pg in self.pages.items():
            pg.pack_forget()
            self.act_btns[k].configure(fg=T["dim"], highlightthickness=0)
        self.pages[key].pack(fill="both", expand=True)
        self.act_btns[key].configure(fg="#ffffff")
        self.side_cur = key
        if key == "search":
            self.search_entry.focus_set()
        elif key == "ref":
            self.ref_entry.focus_set()

    def side_on(self):
        return str(self.side) in [str(x) for x in self.hpane.panes()]

    def toggle_side(self):
        if self.side_on():
            self.hpane.forget(self.side)
        else:
            self.hpane.add(self.side, before=self.vpane, minsize=170, width=250)

    # ----- 편집 영역 -----
    def _build_editor(self):
        self.edframe = tk.Frame(self.edpane, bg=T["bg"])
        self.edpane.add(self.edframe, minsize=300, stretch="always")
        self.tabbar = tk.Frame(self.edframe, bg=T["tabbar"], height=35)
        self.tabbar.pack(fill="x")
        self.tabbar.pack_propagate(False)
        self.tab_actions = tk.Frame(self.tabbar, bg=T["tabbar"])
        self.tab_actions.pack(side="right", fill="y")
        self._btn(self.tab_actions, self._glyph("\uE768", "▶"), self.run, font=self.ico_s, fg=T["ok"], tip="실행 (F5)").pack(side="left", padx=2)
        self._btn(self.tab_actions, self._glyph("\uE89F", "◫"), self.toggle_preview, font=self.ico_s, fg=T["fg"],
                  tip="파이썬 미리보기 (Ctrl+K V)").pack(side="left", padx=(2, 8))
        self.tabs_fr = tk.Frame(self.tabbar, bg=T["tabbar"])
        self.tabs_fr.pack(side="left", fill="both", expand=True)
        self.crumb = tk.Label(self.edframe, text="", font=self.ui, bg=T["bg"], fg=T["mute"], anchor="w", padx=14)
        self.crumb.pack(fill="x", pady=(2, 2))
        wrap = tk.Frame(self.edframe, bg=T["bg"])
        wrap.pack(fill="both", expand=True)
        self.gutter = tk.Canvas(wrap, width=60, bg=T["bg"], highlightthickness=0, borderwidth=0)
        self.gutter.pack(side="left", fill="y")
        self.vsb = ttk.Scrollbar(wrap, orient="vertical")
        self.vsb.pack(side="right", fill="y")
        self.hsb = ttk.Scrollbar(self.edframe, orient="horizontal")
        self.edhost = tk.Frame(wrap, bg=T["bg"])
        self.edhost.pack(side="left", fill="both", expand=True)
        self.hsb.pack(fill="x")
        # 찾기 위젯
        self.findw = tk.Frame(self.edhost, bg=T["widget"], highlightthickness=1, highlightbackground=T["widget_bd"])
        row = tk.Frame(self.findw, bg=T["widget"])
        row.pack(fill="x", padx=6, pady=(5, 2))
        self.find_var, self.repl_var = tk.StringVar(), tk.StringVar()
        self.find_entry = self._entry(row, self.find_var, 26)
        self.find_entry.pack(side="left", ipady=3)
        self.find_count = tk.Label(row, text="결과 없음", font=self.ui_s, bg=T["widget"], fg=T["mute"], width=9)
        self.find_count.pack(side="left", padx=4)
        for g, fb, cmd, tip in (("\uE70E", "↑", lambda: self.find_step(-1), "이전 (Shift+Enter)"),
                                ("\uE70D", "↓", lambda: self.find_step(1), "다음 (Enter)"),
                                ("\uE711", "×", self.hide_find, "닫기 (Esc)")):
            self._btn(row, self._glyph(g, fb), cmd, font=self.ico_s, bg=T["widget"], tip=tip).pack(side="left")
        self.repl_row = tk.Frame(self.findw, bg=T["widget"])
        self.repl_entry = self._entry(self.repl_row, self.repl_var, 26)
        self.repl_entry.pack(side="left", ipady=3)
        self._btn(self.repl_row, "바꾸기", self.replace_one, bg=T["widget"], tip="바꾸기").pack(side="left", padx=4)
        self._btn(self.repl_row, "모두", self.replace_all, bg=T["widget"], tip="모두 바꾸기").pack(side="left")
        self.find_var.trace_add("write", lambda *a: self.find_update())
        self.find_entry.bind("<Return>", lambda e: self.find_step(1))
        self.find_entry.bind("<Shift-Return>", lambda e: self.find_step(-1))
        self.find_entry.bind("<Escape>", lambda e: self.hide_find())
        self.repl_entry.bind("<Return>", lambda e: self.replace_one())
        self.repl_entry.bind("<Escape>", lambda e: self.hide_find())
        # 자동 완성
        self.ac = tk.Toplevel(self.root)
        self.ac.withdraw()
        self.ac.overrideredirect(True)
        self.ac.configure(bg=T["widget_bd"])
        self.ac_list = tk.Listbox(self.ac, font=self.mono_s, height=10, width=44, bg=T["widget"], fg=T["fg"],
                                  selectbackground=T["list_sel"], selectforeground="white", relief="flat",
                                  borderwidth=0, highlightthickness=0, activestyle="none", exportselection=False)
        self.ac_list.pack(padx=1, pady=1)
        self.ac_list.bind("<ButtonRelease-1>", lambda e: self._ac_pick())
        # 마우스 올렸을 때 설명
        self.hover = tk.Toplevel(self.root)
        self.hover.withdraw()
        self.hover.overrideredirect(True)
        self.hover.configure(bg=T["widget_bd"])
        self.hover_lbl = tk.Label(self.hover, text="", font=self.ui, bg=T["widget"], fg=T["fg"], justify="left",
                                  padx=10, pady=6, wraplength=460)
        self.hover_lbl.pack(padx=1, pady=1)

    def _build_preview(self):
        self.prev = tk.Frame(self.edpane, bg=T["bg"])
        h = tk.Frame(self.prev, bg=T["tabbar"], height=35)
        h.pack(fill="x")
        h.pack_propagate(False)
        tk.Label(h, text=self._glyph("\uE943", "◫"), font=self.ico_s, bg=T["tab_act"], fg="#3572a5", padx=6).pack(side="left", fill="y")
        self.prev_title = tk.Label(h, text="파이썬 미리보기", font=self.ui, bg=T["tab_act"], fg=T["fg"], padx=4)
        self.prev_title.pack(side="left", fill="y")
        self._btn(h, self._glyph("\uE8C8", "⧉"), self.copy_py, font=self.ico_s, bg=T["tabbar"], tip="파이썬 코드 복사").pack(side="right", padx=4)
        self._btn(h, self._glyph("\uE711", "×"), self.toggle_preview, font=self.ico_s, bg=T["tabbar"], tip="닫기").pack(side="right")
        tk.Label(self.prev, text="줄 번호가 궈니르어와 같아요 · 읽기 전용", font=self.ui_s, bg=T["bg"], fg=T["mute"], anchor="w", padx=14).pack(fill="x", pady=(4, 2))
        self.pytext = tk.Text(self.prev, font=self.mono, bg=T["bg"], fg=T["id"], relief="flat", borderwidth=0,
                              highlightthickness=0, padx=6, pady=4, wrap="none", spacing1=2, spacing3=2,
                              state="disabled", cursor="arrow", selectbackground=T["sel"])
        for tag, c in (("cmd", T["k"]), ("val", T["val"]), ("str", T["str"]), ("num", T["num"]), ("fn", T["fn"]), ("ln", T["ln"])):
            self.pytext.tag_configure(tag, foreground=c)
        self.pytext.tag_configure("com", foreground=T["com"], font=self.mono_i)
        self.pytext.tag_configure("eline", background="#3b1f22")
        self.pytext.pack(fill="both", expand=True)
        self.preview_on = False

    def toggle_preview(self, on=None):
        on = (not self.preview_on) if on is None else on
        if on and not self.preview_on:
            self.edpane.add(self.prev, minsize=200, width=max(320, self.edpane.winfo_width() // 2 or 420))
        elif not on and self.preview_on:
            self.edpane.forget(self.prev)
        self.preview_on = on
        if on:
            self.update_preview()

    # ----- 패널 -----
    def _build_panel(self):
        p = self.panel
        tk.Frame(p, bg=T["border"], height=1).pack(fill="x")
        head = tk.Frame(p, bg=T["bg"])
        head.pack(fill="x", padx=8)
        self.ptabs = {}
        for key, title in (("problems", "문제"), ("terminal", "터미널")):
            fr = tk.Frame(head, bg=T["bg"])
            fr.pack(side="left", padx=(4, 10))
            lb = tk.Label(fr, text=title, font=self.ui, bg=T["bg"], fg=T["mute"], pady=6, cursor="hand2")
            lb.pack()
            line = tk.Frame(fr, bg=T["bg"], height=1)
            line.pack(fill="x")
            lb.bind("<Button-1>", lambda e, k=key: self.show_panel(k))
            self.ptabs[key] = (lb, line)
        self.prob_badge = tk.Label(head, text="", font=self.ui_s, bg="#616161", fg="white", padx=5)
        for g, fb, cmd, tip in (("\uE711", "×", self.toggle_panel, "패널 닫기 (Ctrl+J)"),
                                ("\uE74D", "⌫", self.term_clear, "터미널 지우기"),
                                ("\uE71A", "■", self.stop, "멈춤 (Shift+F5)")):
            self._btn(head, self._glyph(g, fb), cmd, font=self.ico_s, bg=T["bg"], tip=tip).pack(side="right", padx=2)
        self.pbody = tk.Frame(p, bg=T["bg"])
        self.pbody.pack(fill="both", expand=True)
        # 문제
        self.prob_tree = ttk.Treeview(self.pbody, show="tree", selectmode="browse", style="Prob.Treeview")
        self.prob_tree.tag_configure("e", foreground=T["err"])
        self.prob_tree.tag_configure("w", foreground=T["warn"])
        self.prob_tree.tag_configure("ok", foreground=T["mute"])
        self.prob_tree.bind("<<TreeviewSelect>>", self._prob_go)
        # 터미널
        self.term = tk.Frame(self.pbody, bg=T["bg"])
        self.term_text = tk.Text(self.term, font=self.mono_s, bg=T["bg"], fg=T["text"], relief="flat", borderwidth=0,
                                 highlightthickness=0, padx=14, pady=4, wrap="char", state="disabled",
                                 selectbackground=T["sel"])
        tsb = ttk.Scrollbar(self.term, orient="vertical", command=self.term_text.yview)
        self.term_text.configure(yscrollcommand=tsb.set)
        self.term_text.tag_configure("err", foreground=T["err"])
        self.term_text.tag_configure("dim", foreground=T["mute"])
        self.term_text.tag_configure("cmd", foreground=T["ok"])
        self.term_text.tag_configure("inp", foreground=T["fn"])
        row = tk.Frame(self.term, bg=T["bg"])
        row.pack(side="bottom", fill="x", padx=12, pady=(0, 6))
        self.term_prompt = tk.Label(row, text="", font=self.mono_s, bg=T["bg"], fg=T["ok"])
        self.term_prompt.pack(side="left")
        self.term_entry = tk.Entry(row, font=self.mono_s, bg=T["bg"], fg=T["text"], insertbackground=T["text"],
                                   relief="flat", highlightthickness=0)
        self.term_entry.pack(side="left", fill="x", expand=True)
        self.term_entry.bind("<Return>", self._term_enter)
        self.term_entry.bind("<Up>", lambda e: self._term_hist(-1))
        self.term_entry.bind("<Down>", lambda e: self._term_hist(1))
        self.term_entry.bind("<Control-c>", lambda e: (self.stop(), "break")[1])
        tsb.pack(side="right", fill="y")
        self.term_text.pack(fill="both", expand=True)
        self.panel_cur = None
        self.show_panel("terminal")
        self._term_prompt()

    def show_panel(self, key):
        if not self.panel_on:
            self.toggle_panel()
        for k, (lb, line) in self.ptabs.items():
            lb.configure(fg=T["fg"] if k == key else T["mute"])
            line.configure(bg=T["accent"] if k == key else T["bg"])
        self.prob_tree.pack_forget()
        self.term.pack_forget()
        (self.prob_tree if key == "problems" else self.term).pack(fill="both", expand=True)
        self.panel_cur = key
        if key == "terminal":
            self.term_entry.focus_set()

    def toggle_panel(self):
        if self.panel_on:
            self.vpane.forget(self.panel)
        else:
            self.vpane.add(self.panel, minsize=80, height=210)
        self.panel_on = not self.panel_on

    # ---------- 단축키 ----------
    def _keys(self):
        r = self.root
        keys = {"<Control-n>": self.new_file, "<Control-o>": self.open_dialog, "<Control-s>": self.save,
                "<Control-S>": self.save_as, "<Control-e>": self.export_py, "<Control-w>": self.close_cur,
                "<F5>": self.run, "<Control-F5>": self.run_external, "<Shift-F5>": self.stop,
                "<Control-P>": self.show_palette, "<Control-p>": lambda: self.show_palette(""),
                "<F1>": lambda: self.show_side("ref"), "<Control-b>": self.toggle_side, "<Control-j>": self.toggle_panel,
                "<Control-f>": self.show_find, "<Control-h>": lambda: self.show_find(True), "<Control-g>": self.goto_line_dialog,
                "<Control-E>": lambda: self.show_side("files"), "<Control-F>": lambda: self.show_side("search"),
                "<Control-D>": lambda: self.show_side("run"), "<Control-grave>": self.focus_terminal,
                "<Control-equal>": lambda: self.zoom(1), "<Control-plus>": lambda: self.zoom(1),
                "<Control-minus>": lambda: self.zoom(-1), "<Control-Tab>": lambda: self.cycle_tab(1),
                "<Control-ISO_Left_Tab>": lambda: self.cycle_tab(-1), "<Control-Shift-Tab>": lambda: self.cycle_tab(-1),
                "<Control-k>": self._chord_k}
        self.keymap = keys
        for seq, fn in keys.items():
            try:
                r.bind_all(seq, lambda e, f=fn: (f(), "break")[1])
            except tk.TclError:
                pass
        self.chord = False

    def _chord_k(self):
        self.chord = True
        self.toast("Ctrl+K 를 눌렀어요. 다음 키를 기다려요… (V: 미리보기, Ctrl+O: 폴더 열기)", 1500)
        self.root.after(1500, lambda: setattr(self, "chord", False))

    def bind_doc(self, d):
        t = d.text
        t.configure(yscrollcommand=self._on_yscroll, xscrollcommand=self.hsb.set)
        t.bind("<<Modified>>", lambda e: self._modified(d))
        t.bind("<KeyRelease>", lambda e: self._keyrel(d, e))
        t.bind("<ButtonRelease-1>", lambda e: (self._hide_ac(), self._cursor_moved(d)))
        t.bind("<Return>", lambda e: self._on_return(d))
        t.bind("<KP_Enter>", lambda e: self._on_return(d))
        t.bind("<Tab>", lambda e: self._on_tab(d))
        t.bind("<Shift-Tab>", lambda e: self._on_shift_tab(d))
        try:
            t.bind("<ISO_Left_Tab>", lambda e: self._on_shift_tab(d))
        except tk.TclError:
            pass
        t.bind("<BackSpace>", lambda e: self._on_backspace(d))
        t.bind("<Up>", lambda e: self._ac_move(-1))
        t.bind("<Down>", lambda e: self._ac_move(1))
        t.bind("<Escape>", lambda e: (self._hide_ac(), self.hide_find()))
        t.bind("<Control-a>", lambda e: (t.tag_add("sel", "1.0", "end-1c"), "break")[1])
        t.bind("<Control-y>", lambda e: (self._redo(t), "break")[1])
        t.bind("<Control-Z>", lambda e: (self._redo(t), "break")[1])
        t.bind("<Control-slash>", lambda e: (self.toggle_comment(), "break")[1])
        t.bind("<Control-d>", lambda e: (self._dup_line(t), "break")[1])
        t.bind("<Alt-Up>", lambda e: (self._move_line(t, -1), "break")[1])
        t.bind("<Alt-Down>", lambda e: (self._move_line(t, 1), "break")[1])
        t.bind("<Motion>", lambda e: self._hover_sched(d, e))
        t.bind("<Leave>", lambda e: self._hover_hide())
        t.bind("<FocusOut>", lambda e: self.root.after(150, self._ac_focus_check))
        t.bind("<MouseWheel>", lambda e: self.root.after(1, self.draw_gutter))
        t.bind("<Configure>", lambda e: self.draw_gutter())
        for ch, close in (("(", ")"), ("[", "]"), ("{", "}"), ('"', '"'), ("'", "'")):
            t.bind(ch, lambda e, a=ch, b=close: self._pair(t, a, b))
        for ch in (")", "]", "}"):
            t.bind(ch, lambda e, c=ch: self._skip_close(t, c))
        # Text 기본 단축키보다 우리 단축키 먼저
        for seq, fn in self.keymap.items():
            if seq.startswith("<Control-") or seq.startswith("<F") or seq.startswith("<Shift-F"):
                try:
                    t.bind(seq, lambda e, f=fn: (f(), "break")[1])
                except tk.TclError:
                    pass
        t.bind("<Control-k>", lambda e: (self._chord_k(), "break")[1])
        t.bind("<KeyPress-v>", lambda e: (self.toggle_preview(), setattr(self, "chord", False), "break")[2] if self.chord else None)
        t.bind("<KeyPress-V>", lambda e: (self.toggle_preview(), setattr(self, "chord", False), "break")[2] if self.chord else None)
        t.bind("<Control-o>", lambda e: ((self.open_folder_dialog() if self.chord else self.open_dialog()),
                                         setattr(self, "chord", False), "break")[2])

    # ---------- 탭 ----------
    def render_tabs(self):
        for w in self.tabs_fr.winfo_children():
            w.destroy()
        for d in self.docs:
            act = d is self.cur
            bg = T["tab_act"] if act else T["tab"]
            fr = tk.Frame(self.tabs_fr, bg=bg)
            fr.pack(side="left", fill="y")
            top = tk.Frame(fr, bg=T["accent"] if act else bg, height=1)
            top.pack(fill="x")
            inner = tk.Frame(fr, bg=bg)
            inner.pack(fill="both", expand=True)
            ext = os.path.splitext(d.name)[1].lower()
            tk.Label(inner, image=self.img["gu" if ext == ".gu" or not d.path else "py" if ext == ".py" else "file"],
                     bg=bg).pack(side="left", padx=(10, 4))
            nerr = len([p for p in d.problems if p.level == "e"])
            lb = tk.Label(inner, text=d.name, font=self.ui, bg=bg, fg=(T["err"] if nerr else "#ffffff" if act else T["mute"]))
            lb.pack(side="left")
            close = tk.Label(inner, text="●" if d.dirty else "×", font=self.ui, bg=bg, fg=T["fg"] if (act or d.dirty) else bg,
                             padx=6, cursor="hand2")
            close.pack(side="left", padx=(4, 6))
            for w in (fr, inner, lb):
                w.bind("<Button-1>", lambda e, x=d: self.switch(x))
                w.bind("<Button-2>", lambda e, x=d: self.close_doc(x))
            close.bind("<Button-1>", lambda e, x=d: self.close_doc(x))
            close.bind("<Enter>", lambda e, c=close, x=d: c.configure(text="×", fg=T["fg"]))
            close.bind("<Leave>", lambda e, c=close, x=d, a=act, b=bg: c.configure(
                text="●" if x.dirty else "×", fg=T["fg"] if (a or x.dirty) else b))
            tk.Frame(self.tabs_fr, bg=T["border"], width=1).pack(side="left", fill="y")

    def switch(self, d):
        if self.cur is d:
            return
        if self.cur:
            self.cur.text.pack_forget()
        self.cur = d
        d.text.pack(fill="both", expand=True)
        self.findw.lift()
        self.vsb.configure(command=self._yview)
        self.hsb.configure(command=d.text.xview)
        d.text.focus_set()
        self.hide_find()
        self.render_tabs()
        self.after_change(d)

    def cycle_tab(self, step):
        if len(self.docs) > 1:
            self.switch(self.docs[(self.docs.index(self.cur) + step) % len(self.docs)])

    def _yview(self, *a):
        if self.cur:
            self.cur.text.yview(*a)
            self.draw_gutter()

    def _on_yscroll(self, first, last):
        self.vsb.set(first, last)
        self.draw_gutter()
        self._hide_ac()
        if self.preview_on and self.cur:
            self.pytext.yview_moveto(first)

    # ---------- 줄 번호 ----------
    def draw_gutter(self):
        g = self.gutter
        g.delete("all")
        d = self.cur
        if not d:
            return
        t = d.text
        marks = {}
        for p in d.problems:
            if marks.get(p.line) != "e":
                marks[p.line] = p.level
        cur_ln = int(t.index("insert").split(".")[0])
        n = int(t.index("end-1c").split(".")[0])
        w = max(52, self.mono_s.measure(str(n)) + 34)
        if int(g.cget("width")) != w:
            g.configure(width=w)
        idx = t.index("@0,0")
        while True:
            info = t.dlineinfo(idx)
            if info is None:
                break
            ln = int(idx.split(".")[0])
            y = info[1] + info[3] // 2
            col = T["err"] if marks.get(ln) == "e" else T["warn"] if marks.get(ln) == "w" else (T["ln_act"] if ln == cur_ln else T["ln"])
            g.create_text(w - 16, y, text=str(ln), anchor="e", fill=col, font=self.mono_s)
            if ln in marks:
                g.create_rectangle(w - 5, info[1] + 2, w - 2, info[1] + info[3] - 2, fill=col, outline="")
            nxt = t.index(f"{idx}+1line")
            if nxt == idx:
                break
            idx = nxt

    # ---------- 바뀔 때 ----------
    def _modified(self, d):
        if not d.text.edit_modified():
            return
        d.text.edit_modified(False)
        if d.loading:
            return
        if d.dirty == (d.get() == d.saved):
            d.dirty = not d.dirty
            self.render_tabs()
            self._title()
        if False:
            d.dirty = True
            self.render_tabs()
            self._title()
        if d.after_id:
            self.root.after_cancel(d.after_id)
        d.after_id = self.root.after(200, lambda: (d.analyze(), self.after_change(d)))
        self.draw_gutter()

    def after_change(self, d):
        if d is not self.cur:
            return
        self._cursor_moved(d)
        self.update_problems()
        self.update_preview()
        self.render_tabs() if d.result is not None else None
        self._title()
        ext = os.path.splitext(d.path or ".gu")[1].lower()
        self.st_lang.configure(text={".gu": "궈니르어", ".py": "Python"}.get(ext, "일반 텍스트"))
        if self.find_visible():
            self.find_update()

    def _title(self):
        d = self.cur
        if not d:
            return
        f = os.path.basename(self.folder) if self.folder else ""
        txt = f"{'● ' if d.dirty else ''}{d.name}" + (f" — {f}" if f else "") + " — 궈니르어 에디터"
        self.root.title(txt)
        self.title_lbl.configure(text=txt)
        rel = os.path.relpath(d.path, self.folder) if (d.path and self.folder and d.path.startswith(self.folder)) else (d.path or d.name)
        self.crumb.configure(text="  ›  ".join(rel.replace("\\", "/").split("/")))

    def _cursor_moved(self, d):
        t = d.text
        ln, col = t.index("insert").split(".")
        self.st_pos.configure(text=f"줄 {ln}, 칸 {int(col) + 1}")
        t.tag_remove("curline", "1.0", "end")
        if not t.tag_ranges("sel"):
            t.tag_add("curline", f"{ln}.0", f"{ln}.0+1line")
        t.tag_remove("bracket", "1.0", "end")
        for idx in ("insert", "insert-1c"):
            ch = t.get(idx)
            if ch in "()[]{}":
                m = self._match_bracket(t, idx, ch)
                if m:
                    t.tag_add("bracket", idx)
                    t.tag_add("bracket", m)
                break
        self.draw_gutter()

    def _match_bracket(self, t, idx, ch):
        pairs = {"(": ")", "[": "]", "{": "}"}
        rev = {v: k for k, v in pairs.items()}
        fwd = ch in pairs
        other = pairs.get(ch) or rev.get(ch)
        depth, pos = 0, t.index(idx)
        for _ in range(20000):
            c = t.get(pos)
            if c == ch:
                depth += 1
            elif c == other:
                depth -= 1
                if depth == 0:
                    return pos
            nxt = t.index(f"{pos}+1c") if fwd else t.index(f"{pos}-1c")
            if nxt == pos or (fwd and t.compare(nxt, ">=", "end-1c")):
                return None
            pos = nxt
        return None

    def update_problems(self):
        pt = self.prob_tree
        pt.delete(*pt.get_children())
        ne = nw = 0
        for d in self.docs:
            ps = d.problems
            if not ps:
                continue
            node = pt.insert("", "end", text=f"  {d.name}   {len(ps)}", open=True, values=(id(d), 0))
            for p in ps:
                ne += p.level == "e"
                nw += p.level == "w"
                icon = "⊗" if p.level == "e" else "⚠"
                src = f"   {p.source}" if p.source != "궈니르어" else ""
                pt.insert(node, "end", text=f"{icon}  {p.msg}{src}   [줄 {p.line}]", tags=(p.level,), values=(id(d), p.line))
        if not pt.get_children():
            pt.insert("", "end", text="  작업 영역에 문제가 없어요.", tags=("ok",))
        self.st_prob.configure(text=f"⊗ {ne}  ⚠ {nw}", fg=T["err"] if ne else T["status_fg"])
        lb = self.ptabs["problems"][0]
        lb.configure(text=f"문제  {ne + nw}" if ne + nw else "문제")

    def _prob_go(self, _e=None):
        sel = self.prob_tree.selection()
        if not sel:
            return
        vals = self.prob_tree.item(sel[0], "values")
        if len(vals) < 2 or not int(vals[1]):
            return
        doc = next((d for d in self.docs if str(id(d)) == str(vals[0])), None)
        if doc:
            self.switch(doc)
            self.goto(int(vals[1]))

    def update_preview(self):
        if not self.preview_on:
            return
        d = self.cur
        pt = self.pytext
        y = pt.yview()[0]
        pt.configure(state="normal")
        pt.delete("1.0", "end")
        if not d or not d.is_gu:
            pt.insert("1.0", "  .gu 파일을 열면 여기에 바뀐 파이썬 코드가 보여요.", "ln")
            self.prev_title.configure(text="파이썬 미리보기")
        else:
            code = d.result.python if d.result else ""
            pt.insert("1.0", code)
            for m in PY_RE.finditer(code):
                pt.tag_add(m.lastgroup, f"1.0+{m.start()}c", f"1.0+{m.end()}c")
            for m in PY_FN.finditer(code):
                pt.tag_add("fn", f"1.0+{m.start()}c", f"1.0+{m.end()}c")
            for p in d.problems:
                if p.level == "e":
                    pt.tag_add("eline", f"{p.line}.0", f"{p.line}.0+1line")
            self.prev_title.configure(text=f"미리보기 {os.path.splitext(d.name)[0]}.py")
        pt.configure(state="disabled")
        pt.yview_moveto(d.text.yview()[0] if d else y)

    # ---------- 편집 도우미 ----------
    def _line_before(self, t):
        return t.get("insert linestart", "insert")

    def _on_return(self, d):
        if self.ac.winfo_viewable():
            self._ac_pick()
            return "break"
        t = d.text
        line = self._line_before(t)
        indent = re.match(r"[ \t]*", line).group()
        code = re.sub(r"#.*$", "", line).rstrip()
        if code.endswith(":"):
            indent += "    "
        t.edit_separator()
        if t.tag_ranges("sel"):
            t.delete("sel.first", "sel.last")
        between = t.get("insert-1c") + t.get("insert")
        t.insert("insert", "\n" + indent)
        if between in ("()", "[]", "{}"):
            t.insert("insert", "\n" + indent[:-4] if indent.endswith("    ") else "\n" + indent)
            t.mark_set("insert", "insert-1line lineend")
        t.see("insert")
        return "break"

    def _sel_lines(self, t):
        if t.tag_ranges("sel"):
            a = int(t.index("sel.first").split(".")[0])
            b = int(t.index("sel.last").split(".")[0])
            if t.index("sel.last").endswith(".0") and b > a:
                b -= 1
            return a, b
        ln = int(t.index("insert").split(".")[0])
        return ln, ln

    def _on_tab(self, d):
        if self.ac.winfo_viewable():
            self._ac_pick()
            return "break"
        t = d.text
        a, b = self._sel_lines(t)
        if t.tag_ranges("sel") and b > a:
            for ln in range(a, b + 1):
                t.insert(f"{ln}.0", "    ")
        else:
            col = int(t.index("insert").split(".")[1])
            t.insert("insert", " " * (4 - col % 4))
        return "break"

    def _on_shift_tab(self, d):
        t = d.text
        a, b = self._sel_lines(t)
        for ln in range(a, b + 1):
            lead = re.match(r" {1,4}|\t", t.get(f"{ln}.0", f"{ln}.end"))
            if lead:
                t.delete(f"{ln}.0", f"{ln}.{len(lead.group())}")
        return "break"

    def _on_backspace(self, d):
        t = d.text
        if t.tag_ranges("sel"):
            return None
        pair = t.get("insert-1c") + t.get("insert")
        if pair in ("()", "[]", "{}", '""', "''"):
            t.delete("insert-1c", "insert+1c")
            return "break"
        before = self._line_before(t)
        if before and set(before) == {" "}:
            n = len(before) % 4 or 4
            t.delete(f"insert-{n}c", "insert")
            return "break"
        return None

    def _pair(self, t, a, b):
        if t.tag_ranges("sel"):
            s = t.get("sel.first", "sel.last")
            t.delete("sel.first", "sel.last")
            t.insert("insert", a + s + b)
            return "break"
        nxt = t.get("insert")
        if a == b and nxt == a:
            t.mark_set("insert", "insert+1c")
            return "break"
        if a in "\"'":
            prev = t.get("insert-1c")
            if prev.isalnum() or prev == a:
                return None
        if nxt and not nxt.isspace() and nxt not in ")]}:,":
            return None
        t.insert("insert", a + b)
        t.mark_set("insert", "insert-1c")
        return "break"

    def _skip_close(self, t, c):
        if t.get("insert") == c:
            t.mark_set("insert", "insert+1c")
            return "break"
        return None

    def toggle_comment(self):
        d = self.cur
        if not d:
            return
        t = d.text
        a, b = self._sel_lines(t)
        lines = [t.get(f"{ln}.0", f"{ln}.end") for ln in range(a, b + 1)]
        unc = all(l.lstrip().startswith("#") or not l.strip() for l in lines)
        t.edit_separator()
        for ln, l in zip(range(a, b + 1), lines):
            if not l.strip():
                continue
            i = len(l) - len(l.lstrip())
            if unc:
                m = re.match(r"# ?", l[i:])
                t.delete(f"{ln}.{i}", f"{ln}.{i + len(m.group())}")
            else:
                t.insert(f"{ln}.{i}", "# ")

    def _dup_line(self, t):
        line = t.get("insert linestart", "insert lineend")
        t.insert("insert lineend", "\n" + line)
        t.mark_set("insert", "insert+1line")

    def _move_line(self, t, step):
        ln = int(t.index("insert").split(".")[0])
        n = int(t.index("end-1c").split(".")[0])
        other = ln + step
        if other < 1 or other > n:
            return
        col = t.index("insert").split(".")[1]
        a, b = t.get(f"{ln}.0", f"{ln}.end"), t.get(f"{other}.0", f"{other}.end")
        t.edit_separator()
        t.delete(f"{ln}.0", f"{ln}.end")
        t.insert(f"{ln}.0", b)
        t.delete(f"{other}.0", f"{other}.end")
        t.insert(f"{other}.0", a)
        t.mark_set("insert", f"{other}.{col}")

    def _redo(self, t):
        try:
            t.edit_redo()
        except tk.TclError:
            pass

    def _ev(self, name):
        if self.cur:
            self.cur.text.event_generate(name)

    # ---------- 자동 완성 ----------
    def _keyrel(self, d, e):
        self._cursor_moved(d)
        if e.keysym in ("Up", "Down", "Return", "KP_Enter", "Tab", "Escape", "Shift_L", "Shift_R", "Control_L",
                        "Control_R", "ISO_Left_Tab", "Alt_L", "Alt_R"):
            return
        if e.keysym in ("Left", "Right", "Home", "End", "Prior", "Next"):
            return self._hide_ac()
        if not d.is_gu:
            return
        t = d.text
        m = re.search(r"권일아([ \t]*)(\w*)$", self._line_before(t))
        if not m:
            return self._hide_ac()
        q = m.group(2)
        cmds = list(G.CMD.values())
        if q:
            items = [c for c in cmds if c.n.startswith(q)]
            items += [c for c in cmds if c not in items and (q in c.n or c.py.startswith(q) or q in c.desc)]
        else:
            items = cmds
        if not items or (len(items) == 1 and items[0].n == q):
            return self._hide_ac()
        self.ac_items, self.ac_from = items[:80], len(m.group(0))
        lb = self.ac_list
        lb.delete(0, "end")
        for c in self.ac_items:
            right = (c.py or "구조")
            lb.insert("end", f" {'ƒ' if c.fn else '◆'} 권일아 {c.n}   → {right}")
            lb.itemconfigure("end", foreground=T["fn"] if c.fn else T["k"])
        lb.selection_clear(0, "end")
        lb.selection_set(0)
        lb.see(0)
        bb = t.bbox("insert")
        if not bb:
            return self._hide_ac()
        x, y = t.winfo_rootx() + bb[0], t.winfo_rooty() + bb[1] + bb[3] + 2
        self.ac.geometry(f"+{x}+{y}")
        self.ac.deiconify()
        self.ac.lift()

    def _ac_move(self, step):
        if not self.ac.winfo_viewable():
            return None
        lb = self.ac_list
        cur = (lb.curselection() or (0,))[0]
        n = (cur + step) % lb.size()
        lb.selection_clear(0, "end")
        lb.selection_set(n)
        lb.see(n)
        return "break"

    def _ac_pick(self):
        sel = self.ac_list.curselection()
        if not sel or not self.ac_items or not self.cur:
            return self._hide_ac()
        c = self.ac_items[sel[0]]
        self._hide_ac()
        t = self.cur.text
        tail = "()" if c.fn else ":" if c.n in ("아니면", "시도해", "마무리해") else "" if c.n in (
            "멈춰", "넘어가", "가만있어", "시작해", "끝내") else " "
        t.delete(f"insert-{self.ac_from}c", "insert")
        t.insert("insert", f"권일아 {c.n}{tail}")
        if c.fn:
            t.mark_set("insert", "insert-1c")
        t.focus_set()

    def _hide_ac(self):
        if self.ac.winfo_viewable():
            self.ac.withdraw()

    def _ac_focus_check(self):
        f = self.root.focus_get()
        if not self.cur or f not in (self.cur.text, self.ac_list):
            self._hide_ac()

    # ---------- 마우스 설명 ----------
    def _hover_sched(self, d, e):
        if self.hover_after:
            self.root.after_cancel(self.hover_after)
        self._hover_hide()
        self.hover_after = self.root.after(550, lambda: self._hover_show(d, e.x, e.y))

    def _hover_show(self, d, x, y):
        self.hover_after = None
        if not d.result:
            return
        idx = d.text.index(f"@{x},{y}")
        tok = d.token_at(idx)
        msg = None
        ln = int(idx.split(".")[0])
        if tok is not None and tok.err:
            msg = "⊗ " + tok.err
        elif tok is not None and tok.type == "cmd" and tok.cmd:
            c = tok.cmd
            msg = f"권일아 {c.n}   →   {c.py or '(파이썬에서는 빈 줄)'}\n{c.cat} · {c.desc}"
        elif tok is not None and tok.type == "word":
            w = G.WORD[tok.text]
            msg = f"{w.n}   →   {w.py}\n{w.cat} · {w.desc}"
        elif tok is not None and tok.warn:
            msg = "⚠ " + tok.warn
        if not msg:
            for p in d.problems:
                if p.line == ln:
                    msg = ("⊗ " if p.level == "e" else "⚠ ") + p.msg
                    break
        if not msg:
            return
        self.hover_lbl.configure(text=msg)
        self.hover.geometry(f"+{d.text.winfo_rootx() + x + 12}+{d.text.winfo_rooty() + y + 18}")
        self.hover.deiconify()
        self.hover.lift()

    def _hover_hide(self):
        if self.hover.winfo_viewable():
            self.hover.withdraw()

    # ---------- 찾기 / 바꾸기 ----------
    def find_visible(self):
        return bool(self.findw.winfo_ismapped())

    def show_find(self, replace=False):
        if not self.cur:
            return
        t = self.cur.text
        if t.tag_ranges("sel"):
            s = t.get("sel.first", "sel.last")
            if "\n" not in s:
                self.find_var.set(s)
        if replace:
            self.repl_row.pack(fill="x", padx=6, pady=(0, 5))
        else:
            self.repl_row.pack_forget()
        self.findw.place(relx=1.0, x=-24, y=0, anchor="ne")
        self.findw.lift()
        self.find_entry.focus_set()
        self.find_entry.select_range(0, "end")
        self.find_update()

    def hide_find(self):
        if self.find_visible():
            self.findw.place_forget()
            if self.cur:
                self.cur.text.tag_remove("find", "1.0", "end")
                self.cur.text.tag_remove("findcur", "1.0", "end")
                self.cur.text.focus_set()

    def find_update(self):
        d = self.cur
        if not d:
            return
        t = d.text
        t.tag_remove("find", "1.0", "end")
        t.tag_remove("findcur", "1.0", "end")
        q = self.find_var.get()
        self.find_matches = []
        if q:
            src = d.get()
            low, ql = src.lower(), q.lower()
            i = low.find(ql)
            while i >= 0 and len(self.find_matches) < 5000:
                self.find_matches.append((f"1.0+{i}c", f"1.0+{i + len(q)}c"))
                i = low.find(ql, i + max(1, len(q)))
            for a, b in self.find_matches:
                t.tag_add("find", a, b)
        self.find_i = -1
        if self.find_matches:
            ins = t.index("insert")
            self.find_i = next((k for k, (a, _) in enumerate(self.find_matches) if t.compare(a, ">=", ins)), 0)
            self._find_show()
        else:
            self.find_count.configure(text="결과 없음" if q else "")

    def _find_show(self):
        t = self.cur.text
        t.tag_remove("findcur", "1.0", "end")
        a, b = self.find_matches[self.find_i]
        t.tag_add("findcur", a, b)
        t.see(a)
        self.find_count.configure(text=f"{self.find_i + 1}/{len(self.find_matches)}")
        self.draw_gutter()

    def find_step(self, step):
        if not self.find_matches:
            return
        self.find_i = (self.find_i + step) % len(self.find_matches)
        self._find_show()
        t = self.cur.text
        t.mark_set("insert", self.find_matches[self.find_i][1])

    def replace_one(self):
        if not self.find_matches or self.find_i < 0:
            return
        t = self.cur.text
        a, b = self.find_matches[self.find_i]
        a, b = t.index(a), t.index(b)
        t.delete(a, b)
        t.insert(a, self.repl_var.get())
        t.mark_set("insert", f"{a}+{len(self.repl_var.get())}c")
        self.find_update()

    def replace_all(self):
        d = self.cur
        q = self.find_var.get()
        if not d or not q:
            return
        src = d.get()
        n = len(re.findall(re.escape(q), src, flags=re.I))
        if not n:
            return
        new = re.sub(re.escape(q), lambda m: self.repl_var.get(), src, flags=re.I)
        t = d.text
        t.edit_separator()
        t.delete("1.0", "end")
        t.insert("1.0", new)
        t.edit_separator()
        self.toast(f"{n}개를 바꿨어요.")
        self.find_update()

    # ---------- 이동 ----------
    def goto(self, ln, col=None):
        d = self.cur
        if not d:
            return
        t = d.text
        t.mark_set("insert", f"{ln}.{col}" if col is not None else f"{ln}.0 lineend")
        t.see("insert")
        t.focus_set()
        self._cursor_moved(d)

    def goto_line_dialog(self):
        if not self.cur:
            return
        self.show_palette(":")

    # ---------- 파일 ----------
    def new_file(self, path=None):
        d = Doc(self, path, NEW_TEMPLATE if not path else "")
        self.docs.append(d)
        self.switch(d)
        d.text.mark_set("insert", "2.0")
        return d

    def open_dialog(self):
        ps = filedialog.askopenfilenames(parent=self.root, initialdir=self.folder or None, title="파일 열기",
                                         filetypes=[("궈니르어 파일", "*.gu"), ("파이썬 파일", "*.py"), ("모든 파일", "*.*")])
        for p in ps:
            self.open_file(p)

    def open_file(self, p):
        p = os.path.abspath(p)
        for d in self.docs:
            if d.path and os.path.normcase(d.path) == os.path.normcase(p):
                self.switch(d)
                return d
        try:
            with open(p, encoding="utf-8-sig") as f:
                s = f.read().replace("\r\n", "\n")
        except UnicodeDecodeError:
            try:
                with open(p, encoding="cp949") as f:
                    s = f.read().replace("\r\n", "\n")
            except (OSError, UnicodeDecodeError) as e:
                return self.toast(f"열 수 없는 파일이에요: {e}", err=True)
        except OSError as e:
            return self.toast(f"열지 못했어요: {e}", err=True)
        # 처음 열었던 빈 새 파일은 바꿔치기 (VS Code처럼)
        if len(self.docs) == 1 and not self.docs[0].path and not self.docs[0].dirty:
            self.close_doc(self.docs[0], force=True)
        d = Doc(self, p, s)
        self.docs.append(d)
        self.switch(d)
        d.text.mark_set("insert", "1.0")
        d.text.see("1.0")
        self.update_problems()
        return d

    def _write(self, p, s):
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(s)

    def save(self, d=None):
        d = d or self.cur
        if not d:
            return False
        if not d.path:
            return self.save_as(d)
        try:
            self._write(d.path, d.get())
        except OSError as e:
            messagebox.showerror("궈니르어 에디터", f"저장하지 못했어요.\n{e}", parent=self.root)
            return False
        d.dirty = False
        d.saved = d.get()
        self.render_tabs()
        self._title()
        self.refresh_tree()
        return True

    def save_as(self, d=None):
        d = d or self.cur
        if not d:
            return False
        p = filedialog.asksaveasfilename(parent=self.root, initialdir=self.folder or None, title="다른 이름으로 저장",
                                         initialfile=d.name if d.path else "main.gu", defaultextension=".gu",
                                         filetypes=[("궈니르어 파일", "*.gu"), ("모든 파일", "*.*")])
        if not p:
            return False
        d.path = os.path.abspath(p)
        d.is_gu = d.path.lower().endswith(".gu")
        ok = self.save(d)
        d.analyze()
        self.after_change(d)
        return ok

    def save_all(self):
        for d in self.docs:
            if d.dirty:
                self.save(d)

    def export_py(self):
        d = self.cur
        if not d or not d.is_gu:
            return self.toast(".gu 파일에서만 내보낼 수 있어요.")
        d.analyze()
        errs = [p for p in d.problems if p.level == "e"]
        if errs and not messagebox.askyesno("궈니르어 에디터", f"오류가 {len(errs)}개 있어요. 그래도 .py로 저장할까요?", parent=self.root):
            return
        base = os.path.splitext(d.name)[0]
        p = filedialog.asksaveasfilename(parent=self.root, title="파이썬 파일로 저장", defaultextension=".py",
                                         initialdir=os.path.dirname(d.path) if d.path else self.folder,
                                         initialfile=base + ".py", filetypes=[("파이썬 파일", "*.py")])
        if p:
            self._write(p, d.result.python)
            self.toast(f"파이썬 파일로 저장했어요: {os.path.basename(p)}")
            self.refresh_tree()

    def copy_py(self):
        d = self.cur
        if d and d.result:
            self.root.clipboard_clear()
            self.root.clipboard_append(d.result.python)
            self.toast("파이썬 코드를 복사했어요.")

    def close_doc(self, d, force=False):
        if d.dirty and not force:
            ans = messagebox.askyesnocancel("궈니르어 에디터", f"'{d.name}'의 바뀐 내용을 저장할까요?", parent=self.root)
            if ans is None or (ans and not self.save(d)):
                return False
        i = self.docs.index(d)
        self.docs.remove(d)
        d.text.destroy()
        if self.cur is d:
            self.cur = None
            if self.docs:
                self.switch(self.docs[min(i, len(self.docs) - 1)])
            elif not force:
                self.new_file()
        self.render_tabs()
        self.update_problems()
        return True

    def close_cur(self):
        if self.cur:
            self.close_doc(self.cur)

    # ---------- 탐색기 ----------
    def open_folder_dialog(self):
        p = filedialog.askdirectory(parent=self.root, title="폴더 열기", initialdir=self.folder or None)
        if p:
            self.open_folder(p)

    def open_folder(self, p):
        self.folder = os.path.abspath(p)
        self.folder_lbl.configure(text="  ⌄ " + os.path.basename(self.folder).upper())
        self.no_folder.pack_forget()
        self.refresh_tree()
        self._title()
        if self.proc is None:
            self._term_prompt()

    def refresh_tree(self):
        tr = self.tree
        if not self.folder:
            self.folder_lbl.pack_forget()
            tr.pack_forget()
            self.no_folder.pack(fill="x")
            return
        if not self.folder_lbl.winfo_ismapped():
            self.no_folder.pack_forget()
            self.folder_lbl.pack(fill="x")
            tr.pack(fill="both", expand=True, padx=(2, 0))
        opened = {tr.item(i, "values")[0] for i in self._all_items(tr) if tr.item(i, "open")}
        tr.delete(*tr.get_children())
        self._fill_dir("", self.folder, opened)

    def _all_items(self, tr, parent=""):
        for i in tr.get_children(parent):
            yield i
            yield from self._all_items(tr, i)

    def _fill_dir(self, node, path, opened=()):
        try:
            names = sorted(os.listdir(path), key=lambda n: (not os.path.isdir(os.path.join(path, n)), n.lower()))
        except OSError:
            return
        for n in names:
            if n.startswith(".") or n == "__pycache__":
                continue
            full = os.path.join(path, n)
            if os.path.isdir(full):
                it = self.tree.insert(node, "end", text=" " + n, values=(full, "dir"), image=self.img["dir"],
                                      open=full in opened)
                if full in opened:
                    self._fill_dir(it, full, opened)
                else:
                    self.tree.insert(it, "end", text="…", values=("", "dummy"))
            else:
                ext = os.path.splitext(n)[1].lower()
                img = self.img["gu" if ext == ".gu" else "py" if ext == ".py" else "file"]
                self.tree.insert(node, "end", text=" " + n, values=(full, "file"), image=img)

    def _tree_open(self, _e=None):
        it = self.tree.focus()
        kids = self.tree.get_children(it)
        if len(kids) == 1 and self.tree.item(kids[0], "values")[1:] == ("dummy",):
            self.tree.delete(kids[0])
            self._fill_dir(it, self.tree.item(it, "values")[0])

    def _tree_activate(self, _e=None):
        it = self.tree.focus()
        if not it:
            return
        path, kind = self.tree.item(it, "values")[:2]
        if kind == "file":
            ext = os.path.splitext(path)[1].lower()
            if ext in TEXT_EXT or ext == "":
                self.open_file(path)
            else:
                self.toast("글자로 된 파일만 열 수 있어요.")
        return "break"

    def _tree_target_dir(self):
        it = self.tree.focus()
        if it:
            path, kind = self.tree.item(it, "values")[:2]
            return path if kind == "dir" else os.path.dirname(path)
        return self.folder

    def _tree_menu(self, e):
        it = self.tree.identify_row(e.y)
        if it:
            self.tree.focus(it)
            self.tree.selection_set(it)
        m = tk.Menu(self.root, tearoff=0, bg=T["widget"], fg=T["fg"], activebackground=T["list_sel"], font=self.ui)
        m.add_command(label="새 파일…", command=self.new_file_in_folder)
        m.add_command(label="새 폴더…", command=self.new_folder)
        if it:
            m.add_separator()
            m.add_command(label="이름 바꾸기…", command=self.rename_item)
            m.add_command(label="삭제", command=self.delete_item)
            path = self.tree.item(it, "values")[0]
            if path.lower().endswith(".gu"):
                m.add_separator()
                m.add_command(label="실행", command=lambda: (self.open_file(path), self.run()))
        m.add_separator()
        m.add_command(label="파일 탐색기에서 열기", command=self.reveal)
        m.add_command(label="새로 고침", command=self.refresh_tree)
        m.tk_popup(e.x_root, e.y_root)

    def new_file_in_folder(self):
        if not self.folder:
            return self.new_file()
        name = simpledialog.askstring("새 파일", "파일 이름 (.gu는 저절로 붙어요)", parent=self.root)
        if not name:
            return
        if not os.path.splitext(name)[1]:
            name += ".gu"
        p = os.path.join(self._tree_target_dir(), name)
        if os.path.exists(p):
            return self.toast("같은 이름의 파일이 있어요.", err=True)
        self._write(p, NEW_TEMPLATE if p.lower().endswith(".gu") else "")
        self.refresh_tree()
        d = self.open_file(p)
        if d and p.lower().endswith(".gu"):
            d.text.mark_set("insert", "2.0")

    def new_folder(self):
        if not self.folder:
            return self.open_folder_dialog()
        name = simpledialog.askstring("새 폴더", "폴더 이름", parent=self.root)
        if name:
            os.makedirs(os.path.join(self._tree_target_dir(), name), exist_ok=True)
            self.refresh_tree()

    def rename_item(self):
        it = self.tree.focus()
        if not it:
            return
        path = self.tree.item(it, "values")[0]
        new = simpledialog.askstring("이름 바꾸기", "새 이름", initialvalue=os.path.basename(path), parent=self.root)
        if not new or new == os.path.basename(path):
            return
        dst = os.path.join(os.path.dirname(path), new)
        try:
            os.rename(path, dst)
        except OSError as e:
            return self.toast(f"바꾸지 못했어요: {e}", err=True)
        for d in self.docs:
            if d.path and os.path.normcase(d.path) == os.path.normcase(path):
                d.path = dst
        self.render_tabs()
        self._title()
        self.refresh_tree()

    def delete_item(self):
        it = self.tree.focus()
        if not it:
            return
        path = self.tree.item(it, "values")[0]
        if not messagebox.askyesno("삭제", f"'{os.path.basename(path)}'을(를) 지울까요?\n되돌릴 수 없어요.", parent=self.root):
            return
        try:
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
        except OSError as e:
            return self.toast(f"지우지 못했어요: {e}", err=True)
        for d in list(self.docs):
            if d.path and os.path.normcase(d.path).startswith(os.path.normcase(path)):
                self.close_doc(d, force=True)
        if not self.docs:
            self.new_file()
        self.refresh_tree()

    def reveal(self):
        p = self._tree_target_dir() or self.folder
        if not p:
            return
        try:
            if IS_WIN:
                os.startfile(p)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", p])
            else:
                subprocess.Popen(["xdg-open", p])
        except OSError:
            pass

    # ---------- 검색 ----------
    def _walk(self, limit=4000):
        if not self.folder:
            return
        n = 0
        for root, dirs, files in os.walk(self.folder):
            dirs[:] = [x for x in dirs if not x.startswith(".") and x not in ("__pycache__", "node_modules", "runtime")]
            for f in files:
                yield os.path.join(root, f)
                n += 1
                if n >= limit:
                    return

    def do_search(self):
        q = self.search_var.get()
        st = self.search_tree
        st.delete(*st.get_children())
        if not q or not self.folder:
            self.search_info.configure(text="먼저 폴더를 열어 주세요." if not self.folder else "찾을 말을 써 주세요.")
            return
        total, files = 0, 0
        for p in self._walk():
            if os.path.splitext(p)[1].lower() not in (".gu", ".py", ".txt", ".md"):
                continue
            try:
                with open(p, encoding="utf-8-sig") as f:
                    lines = f.read().split("\n")
            except (OSError, UnicodeDecodeError):
                continue
            hits = [(i + 1, l) for i, l in enumerate(lines) if q.lower() in l.lower()]
            if hits:
                files += 1
                node = st.insert("", "end", text=f" {os.path.relpath(p, self.folder)}   {len(hits)}", open=True, values=(p, 0))
                for ln, l in hits[:200]:
                    st.insert(node, "end", text=f"   {ln}:  {l.strip()[:80]}", values=(p, ln))
                total += len(hits)
        self.search_info.configure(text=f"파일 {files}개에서 {total}개 찾았어요." if total else "찾지 못했어요.")

    def _search_open(self, _e=None):
        sel = self.search_tree.selection()
        if not sel:
            return
        p, ln = self.search_tree.item(sel[0], "values")[:2]
        self.open_file(p)
        if int(ln):
            self.goto(int(ln))
            self.find_var.set(self.search_var.get())

    # ---------- 명령어 목록 ----------
    def _fill_ref(self):
        tr = self.ref_tree
        tr.delete(*tr.get_children())
        q = self.ref_var.get().strip().lower()
        groups = {}
        for row in G.reference():
            if not q or q in " ".join(row).lower():
                groups.setdefault(row[2], []).append(row)
        for cat, rows in groups.items():
            node = tr.insert("", "end", text=f" {cat}", open=True, tags=("cat",))
            for name, py, _c, desc in rows:
                tr.insert(node, "end", text=f" {name}  →  {py}", values=(name, desc))

    def _ref_insert(self, _e=None):
        it = self.ref_tree.focus()
        vals = self.ref_tree.item(it, "values") if it else ()
        if not vals or not self.cur:
            return
        name = vals[0]
        c = G.CMD.get(name.replace("권일아 ", ""))
        fn = bool(c and c.fn and name.startswith("권일아"))
        t = self.cur.text
        t.insert("insert", name + ("()" if fn else ""))
        if fn:
            t.mark_set("insert", "insert-1c")
        t.focus_set()
        return "break"

    # ---------- 명령 팔레트 ----------
    def _commands(self):
        out = []
        for menu, items in self._menu_spec():
            for it in items:
                if it:
                    out.append((f"{menu}: {it[0]}", it[1], it[2]))
        return out

    def show_palette(self, prefix=">"):
        if self.palette and self.palette.winfo_exists():
            self.palette.destroy()
        w = self.palette = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.configure(bg=T["widget_bd"])
        width = min(640, self.root.winfo_width() - 80)
        x = self.root.winfo_rootx() + (self.root.winfo_width() - width) // 2
        w.geometry(f"{width}x330+{x}+{self.root.winfo_rooty() + 40}")
        inner = tk.Frame(w, bg=T["widget"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        var = tk.StringVar(value=prefix)
        e = self._entry(inner, var)
        e.pack(fill="x", padx=6, pady=6, ipady=4)
        hint = tk.Label(inner, text="", font=self.ui_s, bg=T["widget"], fg=T["mute"], anchor="w", padx=10)
        hint.pack(fill="x")
        tv = ttk.Treeview(inner, columns=("k",), show="tree", selectmode="browse", style="Pal.Treeview")
        tv.column("#0", stretch=True)
        tv.column("k", width=150, stretch=False, anchor="e")
        tv.tag_configure("k", foreground=T["mute"])
        tv.pack(fill="both", expand=True, padx=4, pady=(0, 6))
        items = []

        def add(label, key, item):
            iid = tv.insert("", "end", text="  " + label, values=(key or "",))
            items.append((iid, item))

        def fill(*_):
            nonlocal items
            s = var.get()
            tv.delete(*tv.get_children())
            items = []
            if s.startswith(">"):
                q = s[1:].strip().lower()
                hint.configure(text="명령 실행")
                for label, key, fn in self._commands():
                    if q in label.lower():
                        add(label, key, ("cmd", fn))
            elif s.startswith(":"):
                hint.configure(text="줄 번호를 쓰고 Enter (예: :12)")
                n = s[1:].strip()
                if n.isdigit():
                    add(f"{n}번째 줄로 가기", "", ("line", int(n)))
            else:
                q = s.strip().lower()
                hint.configure(text="파일 이름으로 찾기 · '>' 명령 · ':' 줄로 이동")
                seen = set()
                for d in self.docs:
                    if d.path and q in d.name.lower():
                        add(d.name, "열려 있음", ("file", d.path))
                        seen.add(d.path)
                for p in self._walk():
                    if p in seen or q not in os.path.basename(p).lower():
                        continue
                    if os.path.splitext(p)[1].lower() not in TEXT_EXT:
                        continue
                    add(os.path.basename(p), os.path.relpath(os.path.dirname(p), self.folder), ("file", p))
                    if len(items) > 200:
                        break
                if not self.folder and not items:
                    hint.configure(text="폴더를 열면 파일 이름으로 찾을 수 있어요 · '>' 명령 · ':' 줄로 이동")
            if items:
                tv.selection_set(items[0][0])

        def run(_e=None):
            sel = tv.selection()
            item = next((it for iid, it in items if iid == (sel[0] if sel else None)), None)
            if not item:
                return "break"
            kind, val = item
            close()
            if kind == "cmd":
                self.root.after(10, val)
            elif kind == "line":
                self.goto(val)
            else:
                self.open_file(val)
            return "break"

        def move(step):
            if not items:
                return "break"
            ids = [iid for iid, _ in items]
            sel = tv.selection()
            cur = ids.index(sel[0]) if sel and sel[0] in ids else 0
            n = ids[(cur + step) % len(ids)]
            tv.selection_set(n)
            tv.see(n)
            return "break"

        def close(_e=None):
            if w.winfo_exists():
                w.destroy()
            if self.cur:
                self.cur.text.focus_set()

        var.trace_add("write", fill)
        e.bind("<Return>", run)
        e.bind("<Escape>", close)
        e.bind("<Down>", lambda ev: move(1))
        e.bind("<Up>", lambda ev: move(-1))
        tv.bind("<Double-1>", run)
        w.bind("<FocusOut>", lambda ev: w.after(100, lambda: close() if w.winfo_exists() and w.focus_get() is None else None))
        fill()
        e.focus_force()
        e.icursor("end")

    # ---------- 실행 / 터미널 ----------
    def check_now(self):
        if self.cur:
            self.cur.analyze()
            self.after_change(self.cur)
            n = len([p for p in self.cur.problems if p.level == "e"])
            self.show_panel("problems")
            self.toast("오류가 없어요." if not n else f"오류가 {n}개 있어요.", err=bool(n))

    def _ready_to_run(self):
        d = self.cur
        if not d:
            return None
        if not d.is_gu and not (d.path or "").lower().endswith(".py"):
            self.toast(".gu 파일만 실행할 수 있어요.")
            return None
        if d.is_gu:
            d.analyze()
            self.after_change(d)
            errs = [p for p in d.problems if p.level == "e"]
            if errs:
                self.show_panel("problems")
                self.goto(errs[0].line)
                self.toast(f"오류가 {len(errs)}개 있어서 실행하지 않았어요.", err=True)
                return None
        if (d.dirty or not d.path) and not self.save(d):
            return None
        return d

    def run(self):
        if self.proc:
            return self.toast("이미 실행 중이에요. 멈추려면 Shift+F5", err=True)
        d = self._ready_to_run()
        if not d:
            return
        self.show_panel("terminal")
        rel = os.path.relpath(d.path, self.folder) if self.folder and d.path.startswith(self.folder) else d.path
        self.term_write(f"\n> gu {rel}\n", "cmd")
        self._spawn(gu_command(d.path), os.path.dirname(d.path))

    def run_external(self):
        d = self._ready_to_run()
        if not d:
            return
        cmd, cwd = gu_command(d.path, pause=True), os.path.dirname(d.path)
        try:
            if IS_WIN:
                subprocess.Popen(cmd, cwd=cwd, creationflags=subprocess.CREATE_NEW_CONSOLE)
            elif sys.platform == "darwin":
                q = " ".join("'" + c.replace("'", "'\\''") + "'" for c in cmd)
                subprocess.Popen(["osascript", "-e", f'tell application "Terminal" to do script "cd \'{cwd}\' && {q}"'])
            else:
                term = next((x for x in ("x-terminal-emulator", "gnome-terminal", "konsole", "xterm") if shutil.which(x)), None)
                if not term:
                    return self.toast("터미널 프로그램을 찾지 못했어요. F5로 아래 터미널에서 실행해 주세요.", err=True)
                subprocess.Popen([term, "-e"] + cmd, cwd=cwd)
            self.toast(f"새 창에서 실행했어요: {d.name}")
        except OSError as e:
            self.toast(f"실행하지 못했어요: {e}", err=True)

    def _spawn(self, cmd, cwd, shell=False):
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", NO_COLOR="1")
        if IS_WIN and os.path.isdir(HOME):
            env["PATH"] = HOME + os.pathsep + env.get("PATH", "")
        try:
            self.proc = subprocess.Popen(cmd, cwd=cwd or None, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, env=env, shell=shell, creationflags=NOWIN)
        except OSError as e:
            self.proc = None
            self.term_write(f"시작하지 못했어요: {e}\n", "err")
            return
        self._term_prompt()
        self.st_run.configure(text="  ▶ 실행 중…  ", bg=T["status_run"], fg="white")
        for stream, tag in ((self.proc.stdout, None), (self.proc.stderr, "err")):
            threading.Thread(target=self._reader, args=(self.proc, stream, tag), daemon=True).start()
        threading.Thread(target=self._waiter, args=(self.proc,), daemon=True).start()
        self.term_entry.focus_set()

    def _reader(self, proc, stream, tag):
        dec = codecs.getincrementaldecoder("utf-8")(errors="replace")
        while True:
            try:
                chunk = stream.read1(4096) if hasattr(stream, "read1") else stream.read(1)
            except (OSError, ValueError):
                break
            if not chunk:
                break
            self.outq.put((proc, dec.decode(chunk), tag))
        tail = dec.decode(b"", final=True)
        if tail:
            self.outq.put((proc, tail, tag))

    def _waiter(self, proc):
        rc = proc.wait()
        self.outq.put((proc, None, rc))

    def _pump(self):
        try:
            while True:
                proc, s, tag = self.outq.get_nowait()
                if s is None:
                    if proc is self.proc:
                        self.root.after(80, lambda p=proc, rc=tag: self._finished(p, rc))
                else:
                    self.term_write(s, tag)
        except queue.Empty:
            pass
        self.root.after(40, self._pump)

    def _finished(self, proc, rc):
        if proc is not self.proc:
            return
        self.proc = None
        self.term_write(f"\n[끝났어요 · 종료 코드 {rc}]\n", "dim" if rc == 0 else "err")
        self.st_run.configure(text="", bg=T["status"])
        self._term_prompt()

    def stop(self):
        p = self.proc
        if not p:
            return
        try:
            if IS_WIN:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, creationflags=NOWIN)
            else:
                p.kill()
        except OSError:
            pass
        self.term_write("\n[멈췄어요]\n", "err")

    def term_write(self, s, tag=None):
        t = self.term_text
        t.configure(state="normal")
        t.insert("end", s, tag or ())
        if int(t.index("end-1c").split(".")[0]) > 5000:
            t.delete("1.0", "1000.0")
        t.configure(state="disabled")
        t.see("end")

    def term_clear(self):
        self.term_text.configure(state="normal")
        self.term_text.delete("1.0", "end")
        self.term_text.configure(state="disabled")

    def _term_prompt(self):
        if self.proc:
            self.term_prompt.configure(text="입력 ▸ ", fg=T["fn"])
        else:
            here = self.folder or os.getcwd()
            self.term_prompt.configure(text=f"{os.path.basename(here) or here} > ", fg=T["ok"])

    def _term_enter(self, _e=None):
        s = self.term_entry.get()
        self.term_entry.delete(0, "end")
        if self.proc:
            self.term_write(s + "\n", "inp")
            try:
                self.proc.stdin.write((s + "\n").encode("utf-8"))
                self.proc.stdin.flush()
            except OSError:
                pass
            return "break"
        if not s.strip():
            return "break"
        self.hist.append(s)
        self.hist_i = len(self.hist)
        cwd = self.folder or os.getcwd()
        self.term_write(f"\n> {s}\n", "cmd")
        if s.strip() in ("cls", "clear"):
            self.term_clear()
            return "break"
        m = re.match(r"cd\s+(.+)", s.strip())
        if m:
            p = os.path.abspath(os.path.join(cwd, m.group(1).strip('"')))
            if os.path.isdir(p):
                self.open_folder(p)
            else:
                self.term_write("폴더를 찾을 수 없어요.\n", "err")
            return "break"
        if re.match(r"\s*gu(\s|$)", s) and not (IS_WIN and os.path.isfile(GU_EXE)):
            import shlex
            self._spawn([console_python(), "-I", "-X", "utf8", "-u", RUNNER] + shlex.split(s)[1:], cwd)
        elif IS_WIN:
            self._spawn(f"chcp 65001>nul & {s}", cwd, shell=True)
        else:
            self._spawn(s, cwd, shell=True)
        return "break"

    def _term_hist(self, step):
        if not self.hist or self.proc:
            return "break"
        self.hist_i = max(0, min(len(self.hist), self.hist_i + step))
        self.term_entry.delete(0, "end")
        if self.hist_i < len(self.hist):
            self.term_entry.insert(0, self.hist[self.hist_i])
        return "break"

    def focus_terminal(self):
        self.show_panel("terminal")

    # ---------- 기타 ----------
    def zoom(self, step):
        size = max(8, min(32, self.mono.cget("size") + step))
        for f in (self.mono, self.mono_i):
            f.configure(size=size)
        self.mono_s.configure(size=max(9, size - 2))
        for d in self.docs:
            d.text.configure(tabs=(self.mono.measure("    "),))
        self.draw_gutter()

    _toast_w = None

    def toast(self, msg, ms=3200, err=False):
        if self._toast_w and self._toast_w.winfo_exists():
            self._toast_w.destroy()
        w = self._toast_w = tk.Frame(self.root, bg=T["widget_bd"])
        inner = tk.Frame(w, bg=T["widget"])
        inner.pack(padx=1, pady=1)
        tk.Label(inner, text=("⊗  " if err else "ⓘ  ") + msg, font=self.ui, bg=T["widget"],
                 fg=T["err"] if err else T["info"], padx=12, pady=10).pack(side="left")
        tk.Label(inner, text="", bg=T["widget"]).pack(side="left")
        w.place(relx=1.0, rely=1.0, x=-14, y=-34, anchor="se")
        w.lift()
        self.root.after(ms, lambda: w.destroy() if w.winfo_exists() else None)

    def show_keys(self):
        self.toast("F5 실행 · Ctrl+F5 새 창 실행 · Ctrl+Shift+P 명령 · Ctrl+P 파일 찾기 · Ctrl+F 찾기 · "
                   "Ctrl+/ 주석 · Alt+↑↓ 줄 이동 · Ctrl+D 줄 복제", 9000)

    def about(self):
        messagebox.showinfo("궈니르어", f"궈니르어 {G.VERSION}\n파이썬 {sys.version.split()[0]} 기반\n\n설치 폴더: {HOME}", parent=self.root)

    def quit(self):
        for d in list(self.docs):
            if d.dirty:
                self.switch(d)
                ans = messagebox.askyesnocancel("궈니르어 에디터", f"'{d.name}'의 바뀐 내용을 저장할까요?", parent=self.root)
                if ans is None or (ans and not self.save(d)):
                    return
        self.stop()
        self._save_cfg()
        self.root.destroy()


def main():
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Gwonir.Editor")
        except Exception:
            pass
    root = tk.Tk()
    App(root, sys.argv[1] if len(sys.argv) > 1 else None)
    root.mainloop()


if __name__ == "__main__":
    main()
