import random
import cantools
from validator import calc_whl_spd_checksum

db = cantools.database.load_file("dbc/hyundai_2015_ccan.dbc")
msg_def = db.get_message_by_name("WHL_SPD11")


def build_frame_hex(speed: float, counter: int, corrupt_cs=False) -> str:
    signals = {
        "WHL_SPD_FL": speed, "WHL_SPD_FR": speed,
        "WHL_SPD_RL": speed, "WHL_SPD_RR": speed,
        "WHL_SPD_AliveCounter_LSB": counter & 0x03,
        "WHL_SPD_AliveCounter_MSB": (counter >> 2) & 0x03,
        "WHL_SPD_Checksum_LSB": 0, "WHL_SPD_Checksum_MSB": 0,
    }
    temp = msg_def.encode(signals)
    cs = calc_whl_spd_checksum(temp)
    if corrupt_cs:
        cs = (cs + 5) % 16  # 의도적 체크섬 오류 주입
    signals["WHL_SPD_Checksum_LSB"] = cs & 0x03
    signals["WHL_SPD_Checksum_MSB"] = (cs >> 2) & 0x03
    return msg_def.encode(signals).hex().upper()


def generate_log(filename="drive_trace.log"):
    lines = []
    t = 0.000
    counter = 0

    for step in range(250):  # 약 5초 주행 시뮬레이션 (20ms * 250)
        # 1. 다른 제어기(엔진 0x316, 조향각 0x2B0) 노이즈 트래픽 섞기
        if step % 2 == 0:
            lines.append(f"({t + 0.003:.6f}) can0 316#0512800000000000\n")
        if step % 3 == 0:
            lines.append(f"({t + 0.007:.6f}) can0 2B0#1000000700\n")

        # 2. 주행 속도 프로파일 (가속 -> 정속 80km/h -> 감속)
        if step < 80:
            speed = step * 1.0          # 0 -> 80 km/h 가속
        elif step < 180:
            speed = 80.0 + random.uniform(-0.5, 0.5)  # 80 km/h 정속 주행
        else:
            speed = max(0.0, 80.0 - (step - 180) * 1.1)  # 감속

        # 3. 주행 중 돌발 고장 4건 은밀히 주입 (로그엔 표시 안 됨)
        if step == 45:
            # [고장 1] 통신 노이즈로 인한 체크섬 깨짐
            hex_data = build_frame_hex(speed, counter, corrupt_cs=True)
            lines.append(f"({t:.6f}) can0 386#{hex_data}\n")
        elif step == 110:
            # [고장 2] 휠 센서 단선 스파이크 (450 km/h)
            hex_data = build_frame_hex(450.0, counter)
            lines.append(f"({t:.6f}) can0 386#{hex_data}\n")
        elif step == 155:
            # [고장 3] 송신 ECU 멈춤 (직전 카운터 반복)
            frozen_counter = (counter - 1) % 16
            hex_data = build_frame_hex(speed, frozen_counter)
            lines.append(f"({t:.6f}) can0 386#{hex_data}\n")
            counter = frozen_counter  # 멈춘 상태 유지
        elif step == 205:
            # [고장 4] 버스 부하로 인한 95ms 지연 (Timeout)
            t += 0.075  # 기존 20ms + 추가 75ms = 95ms 지연
            hex_data = build_frame_hex(speed, counter)
            lines.append(f"({t:.6f}) can0 386#{hex_data}\n")
        else:
            # 정상 주행 패킷
            hex_data = build_frame_hex(speed, counter)
            lines.append(f"({t:.6f}) can0 386#{hex_data}\n")

        t += 0.020
        counter = (counter + 1) % 16

    with open(filename, "w", encoding="utf-8") as f:
        f.writelines(lines)
    print(f"생성 완료: {filename} (총 {len(lines)}줄의 CAN 로그)")


if __name__ == "__main__":
    generate_log()