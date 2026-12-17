import cantools

# 단일 신호 기준 (REQ-01 ~ 04)
MAX_VALID_SPEED = 300.0
TIMEOUT_LIMIT_SEC = 0.060

# 다중 신호 교차 검증 기준 (REQ-05 ~ 06)
HIGH_SPEED_THRESHOLD = 60.0      # 고속 주행 기준 (km/h)
MAX_STEER_STEP_DEG = 15.0        # 20ms(1주기)당 최대 허용 조향각 변화량 (Deg)
STRAIGHT_ANGLE_LIMIT_DEG = 5.0   # 직진 주행 판정 범위 (-5° ~ +5°)
MAX_WHEEL_DIFF_KMH = 15.0        # 직진 시 허용 최대 좌우 바퀴 속도 편차 (km/h)


def calc_whl_spd_checksum(raw_bytes: bytes) -> int:
    nibble_sum = 0
    for b in raw_bytes:
        nibble_sum += (b >> 4) + (b & 0x0F)
    return nibble_sum % 16


class MultiSignalValidator:
    """WHL_SPD11 + SAS11 단일 무결성 및 물리적 정합성(Cross-Signal) 통합 검증기"""

    def __init__(self, db: cantools.database.Database):
        self.db = db
        # WHL_SPD11 상태 기억
        self.last_whl_counter = None
        self.last_whl_timestamp = None
        self.latest_fl = None
        self.latest_fr = None

        # SAS11 상태 기억
        self.last_sas_angle = None
        self.latest_sas_angle = None

    def validate(self, arbitration_id: int, raw_bytes: bytes, timestamp: float) -> str:
        msg_def = self.db.get_message_by_frame_id(arbitration_id)

        if msg_def.name == "WHL_SPD11":
            return self._validate_whl_spd(raw_bytes, timestamp)
        elif msg_def.name == "SAS11":
            return self._validate_sas(raw_bytes)
        return "PASS"

    def _validate_whl_spd(self, raw_bytes: bytes, timestamp: float) -> str:
        decoded = self.db.decode_message("WHL_SPD11", raw_bytes)
        rx_counter = int(decoded["WHL_SPD_AliveCounter_LSB"]) + (int(decoded["WHL_SPD_AliveCounter_MSB"]) * 4)

        prev_timestamp = self.last_whl_timestamp
        prev_counter = self.last_whl_counter

        # 6단계 수정 사항 유지: 불합격하더라도 수신 상태는 먼저 최신화
        self.last_whl_timestamp = timestamp
        self.last_whl_counter = rx_counter
        self.latest_fl = decoded["WHL_SPD_FL"]
        self.latest_fr = decoded["WHL_SPD_FR"]

        # [REQ-04] 타임아웃
        if prev_timestamp is not None:
            dt = timestamp - prev_timestamp
            if dt > TIMEOUT_LIMIT_SEC:
                return f"FAIL (Timeout: 지연={dt*1000:.1f}ms / 한계={TIMEOUT_LIMIT_SEC*1000:.0f}ms)"

        # [REQ-02] 체크섬
        masked_bytes = bytearray(raw_bytes)
        masked_bytes[5] &= 0x3F
        masked_bytes[7] &= 0x3F
        calc_cs = calc_whl_spd_checksum(bytes(masked_bytes))
        rx_cs = int(decoded["WHL_SPD_Checksum_LSB"]) + (int(decoded["WHL_SPD_Checksum_MSB"]) * 4)
        if rx_cs != calc_cs:
            return f"FAIL (Checksum Error: 수신={rx_cs}, 계산={calc_cs})"

        # [REQ-01] 4바퀴 속도 범위
        for sig in ["WHL_SPD_FL", "WHL_SPD_FR", "WHL_SPD_RL", "WHL_SPD_RR"]:
            spd = decoded[sig]
            if not (0.0 <= spd <= MAX_VALID_SPEED):
                return f"FAIL (Out of Range: {sig}={spd:.2f} km/h)"

        # [REQ-03] 카운터 연속성
        if prev_counter is not None:
            expected = (prev_counter + 1) % 16
            if rx_counter != expected:
                return f"FAIL (Counter Error: 이전={prev_counter} -> 기대={expected}, 실제={rx_counter})"

        # [REQ-06] 직진 주행 시 좌우 앞바퀴 속도 편차 (두 메시지 모두 1회 이상 수신된 후 검사)
        if self.latest_sas_angle is not None:
            if abs(self.latest_sas_angle) <= STRAIGHT_ANGLE_LIMIT_DEG:
                diff = abs(self.latest_fl - self.latest_fr)
                if diff > MAX_WHEEL_DIFF_KMH:
                    return f"FAIL (Wheel Diff Error: 조향={self.latest_sas_angle:.1f}°, FL={self.latest_fl:.1f}, FR={self.latest_fr:.1f}, 편차={diff:.1f}km/h)"

        return "PASS"

    def _validate_sas(self, raw_bytes: bytes) -> str:
        decoded = self.db.decode_message("SAS11", raw_bytes)
        angle = decoded["SAS_Angle"]

        prev_angle = self.last_sas_angle
        self.last_sas_angle = angle
        self.latest_sas_angle = angle

        # [REQ-05] 고속 주행 중 급조향 변화량 검사
        if prev_angle is not None and self.latest_fl is not None and self.latest_fr is not None:
            avg_speed = (self.latest_fl + self.latest_fr) / 2.0
            delta_angle = abs(angle - prev_angle)
            if avg_speed >= HIGH_SPEED_THRESHOLD and delta_angle > MAX_STEER_STEP_DEG:
                return f"FAIL (Plausibility Error: 차속={avg_speed:.1f}km/h, 조향변화={prev_angle:.1f}°->{angle:.1f}° (Δ{delta_angle:.1f}°))"

        return "PASS"