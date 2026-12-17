import cantools

MAX_VALID_SPEED = 300.0  # 일반 승용차 바퀴 물리 한계 가정치 (km/h)
CYCLE_TIME_SEC = 0.020    # 정상 전송 주기 20ms
TIMEOUT_LIMIT_SEC = 0.060 # 타임아웃 허용 한계 60ms (정상 주기의 3배)


def calc_whl_spd_checksum(raw_bytes: bytes) -> int:
    nibble_sum = 0
    for b in raw_bytes:
        nibble_sum += (b >> 4) + (b & 0x0F)
    return nibble_sum % 16


def validate_whl_spd11(db: cantools.database.Database, raw_bytes: bytes) -> str:
    # 1. 체크섬 재계산
    masked_bytes = bytearray(raw_bytes)
    masked_bytes[5] &= 0x3F
    masked_bytes[7] &= 0x3F
    calc_checksum = calc_whl_spd_checksum(bytes(masked_bytes))

    # 2. 디코딩 및 체크섬 조립
    decoded = db.decode_message("WHL_SPD11", raw_bytes) #속도 계산식(도구 활용)
    rx_checksum = int(decoded["WHL_SPD_Checksum_LSB"]) + (int(decoded["WHL_SPD_Checksum_MSB"]) * 4) #쳌섬 계산(MSB*4 +LSB)

    # 3. [REQ-02] 체크섬 검증 -> 불일치 시 구체적 수치까지 반환
    if rx_checksum != calc_checksum:
        return f"FAIL (Checksum Error: 수신={rx_checksum}, 계산={calc_checksum})"

    # 4. [REQ-01] 4바퀴 속도 범위 검증 -> 초과한 바퀴 이름과 속도까지 반환
    wheel_signals = ["WHL_SPD_FL", "WHL_SPD_FR", "WHL_SPD_RL", "WHL_SPD_RR"]
    for sig in wheel_signals:
        speed = decoded[sig]
        if not (0.0 <= speed <= MAX_VALID_SPEED):
            return f"FAIL (Out of Range: {sig}={speed:.2f} km/h > {MAX_VALID_SPEED} km/h)"

    return "PASS"


class WhlSpdValidator:
    """[5-2단계 & 6단계용] 이전 상태(Counter, Timestamp)를 기억하는 통합 검증기"""

    def __init__(self, db: cantools.database.Database):
        self.db = db
        self.last_counter = None    # 직전 프레임의 AliveCounter 기억
        self.last_timestamp = None  # 직전 프레임의 수신 시각(초) 기억

    def validate(self, raw_bytes: bytes, timestamp: float) -> str:
        # 1. [REQ-04] 타임아웃 검사 (첫 프레임이 아닐 때만 직전 시각과 비교)
        if self.last_timestamp is not None:
            dt = timestamp - self.last_timestamp
            if dt > TIMEOUT_LIMIT_SEC:
                self.last_timestamp = timestamp
                return f"FAIL (Timeout: 지연={dt*1000:.1f}ms > 한계={TIMEOUT_LIMIT_SEC*1000:.0f}ms)"

        # 2. [REQ-02] 체크섬 재계산 및 검증
        masked_bytes = bytearray(raw_bytes)
        masked_bytes[5] &= 0x3F
        masked_bytes[7] &= 0x3F
        calc_checksum = calc_whl_spd_checksum(bytes(masked_bytes))

        decoded = self.db.decode_message("WHL_SPD11", raw_bytes) #속도 계산식(도구 활용)
        rx_checksum = int(decoded["WHL_SPD_Checksum_LSB"]) + (int(decoded["WHL_SPD_Checksum_MSB"]) * 4) #쳌섬 계산(MSB*4 +LSB)

        if rx_checksum != calc_checksum:
            self.last_timestamp = timestamp
            return f"FAIL (Checksum Error: 수신={rx_checksum}, 계산={calc_checksum})"

        # 3. [REQ-01] 4바퀴 속도 범위 검증
        wheel_signals = ["WHL_SPD_FL", "WHL_SPD_FR", "WHL_SPD_RL", "WHL_SPD_RR"]
        for sig in wheel_signals:
            speed = decoded[sig]
            if not (0.0 <= speed <= MAX_VALID_SPEED):
                self.last_timestamp = timestamp
                return f"FAIL (Out of Range: {sig}={speed:.2f} km/h > {MAX_VALID_SPEED} km/h)"

        # 4. [REQ-03] 카운터 연속성 검사 (첫 프레임이 아닐 때만 직전 카운터와 비교)
        rx_counter = int(decoded["WHL_SPD_AliveCounter_LSB"]) + (int(decoded["WHL_SPD_AliveCounter_MSB"]) * 4)
        if self.last_counter is not None:
            expected_counter = (self.last_counter + 1) % 16
            if rx_counter != expected_counter:
                prev_counter = self.last_counter
                self.last_counter = rx_counter
                self.last_timestamp = timestamp
                return f"FAIL (Counter Error: 이전={prev_counter} -> 기대={expected_counter}, 실제={rx_counter})"

        # 모든 검사 통과 시 현재 상태를 기억해 둠
        self.last_counter = rx_counter
        self.last_timestamp = timestamp
        return "PASS"