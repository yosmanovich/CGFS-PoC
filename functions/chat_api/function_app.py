import json
import os
import re
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

import azure.functions as func
import requests
from importlib.metadata import version as package_version

try:
    from azure.cosmos import CosmosClient, PartitionKey
except ImportError:  # pragma: no cover
    CosmosClient = None
    PartitionKey = None

try:
    from azure.identity import AzureCliCredential, ChainedTokenCredential, DefaultAzureCredential, ManagedIdentityCredential
    from azure.ai.projects import AIProjectClient
except ImportError:  # pragma: no cover
    AzureCliCredential = None
    ChainedTokenCredential = None
    DefaultAzureCredential = None
    ManagedIdentityCredential = None
    AIProjectClient = None


app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)
executor = ThreadPoolExecutor(max_workers=4)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class InMemoryStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._operations: dict[str, dict[str, Any]] = {}
        self._messages: dict[str, list[dict[str, Any]]] = {}

    def append_message(self, conversation_id: str, role: str, content: str, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        item = {
            "id": str(uuid.uuid4()),
            "conversationId": conversation_id,
            "role": role,
            "content": content,
            "metadata": metadata or {},
            "createdAt": utc_now_iso(),
            "type": "message"
        }
        with self._lock:
            self._messages.setdefault(conversation_id, []).append(item)
        return item

    def get_messages(self, conversation_id: str, limit: int = 40) -> list[dict[str, Any]]:
        with self._lock:
            all_messages = self._messages.get(conversation_id, [])
            return all_messages[-limit:]

    def create_operation(self, operation: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._operations[operation["id"]] = operation
        return operation

    def get_operation(self, operation_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._operations.get(operation_id)

    def update_operation(self, operation_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            current = self._operations.get(operation_id)
            if not current:
                return None
            current.update(updates)
            current["updatedAt"] = utc_now_iso()
            self._operations[operation_id] = current
            return current


class CosmosStore:
    def __init__(self) -> None:
        if CosmosClient is None:
            raise RuntimeError("azure-cosmos package is not installed")

        endpoint = os.getenv("COSMOS_ENDPOINT", "")
        key = os.getenv("COSMOS_KEY", "")
        database_name = os.getenv("COSMOS_DATABASE", "chatdb")
        container_name = os.getenv("COSMOS_CONTAINER", "conversations")

        if not endpoint or not key:
            raise RuntimeError("COSMOS_ENDPOINT and COSMOS_KEY must be set")

        client = CosmosClient(endpoint, credential=key)
        database = client.create_database_if_not_exists(id=database_name)
        self._container = database.create_container_if_not_exists(id=container_name, partition_key=PartitionKey(path="/conversationId"))

    def append_message(self, conversation_id: str, role: str, content: str, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        item = {
            "id": str(uuid.uuid4()),
            "conversationId": conversation_id,
            "type": "message",
            "role": role,
            "content": content,
            "metadata": metadata or {},
            "createdAt": utc_now_iso()
        }
        self._container.upsert_item(item)
        return item

    def get_messages(self, conversation_id: str, limit: int = 40) -> list[dict[str, Any]]:
        query = "SELECT * FROM c WHERE c.conversationId = @conversationId AND c.type = 'message' ORDER BY c.createdAt"
        items = list(
            self._container.query_items(
                query=query,
                parameters=[{"name": "@conversationId", "value": conversation_id}],
                partition_key=conversation_id
            )
        )
        return items[-limit:]

    def create_operation(self, operation: dict[str, Any]) -> dict[str, Any]:
        operation["type"] = "operation"
        self._container.upsert_item(operation)
        return operation

    def get_operation(self, operation_id: str) -> dict[str, Any] | None:
        query = "SELECT * FROM c WHERE c.id = @id AND c.type = 'operation'"
        items = list(self._container.query_items(query=query, parameters=[{"name": "@id", "value": operation_id}], enable_cross_partition_query=True))
        return items[0] if items else None

    def update_operation(self, operation_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        operation = self.get_operation(operation_id)
        if not operation:
            return None
        operation.update(updates)
        operation["updatedAt"] = utc_now_iso()
        self._container.upsert_item(operation)
        return operation


_store_instance: InMemoryStore | CosmosStore | None = None


def get_store() -> InMemoryStore | CosmosStore:
    global _store_instance
    if _store_instance is not None:
        return _store_instance

    if os.getenv("COSMOS_ENDPOINT") and os.getenv("COSMOS_KEY") and CosmosClient is not None:
        try:
            _store_instance = CosmosStore()
            return _store_instance
        except Exception:
            pass

    _store_instance = InMemoryStore()
    return _store_instance


def parse_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = re.sub(r"[^\d.-]", "", str(value))
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def safe_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def reply_contains_voucher_rows(reply: str) -> bool:
    if re.search(r"\bV\d{4}-\d{6}\b", reply):
        return True
    if len(re.findall(r"\b20\d{2}-\d{2}-\d{2}\b", reply)) >= 2 and len(re.findall(r"\$\d", reply)) >= 2:
        return True
    return False


def sanitize_reply_consistency(reply: str) -> str:
    no_match_pattern = re.compile(r"(?is)no\s+(?:matching\s+)?(?:vouchers?|invoices?).*?found[^.\n]*[.\n]?")
    if not no_match_pattern.search(reply):
        return reply
    if not reply_contains_voucher_rows(reply):
        return reply

    return no_match_pattern.sub("Matching vouchers were found. See details below.\n", reply, count=1)


def get_latest_tool_result(messages: list[dict[str, Any]]) -> dict[str, Any] | None:
    for msg in reversed(messages):
        metadata = msg.get("metadata") or {}
        tool_result = metadata.get("toolResult") or {}
        if isinstance(tool_result, dict) and (
            "results" in tool_result or "submittedFilters" in tool_result or "appliedFilters" in tool_result
        ):
            return tool_result
    return None


def is_context_break(message: str, current_filters: dict[str, Any], prior_filters: dict[str, Any]) -> bool:
    """Detect when the user is starting a completely new query rather than refining.

    A context break occurs when the new message supplies its own primary search
    dimensions (date range, vendor, amount range) that would fully replace — not
    augment — the prior context.  Key signals:
    - New date range supplied when prior also had a date range
    - Message explicitly requests a fresh dataset ("new", "different", "instead",
      "start over", "fresh", "separate")
    - No reference words (those/them/these/same/it) anchoring to prior results
    """
    lowered = message.lower()

    # Explicit break language
    if re.search(r"\b(new|different|instead|start\s+over|fresh|separate|unrelated|another\s+set|forget|reset)\b", lowered):
        return True

    # Reference words anchor to prior context — not a break
    has_reference = bool(re.search(r"\b(those|them|that|these|this|same|it)\b", lowered))
    if has_reference:
        return False

    # If the new query specifies a date range AND the prior also had one,
    # the user is replacing the window, not refining
    new_has_dates = bool(current_filters.get("dateFrom") or current_filters.get("dateTo"))
    prior_has_dates = bool(prior_filters.get("dateFrom") or prior_filters.get("dateTo"))
    if new_has_dates and prior_has_dates:
        return True

    # If the new query specifies a vendor AND the prior had a different vendor
    new_vendor = (current_filters.get("vendorName") or "").strip().lower()
    prior_vendor = (prior_filters.get("vendorName") or "").strip().lower()
    if new_vendor and prior_vendor and new_vendor != prior_vendor:
        return True

    return False


def is_contextual_invoice_followup(message: str, latest_tool_result: dict[str, Any] | None, current_filters: dict[str, Any] | None = None) -> bool:
    if not latest_tool_result:
        return False

    lowered = message.lower()
    reference_like = bool(re.search(r"\b(those|them|that|these|this|same|it|limit|now|also|only|keep|narrow|refine)\b", lowered))
    filter_like = bool(
        re.search(
            r"\b(last|past|previous|this|between|from|to|over|under|above|below|greater|less|vendor|supplier|payee|status|currency|usd|eur|gbp|jpy|cad|aud|paid|unpaid|pending|month|months|year|years|days|weeks)\b",
            lowered,
        )
    )
    has_exact_id = bool(re.search(r"\b(invoice|inv|voucher)\s*#?\s*[A-Za-z0-9\-_/]{3,}", message, flags=re.IGNORECASE))
    filter_only_followup = filter_like and not has_exact_id

    if not (reference_like or filter_only_followup):
        return False

    # Even if it looks like a follow-up, check for context break
    effective_filters = current_filters or {}
    prior_filters = latest_tool_result.get("submittedFilters") or latest_tool_result.get("appliedFilters") or {}
    if is_context_break(message, effective_filters, prior_filters):
        return False

    return True


def is_set_query_intent(message: str, filters: dict[str, Any] | None = None) -> bool:
    lowered = message.lower()
    plural_or_bulk = bool(re.search(r"\b(all|list|show|find|vouchers|invoices|records|rows|results)\b", lowered))
    range_or_window = bool(
        re.search(
            r"\b(over|under|above|below|between|from|to|last|past|previous|this|month|months|year|years|days|weeks|status|vendor|currency|payment method|disbursing office|bank|bank name|project|bureau|organization|appropriation|allotment|function|object|reporting category|voucher type)\b",
            lowered,
        )
    )
    if plural_or_bulk and range_or_window:
        return True

    if filters:
        if any(
            key in filters
            for key in [
                "amountMin",
                "amountMax",
                "dateFrom",
                "dateTo",
                "vendorName",
                "currency",
                "status",
                "paymentMethod",
                "disbursingOffice",
                "bankName",
                "project",
                "bureau",
                "agencyBureau",
                "organization",
                "appropriation",
                "allotment",
                "opAllowance",
                "functionCode",
                "objectCode",
                "reportingCategory",
                "voucherTypeName",
            ]
        ):
            return True

    return False


def sanitize_merged_filters(message: str, merged_filters: dict[str, Any], current_filters: dict[str, Any]) -> dict[str, Any]:
    merged = dict(merged_filters)
    current_has_exact_id = bool(current_filters.get("voucherId") or current_filters.get("invoiceNumber"))

    if not current_has_exact_id and is_set_query_intent(message, current_filters):
        merged.pop("voucherId", None)
        merged.pop("invoiceNumber", None)

    return merged


def merge_with_prior_filters(message: str, latest_tool_result: dict[str, Any] | None, current_filters: dict[str, Any] | None = None) -> dict[str, Any]:
    current_filters = current_filters or {}
    if not latest_tool_result:
        return current_filters

    prior_filters = latest_tool_result.get("submittedFilters") or latest_tool_result.get("appliedFilters") or {}
    if not isinstance(prior_filters, dict) or not prior_filters:
        return current_filters

    # If this is a context break, don't merge — use fresh filters only
    if is_context_break(message, current_filters, prior_filters):
        print(f"Context break detected — using fresh filters: {current_filters}")
        return current_filters

    explicit_top = bool(re.search(r"\b(all|everything|entire|full\s+list|top\s*\d+|first\s*\d+)\b", message, flags=re.IGNORECASE))

    merged: dict[str, Any] = dict(prior_filters)
    if "query" in merged:
        merged.pop("query", None)

    if not explicit_top and current_filters.get("top") == 8 and "top" in merged:
        current_filters.pop("top", None)

    merged.update(current_filters)
    return sanitize_merged_filters(message, merged, current_filters)


def percentile(sorted_values: list[float], p: float) -> float:
    if not sorted_values:
        return 0.0
    index = (len(sorted_values) - 1) * p
    lower = int(index)
    upper = min(lower + 1, len(sorted_values) - 1)
    weight = index - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


def build_dashboard_payload(rows: list[dict[str, Any]], user_message: str) -> dict[str, Any]:
    chart_types: list[str] = []
    lowered = user_message.lower()
    for chart_type in ["line", "bar", "scatter", "box"]:
        if chart_type in lowered:
            chart_types.append(chart_type)
    if not chart_types:
        chart_types = ["bar", "line", "scatter", "box"]

    def pick_value(*values: Any, default: str = "") -> str:
        for value in values:
            if value is None:
                continue
            if isinstance(value, str):
                stripped = value.strip()
                if stripped:
                    return stripped
                continue
            return str(value)
        return default

    normalized_rows: list[dict[str, Any]] = []
    for row in rows[:200]:
        amount = parse_float(row.get("amount"))
        raw = row.get("raw") if isinstance(row.get("raw"), dict) else {}
        disbursing_office = pick_value(
            row.get("disbursingOffice"),
            raw.get("disbursingOffice"),
            raw.get("Disbursing Office"),
            default="Unknown",
        )
        bank_name = pick_value(
            row.get("bankName"),
            raw.get("bankName"),
            raw.get("Bank Name"),
            default="Unknown",
        )
        project = pick_value(row.get("project"), raw.get("project"), raw.get("Project"), default="Unknown")
        bureau = pick_value(row.get("bureau"), raw.get("bureau"), raw.get("Bureau"), default="Unknown")
        agency_bureau = pick_value(
            row.get("agencyBureau"),
            raw.get("agencyBureau"),
            raw.get("Agency Bureau"),
            default="Unknown",
        )
        organization = pick_value(
            row.get("organization"),
            raw.get("organization"),
            raw.get("Organization"),
            default="Unknown",
        )
        appropriation = pick_value(
            row.get("appropriation"),
            raw.get("appropriation"),
            raw.get("Appropriation"),
            default="Unknown",
        )
        allotment = pick_value(row.get("allotment"), raw.get("allotment"), raw.get("Allotment"), default="Unknown")
        op_allowance = pick_value(
            row.get("opAllowance"),
            raw.get("opAllowance"),
            raw.get("Op Allowance"),
            default="Unknown",
        )
        function_code = pick_value(
            row.get("functionCode"),
            raw.get("functionCode"),
            raw.get("Function"),
            default="Unknown",
        )
        object_code = pick_value(
            row.get("objectCode"),
            raw.get("objectCode"),
            raw.get("Object"),
            default="Unknown",
        )
        reporting_category = pick_value(
            row.get("reportingCategory"),
            raw.get("reportingCategory"),
            raw.get("Reporting Category"),
            default="Unknown",
        )
        voucher_type_name = pick_value(
            row.get("voucherTypeName"),
            raw.get("voucherTypeName"),
            raw.get("Voucher Type Name"),
            default="Unknown",
        )
        normalized_rows.append(
            {
                "voucherId": row.get("voucherId") or row.get("invoiceNumber") or row.get("recordId") or "",
                "invoiceNumber": row.get("invoiceNumber") or "",
                "vendorName": row.get("vendorName") or "Unknown",
                "disbursingOffice": disbursing_office,
                "bankName": bank_name,
                "project": project,
                "bureau": bureau,
                "agencyBureau": agency_bureau,
                "organization": organization,
                "appropriation": appropriation,
                "allotment": allotment,
                "opAllowance": op_allowance,
                "functionCode": function_code,
                "objectCode": object_code,
                "reportingCategory": reporting_category,
                "voucherTypeName": voucher_type_name,
                "status": row.get("status") or "Unknown",
                "currency": row.get("currency") or "USD",
                "paymentMethod": row.get("paymentMethod") or "",
                "transactionDate": row.get("transactionDate") or "",
                "amount": amount if amount is not None else 0.0,
            }
        )

    amounts = [item["amount"] for item in normalized_rows if isinstance(item.get("amount"), (int, float))]
    sorted_amounts = sorted(amounts)

    chart_defs: list[dict[str, Any]] = []
    bar_group_key = "vendorName"
    bar_title = "Voucher Amount by Vendor"
    if re.search(r"\bdisbursing\s+office\b", lowered):
        bar_group_key = "disbursingOffice"
        bar_title = "Voucher Amount by Disbursing Office"
    elif re.search(r"\bproject\b", lowered):
        bar_group_key = "project"
        bar_title = "Voucher Amount by Project"
    elif re.search(r"\bbureau\b", lowered):
        bar_group_key = "bureau"
        bar_title = "Voucher Amount by Bureau"
    elif re.search(r"\borganization\b", lowered):
        bar_group_key = "organization"
        bar_title = "Voucher Amount by Organization"
    elif re.search(r"\bbank\s+name\b|\bby\s+bank\b|\bbank\b", lowered):
        bar_group_key = "bankName"
        bar_title = "Voucher Amount by Bank Name"
    elif re.search(r"\bpayment\s+method\b", lowered):
        bar_group_key = "paymentMethod"
        bar_title = "Voucher Amount by Payment Method"
    elif re.search(r"\bstatus\b", lowered):
        bar_group_key = "status"
        bar_title = "Voucher Amount by Status"

    if "bar" in chart_types:
        chart_defs.append(
            {
                "id": "amount-by-vendor",
                "type": "bar",
                "title": bar_title,
                "xKey": bar_group_key,
                "yKey": "amount",
                "aggregation": "sum",
                "limit": 8,
            }
        )
    if "line" in chart_types:
        chart_defs.append(
            {
                "id": "amount-over-time",
                "type": "line",
                "title": "Voucher Amount Trend",
                "xKey": "transactionDate",
                "yKey": "amount",
                "aggregation": "sum",
                "dateGrain": "month",
            }
        )
    if "scatter" in chart_types:
        chart_defs.append(
            {
                "id": "amount-scatter",
                "type": "scatter",
                "title": "Voucher Amount Distribution by Date",
                "xKey": "transactionDate",
                "yKey": "amount",
            }
        )
    if "box" in chart_types:
        chart_defs.append(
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
        "title": "Voucher Data Dashboard",
        "description": "Interactive voucher visualization generated from the current retrieval results.",
        "generatedAt": utc_now_iso(),
        "rowCount": len(normalized_rows),
        "rows": normalized_rows,
        "filters": [
            {"id": "voucherId", "label": "Voucher ID", "type": "select"},
            {"id": "invoiceNumber", "label": "Invoice Number", "type": "select"},
            {"id": "vendorName", "label": "Vendor", "type": "select"},
            {"id": "bankName", "label": "Bank Name", "type": "select"},
            {"id": "disbursingOffice", "label": "Disbursing Office", "type": "select"},
            {"id": "project", "label": "Project", "type": "select"},
            {"id": "bureau", "label": "Bureau", "type": "select"},
            {"id": "agencyBureau", "label": "Agency Bureau", "type": "select"},
            {"id": "organization", "label": "Organization", "type": "select"},
            {"id": "appropriation", "label": "Appropriation", "type": "select"},
            {"id": "allotment", "label": "Allotment", "type": "select"},
            {"id": "opAllowance", "label": "Op Allowance", "type": "select"},
            {"id": "functionCode", "label": "Function", "type": "select"},
            {"id": "objectCode", "label": "Object", "type": "select"},
            {"id": "reportingCategory", "label": "Reporting Category", "type": "select"},
            {"id": "voucherTypeName", "label": "Voucher Type", "type": "select"},
            {"id": "paymentMethod", "label": "Payment Method", "type": "select"},
            {"id": "status", "label": "Status", "type": "select"},
            {"id": "currency", "label": "Currency", "type": "select"},
            {"id": "dateFrom", "label": "Date From", "type": "date"},
            {"id": "dateTo", "label": "Date To", "type": "date"},
            {"id": "amountMin", "label": "Amount Min", "type": "number"},
            {"id": "amountMax", "label": "Amount Max", "type": "number"},
        ],
        "charts": chart_defs,
    }


def summarize_tool_payload(tool_payload: dict[str, Any]) -> str:
    applied_filters = tool_payload.get("appliedFilters") or {}

    filter_parts: list[str] = []
    ordered_keys = [
        "query",
        "vendorName",
        "voucherId",
        "invoiceNumber",
        "currency",
        "status",
        "dateFrom",
        "dateTo",
        "amountMin",
        "amountMax",
    ]
    for key in ordered_keys:
        value = applied_filters.get(key)
        if value in (None, ""):
            continue
        filter_parts.append(f"{key}={value}")

    filters_line = (
        "Applied filters: " + ", ".join(filter_parts)
        if filter_parts
        else "Applied filters: none"
    )

    results = tool_payload.get("results", [])
    total_count = tool_payload.get("count")
    shown_count = len(results)
    if not results:
        return f"No matching vouchers/invoices were found by the data tool.\n{filters_line}"

    exact_lookup = bool(applied_filters.get("voucherId") or applied_filters.get("invoiceNumber"))
    if exact_lookup and shown_count == 1:
        item = results[0]
        preferred_order = [
            "recordId",
            "voucherId",
            "invoiceNumber",
            "vendorName",
            "status",
            "currency",
            "amount",
            "paymentMethod",
            "transactionDate",
            "description",
        ]
        ordered_keys = [key for key in preferred_order if key in item]
        ordered_keys.extend([key for key in item.keys() if key not in ordered_keys])

        detail_lines = [
            "| Field | Value |",
            "|---|---|",
        ]
        for key in ordered_keys:
            value = item.get(key)
            value_text = "" if value is None else str(value)
            escaped_value_text = value_text.replace("|", "\\|")
            detail_lines.append(f"| {key} | {escaped_value_text} |")

        count_line = f"Matched: {total_count if isinstance(total_count, int) else shown_count} | Shown: {shown_count}"
        return f"{filters_line}\n{count_line}\n\nTool voucher/invoice match (full details):\n\n" + "\n".join(detail_lines)

    lines = [
        "| Voucher ID | Vendor Name | Amount | Payment Method | Transaction Date |",
        "|---|---|---:|---|---|",
    ]
    for item in results:
        record_id = item.get("voucherId") or item.get("invoiceNumber") or item.get("recordId") or "unknown"
        vendor = str(item.get("vendorName") or "n/a").replace("|", "\\|")
        payment_method = str(item.get("paymentMethod") or "n/a").replace("|", "\\|")
        transaction_date = str(item.get("transactionDate") or "n/a")
        currency = str(item.get("currency") or "").strip()
        amount_value = item.get("amount")
        amount_text = f"{currency} {amount_value}".strip() if amount_value not in (None, "") else "n/a"

        lines.append(
            f"| {record_id} | {vendor} | {amount_text} | {payment_method} | {transaction_date} |"
        )

    count_line = f"Matched: {total_count if isinstance(total_count, int) else shown_count} | Shown: {shown_count}"
    return f"{filters_line}\n{count_line}\n\nTool voucher/invoice matches:\n\n" + "\n".join(lines)


def get_system_prompt() -> str:
    configured = os.getenv("CHAT_SYSTEM_PROMPT", "").strip()
    if configured:
        return configured

    return (
        "You are the invoice assistance agent for the U.S. Department of State, Bureau of the Comptroller and "
        "Global Financial Services (ai-demo). Your job is to help users identify and locate invoices quickly and accurately. "
        "Prioritize structured invoice retrieval using available tools and summarize results clearly. "
        "When requests are ambiguous, ask focused follow-up questions for date range, vendor/customer name, product/service, "
        "invoice number, and amount range. "
        "Never invent invoice data; if records are not found, state that clearly and suggest the next best filter to try. "
        "Keep responses concise, professional, and operationally useful."
    )


def get_foundry_credential() -> Any:
    credential_mode = os.getenv("FOUNDRY_CREDENTIAL_MODE", "azurecli").strip().lower()

    if credential_mode == "azurecli" and AzureCliCredential is not None:
        return AzureCliCredential()

    if credential_mode == "managedidentity" and ManagedIdentityCredential is not None:
        client_id = os.getenv("AZURE_CLIENT_ID", "").strip()
        if client_id:
            return ManagedIdentityCredential(client_id=client_id)
        return ManagedIdentityCredential()

    if DefaultAzureCredential is None:
        raise RuntimeError("No compatible Azure credential type is available")

    return DefaultAzureCredential()


def get_completion_options(model: str, max_tokens: int, temperature: float) -> dict[str, Any]:
    if model.startswith("gpt-5"):
        return {"max_completion_tokens": max_tokens}
    return {"max_tokens": max_tokens, "temperature": temperature}


class FoundryChatClient:
    def __init__(self) -> None:
        self.project_endpoint = os.getenv("FOUNDRY_PROJECT_ENDPOINT", "").strip()
        self.agent_name = os.getenv("FOUNDRY_AGENT_NAME", "").strip()
        self.agent_version = os.getenv("FOUNDRY_AGENT_VERSION", "").strip()
        self.chat_url = os.getenv("FOUNDRY_CHAT_COMPLETIONS_URL", "").strip()
        self.endpoint = os.getenv("FOUNDRY_ENDPOINT", "").strip().rstrip("/")
        self.deployment = os.getenv("FOUNDRY_DEPLOYMENT", "").strip()
        self.api_version = os.getenv("FOUNDRY_API_VERSION", "2024-10-21")
        self.api_key = os.getenv("FOUNDRY_API_KEY", "").strip()
        os.environ["OPENAI_API_VERSION"] = self.api_version

    def _get_project_openai_client(self) -> Any | None:
        if not self.project_endpoint or not self.agent_name:
            return None

        if AIProjectClient is None:
            return None

        project_client = AIProjectClient(endpoint=self.project_endpoint, credential=get_foundry_credential())
        return project_client.get_openai_client()

    def _resolve_url(self) -> str:
        if self.chat_url:
            return self.chat_url
        if self.endpoint and self.deployment:
            return f"{self.endpoint}/openai/deployments/{self.deployment}/chat/completions?api-version={self.api_version}"
        return ""

    def complete(self, conversation_messages: list[dict[str, str]], tool_context: str = "") -> str:
        # Path 1: Foundry agent reference (if agent deployed in project)
        project_client = self._get_project_openai_client()
        if project_client is not None and self.agent_name:
            input_messages = conversation_messages[-12:]
            if tool_context:
                input_messages = input_messages + [{"role": "system", "content": f"Invoice tool context:\n{tool_context}"}]
            try:
                print(f"Foundry client base_url: {getattr(project_client, 'base_url', '<unknown>')}")
                agent_reference: dict[str, Any] = {
                    "type": "agent_reference",
                    "name": self.agent_name
                }
                if self.agent_version:
                    agent_reference["version"] = self.agent_version

                response = project_client.responses.create(
                    input=input_messages,
                    extra_body={
                        "agent_reference": agent_reference
                    }
                )
                output_text = getattr(response, "output_text", "")
                if output_text:
                    return output_text
            except Exception as error:
                print(
                    "Foundry agent invocation failed: "
                    f"endpoint={self.project_endpoint} agent={self.agent_name} version={self.agent_version} error={error}"
                )

        # Path 2: Direct chat completion via project client + model (no agent needed)
        if self.project_endpoint and AIProjectClient is not None:
            try:
                model = os.getenv("FOUNDRY_CLASSIFICATION_MODEL", "gpt-4.1").strip()
                proj_client = AIProjectClient(
                    endpoint=self.project_endpoint,
                    credential=get_foundry_credential(),
                )
                openai_client = proj_client.get_openai_client()

                system_prompt = get_system_prompt()
                chat_messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
                chat_messages.extend(conversation_messages[-12:])
                if tool_context:
                    chat_messages.append({"role": "system", "content": f"Invoice tool context:\n{tool_context}"})

                response = openai_client.chat.completions.create(
                    model=model,
                    messages=chat_messages,
                    **get_completion_options(model, max_tokens=1000, temperature=0.3),
                )
                content = response.choices[0].message.content
                if content:
                    print(f"Chat completion via project client (model={model})")
                    return content
            except Exception as error:
                print(f"Chat completion via project client failed: {error}")

        # Path 3: Direct URL + API key fallback
        system_prompt = get_system_prompt()
        payload_messages = [{"role": "system", "content": system_prompt}]
        payload_messages.extend(conversation_messages[-12:])

        if tool_context:
            payload_messages.append({"role": "system", "content": tool_context})

        url = self._resolve_url()
        if not url or not self.api_key:
            if tool_context:
                return f"I checked the invoice tool results.\n\n{tool_context}"
            return "I can help with invoice lookups. Configure FOUNDRY settings to enable model-based responses."

        response = requests.post(
            url,
            headers={"Content-Type": "application/json", "api-key": self.api_key},
            json={"messages": payload_messages, "temperature": 0.2},
            timeout=40
        )
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]


def classify_intent_with_llm(user_message: str, conversation_messages: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Use the LLM to classify intent and extract filters. Returns None if LLM unavailable."""
    client = FoundryChatClient()

    today_str = datetime.now().strftime("%Y-%m-%d")
    classification_prompt = (
        "You are an intent classifier for a U.S. Government financial voucher analysis system. "
        f"Today's date is {today_str}. Use this to resolve relative dates like "
        "'last 6 months', 'this year', 'past 90 days', etc. into concrete YYYY-MM-DD values.\n\n"
        "Classify the user message into exactly one intent and extract ALL filters mentioned. "
        "IMPORTANT: Extract every filter dimension the user specifies — do not drop any. "
        "If the user mentions a vendor, status, amount, date, bureau, office, currency, or payment method, "
        "include ALL of them in the filters object.\n\n"
        "Intents:\n"
        '- "search": find/list vouchers matching criteria (vendor, date, amount, status, etc.)\n'
        '- "lookup": get details on a specific voucher or invoice by ID\n'
        '- "visualize": create a chart, dashboard, or visualization\n'
        '- "profile": understand/describe/summarize the dataset or a subset\n'
        '- "analyze": detect outliers, anomalies, unusual patterns, statistical assessment\n'
        '- "chat": general conversation not about data operations\n\n'
        "Examples:\n"
        '- "Tell me about the dataset" → intent=profile (summarize all data)\n'
        '- "Summarize the data for bureau 300" → intent=profile, bureau=300\n'
        '- "pending vouchers from Bangkok Regional Finance Center" → intent=search, status=Pending, disbursingOffice=Bangkok Regional Finance Center\n'
        '- "rejected EFT payments over $50K in EUR from bureau 200" → intent=search, status=Rejected, paymentMethod=EFT, amountMin=50000, currency=EUR, bureau=200\n'
        '- "vouchers from the last 6 months" → intent=search, dateFrom=(6 months before today), dateTo=(today)\n'
        '- "Show me a bar chart of spending by vendor" → intent=visualize\n'
        '- "Are there any outliers?" → intent=analyze\n'
        '- "What is a voucher?" → intent=chat (general knowledge, not about querying data)\n\n'
        "Return ONLY valid JSON — no markdown, no explanation:\n"
        "{\n"
        '  "intent": "search|lookup|visualize|profile|analyze|chat",\n'
        '  "filters": {\n'
        '    "vendorName": "string or null",\n'
        '    "voucherId": "string or null",\n'
        '    "invoiceNumber": "string or null",\n'
        '    "status": "string or null",\n'
        '    "currency": "string or null",\n'
        '    "amountMin": "number or null",\n'
        '    "amountMax": "number or null",\n'
        '    "dateFrom": "YYYY-MM-DD or null",\n'
        '    "dateTo": "YYYY-MM-DD or null",\n'
        '    "project": "string or null",\n'
        '    "bureau": "string or null",\n'
        '    "organization": "string or null",\n'
        '    "disbursingOffice": "string or null",\n'
        '    "bankName": "string or null",\n'
        '    "paymentMethod": "string or null",\n'
        '    "top": "number or null"\n'
        "  },\n"
        '  "groupBy": "vendorName|status|bureau|project|organization|bankName|disbursingOffice|paymentMethod or null",\n'
        '  "chartType": "bar|line|scatter|box or null"\n'
        "}"
    )

    messages_payload = [{"role": "system", "content": classification_prompt}]
    for msg in conversation_messages[-4:]:
        if msg.get("role") in ("user", "assistant"):
            messages_payload.append({"role": msg["role"], "content": msg["content"][:300]})
    messages_payload.append({"role": "user", "content": user_message})

    content: str | None = None

    # Path 1: Foundry project OpenAI client (uses Azure CLI / managed identity — no API key needed)
    if client.project_endpoint and AIProjectClient is not None:
        try:
            model = os.getenv("FOUNDRY_CLASSIFICATION_MODEL", "gpt-4.1").strip()
            project_client = AIProjectClient(
                endpoint=client.project_endpoint,
                credential=get_foundry_credential(),
            )
            openai_client = project_client.get_openai_client()
            response = openai_client.chat.completions.create(
                model=model,
                messages=messages_payload,
                **get_completion_options(model, max_tokens=500, temperature=0.0),
            )
            content = response.choices[0].message.content
            print(f"LLM classification via project client (model={model})")
        except Exception as exc:
            print(f"LLM classification via project client failed: {exc}")

    # Path 2: Direct URL + API key fallback
    if content is None:
        url = client._resolve_url()
        if not url or not client.api_key:
            return None
        try:
            resp = requests.post(
                url,
                headers={"Content-Type": "application/json", "api-key": client.api_key},
                json={"messages": messages_payload, "temperature": 0.0, "max_tokens": 500},
                timeout=10,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
        except Exception as exc:
            print(f"LLM classification via direct URL failed: {exc}")
            return None

    if content is None:
        return None

    # Parse structured JSON from LLM response
    try:
        json_match = re.search(r"```(?:json)?\s*(.*?)\s*```", content, re.DOTALL)
        if json_match:
            content = json_match.group(1)
        result = json.loads(content)
        if isinstance(result, dict) and "intent" in result:
            filters = result.get("filters") or {}
            result["filters"] = {k: v for k, v in filters.items() if v is not None}
            return result
    except Exception as exc:
        print(f"LLM classification JSON parse failed: {exc}")
    return None


def build_llm_filters(llm_result: dict[str, Any]) -> dict[str, Any]:
    """Convert LLM classification result into the filter dict format used by tool calls."""
    filters = dict(llm_result.get("filters") or {})
    if not filters.get("top"):
        intent = llm_result.get("intent", "")
        if intent == "search":
            filters.setdefault("top", 20)
        elif intent in ("profile", "analyze"):
            filters.setdefault("top", 200)
    return filters


def call_profile_tool(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    profile_url = os.getenv("DATA_TOOL_VOUCHER_PROFILE_URL", "http://localhost:7072/api/voucher-profile")
    response = requests.post(
        profile_url,
        headers={"Content-Type": "application/json"},
        json=payload or {},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def call_analyze_tool(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    analyze_url = os.getenv("DATA_TOOL_VOUCHER_ANALYZE_URL", "http://localhost:7072/api/voucher-analyze")
    response = requests.post(
        analyze_url,
        headers={"Content-Type": "application/json"},
        json=payload or {},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def format_profile_narrative(profile: dict[str, Any]) -> str:
    total = profile.get("totalRecords", 0)
    dr = profile.get("dateRange", {})
    amt = profile.get("amountSummary", {})
    dims = profile.get("dimensionCardinality", {})
    distros = profile.get("distributions", {})
    top_vendors = profile.get("topVendorsByAmount", [])

    lines = [f"**Dataset Profile — {total} voucher records**\n"]

    if dr.get("earliest") and dr.get("latest"):
        lines.append(f"**Date range:** {dr['earliest']} to {dr['latest']}")

    if amt:
        lines.append(
            f"**Amount summary:** Total ${amt.get('total', 0):,.2f} · "
            f"Mean ${amt.get('mean', 0):,.2f} · Median ${amt.get('median', 0):,.2f} · "
            f"P90 ${amt.get('p90', 0):,.2f} · Max ${amt.get('max', 0):,.2f} · "
            f"Std Dev ${amt.get('stdDev', 0):,.2f}"
        )

    if dims:
        dim_parts = [f"{v} {k}" for k, v in dims.items() if v > 0]
        lines.append(f"**Dimensions:** {' · '.join(dim_parts)}")

    if top_vendors:
        lines.append("\n**Top vendors by amount:**\n")
        lines.append("| Vendor | Total Amount |")
        lines.append("|---|---:|")
        for tv in top_vendors[:8]:
            lines.append(f"| {tv['vendor']} | ${tv['totalAmount']:,.2f} |")

    for label, key in [("Status", "status"), ("Currency", "currency"), ("Payment method", "paymentMethod")]:
        dist = distros.get(key, [])
        if dist:
            parts = [f"{item[0]} ({item[1]})" for item in dist[:6]]
            lines.append(f"\n**{label} distribution:** {', '.join(parts)}")

    return "\n".join(lines)


def format_analysis_narrative(analysis: dict[str, Any]) -> str:
    total = analysis.get("totalRecords", 0)
    stats = analysis.get("statistics", {})
    outlier_count = analysis.get("outlierCount", 0)
    outliers = analysis.get("outliers", [])
    groups = analysis.get("groupAnalysis", [])
    ts_anomalies = analysis.get("timeSeriesAnomalies", [])

    lines = [f"**Outlier & Anomaly Analysis — {total} voucher records**\n"]

    if stats:
        lines.append(
            f"**Amount statistics:** Mean ${stats.get('mean', 0):,.2f} · "
            f"Median ${stats.get('median', 0):,.2f} · Std Dev ${stats.get('stdDev', 0):,.2f}"
        )
        lines.append(
            f"**IQR bounds:** Q1 ${stats.get('q1', 0):,.2f} · Q3 ${stats.get('q3', 0):,.2f} · "
            f"IQR ${stats.get('iqr', 0):,.2f} · "
            f"Lower fence ${stats.get('lowerFence', 0):,.2f} · Upper fence ${stats.get('upperFence', 0):,.2f}"
        )

    if outlier_count > 0:
        lines.append(f"\n**{outlier_count} outlier(s) detected** (outside 1.5× IQR fences):\n")
        lines.append("| Voucher ID | Vendor | Amount | Z-Score |")
        lines.append("|---|---|---:|---:|")
        for o in outliers[:10]:
            vid = o.get("voucherId") or o.get("invoiceNumber") or "unknown"
            lines.append(f"| {vid} | {o.get('vendorName', '')} | ${o.get('amount', 0):,.2f} | {o.get('zScore', 0):+.2f} |")
    else:
        lines.append("\nNo statistical outliers detected in the current dataset.")

    if ts_anomalies:
        lines.append("\n**Monthly anomalies** (|z| > 1.5):\n")
        for ma in ts_anomalies:
            direction = "above" if ma["zScore"] > 0 else "below"
            lines.append(f"- **{ma['month']}**: ${ma['total']:,.2f} ({ma['zScore']:+.2f}σ {direction} monthly mean)")

    if groups:
        lines.append("\n**Top vendor groups by mean amount:**\n")
        lines.append("| Vendor | Count | Mean | Min | Max |")
        lines.append("|---|---:|---:|---:|---:|")
        for g in groups[:8]:
            lines.append(f"| {g['group']} | {g['count']} | ${g['mean']:,.2f} | ${g['min']:,.2f} | ${g['max']:,.2f} |")

    return "\n".join(lines)


def call_invoice_tool(user_message: str, payload_override: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = payload_override or {}
    has_exact_id = bool(payload.get("voucherId") or payload.get("invoiceNumber"))

    if has_exact_id:
        tool_url = os.getenv("DATA_TOOL_VOUCHER_GET_URL", "http://localhost:7072/api/voucher-get")
    else:
        tool_url = os.getenv("DATA_TOOL_VOUCHER_SEARCH_URL", "http://localhost:7072/api/voucher-search")

    response = requests.post(
        tool_url,
        headers={"Content-Type": "application/json"},
        json=payload,
        timeout=30
    )
    response.raise_for_status()
    data = response.json()
    data["submittedFilters"] = payload
    return data


def _resolve_intent(user_message: str, conversation_messages: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    """Determine intent and filters via LLM."""
    llm_result = classify_intent_with_llm(user_message, conversation_messages)
    if llm_result:
        intent = llm_result.get("intent", "chat")
        filters = build_llm_filters(llm_result)
        print(f"LLM classified intent={intent} filters={filters}")
        return intent, filters

    print("LLM classification unavailable — defaulting to chat")
    return "chat", {}


def process_operation(operation_id: str) -> None:
    store = get_store()
    operation = store.get_operation(operation_id)
    if not operation:
        return

    try:
        print(
            f"Runtime diagnostics: python={sys.executable} "
            f"openai={package_version('openai')} azure_ai_projects={package_version('azure-ai-projects')}"
        )
    except Exception:
        pass

    conversation_id = operation["conversationId"]
    user_message = operation.get("input", "")

    try:
        tool_result = None
        tool_context = ""
        tool_mode = os.getenv("CHAT_TOOL_MODE", "agent_native").strip().lower()
        dashboard_payload = None

        conversation_messages = store.get_messages(conversation_id, limit=100)
        prior_tool_result = get_latest_tool_result(conversation_messages)

        resolved_intent, llm_filters = _resolve_intent(user_message, conversation_messages)

        # ── Profile intent ──
        if resolved_intent == "profile":
            profile_filters = llm_filters
            is_followup = is_contextual_invoice_followup(user_message, prior_tool_result, llm_filters)
            if is_followup:
                profile_filters = merge_with_prior_filters(user_message, prior_tool_result, llm_filters)
            profile_data = call_profile_tool(profile_filters)
            reply = format_profile_narrative(profile_data)

            # Store as toolResult so follow-ups can refine
            synthetic_tool_result = {
                "submittedFilters": profile_filters,
                "appliedFilters": profile_filters,
                "results": [],
                "count": profile_data.get("totalRecords", 0),
            }

            store.append_message(
                conversation_id, "assistant", reply,
                metadata={"toolResult": synthetic_tool_result, "profile": profile_data},
            )
            store.update_operation(
                operation_id,
                {"status": "completed", "reply": reply, "toolResultCount": 0, "toolMode": tool_mode, "profile": profile_data},
            )
            return

        # ── Analyze / outlier intent ──
        if resolved_intent == "analyze":
            analyze_filters = llm_filters
            is_followup = is_contextual_invoice_followup(user_message, prior_tool_result, llm_filters)
            if is_followup:
                analyze_filters = merge_with_prior_filters(user_message, prior_tool_result, llm_filters)
            analysis_data = call_analyze_tool(analyze_filters)
            reply = format_analysis_narrative(analysis_data)

            # Build a dashboard from the analyzed records with outlier flags
            analyzed_rows = analysis_data.get("records", [])
            dashboard_payload = build_dashboard_payload(analyzed_rows, user_message)
            # Inject outlier flags into the dashboard rows
            outlier_ids = {
                o.get("voucherId") or o.get("invoiceNumber") or o.get("recordId")
                for o in analysis_data.get("outliers", [])
            }
            for row in dashboard_payload.get("rows", []):
                rid = row.get("voucherId") or row.get("invoiceNumber") or ""
                row["isOutlier"] = rid in outlier_ids

            # Add analysis metadata to dashboard
            dashboard_payload["analysis"] = {
                "statistics": analysis_data.get("statistics", {}),
                "outlierCount": analysis_data.get("outlierCount", 0),
                "timeSeriesAnomalies": analysis_data.get("timeSeriesAnomalies", []),
                "groupAnalysis": analysis_data.get("groupAnalysis", []),
            }

            store.append_message(
                conversation_id, "assistant", reply,
                metadata={
                    "toolResult": {
                        "submittedFilters": analyze_filters,
                        "appliedFilters": analysis_data.get("appliedFilters", analyze_filters),
                        "results": analysis_data.get("records", []),
                        "count": analysis_data.get("totalRecords", 0),
                    },
                    "dashboard": dashboard_payload,
                    "analysis": analysis_data,
                },
            )
            store.update_operation(
                operation_id,
                {
                    "status": "completed",
                    "reply": reply,
                    "toolResultCount": analysis_data.get("totalRecords", 0),
                    "toolMode": tool_mode,
                    "dashboard": dashboard_payload,
                },
            )
            return

        # ── Visualization intent ──
        if resolved_intent == "visualize":
            contextual_visual_followup = is_contextual_invoice_followup(user_message, prior_tool_result, llm_filters)
            if llm_filters:
                if contextual_visual_followup:
                    effective_filters = merge_with_prior_filters(user_message, prior_tool_result, llm_filters)
                else:
                    effective_filters = llm_filters
                tool_result = call_invoice_tool(user_message, payload_override=effective_filters)
            elif prior_tool_result and prior_tool_result.get("results"):
                tool_result = prior_tool_result
            else:
                tool_result = call_invoice_tool("", payload_override={"top": 50})

            tool_rows = (tool_result or {}).get("results", [])
            dashboard_payload = build_dashboard_payload(tool_rows, user_message)
            reply = (
                f"I generated a lightweight dashboard from {dashboard_payload.get('rowCount', 0)} voucher rows. "
                "Use the dashboard filters to refine vendor, status, currency, and amount ranges."
            )

            store.append_message(
                conversation_id,
                "assistant",
                reply,
                metadata={"toolResult": tool_result or {}, "dashboard": dashboard_payload},
            )

            store.update_operation(
                operation_id,
                {
                    "status": "completed",
                    "reply": reply,
                    "toolResultCount": len(tool_rows),
                    "toolMode": tool_mode,
                    "dashboard": dashboard_payload,
                },
            )
            return

        # ── Search / lookup intent ──
        is_contextual_followup = is_contextual_invoice_followup(user_message, prior_tool_result, llm_filters)
        should_run_invoice_tool = resolved_intent in ("search", "lookup") or is_contextual_followup
        if should_run_invoice_tool:
            if is_contextual_followup:
                effective_filters = merge_with_prior_filters(user_message, prior_tool_result, llm_filters)
            else:
                effective_filters = llm_filters
            tool_result = call_invoice_tool(user_message, payload_override=effective_filters)
            tool_context = summarize_tool_payload(tool_result)
            reply = sanitize_reply_consistency(tool_context)

            store.append_message(conversation_id, "assistant", reply, metadata={"toolResult": tool_result or {}})
            store.update_operation(
                operation_id,
                {
                    "status": "completed",
                    "reply": reply,
                    "toolResultCount": len((tool_result or {}).get("results", [])),
                    "toolMode": tool_mode,
                },
            )
            return

        # ── Chat fallthrough ──
        chat_history = [
            {"role": msg["role"], "content": msg["content"]}
            for msg in conversation_messages[-30:]
            if msg.get("role") in {"user", "assistant"}
        ]

        reply = FoundryChatClient().complete(chat_history, tool_context=tool_context)
        reply = sanitize_reply_consistency(reply)
        store.append_message(conversation_id, "assistant", reply, metadata={"toolResult": tool_result or {}})

        store.update_operation(
            operation_id,
            {
                "status": "completed",
                "reply": reply,
                "toolResultCount": len((tool_result or {}).get("results", [])),
                "toolMode": tool_mode
            }
        )
    except Exception as error:
        message = f"Chat processing failed: {error}"
        store.append_message(conversation_id, "assistant", message, metadata={"error": True})
        store.update_operation(operation_id, {"status": "failed", "error": message})


@app.route(route="chat", methods=["POST"])
def chat(req: func.HttpRequest) -> func.HttpResponse:
    try:
        payload = req.get_json()
    except ValueError:
        return func.HttpResponse(json.dumps({"error": "Request body must be valid JSON"}), mimetype="application/json", status_code=400)

    message = (payload.get("message") or "").strip()
    if not message:
        return func.HttpResponse(json.dumps({"error": "message is required"}), mimetype="application/json", status_code=400)

    conversation_id = (payload.get("conversationId") or "").strip() or str(uuid.uuid4())
    operation_id = str(uuid.uuid4())

    store = get_store()
    store.append_message(conversation_id, "user", message)
    store.create_operation(
        {
            "id": operation_id,
            "conversationId": conversation_id,
            "status": "in_progress",
            "input": message,
            "createdAt": utc_now_iso(),
            "updatedAt": utc_now_iso()
        }
    )

    process_mode = os.getenv("CHAT_PROCESS_MODE", "sync").strip().lower()
    if process_mode == "sync":
        process_operation(operation_id)
    else:
        executor.submit(process_operation, operation_id)

    return func.HttpResponse(
        json.dumps(
            {
                "conversationId": conversation_id,
                "operationId": operation_id,
                "status": "in_progress",
                "statusUrl": f"/api/chat/operations/{operation_id}"
            }
        ),
        mimetype="application/json",
        status_code=202
    )


@app.route(route="chat/operations/{operationId}", methods=["GET"])
def get_operation(req: func.HttpRequest) -> func.HttpResponse:
    operation_id = req.route_params.get("operationId", "")
    store = get_store()
    operation = store.get_operation(operation_id)

    if not operation:
        return func.HttpResponse(json.dumps({"error": "operation not found"}), mimetype="application/json", status_code=404)

    return func.HttpResponse(json.dumps(operation), mimetype="application/json", status_code=200)


@app.route(route="chat/threads/{conversationId}", methods=["GET"])
def get_thread(req: func.HttpRequest) -> func.HttpResponse:
    conversation_id = req.route_params.get("conversationId", "")
    if not conversation_id:
        return func.HttpResponse(json.dumps({"error": "conversationId is required"}), mimetype="application/json", status_code=400)

    store = get_store()
    messages = store.get_messages(conversation_id, limit=100)
    return func.HttpResponse(json.dumps({"conversationId": conversation_id, "messages": messages}), mimetype="application/json", status_code=200)


@app.route(route="chat/attachments", methods=["POST"])
def upload_attachment(req: func.HttpRequest) -> func.HttpResponse:
    try:
        payload = req.get_json()
    except ValueError:
        return func.HttpResponse(json.dumps({"error": "Request body must be valid JSON"}), mimetype="application/json", status_code=400)

    conversation_id = (payload.get("conversationId") or "").strip()
    if not conversation_id:
        return func.HttpResponse(json.dumps({"error": "conversationId is required"}), mimetype="application/json", status_code=400)

    attachment_url = os.getenv("DATA_TOOL_ATTACHMENTS_URL", "http://localhost:7072/api/attachments")
    try:
        response = requests.post(attachment_url, headers={"Content-Type": "application/json"}, json=payload, timeout=30)
        response.raise_for_status()
        attachment = response.json()
    except Exception as error:
        return func.HttpResponse(json.dumps({"error": f"attachment upload failed: {error}"}), mimetype="application/json", status_code=502)

    get_store().append_message(
        conversation_id,
        "assistant",
        f"Attachment saved: {attachment.get('fileName', 'file')}",
        metadata={"attachment": attachment}
    )
    return func.HttpResponse(json.dumps(attachment), mimetype="application/json", status_code=200)