[README.md](https://github.com/user-attachments/files/36532791/README.md)
# 궈니르어

파이썬과 1:1로 대응하는 한국어 프로그래밍 언어예요. `.gu` 파일에 궈니르어로 코드를 쓰면, 실행기가 파이썬으로 바꿔서 실행해요. 줄 번호가 그대로라서 오류도 궈니르어 코드의 줄로 알려줘요.

```
권일아 시작해
이름 = 권일아 물어봐("이름이 뭐야? ")
권일아 하나씩해 i 안에 권일아 범위만들어(1, 4):
    권일아 판단해 i % 2 == 0:
        권일아 말해(f"{이름}, {i}는 짝수")
    권일아 아니면:
        권일아 말해(f"{이름}, {i}는 홀수")
권일아 끝내
```

## 설치 (Windows)

[Releases](../../releases)에서 `gwonir-1.0-setup.exe`를 받아 실행하세요.

- 파이썬이 따로 없어도 돼요 (궈니르어 전용 파이썬 3.12가 함께 설치돼요)
- 관리자 권한이 필요 없어요
- 설치하면 cmd에서 `gu`를 칠 수 있고, `.gu` 파일을 더블클릭하면 실행돼요

서명이 없는 설치 파일이라 "Windows의 PC 보호" 창이 뜨면 **추가 정보 → 실행**을 누르세요.

macOS·리눅스에서는 파이썬 3.10 이상으로 `python src/gu.py 파일.gu` 처럼 실행하면 돼요.

## 파이썬과 같은 구조

| 파이썬 | 궈니르어 |
|---|---|
| `python.exe` / `pythonw.exe` | `gu.exe` / `guw.exe` |
| `python` (대화형 `>>>`) | `gu` |
| `python 파일.py` | `gu 파일.gu` |
| `python -c "..."` | `gu -c "권일아 말해(1+2)"` |
| `python -m 모듈` | `gu -m 모듈` |
| `python -m pip install 패키지` | `gu -m pip install 패키지` |
| `python -i 파일.py` | `gu -i 파일.gu` |
| `import 모듈` | `권일아 가져와 모듈` (`.py`, `.gu` 모두) |

궈니르어 전용 옵션: `gu --check 파일.gu` (오류만 검사), `gu --py 파일.gu` (바뀐 파이썬 보기), `gu --to-py 파일.gu` (.py로 저장)

## 문법

- 코드는 `권일아 시작해`로 시작해서 `권일아 끝내`로 끝나요.
- 파이썬 키워드와 내장 함수는 `권일아 + 명령어`로 써요: `if` → `권일아 판단해`, `print` → `권일아 말해`
- 값과 연결어는 그냥 써요: `True` → `참`, `None` → `없음`, `and` → `그리고`, `in` → `안에`
- 모듈 이름과 모듈 함수(`random.randint`, `math.sqrt` 등)는 파이썬 그대로 써요.
- 들여쓰기, 연산자, 콜론(`:`)은 파이썬과 같아요.

전체 목록: [docs/명령어.md](docs/명령어.md)

## 궈니르어 에디터

VS Code 스타일의 에디터가 함께 설치돼요 (`gu-editor`).

- 쓰는 동안 오류를 한국어로 표시 (없는 명령어는 비슷한 명령어 추천)
- 오른쪽에 바뀐 파이썬 코드 미리보기 (줄 번호 같음)
- `권일아 `까지 치면 명령어 자동 완성, 마우스를 올리면 설명
- F5로 아래 터미널에서 실행, Ctrl+F5로 새 cmd 창에서 실행
- 명령 팔레트(Ctrl+Shift+P), 파일 빨리 열기(Ctrl+P), 찾기·바꾸기, 탐색기, 검색

## 예제

- [`예제/`](예제) — 처음 배우는 코드, 다른 `.gu` 파일 불러오기, 일부러 넣은 오류
- [`게임/`](게임) — 숫자야구, 업다운, 벽돌깨기, 뱀 게임, 2048, 지뢰찾기

## 폴더 구조

```
src/
  gwonir_core.py   변환기와 오류 검사기 (명령어 대응표가 맨 위에 있어요)
  gu.py            실행기 (gu 명령)
  gu_editor.pyw    에디터
  setup_win.py     Windows 설치 때 파일 연결·PATH 설정
build/
  launcher.c       gu.exe / guw.exe / gu-editor.exe 런처
  gwonir.nsi       설치 파일 (NSIS)
  build.sh         설치 파일 만들기
docs/명령어.md
예제/  게임/
```

명령어 이름을 바꾸려면 `src/gwonir_core.py` 맨 위의 `CMDS`, `WORDS` 목록만 고치면 실행기와 에디터에 모두 반영돼요.

## 설치 파일 직접 만들기

리눅스나 WSL에서:

```sh
sudo apt install mingw-w64 nsis
# micromamba: https://mamba.readthedocs.io
sh build/build.sh        # → build/gwonir-1.0-setup.exe
```

포함되는 파이썬 런타임은 conda-forge 배포판이며 PSF 라이선스를 따릅니다.
