import csv
import re
import cantools
from validator import WhlSpdValidator

LOG_PATTERN = re.compile(r"^\(([\d.]+)\)\s+(\S+)\s+([0-9A-Fa-f]+)#([0-9A-Fa-f]+)$")


def analyze_log(log_file="drive_trace.log", dbc_file="dbc/hyundai_2015_ccan.dbc", report_csv="defect_report.csv"):
    db = cantools.database.load_file(dbc_file)
    validator = WhlSpdValidator(db)

    total_lines = 0
    ignored_frames = 0
    target_frames = 0
    pass_count = 0
    defects = []

    with open(log_file, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue

            total_lines += 1
            match = LOG_PATTERN.match(line)
            if not match:
                continue

            timestamp = float(match.group(1))
            can_id_hex = match.group(3).upper()
            payload_hex = match.group(4).upper()

            # 1. 타 제어기 메시지 필터링 (0x386 WHL_SPD11만 선별)
            if can_id_hex != "386":
                ignored_frames += 1
                continue

            target_frames += 1
            raw_bytes = bytes.fromhex(payload_hex)

            # 2. 상태 추적형 통합 검증기(WhlSpdValidator)에 판정 의뢰
            result = validator.validate(raw_bytes, timestamp)

            if result == "PASS":
                pass_count += 1
            else:
                defects.append({
                    "Line": line_num,
                    "Timestamp(s)": f"{timestamp:.6f}",
                    "CAN_ID": f"0x{can_id_hex}",
                    "Raw_Hex": payload_hex,
                    "Defect_Detail": result,
                })

    # 3. 터미널 분석 요약 출력
    print("=" * 72)
    print(f" [CAN 블랙박스 로그 전수 분석 리포트] 대상 파일: {log_file}")
    print("=" * 72)
    print(f" - 전체 로그 라인 수        : {total_lines} 줄")
    print(f" - 타 제어기 필터링(제외)   : {ignored_frames} 프레임 (0x316, 0x2B0 등)")
    print(f" - 검증 대상(0x386) 프레임  : {target_frames} 프레임")
    print(f" - 정상 판정 (PASS)         : {pass_count} 프레임 ({(pass_count / target_frames * 100):.1f}%)")
    print(f" - 결함 검출 (FAIL)         : {len(defects)} 건")
    print("-" * 72)

    if defects:
        print(" [검출된 결함 상세 목록]")
        for idx, d in enumerate(defects, start=1):
            print(f"  {idx}. [Line {d['Line']:03d} | {d['Timestamp(s)']}s] {d['Raw_Hex']} -> {d['Defect_Detail']}")
    else:
        print(" 검출된 결함이 없습니다.")
    print("=" * 72)

    # 4. 포트폴리오용 CSV 리포트 자동 저장
    with open(report_csv, "w", newline="", encoding="utf-8-sig") as f:
        fieldnames = ["Line", "Timestamp(s)", "CAN_ID", "Raw_Hex", "Defect_Detail"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(defects)

    print(f" 상세 결함 리포트 저장 완료: {report_csv}\n")


if __name__ == "__main__":
    analyze_log()