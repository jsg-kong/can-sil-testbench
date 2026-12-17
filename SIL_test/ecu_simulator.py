import time
import threading
import can
import cantools
from validator import calc_whl_spd_checksum


class WheelSpeedECU(threading.Thread):
    """20ms 주기로 정상 WHL_SPD11 프레임을 송신하는 가상 ECU"""

    def __init__(self, dbc_path: str, channel: str = "vcan_raw", duration: float = 6.0):
        super().__init__(daemon=True)
        self.db = cantools.database.load_file(dbc_path)
        self.msg_def = self.db.get_message_by_name("WHL_SPD11")
        self.bus = can.interface.Bus(interface="virtual", channel=channel)
        self.duration = duration
        self.running = False

    def _get_driving_speed(self, elapsed: float) -> float:
        if elapsed < 2.0:
            return 20.0 + (elapsed / 2.0) * 80.0
        elif elapsed < 4.5:
            return 100.0
        else:
            dec = ((elapsed - 4.5) / 1.5) * 100.0
            return max(0.0, 100.0 - dec)

    def _build_frame(self, speed: float, counter: int) -> bytes:
        signals = {
            "WHL_SPD_FL": speed, "WHL_SPD_FR": speed,
            "WHL_SPD_RL": speed, "WHL_SPD_RR": speed,
            "WHL_SPD_AliveCounter_LSB": counter & 0x03,
            "WHL_SPD_AliveCounter_MSB": (counter >> 2) & 0x03,
            "WHL_SPD_Checksum_LSB": 0, "WHL_SPD_Checksum_MSB": 0,
        }
        temp_bytes = self.msg_def.encode(signals)
        cs = calc_whl_spd_checksum(temp_bytes)
        signals["WHL_SPD_Checksum_LSB"] = cs & 0x03
        signals["WHL_SPD_Checksum_MSB"] = (cs >> 2) & 0x03
        return self.msg_def.encode(signals)

    def run(self):
        self.running = True
        start_time = time.perf_counter()
        counter = 0
        try:
            while self.running:
                elapsed = time.perf_counter() - start_time
                if elapsed > self.duration:
                    break
                payload = self._build_frame(self._get_driving_speed(elapsed), counter)
                self.bus.send(can.Message(arbitration_id=self.msg_def.frame_id, data=payload, is_extended_id=False))
                counter = (counter + 1) % 16
                time.sleep(0.020)
        finally:
            self.running = False
            self.bus.shutdown()


class SteeringAngleECU(threading.Thread):
    """20ms 주기로 정상 SAS11(조향각) 프레임을 송신하는 가상 MDPS 제어기"""

    def __init__(self, dbc_path: str, channel: str = "vcan_raw", duration: float = 6.0):
        super().__init__(daemon=True)
        self.db = cantools.database.load_file(dbc_path)
        self.msg_def = self.db.get_message_by_name("SAS11")
        self.bus = can.interface.Bus(interface="virtual", channel=channel)
        self.duration = duration
        self.running = False

    def _get_steering_angle(self, elapsed: float) -> float:
        if elapsed < 4.5:
            return 0.0  # 0~4.5초: 직진 주행
        else:
            return ((elapsed - 4.5) / 1.5) * 20.0  # 4.5~6초: 완만한 좌선회 (0° -> 20°)

    def run(self):
        self.running = True
        start_time = time.perf_counter()
        counter = 0
        try:
            while self.running:
                elapsed = time.perf_counter() - start_time
                if elapsed > self.duration:
                    break
                angle = self._get_steering_angle(elapsed)
                payload = self.msg_def.encode({
                    "SAS_Angle": angle,
                    "SAS_Speed": 0.0,
                    "SAS_Stat": 0,
                    "MsgCount": counter,
                    "CheckSum": 0,
                })
                self.bus.send(can.Message(arbitration_id=self.msg_def.frame_id, data=payload, is_extended_id=False))
                counter = (counter + 1) % 16
                time.sleep(0.020)
        finally:
            self.running = False
            self.bus.shutdown()