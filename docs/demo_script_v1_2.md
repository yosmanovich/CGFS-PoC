# CGFS Voucher Assistant — Demo Script (V1.2, "Mind-Blower Cut")

## The Opener (say this, then start typing)

> "CGFS runs on roughly **3,000 fixed reports**. I'm going to replace all of them with a text box. Right now. No slides."

Pause. Open the app. Don't explain the UI. Just start.

---

## What's actually under the hood (don't say this, just know it)
- **GPT-4.1 on Azure AI Foundry**, inside the CGFS Azure boundary. Nothing leaves the gov tenant.
- LLM does **intent classification + filter extraction** (`search` / `profile` / `analyze` / `visualize` / `lookup` / `chat`).
- Data tool API returns **ground-truth rows** — the LLM never invents numbers.
- Profile + outlier engine: IQR fences, **z-scores**, monthly time-series anomaly flags, per-vendor stats.
- Charts (bar / line / scatter / box) render from real rows with **Avg + P90 reference lines** and live stat cards.
- Multi-turn conversation **carries filters forward** and **drops them when topic changes**.

Sample data live in the demo: **800 vouchers, 3 disbursing offices, 5 statuses, 4 currencies, range $408 → $658,981, July 2024 → March 2026.**

---

## Pre-Flight (60 seconds)
1. Fresh browser tab at `http://127.0.0.1:5173`. Clean state.
2. One throwaway `hi` in a private tab to warm the function. Cold start is real.
3. DevTools closed unless someone asks for proof.
4. This doc on a second monitor. Don't read it — glance.

---

## Act 1 — "It just understands you" (≈60s)

**Setup:** *"No dropdowns. No report picker. I just talk to it."*

### Prompt 1
```
Show me rejected vouchers over $50,000 from the Bangkok disbursing office.
```

**Point out (fast):**
- Three filters pulled from one sentence: `status=Rejected`, `amountMin=50000`, `disbursingOffice=Bangkok Regional Finance Center`.
- No form. No regex. The model parsed it; the data tool executed it.
- Sortable table, CSV export, row count visible.

**Money line:** *"That sentence **is** the report. We didn't build it. We won't have to."*

---

## Act 2 — "Tell me about the data" (≈45s)

### Prompt 2
```
Tell me about this dataset.
```

**Point out:**
- Row count, date range, amount distribution, dimension cardinality, top vendors — all returned in one shot.
- This is the same summary an analyst spends 30 minutes building in Excel.

**Money line:** *"Every new dataset we land in the gold layer gets this **for free**. No new report. No new dev cycle."*

---

## Act 3 — "Find what shouldn't be there" (≈75s) — *this is the one auditors lean forward for*

### Prompt 3
```
Are there any outliers or unusual payments in this data?
```

**Point out:**
- IQR-based outlier flags, **z-scores per voucher**, vendor-level group stats, monthly time-series anomalies.
- Outliers are **highlighted on the charts**, not buried in a CSV column.
- Hover an outlier → see vendor, amount, how many standard deviations from the mean.

**Money line:** *"This is what OIG and audit always ask for. It's not a report. It's an answer on demand — on any slice, any time."*

---

## Act 4 — "Show me, don't tell me" (≈60s)

### Prompt 4
```
Build a dashboard of these vouchers with a bar chart by bureau, a line chart over time, and a scatter chart.
```

**Point out:**
- Bar + line + scatter render together. Stat cards above: **Total / Average / P90 / Max**.
- Dashed **Avg** and **P90** reference lines on the line/scatter → instant outlier context.
- Hover any bar: bureau total + voucher count. Hover any line point: month + amount.

**Money line:** *"That chart didn't exist five seconds ago. It does now. And nobody will ever have to build it again."*

> **Why this phrasing:** starts with the explicit verb `Build a dashboard` and names chart types — that's the wording the intent classifier locks onto every time. Avoid leading with "Visualize spending…" because the classifier sometimes reads it as a new search rather than a visualization request.

---

## Act 5 — "Now refine it" (≈90s) — *the moment analysts believe*

Run all four in the **same conversation**. Do not refresh.

### 5a
```
Now narrow that to just pending vouchers.
```
→ Bureau filter carries forward. Status added.

### 5b
```
Of those, only Tech Solutions.
```
→ Both prior filters held. Vendor added.

### 5c
```
Visualize that as a scatter chart with outliers highlighted.
```
→ Same filter set, new view, anomaly overlay.

### 5d — the trapdoor
```
Actually, forget that — show me processed vouchers in EUR over 100,000.
```
→ System **detects the topic change and drops prior filters**. No leakage. New result set.

**Money line:** *"It remembers what we're talking about — **and it knows when we've moved on**. That's the part people don't believe until they see it."*

---

## Act 6 — "And this works for everything else" (≈30s, no prompt)

Don't type. Just say it:

> "Everything you just watched ran against voucher data. The **same engine** — same UI, same anomaly detection, same charts, same conversation memory — runs against obligations, travel, procurement, allotments, collections. Adding a new dataset is a **JSON config**, not a development cycle. **3,000 reports collapse into one interface.**"

Pause. Let it land.

---

## The Close (≈30s)

> "Three takeaways.
>
> **One** — we didn't replace a report. We replaced the *idea* of pre-building reports.
>
> **Two** — every prompt you saw ran inside the CGFS Azure tenant. GPT-4.1 on Foundry. No data leaves the gov cloud.
>
> **Three** — the path from this prototype to production is pointing the data tool at the gold layer. The AI, the UI, the conversation engine — none of it changes."

Stop talking. Wait for questions.

---

## Copy/Paste Prompt Block (live)

```
Show me rejected vouchers over $50,000 from the Bangkok disbursing office.
Tell me about this dataset.
Are there any outliers or unusual payments in this data?
Build a dashboard of these vouchers with a bar chart by bureau, a line chart over time, and a scatter chart.
Now narrow that to just pending vouchers.
Of those, only Tech Solutions.
Visualize that as a scatter chart with outliers highlighted.
Actually, forget that — show me processed vouchers in EUR over 100,000.
```

---

## High-Impact One-Liners (drop these where they fit)

- *"That sentence **is** the report."*
- *"Every new dataset gets this for free."*
- *"The chart didn't exist five seconds ago."*
- *"It knows when we've moved on."*
- *"3,000 reports collapse into one interface."*
- *"The LLM classifies. The data tool answers. The model never invents a number."*

---

## If the Room Pushes Back

| Question | Answer |
|---|---|
| "Where does the data live?" | JSON today, gold layer (Synapse / SQL / Delta) in production. Same API contract. |
| "What model?" | GPT-4.1 via Azure AI Foundry, `foundry-cgfs-dev-eastus`, inside the CGFS tenant. |
| "Hallucination risk?" | LLM only classifies and extracts filters. The data tool returns ground-truth rows. Charts and tables render from rows, not the model. |
| "Adding new datasets?" | Schema registry — one JSON config per dataset. Classification prompt auto-generated. |
| "Access control?" | Phase 2 — role-based, aligned to bureau/office permissions. |
| "Cost?" | Serverless, scales to zero. Per-query LLM cost is fractions of a cent. |

---

## Recovery (if something fibs)

- **Cold start lag** → don't apologize. *"Same thing your laptop does at 8am."* Wait 5s, repeat.
- **Charts didn't render** → re-issue Act 4 prompt in same thread.
- **Empty results** → broaden: drop the amount threshold, widen the date window.
- **Weird parse** → simplify; split into two turns.

---

## Fast Path (4 minutes flat)

Acts **1 → 3 → 5 → Close**. Skip profiling and the standalone visualization act. The outlier moment and the multi-turn moment are the two that close the room.
