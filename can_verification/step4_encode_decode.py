import time
import can
import cantools

# 1. DBC 로드 및 가상 CAN 버스 연결
db = cantools.database.load_file("dbc/hyundai_2015_ccan.dbc")
msg_def = db.get_message_by_name("WHL_SPD11")

tx_bus = can.interface.Bus(interface="virtual", channel="vcan0")
rx_bus = can.interface.Bus(interface="virtual", channel="vcan0")


def calc_whl_spd_checksum(raw_bytes: bytes) -> int:
    """
    WHL_SPD11 4비트 Checksum 계산 함수
    데이터의 각 바이트를 상위 4비트(High Nibble)와 하위 4비트(Low Nibble)로 나누어 모두 더한 뒤 16으로 나눈 나머지(0~15) 반환
    """
    nibble_sum = 0
    for b in raw_bytes:
        nibble_sum += (b >> 4) + (b & 0x0F)
    return nibble_sum % 16


print("=== [4단계] 정상 CAN 프레임 생성(Encode) -> 버스 전송 -> 해독(Decode) 실습 ===")
print("-" * 85)

try:
    # 0부터 5까지 총 6프레임 전송 (속도가 60.0 -> 65.0 km/h로 점진적 가속하는 시나리오)
    for step in range(6):
        current_speed = 60.0 + (step * 1.0)
        alive_counter = step % 16  # 0 ~ 15 순환

        # 1) Checksum 필드를 0으로 둔 임시 데이터로 1차 인코딩
        temp_signals = {
            "WHL_SPD_FL": current_speed,
            "WHL_SPD_FR": current_speed,
            "WHL_SPD_RL": current_speed,
            "WHL_SPD_RR": current_speed,
            "WHL_SPD_AliveCounter_LSB": alive_counter & 0x03,
            "WHL_SPD_AliveCounter_MSB": (alive_counter >> 2) & 0x03,
            "WHL_SPD_Checksum_LSB": 0,
            "WHL_SPD_Checksum_MSB": 0,
        }
        temp_bytes = msg_def.encode(temp_signals)

        # 2) 임시 바이트를 기반으로 정상 Checksum 계산 후 최종 인코딩(Encoding)
        checksum = calc_whl_spd_checksum(temp_bytes)
        temp_signals["WHL_SPD_Checksum_LSB"] = checksum & 0x03
        temp_signals["WHL_SPD_Checksum_MSB"] = (checksum >> 2) & 0x03

        encoded_data = msg_def.encode(temp_signals)

        # 3) 가상 CAN 버스로 송신 (TX)
        tx_msg = can.Message(
            arbitration_id=msg_def.frame_id,
            data=encoded_data,
            is_extended_id=False,
        )
        tx_bus.send(tx_msg)

        # 4) 수신 측(RX)에서 프레임 수신 후 DBC 기반 자동 디코딩 (Decoding)
        rx_msg = rx_bus.recv(timeout=0.1)
        decoded = db.decode_message(rx_msg.arbitration_id, rx_msg.data)

        # 쪼개진 LSB / MSB를 다시 하나의 4비트 숫자로 조립
        rx_counter = int(decoded["WHL_SPD_AliveCounter_LSB"]) | (int(decoded["WHL_SPD_AliveCounter_MSB"]) << 2)
        rx_checksum = int(decoded["WHL_SPD_Checksum_LSB"]) | (int(decoded["WHL_SPD_Checksum_MSB"]) << 2)
        raw_hex = " ".join(f"{b:02X}" for b in rx_msg.data)

        print(
            f"[Step {step}] Raw Hex: [{raw_hex}]  ==>  "
            f"FL: {decoded['WHL_SPD_FL']:5.1f} km/h | Counter: {rx_counter:2d} | Checksum: {rx_checksum:2d}"
        )
        time.sleep(0.02)  # 20ms 정상 주기 유지

finally:
    tx_bus.shutdown()
    rx_bus.shutdown()