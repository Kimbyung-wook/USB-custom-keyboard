# 잠금 상태도

- 패턴 암호 잠금의 상태와 LED, 동작 규칙(모든 보드)
- 사용 방법: [MANUAL 4장](MANUAL.md#4-패턴-암호-잠금). 확인 절차: [펌웨어 README](../firmware/macro_keyboard/README.md#잠금)
- 요구사항: [REQUIREMENTS LOCK](REQUIREMENTS.md#lock-잠금패턴-암호), [LED](REQUIREMENTS.md#led)

## 상태도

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

## 상태별 LED

| 상태 | LED |
|---|---|
| 잠김 (전원 인가 직후 포함) | 꺼짐, 약 3초마다 빨강 짧게(0.1초) 깜빡임 |
| 해제 입력 중 / 재잠금 입력 중 | 빨강 solid |
| 차단 (해제 실패 5회) | 빨강 계속 깜빡임 (약 0.5초 간격) |
| 풀림 | 파랑 solid |
| 풀림에서 키를 누름 | 누르는 동안 초록, 떼면 바로 파랑 (짧게 눌러도 최소 0.2초, 노브 회전은 0.2초). 긴 문자열은 뗀 뒤에도 파랑인 채 계속 입력. 키마다 LED인 보드는 누른 키만 초록, 나머지는 꺼짐(노브는 모두 초록) |
| 설정 저장 완료 | 흰색 0.3초 |
| 부트로더 진입 | 보라 (보드마다 다름: [MANUAL 8장](MANUAL.md#8-펌웨어-업데이트)) |

## 동작 규칙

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
  - 키는 누를 때 입력(암호가 있어도, [REQ-KEY-05](REQUIREMENTS.md#key-입력)). 풀린 상태에서 2초 눌러 다시 잠그면 그 키가 한 번 입력됨 ([MANUAL 10장](MANUAL.md#10-노브-없는-보드에서-다른-점))
- 꽂는 순간 진입 키(키 D / 9키 키 7 / 8키 키 5 / 12키 키 7, SAYO_2B3은 키 4를 누른 채 SW1 켜기)를 누르고 있으면 부트로더로 들어가므로, 2초 누르기는 꽂은 뒤에 함

## 이력

- v1.1: 잠긴 동안 키 입력을 바로 패턴으로 받음, 다시 잠그기 없음
- v1.2: 지금 상태도의 기본 동작. v1.3.1: 노브 3초 → 2초. v1.4: 자동 잠금. v1.6: 패턴 2~8단계
- 2026-11-07: 노브 없는 보드는 키를 누를 때 입력(전에는 뗄 때)
- 2026-11-07: 초록 = 키를 누르는 동안(전에는 출력하는 동안)
- 2026-11-07: 누르는 동안 나머지 LED 꺼짐(전에는 파랑)
- 2026-12-06: README "잠금 상태도" 절을 이 문서로 옮김(README 개편)
