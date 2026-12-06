# USB-mini-keyboard-6k1n

상용 미니 매크로 키보드(CH552G, CH32V203, CH573F)에 커스텀 펌웨어를 올려 키마다 **긴 문자열**을 HID 키보드로 출력하는 프로젝트.
이 문서는 길잡이: 전체 모습만 보이고, 세부는 링크한 문서에 있음.

## 목차

- [한눈에 보기](#한눈에-보기)
- [무엇을 하려면 어떤 문서](#무엇을-하려면-어떤-문서)
- [지원 보드](#지원-보드)
- [폴더 구조](#폴더-구조)
- [현재 상태](#현재-상태)
- [현재 버전 (2026-11-23)](#현재-버전-2026-11-23)
- [핵심 요구사항](#핵심-요구사항)
- [라이선스 참고](#라이선스-참고)

## 한눈에 보기

- 키마다 긴 문자열(원래 제품은 약 8자)을 저장해 누르면 HID 키보드로 입력
- PC GUI에서 문자열·패턴 암호·키 별명을 확인·수정
- 펌웨어 업로드, 설정, 문자열 출력을 모두 USB 포트 하나로 처리
- 연결할 때마다 패턴 암호를 입력해야 출력(잠금: [docs/LOCK.md](docs/LOCK.md))

| 구성 | 하는 일 | 자세히 |
|---|---|---|
| 본 펌웨어 | 키 입력 → 문자열 출력, 잠금, LED, 설정 저장. 칩별 HAL 위에 공통 기능 코드 | [firmware/macro_keyboard/README.md](firmware/macro_keyboard/README.md) |
| 자체 부트로더 | CH32V203·CH573 보드를 USB만으로 업데이트(처음 한 번만 BOOT 브리지) | [BOOTLOADER_CH32V203.md](docs/BOOTLOADER_CH32V203.md), [BOOTLOADER_CH573.md](docs/BOOTLOADER_CH573.md) |
| 설정 GUI | 문자열·패턴·별명 편집, 펌웨어 업데이트, 처음 설치. 키보드 없이 `--mock` 실행 | [gui/README.md](gui/README.md) |
| 설정 통신 규격 | 펌웨어와 GUI가 공유하는 Vendor HID 명령 | [PROTOCOL.md](docs/PROTOCOL.md) |
| 도구·검사 | 빌드·장입 스크립트, 장치 점검, 문서 생성, `uv run pytest` 한 명령으로 전체 검사 | [DEVELOP.md](docs/DEVELOP.md) |

## 무엇을 하려면 어떤 문서

| 하려는 일 | 먼저 볼 문서 |
|---|---|
| 키보드를 쓰고 설정하기, 펌웨어 업데이트·복구 | [MANUAL.md](docs/MANUAL.md) |
| 문제 해결 | [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) |
| 잠금(패턴 암호) 동작·LED 이해 | [LOCK.md](docs/LOCK.md) |
| 내 보드의 칩·키·LED·진입 키 확인 | [BOARDS.md](docs/BOARDS.md), 보드별 `docs/board/` |
| 빌드·실행, 폴더·문서 지도 | [DEVELOP.md](docs/DEVELOP.md) |
| 펌웨어 고치기 | [firmware/macro_keyboard/README.md](firmware/macro_keyboard/README.md), [CHIPS.md](docs/CHIPS.md), [BOARD_INFO.md](docs/BOARD_INFO.md) |
| GUI 고치기 | [gui/README.md](gui/README.md), [PROTOCOL.md](docs/PROTOCOL.md) |
| 새 키보드 추가 | [NEW_BOARD.md](docs/NEW_BOARD.md), [board/_TEMPLATE.md](docs/board/_TEMPLATE.md) |
| 요구사항·실기 확인 상태 | [REQUIREMENTS.md](docs/REQUIREMENTS.md), [VERIFY_LOG.md](docs/VERIFY_LOG.md) |
| 작업 방식(역할·검사 관문)·문서 동기화 | [WORKFLOW.md](docs/WORKFLOW.md), [DOC_SYNC.md](docs/DOC_SYNC.md) |
| 출시·변경 기록 | [RELEASE.md](docs/RELEASE.md), [CHANGELOG.md](CHANGELOG.md) |
| 작업 시간 | [WORK_TIME.md](docs/WORK_TIME.md) |

## 지원 보드

| 보드 | 칩 | 키 | 특징 | 문서 |
|---|---|---|---|---|
| **MK6K1NL** | CH552G | 6 + 노브 1 | 키마다 LED(옛 이름 MK6K1N) | [BOARD_MK6K1NL](docs/board/BOARD_MK6K1NL.md) |
| **SAYO_3X3** | CH32V203C8U6 | 9 | 키마다 RGB LED, 자체 부트로더 | [BOARD_SAYO_3X3_RGB](docs/board/BOARD_SAYO_3X3_RGB.md) |
| **SAYO_2X4** | CH32V203C8U6 | 8 | 키마다 RGB LED, 자체 부트로더 | [BOARD_SAYO_2X4_RGB](docs/board/BOARD_SAYO_2X4_RGB.md) |
| **SAYO_2X6** | CH32V203C8U6 | 12 | 키마다 RGB LED, 자체 부트로더 | [BOARD_SAYO_2X6_RGB](docs/board/BOARD_SAYO_2X6_RGB.md) |
| **SAYO_2B3** | CH573F | 6 | USB 유선 + 블루투스 슬롯 3개, 자체 부트로더 | [BOARD_SAYO_2X3B_RGB](docs/board/BOARD_SAYO_2X3B_RGB.md) |

- 보드마다 다른 점 한 표(저장 용량, 진입 키, 처음 설치, 펌웨어 파일): [docs/BOARDS.md](docs/BOARDS.md)
- 준비 중: CH582F USB 동글(블루투스 → USB, [문서](docs/board/BOARD_DONGLE_CH582.md)), JUZH_3B4(12키 + 노브 2 무선, JieLi AC6321A, 시험 장입 뒤 복구 불가로 보류, [문서](docs/board/BOARD_KEY12_JUZHEN_V01.md))

## 폴더 구조

| 경로 | 내용 |
|---|---|
| `firmware/macro_keyboard/` | 본 펌웨어. `src/core/`(칩과 무관한 기능), `src/hal/`(칩별), `src/boards/`(보드별 핀) |
| `firmware/` 그 밖 | 자체 부트로더(CH32V203, CH573), 동글(CH582), JUZH_3B4 복구용 송신기(보류) |
| `gui/` | PySide6 설정 프로그램. `core/`(장치 논리), `ui/`(창·위젯) |
| `tests/` | `gui/`(pytest), `host/`(펌웨어 기능 PC 검사), `hw/`(보드별 하드웨어 시험 펌웨어) |
| `tools/` | 빌드·장입 스크립트, 장치 점검, 문서 생성·점검 |
| `docs/` | 공통 문서, `board/`(보드별), `old/`(끝난 옛 문서) |

- 문서·폴더·도구 파일 하나하나의 표와 빌드·실행 방법: [docs/DEVELOP.md](docs/DEVELOP.md)

## 현재 상태

| 기능 | 내용 |
|---|---|
| 하드웨어 조사 | ✅ 5개 보드 핀·LED·부트로더 확인 ([BOARDS.md](docs/BOARDS.md)) |
| 본 펌웨어 | ✅ 키별 문자열 입력, 빌드와 PC 검사(host_test) 통과 |
| 설정 GUI | ✅ 실제 장치와 동작 확인, 키 별명(1.7.3) |
| 패턴 암호 (잠금) | ✅ 2~8단계, 노브(노브 없는 보드는 아무 키) 2초로 입력 시작, 다시 잠그기, 자동 잠금 N분 ([LOCK.md](docs/LOCK.md)). 확인 절차: [펌웨어 README](firmware/macro_keyboard/README.md#4-잠금-확인) |
| 공장 초기화 | ✅ GUI [공장 초기화] ([REQ-GUI-09](docs/REQUIREMENTS.md#gui)): 문자열, 패턴 암호, 자동 잠금, 키 별명(블루투스 보드는 페어링까지). 구현됨, 기판 확인 전 |
| 보드 정보 | ✅ HELLO로 칩·키/노브 수·보드 이름을 알리고 GUI가 그 배치로 화면 구성 ([BOARD_INFO.md](docs/BOARD_INFO.md)) |
| 펌웨어 업데이트 | ✅ GUI 업데이트 창(보드 선택, 파일 식별 문자열 확인). CH32V203·CH573은 자체 HID 부트로더. 처음 설치 GUI [처음 설치…] (wchisp 따로 설치, [REQ-BOOT-07](docs/REQUIREMENTS.md#boot-부트로더장입)): 구현됨, 실기 확인 대기 |
| 키별 LED | ✅ MK6K1NL·SAYO_3X3·SAYO_2X4: 누르는 동안 누른 키만 초록, 나머지는 꺼짐. SAYO_2X6은 같은 코드, LED 실기 확인 전. SAYO_2B3은 상태 LED 6개 |
| 무선 SAYO_2B3 | 🔶 USB 유선 + 블루투스 슬롯 3개, 유·무선 자동 전환, 배터리 %. 기판 확인: 슬롯 1·2 입력·재연결·슬롯 분리·슬롯 LED. 확인 전: 키 5·6 입력, 슬롯 3, 60초 광고 멈춤, GUI 설정. 동글 연결은 다음([보드 문서](docs/board/BOARD_SAYO_2X3B_RGB.md)) |
| 블루투스 동글 | 🔶 CH582F, 빌드·PC 검사 통과, 미장입 ([BOARD_DONGLE_CH582.md](docs/board/BOARD_DONGLE_CH582.md)) |
| 실기 확인 | 요구사항×보드 표: [REQUIREMENTS 실기 확인 현황](docs/REQUIREMENTS.md#실기-확인-현황), 기록: [VERIFY_LOG.md](docs/VERIFY_LOG.md) |

- 변경 내역: [CHANGELOG.md](CHANGELOG.md)

## 현재 버전 (2026-11-23)

<!-- gen:versions -->
| 항목 | 버전 | 정의한 곳 |
|---|---|---|
| 펌웨어 | 1.7.3 | `firmware/macro_keyboard/src/config.h` |
| GUI | 1.7.3 | `gui/core/version.py` |
| Python 프로젝트 | 1.7.3 | `pyproject.toml` |
| CH32V203 부트로더 | 1.0 | `firmware/bootloader_ch32v203/main.c` |
| 설정 프로토콜 | 2 | `firmware/macro_keyboard/src/core/protocol.h` |
| 보드 정보 (HELLO) | 1 | `firmware/macro_keyboard/src/config.h` |
<!-- /gen:versions -->

- 표는 `tools/gen_docs.py`가 코드에서 만듦(손으로 고치지 않음)
- 버전 변수: 펌웨어 `FW_MAJOR`/`FW_MINOR`/`FW_PATCH`, GUI `VERSION`, 부트로더 `BL_VER_MAJOR`/`BL_VER_MINOR`
- 버전 규칙·출시 절차: [RELEASE.md](docs/RELEASE.md)

## 핵심 요구사항

- 처음 정한 핵심 4개와 그 뒤 더한 큰 기능. 전체 요구사항·식별자·상태: [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md)

| 식별자 | 요구사항 | 현재 상태 |
|---|---|---|
| REQ-BOARD-01 | 시중 매크로 키보드의 **핀맵을 식별해서 펌웨어를 개조** | ✅ CH552·CH32V203·CH573 보드 5개 핀맵 식별, 본 펌웨어로 실제 장치 동작 확인(SAYO_2X6 키 입력 2026-11-23 확인, SAYO_2B3은 USB·블루투스 입력 확인) ([BOARDS.md](docs/BOARDS.md)) |
| REQ-KEY-01 | **키마다 길게(약 20자 이상)** 입력 (원래 제품은 약 8자) | ✅ CH552 보드: 9개 슬롯이 **합계 102자**(DataFlash 128바이트)를 나눠 씀. 노브에 키 하나씩 넣으면 키 6개 합계 85자(평균 약 14자). CH32V203 보드: 합계 3558자(9키)·3560자(8키)·3552자(12키), 펌웨어 1.7.3부터(별명 자리 512바이트를 뺀 값). **GUI가 전체·남은 글자 수를 계산해 저장 가능 여부 표시** |
| REQ-KEY-03 | 노브는 **단순 기능**(방향키, Enter 등 키 하나)으로 충분 | ✅ 노브 시계 방향/반시계 방향/누르기에 키 하나 또는 짧은 매크로 할당 |
| REQ-LOCK-01 | **연결할 때마다 패턴 암호를 입력해야 출력**(아무나 못 쓰게). 패턴은 GUI에서 설정. 입력 전 빨간 LED, 통과 후 파란 LED | ✅ 모든 보드, 실제 장치에서 동작 확인 |
| REQ-CFG-05 | **키별 별명**(용도 이름표)을 키보드에 저장해 어느 PC에서나 GUI에 같은 별명 표시. 24바이트(한글 8자), 매크로와 분리된 별도 영역에 저장(옛 GUI로 저장해도 유지, 잠긴 채 덮어쓰면 지움). 노브 없는 보드만(MK6K1NL 제외) | ✅ 확인(1.7.3: SAYO_2X6 2026-11-23, SAYO_3X3 2026-11-24). SAYO_2X4·2B3는 같은 코드(8키는 될 것으로 예상), 실기 확인 전. GUI 표시·백업은 [REQ-GUI-12·13](docs/REQUIREMENTS.md#gui) |

> **결정**(REQ-CFG-01): CH552 보드는 코드 Flash는 쓰지 않고 DataFlash만 사용함.
> - 6개 키 모두 20자를 동시에 넣을 수는 없음
> - 길이 배분은 GUI의 용량 표시로 관리

## 라이선스 참고

- `tests/hw/mk6k1n/test_pinmap/src/userUsbHidKeyboard/`의 USB 코드: [CH55xDuino](https://github.com/DeqingSun/ch55xduino) HidKeyboard 예제에서 가져옴 (LGPL-2.1)
- wchisp(처음 설치용)는 GPL이라 동봉하지 않음, 따로 설치([MANUAL](docs/MANUAL.md))
