import json
from collections import Counter

data = json.load(open("c:/ai-demo-mvp/functions/data_tool_api/sample_data/invoices.json"))
print(f"Total records: {len(data)}")

dims = [
    "vendorName", "status", "disbursingOffice", "bureau", "project",
    "bankName", "paymentMethod", "currency", "organization",
    "voucherTypeName", "appropriation",
]
for d in dims:
    vals = [r.get(d, "") for r in data if r.get(d)]
    c = Counter(vals)
    top5 = dict(c.most_common(5))
    print(f"{d} ({len(c)} unique): {top5}")

amounts = [r.get("amount", 0) for r in data if r.get("amount")]
print(f"\nAmount range: ${min(amounts):,.2f} - ${max(amounts):,.2f}")
print(f"Mean: ${sum(amounts)/len(amounts):,.2f}")

dates = sorted([r.get("transactionDate", "") for r in data if r.get("transactionDate")])
print(f"Date range: {dates[0]} to {dates[-1]}")

# Top vendors by total spend
from collections import defaultdict
vendor_totals = defaultdict(float)
for r in data:
    v = r.get("vendorName", "")
    a = r.get("amount", 0)
    if v and a:
        vendor_totals[v] += a
top_vendors = sorted(vendor_totals.items(), key=lambda x: -x[1])[:10]
print("\nTop 10 vendors by spend:")
for name, total in top_vendors:
    print(f"  {name}: ${total:,.2f}")
