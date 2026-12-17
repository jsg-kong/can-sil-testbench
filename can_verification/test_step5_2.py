import cantools
from validator import WhlSpdValidator, calc_whl_spd_checksum

db = cantools.database.load_file("dbc/hyundai_2015_ccan.dbc")
msg_def = db.get_message_by_name("WHL_SPD11")


def make_valid_packet(speed: float, counter: int) -> bytes:
    """테스트용 정상 체크섬이 계산된 패킷 생성 도우미"""
    signals = {
        "WHL_SPD_FL": speed, "WHL_SPD_FR": speed,
        "WHL_SPD_RL": speed, "WHL_SPD_RR": speed,
        "WHL_SPD_AliveCounter_LSB": counter & 0x03,
        "WHL_SPD_AliveCounter_MSB": (counter >> 2) & 0x03,
        "WHL_SPD_Checksum_LSB": 0, "WHL_SPD_Checksum_MSB": 0,
    }
    temp = msg_def.encode(signals)
    cs = calc_whl_spd_checksum(temp)
    signals["WHL_SPD_Checksum_LSB"] = cs & 0x03
    signals["WHL_SPD_Checksum_MSB"] = (cs >> 2) & 0x03
    return msg_def.encode(signals)


def test_tc5_normal_sequence():
    """[TC5] 20ms 주기로 Counter 0 -> 1 -> 2 정상 연속 수신 확인"""
    v = WhlSpdValidator(db)
    results = [
        v.validate(make_valid_packet(60.0, 0), timestamp=0.000),
        v.validate(make_valid_packet(61.0, 1), timestamp=0.020),
        v.validate(make_valid_packet(62.0, 2), timestamp=0.040),
    ]
    print(f"\n  ▶ [TC5] 정상 연속(0→1→2): {results}")
    assert results == ["PASS", "PASS", "PASS"]


def test_tc6_counter_freeze_error():
    """[TC6] 정상 주행(0→1→2) 중 ECU 멈춤으로 Counter=2 반복(Freeze) 검출"""
    v = WhlSpdValidator(db)
    v.validate(make_valid_packet(60.0, 0), timestamp=0.000)
    v.validate(make_valid_packet(61.0, 1), timestamp=0.020)
    v.validate(make_valid_packet(62.0, 2), timestamp=0.040)

    # 60ms 시점에 ECU가 멈춰서 직전 패킷(Counter=2)이 그대로 재전송됨
    result = v.validate(make_valid_packet(62.0, 2), timestamp=0.060)
    print(f"\n  ▶ [TC6] 카운터 멈춤(2→2): {result}")
    assert result.startswith("FAIL (Counter Error")


def test_tc7_counter_jump_loss_error():
    """[TC7] 중간 프레임 유실로 Counter 0 -> 2 점프 검출"""
    v = WhlSpdValidator(db)
    v.validate(make_valid_packet(60.0, 0), timestamp=0.000)

    # Counter=1 패킷이 유실되고 20ms 뒤 Counter=2가 도착
    result = v.validate(make_valid_packet(62.0, 2), timestamp=0.020)
    print(f"\n  ▶ [TC7] 프레임 유실(0→2): {result}")
    assert result.startswith("FAIL (Counter Error")


def test_tc8_counter_rollover_boundary():
    """[TC8] 경계값 순환(Counter 15 -> 0) 정상 통과 확인"""
    v = WhlSpdValidator(db)
    v.validate(make_valid_packet(60.0, 15), timestamp=0.000)
    result = v.validate(make_valid_packet(61.0, 0), timestamp=0.020)
    print(f"\n  ▶ [TC8] 경계 순환(15→0): {result}")
    assert result == "PASS"


def test_tc9_timeout_delay_error():
    """[TC9] 허용 한계(60ms)를 초과한 80ms 지연 수신 시 Timeout 검출"""
    v = WhlSpdValidator(db)
    v.validate(make_valid_packet(60.0, 0), timestamp=0.000)

    # 20ms가 아닌 80ms(0.080초) 뒤에 다음 패킷 도착
    result = v.validate(make_valid_packet(61.0, 1), timestamp=0.080)
    print(f"\n  ▶ [TC9] 주기 지연(80ms): {result}")
    assert result.startswith("FAIL (Timeout")