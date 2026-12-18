# -*- coding: utf-8 -*-
"""궈니르어 핵심: 궈니르어 코드를 검사하고 파이썬 코드로 1:1 변환합니다.

줄 번호는 바뀌지 않습니다. '권일아 시작해'와 '권일아 끝내' 줄은 빈 줄이 됩니다.
"""
import keyword
import re

VERSION = "1.0"

CMDS = [
    ("시작해", "", "구조", "코드 시작 (혼자 맨 첫 줄)"),
    ("끝내", "", "구조", "코드 끝 (혼자 맨 끝 줄)"),
    ("판단해", "if", "조건", "조건이 맞으면 실행"),
    ("다시판단해", "elif", "조건", "앞 조건이 틀렸을 때 다른 조건"),
    ("아니면", "else", "조건", "위 조건이 모두 틀렸을 때"),
    ("비교해", "match", "조건", "값을 여러 경우와 비교"),
    ("경우", "case", "조건", "비교해 안의 각 경우"),
    ("하나씩해", "for", "반복", "하나씩 꺼내며 반복"),
    ("반복해", "while", "반복", "조건이 맞는 동안 반복"),
    ("멈춰", "break", "반복", "반복을 바로 끝냄"),
    ("넘어가", "continue", "반복", "다음 차례로 건너뜀"),
    ("가만있어", "pass", "반복", "아무것도 안 함"),
    ("정의해", "def", "함수", "함수 만들기"),
    ("돌려줘", "return", "함수", "결과 돌려주기"),
    ("간단히", "lambda", "함수", "한 줄짜리 함수"),
    ("내놔", "yield", "함수", "값을 하나씩 내보냄"),
    ("전체로", "global", "함수", "바깥 전체 변수 사용"),
    ("바깥으로", "nonlocal", "함수", "바로 바깥 함수 변수 사용"),
    ("동시에", "async", "함수", "비동기 표시"),
    ("기다려", "await", "함수", "비동기 작업 기다림"),
    ("설계해", "class", "클래스", "클래스 만들기"),
    ("타입정해", "type", "클래스", "타입 별칭 만들기"),
    ("가져와", "import", "모듈", "모듈 불러오기"),
    ("열어", "from", "모듈", "모듈에서 일부만 꺼낼 때"),
    ("시도해", "try", "예외 처리", "에러가 날 수 있는 코드"),
    ("실패하면", "except", "예외 처리", "에러가 났을 때"),
    ("마무리해", "finally", "예외 처리", "마지막에 꼭 실행"),
    ("에러내", "raise", "예외 처리", "일부러 에러 발생"),
    ("확인해", "assert", "예외 처리", "조건이 틀리면 에러"),
    ("사용해", "with", "기타 문장", "쓰고 나면 자동으로 닫기"),
    ("지워", "del", "기타 문장", "변수·항목 삭제"),
    ("말해", "print", "내장 함수", "화면에 출력"),
    ("물어봐", "input", "내장 함수", "입력받기"),
    ("길이재", "len", "내장 함수", "길이·개수"),
    ("범위만들어", "range", "내장 함수", "숫자 범위"),
    ("절댓값구해", "abs", "내장 함수", "절댓값"),
    ("반올림해", "round", "내장 함수", "반올림"),
    ("거듭제곱해", "pow", "내장 함수", "거듭제곱"),
    ("몫나머지구해", "divmod", "내장 함수", "몫과 나머지"),
    ("합계구해", "sum", "내장 함수", "전부 더하기"),
    ("최댓값구해", "max", "내장 함수", "가장 큰 값"),
    ("최솟값구해", "min", "내장 함수", "가장 작은 값"),
    ("전부맞아", "all", "내장 함수", "모두 참인지"),
    ("하나라도맞아", "any", "내장 함수", "하나라도 참인지"),
    ("정렬해", "sorted", "내장 함수", "정렬된 새 목록"),
    ("뒤집어", "reversed", "내장 함수", "거꾸로"),
    ("번호붙여", "enumerate", "내장 함수", "번호와 값 같이"),
    ("묶어", "zip", "내장 함수", "짝지어 묶기"),
    ("전부적용해", "map", "내장 함수", "모든 항목에 함수 적용"),
    ("걸러내", "filter", "내장 함수", "조건 맞는 것만"),
    ("반복자만들어", "iter", "내장 함수", "반복자 만들기"),
    ("다음꺼줘", "next", "내장 함수", "다음 값"),
    ("비동기반복자만들어", "aiter", "내장 함수", "비동기 반복자"),
    ("비동기다음꺼줘", "anext", "내장 함수", "비동기 다음 값"),
    ("정수로바꿔", "int", "타입 변환", "정수로"),
    ("실수로바꿔", "float", "타입 변환", "실수로"),
    ("문자열로바꿔", "str", "타입 변환", "문자열로"),
    ("참거짓으로바꿔", "bool", "타입 변환", "참·거짓으로"),
    ("복소수로바꿔", "complex", "타입 변환", "복소수로"),
    ("리스트만들어", "list", "타입 변환", "리스트"),
    ("튜플만들어", "tuple", "타입 변환", "튜플"),
    ("사전만들어", "dict", "타입 변환", "딕셔너리"),
    ("집합만들어", "set", "타입 변환", "집합"),
    ("고정집합만들어", "frozenset", "타입 변환", "바꿀 수 없는 집합"),
    ("바이트로바꿔", "bytes", "타입 변환", "바이트로"),
    ("바이트배열만들어", "bytearray", "타입 변환", "바이트 배열"),
    ("메모리보여줘", "memoryview", "타입 변환", "메모리 보기"),
    ("자르기만들어", "slice", "타입 변환", "자르기 범위"),
    ("기본객체", "object", "타입 변환", "기본 객체"),
    ("글자로바꿔", "chr", "문자·숫자", "코드 → 글자"),
    ("코드값구해", "ord", "문자·숫자", "글자 → 코드"),
    ("이진수로바꿔", "bin", "문자·숫자", "2진수 문자열"),
    ("팔진수로바꿔", "oct", "문자·숫자", "8진수 문자열"),
    ("십육진수로바꿔", "hex", "문자·숫자", "16진수 문자열"),
    ("형식맞춰", "format", "문자·숫자", "형식 맞춰 표시"),
    ("그대로보여줘", "repr", "문자·숫자", "개발자용 표현"),
    ("아스키로바꿔", "ascii", "문자·숫자", "ASCII로 표현"),
    ("종류알려줘", "type", "객체·검사", "값의 타입"),
    ("종류맞아", "isinstance", "객체·검사", "타입 검사"),
    ("자식맞아", "issubclass", "객체·검사", "자식 클래스 검사"),
    ("부를수있어", "callable", "객체·검사", "호출 가능한지"),
    ("번호알려줘", "id", "객체·검사", "고유 번호"),
    ("해시구해", "hash", "객체·검사", "해시값"),
    ("목록보여줘", "dir", "객체·검사", "속성 목록"),
    ("변수보여줘", "vars", "객체·검사", "객체의 변수들"),
    ("전역보여줘", "globals", "객체·검사", "전체 변수들"),
    ("지역보여줘", "locals", "객체·검사", "지역 변수들"),
    ("속성가져와", "getattr", "객체·검사", "속성 값 가져오기"),
    ("속성정해", "setattr", "객체·검사", "속성 값 정하기"),
    ("속성있어", "hasattr", "객체·검사", "속성 있는지"),
    ("속성지워", "delattr", "객체·검사", "속성 지우기"),
    ("부모불러", "super", "클래스 도우미", "부모 클래스"),
    ("속성으로해", "property", "클래스 도우미", "메서드를 속성처럼"),
    ("클래스메서드로해", "classmethod", "클래스 도우미", "클래스 메서드"),
    ("정적메서드로해", "staticmethod", "클래스 도우미", "정적 메서드"),
    ("파일열어", "open", "실행·파일", "파일 열기"),
    ("계산해", "eval", "실행·파일", "문자열 식 계산"),
    ("실행해", "exec", "실행·파일", "문자열 코드 실행"),
    ("컴파일해", "compile", "실행·파일", "코드 컴파일"),
    ("잠깐멈춰봐", "breakpoint", "실행·파일", "디버거"),
    ("나가", "exit", "실행·파일", "프로그램 종료"),
    ("그만둬", "quit", "실행·파일", "프로그램 종료"),
    ("도와줘", "help", "실행·파일", "도움말"),
    ("저작권보여줘", "copyright", "정보 출력", "저작권"),
    ("만든사람보여줘", "credits", "정보 출력", "만든 사람들"),
    ("라이선스보여줘", "license", "정보 출력", "라이선스"),
]
WORDS = [
    ("참", "True", "값", "참"), ("거짓", "False", "값", "거짓"), ("없음", "None", "값", "값이 없음"),
    ("생략", "Ellipsis", "값", "생략(...)"), ("미구현", "NotImplemented", "값", "구현 안 됨"),
    ("그리고", "and", "연결어", "둘 다 참"), ("또는", "or", "연결어", "하나라도 참"),
    ("아닌", "not", "연결어", "반대로"), ("안에", "in", "연결어", "포함 여부"),
    ("바로", "is", "연결어", "같은 객체인지"), ("별명", "as", "연결어", "다른 이름 붙이기"),
    ("나머지", "_", "연결어", "비교해의 기본 경우 (권일아 경우 나머지:)"),
]
FNCATS = {"내장 함수", "타입 변환", "문자·숫자", "객체·검사", "클래스 도우미", "실행·파일", "정보 출력"}


class Cmd:
    __slots__ = ("n", "py", "cat", "desc", "fn")

    def __init__(self, n, py, cat, desc):
        self.n, self.py, self.cat, self.desc = n, py, cat, desc
        self.fn = cat in FNCATS


CMD = {c[0]: Cmd(*c) for c in CMDS}
WORD = {w[0]: Cmd(*w) for w in WORDS}
BLOCK = {"판단해", "다시판단해", "아니면", "비교해", "경우", "하나씩해", "반복해",
         "정의해", "설계해", "시도해", "실패하면", "마무리해", "사용해"}
REV, REVFN = {}, {}
for _c in CMD.values():
    if _c.py:
        (REVFN if _c.fn else REV)[_c.py] = "권일아 " + _c.n
for _w in WORD.values():
    if _w.py != "_":
        REV[_w.py] = _w.n
PYKW = set(keyword.kwlist)
PYFN = set(REVFN)

ALIAS = {"출력해": "말해", "출력": "말해", "프린트": "말해", "보여줘": "말해", "입력해": "물어봐",
         "입력받아": "물어봐", "만약": "판단해", "만약에": "판단해", "함수": "정의해", "리턴": "돌려줘",
         "반환해": "돌려줘", "끝": "끝내", "끝내줘": "끝내", "시작": "시작해", "길이": "길이재"}


def _lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def suggest(word):
    """없는 명령어와 가장 비슷한 명령어 이름을 찾습니다."""
    if word in ALIAS:
        return ALIAS[word]
    stem = re.sub(r"(해줘|해|줘)$", "", word)
    if len(stem) >= 2:
        for c in CMD.values():
            if stem in c.desc:
                return c.n
    best, bd = None, 99
    for k in CMD:
        s = _lev(word, k) - (1 if (k in word or word in k) else 0)
        if s < bd:
            best, bd = k, s
    return best if bd <= max(2, -(-len(word) // 2)) else None


class Tok:
    __slots__ = ("type", "text", "pos", "line", "err", "warn", "py", "name", "cmd", "f", "pre", "q", "ok")

    def __init__(self, type, text, **kw):
        self.type, self.text = type, text
        self.pos = self.line = 0
        self.err = self.warn = self.py = self.name = self.cmd = self.pre = self.q = None
        self.f = self.ok = False
        for k, v in kw.items():
            setattr(self, k, v)


class Problem:
    __slots__ = ("line", "level", "msg", "source")

    def __init__(self, line, level, msg, source="궈니르어"):
        self.line, self.level, self.msg, self.source = line, level, msg, source

    @property
    def is_error(self):
        return self.level == "e"

    def __repr__(self):
        return f"Problem({self.line}, {self.level!r}, {self.msg!r})"


_ID = re.compile(r"[^\W\d]\w*")
_NUM = re.compile(r"0[xXoObB][0-9a-fA-F_]+|(?:\d[\d_]*(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?[jJ]?")
_STR = re.compile(r"([rRbBfFuU]{1,2})?('''|\"\"\"|'|\")")
_SKIP = {"ws", "nl", "com"}


def scan(src, base_line=1, base_pos=0):
    """궈니르어 코드를 토큰으로 나눕니다."""
    out = []
    i, line, prev, n = 0, base_line, None, len(src)

    def add(t):
        nonlocal line, prev
        t.line, t.pos = line, base_pos + i
        out.append(t)
        line += t.text.count("\n")
        if t.type not in _SKIP:
            prev = t

    while i < n:
        c = src[i]
        if c == "\n":
            add(Tok("nl", c)); i += 1; continue
        if c in " \t\r\f":
            j = i + 1
            while j < n and src[j] in " \t\r\f":
                j += 1
            add(Tok("ws", src[i:j])); i = j; continue
        if c == "#":
            j = src.find("\n", i)
            j = n if j < 0 else j
            add(Tok("com", src[i:j])); i = j; continue
        m = _STR.match(src, i)
        if m:
            pre, q = m.group(1) or "", m.group(2)
            j, ok = m.end(), False
            while j < n:
                ch = src[j]
                if ch == "\\":
                    j += 2; continue
                if len(q) == 1 and ch == "\n":
                    break
                if src.startswith(q, j):
                    j += len(q); ok = True; break
                j += 1
            j = min(j, n)
            add(Tok("str", src[i:j], f="f" in pre.lower(), pre=pre, q=q, ok=ok,
                    err=None if ok else "따옴표가 닫히지 않았어요. 문자열을 같은 따옴표로 닫아 주세요."))
            i = j; continue
        m = _NUM.match(src, i)
        if m and m.group():
            add(Tok("num", m.group())); i = m.end(); continue
        m = _ID.match(src, i)
        if m:
            w = m.group()
            if w == "권일아":
                j = i + 3
                while j < n and src[j] in " \t":
                    j += 1
                nm = _ID.match(src, j) if j > i + 3 else None
                if not nm:
                    add(Tok("cmd", w, err="'권일아' 뒤에 한 칸 띄우고 명령어를 써야 해요. (예: 권일아 말해)"))
                    i += 3; continue
                name, d = nm.group(), CMD.get(nm.group())
                text = src[i:nm.end()]
                if d is None:
                    s = suggest(name)
                    msg = f"'권일아 {name}'은(는) 없는 명령어예요." + (
                        f" 혹시 '권일아 {s}'인가요?" if s else " 명령어 목록을 확인해 주세요.")
                    add(Tok("cmd", text, name=name, err=msg))
                else:
                    add(Tok("cmd", text, name=name, py=d.py, cmd=d))
                i = nm.end(); continue
            if w.startswith("권일아"):
                r = w[3:]
                msg = (f"'권일아'와 '{r}' 사이를 한 칸 띄어 써야 해요." if r in CMD
                       else f"'{w}': '권일아' 다음에는 한 칸 띄우고 명령어를 써요.")
                add(Tok("id", w, err=msg)); i += len(w); continue
            after_dot = prev is not None and prev.text == "."
            if not after_dot and w in WORD and (w != "나머지" or (prev is not None and prev.py == "case")):
                add(Tok("word", w, py=WORD[w].py)); i += len(w); continue
            t = Tok("id", w)
            if not after_dot and w in PYKW:
                t.warn = f"궈니르어에서는 '{w}' 대신 '{REV[w]}'를 써요."
            elif not after_dot and w in PYFN and src[m.end():m.end() + 4].lstrip().startswith("("):
                t.warn = f"궈니르어에서는 '{w}()' 대신 '{REVFN[w]}()'를 써요."
            add(t); i += len(w); continue
        add(Tok("op", c)); i += 1
    return out


def _fstring(t, problems):
    P = len(t.pre) + len(t.q)
    body = t.text[P:len(t.text) - len(t.q)]
    o, k, n = [], 0, len(body)
    while k < n:
        ch = body[k]
        if ch == "{" and body[k + 1:k + 2] == "{":
            o.append("{{"); k += 2; continue
        if ch == "{":
            d, e = 1, k + 1
            while e < n:
                if body[e] == "{":
                    d += 1
                elif body[e] == "}":
                    d -= 1
                    if d == 0:
                        break
                e += 1
            if d:
                o.append(body[k:]); break
            inner = scan(body[k + 1:e], t.line, t.pos + P + k + 1)
            for x in inner:
                if x.err:
                    problems.append(Problem(x.line, "e", x.err))
                if x.warn:
                    problems.append(Problem(x.line, "w", x.warn))
            o.append("{" + translate_tokens(inner, problems) + "}")
            k = e + 1; continue
        o.append(ch); k += 1
    return t.text[:P] + "".join(o) + t.text[len(t.text) - len(t.q):]


def translate_tokens(toks, problems=None):
    problems = [] if problems is None else problems
    out = []
    for t in toks:
        if t.type == "cmd":
            out.append(t.py if t.cmd else t.text)
        elif t.type == "word":
            out.append(t.py)
        elif t.type == "str" and t.f and t.ok:
            out.append(_fstring(t, problems))
        else:
            out.append(t.text)
    return "".join(out)


class Result:
    __slots__ = ("tokens", "python", "problems")

    def __init__(self, tokens, python, problems):
        self.tokens, self.python, self.problems = tokens, python, problems

    @property
    def errors(self):
        return [p for p in self.problems if p.level == "e"]

    @property
    def warnings(self):
        return [p for p in self.problems if p.level == "w"]


def analyze(src, require_frame=True):
    """궈니르어 코드를 검사하고 파이썬으로 바꿉니다. (파이썬 문법 검사는 python_check)"""
    toks = scan(src)
    P = []
    py = translate_tokens(toks, P)
    for t in toks:
        if t.err:
            P.append(Problem(t.line, "e", t.err))
        if t.warn:
            P.append(Problem(t.line, "w", t.warn))
    sig = [t for t in toks if t.type not in _SKIP]
    if sig:
        by_line = {}
        for t in sig:
            by_line.setdefault(t.line, []).append(t)
        st = [t for t in sig if t.cmd and t.name == "시작해"]
        en = [t for t in sig if t.cmd and t.name == "끝내"]
        first, last = sig[0], sig[-1]
        if require_frame:
            if not st:
                P.append(Problem(first.line, "e", "코드는 '권일아 시작해'로 시작해야 해요. 맨 첫 줄에 써 주세요."))
            elif first is not st[0]:
                P.append(Problem(first.line, "e", "'권일아 시작해'보다 앞에 코드가 있어요."))
            if not en:
                P.append(Problem(last.line, "e", "코드는 '권일아 끝내'로 끝나야 해요. 맨 끝 줄에 써 주세요."))
            elif last is not en[-1]:
                P.append(Problem(last.line, "e", "'권일아 끝내' 뒤에 코드가 있어요."))
        for t in st[1:]:
            P.append(Problem(t.line, "e", "'권일아 시작해'는 한 번만 써요."))
        for t in en[:-1]:
            P.append(Problem(t.line, "e", "'권일아 끝내'는 한 번만 써요."))
        for t in st + en:
            if len(by_line[t.line]) > 1:
                P.append(Problem(t.line, "e", f"'권일아 {t.name}'는 혼자 한 줄에 써요."))
        for ln, arr in by_line.items():
            f = arr[1] if arr[0].name == "동시에" and len(arr) > 1 else arr[0]
            if f.type == "cmd" and f.cmd and f.name in BLOCK:
                depth = sum((t.text in "([{") - (t.text in ")]}") for t in arr if t.type == "op")
                if depth <= 0 and arr[-1].text not in (":", "\\"):
                    P.append(Problem(ln, "e", f"'권일아 {f.name}' 줄 끝에 ':'(콜론)이 빠졌어요."))
    P.sort(key=lambda p: (p.line, p.level))
    return Result(toks, py, P)


def translate(src):
    """궈니르어 코드 → 파이썬 코드 (검사 없이)"""
    return translate_tokens(scan(src))


_SYN = [
    (r"^expected ':'", "줄 끝에 ':'(콜론)이 빠졌어요."),
    (r"Perhaps you forgot a comma", "쉼표(,)를 빠뜨린 것 같아요."),
    (r"Maybe you meant '==' or ':='", "비교할 때는 '=' 대신 '=='를 써요."),
    (r"^unterminated triple-quoted", "세 따옴표 문자열이 닫히지 않았어요."),
    (r"^unterminated string", "따옴표가 닫히지 않았어요."),
    (r"^'(.)' was never closed", "여는 괄호 '{1}'가 닫히지 않았어요."),
    (r"^unmatched '(.)'", "닫는 괄호 '{1}'와 짝이 맞는 여는 괄호가 없어요."),
    (r"^closing parenthesis '(.)' does not match opening parenthesis '(.)'", "닫는 괄호 '{1}'가 여는 괄호 '{2}'와 짝이 안 맞아요."),
    (r"^expected an indented block", "이 줄 아래에 들여쓰기(스페이스 4칸)한 코드가 필요해요."),
    (r"^unexpected indent", "필요 없는 들여쓰기가 있어요."),
    (r"^unindent does not match", "들여쓰기 칸 수가 위쪽 줄들과 안 맞아요."),
    (r"^inconsistent use of tabs", "탭과 스페이스를 섞어 썼어요. 스페이스 4칸으로 맞춰 주세요."),
    (r"^'return' outside function", "'권일아 돌려줘'는 함수(권일아 정의해) 안에서만 쓸 수 있어요."),
    (r"^'break' outside loop", "'권일아 멈춰'는 반복문 안에서만 쓸 수 있어요."),
    (r"^'continue' not properly in loop", "'권일아 넘어가'는 반복문 안에서만 쓸 수 있어요."),
    (r"^'await' outside", "'권일아 기다려'는 '권일아 동시에 권일아 정의해' 함수 안에서만 쓸 수 있어요."),
    (r"^'yield' outside function", "'권일아 내놔'는 함수 안에서만 쓸 수 있어요."),
    (r"^expected 'except' or 'finally' block", "'권일아 시도해' 다음에는 '권일아 실패하면'이나 '권일아 마무리해'가 있어야 해요."),
    (r"^cannot assign to", "여기에는 값을 넣을(=) 수 없어요."),
    (r"^invalid character '(.)'", "쓸 수 없는 문자 '{1}'가 있어요."),
    (r"^invalid decimal literal", "숫자 바로 뒤에 글자가 붙어 있어요."),
    (r"^invalid syntax", "문법이 올바르지 않아요. 빠진 기호나 잘못된 순서가 없는지 봐 주세요."),
]


def ko_syntax(msg):
    """파이썬 SyntaxError 메시지 → 한국어"""
    for pat, ko in _SYN:
        m = re.search(pat, msg or "")
        if m:
            return ko.format(None, *m.groups())
    return "파이썬 문법 오류: " + re.sub(r"'([A-Za-z_]+)'", lambda m: f"'{REV[m.group(1)]}'" if m.group(1) in REV else m.group(0), msg or "")


def python_check(py, filename="<궈니르어>"):
    """바뀐 파이썬 코드의 문법을 검사합니다. 문제 없으면 None."""
    try:
        compile(py, filename, "exec")
        return None
    except SyntaxError as e:
        return Problem(e.lineno or 1, "e", ko_syntax(e.msg), "파이썬")
    except ValueError as e:
        return Problem(1, "e", f"코드에 쓸 수 없는 문자가 있어요. ({e})", "파이썬")


def _name_error(m):
    x = re.search(r"name '(.+?)' is not defined", m)
    return f"'{x.group(1)}'라는 이름이 없어요. 오타가 있거나 값을 넣기 전에 썼어요." if x else "정의되지 않은 이름이 있어요."


_RT = {
    "NameError": _name_error,
    "ZeroDivisionError": lambda m: "0으로 나눌 수 없어요.",
    "IndexError": lambda m: "목록의 범위를 벗어난 위치예요.",
    "KeyError": lambda m: f"사전에 {m} 키가 없어요.",
    "TypeError": lambda m: "값의 종류(타입)가 맞지 않아요.",
    "ValueError": lambda m: "값이 올바르지 않아요.",
    "AttributeError": lambda m: "없는 속성이나 메서드를 썼어요.",
    "ModuleNotFoundError": lambda m: "모듈을 찾을 수 없어요. 이름이 맞는지, 설치했는지 확인해 주세요.",
    "ImportError": lambda m: "모듈에서 가져올 수 없는 이름이에요.",
    "RecursionError": lambda m: "함수가 자기 자신을 너무 많이 불렀어요.",
    "EOFError": lambda m: "입력이 끝나서 더 읽을 수 없어요.",
    "AssertionError": lambda m: "'권일아 확인해' 조건이 틀렸어요.",
    "FileNotFoundError": lambda m: "파일을 찾을 수 없어요.",
    "PermissionError": lambda m: "파일에 접근할 권한이 없어요.",
    "UnboundLocalError": lambda m: "변수에 값을 넣기 전에 썼어요.",
    "OverflowError": lambda m: "숫자가 너무 커요.",
    "StopIteration": lambda m: "더 꺼낼 값이 없어요.",
    "UnicodeDecodeError": lambda m: "글자 인코딩이 맞지 않아요. 파일을 UTF-8로 저장해 주세요.",
    "MemoryError": lambda m: "메모리가 부족해요.",
}


def ko_runtime(exc):
    """실행 중 예외 → 한국어 설명"""
    name = type(exc).__name__
    f = _RT.get(name)
    return f(str(exc)) if f else "실행 중 오류가 났어요."


def reference():
    """(궈니르어, 파이썬, 분류, 설명) 목록"""
    rows = [("권일아 " + c.n, c.py or "(없음)", c.cat, c.desc) for c in CMD.values()]
    rows += [(w.n, w.py, w.cat, w.desc) for w in WORD.values()]
    return rows
