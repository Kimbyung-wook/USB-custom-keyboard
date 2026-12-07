# 개발 길잡이

- 저장소의 폴더·문서 지도와 빌드·실행 방법(개발자용)
- 사용 방법은 [MANUAL.md](MANUAL.md), 작업 방식(역할·검사 관문)은 [WORKFLOW.md](WORKFLOW.md)

## 1. 문서 (`docs/`)

| 구분 | 문서 | 내용 |
|---|---|---|
| 공통 | [MANUAL.md](MANUAL.md) | **사용 설명서**: 사용·설정·펌웨어 업데이트·복구 (모든 보드) |
| 공통 | [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | 실제로 겪은 문제와 해결 방법(빌드 오류, 업로드 실패와 복구 등) |
| 공통 | [LOCK.md](LOCK.md) | 잠금 상태도, 상태별 LED, 동작 규칙 |
| 공통 | [PROTOCOL.md](PROTOCOL.md) | 펌웨어와 GUI가 공유하는 Vendor HID 설정 통신 규격 |
| 요구사항 | [REQUIREMENTS.md](REQUIREMENTS.md) | 요구사항 식별자(`REQ-…`)·상태, 보드별 실기 확인 현황 |
| 요구사항 | [VERIFY_LOG.md](VERIFY_LOG.md) | 실기 확인 기록(요구사항 상태의 근거) |
| 보드 요약 | [BOARDS.md](BOARDS.md) | **보드마다 다른 점 한 표**: 칩, 키/노브, LED, 저장 용량, 부트로더·진입 키, 처음 설치, 펌웨어 파일 |
| 보드 추가 | [NEW_BOARD.md](NEW_BOARD.md) | 새 키보드를 이 펌웨어로 바꾸는 절차: 식별, 안전, 진입 방법, 핀 찾기, 보드 파일, 설치·확인, 문서화 |
| 보드 추가 | [board/_TEMPLATE.md](board/_TEMPLATE.md) | 보드 문서 양식(절 순서, 표 열), 그림 다시 그리기 |
| 작업 방식 | [WORKFLOW.md](WORKFLOW.md) | 멀티에이전트 작업 방식: 역할·파일 소유권, 작업 흐름, 변경 기록·생성 구역·검사 관문, 승인, 다른 팀 도입 체크리스트 |
| 작업 방식 | [DOC_SYNC.md](DOC_SYNC.md) | 문서 동기화 절차: 실기 확인·결정·위임 뒤 누락 막기, 점검 명령 |
| 작업 시간 | [WORK_TIME.md](WORK_TIME.md) | 보드별 실제 작업 시간 표(오래된 순)와 간트 차트, 측정 방법 |
| 출시 | [RELEASE.md](RELEASE.md) | 출시 체크리스트: 문서 반영 → 버전 → 문서 생성 → 빌드 → pytest → 장치 확인 → 변경 기록 → 커밋 |
| 출시 | [CHANGELOG.md](../CHANGELOG.md) | 저장소 전체 변경 기록: `## 미출시` 항목(문서 영향·반영 표시)과 버전별 요약 |
| 보드 세부 | [board/BOARD_MK6K1NL.md](board/BOARD_MK6K1NL.md) | 6키 + 노브, 키마다 LED(옛 이름 MK6K1N). 버튼 매핑, CH552G 칩 핀맵, 노브 신호, LED 체인 |
| 보드 세부 | [board/BOARD_SAYO_3X3_RGB.md](board/BOARD_SAYO_3X3_RGB.md) | 9키 (CH32V203). 버튼 매핑, 48핀 칩 핀맵, LED, 부팅, 확인 결과 |
| 보드 세부 | [board/BOARD_SAYO_2X4_RGB.md](board/BOARD_SAYO_2X4_RGB.md) | 8키 (CH32V203). 버튼 매핑, 48핀 칩 핀맵, LED, 부팅, 확인 결과 |
| 보드 세부 | [board/BOARD_SAYO_2X6_RGB.md](board/BOARD_SAYO_2X6_RGB.md) | SayoDevice 12키(2×6, CH32V203). 핀, 부팅, 본 펌웨어 확인 결과 |
| 보드 세부 | [board/BOARD_SAYO_2X3B_RGB.md](board/BOARD_SAYO_2X3B_RGB.md) | 6키(2×3) 블루투스(CH573F): 핀·부트로더·본 펌웨어(USB 유선 + 블루투스 슬롯 3개) |
| 보드 세부 (준비 중) | [board/BOARD_DONGLE_CH582.md](board/BOARD_DONGLE_CH582.md) | SAYO_2B3용 USB 동글(CH582F): BLE → USB HID, 짝짓기(재꽂기), 장입 순서 |
| 보드 세부 (준비 중) | [board/BOARD_KEY12_JUZHEN_V01.md](board/BOARD_KEY12_JUZHEN_V01.md) | JUZH_3B4 12키 + 노브 2 무선. 칩 JieLi AC6321A(식별 기록, 체크리스트, 핀 표, SDK·장입 조사), 공장 펌웨어 지워도 됨 |
| 칩 | [CHIPS.md](CHIPS.md) | 칩 특성 표(코어, 클럭, Flash·부트로더·앱 영역, RAM, 설정 저장, 핀·GPIO, USB, 전압)와 펌웨어 사용량 |
| 설계 | [BOARD_INFO.md](BOARD_INFO.md) | 보드 정보(HELLO), 보드 목록, 칩 표 설계 |
| 설계 | [BOOTLOADER_CH32V203.md](BOOTLOADER_CH32V203.md) | CH32V203 자체 HID 부트로더: 플래시 배치, 시작 순서, 명령 |
| 설계 | [BOOTLOADER_CH573.md](BOOTLOADER_CH573.md) | CH573(SAYO_2B3) 자체 HID 부트로더: 같은 명령, 플래시 배치, 설치·업데이트, 코드 10 해결, 진단 빌드 |
| 옛 문서 | [old/PORT_CH32V203.md](old/PORT_CH32V203.md) | CH32V203 이식 계획·기록 (끝남) |
| 옛 문서 | [old/FIRMWARE_SIZE.md](old/FIRMWARE_SIZE.md) | CH552 펌웨어 크기 줄이기 제안과 결과 (끝난 분석) |
| 옛 문서 | [old/PLAN.md](old/PLAN.md) | 초기 계획, 하드웨어 조사 기록 (역사) |
| 안내 | [PINMAP.md](PINMAP.md) | 옛 핀 배치 문서 → 보드 문서로 안내 |

## 2. 그 밖의 폴더

| 경로 | 내용 |
|---|---|
| [firmware/macro_keyboard/](../firmware/macro_keyboard/) | 본 펌웨어 (빌드, 업로드, 동작 테스트 방법 포함) |
| [gui/](../gui/) | PySide6 설정 프로그램. `core/`(장치 논리, Qt 없음), `ui/`(창·위젯), `lang/`(언어팩, [번역자 안내](../gui/README.md#언어팩-번역자-안내)) |
| [tests/gui/](../tests/gui/) | GUI pytest 테스트 (`uv run pytest`) |
| [tests/host/](../tests/host/) | 본 펌웨어의 기능 코드(`src/core`)를 PC(gcc)에서 검사 |
| [tests/hw/mk6k1n/test_pinmap/](../tests/hw/mk6k1n/test_pinmap/) | MK6K1NL(옛 이름 MK6K1N) 키·노브 핀 확인용 테스트 펌웨어. **새 장치를 구하면 먼저 이걸로 점검** |
| [tests/hw/mk6k1nl/test_mk6k1nl/](../tests/hw/mk6k1nl/test_mk6k1nl/) | MK6K1NL(키마다 LED) 하드웨어 확인용 테스트 펌웨어: LED 체인 순서와 키 핀 |
| [tests/hw/ch32v203/test_ch32v203/](../tests/hw/ch32v203/test_ch32v203/) | CH32V203 보드(8키, 9키, 12키) 하드웨어 확인: GPIO 감시, LED 핀 탐색 |
| [tests/hw/ch573/test_ch573/](../tests/hw/ch573/test_ch573/) | CH573 보드(SAYO_2B3) 하드웨어 확인: 키·LED 핀, 전압(ADC) |
| [tests/hw/ac6321a/test_ac6321a/](../tests/hw/ac6321a/test_ac6321a/) | AC6321A 보드(JUZH_3B4) 하드웨어 확인, **미검증 초안**(장입 뒤 USB·BLE 안 잡힘, 보류) |
| [tests/hw/ch582_dongle/](../tests/hw/ch582_dongle/) | CH582 동글 핀 시험: 쓰는 USB 포트, 32 kHz 크리스털 |
| [firmware/bootloader_ch32v203/](../firmware/bootloader_ch32v203/) | CH32V203 자체 HID 부트로더 ([BOOTLOADER_CH32V203.md](BOOTLOADER_CH32V203.md)) |
| [firmware/bootloader_ch573/](../firmware/bootloader_ch573/) | CH573 자체 HID 부트로더 ([BOOTLOADER_CH573.md](BOOTLOADER_CH573.md)) |
| [firmware/dongle_ch582/](../firmware/dongle_ch582/) | CH582 블루투스 동글 펌웨어 (빌드·PC 검사·장입 방법 포함) |
| [firmware/jl_usbkey_ch32v203/](../firmware/jl_usbkey_ch32v203/) | JieLi USB_KEY 어댑터(CH32V203): JUZH_3B4를 ROM 다운로드 모드(UBOOT)로 넣음. **보류**(`03 EF EF`로 진입돼 불필요), 빌드만 |
| [firmware/jl_usbkey_bluepill/](../firmware/jl_usbkey_bluepill/) | JieLi USB_KEY 송신기(Blue Pill): 멈춘 JUZH_3B4를 UBOOT로 넣는 복구용. **보류**, 빌드만(실물 미시험) |
| [tools/](../tools/) | 개발용 스크립트 (아래 표) |

| tools/ 파일 | 용도 |
|---|---|
| `flash.ps1` | 부트로더 대기 후 자동 업로드. `-Hex`: CH552, `-Board sayo_3x3`/`sayo_2x4`/`sayo_2x6`/`sayo_2b3`: 자체 부트로더로 장입, `-Full`: 처음 설치(BOOT 브리지, wchisp로 부트로더만 → 진입 키로 앱) |
| `usb_monitor.ps1` | USB 장치 감지 기록 |
| `build_fw.ps1` | 펌웨어 빌드, `-Board`로 보드 선택, 빌드 일자 기록 |
| `build_gui.ps1` | GUI exe 빌드, 빌드 일자 기록 |
| `capture_screens.py` | 문서용 GUI 화면 캡처 |
| `draw_pinmap.py` | 문서용 보드별 핀 그림 |
| `check_device.py` | 장치 점검: HELLO 보드를 `boards.py`와 비교, 설정 쓰기(`--write`)·확인(`--verify`)·복원(`--restore`) |
| `gen_docs.py` | 문서의 생성 구역(`gen:이름` 표시)을 코드에서 채움, `--check`로 검사 |
| `repo_facts.py` | 저장소 사실 읽기(보드 파일, 버전, 플래시 배치, Makefile 값). `gen_docs.py`와 검사(pytest)가 함께 씀 |
| `doc_sync.py`, `doc_check.py` | 실기 확인 기록 대조, 커밋 전 문서 점검([DOC_SYNC.md](DOC_SYNC.md)) |

## 3. 빌드·실행

### 펌웨어 빌드

- 환경: Arduino IDE + CH55xDuino 0.0.26
- 보드 설정, Windows 빌드 오류 패치: [tests/hw/mk6k1n/test_pinmap/README.md](../tests/hw/mk6k1n/test_pinmap/README.md)
- 빌드 일자를 넣으려면 스크립트로 빌드 (버전은 `firmware/macro_keyboard/src/config.h`)

```powershell
powershell -ExecutionPolicy Bypass -File tools\build_fw.ps1
```

- 결과 (`firmware\macro_keyboard\build\`)
  - `macro_keyboard-MK6K1NL.hex`: 보드 이름이 붙은 파일, GUI가 먼저 고름(기본 보드 MK6K1NL, `-Board mk6k1nl`과 같음)
  - `macro_keyboard.ino.hex`
- CH32V203 보드: `-Board sayo_3x3`(9키), `-Board sayo_2x4`(8키), `-Board sayo_2x6`(12키) → 앱 `.bin` + 부트로더 + 전체 이미지 ([BOOTLOADER_CH32V203.md](BOOTLOADER_CH32V203.md) 빌드)
- CH573 보드(SAYO_2B3): `-Board sayo_2b3` → 앱 `.bin` + 부트로더 + 첫 설치 이미지(`Makefile.ch573 full`, [펌웨어 README](../firmware/macro_keyboard/README.md#ch573-빌드-sayo_2b3))
- 동글(CH582F): `firmware\dongle_ch582`에서 `mingw32-make` ([동글 README](../firmware/dongle_ch582/README.md))
- 보드별 파일 이름: [BOARDS.md](BOARDS.md)

### 펌웨어 업로드

- 보드 공통 절차: [사용 설명서 8장](MANUAL.md#8-펌웨어-업데이트). 아래는 CH552 보드 스크립트 예

1. 스크립트 실행

   ```powershell
   powershell -ExecutionPolicy Bypass -File tools\flash.ps1 -Hex <빌드한 .hex 파일>
   ```

2. 키 D를 누른 채 키보드 연결

### GUI 실행

- 설치 방법: [gui/README.md](../gui/README.md)

```powershell
uv run python -m gui --mock
```

### GUI exe 빌드

- 빌드 일자가 exe에 기록됨, 버전은 `gui/core/version.py`
- 기본 언어팩 4개(`gui/lang`)도 exe에 들어감(`--add-data`). exe 옆 `lang` 폴더·`%APPDATA%\MacroKeyboard\lang\`는 새 언어 추가·덮어쓰기용

```powershell
powershell -ExecutionPolicy Bypass -File tools\build_gui.ps1
```

### 전체 검사

- 저장소 루트에서 `uv run pytest` 한 명령: GUI 테스트, 펌웨어 PC 검사, 교차 검사, 문서 검사([WORKFLOW 5절](WORKFLOW.md#5-검사-관문-커밋-전))

### 언어팩

- 새 언어 추가·번역 확인: `uv run python -m gui.core.lang_keys <코드> [--name 이름] [-o 파일]` ([gui/README 언어팩](../gui/README.md#언어팩-번역자-안내))

## 4. 이력

- 2026-12-06: README의 "폴더 구조"(문서·폴더·도구 표)와 "빠른 시작"(빌드·업로드·GUI 실행·exe 빌드)을 옮겨 만듦(README 개편). 문서 표에 LOCK·REQUIREMENTS·VERIFY_LOG·DOC_SYNC, 도구 표에 doc_sync·doc_check 추가
- 2026-12-07: gui/lang 언어팩, 언어팩 도구, exe 빌드에 기본 언어팩 포함
