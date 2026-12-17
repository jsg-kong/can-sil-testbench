import cantools

db = cantools.database.load_file("dbc/hyundai_2015_ccan.dbc")

# 1. 전체 113개 메시지 이름 한눈에 보기
print("=== 전체 메시지 목록 ===")
print([m.name for m in db.messages])
print("\n" + "=" * 65 + "\n")

# 2. 상세 구조를 보고 싶은 메시지 이름 지정 (여기를 고치면 됩니다!)
# 예: "WHL_SPD11"(바퀴속도), "SAS11"(조향각), "EMS11"(엔진), "SCC11"(스마트크루즈)
TARGET_MSG_NAME = "WHL_SPD11"

msg = db.get_message_by_name(TARGET_MSG_NAME)
print(f"메시지 이름: {msg.name} | ID: {hex(msg.frame_id)} ({msg.frame_id}) | 길이: {msg.length} Bytes")
print("-" * 65)

for sig in msg.signals:
    print(
        f"신호명: {sig.name:<22} | 시작비트: {sig.start:>2} | 길이: {sig.length:>2}bit | "
        f"범위: [{sig.minimum} ~ {sig.maximum}] {sig.unit}"
    )