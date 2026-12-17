import csv
import glob
import os
import time
import can
import cantools
from validator import MultiSignalValidator
from ecu_simulator import WheelSpeedECU, SteeringAngleECU
from fault_injector import FaultInjector

SIM_DURATION = 6.0


def find_dbc_file() -> str:
    dbc_files = glob.glob(os.path.join("dbc", "*.dbc"))
    if not dbc_files:
        raise FileNotFoundError("dbc/ 폴더 안에 .dbc 파일이 없습니다.")
    return dbc_files[0]


def save_html_report(records: list, total: int, passes: int, fails: int, filename: str = "test_report_step7.html"):
    rows_html = []
    for r in records:
        is_fail = r["Verdict"] != "PASS"
        style = 'style="background-color:#ffe6e6; font-weight:bold; color:#b30000;"' if is_fail else ""
        rows_html.append(
            f"<tr {style}>"
            f"<td>{r['Time(s)']}</td><td>{r['Message']}</td><td>{r['CAN_ID']}</td>"
            f"<td><code>{r['Raw_Hex']}</code></td><td>{r['Signal_Summary']}</td><td>{r['Verdict']}</td>"
            f"</tr>"
        )

    html = f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="UTF-8"><title>7단계 다중 신호 정합성 리포트</title>
<style>
  body {{ font-family: 'Malgun Gothic', sans-serif; margin: 30px; background: #f8f9fa; }}
  .summary {{ display: flex; gap: 20px; margin-bottom: 24px; }}
  .card {{ background: white; padding: 16px 24px; border-radius: 8px; box-shadow: 0 2px 6px rgba(0,0,0,0.08); }}
  table {{ width: 100%; border-collapse: collapse; background: white; font-size: 13px; }}
  th, td {{ border: 1px solid #dee2e6; padding: 8px 12px; text-align: center; }}
  th {{ background: #212529; color: white; position: sticky; top: 0; }}
</style></head><body>
  <h2>[7단계] 다중 제어기(WHL_SPD11 + SAS11) 물리 정합성 검증 리포트</h2>
  <div class="summary">
    <div class="card"><h3>총 수신 프레임</h3><p>{total} 개</p></div>
    <div class="card"><h3>정상 통과 (PASS)</h3><p style="color:#198754;">{passes} 개</p></div>
    <div class="card"><h3>고장 검출 (FAIL)</h3><p style="color:#dc3545;">{fails} 개</p></div>
  </div>
  <table><thead><tr><th>시간(s)</th><th>메시지</th><th>CAN ID</th><th>Raw Hex</th><th>핵심 신호 요약</th><th>판정 결과</th></tr></thead>
  <tbody>{''.join(rows_html)}</tbody></table>
</body></html>"""
    with open(filename, "w", encoding="utf-8") as f:
        f.write(html)


def run_step7():
    dbc_path = find_dbc_file()
    db = cantools.database.load_file(dbc_path)
    validator = MultiSignalValidator(db)

    monitor_bus = can.interface.Bus(interface="virtual", channel="vcan_dut")
    injector = FaultInjector(dbc_path, in_channel="vcan_raw", out_channel="vcan_dut")
    whl_ecu = WheelSpeedECU(dbc_path, channel="vcan_raw", duration=SIM_DURATION)
    sas_ecu = SteeringAngleECU(dbc_path, channel="vcan_raw", duration=SIM_DURATION)

    injector.start()
    time.sleep(0.05)
    whl_ecu.start()
    sas_ecu.start()

    print("=" * 95)
    print(" [7단계] 다중 제어기(WHL_SPD11 + SAS11) 물리 정합성 SIL 테스트벤치 가동")
    print("=" * 95)

    records = []
    start_time = time.perf_counter()

    try:
        while True:
            elapsed = time.perf_counter() - start_time
            if elapsed > SIM_DURATION + 0.3 and not whl_ecu.is_alive() and not sas_ecu.is_alive():
                break

            rx_msg = monitor_bus.recv(timeout=0.05)
            if rx_msg is None:
                continue

            now = time.perf_counter()
            rel_time = now - start_time
            raw_bytes = bytes(rx_msg.data)
            raw_hex = " ".join(f"{b:02X}" for b in raw_bytes)
            msg_name = db.get_message_by_frame_id(rx_msg.arbitration_id).name
            decoded = db.decode_message(rx_msg.arbitration_id, raw_bytes)

            if msg_name == "WHL_SPD11":
                summary = f"FL={decoded['WHL_SPD_FL']:.1f}, FR={decoded['WHL_SPD_FR']:.1f} km/h"
            else:
                summary = f"Angle={decoded['SAS_Angle']:.1f} Deg"

            verdict = validator.validate(rx_msg.arbitration_id, raw_bytes, timestamp=now)
            records.append({
                "Time(s)": f"{rel_time:.4f}",
                "Message": msg_name,
                "CAN_ID": hex(rx_msg.arbitration_id),
                "Raw_Hex": raw_hex,
                "Signal_Summary": summary,
                "Verdict": verdict,
            })

            if verdict != "PASS":
                print(f"[!] {rel_time:6.3f}s | {msg_name:<9} | {verdict}")
    finally:
        injector.running = False
        whl_ecu.running = False
        sas_ecu.running = False
        monitor_bus.shutdown()

    total = len(records)
    fails = sum(1 for r in records if r["Verdict"] != "PASS")
    passes = total - fails

    with open("test_report_step7.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["Time(s)", "Message", "CAN_ID", "Raw_Hex", "Signal_Summary", "Verdict"])
        writer.writeheader()
        writer.writerows(records)

    save_html_report(records, total, passes, fails)

    print("-" * 95)
    print(f" 검증 완료 | 총 프레임: {total}개 | PASS: {passes}개 | FAIL 검출: {fails}개")
    print(" 저장 완료 | test_report_step7.csv & test_report_step7.html")
    print("=" * 95)


if __name__ == "__main__":
    run_step7()