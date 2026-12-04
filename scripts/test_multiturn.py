"""Test the exact 4-turn multi-turn scenario the user described."""
import requests
import time
import json

CHAT_URL = "http://localhost:7071/api/chat"
CONVERSATION_ID = "test-multiturn-scenario"


def send_and_wait(message: str, turn: int) -> dict:
    print(f"\n{'='*70}")
    print(f"TURN {turn}: {message}")
    print(f"{'='*70}")
    r = requests.post(CHAT_URL, json={"message": message, "conversationId": CONVERSATION_ID})
    op = r.json()
    op_id = op["operationId"]
    for _ in range(20):
        time.sleep(1)
        poll = requests.get(f"{CHAT_URL}/operations/{op_id}").json()
        if poll["status"] in ("completed", "failed"):
            print(f"Status: {poll['status']}")
            reply = poll.get("reply", "")
            # Show first 600 chars
            print(f"Reply preview ({len(reply)} chars):\n{reply[:600]}")
            return poll
    print("TIMEOUT")
    return {}


# Turn 1: Initial search with date range + amount
result1 = send_and_wait(
    "Show me all vouchers between 2025-10-01 and 2025-12-31 over $10000",
    turn=1
)
count1 = result1.get("toolResultCount", 0)
print(f"\n>>> Turn 1 returned {count1} results")

# Turn 2: Follow-up refinement — add disbursing office filter
result2 = send_and_wait(
    "Can you see if any of those originated from disbursing office Charleston",
    turn=2
)
count2 = result2.get("toolResultCount", 0)
print(f"\n>>> Turn 2 returned {count2} results (should be <= {count1})")

# Turn 3: Drill down to a specific voucher
result3 = send_and_wait(
    "Give me all of the details on voucher V2026-001349",
    turn=3
)
count3 = result3.get("toolResultCount", 0)
print(f"\n>>> Turn 3 returned {count3} results (should be exactly 1)")

# Turn 4: Context break — completely new date range
result4 = send_and_wait(
    "Can you give me the vouchers between 2026-01-01 and 2026-02-15",
    turn=4
)
count4 = result4.get("toolResultCount", 0)
print(f"\n>>> Turn 4 returned {count4} results (should be a fresh search, NOT filtered by Charleston)")

# Verify Turn 4 is actually fresh (check the reply for applied filters)
reply4 = result4.get("reply", "")
has_charleston = "Charleston" in reply4 or "charleston" in reply4
has_disbursing = "disbursingOffice" in reply4
print(f"\n>>> Turn 4 leaked Charleston? {'YES - BUG!' if has_charleston else 'NO - CORRECT'}")
print(f">>> Turn 4 leaked disbursingOffice? {'YES - BUG!' if has_disbursing else 'NO - CORRECT'}")

print(f"\n{'='*70}")
print("MULTI-TURN TEST COMPLETE")
print(f"{'='*70}")
