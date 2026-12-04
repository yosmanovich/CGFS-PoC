# CGFS AI Reporting — Prompt Capability Demo

**Audience:** Internal team / leadership preview
**Length:** ~12 minutes (or 5 minutes fast path: Acts 1, 2, 5)
**Goal:** Show that one natural-language interface replaces thousands of fixed reports — retrieval, profiling, anomaly detection, visualization, and multi-turn refinement, all on top of the same data the gold layer will serve.

---

## The One-Liner (open with this)

> "CGFS has roughly 3,000 fixed reports. Today I'm going to replace all of them with a text box. Watch."

Then drop straight into Act 1. Don't slide-deck it.

---

## Pre-Flight (60 seconds before the meeting)

1. Frontend up at `http://127.0.0.1:5173`.
2. `/api/chat` round-trips (one throwaway "hi" in a private tab).
3. Fresh browser tab — clean conversation state. No prior filters in memory.
4. DevTools closed unless someone asks for proof of payload.
5. Have this doc on a second monitor. Don't read it — glance.

---

## Act 1 — "It just understands you" (Intent + Filter Extraction)

**Setup line:** *"No dropdowns. No report picker. I'm just going to talk to the data."*

### Prompt 1
```
Show me all rejected vouchers over $50,000 from the Bangkok disbursing office.
```

**Point out:**
- Three filters extracted from one sentence: status, amount threshold, disbursing office.
- No regex, no form. GPT-4.1 in Azure AI Foundry inside the CGFS boundary did the parsing.
- Results table renders with sort + CSV export.

**Money line:** *"That sentence is a report. We didn't build it. We didn't have to."*

---

## Act 2 — "Tell me about the data" (Profiling)

### Prompt 2
```
Tell me about this dataset.
```

**Point out:**
- Record counts, date ranges, amount distributions, dimension cardinality, top vendors.
- This is the kind of summary analysts normally build by hand or request from IT.
- It's one prompt, every time, on whatever data we point it at.

**Money line:** *"Every new dataset we land in the gold layer gets this for free."*

---

## Act 3 — "Find what shouldn't be there" (Anomaly Detection)

### Prompt 3
```
Are there any outliers or unusual payments in this data?
```

**Point out:**
- IQR-based outlier flagging, z-scores, per-vendor group statistics, monthly time-series anomalies.
- Outliers are **visually highlighted** on the charts — not buried in a column.
- This is the capability the audit and OIG conversations always come back to.

**Money line:** *"This isn't a report someone built. It's a question the system answers on demand, across any slice."*

---

## Act 4 — "Show me, don't tell me" (Dynamic Visualization)

### Prompt 4
```
Visualize spending by bureau as a bar chart, and trend over time as a line chart.
```

**Point out:**
- Charts generated on the fly — bar, line, scatter, box all supported.
- Summary stat cards: **Total, Average, P90, Max**.
- Reference lines on line/scatter for **Avg** and **P90** — instant outlier context.
- Hover tooltips give month + amount, vendor + voucher count, etc.

**Money line:** *"The chart didn't exist five seconds ago. It does now. We won't have to build it again."*

---

## Act 5 — "Now refine it" (Multi-Turn Conversation)

This is the act that lands with analysts. Run all four prompts in the **same conversation**.

### Prompt 5a
```
Now narrow that to just pending vouchers.
```
→ Carries forward bureau filter. Adds status.

### Prompt 5b
```
Of those, only Tech Solutions.
```
→ Carries forward both. Adds vendor.

### Prompt 5c
```
Visualize that as a scatter chart with outliers highlighted.
```
→ Same filter set, new view, anomaly overlay.

### Prompt 5d (context break — show it detects)
```
Actually, let's switch — show me invoices from FY2025 over $1M.
```
→ System detects the topic change and **drops the prior filters**. No leakage.

**Money line:** *"This is the part people don't believe until they see it. It remembers what we're talking about — and it knows when we've moved on."*

---

## Act 6 — "And this works for everything else too" (The Scale Story)

Don't run a prompt here. Just say it.

> "What you just saw is voucher data. The same engine — same UI, same anomaly detection, same charts, same conversation memory — runs against obligations, travel, procurement, allotments, and collections. Adding a new dataset is a JSON config file, not a development cycle. The 3,000 reports collapse into one interface."

Pause. Let it land.

---

## The Close (30 seconds)

> "Three things to take away.
>
> **One** — we didn't replace a report. We replaced the *idea* of pre-building reports.
>
> **Two** — everything you saw ran inside the CGFS Azure boundary. GPT-4.1 on Foundry. No data leaves the gov cloud.
>
> **Three** — the path from this prototype to production is pointing the data tool at the gold layer. The AI, the UI, the conversation engine — none of it changes."

---

## If Someone Asks…

| Question | Short answer |
|---|---|
| "Where does the data live?" | JSON today, gold layer (Synapse / SQL / Delta) in production. Same API contract. |
| "What model?" | GPT-4.1 via Azure AI Foundry, `foundry-cgfs-dev-eastus`, inside the CGFS tenant. |
| "How does it scale to other datasets?" | Schema registry — JSON config per dataset. Classification prompt auto-generated. |
| "Auth / access control?" | Phase 2 — role-based, aligned to bureau/office permissions. |
| "Hallucination risk?" | The LLM classifies intent and extracts filters. The data tool API returns ground-truth rows. The chart and table render from those rows, not from the model. |
| "Cost?" | Serverless, scales to zero. Per-query LLM cost is fractions of a cent. |

---

## Recovery Prompts (if anything fibs mid-demo)

- Charts didn't render → re-run Prompt 4 in the same thread.
- Empty results → broaden: `Show vouchers over 5000 from the last 3 months.`
- Weird parse → simplify and split into two turns.
- Foundry timeout → wait 5 seconds, repeat. Don't apologize — narrate: *"Cold start — same thing your laptop does at 8am."*

---

## Copy/Paste Prompt Block (for the live session)

```
Show me all rejected vouchers over $50,000 from the Bangkok disbursing office.
Tell me about this dataset.
Are there any outliers or unusual payments in this data?
Visualize spending by bureau as a bar chart, and trend over time as a line chart.
Now narrow that to just pending vouchers.
Of those, only Tech Solutions.
Visualize that as a scatter chart with outliers highlighted.
Actually, let's switch — show me invoices from FY2025 over $1M.
```
