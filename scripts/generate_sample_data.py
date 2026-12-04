"""Generate enriched sample voucher data for ai-demo MVP demo."""
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)

# ── Reference data ──

VENDORS = [
    ("Global Consulting LLC", "Professional Services - IT Support"),
    ("ABC Translation Services", "Language Translation Services"),
    ("Smith & Associates", "Legal Advisory Services"),
    ("Tech Solutions Inc", "Software Licensing & Maintenance"),
    ("International Freight Co", "International Shipping & Logistics"),
    ("Office Supplies Plus", "Office Equipment & Supplies"),
    ("Summit Legal Advisors", "Legal Compliance Review"),
    ("Orion Facilities", "Facility Maintenance & Repairs"),
    ("Blue Harbor Logistics", "Domestic Freight & Warehousing"),
    ("Apex Cybersecurity", "Cybersecurity Assessment & Monitoring"),
    ("Pacific Rim Travel", "Official Travel & Per Diem"),
    ("DataVault Analytics", "Data Management & Cloud Hosting"),
    ("Sterling Communications", "Telecommunications & Networking"),
    ("Heritage Training Group", "Employee Training & Development"),
    ("Capitol Document Services", "Printing & Document Management"),
    ("Meridian Engineering", "Engineering Consulting Services"),
    ("Cascade Environmental", "Environmental Compliance Services"),
    ("Northstar Medical", "Medical Supplies & Equipment"),
    ("Pinnacle Construction", "Building Renovation & Construction"),
    ("Atlas Fleet Services", "Vehicle Maintenance & Fleet Mgmt"),
]

DISBURSING_OFFICES = [
    "Charleston Financial Center",
    "Washington DC Disbursing Office",
    "Bangkok Regional Finance Center",
]

BUREAUS = ["150", "200", "300", "400"]
BUREAU_NAMES = {"150": "Consular Affairs", "200": "Admin", "300": "Diplomatic Security", "400": "Intl Narcotics"}

STATUSES = ["Processed", "Processed", "Processed", "Pending", "Approved", "Rejected", "Cancelled"]
# Weighted: ~43% Processed, ~14% each Pending/Approved/Rejected/Cancelled

PAYMENT_METHODS = ["EFT", "EFT", "EFT", "Check", "Wire"]
# Weighted: ~60% EFT, ~20% Check, ~20% Wire

BANKS = ["Wells Fargo", "Bank of America", "Chase Bank", "Citibank", "PNC Bank", "US Treasury"]

CURRENCIES = ["USD", "USD", "USD", "USD", "EUR", "GBP", "JPY"]
# Weighted: ~57% USD

VOUCHER_TYPES = [
    "Standard Payment",
    "Standard Payment",
    "Standard Payment",
    "Travel Reimbursement",
    "Contract Payment",
    "Emergency Disbursement",
    "Recurring Payment",
]

APPROPRIATIONS = ["1100", "1100", "1150", "1200", "1300"]
ALLOTMENTS = ["A01", "A02", "A03", "A04"]
FUNCTIONS = ["1000", "1100", "2000", "2100", "3000"]
OBJECTS = ["2510", "2520", "2530", "2540", "2550", "2560"]
REPORTING_CATEGORIES = ["CAT-A", "CAT-B", "CAT-C", "CAT-D"]
MAIL_CODES = ["M-100", "M-200", "M-300"]
CASHIER_CODES = ["CSH-01", "CSH-02", "CSH-03"]

ROUTING_NUMBERS = {
    "Wells Fargo": "21000021",
    "Bank of America": "26009593",
    "Chase Bank": "21000089",
    "Citibank": "21000089",
    "PNC Bank": "43000096",
    "US Treasury": "51000033",
}

# ── Amount distribution per vendor type ──
# Some vendors cluster high, some low, some wide spread
VENDOR_AMOUNT_PROFILES = {
    "Pinnacle Construction": (40000, 180000),   # High — construction
    "Meridian Engineering": (25000, 120000),      # High — engineering
    "Global Consulting LLC": (5000, 65000),
    "Tech Solutions Inc": (8000, 55000),
    "Apex Cybersecurity": (10000, 75000),
    "DataVault Analytics": (3000, 45000),
    "International Freight Co": (2000, 35000),
    "Blue Harbor Logistics": (1500, 25000),
    "Office Supplies Plus": (500, 8000),           # Low — supplies
    "Capitol Document Services": (200, 5000),      # Low — printing
    "Pacific Rim Travel": (800, 12000),
    "Heritage Training Group": (1000, 15000),
}
DEFAULT_AMOUNT_RANGE = (2000, 50000)


def random_date(start: datetime, end: datetime) -> datetime:
    delta = end - start
    random_days = random.randint(0, delta.days)
    return start + timedelta(days=random_days)


def generate_amount(vendor_name: str) -> float:
    low, high = VENDOR_AMOUNT_PROFILES.get(vendor_name, DEFAULT_AMOUNT_RANGE)
    return round(random.uniform(low, high), 2)


def generate_record(idx: int, date: datetime, vendor_info: tuple, is_outlier: bool = False) -> dict:
    vendor_name, desc_base = vendor_info
    bureau = random.choice(BUREAUS)
    office = random.choice(DISBURSING_OFFICES)
    status = random.choice(STATUSES)
    method = random.choice(PAYMENT_METHODS)
    bank = random.choice(BANKS)
    currency = random.choice(CURRENCIES)
    vtype = random.choice(VOUCHER_TYPES)
    approp = random.choice(APPROPRIATIONS)

    amount = generate_amount(vendor_name)
    if is_outlier:
        # Outliers: 3-8x the normal max for this vendor
        _, high = VENDOR_AMOUNT_PROFILES.get(vendor_name, DEFAULT_AMOUNT_RANGE)
        amount = round(random.uniform(high * 3, high * 8), 2)

    # Prepare dates
    prepared = date - timedelta(days=random.randint(2, 10))
    disbursed_str = f"{date.month}/{date.day}/{date.year}"
    prepared_str = f"{prepared.month}/{prepared.day}/{prepared.year}"
    iso_date = date.strftime("%Y-%m-%d")
    iso_prepared = prepared.strftime("%Y-%m-%d")

    voucher_num = f"V{date.year}-{idx:06d}"
    invoice_num = f"INV-{date.year}-{idx:04d}"
    check_eft = f"{'EFT' if method == 'EFT' else 'CHK' if method == 'Check' else 'WIR'}{random.randint(100000000, 999999999)}"
    transmittal = f"TRN-{date.year}-{random.randint(1, 9999):04d}"
    obligation = f"OBL-{date.year}-{random.randint(1000, 9999)}"
    ext_id = f"EXT-{idx}-{date.year}"
    project = f"PRJ-{random.randint(1, 200):03d}"
    org = f"ORG-{random.randint(2500, 2700)}"
    allotment = random.choice(ALLOTMENTS)
    func = random.choice(FUNCTIONS)
    obj = random.choice(OBJECTS)
    cat = random.choice(REPORTING_CATEGORIES)
    op_allow = f"OA-{random.randint(20, 35)}"
    routing = ROUTING_NUMBERS.get(bank, "21000021")

    # Description variations
    suffixes = ["Widget A", "Q1 Deliverable", "Phase II", "Annual Service", "Emergency Req",
                "Task Order 5", "Mod 3", "Monthly Invoice", "Final Payment", "Interim Payment"]
    description = f"{desc_base} - {random.choice(suffixes)}"

    return {
        "Voucher Number": voucher_num,
        "Voucher Line Number": 1,
        "Disbursed Date": disbursed_str,
        "Payee Name": vendor_name,
        "Voucher Description": description,
        "Check Stub Information": f"Payment for Invoice {invoice_num}",
        "Disbursing Office": office,
        "Transmittal Number": transmittal,
        "Prepared Date": prepared_str,
        "Invoice Number": invoice_num,
        "Check/EFT Number": check_eft,
        "Payment Method": method,
        "Mail Code": random.choice(MAIL_CODES),
        "Currency Code": currency,
        "Cashier Code": random.choice(CASHIER_CODES),
        "Bank Name": bank,
        "Routing Number": routing,
        "Sub Routing Number": str(random.randint(1, 5)),
        "Obligation Document Number": obligation,
        "Agency Bureau": "19",
        "BBFY": date.year,
        "EBFY": date.year,
        "Appropriation": approp,
        "Bureau": bureau,
        "Allotment": allotment,
        "Op Allowance": op_allow,
        "Function": func,
        "Object": obj,
        "Project": project,
        "Property": "PROP-N/A",
        "Reporting Category": cat,
        "Organization": org,
        "Revenue Source": "REV-N/A",
        "External Transaction ID": ext_id,
        "Transaction Amount USE": amount,
        "Transaction Amount": amount,
        "Voucher Type Name": vtype,
        # Normalized fields
        "voucherNumber": voucher_num,
        "voucherLineNumber": 1,
        "transactionDate": iso_date,
        "preparedDate": iso_prepared,
        "payee": vendor_name,
        "vendorName": vendor_name,
        "description": description,
        "invoiceNumber": invoice_num,
        "checkEftNumber": check_eft,
        "paymentMethod": method,
        "currency": currency,
        "cashierCode": random.choice(CASHIER_CODES),
        "bankName": bank,
        "routingNumber": routing,
        "subRoutingNumber": str(random.randint(1, 5)),
        "obligationDocumentNumber": obligation,
        "agencyBureau": "19",
        "bbfy": date.year,
        "ebfy": date.year,
        "appropriation": approp,
        "bureau": bureau,
        "allotment": allotment,
        "opAllowance": op_allow,
        "functionCode": func,
        "objectCode": obj,
        "project": project,
        "property": "PROP-N/A",
        "reportingCategory": cat,
        "organization": org,
        "revenueSource": "REV-N/A",
        "externalTransactionId": ext_id,
        "amount": amount,
        "voucherTypeName": vtype,
        "status": status,
    }


def main():
    START = datetime(2024, 7, 1)
    END = datetime(2026, 3, 31)  # ~21 months of data

    records = []
    idx = 1000

    # ── Normal records: ~750 ──
    for _ in range(750):
        date = random_date(START, END)
        vendor = random.choice(VENDORS)
        records.append(generate_record(idx, date, vendor))
        idx += 1

    # ── Seeded outliers: ~25 (obvious spikes) ──
    outlier_vendors = [
        "Pinnacle Construction",
        "Global Consulting LLC",
        "Tech Solutions Inc",
        "Apex Cybersecurity",
        "International Freight Co",
        "Office Supplies Plus",  # This one will be suspicious — supplies vendor with huge amount
        "Capitol Document Services",  # Also suspicious — printing vendor with huge amount
    ]
    for _ in range(25):
        date = random_date(START, END)
        vendor_name = random.choice(outlier_vendors)
        vendor_info = next((v for v in VENDORS if v[0] == vendor_name), VENDORS[0])
        records.append(generate_record(idx, date, vendor_info, is_outlier=True))
        idx += 1

    # ── Duplicate-looking cluster: same vendor, same amount, same week ──
    # This should trigger anomaly detection
    dup_date = datetime(2025, 11, 10)
    dup_vendor = ("Sterling Communications", "Telecommunications & Networking")
    for i in range(5):
        r = generate_record(idx, dup_date + timedelta(days=i), dup_vendor)
        r["amount"] = 34999.99
        r["Transaction Amount"] = 34999.99
        r["Transaction Amount USE"] = 34999.99
        records.append(r)
        idx += 1

    # ── Seasonal spike: Dec/Jan cluster of travel reimbursements ──
    for _ in range(20):
        year = random.choice([2024, 2025])
        month = random.choice([12, 1])
        if month == 1:
            year += 1
        day = random.randint(1, 28)
        date = datetime(year, month, day)
        vendor = ("Pacific Rim Travel", "Official Travel & Per Diem")
        r = generate_record(idx, date, vendor)
        r["voucherTypeName"] = "Travel Reimbursement"
        r["Voucher Type Name"] = "Travel Reimbursement"
        r["status"] = random.choice(["Processed", "Processed", "Pending"])
        records.append(r)
        idx += 1

    # Sort by date descending (most recent first)
    records.sort(key=lambda r: r.get("transactionDate", ""), reverse=True)

    out_path = Path(__file__).parent.parent / "functions" / "data_tool_api" / "sample_data" / "invoices.json"
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)

    print(f"Generated {len(records)} records -> {out_path}")

    # Quick stats
    from collections import Counter
    print(f"\nStatuses: {dict(Counter(r['status'] for r in records))}")
    print(f"Bureaus: {dict(Counter(r['bureau'] for r in records))}")
    print(f"Offices: {dict(Counter(r['Disbursing Office'] for r in records))}")
    print(f"Currencies: {dict(Counter(r['currency'] for r in records))}")
    print(f"Payment Methods: {dict(Counter(r['paymentMethod'] for r in records))}")
    print(f"Voucher Types: {dict(Counter(r['voucherTypeName'] for r in records))}")
    amounts = [r["amount"] for r in records]
    print(f"Amount range: ${min(amounts):,.2f} - ${max(amounts):,.2f}")
    print(f"Mean: ${sum(amounts)/len(amounts):,.2f}")
    dates = sorted(r["transactionDate"] for r in records)
    print(f"Date range: {dates[0]} to {dates[-1]}")

    outlier_count = sum(1 for r in records if r["amount"] > 150000)
    print(f"Outliers (>$150K): {outlier_count}")


if __name__ == "__main__":
    main()
