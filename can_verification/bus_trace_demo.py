import time
import can
import cantools

# 1. DBC 설계도 불러오기
db = cantools.database.load_file("dbc/hyundai_2015_ccan.dbc")

# 2. 가상 CAN 버스에 송신 ECU(tx_bus)와 모니터링 계측기(rx_bus)를 각각 연결
tx_bus = can.interface.Bus(interface="virtual", channel="vcan0")
rx_bus = can.interface.Bus(interface="virtual", channel="vcan0")

print(f"로드된 DBC 메시지 총 개수: {len(db.messages)}개")
print("-" * 75)
print(f"{'시간(s)':<10} | {'CAN ID':<8} | {'메시지 이름':<15} | {'전송 데이터 (8 Bytes Hex)'}")
print("-" * 75)

# 서로 다른 주기를 가진 3가지 메시지 준비 (엔진/차량 메시지 2개 + 휠속도 WHL_SPD11)
msg_1 = db.messages[0]
msg_2 = db.messages[1]
msg_wheel = db.get_message_by_name("WHL_SPD11")

start_time = time.time()

try:
    for tick in range(10):
        # [10ms 주기] 첫 번째 메시지 전송
        raw_1 = bytes([0x10, 0x20, tick, 0x00, 0x00, 0x00, 0x00, 0x00])
        tx_bus.send(can.Message(arbitration_id=msg_1.frame_id, data=raw_1, is_extended_id=False))

        # [20ms 주기] 짝수 틱마다 두 번째 메시지 및 휠 속도(WHL_SPD11) 전송
        if tick % 2 == 0:
            raw_2 = bytes([0x05, 0x00, 0x12, 0x34, 0x00, 0x00, 0x00, tick])
            tx_bus.send(can.Message(arbitration_id=msg_2.frame_id, data=raw_2, is_extended_id=False))

            wheel_data = msg_wheel.encode({
                "WHL_SPD_FL": 60.0,
                "WHL_SPD_FR": 60.0,
                "WHL_SPD_RL": 60.0,
                "WHL_SPD_RR": 60.0,
                "WHL_SPD_AliveCounter_LSB": (tick // 2) & 0x03,
                "WHL_SPD_AliveCounter_MSB": ((tick // 2) >> 2) & 0x03,
                "WHL_SPD_Checksum_LSB": 0,
                "WHL_SPD_Checksum_MSB": 0,
            })
            tx_bus.send(can.Message(arbitration_id=msg_wheel.frame_id, data=wheel_data, is_extended_id=False))

        # 모니터링 계측기(rx_bus)가 버스 선에 올라온 모든 메시지를 실시간으로 읽어서 출력
        while True:
            rx_msg = rx_bus.recv(timeout=0.001)
            if rx_msg is None:
                break

            try:
                msg_name = db.get_message_by_frame_id(rx_msg.arbitration_id).name
            except KeyError:
                msg_name = "UNKNOWN"

            hex_str = " ".join(f"{b:02X}" for b in rx_msg.data)
            elapsed = time.time() - start_time
            print(f"{elapsed:<10.4f} | 0x{rx_msg.arbitration_id:<6X} | {msg_name:<15} | {hex_str}")

        time.sleep(0.01)  # 10ms 대기

finally:
    tx_bus.shutdown()
    rx_bus.shutdown()