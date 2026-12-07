# 매크로 키보드 설정 프로그램 (GUI)

매크로 키보드([지원 보드](../docs/BOARDS.md))에 저장된 문자열(매크로)을 보고 편집하는 Windows용 PC 프로그램.

![설정 프로그램 화면](../docs/images/gui_main.png)

- Python + PySide6
- 통신 규격: [`docs/PROTOCOL.md`](../docs/PROTOCOL.md) (설정 통신 프로토콜 v2)
- 요구사항: [docs/REQUIREMENTS.md](../docs/REQUIREMENTS.md)(GUI는 REQ-GUI-…)
- 펌웨어 1.0(프로토콜 v1)도 연결됨. 이때는 잠금 기능만 못 씀

## 설치

- 기준: **Python 3.12.10** (저장소 루트의 `.python-version`)
- 저장소 루트에서 실행

- [uv](https://docs.astral.sh/uv/) 필요 (`winget install astral-sh.uv`)

```powershell
uv sync
```

- 루트 `.venv`에 설치. 버전 고정: `pyproject.toml`(직접 쓰는 패키지), `uv.lock`(의존 패키지 포함 전체)
  - 이것 한 번으로 아래의 실행, 테스트, exe 빌드 모두 가능
  - 명령은 `uv run ...`으로 실행 (`.venv` 활성화 불필요)
  - 패키지 추가·변경: `uv add <패키지>==<버전>` (테스트용은 `--group dev`) → `uv.lock` 갱신

| 패키지 | 용도 |
|---|---|
| `PySide6` 6.12.0 | UI |
| `hidapi` 0.15.0 | USB HID 통신 (모듈 이름 `hid`) |
| `pytest` 9.1.1 | 테스트 |
| `pyinstaller` 6.22.3 | exe 빌드 |

### uv로 설치하지 않는 도구

| 도구 | 필요한 작업 | 쓰던 버전 |
|---|---|---|
| Arduino CLI(또는 Arduino IDE) + CH55xDuino | 펌웨어 빌드(`tools\build_fw.ps1`, [펌웨어 README](../firmware/macro_keyboard/README.md)) | Arduino CLI 1.5.1, CH55xDuino 0.0.26 |
| gcc (PATH에 있어야 함) | 펌웨어 PC 검사(`tests\host\run.py`) | MinGW GCC 6.3.0 |

## 실행

- 저장소 루트에서 실행

```powershell
# 실제 장치 사용
uv run python -m gui
# 또는
uv run python gui\main.py

# 모의 장치 사용 (장치 없이 동작 확인)
uv run python -m gui --mock
```

- `--mock`: 펌웨어를 흉내 내는 모의 장치(`transport.MockDevice`)에 연결
  - 예제 설정이 미리 들어 있음
  - 저장한 내용은 프로그램을 끄면 사라짐
- `--mock-board 키x노브[x행]`: 다른 배치의 키보드 화면 보기 (빈 설정으로 시작)

```bash
uv run python -m gui --mock-board 12x2
```

### 키보드 배치 (보드 정보)

- 키 그림, 패턴 암호 버튼, 슬롯 수는 키보드가 HELLO로 알려 주는 **보드 정보**로 만듦 ([docs/BOARD_INFO.md](../docs/BOARD_INFO.md))
  - 보드 정보: 키 수, 노브 수, 키 행 수, 보드 이름
- 보드 정보를 보내지 않는 펌웨어(1.0~1.2.x): 지금 키보드(키 6 + 노브 1, 2행)로 봄
- 배치가 다른 키보드를 연결하면 화면을 그 키보드에 맞게 다시 만듦. 저장하지 않은 편집이 있으면 먼저 물음
- **[세로 보기]** 단추: `BoardSpec.rotatable` 보드만 보임(지금은 JUZH_3B4). 보드를 반시계 90° 돌린 그림(키 4행 × 3열 아래, 노브는 위쪽에 노브 1 왼쪽·노브 2 오른쪽, 슬롯 LED는 노브 사이 가로)
  - 그림만 돌림. 키·노브 번호, 설정, 회전 방향 표시는 그대로
  - 보드별 선택은 GUI 설정(QSettings `view/<보드>/portrait`)에 기억

## 테스트

```powershell
uv run pytest
```

- 저장소 루트에서 실행. 테스트 위치는 `tests/gui/` (pyproject `[tool.pytest.ini_options]`)
- UI 테스트는 화면 없이(`QT_QPA_PLATFORM=offscreen`) 실행됨
- **이 한 명령이 전체 검증** (지금 257개, host 검사 198개 포함)
  - GUI 테스트 (`tests/gui/`)
  - host 테스트: `test_host_firmware.py`가 `tests/host/run.py`를 실행. 펌웨어 기능 코드와 `protocol.c`를 gcc로 PC에서 빌드해 HELLO·READ·WRITE·COMMIT을 GUI 파서로 검증, `src/boards`의 모든 보드. gcc가 PATH에 없으면 skip
  - 교차 검사 `test_consistency.py`: 여러 파일에 같은 값이 있는지
    - 플래시 배치 상수: `boot_layout.h`, 두 Makefile, `mkfull.py`, `hidboot.py`, `chips.py`, `flash.ps1`
    - 보드 헤더 ↔ `boards.py`, `config.h` 보드 선택, `build_fw.ps1`·`flash.ps1` 보드 목록
    - 버전: `config.h`, `version.py`, `pyproject.toml`
- host 테스트만 따로: `uv run python tests\host\run.py`

## 실행 파일(exe) 빌드

- 저장소 폴더에서 실행. PyInstaller는 `uv sync`로 이미 설치됨

```powershell
powershell -ExecutionPolicy Bypass -File tools\build_gui.ps1
```

- 결과: `dist\MacroKeyboardConfig.exe` (Python 없는 PC에서도 실행 가능)
- `-OneDir`: 파일 하나 대신 폴더(`dist\MacroKeyboardConfig\`)로 만듦. 더 빨리 실행됨
- `dist\`, `build\`, `*.spec`: 빌드 중간/결과 파일이라 git에서 제외

### 버전과 빌드 일자

- 표시 위치
  - 창 제목: `v1.7.0`
  - 상태 표시줄 오른쪽: `GUI v1.7.0 · 빌드 2026-11-07 12:44`
- **버전**: `gui/core/version.py`의 `VERSION`을 직접 고침
- **빌드 일자**: `tools/build_gui.ps1`이 빌드 순간의 시각을 `gui/_build_info.py`에 써서 exe에 넣고, 빌드 후 이 파일을 지움
  - 소스에서 바로 실행하면 `개발 실행 (빌드 전)`으로 표시
- PyInstaller를 직접 실행하면 빌드 일자가 안 들어감 → 꼭 `build_gui.ps1`로 빌드

## 기능

### 보안: 장치가 없으면 아무것도 안 보임

- 키/노브 문자열과 패턴 암호는 키보드 연결 중 장치에서 읽어 온 것만 보임
- 연결이 끊기거나 키보드가 다시 잠기면 화면의 설정을 **지움** (저장하지 않은 편집도 지워짐)
- 연결 안 됨 상태: 장치 그림, 편집기, 패턴 암호, JSON 버튼이 꺼짐

### 연결 막대

- 세 줄 구성(배터리 보드는 네 줄)
  1. 상태와 할 일 (`🔒 잠김 - …`, `● 연결됨 - 잠금 풀림`, 연결 안 됨)
  2. 보드와 용량 (`MK6K1NL (키 6 + 노브 1) / 용량 128바이트`)
  3. 펌웨어 버전과 빌드 날짜
  4. 배터리(HELLO 기능 비트 `0x04`가 있는 보드만, 지금 SAYO_2B3): `🔋 배터리 80%`. 케이블 연결 중은 `🔌 충전 중 · 연결 전 62% (5분 전)` 또는 `🔌 충전 중 (약 96%, 참고값)`
     - 연결할 때·[새로고침]·10초마다 BATTERY(`0x07`, [PROTOCOL](../docs/PROTOCOL.md#0x07-battery))를 보냄. 잠겨 있어도 표시, `BAD_CMD`면 표시 안 함
     - 낮음 주황, 위험 빨강. 마우스를 올리면 mV와 칩 VDD
- 연결 방식(HID 경로 등)은 마우스를 올리면 보임
- 보드 목록: 연결 안 됨이면 목록에서 보드를 골라 해당 배치로 화면을 바꿈. 장치를 인식하면 그 보드에 맞게 자동 전환하고 목록은 잠김
  - 항목 툴팁 = 보드 설명. LED 뜻이 있는 보드(`boards.py` `leds`, 지금 SAYO_2B3)는 "L8: …"처럼 LED마다 한 줄 덧붙임. 연결 막대 툴팁에도 같은 LED 뜻
  - 작업을 멈춘 보드(설명 끝 " (보류: 복구 불가)", `BoardSpec.on_hold`, 지금 JUZH_3B4)는 목록 이름이 `JUZH_3B4 (보류)`, 툴팁과 JieLi 업데이트 창 제목에 "보류: 복구 불가". 목록에는 그대로 둠
- 잠금 기능이 없는 보드(HELLO 보드 기능에 잠금 비트 없음)는 잠금 편집기가 꺼짐. 지금 목록의 보드는 모두 잠금 있음
- 자동 잠금 비트(HELLO 22 bit3)가 없는 1.4.0 이상 보드: 자동 잠금 칸에 "이 보드는 자동 잠금을 지원하지 않습니다" 안내
- 버튼: [연결]/[연결 끊기], [새로고침]
- 실제 장치 모드: 2초마다 장치 확인. 꽂으면 자동 연결, 뽑으면 연결 끊김 표시

### 장치 그림

- 키 A~F(윗줄 A B C, 아랫줄 D E F)와 노브의 세 동작(시계 방향 / 반시계 방향 / 누르기)
- 누르면 해당 슬롯 편집
- 버튼 1줄: `별명 · N자`(별명이 없거나 별명 없는 보드는 키 이름, 예: `A · 12자`). 10자 넘는 별명은 `…`, 전체 별명과 키 이름은 툴팁
- 버튼 2줄: 문자열 미리보기
- 저장하지 않은 슬롯은 맨 앞 `* `(예: `* 사내메일 · 12자`, 노브 칸도 같음), 문법 오류 슬롯은 빨간색

### 패턴 암호

- 키/노브 버튼(A~F, ↻, ↺, ●)을 눌러 2~8단계 패턴 생성
- [⌫ 한 칸 지우기], [모두 지우기]
- 비워 두면 잠금 안 씀
- 저장 용량: `2 + 단계 수`바이트
- 2단계 미만이면 빨간색, 저장 불가
- 2~3단계 패턴은 옛 펌웨어(4단계 이상)에는 저장 안 됨, 저장할 때 알려 줌
- 펌웨어 1.0에 연결하면 이 칸이 꺼짐

### 자동 잠금

- 패턴 암호 아래에서 분(0~255) 설정
- 풀린 뒤 그 시간 동안 키/노브 입력과 GUI 작업(읽기·저장·테스트 입력)이 없으면 키보드가 잠김
- 0분이면 안 함
- 조건: 패턴 암호가 있을 때만, 펌웨어가 자동 잠금을 알릴 때(HELLO 기능 비트 bit3)
- 설정 슬롯 3바이트 사용

### 잠긴 장치

- 연결 막대에 `🔒 잠김 - 키보드에서 노브를 2초 누른 뒤 패턴 암호를 입력하세요` 표시 (노브 없는 보드는 `아무 키를`)
- [장치에서 읽기], [테스트 입력]이 꺼짐
- 키보드에서 패턴을 입력하면 2초 안에(실제 장치 모드) 또는 [새로고침] 시 풀린 것을 알아채고 설정을 읽어 옴
- 연결된 채로 키보드에서 다시 잠그면(노브 2초 + 패턴) 2초 안에 잠김으로 바뀌고, 읽어 왔던 설정은 지워짐
- 잠긴 채로 [장치에 저장]: 경고 후 기존 문자열과 패턴을 모두 지우고 화면의 내용으로 바꿈 (패턴을 잊었을 때)

### 편집기

- 여러 줄 입력
- 입력 즉시 문법 검사: 오류 위치 빨간 밑줄 + 행/열과 설명
- 자주 쓰는 표기 삽입 버튼: `{ENTER}`, `{TAB}`, `{DELAY:100}`, 조합키 메뉴, 특수 키 메뉴
- 짧은 문법 도움말
- **별명** 칸(편집기 위, 키만): 키 용도 이름표, 키보드에 저장([docs/PROTOCOL.md 키 별명](../docs/PROTOCOL.md#키-별명))
  - HELLO 기능 비트 `0x20`이 있는 보드만 보임(SAYO_3X3·2X4·2X6·2B3, 펌웨어 1.7.3). 없으면 칸을 숨기고 별명 명령을 보내지 않음
  - UTF-8 24바이트 상한, 넘는 입력은 막음. 옆에 바이트 수
  - 비면 회색으로 기본 이름(`A`). 비우거나 공백만이거나 키 이름과 같으면 빈 값으로 저장, 앞뒤 공백 자름
  - 잠긴 동안은 읽지도 보이지도 않음. 풀린 뒤 READ_NICK으로 읽음
  - [장치에 저장]은 설정(COMMIT) 뒤 별명(COMMIT_NICK)을 저장. 별명 저장이 거부되면 문자열은 저장되고 "매크로를 줄여야 별명을 저장할 수 있습니다 (지금 N/용량바이트)" 안내, 별명은 `* `로 남김
  - [공장 초기화]: 풀린 상태면 빈 별명을 저장. 잠긴 상태면 별명 명령을 보내지 않음(펌웨어가 잠긴 덮어쓰기 때 스스로 지움)

### 저장 용량 표시

- 형식: `N자 입력 · M자 더 입력 가능 (사용 / 용량 바이트)`
- 기준: 보드의 모든 슬롯(HELLO 슬롯 수) 전체 블롭 크기 (헤더 8바이트 + 슬롯마다 2바이트 + 문자열 + 패턴 암호)
- `{ENTER}` 같은 매크로 표기도 쓴 글자 수만큼 차지
- 용량은 HELLO가 알림: CH552 128바이트(합계 최대 102자), CH32V203 3584바이트(펌웨어 1.7.2까지 4096), CH573(SAYO_2B3) 2048바이트. 별명은 따로 512바이트라 이 용량에 안 들어감. 장치 미연결 상태와 `--mock`은 128바이트 기준
- 넘치면 빨간색, 저장 불가

### 화면 언어

- [펌웨어 업데이트] 단추 옆 🌐 언어 목록(툴팁 "Language", 항목은 언어팩 표시 이름: 한국어·English·中文(简体)·日本語·추가 팩). 고르면 재시작 없이 메인 창 글자가 바로 바뀜. 메뉴 막대는 없음
- 고른 언어는 GUI 설정(QSettings `ui/language`)에 기억. 처음 실행은 OS 언어(그 언어팩이 있으면 그것, 중국어는 모두 zh_CN, 없으면 영어)
- 업데이트·처음 설치·JieLi 창은 모달이라 열 때의 언어로 그려짐
- 번역 대상: ui·core의 사용자에게 보이는 모든 글자(오류·안내·장입 단계 포함). 주석·로그·개발용 CLI(`hidboot` 명령행, `--mock` 도움말, `lang_keys`)는 한국어. 보드·칩·키 이름은 번역 안 함
- 영어·중국어·일본어 번역은 사용자 검수 전
- 언어팩 구조와 새 언어 넣는 법: [언어팩](#언어팩-번역자-안내)

### 버튼

| 버튼 | 동작 |
|---|---|
| [장치에서 읽기] | 장치의 설정을 읽어 옴. 저장하지 않은 편집이 있으면 먼저 확인. 유효한 설정이 없으면(새 장치, 손상) 보드 슬롯 수만큼 빈 슬롯으로 시작 |
| [장치에 저장] | 모든 슬롯의 문법·용량·패턴 암호 검사 → 확인 → WRITE(56바이트씩) → COMMIT 순서로 저장 |
| [테스트 입력] | 선택한 슬롯의 문자열을 장치가 실제로 타이핑(TEST 명령). 확인 후 3초 카운트다운 동안 입력받을 창(예: 메모장) 클릭. 장치는 **저장된** 내용을 입력하므로 편집 중인 내용은 먼저 저장 |
| [공장 초기화] | 모든 설정을 지움: 빈 설정(문자열 없음·패턴 암호 없음·자동 잠금 끔)을 기존 WRITE/COMMIT으로 저장해 풀린 상태가 됨. 풀린 상태면 장치 설정을 읽어 [JSON으로 저장한 뒤 초기화]/[저장하지 않고 초기화]/[취소]를 묻고, 잠긴 상태면 READ·내보내기 없이 "기존 문자열과 패턴 암호는 되찾을 수 없습니다"로 묻고 진행(잠긴 상태 WRITE/COMMIT 규칙과 같음). 확인 두 번. 블루투스 보드는 HELLO 기능 비트 0x10(BLE)이 있으면 빈 설정 저장 뒤 [`CLEAR_BONDS`](../docs/PROTOCOL.md#0x08-clear_bonds)(`DeviceClient.clear_bonds`)를 보냄: 키보드가 리셋되므로 끊긴 연결은 정상으로 보고 다시 연결(0.25초 간격 20번, 안 되면 [연결] 안내). BLE 비트 없는 옛 펌웨어의 블루투스 보드는 설정만 지우고 "페어링은 남습니다"로 안내. 시험 `tests/gui/test_factory_reset.py`. 구현됨(REQ-GUI-09, 기판 확인 전) |
| [JSON 내보내기] / [JSON 불러오기] | 설정 백업. 장치 연결 시에만 사용 가능. 불러온 내용은 [장치에 저장]을 눌러야 반영 |

- 저장하지 않은 편집이 있으면 창 제목에 `*`, 종료할 때 확인

### 펌웨어 업데이트

- 업데이트 모드인 칩의 파트 번호와 시리얼 번호(칩 ID)를 목록으로 표시
- `.hex`를 고른 뒤 [장입]을 누르면 올림 (`bootloader.py`, `flasher.py`, `flash_dialog.py`)
- **장입할 보드** (창 맨 위)
  - 고른 보드로 칩, 업로더 옵션, 업데이트 모드 진입 방법을 **보드 목록**(`boards.py`)과 **칩 표**(`chips.py`)에서 찾음 ([docs/BOARD_INFO.md](../docs/BOARD_INFO.md) 4, 5). 보드별 값은 [docs/BOARDS.md](../docs/BOARDS.md)
  - 처음 선택: **마지막으로 연결된 키보드의 보드**(HELLO 보드 정보). 펌웨어 파일도 그 보드의 것(`macro_keyboard-<보드>.hex`)으로 바뀜
- **키보드를 식별할 수 없을 때**도 장입 가능
  - 해당 경우: 공장 펌웨어, 보드 정보가 없는 1.2.x 이하, 연결 안 됨, 목록에 없는 보드
  - 창에 `⚠ 연결된 키보드를 식별할 수 없습니다`와 그 보드의 처음 설치 방법(`factory_boot`, [BOARDS.md](../docs/BOARDS.md)) 표시
  - [장입] 시 고른 보드가 맞는지 한 번 물음. 식별된 키보드와 다른 보드를 골랐을 때도 물음
- 파일 크기 검사: 칩 용량(CH552 14,336바이트, CH32V203 앱 영역 52,992바이트, CH573 앱 영역 446,464바이트)을 넘으면 올리지 않음
- **식별 문자열** (예: `MKFW1:MK6K1NL:CH552:1.7.2`)
  - hex 안에서 읽어 어느 보드·칩·버전용인지 표시
  - 칩이 다르면 올리지 않음(모든 보드, 강제 장입 없음)
  - 보드가 다르거나 식별 문자열이 없으면(옛 펌웨어, 다른 펌웨어)
    - CH552 보드: 주황 경고, [장입] 때 한 번 더 물음
    - 자체 HID 부트로더 보드(CH32V203 SAYO_3X3·2X4·2X6, CH573 SAYO_2B3, `spec.hidboot`): 빨간 경고. [장입] 때 "강제 장입" 확인 상자(기본 단추 취소, `confirm_force`). 동의하면 `hidboot` `force=True`. `hidboot`은 동의 없이는 지우기 전에 거부(`board_mismatch`)
- 처음 고르는 파일: `firmware/macro_keyboard/build/macro_keyboard-<보드>.hex`(`tools/build_fw.ps1`이 만듦), 없으면 `macro_keyboard.ino.hex`
  - CH32V203 보드: `build/ch32v203/macro_keyboard-<보드>.bin`, CH573 보드: `build/ch573/macro_keyboard-<보드>.bin` (`<칩>` 폴더, `.bin`만, 식별 문자열 확인은 같음)
- 업데이트 모드 칩의 고유 ID가 연결되어 있던 키보드의 것(HELLO 32~35)과 같으면 "방금 연결된 키보드"로 표시
- 업데이트 모드 진입
  - 연결됨 + 잠금 풀림: BOOT 명령으로 진입 (키 필요 없음)
  - 잠김 또는 미연결: 보드 목록의 진입 키(`boot_key`)로 "키 D를 누른 채 다시 꽂으세요" 같은 안내 표시, 60초 대기
  - 전원 스위치가 있는 보드(`power_switch`, SAYO_2B3의 SW1): "SW1을 껐다가 키 4를 누른 채 켜세요"처럼 꽂기 대신 스위치로 안내. 부트로더 표시는 `boot_led`(SAYO_2B3: "L5 빨강 LED가 깜빡입니다", 기본: 보라)
- 업로더 실행
  - CH55xDuino의 `vnproch55x.exe`를 보드 목록의 옵션으로 실행 (MK6K1NL: `-t CH552 -c 1`, 부트로더 진입 핀 P1.5, `tools/flash.ps1`과 같음)
  - 출력에서 칩 종류, 부트로더 버전, 쓰기/검증 진행률을 읽어 표시
- CH32V203 보드(SAYO_3X3, SAYO_2X4, SAYO_2X6)·CH573 보드(SAYO_2B3): 업로더 대신 `core/hidboot.py`가 **자체 HID 부트로더**(`1209:C55E`, 드라이버 불필요)에 직접 장입
  - 칩 표에 `CH32V203 · 자체 1.0`(부트로더 버전) 표시
  - 앱 영역만 지움 → 설정 유지. 끊기면 다음에 꽂을 때 부트로더에 머묾
- JUZH_3B4(JieLi AC6321A, 준비 중, 보류: 복구 불가): 보드 목록 `boards.py`의 "준비 중" 목록 `PREPARING`(보드 헤더가 생기면 `BOARDS`로 옮김. 메인 창 보드 목록·`find`는 `ALL_BOARDS` = 둘 다)([보드 문서](../docs/board/BOARD_KEY12_JUZHEN_V01.md#jieli-sdk장입-조사))
  - 그림: 키 3×4 + 오른쪽 열에 노브 2개 위·아래, 그 사이 BT 슬롯 LED 1·2·3(툴팁·보드 목록·연결 정보에 뜻, SAYO_2B3 규칙과 같음). 충전 LED는 하드웨어 표시라 안 그림
  - 업데이트 창 `ui/jl_flash_dialog.py`(core `jluboot.JlFlasher`): 진입 방법(공장 `03 EF EF` / 우리 BOOT) → UBOOT `4C4A:3442` 찾기 → 백업 → 쓰기 → 재시작. 관리자 권한 안내·[관리자로 다시 실행]
  - **쓰기**: 쓰기 순서 구현됨(`WRITE_PLANS`·`write_planned`), 실행은 `WRITE_READY=False`로 막음, 보드 복구 불가로 보류. [백업만] 뒤에는 로더가 리셋되므로 다시 전환하라고 안내
  - 쓰기 순서(실행은 막음)
    - `jl_isd.bin`을 그대로 0번지부터 씀. `FB00` 64 KiB 블록 0x00000·0x10000·0x20000 지우기(0x3E000 BTIF는 남김)
    - `FB04` 조각(≤0x8000, 4 KiB 정렬)마다 `FC0E` CRC 대조, 끝에 `FD05`로 전체 다시 읽어 비교
    - 되돌리기 `JlFlasher.restore`: 백업의 0–0x30000을 같은 순서로 다시 씀
    - `FB02`(전체 지우기)는 보내기 전에 거부. `FC0E` CDB·응답 형식은 가정(PM 실측: crc16 0x1021, 초기 0, 맞춤 필요)
  - HELLO 칩 ID 미정(보드 정의 0)
  - `core/jluboot.py`: ROM USB 다운로드 모드(UBOOT, USB 저장장치)에 SCSI 명령. jl-uboot-tool 일부 이식(MIT 고지). Windows SPTI, 드라이버 변경 없음(읽기·쓰기로 열 때 관리자 권한이 필요할 수 있음)
  - 진입(USB만, 어댑터·동글 없음, `ENTRY_METHODS`·`enter_uboot`): 공장 펌웨어 = 벤더 HID(`514C:8850` Report 3)에 `03 EF EF` + 0 채움 65 B, 우리 펌웨어 = BOOT 명령. 시험 펌웨어(`4A4C:4155`)도 진입 HID로 찾음. UBOOT 장치 `4C4A:3442`, 이름 "UBOOT"
  - 순서: RAM 로더 실행(BD19 `bd19loader.bin`, 0x2000) → 칩·플래시 ID 대조 → 전체 백업(두 번 읽어 비교, SHA-256) → 지우기·쓰기·확인 읽기 → 재시작. BD19 로더는 RAM 0x7A00에 설정 블록(`UIMMTAG-` + `SPI=2_3_0_0`)을 먼저 쓰고 첫 명령 `FC14`로 동작(PM 확인, 2026-11-15, 읽기·백업 성공). 쓰기: 쓰기 순서 구현됨(`WRITE_PLANS`·`write_planned`), 실행은 `WRITE_READY=False`로 막음, 보드 복구 불가로 보류
  - 로더 실측 경로(`jluboot.py`): `bd19loader.bin`을 0x2000에 그대로 씀 → 설정 블록(64 B)을 MengLi 인코딩해 0x7A00에 쓰고 되읽어 확인 → 점프
    - 로더에 처리기가 없는 `FC15`·`FC0F`·`FC16`은 보내기 전에 거부. BD19는 READ_KEY(`FC09`) 생략
    - 명령 사이가 2.5초를 넘으면 "다시 전환" 안내로 거부(로더는 3초 유휴면 리셋)
  - `core/jl_usbkey.py`: USB_KEY 어댑터(`1209:C560`) 명령. 어댑터는 보류(화면·보드 목록에서 안 씀)
  - 가짜 장치 시험: `tests/gui/test_jluboot.py`
  - 부트로더가 없는 키보드(처음 설치): 업데이트 창 **[처음 설치…]**(`ui/install_dialog.py`, `core/wchisp.py`). 스크립트 `tools\flash.ps1 -Board <보드> -Full`과 같은 순서·검사
    - CH32V203: BOOT 브리지 안내 → `wchisp info`로 칩·UID·ROM 부트로더·읽기 보호 표시 → 다른 칩이면 거부 → 빨간 경고·동의 체크 → 부트로더(8 KB 이하만) 쓰기 → 브리지 떼고 진입 키로 앱 장입(hidboot) → 결과
    - CH573(SAYO_2B3): 동의 먼저 → PB22-GND + SW1 켜기 → [설치 시작]에 `wchisp info`와 `-full.bin` 쓰기를 바로(ROM 부트로더 6~15초 제한, 남은 시간 표시)
    - wchisp는 **동봉하지 않음**(따로 설치). 찾는 순서: `MK_WCHISP` → 기본 경로 → [wchisp 위치 지정…]으로 고른 경로(QSettings `install/wchisp`에 기억, wchisp가 아닌 파일은 거부). 못 찾으면 https://github.com/ch32-rs/wchisp/releases 안내(자동 내려받기 없음)
    - 별도 프로세스, 출력은 창에. 확인 중 취소 가능, 쓰는 중 취소 막음(이유 표시). 장치를 못 열면 Zadig WinUSB 안내(드라이버는 안 바꿈). 앱 파일이 다른 보드용이면 거부
    - 시험: `tests/gui/test_first_install.py`(모의 wchisp 출력)
  - 부트로더가 옛 보드 이름을 알려도 보드 목록의 `aliases`(예: `BT_2X3` → SAYO_2B3)로 같은 보드로 봄
  - 자세히: [docs/BOOTLOADER_CH32V203.md](../docs/BOOTLOADER_CH32V203.md)
- 업로더 위치: exe 빌드에 포함(`uploader\`). 소스 실행 시 `MACROKB_UPLOADER` 환경 변수나 설치된 CH55xDuino에서 찾음
- 끝나면 키보드에 다시 연결. 키별 문자열과 패턴 암호는 그대로 남음
- `--mock`에서는 사용 불가

### 이력 (기능)

- GUI 1.3: 보드 정보로 화면 구성, 펌웨어 식별 문자열 확인 (펌웨어 1.2.x 이하는 보드 정보·식별 문자열 없음)
- GUI 1.4: 자동 잠금 (펌웨어 1.4.0 이상)
- GUI 1.6.0: 장입할 보드 선택, 패턴 2단계부터 (펌웨어 1.6.0 이상, 그 전은 4단계)
- GUI 1.7.0 (2026-11-07): CH32V203 보드, 자체 HID 부트로더 장입(`hidboot`). 맞지 않는 `.bin`은 빨간 경고 + 강제 장입 확인
- 2026-11-14 (1.7.x): 배터리 표시(연결 막대 넷째 줄, BATTERY `0x07`)
- 2026-11-15: [세로 보기](돌려 쓰는 보드), JieLi(JUZH_3B4) 업데이트 창(진입·백업, 쓰기 막음)
- 2026-11-16: [공장 초기화](설정을 지우고 블루투스 보드는 페어링 지우기 `0x08`까지)
- 2026-11-17: 옛 보드 이름 별칭(MK6K1N → MK6K1NL), 보드 기능 비트를 펌웨어와 맞춤(MK6K1NL 0x03 → 0x0B 자동 잠금)
- 2026-11-20: SAYO_2B3 LED 뜻 툴팁, JUZH_3B4 "(보류)" 표시. 문서 정리: 저장 용량에 CH573 2048바이트, JieLi 쓰기 상태 표기 통일(보류)
- 2026-11-23 (1.7.3): 키 별명(별명 칸, 버튼 `별명 · N자`·맨 앞 `* `, JSON `nickname`, READ_NICK/WRITE_NICK/COMMIT_NICK), [처음 설치…] (wchisp 따로 설치)
- 2026-12-07: 언어 선택을 메뉴에서 [펌웨어 업데이트] 옆 🌐 목록으로 옮김(메뉴 막대 없앰)
- 2026-12-07: 화면 언어 선택(한국어·English·中文(简体)·日本語)과 언어팩. 부트로더를 못 찾을 때 안내의 보드 표기를 보드 이름으로(예: "SAYO_3X3 7")

## 매크로 문법 요약

| 표기 | 동작 |
|---|---|
| 영문·숫자·기호 (ASCII `0x20`~`0x7E`) | 그대로 입력 |
| 줄바꿈 | `{ENTER}`와 같음 |
| `{{` / `}}` | 문자 `{` / `}` |
| `{ENTER}` `{TAB}` `{ESC}` `{BS}` `{DEL}` `{SPACE}` `{UP}` `{DOWN}` `{LEFT}` `{RIGHT}` `{HOME}` `{END}` `{PGUP}` `{PGDN}` `{INS}` `{F1}`~`{F12}` | 해당 키 |
| `{DELAY:n}` | n밀리초 대기 (1~10000) |
| `{CTRL+C}` `{ALT+F4}` `{WIN+R}` `{CTRL+SHIFT+ESC}` | 조합키 (수식키 CTRL/SHIFT/ALT/WIN, 마지막은 문자 하나 또는 키 이름) |

- 키 이름은 대소문자 구분 안 함
- `+` 문자 자체와 조합: `{CTRL++}`

## JSON 백업 형식

- UTF-8 JSON 파일

```json
{
  "format": "usb-mini-keyboard-6k1n",
  "version": 1,
  "board": { "name": "MK6K1NL", "keys": 6, "knobs": 1 },
  "slots": [
    { "slot": 0, "key": "A",     "label": "키 A",            "macro": "Hello world{ENTER}", "nickname": "인사" },
    { "slot": 1, "key": "B",     "label": "키 B",            "macro": "{CTRL+C}" },
    ...
    { "slot": 6, "key": "CW",    "label": "노브 시계 방향",   "macro": "{RIGHT}" },
    { "slot": 7, "key": "CCW",   "label": "노브 반시계 방향", "macro": "{LEFT}" },
    { "slot": 8, "key": "PRESS", "label": "노브 누르기",      "macro": "{ENTER}" }
  ]
}
```

- `format`, `version`: 반드시 위 값
- 불러올 때 슬롯 찾기: `key`(`A`~, `CW`/`CCW`/`PRESS`, 노브가 여럿이면 `CW2`…) 기준
  - 배치가 다른 키보드의 백업도 **이름이 같은 슬롯끼리** 옮겨짐
  - 이 키보드에 없는 슬롯은 건너뛰고, 건너뛴 것을 알려 줌
  - `key`가 없는 항목은 `slot` 번호로 찾음
- `board`, `label`: 사람이 보기 위한 설명, 불러올 때 안 씀
- 빠진 슬롯은 빈 문자열. 줄바꿈은 `\n`으로 저장
- **패턴 암호는 백업에 안 넣음**. 불러와도 화면의 패턴 암호는 그대로
- `nickname`(선택, 키 별명 보드만): 키 별명. 없는 옛 백업은 화면 별명을 그대로 둠, 24바이트 넘으면 잘라서 알림. 형식 `version`은 1 그대로

### 문서의 화면 캡처

- `docs/images/`의 화면 그림(MANUAL, 이 문서): 실제 프로그램 창을 모의 장치에 연결해 찍은 것
- 화면이 바뀌면 다시 찍음 (화면 없이 동작, 키보드 필요 없음)

```powershell
uv run python tools\capture_screens.py
```

## 파일 구성

- `core/`: 장치 논리. Qt를 쓰지 않음(테스트·도구에서 바로 씀)
- `ui/`: Qt 창과 위젯. `core/`만 부름
- 테스트는 저장소 루트의 `tests/gui/` (`uv run pytest`)

| 파일 | 내용 |
|---|---|
| `main.py`, `__main__.py` | 시작점 (`ui/app.py`의 `main`) |
| `core/protocol.py` | 패킷 인코딩/디코딩, 상태 코드, CRC-16/CCITT-FALSE, 설정 블롭 |
| `core/macro.py` | 매크로 문법 검사기 (오류 위치 포함), 저장 바이트 수 계산 |
| `core/transport.py` | `HidTransport`(hidapi) / `MockDevice`(펌웨어 시뮬레이터) |
| `core/device.py` | 장치 클라이언트: HELLO / READ / WRITE + COMMIT / TEST / BOOT / 별명(READ_NICK, WRITE_NICK + COMMIT_NICK), 시간 제한, 오류 처리, 프로토콜 v1/v2 |
| `core/backup.py` | JSON 백업 읽기/쓰기 |
| `core/edit_state.py` | 편집 상태(`EditState`): 슬롯·별명·패턴 암호·자동 잠금과 각각의 마지막 저장값, 수정 여부, 저장 전 검사(문법·용량·패턴), 저장 크기. 창 없이 시험(`tests/gui/test_edit_state.py`) |
| `core/flasher.py` | 펌웨어 업로드: 업로더 찾기, HEX 읽기(크기, 펌웨어 식별 문자열), 업로더 명령, 업로더 출력 해석 |
| `core/wchisp.py` | 처음 설치용 wchisp 찾기(동봉 안 함)·명령·출력 해석(`wchisp info`, 칩·UID·보호), 드라이버 없음 안내 |
| `core/hidboot.py` | CH32V203 자체 부트로더 HID 장입(HELLO, ERASE, WRITE, CHECK, RUN). CLI: `uv run python -m gui.core.hidboot info \| flash <bin> \| run [--enter]` |
| `core/boards.py` | 보드 목록: 보드 이름, 배치, 부트로더 진입 설정, 업데이트 모드 안내, 펌웨어 파일 이름 |
| `core/chips.py` | 칩 표: 칩 ID별 이름, 플래시 용량(CH32V203은 앱 영역), 지원 여부 |
| `core/bootloader.py` | 업데이트 모드 칩 검색: WCH 드라이버(`CH375DLL64.dll`)로 Detect/ReadConfig만 보내 파트 번호, 칩 ID, 부트로더 버전을 읽음 |
| `core/i18n.py` | 화면 언어: `tr()`·`N_()`(한국어 원문이 키), 언어팩 읽기(`load_packs`, `languages`). Qt 없음 |
| `core/lang_keys.py` | 번역자 도구: 번역할 문장 목록, 빠진 문장·자리표시자 검사, 언어팩 틀 만들기 |
| `lang/<코드>.json` | 언어팩(ko, en, zh_CN, ja). 형식은 [언어팩](#언어팩-번역자-안내) |
| `core/version.py` | GUI 버전(`VERSION`)과 빌드 일자 표시. 빌드 일자는 빌드 때 생성되는 `_build_info.py`(gui/ 바로 아래)에서 읽음 |
| `ui/install_dialog.py` | [처음 설치…] 창: CH32V203 부트로더 쓰기 → 앱 장입, CH573 전체 이미지 쓰기, 동의 체크, [wchisp 위치 지정…] |
| `ui/jl_flash_dialog.py` | JieLi 보드(JUZH_3B4) 업데이트 창: UBOOT 진입·백업·쓰기(자리만)·재시작, 관리자 권한 안내 |
| `ui/flash_dialog.py` | [펌웨어 업데이트] 창 (인식된 칩 목록, [장입] 시 QProcess로 업로더 실행, CH32V203은 `hidboot`) |
| `ui/widgets.py`, `ui/app.py` | PySide6 UI (장치 그림, 매크로 편집기, 패턴 암호·자동 잠금 편집기). 메인 창은 편집 상태를 `core/edit_state.py`에 맡김 |

**이력**

- 2026-12-06: 편집 상태·저장 검사를 메인 창에서 `core/edit_state.py`로 뗌(동작 변화 없음)
- 2026-12-07: `core/i18n.py`, `core/lang_keys.py`, `lang/` 언어팩
- 2026-12-07: exe에 기본 언어팩 4개 포함(build_gui.ps1)

## 언어팩 (번역자 안내)

- 파일: `gui/lang/<코드>.json` (UTF-8) = `{"code": "ja", "name": "日本語", "text": {"한국어 원문": "번역", ...}}`
- 기본 4개: ko(빈 text), en, zh_CN, ja. 목록 순서도 이 순서, 그 밖의 팩은 코드 순
- 읽는 곳(뒤가 같은 코드를 대체)
  1. 번들 `gui/lang`
  2. exe 옆 `lang\` 폴더(빌드본만)
  3. 사용자 폴더 `%APPDATA%\MacroKeyboard\lang\`
- 파일만 넣으면 🌐 언어 목록에 나타남. 읽지 못하는 파일은 건너뜀
- 빠지거나 빈 번역, 자리표시자가 안 맞는 번역은 한국어로 보임(멈추지 않음)
- exe 빌드: `build_gui.ps1`이 기본 4개 팩(`gui/lang`)을 exe에 넣음(`--add-data`). exe 옆 `lang\`·`%APPDATA%\MacroKeyboard\lang\`는 새 언어 추가·기본 팩 덮어쓰기용

### 새 언어 넣기

1. 틀 만들기: `uv run python -m gui.core.lang_keys de --name Deutsch -o de.json`
   - 모든 문장이 키, 값은 빈 문자열. 이미 있는 언어면 기존 번역 유지, 안 쓰는 문장은 빠짐
2. 값 채우기 규칙
   - `{이름}` 자리표시자는 그대로(순서는 바꿔도 됨, `{object}`는 한국어 조사라 빼도 됨)
   - `{ENTER}`·`{CTRL+C}`·`{{`·`}}`, HTML 태그, `\n`, 앞뒤 공백은 그대로
   - 보드·칩·키 이름(SAYO_3X3, CH32V203, SW1 …)은 번역 안 함
   - 빈 값은 한국어로 보임
3. 넣기: 개발 중엔 `gui/lang/`, 배포본은 exe 옆 `lang\` 또는 `%APPDATA%\MacroKeyboard\lang\` → 다시 실행하면 🌐 언어 목록에 나타남
4. 확인: `uv run python -m gui.core.lang_keys de` (빠진 문장 목록, 자리표시자 오류가 있으면 종료 코드 1)
5. 기본 언어로 넣으려면 `i18n.BUILT_IN`에 코드 추가 → `uv run pytest`가 빠짐 0을 강제

- 프로그램 문장이 바뀌면 1번 명령으로 틀을 다시 만들면 새 문장만 빈 값으로 더해짐
- 시험: `tests/gui/test_i18n.py`(기본 4개 팩은 빠짐·남는 번역·자리표시자 오류 없음, 그 밖의 팩은 형식·자리표시자만)

## 알려진 제한

- **ASCII만 지원**. 한글 등 입력 불가, 키 입력은 US 키보드 배열 기준
- 저장 용량: CH552 128바이트(슬롯 9개 합계 102자), CH32V203 3584바이트(12키 3552자, 9키 3558자, 8키 3560자), CH573(SAYO_2B3) 2048바이트(6키 2028자). 패턴 암호를 쓰면 그만큼 줄어듦. 키 별명은 따로 512바이트
- `--mock` 모의 장치
  - 키보드가 없어 잠금을 풀 수 없음
  - 패턴을 저장해도 "다음에 꽂을 때"가 없어 잠기지 않음
- 펌웨어 업데이트 대상: **보드 목록(`boards.py`)에 있는 보드**만
  - 현재: MK6K1NL(별칭 MK6K1N), SAYO_3X3, SAYO_2X4, SAYO_2X6, SAYO_2B3 ([docs/BOARDS.md](../docs/BOARDS.md))
  - 식별되지 않은 키보드는 사용자가 이 목록에서 보드를 골라 장입 ([docs/BOARD_INFO.md](../docs/BOARD_INFO.md) 진행 순서 4)
- 라이선스: 업로더(`vnproch55x.exe`와 DLL)는 CH55xDuino(LGPL-2.1)에 포함된 것, `CH375DLL.dll`은 WCH의 드라이버 DLL
  - exe를 다른 사람에게 배포할 때는 이 사실과 라이선스를 함께 알릴 것
- 장치 통신은 UI 스레드에서 동기 처리 (128바이트, 몇 번 왕복이라 금방 끝남)
