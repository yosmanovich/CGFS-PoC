import base64
import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import azure.functions as func
from azure.identity import ManagedIdentityCredential, DefaultAzureCredential
from azure.storage.blob import BlobServiceClient, ContentSettings


app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


def build_openapi_spec(host_base: str) -> dict[str, Any]:
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "ai-demo Voucher Tool API",
            "version": "1.0.0",
            "description": "MVP voucher and invoice retrieval API for ai-demo agent tool calling."
        },
        "servers": [{"url": host_base}],
        "paths": {
            "/api/voucher-search": {
                "post": {
                    "operationId": "voucherSearch",
                    "summary": "Search vouchers and invoices with structured filters",
                    "requestBody": {
                        "required": False,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "$ref": "#/components/schemas/VoucherSearchRequest"
                                }
                            }
                        }
                    },
                    "responses": {
                        "200": {
                            "description": "Search results",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "$ref": "#/components/schemas/VoucherSearchResponse"
                                    }
                                }
                            }
                        }
                    }
                }
            },
            "/api/voucher-get": {
                "post": {
                    "operationId": "voucherGet",
                    "summary": "Get a single voucher/invoice by exact id",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "$ref": "#/components/schemas/VoucherGetRequest"
                                }
                            }
                        }
                    },
                    "responses": {
                        "200": {
                            "description": "Exact lookup result",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "$ref": "#/components/schemas/VoucherSearchResponse"
                                    }
                                }
                            }
                        },
                        "400": {
                            "description": "Missing required identifier"
                        }
                    }
                }
            },
            "/api/voucher-dashboard": {
                "post": {
                    "operationId": "voucherDashboard",
                    "summary": "Build dashboard-ready voucher chart payloads from filtered voucher data",
                    "requestBody": {
                        "required": False,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "$ref": "#/components/schemas/VoucherDashboardRequest"
                                }
                            }
                        }
                    },
                    "responses": {
                        "200": {
                            "description": "Dashboard payload",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "$ref": "#/components/schemas/VoucherDashboardResponse"
                                    }
                                }
                            }
                        }
                    }
                }
            }
        },
        "components": {
            "schemas": {
                "VoucherSearchRequest": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "voucherId": {"type": "string"},
                        "invoiceNumber": {"type": "string"},
                        "vendorName": {"type": "string"},
                        "paymentMethod": {"type": "string"},
                        "disbursingOffice": {"type": "string"},
                        "bankName": {"type": "string"},
                        "project": {"type": "string"},
                        "bureau": {"type": "string"},
                        "agencyBureau": {"type": "string"},
                        "organization": {"type": "string"},
                        "appropriation": {"type": "string"},
                        "allotment": {"type": "string"},
                        "opAllowance": {"type": "string"},
                        "functionCode": {"type": "string"},
                        "objectCode": {"type": "string"},
                        "reportingCategory": {"type": "string"},
                        "voucherTypeName": {"type": "string"},
                        "currency": {"type": "string"},
                        "status": {"type": "string"},
                        "dateFrom": {"type": "string", "format": "date"},
                        "dateTo": {"type": "string", "format": "date"},
                        "amountMin": {"type": "number"},
                        "amountMax": {"type": "number"},
                        "top": {"type": "integer", "minimum": 1, "maximum": 50},
                        "skip": {"type": "integer", "minimum": 0}
                    }
                },
                "VoucherGetRequest": {
                    "type": "object",
                    "properties": {
                        "voucherId": {"type": "string"},
                        "invoiceNumber": {"type": "string"}
                    }
                },
                "VoucherRecord": {
                    "type": "object",
                    "properties": {
                        "recordId": {"type": "string"},
                        "voucherId": {"type": "string"},
                        "invoiceNumber": {"type": "string"},
                        "vendorName": {"type": "string"},
                        "paymentMethod": {"type": "string"},
                        "disbursingOffice": {"type": "string"},
                        "bankName": {"type": "string"},
                        "project": {"type": "string"},
                        "bureau": {"type": "string"},
                        "agencyBureau": {"type": "string"},
                        "organization": {"type": "string"},
                        "appropriation": {"type": "string"},
                        "allotment": {"type": "string"},
                        "opAllowance": {"type": "string"},
                        "functionCode": {"type": "string"},
                        "objectCode": {"type": "string"},
                        "reportingCategory": {"type": "string"},
                        "voucherTypeName": {"type": "string"},
                        "currency": {"type": "string"},
                        "amount": {"type": "number"},
                        "transactionDate": {"type": "string"},
                        "description": {"type": "string"},
                        "status": {"type": "string"}
                    }
                },
                "VoucherSearchResponse": {
                    "type": "object",
                    "properties": {
                        "source": {"type": "string"},
                        "count": {"type": "integer"},
                        "skip": {"type": "integer"},
                        "top": {"type": "integer"},
                        "results": {
                            "type": "array",
                            "items": {"$ref": "#/components/schemas/VoucherRecord"}
                        },
                        "appliedFilters": {"type": "object"},
                        "nextSuggestedFilters": {
                            "type": "array",
                            "items": {"type": "string"}
                        }
                    }
                },
                "VoucherDashboardRequest": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "voucherId": {"type": "string"},
                        "invoiceNumber": {"type": "string"},
                        "vendorName": {"type": "string"},
                        "paymentMethod": {"type": "string"},
                        "disbursingOffice": {"type": "string"},
                        "bankName": {"type": "string"},
                        "project": {"type": "string"},
                        "bureau": {"type": "string"},
                        "agencyBureau": {"type": "string"},
                        "organization": {"type": "string"},
                        "appropriation": {"type": "string"},
                        "allotment": {"type": "string"},
                        "opAllowance": {"type": "string"},
                        "functionCode": {"type": "string"},
                        "objectCode": {"type": "string"},
                        "reportingCategory": {"type": "string"},
                        "voucherTypeName": {"type": "string"},
                        "currency": {"type": "string"},
                        "status": {"type": "string"},
                        "dateFrom": {"type": "string", "format": "date"},
                        "dateTo": {"type": "string", "format": "date"},
                        "amountMin": {"type": "number"},
                        "amountMax": {"type": "number"},
                        "top": {"type": "integer", "minimum": 1, "maximum": 200},
                        "chartTypes": {
                            "type": "array",
                            "items": {"type": "string", "enum": ["line", "bar", "scatter", "box"]}
                        }
                    }
                },
                "VoucherDashboardResponse": {
                    "type": "object",
                    "properties": {
                        "source": {"type": "string"},
                        "rowCount": {"type": "integer"},
                        "appliedFilters": {"type": "object"},
                        "rows": {
                            "type": "array",
                            "items": {"$ref": "#/components/schemas/VoucherRecord"}
                        },
                        "charts": {
                            "type": "array",
                            "items": {"type": "object"}
                        }
                    }
                }
            }
        }
    }


@app.route(route="openapi.json", methods=["GET"])
def openapi(req: func.HttpRequest) -> func.HttpResponse:
    host = req.headers.get("x-forwarded-host") or req.headers.get("host") or "localhost:7072"
    proto = req.headers.get("x-forwarded-proto") or "https"
    host_base = f"{proto}://{host}"
    spec = build_openapi_spec(host_base)
    return func.HttpResponse(json.dumps(spec), mimetype="application/json", status_code=200)


def parse_date(date_string: str | None) -> datetime | None:
    if not date_string:
        return None
    try:
        return datetime.fromisoformat(date_string)
    except ValueError:
        return None


def get_first(source: dict[str, Any], keys: list[str]) -> Any:
    for key in keys:
        if key in source and source.get(key) not in (None, ""):
            return source.get(key)
    return None


def parse_amount(value: Any) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    as_string = str(value)
    cleaned = re.sub(r"[^\d.-]", "", as_string)
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def normalize_record(record: dict[str, Any]) -> dict[str, Any]:
    voucher_id = get_first(record, ["voucherId", "voucher_id", "VoucherID", "voucherNumber", "voucher_number", "id"]) 
    invoice_number = get_first(record, ["invoiceNumber", "invoice_number", "InvoiceNumber", "invoiceNo", "invoice_no"])
    vendor_name = get_first(record, ["vendorName", "vendor_name", "VendorName", "customerName", "supplier", "payee"])
    payment_method = get_first(record, ["paymentMethod", "payment_method", "PaymentMethod", "payMethod"])
    disbursing_office = get_first(record, ["disbursingOffice", "Disbursing Office"])
    bank_name = get_first(record, ["bankName", "Bank Name"])
    project = get_first(record, ["project", "Project"])
    bureau = get_first(record, ["bureau", "Bureau"])
    agency_bureau = get_first(record, ["agencyBureau", "Agency Bureau"])
    organization = get_first(record, ["organization", "Organization"])
    appropriation = get_first(record, ["appropriation", "Appropriation"])
    allotment = get_first(record, ["allotment", "Allotment"])
    op_allowance = get_first(record, ["opAllowance", "Op Allowance"])
    function_code = get_first(record, ["functionCode", "Function"])
    object_code = get_first(record, ["objectCode", "Object"])
    reporting_category = get_first(record, ["reportingCategory", "Reporting Category"])
    voucher_type_name = get_first(record, ["voucherTypeName", "Voucher Type Name"])
    currency = get_first(record, ["currency", "Currency", "currencyCode", "currency_code"]) or "USD"
    amount = parse_amount(get_first(record, ["amount", "Amount", "totalAmount", "grossAmount", "netAmount"]))
    transaction_date = get_first(record, ["transactionDate", "paymentDate", "invoiceDate", "postingDate", "date"])
    description = get_first(record, ["description", "memo", "lineDescription", "product", "service"])
    status = get_first(record, ["status", "paymentStatus", "voucherStatus"])

    return {
        "recordId": str(voucher_id or invoice_number or record.get("id") or ""),
        "voucherId": str(voucher_id or ""),
        "invoiceNumber": str(invoice_number or ""),
        "vendorName": str(vendor_name or ""),
        "paymentMethod": str(payment_method or ""),
        "disbursingOffice": str(disbursing_office or ""),
        "bankName": str(bank_name or ""),
        "project": str(project or ""),
        "bureau": str(bureau or ""),
        "agencyBureau": str(agency_bureau or ""),
        "organization": str(organization or ""),
        "appropriation": str(appropriation or ""),
        "allotment": str(allotment or ""),
        "opAllowance": str(op_allowance or ""),
        "functionCode": str(function_code or ""),
        "objectCode": str(object_code or ""),
        "reportingCategory": str(reporting_category or ""),
        "voucherTypeName": str(voucher_type_name or ""),
        "currency": str(currency or ""),
        "amount": amount,
        "transactionDate": str(transaction_date or ""),
        "description": str(description or ""),
        "status": str(status or ""),
        "raw": record
    }


def _get_blob_service() -> BlobServiceClient | None:
    account_name = os.getenv("AZURE_STORAGE_ACCOUNT_NAME", os.getenv("AzureWebJobsStorage__accountName", "")).strip()
    connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING", "").strip()
    if connection_string:
        return BlobServiceClient.from_connection_string(connection_string)
    if account_name:
        client_id = os.getenv("AZURE_CLIENT_ID", os.getenv("AzureWebJobsStorage__clientId", "")).strip()
        credential = ManagedIdentityCredential(client_id=client_id) if client_id else DefaultAzureCredential()
        return BlobServiceClient(account_url=f"https://{account_name}.blob.core.windows.net", credential=credential)
    return None


def load_invoices() -> tuple[list[dict[str, Any]], str]:
    container = os.getenv("AZURE_STORAGE_CONTAINER", "data-files").strip()
    blob_name = os.getenv("INVOICE_DATA_BLOB", "invoices.json").strip()

    service = _get_blob_service()
    if service:
        blob_client = service.get_blob_client(container=container, blob=blob_name)
        try:
            content = blob_client.download_blob().readall()
            return json.loads(content), f"blob:{container}/{blob_name}"
        except Exception:
            pass

    local_file = Path(__file__).parent / "sample_data" / "invoices.json"
    with local_file.open("r", encoding="utf-8") as stream:
        return json.load(stream), str(local_file)


def load_vouchers() -> tuple[list[dict[str, Any]], str]:
    container = os.getenv("AZURE_STORAGE_CONTAINER", "data-files").strip()
    blob_name = os.getenv("VOUCHER_DATA_BLOB", "vouchers.json").strip()

    service = _get_blob_service()
    if service:
        blob_client = service.get_blob_client(container=container, blob=blob_name)
        try:
            content = blob_client.download_blob().readall()
            return json.loads(content), f"blob:{container}/{blob_name}"
        except Exception:
            pass

    records, source = load_invoices()
    return records, source


def safe_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def build_applied_filters(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "query": payload.get("query"),
        "voucherId": payload.get("voucherId"),
        "invoiceNumber": payload.get("invoiceNumber"),
        "vendorName": payload.get("vendorName"),
        "paymentMethod": payload.get("paymentMethod"),
        "disbursingOffice": payload.get("disbursingOffice"),
        "bankName": payload.get("bankName"),
        "project": payload.get("project"),
        "bureau": payload.get("bureau"),
        "agencyBureau": payload.get("agencyBureau"),
        "organization": payload.get("organization"),
        "appropriation": payload.get("appropriation"),
        "allotment": payload.get("allotment"),
        "opAllowance": payload.get("opAllowance"),
        "functionCode": payload.get("functionCode"),
        "objectCode": payload.get("objectCode"),
        "reportingCategory": payload.get("reportingCategory"),
        "voucherTypeName": payload.get("voucherTypeName"),
        "currency": payload.get("currency"),
        "status": payload.get("status"),
        "dateFrom": payload.get("dateFrom"),
        "dateTo": payload.get("dateTo"),
        "amountMin": payload.get("amountMin"),
        "amountMax": payload.get("amountMax"),
        "top": payload.get("top"),
        "skip": payload.get("skip")
    }


def matches_filters(record: dict[str, Any], payload: dict[str, Any]) -> bool:
    normalized = normalize_record(record)

    query = (payload.get("query") or "").strip().lower()
    voucher_id = (payload.get("voucherId") or "").strip().lower()
    invoice_number = (payload.get("invoiceNumber") or payload.get("invoiceName") or "").strip().lower()
    vendor_name = (payload.get("vendorName") or payload.get("customerName") or "").strip().lower()
    payment_method = (payload.get("paymentMethod") or "").strip().lower()
    disbursing_office = (payload.get("disbursingOffice") or "").strip().lower()
    bank_name = (payload.get("bankName") or "").strip().lower()
    project = (payload.get("project") or "").strip().lower()
    bureau = (payload.get("bureau") or "").strip().lower()
    agency_bureau = (payload.get("agencyBureau") or "").strip().lower()
    organization = (payload.get("organization") or "").strip().lower()
    appropriation = (payload.get("appropriation") or "").strip().lower()
    allotment = (payload.get("allotment") or "").strip().lower()
    op_allowance = (payload.get("opAllowance") or "").strip().lower()
    function_code = (payload.get("functionCode") or "").strip().lower()
    object_code = (payload.get("objectCode") or "").strip().lower()
    reporting_category = (payload.get("reportingCategory") or "").strip().lower()
    voucher_type_name = (payload.get("voucherTypeName") or "").strip().lower()
    currency = (payload.get("currency") or "").strip().lower()
    status = (payload.get("status") or "").strip().lower()

    amount_min = parse_amount(payload.get("amountMin"))
    amount_max = parse_amount(payload.get("amountMax"))
    date_from = parse_date(payload.get("dateFrom"))
    date_to = parse_date(payload.get("dateTo"))

    record_amount = normalized.get("amount")
    record_date = parse_date(normalized.get("transactionDate"))

    searchable = " ".join(
        [
            normalized.get("voucherId", ""),
            normalized.get("invoiceNumber", ""),
            normalized.get("vendorName", ""),
            normalized.get("description", "")
        ]
    ).lower()

    if query and query not in searchable:
        return False
    if voucher_id and voucher_id not in normalized.get("voucherId", "").lower():
        return False
    if invoice_number and invoice_number not in normalized.get("invoiceNumber", "").lower():
        return False
    if vendor_name and vendor_name not in normalized.get("vendorName", "").lower():
        return False
    if payment_method and payment_method not in normalized.get("paymentMethod", "").lower():
        return False
    if disbursing_office and disbursing_office not in normalized.get("disbursingOffice", "").lower():
        return False
    if bank_name and bank_name not in normalized.get("bankName", "").lower():
        return False
    if project and project not in normalized.get("project", "").lower():
        return False
    if bureau and bureau not in normalized.get("bureau", "").lower():
        return False
    if agency_bureau and agency_bureau not in normalized.get("agencyBureau", "").lower():
        return False
    if organization and organization not in normalized.get("organization", "").lower():
        return False
    if appropriation and appropriation not in normalized.get("appropriation", "").lower():
        return False
    if allotment and allotment not in normalized.get("allotment", "").lower():
        return False
    if op_allowance and op_allowance not in normalized.get("opAllowance", "").lower():
        return False
    if function_code and function_code not in normalized.get("functionCode", "").lower():
        return False
    if object_code and object_code not in normalized.get("objectCode", "").lower():
        return False
    if reporting_category and reporting_category not in normalized.get("reportingCategory", "").lower():
        return False
    if voucher_type_name and voucher_type_name not in normalized.get("voucherTypeName", "").lower():
        return False
    if currency and currency != normalized.get("currency", "").lower():
        return False
    if status and status not in normalized.get("status", "").lower():
        return False

    if amount_min is not None:
        if record_amount is None or record_amount < amount_min:
            return False
    if amount_max is not None:
        if record_amount is None or record_amount > amount_max:
            return False
    if date_from and record_date and record_date < date_from:
        return False
    if date_to and record_date and record_date > date_to:
        return False

    return True


def search_vouchers_internal(payload: dict[str, Any]) -> dict[str, Any]:
    records, source = load_vouchers()
    filtered = [normalize_record(record) for record in records if matches_filters(record, payload)]
    filtered.sort(key=lambda item: item.get("transactionDate", ""), reverse=True)

    top = max(1, min(safe_int(payload.get("top"), 10), 50))
    skip = max(0, safe_int(payload.get("skip"), 0))
    page = filtered[skip: skip + top]

    applied_filters = build_applied_filters(payload)
    suggestions: list[str] = []
    if not payload.get("dateFrom") and not payload.get("dateTo"):
        suggestions.append("Add a dateFrom/dateTo range to narrow results")
    if not payload.get("vendorName"):
        suggestions.append("Add vendorName for faster voucher identification")
    if not payload.get("amountMin") and not payload.get("amountMax"):
        suggestions.append("Add amountMin/amountMax to isolate voucher rows")

    return {
        "source": source,
        "count": len(filtered),
        "skip": skip,
        "top": top,
        "results": page,
        "appliedFilters": applied_filters,
        "nextSuggestedFilters": suggestions
    }


def percentile(sorted_values: list[float], p: float) -> float:
    if not sorted_values:
        return 0.0
    index = (len(sorted_values) - 1) * p
    lower = int(index)
    upper = min(lower + 1, len(sorted_values) - 1)
    weight = index - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


def parse_chart_types(payload: dict[str, Any]) -> list[str]:
    chart_types = payload.get("chartTypes")
    if isinstance(chart_types, list):
        normalized = [str(item).strip().lower() for item in chart_types]
    else:
        single = str(payload.get("chartType") or "").strip().lower()
        normalized = [single] if single else []

    allowed = [chart for chart in normalized if chart in {"line", "bar", "scatter", "box"}]
    return allowed or ["bar", "line", "scatter", "box"]


def build_dashboard_internal(payload: dict[str, Any]) -> dict[str, Any]:
    search_payload = {
        "query": payload.get("query"),
        "voucherId": payload.get("voucherId"),
        "invoiceNumber": payload.get("invoiceNumber") or payload.get("invoiceName"),
        "vendorName": payload.get("vendorName") or payload.get("customerName"),
        "paymentMethod": payload.get("paymentMethod"),
        "disbursingOffice": payload.get("disbursingOffice"),
        "bankName": payload.get("bankName"),
        "project": payload.get("project"),
        "bureau": payload.get("bureau"),
        "agencyBureau": payload.get("agencyBureau"),
        "organization": payload.get("organization"),
        "appropriation": payload.get("appropriation"),
        "allotment": payload.get("allotment"),
        "opAllowance": payload.get("opAllowance"),
        "functionCode": payload.get("functionCode"),
        "objectCode": payload.get("objectCode"),
        "reportingCategory": payload.get("reportingCategory"),
        "voucherTypeName": payload.get("voucherTypeName"),
        "currency": payload.get("currency"),
        "status": payload.get("status"),
        "dateFrom": payload.get("dateFrom"),
        "dateTo": payload.get("dateTo"),
        "amountMin": payload.get("amountMin"),
        "amountMax": payload.get("amountMax"),
        "top": max(1, min(safe_int(payload.get("top"), 100), 200)),
        "skip": 0,
    }

    search_response = search_vouchers_internal(search_payload)
    rows = search_response.get("results", [])
    chart_types = parse_chart_types(payload)

    charts: list[dict[str, Any]] = []
    amounts = [float(item.get("amount")) for item in rows if isinstance(item.get("amount"), (int, float))]
    sorted_amounts = sorted(amounts)

    if "bar" in chart_types:
        by_vendor: dict[str, float] = {}
        for item in rows:
            vendor = item.get("vendorName") or "Unknown"
            amount = item.get("amount") if isinstance(item.get("amount"), (int, float)) else 0
            by_vendor[vendor] = by_vendor.get(vendor, 0.0) + float(amount)
        top_vendors = sorted(by_vendor.items(), key=lambda pair: pair[1], reverse=True)[:10]
        charts.append(
            {
                "id": "amount-by-vendor",
                "type": "bar",
                "title": "Voucher Amount by Vendor",
                "xKey": "vendorName",
                "yKey": "amount",
                "aggregation": "sum",
                "series": [{"x": vendor, "y": amount} for vendor, amount in top_vendors],
            }
        )

    if "line" in chart_types:
        by_month: dict[str, float] = {}
        for item in rows:
            date_value = str(item.get("transactionDate") or "")
            month = date_value[:7] if len(date_value) >= 7 else "Unknown"
            amount = item.get("amount") if isinstance(item.get("amount"), (int, float)) else 0
            by_month[month] = by_month.get(month, 0.0) + float(amount)
        line_series = [{"x": month, "y": total} for month, total in sorted(by_month.items())]
        charts.append(
            {
                "id": "amount-over-time",
                "type": "line",
                "title": "Voucher Amount Trend",
                "xKey": "transactionDate",
                "yKey": "amount",
                "aggregation": "sum",
                "dateGrain": "month",
                "series": line_series,
            }
        )

    if "scatter" in chart_types:
        scatter_points = []
        for item in rows[:120]:
            amount = item.get("amount")
            if not isinstance(amount, (int, float)):
                continue
            scatter_points.append(
                {
                    "x": item.get("transactionDate") or "",
                    "y": amount,
                    "vendorName": item.get("vendorName") or "",
                    "status": item.get("status") or "",
                    "voucherId": item.get("voucherId") or item.get("invoiceNumber") or "",
                }
            )
        charts.append(
            {
                "id": "amount-scatter",
                "type": "scatter",
                "title": "Voucher Amount Distribution by Date",
                "xKey": "transactionDate",
                "yKey": "amount",
                "series": scatter_points,
            }
        )

    if "box" in chart_types:
        charts.append(
            {
                "id": "amount-box",
                "type": "box",
                "title": "Voucher Amount Box and Whisker",
                "yKey": "amount",
                "stats": {
                    "min": sorted_amounts[0] if sorted_amounts else 0,
                    "q1": percentile(sorted_amounts, 0.25),
                    "median": percentile(sorted_amounts, 0.5),
                    "q3": percentile(sorted_amounts, 0.75),
                    "max": sorted_amounts[-1] if sorted_amounts else 0,
                },
            }
        )

    return {
        "source": search_response.get("source"),
        "rowCount": len(rows),
        "appliedFilters": search_response.get("appliedFilters", {}),
        "rows": rows,
        "charts": charts,
    }


def profile_vouchers_internal(payload: dict[str, Any]) -> dict[str, Any]:
    records, source = load_vouchers()
    has_filters = any(v for k, v in payload.items() if k not in ("top", "skip") and v)
    if has_filters:
        filtered = [normalize_record(r) for r in records if matches_filters(r, payload)]
    else:
        filtered = [normalize_record(r) for r in records]

    amounts = [r["amount"] for r in filtered if isinstance(r.get("amount"), (int, float))]
    sorted_amounts = sorted(amounts)
    dates = sorted(r.get("transactionDate", "") for r in filtered if r.get("transactionDate"))
    mean_amount = sum(amounts) / len(amounts) if amounts else 0
    std_dev = (sum((a - mean_amount) ** 2 for a in amounts) / len(amounts)) ** 0.5 if amounts else 0

    def top_values(key: str, limit: int = 10) -> list[list]:
        counts: dict[str, int] = {}
        for r in filtered:
            val = r.get(key, "") or "Unknown"
            counts[val] = counts.get(val, 0) + 1
        return [[k, v] for k, v in sorted(counts.items(), key=lambda x: x[1], reverse=True)[:limit]]

    def dim_card(key: str) -> int:
        return len(set(r.get(key, "") for r in filtered if r.get(key)))

    vendor_amounts: dict[str, float] = {}
    for r in filtered:
        v = r.get("vendorName", "Unknown")
        vendor_amounts[v] = vendor_amounts.get(v, 0) + (r.get("amount", 0) if isinstance(r.get("amount"), (int, float)) else 0)
    top_vendors_by_amount = sorted(vendor_amounts.items(), key=lambda x: x[1], reverse=True)[:10]

    return {
        "source": source,
        "totalRecords": len(filtered),
        "dateRange": {
            "earliest": dates[0] if dates else None,
            "latest": dates[-1] if dates else None,
        },
        "amountSummary": {
            "total": round(sum(amounts), 2),
            "mean": round(mean_amount, 2),
            "median": percentile(sorted_amounts, 0.5),
            "p90": percentile(sorted_amounts, 0.9),
            "min": sorted_amounts[0] if sorted_amounts else 0,
            "max": sorted_amounts[-1] if sorted_amounts else 0,
            "stdDev": round(std_dev, 2),
        },
        "distributions": {
            "status": top_values("status"),
            "currency": top_values("currency"),
            "paymentMethod": top_values("paymentMethod"),
            "vendor": top_values("vendorName"),
            "bureau": top_values("bureau"),
            "organization": top_values("organization"),
            "project": top_values("project"),
            "disbursingOffice": top_values("disbursingOffice"),
        },
        "topVendorsByAmount": [{"vendor": v, "totalAmount": round(a, 2)} for v, a in top_vendors_by_amount],
        "dimensionCardinality": {
            "vendors": dim_card("vendorName"),
            "statuses": dim_card("status"),
            "currencies": dim_card("currency"),
            "paymentMethods": dim_card("paymentMethod"),
            "bureaus": dim_card("bureau"),
            "organizations": dim_card("organization"),
            "projects": dim_card("project"),
            "disbursingOffices": dim_card("disbursingOffice"),
        },
    }


def analyze_vouchers_internal(payload: dict[str, Any]) -> dict[str, Any]:
    records, source = load_vouchers()
    has_filters = any(v for k, v in payload.items() if k not in ("top", "skip") and v)
    if has_filters:
        filtered = [normalize_record(r) for r in records if matches_filters(r, payload)]
    else:
        filtered = [normalize_record(r) for r in records]
    records_all = filtered

    amounts = [r["amount"] for r in records_all if isinstance(r.get("amount"), (int, float))]
    sorted_amounts = sorted(amounts)
    if not amounts:
        return {
            "source": source,
            "totalRecords": 0,
            "appliedFilters": build_applied_filters(payload),
            "statistics": {},
            "outlierCount": 0,
            "outliers": [],
            "records": [],
            "groupAnalysis": [],
            "timeSeriesAnomalies": [],
        }

    q1 = percentile(sorted_amounts, 0.25)
    q3 = percentile(sorted_amounts, 0.75)
    iqr = q3 - q1
    lower_fence = q1 - 1.5 * iqr
    upper_fence = q3 + 1.5 * iqr
    mean = sum(amounts) / len(amounts)
    std_dev = (sum((a - mean) ** 2 for a in amounts) / len(amounts)) ** 0.5

    analyzed_records = []
    outlier_records = []
    for r in records_all:
        amount = r.get("amount", 0)
        is_numeric = isinstance(amount, (int, float))
        is_outlier = is_numeric and (amount < lower_fence or amount > upper_fence)
        z_score = round((amount - mean) / std_dev, 2) if std_dev > 0 and is_numeric else 0.0
        entry = {**r, "isOutlier": is_outlier, "zScore": z_score}
        analyzed_records.append(entry)
        if is_outlier:
            outlier_records.append(entry)

    # Per-vendor group analysis
    vendor_groups: dict[str, list[float]] = {}
    for r in records_all:
        vendor = r.get("vendorName", "Unknown")
        vendor_groups.setdefault(vendor, []).append(r.get("amount", 0) if isinstance(r.get("amount"), (int, float)) else 0)

    group_stats = []
    for vendor, grp in vendor_groups.items():
        grp_mean = sum(grp) / len(grp) if grp else 0
        group_stats.append({
            "group": vendor,
            "count": len(grp),
            "total": round(sum(grp), 2),
            "mean": round(grp_mean, 2),
            "min": round(min(grp), 2) if grp else 0,
            "max": round(max(grp), 2) if grp else 0,
        })
    group_stats.sort(key=lambda x: x["mean"], reverse=True)

    # Monthly time-series anomaly detection
    monthly_totals: dict[str, float] = {}
    for r in records_all:
        date_str = str(r.get("transactionDate", ""))
        month = date_str[:7] if len(date_str) >= 7 else ""
        if month:
            monthly_totals[month] = monthly_totals.get(month, 0) + (r.get("amount", 0) if isinstance(r.get("amount"), (int, float)) else 0)

    monthly_sorted = sorted(monthly_totals.items())
    monthly_values = [v for _, v in monthly_sorted]
    monthly_mean = sum(monthly_values) / len(monthly_values) if monthly_values else 0
    monthly_std = (sum((v - monthly_mean) ** 2 for v in monthly_values) / len(monthly_values)) ** 0.5 if monthly_values else 0

    monthly_anomalies = []
    for month, total in monthly_sorted:
        z = (total - monthly_mean) / monthly_std if monthly_std > 0 else 0
        if abs(z) > 1.5:
            monthly_anomalies.append({"month": month, "total": round(total, 2), "zScore": round(z, 2)})

    outlier_records.sort(key=lambda x: abs(x.get("zScore", 0)), reverse=True)

    return {
        "source": source,
        "totalRecords": len(records_all),
        "appliedFilters": build_applied_filters(payload),
        "statistics": {
            "mean": round(mean, 2),
            "median": percentile(sorted_amounts, 0.5),
            "stdDev": round(std_dev, 2),
            "q1": round(q1, 2),
            "q3": round(q3, 2),
            "iqr": round(iqr, 2),
            "lowerFence": round(lower_fence, 2),
            "upperFence": round(upper_fence, 2),
            "min": sorted_amounts[0],
            "max": sorted_amounts[-1],
        },
        "outlierCount": len(outlier_records),
        "outliers": outlier_records[:20],
        "records": analyzed_records,
        "groupAnalysis": group_stats[:15],
        "timeSeriesAnomalies": monthly_anomalies,
    }


def get_voucher_internal(payload: dict[str, Any]) -> dict[str, Any]:
    records, source = load_vouchers()
    voucher_id = str(payload.get("voucherId") or "").strip().lower()
    invoice_number = str(payload.get("invoiceNumber") or payload.get("invoiceName") or "").strip().lower()

    match = None
    for record in records:
        normalized = normalize_record(record)
        normalized_voucher = normalized.get("voucherId", "").strip().lower()
        normalized_invoice = normalized.get("invoiceNumber", "").strip().lower()

        voucher_match = voucher_id and normalized_voucher == voucher_id
        invoice_match = invoice_number and normalized_invoice == invoice_number
        if voucher_match or invoice_match:
            match = normalized
            break

    applied_filters = {
        "voucherId": payload.get("voucherId"),
        "invoiceNumber": payload.get("invoiceNumber") or payload.get("invoiceName")
    }

    return {
        "source": source,
        "count": 1 if match else 0,
        "results": [match] if match else [],
        "appliedFilters": applied_filters,
        "nextSuggestedFilters": [] if match else ["Try voucher-search with vendorName/date range/amount range"]
    }


@app.route(route="voucher-get", methods=["POST"])
def voucher_get(req: func.HttpRequest) -> func.HttpResponse:
    try:
        payload = req.get_json()
    except ValueError:
        payload = {}

    if not (payload.get("voucherId") or payload.get("invoiceNumber") or payload.get("invoiceName")):
        return func.HttpResponse(
            json.dumps({"error": "voucherId or invoiceNumber is required"}),
            mimetype="application/json",
            status_code=400
        )

    response_body = get_voucher_internal(payload)
    return func.HttpResponse(json.dumps(response_body), mimetype="application/json", status_code=200)


@app.route(route="voucher-search", methods=["POST"])
def voucher_search(req: func.HttpRequest) -> func.HttpResponse:
    try:
        payload = req.get_json()
    except ValueError:
        payload = {}

    response_body = search_vouchers_internal(payload)
    return func.HttpResponse(json.dumps(response_body), mimetype="application/json", status_code=200)


@app.route(route="invoice-search", methods=["POST"])
def invoice_search(req: func.HttpRequest) -> func.HttpResponse:
    try:
        payload = req.get_json()
    except ValueError:
        payload = {}

    response_body = search_vouchers_internal(payload)
    return func.HttpResponse(json.dumps(response_body), mimetype="application/json", status_code=200)


@app.route(route="voucher-dashboard", methods=["POST"])
def voucher_dashboard(req: func.HttpRequest) -> func.HttpResponse:
    try:
        payload = req.get_json()
    except ValueError:
        payload = {}

    response_body = build_dashboard_internal(payload)
    return func.HttpResponse(json.dumps(response_body), mimetype="application/json", status_code=200)


@app.route(route="voucher-profile", methods=["POST"])
def voucher_profile(req: func.HttpRequest) -> func.HttpResponse:
    try:
        payload = req.get_json()
    except ValueError:
        payload = {}

    response_body = profile_vouchers_internal(payload)
    return func.HttpResponse(json.dumps(response_body), mimetype="application/json", status_code=200)


@app.route(route="voucher-analyze", methods=["POST"])
def voucher_analyze(req: func.HttpRequest) -> func.HttpResponse:
    try:
        payload = req.get_json()
    except ValueError:
        payload = {}

    response_body = analyze_vouchers_internal(payload)
    return func.HttpResponse(json.dumps(response_body), mimetype="application/json", status_code=200)


def save_attachment_local(conversation_id: str, file_name: str, content_type: str, raw_bytes: bytes) -> dict[str, Any]:
    folder = Path(__file__).parent / "local_storage" / conversation_id
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{uuid.uuid4()}-{file_name}"
    target.write_bytes(raw_bytes)
    return {
        "conversationId": conversation_id,
        "fileName": file_name,
        "contentType": content_type,
        "storage": "local",
        "path": str(target)
    }


def save_attachment_blob(conversation_id: str, file_name: str, content_type: str, raw_bytes: bytes) -> dict[str, Any]:
    container = os.getenv("AZURE_STORAGE_CONTAINER", "data-files").strip()

    service = _get_blob_service()
    if not service:
        return save_attachment_local(conversation_id, file_name, content_type, raw_bytes)

    blob_name = f"attachments/{conversation_id}/{uuid.uuid4()}-{file_name}"
    container_client = service.get_container_client(container)
    if not container_client.exists():
        container_client.create_container()

    blob_client = container_client.get_blob_client(blob_name)
    blob_client.upload_blob(raw_bytes, overwrite=True, content_settings=ContentSettings(content_type=content_type))

    return {
        "conversationId": conversation_id,
        "fileName": file_name,
        "contentType": content_type,
        "storage": "azure-blob",
        "container": container,
        "blobName": blob_name,
        "url": blob_client.url
    }


@app.route(route="attachments", methods=["POST"])
def attachments(req: func.HttpRequest) -> func.HttpResponse:
    try:
        payload = req.get_json()
    except ValueError:
        return func.HttpResponse(json.dumps({"error": "Request body must be valid JSON"}), mimetype="application/json", status_code=400)

    conversation_id = (payload.get("conversationId") or "").strip()
    file_name = (payload.get("fileName") or "").strip()
    content_type = (payload.get("contentType") or "application/octet-stream").strip()
    base64_data = (payload.get("base64Data") or "").strip()

    if not conversation_id or not file_name or not base64_data:
        return func.HttpResponse(
            json.dumps({"error": "conversationId, fileName, and base64Data are required"}),
            mimetype="application/json",
            status_code=400
        )

    try:
        raw_bytes = base64.b64decode(base64_data)
    except Exception:
        return func.HttpResponse(json.dumps({"error": "base64Data is not valid base64"}), mimetype="application/json", status_code=400)

    try:
        attachment = save_attachment_blob(conversation_id, file_name, content_type, raw_bytes)
    except Exception as error:
        return func.HttpResponse(json.dumps({"error": f"failed to save attachment: {error}"}), mimetype="application/json", status_code=500)

    return func.HttpResponse(json.dumps(attachment), mimetype="application/json", status_code=200)