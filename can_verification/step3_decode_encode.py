import cantools

db = cantools.database.load_file("dbc/hyundai_2015_ccan.dbc")

# 1. ODS13, ODS12가 실제로 어떤 신호들을 담는 상자인지 DBC 설계도에서 확인
for msg_name in ["ODS13", "ODS12"]:
    msg = db.get_message_by_name(msg_name)
    print(f"\n=== [{msg.name}] (CAN ID: 0x{msg.frame_id:X}, 크기: {msg.length} Bytes) ===")
    for sig in msg.signals:
        print(f"  - {sig.name:<28} | 시작비트: {sig.start:>2}번 | 길이: {sig.length:>2}칸 | 배율: {sig.scale}")

# 2. 8바이트 16진수(Raw Hex)를 사람이 읽는 숫자로 자동 해독(Decode)하기
print("\n=== [WHL_SPD11 해독 테스트] ===")
sample_logs = [
    "80 07 80 07 80 07 80 07",  # AliveCounter = 0
    "80 47 80 07 80 07 80 07",  # AliveCounter = 1
    "80 07 80 47 80 07 80 07",  # AliveCounter = 4 (MSB로 자리 올림된 상태)
]

for hex_str in sample_logs:
    raw_bytes = bytes.fromhex(hex_str)
    decoded = db.decode_message("WHL_SPD11", raw_bytes)
    print(f"\n입력 16진수: [{hex_str}]")
    print(f"  -> 앞왼쪽 속도(FL): {decoded['WHL_SPD_FL']} km/h")
    print(f"  -> 카운터 LSB: {decoded['WHL_SPD_AliveCounter_LSB']} / MSB: {decoded['WHL_SPD_AliveCounter_MSB']}")