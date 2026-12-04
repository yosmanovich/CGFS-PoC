"""Quick smoke test for profile and analyze intents."""
import requests
import time

CHAT_URL = "http://localhost:7071/api/chat"

def test_intent(label, message):
    print(f"\n{'='*60}")
    print(f"TEST: {label}")
    print(f"Message: {message}")
    print(f"{'='*60}")
    r = requests.post(CHAT_URL, json={"message": message, "conversationId": f"test-{label}"})
    op = r.json()
    op_id = op["operationId"]
    for _ in range(15):
        time.sleep(1)
        poll = requests.get(f"{CHAT_URL}/operations/{op_id}").json()
        if poll["status"] in ("completed", "failed"):
            print(f"Status: {poll['status']}")
            reply = poll.get("reply", "")
            print(f"Reply ({len(reply)} chars):")
            print(reply[:800])
            if poll.get("dashboard"):
                d = poll["dashboard"]
                print(f"\nDashboard: {d.get('rowCount', 0)} rows, {len(d.get('charts', []))} charts")
                if d.get("analysis"):
                    a = d["analysis"]
                    print(f"Analysis: outliers={a.get('outlierCount')}, anomalies={len(a.get('timeSeriesAnomalies', []))}")
            return
    print("TIMEOUT")

test_intent("profile", "Tell me about the voucher data we have")
test_intent("analyze", "Analyze the vouchers for outliers and anomalies")
test_intent("search", "Find vouchers for vendor Tech Solutions Inc over $10000")
