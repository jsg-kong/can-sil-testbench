import time
import threading
import can
import cantools
from validator import calc_whl_spd_checksum


class FaultInjector(threading.Thread):
    def __init__(self, dbc_path: str, in_channel: str = "vcan_raw", out_channel: str = "vcan_dut"):
        super().__init__(daemon=True)
        self.db = cantools.database.load_file(dbc_path)
        self.whl_def = self.db.get_message_by_name("WHL_SPD11")
        self.sas_def = self.db.get_message_by_name("SAS11")
        self.rx_bus = can.interface.Bus(interface="virtual", channel=in_channel)
        self.tx_bus = can.interface.Bus(interface="virtual", channel=out_channel)
        self.running = False
        self.injected_flags = set()  # 각 고장을 딱 1프레임씩만 깔끔하게 주입하기 위한 플래그

    def _recalc_whl_checksum(self, decoded: dict) -> bytes:
        decoded["WHL_SPD_Checksum_LSB"] = 0
        decoded["WHL_SPD_Checksum_MSB"] = 0
        temp = self.whl_def.encode(decoded)
        cs = calc_whl_spd_checksum(temp)
        decoded["WHL_SPD_Checksum_LSB"] = cs & 0x03
        decoded["WHL_SPD_Checksum_MSB"] = (cs >> 2) & 0x03
        return self.whl_def.encode(decoded)

    def run(self):
        self.running = True
        start_time = time.perf_counter()

        try:
            while self.running:
                msg = self.rx_bus.recv(timeout=0.05)
                if msg is None:
                    continue

                elapsed = time.perf_counter() - start_time
                out_data = bytes(msg.data)
                msg_name = self.db.get_message_by_frame_id(msg.arbitration_id).name

                # [TC11 / REQ-05] 2.2초: 차속 100km/h 상태에서 조향각을 한 번에 60도로 급변 (1프레임)
                if msg_name == "SAS11" and elapsed >= 2.20 and "TC11" not in self.injected_flags:
                    decoded = self.db.decode_message("SAS11", out_data)
                    decoded["SAS_Angle"] = 60.0
                    out_data = self.sas_def.encode(decoded)
                    self.injected_flags.add("TC11")

                # [TC12 / REQ-06] 3.5초: 직진(0도) 상태에서 FR 바퀴만 70km/h로 낮춰 편차 30km/h 유발 (1프레임)
                elif msg_name == "WHL_SPD11" and elapsed >= 3.50 and "TC12" not in self.injected_flags:
                    decoded = self.db.decode_message("WHL_SPD11", out_data)
                    decoded["WHL_SPD_FR"] = max(0.0, decoded["WHL_SPD_FL"] - 30.0)
                    out_data = self._recalc_whl_checksum(decoded)
                    self.injected_flags.add("TC12")

                self.tx_bus.send(can.Message(arbitration_id=msg.arbitration_id, data=out_data, is_extended_id=False))
        finally:
            self.rx_bus.shutdown()
            self.tx_bus.shutdown()