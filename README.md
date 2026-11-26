# USB-mini-keyboard-6k1n

상용 미니 매크로 키보드(CH552G, CH32V203, CH573F)에 커스텀 펌웨어를 올려 키마다 **긴 문자열**을 HID 키보드로 출력하는 프로젝트.

- 대상 보드 ([요약 표](docs/BOARDS.md))
  - CH552G, 키 6개 + 노브 1개: **MK6K1NL**(키마다 LED, 옛 이름 MK6K1N)
  - CH32V203C8U6, 노브 없음: **SAYO_3X3**(9키), **SAYO_2X4**(8키), **SAYO_2X6**(12키), 키마다 RGB LED
  - CH573F 무선: **SAYO_2B3**(6키, USB 유선 + 블루투스 슬롯 3개)
  - 준비 중: CH582F USB 동글(블루투스 → USB), JUZH_3B4(보류)
- PC GUI에서 문자열 확인·수정
- 펌웨어 업로드, 설정, 문자열 출력을 모두 USB 포트 하나로 처리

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
- 설정 통신 규격: [docs/PROTOCOL.md](docs/PROTOCOL.md)

- 지원 보드: MK6K1NL (CH552G) / SAYO_3X3, SAYO_2X4, SAYO_2X6 (CH32V203C8U6) / SAYO_2B3 (CH573F). 준비 중: 동글 (CH582F), JUZH_3B4 (12키 + 노브 2 무선, JieLi AC6321A, 시험 장입 뒤 복구 불가로 보류)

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

## 현재 상태

| 기능 | 내용 |
|---|---|
| 하드웨어 조사 | ✅ 5개 보드 핀·LED·부트로더 확인 ([BOARDS.md](docs/BOARDS.md)). SAYO_2X6(12키): 본 펌웨어 키 입력·GUI 설정 확인 전 |
| 본 펌웨어 ([firmware/macro_keyboard](firmware/macro_keyboard/)) | ✅ 키별 문자열 입력, 빌드와 PC 검사(host_test) 통과 |
| 설정 통신 규격 | ✅ [docs/PROTOCOL.md](docs/PROTOCOL.md) |
| 설정 GUI | ✅ 실제 장치와 동작 확인. 키보드 없이 `--mock`으로도 실행 가능 |
| 공장 초기화 | ✅ GUI [공장 초기화] ([REQ-GUI-09](docs/REQUIREMENTS.md#gui)): 키·노브 문자열, 패턴 암호, 자동 잠금, 키 별명을 지움. 블루투스 보드는 페어링까지(`0x08`). 잠겨 있어도 됨. 구현됨, 기판 확인 전 |
| 패턴 암호 (잠금) | ✅ 2~8단계, 노브(노브 없는 보드는 아무 키) 2초로 입력 시작, 다시 잠그기, 자동 잠금 N분 ([잠금 상태도](#잠금-상태도)). 확인 절차: [firmware/macro_keyboard/README.md](firmware/macro_keyboard/README.md#4-잠금-확인) |
| 보드 정보 | ✅ HELLO로 칩·키/노브 수·보드 이름을 알리고 GUI가 그 배치로 화면 구성 ([docs/BOARD_INFO.md](docs/BOARD_INFO.md)) |
| 펌웨어 업데이트 | ✅ GUI 업데이트 창: 장입할 보드 선택, 파일 식별 문자열 확인, 식별 못 한 키보드(공장 펌웨어 등)도 확인 후 장입. CH32V203 보드는 **자체 HID 부트로더**로 브리지 없이 업데이트(처음 한 번만 BOOT 브리지, [docs/BOOTLOADER_CH32V203.md](docs/BOOTLOADER_CH32V203.md)). 처음 설치도 GUI [처음 설치…] (CH32V203·CH573, wchisp 따로 설치, [REQ-BOOT-07](docs/REQUIREMENTS.md#boot-부트로더장입)): 구현됨, 실기 확인 대기 |
| 키별 LED | ✅ MK6K1NL·SAYO_3X3·SAYO_2X4: 누르는 동안 누른 키만 초록, 나머지는 꺼짐. SAYO_2X6은 같은 코드, LED 실기 확인 전. SAYO_2B3은 키별 LED 없음(상태 LED 6개) |
| 무선 키보드 SAYO_2B3 | 🔶 CH573F. 자체 HID 부트로더(키 4, [BOOTLOADER_CH573.md](docs/BOOTLOADER_CH573.md)). 본 펌웨어: USB 유선 + 블루투스 HID 슬롯 3개(REQ-BLE-04), 유·무선 자동 전환, 배터리 %(설정 명령 `0x07`), 슬롯별 재페어링(키 5+6 2초). 기판 확인: 슬롯 1 PC·슬롯 2 휴대폰 입력, 재연결(전원 재시작 포함), 슬롯 분리, 슬롯 LED(판 CRC32 3ACC4E29, 2026-11-17). 확인 전: 키 5·6 입력(REQ-KEY-08), 슬롯 3, 60초 광고 멈춤, GUI 설정. 동글 연결은 다음(REQ-BLE-12) |
| 블루투스 동글 (준비 중) | 🔶 CH582F, BLE HID 키보드를 USB 키보드로 전달(`1209:C55F`). 펌웨어 빌드·PC 검사 통과, 미장입([board/BOARD_DONGLE_CH582.md](docs/board/BOARD_DONGLE_CH582.md)) |

### 이력

- 2026-10-26 (v1.0~v1.1): 본 펌웨어·GUI, 패턴 암호(프로토콜 v2), 실제 장치 확인
- v1.2: 잠긴 동안 키 무시, 노브 길게 누르기로 입력 시작, 다시 잠그기. v1.2.1: 크기 11,587 → 8,151바이트 ([old/FIRMWARE_SIZE](docs/old/FIRMWARE_SIZE.md))
- v1.3: 보드 정보(HELLO), 업데이트 창 보드 목록·칩 표·식별 문자열. v1.3.1: 노브 3초 → 2초
- 2026-10-27 (v1.4): 자동 잠금
- 2026-10-31 (v1.5): MK6K1NL(키마다 LED)
- v1.6: 패턴 2단계부터(전에는 4단계), 입력 표시, 장입할 보드 고르기
- 2026-11-07: 1.7.0(CH32V203 지원, 노브 진입 삭제, 초록 LED 변경, CH552 색 바퀴). SAYO_3X3·SAYO_2X4, 자체 HID 부트로더, 노브 없는 보드는 키를 누를 때 입력
- 2026-11-13: SAYO_2X6(12키) 보드 파일, 칩·키·LED 핀 확인, 본 펌웨어 LED 점검 확인
- 2026-11-13: SAYO_2B3(CH573F 6키 무선) 핀 확인·자체 부트로더·본 펌웨어 1단계, CH582F 동글 펌웨어(미장입)
- 2026-11-14: SAYO_2B3 블루투스 1단계 기판 확인, GUI 보드 목록·스크립트 등록
- 2026-11-16: 요구사항 식별자([docs/REQUIREMENTS.md](docs/REQUIREMENTS.md)), 핵심 요구사항 #1~#4 → REQ 식별자. SAYO_2B3 슬롯 3개 장입·슬롯 1·2 기판 확인
- 2026-11-16: SAYO_2B3 블루투스 입력 고침, PC·휴대폰 입력·재연결·슬롯 분리 기판 확인
- 2026-11-16: SAYO_2X6·SAYO_2B3를 지원 보드로(준비 중은 동글·JUZH_3B4)
- 2026-11-17: MK6K1N·MK6K1NL을 MK6K1NL 하나로 합침(같은 기판, 옛 이름은 별칭, 지원 보드 5개)
- 2026-11-17 (1.7.2): CH552 장입 직후 USB 다시 잡기(장치 인식 오류 고침)
- 2026-11-17: SAYO_2B3 슬롯 연결·슬롯 LED 기판 확인(판 3ACC4E29)
- 2026-11-20: 문서 전반 검토 반영(공장 초기화 행, 폴더·도구 표)
- 2026-11-23: 핵심 요구사항에 키별 별명(REQ-CFG-05, 구현 중)
- 2026-11-23 (1.7.3): 키별 별명 구현(별도 영역, CH32V203 매크로 3,584바이트), GUI [처음 설치…]. 실기 확인 대기
- 2026-11-23: 키별 별명 SAYO_2X6 실기 확인(9항목, 장입 때 기존 매크로 12개 유지)
- 2026-11-23: SAYO_2X6 본 펌웨어 키 입력·GUI 설정 실기 확인
- 2026-11-24: 키별 별명 SAYO_3X3 실기 확인

## 잠금 상태도

- 사용 방법·확인 절차: [firmware/macro_keyboard/README.md](firmware/macro_keyboard/README.md#잠금)

```mermaid
stateDiagram-v2
    direction LR

    state "잠김<br/>LED 꺼짐 + 가끔 빨강 깜빡<br/>키 입력 무시" as Locked
    state "해제 입력 중<br/>LED 빨강 solid<br/>키는 패턴 입력으로만 사용" as Unlocking
    state "차단<br/>LED 빨강 계속 깜빡<br/>모든 입력 무시" as Blocked
    state "풀림<br/>LED 파랑 solid<br/>키를 누르는 동안 초록" as Open
    state "재잠금 입력 중<br/>LED 빨강 solid<br/>타이핑 안 함" as Relock

    [*] --> Locked : 전원 인가 (패턴 있음)
    [*] --> Open : 전원 인가 (패턴 없음)

    Locked --> Unlocking : 노브 2초 누름
    Unlocking --> Open : 패턴 맞음 (해제 실패 0으로)
    Unlocking --> Locked : 패턴 틀림 (해제 실패 +1, 5회 미만)
    Unlocking --> Blocked : 패턴 틀림 (해제 실패 5회째)
    Unlocking --> Locked : 10초 입력 없음 (횟수에 안 셈)
    Blocked --> [*] : USB 다시 꽂기

    Open --> Relock : 노브 2초 누름
    Relock --> Locked : 패턴 맞음
    Relock --> Open : 패턴 틀림 (재잠금 실패 +1, 5회 미만)
    Relock --> Locked : 패턴 틀림 (재잠금 실패 5회째, 자동 잠금)
    Relock --> Open : 10초 입력 없음 (횟수에 안 셈)
    Open --> Locked : 자동 잠금 N분 동안 입력 없음 (N = 0이면 안 함)

    %% 박스 색 = LED 색 (검정 바탕 + 빨간 테두리 = 꺼짐에 가끔 빨강, 점선 테두리 = 계속 깜빡임)
    classDef ledOffBlink fill:#2C2C2A,stroke:#E24B4A,stroke-width:3px,color:#FFFFFF
    classDef ledRed fill:#E24B4A,stroke:#A32D2D,stroke-width:2px,color:#FFFFFF
    classDef ledRedBlink fill:#E24B4A,stroke:#501313,stroke-width:3px,stroke-dasharray:6 4,color:#FFFFFF
    classDef ledBlue fill:#378ADD,stroke:#185FA5,stroke-width:2px,color:#FFFFFF
    class Locked ledOffBlink
    class Unlocking, Relock ledRed
    class Blocked ledRedBlink
    class Open ledBlue
```

### 그림 읽는 법

- 박스 색 = 그 상태의 LED 색
- 검정 바탕 + 빨간 테두리 = 꺼져 있고 가끔 빨강 깜빡
- 점선 테두리 = 계속 깜빡임
- 풀림에서 키를 누르는 동안의 초록은 별도 박스 없음

### 상태별 LED

| 상태 | LED |
|---|---|
| 잠김 (전원 인가 직후 포함) | 꺼짐, 약 3초마다 빨강 짧게(0.1초) 깜빡임 |
| 해제 입력 중 / 재잠금 입력 중 | 빨강 solid |
| 차단 (해제 실패 5회) | 빨강 계속 깜빡임 (약 0.5초 간격) |
| 풀림 | 파랑 solid |
| 풀림에서 키를 누름 | 누르는 동안 초록, 떼면 바로 파랑 (짧게 눌러도 최소 0.2초, 노브 회전은 0.2초). 긴 문자열은 뗀 뒤에도 파랑인 채 계속 입력. 키마다 LED인 보드는 누른 키만 초록, 나머지는 꺼짐(노브는 모두 초록) |
| 설정 저장 완료 | 흰색 0.3초 |
| 부트로더 진입 | 보라 |

### 동작 규칙

- 패턴이 틀리면 그 자리에서 다시 받지 않고 이전 상태(잠김 또는 풀림)로 돌아감. 다시 하려면 노브 2초부터
- 재잠금 실패 5회로 자동 잠금되면 '차단'이 아니라 '잠김'이 됨
  - 노브 2초 + 맞는 패턴으로 바로 풀 수 있음
  - 해제 실패 횟수는 새로 5번
- 재잠금 실패 횟수는 재잠금 성공 또는 잠김에서 다시 풀리면 0이 됨
- **자동 잠금**: GUI에서 정한 N분(0~255) 동안 입력이 없으면 풀림 → 잠김
  - 입력 = 키/노브 입력, GUI 작업(읽기·저장·테스트 입력)
  - 0분이면 자동 잠금 안 함
  - 해제 실패 횟수는 새로 5번
- 패턴 암호가 저장되어 있으면 노브 누르기 문자열은 뗄 때(2초 미만) 입력됨
- **노브 없는 보드(8/9/12키, SAYO_2B3)**: 그림의 "노브 2초"는 **아무 키 2초**
  - 패턴 단계는 키만
  - 키는 누를 때 입력(암호가 있어도, [REQ-KEY-05](docs/REQUIREMENTS.md#key-입력).). 풀린 상태에서 2초 눌러 다시 잠그면 그 키가 한 번 입력됨 ([MANUAL 10장](docs/MANUAL.md#10-노브-없는-보드에서-다른-점))
- 꽂는 순간 진입 키(키 D / 9키 키 7 / 8키 키 5 / 12키 키 7, SAYO_2B3은 키 4를 누른 채 SW1 켜기)를 누르고 있으면 부트로더로 들어가므로, 2초 누르기는 꽂은 뒤에 함

### 이력 (잠금)

- v1.1: 잠긴 동안 키 입력을 바로 패턴으로 받음, 다시 잠그기 없음
- v1.2: 지금 상태도의 기본 동작. v1.3.1: 노브 3초 → 2초. v1.4: 자동 잠금. v1.6: 패턴 2~8단계
- 2026-11-07: 노브 없는 보드는 키를 누를 때 입력(전에는 뗄 때)
- 2026-11-07: 초록 = 키를 누르는 동안(전에는 출력하는 동안)
- 2026-11-07: 누르는 동안 나머지 LED 꺼짐(전에는 파랑)

## 하드웨어 요약

- 보드별 칩·키·LED·부트로더·진입 키: [docs/BOARDS.md](docs/BOARDS.md)
- 핀·확인 결과: `docs/board/BOARD_<보드>.md` ([MK6K1NL](docs/board/BOARD_MK6K1NL.md), [SAYO_3X3](docs/board/BOARD_SAYO_3X3_RGB.md), [SAYO_2X4](docs/board/BOARD_SAYO_2X4_RGB.md), [SAYO_2X6](docs/board/BOARD_SAYO_2X6_RGB.md), [SAYO_2B3](docs/board/BOARD_SAYO_2X3B_RGB.md). 준비 중 [동글](docs/board/BOARD_DONGLE_CH582.md), [JUZH_3B4](docs/board/BOARD_KEY12_JUZHEN_V01.md))

## 폴더 구조

**문서 (`docs/`)**

| 구분 | 문서 | 내용 |
|---|---|---|
| 공통 | [MANUAL.md](docs/MANUAL.md) | **사용 설명서**: 사용·설정·펌웨어 업데이트·복구 (모든 보드) |
| 공통 | [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | 실제로 겪은 문제와 해결 방법(빌드 오류, 업로드 실패와 복구 등) |
| 공통 | [PROTOCOL.md](docs/PROTOCOL.md) | 펌웨어와 GUI가 공유하는 Vendor HID 설정 통신 규격 |
| 보드 요약 | [BOARDS.md](docs/BOARDS.md) | **보드마다 다른 점 한 표**: 칩, 키/노브, LED, 저장 용량, 부트로더·진입 키, 처음 설치, 펌웨어 파일 |
| 보드 추가 | [NEW_BOARD.md](docs/NEW_BOARD.md) | 새 키보드를 이 펌웨어로 바꾸는 절차: 식별, 안전, 진입 방법, 핀 찾기, 보드 파일, 설치·확인, 문서화 |
| 보드 추가 | [board/_TEMPLATE.md](docs/board/_TEMPLATE.md) | 보드 문서 양식(절 순서, 표 열), 그림 다시 그리기 |
| 작업 방식 | [WORKFLOW.md](docs/WORKFLOW.md) | 멀티에이전트 작업 방식: 역할·파일 소유권, 작업 흐름, 변경 기록·생성 구역·검사 관문, 승인, 다른 팀 도입 체크리스트 |
| 작업 시간 | [WORK_TIME.md](docs/WORK_TIME.md) | 보드별 실제 작업 시간 표(오래된 순)와 간트 차트, 측정 방법 |
| 출시 | [RELEASE.md](docs/RELEASE.md) | 출시 체크리스트: 문서 반영 → 버전 → 문서 생성 → 빌드 → pytest → 장치 확인 → 변경 기록 → 커밋 |
| 출시 | [CHANGELOG.md](CHANGELOG.md) | 저장소 전체 변경 기록: `## 미출시` 항목(문서 영향·반영 표시)과 버전별 요약 |
| 보드 세부 | [board/BOARD_MK6K1NL.md](docs/board/BOARD_MK6K1NL.md) | 6키 + 노브, 키마다 LED(옛 이름 MK6K1N). 버튼 매핑, CH552G 칩 핀맵, 노브 신호, LED 체인 |
| 보드 세부 | [board/BOARD_SAYO_3X3_RGB.md](docs/board/BOARD_SAYO_3X3_RGB.md) | 9키 (CH32V203). 버튼 매핑, 48핀 칩 핀맵, LED, 부팅, 확인 결과 |
| 보드 세부 | [board/BOARD_SAYO_2X4_RGB.md](docs/board/BOARD_SAYO_2X4_RGB.md) | 8키 (CH32V203). 버튼 매핑, 48핀 칩 핀맵, LED, 부팅, 확인 결과 |
| 보드 세부 | [board/BOARD_SAYO_2X6_RGB.md](docs/board/BOARD_SAYO_2X6_RGB.md) | SayoDevice 12키(2×6, CH32V203). 핀 확인 끝, 본 펌웨어 확인 중(키 입력·GUI 설정 확인 전) |
| 보드 세부 | [board/BOARD_SAYO_2X3B_RGB.md](docs/board/BOARD_SAYO_2X3B_RGB.md) | 6키(2×3) 블루투스(CH573F): 핀·부트로더·본 펌웨어(USB 유선 + 블루투스 슬롯 3개) |
| 보드 세부 (준비 중) | [board/BOARD_DONGLE_CH582.md](docs/board/BOARD_DONGLE_CH582.md) | SAYO_2B3용 USB 동글(CH582F): BLE → USB HID, 짝짓기(재꽂기), 장입 순서 |
| 보드 세부 (준비 중) | [board/BOARD_KEY12_JUZHEN_V01.md](docs/board/BOARD_KEY12_JUZHEN_V01.md) | JUZH_3B4 12키 + 노브 2 무선. 칩 JieLi AC6321A(식별 기록, 체크리스트, 핀 표, SDK·장입 조사), 공장 펌웨어 지워도 됨 |
| 칩 | [CHIPS.md](docs/CHIPS.md) | 칩 특성 표(코어, 클럭, Flash·부트로더·앱 영역, RAM, 설정 저장, 핀·GPIO, USB, 전압)와 펌웨어 사용량 |
| 설계 | [BOARD_INFO.md](docs/BOARD_INFO.md) | 보드 정보(HELLO), 보드 목록, 칩 표 설계 |
| 설계 | [BOOTLOADER_CH32V203.md](docs/BOOTLOADER_CH32V203.md) | CH32V203 자체 HID 부트로더: 플래시 배치, 시작 순서, 명령 |
| 설계 | [BOOTLOADER_CH573.md](docs/BOOTLOADER_CH573.md) | CH573(SAYO_2B3) 자체 HID 부트로더: 같은 명령, 플래시 배치, 설치·업데이트, 코드 10 해결, 진단 빌드 |
| 옛 문서 | [old/PORT_CH32V203.md](docs/old/PORT_CH32V203.md) | CH32V203 이식 계획·기록 (끝남) |
| 옛 문서 | [old/FIRMWARE_SIZE.md](docs/old/FIRMWARE_SIZE.md) | CH552 펌웨어 크기 줄이기 제안과 결과 (끝난 분석) |
| 옛 문서 | [old/PLAN.md](docs/old/PLAN.md) | 초기 계획, 하드웨어 조사 기록 (역사) |
| 안내 | [PINMAP.md](docs/PINMAP.md) | 옛 핀 배치 문서 → 보드 문서로 안내 |

**그 밖의 폴더**

| 경로 | 내용 |
|---|---|
| [firmware/macro_keyboard/](firmware/macro_keyboard/) | 본 펌웨어 (빌드, 업로드, 동작 테스트 방법 포함) |
| [gui/](gui/) | PySide6 설정 프로그램. `core/`(장치 논리, Qt 없음), `ui/`(창·위젯) |
| [tests/gui/](tests/gui/) | GUI pytest 테스트 (`uv run pytest`) |
| [tests/host/](tests/host/) | 본 펌웨어의 기능 코드(`src/core`)를 PC(gcc)에서 검사 |
| [tests/hw/mk6k1n/test_pinmap/](tests/hw/mk6k1n/test_pinmap/) | MK6K1NL(옛 이름 MK6K1N) 키·노브 핀 확인용 테스트 펌웨어. **새 장치를 구하면 먼저 이걸로 점검** |
| [tests/hw/mk6k1nl/test_mk6k1nl/](tests/hw/mk6k1nl/test_mk6k1nl/) | MK6K1NL(키마다 LED) 하드웨어 확인용 테스트 펌웨어: LED 체인 순서와 키 핀 |
| [tests/hw/ch32v203/test_ch32v203/](tests/hw/ch32v203/test_ch32v203/) | CH32V203 보드(8키, 9키, 12키) 하드웨어 확인: GPIO 감시, LED 핀 탐색 |
| [tests/hw/ch573/test_ch573/](tests/hw/ch573/test_ch573/) | CH573 보드(SAYO_2B3) 하드웨어 확인: 키·LED 핀, 전압(ADC) |
| [tests/hw/ac6321a/test_ac6321a/](tests/hw/ac6321a/test_ac6321a/) | AC6321A 보드(JUZH_3B4) 하드웨어 확인, **미검증 초안**(장입 뒤 USB·BLE 안 잡힘, 보류) |
| [tests/hw/ch582_dongle/](tests/hw/ch582_dongle/) | CH582 동글 핀 시험: 쓰는 USB 포트, 32 kHz 크리스털 |
| [firmware/bootloader_ch32v203/](firmware/bootloader_ch32v203/) | CH32V203 자체 HID 부트로더 ([BOOTLOADER_CH32V203.md](docs/BOOTLOADER_CH32V203.md)) |
| [firmware/bootloader_ch573/](firmware/bootloader_ch573/) | CH573 자체 HID 부트로더 ([BOOTLOADER_CH573.md](docs/BOOTLOADER_CH573.md)) |
| [firmware/dongle_ch582/](firmware/dongle_ch582/) | CH582 블루투스 동글 펌웨어 (빌드·PC 검사·장입 방법 포함) |
| [firmware/jl_usbkey_ch32v203/](firmware/jl_usbkey_ch32v203/) | JieLi USB_KEY 어댑터(CH32V203): JUZH_3B4를 ROM 다운로드 모드(UBOOT)로 넣음. **보류**(`03 EF EF`로 진입돼 불필요), 빌드만 |
| [firmware/jl_usbkey_bluepill/](firmware/jl_usbkey_bluepill/) | JieLi USB_KEY 송신기(Blue Pill): 멈춘 JUZH_3B4를 UBOOT로 넣는 복구용. **보류**, 빌드만(실물 미시험) |
| [tools/](tools/) | 개발용 스크립트 (아래 표) |

| tools/ 파일 | 용도 |
|---|---|
| `flash.ps1` | 부트로더 대기 후 자동 업로드. `-Hex`: CH552, `-Board sayo_3x3`/`sayo_2x4`/`sayo_2x6`/`sayo_2b3`: 자체 부트로더로 장입, `-Full`: 처음 설치(BOOT 브리지, wchisp로 부트로더만 → 진입 키로 앱) |
| `usb_monitor.ps1` | USB 장치 감지 기록 |
| `build_fw.ps1` | 펌웨어 빌드, `-Board`로 보드 선택, 빌드 일자 기록 |
| `build_gui.ps1` | GUI exe 빌드, 빌드 일자 기록 |
| `capture_screens.py` | 문서용 GUI 화면 캡처 |
| `draw_pinmap.py` | 문서용 보드별 핀 그림 |
| `check_device.py` | 장치 점검: HELLO 보드를 `boards.py`와 비교, 설정 쓰기(`--write`)·확인(`--verify`)·복원(`--restore`) |
| `gen_docs.py` | 문서의 생성 구역(`<!-- gen:이름 -->`)을 코드에서 채움, `--check`로 검사 |
| `repo_facts.py` | 저장소 사실 읽기(보드 파일, 버전, 플래시 배치, Makefile 값). `gen_docs.py`와 검사(pytest)가 함께 씀 |

## 빠른 시작

- 사용 방법: [사용 설명서(docs/MANUAL.md)](docs/MANUAL.md)
- 아래는 개발용 빌드·실행 방법

### 펌웨어 빌드

- 환경: Arduino IDE + CH55xDuino 0.0.26
- 보드 설정, Windows 빌드 오류 패치: [tests/hw/mk6k1n/test_pinmap/README.md](tests/hw/mk6k1n/test_pinmap/README.md)
- 빌드 일자를 넣으려면 스크립트로 빌드 (버전은 `firmware/macro_keyboard/src/config.h`)

```powershell
powershell -ExecutionPolicy Bypass -File tools\build_fw.ps1
```

- 결과 (`firmware\macro_keyboard\build\`)
  - `macro_keyboard-MK6K1NL.hex`: 보드 이름이 붙은 파일, GUI가 먼저 고름(기본 보드 MK6K1NL, `-Board mk6k1nl`과 같음)
  - `macro_keyboard.ino.hex`
- CH32V203 보드: `-Board sayo_3x3`(9키), `-Board sayo_2x4`(8키), `-Board sayo_2x6`(12키) → 앱 `.bin` + 부트로더 + 전체 이미지 ([BOOTLOADER_CH32V203.md](docs/BOOTLOADER_CH32V203.md) 빌드)
- CH573 보드(SAYO_2B3): `-Board sayo_2b3` → 앱 `.bin` + 부트로더 + 첫 설치 이미지(`Makefile.ch573 full`, [펌웨어 README](firmware/macro_keyboard/README.md#ch573-빌드-sayo_2b3))
- 동글(CH582F): `firmware\dongle_ch582`에서 `mingw32-make` ([동글 README](firmware/dongle_ch582/README.md))
- 보드별 파일 이름: [BOARDS.md](docs/BOARDS.md)

### 펌웨어 업로드

- 보드 공통 절차: [사용 설명서 8장](docs/MANUAL.md#8-펌웨어-업데이트). 아래는 CH552 보드 스크립트 예

1. 스크립트 실행

   ```powershell
   powershell -ExecutionPolicy Bypass -File tools\flash.ps1 -Hex <빌드한 .hex 파일>
   ```

2. 키 D를 누른 채 키보드 연결

### GUI 실행

- 설치 방법: [gui/README.md](gui/README.md)

```powershell
uv run python -m gui --mock
```

### GUI exe 빌드

- 빌드 일자가 exe에 기록됨, 버전은 `gui/core/version.py`

```powershell
powershell -ExecutionPolicy Bypass -File tools\build_gui.ps1
```

## 라이선스 참고

- `tests/hw/mk6k1n/test_pinmap/src/userUsbHidKeyboard/`의 USB 코드: [CH55xDuino](https://github.com/DeqingSun/ch55xduino) HidKeyboard 예제에서 가져옴 (LGPL-2.1)
