"""Comprehensive prompt test battery for ai-demo MVP.

Tests: intent classification, filter extraction, multi-turn context, context breaks,
visualization, profile, analyze, and edge cases — all via the live chat API.
"""
import json
import time
import uuid
import requests

API = "http://localhost:7071/api/chat"
POLL_INTERVAL = 1.5
MAX_POLLS = 40


def send_and_wait(conversation_id: str, message: str) -> dict:
    """Send a message and poll until complete. Returns the full operation result."""
    resp = requests.post(API, json={"conversationId": conversation_id, "message": message}, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    op_id = data["operationId"]

    for _ in range(MAX_POLLS):
        poll = requests.get(f"{API}/operations/{op_id}", timeout=10)
        poll.raise_for_status()
        result = poll.json()
        if result["status"] in ("completed", "failed"):
            return result
        time.sleep(POLL_INTERVAL)
    return {"status": "timeout"}


def run_test(name: str, conversation_id: str, message: str, checks: dict) -> dict:
    """Run a single test and validate expectations."""
    start = time.time()
    result = send_and_wait(conversation_id, message)
    elapsed = time.time() - start
    status = result.get("status", "unknown")
    reply = result.get("reply", "")[:200]
    dashboard = result.get("dashboard")
    row_count = dashboard.get("rowCount", 0) if dashboard else 0
    has_charts = bool(dashboard.get("charts")) if dashboard else False
    tool_count = result.get("toolResultCount", 0)

    # Run checks
    passed = True
    failures = []

    if "status" in checks and status != checks["status"]:
        passed = False
        failures.append(f"status={status} expected={checks['status']}")

    if "min_rows" in checks and row_count < checks["min_rows"]:
        passed = False
        failures.append(f"rows={row_count} expected>={checks['min_rows']}")

    if "max_rows" in checks and row_count > checks["max_rows"]:
        passed = False
        failures.append(f"rows={row_count} expected<={checks['max_rows']}")

    if "has_dashboard" in checks and bool(dashboard) != checks["has_dashboard"]:
        passed = False
        failures.append(f"dashboard={'yes' if dashboard else 'no'} expected={'yes' if checks['has_dashboard'] else 'no'}")

    if "has_charts" in checks and has_charts != checks["has_charts"]:
        passed = False
        failures.append(f"charts={'yes' if has_charts else 'no'}")

    if "reply_contains" in checks:
        for phrase in checks["reply_contains"]:
            if phrase.lower() not in (result.get("reply") or "").lower():
                passed = False
                failures.append(f"missing '{phrase}' in reply")

    if "reply_not_contains" in checks:
        for phrase in checks["reply_not_contains"]:
            if phrase.lower() in (result.get("reply") or "").lower():
                passed = False
                failures.append(f"unexpected '{phrase}' in reply")

    if "has_profile" in checks and bool(result.get("profile")) != checks["has_profile"]:
        passed = False
        failures.append(f"profile={'yes' if result.get('profile') else 'no'}")

    verdict = "PASS" if passed else "FAIL"
    print(f"  [{verdict}] {name} ({elapsed:.1f}s, {row_count} rows)")
    if reply:
        print(f"         Reply: {reply}...")
    if failures:
        for f in failures:
            print(f"         ✗ {f}")
    return {"name": name, "passed": passed, "elapsed": elapsed, "status": status, "rows": row_count}


def main():
    results = []

    # ══════════════════════════════════════════════════════════════
    # SECTION 1: Single-turn intent tests
    # ══════════════════════════════════════════════════════════════
    print("\n═══ SECTION 1: Intent Classification ═══\n")

    # 1a. Profile
    cid = str(uuid.uuid4())
    results.append(run_test(
        "Profile: tell me about the dataset", cid,
        "Tell me about the dataset",
        {"status": "completed", "has_profile": True, "reply_contains": ["record", "vendor"]}
    ))

    # 1b. Search — vendor filter
    cid = str(uuid.uuid4())
    results.append(run_test(
        "Search: vendor filter", cid,
        "Show me vouchers from vendor Global Consulting LLC",
        {"status": "completed", "reply_contains": ["Global Consulting"]}
    ))

    # 1c. Search — status + amount
    cid = str(uuid.uuid4())
    results.append(run_test(
        "Search: rejected over $50K", cid,
        "Find all rejected vouchers over $50,000",
        {"status": "completed", "reply_contains": ["Matched"]}
    ))

    # 1d. Search — date range
    cid = str(uuid.uuid4())
    results.append(run_test(
        "Search: date range", cid,
        "Show vouchers between 2025-06-01 and 2025-12-31",
        {"status": "completed", "reply_contains": ["Matched"]}
    ))

    # 1e. Search — disbursing office
    cid = str(uuid.uuid4())
    results.append(run_test(
        "Search: disbursing office Bangkok", cid,
        "Show me pending vouchers from Bangkok Regional Finance Center",
        {"status": "completed", "reply_contains": ["Matched"]}
    ))

    # 1f. Lookup — specific voucher ID
    cid = str(uuid.uuid4())
    results.append(run_test(
        "Lookup: specific voucher", cid,
        "Get details on voucher V2026-001000",
        {"status": "completed"}
    ))

    # 1g. Analyze — outliers
    cid = str(uuid.uuid4())
    results.append(run_test(
        "Analyze: outlier detection", cid,
        "Are there any outliers or anomalies in the payments?",
        {"status": "completed", "has_dashboard": True, "reply_contains": ["outlier"]}
    ))

    # 1h. Visualize — bar chart
    cid = str(uuid.uuid4())
    results.append(run_test(
        "Visualize: bar chart by vendor", cid,
        "Show me a bar chart of spending grouped by vendor",
        {"status": "completed", "has_dashboard": True, "has_charts": True}
    ))

    # 1i. Visualize — line chart
    cid = str(uuid.uuid4())
    results.append(run_test(
        "Visualize: line chart over time", cid,
        "Show a line chart of monthly spending trends",
        {"status": "completed", "has_dashboard": True, "has_charts": True}
    ))

    # 1j. Chat — general question
    cid = str(uuid.uuid4())
    results.append(run_test(
        "Chat: general question", cid,
        "What is the purpose of a voucher in government finance?",
        {"status": "completed", "reply_not_contains": ["Configure FOUNDRY"]}
    ))

    # ══════════════════════════════════════════════════════════════
    # SECTION 2: Multi-turn context carry
    # ══════════════════════════════════════════════════════════════
    print("\n═══ SECTION 2: Multi-Turn Context ═══\n")

    cid = str(uuid.uuid4())

    # Turn 1: broad search
    results.append(run_test(
        "Multi-turn T1: broad search", cid,
        "Show me all vouchers over $10,000 between 2025-01-01 and 2025-12-31",
        {"status": "completed", "reply_contains": ["Matched"]}
    ))

    # Turn 2: refine with follow-up
    results.append(run_test(
        "Multi-turn T2: narrow to pending", cid,
        "Now narrow those to just pending ones",
        {"status": "completed"}
    ))

    # Turn 3: refine further
    results.append(run_test(
        "Multi-turn T3: add vendor filter", cid,
        "Of those, show only Tech Solutions Inc",
        {"status": "completed"}
    ))

    # Turn 4: visualize same context
    results.append(run_test(
        "Multi-turn T4: visualize same data", cid,
        "Show that as a chart",
        {"status": "completed", "has_dashboard": True}
    ))

    # ══════════════════════════════════════════════════════════════
    # SECTION 3: Context break detection
    # ══════════════════════════════════════════════════════════════
    print("\n═══ SECTION 3: Context Breaks ═══\n")

    cid = str(uuid.uuid4())

    # Establish context
    results.append(run_test(
        "Context-break T1: establish context", cid,
        "Show me rejected vouchers from vendor Apex Cybersecurity over $20,000",
        {"status": "completed"}
    ))

    # Context break — completely different query
    results.append(run_test(
        "Context-break T2: new query (different vendor+date)", cid,
        "Show me all pending vouchers from Pacific Rim Travel in 2026",
        {"status": "completed", "reply_not_contains": ["Apex"]}
    ))

    # Another conversation with explicit break language
    cid = str(uuid.uuid4())
    results.append(run_test(
        "Context-break: establish", cid,
        "Find EFT payments over $30,000",
        {"status": "completed", "reply_contains": ["Matched"]}
    ))
    results.append(run_test(
        "Context-break: explicit 'different'", cid,
        "Actually show me something different — all wire payments under $5,000",
        {"status": "completed"}
    ))

    # ══════════════════════════════════════════════════════════════
    # SECTION 4: Complex filters
    # ══════════════════════════════════════════════════════════════
    print("\n═══ SECTION 4: Complex Filters ═══\n")

    cid = str(uuid.uuid4())
    results.append(run_test(
        "Complex: multi-dimension filter", cid,
        "Show me processed EFT vouchers from bureau 200 in USD over $15,000",
        {"status": "completed", "reply_contains": ["Matched"]}
    ))

    cid = str(uuid.uuid4())
    results.append(run_test(
        "Complex: bank + currency", cid,
        "Find vouchers paid through Wells Fargo in EUR",
        {"status": "completed"}
    ))

    cid = str(uuid.uuid4())
    results.append(run_test(
        "Complex: payment method + office", cid,
        "Show check payments from Washington DC Disbursing Office",
        {"status": "completed"}
    ))

    # ══════════════════════════════════════════════════════════════
    # SECTION 5: Visualization variants
    # ══════════════════════════════════════════════════════════════
    print("\n═══ SECTION 5: Visualization Variants ═══\n")

    cid = str(uuid.uuid4())
    results.append(run_test(
        "Viz: scatter chart request", cid,
        "Show me a scatter plot of voucher amounts over time",
        {"status": "completed", "has_dashboard": True}
    ))

    cid = str(uuid.uuid4())
    results.append(run_test(
        "Viz: grouped by bureau", cid,
        "Bar chart of total spending grouped by bureau",
        {"status": "completed", "has_dashboard": True}
    ))

    cid = str(uuid.uuid4())
    results.append(run_test(
        "Viz: grouped by status", cid,
        "Show me a chart of voucher counts by status",
        {"status": "completed", "has_dashboard": True}
    ))

    cid = str(uuid.uuid4())
    results.append(run_test(
        "Viz: grouped by disbursing office", cid,
        "Visualize spending by disbursing office",
        {"status": "completed", "has_dashboard": True}
    ))

    # ══════════════════════════════════════════════════════════════
    # SECTION 6: Profile & Analyze with filters
    # ══════════════════════════════════════════════════════════════
    print("\n═══ SECTION 6: Profile & Analyze with Filters ═══\n")

    cid = str(uuid.uuid4())
    results.append(run_test(
        "Profile: filtered subset", cid,
        "Summarize the data for bureau 300",
        {"status": "completed", "has_profile": True}
    ))

    cid = str(uuid.uuid4())
    results.append(run_test(
        "Analyze: filtered outliers", cid,
        "Check for outliers among Office Supplies Plus payments",
        {"status": "completed", "has_dashboard": True, "reply_contains": ["outlier"]}
    ))

    cid = str(uuid.uuid4())
    results.append(run_test(
        "Analyze: specific office", cid,
        "Are there any anomalies in Charleston Financial Center disbursements?",
        {"status": "completed", "reply_contains": ["outlier"]}
    ))

    # ══════════════════════════════════════════════════════════════
    # SECTION 7: Edge cases & natural language
    # ══════════════════════════════════════════════════════════════
    print("\n═══ SECTION 7: Natural Language Edge Cases ═══\n")

    cid = str(uuid.uuid4())
    results.append(run_test(
        "NL: casual phrasing", cid,
        "hey can you pull up the biggest payments we've made this year",
        {"status": "completed"}
    ))

    cid = str(uuid.uuid4())
    results.append(run_test(
        "NL: relative date", cid,
        "What vouchers were processed in the last 6 months?",
        {"status": "completed", "reply_contains": ["Matched"]}
    ))

    cid = str(uuid.uuid4())
    results.append(run_test(
        "NL: vague but answerable", cid,
        "Who are our top vendors?",
        {"status": "completed"}
    ))

    cid = str(uuid.uuid4())
    results.append(run_test(
        "NL: comparison request", cid,
        "Compare spending between bureau 150 and bureau 200",
        {"status": "completed", "has_dashboard": True}
    ))

    # ══════════════════════════════════════════════════════════════
    # SUMMARY
    # ══════════════════════════════════════════════════════════════
    print("\n" + "═" * 60)
    print("TEST SUMMARY")
    print("═" * 60)
    passed = sum(1 for r in results if r["passed"])
    failed = sum(1 for r in results if not r["passed"])
    total_time = sum(r["elapsed"] for r in results)
    avg_time = total_time / len(results) if results else 0

    print(f"Total: {len(results)}  Passed: {passed}  Failed: {failed}")
    print(f"Total time: {total_time:.1f}s  Avg per test: {avg_time:.1f}s")
    print()

    if failed:
        print("FAILURES:")
        for r in results:
            if not r["passed"]:
                print(f"  ✗ {r['name']} (status={r['status']}, rows={r['rows']})")
    else:
        print("ALL TESTS PASSED ✓")


if __name__ == "__main__":
    main()
