# CGFS Voucher Assistant Demo Script (V1.1)

## Goal
Show a complete operator workflow from natural-language retrieval to richer visual analytics, highlighting the new chart detail capabilities:
- summary stat cards (`Total`, `Average`, `P90`, `Max`)
- reference lines (`Avg` and `P90`) on line/scatter charts
- richer point/bar tooltips

## Demo Length
- Standard: 8–10 minutes
- Fast path: 4–5 minutes (use only Phases 1, 2, and 4)

## Pre-Demo Checklist
1. Frontend is reachable (typically `http://127.0.0.1:5173`).
2. Chat endpoint is responding through the frontend `/api/chat` proxy.
3. Start from a fresh browser tab/session for a clean conversation state.
4. Keep DevTools open only if you want to show payload proof (`operation.dashboard`).

---

## Demo Narrative (Talk Track)
"I’ll ask for vouchers using natural language, then move to multi-chart analysis. The dashboard now gives immediate summary statistics, clearer outlier context via P90 guides, and richer hover-level detail for quick operational decisions."

---

## Phase 1 — Retrieval Quality (Natural Language)
### Prompt 1 (single turn)
`Show me all vouchers over 10000 from the last 3 months.`

### What to point out
- Assistant returns filtered results with clear retrieval output.
- Date window and amount threshold are honored.
- Output should include structured data/table content in assistant response.

### Success criteria
- Non-empty results (environment/data dependent).
- Response is grounded and not contradictory.

---

## Phase 2 — Visualization Request (Multi-chart)
### Prompt 2 (follow-up in same conversation)
`Visualize that with line, bar, scatter, and box charts.`

### What to point out
- Dashboard renders all requested chart families.
- Chart area now includes summary metric cards above visuals.
- "Showing X of Y rows" is visible for filter transparency.

### Success criteria
- `dashboard` UI is visible with chart grid and stats cards.

---

## Phase 3 — New Capability Spotlight
Use mouse hover/interactions and narrate:

1. **Summary stats cards**
   - `Total Amount`: total filtered spend.
   - `Average`: mean amount in filtered set.
   - `P90`: practical high-end threshold.
   - `Max`: highest voucher amount.

2. **Reference lines in line/scatter**
   - Dashed lines label `Avg` and `P90` directly on chart.
   - Explain: "This lets us spot concentration and outliers quickly."

3. **Richer tooltips**
   - Hover line points to see month + amount.
   - Hover scatter points to see date + amount.
   - Hover bar rows to see vendor total plus voucher count.

4. **Vendor intensity in bar chart**
   - Each vendor row now displays voucher count beneath name.

---

## Phase 4 — Interactive Filter Drill (UI Controls)
Without new prompt, use dashboard controls:
- Set `Vendor` to a specific vendor.
- Optionally set `Status` and `Currency`.
- Set `Min` / `Max` amount range.

### What to point out
- Stats cards and charts update immediately with filter state.
- Row counts adjust (`Showing X of Y rows`).
- Reference lines reposition to match filtered distribution.

---

## Optional Prompt Pack (if asked for deeper examples)
- `Find vouchers for vendor Contoso Retail between 900 and 1300 in USD.`
- `Show recent vouchers and visualize with line and scatter.`
- `Give me vouchers above 20000 and compare trend by month.`

---

## Troubleshooting Notes (Live Demo)
1. **No charts rendered**
   - Re-issue Prompt 2 in same conversation.
   - Ensure first prompt returned voucher rows.

2. **No/low data volume**
   - Broaden filter: lower threshold or remove vendor constraint.
   - Try: `Show vouchers over 5000 from the last 3 months.`

3. **Unexpected empty response**
   - Retry with simpler phrasing.
   - Keep retrieval and visualization as two separate prompts.

4. **Environment instability**
   - Use frontend proxy path (`/api/chat`) rather than direct host if local function ports are unstable.

---

## Fast 60-Second Executive Close
"In under a minute, we moved from natural-language retrieval to decision-ready analytics. The upgraded dashboard now surfaces distribution signals instantly with `Avg/P90` overlays, exposes high-value concentration with summary cards, and gives traceable detail through richer hover context. This reduces analyst effort from manual slicing to guided exception review."

---

## Copy/Paste Demo Sequence (Minimal)
1. `Show me all vouchers over 10000 from the last 3 months.`
2. `Visualize that with line, bar, scatter, and box charts.`
3. (Optional) `Now focus on Contoso Retail only.`

---

## Progressive Prompt Ladder (10 Prompts, MVP-Safe)
Use these in one conversation, in order.

1. `Show me vouchers from the last 3 months.`
2. `Filter those to vouchers over 10000.`
3. `Now only status: Processed.`
4. `Now only payment method: EFT.`
5. `Group this data in a bar chart by vendor.`
6. `Switch that bar chart to grouped by organization.`
7. `Now group by project instead.`
8. `Add a line chart and scatter chart for the same filtered data.`
9. `Set date from 2026-01-01 to 2026-03-01 and keep all current filters.`
10. `Build me a dashboard of the retrieved data with bar, line, scatter, and box charts.`

### Why this sequence works for the current MVP
- Starts with broad retrieval, then narrows in controlled follow-up steps.
- Uses explicit field phrasing (`status:`, `payment method:`, `group by`) that the parser handles reliably.
- Keeps context in one thread so "this data / same filtered data" resolves correctly.
- Avoids overloaded single-turn prompts that mix too many constraints at once.

### Backup rephrase pack (if a step is missed)
- `Use the current results and visualize in a bar chart grouped by organization.`
- `Do not run a new search; chart the retrieved rows grouped by project.`
- `Keep the same filters and regenerate the dashboard.`
