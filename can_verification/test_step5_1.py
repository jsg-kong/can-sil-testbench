import cantools
from validator import calc_whl_spd_checksum, validate_whl_spd11

db = cantools.database.load_file("dbc/hyundai_2015_ccan.dbc")
msg_def = db.get_message_by_name("WHL_SPD11")


def test_tc1_normal_baseline():
    raw_bytes = bytes.fromhex("80 07 80 07 80 07 80 C7")
    result = validate_whl_spd11(db, raw_bytes)
    print(f"\n  ▶ [TC1] 입력: 80 07... -> 심판 판정: {result}")
    assert result == "PASS"


def test_tc2_sensor_short_error_code():
    raw_bytes = bytes.fromhex("FF 3F 80 07 80 47 80 C7")
    result = validate_whl_spd11(db, raw_bytes)
    print(f"\n  ▶ [TC2] 입력: FF 3F... -> 심판 판정: {result}")
    assert result.startswith("FAIL (Out of Range")


def test_tc3_physical_limit_exceeded():
    signals = {
        "WHL_SPD_FL": 60.0, "WHL_SPD_FR": 60.0, "WHL_SPD_RL": 60.0, "WHL_SPD_RR": 305.0,
        "WHL_SPD_AliveCounter_LSB": 0, "WHL_SPD_AliveCounter_MSB": 0,
        "WHL_SPD_Checksum_LSB": 0, "WHL_SPD_Checksum_MSB": 0,
    }
    temp_bytes = msg_def.encode(signals)
    checksum = calc_whl_spd_checksum(temp_bytes)
    signals["WHL_SPD_Checksum_LSB"] = checksum & 0x03
    signals["WHL_SPD_Checksum_MSB"] = (checksum >> 2) & 0x03
    fault_bytes = msg_def.encode(signals)

    result = validate_whl_spd11(db, fault_bytes)
    print(f"\n  ▶ [TC3] 입력: RR=305km/h -> 심판 판정: {result}")
    assert result.startswith("FAIL (Out of Range")


def test_tc4_checksum_bit_flip_error():
    raw_bytes = bytes.fromhex("81 07 80 07 80 07 80 C7")
    result = validate_whl_spd11(db, raw_bytes)
    print(f"\n  ▶ [TC4] 입력: 81 07... -> 심판 판정: {result}")
    assert result.startswith("FAIL (Checksum Error")