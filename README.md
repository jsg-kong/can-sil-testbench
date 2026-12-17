# Python 기반 가상 CAN 통신 SIL 테스트벤치 및 다중 제어기 정합성 검증

단일 CAN 신호의 무결성 검증(1\~5단계)에서 출발해, **바퀴 속도 제어기(`WHL_SPD11`)와 조향각 제어기(`SAS11`)를 동시에 시뮬레이션하고 물리적 모순(Cross-Signal Plausibility)까지 자동 검출하는 SIL 테스트벤치(6\~7단계)** 프로젝트입니다.

---

## 1. 프로젝트 개요

* **목적:** 실제 차량/하드웨어 없이 Python 가상 CAN 버스 환경에서 ECU 통신 이상 및 다중 제어기 간 물리적 모순을 재현·검증하고, CSV/HTML 리포트를 자동 생성
* **사용 기술:** `Python`, `python-can`, `cantools`, `pytest`
* **대상 메시지 (C-CAN DBC 포맷 기준):**
  * `WHL_SPD11` (`0x386`, 8 bytes): 4륜 바퀴 속도, AliveCounter, Checksum
  * `SAS11` (`0x2B0`, 5 bytes): 조향각(`SAS_Angle`), 조향 속도, 상태값, MsgCount, CheckSum

> ※ 외부에서 참조한 `.dbc` 파일은 공개 범위 및 저작권을 고려해 저장소에서 제외했습니다.

---

## 2. 최종 아키텍처 및 검증 의의

```text
ecu_simulator.py (WHL_SPD11 + SAS11 송신)
       │
       ▼ [vcan_raw]
fault_injector.py (물리적 모순 고장 주입)
       │
       ▼ [vcan_dut]
validator.py (REQ-01 ~ REQ-06 통합 검증)
       │
       ▼
test_report_step7.csv / test_report_step7.html
```



---

## 3. 폴더 구성

```text
.
├── can-verification/              # [1-5단계] DBC 파싱, 인코딩/디코딩, 단일 신호 검증 및 로그 분석
│   ├── inspect_dbc.py             # [2단계] 오픈소스 DBC 파일 로드 및 전체 통신 구조 이해
│   ├── bus_trace_demo.py          # [3단계] 전체 통신 구조 이해
│   ├── step3_decode_encode.py     # [3-1단계] 통신 흐름 시각화(ODS12, ODS13, WHL_SPD11) 및 다중 메시지 주기/우선순위 확인
│   ├── step4_encode_decode.py     # [4단계] 정상 CAN 데이터 생성 및 Python 디코딩 실습
│   ├── test_step5_1.py            # [5-1단계] 단일 프레임(Out of Range, Checksum Error) 단위 테스트
│   ├── test_step5_2.py            # [5-2단계] 연속 프레임(Counter Error, Timeout) 단위 테스트
│   ├── validator.py               # [5단계] REQ-01~04 단일 신호 검증 로직
│   ├── generate_drive_log.py      # 주행 로그 생성 스크립트
│   ├── analyze_can_log.py         # 주행 로그 분석 및 리포트 추출
│   ├── drive_trace.log            # 주행 로그 데이터
│   └── defect_report.csv          # 로그 분석 결함 리포트
│
└── SIL_test/                      # [6-7단계] 가상 CAN SIL 테스트벤치 및 다중 제어기 교차 검증
    ├── ecu_simulator.py           # WheelSpeedECU + SteeringAngleECU 가상 주행 시뮬레이터
    ├── fault_injector.py          # 중간 검문소(고장 주입기)
    ├── validator.py               # REQ-01~06 통합 검증 엔진
    ├── run_testbench.py           # 테스트 실행 및 리포트 생성
    ├── test_report.csv / .html    # 6단계 단일 신호 SIL 검증 리포트
    └── test_report_step7.csv / .html  # 7단계 다중 제어기 교차 검증 리포트
```

---

## 4. 검증 요구사항 (REQ-01 ~ REQ-06)

### 전제조건 (Assumptions)
- **주행 물리 한계 (5-6단계, `REQ-01`):** 일반 승용차 바퀴 속도는 급가속 슬립을 감안해도 `300.0 km/h`를 넘지 않는 것으로 가정
- **센서 고장 코드 (5-6단계, `REQ-01`):** AUTOSAR SNA 규칙을 준용해 14비트 최댓값 `0x3FFF`(`511.97 km/h`)는 센서 합선/고장으로 간주
- **전송 주기 및 타임아웃 (5-6단계, `REQ-04`):** C-CAN 섀시 제어 메시지(`WHL_SPD11`)의 정상 주기를 `20ms`로 두고, 그 3배인 `60ms`를 타임아웃 허용 한계로 설정
- **초기 기준 프레임 예외 (5-6단계, `REQ-03`, `REQ-04`):** 모니터링 시작 직후 수신되는 첫 번째 정상 프레임은 비교할 이전 이력이 없으므로 카운터·타임아웃 검사의 기준점으로 사용
- **고속 급조향 물리 한계 (7단계, `REQ-05`):** 고속 주행(`60 km/h` 이상) 중 단일 주기(`20ms`) 내에 조향각이 `15°`를 초과해 급변하는 것은 실제 주행에서 불가능한 센서 이상/데이터 변조로 간주
- **직진 시 좌우 휠 속도 정합성 (7단계, `REQ-06`):** 조향각이 `±5°` 이내인 직진 주행에서는 노면 슬립 등을 감안해도 전륜 좌우(`FL-FR`) 속도 편차가 `15 km/h`를 초과할 수 없는 것으로 가정

| ID | 검증 항목 | 검증 기준 (불합격 조건) | 관련 TC |
| :--- | :--- | :--- | :--- |
| **REQ-01** | 신호 범위 및 에러 코드 | `WHL_SPD11` 4바퀴 속도 `0.0 ~ 300.0 km/h` 초과 또는 센서 고장 코드 `0x3FFF`(511.97 km/h) 수신 시 `FAIL` | `TC1`, `TC2`, `TC3` |
| **REQ-02** | 데이터 무결성 (체크섬) | 수신 체크섬(`LSB + MSB×4`)과 재계산 값(`Nibble Sum % 16`, 체크섬 비트 마스킹) 불일치 시 `FAIL` | `TC1`, `TC4` |
| **REQ-03** | 순서 연속성 (카운터) | `AliveCounter`가 직전 정상 값 대비 `+1` 증가(`15 → 0` 순환 포함)하지 않고 정체(Freeze)·누락(Jump) 시 `FAIL` | `TC5`, `TC6`, `TC7`, `TC8` |
| **REQ-04** | 주기 지연 / 타임아웃 | 정상 주기(`20ms`)의 3배인 허용 한계 `60ms` 초과 수신 또는 통신 두절 시 `FAIL` | `TC5`, `TC9` |
| **REQ-05** | 고속 급조향 정합성 | 차속 `60km/h` 이상에서 `20ms` 내 조향각 변화량 `> 15°` 검출 시 `FAIL` | `TC11` |
| **REQ-06** | 직진 중 좌우 편차 | 조향각 `±5°` 이내 직진 중 `FL-FR` 속도 차 `> 15km/h` 검출 시 `FAIL` | `TC12` |

### 5단계 단위 테스트 고장 시나리오 (`can-verification/test_step5_1.py`, `test_step5_2.py`)
단일 프레임(`REQ-01`, `REQ-02`)과 연속 프레임(`REQ-03`, `REQ-04`)으로 나누어 `pytest` 기반 단위 검증을 수행했습니다.
- **`TC1` (정상 기준):** 4바퀴 `60.0 km/h`, 체크섬 `12` → `PASS`
- **`TC2` (에러 코드 주입):** FL 바퀴에 센서 고장 코드 `0x3FFF`(511.97 km/h) 주입 → `FAIL (Out of Range)`
- **`TC3` (물리 한계 초과):** `WHL_SPD_RR = 305.0 km/h` 주입 (300 km/h 초과) → `FAIL (Out of Range)`
- **`TC4` (배선 노이즈 1비트 변조):** 첫 바이트 `80 -> 81` 변조(Bit Flip) → `FAIL (Checksum Error)`
- **`TC5` (정상 연속 수신):** `20ms` 주기로 `Counter 0 -> 1 -> 2` 순차 수신 → `PASS`
- **`TC6` (카운터 정체/Freeze):** ECU 멈춤을 가정해 `Counter 2 -> 2` 동일 값 재수신 → `FAIL (Counter Error)`
- **`TC7` (프레임 유실/Jump):** 중간 패킷 누락으로 `Counter 0 -> 2` 건너뜀 → `FAIL (Counter Error)`
- **`TC8` (경계값 순환/Rollover):** 최댓값 `15 -> 0` 정상 순환 확인 → `PASS`
- **`TC9` (주기 지연/Timeout):** 허용 한계(`60ms`)를 초과한 `80ms` 지연 수신 → `FAIL (Timeout)`

### 6단계 실시간 SIL 고장 주입 시나리오 (`SIL_test/fault_injector.py`)
6.0초 가상 주행(가속-정속-감속) 중 `vcan_raw -> vcan_dut` 구간에서 지정된 4개 시간대에 고장을 주입했습니다.
- **`1.50 - 1.53초` (속도 조작):** `WHL_SPD_FL` 속도만 `350.0 km/h`로 변조(체크섬 정상 재계산) → `Out of Range` 검출
- **`2.50 - 2.53초` (노이즈 주입):** 첫 바이트 하위 1비트 반전(`^= 0x01`) → `Checksum Error` 검출
- **`3.50 - 3.62초` (패킷 폐기):** `0.12초` 동안 패킷 드롭 → `Timeout` 및 `Counter Jump` 동시 유발
- **`4.80 - 4.86초` (과거 데이터 재전송):** 직전 정상 프레임 재전송 → `Counter Freeze` 검출

> **6단계 트러블슈팅:** 고장 프레임(`FAIL`) 발생 시 `last_counter`를 갱신하지 않아 직후 정상 프레임에서 연쇄 오탐(`1.478s`, `2.490s`)이 발생하던 문제를 확인했습니다. 판정 전에 `last_timestamp`와 `last_counter`를 먼저 최신화하도록 수정해, 불량 프레임이 다음 정상 프레임 판정에 영향을 주지 않도록 격리했습니다.

### 7단계 주요 고장 주입 시나리오 (`fault_injector.py`)
체크섬과 카운터는 **정상으로 유지**해 단일 신호 검증(`REQ-01~04`)을 통과시키면서, 두 제어기 간의 물리적 모순만 주입하여 교차 검증 로직을 검증합니다.
- **`TC11` (2.20초 부근, 고속 급조향):** 100km/h 정속 주행 중 `SAS11` 조향각을 `60.0°`로 1프레임 급변
- **`TC12` (3.50초 부근, 직진 편차):** 조향각 `0.0°` 상태에서 `WHL_SPD11` FR 바퀴 속도를 FL보다 30km/h 낮게 조작

---

## 5. 실행 방법 (`SIL_test`)

```bash
cd SIL_test
python run_testbench.py
```
실행 완료 후 동일 폴더에 `test_report_step7.csv` 및 `test_report_step7.html`이 생성됩니다.

---

## 6. 검증 결과 리포트(결과 사진 일부 첨부)
[6단계]
<img width="1196" height="300" alt="image" src="https://github.com/user-attachments/assets/7f9925a7-8843-4bf8-a0c2-2e2aaff376d1" />
<img width="1196" height="300" alt="image" src="https://github.com/user-attachments/assets/17aa2910-f2de-4d72-8376-d36a06eb49ab" />
<img width="1195" height="256" alt="image" src="https://github.com/user-attachments/assets/10ea1ae4-2eaa-4b88-adf0-428ef932f122" />
<img width="1190" height="388" alt="image" src="https://github.com/user-attachments/assets/7176503e-5dd8-46ad-ba66-e9f1bf4bcb42" />

[7단계]
<img width="1198" height="482" alt="image" src="https://github.com/user-attachments/assets/960a3de8-6b7c-4c1d-83f5-e23d799d1178" />
<img width="1192" height="325" alt="image" src="https://github.com/user-attachments/assets/9479167d-dc12-4330-9e39-9147d9386138" />




