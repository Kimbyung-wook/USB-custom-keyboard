# 실기 확인 기록

- 실제 보드에서 확인한 결과를 모은 곳. [REQUIREMENTS.md](REQUIREMENTS.md) 상태 칸의 "확인"·"기판 확인됨"은 이 기록이 근거
- 형식·대조 규칙: [DOC_SYNC.md 5절](DOC_SYNC.md#5-형식). REQ×보드 표는 [REQUIREMENTS "실기 확인 현황"](REQUIREMENTS.md#실기-확인-현황)(생성)
- 행은 고치지 않고 더함. 같은 REQ·보드를 다시 보면 새 행
- 2026-12-04 처음 만들 때 REQUIREMENTS 상태 칸·이력과 보드 문서 "확인 결과" 표에서 옮김. 날짜를 모르는 것은 `이전`

## 기록

| 날짜 | 보드 | REQ | 범위 | 결과 | 근거 |
|---|---|---|---|---|---|
| 이전 | SAYO_3X3 | REQ-KEY-01, REQ-KEY-05 | 키를 누를 때 문자열 입력(패턴 암호가 있어도) | 통과 | REQUIREMENTS 상태(2026-11-07 결정 뒤 확인), [MANUAL 10장](MANUAL.md#10-노브-없는-보드에서-다른-점) |
| 이전 | SAYO_2X4 | REQ-KEY-05 | 키를 누를 때 입력 | 통과 | REQUIREMENTS 상태(2026-11-07 결정 뒤 확인) |
| 2026-10-25 | MK6K1NL | REQ-BOARD-01 | 키·노브·LED 핀 식별(test_pinmap) 뒤 본 펌웨어 동작 | 통과 | UID `7de20fbd`, [BOARD_MK6K1NL 7절](board/BOARD_MK6K1NL.md#7-확인-결과) |
| 2026-10-30 | MK6K1NL | REQ-KEY-09 | KVM 전환(USB 버스 리셋) 뒤 입력이 멈추지 않음 | 통과 | 옛 이름 MK6K1N, 펌웨어 v1.4.1, [old/PLAN 13단계](old/PLAN.md#13단계-kvm-전환-뒤-입력-멈춤) (UID 기록 없음) |
| 2026-11-05 | SAYO_3X3 | REQ-BOARD-01 | 키 9개·LED 핀 식별(test_ch32v203) 뒤 본 펌웨어 이식 | 통과 | [BOARD_SAYO_3X3_RGB 7절](board/BOARD_SAYO_3X3_RGB.md#7-확인-결과) |
| 2026-11-07 | SAYO_3X3 | REQ-BOOT-01, REQ-BOOT-02 | 자체 부트로더 설치, 키 7 진입, GUI 장입, 장입 중 뽑기 복구 | 통과 | [BOARD_SAYO_3X3_RGB 7절](board/BOARD_SAYO_3X3_RGB.md#7-확인-결과) |
| 2026-11-07 | SAYO_3X3 | REQ-BOOT-05 | 1.7.0 `-Full` 뒤 설정(슬롯 9개) 유지. 패턴 유지는 기록 없음 | 부분 | `check_device` v1.7.0, BOARD_SAYO_3X3_RGB 7절 |
| 2026-11-07 | SAYO_2X4 | REQ-BOARD-01, REQ-BOARD-02, REQ-KEY-01 | 키 8개 핀 식별, 키 입력 1~8, 1.7.0 HID 장입·`check_device` | 통과 | [BOARD_SAYO_2X4_RGB 7절](board/BOARD_SAYO_2X4_RGB.md#7-확인-결과) |
| 2026-11-07 | SAYO_2X4 | REQ-BOOT-01, REQ-BOOT-02 | 자체 부트로더 설치, 키 5 진입, HID 장입 | 통과 | BOARD_SAYO_2X4_RGB 7절 |
| 2026-11-07 | SAYO_2X4 | REQ-BOOT-05 | 1.7.0 장입 뒤 설정(슬롯 8개) 유지. 패턴 유지는 기록 없음 | 부분 | `check_device` v1.7.0, BOARD_SAYO_2X4_RGB 7절 |
| 2026-11-08 | SAYO_3X3 | REQ-BOARD-02 | USB로 HID 장입(별칭 부트로더 → 새 이름 앱), `check_device` 설정 9슬롯 유지 | 통과 | UID `CD-AB-EE-F7-7D-BC-38-60`, 1.7.0, BOARD_SAYO_3X3_RGB 7절 |
| 2026-11-09 | MK6K1NL | REQ-BOARD-02, REQ-KEY-01, REQ-CFG-01 | USB로 1.7.0 장입, `check_device`(용량 128바이트, 슬롯 9), 저장한 문자열 입력 | 통과 | UID `9cb36ebf`, 1.7.0, 사용자, BOARD_MK6K1NL 7절 |
| 2026-11-10 | SAYO_3X3 | REQ-LED-04 | 꽂을 때 둘레를 흐르는 빛 | 통과 | 사용자 눈 확인, BOARD_SAYO_3X3_RGB 7절 |
| 2026-11-10 | SAYO_2X4 | REQ-LED-04 | 꽂을 때 둘레를 흐르는 빛 | 통과 | 사용자 눈 확인, BOARD_SAYO_2X4_RGB 7절 |
| 2026-11-13 | SAYO_2X6 | REQ-BOOT-01, REQ-BOOT-02 | 자체 부트로더 설치, 키 7 진입(보라 LED), HID 장입 | 통과 | UID `CD-AB-6B-22-66-BD-9E-8B`, [BOARD_SAYO_2X6_RGB 7절](board/BOARD_SAYO_2X6_RGB.md#7-확인-결과) |
| 2026-11-13 | SAYO_2X6 | REQ-LED-04 | 꽂을 때 빛 2개가 마주 보며 돔 | 통과 | 사용자 눈 확인, BOARD_SAYO_2X6_RGB 7절 |
| 2026-11-13 | SAYO_2B3 | REQ-BOARD-01 | 키 6개·LED 핀 식별(test_ch573) | 통과 | [BOARD_SAYO_2X3B_RGB 7절](board/BOARD_SAYO_2X3B_RGB.md#7-확인-결과) |
| 2026-11-13 | SAYO_2B3 | REQ-BOOT-01, REQ-BOOT-02 | 자체 부트로더 설치, 키 4 진입, `hidboot` info·flash·run | 통과 | BOARD_SAYO_2X3B_RGB 7절 |
| 2026-11-14 | SAYO_2B3 | REQ-KEY-01, REQ-BLE-02, REQ-BLE-03 | USB 유선·BLE 입력, 60초 광고 멈춤·키로 재시작, BLE 배터리 % | 통과 | BLE 1단계 판, 사용자, BOARD_SAYO_2X3B_RGB 7절 |
| 2026-11-16 | SAYO_2B3 | REQ-BLE-01, REQ-BLE-13 | PC·휴대폰 블루투스 입력, 유·무선 전환, 슬롯 1 PC·슬롯 2 휴대폰 재연결(전원 재시작 포함) | 통과 | 판 131,648 B, CRC32 3ACC4E29, 사용자 |
| 2026-11-16 | SAYO_2B3 | REQ-BLE-04 | 슬롯 1·2. 슬롯 3은 안 봄 | 부분 | 판 3ACC4E29, 사용자 |
| 2026-11-16 | SAYO_2B3 | REQ-BLE-08 | 슬롯 분리(슬롯 1에 휴대폰·슬롯 2에 PC 안 붙음). 재페어링 새 주소는 안 봄 | 부분 | 판 3ACC4E29, 사용자 |
| 2026-11-17 | SAYO_2B3 | REQ-LED-05, REQ-LED-06 | 슬롯 파랑(슬롯 1/2/3 = L8/L7/L6)·연결 표시 | 통과 | 판 3ACC4E29, 사용자 |
| 2026-11-17 | MK6K1NL | REQ-BOOT-01 | 키 D를 누른 채 꽂아 진입·장입 | 통과 | UID `7de20fbd`, 1.7.2, BOARD_MK6K1NL 7절 |
| 2026-11-17 | MK6K1NL | REQ-BOOT-04 | 잠금 풀고 GUI BOOT 명령으로 진입·장입 | 통과 | UID `7de20fbd`, 1.7.1 |
| 2026-11-17 | MK6K1NL | REQ-BOOT-05 | 1.7.1·1.7.2 장입 뒤 설정(슬롯 9개, 패턴 암호) 유지 | 통과 | UID `7de20fbd`, `check_device` |
| 2026-11-17 | MK6K1NL | REQ-LED-04 | 꽂을 때 둘레를 도는 빛 | 통과 | UID `7de20fbd`, 1.7.1, 사용자 |
| 2026-11-23 | MK6K1NL | REQ-BOARD-02 | 새 보드: 공장 펌웨어에서 D+–3.3V 저항 진입, USB로 1.7.2 장입, `check_device` 통과 | 통과 | UID `b8806ebf`, 사용자, BOARD_MK6K1NL 7절 |
| 2026-11-23 | SAYO_2X6 | REQ-BOARD-01, REQ-BOARD-02, REQ-KEY-01, REQ-CFG-02, REQ-CFG-03, REQ-GUI-03 | 키 12개 각 문자열 출력, GUI 저장·읽기·백업 | 통과 | UID `cdab6b22`, 1.7.3, 사용자 |
| 2026-11-23 | SAYO_2X6 | REQ-CFG-05, REQ-GUI-12, REQ-GUI-13 | 별명 9항목(표시, `*` 표기, 24바이트 제한, 키 출력 그대로, 다시 꽂기·다른 PC 유지, 잠긴 동안 숨김, 잠긴 채 저장 뒤 기본 이름, 공장 초기화, JSON) | 통과 | UID `cdab6b22`, 1.7.3, 사용자 |
| 2026-11-23 | SAYO_2X6 | REQ-LOCK-07, REQ-LOCK-09, REQ-GUI-02 | 잠긴 채 저장 뒤 새 패턴으로 풀기, 잠긴 동안 숨김 | 통과 | 별명 시험 6·7번, UID `cdab6b22` |
| 2026-11-23 | SAYO_2X6 | REQ-BOOT-05 | 1.7.3 장입 뒤 문자열(슬롯 12개) 유지. 패턴 유지는 안 봄 | 부분 | `check_device`(PM 확인) |
| 2026-11-23 | SAYO_2X6 | REQ-CFG-06 | 1.7.3 업데이트 뒤 기존 매크로 유지만. 3,584바이트 넘는 설정·옛 GUI 저장·옛 펌웨어 + 새 GUI는 안 봄 | 부분 | UID `cdab6b22`, 사용자 |
| 2026-11-24 | SAYO_3X3 | REQ-CFG-05, REQ-GUI-12, REQ-GUI-13 | 키 별명 기능 | 통과 | 1.7.3, 사용자 |
| 2026-12-08 | MK6K1NL | REQ-BOARD-02 | 뒷면 SW2 두 패드를 이은 채 전원을 넣으면 업데이트 모드(ROM 부트로더). 새 제품 처음 장입 때 쓰는 방법 | 통과 | 사용자, [BOARD_MK6K1NL 5절](board/BOARD_MK6K1NL.md#뒷면-sw2-자리) |
| 2026-12-08 | MK6K1NL | REQ-BOARD-02 | 새 보드에 USB로 1.7.3 장입·검증 성공, 진입 핀 P1.5 기록 | 통과 | 칩 ID `c0976ebf`, 부트로더 2.5.0, 사용자, [BOARD_MK6K1NL 5절](board/BOARD_MK6K1NL.md#5-부팅장입) |

## 이력

- 2026-12-04: 처음 만듦(REQUIREMENTS 상태 칸·이력, 보드 문서 확인 결과에서 옮김)
- 2026-12-04: REQ-KEY-09 MK6K1NL 행(old/PLAN 13단계)
- 2026-12-08: MK6K1NL 칩 ID c0976ebf 1.7.3 장입 행
- 2026-12-08: MK6K1NL SW2 업데이트 모드 진입 행
