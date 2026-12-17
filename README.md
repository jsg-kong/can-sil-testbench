# 🚗 Python 기반 가상 CAN 통신 SIL 테스트벤치 및 다중 제어기 정합성 검증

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

## 2. 아키텍처 및 검증 의의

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
├── can-verification/                        # [1단계] 프로젝트 폴더 및 Python 환경 세팅 
│   ├── inspect_dbc.py                       # [2단계] 오픈소스 DBC 파일 다운로드 및 전체 통신 구조 이해 
│   ├── bus_trace_demo.py                    #[3단계] 전체 통신 구조 이해
│   ├── step3_decode_encode.py               # [3-1단계] 통신 흐름 시각화(ODS12,ODS13,WHL_SPD11) / 다중 메세지 주기 확인(ID가 작으면 우선순위가 높은것을 보기 위함)
│   ├── step4_encode_decode.py               #[4단계] 정상 CAN 데이터 생성 및 Python 디코딩 실습
│   ├── test_step5_1.py / test_step5_2.py    #[5-1단계] 검증 요구사항 작성 + 고장 주입(Out of range, Checksum Error) 및 자동 판정 구현
│   ├── validator.py                         #[5-2단계] 검증 요구사항 작성 + 고장 주입(Counter Error, Time Out) 및 자동 판정 구현
│   ├── generate_drive_log.py
│   ├── analyze_can_log.py
│   ├── drive_trace.log
│   └── defect_report.csv
│
└── SIL_test/                  # 6~7단계: 가상 CAN SIL 테스트벤치 & 다중 제어기 교차 검증
    ├── ecu_simulator.py       # WheelSpeedECU + SteeringAngleECU 가상 주행 시뮬레이터
    ├── fault_injector.py      # 중간 검문소(고장 주입기)
    ├── validator.py           # REQ-01~06 통합 검증 엔진
    ├── run_testbench.py       # 테스트 실행 및 리포트 생성
    ├── test_report.csv / test_report.html
    └── test_report_step7.csv / test_report_step7.html
```

---

## 4. 검증 요구사항 (REQ-01 ~ REQ-06)

| ID | 검증 항목 | 검증 기준 (불합격 조건) | 관련 TC |
| :--- | :--- | :--- | :--- |
| **REQ-01** | 신호 범위 및 에러 코드 | `WHL_SPD11` 4바퀴 속도 `0.0 ~ 300.0 km/h` 초과 또는 센서 고장 코드 `0x3FFF`(511.97 km/h) 수신 시 `FAIL` | `TC1`, `TC2`, `TC3` |
| **REQ-02** | 데이터 무결성 (체크섬) | 수신 체크섬(`LSB + MSB×4`)과 재계산 값(`Nibble Sum % 16`, 체크섬 비트 마스킹) 불일치 시 `FAIL` | `TC1`, `TC4` |
| **REQ-03** | 순서 연속성 (카운터) | `AliveCounter`가 직전 정상 값 대비 `+1` 증가(`15 → 0` 순환 포함)하지 않고 정체(Freeze)·누락(Jump) 시 `FAIL` | `TC5`, `TC6`, `TC7`, `TC8` |
| **REQ-04** | 주기 지연 / 타임아웃 | 정상 주기(`20ms`)의 3배인 허용 한계 `60ms` 초과 수신 또는 통신 두절 시 `FAIL` | `TC5`, `TC9` |
| **REQ-05** | 고속 급조향 정합성 | 차속 `60km/h` 이상에서 `20ms` 내 조향각 변화량 `> 15°` 검출 시 `FAIL` | `TC11` |
| **REQ-06** | 직진 중 좌우 편차 | 조향각 `±5°` 이내 직진 중 `FL-FR` 속도 차 `> 15km/h` 검출 시 `FAIL` | `TC12` |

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

## 6. 검증 결과 리포트
<img width="1823" height="351" alt="image" src="https://github.com/user-attachments/assets/57844f1e-b233-4205-baf6-b0e2a1b247b8" />
<img width="1824" height="637" alt="image" src="https://github.com/user-attachments/assets/dd9a5971-96f2-47ea-8305-0643a3a44bc4" />

[test_report.csv](https://github.com/user-attachments/files/36491047/test_report.csv)
[test_report.html](https://github.com/user-attachments/files/36491050/test_report.html)
[test_report_step7.html](https://github.com/user-attachments/files/36491053/test_report_step7.html)
[test_report_step7.csv](https://github.com/user-attachments/files/36491051/test_report_step7.csv)



